"""Unit test cho unity2cocos.apk: loader (zip/split/xapk), mesh adapter, màu chính material, chọn biến thể GLSL,
lọc GLES, render state, audio, quy ước CLI.

Dữ liệu tổng hợp: zip / file sinh trong thư mục tạm, typetree shader viết tay (fixtures/apk/shader_typetree.json),
object UnityPy giả. Test trên APK thật: đặt U2C_SMOKE_APK=<file .apk|.xapk|thư mục> (cần UnityPy), không đặt thì skip.
"""
import argparse
import contextlib
import io
import json
import os
import shutil
import struct
import tempfile
import unittest
import zipfile
from types import SimpleNamespace

from unity2cocos.apk import audio, export, glsl, inventory, loader, mesh_adapter, objects
from unity2cocos.cocos import gltf
from unity2cocos.core import builtin_shaders as bs
from unity2cocos.core import cli

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures', 'apk')
SMOKE_APK = os.environ.get('U2C_SMOKE_APK')


def has_module(name):
    try:
        __import__(name)
        return True
    except ImportError:
        return False


def serialized_header(size, version=17):
    """Header SerializedFile hợp lệ (big-endian) dài 64 byte cho file `size` byte."""
    if version >= 22:
        head = struct.pack('>IIII', 0, 0, version, 0) + b'\x00\x00\x00\x00'
        head += struct.pack('>I', 100) + struct.pack('>qq', size, 200) + struct.pack('>q', 0)
    else:
        head = struct.pack('>IIII', 100, size, version, 200)
    return head.ljust(64, b'\x00')


def serialized_file(size=300, version=17):
    return serialized_header(size, version) + b'\x01' * (size - 64)


BUNDLE = b'UnityFS\x00' + b'\x00' * 200


