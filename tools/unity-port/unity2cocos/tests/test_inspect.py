"""Unit test cho nhóm lệnh inspect: world, components, project-scan, mat-info, particle-info, strings,
và hai script sh detect-input.sh / merge-splits.sh.

Chỉ dùng dữ liệu tổng hợp: YAML trong tests/fixtures/inspect + tests/fixtures/core (đọc theo đường dẫn), dựng
project Unity / export AssetRipper / APK giả trong thư mục tạm có dấu cách. Library/ chỉ dựng trong thư mục tạm
(.gitignore của repo bỏ qua 'library/').
"""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from unittest import mock

from unity2cocos.core import cli
from unity2cocos.core import guid_index
from unity2cocos.core import rotmath
from unity2cocos.inspect import _common, components, materials, particles, project_scan, strings, world

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, 'fixtures', 'inspect')
FIX_CORE = os.path.join(HERE, 'fixtures', 'core')
TOOL_ROOT = os.path.dirname(os.path.dirname(HERE))

G_SPINNER = 'c0000000000000000000000000000001'
G_IMAGE = 'c0000000000000000000000000000002'
G_LOCALTHING = 'c0000000000000000000000000000003'
G_URP_LIT = '933532a4fcc9baf4fa0491de14d08ed7'


def write(path, text=''):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)


def meta(path, guid):
    write(path + '.meta', f'fileFormatVersion: 2\nguid: {guid}\n')


def put(src, dst, guid=None):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy(src, dst)
    if guid:
        meta(dst, guid)


def fill_assets(proj, library=True):
    """Assets/ (+ Packages, Library/PackageCache) giả cho project hoặc ExportedProject."""
    a = os.path.join(proj, 'Assets')
    for name, guid in (('Main.unity', 'e0000000000000000000000000000001'),):
        put(os.path.join(FIX_CORE, name), os.path.join(a, 'Scenes', name), guid)
    for name, guid in (('Box.prefab', 'b0000000000000000000000000000001'),
                       ('Outer.prefab', 'b0000000000000000000000000000002'),
                       ('BoxVariant.prefab', 'b0000000000000000000000000000003')):
        put(os.path.join(FIX_CORE, name), os.path.join(a, 'Prefabs', name), guid)
    meta(os.path.join(a, 'Models', 'Rock.fbx'), 'b0000000000000000000000000000004')
    put(os.path.join(FIX, 'Lights.unity'), os.path.join(a, 'Scenes', 'Lights.unity'), 'e0000000000000000000000000000003')
    put(os.path.join(FIX, 'FxScene.unity'), os.path.join(a, 'Scenes', 'FxScene.unity'), 'e0000000000000000000000000000004')
    put(os.path.join(FIX, 'Fx.prefab'), os.path.join(a, 'FX', 'Fx.prefab'), 'a3000000000000000000000000000001')
    put(os.path.join(FIX, 'Wall.mat'), os.path.join(a, 'Materials', 'Wall.mat'), 'a2000000000000000000000000000001')
    put(os.path.join(FIX, 'Glow.mat'), os.path.join(a, 'Materials', 'Glow.mat'), 'a2000000000000000000000000000002')
    put(os.path.join(FIX, 'Graph.mat'), os.path.join(a, 'Materials', 'Graph.mat'), 'a2000000000000000000000000000003')
    put(os.path.join(FIX, 'Toon.shadergraph'), os.path.join(a, 'Shaders', 'Toon.shadergraph'),
        'a5000000000000000000000000000001')
    put(os.path.join(FIX, 'Config.asset'), os.path.join(a, 'Data', 'Config.asset'), 'a6000000000000000000000000000001')
    meta(os.path.join(a, 'Textures', 'brick.png'), 'a4000000000000000000000000000001')
    for name, guid in (('URP-Gfx.asset', 'd1000000000000000000000000000001'),
                       ('URP-High.asset', 'd1000000000000000000000000000002'),
                       ('URP-Renderer.asset', 'd1000000000000000000000000000003')):
        put(os.path.join(FIX, name), os.path.join(a, 'Settings', name), guid)
    write(os.path.join(a, 'Scripts', 'Spinner.cs'), 'public class Spinner {}\n')
    meta(os.path.join(a, 'Scripts', 'Spinner.cs'), G_SPINNER)
    meta(os.path.join(proj, 'Packages', 'com.local.embedded', 'Runtime', 'LocalThing.cs'), G_LOCALTHING)
    if library:
        cache = os.path.join(proj, 'Library', 'PackageCache')
        meta(os.path.join(cache, 'com.unity.ugui@1.0.0', 'Runtime', 'Image.cs'), G_IMAGE)
        put(os.path.join(FIX, 'Lit.shader'),
            os.path.join(cache, 'com.unity.render-pipelines.universal@14.0.0', 'Shaders', 'Lit.shader'), G_URP_LIT)
    for name in os.listdir(os.path.join(FIX, 'ProjectSettings')):
        put(os.path.join(FIX, 'ProjectSettings', name), os.path.join(proj, 'ProjectSettings', name))


def make_project(base, library=True):
    root = os.path.join(base, 'Game Project')
    fill_assets(root, library)
    write(os.path.join(root, 'Packages', 'manifest.json'),
          '{"dependencies": {"com.unity.render-pipelines.universal": "14.0.0", "uk.lunalabs.luna": "file:x"}}')
    write(os.path.join(root, 'luna.json'),
          '{"version": "6.4.0", "creativeName": "Ply 1", "unity": {"scenes": ["Assets/Scenes/Lights.unity"]}}')
    return root


def make_export(base):
    exp = os.path.join(base, 'My Export')
    proj = os.path.join(exp, 'ExportedProject')
    fill_assets(proj, library=False)
    os.makedirs(os.path.join(exp, 'AuxiliaryFiles', 'GameAssemblies'))
    with open(os.path.join(exp, 'AuxiliaryFiles', 'GameAssemblies', '__Generated.dll'), 'wb') as fh:
        fh.write(b'MZ....__Il2CppComAttribute')
    write(os.path.join(base, 'AssetRipper_20261002_100000.log'),
          "System : AssetRipper Version: 2.0.0.0\nImport : Files use the 'IL2Cpp' scripting backend.\n"
          "Export : Attempting to export assets to C:/x/My Export...\n")
    return exp, proj


