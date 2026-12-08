"""Test ghép core/ (phía Unity) với cocos/ (phía Cocos): hai bên phải cho cùng kết quả ở chỗ chồng nhau,
và các helper dùng chung cho lệnh inspect / apk / check / convert.

Chỉ dùng dữ liệu tổng hợp (fixture trong tests/fixtures/core hoặc sinh trong thư mục tạm).
"""
import os
import random
import shutil
import tempfile
import unittest

from unity2cocos.core import axes
from unity2cocos.core import builtin_shaders as bs
from unity2cocos.core import cli
from unity2cocos.core import guid_index
from unity2cocos.core import rotmath
from unity2cocos.core import unity_tree
from unity2cocos.core import unity_yaml as uy
from unity2cocos.cocos import cc_scene, cocos_assets, gltf, ids, jsonio, quat

FIX_CORE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures', 'core')

LIT_SHADER = '''// Shader "Commented/Out"
Shader "Universal Render Pipeline/Lit"
{
    Properties
    {
        _WorkflowMode("WorkflowMode", Float) = 1.0
        [MainTexture] _BaseMap("Albedo", 2D) = "white" {}
        [MainColor] _BaseColor("Color", Color) = (1,1,1,1)
        _Cutoff("Alpha Cutoff", Range(0.0, 1.0)) = 0.5
        [HDR] _EmissionColor("Color", Color) = (0,0,0)
        [Toggle(_RECEIVE_SHADOWS_OFF)] [NoScaleOffset] _ReceiveShadows("Receive Shadows", Float) = 1.0
        /* [MainColor] _Fake("Fake", Color) = (1,1,1,1) */
        [HideInInspector] _Color("Base Color", Color) = (1, 1, 1, 1)
        [HideInInspector] _MainTex("BaseMap", 2D) = "white" {}
    }
    SubShader { Tags { "RenderType" = "Opaque" } Pass { } }
    FallBack "Hidden/Universal Render Pipeline/FallbackError"
}
'''

TOON_SHADER = '''Shader "Custom/Toon" {
  Properties {
    _Tint ("Tint", Color) = (1,0,0,1)
    _Ramp ("Ramp", 2D) = "gray" {}
  }
  SubShader { Pass { } }
}
'''

MAT_V3 = '''%YAML 1.1
%TAG !u! tag:unity3d.com,2011:
--- !u!21 &2100000
Material:
  serializedVersion: 8
  m_Name: Wall
  m_Shader: {fileID: 4800000, guid: a1000000000000000000000000000001, type: 3}
  m_ValidKeywords:
  - _EMISSION
  m_InvalidKeywords:
  - _OLD_KEYWORD
  m_SavedProperties:
    serializedVersion: 3
    m_TexEnvs:
    - _BaseMap:
        m_Texture: {fileID: 2800000, guid: a2000000000000000000000000000002, type: 3}
        m_Scale: {x: 2, y: 3}
        m_Offset: {x: 0.5, y: 0}
    - _MainTex:
        m_Texture: {fileID: 0}
        m_Scale: {x: 1, y: 1}
        m_Offset: {x: 0, y: 0}
    m_Ints: []
    m_Floats:
    - _Cutoff: 0.5
    - _Smoothness: 0.25
    m_Colors:
    - _BaseColor: {r: 0.66, g: 0.109, b: 0.152, a: 1}
    - _Color: {r: 0.906, g: 0.906, b: 0.906, a: 1}
    - _EmissionColor: {r: 2, g: 1, b: 0, a: 1}
'''

MAT_V2 = '''%YAML 1.1
%TAG !u! tag:unity3d.com,2011:
--- !u!21 &2100000
Material:
  serializedVersion: 6
  m_Name: Old
  m_Shader: {fileID: 46, guid: 0000000000000000f000000000000000, type: 0}
  m_ShaderKeywords: _EMISSION _NORMALMAP
  m_SavedProperties:
    serializedVersion: 2
    m_TexEnvs:
    - first:
        name: _MainTex
      second:
        m_Texture: {fileID: 2800000, guid: a2000000000000000000000000000002, type: 3}
        m_Scale: {x: 1, y: 1}
        m_Offset: {x: 0, y: 0.25}
    m_Floats:
    - first:
        name: _Glossiness
      second: 0.5
    m_Colors:
    - first:
        name: _Color
      second: {r: 1, g: 0.5, b: 0.25, a: 0.75}
'''


def write(path, text, newline='\n'):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline=newline) as fh:
        fh.write(text)


