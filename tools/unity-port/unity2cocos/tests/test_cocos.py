"""Test phía Cocos: ids, jsonio, cc_scene, cocos_assets, scene-set, gltf.

Dữ liệu: fixture tổng hợp trong tests/fixtures/cocos và dữ liệu sinh trong code. Một số test đọc tại chỗ
(chỉ đọc) scene/meta thật của dự án base chứa bộ tool (tools/unity-port nằm trong dự án); không có thì skip.
Mọi file ghi ra đều nằm trong thư mục tạm.
"""
import contextlib
import hashlib
import io
import json
import os
import shutil
import struct
import tempfile
import unittest
import zlib

from unity2cocos.core import cli
from unity2cocos.core.cli import UserError
from unity2cocos.cocos import cc_scene, cocos_assets, gltf, ids, jsonio, quat, scene_set

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, 'fixtures', 'cocos')
BASE = os.path.normpath(os.path.join(HERE, '..', '..', '..', '..'))
BASE_ASSETS = os.path.join(BASE, 'assets')
BASE_SCENE = os.path.join(BASE_ASSETS, '6.Scenes', 'PlayScene.scene')
HAS_BASE = os.path.isfile(BASE_SCENE) and os.path.isfile(os.path.join(BASE, 'package.json'))
MINI_SCENE = os.path.join(FIX, 'mini.scene')
MINI_PREFAB = os.path.join(FIX, 'mini.prefab')
MINI_SCRIPT_UUID = '12345678-9abc-4def-8123-456789abcdef'


def read_bytes(path):
    with open(path, 'rb') as f:
        return f.read()


def walk_files(root, exts):
    for dirpath, _dirs, files in os.walk(root):
        for fn in files:
            if os.path.splitext(fn)[1] in exts:
                yield os.path.join(dirpath, fn)


def key_tree(v):
    """Cấu trúc khoá (bỏ giá trị) để so meta."""
    if isinstance(v, dict):
        return {k: key_tree(x) for k, x in v.items() if not (len(k) == 5 and k.isalnum() and isinstance(x, dict))} | \
            {('sub:' + x.get('importer', '?')): key_tree(x) for k, x in v.items()
             if len(k) == 5 and k.isalnum() and isinstance(x, dict)}
    return None


def make_png(path, w, h, alpha=True):
    channels = 4 if alpha else 3
    raw = b''.join(b'\x00' + bytes([200, 100, 50, 255][:channels]) * w for _ in range(h))

    def chunk(t, data):
        return struct.pack('>I', len(data)) + t + data + struct.pack('>I', zlib.crc32(t + data) & 0xffffffff)
    ihdr = struct.pack('>IIBBBBB', w, h, 8, 6 if alpha else 2, 0, 0, 0)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def make_jpeg_header(path, w, h):
    app0 = b'\xff\xe0' + struct.pack('>H', 16) + b'JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00'
    sof0 = b'\xff\xc0' + struct.pack('>HBHHB', 11, 8, h, w, 1) + b'\x01\x11\x00'
    with open(path, 'wb') as f:
        f.write(b'\xff\xd8' + app0 + sof0 + b'\xff\xd9')


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='u2c-cocos-')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make_project(self, uuid='11111111-2222-4333-8444-555555555555'):
        root = os.path.join(self.tmp, 'proj')
        os.makedirs(os.path.join(root, 'assets'), exist_ok=True)
        with open(os.path.join(root, 'package.json'), 'w', encoding='utf-8') as f:
            json.dump({'name': 'demo', 'uuid': uuid, 'creator': {'version': '3.8.8'}}, f)
        return root


