"""Unit test cho unity2cocos.core: unity_yaml, guid_index, unity_tree, rotmath, axes, color, builtin_shaders.

Chỉ dùng dữ liệu tổng hợp: YAML trong tests/fixtures/core/ và project Unity / export AssetRipper giả
dựng trong thư mục tạm (Library/ không commit được vì .gitignore của repo bỏ qua 'library/').
"""
import io
import math
import os
import random
import shutil
import sys
import tempfile
import unittest

from unity2cocos.core import axes
from unity2cocos.core import builtin_shaders as bs
from unity2cocos.core import cli
from unity2cocos.core import color
from unity2cocos.core import guid_index
from unity2cocos.core import rotmath
from unity2cocos.core import unity_tree
from unity2cocos.core import unity_yaml as uy

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures', 'core')

G_BOX = 'b0000000000000000000000000000001'
G_OUTER = 'b0000000000000000000000000000002'
G_VARIANT = 'b0000000000000000000000000000003'
G_ROCK = 'b0000000000000000000000000000004'
G_OLDFX = 'b0000000000000000000000000000005'
G_SPINNER = 'c0000000000000000000000000000001'
G_IMAGE = 'c0000000000000000000000000000002'
G_LOCALTHING = 'c0000000000000000000000000000003'
G_OUTSIDE = 'c0000000000000000000000000000004'
G_DLL = 'c0000000000000000000000000000005'
G_SCENE = 'e0000000000000000000000000000001'
F = bs.BUILTIN_EXTRA_GUID


def doc_body(text):
    uf = uy.UnityFile(text=text)
    return uf.docs[0].body


def write(path, text=''):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)


def meta(path, guid):
    write(path + '.meta', f'fileFormatVersion: 2\nguid: {guid}\nfolderAsset: no\n')


def make_unity_project(base):
    """Project Unity giả: Assets (scene, prefab, script), Packages (nhúng + local), Library/PackageCache."""
    root = os.path.join(base, 'Game Project')
    os.makedirs(os.path.join(root, 'ProjectSettings'))
    write(os.path.join(root, 'ProjectSettings', 'ProjectVersion.txt'), 'm_EditorVersion: 2022.3.0f1\n')
    for name, guid in (('Main.unity', G_SCENE), ('Legacy.unity', 'e0000000000000000000000000000002')):
        dst = os.path.join(root, 'Assets', 'Scenes', name)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy(os.path.join(FIX, name), dst)
        meta(dst, guid)
    for name, guid in (('Box.prefab', G_BOX), ('Outer.prefab', G_OUTER), ('BoxVariant.prefab', G_VARIANT),
                       ('OldFx.prefab', G_OLDFX)):
        dst = os.path.join(root, 'Assets', 'Prefabs', name)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy(os.path.join(FIX, name), dst)
        meta(dst, guid)
    meta(os.path.join(root, 'Assets', 'Models', 'Rock.fbx'), G_ROCK)
    write(os.path.join(root, 'Assets', 'Scripts', 'Spinner.cs'), 'public class Spinner {}\n')
    meta(os.path.join(root, 'Assets', 'Scripts', 'Spinner.cs'), G_SPINNER)
    meta(os.path.join(root, 'Library', 'PackageCache', 'com.unity.ugui@1.0.0', 'Runtime', 'Image.cs'), G_IMAGE)
    meta(os.path.join(root, 'Packages', 'com.local.embedded', 'Runtime', 'LocalThing.cs'), G_LOCALTHING)
    meta(os.path.join(base, 'SharedPkg', 'Runtime', 'Outside.cs'), G_OUTSIDE)
    write(os.path.join(root, 'Packages', 'manifest.json'),
          '{"dependencies": {"com.shared": "file:../../SharedPkg", "com.unity.ugui": "1.0.0"}}')
    return root


def make_export(base, opened=False):
    """Export AssetRipper giả: <export>/ExportedProject/Assets + AuxiliaryFiles/."""
    exp = os.path.join(base, 'Export')
    proj = os.path.join(exp, 'ExportedProject')
    os.makedirs(os.path.join(exp, 'AuxiliaryFiles'))
    write(os.path.join(proj, 'ProjectSettings', 'ProjectVersion.txt'), 'm_EditorVersion: 2022.3.0f1\n')
    dst = os.path.join(proj, 'Assets', 'Scenes', 'Main.unity')
    os.makedirs(os.path.dirname(dst))
    shutil.copy(os.path.join(FIX, 'Main.unity'), dst)
    meta(dst, G_SCENE)
    meta(os.path.join(proj, 'Assets', 'Scripts', 'Assembly-CSharp', 'Spinner.cs'), G_SPINNER)
    meta(os.path.join(proj, 'Assets', 'Plugins', 'DOTween.dll'), G_DLL)
    if opened:
        meta(os.path.join(proj, 'Library', 'PackageCache', 'com.unity.ugui@1.0.0', 'Image.cs'), G_IMAGE)
    return exp, proj


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix='u2c-test-')
        self.tmp = self._tmp.name
        guid_index.clear_cache()

    def tearDown(self):
        guid_index.clear_cache()
        self._tmp.cleanup()


# ======================================================================== unity_yaml