def unity_meta(path, guid):
    write(path + '.meta', f'fileFormatVersion: 2\nguid: {guid}\n')


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='u2c-int-')
        guid_index.clear_cache()

    def tearDown(self):
        guid_index.clear_cache()
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestSharedMath(unittest.TestCase):
    """core.rotmath và cocos.quat là hai bản port của Quat.fromEuler/toEuler: phải trùng nhau."""

    def test_euler_ports_agree(self):
        rnd = random.Random(11)
        for _ in range(500):
            e = tuple(rnd.uniform(-180, 180) for _ in range(3))
            a = rotmath.cocos_from_euler(*e)
            b = quat.from_euler(*e)
            for x, y in zip(a, b):
                self.assertAlmostEqual(x, y, places=12)
            for x, y in zip(rotmath.cocos_to_euler(a), quat.to_euler(a)):
                self.assertAlmostEqual(x, y, places=9)
        self.assertEqual(rotmath.qmul((0.1, 0.2, 0.3, 0.9), (0.4, -0.1, 0.2, 0.8)),
                         quat.multiply((0.1, 0.2, 0.3, 0.9), (0.4, -0.1, 0.2, 0.8)))

    def test_gltf_axes_agree(self):
        v, q = (1.5, -2.0, 3.25), (0.1, 0.2, 0.3, 0.927)
        self.assertEqual(gltf.unity_pos(v), axes.position(v))
        self.assertEqual(gltf.unity_quat(q), axes.quaternion(q))
        self.assertEqual(gltf.check_mirror('X'), 'x')
        for bad in ('z', 'y'):
            with self.assertRaises(cli.UserError) as g:
                gltf.check_mirror(bad)
            with self.assertRaises(cli.UserError) as a:
                axes.check_mirror(bad)
            self.assertEqual(str(g.exception), str(a.exception))
        with self.assertRaisesRegex(cli.UserError, 'chưa hỗ trợ'):
            gltf.check_mirror('z')


class TestUnityToCocosNode(TempDirCase):
    """Cây Unity -> world TRS -> axes -> node Cocos (Doc): quaternion và Euler giữ đúng phép quay."""

    def test_tree_world_to_cocos_node(self):
        tree = unity_tree.load_tree(os.path.join(FIX_CORE, 'Main.unity'))
        doc = cocos_assets.new_prefab_doc('Level')
        root = doc.node('Level')
        count = 0
        for node, _depth in tree.walk():
            pos, rot, scl = node.world()
            cpos, crot, cscl = axes.trs(pos, rotmath.qnormalize(rot), scl)
            i = doc.node(f'n{count}', root, pos=cpos, rot=crot, scale=cscl)
            o = doc.obj(i)
            got = (o['_lrot']['x'], o['_lrot']['y'], o['_lrot']['z'], o['_lrot']['w'])
            self.assertTrue(quat.same_rotation(quat.normalize(got), crot, 1e-9), node.path())
            # _euler phải là Quat.toEuler của chính quaternion đã ghi
            e = o['_euler']
            self.assertTrue(quat.same_rotation(quat.from_euler(e['x'], e['y'], e['z']), crot, 1e-6), node.path())
            count += 1
        self.assertGreater(count, 3)
        self.assertEqual(doc.check_tree(), [])

    def test_zero_quaternion(self):
        text = ('--- !u!1 &1\nGameObject:\n  m_Component:\n  - component: {fileID: 2}\n  m_Name: A\n'
                '--- !u!4 &2\nTransform:\n  m_GameObject: {fileID: 1}\n  m_LocalRotation: {x: 0, y: 0, z: 0, w: 0}\n'
                '  m_LocalPosition: {x: 1, y: 0, z: 0}\n  m_LocalScale: {x: 1, y: 1, z: 1}\n  m_Children:\n'
                '  - {fileID: 4}\n  m_Father: {fileID: 0}\n'
                '--- !u!1 &3\nGameObject:\n  m_Component:\n  - component: {fileID: 4}\n  m_Name: B\n'
                '--- !u!4 &4\nTransform:\n  m_GameObject: {fileID: 3}\n  m_LocalRotation: {x: 0, y: 0.7071068, z: 0, w: 0.7071068}\n'
                '  m_LocalPosition: {x: 0, y: 0, z: 2}\n  m_LocalScale: {x: 1, y: 1, z: 1}\n  m_Children: []\n'
                '  m_Father: {fileID: 2}\n')
        path = os.path.join(self.tmp, 'Zero.unity')
        write(path, '%YAML 1.1\n%TAG !u! tag:unity3d.com,2011:\n' + text)
        tree = unity_tree.load_tree(path)
        b = tree.find(name='B')[0]
        self.assertEqual(b.parent.rot, (0.0, 0.0, 0.0, 0.0))                  # dữ liệu thô giữ nguyên
        pos, rot, _ = b.world()
        self.assertTrue(rotmath.same_rotation(rot, (0.0, 0.7071068, 0.0, 0.7071068), 1e-6))
        self.assertAlmostEqual(pos[2], 2.0, places=6)
        doc = cocos_assets.new_prefab_doc('Z')
        root = doc.node('Z')
        with self.assertRaisesRegex(cli.UserError, 'quaternion'):
            doc.node('bad', root, rot=(0, 0, 0, 0))

    def test_bind_pose_matrix(self):
        body = uy.UnityFile(text='--- !u!43 &1\nMesh:\n  m_BindPose:\n  - e00: 1\n    e01: 0\n    e02: 0\n'
                                 '    e03: -1.5\n    e10: 0\n    e11: 1\n    e12: 0\n    e13: 0.5\n    e20: 0\n'
                                 '    e21: 0\n    e22: 1\n    e23: 2\n    e30: 0\n    e31: 0\n    e32: 0\n    e33: 1\n'
                            ).docs[0].body
        m = uy.matrix4(body['m_BindPose'][0])
        self.assertEqual(m[0][3], -1.5)
        self.assertEqual(m[2][3], 2.0)
        self.assertEqual(gltf.unity_matrix(m)[0][3], 1.5)                    # lật X: S·M·S
        self.assertEqual(uy.matrix4({})[3][3], 1.0)
        with self.assertRaises(cli.UserError):
            uy.matrix4(None)

    def test_euler_route_matches_quaternion_route(self):
        rnd = random.Random(5)
        for _ in range(200):
            e = (rnd.uniform(-90, 90), rnd.uniform(-180, 180), rnd.uniform(-180, 180))
            q = axes.euler_to_quaternion(e)
            ce = axes.euler(e)
            self.assertTrue(quat.same_rotation(quat.from_euler(*ce), q, 1e-9), e)