def run(main, argv):
    """(exit code, stdout, stderr) như khi chạy qua u2c.py (cli.run đổi UserError thành exit 2)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.run(main, argv)
    return code, out.getvalue(), err.getvalue()


class TempCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix='u2c inspect ')
        self.tmp = self._tmp.name
        guid_index.clear_cache()

    def tearDown(self):
        guid_index.clear_cache()
        self._tmp.cleanup()


class ProjectCase(TempCase):
    def setUp(self):
        super().setUp()
        self.root = make_project(self.tmp)
        self.main_scene = os.path.join(self.root, 'Assets', 'Scenes', 'Main.unity')
        self.lights = os.path.join(self.root, 'Assets', 'Scenes', 'Lights.unity')

    def ok(self, main, argv):
        code, out, err = run(main, argv)
        self.assertEqual(code, 0, out + err)
        return out, err


# ======================================================================== world

class TestWorld(ProjectCase):
    def test_child_of_stripped_parent(self):
        out, err = self.ok(world.main, [self.main_scene, 'Sticker'])
        self.assertIn('== OuterA/InnerBox/Lid/Sticker', out)
        self.assertIn('Unity world    pos (2, 1.25, 5)', out)
        self.assertIn('Cocos world    pos (-2, 1.25, 5)', out)
        self.assertIn('prefab instance "OuterA/InnerBox"', out)
        self.assertIn('Bỏ qua / cảnh báo', err)          # tally của cây (instance không mở được...)

    def test_path_lookup_and_euler_from_quaternion(self):
        out, _ = self.ok(world.main, [self.main_scene, 'Ground/Marker'])
        self.assertIn('Unity world    pos (10, 0, -2)', out)
        self.assertIn('euler (0, 90, 0)', out)            # từ quaternion; hint của Ground là -90
        self.assertNotIn('-90, 0)', out.split('Cocos')[0])
        self.assertIn('Cocos world    pos (-10, 0, -2)', out)

    def test_camera_child_rotation_and_world_euler(self):
        out, _ = self.ok(world.main, [self.lights, 'Main Camera'])
        world_line = next(l for l in out.splitlines() if 'Unity world' in l)
        self.assertIn('euler (30, 90, 0)', world_line)
        self.assertIn('Camera: đặt component lên node con xoay (0, 180, 0)', out)
        self.assertIn('gộp world', out)

    def test_light_rotation(self):
        out, _ = self.ok(world.main, [self.lights, 'Sun'])
        self.assertIn('euler (50, -30, 0)', out)          # hint ghi y=+30 (sai), quaternion cho -30
        self.assertIn('Light: đặt component', out)

    def test_multiple_matches_and_lossy(self):
        out, err = self.ok(world.main, [self.lights, 'Lamp'])
        self.assertIn('2 object khớp "Lamp"', out)
        self.assertEqual(out.count('== Rig/Lamp'), 2)
        self.assertIn('scale world không chính xác', out)
        self.assertIn('scale world không chính xác', err)

    def test_not_found_suggests(self):
        code, _, err = run(world.main, [self.main_scene, 'Stiker'])
        self.assertEqual(code, 2)
        self.assertIn('Lỗi: không tìm thấy GameObject "Stiker"', err)
        self.assertIn('Sticker', err)

    def test_mirror_z_and_bad_path(self):
        code, _, err = run(world.main, [self.main_scene, 'Sticker', '--mirror', 'z'])
        self.assertEqual(code, 2)
        self.assertIn('lật trục Z chưa hỗ trợ', err)
        code, _, err = run(world.main, [os.path.join(self.tmp, 'nope.unity'), 'X'])
        self.assertEqual(code, 2)
        self.assertIn('Lỗi: không tìm thấy file', err)
        code, _, err = run(world.main, [os.path.join(self.root, 'Assets', 'Materials', 'Wall.mat'), 'X'])
        self.assertEqual(code, 2)

    def test_without_unity_root(self):
        bare = os.path.join(self.tmp, 'loose files', 'Main.unity')
        put(os.path.join(FIX_CORE, 'Main.unity'), bare)
        out, err = self.ok(world.main, [bare, 'Sticker'])
        self.assertIn('Sticker', out)
        self.assertIn('không tìm thấy thư mục gốc Unity', err)
        self.assertIn('GIỮ CHỖ', out)

    def test_claim_euler_is_zxy(self):
        # claim unity_tree.py:48-57: quaternion Directional Light -> Euler Unity (57.9, -42.6, 26.5), không phải
        # (33.3, -62.1, 30.4) của phép tách X-Y-Z
        e = rotmath.quat_to_unity_euler(rotmath.qnormalize((0.3663, -0.4125, 0.3577, 0.7535)))
        for got, want in zip(e, (57.9, -42.58, 26.45)):
            self.assertAlmostEqual(got, want, delta=0.05)

    def test_mirrored_parent_with_rotated_child(self):
        # INS-8: cha lật gương (-1, 1, 1) + con xoay: rotation × lossyScale không ghép lại đúng hướng
        scene = os.path.join(self.root, 'Assets', 'Scenes', 'Mirror.unity')
        write(scene, MIRROR_SCENE)
        out, err = self.ok(world.main, [scene, 'Child'])
        self.assertIn('Unity world    pos (-1, 0, 0)', out)
        self.assertIn('TRS world in ra KHÔNG dùng được: tổ tiên "Mirrored Parent" lật gương (scale (-1, 1, 1))', out)
        self.assertIn('TRS world sai: tổ tiên lật gương (scale âm) + con có xoay', err)
        self.assertNotIn('scale world không chính xác', out)        # cảnh báo riêng, không lẫn với shear
        out, _ = self.ok(world.main, [scene, 'Flat Child'])           # con không xoay: TRS world đúng
        self.assertNotIn('lật gương', out)
        q = (0.0, 0.70710678, 0.0, 0.70710678)
        self.assertTrue(rotmath.lossy_scale((-1, 1, 1), q))
        self.assertFalse(rotmath.lossy_scale((-2, -2, -2), q))        # -2·I giao hoán với mọi phép xoay
        self.assertFalse(rotmath.lossy_scale((-1, 1, 1), (0, 0, 0, 1)))
        # Kiểm chứng: ma trận thật S_cha·R_con đưa +X local về (0, 0, -1); TRS world ghép lại cho (0, 0, 1)
        r = rotmath.qrot(q, (1.0, 0.0, 0.0))
        true_x = (-r[0], r[1], r[2])
        recomposed = rotmath.qrot(q, (-1.0, 0.0, 0.0))
        self.assertAlmostEqual(true_x[2], -1.0, places=5)
        self.assertAlmostEqual(recomposed[2], 1.0, places=5)

    def test_names_starting_with_dash(self):
        # INS-7: vạch ngăn kiểu '---UI---' không bị argparse coi là option
        scene = os.path.join(self.root, 'Assets', 'Scenes', 'Dash.unity')
        write(scene, DASH_SCENE)
        out, _ = self.ok(world.main, [scene, '---UI---/Panel'])
        self.assertIn('== ---UI---/Panel', out)
        out, _ = self.ok(world.main, [scene, '--', '---UI---'])
        self.assertIn('== ---UI---\n', out)
        out, _ = self.ok(world.main, [scene, '---UI---/Panel', '--mirror', 'x'])
        self.assertIn('== ---UI---/Panel', out)
        out, _ = self.ok(components.main, [scene, '--tree', '--object', '---UI---'])
        self.assertTrue(out.startswith('- ---UI---'), out)
        self.assertIn('  - Panel', out)
        out, _ = self.ok(components.main, [scene, '--tree', '--obj', '---UI---/Panel'])   # option viết tắt
        self.assertTrue(out.startswith('- Panel'), out)
        out, _ = self.ok(components.main, [scene, '--tree', '--object=---UI---'])
        self.assertTrue(out.startswith('- ---UI---'), out)
        code, _, err = run(particles.main, [scene, '--object', '---UI---'])
        self.assertEqual(code, 1)                                         # tìm thấy object, không có hệ hạt
        self.assertIn('không có ParticleSystem nào dưới "---UI---"', err)
        # lỗi tham số: tiếng Việt, exit 2, có gợi ý '--'
        code, _, err = run(world.main, [scene])
        self.assertEqual(code, 2)
        self.assertIn('thiếu tham số: object', err)
        self.assertIn('đặt tên sau "--"', err)
        code, _, err = run(components.main, [scene, '--colours'])         # gõ sai option vẫn báo lỗi
        self.assertEqual(code, 2)
        self.assertIn('tham số không nhận ra: --colours', err)
        code, _, err = run(components.main, [scene, '--object'])
        self.assertEqual(code, 2)
        self.assertIn('tham số --object cần một giá trị', err)


VI_SCENE = """%YAML 1.1
%TAG !u! tag:unity3d.com,2011:
--- !u!1 &1
GameObject:
  m_Component:
  - component: {fileID: 2}
  m_Layer: 5
  m_Name: Nút Bắt đầu
  m_IsActive: 1
--- !u!4 &2
Transform:
  m_GameObject: {fileID: 1}
  m_LocalRotation: {x: 0, y: 0, z: 0, w: 1}
  m_LocalPosition: {x: 1, y: 2, z: 3}
  m_LocalScale: {x: 1, y: 1, z: 1}
  m_Children: []
  m_Father: {fileID: 0}