class TestUnityYaml(TempDirCase):
    def test_multiline_quoted_scalar_keeps_following_fields(self):
        # Lỗi của parser cũ: scalar có nháy kéo dài nhiều dòng làm mất các field phía sau.
        body = doc_body("--- !u!114 &1\nMonoBehaviour:\n  m_ObjectHideFlags: 0\n"
                        "  m_text: 'Line one\n\n    Line two'\n  m_fontSize: 36\n"
                        "  m_fontColor: {r: 1, g: 0.5, b: 0, a: 1}\n")
        self.assertEqual(body['m_text'], 'Line one\nLine two')
        self.assertEqual(body['m_fontSize'], '36')
        self.assertEqual(body['m_fontColor'], {'r': '1', 'g': '0.5', 'b': '0', 'a': '1'})

    def test_quoted_folding_and_escapes(self):
        body = doc_body("--- !u!114 &1\nMonoBehaviour:\n"
                        "  a: 'it''s\n    folded'\n"
                        "  b: \"tab\\there \\u0110i\\u1EC3m\n    next\\\n    joined\"\n"
                        "  c: '<b>x</b> that\n    y\n\n'\n"
                        "  d: plain long\n    continued\n\n    para\n"
                        "  e: end\n")
        self.assertEqual(body['a'], "it's folded")
        self.assertEqual(body['b'], 'tab\there Điểm nextjoined')
        self.assertEqual(body['c'], '<b>x</b> that y\n')        # nháy đóng ở cột 0 như Unity ghi
        self.assertEqual(body['d'], 'plain long continued\npara')
        self.assertEqual(body['e'], 'end')

    def test_nested_dash_sequences(self):
        body = doc_body("--- !u!60 &1\nPolygonCollider2D:\n  m_Points:\n    m_Paths:\n"
                        "    - - {x: 0.5, y: -1}\n      - {x: 1.5, y: 2}\n    - - {x: 3, y: 4}\n"
                        "  m_UseDelaunayMesh: 0\n")
        paths = body['m_Points']['m_Paths']
        self.assertEqual(len(paths), 2)
        self.assertEqual(paths[0], [{'x': '0.5', 'y': '-1'}, {'x': '1.5', 'y': '2'}])
        self.assertEqual(paths[1], [{'x': '3', 'y': '4'}])
        self.assertEqual(body['m_UseDelaunayMesh'], '0')

    def test_assetripper_scalars(self):
        body = doc_body("--- !u!74 &1\nAnimationClip:\n  m_PositionCurves:\n  - curve:\n"
                        "      m_Curve:\n      - time: 0\n        inSlope: {x: -Infinity, y: Infinity, z: NaN}\n"
                        "    path:\n  - curve:\n      m_Curve: []\n    path: Root/Arm\n  m_Name: Run\n")
        curves = body['m_PositionCurves']
        self.assertIsNone(curves[0]['path'])
        self.assertEqual(curves[1]['path'], 'Root/Arm')
        slope = curves[0]['curve']['m_Curve'][0]['inSlope']
        self.assertEqual(uy.as_float(slope['x']), -math.inf)
        self.assertEqual(uy.as_float(slope['y']), math.inf)
        self.assertTrue(math.isnan(uy.as_float(slope['z'])))
        self.assertEqual(body['m_Name'], 'Run')

    def test_wrapped_flow_map_and_keys(self):
        body = doc_body("--- !u!1001 &1\nPrefabInstance:\n  m_Modification:\n    m_Modifications:\n"
                        "    - target: {fileID: 7849791404790678194, guid: 0123456789abcdef0123456789abcdef,\n"
                        "        type: 3}\n      propertyPath: m_Name\n"
                        "  'm_MeshMetrics[0]': 1\n  orthographic size: 5\n"
                        "  data: {class: Foo, ns:, asm: Bar}\n  url: http://x.y/z\n"
                        "  platformData:\n  - first:\n      : Any\n    second: 1\n")
        mod = body['m_Modification']['m_Modifications'][0]
        self.assertEqual(uy.ref_id(mod['target']), 7849791404790678194)
        self.assertEqual(mod['target']['type'], '3')
        self.assertEqual(mod['propertyPath'], 'm_Name')
        self.assertEqual(body['m_MeshMetrics[0]'], '1')
        self.assertEqual(body['orthographic size'], '5')
        self.assertEqual(body['data'], {'class': 'Foo', 'ns': None, 'asm': 'Bar'})
        self.assertEqual(body['url'], 'http://x.y/z')
        self.assertEqual(body['platformData'][0]['first'], {'': 'Any'})

    def test_odd_indent_does_not_drop_fields(self):
        uf = uy.UnityFile(text="--- !u!114 &1\nMonoBehaviour:\n  a: 1\n      stray\n  b: 2\n")
        d = uf.docs[0]
        self.assertEqual(d.body, {'a': '1 stray', 'b': '2'})
        uf = uy.UnityFile(text="--- !u!114 &1\nMonoBehaviour:\n  a:\n  b: 2\n    - weird\n  c: 3\n")
        self.assertEqual(uf.docs[0].body['c'], '3')

    def test_file_crlf_bom_and_headers(self):
        text = open(os.path.join(FIX, 'Box.prefab'), encoding='utf-8').read()
        p = os.path.join(self.tmp, 'crlf.prefab')
        with open(p, 'w', encoding='utf-8-sig', newline='\r\n') as fh:
            fh.write(text)
        a = uy.UnityFile(os.path.join(FIX, 'Box.prefab'))
        b = uy.UnityFile(p)
        self.assertEqual([(d.class_id, d.file_id, d.stripped, d.type_name) for d in a],
                         [(d.class_id, d.file_id, d.stripped, d.type_name) for d in b])
        self.assertEqual([d.body for d in a], [d.body for d in b])
        self.assertEqual(a.get(4000).line, 21)
        tuples = uy.load_documents(os.path.join(FIX, 'Outer.prefab'))
        stripped = [t for t in tuples if t[2]]
        self.assertEqual([(t[0], t[1], t[3]) for t in stripped], [(4, 5368, 'Transform'), (114, 14288, 'MonoBehaviour')])

    def test_binary_and_missing_files(self):
        p = os.path.join(self.tmp, 'bin.asset')
        with open(p, 'wb') as fh:
            fh.write(b'\x00\x01\x02UnityFS')
        with self.assertRaises(cli.UserError):
            uy.UnityFile(p)
        with self.assertRaises(cli.UserError):
            uy.UnityFile(os.path.join(self.tmp, 'none.prefab'))

    def test_get_set_path(self):
        body = {'m_Materials': [{'fileID': '1'}], 'm_Colors': {'m_NormalColor': {'r': '1'}}}
        uy.set_path(body, 'm_Materials.Array.data[2]', {'fileID': '9'})
        self.assertEqual(len(body['m_Materials']), 3)
        self.assertEqual(uy.get_path(body, 'm_Materials.Array.data[2]'), {'fileID': '9'})
        uy.set_path(body, 'm_Materials.Array.size', '1')
        self.assertEqual(uy.get_path(body, 'm_Materials.Array.size'), 1)
        uy.set_path(body, 'm_Colors.m_NormalColor.g', '0.5')
        self.assertEqual(body['m_Colors']['m_NormalColor'], {'r': '1', 'g': '0.5'})
        uy.set_path(body, 'list.Array.data[1].name', 'x')
        self.assertEqual(body['list'], [None, {'name': 'x'}])
        self.assertIsNone(uy.get_path(body, 'nope.deep'))

    def test_value_helpers(self):
        self.assertEqual(uy.vec({'x': '1', 'y': '2'}), (1.0, 2.0, 0.0, 0.0))
        self.assertEqual(uy.quat({'x': '0', 'y': '0', 'z': '0'}), (0.0, 0.0, 0.0, 1.0))
        self.assertEqual(uy.as_int('3.0'), 3)
        self.assertEqual(uy.as_int(None, 7), 7)
        self.assertTrue(uy.as_bool('1'))
        self.assertEqual(uy.ref_guid({'fileID': '1', 'guid': 'g'}), 'g')
        self.assertIsNone(uy.ref_id('x'))
        self.assertEqual(uy.parse_scalar("'a''b'"), "a'b")
        self.assertEqual(uy.parse_scalar('{fileID: 0}'), {'fileID': '0'})

    def test_parse_int_list(self):
        self.assertEqual(uy.parse_int_list('000000005a000000'), [0, 90])
        self.assertEqual(uy.parse_int_list('ffffffff'), [-1])
        self.assertEqual(uy.parse_int_list('ffffffff', signed=False), [4294967295])
        self.assertEqual(uy.parse_int_list(['90', '-3']), [90, -3])
        self.assertEqual(uy.parse_int_list('[]'), [])
        self.assertEqual(uy.parse_int_list(None), [])

    def test_persistent_calls(self):
        body = doc_body("--- !u!114 &1\nMonoBehaviour:\n  m_OnClick:\n    m_PersistentCalls:\n      m_Calls:\n"
                        "      - m_Target: {fileID: 55}\n        m_TargetAssemblyTypeName: UnityEngine.GameObject, UnityEngine\n"
                        "        m_MethodName: SetActive\n        m_Mode: 6\n        m_Arguments:\n"
                        "          m_ObjectArgument: {fileID: 0}\n          m_IntArgument: 0\n"
                        "          m_FloatArgument: 0\n          m_StringArgument: \n          m_BoolArgument: 1\n"
                        "        m_CallState: 2\n"
                        "      - m_Target: {fileID: 56}\n        m_TargetAssemblyTypeName: Game.Hud, Assembly-CSharp\n"
                        "        m_MethodName: Show\n        m_Mode: 3\n        m_Arguments:\n"
                        "          m_IntArgument: 4\n          m_FloatArgument: 1.5\n          m_StringArgument: hi\n"
                        "          m_BoolArgument: 0\n        m_CallState: 2\n")
        calls = uy.parse_persistent_calls(body['m_OnClick'])
        self.assertEqual([(c['target'], c['type'], c['method'], c['mode']) for c in calls],
                         [(55, 'UnityEngine.GameObject', 'SetActive', 6), (56, 'Game.Hud', 'Show', 3)])
        self.assertEqual((calls[1]['int'], calls[1]['float'], calls[1]['string']), (4, 1.5, 'hi'))
        self.assertEqual(uy.persistent_set_active(body['m_OnClick']), ([55], []))

    def test_meta_helpers(self):
        tex = os.path.join(self.tmp, 'ui.png')
        write(tex + '.meta', 'fileFormatVersion: 2\nguid: 1234\nTextureImporter:\n  spriteMode: 1\n'
                             '  spriteBorder: {x: 4, y: 5, z: 6, w: 7}\n  spriteSheet:\n    sprites: []\n')
        self.assertEqual(uy.sprite_border(tex + '.meta'), (4, 5, 6, 7))
        self.assertEqual(uy.sprite_border(tex), (4, 5, 6, 7))
        psb = os.path.join(self.tmp, 'art.psb.meta')
        write(psb, 'fileFormatVersion: 2\nguid: 5678\nScriptedImporter:\n  spriteImportData: []\n'
                   '  rigSpriteImportData:\n  - name: Eye\n    rect:\n      serializedVersion: 2\n'
                   '      x: 4\n      y: 581\n      width: 41\n      height: 40\n    spriteBone: []\n'
                   '  mosaicSpriteImportData: []\n')
        self.assertEqual(uy.psb_sprite_rects(psb), {'Eye': (41, 40)})
        old = os.path.join(self.tmp, 'old.psb.meta')     # importer cũ: không có sharedRigSpriteImportData
        write(old, 'guid: 9\nScriptedImporter:\n  rigSpriteImportData: []\n  spriteImportData:\n'
                   '  - name: Body\n    rect:\n      width: 10\n      height: 20\n')
        self.assertEqual(uy.psb_sprite_rects(old), {'Body': (10, 20)})