# ---------------------------------------------------------------------------- ids
class TestIds(unittest.TestCase):
    KNOWN = [  # (uuid trong .ts.meta của base, __type__ trong PlayScene)
        ('5e407573-3124-45d2-9050-3c44d0cf0470', '5e407VzMSRF0pBQPETQzwRw'),
        ('3b26e7e8-6837-4317-868d-bd408af2c94e', '3b26efoaDdDF4aNvUCK8slO'),
        ('14a54ca0-e12a-490a-948a-754db1575003', '14a54yg4SpJCpSKdU2xV1AD'),
        (MINI_SCRIPT_UUID, '12345Z4mrxN74EjRWeJq83v'),
    ]

    def test_known_pairs(self):
        for u, cid in self.KNOWN:
            self.assertEqual(ids.class_id(u), cid)
            self.assertEqual(ids.compress_uuid(u, 5), cid)
            self.assertEqual(ids.decompress_uuid(cid), u)
            self.assertTrue(ids.is_class_id(cid))

    def test_short_id_round_trip(self):
        for seed in range(50):
            u = ids.stable_uuid('t', seed)
            s = ids.compress_uuid(u, 2)
            self.assertEqual(len(s), 22)
            self.assertEqual(ids.decompress_uuid(s), u)
            c = ids.compress_uuid(u, 5)
            self.assertEqual(len(c), 23)
            self.assertEqual(ids.decompress_uuid(c), u)
        self.assertEqual(ids.decompress_uuid('5e407VzMSRF0pBQPETQzwRw@f9941'),
                         '5e407573-3124-45d2-9050-3c44d0cf0470@f9941')
        self.assertEqual(ids.compress_uuid('5E407573312445D290503C44D0CF0470'), '5e407VzMSRF0pBQPETQzwRw')

    @unittest.skipUnless(HAS_BASE, 'không có dự án base cạnh bộ tool')
    def test_base_project_pairs(self):
        uuids = set()
        for p in walk_files(BASE_ASSETS, {'.meta'}):
            if p.endswith('.ts.meta'):
                data, _ = jsonio.read(p)
                uuids.add(data['uuid'])
        data, _ = jsonio.read(BASE_SCENE)
        class_ids = {o['__type__'] for o in data if ids.is_class_id(o['__type__'])}
        self.assertGreaterEqual(len(class_ids), 5)
        for cid in class_ids:
            self.assertIn(ids.decompress_uuid(cid), uuids, cid)
        short = [o['_id'] for o in data if len(o.get('_id', '')) == 22]
        self.assertGreater(len(short), 20)
        for s in short:
            self.assertEqual(ids.compress_uuid(ids.decompress_uuid(s), 2), s)

    def test_stable_uuid_matches_old_pipeline(self):
        h = hashlib.md5('u2c-anim:0123abcd'.encode()).hexdigest()
        old = h[0:8] + '-' + h[8:12] + '-4' + h[13:16] + '-a' + h[17:20] + '-' + h[20:32]
        self.assertEqual(ids.stable_uuid('u2c-anim', '0123abcd'), old)
        self.assertTrue(ids.is_uuid(old))
        self.assertNotEqual(ids.stable_uuid('a', 'b'), ids.stable_uuid('a', 'c'))

    def test_bad_input(self):
        for bad in ('xyz', '', 'abc-def', 'g' * 32):
            with self.assertRaises(UserError):
                ids.compress_uuid(bad)
        for bad in ('short', 'x' * 24, '!!' + 'A' * 20, 'zz345VzMSRF0pBQPETQzwRw'):
            with self.assertRaises(UserError):
                ids.decompress_uuid(bad)

    def test_sub_ids_and_file_ids(self):
        u = ids.stable_uuid('img')
        self.assertEqual(ids.texture_uuid(u), u + '@6c48a')
        self.assertEqual(ids.sprite_frame_uuid(u), u + '@f9941')
        self.assertEqual(ids.split_sub(u + '@f9941'), (u, 'f9941'))
        self.assertEqual(ids.split_sub(u), (u, None))
        a = ids.node_file_id('Prefab.prefab', 'Root/Child')
        self.assertEqual(a, ids.node_file_id('Prefab.prefab', 'Root/Child'))
        self.assertNotEqual(a, ids.node_file_id('Prefab.prefab', 'Root/Child', 1))
        self.assertNotEqual(a, ids.node_file_id('Other.prefab', 'Root/Child'))
        gen = ids.IdGen('Prefab.prefab')
        first, second = gen.node('Root/Child'), gen.node('Root/Child')
        self.assertEqual(first, a)
        self.assertNotEqual(first, second)
        self.assertEqual(gen.comp('Root', 'cc.Sprite'), ids.comp_file_id('Prefab.prefab', 'Root', 'cc.Sprite'))


# ---------------------------------------------------------------------------- jsonio
class TestJsonIO(unittest.TestCase):
    def test_js_numbers(self):
        cases = {0.1: '0.1', 1.0: '1', -0.0: '0', 1e21: '1e+21', 1e-7: '1e-7', 1e-6: '0.000001',
                 1.5e-6: '0.0000015', -7.615242180438046e-05: '-0.00007615242180438046', 1e20: '100000000000000000000',
                 123.456: '123.456', 5e-324: '5e-324', 2.5e-10: '2.5e-10', 12345678.9: '12345678.9'}
        for value, text in cases.items():
            self.assertEqual(jsonio.js_number(value), text, repr(value))
        with self.assertRaises(ValueError):
            jsonio.js_number(float('nan'))

    def test_format_round_trip(self):
        samples = [
            '[\n  {\n    "a": 1,\n    "b": [],\n    "c": {},\n    "d": 0.00007,\n    "e": "Xin chào"\n  }\n]',
            '{\r\n  "ver": "1.0.0",\r\n  "x": [\r\n    1,\r\n    2.5\r\n  ]\r\n}\r\n',
            '{"ver":"1.0.21","importer":"material","imported":true,"files":[".json"],"userData":{}}',
            '{"a": 1, "b": [1, 2], "c": "\\u00e9"}\n',
        ]
        for text in samples:
            data, fmt = jsonio.loads(text)
            self.assertEqual(jsonio.to_bytes(data, fmt), text.encode('utf-8'), text)

    @unittest.skipUnless(HAS_BASE, 'không có dự án base cạnh bộ tool')
    def test_base_assets_round_trip(self):
        n = 0
        for p in walk_files(BASE_ASSETS, {'.scene', '.prefab', '.meta', '.anim', '.mtl'}):
            data, fmt = jsonio.read(p)
            self.assertEqual(jsonio.to_bytes(data, fmt), read_bytes(p), p)
            n += 1
        self.assertGreater(n, 50)