"""


def _go(fid, name, tr, layer=0):
    return (f'--- !u!1 &{fid}\nGameObject:\n  m_Component:\n  - component: {{fileID: {tr}}}\n  m_Layer: {layer}\n'
            f'  m_Name: {name}\n  m_IsActive: 1\n')


def _tr(fid, go, pos=(0, 0, 0), rot=(0, 0, 0, 1), scale=(1, 1, 1), children=(), father=0):
    kids = ''.join(f'\n  - {{fileID: {c}}}' for c in children) if children else ' []'
    return (f'--- !u!4 &{fid}\nTransform:\n  m_GameObject: {{fileID: {go}}}\n'
            f'  m_LocalRotation: {{x: {rot[0]}, y: {rot[1]}, z: {rot[2]}, w: {rot[3]}}}\n'
            f'  m_LocalPosition: {{x: {pos[0]}, y: {pos[1]}, z: {pos[2]}}}\n'
            f'  m_LocalScale: {{x: {scale[0]}, y: {scale[1]}, z: {scale[2]}}}\n'
            f'  m_Children:{kids}\n  m_Father: {{fileID: {father}}}\n')


_HEAD = '%YAML 1.1\n%TAG !u! tag:unity3d.com,2011:\n'
MIRROR_SCENE = (_HEAD + _go(1, 'Mirrored Parent', 2) + _tr(2, 1, scale=(-1, 1, 1), children=(4, 6))
                + _go(3, 'Child', 4) + _tr(4, 3, pos=(1, 0, 0), rot=(0, 0.70710677, 0, 0.70710677), father=2)
                + _go(5, 'Flat Child', 6) + _tr(6, 5, pos=(0, 1, 0), father=2))
DASH_SCENE = (_HEAD + _go(1, '---UI---', 2) + _tr(2, 1, children=(4,))
              + _go(3, 'Panel', 4) + _tr(4, 3, pos=(0, 2, 0), father=2)
              + _go(5, '----------Manager----------', 6) + _tr(6, 5))


class TestUtf8Stdout(TempCase):
    """claim uyaml.py:82 / ucolors.py:33: tên tiếng Việt làm crash khi stdout là pipe và chạy với -I."""

    def test_vietnamese_name_through_pipe(self):
        scene = os.path.join(self.tmp, 'Assets', 'Màn chơi.unity')
        write(scene, VI_SCENE)
        u2c = os.path.join(TOOL_ROOT, 'u2c.py')
        for cmd in (['components', scene, '--tree'], ['world', scene, 'Nút Bắt đầu']):
            p = subprocess.run([sys.executable, '-B', '-I', u2c] + cmd, capture_output=True, timeout=120)
            self.assertEqual(p.returncode, 0, p.stderr.decode('utf-8', 'replace'))
            self.assertIn('Nút Bắt đầu', p.stdout.decode('utf-8'))


# ======================================================================== components

class TestComponents(ProjectCase):
    def test_listing_with_stripped_objects(self):
        out, err = self.ok(components.main, [self.main_scene])
        self.assertIn('OuterA/InnerBox | MonoBehaviour | Spinner', out)
        self.assertIn('OuterA/InnerBox | BoxCollider |  [thêm trong instance]', out)
        self.assertIn('OuterA | MonoBehaviour | LocalThing', out)
        self.assertIn('(file) | RenderSettings |', out)
        self.assertIn('prefab instance đã mở 2', err)

    def test_fields_with_override_mark(self):
        out, _ = self.ok(components.main, [self.main_scene, 'Spinner'])
        self.assertIn('speed: 7.5  # (override)', out)
        self.assertIn('# Assets/Scripts/Spinner.cs', out)
        self.assertNotIn('m_ObjectHideFlags', out)

    def test_unknown_class(self):
        code, _, err = run(components.main, [self.main_scene, 'DOTweenAnimation'])
        self.assertEqual(code, 2)
        self.assertIn('Có: BoxCollider, LocalThing, Spinner', err)

    def test_tree_uses_quaternion(self):
        out, _ = self.ok(components.main, [self.main_scene, '--tree'])
        self.assertIn('- Ground pos=(10, 0, 0) euler=(0, 90, 0) scale=(2, 2, 2)', out)
        self.assertIn('- OuterA [prefab Outer.prefab]', out)
        self.assertIn('[prefab giữ chỗ: nguồn là model (FBX...)]', out)

    def test_object_filter(self):
        out, _ = self.ok(components.main, [self.main_scene, '--tree', '--object', 'OuterA'])
        lines = out.strip().splitlines()
        self.assertTrue(lines[0].startswith('- OuterA'))
        self.assertNotIn('Ground', out)

    def test_colors(self):
        out, _ = self.ok(components.main, [self.lights, '--colors'])
        self.assertIn('Canvas/Panel | Image | m_Color | (0.5, 0.25, 1, 0.5) | ×255 (128, 64, 255, 128) #8040FF80', out)
        sun = next(l for l in out.splitlines() if l.startswith('Sun | Light'))
        self.assertRegex(sun, r'bình phương -> \(255, 234, 1(79|80)\)')      # §5.6: (255, 234, 180) ±1
        self.assertIn('Rig/Main Camera | Camera | m_BackGroundColor', out)

    def test_local_reference_annotation(self):
        out, _ = self.ok(components.main, [self.lights, 'RenderSettings'])
        self.assertIn('m_Sun: {fileID: 500}  # -> Sun (GameObject)', out)
        self.assertIn('<built-in material Default-Skybox>', out)

    def test_sprite_sub_asset_and_builtin_names(self):
        g = 'a4000000000000000000000000000009'
        tex = os.path.join(self.root, 'Assets', 'Textures', 'atlas.png')
        write(tex + '.meta', f'fileFormatVersion: 2\nguid: {g}\nTextureImporter:\n  internalIDToNameTable: []\n'
                             '  spriteMode: 2\n  spriteSheet:\n    sprites:\n    - serializedVersion: 2\n'
                             '      name: btn_play\n      internalID: -1208965484\n    - name: btn_x\n'
                             '      internalID: 294445339\n')
        idx = guid_index.load(self.root)
        self.assertEqual(_common.ref_label({'fileID': '-1208965484', 'guid': g, 'type': 3}, idx),
                         'Assets/Textures/atlas.png [btn_play]')
        self.assertEqual(_common.ref_label({'fileID': '21300000', 'guid': g, 'type': 3}, idx),
                         'Assets/Textures/atlas.png')
        self.assertEqual(_common.ref_label({'fileID': '10905', 'guid': '0000000000000000f000000000000000'}, idx),
                         '<built-in sprite UISprite>')
        self.assertEqual(_common.shader_name_of(idx, {'fileID': '108', 'guid': '0000000000000000f000000000000000'}),
                         'Skybox/Panoramic')

    def test_missing_script_tallied(self):
        scene = os.path.join(self.root, 'Assets', 'Scenes', 'Missing Script.unity')
        two = '  - component: {fileID: 2}\n  - component: {fileID: 3}\n'
        write(scene, VI_SCENE.replace('  - component: {fileID: 2}\n', two)
              + '--- !u!114 &3\nMonoBehaviour:\n  m_GameObject: {fileID: 1}\n  m_Enabled: 1\n'
                '  m_Script: {fileID: 11500000, guid: f0000000000000000000000000000099, type: 3}\n  speed: 2\n')
        out, err = self.ok(components.main, [scene])
        self.assertIn('Nút Bắt đầu | MonoBehaviour | <thiếu script guid f0000000000000000000000000000099>', out)
        self.assertIn('MonoBehaviour thiếu script', err)

    def test_scriptable_object_asset(self):
        out, _ = self.ok(components.main, [os.path.join(self.root, 'Assets', 'Data', 'Config.asset'), '--fields'])
        self.assertIn('(file) | MonoBehaviour | Spinner', out)
        self.assertIn('levelTime: 45', out)
        self.assertIn('Assets/Textures/brick.png', out)

    def test_colors_gradient_color32_lists(self):
        # INS-2: gradient 4 góc của TMP (bật); INS-3: Color32, list màu, Gradient của LineRenderer / script
        scene = os.path.join(self.root, 'Assets', 'Scenes', 'Colors.unity')
        put(os.path.join(FIX, 'Colors.unity'), scene, 'e0000000000000000000000000000077')
        out, err = self.ok(components.main, [scene, '--colors'])
        self.assertIn('| m_fontColorGradient.topLeft | (1, 0.8, 0, 1) | ×255 (255, 204, 0, 255) #FFCC00FF', out)
        self.assertIn('| m_fontColorGradient.bottomRight | (0.6, 0.2, 0, 1) | ×255 (153, 51, 0, 255) #993300FF', out)
        self.assertIn('màu mỗi góc = m_fontColor × góc gradient', out)
        self.assertIn('(TMP: màu chữ là m_fontColor × m_fontColorGradient)', out)
        self.assertIn('| m_fontColorGradientPreset | -> ', out)
        self.assertIn('TMP dùng preset gradient', err)
        self.assertNotIn('0.11, 0.22, 0.33', out)                       # gradient TẮT: không in
        self.assertIn('| m_outlineColor | (0, 0, 0, 1) | ×255 (0, 0, 0, 255) #000000FF  (Color32)', out)
        self.assertNotIn('m_fontColor32', out)                           # bản sao của m_fontColor
        self.assertIn('| palette[1] | (0, 1, 0, 1) | ×255 (0, 255, 0, 255) #00FF00FF', out)
        self.assertIn('| levels[0].bg | (0, 0, 1, 1)', out)
        self.assertIn('| fade | gradient rgb[0:#FFFFFF 1:#000000] a[0:1 1:0]', out)
        self.assertIn('Smoke | LineRenderer | m_Parameters.colorGradient | gradient rgb[0:#FF8000 0.5:#333333] a[0:1 1:0]',
                      out)
        self.assertIn('Smoke | LineRenderer | m_Parameters.colorGradient.key1 (màu t=0.5) | (0.2, 0.2, 0.2) | '
                      '×255 (51, 51, 51) #333333', out)
        self.assertIn('Label 3D | TextMesh | m_Color | (0.0549, 0.0549, 0.0549, 1) | ×255 (14, 14, 14, 255) #0E0E0EFF  '
                      '(Color32)', out)
        self.assertIn('giá trị giống màu không đọc được (bỏ qua): 1 (vd: Title/Plain Text broken)', err)
        # list dài: in MAX_COLOR_LIST phần tử, phần còn lại đếm vào tally
        tally = cli.Tally()
        found = components.find_colors({'pal': [{'r': 0, 'g': 0, 'b': 0, 'a': 1}] * 70}, tally=tally)
        self.assertEqual(len(found), components.MAX_COLOR_LIST)
        self.assertEqual(tally.counts[f'phần tử list có màu không in (vượt {components.MAX_COLOR_LIST})'],
                         70 - components.MAX_COLOR_LIST)

    def test_exit_codes_nothing_found(self):
        # INS-11: đầu vào đúng nhưng không có gì -> 1; --tree đã in cây -> 0; đầu vào sai -> 2
        scene = os.path.join(self.root, 'Assets', 'Scenes', 'Plain.unity')
        write(scene, VI_SCENE)
        code, _, err = run(components.main, [scene, '--colors'])
        self.assertEqual(code, 1)
        self.assertIn('không có màu nào', err)
        code, out, _ = run(components.main, [scene, '--tree', '--colors'])
        self.assertEqual(code, 0)
        self.assertIn('- Nút Bắt đầu', out)
        code, _, err = run(particles.main, [scene])
        self.assertEqual(code, 1)
        empty = os.path.join(self.tmp, 'no materials here')
        os.makedirs(empty)
        code, _, err = run(materials.main, [empty])
        self.assertEqual(code, 1)
        self.assertIn('không có file .mat nào', err)
        code, _, _ = run(components.main, [scene, '--object', 'Không có'])
        self.assertEqual(code, 2)


# ======================================================================== project-scan

class TestProjectScan(ProjectCase):
    def test_select_quality(self):
        qs = {'m_CurrentQuality': '0', 'm_QualitySettings': [{'name': 'Low'}, {'name': 'High'}],
              'm_PerPlatformDefaultQuality': {'Android': '1'}}
        self.assertEqual(project_scan.select_quality(qs, 'unity-project')[0], 1)
        self.assertEqual(project_scan.select_quality(qs, 'assetripper-export')[0], 0)
        qs['m_PerPlatformDefaultQuality'] = {'Android': '5'}
        idx, _, why = project_scan.select_quality(qs, 'unity-project')
        self.assertEqual(idx, 0)
        self.assertIn('ngoài phạm vi', why)

    def test_project_pipeline_and_scene(self):
        out, err = self.ok(project_scan.main, [self.root])
        self.assertIn('loại: unity-project', out)
        self.assertIn('color space: Linear', out)
        self.assertIn('mức dùng: 1 "High" (project: m_PerPlatformDefaultQuality.Android)', out)
        self.assertIn('pipeline: URP/SRP — Assets/Settings/URP-High.asset (nguồn: QualitySettings mức 1)', out)
        self.assertIn('URP asset: HDR 1, MSAA 4', out)
        self.assertIn('m_RenderingMode Forward+ (2) -> keyword _FORWARD_PLUS', out)
        self.assertIn('feature: Outline', out)
        self.assertIn('Assets/Scenes/Missing.unity  (KHÔNG có file)', out)
        self.assertIn('URP 14.0.0', out)
        # scene lấy từ luna.json
        self.assertIn('(scene lấy từ luna.json: Assets/Scenes/Lights.unity)', out)
        self.assertIn('ambient: Flat (Color) (m_AmbientMode 3)', out)
        self.assertIn('fog: BẬT (m_Fog 1), mode Exponential (2)', out)
        self.assertIn('fogAtten 4', out)
        self.assertIn('bóng: Soft (m_Shadows.m_Type 2), m_Strength 0.8', out)
        self.assertIn('Baked', out)
        self.assertIn('URP camera data: m_RenderPostProcessing 0, m_RenderShadows 1', out)
        self.assertIn('mọi camera m_RenderPostProcessing 0', out)
        self.assertIn('m_Sun: Sun', out)
        self.assertIn('scene trong build không có file', err)

    def test_export_uses_current_quality(self):
        exp, proj = make_export(self.tmp)
        out, _ = self.ok(project_scan.main, [exp, 'Lights'])
        self.assertIn('loại: assetripper-export', out)
        self.assertIn('mức dùng: 0 "Low" (export: m_CurrentQuality)', out)
        self.assertIn('pipeline: URP/SRP — Assets/Settings/URP-Gfx.asset (nguồn: GraphicsSettings.m_CustomRenderPipeline)',
                      out)
        self.assertIn('ĐÃ MỞ BẰNG UNITY', out)            # ProjectVersion có m_EditorVersionWithRevision
        self.assertIn('backend (AuxiliaryFiles/__Generated.dll): IL2CPP', out)
        self.assertIn('AssetRipper Version: 2.0.0.0', out)

    def test_closure_counts(self):
        out, _ = self.ok(project_scan.main, [self.root, 'Assets/Scenes/FxScene.unity', '--deps'])
        self.assertIn('Closure tham chiếu từ scene', out)
        self.assertIn('.prefab 1', out)
        self.assertIn('.mat 2', out)
        self.assertIn('Assets/FX/Fx.prefab', out)
        self.assertIn('shader của vật liệu', out)

    def test_camera_renderer_index_and_luna_modules(self):
        settings = os.path.join(self.root, 'Assets', 'Settings')
        put(os.path.join(FIX, 'URP-Renderer.asset'), os.path.join(settings, 'URP-Toon-Renderer.asset'),
            'd1000000000000000000000000000004')
        high = os.path.join(settings, 'URP-High.asset')
        with open(high, encoding='utf-8') as fh:
            text = fh.read()
        write(high, text.replace('  m_DefaultRendererIndex: 0',
                                 '  - {fileID: 11400000, guid: d1000000000000000000000000000004, type: 2}\n'
                                 '  m_DefaultRendererIndex: 0'))
        with open(self.lights, encoding='utf-8') as fh:
            text = fh.read()
        write(self.lights, text.replace('m_RendererIndex: -1', 'm_RendererIndex: 1'))
        write(os.path.join(self.root, 'luna.json'),
              '{"creativeName": "Ply 1", "unity": {"scenes": ["Assets/Scenes/Lights.unity"], "unusedModules": ['
              '{"name": "physics3d", "excluded": true, "forceIncluded": false},'
              '{"name": "particle-system", "excluded": false, "forceIncluded": true}]}}')
        out, _ = self.ok(project_scan.main, [self.root])
        self.assertIn('camera dùng renderer [1] khác mặc định [0] (§5.1):', out)
        self.assertIn('renderer [1]: Assets/Settings/URP-Toon-Renderer.asset', out)
        self.assertIn('unusedModules: bị bỏ khỏi bản build: physics3d', out)

    def test_hdr_ambient_squared_value(self):
        # INS-12: ambient HDR (> 1): in cả bình phương dạng số thực, tách màu × hệ số skyIllum (§5.6)
        with open(self.lights, encoding='utf-8') as fh:
            text = fh.read()
        hdr = os.path.join(self.root, 'Assets', 'Scenes', 'Hdr.unity')
        write(hdr, text.replace('m_AmbientSkyColor: {r: 0.4, g: 0.4, b: 0.4, a: 1}',
                                'm_AmbientSkyColor: {r: 1.3977, g: 1.3977, b: 0.6988, a: 1}'))
        out, _ = self.ok(project_scan.main, [self.root, 'Assets/Scenes/Hdr.unity'])
        sky = next(l for l in out.splitlines() if 'm_AmbientSkyColor' in l)
        self.assertIn('(HDR > 1, ×255 bị kẹp)', sky)
        self.assertIn('bình phương (1.9536, 1.9536, 0.4883) > 1: = màu ×255 (255, 255, 64) × 1.9536, '
                      'nhân 1.9536 vào skyIllum', sky)
        ground = next(l for l in out.splitlines() if 'm_AmbientGroundColor' in l)
        self.assertNotIn('skyIllum', ground)

    def test_bad_inputs(self):
        code, _, err = run(project_scan.main, [os.path.join(self.tmp, 'nothing here')])
        self.assertEqual(code, 2)
        code, _, err = run(project_scan.main, [self.root, 'NoSuchScene'])
        self.assertEqual(code, 2)
        self.assertIn('không tìm thấy scene', err)


# ======================================================================== mat-info

class TestMatInfo(ProjectCase):
    def test_urp_material_from_package_cache(self):
        out, _ = self.ok(materials.main, [os.path.join(self.root, 'Assets', 'Materials', 'Wall.mat')])
        self.assertIn('shader: Universal Render Pipeline/Lit  [Library/PackageCache/', out)
        self.assertIn('* _BaseColor             (0.66, 0.109, 0.152, 1)  ×255 (168, 28, 39, 255)', out)
        self.assertIn('_OldTint', out)
        self.assertIn('(shader không khai báo)', out)
        self.assertIn('HDR>1', out)
        self.assertIn('* _BaseMap               Assets/Textures/brick.png  tiling (2, 3) offset (0.5, 0)', out)
        self.assertIn('texture trống: _BumpMap', out)
        self.assertIn('keywords: _EMISSION', out)
        self.assertIn('_OLD_KEYWORD', out)
        self.assertIn('_LegacyGloss=0.1?', out)

    def test_package_guid_without_library(self):
        shutil.rmtree(os.path.join(self.root, 'Library'))
        guid_index.clear_cache()
        out, _ = self.ok(materials.main, [self.root, 'wall'])
        self.assertIn('shader: Universal Render Pipeline/Lit  [package (guid đã biết', out)
        self.assertIn('* _BaseColor', out)

    def test_builtin_particle_and_shader_graph(self):
        out, _ = self.ok(materials.main, [os.path.join(self.root, 'Assets', 'Materials')])
        self.assertIn('shader: Legacy Shaders/Particles/Alpha Blended  [built-in]', out)
        self.assertIn('* _TintColor             (0.5, 0.5, 0.5, 0.5)', out)   # built-in particle legacy: _TintColor
        self.assertIn('shader: Shader Graphs/Toon', out)
        self.assertIn('* _Tint', out)                      # isMainColor của Shader Graph
        self.assertIn('_BaseColor             (1, 1, 1, 1)  ×255 (255, 255, 255, 255)  (shader không khai báo)', out)

    def test_infinity_and_skybox_main_color(self):
        mat = os.path.join(self.root, 'Assets', 'Materials', 'Odd.mat')
        write(mat, '%YAML 1.1\n%TAG !u! tag:unity3d.com,2011:\n--- !u!21 &2100000\nMaterial:\n  m_Name: Odd\n'
                   '  m_Shader: {fileID: 108, guid: 0000000000000000f000000000000000, type: 0}\n'
                   '  m_SavedProperties:\n    serializedVersion: 3\n    m_TexEnvs: []\n    m_Floats: []\n'
                   '    m_Colors:\n    - _CameraFadeParams: {r: 0, g: Infinity, b: 0, a: 0}\n'
                   '    - _Color: {r: 1, g: 1, b: 1, a: 1}\n    - _Tint: {r: 1, g: 0.835, b: 0.835, a: 1}\n')
        out, err = self.ok(materials.main, [mat])
        self.assertIn('shader: Skybox/Panoramic  [built-in]', out)
        self.assertIn('(0, inf, 0, 0)  ×255 (0, 255, 0, 0)  không hữu hạn', out)
        self.assertIn('* _Tint', out)
        self.assertIn('property màu có Infinity/NaN', err)

    def test_read_shadergraph(self):
        props = materials.read_shadergraph(os.path.join(FIX, 'Toon.shadergraph'))
        self.assertEqual([(p.name, p.attributes) for p in props], [('_Color', []), ('_Tint', ['MainColor'])])

    def test_nothing_found(self):
        code, _, err = run(materials.main, [self.root, 'zzz'])
        self.assertEqual(code, 2)
        self.assertIn('không có file .mat nào', err)

    def write_mat(self, name, shader_fid, floats=(), colors=(), keywords=''):
        mat = os.path.join(self.root, 'Assets', 'Materials', name + '.mat')
        fl = ''.join(f'    - {k}: {v}\n' for k, v in floats) or '    m_Floats: []\n'
        cl = ''.join(f'    - {k}: {{r: {c[0]}, g: {c[1]}, b: {c[2]}, a: {c[3]}}}\n' for k, c in colors)
        write(mat, '%YAML 1.1\n%TAG !u! tag:unity3d.com,2011:\n--- !u!21 &2100000\nMaterial:\n'
                   f'  m_Name: {name}\n'
                   f'  m_Shader: {{fileID: {shader_fid}, guid: 0000000000000000f000000000000000, type: 0}}\n'
                   f'  m_ShaderKeywords: {keywords}\n'
                   '  m_SavedProperties:\n    serializedVersion: 3\n'
                   '    m_TexEnvs:\n    - _MainTex:\n        m_Texture: {fileID: 0}\n        m_Scale: {x: 1, y: 1}\n'
                   '        m_Offset: {x: 0, y: 0}\n'
                   + ('    m_Floats:\n' + fl if floats else fl)
                   + ('    m_Colors:\n' + cl if colors else '    m_Colors: []\n'))
        return mat

    def test_standard_transparent_modes(self):
        # INS-4: Standard Transparent (_Mode 3, 1/10, premultiplied) cũng là alpha blending, không phải opaque
        mat = self.write_mat('Glass', 46, [('_Mode', 3), ('_SrcBlend', 1), ('_DstBlend', 10), ('_ZWrite', 0)],
                             [('_Color', (0.8, 0.8, 0.8, 1))], '_ALPHAPREMULTIPLY_ON')
        out, _ = self.ok(materials.main, [mat])
        self.assertIn('ghi chú: transparent (premultiplied, §5.5)', out)
        mat = self.write_mat('Fade', 46, [('_Mode', 2), ('_SrcBlend', 5), ('_DstBlend', 10), ('_ZWrite', 0)],
                             [('_Color', (1, 1, 1, 0.5))], '_ALPHABLEND_ON')
        out, _ = self.ok(materials.main, [mat])
        self.assertIn('ghi chú: transparent (§5.5)', out)
        self.assertNotIn('premultiplied', out)
        mat = self.write_mat('Keyword Only', 46, [('_Mode', 3)], [('_Color', (1, 1, 1, 1))])   # chỉ có _Mode
        out, _ = self.ok(materials.main, [mat])
        self.assertIn('transparent (premultiplied, §5.5)', out)
        mat = self.write_mat('Solid', 46, [('_Mode', 0), ('_SrcBlend', 1), ('_DstBlend', 0)], [('_Color', (1, 1, 1, 1))])
        out, _ = self.ok(materials.main, [mat])
        self.assertNotIn('transparent', out)

    def test_builtin_shader_without_color(self):
        # INS-5: Unlit/Texture không có property màu: _Color còn sót không phải màu chính (§5.5 mainColor trắng)
        mat = self.write_mat('Leftover', 10752, [('_Glossiness', 0.5)], [('_Color', (0.4, 0.2, 0.2, 1))])
        out, _ = self.ok(materials.main, [mat])
        self.assertIn('shader: Unlit/Texture  [built-in]', out)
        self.assertNotIn('* _Color', out)
        self.assertIn('_Color                 (0.4, 0.2, 0.2, 1)  ×255 (102, 51, 51, 255)  (shader không khai báo)', out)
        self.assertIn('màu chính: không có (shader built-in không có property màu: mainColor trắng; '
                      '_Color là giá trị cũ)', out)
        self.assertIn('* _MainTex', out)
        self.assertIn('_Glossiness=0.5?', out)
        # Unlit/Transparent: trộn cố định trong shader, không suy từ _SrcBlend/_DstBlend còn sót
        mat = self.write_mat('Broom', 10750, [('_SrcBlend', 1), ('_DstBlend', 0), ('_Mode', 0)],
                             [('_Color', (1, 1, 1, 1))])
        out, _ = self.ok(materials.main, [mat])
        self.assertIn('ghi chú: transparent (§5.5) (cố định trong shader built-in)', out)
        self.assertNotIn('* _Color', out)
        mat = self.write_mat('Cut', 10751, [('_Cutoff', 0.3)], [])
        out, _ = self.ok(materials.main, [mat])
        self.assertIn('cutout alphaThreshold = _Cutoff 0.3 (cố định trong shader built-in)', out)
        self.assertIn('_Cutoff=0.3', out)
        self.assertNotIn('_Cutoff=0.3?', out)
        # Unlit/Color có màu: vẫn là màu chính
        mat = self.write_mat('Flat', 10755, [], [('_Color', (0.1, 0.2, 0.3, 1))])
        out, _ = self.ok(materials.main, [mat])
        self.assertIn('* _Color', out)


# ======================================================================== particle-info

class TestParticleInfo(ProjectCase):
    def test_prefab_summary(self):
        out, err = self.ok(particles.main, [os.path.join(self.root, 'Assets', 'FX', 'Fx.prefab')])
        root, spark = out.split('\n\n')
        self.assertIn('simulation space World (moveWithTransform 1)', root)
        self.assertIn('simulation space Local (moveWithTransform 0)', spark)
        self.assertIn('start lifetime 1..2', root)
        self.assertIn('rotation 1.5708 (90°)', root)
        self.assertIn('shape: Cone (4), radius 0.5', root)
        self.assertIn('rotation (Euler Unity) (90, 0, 0)', root)
        self.assertIn('burst [t=0 n=30', root)
        self.assertIn('sub emitters: Death -> FxRoot/Spark', root)
        self.assertIn('trail: mode PerParticle', root)
        self.assertIn('renderer: Stretch (1)', root)
        self.assertIn('[0] Assets/Materials/Wall.mat, [1 trail] Assets/Materials/Glow.mat', root)
        self.assertIn('color over lifetime: gradient rgb[0:#FFFFFF 1:#FF0000] a[0:1 1:0]', root)
        self.assertIn('ParticleSystem không có renderer', err)

    def test_scene_with_instance_and_stripped_parent(self):
        out, _ = self.ok(particles.main, [os.path.join(self.root, 'Assets', 'Scenes', 'FxScene.unity')])
        self.assertIn('== Boom\n', out)
        self.assertIn('duration 2.5', out)                 # override của instance
        self.assertIn('== Boom/Local Child', out)
        self.assertIn('simulation space Custom (-> Boom/Local Child (Transform)) (moveWithTransform 2)', out)
        self.assertIn('sub emitters: Death -> Boom/Spark', out)

    def test_object_filter_and_none(self):
        out, _ = self.ok(particles.main, [os.path.join(self.root, 'Assets', 'FX', 'Fx.prefab'), '--object', 'Spark'])
        self.assertEqual(out.count('== '), 1)
        code, _, err = run(particles.main, [self.main_scene])
        self.assertEqual(code, 1)                   # INS-11: file đúng, không có hệ hạt -> 1 (2 chỉ cho đầu vào sai)
        self.assertIn('không có ParticleSystem nào', err)
        code, _, err = run(particles.main, [self.main_scene, '--object', 'Không có'])
        self.assertEqual(code, 2)
        self.assertIn('không tìm thấy GameObject', err)


# ======================================================================== strings

class TestStrings(TempCase):
    def setUp(self):
        super().setUp()
        self.path = os.path.join(self.tmp, 'global-metadata.dat')
        filler = b'Alpha' * 120                          # đoạn ASCII > 400 ký tự liền nhau
        self.ascii_off = 16 + len(filler)
        u16 = ('x' * 300 + 'Resources/Level_05' + 'y' * 300).encode('utf-16le')
        self.u16_off = None
        data = b'\xaf\x1b\xb1\xfa' + b'\x00' * 12 + filler + b'Mat_Base/{0}' + filler + b'\x00\x01\x02'
        self.u16_off = len(data) + 2 * 300
        data += u16 + b'\x00\x00' + b'mat_lower' + b'\x00'
        with open(self.path, 'wb') as fh:
            fh.write(data)

    def test_hits_inside_long_runs(self):
        code, out, err = run(strings.main, [self.path, 'Mat_', r'Resources/Level_\d+'])
        self.assertEqual(code, 0, err)
        self.assertIn(f'A 0x{self.ascii_off:08x}  …', out)
        self.assertIn('Alpha«Mat_»Base/{0}Alph', out)
        self.assertIn(f'U 0x{self.u16_off:08x}  …', out)
        self.assertIn('«Resources/Level_05»', out)
        self.assertNotIn('mat_lower', out)

    def test_options(self):
        code, out, _ = run(strings.main, [self.path, 'mat_', '-i', '--ascii', '--context', '3'])
        self.assertEqual(code, 0)
        self.assertEqual(out.count('\nA ') + out.startswith('A '), 2)
        self.assertIn('pha«Mat_»Bas', out)
        self.assertIn('«mat_»low', out)
        code, out, err = run(strings.main, [self.path, 'Alpha', '--ascii', '--max', '2'])
        self.assertEqual(code, 0)
        self.assertEqual(len(out.strip().splitlines()), 2)
        self.assertIn('hit không in (vượt --max 2)', err)
        code, out, _ = run(strings.main, [self.path, 'Mat_', '--utf16'])
        self.assertEqual(code, 1)

    def test_no_hit_and_errors(self):
        code, _, err = run(strings.main, [self.path, 'NotThere'])
        self.assertEqual(code, 1)
        self.assertIn('Không có hit nào', err)
        code, _, err = run(strings.main, [self.path, '('])
        self.assertEqual(code, 2)
        self.assertIn('mẫu không hợp lệ', err)
        code, _, err = run(strings.main, [os.path.join(self.tmp, 'missing.dat'), 'x'])
        self.assertEqual(code, 2)

    def test_entry_inside_zip(self):
        apk = os.path.join(self.tmp, 'game build.apk')
        with zipfile.ZipFile(apk, 'w') as zf:
            with open(self.path, 'rb') as fh:
                zf.writestr('assets/bin/Data/Managed/Metadata/global-metadata.dat', fh.read())
        code, out, _ = run(strings.main, [apk, 'Mat_', '--entry', 'assets/bin/Data/Managed/Metadata/global-metadata.dat'])
        self.assertEqual(code, 0)
        self.assertIn('«Mat_»', out)
        code, _, err = run(strings.main, [apk, 'Mat_', '--entry', 'global-metadata.dat'])
        self.assertEqual(code, 2)
        self.assertIn('assets/bin/Data/Managed/Metadata/global-metadata.dat', err)

    def test_hit_next_to_utf8_and_anchors(self):
        # INS-1: chuỗi IL2CPP nằm liền nhau; hit ASCII sát chuỗi UTF-8 (tiếng Việt / CJK) không được mất, và
        # ^ / $ khớp đầu / cuối từng đoạn chuỗi (như tool cũ u16.py), không phải đầu / cuối file
        path = os.path.join(self.tmp, 'utf8 neighbours.dat')
        data = (b'\xaf\x1b\xb1\xfa' + b'\x00' * 12 + b'LoadMat_Base/Red' + 'Chơi ngay'.encode() + b'\x00'
                + b'Resources/Level_05' + '中'.encode() + b'\x00'
                + b'EarlyLevelWinMoveThresholdCh' + 'ưa đăng'.encode() + b'\x00'
                + b'\x00\x01Resources/Level_01\x00\x02Resources/Level_02\x00' + b'see https://cdn.demo.com/a\x84\x00')
        with open(path, 'wb') as fh:
            fh.write(data)
        code, out, err = run(strings.main, [path, r'Resources/\w+', '--ascii'])
        self.assertEqual(code, 0, err)
        self.assertIn(f'A 0x{data.index(b"Resources/Level_05"):08x}  «Resources/Level_05»', out)
        self.assertEqual(out.count('«Resources/Level_0'), 3)
        code, out, _ = run(strings.main, [path, r'EarlyLevelWinMove\w+', r'Mat_\S+', r'https?://\S+', '--ascii'])
        self.assertEqual(code, 0)
        self.assertIn('«EarlyLevelWinMoveThresholdCh»', out)
        self.assertIn('Load«Mat_Base/RedCh»', out)
        self.assertIn('see «https://cdn.demo.com/a»', out)
        code, out, _ = run(strings.main, [path, r'^Resources/\w+$', '--ascii'])
        self.assertEqual(code, 0)
        hits = [line for line in out.splitlines() if line.startswith('A ')]
        self.assertEqual(len(hits), 3)                     # Level_05 (trước '中'), Level_01, Level_02
        self.assertIn(f'A 0x{data.index(b"Resources/Level_01"):08x}  «Resources/Level_01»', out)


# ======================================================================== detect-input.sh / merge-splits.sh

SH = shutil.which('sh')
UNZIP = shutil.which('unzip')


def _zip(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def make_inputs(out):
    """APK / XAPK / AAB / OBB / thư mục giả (tên có dấu cách) để thử hai script sh."""
    def w(name, data):
        p = os.path.join(out, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as fh:
            fh.write(data if isinstance(data, bytes) else data.encode('utf-8'))
    ufs = b'UnityFS\x00\x00\x00\x00\x08' + b'5.x.x\x00' + b'2022.3.21f1\x00' + b'\x00' * 40
    ggm = b'\x00' * 48 + b'6000.0.58f1\x00' + b'\x00' * 40
    good = bytes.fromhex('af1bb1fa1f000000') + b'\x00' * 8
    bad = bytes.fromhex('deadbeef1f000000') + b'\x00' * 8
    il2cpp = {'AndroidManifest.xml': 'UnityPlayerActivity', 'lib/arm64-v8a/libunity.so': 'x',
              'lib/arm64-v8a/libil2cpp.so': 'x', 'assets/bin/Data/data.unity3d': ufs,
              'assets/bin/Data/Managed/Metadata/global-metadata.dat': good}
    w('My Game IL2CPP.apk', _zip(il2cpp))
    w('encrypted meta.apk', _zip(dict(il2cpp, **{'assets/bin/Data/Managed/Metadata/global-metadata.dat': bad})))
    w('ad sdk nested.apk', _zip(dict(il2cpp, **{'assets/sdk/helper.apk': 'x'})))
    w('mono asmdef only.apk', _zip({'AndroidManifest.xml': 'x', 'lib/arm64-v8a/libunity.so': 'x',
                                    'lib/arm64-v8a/libmonobdwgc-2.0.so': 'x', 'assets/bin/Data/globalgamemanagers': ggm,
                                    'assets/bin/Data/Managed/Game.Runtime.dll': 'MZ'}))
    base = {'AndroidManifest.xml': 'requiredSplitTypes', 'assets/bin/Data/globalgamemanagers': ggm,
            'assets/bin/Data/Managed/Metadata/global-metadata.dat': good, 'assets/bin/Data/level0': 'x'}
    abi = {'AndroidManifest.xml': 'x', 'lib/arm64-v8a/libunity.so': 'x', 'lib/arm64-v8a/libil2cpp.so': 'x'}
    obb = {'assets/bin/Data/level1': 'x', 'assets/bin/Data/sharedassets1.assets': 'x',
           'assets/bin/Data/unity_obb_guid': 'x'}
    w('base of split.apk', _zip(base))
    w('main 12 com.demo.obb', _zip(obb))
    w('flat set.xapk', _zip({'manifest.json': '{"package_name":"com.demo"}', 'com.demo.apk': _zip(base),
                             'config.arm64_v8a.apk': _zip(abi), 'Android/obb/com.demo/main.12.com.demo.obb': _zip(obb)}))
    w('play bundle.aab', _zip({'BundleConfig.pb': 'x', 'base/manifest/AndroidManifest.xml': 'x',
                               'base/lib/arm64-v8a/libunity.so': 'x', 'base/lib/arm64-v8a/libil2cpp.so': 'x',
                               'base/assets/bin/Data/globalgamemanagers': ggm,
                               'base/assets/bin/Data/Managed/Metadata/global-metadata.dat': good,
                               'UnityDataAssetPack/manifest/AndroidManifest.xml': 'x',
                               'UnityDataAssetPack/assets/bin/Data/level1': 'x'}))
    aa = {'assets/aa/settings.json': '{"m_AddressablesVersion": "1.22.3", "m_InitializationObjects": '
                                     '[{"m_ObjectType": "PlayAssetDeliveryInitialization"}], '
                                     '"m_CatalogLocations": [{"m_InternalId": "https://cdn.demo.com/catalog_1.hash"}]}',
          'assets/aa/catalog.json': '{"m_InternalIds": ["{UnityEngine.AddressableAssets.Addressables.RuntimePath}'
                                    '/Android/local_assets_all.bundle", "https://cdn.demo.com/Android/remote_all.bundle"]}',
          'assets/aa/Android/local_assets_all.bundle': ufs}
    w('addressables remote.apk', _zip(dict(il2cpp, **aa)))
    w('Cocos Extracted/AndroidManifest.xml', 'x')
    w('Cocos Extracted/assets/main.js', 'x')
    w('not a zip.apk', b'hello, not a zip')
    w('Unity Project/Assets/Scenes/Main.unity', '%YAML 1.1\n')
    w('Unity Project/ProjectSettings/ProjectVersion.txt', 'm_EditorVersion: 2022.3.21f1\n')
    w('Unity Project/luna.json', '{"unity": {"scenes": ["Assets/Scenes/Main.unity"]}}')
    for d in ('GameObject', 'MonoBehaviour', 'Texture2D'):
        w(f'Bare Export/Assets/{d}/x.asset', 'x')
    w('Bare Export/ProjectSettings/ProjectVersion.txt', 'm_EditorVersion: 2022.3.21f1\n')
    w('Rip Parent/AR Export/ExportedProject/Assets/Scripts/Assembly-CSharp/Game Manager.cs',
      'public class GameManager {\n    public int Score()\n    {\n        return 0;\n    }\n}\n')
    w('Rip Parent/AR Export/ExportedProject/ProjectSettings/ProjectVersion.txt', 'm_EditorVersion: 2022.3.21f1\n')
    w('Rip Parent/AR Export/AuxiliaryFiles/GameAssemblies/__Generated.dll', b'MZ..__Il2CppComAttribute..')
    w('Rip Parent/AssetRipper_20261001_100000.log',
      'System : AssetRipper Version: 1.1.0\nExport : Attempting to export assets to C:/x/OTHER GAME...\n')
    w('Rip Parent/AssetRipper_20261002_100000.log',
      "System : AssetRipper Version: 1.3.8\nImport : Files use the 'IL2Cpp' scripting backend.\n"
      'Export : Attempting to export assets to C:/x/AR Export...\n')


@unittest.skipUnless(SH and UNZIP, 'cần sh và unzip')
class TestShellScripts(TempCase):
    def setUp(self):
        super().setUp()
        self.inp = os.path.join(self.tmp, 'input dir')
        make_inputs(self.inp)

    def sh(self, script, *args):
        conv = [a.replace('\\', '/') for a in args]
        p = subprocess.run([SH, os.path.join(TOOL_ROOT, script).replace('\\', '/')] + conv,
                           capture_output=True, timeout=120)
        return p.returncode, p.stdout.decode('utf-8', 'replace'), p.stderr.decode('utf-8', 'replace')

    def detect(self, name):
        return self.sh('detect-input.sh', os.path.join(self.inp, name))

    def test_detect_apks(self):
        code, out, _ = self.detect('My Game IL2CPP.apk')
        self.assertEqual(code, 0)
        self.assertIn('Unity: 2022.3.21f1', out)
        self.assertIn('metadata IL2CPP: bình thường, version 31', out)
        self.assertIn('=> APK Unity đủ file -> §2', out)
        code, out, _ = self.detect('encrypted meta.apk')
        self.assertIn('MÃ HOÁ', out)
        self.assertIn('đủ file (metadata MÃ HOÁ', out)
        code, out, _ = self.detect('ad sdk nested.apk')       # APK lồng sâu không làm thành container
        self.assertNotIn('container', out)
        self.assertIn('=> APK Unity đủ file', out)
        code, out, _ = self.detect('mono asmdef only.apk')
        self.assertIn('backend: Mono', out)
        self.assertIn('Unity 6000.0.58f1: cần AssetRipper 2.x', out)
        code, out, _ = self.detect('addressables remote.apk')
        self.assertIn('Play Asset Delivery', out)
        self.assertIn('catalog cập nhật từ xa', out)
        self.assertIn('bundle TẢI TỪ XA', out)
        self.assertIn('https://cdn.demo.com', out)
        self.assertIn('1 bundle trong file này', out)
        code, out, _ = self.detect('main 12 com.demo.obb')
        self.assertIn('=> OBB / asset pack', out)
        code, out, _ = self.detect('base of split.apk')
        self.assertIn('BASE của bộ split', out)
        self.assertIn('chỉ có scene đầu (level0)', out)
        self.assertIn('=> THIẾU FILE', out)

    def test_detect_containers(self):
        code, out, _ = self.detect('flat set.xapk')
        self.assertEqual(code, 0)
        self.assertIn('container: XAPK', out)
        self.assertIn('OBB trong container bị AssetRipper bỏ qua', out)
        self.assertIn('=> ĐỦ FILE khi gộp', out)
        code, out, _ = self.detect('play bundle.aab')
        self.assertIn('module có assets/bin/Data/: UnityDataAssetPack base', out)
        self.assertIn('merge-splits.sh', out)
        self.assertNotIn('load base/', out)
        code, out, _ = self.detect('not a zip.apk')
        self.assertEqual(code, 1)

    def test_detect_folders(self):
        code, out, _ = self.detect('Unity Project')
        self.assertEqual(code, 0)
        self.assertIn('PROJECT UNITY', out)
        self.assertIn('Luna', out)
        code, out, _ = self.detect('Cocos Extracted')
        self.assertEqual(code, 0)
        self.assertIn('engine: COCOS', out)
        code, out, _ = self.detect('Bare Export')
        self.assertIn('KHÔNG có lớp vỏ', out)
        code, out, _ = self.detect('Rip Parent/AR Export')
        self.assertIn('BẢN EXPORT AssetRipper', out)
        self.assertIn('backend: IL2CPP', out)
        self.assertIn('AssetRipper Version: 1.3.8', out)
        self.assertNotIn('1.1.0', out)
        self.assertIn('script chỉ là vỏ rỗng', out)

    def test_detect_usage(self):
        self.assertEqual(self.sh('detect-input.sh', '--help')[0], 0)
        code, _, err = self.sh('detect-input.sh', os.path.join(self.inp, 'no such file.apk'))
        self.assertEqual(code, 2)
        self.assertIn('Lỗi: không tìm thấy', err)
        self.assertEqual(self.sh('detect-input.sh')[0], 2)

    def test_merge_splits(self):
        out_dir = os.path.join(self.tmp, 'merged out')
        code, out, err = self.sh('merge-splits.sh', out_dir, os.path.join(self.inp, 'play bundle.aab'))
        self.assertEqual(code, 0, out + err)
        merged = os.path.join(out_dir, 'merged')
        for rel in ('assets/bin/Data/level1', 'assets/bin/Data/Managed/Metadata/global-metadata.dat',
                    'lib/arm64-v8a/libil2cpp.so'):
            self.assertTrue(os.path.isfile(os.path.join(merged, rel)), rel)
        code, _, err = self.sh('merge-splits.sh', out_dir, os.path.join(self.inp, 'flat set.xapk'))
        self.assertEqual(code, 2)                                   # thư mục ra không rỗng
        self.assertIn('mới hoặc rỗng', err)
        out2 = os.path.join(self.tmp, 'merged xapk')
        code, out, err = self.sh('merge-splits.sh', out2, os.path.join(self.inp, 'flat set.xapk'))
        self.assertEqual(code, 0, out + err)
        self.assertTrue(os.path.isfile(os.path.join(out2, 'merged', 'assets', 'bin', 'Data', 'level1')))   # OBB
        code, out, _ = self.sh('detect-input.sh', os.path.join(out2, 'merged'))
        self.assertIn('=> APK Unity đủ file', out)
        code, out, err = self.sh('merge-splits.sh', os.path.join(self.tmp, 'bad'), os.path.join(self.inp, 'not a zip.apk'))
        self.assertEqual(code, 1)
        self.assertEqual(self.sh('merge-splits.sh', os.path.join(self.tmp, 'x'))[0], 2)

    def w(self, rel, data='x'):
        p = os.path.join(self.inp, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as fh:
            fh.write(data if isinstance(data, bytes) else data.encode('utf-8'))

    def il2cpp_entries(self):
        with zipfile.ZipFile(os.path.join(self.inp, 'My Game IL2CPP.apk')) as zf:
            return {n: zf.read(n) for n in zf.namelist()}

    def test_detect_project_without_project_settings(self):
        # INS-6: project Unity giao thiếu ProjectSettings/ vẫn là project Unity (Luna -> §4.1), không phải "không rõ"
        self.w('No Settings/Assets/Game.unity', '%YAML 1.1\n')
        self.w('No Settings/Assets/Game.unity.meta', 'fileFormatVersion: 2\nguid: e0000000000000000000000000000009\n')
        self.w('No Settings/Assets/SVC_Luna.asset')
        self.w('No Settings/Packages/manifest.json', '{"dependencies": {}}')
        code, out, _ = self.detect('No Settings')
        self.assertEqual(code, 0, out)
        self.assertIn('PROJECT UNITY (thiếu ProjectSettings/: xin bản đủ)', out)
        self.assertIn('Assets/SVC_Luna.asset', out)
        self.assertIn('§4.1', out)
        self.assertIn('project-scan', out)
        # Dự án Cocos (assets/ library/ chữ thường, có .meta): không được nhận là Unity, kể cả trên ổ đĩa không
        # phân biệt hoa thường (Windows, macOS)
        self.w('Cocos Project/assets/main.scene', '[]')
        self.w('Cocos Project/assets/main.scene.meta', '{"uuid": "x"}')
        self.w('Cocos Project/library/x.json', '{}')
        self.w('Cocos Project/package.json', '{}')
        code, out, _ = self.detect('Cocos Project')
        self.assertNotIn('PROJECT UNITY', out)
        self.assertEqual(code, 1)

    def test_detect_nested_apk_with_wildcard_name(self):
        # INS-9: tên mục zip có [ ] * ? phải được unzip hiểu đúng chữ, không phải wildcard
        apk = _zip(self.il2cpp_entries())
        self.w('nested brackets.xapk', _zip({'manifest.json': '{"package_name":"com.demo"}', 'Game [v2].apk': apk,
                                             'odd*name?.apk': apk}))
        code, out, _ = self.detect('nested brackets.xapk')
        self.assertEqual(code, 0, out)
        self.assertIn('[Game [v2].apk]: 5 mục', out)
        self.assertIn('[odd*name?.apk]: 5 mục', out)
        self.assertNotIn('KHÔNG đọc được', out)
        self.assertEqual(out.count('metadata IL2CPP: bình thường, version 31'), 2)
        self.assertIn('=> ĐỦ FILE khi gộp', out)

    def test_detect_messages_match_engine_and_input_kind(self):
        # INS-13: dòng "file rời" chỉ cho Unity; thư mục đã giải nén -> Open Folder, không phải Open File
        self.w('Cocos Game.apk', _zip({'AndroidManifest.xml': 'x', 'lib/arm64-v8a/libcocos.so': 'x',
                                       'assets/main.js': 'x', 'assets/assets/main/native/a.png': 'x'}))
        code, out, _ = self.detect('Cocos Game.apk')
        self.assertEqual(code, 0, out)
        self.assertIn('engine: COCOS', out)
        self.assertNotIn('file rời', out)
        self.w('Unity Loose.apk', _zip(dict(self.il2cpp_entries(), **{'assets/config.json': '{}'})))
        code, out, _ = self.detect('Unity Loose.apk')
        self.assertIn('file rời trong assets/', out)
        self.assertIn('(AssetRipper Open File)', out)
        with zipfile.ZipFile(os.path.join(self.inp, 'My Game IL2CPP.apk')) as zf:
            zf.extractall(os.path.join(self.inp, 'Unpacked Game'))
        code, out, _ = self.detect('Unpacked Game')
        self.assertEqual(code, 0, out)
        self.assertIn('=> APK Unity đủ file', out)
        self.assertIn('(AssetRipper Open Folder)', out)
        self.assertNotIn('Open File', out)


# ======================================================================== chỉ mục guid

class TestIndexNotice(ProjectCase):
    def test_slow_index_prints_progress(self):
        # INS-10: lập chỉ mục lâu (project lớn, lần đầu) -> báo ra stderr thay vì im lặng như bị treo
        real = guid_index.load

        def slow(path, *a, **k):
            time.sleep(0.5)
            return real(path, *a, **k)

        buf = io.StringIO()
        with mock.patch.object(guid_index, 'load', slow):
            idx = _common.load_guid_index(self.main_scene, stream=buf, notice_after=0.05)
        self.assertIn('đang lập chỉ mục guid của', buf.getvalue())
        self.assertIn(f'chỉ mục guid xong: {len(idx)} asset', buf.getvalue())
        guid_index.clear_cache()
        buf = io.StringIO()
        _common.load_guid_index(self.main_scene, stream=buf, notice_after=60)     # nhanh: không in gì
        self.assertEqual(buf.getvalue(), '')


if __name__ == '__main__':
    unittest.main()