# ======================================================================== guid_index

class TestGuidIndex(TempDirCase):
    def test_unity_project(self):
        root = make_unity_project(self.tmp)
        scene = os.path.join(root, 'Assets', 'Scenes', 'Main.unity')
        info = guid_index.find_root(scene)
        self.assertEqual(info.kind, 'unity-project')
        self.assertEqual(os.path.normcase(info.root), os.path.normcase(root.replace('\\', '/')))
        idx = guid_index.load(scene)
        self.assertIs(guid_index.load(os.path.join(root, 'Assets')), idx)     # cache theo gốc
        self.assertTrue(idx.get(G_BOX).endswith('/Assets/Prefabs/Box.prefab'))
        self.assertEqual(idx.rel(G_BOX), 'Assets/Prefabs/Box.prefab')
        self.assertEqual(idx.script_class(G_SPINNER), 'Spinner')
        self.assertEqual(idx.script_class(G_IMAGE), 'Image')                  # Library/PackageCache
        self.assertEqual(idx.script_class(G_LOCALTHING), 'LocalThing')        # Packages/ nhúng
        self.assertEqual(idx.script_class(G_OUTSIDE), 'Outside')              # "file:" trong manifest
        self.assertEqual(idx.describe_script({'fileID': '11500000', 'guid': G_IMAGE}), 'Image')
        self.assertIn('thiếu script', idx.describe_script({'fileID': '11500000', 'guid': 'f' * 32}))
        self.assertEqual(idx.describe(F, 10304), '<built-in material Default-Skybox>')
        self.assertEqual(idx.describe(G_ROCK), 'Assets/Models/Rock.fbx')
        self.assertIn('không tìm thấy guid', idx.describe('d' * 32))
        self.assertEqual(idx.guid_of('Assets/Prefabs/Outer.prefab'), G_OUTER)
        self.assertEqual(idx.guid_of(os.path.join(root, 'Assets', 'Prefabs', 'Box.prefab')), G_BOX)
        self.assertEqual(len(idx.find('.prefab')), 4)
        self.assertNotIn('d' * 32, idx)

    def test_nested_assets_folder_and_duplicates(self):
        root = make_unity_project(self.tmp)
        deep = os.path.join(root, 'Assets', 'Assets', 'Material')
        meta(os.path.join(deep, 'Red.mat'), 'a' * 32)
        meta(os.path.join(root, 'Assets', 'Copy', 'Red.mat'), 'a' * 32)
        info = guid_index.find_root(os.path.join(deep, 'Red.mat.meta'))
        self.assertEqual(os.path.normcase(info.root), os.path.normcase(root.replace('\\', '/')))
        idx = guid_index.load(deep)
        self.assertIn('a' * 32, idx.duplicates)

    def test_assetripper_export(self):
        exp, proj = make_export(self.tmp)
        scene = os.path.join(proj, 'Assets', 'Scenes', 'Main.unity')
        for start in (scene, exp, proj):
            info = guid_index.find_root(start)
            self.assertEqual(info.kind, 'assetripper-export')
            self.assertEqual(os.path.normcase(info.root), os.path.normcase(proj.replace('\\', '/')))
            self.assertFalse(info.opened_in_unity)
        idx = guid_index.load(scene)
        self.assertEqual(idx.script_class(G_SPINNER), 'Spinner')
        self.assertIsNone(idx.script_class(G_DLL, 12345))
        self.assertEqual(idx.describe_script({'fileID': '-1234', 'guid': G_DLL}), 'DOTween.dll (fileID -1234)')

    def test_export_opened_in_unity(self):
        exp, proj = make_export(self.tmp, opened=True)
        info = guid_index.find_root(exp)
        self.assertTrue(info.opened_in_unity)
        self.assertEqual(guid_index.load(exp).script_class(G_IMAGE), 'Image')

    def test_bare_folder_and_missing(self):
        bare = os.path.join(self.tmp, 'loose')
        meta(os.path.join(bare, 'a.png'), '1' * 32)
        info = guid_index.find_root(bare)
        self.assertEqual(info.kind, 'assets-folder')
        self.assertEqual(guid_index.load(bare).rel('1' * 32), 'a.png')
        empty = os.path.join(self.tmp, 'empty')
        os.makedirs(empty)
        with self.assertRaises(cli.UserError):
            guid_index.find_root(empty)
        with self.assertRaises(cli.UserError):
            guid_index.find_root(os.path.join(self.tmp, 'does-not-exist'))