# ---------------------------------------------------------------------------- cc_scene
class TestScene(TempDirCase):
    @unittest.skipUnless(HAS_BASE, 'không có dự án base cạnh bộ tool')
    def test_playscene_byte_identical(self):
        original = read_bytes(BASE_SCENE)
        s = cc_scene.Scene.load(BASE_SCENE)
        out = os.path.join(self.tmp, 'PlayScene.scene')
        s.save(out)
        self.assertEqual(read_bytes(out), original)
        self.assertEqual(s.check_tree(), [])
        self.assertEqual(s.find('UI/Bindable/Text'), s.find('/UI/Bindable/Text/'))
        self.assertEqual(s.path_of(s.find('Manager/SoundManager')), 'Manager/SoundManager')

    def test_mini_round_trip_and_crlf(self):
        for path in (MINI_SCENE, MINI_PREFAB):
            raw = read_bytes(path)
            s = cc_scene.Scene.load(path)
            self.assertEqual(s.to_bytes(), raw)
            crlf = os.path.join(self.tmp, 'crlf' + os.path.splitext(path)[1])
            with open(crlf, 'wb') as f:
                f.write(raw.replace(b'\n', b'\r\n') + b'\r\n')
            s2 = cc_scene.Scene.load(crlf)
            self.assertEqual(s2.to_bytes(), read_bytes(crlf))
            self.assertFalse(s2.save())  # không đổi -> không ghi

    def test_find_paths(self):
        s = cc_scene.Scene.load(MINI_SCENE)
        self.assertEqual(s.find('World/Item[1]'), 6)
        self.assertEqual(s.find('World/Item[0]/Leaf'), 8)
        self.assertEqual(s.path_of(6), 'World/Item[1]')
        with self.assertRaisesRegex(UserError, 'Item\\[0\\]'):
            s.find('World/Item')
        with self.assertRaisesRegex(UserError, 'không tìm thấy'):
            s.find('World/Nope')
        with self.assertRaises(UserError):
            s.find('World/Item[5]')
        p = cc_scene.Scene.load(MINI_PREFAB)
        self.assertTrue(p.is_prefab)
        self.assertEqual(p.find('MiniPrefab/Child'), 2)
        self.assertEqual(p.find('MiniPrefab'), 1)
        with self.assertRaisesRegex(UserError, 'node gốc'):
            p.find('Child')

    def test_add_node_and_comp(self):
        def build():
            s = cc_scene.Scene.load(MINI_SCENE)
            n = s.add_node(s.find('World'), 'New', pos=(1, 2, 3), euler=(0, 90, 0))
            s.add_comp(n, 'cc.UITransform', {'_contentSize': cc_scene.size(10, 20)})
            return s, n
        s, n = build()
        self.assertEqual(s.check_tree(), [])
        self.assertEqual(s.path_of(n), 'World/New')
        q = s.obj(n)['_lrot']
        self.assertAlmostEqual(q['y'], 0.7071067811865476)
        self.assertEqual(len(s.obj(n)['_id']), 22)
        self.assertEqual(s.to_bytes(), build()[0].to_bytes())  # id ổn định
        p = cc_scene.Scene.load(MINI_PREFAB)
        c = p.add_node(p.find('MiniPrefab/Child'), 'Grand')
        p.add_comp(c, 'cc.Sprite', {})
        self.assertEqual(p.check_tree(), [])
        info = p.deref(p.obj(c)['_prefab'])
        self.assertEqual(info['__type__'], 'cc.PrefabInfo')
        self.assertEqual(info['root'], {'__id__': 1})
        self.assertEqual(info['fileId'], ids.node_file_id('mini.prefab', 'MiniPrefab/Child/Grand'))
        self.assertEqual(p.obj(c)['_id'], '')

    def test_remove_subtree_refuses_external_refs(self):
        s = cc_scene.Scene.load(MINI_SCENE)
        before = s.to_bytes()
        with self.assertRaisesRegex(UserError, '2 tham chiếu'):
            s.remove_subtree(s.find('World/Item[0]'))
        self.assertEqual(s.to_bytes(), before)  # hoàn tác

    def test_remove_subtree_nulls_refs_no_orphans(self):
        s = cc_scene.Scene.load(MINI_SCENE)
        fixed = s.remove_subtree(s.find('World/Item[0]'), null_external_refs=True)
        self.assertEqual(sorted(k for _, k in fixed), ['label', 'targets[0]'])
        out = os.path.join(self.tmp, 'cut.scene')
        s.save(out)
        r = cc_scene.Scene.load(out)
        self.assertEqual(r.check_tree(), [])
        self.assertEqual(len(r.data), 14 - 3)
        names = [o.get('_name') for o in r.data if o.get('__type__') == 'cc.Node']
        self.assertNotIn('Leaf', names)
        self.assertEqual(names.count('Item'), 1)
        self.assertFalse(any(o.get('__type__') == 'cc.Label' for o in r.data))
        script = r.obj(r.components(r.find('Manager'))[0])
        self.assertIsNone(script['label'])
        self.assertEqual(script['targets'][0], None)
        self.assertEqual(r.path_of(r.deref(script['target']) and script['target']['__id__']), 'World/Item')

    def test_remove_nested_prefab_instance(self):
        s = cc_scene.Scene.load(MINI_SCENE)
        inst = s.add_node(s.find('World'), 'Inst')
        pinst = s.add({'__type__': 'cc.PrefabInstance', 'fileId': 'x', 'prefabRootNode': None, 'mountedChildren': [],
                       'mountedComponents': [], 'propertyOverrides': [], 'removedComponents': []})
        s.obj(inst)['_prefab'] = cc_scene.ref(s.add({'__type__': 'cc.PrefabInfo', 'root': cc_scene.ref(inst),
                                                     'asset': {'__uuid__': ids.stable_uuid('p')}, 'fileId': 'y',
                                                     'instance': cc_scene.ref(pinst), 'targetOverrides': None}))
        tov = s.add({'__type__': 'cc.TargetOverrideInfo', 'source': cc_scene.ref(2), 'sourceInfo': None,
                     'propertyPath': ['target'], 'target': cc_scene.ref(inst), 'targetInfo': None})
        s.obj(1)['_prefab'] = cc_scene.ref(s.add({'__type__': 'cc.PrefabInfo', 'root': None, 'asset': None,
                                                  'fileId': 'z', 'instance': None,
                                                  'targetOverrides': [cc_scene.ref(tov)],
                                                  'nestedPrefabInstanceRoots': [cc_scene.ref(inst)]}))
        self.assertEqual(s.check_tree(), [])
        with self.assertRaises(UserError):
            s.remove_subtree(inst)
        s.remove_subtree(inst, null_external_refs=True)
        s.compact()
        info = s.deref(s.obj(1)['_prefab'])
        self.assertEqual((info['nestedPrefabInstanceRoots'], info['targetOverrides']), ([], []))
        self.assertFalse(any(o['__type__'] in ('cc.PrefabInstance', 'cc.TargetOverrideInfo') for o in s.data))
        self.assertEqual(s.check_tree(), [])

    def test_check_tree_kinds(self):
        s = cc_scene.Scene.load(MINI_SCENE)
        junk = s.add({'__type__': 'cc.Node', '_name': 'Junk', '_parent': None, '_children': [], '_components': []})
        kinds = [k for k, _text in s.check_tree(with_kind=True)]
        self.assertEqual(kinds, ['unreachable'])
        self.assertEqual(s.check_tree(), [text for _k, text in s.check_tree(with_kind=True)])
        s.obj(junk)['_parent'] = {'__id__': 9999}
        self.assertEqual([k for k, _t in s.check_tree(with_kind=True)], ['id-out-of-range'])
        self.assertIn('node "<#9999>/Junk"._parent -> __id__ 9999 ngoài mảng', s.check_tree()[0])

    def test_remove_subtree_drops_owned_objects(self):
        s = cc_scene.Scene.load(MINI_SCENE)
        self.assertEqual(s.remove_subtree(s.find('World/Box')), [])
        s.compact()
        self.assertEqual(s.check_tree(), [])
        types = [o['__type__'] for o in s.data]
        self.assertNotIn('cc.Button', types)
        self.assertNotIn('cc.ClickEvent', types)
        self.assertEqual(len(s.data), 11)
        with self.assertRaises(UserError):
            s.remove_subtree(s.root())