def run_cli(fn, argv):
    """cli.run với stdout/stderr gom lại -> (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.run(fn, argv)
    return code, out.getvalue(), err.getvalue()


def load_shader_fixture():
    with open(os.path.join(FIX, 'shader_typetree.json'), encoding='utf-8') as fh:
        return json.load(fh)


# ---- loader ------------------------------------------------------------------------------------
class TestLoaderClassify(unittest.TestCase):
    def test_signatures(self):
        self.assertEqual(loader.classify(BUNDLE[:64], len(BUNDLE), 'data.unity3d'), 'bundle')
        self.assertEqual(loader.classify(b'UnityWebData1.0\x00'.ljust(64, b'\0'), 500, 'x.data'), 'web')
        self.assertEqual(loader.classify(b'\x00' * 64, 500, 'sharedassets0.assets.resS'), 'resource')
        self.assertEqual(loader.classify(b'\x00' * 64, 500, 'sharedassets0.resource'), 'resource')

    def test_serialized_header(self):
        self.assertEqual(loader.classify(serialized_header(300), 300, 'level0'), 'serialized')
        self.assertEqual(loader.classify(serialized_header(300, 22), 300, 'level0'), 'serialized')
        # file_size trong header lớn hơn file thật -> không phải SerializedFile
        self.assertIsNone(loader.classify(serialized_header(5000), 300, 'level0'))
        # file nhỏ, dex, png, metadata IL2CPP -> không phải dữ liệu Unity
        self.assertIsNone(loader.classify(serialized_header(100), 100, 'tiny'))
        self.assertIsNone(loader.classify(b'dex\n035\x00'.ljust(64, b'\1'), 9000, 'classes.dex'))
        self.assertIsNone(loader.classify(b'\x89PNG\r\n\x1a\n'.ljust(64, b'\0'), 9000, 'a.png'))
        self.assertIsNone(loader.classify(b'\xaf\x1b\xb1\xfa\x1f'.ljust(64, b'\0'), 9000, 'global-metadata.dat'))

    def test_helpers(self):
        self.assertEqual(loader.split_key('assets/bin/Data/level1.split12'), ('assets/bin/Data/level1', 12))
        self.assertIsNone(loader.split_key('assets/bin/Data/level1'))
        self.assertTrue(loader.in_assets('assets/bin/Data/level0'))
        self.assertTrue(loader.in_assets('base/assets/bin/Data/level0'))      # .aab
        self.assertFalse(loader.in_assets('lib/arm64-v8a/libunity.so'))
        self.assertFalse(loader.in_assets('assets'))


class TestLoaderCollect(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='u2c-test-apk-')

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def make_apk(self, path, extra=None, split_level=True):
        level = serialized_file(300)
        with zipfile.ZipFile(path, 'w') as z:
            z.writestr('AndroidManifest.xml', b'\x03\x00' * 40)
            z.writestr('classes.dex', b'dex\n035\x00' + b'\1' * 300)
            z.writestr('lib/arm64-v8a/libunity.so', b'\x7fELF' + b'\0' * 300)
            z.writestr('assets/bin/Data/data.unity3d', BUNDLE)
            z.writestr('assets/bin/Data/sharedassets0.resource', b'\x05' * 50)
            z.writestr('assets/bin/Data/Managed/Metadata/global-metadata.dat', b'\xaf\x1b\xb1\xfa' + b'\0' * 300)
            if split_level:
                z.writestr('assets/bin/Data/level0.split0', level[:120])
                z.writestr('assets/bin/Data/level0.split1', level[120:250])
                z.writestr('assets/bin/Data/level0.split2', level[250:])
            for name, data in (extra or {}).items():
                z.writestr(name, data)
        return level

    def test_apk_split_merged(self):
        apk = os.path.join(self.tmp, 'game.apk')
        level = self.make_apk(apk)
        tally = cli.Tally()
        entries, info = loader.collect(apk, tally)
        try:
            by = {e.name: e for e in entries}
            self.assertEqual(sorted(by), ['assets/bin/Data/data.unity3d', 'assets/bin/Data/level0',
                                          'assets/bin/Data/sharedassets0.resource'])
            self.assertEqual(by['assets/bin/Data/level0'].kind, 'serialized')
            self.assertEqual(by['assets/bin/Data/level0'].parts, 3)
            self.assertEqual(by['assets/bin/Data/level0'].read(), level)      # ghép đúng thứ tự split
            self.assertEqual(by['assets/bin/Data/data.unity3d'].kind, 'bundle')
            self.assertEqual(info['kind'], 'zip .apk')
            self.assertGreaterEqual(info['ignored'], 4)    # manifest, dex, so, metadata
            self.assertFalse(tally)
        finally:
            loader.close_handles(info)

    def test_split_missing_part(self):
        apk = os.path.join(self.tmp, 'broken.apk')
        level = serialized_file(300)
        with zipfile.ZipFile(apk, 'w') as z:
            z.writestr('assets/bin/Data/level0.split0', level[:100])
            z.writestr('assets/bin/Data/level0.split2', level[200:])
            z.writestr('assets/bin/Data/data.unity3d', BUNDLE)
        tally = cli.Tally()
        entries, info = loader.collect(apk, tally)
        loader.close_handles(info)
        self.assertEqual([e.name for e in entries], ['assets/bin/Data/data.unity3d'])
        self.assertIn('file split thiếu phần (bỏ qua)', tally.counts)

    def test_xapk_nested_apk_and_obb(self):
        base = os.path.join(self.tmp, 'base.apk')
        self.make_apk(base, split_level=False)
        obb = io.BytesIO()
        with zipfile.ZipFile(obb, 'w') as z:
            z.writestr('assets/bin/Data/level1', serialized_file(400))
            z.writestr('assets/bin/Data/unity_obb_guid', b'abc')
        cfg = io.BytesIO()
        with zipfile.ZipFile(cfg, 'w') as z:
            z.writestr('lib/arm64-v8a/libil2cpp.so', b'\x7fELF' + b'\0' * 200)
        xapk = os.path.join(self.tmp, 'game.xapk')
        with zipfile.ZipFile(xapk, 'w') as z:
            z.write(base, 'com.game.apk')
            z.writestr('config.arm64_v8a.apk', cfg.getvalue())
            z.writestr('Android/obb/com.game/main.1.com.game.obb', obb.getvalue())
            z.writestr('manifest.json', b'{}')
            z.writestr('icon.png', b'\x89PNG' + b'\0' * 200)
        tally = cli.Tally()
        entries, info = loader.collect(xapk, tally)
        try:
            names = sorted((e.container, e.name) for e in entries)
            self.assertIn(('com.game.apk', 'assets/bin/Data/data.unity3d'), names)
            self.assertIn(('Android/obb/com.game/main.1.com.game.obb', 'assets/bin/Data/level1'), names)
            self.assertEqual(len(info['containers']), 4)      # xapk + 2 apk + obb
            self.assertFalse(tally)
        finally:
            loader.close_handles(info)

    def test_directory_and_single_split_file(self):
        data = os.path.join(self.tmp, 'Data')
        os.makedirs(data)
        level = serialized_file(300)
        for i, chunk in enumerate((level[:150], level[150:])):
            with open(os.path.join(data, f'level3.split{i}'), 'wb') as fh:
                fh.write(chunk)
        with open(os.path.join(data, 'readme.txt'), 'w') as fh:
            fh.write('not unity')
        entries, info = loader.collect(data)
        self.assertEqual([(e.name, e.parts) for e in entries], [('level3', 2)])
        self.assertEqual(entries[0].read(), level)
        self.assertEqual(info['ignored'], 1)
        entries, info = loader.collect(os.path.join(data, 'level3.split1'))
        self.assertEqual([(e.name, e.parts, e.read() == level) for e in entries], [('level3', 2, True)])

    def test_no_unity_data_is_error(self):
        apk = os.path.join(self.tmp, 'notunity.apk')
        with zipfile.ZipFile(apk, 'w') as z:
            z.writestr('assets/index.html', b'<html></html>' * 20)
            z.writestr('classes.dex', b'dex\n035\x00' + b'\1' * 300)
        with self.assertRaises(cli.UserError):
            loader.open_input(apk)
        code, _, err = run_cli(inventory.main, [apk])
        self.assertEqual(code, 2)
        self.assertIn('Lỗi:', err)

    def test_empty_inventory_exits_nonzero(self):
        """Claim apk_inventory.py:10,16: có file nhưng 0 object -> exit != 0 (không in inventory rỗng)."""
        apk = os.path.join(self.tmp, 'split_only.apk')
        self.make_apk(apk)
        saved = loader.build_env
        loader.build_env = lambda entries, search, tally: SimpleNamespace(objects=[], assets=[], files={})
        try:
            code, out, err = run_cli(inventory.main, [apk])
        finally:
            loader.build_env = saved
        self.assertEqual(code, 2)
        self.assertIn('không có object Unity nào', err)
        self.assertNotIn('== Mesh', out)

    def test_bad_paths_exit_2(self):
        missing = os.path.join(self.tmp, 'khong_co.apk')
        for fn, argv in ((inventory.main, [missing]), (export.main, [missing, self.tmp]),
                         (audio.main, [missing, self.tmp]), (glsl.main, [missing, '--list'])):
            code, _, err = run_cli(fn, argv)
            self.assertEqual(code, 2, fn.__module__)
            self.assertIn('Lỗi:', err)

    def test_help_exits_0(self):
        for fn in (inventory.main, export.main, audio.main, glsl.main):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as cm:
                fn(['--help'])
            self.assertEqual(cm.exception.code, 0)
            self.assertIn('u2c.py', out.getvalue())


# ---- mesh adapter -------------------------------------------------------------------------------
class TestMeshAdapter(unittest.TestCase):
    def test_first_index(self):
        self.assertEqual(mesh_adapter.first_index(12, True), 6)
        self.assertEqual(mesh_adapter.first_index(12, False), 3)
        with self.assertRaises(cli.UserError):
            mesh_adapter.first_index(3, True)

    def test_submeshes_base_vertex_and_topology(self):
        pos = [(i, 0, 0) for i in range(8)]
        idx = [0, 1, 2,  0, 1, 2,  0, 1, 2, 3,  0, 1, 2, 3]
        subs = [(0, 3, 0, 0), (3, 3, 0, 3), (6, 4, 2, 4), (10, 4, 1, 0)]
        tally = cli.Tally()
        md = mesh_adapter.build_meshdata('M', pos, idx, subs, tally=tally)
        got = [s.indices for s in md.subs()]
        self.assertEqual(got[0], [0, 1, 2])
        self.assertEqual(got[1], [3, 4, 5])                          # baseVertex cộng vào
        self.assertEqual(got[2], [4, 5, 6, 4, 6, 7])                 # quad -> 2 tam giác
        self.assertEqual(got[3], [0, 1, 2, 2, 1, 3])                 # strip: tam giác lẻ đảo chiều
        self.assertEqual(mesh_adapter.strip_to_triangles([0, 1, 2, 2, 3, 4]), [0, 1, 2, 3, 2, 4])  # bỏ suy biến
        self.assertEqual(len(md.submeshes), 4)                       # không gộp submesh (gen_gym cũ gộp)
        self.assertIn('submesh topology Quads (đã đổi/giữ mode glTF)', tally.counts)

    def test_out_of_range(self):
        with self.assertRaises(cli.UserError):
            mesh_adapter.build_meshdata('M', [(0, 0, 0)] * 3, [0, 1, 2], [(0, 6, 0, 0)])
        with self.assertRaises(cli.UserError):
            mesh_adapter.build_meshdata('M', [(0, 0, 0)] * 3, [0, 1, 5], [(0, 3, 0, 0)])

    def test_winding_and_axes(self):
        """Tam giác Unity (thuận chiều kim đồng hồ nhìn từ -Z, normal (0,0,-1)) -> glTF: lật X, đảo winding,
        normal hình học CCW trùng normal đỉnh đã lật."""
        tmp = tempfile.mkdtemp(prefix='u2c-test-apk-')
        try:
            pos = [(0, 0, 0), (0, 1, 0), (1, 0, 0)]
            md = mesh_adapter.build_meshdata('Tri', pos, [0, 1, 2], [(0, 3, 0, 0)], normals=[(0, 0, -1)] * 3,
                                             uv0=[(0, 0), (0, 1), (1, 0)], tangents=[(1, 0, 0, 1)] * 3)
            path = os.path.join(tmp, 'tri.glb')
            mesh_adapter.write_glb(md, path, ['Mat'])
            self.assertEqual(gltf.validate_glb(path), [])
            doc, b = gltf.load_glb(path)
            prim = doc['meshes'][0]['primitives'][0]
            p = gltf.read_accessor(doc, b, prim['attributes']['POSITION'])
            i = gltf.read_accessor(doc, b, prim['indices'])
            n = gltf.read_accessor(doc, b, prim['attributes']['NORMAL'])
            uv = gltf.read_accessor(doc, b, prim['attributes']['TEXCOORD_0'])
            self.assertEqual(i, [0, 2, 1])
            self.assertEqual(p[2], (-1.0, 0.0, 0.0))
            self.assertEqual(uv[1], (0.0, 0.0))                       # v -> 1 - v
            a, bb, c = (p[k] for k in i)
            u = [bb[k] - a[k] for k in range(3)]
            w = [c[k] - a[k] for k in range(3)]
            cross = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
            self.assertEqual(tuple(round(x, 6) + 0.0 for x in cross), tuple(x + 0.0 for x in n[0]))
            self.assertEqual(doc['materials'][0]['name'], 'Mat')
        finally:
            shutil.rmtree(tmp)

    def test_32bit_indices(self):
        tmp = tempfile.mkdtemp(prefix='u2c-test-apk-')
        try:
            n = 70000
            pos = [(float(k % 100), float(k // 100), 0.0) for k in range(n)]
            md = mesh_adapter.build_meshdata('Big', pos, [0, 1, n - 1, 2, 3, 4], [(0, 3, 0, 0), (3, 3, 0, 0)])
            path = os.path.join(tmp, 'big.glb')
            mesh_adapter.write_glb(md, path)
            self.assertEqual(gltf.validate_glb(path), [])
            doc, _ = gltf.load_glb(path)
            prims = doc['meshes'][0]['primitives']
            self.assertEqual(len(prims), 2)
            self.assertEqual(doc['accessors'][prims[0]['indices']]['componentType'], gltf.UNSIGNED_INT)
            self.assertEqual(doc['accessors'][prims[1]['indices']]['componentType'], gltf.UNSIGNED_SHORT)
        finally:
            shutil.rmtree(tmp)

    def test_attribute_dims(self):
        md = mesh_adapter.build_meshdata('D', [(0, 0, 0, 1)] * 3, [0, 1, 2], [(0, 3, 0, 0)],
                                         normals=[(0, 1, 0, 0)] * 3, uv0=[(0.5, 0.5, 9)] * 3, colors=[(1, 0, 0)] * 3)
        self.assertEqual(md.positions[0], (0.0, 0.0, 0.0))
        self.assertEqual(md.normals[0], (0.0, 1.0, 0.0))
        self.assertEqual(md.uv0[0], (0.5, 0.5))
        self.assertEqual(md.colors[0], (1.0, 0.0, 0.0, 1.0))


# ---- material: màu chính ----------------------------------------------------------------------------
class FakeObj:
    def __init__(self, typ, pid, file='sharedassets0.assets'):
        self.type = SimpleNamespace(name=typ)
        self.path_id = pid
        self.assets_file = SimpleNamespace(name=file)


class FakeObjs:
    """Đủ hàm Objects mà export.material_record dùng."""

    def __init__(self, trees, shader_tree):
        self.trees = trees
        self.shader_tree = shader_tree
        self.by_pid = {pid: FakeObj(t.get('_type', 'Material'), pid) for pid, t in trees.items()}

    def tree(self, obj, what=None):
        return self.trees.get(obj.path_id)

    def name(self, obj):
        return self.trees[obj.path_id].get('m_Name', '')

    def deref(self, owner, ref, what=None):
        pid = objects.ref_ids(ref)[1]
        return self.by_pid.get(pid)

    def material_shader(self, mobj, d):
        if self.shader_tree is None:
            return '', None, {}
        t = self.shader_tree
        return objects.shader_name_of(t), objects.shader_props(t), objects.shader_defaults(t)


def material_tree(colors, name='Shooter'):
    return {'m_Name': name, 'm_Shader': {'m_FileID': 0, 'm_PathID': 99},
            'm_ValidKeywords': ['_MAIN_LIGHT_SHADOWS'], 'm_InvalidKeywords': [], 'm_CustomRenderQueue': -1,
            'm_SavedProperties': {
                'm_TexEnvs': [('_BaseMap', {'m_Texture': {'m_FileID': 0, 'm_PathID': 5},
                                            'm_Scale': {'x': 2.0, 'y': 2.0}, 'm_Offset': {'x': 0.0, 'y': 0.5}})],
                'm_Floats': [('_ZWrite', 1.0)], 'm_Colors': colors}}


class TestMaterialColor(unittest.TestCase):
    def setUp(self):
        self.shader = load_shader_fixture()

    def test_shader_name_and_props(self):
        self.assertEqual(objects.shader_name_of(self.shader), 'Test/Toon Lit')
        self.assertEqual(objects.shader_name_of({'m_Name': '', 'm_Script': b'Shader "Old/One" { }'}), 'Old/One')
        props = dict(objects.shader_props(self.shader))
        self.assertEqual(props['_BaseColor'], ['MainColor'])
        self.assertEqual(props['_Color'], ['HideInInspector'])
        self.assertEqual(props['_ZWrite'], ['Toggle'])
        self.assertEqual(bs.main_color_property(objects.shader_props(self.shader)), '_BaseColor')
        self.assertEqual(bs.main_texture_property(objects.shader_props(self.shader)), '_BaseMap')
        self.assertEqual(objects.shader_defaults(self.shader)['_Cull'], (2.0, 0.0, 0.0, 0.0))

    def test_base_color_beats_stale_color(self):
        """Claim apk_export_room.py:43-45: m_Colors xếp _BaseColor rồi _Color; _Color cũ (0.906) không được thắng."""
        colors = [('_BaseColor', {'r': 0.66, 'g': 0.109, 'b': 0.152, 'a': 1.0}),
                  ('_Color', {'r': 0.906, 'g': 0.906, 'b': 0.906, 'a': 1.0})]
        trees = {1: material_tree(colors), 5: {'_type': 'Texture2D', 'm_Name': 'Tex'}}
        objs = FakeObjs(trees, self.shader)
        tally = cli.Tally()
        rec = export.material_record(objs, objs.by_pid[1], tally, {'sharedassets0.assets:5': 'textures/Tex.png'})
        self.assertEqual(rec['shader'], 'Test/Toon Lit')
        self.assertEqual(rec['main_color_property'], '_BaseColor')
        self.assertEqual(rec['main_color'], [0.66, 0.109, 0.152, 1.0])
        self.assertEqual(rec['main_color_255'], [168, 28, 39, 255])
        self.assertEqual(rec['main_texture']['texture'], 'Tex')
        self.assertEqual(rec['main_texture']['file'], 'textures/Tex.png')
        self.assertEqual(rec['main_texture']['scale'], [2.0, 2.0])
        self.assertEqual(rec['keywords'], ['_MAIN_LIGHT_SHADOWS'])
        self.assertFalse(tally)

    def test_main_color_flag_on_color(self):
        shader = json.loads(json.dumps(self.shader))
        for p in shader['m_ParsedForm']['m_PropInfo']['m_Props']:
            p['m_Flags'] = 256 if p['m_Name'] == '_Color' else 0
        colors = [('_BaseColor', {'r': 0.1, 'g': 0.1, 'b': 0.1, 'a': 1.0}),
                  ('_Color', {'r': 0.9, 'g': 0.8, 'b': 0.7, 'a': 1.0})]
        objs = FakeObjs({1: material_tree(colors)}, shader)
        rec = export.material_record(objs, objs.by_pid[1], cli.Tally(), {})
        self.assertEqual(rec['main_color_property'], '_Color')
        self.assertEqual(rec['main_color'], [0.9, 0.8, 0.7, 1.0])

    def test_default_when_material_lacks_property(self):
        objs = FakeObjs({1: material_tree([('_Color', {'r': 1, 'g': 1, 'b': 1, 'a': 1})])}, self.shader)
        rec = export.material_record(objs, objs.by_pid[1], cli.Tally(), {})
        self.assertEqual(rec['main_color_property'], '_BaseColor')
        self.assertEqual(rec['main_color'], [0.5, 0.25, 0.125, 1.0])
        self.assertTrue(rec['main_color_from'].startswith('mặc định shader'))

    def test_unreadable_shader_guess_is_counted(self):
        colors = [('_BaseColor', {'r': 0.2, 'g': 0.3, 'b': 0.4, 'a': 1.0}), ('_Color', {'r': 1, 'g': 1, 'b': 1, 'a': 1})]
        objs = FakeObjs({1: material_tree(colors)}, None)
        tally = cli.Tally()
        rec = export.material_record(objs, objs.by_pid[1], tally, {})
        self.assertEqual(rec['main_color_property'], '_BaseColor')
        self.assertIn('đoán', rec['main_color_from'])
        self.assertTrue(tally)


# ---- glsl ----------------------------------------------------------------------------------------------
def blob_entry(keywords, code, version=202012090, ptype=4):
    """Một sub-program trong blob GLES (LoadGpuProgramFromData) dựng tay."""
    out = struct.pack('<II', version, ptype) + b'\0' * 12 + (b'\0' * 4 if version >= 201608170 else b'')

    def aligned(s):
        raw = s.encode()
        b = struct.pack('<I', len(raw)) + raw
        return b + b'\0' * ((4 - len(raw) % 4) % 4)
    out += struct.pack('<I', len(keywords)) + b''.join(aligned(k) for k in keywords)
    if 201806140 <= version < 202012090:
        out += struct.pack('<I', 0)
    out += struct.pack('<I', len(code)) + code
    return out + b'\0' * ((4 - len(out) % 4) % 4)


def blob_segment(entries, entry_size=12):
    head = struct.pack('<I', len(entries))
    body = b''
    offs = []
    base = 4 + entry_size * len(entries)
    for e in entries:
        offs.append((base + len(body), len(e)))
        body += e
    for off, ln in offs:
        head += struct.pack('<III', off, ln, 0) if entry_size == 12 else struct.pack('<II', off, ln)
    return head + body


GLSL = {k: f'#ifdef VERTEX\n#version 300 es\n// {k}\nvoid main(){{}}\n#endif\n#ifdef FRAGMENT\n#endif\n'.encode()
        for k in ('base', 'shadows', 'shadows_add', 'caster')}


class TestGlsl(unittest.TestCase):
    def setUp(self):
        self.tree = load_shader_fixture()
        self.pf = self.tree['m_ParsedForm']
        self.forward = self.pf['m_SubShaders'][0]['m_Passes'][0]

    def test_gles_platform(self):
        self.assertEqual(glsl.gles_platform([18, 9]), (1, 9, (2, 3, 4)))
        self.assertEqual(glsl.gles_platform([5, 18]), (0, 5, (5,)))
        self.assertIsNone(glsl.gles_platform([18, 14]))

    def test_gles_filter(self):
        """Claim D06 §11.3 dòng 763-765: m_PlayerSubPrograms trộn GLES3 (4) với Vulkan (25) -> chỉ giữ GLES."""
        kept, other = glsl.gles_subprograms(self.forward['progVertex'], (2, 3, 4))
        self.assertEqual(len(kept), 6)
        self.assertEqual(other, 3)
        self.assertTrue(all(sp['m_GpuProgramType'] == 4 for sp in kept))
        cands = glsl.unique_variants([(glsl.keyword_set(sp, self.pf['m_KeywordNames']), sp) for sp in kept])
        self.assertEqual(len(cands), 3)        # 2 tier lặp lại cùng biến thể
        ks, sp = glsl.pick_variant(cands, {'_MAIN_LIGHT_SHADOWS'})
        self.assertEqual(sp['m_BlobIndex'], 1)                       # không phải blob Vulkan 7
        self.assertEqual(ks, frozenset({'_MAIN_LIGHT_SHADOWS', '_ALWAYS_ON'}))

    def test_pick_variant(self):
        A, B, C, X = 'A', 'B', 'C', 'X'
        cands = [(frozenset({A, X}), 1), (frozenset({A, B, C, X}), 2), (frozenset({A, B, X}), 3), (frozenset({X}), 4)]
        self.assertEqual(glsl.pick_variant(cands, {A, B})[1], 3)     # keyword luôn bật X vẫn chọn được (variant.py cũ: không)
        self.assertEqual(glsl.pick_variant(cands, set())[1], 4)
        self.assertEqual(glsl.pick_variant(cands, {A, B, C, 'D'})[1], 2)
        self.assertEqual(glsl.pick_variant([(frozenset(), 'a'), (frozenset(), 'b')], {A})[1], 'a')
        self.assertIsNone(glsl.pick_variant([], {A}))

    def test_old_keyword_formats(self):
        pass_ = {'m_NameIndices': [('FOG_LINEAR', 3), ('_ALPHATEST_ON', 7)]}
        by = glsl.name_index(pass_)
        sp = {'m_GlobalKeywordIndices': [3], 'm_LocalKeywordIndices': [7], 'm_GpuProgramType': 4}
        self.assertEqual(glsl.keyword_set(sp, None, by), frozenset({'FOG_LINEAR', '_ALPHATEST_ON'}))
        self.assertIsNone(glsl.keyword_set({'m_GpuProgramType': 4}, None, {}))
        self.assertEqual(glsl.flatten_subprograms({'m_SubPrograms': [sp]}), [sp])

    def test_blob_entry_and_text(self):
        e = blob_entry(['DIRECTIONAL', 'LIGHTPROBE_SH'], GLSL['base'])
        p = glsl.parse_entry(e)
        self.assertEqual(p['keywords'], ['DIRECTIONAL', 'LIGHTPROBE_SH'])
        self.assertEqual(p['code'], GLSL['base'])
        self.assertEqual(glsl.glsl_text(e), GLSL['base'].decode().rstrip() + '\n')
        old = blob_entry(['FOG_LINEAR'], GLSL['base'], version=201806140)
        self.assertEqual(glsl.parse_entry(old)['keywords'], ['FOG_LINEAR'])
        self.assertTrue(glsl.glsl_text(old).startswith('#ifdef VERTEX'))
        with self.assertRaises(ValueError):                           # không ghi .glsl 0 byte
            glsl.glsl_text(blob_entry([], b'\x00\x00binary'))

    def test_blob_table(self):
        entries = [b'aaaa', b'bbbbbbbb']
        self.assertEqual(glsl.blob_table(blob_segment(entries, 12), 12), [(28, 4, 0), (32, 8, 0)])
        self.assertEqual(glsl.blob_table(blob_segment(entries, 8), 8), [(20, 4, 0), (24, 8, 0)])
        with self.assertRaises(ValueError):
            glsl.blob_table(struct.pack('<I', 999) + b'\0' * 8, 12)
        tree = {'compressedBlob': b'xxABCDyy', 'offsets': [2, [0]], 'compressedLengths': [4, [2]],
                'decompressedLengths': [4, [2]]}
        self.assertEqual(glsl.read_segments(tree, 0, lambda b, n: b), [b'ABCD'])     # Unity < 2021: số
        self.assertEqual(glsl.read_segments(tree, 1, lambda b, n: b), [b'xx'])       # 2021+: list đoạn

    def test_state_lines(self):
        st = self.forward['m_State']
        defaults = objects.shader_defaults(self.tree)
        lines = glsl.state_lines(st, defaults)
        self.assertEqual(lines[0], 'Blend [_SrcBlend] (mặc định shader: SrcAlpha) OneMinusSrcAlpha')
        self.assertIn('ZWrite [_ZWrite] (mặc định shader: On)', lines)
        self.assertIn('ZTest LEqual', lines)
        self.assertIn('Cull [_Cull] (mặc định shader: Back)', lines)
        lines = glsl.state_lines(st, defaults, {'_ZWrite': 0.0, '_Cull': 0.0})
        self.assertIn('ZWrite [_ZWrite] (material: Off)', lines)
        self.assertIn('Cull [_Cull] (material: Off)', lines)
        caster = glsl.state_lines(self.pf['m_SubShaders'][0]['m_Passes'][1]['m_State'])
        self.assertEqual(caster, ['Blend Off', 'ZWrite On', 'ZTest LEqual', 'Cull Back', 'ColorMask 0'])

    @unittest.skipUnless(has_module('lz4'), 'cần lz4')
    def test_write_variants_end_to_end(self):
        import lz4.block
        seg = blob_segment([blob_entry(['_ALWAYS_ON'], GLSL['base']),
                            blob_entry(['_MAIN_LIGHT_SHADOWS', '_ALWAYS_ON'], GLSL['shadows']),
                            blob_entry(['_MAIN_LIGHT_SHADOWS', '_ADDITIONAL_LIGHTS', '_ALWAYS_ON'], GLSL['shadows_add']),
                            blob_entry([], GLSL['caster'])])
        comp = lz4.block.compress(seg, store_size=False)
        tree = dict(self.tree)
        tree.update({'compressedBlob': comp, 'offsets': [[0], [0]], 'compressedLengths': [[len(comp)], [0]],
                     'decompressedLengths': [[len(seg)], [0]]})
        sd = glsl.ShaderData(FakeObj('Shader', 7), tree)
        tmp = tempfile.mkdtemp(prefix='u2c-test-apk-')
        try:
            failures, tally = cli.Tally(), cli.Tally()
            with contextlib.redirect_stdout(io.StringIO()):
                n = glsl.write_variants(sd, {'_MAIN_LIGHT_SHADOWS'}, tmp, False, failures, tally)
            self.assertEqual(n, 2)
            self.assertFalse(failures)
            self.assertIn('pass không có biến thể GLES', tally.counts)          # VulkanOnly: không crash
            with open(os.path.join(tmp, 'sub0_p0_ForwardLit.glsl'), encoding='utf-8') as fh:
                text = fh.read()
            self.assertIn('// shadows\n', text)
            self.assertTrue(text.startswith('// u2c glsl: shader "Test/Toon Lit"'))
            self.assertIn('extra: _ALWAYS_ON', text)
            self.assertTrue(os.path.getsize(os.path.join(tmp, 'sub0_p1_ShadowCaster.glsl')) > 0)
            self.assertFalse(os.path.exists(os.path.join(tmp, 'sub0_p3_VulkanOnly.glsl')))
            alldir = os.path.join(tmp, 'all')
            with contextlib.redirect_stdout(io.StringIO()):
                n = glsl.write_variants(sd, set(), alldir, True, failures, cli.Tally())
            self.assertEqual(n, 4)
            with open(os.path.join(alldir, 'sub0_p0_ForwardLit', 'index.txt'), encoding='utf-8') as fh:
                self.assertEqual(len(fh.read().splitlines()), 3)
            # Unity < 2021.2: không có m_KeywordNames -> keyword đọc từ blob, vẫn chọn đúng biến thể
            old = json.loads(json.dumps(self.tree))
            del old['m_ParsedForm']['m_KeywordNames']
            old.update({k: tree[k] for k in ('compressedBlob', 'offsets', 'compressedLengths', 'decompressedLengths')})
            sd_old = glsl.ShaderData(FakeObj('Shader', 8), old)
            self.assertIsNone(sd_old.variants(old['m_ParsedForm']['m_SubShaders'][0]['m_Passes'][0])[0][0][0])
            olddir = os.path.join(tmp, 'old')
            with contextlib.redirect_stdout(io.StringIO()):
                n = glsl.write_variants(sd_old, {'_MAIN_LIGHT_SHADOWS', '_ALWAYS_ON'}, olddir, False, failures,
                                        cli.Tally())
            self.assertEqual(n, 2)
            with open(os.path.join(olddir, 'sub0_p0_ForwardLit.glsl'), encoding='utf-8') as fh:
                self.assertIn('// shadows\n', fh.read())
        finally:
            shutil.rmtree(tmp)


# ---- audio / export helpers ---------------------------------------------------------------------
class TestAudioAndNames(unittest.TestCase):
    def test_match_name(self):
        self.assertTrue(audio.match_name('BGM_Home', []))
        self.assertTrue(audio.match_name('BGM_Home', ['bgm']))
        self.assertTrue(audio.match_name('sfx_click', ['SFX_*']))
        self.assertFalse(audio.match_name('sfx_click', ['bgm', 'x_*']))

    def test_sample_format(self):
        self.assertEqual(audio.sample_format(b'RIFF\0\0\0\0WAVE'), 'wav')
        self.assertEqual(audio.sample_format(b'OggS\0\0\0\0\0\0\0\0'), 'ogg')
        self.assertEqual(audio.sample_format(b'\0\0\0\x20ftypM4A '), 'm4a')
        self.assertIsNone(audio.sample_format(b'FSB5\0\0\0\0\0\0\0\0'))

    def test_ffmpeg_required_for_mp3(self):
        tmp = tempfile.mkdtemp(prefix='u2c-test-apk-')
        try:
            dummy = os.path.join(tmp, 'x.apk')
            with open(dummy, 'wb') as fh:
                fh.write(b'PK')
            with self.assertRaises(cli.UserError):
                audio.find_ffmpeg(os.path.join(tmp, 'khong_co_ffmpeg.exe'))
            saved = audio.find_ffmpeg
            audio.find_ffmpeg = lambda explicit=None: None
            try:
                code, _, err = run_cli(audio.main, [dummy, tmp, '--format', 'mp3'])
            finally:
                audio.find_ffmpeg = saved
            self.assertEqual(code, 2)
            self.assertIn('ffmpeg', err)
        finally:
            shutil.rmtree(tmp)

    def test_unique_names(self):
        names = export.UniqueNames()
        self.assertEqual(names.get('Cube', '.glb'), 'Cube.glb')
        self.assertEqual(names.get('cube', '.glb'), 'cube_2.glb')
        self.assertEqual(names.get('a/b:c', '.png'), 'a_b_c.png')
        self.assertEqual(names.get('CON', '.png'), 'CON_.png')
        self.assertEqual(names.get('', '.png'), 'unnamed.png')


# ---- review apk_extension: hồi quy ------------------------------------------------------------------
def channels_2018(**spec):
    """m_Channels kiểu 2018+ (14 kênh): spec tên kênh -> (offset, format, dimension)."""
    index = {'positions': 0, 'normals': 1, 'tangents': 2, 'colors': 3, 'uv0': 4, 'uv1': 5, 'uv2': 6, 'uv3': 7}
    out = [SimpleNamespace(stream=0, offset=0, format=0, dimension=0) for _ in range(14)]
    for name, (off, fmt, dim) in spec.items():
        out[index[name]] = SimpleNamespace(stream=0, offset=off, format=fmt, dimension=dim)
    return out


def fake_mesh(channels=None, vertex_count=3, submeshes=1, **extra):
    vd = SimpleNamespace(m_VertexCount=vertex_count, m_Channels=channels)
    subs = [SimpleNamespace(firstByte=0, indexCount=3, topology=0, baseVertex=0) for _ in range(submeshes)]
    base = {'m_Name': 'M', 'm_VertexData': vd, 'm_SubMeshes': subs, 'm_BindPose': [], 'm_BoneNameHashes': [],
            'm_Shapes': None, 'm_CompressedMesh': None}
    base.update(extra)
    return SimpleNamespace(**base)


def fake_handler(version=(2022, 3, 0, 0), **fields):
    base = {'version': version, 'm_Vertices': [(0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0)],
            'm_IndexBuffer': [0, 1, 2], 'm_Use16BitIndices': True}
    for f in mesh_adapter.HANDLER_FIELDS.values():
        base.setdefault(f, None)
    base.update({'m_BoneWeights': None, 'm_BoneIndices': None})
    base.update(fields)
    return SimpleNamespace(**base)


class TestMeshChannels(unittest.TestCase):
    """APK-H1 (màu UNorm8 ra 0..255), M5 (mesh rỗng), M6 (skin cứng), L13 (UV2+)."""

    def test_format_kinds_per_unity_version(self):
        self.assertEqual(mesh_adapter.format_kind((2022, 3), 2), 'unorm8')
        self.assertEqual(mesh_adapter.format_kind((2022, 3), 3), 'snorm8')
        self.assertEqual(mesh_adapter.format_kind((2022, 3), 4), 'unorm16')
        self.assertEqual(mesh_adapter.format_kind((2022, 3), 5), 'snorm16')
        self.assertIsNone(mesh_adapter.format_kind((2022, 3), 0))          # Float
        self.assertIsNone(mesh_adapter.format_kind((2022, 3), 6))          # UInt8: không chuẩn hoá
        self.assertEqual(mesh_adapter.format_kind((2017, 4), 2), 'unorm8')    # kVertexFormatColor
        self.assertEqual(mesh_adapter.format_kind((2018, 4), 4), 'snorm8')    # bảng 2017 tới 2018
        self.assertEqual(mesh_adapter.format_kind((5, 6), 2), 'unorm8')       # kChannelFormatColor
        self.assertIsNone(mesh_adapter.format_kind((5, 6), 3))                # kChannelFormatByte
        # bố cục kênh: 2018+ màu ở kênh 3; trước 2018 màu ở kênh 2, tangent ở 7 (Unity 4: 5)
        self.assertEqual(mesh_adapter.channel_attributes((2019, 4))[3], 'colors')
        self.assertEqual(mesh_adapter.channel_attributes((2017, 4))[2], 'colors')
        self.assertEqual(mesh_adapter.channel_attributes((2017, 4))[5], 'uv2')
        self.assertEqual(mesh_adapter.channel_attributes((4, 7))[5], 'tangents')
        chans = channels_2018(positions=(0, 0, 3), colors=(12, 2, 4), normals=(16, 3, 4), uv0=(20, 4, 2))
        self.assertEqual(mesh_adapter.channel_kinds((2022, 3), chans),
                         {'colors': 'unorm8', 'normals': 'snorm8', 'uv0': 'unorm16'})
        self.assertEqual(mesh_adapter.channel_kinds((4, 7), None), {'colors': 'unorm8'})

    def test_normalize_values(self):
        n = mesh_adapter.normalize_values
        self.assertEqual(n([(255, 0, 51, 255)], 'unorm8'), [(1.0, 0.0, 0.2, 1.0)])
        self.assertEqual(n([(127, -127, -128, 0)], 'snorm8'), [(1.0, -1.0, -1.0, 0.0)])     # -128 kẹp về -1
        self.assertEqual(n([(65535, 0)], 'unorm16'), [(1.0, 0.0)])
        self.assertEqual(n([(32767, -32768)], 'snorm16'), [(1.0, -1.0)])
        floats = [(0.5, 0.25, 1.0, 1.0)]
        self.assertIs(n(floats, 'unorm8'), floats)          # đã là float (m_CompressedMesh): không chia lần nữa
        self.assertEqual(n([(3, 4)], None), [(3, 4)])

    def test_integer_colors_from_handler(self):
        """Màu Color32 UnityPy trả về (255, ...) nguyên: COLOR_0 phải là 1.0, không phải 255.0."""
        chans = channels_2018(positions=(0, 0, 3), colors=(12, 2, 4), normals=(16, 3, 4))
        h = fake_handler(m_Colors=[(255, 255, 255, 255), (0, 128, 255, 255), (255, 0, 0, 0)],
                         m_Normals=[(0, 0, -127, 0)] * 3)
        md = mesh_adapter.from_handler(fake_mesh(chans), h, 'Voxel')
        self.assertEqual(md.colors[0], (1.0, 1.0, 1.0, 1.0))
        self.assertAlmostEqual(md.colors[1][1], 128 / 255)
        self.assertEqual(md.normals[0], (0.0, 0.0, -1.0))
        tmp = tempfile.mkdtemp(prefix='u2c-test-apk-')
        try:
            path = os.path.join(tmp, 'voxel.glb')
            mesh_adapter.write_glb(md, path)
            self.assertEqual(gltf.validate_glb(path), [])
            doc, b = gltf.load_glb(path)
            col = gltf.read_accessor(doc, b, doc['meshes'][0]['primitives'][0]['attributes']['COLOR_0'])
            self.assertTrue(all(0.0 <= x <= 1.0 for c in col for x in c), col)
            self.assertEqual(col[0], (1.0, 1.0, 1.0, 1.0))
        finally:
            shutil.rmtree(tmp)

    @unittest.skipUnless(has_module('UnityPy'), 'cần UnityPy')
    def test_unitypy_vertex_stream_is_normalized(self):
        """Giải m_VertexData bằng chính MeshHandler của UnityPy (kênh UNorm8x4 / SNorm8x4 ra số nguyên thô)."""
        from UnityPy.helpers.MeshHelper import MeshHandler
        chans = channels_2018(positions=(0, 0, 3), colors=(12, 2, 4), normals=(16, 3, 4))
        data = b''
        for pos, col in (((0, 0, 0), (255, 0, 0, 255)), ((0, 1, 0), (0, 255, 0, 255)), ((1, 0, 0), (0, 0, 255, 0))):
            data += struct.pack('<3f', *pos) + bytes(col) + struct.pack('<4b', 0, 0, -127, 0)
        mesh = fake_mesh(chans)
        mesh.m_VertexData.m_DataSize = data
        h = MeshHandler(mesh, version=(2022, 3, 0, 0))
        h.read_vertex_data(chans, h.get_streams(chans, 3))
        self.assertEqual(h.m_Colors[0], (255, 0, 0, 255))        # dạng UnityPy giao: chưa chia
        h.m_IndexBuffer, h.m_Use16BitIndices = [0, 1, 2], True
        md = mesh_adapter.from_handler(mesh, h, 'M')
        self.assertEqual(md.colors, [(1.0, 0.0, 0.0, 1.0), (0.0, 1.0, 0.0, 1.0), (0.0, 0.0, 1.0, 0.0)])
        self.assertEqual(md.normals[2], (0.0, 0.0, -1.0))
        self.assertEqual(md.positions[1], (0.0, 1.0, 0.0))

    def test_empty_mesh_is_skip_not_failure(self):
        self.assertEqual(mesh_adapter.empty_reason(fake_mesh(submeshes=0)), '0 submesh')
        self.assertEqual(mesh_adapter.empty_reason(fake_mesh(vertex_count=0)), '0 đỉnh')
        self.assertIsNone(mesh_adapter.empty_reason(fake_mesh()))
        obj = SimpleNamespace(read=lambda: fake_mesh(submeshes=0), path_id=5)
        with self.assertRaises(mesh_adapter.EmptyMesh):
            mesh_adapter.from_unitypy(obj, cli.Tally(), 'Skeleton Prefab Mesh')
        self.assertFalse(issubclass(mesh_adapter.EmptyMesh, cli.UserError))
        # có khai báo đỉnh nhưng giải ra 0 đỉnh: vẫn là lỗi thật
        with self.assertRaises(cli.UserError):
            mesh_adapter.from_handler(fake_mesh(), fake_handler(m_Vertices=None), 'M')

    def test_rigid_skin_and_extra_uv_are_tallied(self):
        tally = cli.Tally()
        rigid = fake_mesh(channels_2018(positions=(0, 0, 3)), m_BindPose=[[1.0] * 16])
        mesh_adapter.from_handler(rigid, fake_handler(m_BoneIndices=[(0,), (0,), (0,)]), 'SCARL', tally)
        self.assertEqual(tally.counts.get('mesh có skin: xuất tĩnh, bỏ bone weight (rig dùng rig-glb)'), 1)
        self.assertTrue(mesh_adapter.has_skin(fake_mesh(), fake_handler(m_BoneIndices=[(2,), (2,), (2,)])))
        self.assertFalse(mesh_adapter.has_skin(fake_mesh(), fake_handler()))
        tally = cli.Tally()
        mesh_adapter.from_handler(fake_mesh(), fake_handler(m_UV2=[(0.0, 0.0)] * 3, m_UV3=[(0.0, 0.0)] * 3),
                                  'Bar_chair', tally)
        self.assertEqual(tally.examples['mesh có UV2..UV7: bỏ (glb chỉ ghi UV0, UV1)'], ['Bar_chair (UV2, UV3)'])


class World:
    """Object UnityPy giả cho Exporter: typetree theo path_id ('_type' = loại, '_script' = tên script)."""

    def __init__(self, trees):
        self.trees = trees
        self.objs = {pid: FakeObj(t['_type'], pid) for pid, t in trees.items()}

    def of_type(self, *names):
        return [o for o in self.objs.values() if o.type.name in names]

    def tree(self, obj, what=None):
        return self.trees.get(obj.path_id)

    def name(self, obj):
        return self.trees[obj.path_id].get('m_Name', '')

    def deref(self, owner, ref, what=None):
        return self.objs.get(objects.ref_ids(ref)[1])

    def components(self, go, g):
        return [self.deref(go, c['component']) for c in (g or {}).get('m_Component') or []]

    def game_object_of(self, tr, t):
        return self.deref(tr, (t or {}).get('m_GameObject'))

    def script_name(self, mb):
        return self.trees[mb.path_id].get('_script', '?')


def ref(pid):
    return {'m_FileID': 0, 'm_PathID': pid}


class TestExporterCollect(unittest.TestCase):
    """APK-M3 (tên slot không cần --tree), M4 (--root thu đồ của renderer không phải Mesh), L14, L18."""

    def world(self):
        return World({
            1: {'_type': 'GameObject', 'm_Name': 'Ant', 'm_Component': [{'component': ref(2)}, {'component': ref(3)},
                                                                          {'component': ref(4)}]},
            2: {'_type': 'Transform', 'm_GameObject': ref(1), 'm_Children': [ref(22)],
                'm_LocalPosition': {}, 'm_LocalRotation': {}, 'm_LocalScale': {}},
            3: {'_type': 'MeshFilter', 'm_GameObject': ref(1), 'm_Mesh': ref(10)},
            4: {'_type': 'MeshRenderer', 'm_GameObject': ref(1), 'm_Materials': [ref(11), ref(12)]},
            10: {'_type': 'Mesh', 'm_Name': 'Ant'},
            11: {'_type': 'Material', 'm_Name': 'Ant'},
            12: {'_type': 'Material', 'm_Name': 'Ant_Eye'},
            13: {'_type': 'Mesh', 'm_Name': 'Body'},
            14: {'_type': 'SkinnedMeshRenderer', 'm_Mesh': ref(13), 'm_Materials': [ref(11)]},
            # cây con: SpriteRenderer, ParticleSystemRenderer, LineRenderer, UI Image, RawImage, Tilemap
            21: {'_type': 'GameObject', 'm_Name': 'Fx', 'm_Component': [{'component': ref(22)}] + [
                {'component': ref(p)} for p in (23, 24, 25, 26, 27, 28)]},
            22: {'_type': 'Transform', 'm_GameObject': ref(21), 'm_Children': [],
                 'm_LocalPosition': {}, 'm_LocalRotation': {}, 'm_LocalScale': {}},
            23: {'_type': 'SpriteRenderer', 'm_Materials': [ref(30)], 'm_Sprite': ref(31)},
            24: {'_type': 'ParticleSystemRenderer', 'm_Materials': [ref(33)], 'm_Mesh': ref(34),
                 'm_Mesh1': ref(0)},
            25: {'_type': 'LineRenderer', 'm_Materials': [ref(35)]},
            26: {'_type': 'MonoBehaviour', '_script': 'UnityEngine.UI.Image', 'm_Sprite': ref(36),
                 'm_Material': ref(0)},
            27: {'_type': 'MonoBehaviour', '_script': 'UnityEngine.UI.RawImage', 'm_Texture': ref(39),
                 'm_Material': ref(35)},
            28: {'_type': 'TilemapRenderer', 'm_Materials': [ref(30)]},
            30: {'_type': 'Material', 'm_Name': 'Sprites-Default'},
            31: {'_type': 'Sprite', 'm_Name': 'Circle', 'm_RD': {'texture': ref(32), 'alphaTexture': ref(0)}},
            32: {'_type': 'Texture2D', 'm_Name': 'Circle'},
            33: {'_type': 'Material', 'm_Name': 'Glow'},
            34: {'_type': 'Mesh', 'm_Name': 'ParticleQuad'},
            35: {'_type': 'Material', 'm_Name': 'Line'},
            # sprite trong SpriteAtlas: m_RD.texture null, texture lấy theo m_RenderDataKey
            36: {'_type': 'Sprite', 'm_Name': 'Icon', 'm_RD': {'texture': ref(0)}, 'm_SpriteAtlas': ref(37),
                 'm_RenderDataKey': ({'data[0]': 7}, 2)},
            37: {'_type': 'SpriteAtlas', 'm_RenderDataMap': [(({'data[0]': 1}, 1), {'texture': ref(40)}),
                                                             (({'data[0]': 7}, 2), {'texture': ref(38)})]},
            38: {'_type': 'Texture2D', 'm_Name': 'AtlasPage1'},
            39: {'_type': 'Texture2D', 'm_Name': 'Raw'},
            40: {'_type': 'Texture2D', 'm_Name': 'AtlasPage0'},
        })

    def test_slot_names_without_tree(self):
        w = self.world()
        ex = export.Exporter(w, cli.Tally())
        ex.collect_renderer_slots()
        self.assertEqual(ex.meshes['sharedassets0.assets:10'][1], ['Ant', 'Ant_Eye'])
        self.assertEqual(ex.meshes['sharedassets0.assets:13'][1], ['Ant'])

    def test_root_collects_non_mesh_renderers(self):
        w = self.world()
        tally = cli.Tally()
        ex = export.Exporter(w, tally)
        n = ex.node(w.objs[2])
        self.assertEqual(n['materials'], [{'name': 'Ant', 'key': 'sharedassets0.assets:11'},
                                          {'name': 'Ant_Eye', 'key': 'sharedassets0.assets:12'}])
        names = lambda d: sorted(w.name(o) for o in d.values())  # noqa: E731
        self.assertEqual(names(ex.materials), ['Ant', 'Ant_Eye', 'Glow', 'Line', 'Sprites-Default'])
        self.assertEqual(names(ex.textures), ['AtlasPage1', 'Circle', 'Raw'])
        self.assertEqual(sorted(w.name(m) for m, _ in ex.meshes.values()), ['Ant', 'ParticleQuad'])
        self.assertIn('renderer loại khác: chỉ thu material (texture/mesh riêng chưa xuất)', tally.counts)
        # không --root: không thu thêm (mọi thứ đã xuất), không đếm thừa
        ex2 = export.Exporter(w, cli.Tally())
        ex2.collect_extras = False
        ex2.node(w.objs[2])
        self.assertEqual(ex2.textures, {})
        self.assertFalse(ex2.tally)

    def test_unreadable_shader_counted_once(self):
        colors = [('_BaseColor', {'r': 0.2, 'g': 0.3, 'b': 0.4, 'a': 1.0})]
        objs = FakeObjs({1: material_tree(colors)}, None)
        tally = cli.Tally()
        export.material_record(objs, objs.by_pid[1], tally, {})        # có cả _BaseColor lẫn _BaseMap đoán được
        self.assertEqual(tally.counts['material không đọc được shader: màu/texture chính là đoán'], 1)

    def test_root_names_starting_with_dash(self):
        parser = argparse.ArgumentParser()
        for o in ('--root', '--tree', '--meshes', '--materials'):
            parser.add_argument(o)
        argv = ['in', 'out', '--root', '----GamePlay----', '--root', 'Hit', '--root', '--tree']
        self.assertEqual(export.join_dash_roots(argv, parser),
                         ['in', 'out', '--root=----GamePlay----', '--root', 'Hit', '--root', '--tree'])
        self.assertEqual(export.join_dash_roots(['--root', '--mat'], parser), ['--root', '--mat'])   # viết tắt option
        tmp = tempfile.mkdtemp(prefix='u2c-test-apk-')
        try:
            code, _, err = run_cli(export.main, [os.path.join(tmp, 'khong_co.apk'), tmp, '--root', '----GamePlay----'])
            self.assertEqual(code, 2)
            self.assertIn('không tìm thấy', err)          # qua được argparse, lỗi là thiếu file
        finally:
            shutil.rmtree(tmp)


class FakeUnityObj(FakeObj):
    """ObjectReader giả cho Objects thật: peek_name / parse_as_dict / read."""

    def __init__(self, typ, pid, tree, read=None):
        super().__init__(typ, pid)
        self._tree = tree
        self._read = read

    def peek_name(self):
        return self._tree.get('m_Name')

    def parse_as_dict(self):
        return self._tree

    def read(self):
        return self._read() if self._read else SimpleNamespace(**self._tree)


class FakeSource:
    def __init__(self, objs, printed=None):
        self.objects = objs
        self._printed = printed

    def describe(self):
        return 'giả'

    def unity_version(self):
        return '2022.3.0f1'

    def versions(self):
        return {'2022.3.0f1': 1}

    def __enter__(self):
        if self._printed:
            print(self._printed)            # như UnityPy print() khi nạp
        return self

    def __exit__(self, *exc):
        return False


class TestExportEmptyMesh(unittest.TestCase):
    """APK-M5: mesh gốc rỗng chỉ đếm "bỏ qua", exit 0 (không phải lỗi)."""

    def test_export_empty_mesh_exit_0(self):
        objs = [FakeUnityObj('Mesh', 1, {'m_Name': 'Skeleton Prefab Mesh'}, read=lambda: fake_mesh(submeshes=0)),
                FakeUnityObj('Material', 2, {'m_Name': 'Cupcake', 'm_Shader': ref(0),
                                             'm_SavedProperties': {'m_Colors': [], 'm_Floats': [], 'm_TexEnvs': []}})]
        tmp = tempfile.mkdtemp(prefix='u2c-test-apk-')
        saved = loader.open_input
        loader.open_input = lambda path, tally=None: FakeSource(objs)
        try:
            dummy = os.path.join(tmp, 'x.apk')
            with open(dummy, 'wb') as fh:
                fh.write(b'PK')
            code, out, err = run_cli(export.main, [dummy, os.path.join(tmp, 'out'), '--meshes', '--materials'])
        finally:
            loader.open_input = saved
            shutil.rmtree(tmp)
        self.assertEqual(code, 0, err)
        self.assertIn('mesh rỗng (bỏ qua): 1', err)
        self.assertNotIn('mesh không xuất được', err)


class TestGlslTiers(unittest.TestCase):
    """APK-H2 (tier phần cứng), M7 (missing chỉ tính keyword có trong pass), M8 (--material sai shader)."""

    def setUp(self):
        self.tree = load_shader_fixture()

    def test_tier_groups_and_choice(self):
        prog = {'m_PlayerSubPrograms': [[{'m_BlobIndex': 0}], [{'m_BlobIndex': 1}], [], []]}
        self.assertEqual([t for t, _ in glsl.tier_groups(prog)], [0, 1, 2, 3])
        old = {'m_SubPrograms': [{'m_ShaderHardwareTier': 1, 'm_BlobIndex': 4}, {'m_ShaderHardwareTier': 0},
                                 {'m_ShaderHardwareTier': 1, 'm_BlobIndex': 5}]}
        self.assertEqual([(t, len(g)) for t, g in glsl.tier_groups(old)], [(0, 1), (1, 2)])
        self.assertEqual(glsl.choose_tier([0, 1, 2]), (2, None))
        self.assertEqual(glsl.choose_tier([0, 1, 2], 0), (0, None))
        self.assertEqual(glsl.choose_tier([0, 1], 2)[0], 1)
        self.assertEqual(glsl.choose_tier([1, 2], 0)[0], 1)
        self.assertEqual(glsl.choose_tier([], None), (None, None))

    def test_split_wanted(self):
        missing, extra, absent = glsl.split_wanted({'A', 'B', 'Z'}, {'A', 'X'}, {'A', 'B', 'X'})
        self.assertEqual((missing, extra, absent), (['B'], ['X'], ['Z']))

    def tiered_tree(self):
        """ForwardLit: tier 0 (máy yếu) mã khác tier 1/2 cho cùng bộ keyword."""
        import lz4.block
        low = {k: v.replace(b'void main', b'mediump void main') for k, v in GLSL.items()}
        seg = blob_segment([blob_entry(['_ALWAYS_ON'], low['base']),
                            blob_entry(['_MAIN_LIGHT_SHADOWS', '_ALWAYS_ON'], low['shadows']),
                            blob_entry(['_MAIN_LIGHT_SHADOWS', '_ADDITIONAL_LIGHTS', '_ALWAYS_ON'],
                                       low['shadows_add']),
                            blob_entry([], GLSL['caster']),
                            blob_entry(['_ALWAYS_ON'], GLSL['base']),
                            blob_entry(['_MAIN_LIGHT_SHADOWS', '_ALWAYS_ON'], GLSL['shadows']),
                            blob_entry(['_MAIN_LIGHT_SHADOWS', '_ADDITIONAL_LIGHTS', '_ALWAYS_ON'],
                                       GLSL['shadows_add'])])
        comp = lz4.block.compress(seg, store_size=False)
        tree = json.loads(json.dumps(self.tree))
        tree.update({'compressedBlob': comp, 'offsets': [[0], [0]], 'compressedLengths': [[len(comp)], [0]],
                     'decompressedLengths': [[len(seg)], [0]]})
        groups = tree['m_ParsedForm']['m_SubShaders'][0]['m_Passes'][0]['progVertex']['m_PlayerSubPrograms']
        high = [dict(sp, m_BlobIndex=sp['m_BlobIndex'] + 4) for sp in groups[1]]
        groups[1] = high
        groups[2] = [dict(sp) for sp in high]
        return tree

    @unittest.skipUnless(has_module('lz4'), 'cần lz4')
    def test_write_variants_picks_tier_and_reports_difference(self):
        sd = glsl.ShaderData(FakeObj('Shader', 7), self.tiered_tree())
        tmp = tempfile.mkdtemp(prefix='u2c-test-apk-')
        try:
            failures, tally = cli.Tally(), cli.Tally()
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                n = glsl.write_variants(sd, {'_MAIN_LIGHT_SHADOWS', '_FORWARD_PLUS'}, tmp, False, failures, tally)
            self.assertEqual(n, 2)
            self.assertFalse(failures)
            with open(os.path.join(tmp, 'sub0_p0_ForwardLit.glsl'), encoding='utf-8') as fh:
                text = fh.read()
            self.assertNotIn('mediump', text)                      # mặc định: tier cao nhất (2), không phải tier 0
            self.assertIn('| tier 2 |', text)
            self.assertIn('tier khác mã: 0', text)
            self.assertIn('không có trong pass: _FORWARD_PLUS', text)
            self.assertIn('missing: - |', text)
            self.assertIn('biến thể có mã khác giữa các tier (đã ghi tier cao nhất; xem --tier)', tally.counts)
            self.assertIn('tier 0 có mã KHÁC', out.getvalue())
            with open(os.path.join(tmp, 'sub0_p1_ShadowCaster.glsl'), encoding='utf-8') as fh:
                head = fh.readline()
            # ShadowCaster không có keyword nào: không bắt sửa danh sách (M7)
            self.assertIn('missing: - |', head)
            self.assertIn('không có trong pass: _FORWARD_PLUS _MAIN_LIGHT_SHADOWS', head)
            low = os.path.join(tmp, 'low')
            with contextlib.redirect_stdout(io.StringIO()):
                glsl.write_variants(sd, {'_MAIN_LIGHT_SHADOWS'}, low, False, failures, cli.Tally(), tier=0)
            with open(os.path.join(low, 'sub0_p0_ForwardLit.glsl'), encoding='utf-8') as fh:
                self.assertIn('mediump void main', fh.read())
            alldir = os.path.join(tmp, 'all')
            tally = cli.Tally()
            with contextlib.redirect_stdout(io.StringIO()):
                n = glsl.write_variants(sd, set(), alldir, True, failures, tally)
            self.assertEqual(n, 3 + 3 + 1)             # tier 2: 3, tier0/ khác mã: 3, ShadowCaster: 1
            with open(os.path.join(alldir, 'sub0_p0_ForwardLit', 'tier0', 'index.txt'), encoding='utf-8') as fh:
                self.assertEqual(len(fh.read().splitlines()), 3)
            self.assertFalse(os.path.exists(os.path.join(alldir, 'sub0_p0_ForwardLit', 'tier1')))   # = tier 2
        finally:
            shutil.rmtree(tmp)

    def test_variants_dedupe_within_tier_only(self):
        sd = glsl.ShaderData(FakeObj('Shader', 7), self.tiered_tree())
        ps = sd.pf['m_SubShaders'][0]['m_Passes'][0]
        tiers, other = sd.pass_tiers(ps)
        self.assertEqual([t for t, _ in tiers], [0, 1, 2])
        self.assertEqual(other, 3)
        self.assertEqual([sp['m_BlobIndex'] for _, sp in sd.variants(ps)[0]], [4, 5, 6])
        self.assertEqual([sp['m_BlobIndex'] for _, sp in sd.variants(ps, 0)[0]], [0, 1, 2])

    def test_material_with_other_shader_is_error(self):
        class Objs:
            def shader(self, s):
                return ('Toon (Outline)' if s.path_id == 9 else 'Toon', None, {})
        cand = glsl.ShaderData(FakeObj('Shader', 8), {'m_ParsedForm': {'m_Name': 'Toon'}})
        mat, tree = FakeObj('Material', 1), {}
        outline = FakeObj('Shader', 9)
        with self.assertRaises(cli.UserError) as cm:
            glsl.pick_material([(mat, tree, outline)], [cand], 'Shooter', 'Toon', Objs(), cli.Tally())
        self.assertIn('Toon (Outline)', str(cm.exception))
        # bản trùng tên: chọn bản dùng đúng shader đang hỏi
        right = (FakeObj('Material', 2), tree, FakeObj('Shader', 8))
        tally = cli.Tally()
        self.assertIs(glsl.pick_material([(mat, tree, outline), right], [cand], 'Shooter', 'Toon', Objs(), tally),
                      right)
        self.assertTrue(tally)

    def test_out_is_file_exit_2_before_loading(self):
        tmp = tempfile.mkdtemp(prefix='u2c-test-apk-')
        try:
            afile = os.path.join(tmp, 'afile.txt')
            with open(afile, 'w') as fh:
                fh.write('x')
            saved = loader.open_input
            loader.open_input = lambda *a, **k: self.fail('không được nạp đầu vào')
            try:
                code, _, err = run_cli(glsl.main, [afile, 'Shader', afile])
            finally:
                loader.open_input = saved
            self.assertEqual(code, 2)
            self.assertIn('là một file', err)
        finally:
            shutil.rmtree(tmp)


class TestLoaderReview(unittest.TestCase):
    """APK-M9 (lý do trong lỗi), M10 (stdout sạch), M11 (resource cùng thư mục), L12, L15, L17."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='u2c-test-apk-')

    def tearDown(self):
        shutil.rmtree(loader.long_path(self.tmp))

    def test_error_names_tally_reason(self):
        apk = os.path.join(self.tmp, 'split_missing.apk')
        level = serialized_file(300)
        with zipfile.ZipFile(apk, 'w') as z:
            z.writestr('assets/bin/Data/level0.split0', level[:100])
            z.writestr('assets/bin/Data/level0.split2', level[200:])
        with self.assertRaises(cli.UserError) as cm:
            loader.open_input(apk)
        self.assertIn('file split thiếu phần', str(cm.exception))
        self.assertIn('[0, 2]', str(cm.exception))
        apk2 = os.path.join(self.tmp, 'bad.apk')
        with zipfile.ZipFile(apk2, 'w') as z:
            z.writestr('assets/bin/Data/data.unity3d', BUNDLE)
        saved = loader.build_env

        def failing(entries, search, tally):
            tally.add(loader.LOAD_FAILED, 'assets/bin/Data/data.unity3d: LookupError: encrypted')
            return SimpleNamespace(objects=[], assets=[], files={})
        loader.build_env = failing
        try:
            code, _, err = run_cli(inventory.main, [apk2])
        finally:
            loader.build_env = saved
        self.assertEqual(code, 2)
        self.assertIn('không nạp được (mã hoá / hỏng?)', err)

    @unittest.skipUnless(has_module('UnityPy'), 'cần UnityPy')
    def test_unitypy_prints_do_not_reach_stdout(self):
        entry = loader.Entry('assets/aa/Android/broken.bundle', '', 'bundle', len(BUNDLE), lambda: BUNDLE)
        tally = cli.Tally()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            loader.build_env([entry], self.tmp, tally)
        self.assertEqual(out.getvalue(), '')
        self.assertTrue(set(tally.counts) & {loader.LOAD_FAILED, 'UnityPy báo khi nạp file'}, tally.counts)

    def test_inventory_json_stdout_is_json(self):
        dummy = os.path.join(self.tmp, 'x.apk')
        with open(dummy, 'wb') as fh:
            fh.write(b'PK')
        tex = FakeUnityObj('Texture2D', 3, {'m_Name': 'T', 'm_Width': 4, 'm_Height': 4, 'm_TextureFormat': 4})
        saved = loader.open_input
        loader.open_input = lambda path, tally=None: FakeSource([tex], printed="Error parsing file 'x' as 1: hỏng")
        try:
            code, out, err = run_cli(inventory.main, [dummy, '--json', '--type', 'texture'])
        finally:
            loader.open_input = saved
        self.assertEqual(code, 0, err)
        doc = json.loads(out)
        self.assertEqual(doc['texture'][0]['name'], 'T')
        self.assertIn('Error parsing file', err)

    def test_inventory_json_bad_target_exit_2(self):
        dummy = os.path.join(self.tmp, 'x.apk')
        with open(dummy, 'wb') as fh:
            fh.write(b'PK')
        for target, text in ((os.path.join(self.tmp, 'khong_co', 'inv.json'), 'chưa có'), (self.tmp, 'thư mục')):
            code, _, err = run_cli(inventory.main, [dummy, '--json', target])
            self.assertEqual(code, 2)
            self.assertIn(text, err)

    def test_single_file_loads_sibling_resources(self):
        data = os.path.join(self.tmp, 'Data')
        os.makedirs(data)
        files = {'data.unity3d': BUNDLE, 'sharedassets0.resource': b'\x05' * 50,
                 'sharedassets1.assets.resS.split0': b'\x01' * 30, 'sharedassets1.assets.resS.split1': b'\x02' * 30,
                 'level9': serialized_file(300), 'readme.txt': b'x'}
        for name, blob in files.items():
            with open(os.path.join(data, name), 'wb') as fh:
                fh.write(blob)
        entries, info = loader.collect(os.path.join(data, 'data.unity3d'))
        got = {e.name: (e.kind, e.parts) for e in entries}
        self.assertEqual(got, {'data.unity3d': ('bundle', 1), 'sharedassets0.resource': ('resource', 1),
                               'sharedassets1.assets.resS': ('resource', 2)})   # không kéo level9 (file khác)

    def test_shader_material_count_by_object(self):
        same = 'Toony Colors Pro 2/Hybrid Shader 2'
        objs = World({
            1: {'_type': 'Shader', 'm_ParsedForm': {'m_Name': same}},
            2: {'_type': 'Shader', 'm_ParsedForm': {'m_Name': same}},
            3: {'_type': 'Material', 'm_Name': 'A', 'm_Shader': ref(1)},
            4: {'_type': 'Material', 'm_Name': 'B', 'm_Shader': ref(1)},
            5: {'_type': 'Material', 'm_Name': 'C', 'm_Shader': ref(2)},
        })
        objs.shader = lambda o: (same, [], {})
        inv = inventory.collect_inventory(objs, ('material', 'shader'))
        self.assertEqual(sorted(r['materials'] for r in inv['shader']), [1, 2])

    @unittest.skipUnless(os.name == 'nt', 'đường dẫn dài chỉ là vấn đề trên Windows')
    def test_directory_deeper_than_max_path(self):
        deep = os.path.join(self.tmp, 'd' * 60, 'e' * 60, 'aa', 'Android')
        os.makedirs(loader.long_path(deep))
        name = 'f' * 32 + '_unitybuiltinshaders_' + '0' * 32 + '.bundle'
        with open(loader.long_path(os.path.join(deep, name)), 'wb') as fh:
            fh.write(BUNDLE)
        self.assertGreater(len(os.path.join(deep, name)), 260)
        entries, _ = loader.collect(self.tmp)
        self.assertEqual([e.name.split('/')[-1] for e in entries], [name])
        self.assertEqual(entries[0].read(), BUNDLE)