# ======================================================================== unity_tree

    def test_lowercase_assets_is_not_unity_assets(self):
        # assets/ của dự án Cocos (chữ thường) không được nhận là Assets/ của Unity, kể cả trên Windows/macOS.
        cocos = os.path.join(self.tmp, 'Cocos Game')
        clip_dir = os.path.join(cocos, 'assets', 'anim')
        write(os.path.join(cocos, 'package.json'), '{}')
        write(os.path.join(clip_dir, 'Clip.anim'), '%YAML 1.1\n')
        meta(os.path.join(clip_dir, 'Clip.anim'), '2' * 32)
        info = guid_index.find_root(os.path.join(clip_dir, 'Clip.anim'))
        self.assertEqual(info.kind, 'assets-folder')
        self.assertEqual(os.path.normcase(info.root), os.path.normcase(clip_dir.replace('\\', '/')))

    def test_describe_sub_asset_name(self):
        root = make_unity_project(self.tmp)
        png = os.path.join(root, 'Assets', 'UI', 'Atlas.png')
        write(png)
        write(png + '.meta', 'fileFormatVersion: 2\nguid: ' + '3' * 32 + '\nTextureImporter:\n'
              '  spriteMode: 2\n  spriteSheet:\n    sprites:\n    - name: Atlas_4\n      internalID: -123456789\n'
              '  internalIDToNameTable:\n  - first:\n      213: 7482667652216324306\n    second: Atlas_0\n')
        idx = guid_index.load(root)
        self.assertEqual(idx.describe('3' * 32, -123456789), 'Assets/UI/Atlas.png [Atlas_4]')
        self.assertEqual(idx.describe('3' * 32, '7482667652216324306'), 'Assets/UI/Atlas.png [Atlas_0]')
        self.assertEqual(idx.describe('3' * 32, 2800000), 'Assets/UI/Atlas.png')      # texture chính
        self.assertEqual(idx.describe('3' * 32, 999), 'Assets/UI/Atlas.png')          # id không có tên
        self.assertEqual(idx.describe(G_BOX, 4000), 'Assets/Prefabs/Box.prefab')       # YAML: fileID là document
        self.assertIsNone(idx.sub_asset_name(G_ROCK, 'abc'))