# ---------------------------------------------------------------------------- cocos_assets
class TestAssets(TempDirCase):
    def base_meta(self, rel):
        path = os.path.join(BASE_ASSETS, *rel.split('/')) + '.meta'
        if not os.path.isfile(path):
            self.skipTest(f'không có {rel}.meta trong base')
        return jsonio.read(path)[0]

    def test_image_meta_matches_base_keys(self):
        root = self.make_project()
        db = cocos_assets.AssetDB(root)
        db.ensure_dir('3.Sprites/Gameplay')
        make_png(db.abs('3.Sprites/Gameplay/btn.png'), 64, 32)
        res = db.write_image_meta('3.Sprites/Gameplay/btn.png', border=(1, 2, 3, 4))
        self.assertEqual(res.action, 'created')
        meta = jsonio.read(res.path)[0]
        self.assertEqual(meta['uuid'], db.stable_uuid('3.Sprites/Gameplay/btn.png'))
        sf = meta['subMetas']['f9941']['userData']
        self.assertEqual((sf['width'], sf['height'], sf['borderLeft'], sf['borderBottom'], sf['borderRight'],
                          sf['borderTop']), (64, 32, 1, 2, 3, 4))
        self.assertEqual(meta['userData']['redirect'], meta['uuid'] + '@6c48a')
        self.assertTrue(meta['userData']['hasAlpha'])
        if HAS_BASE:
            base = self.base_meta('3.Sprites/Base/Bttn_green.png')
            self.assertEqual(key_tree(meta), key_tree(base))
            self.assertEqual(meta['ver'], base['ver'])
            for k in ('6c48a', 'f9941'):
                self.assertEqual(meta['subMetas'][k]['ver'], base['subMetas'][k]['ver'])
        # thư mục có meta directory
        self.assertTrue(os.path.isfile(db.abs('3.Sprites') + '.meta'))
        # đọc lại: uuid lấy từ meta
        self.assertEqual(db.uuid('3.Sprites/Gameplay/btn.png'), meta['uuid'])

    def test_image_meta_merge_keeps_editor_edits(self):
        root = self.make_project()
        db = cocos_assets.AssetDB(root)
        rel = 'tex/a.png'
        db.ensure_dir('tex')
        make_png(db.abs(rel), 8, 8, alpha=False)
        first = db.write_image_meta(rel)
        self.assertFalse(jsonio.read(first.path)[0]['userData']['hasAlpha'])
        # người dùng sửa trong editor
        data, fmt = jsonio.read(first.path)
        data['subMetas']['6c48a']['userData']['wrapModeS'] = 'repeat'
        data['subMetas']['6c48a']['userData']['minfilter'] = 'nearest'
        data['subMetas']['f9941']['userData']['borderTop'] = 7
        data['subMetas']['f9941']['userData']['packable'] = False
        del data['subMetas']['f9941']['userData']['trimThreshold']  # khoá thiếu -> tool thêm lại
        jsonio.write(first.path, data, fmt)
        edited = read_bytes(first.path)
        again = db.write_image_meta(rel, border=(0, 0, 0, 3))
        self.assertEqual(again.action, 'updated')
        self.assertEqual(again.uuid, first.uuid)
        merged = jsonio.read(first.path)[0]
        tex = merged['subMetas']['6c48a']['userData']
        sf = merged['subMetas']['f9941']['userData']
        self.assertEqual((tex['wrapModeS'], tex['minfilter'], sf['borderTop'], sf['packable']), ('repeat', 'nearest', 7, False))
        self.assertEqual(sf['trimThreshold'], 1)
        self.assertIn('subMetas.f9941.userData.borderTop', again.kept)
        # chạy lần nữa: không còn gì để thêm -> không ghi
        third = db.write_image_meta(rel)
        self.assertEqual(third.action, 'unchanged')
        self.assertNotEqual(read_bytes(first.path), edited)  # lần 2 đã thêm trimThreshold
        # force: ghi đè nhưng giữ uuid
        forced = db.write_image_meta(rel, force=True)
        self.assertEqual(forced.action, 'overwritten')
        self.assertEqual(forced.uuid, first.uuid)
        self.assertEqual(jsonio.read(first.path)[0]['subMetas']['6c48a']['userData']['wrapModeS'], 'clamp-to-edge')

    def test_jpeg_and_bad_meta(self):
        root = self.make_project()
        db = cocos_assets.AssetDB(root)
        os.makedirs(db.abs('bg'), exist_ok=True)
        make_jpeg_header(db.abs('bg/back.jpg'), 120, 80)
        res = db.write_image_meta('bg/back.jpg', image_type='texture', wrap='repeat')
        meta = jsonio.read(res.path)[0]
        self.assertEqual(meta['files'], ['.jpg', '.json'])
        self.assertFalse(meta['userData']['hasAlpha'])
        self.assertNotIn('f9941', meta['subMetas'])
        self.assertEqual(meta['userData']['type'], 'texture')
        with open(db.abs('bg/broken.png') + '.meta', 'w', encoding='utf-8') as f:
            f.write('{"uuid": ')
        with self.assertRaises(UserError):
            db.uuid('bg/broken.png')
        with self.assertRaises(UserError):
            db.write_image_meta('bg/back.jpg', image_type='normal map')
        with self.assertRaises(UserError):
            db.abs('../outside.png')

    def test_other_metas_match_base(self):
        root = self.make_project()
        db = cocos_assets.AssetDB(root)
        cases = [
            (db.write_scene_meta, 'a/Level.scene', '6.Scenes/PlayScene.scene'),
            (db.write_prefab_meta, 'a/Thing.prefab', '3.Sprites/Base/Particle.prefab'),
            (db.write_anim_meta, 'a/Walk.anim', '1.Animations/Base/Lose.anim'),
            (db.write_material_meta, 'a/Wall.mtl', '8.Models/Materials/Misc/2D.mtl'),
            (db.write_ts_meta, 'a/Foo.ts', '7.Scripts/Gameplay/Data.ts'),
            (db.write_effect_meta, 'a/fx.effect', '8.Models/Shaders/builtin-camera-texture.effect'),
        ]
        for fn, rel, base_rel in cases:
            res = fn(rel)
            self.assertEqual(res.action, 'created')
            meta = jsonio.read(res.path)[0]
            self.assertEqual(meta['uuid'], db.stable_uuid(rel))
            if HAS_BASE:
                base = self.base_meta(base_rel)
                self.assertEqual(list(meta), list(base), rel)
                self.assertEqual(meta['ver'], base['ver'], rel)
                self.assertEqual(meta['importer'], base['importer'], rel)
                self.assertEqual(sorted(meta['userData']), sorted(base['userData']), rel)
        self.assertEqual(jsonio.read(db.write_prefab_meta('a/Thing.prefab').path)[0]['userData'],
                         {'syncNodeName': 'Thing'})
        dirs = db.ensure_dir('a')
        if HAS_BASE:
            base = self.base_meta('0.Spines')
            self.assertEqual(jsonio.read(dirs[0].path)[0].keys(), base.keys())
        glb = jsonio.read(db.write_model_meta('m/Cube.glb').path)[0]
        self.assertEqual((glb['importer'], glb['ver'], glb['subMetas']), ('gltf', '2.3.14', {}))
        self.assertIn('fbx', jsonio.read(db.write_model_meta('m/Tree.fbx').path)[0]['userData'])
        audio = jsonio.read(db.write_audio_meta('s/bgm.mp3').path)[0]
        self.assertEqual((audio['files'], audio['ver']), (['.json', '.mp3'], '1.0.0'))
        self.assertEqual(jsonio.read(db.write_json_meta('d/cfg.json').path)[0]['ver'], '2.0.1')
        self.assertEqual(jsonio.read(db.write_animgraph_meta('a/Boss.animgraph').path)[0]['importer'], 'animation-graph')
        with self.assertRaises(UserError):
            db.write_model_meta('m/a.obj')

    def test_salt_and_scripts(self):
        a = cocos_assets.AssetDB(self.make_project())
        self.assertEqual(a.stable_uuid('x/y.png'), a.stable_uuid('x\\y.png'))
        self.assertEqual(a.stable_uuid('x/y.png'), a.stable_uuid('db://assets/x/y.png'))
        other = cocos_assets.AssetDB(a.root, salt='khác')
        self.assertNotEqual(a.stable_uuid('x/y.png'), other.stable_uuid('x/y.png'))
        os.makedirs(a.abs('7.Scripts'), exist_ok=True)
        with open(a.abs('7.Scripts/Foo.ts'), 'w', encoding='utf-8') as f:
            f.write('export class Foo {}\n')
        res = a.write_ts_meta('7.Scripts/Foo.ts')
        idx = a.scripts(refresh=True)
        self.assertEqual(idx.class_id('Foo'), ids.class_id(res.uuid))
        self.assertEqual(idx.type_names()[ids.class_id(res.uuid)], 'Foo')
        with self.assertRaises(UserError):
            idx.class_id('Nope')
        self.assertEqual(cocos_assets.find_project_root(a.abs('7.Scripts/Foo.ts')), a.root)

    def test_doc_builder(self):
        def build():
            doc = cocos_assets.new_prefab_doc('Coin')
            root = doc.node('Coin', layer=cocos_assets.LAYER_UI_2D)
            body = doc.node('Body', root, pos=(0, 1, 0), euler=(0, 45, 0), layer=cocos_assets.LAYER_UI_2D)
            doc.ui_transform(body, 50, 60)
            doc.sprite(body, ids.sprite_frame_uuid(ids.stable_uuid('img')), col=cocos_assets.color(300, -5, 10))
            doc.label(doc.node('Text', root), 'Xin chào')
            doc.button(body, click_events=[(root, 'cc.Node', 'onClick', '')])
            doc.mesh_renderer(doc.node('Mesh', root), ids.stable_uuid('m') + '@abcde', [ids.stable_uuid('mat')])
            return doc
        doc = build()
        self.assertEqual(doc.check_tree(), [])
        self.assertEqual(doc.to_bytes(), build().to_bytes())
        body = doc.find('Coin/Body')
        self.assertEqual(doc.data[doc.comp_of(body, 'cc.Sprite')]['_color']['r'], 255)
        self.assertEqual(doc.data[doc.comp_of(body, 'cc.Sprite')]['_color']['g'], 0)
        infos = [o['fileId'] for o in doc.data if o['__type__'] in ('cc.PrefabInfo', 'cc.CompPrefabInfo')]
        self.assertEqual(len(infos), len(set(infos)))
        self.assertTrue(all(len(f) == 22 for f in infos))
        mtl = cocos_assets.material_json(ids.stable_uuid('fx'), defines={'USE_TEXTURE': True}, props={'alpha': 0.01},
                                         states={'depthStencilState': {'depthTest': True, 'depthWrite': True}})
        if HAS_BASE:
            base = jsonio.read(os.path.join(BASE_ASSETS, '8.Models', 'Materials', 'Misc', '2D.mtl'))[0]
            self.assertEqual(list(mtl), list(base))
            self.assertEqual(mtl['_states'], base['_states'])
        with self.assertRaises(UserError):
            cocos_assets.material_json('not-a-uuid')