# ---- APK thật (tuỳ chọn) ------------------------------------------------------------------------
@unittest.skipUnless(SMOKE_APK and os.path.exists(SMOKE_APK or ''), 'đặt U2C_SMOKE_APK=<apk|xapk|thư mục> để chạy')
@unittest.skipUnless(has_module('UnityPy'), 'cần UnityPy')
class TestSmokeApk(unittest.TestCase):
    def test_inventory(self):
        code, out, err = run_cli(inventory.main, [SMOKE_APK, '--type', 'scene', 'mesh', 'material', '--limit', '3'])
        self.assertEqual(code, 0, err)
        self.assertIn('Unity:', out)

    def test_meshes_materials_glsl(self):
        tally = cli.Tally()
        tmp = tempfile.mkdtemp(prefix='u2c-test-apk-')
        try:
            with loader.open_input(SMOKE_APK, tally) as src:
                objs = objects.Objects(src.objects, tally)
                self.assertGreater(len(objs.all), 0)
                for m in objs.of_type('Mesh')[:3]:
                    md = mesh_adapter.from_unitypy(m, tally)
                    path = os.path.join(tmp, f'{m.path_id}.glb')
                    mesh_adapter.write_glb(md, path)
                    self.assertEqual(gltf.validate_glb(path), [])
                    doc, b = gltf.load_glb(path)
                    for prim in doc['meshes'][0]['primitives']:
                        if 'COLOR_0' in prim['attributes']:         # APK-H1: màu đỉnh 0..1, không phải 0..255
                            col = gltf.read_accessor(doc, b, prim['attributes']['COLOR_0'])
                            self.assertTrue(all(0.0 <= x <= 1.0 for c in col for x in c), m.path_id)
                for m in objs.of_type('Material')[:20]:
                    rec = export.material_record(objs, m, tally, {})
                    self.assertIsNotNone(rec)
            code, out, err = run_cli(glsl.main, [SMOKE_APK, '--list'])
            self.assertEqual(code, 0, err)
        finally:
            shutil.rmtree(tmp)


if __name__ == '__main__':
    unittest.main()