class TestUnityTree(TempDirCase):
    def setUp(self):
        super().setUp()
        self.root = make_unity_project(self.tmp)
        self.scene = os.path.join(self.root, 'Assets', 'Scenes', 'Main.unity')
        self.idx = guid_index.load(self.scene)
        self.tree = unity_tree.load_tree(self.scene, self.idx)

    def by_path(self, path):
        found = self.tree.find(path=path)
        self.assertEqual(len(found), 1, path)
        return found[0]

    def test_roots_and_kinds(self):
        t = self.tree
        self.assertEqual([r.name for r in t.roots], ['Rock', 'Ground', 'OuterA', '<thiếu GameObject &777>', 'Orphan'])
        self.assertEqual([r.kind for r in t.roots], [unity_tree.KIND_PLACEHOLDER, unity_tree.KIND_OBJECT,
                                                     unity_tree.KIND_INSTANCE, unity_tree.KIND_MISSING,
                                                     unity_tree.KIND_OBJECT])
        self.assertEqual([n.path() for n, _ in t.walk()],
                         ['Rock', 'Ground', 'Ground/Marker', 'Ground/Lost', 'OuterA', 'OuterA/InnerBox',
                          'OuterA/InnerBox/Lid', 'OuterA/InnerBox/Lid/Sticker', '<thiếu GameObject &777>', 'Orphan'])
        ground = self.by_path('Ground')
        self.assertEqual((ground.tag, ground.layer, ground.active), ('Respawn', 0, True))
        marker = self.by_path('Ground/Marker')
        self.assertEqual((marker.layer, marker.active, marker.is_ui), (5, False, True))
        self.assertFalse(marker.active_in_hierarchy())

    def test_component_bodies(self):
        ground = self.by_path('Ground')
        comp = ground.components[0]
        self.assertEqual(comp.type_name, 'MonoBehaviour')
        self.assertFalse(comp.enabled)
        self.assertEqual(comp.body['m_text'], "Dòng một 'có nháy'\nDòng hai")
        self.assertEqual(comp.body['after'], '42')
        self.assertEqual(comp.body['m_Points']['m_Paths'][0][1]['y'], '-Infinity')
        self.assertEqual(unity_tree.script_label(comp, self.idx), 'Spinner')
        outer = self.by_path('OuterA')
        self.assertEqual(unity_tree.script_label(outer.components[0], self.idx), 'LocalThing')

    def test_modifications_applied(self):
        outer = self.by_path('OuterA')
        self.assertEqual(outer.pos, (0.0, 0.0, 5.0))
        self.assertEqual(outer.instance.source_guid, G_OUTER)
        self.assertTrue(outer.instance.expanded)
        self.assertEqual(outer.instance.unresolved, 1)
        inner = self.by_path('OuterA/InnerBox')
        self.assertEqual(inner.kind, unity_tree.KIND_INSTANCE)       # instance lồng trong Outer.prefab
        self.assertFalse(inner.active)                                # override qua fileID XOR của prefab lồng
        self.assertEqual(inner.pos, (2.0, 0.0, 0.0))                  # override của Outer.prefab
        spinner = inner.components_of('MonoBehaviour')[0]
        self.assertEqual(spinner.body['speed'], '7.5')
        # Bản gốc không bị sửa (body chép khi ghi).
        box = unity_tree.load_tree(os.path.join(self.root, 'Assets', 'Prefabs', 'Box.prefab'), self.idx)
        self.assertEqual(box.roots[0].components_of(114)[0].body['speed'], '1')
        outer_tree = self.tree.builder.load(os.path.join(self.root, 'Assets', 'Prefabs', 'Outer.prefab'))
        inner_src = outer_tree.find(name='InnerBox')[0]
        self.assertEqual(inner_src.components_of(114)[0].body['speed'], '1')
        self.assertTrue(inner_src.active)

    def test_removed_and_added(self):
        inner = self.by_path('OuterA/InnerBox')
        self.assertEqual([c.type_name for c in inner.components], ['MonoBehaviour', 'BoxCollider'])
        self.assertTrue(inner.components[1].added)
        self.assertEqual(inner.components[1].body['m_IsTrigger'], '1')
        self.assertEqual(self.by_path('OuterA/InnerBox/Lid/Sticker').pos, (0.0, 0.25, 0.0))

    def test_stripped_mapping(self):
        t = self.tree
        self.assertIs(t.node_of(301), self.by_path('OuterA'))
        self.assertIs(t.node_of(302), self.by_path('OuterA/InnerBox'))
        self.assertIs(t.node_of(304), self.by_path('OuterA/InnerBox/Lid'))
        self.assertIs(t.comp_map[310], self.by_path('OuterA/InnerBox').components[0])
        outer_tree = t.builder.load(os.path.join(self.root, 'Assets', 'Prefabs', 'Outer.prefab'))
        self.assertEqual(outer_tree.comp_map[14288].node.name, 'InnerBox')
        self.assertEqual(outer_tree.roots[0].components[0].body['inner'], {'fileID': '14288'})

    def test_resolve_reference_from_nested_prefab_body(self):
        t = self.tree
        inner = self.by_path('OuterA/InnerBox')
        spinner = inner.components_of('MonoBehaviour')[0]            # định nghĩa trong Box.prefab
        self.assertIs(t.resolve(spinner, {'fileID': '4001'}), self.by_path('OuterA/InnerBox/Lid'))
        self.assertIs(t.resolve(spinner, {'fileID': 1000}), inner)
        self.assertIsNone(t.resolve(spinner, {'fileID': 0}))
        self.assertIsNone(t.resolve(spinner, {'fileID': 4001, 'guid': G_BOX}))      # asset khác, không phải object
        self.assertIsNone(t.resolve(spinner, {'fileID': 987654}))
        ground = self.by_path('Ground')
        self.assertIs(t.resolve(ground.components[0], {'fileID': ground.tr_id}), ground)

    def test_class_names(self):
        self.assertEqual(unity_tree.class_name(8), 'Behaviour')
        self.assertEqual(unity_tree.class_name(424242), 'Class424242')

    def test_placeholders(self):
        lost = self.by_path('Ground/Lost')
        self.assertEqual(lost.kind, unity_tree.KIND_PLACEHOLDER)
        self.assertEqual(lost.pos, (3.0, 0.0, 0.0))
        self.assertEqual(lost.instance.reason, 'không tìm thấy guid prefab nguồn')
        rock = self.by_path('Rock')
        self.assertEqual(rock.pos, (0.0, 0.5, 0.0))
        self.assertEqual(rock.instance.reason, 'nguồn là model (FBX...)')
        self.assertTrue(rock.instance.source_path.endswith('Rock.fbx'))

    def test_tally(self):
        counts = self.tree.tally.counts
        self.assertEqual(counts.get('modification không áp được (target không có trong prefab nguồn)'), 1)
        self.assertEqual(counts.get('prefab instance không mở được: không tìm thấy guid prefab nguồn'), 1)
        self.assertEqual(counts.get('prefab instance không mở được: nguồn là model (FBX...)'), 1)
        self.assertEqual(counts.get('cha không tồn tại (đưa lên làm gốc)'), 1)
        self.assertEqual(counts.get('Transform có m_GameObject không tồn tại'), 1)
        self.assertEqual(len(counts), 5, counts)
        self.assertEqual(self.by_path('Orphan').note, 'cha &999 không tồn tại')

    def test_world_transform(self):
        marker = self.by_path('Ground/Marker')
        pos, rot, scl = marker.world()
        for a, b in zip(pos, (10.0, 0.0, -2.0)):
            self.assertAlmostEqual(a, b, places=5)
        self.assertTrue(rotmath.same_rotation(rot, (0.0, 0.70710677, 0.0, 0.70710677)))
        self.assertEqual(scl, (2.0, 6.0, 2.0))
        self.assertFalse(marker.world_scale_lossy())
        ex, ey, ez = self.by_path('Ground').local_euler()
        self.assertAlmostEqual(ey, 90.0, places=4)          # từ quaternion, không theo hint (-90)

    def test_variant_prefab(self):
        t = unity_tree.load_tree(os.path.join(self.root, 'Assets', 'Prefabs', 'BoxVariant.prefab'), self.idx)
        self.assertEqual(len(t.roots), 1)
        root = t.roots[0]
        self.assertEqual((root.name, root.kind), ('BoxVariant', unity_tree.KIND_INSTANCE))
        self.assertEqual([c.name for c in root.children], ['Extra', 'Lid'])        # insertIndex 0
        mr = root.components_of('MeshRenderer')[0]
        self.assertEqual(uy.ref_guid(mr.body['m_Materials'][0]), 'f0000000000000000000000000000002')
        self.assertEqual(len(t.tally.counts), 0, t.tally.counts)

    def test_without_index_never_crashes(self):
        t = unity_tree.load_tree(self.scene, None)
        self.assertEqual(t.tally.counts.get('prefab instance không mở được: không có guid index'), 3)
        outer = t.find(name='OuterA')[0]
        self.assertEqual(outer.kind, unity_tree.KIND_PLACEHOLDER)
        self.assertEqual(outer.pos, (0.0, 0.0, 5.0))
        self.assertEqual([c.name for c in outer.children], ['Sticker'])             # cha stripped -> node giữ chỗ
        self.assertEqual([c.type_name for c in outer.components], ['BoxCollider'])
        self.assertEqual(outer.components[0].part, 6320)                          # thêm vào InnerBox trong nguồn
        self.assertIn('&5369', outer.children[0].note)
        t2 = unity_tree.load_tree(self.scene, self.idx, expand_prefabs=False)
        self.assertNotIn('prefab instance không mở được: không có guid index', t2.tally.counts)
        self.assertTrue(all(r.kind != unity_tree.KIND_INSTANCE for r in t2.roots))

    def test_legacy_prefab_format(self):
        # Unity 5.x - 2018.2: document 'Prefab', m_ParentPrefab, m_PrefabParentObject, m_PrefabInternal.
        t = unity_tree.load_tree(os.path.join(self.root, 'Assets', 'Scenes', 'Legacy.unity'), self.idx)
        self.assertEqual([n.path() for n, _ in t.walk()], ['Holder', 'Holder/OldFx (1)'])
        fx = t.find(name='OldFx (1)')[0]
        self.assertEqual(fx.kind, unity_tree.KIND_INSTANCE)
        self.assertTrue(rotmath.same_rotation(fx.rot, (-0.7071068, 0.0, 0.0, 0.7071068)))
        self.assertIs(t.node_of(21), fx)
        self.assertEqual(len(t.tally.counts), 0, t.tally.counts)
        old = unity_tree.load_tree(os.path.join(self.root, 'Assets', 'Prefabs', 'OldFx.prefab'), self.idx)
        self.assertEqual([r.name for r in old.roots], ['OldFx'])

    def test_broken_parent_cycle(self):
        p = os.path.join(self.tmp, 'cycle.unity')
        write(p, '--- !u!1 &1\nGameObject:\n  m_Component:\n  - component: {fileID: 2}\n  m_Name: A\n'
                 '--- !u!4 &2\nTransform:\n  m_GameObject: {fileID: 1}\n  m_Children:\n  - {fileID: 4}\n'
                 '  m_Father: {fileID: 4}\n'
                 '--- !u!1 &3\nGameObject:\n  m_Component:\n  - component: {fileID: 4}\n  m_Name: B\n'
                 '--- !u!4 &4\nTransform:\n  m_GameObject: {fileID: 3}\n  m_Children:\n  - {fileID: 2}\n'
                 '  m_Father: {fileID: 2}\n')
        t = unity_tree.load_tree(p)
        self.assertEqual(sorted(n.path() for n in t.nodes()), ['A', 'A/B'])
        self.assertEqual(t.tally.counts.get('vòng cha - con (tách ra làm gốc)'), 1)

    def test_crlf_scene_and_cycle(self):
        text = open(self.scene, encoding='utf-8').read()
        crlf = os.path.join(self.root, 'Assets', 'Scenes', 'Crlf.unity')
        with open(crlf, 'w', encoding='utf-8', newline='\r\n') as fh:
            fh.write(text)
        t = unity_tree.load_tree(crlf, self.idx)
        self.assertEqual([n.path() for n, _ in t.walk()], [n.path() for n, _ in self.tree.walk()])
        # Prefab chứa instance của chính nó: giữ chỗ, không đệ quy vô hạn.
        loop = os.path.join(self.root, 'Assets', 'Prefabs', 'Loop.prefab')
        write(loop, '--- !u!1 &1\nGameObject:\n  m_Component:\n  - component: {fileID: 2}\n  m_Name: Loop\n'
                    '--- !u!4 &2\nTransform:\n  m_GameObject: {fileID: 1}\n  m_Children:\n  - {fileID: 4}\n'
                    '  m_Father: {fileID: 0}\n'
                    '--- !u!1001 &3\nPrefabInstance:\n  m_Modification:\n    m_TransformParent: {fileID: 2}\n'
                    '    m_Modifications: []\n  m_SourcePrefab: {fileID: 100100000, guid: ' + 'a1' * 16 + ', type: 3}\n'
                    '--- !u!4 &4 stripped\nTransform:\n  m_CorrespondingSourceObject: {fileID: 2, guid: '
                    + 'a1' * 16 + ', type: 3}\n  m_PrefabInstance: {fileID: 3}\n')
        meta(loop, 'a1' * 16)
        guid_index.clear_cache()
        t = unity_tree.load_tree(loop, guid_index.load(loop))
        self.assertEqual(t.roots[0].name, 'Loop')
        self.assertEqual(t.tally.counts.get('prefab instance không mở được: prefab lồng vòng tròn'), 1)