# ---------------------------------------------------------------------------- scene-set
class TestSceneSet(TempDirCase):
    def run_cmd(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.run(scene_set.main, list(argv))
        return code, out.getvalue(), err.getvalue()

    def copy(self, src, name):
        dst = os.path.join(self.tmp, name)
        shutil.copyfile(src, dst)
        return dst

    def changed_lines(self, a, b):
        la, lb = read_bytes(a).splitlines(), read_bytes(b).splitlines()
        self.assertEqual(len(la), len(lb))
        return sum(1 for x, y in zip(la, lb) if x != y)

    @unittest.skipUnless(HAS_BASE, 'không có dự án base cạnh bộ tool')
    def test_playscene_node_and_components(self):
        scene = self.copy(BASE_SCENE, 'PlayScene.scene')
        code, out, _ = self.run_cmd('--scene', scene, 'World/WCam', 'node', 'pos=0,1.5,100', 'euler=-30,0,0',
                                    'active=false')
        self.assertEqual(code, 0, out)
        self.assertEqual(self.changed_lines(BASE_SCENE, scene), 1 + 1 + 2 + 1)  # active, y, quat x/w, euler x
        s = cc_scene.Scene.load(scene)
        n = s.obj(s.find('World/WCam'))
        self.assertFalse(n['_active'])
        self.assertEqual(n['_euler']['x'], -30)
        q = quat.from_euler(-30, 0, 0)
        self.assertAlmostEqual(n['_lrot']['x'], q[0])
        self.assertAlmostEqual(n['_lrot']['w'], q[3])
        label = 'UI/Bindable/Text/Text/TUV-PoetsenOne-001'
        code, out, _ = self.run_cmd('--scene', scene, label, 'Label', '_string=Chạm để chơi', '_color=#ff8800',
                                    '_fontSize=60')
        self.assertEqual(code, 0)
        s = cc_scene.Scene.load(scene)
        lab = s.obj(s.find_comp(s.find(label), 'cc.Label'))
        self.assertEqual((lab['_string'], lab['_color']['g'], lab['_fontSize']), ('Chạm để chơi', 0x88, 60))
        code, out, _ = self.run_cmd('--scene', scene, 'Manager/SoundManager', 'SoundManager', '_enabled=false',
                                    '--project', BASE)
        self.assertEqual(code, 0, out)
        s = cc_scene.Scene.load(scene)
        self.assertFalse(s.obj(s.components(s.find('Manager/SoundManager'))[0])['_enabled'])

    def test_refuses_and_leaves_file_untouched(self):
        scene = self.copy(MINI_SCENE, 'mini.scene')
        before = read_bytes(scene)
        bad = [
            ('World/Nope', 'node', 'pos=1,2,3'),
            ('World/Item[1]', 'node', 'rot=0,0,0,1'),
            ('World/Item[1]', 'node', 'pos=1,2'),
            ('World/Item[0]', 'Label', '_fontSize=abc'),
            ('World/Item[0]', 'Label', '_nope=1'),
            ('World/Item[0]', 'Sprite', '_color=#fff'),
            ('Manager', 'Mini', 'speed=1'),
            ('Manager', '12345Z4mrxN74EjRWeJq83v', 'target=3'),
            ('World/Item[1]', 'node', 'pos=1,2,3', 'active=maybe'),
        ]
        for args in bad:
            code, out, err = self.run_cmd('--scene', scene, *args)
            self.assertEqual(code, 2, (args, out, err))
            self.assertIn('Lỗi:', err)
            self.assertEqual(read_bytes(scene), before, args)
        code, out, _ = self.run_cmd('--scene', scene, 'World/Item[1]', 'node', 'pos=5,5,5', '--dry-run')
        self.assertEqual(code, 0)
        self.assertIn('_lpos', out)
        self.assertEqual(read_bytes(scene), before)
        code, _, _ = self.run_cmd('--prefab', scene, 'World', 'node', 'pos=1,1,1')
        self.assertEqual(code, 2)

    def test_mini_component_values(self):
        scene = self.copy(MINI_SCENE, 'mini.scene')
        cid = '12345Z4mrxN74EjRWeJq83v'
        code, out, err = self.run_cmd('--scene', scene, 'Manager', cid, 'speed=2.5', 'title=Mới', 'clip=' +
                                      ids.stable_uuid('clip'))
        self.assertEqual(code, 0, err)
        s = cc_scene.Scene.load(scene)
        c = s.obj(s.components(s.find('Manager'))[0])
        self.assertEqual((c['speed'], c['title']), (2.5, 'Mới'))
        self.assertEqual(c['clip'], {'__uuid__': ids.stable_uuid('clip'), '__expectedType__': 'cc.Asset'})
        code, out, err = self.run_cmd('--scene', scene, 'Manager', cid, 'speed=NaN')
        self.assertEqual(code, 2)
        code, out, err = self.run_cmd('--scene', scene, 'World/Item[0]', 'Label', '_color=10,20,30')
        self.assertEqual(code, 0, err)
        lab = cc_scene.Scene.load(scene).obj(9)
        self.assertEqual(lab['_color'], {'__type__': 'cc.Color', 'r': 10, 'g': 20, 'b': 30, 'a': 255})
        code, out, err = self.run_cmd('--scene', scene, 'World/Item[0]', 'Label', 'newProp=1', '--allow-new')
        self.assertEqual(code, 0, err)
        code, out, err = self.run_cmd('--scene', scene, 'World/Item[0]', 'Label', '_fontSize=40')
        self.assertIn('Không có gì thay đổi', out)
        code, out, err = self.run_cmd('--scene', scene, '--tree', 'Item')
        self.assertEqual(code, 0)
        self.assertIn('World/Item[1]', out)

    def test_prefab(self):
        prefab = self.copy(MINI_PREFAB, 'mini.prefab')
        code, out, err = self.run_cmd('--prefab', prefab, 'MiniPrefab/Child', 'node', 'scale=2', 'euler=0,0,90')
        self.assertEqual(code, 0, err)
        p = cc_scene.Scene.load(prefab)
        n = p.obj(p.find('MiniPrefab/Child'))
        self.assertEqual((n['_lscale']['x'], n['_lscale']['z'], n['_euler']['z']), (2, 2, 90))
        self.assertAlmostEqual(n['_lrot']['z'], 0.7071067811865476)
        code, out, err = self.run_cmd('--prefab', prefab, 'MiniPrefab', 'UITransform', '_contentSize=200,50')
        self.assertEqual(code, 0, err)
        p = cc_scene.Scene.load(prefab)
        ui = p.obj(p.find_comp(1, 'cc.UITransform'))
        self.assertEqual((ui['_contentSize']['width'], ui['_contentSize']['height']), (200, 50))
        self.assertEqual(p.check_tree(), [])


# ---------------------------------------------------------------------------- gltf
def cube_unity():
    """Cube 24 đỉnh theo hệ Unity, 2 submesh (3 mặt mỗi cái), skin 2 xương."""
    faces = [((1, 0, 0), (0, 0, 1)), ((-1, 0, 0), (0, 0, -1)), ((0, 1, 0), (1, 0, 0)), ((0, -1, 0), (1, 0, 0)),
             ((0, 0, 1), (-1, 0, 0)), ((0, 0, -1), (1, 0, 0))]
    pos, nrm, tan, uv, col, jnt, wgt, tris = [], [], [], [], [], [], [], []
    for n, t in faces:
        b = (n[1] * t[2] - n[2] * t[1], n[2] * t[0] - n[0] * t[2], n[0] * t[1] - n[1] * t[0])
        base = len(pos)
        for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            p = tuple(0.5 * (n[k] + su * t[k] + sv * b[k]) for k in range(3))
            pos.append(p)
            nrm.append(n)
            tan.append(t + (1.0,))
            uv.append(((su + 1) / 2, (sv + 1) / 2))
            col.append((1.0, 0.5, 0.25, 1.0))
            up = p[1] > 0
            jnt.append((1 if up else 0, 0, 0, 0))
            wgt.append((1.0, 0.0, 0.0, 0.0))
        # Unity (tay trái): mặt trước theo chiều kim đồng hồ, tức cross(b-a, c-a) cùng chiều normal
        tris.append([base, base + 1, base + 2, base, base + 2, base + 3])
    subs = [sum(tris[:3], []), sum(tris[3:], [])]
    return gltf.MeshData('Cube', pos, normals=nrm, tangents=tan, uv0=uv, uv1=list(uv), colors=col, joints=jnt,
                         weights=wgt, submeshes=[gltf.SubMesh(subs[0]), gltf.SubMesh(subs[1], material='Cube_Top')])


def cross(u, w):
    return (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])