class TestMaterialHelpers(TempDirCase):
    def test_material_properties_v3_and_keywords(self):
        body = uy.UnityFile(text=MAT_V3).of_class(21)[0].body
        props = uy.material_properties(body)
        self.assertEqual(props['unparsed'], 0)
        self.assertEqual(props['textures']['_BaseMap']['scale'], (2.0, 3.0))
        self.assertEqual(props['textures']['_BaseMap']['offset'], (0.5, 0.0))
        self.assertEqual(uy.ref_guid(props['textures']['_BaseMap']['texture']), 'a2000000000000000000000000000002')
        self.assertEqual(props['floats'], {'_Cutoff': 0.5, '_Smoothness': 0.25})
        self.assertEqual(props['ints'], {})
        self.assertEqual(props['colors']['_BaseColor'], (0.66, 0.109, 0.152, 1.0))
        self.assertEqual(props['colors']['_EmissionColor'][0], 2.0)            # HDR giữ nguyên
        self.assertEqual(uy.material_keywords(body), (['_EMISSION'], ['_OLD_KEYWORD']))

    def test_material_properties_v2_and_unitypy_pairs(self):
        body = uy.UnityFile(text=MAT_V2).of_class(21)[0].body
        props = uy.material_properties(body)
        self.assertEqual(props['textures']['_MainTex']['offset'], (0.0, 0.25))
        self.assertEqual(props['floats'], {'_Glossiness': 0.5})
        self.assertEqual(props['colors']['_Color'], (1.0, 0.5, 0.25, 0.75))
        self.assertEqual(uy.material_keywords(body), (['_EMISSION', '_NORMALMAP'], []))
        # typetree UnityPy: cặp (tên, giá trị); bản cũ tên là {name: ...}
        typetree = {'m_SavedProperties': {
            'm_TexEnvs': [({'name': '_MainTex'}, {'m_Texture': {'m_FileID': 0, 'm_PathID': 7},
                                                  'm_Scale': {'x': 1.0, 'y': 1.0}, 'm_Offset': {'x': 0.0, 'y': 0.0}})],
            'm_Floats': [('_Cutoff', 0.3)],
            'm_Colors': [('_BaseColor', {'r': 0.5, 'g': 0.5, 'b': 0.5, 'a': 1.0}), ('_Bad', 3)],
        }, 'm_ValidKeywords': [], 'm_ShaderKeywords': '_IGNORED'}
        props = uy.material_properties(typetree)
        self.assertEqual(props['textures']['_MainTex']['texture'], {'m_FileID': 0, 'm_PathID': 7})
        self.assertEqual(props['floats'], {'_Cutoff': 0.3})
        self.assertEqual(props['colors'], {'_BaseColor': (0.5, 0.5, 0.5, 1.0)})
        self.assertEqual(props['unparsed'], 1)
        self.assertEqual(uy.material_keywords(typetree), ([], []))
        self.assertEqual(uy.material_properties(None)['textures'], {})

    def test_shader_source_and_main_property(self):
        name, props = bs.parse_shader_source(LIT_SHADER)
        self.assertEqual(name, 'Universal Render Pipeline/Lit')
        names = [p.name for p in props]
        self.assertNotIn('_Fake', names)
        self.assertEqual(names[:3], ['_WorkflowMode', '_BaseMap', '_BaseColor'])
        cutoff = props[names.index('_Cutoff')]
        self.assertEqual(cutoff.type, 'Range(0.0, 1.0)')
        self.assertEqual(props[names.index('_ReceiveShadows')].attributes,
                         ['Toggle(_RECEIVE_SHADOWS_OFF)', 'NoScaleOffset'])
        # Material.color của Unity: [MainColor] thắng _Color (claim YG/apk_export_room.py:43-45)
        self.assertEqual(bs.main_color_property(props), '_BaseColor')
        self.assertEqual(bs.main_texture_property(props), '_BaseMap')
        _, toon = bs.parse_shader_source(TOON_SHADER)
        self.assertIsNone(bs.main_color_property(toon))
        self.assertIsNone(bs.main_texture_property(toon))
        self.assertEqual(bs.main_color_property(None), '_Color')               # built-in: không có source
        self.assertEqual(bs.main_color_property([('_Color', []), ('_Tint', ['MainColor'])]), '_Tint')
        self.assertEqual(bs.main_texture_property([('_MainTex', ())]), '_MainTex')
        # shader AssetRipper dịch ngược: mất [MainColor], vẫn còn _Color [HideInInspector] -> _BaseColor
        ripped = [('_BaseMap', []), ('_BaseColor', []), ('_MainTex', ['HideInInspector']),
                  ('_Color', ['HideInInspector'])]
        self.assertEqual(bs.main_color_property(ripped), '_BaseColor')
        self.assertEqual(bs.main_texture_property(ripped), '_BaseMap')
        self.assertEqual(bs.main_color_property([('_Color', [])]), '_Color')
        # bản build (UnityPy): m_Flags -> attribute (MainTexture 128, MainColor 256, HDR 16, HideInInspector 1)
        built = [(n, bs.flag_attributes(f)) for n, f in (('_BaseMap', 128), ('_BaseColor', 256),
                                                         ('_EmissionColor', 16), ('_Color', 1))]
        self.assertEqual(bs.main_color_property(built), '_BaseColor')
        self.assertEqual(bs.flag_attributes(17), ['HideInInspector', 'HDR'])
        self.assertEqual(bs.flag_attributes(None), [])

    def test_guid_index_shader_info(self):
        root = os.path.join(self.tmp, 'Proj')
        os.makedirs(os.path.join(root, 'ProjectSettings'))
        lit = os.path.join(root, 'Library', 'PackageCache', 'com.unity.render-pipelines.universal@1.0.0',
                           'Shaders', 'Lit.shader')
        write(lit, LIT_SHADER, newline='\r\n')
        unity_meta(lit, 'a1000000000000000000000000000001')
        graph = os.path.join(root, 'Assets', 'Shaders', 'Water.shadergraph')
        write(graph, '{}')
        unity_meta(graph, 'a3000000000000000000000000000003')
        mat = os.path.join(root, 'Assets', 'Materials', 'Wall.mat')
        write(mat, MAT_V3)
        unity_meta(mat, 'a4000000000000000000000000000004')
        idx = guid_index.load(mat)
        body = uy.load(mat).of_class(21)[0].body
        ref = body['m_Shader']
        info = idx.shader_info(uy.ref_guid(ref), uy.ref_id(ref))
        self.assertEqual(info.name, 'Universal Render Pipeline/Lit')
        self.assertEqual(info.family, 'standard')
        self.assertFalse(info.builtin)
        self.assertIs(idx.shader_info(uy.ref_guid(ref)), info)                  # cache
        props = uy.material_properties(body)
        main = bs.main_color_property(info.properties)
        self.assertEqual(props['colors'][main], (0.66, 0.109, 0.152, 1.0))
        std = idx.shader_info(bs.BUILTIN_EXTRA_GUID, '46')
        self.assertEqual((std.name, std.family, std.builtin, std.properties), ('Standard', 'standard', True, None))
        self.assertEqual(bs.main_color_property(std.properties), '_Color')
        unknown = idx.shader_info(bs.BUILTIN_EXTRA_GUID, 99999)
        self.assertTrue(unknown.builtin)
        self.assertIsNone(unknown.name)
        sg = idx.shader_info('a3000000000000000000000000000003')
        self.assertIsNone(sg.name)
        self.assertTrue(sg.path.endswith('Water.shadergraph'))
        # shader text của ScriptedImporter (đuôi khác .shader) và file nhị phân
        toon = os.path.join(root, 'Assets', 'Shaders', 'Toon.generatedshader')
        write(toon, TOON_SHADER)
        unity_meta(toon, 'a5000000000000000000000000000005')
        blob = os.path.join(root, 'Assets', 'Shaders', 'Blob.compiled')
        os.makedirs(os.path.dirname(blob), exist_ok=True)
        with open(blob, 'wb') as fh:
            fh.write(b'\x00\x01Shader "x"\x00')
        unity_meta(blob, 'a6000000000000000000000000000006')
        guid_index.clear_cache()
        idx = guid_index.load(mat)
        t = idx.shader_info('a5000000000000000000000000000005')
        self.assertEqual(t.name, 'Custom/Toon')
        self.assertEqual([p.name for p in t.properties], ['_Tint', '_Ramp'])
        self.assertIsNone(t.family)
        b = idx.shader_info('a6000000000000000000000000000006')
        self.assertEqual((b.name, b.properties), (None, None))
        self.assertIsNone(idx.shader_info('f' * 32))
        self.assertIsNone(idx.shader_info(None))