# ======================================================================== rotmath

class TestRotmath(unittest.TestCase):
    def test_round_trips(self):
        rnd = random.Random(7)
        bad = 0
        for _ in range(500):
            e = (rnd.uniform(-89, 89), rnd.uniform(-180, 180), rnd.uniform(-180, 180))
            want = rotmath.mirror_quat_x(rotmath.unity_euler_to_quat(*e))
            got = rotmath.cocos_from_euler(*rotmath.unity_euler_to_cocos(e))
            bad += not rotmath.same_rotation(want, got)
        self.assertEqual(bad, 0)
        self.assertEqual(rotmath.unity_euler_to_cocos((15, 131.5, 0)), (15.0, -131.5, 0.0))

    def test_cocos_to_euler_round_trip(self):
        rnd = random.Random(8)
        for _ in range(500):
            e = (rnd.uniform(-89, 89), rnd.uniform(-180, 180), rnd.uniform(-180, 180))
            q = rotmath.cocos_from_euler(*e)
            self.assertTrue(rotmath.same_rotation(q, rotmath.cocos_from_euler(*rotmath.cocos_to_euler(q))))

    def test_quat_to_unity_euler(self):
        rnd = random.Random(9)
        cases = [(rnd.uniform(-180, 180), rnd.uniform(-180, 180), rnd.uniform(-180, 180)) for _ in range(500)]
        cases += [(90, 30, 40), (-90, 10, 0), (89.9999, 5, 5)]
        for e in cases:
            q = rotmath.unity_euler_to_quat(*e)
            back = rotmath.unity_euler_to_quat(*rotmath.quat_to_unity_euler(q))
            self.assertTrue(rotmath.same_rotation(q, back, 1e-9), e)
        # Quaternion đèn -> Euler Unity (57.9, -42.6, 26.5); tool cũ in nhầm theo thứ tự XYZ.
        e = rotmath.quat_to_unity_euler((0.3663, -0.4125, 0.3577, 0.7535))
        self.assertEqual(tuple(round(v, 1) for v in e), (57.9, -42.6, 26.5))

    def test_compose_and_qrot(self):
        q = rotmath.unity_euler_to_quat(0, 90, 0)
        v = rotmath.qrot(q, (1.0, 0.0, 0.0))
        self.assertAlmostEqual(v[2], -1.0)
        pos, rot, scl = rotmath.compose_trs(((1, 2, 3), q, (2, 2, 2)), ((1, 0, 0), (0, 0, 0, 1), (1, 3, 1)))
        self.assertAlmostEqual(pos[0], 1.0)
        self.assertAlmostEqual(pos[2], 1.0)
        self.assertEqual(scl, (2, 6, 2))
        self.assertTrue(rotmath.lossy_scale((1, 2, 1), q))
        self.assertFalse(rotmath.lossy_scale((2, 2, 2), q))
        self.assertFalse(rotmath.lossy_scale((1, 2, 1), (0, 0, 0, 1)))


# ======================================================================== axes (docs/06 §5.4, axischeck/axes.py)

def _axis_quat(axis, deg):
    h = math.radians(deg) / 2.0
    s = math.sin(h)
    return (axis[0] * s, axis[1] * s, axis[2] * s, math.cos(h))


def _close(a, b, eps=1e-9):
    return all(abs(i - j) < eps for i, j in zip(a, b))


def _mx(v):
    return (-v[0], v[1], v[2])


def _neg(v):
    return tuple(-t for t in v)


class TestAxes(unittest.TestCase):
    N = 500

    def test_section_5_4_rules(self):
        rnd = random.Random(1)
        ok = dict.fromkeys(('cocos_is_YZX', 'fwd_child', 'up_child', 'fwd_nochild_opposite', 'code_fwd',
                            'code_right', 'code_up', 'parent_child', 'euler', 'world_pos'), 0)
        for _ in range(self.N):
            ex, ey, ez = (rnd.uniform(-180, 180) for _ in range(3))
            qc = rotmath.cocos_from_euler(ex, ey, ez)
            yzx = rotmath.qmul(rotmath.qmul(_axis_quat((0, 1, 0), ey), _axis_quat((0, 0, 1), ez)),
                               _axis_quat((1, 0, 0), ex))
            ok['cocos_is_YZX'] += rotmath.same_rotation(qc, yzx, 1e-12)
            q = rotmath.unity_euler_to_quat(ex, ey, ez)
            qx = axes.quaternion(q)
            qxc = axes.camera_light_rotation(q)
            fwd, up, right = (rotmath.qrot(q, v) for v in ((0, 0, 1), (0, 1, 0), (1, 0, 0)))
            ok['fwd_child'] += _close(axes.vector(fwd), rotmath.qrot(qxc, (0, 0, -1)))
            ok['up_child'] += _close(axes.vector(up), rotmath.qrot(qxc, (0, 1, 0)))
            ok['fwd_nochild_opposite'] += _close(axes.vector(fwd), _neg(rotmath.qrot(qx, (0, 0, -1))))
            ok['code_fwd'] += _close(axes.vector(fwd), axes.forward(qx))              # transform.forward = -node.forward
            ok['code_right'] += _close(axes.vector(right), _neg(rotmath.qrot(qx, (1, 0, 0))))
            ok['code_up'] += _close(axes.vector(up), rotmath.qrot(qx, (0, 1, 0)))
            p = rotmath.unity_euler_to_quat(*(rnd.uniform(-180, 180) for _ in range(3)))
            ok['parent_child'] += rotmath.same_rotation(axes.quaternion(rotmath.qmul(p, q)),
                                                        rotmath.qmul(axes.quaternion(p), qx), 1e-12)
            ok['euler'] += rotmath.same_rotation(rotmath.cocos_from_euler(*axes.euler((ex, ey, ez))), qx, 1e-9)
            # TRS world tính bên Unity rồi đổi trục = đổi trục từng TRS local rồi ghép bên Cocos.
            par = ((rnd.uniform(-5, 5), rnd.uniform(-5, 5), rnd.uniform(-5, 5)), p, (1.5, 1.5, 1.5))
            loc = ((rnd.uniform(-5, 5), rnd.uniform(-5, 5), rnd.uniform(-5, 5)), q, (1, 2, 3))
            uw = rotmath.compose_trs(par, loc)
            cw = rotmath.compose_trs(axes.trs(*par), axes.trs(*loc))
            ok['world_pos'] += _close(axes.position(uw[0]), cw[0], 1e-9) and rotmath.same_rotation(
                axes.quaternion(uw[1]), cw[1], 1e-12)
        self.assertEqual(ok, dict.fromkeys(ok, self.N))

    def test_euler_shortcut_only_when_x_or_z_zero(self):
        rnd = random.Random(2)

        def stats(cond):
            good = 0
            for _ in range(2000):
                ex, ey, ez = (rnd.uniform(-180, 180) for _ in range(3))
                if cond == 'x0':
                    ex = 0
                if cond == 'z0':
                    ez = 0
                want = axes.quaternion(rotmath.unity_euler_to_quat(ex, ey, ez))
                good += rotmath.same_rotation(rotmath.cocos_from_euler(ex, -ey, -ez), want, 1e-9)
            return good
        self.assertEqual(stats('x0'), 2000)
        self.assertEqual(stats('z0'), 2000)
        self.assertLess(stats('any'), 100)

    def test_vectors_and_angle_axis(self):
        def cross(a, b):
            return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
        a, b = (0.3, -1.2, 0.7), (1.1, 0.4, -0.5)
        self.assertTrue(_close(axes.vector(cross(a, b)), _neg(cross(axes.vector(a), axes.vector(b)))))
        v = (0.2, 0.9, -0.4)
        n = math.sqrt(sum(t * t for t in v))
        v = tuple(t / n for t in v)
        angle, axis = axes.angle_axis(35, v)
        self.assertEqual(angle, -35)
        self.assertTrue(rotmath.same_rotation(axes.quaternion(_axis_quat(v, 35)), _axis_quat(axis, angle), 1e-12))
        self.assertEqual(axes.position((1, 2, 3)), (-1, 2, 3))
        self.assertEqual(axes.scale((1, 2, 3)), (1, 2, 3))
        self.assertEqual(axes.quaternion((0.1, 0.2, 0.3, 0.9)), (0.1, -0.2, -0.3, 0.9))
        self.assertTrue(axes.needs_flip_child(20) and axes.needs_flip_child(108))
        self.assertFalse(axes.needs_flip_child(23))
        self.assertEqual(axes.CHILD_EULER, (0.0, 180.0, 0.0))

    def test_mirror_z_rejected(self):
        with self.assertRaises(cli.UserError) as cm:
            axes.position((1, 2, 3), mirror='z')
        self.assertIn('chưa hỗ trợ', str(cm.exception))
        with self.assertRaises(cli.UserError):
            axes.check_mirror('y')
        self.assertEqual(axes.check_mirror('X'), 'x')