class TestGltf(TempDirCase):
    def build_cube(self):
        src = cube_unity()
        mesh = gltf.unity_to_gltf(src)
        g = gltf.Glb()
        root = g.add_node('Root', translation=gltf.unity_pos((0.0, 0.0, 0.0)), root=True)
        top = g.add_node('Top', translation=gltf.unity_pos((1.0, 0.5, 0.0)), rotation=gltf.unity_quat((0, 0.3826834, 0, 0.9238795)))
        g.set_children(root, [top])
        m = g.add_mesh(mesh)
        g.add_node('Cube', mesh=m, skin=0, root=True)
        ibm = [[[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]],
               [[1, 0, 0, -1], [0, 1, 0, -0.5], [0, 0, 1, 0], [0, 0, 0, 1]]]
        g.add_skin([root, top], [gltf.unity_matrix(x) for x in ibm], name='Skin-0', skeleton=root)
        return src, g

    def test_cube_skin_structure(self):
        src, g = self.build_cube()
        data = g.to_bytes()
        self.assertEqual(data, self.build_cube()[1].to_bytes())  # tất định
        magic, version, total = struct.unpack_from('<III', data, 0)
        self.assertEqual((magic, version, total), (0x46546C67, 2, len(data)))
        jlen, jtype = struct.unpack_from('<II', data, 12)
        self.assertEqual((jlen % 4, jtype), (0, 0x4E4F534A))
        blen, btype = struct.unpack_from('<II', data, 20 + jlen)
        self.assertEqual((blen % 4, btype), (0, 0x004E4942))
        self.assertEqual(20 + jlen + 8 + blen, len(data))
        self.assertEqual(gltf.validate_glb(data), [])
        doc, binary = gltf.load_glb(data)
        self.assertEqual(doc['buffers'][0]['byteLength'], blen)
        for v in doc['bufferViews']:
            self.assertEqual(v['byteOffset'] % 4, 0)
            self.assertLessEqual(v['byteOffset'] + v['byteLength'], blen)
        mesh = doc['meshes'][0]
        self.assertEqual(len(mesh['primitives']), 2)
        self.assertEqual([doc['materials'][p['material']]['name'] for p in mesh['primitives']], ['Cube_0', 'Cube_Top'])
        attrs = mesh['primitives'][0]['attributes']
        self.assertEqual(list(attrs), ['POSITION', 'NORMAL', 'TANGENT', 'TEXCOORD_0', 'TEXCOORD_1', 'COLOR_0',
                                       'JOINTS_0', 'WEIGHTS_0'])
        P = gltf.read_accessor(doc, binary, attrs['POSITION'])
        N = gltf.read_accessor(doc, binary, attrs['NORMAL'])
        T = gltf.read_accessor(doc, binary, attrs['TANGENT'])
        UV = gltf.read_accessor(doc, binary, attrs['TEXCOORD_0'])
        acc = doc['accessors'][attrs['POSITION']]
        self.assertEqual((acc['min'], acc['max']), ([-0.5, -0.5, -0.5], [0.5, 0.5, 0.5]))
        for k in range(len(P)):
            self.assertAlmostEqual(P[k][0], -src.positions[k][0])
            self.assertAlmostEqual(N[k][0], -src.normals[k][0])
            self.assertAlmostEqual(T[k][3], -src.tangents[k][3])
            self.assertAlmostEqual(UV[k][1], 1 - src.uv0[k][1])
        # winding sau khi đảo: pháp tuyến mặt cùng chiều normal đỉnh (CCW trong glTF)
        for p in mesh['primitives']:
            I = gltf.read_accessor(doc, binary, p['indices'])
            self.assertEqual(doc['accessors'][p['indices']]['componentType'], gltf.UNSIGNED_SHORT)
            for t in range(0, len(I), 3):
                a, b, c = P[I[t]], P[I[t + 1]], P[I[t + 2]]
                fn = cross([b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)])
                self.assertGreater(sum(fn[k] * N[I[t]][k] for k in range(3)), 0)
        skin = doc['skins'][0]
        self.assertEqual((skin['joints'], skin['skeleton'], skin['name']), ([0, 1], 0, 'Skin-0'))
        ibm = gltf.read_accessor(doc, binary, skin['inverseBindMatrices'])
        self.assertEqual(len(ibm), 2)
        self.assertEqual(ibm[1][12:15], (1.0, -0.5, 0.0))  # cột tịnh tiến, X đã lật
        self.assertEqual(doc['nodes'][2], {'name': 'Cube', 'mesh': 0, 'skin': 0})
        self.assertEqual(doc['scenes'][0]['nodes'], [0, 2])
        self.assertEqual(doc['nodes'][1]['translation'], [-1.0, 0.5, 0.0])
        J = gltf.read_accessor(doc, binary, attrs['JOINTS_0'])
        self.assertEqual(sorted({j[0] for j in J}), [0, 1])
        out = os.path.join(self.tmp, 'sub', 'cube.glb')
        self.assertEqual(g.write(out), len(data))
        self.assertEqual(gltf.validate_glb(out), [])

    def test_index_width(self):
        def glb_for(max_index):
            n = max_index + 1
            pos = [(float(i % 7), float(i // 7 % 5), 0.0) for i in range(n)]
            g = gltf.Glb()
            g.add_mesh_node(gltf.MeshData('Big', pos, submeshes=[[0, 1, max_index], [0, 1, 2]]))
            doc, binary = gltf.load_glb(g.to_bytes())
            return [doc['accessors'][p['indices']]['componentType'] for p in doc['meshes'][0]['primitives']]
        self.assertEqual(glb_for(65534), [gltf.UNSIGNED_SHORT, gltf.UNSIGNED_SHORT])
        self.assertEqual(glb_for(65535), [gltf.UNSIGNED_INT, gltf.UNSIGNED_SHORT])
        self.assertEqual(glb_for(70000), [gltf.UNSIGNED_INT, gltf.UNSIGNED_SHORT])

    def test_mirror_and_validation(self):
        mesh = cube_unity()
        with self.assertRaisesRegex(UserError, 'chưa hỗ trợ'):
            gltf.unity_to_gltf(mesh, mirror='z')
        with self.assertRaises(UserError):
            gltf.check_mirror('y')
        bad = gltf.MeshData('Bad', [(0, 0, 0), (1, 0, 0), (0, 1, 0)], submeshes=[[0, 1, 3]])
        with self.assertRaisesRegex(UserError, 'ngoài'):
            gltf.Glb().add_mesh(bad)
        with self.assertRaisesRegex(UserError, 'normals'):
            gltf.Glb().add_mesh(gltf.MeshData('Bad', [(0, 0, 0)] * 3, normals=[(0, 1, 0)], submeshes=[[0, 1, 2]]))
        with self.assertRaisesRegex(UserError, 'chia hết cho 3'):
            gltf.Glb().add_mesh(gltf.MeshData('Bad', [(0, 0, 0)] * 3, submeshes=[[0, 1]]))
        with self.assertRaisesRegex(UserError, 'NaN'):
            gltf.Glb().add_mesh(gltf.MeshData('Bad', [(float('nan'), 0, 0)] * 3, submeshes=[[0, 1, 2]]))
        with self.assertRaisesRegex(UserError, 'node gốc'):
            gltf.Glb().to_bytes()

    def test_empty_submesh_and_quads(self):
        g = gltf.Glb()
        quads = gltf.triangulate_quads([0, 1, 2, 3])
        self.assertEqual(quads, [0, 1, 2, 0, 2, 3])
        g.add_mesh_node(gltf.unity_to_gltf(gltf.MeshData(
            'Q', [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], submeshes=[quads, [], gltf.SubMesh([0, 1], gltf.LINES)])))
        self.assertEqual(len(g.warnings), 1)
        doc, binary = gltf.load_glb(g.to_bytes())
        prims = doc['meshes'][0]['primitives']
        self.assertEqual(len(prims), 3)
        self.assertEqual(prims[2]['mode'], gltf.LINES)
        self.assertNotIn('mode', prims[0])
        self.assertEqual(gltf.read_accessor(doc, binary, prims[0]['indices']), [0, 2, 1, 0, 3, 2])  # đã đảo winding
        self.assertEqual(gltf.validate_glb(g.to_bytes()), [])
        with self.assertRaises(UserError):
            gltf.triangulate_quads([0, 1, 2])


if __name__ == '__main__':
    unittest.main()