class TestCocosIndexes(TempDirCase):
    def make_project(self):
        root = os.path.join(self.tmp, 'cocos')
        os.makedirs(os.path.join(root, 'assets'))
        jsonio.write(os.path.join(root, 'package.json'), {'name': 'demo', 'uuid': ids.stable_uuid('proj')})
        return root

    def test_uuid_index_and_asset_refs(self):
        root = self.make_project()
        db = cocos_assets.AssetDB(root)
        db.ensure_dir('img')
        from unity2cocos.tests.test_cocos import make_png
        make_png(db.abs('img/a.png'), 4, 2)
        db.write_image_meta('img/a.png')
        model = {'ver': '2.3.14', 'importer': 'gltf', 'imported': True, 'uuid': ids.stable_uuid('m'),
                 'files': [], 'userData': {},
                 'subMetas': {'abcde': {'importer': 'gltf-mesh', 'uuid': ids.stable_uuid('m') + '@abcde',
                                        'subMetas': {'fghij': {'importer': 'gltf-material',
                                                               'uuid': ids.stable_uuid('m') + '@fghij'}}}}}
        jsonio.write(db.abs('img/m.glb') + '.meta', model)
        index = db.uuid_index()
        u = db.uuid('img/a.png')
        self.assertEqual(index[u].importer, 'image')
        self.assertEqual(index[ids.sprite_frame_uuid(u)].importer, 'sprite-frame')
        self.assertEqual(index[ids.texture_uuid(u)].importer, 'texture')
        self.assertTrue(index[ids.texture_uuid(u)].path.endswith('/assets/img/a.png'))
        self.assertEqual(index[ids.stable_uuid('m') + '@fghij'].importer, 'gltf-material')
        self.assertEqual(index[db.uuid('img')].importer, 'directory')

        doc = cocos_assets.new_prefab_doc('P')
        n = doc.node('P')
        doc.ui_transform(n)
        doc.sprite(n, ids.sprite_frame_uuid(u))
        found = [(cc_scene.format_path(p), x, t) for o in doc.data for p, x, t in cc_scene.iter_asset_refs(o)]
        self.assertIn(('_spriteFrame', ids.sprite_frame_uuid(u), 'cc.SpriteFrame'), found)
        self.assertTrue(all(x in index for _p, x, _t in found))

        write(db.abs('img/bad.png') + '.meta', '{ not json')
        with self.assertRaises(cli.UserError):
            db.uuid_index()
        tally = cli.Tally()
        index = db.uuid_index(tally)
        self.assertIn(u, index)
        self.assertEqual(tally.counts, {'meta không đọc được': 1})
        with self.assertRaises(cli.UserError):
            cocos_assets.index_metas(os.path.join(root, 'missing'))


if __name__ == '__main__':
    unittest.main()