# ======================================================================== color (docs/06 §5, axischeck/light.py)

def _srgb_dec(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _srgb_enc(v):
    v = min(max(v, 0.0), 1.0)
    return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


class TestColor(unittest.TestCase):
    def test_section_5_6_numbers(self):
        # §5.6: (1, 0.957, 0.839) -> (255, 234, 180). Ví dụ trong docs làm tròn bình phương 3 chữ số
        # (0.916, 0.704), nên so ±1; công thức đúng thì kiểm chính xác bên dưới.
        for src in ((1, 0.957, 0.839), (1, 0.95686275, 0.8392157)):
            rgb, k = color.light_color(src)
            self.assertEqual(k, 1.0)
            self.assertTrue(all(abs(a - b) <= 1 for a, b in zip(rgb, (255, 234, 180))), rgb)
            self.assertEqual(rgb, tuple(round(v * v * 255) for v in src))
        self.assertEqual(color.light_color((0.5, 0.25, 0.0)), ((255, 64, 0), 0.25))
        self.assertAlmostEqual(color.illuminance_start(1, 'linear-lit'), 3.0, delta=0.02)
        self.assertAlmostEqual(color.illuminance_start(1, 'standard-gamma'), math.pi * 0.78 ** 2)
        self.assertAlmostEqual(color.illuminance_start(2, 'lambert-gamma'), math.pi * 4)
        self.assertEqual(color.illuminance_start(1.3, 'custom'), 1.3)
        # Để nguyên 1.69 với đèn I = 1: mặt trắng ~187/255 thay vì ~250/255.
        self.assertEqual(round(color.cocos_lit_display(1, 0, 1, 1.69) * 255), 187)
        self.assertEqual(round(color.cocos_lit_display(1, 0, 1, color.illuminance_start(1, 'linear-lit')) * 255), 250)
        # Ambient 0.4: Unity ~100, Cocos chép thẳng 161, bình phương 102.
        self.assertEqual(round(color.cocos_lit_display(1, 0.4) * 255), 161)
        self.assertEqual(round(color.cocos_lit_display(1, color.flat_ambient((0.4, 0.4, 0.4), 1)[0]) * 255), 102)
        self.assertEqual((color.ambient_k('lambert-gamma'), color.ambient_k('linear-lit'),
                          color.ambient_k('standard-gamma')), (1.0, 0.96, 0.61))
        with self.assertRaises(cli.UserError):
            color.ambient_k('pbr')

    def test_agrees_with_light_py_model(self):
        # Bảng của axischeck/light.py: ambient chỉ có ambient, albedo trắng.
        for amb, unity_gamma, unity_linear in ((0.212, 54, 53), (0.4, 102, 100), (0.8196, 209, 205)):
            self.assertEqual(round(amb * 255), unity_gamma)
            self.assertEqual(round(_srgb_enc(0.96 * _srgb_dec(amb)) * 255), unity_linear)
            sky_g = color.flat_ambient((amb,) * 3, color.ambient_k('lambert-gamma'))[0]
            sky_l = color.flat_ambient((amb,) * 3, color.ambient_k('linear-lit'))[0]
            self.assertEqual(round(color.cocos_lit_display(1, sky_g) * 255), unity_gamma)
            self.assertLessEqual(abs(round(color.cocos_lit_display(1, sky_l) * 255) - unity_linear), 1)
        # Đèn ấm (1, 0.957, 0.839), I = 1, project Linear: Unity [250, 240, 210], Cocos bình phương [250, 239, 210].
        c = (1, 0.95686275, 0.8392157)
        rgb, k = color.light_color(c)
        illum = color.illuminance_start(1, 'linear-lit') * k
        cocos = [round(color.cocos_lit_display(1, 0, v / 255.0, illum) * 255) for v in rgb]
        unity = [round(_srgb_enc(0.96 * _srgb_dec(v)) * 255) for v in c]
        self.assertEqual(unity, [250, 240, 210])
        self.assertEqual(cocos, [250, 239, 210])
        raw = [round(color.cocos_lit_display(1, 0, v, illum) * 255) for v in c]
        self.assertEqual(raw, [250, 244, 229])                      # chép thẳng: nhạt màu
        # Đèn trắng chỉ có trực tiếp: illum = I -> 144, illum = π·I -> 255.
        self.assertEqual(round(color.cocos_lit_display(1, 0, 1, 1.0) * 255), 144)
        self.assertEqual(round(color.cocos_lit_display(1, 0, 1, math.pi) * 255), 255)

    def test_trilight_and_fit(self):
        sky, ground = color.trilight_ambient((0.6, 0.6, 0.7), (0.5, 0.5, 0.5), (0.2, 0.3, 0.1), 0.96)
        eq = [0.96 * 0.5 * 0.5] * 3
        for s, g, e in zip(sky, ground, eq):
            self.assertAlmostEqual((s + g) / 2, e)
        # Fit: sinh pixel từ mô hình Cocos rồi suy ngược phải ra đúng tham số.
        sky_c, ground_c, lc, illum, ny = (0.30, 0.25, 0.35), (0.10, 0.12, 0.08), (1.0, 0.8, 0.6), 2.4, 0.6
        d_up = [color.cocos_lit_display(1, s) for s in sky_c]
        d_down = [color.cocos_lit_display(1, g) for g in ground_c]
        amb = color.hemisphere_ambient(sky_c, ground_c, ny)
        d_l = [color.cocos_lit_display(1, a, v, illum) for a, v in zip(amb, lc)]
        fit = color.fit_from_measure(d_up, d_down, d_l, ny)
        for a, b in zip(fit['sky_color'], sky_c):
            self.assertAlmostEqual(a, b)
        for a, b in zip(fit['ground_albedo'], ground_c):
            self.assertAlmostEqual(a, b)
        self.assertAlmostEqual(fit['illuminance'], illum)
        self.assertEqual(fit['light_color'], (255, 204, 153))

    def test_section_5_5_and_units(self):
        self.assertAlmostEqual(color.overlay_alpha_linear(0.5), 0.27, places=2)
        self.assertAlmostEqual(color.lux_to_ldr(100000), 2.6042, places=4)
        self.assertAlmostEqual(color.lux_to_ldr(80000), 2.0833, places=4)
        self.assertAlmostEqual(color.ldr_to_lux(1), 38400)
        self.assertEqual(color.color32(0x80FF4020), (0x20, 0x40, 0xFF, 0x80))
        self.assertEqual(color.color_to255({'r': '1', 'g': '0.5', 'b': '-1', 'a': '2'}), (255, 128, 0, 255))
        self.assertEqual(color.to255(0.2), 51)
        self.assertAlmostEqual(color.from255(51), 0.2)
        self.assertEqual(color.rgba((0.1, 0.2, 0.3)), (0.1, 0.2, 0.3, 1.0))
        self.assertEqual((color.color_space('1'), color.color_space(0)), ('linear', 'gamma'))
        self.assertEqual(color.light_color((0, 0, 0)), ((0, 0, 0), 0.0))

    def test_to255_infinity_and_nan(self):
        # _CameraFadeParams của Particles/Standard Unlit: {r: 0, g: Infinity, ...}
        self.assertEqual(color.color_to255({'r': '0', 'g': 'Infinity', 'b': '-Infinity', 'a': 'NaN'}), (0, 255, 0, 0))
        self.assertEqual(color.to255(float('inf')), 255)
        self.assertEqual(color.to255(float('nan')), 0)


# ======================================================================== builtin_shaders

class TestBuiltinShaders(unittest.TestCase):
    def test_docs_3_4_entries(self):
        expected = {10770: 'UI/Default', 10753: 'Sprites/Default', 10754: 'Sprites-Default',
                    10750: 'Unlit/Transparent', 10751: 'Unlit/Transparent Cutout', 10752: 'Unlit/Texture',
                    10755: 'Unlit/Color', 200: 'Legacy Shaders/Particles/Additive',
                    203: 'Legacy Shaders/Particles/Alpha Blended', 210: 'Particles/Standard Surface',
                    211: 'Particles/Standard Unlit', 10720: 'Mobile/Particles/Additive',
                    10721: 'Mobile/Particles/Alpha Blended', 45: 'Standard (Specular setup)', 46: 'Standard',
                    103: 'Skybox/Cubemap', 106: 'Skybox/Procedural', 10304: 'Default-Skybox'}
        for fid, name in expected.items():
            self.assertEqual(bs.lookup(F, fid).name, name, fid)
        self.assertEqual(bs.lookup(F, '10770').family, 'ui')
        self.assertEqual(bs.lookup(F, 10304).kind, 'material')

    def test_families_and_names(self):
        self.assertEqual(bs.lookup(F, 202).name, 'Legacy Shaders/Particles/Additive (Soft)')
        self.assertEqual(bs.lookup(F, 202).particle_tech, 'add-smooth')
        self.assertEqual(bs.family(F, 7), 'lambert')
        self.assertEqual(bs.family(F, 6), 'vertexlit')
        self.assertEqual(bs.family(name='universal render pipeline/lit'), 'standard')
        self.assertEqual(bs.family(name='Universal Render Pipeline/Unlit'), 'unlit')
        self.assertEqual(bs.by_name('Sprites/Default').file_id, 10753)
        self.assertEqual(bs.lookup(bs.DEFAULT_RESOURCES_GUID, 10202).name, 'Cube')
        self.assertEqual(bs.lookup_ref({'fileID': '10210', 'guid': bs.DEFAULT_RESOURCES_GUID}).kind, 'mesh')
        self.assertIsNone(bs.lookup(F, 99999))
        self.assertIsNone(bs.lookup('x' * 32, 46))
        self.assertIsNone(bs.lookup(F, 'abc'))
        self.assertIsNone(bs.family(name='Custom/Toon'))
        self.assertTrue(bs.is_builtin_guid(F))
        self.assertEqual({k: bs.SHADER_FAMILY[k] for k in (46, 45, 7, 6)},
                         {46: 'standard', 45: 'standard', 7: 'lambert', 6: 'vertexlit'})
        self.assertEqual(bs.LEGACY_PARTICLE[200], 'add')
        self.assertEqual(bs.LEGACY_PARTICLE[203], 'alpha-blend')

    def test_unverified_builtins(self):
        self.assertEqual(bs.lookup(F, 108).family, 'skybox')
        self.assertEqual((bs.lookup(F, 10905).kind, bs.lookup(F, 10905).name), ('sprite', 'UISprite'))
        self.assertEqual(bs.lookup(bs.DEFAULT_RESOURCES_GUID, 10102).name, 'Arial')
        self.assertEqual(bs.lookup(bs.DEFAULT_RESOURCES_GUID, 10001).kind, 'texture')
        self.assertFalse(any(bs.lookup(g, f).verified for g, f in ((F, 108), (F, 10907))))


# ======================================================================== cli

class TestCli(unittest.TestCase):
    def test_broken_pipe_is_not_an_error(self):
        def closed(_argv):
            raise BrokenPipeError(32, 'Broken pipe')
        saved = sys.stdout
        sys.stdout = io.StringIO()          # không có fileno: không dup2 vào stdout thật của test
        try:
            self.assertEqual(cli.run(closed, []), 0)
        finally:
            sys.stdout = saved

    def test_unitypy_lazy_dependencies_map_to_pip_names(self):
        self.assertEqual(cli.PACKAGES['astc_encoder'], 'astc-encoder-py')

        def missing(_argv):
            raise ModuleNotFoundError("No module named 'texture2ddecoder'", name='texture2ddecoder')
        saved = sys.stderr
        sys.stderr = io.StringIO()
        try:
            self.assertEqual(cli.run(missing, []), 3)
            self.assertIn('"texture2ddecoder"', sys.stderr.getvalue())
        finally:
            sys.stderr = saved


if __name__ == '__main__':
    unittest.main()
