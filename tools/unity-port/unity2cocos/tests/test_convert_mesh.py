"""Test mesh-glb, rig-glb, sprites (convert/mesh_decode, mesh_glb, rig, sprites).

Dữ liệu tổng hợp: Mesh YAML sinh trong code (không nén 2 submesh + chỉ số 32 bit, nén, quads/strip/lines,
layout 4.x), prefab rig viết tay trong tests/fixtures/convert_mesh, PNG sinh bằng Pillow (không có thì skip).
Smoke trên dữ liệu thật chỉ chạy khi có biến môi trường:
- U2C_SMOKE_MESH_DIR: thư mục Mesh .asset (vd export AssetRipper) -> giải mã hết, kiểm winding;
- U2C_SMOKE_MESH_GLB: cặp "<mesh.asset>[;<mesh.asset>...]=<glb cũ>" -> so từng byte.
Mọi file ghi ra nằm trong thư mục tạm.
"""
import contextlib
import io
import json
import math
import os
import re
import shutil
import struct
import tempfile
import unittest

from unity2cocos.cocos import gltf
from unity2cocos.convert import mesh_decode, mesh_glb, rig, sprites
from unity2cocos.core import cli, guid_index, unity_tree
from unity2cocos.core.cli import UserError

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, 'fixtures', 'convert_mesh')
try:
    import PIL  # noqa: F401
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

# VertexFormat 2019+: mã -> (struct, byte, hệ số normalized)
FMT = {0: ('f', 4, None), 1: ('e', 2, None), 2: ('B', 1, 255), 3: ('b', 1, 127), 5: ('h', 2, 32767),
       6: ('B', 1, None), 10: ('I', 4, None)}
MESH_GUID = 'd0000000000000000000000000000001'
RIG_GUID = 'e0000000000000000000000000000001'


# ---------------------------------------------------------------- dựng YAML Mesh

def pack_vertices(vcount, attrs, nchannels=14):
    """attrs: {kênh: (stream, format, values)} -> (list kênh (stream, offset, format, dim), bytes)."""
    offsets, channels = {}, [(0, 0, 0, 0)] * nchannels
    for ch in sorted(attrs):
        stream, fmt, values = attrs[ch]
        dim = len(values[0])
        off = offsets.get(stream, 0)
        channels[ch] = (stream, off, fmt, dim)
        offsets[stream] = off + FMT[fmt][1] * dim
    data = bytearray()
    for s in sorted(offsets):
        while len(data) % 16:
            data.append(0)
        for v in range(vcount):
            for ch in sorted(attrs):
                stream, fmt, values = attrs[ch]
                if stream != s:
                    continue
                char, _, norm = FMT[fmt]
                vals = [int(round(x * norm)) for x in values[v]] if norm else list(values[v])
                data += struct.pack('<' + char * len(vals), *vals)
    return channels, bytes(data)


def pbv(name, num=0, data=b'', bits=0, rng=None, start=None):
    lines = [f'    {name}:', f'      m_NumItems: {num}']
    if rng is not None:
        lines += [f'      m_Range: {rng!r}', f'      m_Start: {start!r}']
    lines += [f'      m_Data: {data.hex()}', f'      m_BitSize: {bits}']
    return '\n'.join(lines)


def pack_bits(values, bits):
    acc = 0
    for i, v in enumerate(values):
        acc |= v << (i * bits)
    n = (len(values) * bits + 7) // 8
    return acc.to_bytes(n, 'little') if n else b''


def quantize(values, bits, start, rng):
    top = (1 << bits) - 1
    return [int(round((v - start) / rng * top)) for v in values]


def matrix_yaml(m):
    out = []
    for r in range(4):
        for c in range(4):
            key = f'e{r}{c}'
            out.append(f'  - {key}: {m[r][c]!r}' if (r, c) == (0, 0) else f'    {key}: {m[r][c]!r}')
    return '\n'.join(out)


def mesh_yaml(name, vcount=0, channels=(), data=b'', indices=(), index_format=0, submeshes=(), bind_poses=(),
              compressed=None, vd_version=3, streams=None, compression=0):
    """Văn bản .asset của một Mesh. submeshes: (firstByte, indexCount, topology, baseVertex)."""
    ib = struct.pack('<%d%s' % (len(indices), 'I' if index_format else 'H'), *indices) if indices else b''
    subs = '\n'.join(f'  - serializedVersion: 2\n    firstByte: {a}\n    indexCount: {b}\n    topology: {t}\n'
                     f'    baseVertex: {bv}\n    firstVertex: 0\n    vertexCount: 0' for a, b, t, bv in submeshes)
    chans = ('\n' + '\n'.join(f'    - stream: {s}\n      offset: {o}\n      format: {f}\n      dimension: {d}'
                              for s, o, f, d in channels)) if channels else ' []'
    binds = ('\n' + '\n'.join(matrix_yaml(m) for m in bind_poses)) if bind_poses else ' []'
    vd_sv = f'    serializedVersion: {vd_version}\n' if vd_version else ''
    stream_block = ''
    if streams is not None:
        stream_block = '    m_Streams:\n' + '\n'.join(
            f'    - channelMask: 0\n      offset: {o}\n      stride: {st}\n      dividerOp: 0\n      frequency: 0'
            for o, st in streams) + '\n'
    if compressed is None:
        compressed = '\n'.join(pbv(n) for n in ('m_Vertices', 'm_UV', 'm_Normals', 'm_Triangles')) + '\n    m_UVInfo: 0'
    return f"""%YAML 1.1
%TAG !u! tag:unity3d.com,2011:
--- !u!43 &4300000
Mesh:
  m_ObjectHideFlags: 0
  m_Name: {name}
  serializedVersion: 11
  m_SubMeshes:
{subs}
  m_Shapes:
    vertices: []
    shapes: []
    channels: []
    fullWeights: []
  m_BindPose:{binds}
  m_MeshCompression: {compression}
  m_IndexFormat: {index_format}
  m_IndexBuffer: {ib.hex()}
  m_VertexData:
{vd_sv}    m_VertexCount: {vcount}
    m_Channels:{chans}
{stream_block}    m_DataSize: {len(data)}
    _typelessdata: {data.hex()}
  m_CompressedMesh:
{compressed}
"""


def cube_unity():
    """Cube Unity 25 đỉnh (đỉnh cuối thừa để stream 1 phải căn 16 byte), mặt trước theo winding Unity."""
    pos, nrm, tan, uv, col, tris = [], [], [], [], [], []
    faces = [((1, 0, 0), (0, 1, 0), (0, 0, 1)), ((-1, 0, 0), (0, 0, 1), (0, 1, 0)),
             ((0, 1, 0), (0, 0, 1), (1, 0, 0)), ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
             ((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (0, 1, 0), (1, 0, 0))]
    for k, (n, u, v) in enumerate(faces):
        # n = u x v (công thức tích có hướng chuẩn) -> (p0, p1, p2) có cross(p1-p0, p2-p0) cùng chiều n
        assert cross(u, v) == list(n)
        base = len(pos)
        for su, sv, t in ((-1, -1, (0, 0)), (1, -1, (1, 0)), (1, 1, (1, 1)), (-1, 1, (0, 1))):
            pos.append(tuple(0.5 * n[i] + 0.5 * su * u[i] + 0.5 * sv * v[i] for i in range(3)))
            nrm.append(tuple(float(x) for x in n))
            tan.append(tuple(float(x) for x in u) + (1.0,))
            uv.append(t)
            col.append((k / 5.0, 1.0, 0.0, 1.0))
        tris.append([base, base + 1, base + 2, base, base + 2, base + 3])
    pos.append((0.0, 0.0, 0.0))
    nrm.append((0.0, 1.0, 0.0))
    tan.append((1.0, 0.0, 0.0, 1.0))
    uv.append((0.0, 0.0))
    col.append((0.0, 0.0, 0.0, 1.0))
    return pos, nrm, tan, uv, col, tris


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def winding_ok(doc, binary, mesh_index=0):
    """Số tam giác có pháp tuyến mặt (CCW glTF) cùng/ngược chiều normal đỉnh."""
    m = doc['meshes'][mesh_index]
    good = bad = 0
    for p in m['primitives']:
        P = gltf.read_accessor(doc, binary, p['attributes']['POSITION'])
        N = gltf.read_accessor(doc, binary, p['attributes']['NORMAL'])
        idx = gltf.read_accessor(doc, binary, p['indices'])
        for t in range(0, len(idx), 3):
            a, b, c = P[idx[t]], P[idx[t + 1]], P[idx[t + 2]]
            fn = cross([b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)])
            d = sum(fn[k] * (N[idx[t]][k] + N[idx[t + 1]][k] + N[idx[t + 2]][k]) for k in range(3))
            if d > 1e-9:
                good += 1
            elif d < -1e-9:
                bad += 1
    return good, bad


def run_cmd(main, argv):
    """(exit code, stdout, stderr) của một lệnh qua cli.run."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.run(main, argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class TempCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='u2c-mesh-')
        guid_index.clear_cache()

    def tearDown(self):
        guid_index.clear_cache()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, rel, text, guid=None, binary=False):
        path = os.path.join(self.tmp, *rel.split('/'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb' if binary else 'w', **({} if binary else {'encoding': 'utf-8', 'newline': '\n'})) as f:
            f.write(text)
        if guid:
            with open(path + '.meta', 'w', encoding='utf-8', newline='\n') as f:
                f.write(f'fileFormatVersion: 2\nguid: {guid}\n')
        return path

    def unity_project(self, version='2022.3.62f3'):
        self.write('ProjectSettings/ProjectVersion.txt', f'm_EditorVersion: {version}\n')

    def cocos_project(self, name='cproj'):
        root = os.path.join(self.tmp, name)
        os.makedirs(os.path.join(root, 'assets'), exist_ok=True)
        with open(os.path.join(root, 'package.json'), 'w', encoding='utf-8') as f:
            json.dump({'name': 'demo', 'uuid': '11111111-2222-4333-8444-555555555555',
                       'creator': {'version': '3.8.8'}}, f)
        return root


# ---------------------------------------------------------------- mesh_decode

def cube_yaml(name='Cube'):
    pos, nrm, tan, uv, col, tris = cube_unity()
    channels, data = pack_vertices(len(pos), {0: (0, 0, pos), 1: (0, 0, nrm), 2: (0, 0, tan), 3: (0, 2, col),
                                              4: (1, 1, uv)})
    sub0 = [i for f in tris[:4] for i in f]
    sub1 = [i - 16 for f in tris[4:] for i in f]          # submesh 2 dùng baseVertex 16
    yaml = mesh_yaml(name, len(pos), channels, data, sub0 + sub1, index_format=1,
                     submeshes=[(0, len(sub0), 0, 0), (len(sub0) * 4, len(sub1), 0, 16)])
    return yaml, pos, nrm, tan, uv, col, tris


class TestMeshDecode(TempCase):
    def test_uncompressed_two_submeshes_32bit(self):
        yaml, pos, nrm, tan, uv, col, tris = cube_yaml()
        path = self.write('Mesh/Cube.asset', yaml)
        tally = cli.Tally()
        m = mesh_decode.load_meshes(path, tally=tally)[0]
        self.assertEqual((m.name, m.vertex_count, m.compressed), ('Cube', 25, False))
        self.assertEqual(m.positions, [tuple(p) for p in pos])
        self.assertEqual(m.normals, nrm)
        self.assertEqual(m.tangents, tan)
        for a, b in zip(m.uvs[0], uv):
            self.assertAlmostEqual(a[0], b[0], places=3)
            self.assertAlmostEqual(a[1], b[1], places=3)
        self.assertAlmostEqual(m.colors[5][0], round(0.2 * 255) / 255)
        self.assertEqual([s.indices for s in m.submeshes],
                         [[i for f in tris[:4] for i in f], [i for f in tris[4:] for i in f]])
        data, notes = m.to_mesh_data(tally=tally)
        self.assertEqual(notes, ['tangent'])
        self.assertIsNone(data.tangents)
        data, notes = m.to_mesh_data(tangents=True, tally=tally)
        self.assertEqual(notes, [])
        self.assertEqual(data.tangents[0], tan[0])
        self.assertFalse(tally)

    def test_compressed_skin_and_uv_fallback(self):
        positions = [(0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.25)]
        flat = [x for p in positions for x in p]
        pv = quantize(flat, 16, -1.0, 2.0)
        uvs = [0.0, 0.0, 0.0, 1.0, 1.0, 0.0, 1.0, 1.0]
        uq = quantize(uvs, 10, 0.0, 1.0)
        # normal (x, y) nén + dấu z; (0.8, 0.62) có x²+y² > 1 -> phải chuẩn hoá lại thành (x, y, 0)/|.|
        nxy = [0.0, 0.0, 0.6, 0.0, 0.8, 0.62, 0.0, 0.6]
        nq = quantize(nxy, 8, -1.0, 2.0)
        signs = [0, 1, 1, 0]
        weights = [31, 15, 16, 10, 10, 10, 31]
        bones = [0, 0, 1, 0, 1, 0, 1, 1]
        tris = [0, 1, 2, 2, 1, 3]
        comp = '\n'.join([
            pbv('m_Vertices', len(flat), pack_bits(pv, 16), 16, 2.0, -1.0),
            pbv('m_UV', len(uvs), pack_bits(uq, 10), 10, 1.0, 0.0),
            pbv('m_Normals', len(nxy), pack_bits(nq, 8), 8, 2.0, -1.0),
            pbv('m_Tangents', rng=0.0, start=0.0),
            pbv('m_Weights', len(weights), pack_bits(weights, 5), 5),
            pbv('m_NormalSigns', len(signs), pack_bits(signs, 1), 1),
            pbv('m_TangentSigns'),
            pbv('m_FloatColors', rng=0.0, start=0.0),
            pbv('m_BoneIndices', len(bones), pack_bits(bones, 1), 1),
            pbv('m_Triangles', len(tris), pack_bits(tris, 2), 2),
        ])   # không có m_UVInfo (bản cũ): tool cũ crash, nay dùng UV0 mặc định
        path = self.write('Mesh/Packed.asset', mesh_yaml('Packed', submeshes=[(0, 6, 0, 0)], compressed=comp,
                                                           compression=1))
        m = mesh_decode.load_meshes(path)[0]
        self.assertTrue(m.compressed)
        self.assertEqual(m.vertex_count, 4)
        for a, b in zip(m.positions, positions):
            for k in range(3):
                self.assertAlmostEqual(a[k], b[k], places=4)
        self.assertEqual(len(m.uvs[0]), 4)
        self.assertAlmostEqual(m.uvs[0][3][1], 1.0, places=3)
        for n in m.normals:
            self.assertAlmostEqual(math.sqrt(sum(x * x for x in n)), 1.0, places=6)
        self.assertLess(m.normals[0][2], 0)             # dấu 0 -> z âm
        self.assertGreater(m.normals[1][2], 0)
        self.assertEqual(m.normals[2][2], 0.0)          # x²+y² > 1: chuẩn hoá (x, y, 0)
        self.assertEqual(m.submeshes[0].indices, tris)
        self.assertEqual(m.bone_indices, [(0, 0, 0, 0), (0, 1, 0, 0), (0, 1, 0, 1), (1, 0, 0, 0)])
        self.assertEqual(m.weights[0], (1.0, 0.0, 0.0, 0.0))
        self.assertEqual(m.weights[2], (10 / 31, 10 / 31, 10 / 31, 1 / 31))
        # m_UVInfo = 5 (UV0 tồn tại, 2 thành phần) cho cùng kết quả
        path2 = self.write('Mesh/Packed2.asset', mesh_yaml('Packed2', submeshes=[(0, 6, 0, 0)], compression=1,
                                                             compressed=comp + '\n    m_UVInfo: 5'))
        self.assertEqual(mesh_decode.load_meshes(path2)[0].uvs[0], m.uvs[0])

    def test_packed_bits(self):
        values = [(i * 37) % 1000 for i in range(50)]
        pb = mesh_decode.PackedBits({'m_NumItems': len(values), 'm_Data': pack_bits(values, 10).hex(),
                                     'm_BitSize': 10}, 'x')
        self.assertEqual(pb.ints(), values)
        self.assertEqual(pb.ints(5, 7), values[7:12])
        with self.assertRaisesRegex(UserError, 'ngắn'):
            pb.ints(60)
        zero = mesh_decode.PackedBits({'m_NumItems': 3, 'm_Start': '0.5'}, 'z')
        self.assertEqual(zero.floats(1, 3), [(0.5,), (0.5,), (0.5,)])

    def test_topology_quads_strip_lines(self):
        pos = [(0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (1.0, 1.0, 0.0), (1.0, 0.0, 0.0)]
        nrm = [(0.0, 0.0, -1.0)] * 4
        channels, data = pack_vertices(4, {0: (0, 0, pos), 1: (0, 0, nrm)})
        quads, strip, lines = [0, 1, 2, 3], [0, 1, 3, 2], [0, 1, 1, 2]
        idx = quads + strip + lines
        yaml = mesh_yaml('Topo', 4, channels, data, idx,
                         submeshes=[(0, 4, 2, 0), (8, 4, 1, 0), (16, 4, 3, 0), (24, 0, 0, 0)])
        path = self.write('Mesh/Topo.asset', yaml)
        tally = cli.Tally()
        m = mesh_decode.load_meshes(path, tally=tally)[0]
        data, _ = m.to_mesh_data(tally=tally)
        subs = data.subs()
        self.assertEqual(subs[0].indices, [0, 1, 2, 0, 2, 3])
        self.assertEqual(subs[1].indices, [0, 1, 3, 3, 1, 2])   # tam giác lẻ của strip đổi chiều
        self.assertEqual((subs[2].indices, subs[3].indices), ([], []))
        keys = ' | '.join(tally.counts)
        self.assertIn('lines/points', keys)
        self.assertIn('submesh rỗng', keys)
        out = os.path.join(self.tmp, 'out', 'Topo.glb')
        code, _, err = run_cmd(mesh_glb.main, [path, '--out', out])
        self.assertEqual(code, 0, err)
        doc, binary = gltf.load_glb(out)
        self.assertEqual(gltf.validate_glb(out), [])
        self.assertEqual(len(doc['meshes'][0]['primitives']), 4)   # thứ tự slot material giữ nguyên
        good, bad = winding_ok(doc, binary)
        self.assertEqual(bad, 0)
        self.assertEqual(good, 4)                                 # tam giác suy biến giữ chỗ không tính
        self.assertIn('lines/points', err)

    def test_layout_detection_and_unity4(self):
        L = mesh_decode.mesh_layout
        self.assertEqual(L({'serializedVersion': '3', 'm_Channels': [{}] * 14})[1:], (None, False))
        self.assertEqual(L({'serializedVersion': '2', 'm_Channels': [{}] * 14})[1:], (mesh_decode.FORMAT_2017, False))
        self.assertIs(L({'m_Channels': [{}] * 8})[0], mesh_decode.CHANNELS_5X)
        self.assertEqual(L({'m_Channels': [{}] * 8})[1:], (mesh_decode.FORMAT_LEGACY, True))
        self.assertEqual(L({'m_Channels': [{}] * 8}, (2017, 4))[1:], (mesh_decode.FORMAT_2017, False))
        # Unity 4: 6 kênh, kênh 5 là tangent, m_Streams ghi rõ, Color (mã 2) chia 255
        pos = [(0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0)]
        attrs = {0: (0, 0, pos), 1: (0, 0, [(0.0, 0.0, -1.0)] * 3), 2: (0, 2, [(1.0, 0.0, 0.0, 1.0)] * 3),
                 3: (0, 0, [(0.0, 0.0), (0.0, 1.0), (1.0, 0.0)]), 5: (0, 0, [(1.0, 0.0, 0.0, -1.0)] * 3)}
        channels, data = pack_vertices(3, attrs, nchannels=6)
        stride = len(data) // 3
        yaml = mesh_yaml('Old', 3, channels, data, [0, 1, 2], submeshes=[(0, 3, 0, 0)], vd_version=None,
                         streams=[(0, stride), (0, 0), (0, 0), (0, 0)])
        m = mesh_decode.load_meshes(self.write('Mesh/Old.asset', yaml))[0]
        self.assertEqual(m.tangents[0], (1.0, 0.0, 0.0, -1.0))
        self.assertEqual(m.colors[0], (1.0, 0.0, 0.0, 1.0))
        self.assertEqual(m.uvs[0][1], (0.0, 1.0))
        self.assertFalse(m.format_guessed)

    def test_errors(self):
        yaml, *_ = cube_yaml()
        ext = re.sub(r'_typelessdata: [0-9a-f]+', '_typelessdata: ', yaml).replace(
            '  m_CompressedMesh:', '  m_StreamData:\n    offset: 0\n    size: 10\n    path: archive:/CAB-x.resS\n'
                                   '  m_CompressedMesh:')
        with self.assertRaisesRegex(UserError, 'stream ngoài'):
            mesh_decode.load_meshes(self.write('Mesh/Ext.asset', ext))
        with self.assertRaisesRegex(UserError, 'không có document Mesh'):
            mesh_decode.load_meshes(self.write('Mesh/NotMesh.asset',
                                               '%YAML 1.1\n--- !u!21 &2100000\nMaterial:\n  m_Name: x\n'))
        bad = yaml.replace('indexCount: 24', 'indexCount: 240', 1)
        with self.assertRaisesRegex(UserError, 'index buffer'):
            mesh_decode.load_meshes(self.write('Mesh/Bad.asset', bad))
        with self.assertRaises(UserError):
            mesh_decode.parse_version('abc')
        self.assertEqual(mesh_decode.parse_version('6000.0.73f1'), (6000, 0))


# ---------------------------------------------------------------- mesh-glb

class TestMeshGlb(TempCase):
    def test_cube_glb_winding_and_meta(self):
        yaml, pos, nrm, tan, uv, col, tris = cube_yaml()
        src = self.write('Mesh/Cube.asset', yaml)
        root = self.cocos_project()
        out = os.path.join(root, 'assets', 'models', 'Cube.glb')
        code, stdout, err = run_cmd(mesh_glb.main, [src, '--out', out])
        self.assertEqual(code, 0, err)
        self.assertIn('meta mới', stdout)              # nhãn tiếng Việt
        self.assertIn('tangent không xuất', err)
        self.assertEqual(gltf.validate_glb(out), [])
        doc, binary = gltf.load_glb(out)
        self.assertEqual(doc['asset']['generator'], mesh_glb.GENERATOR)
        prims = doc['meshes'][0]['primitives']
        self.assertEqual(len(prims), 2)
        self.assertEqual([doc['materials'][p['material']]['name'] for p in prims], ['Cube_0', 'Cube_1'])
        self.assertEqual(list(prims[0]['attributes']), ['POSITION', 'NORMAL', 'TEXCOORD_0', 'COLOR_0'])
        P = gltf.read_accessor(doc, binary, prims[0]['attributes']['POSITION'])
        UV = gltf.read_accessor(doc, binary, prims[0]['attributes']['TEXCOORD_0'])
        self.assertEqual(P[0], (-pos[0][0], pos[0][1], pos[0][2]))
        self.assertAlmostEqual(UV[2][1], 1.0 - uv[2][1], places=3)
        self.assertEqual(winding_ok(doc, binary), (12, 0))
        idx1 = gltf.read_accessor(doc, binary, prims[1]['indices'])
        self.assertEqual(sorted(set(idx1)), list(range(16, 24)))     # baseVertex đã cộng
        with open(out + '.meta', encoding='utf-8') as f:
            meta = json.load(f)
        self.assertEqual(meta['importer'], 'gltf')
        # chạy lại: cùng từng byte, meta không đổi; --tangents thêm TANGENT (w lật dấu)
        first = open(out, 'rb').read()
        code, stdout, _ = run_cmd(mesh_glb.main, [src, '--out', out])
        self.assertEqual((code, open(out, 'rb').read()), (0, first))
        self.assertIn('meta không đổi', stdout)
        out2 = os.path.join(self.tmp, 'plain', 'CubeT.glb')
        code, stdout, _ = run_cmd(mesh_glb.main, [src, '--out', out2, '--tangents'])
        self.assertEqual(code, 0)
        self.assertNotIn('meta', stdout)
        doc2, bin2 = gltf.load_glb(out2)
        T = gltf.read_accessor(doc2, bin2, doc2['meshes'][0]['primitives'][0]['attributes']['TANGENT'])
        self.assertEqual(T[0], (-tan[0][0], tan[0][1], tan[0][2], -tan[0][3]))

    def test_dir_output_and_cli_errors(self):
        yaml, *_ = cube_yaml()
        self.write('Mesh/A.asset', yaml)
        self.write('Mesh/sub/a.asset', yaml)                 # trùng tên file (khác hoa thường) -> a_2.glb
        self.write('Mesh/readme.asset', '%YAML 1.1\n--- !u!114 &1\nMonoBehaviour:\n  m_Name: x\n')
        out = os.path.join(self.tmp, 'outdir')
        code, stdout, err = run_cmd(mesh_glb.main, [os.path.join(self.tmp, 'Mesh'), '--out', out])
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(os.listdir(out)), ['A.glb', 'a_2.glb'])
        self.assertIn('trùng tên file', err)
        code, _, err = run_cmd(mesh_glb.main, [os.path.join(self.tmp, 'nope.asset'), '--out', out])
        self.assertEqual(code, 2)
        self.assertIn('Lỗi:', err)
        code, _, err = run_cmd(mesh_glb.main, [os.path.join(self.tmp, 'Mesh', 'A.asset'), '--out', out,
                                               '--mirror', 'z'])
        self.assertEqual(code, 2)
        self.assertIn('lật trục Z chưa hỗ trợ', err)
        code, _, err = run_cmd(mesh_glb.main, [os.path.join(self.tmp, 'Mesh', 'readme.asset'), '--out', out])
        self.assertEqual(code, 2)
        self.assertIn('không có document Mesh', err)
        code, stdout, _ = run_cmd(mesh_glb.main, ['--help'])
        self.assertEqual(code, 0)
        self.assertIn('lật X', stdout)
        root = self.cocos_project()
        code, _, err = run_cmd(mesh_glb.main, [os.path.join(self.tmp, 'Mesh', 'A.asset'), '--out', out + '/x.glb',
                                               '--project', root])
        self.assertEqual(code, 2)
        self.assertIn('không nằm trong', err)

    def test_inside_helper(self):
        self.assertTrue(mesh_glb.mesh_inside(os.path.join(self.tmp, 'a', 'b'), self.tmp))
        self.assertFalse(mesh_glb.mesh_inside(self.tmp, os.path.join(self.tmp, 'a')))
        self.assertEqual(mesh_glb.mesh_safe_name('a:b/c?'), 'a_b_c_')
        self.assertEqual([mesh_glb.meta_action(a) for a in ('created', 'updated', 'unchanged', 'overwritten')],
                         ['mới', 'cập nhật', 'không đổi', 'ghi đè'])

    def test_nothing_exported_leaves_no_dir(self):
        # thư mục không có Mesh: exit 1 và không để lại thư mục --out rỗng
        self.write('Anim/readme.asset', '%YAML 1.1\n--- !u!114 &1\nMonoBehaviour:\n  m_Name: x\n')
        out = os.path.join(self.tmp, 'empty_out')
        code, _, err = run_cmd(mesh_glb.main, [os.path.join(self.tmp, 'Anim'), '--out', out])
        self.assertEqual(code, 1, err)
        self.assertIn('không xuất được mesh nào', err)
        self.assertFalse(os.path.exists(out))


# ---------------------------------------------------------------- rig-glb

def bind_matrices():
    """Bind pose (Unity, hàng) của Hip và Spine trong Rig.prefab: renderer Body ở gốc của Rig."""
    hip = [[1, 0, 0, -1], [0, 1, 0, -1], [0, 0, 1, 0], [0, 0, 0, 1]]
    spine = [[0, 0, -1, 0], [0, 1, 0, -2], [1, 0, 0, -1], [0, 0, 0, 1]]   # Ry(90)^-1 · T(-1, -2, 0)
    return [[[float(x) for x in r] for r in m] for m in (hip, spine)]


def trs_matrix(t, q, s):
    x, y, z, w = q
    r = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    return [[r[i][0] * s[0], r[i][1] * s[1], r[i][2] * s[2], t[i]] for i in range(3)] + [[0, 0, 0, 1]]


def mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


class TestRig(TempCase):
    def make_rig(self):
        self.unity_project()
        pos = [(0.5, 1.0, 0.0), (1.5, 1.0, 0.0), (0.5, 3.0, 0.0), (1.5, 3.0, 0.0)]
        nrm = [(0.0, 0.0, -1.0)] * 4
        uv = [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (1.0, 1.0)]
        weights = [(1.0, 0.0), (1.0, 0.0), (0.6, 0.6), (0.0, 0.0)]
        bones = [(0, 0), (0, 0), (0, 1), (0, 0)]
        channels, data = pack_vertices(4, {0: (0, 0, pos), 1: (0, 0, nrm), 4: (1, 0, uv), 12: (2, 0, weights),
                                           13: (2, 10, bones)})
        yaml = mesh_yaml('BodyMesh', 4, channels, data, [0, 2, 1, 1, 2, 3], submeshes=[(0, 6, 0, 0)],
                         bind_poses=bind_matrices())
        self.write('Assets/Mesh/Body.asset', yaml, guid=MESH_GUID)
        with open(os.path.join(FIX, 'Rig.prefab'), encoding='utf-8') as f:
            self.write('Assets/Rig.prefab', f.read(), guid=RIG_GUID)
        with open(os.path.join(FIX, 'Outer.prefab'), encoding='utf-8') as f:
            self.write('Assets/Outer.prefab', f.read(), guid='e0000000000000000000000000000002')
        return os.path.join(self.tmp, 'Assets')

    def check_bind(self, doc, binary):
        """world(joint) · IBM = đơn vị cho mọi joint (prefab đang ở đúng tư thế bind, renderer ở gốc)."""
        nodes = doc['nodes']
        parent = {c: i for i, n in enumerate(nodes) for c in n.get('children', [])}

        def world(i):
            n = nodes[i]
            m = trs_matrix(n.get('translation', [0, 0, 0]), n.get('rotation', [0, 0, 0, 1]), n.get('scale', [1, 1, 1]))
            return mat_mul(world(parent[i]), m) if i in parent else m
        skin = doc['skins'][0]
        ibm = gltf.read_accessor(doc, binary, skin['inverseBindMatrices'])
        worst = 0.0
        for k, j in enumerate(skin['joints']):
            m = [[ibm[k][c * 4 + r] for c in range(4)] for r in range(4)]
            p = mat_mul(world(j), m)
            worst = max(worst, max(abs(p[r][c] - (1.0 if r == c else 0.0)) for r in range(4) for c in range(4)))
        return worst

    def test_rig_prefab(self):
        assets = self.make_rig()
        out = os.path.join(self.tmp, 'out', 'Rig.glb')
        code, stdout, err = run_cmd(rig.main, [os.path.join(assets, 'Rig.prefab'), 'Rig', '--out', out])
        self.assertEqual(code, 0, err)
        self.assertEqual(gltf.validate_glb(out), [])
        doc, binary = gltf.load_glb(out)
        names = [n['name'] for n in doc['nodes']]
        self.assertEqual(names, ['Armature', 'Hip', 'Spine', 'Body'])
        self.assertEqual(doc['scenes'][0]['nodes'], [0, 3])
        skin = doc['skins'][0]
        self.assertEqual((skin['name'], skin['joints'], skin['skeleton']), ('Skin-0', [1, 2], 0))
        self.assertEqual(doc['nodes'][3], {'name': 'Body', 'mesh': 0, 'skin': 0})
        self.assertEqual(doc['nodes'][1]['translation'], [-1.0, 1.0, 0.0])
        rot = doc['nodes'][2]['rotation']
        self.assertAlmostEqual(rot[1], -0.70710677)
        self.assertAlmostEqual(rot[3], 0.70710677)
        self.assertLess(self.check_bind(doc, binary), 1e-6)
        attrs = doc['meshes'][0]['primitives'][0]['attributes']
        J = gltf.read_accessor(doc, binary, attrs['JOINTS_0'])
        W = gltf.read_accessor(doc, binary, attrs['WEIGHTS_0'])
        self.assertEqual(J, [(0, 0, 0, 0), (0, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 0)])
        self.assertEqual(W[2], (0.5, 0.5, 0.0, 0.0))
        self.assertEqual(W[3], (1.0, 0.0, 0.0, 0.0))                 # không trọng số -> xương gốc (Hip)
        self.assertEqual(winding_ok(doc, binary), (2, 0))
        self.assertIn('MeshFilter tĩnh', err)
        self.assertIn('đỉnh không còn trọng số', err)
        self.assertIn('Armature/Hip/Spine', stdout)

    def test_nested_instance(self):
        assets = self.make_rig()
        tally = cli.Tally()
        path = os.path.join(assets, 'Outer.prefab')
        index = guid_index.load(path)
        tree = unity_tree.load_tree(path, index)
        root = rig.find_root(tree, 'Hero')
        self.assertEqual(root.kind, unity_tree.KIND_INSTANCE)
        g, info = rig.build(tree, root, index, tally=tally)
        self.assertEqual(info['joints'], ['Armature', 'Armature/Hip', 'Armature/Hip/Spine'])
        doc, binary = gltf.load_glb(g.to_bytes())
        self.assertEqual(doc['nodes'][2]['translation'][1], 2.0)   # override của instance đã áp
        self.assertEqual(doc['skins'][0]['joints'], [1, 2])

    def test_root_with_same_name_child(self):
        # prefab từ FBX hay có con trùng tên gốc ('Coin' và 'Coin/Coin'): tên = đường dẫn đầy đủ của gốc thì chọn gốc
        self.make_rig()
        with open(os.path.join(FIX, 'Rig.prefab'), encoding='utf-8') as f:
            text = f.read()
        self.assertEqual(text.count('m_Name: Armature'), 1)
        same = self.write('Assets/Same.prefab', text.replace('m_Name: Armature', 'm_Name: Rig'),
                          guid='e0000000000000000000000000000003')
        tree = unity_tree.load_tree(same, guid_index.load(same))
        root = rig.find_root(tree, 'Rig')
        self.assertIsNone(root.parent)
        self.assertIs(rig.find_root(tree, '/Rig'), root)
        self.assertEqual(rig.find_root(tree, 'Rig/Rig').path(), 'Rig/Rig')
        self.assertEqual(rig.find_root(tree, 'Hip').path(), 'Rig/Rig/Hip')            # tên duy nhất vẫn nhận
        self.assertEqual(rig.find_root(tree, 'Rig/Hip').path(), 'Rig/Rig/Hip')        # đuôi đường dẫn vẫn nhận
        with self.assertRaises(UserError):
            rig.find_root(tree, '/Hip')                                                 # '/' đầu: chỉ đường dẫn đủ
        out = os.path.join(self.tmp, 'out', 'Same.glb')
        code, stdout, err = run_cmd(rig.main, [same, 'Rig', '--out', out])
        self.assertEqual(code, 0, err)
        doc, _ = gltf.load_glb(out)
        self.assertEqual([n['name'] for n in doc['nodes']], ['Rig', 'Hip', 'Spine', 'Body'])

    def test_errors(self):
        assets = self.make_rig()
        prefab = os.path.join(assets, 'Rig.prefab')
        out = os.path.join(self.tmp, 'o.glb')
        for root, msg in (('Nope', 'không có GameObject'), ('Body', 'nằm ngoài'),
                          ('Armature', 'không có SkinnedMeshRenderer')):
            code, _, err = run_cmd(rig.main, [prefab, root, '--out', out])
            self.assertEqual(code, 2, (root, err))
            self.assertIn(msg, err)
        code, _, err = run_cmd(rig.main, [prefab, 'Rig', '--out', os.path.join(self.tmp, 'o.gltf')])
        self.assertEqual(code, 2)
        code, _, err = run_cmd(rig.main, [os.path.join(self.tmp, 'missing.prefab'), 'Rig', '--out', out])
        self.assertEqual(code, 2)
        self.assertIn('Lỗi:', err)
        code, stdout, _ = run_cmd(rig.main, ['-h'])
        self.assertEqual(code, 0)
        self.assertIn('SkinnedMeshRenderer', stdout)


# ---------------------------------------------------------------- sprites

SHEET_META = """fileFormatVersion: 2
guid: {guid}
TextureImporter:
  serializedVersion: 13
  spriteMode: 2
  spritePixelsToUnits: 50
  spriteBorder: {{x: 0, y: 0, z: 0, w: 0}}
  textureType: 8
  spriteSheet:
    serializedVersion: 2
    sprites:
    - serializedVersion: 2
      name: Left
      rect:
        serializedVersion: 2
        x: 0
        y: 0
        width: 32
        height: 32
      alignment: 7
      pivot: {{x: 0.5, y: 0.5}}
      border: {{x: 4, y: 5, z: 6, w: 7}}
    - serializedVersion: 2
      name: Bottom Right
      rect:
        serializedVersion: 2
        x: 32
        y: 0
        width: 32
        height: 16
      alignment: 0
      pivot: {{x: 0, y: 0}}
      border: {{x: 0, y: 0, z: 0, w: 0}}
"""

SPRITE_ASSET = """%YAML 1.1
%TAG !u! tag:unity3d.com,2011:
--- !u!213 &21300000
Sprite:
  m_Name: Packed
  m_Rect:
    serializedVersion: 2
    x: 0
    y: 0
    width: 40
    height: 20
  m_Offset: {{x: 0, y: 0}}
  m_Border: {{x: 8, y: 2, z: 4, w: 6}}
  m_PixelsToUnits: 100
  m_Pivot: {{x: 0.5, y: 0.5}}
  m_SpriteAtlas: {{fileID: 0}}
  m_RD:
    serializedVersion: 3
    texture: {{fileID: 2800000, guid: {tex}, type: 3}}
    alphaTexture: {{fileID: 0}}
    textureRect:
      serializedVersion: 2
      x: 10
      y: 20
      width: 30
      height: 16
    textureRectOffset: {{x: 4, y: 2}}
    atlasRectOffset: {{x: 0, y: 0}}
    settingsRaw: {settings}
    downscaleMultiplier: 0.5
"""


@unittest.skipUnless(HAS_PIL, 'cần Pillow')
class TestSprites(TempCase):
    def make_sheet(self):
        from PIL import Image
        self.unity_project()
        img = Image.new('RGBA', (64, 32), (255, 0, 0, 255))
        for x in range(32, 64):
            for y in range(32):
                # ảnh PIL tính từ trên xuống: nửa dưới (y >= 16) là vùng Unity y 0..16
                img.putpixel((x, y), (0, 0, 255, 128) if y >= 16 else (0, 255, 0, 255))
        path = os.path.join(self.tmp, 'Assets', 'Tex', 'Sheet.png')
        os.makedirs(os.path.dirname(path))
        img.save(path)
        with open(path + '.meta', 'w', encoding='utf-8') as f:
            f.write(SHEET_META.format(guid='f0000000000000000000000000000001'))
        return path

    def test_sprite_sheet_with_border_meta(self):
        from PIL import Image
        sheet = self.make_sheet()
        root = self.cocos_project()
        out = os.path.join(root, 'assets', 'ui')
        code, stdout, err = run_cmd(sprites.main, [sheet + '.meta', '--out', out])
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(f for f in os.listdir(out) if f.endswith('.png')), ['Bottom_Right.png', 'Left.png'])
        left = Image.open(os.path.join(out, 'Left.png'))
        self.assertEqual(left.size, (32, 32))
        self.assertEqual(left.getpixel((5, 5)), (255, 0, 0, 255))
        br = Image.open(os.path.join(out, 'Bottom_Right.png'))
        self.assertEqual(br.size, (32, 16))
        self.assertEqual(br.getpixel((3, 3)), (0, 0, 255, 128))      # alpha giữ nguyên
        with open(os.path.join(out, 'Left.png.meta'), encoding='utf-8') as f:
            sf = json.load(f)['subMetas']['f9941']['userData']
        self.assertEqual((sf['borderLeft'], sf['borderBottom'], sf['borderRight'], sf['borderTop']), (4, 5, 6, 7))
        self.assertEqual((sf['pivotX'], sf['pivotY'], sf['pixelsToUnit']), (0.5, 0, 50))
        self.assertIn('border(l,b,r,t)=(4, 5, 6, 7)', stdout)
        # --names lọc theo tên; tên không khớp -> exit 1
        out2 = os.path.join(self.tmp, 'only')
        code, _, err = run_cmd(sprites.main, [sheet, '--out', out2, '--names', 'Bottom*'])
        self.assertEqual((code, os.listdir(out2)), (0, ['Bottom_Right.png']))
        code, _, err = run_cmd(sprites.main, [sheet, '--out', out2, '--names', 'Nope'])
        self.assertEqual(code, 1)
        self.assertIn('không có sprite khớp tên', err)

    def test_atlas_sprite_trim_flip_downscale(self):
        from PIL import Image
        self.unity_project()
        # atlas thật 32x32 = texture gốc 64x64 thu nhỏ 0.5; vùng textureRect (10,20,30,16) -> (5,10,15,8) thật
        atlas = Image.new('RGBA', (32, 32), (0, 0, 0, 0))
        for x in range(5, 20):
            for y in range(32 - 18, 32 - 10):
                atlas.putpixel((x, y), (255, 0, 0, 255) if x == 5 else (0, 0, 255, 255))
        tex = os.path.join(self.tmp, 'Assets', 'Texture2D', 'Atlas.png')
        os.makedirs(os.path.dirname(tex))
        atlas.save(tex)
        with open(tex + '.meta', 'w', encoding='utf-8') as f:
            f.write('fileFormatVersion: 2\nguid: f0000000000000000000000000000002\n')
        # settingsRaw: packed (1) | rectangle (2) | FlipHorizontal (1 << 2)
        sp = self.write('Assets/Sprite/Packed.asset', SPRITE_ASSET.format(tex='f0000000000000000000000000000002',
                                                                           settings=7),
                        guid='f0000000000000000000000000000003')
        out = os.path.join(self.tmp, 'out')
        code, stdout, err = run_cmd(sprites.main, [sp, '--out', out])
        self.assertEqual(code, 0, err)
        img = Image.open(os.path.join(out, 'Packed.png'))
        self.assertEqual(img.size, (20, 10))                          # m_Rect 40x20 x 0.5
        # vùng 15x8 dán tại offset (2, 1) tính từ dưới -> từ trên: y = 10 - 1 - 8 = 1; lật ngang: cột đỏ sang phải
        self.assertEqual(img.getpixel((2 + 14, 1)), (255, 0, 0, 255))
        self.assertEqual(img.getpixel((2, 1)), (0, 0, 255, 255))
        self.assertEqual(img.getpixel((0, 0))[3], 0)
        self.assertIn('border(l,b,r,t)=(4, 1, 2, 3)', stdout)        # border x 0.5
        self.assertIn('downscaleMultiplier', err)
        self.assertIn('trim', err)

    def test_tight_mask(self):
        from PIL import Image
        self.unity_project()
        tex = os.path.join(self.tmp, 'Assets', 'Texture2D', 'Tight.png')
        os.makedirs(os.path.dirname(tex))
        Image.new('RGBA', (10, 10), (0, 255, 0, 255)).save(tex)
        with open(tex + '.meta', 'w', encoding='utf-8') as f:
            f.write('fileFormatVersion: 2\nguid: f0000000000000000000000000000004\n')
        # mesh của sprite: tam giác nửa dưới-trái (đơn vị = pixel vì ppu 1, pivot 0,0)
        channels, data = pack_vertices(3, {0: (0, 0, [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (0.0, 10.0, 0.0)])})
        chans = '\n'.join(f'      - stream: {s}\n        offset: {o}\n        format: {f}\n        dimension: {d}'
                          for s, o, f, d in channels)
        text = SPRITE_ASSET.format(tex='f0000000000000000000000000000004', settings=1)
        text = text.replace('width: 40\n    height: 20', 'width: 10\n    height: 10').replace(
            'm_PixelsToUnits: 100', 'm_PixelsToUnits: 1').replace('m_Pivot: {x: 0.5, y: 0.5}', 'm_Pivot: {x: 0, y: 0}')
        text = text.replace('''      x: 10
      y: 20
      width: 30
      height: 16
    textureRectOffset: {x: 4, y: 2}''', '''      x: 0
      y: 0
      width: 10
      height: 10
    textureRectOffset: {x: 0, y: 0}''').replace('downscaleMultiplier: 0.5', 'downscaleMultiplier: 1')
        text = text.replace('    alphaTexture: {fileID: 0}\n', f'''    alphaTexture: {{fileID: 0}}
    m_SubMeshes:
    - serializedVersion: 2
      firstByte: 0
      indexCount: 3
      topology: 0
      baseVertex: 0
    m_IndexBuffer: 000001000200
    m_VertexData:
      serializedVersion: 3
      m_VertexCount: 3
      m_Channels:
{chans}
      m_DataSize: {len(data)}
      _typelessdata: {data.hex()}
''')
        sp = self.write('Assets/Sprite/Tight.asset', text, guid='f0000000000000000000000000000005')
        out = os.path.join(self.tmp, 'out')
        code, _, err = run_cmd(sprites.main, [sp, '--out', out])
        self.assertEqual(code, 0, err)
        img = Image.open(os.path.join(out, 'Tight.png'))
        self.assertEqual(img.size, (10, 10))
        self.assertEqual(img.getpixel((1, 7))[3], 255)       # trong tam giác (dưới-trái)
        self.assertEqual(img.getpixel((8, 1))[3], 0)         # ngoài tam giác: pixel của sprite khác trong atlas

    def test_fractional_rect_not_reported_as_trim(self):
        from PIL import Image
        self.unity_project()
        # atlas rectangle, textureRect = m_Rect lẻ: x + w = 6.00007 (sai số float) -> 4 px, không phải 5 px + "trim"
        atlas = Image.new('RGBA', (8, 4), (0, 0, 0, 255))
        for x in range(2, 6):
            for y in range(4):
                atlas.putpixel((x, y), (255, 0, 0, 255))
        tex = os.path.join(self.tmp, 'Assets', 'Texture2D', 'Frac.png')
        os.makedirs(os.path.dirname(tex))
        atlas.save(tex)
        with open(tex + '.meta', 'w', encoding='utf-8') as f:
            f.write('fileFormatVersion: 2\nguid: f0000000000000000000000000000006\n')
        text = SPRITE_ASSET.format(tex='f0000000000000000000000000000006', settings=3)     # packed | rectangle
        rect = '      x: 2.0762\n      y: 0\n      width: 3.92387\n      height: 4\n'
        text = text.replace('    x: 0\n    y: 0\n    width: 40\n    height: 20\n', rect[2:].replace('\n  ', '\n'))
        text = text.replace('      x: 10\n      y: 20\n      width: 30\n      height: 16\n', rect)
        text = text.replace('textureRectOffset: {x: 4, y: 2}', 'textureRectOffset: {x: 0, y: 0}')
        text = text.replace('downscaleMultiplier: 0.5', 'downscaleMultiplier: 1')
        self.assertIn('width: 3.92387\n    height: 4\n  m_Offset', text)
        sp = self.write('Assets/Sprite/Frac.asset', text, guid='f0000000000000000000000000000007')
        out = os.path.join(self.tmp, 'out')
        code, _, err = run_cmd(sprites.main, [sp, '--out', out])
        self.assertEqual(code, 0, err)
        img = Image.open(os.path.join(out, 'Frac.png'))
        self.assertEqual(img.size, (4, 4))
        self.assertEqual({img.getpixel((x, 1)) for x in range(4)}, {(255, 0, 0, 255)})
        self.assertNotIn('trim', err)

    def test_meta_records_unity_source(self):
        # meta ảnh ghi userData.u2cUnitySprite = guid:fileID của sprite Unity (anim tra PPtr m_Sprite theo khoá này)
        sheet = self.make_sheet()
        with open(sheet + '.meta', encoding='utf-8') as f:
            meta = f.read()
        meta = meta.replace('      name: Left\n', '      name: Left\n      internalID: 111\n')
        meta = meta.replace('  spriteSheet:\n', '  internalIDToNameTable:\n  - first:\n      213: 222\n'
                                                '    second: Bottom Right\n  spriteSheet:\n')
        with open(sheet + '.meta', 'w', encoding='utf-8') as f:
            f.write(meta)
        root = self.cocos_project()
        out = os.path.join(root, 'assets', 'ui')
        code, stdout, err = run_cmd(sprites.main, [sheet, '--out', out])
        self.assertEqual(code, 0, err)
        self.assertIn(', meta mới', stdout)
        got = {}
        for png in ('Left', 'Bottom_Right'):
            with open(os.path.join(out, png + '.png.meta'), encoding='utf-8') as f:
                got[png] = json.load(f)['userData'].get(sprites.SOURCE_KEY)
        self.assertEqual(got, {'Left': 'f0000000000000000000000000000001:111',
                               'Bottom_Right': 'f0000000000000000000000000000001:222'})
        self.assertEqual(sprites.source_key('ABC', '21300000'), 'abc:21300000')
        self.assertIsNone(sprites.source_key(None, 5))
        # không cắt được sprite nào: exit 1, không để lại thư mục --out rỗng
        bad = self.write('Assets/Sprite/Empty.asset', SPRITE_ASSET.format(tex='f0000000000000000000000000000001',
                                                                          settings=0).replace('width: 40', 'width: 0'),
                         guid='f0000000000000000000000000000008')
        empty = os.path.join(self.tmp, 'empty_out')
        code, _, err = run_cmd(sprites.main, [bad, '--out', empty])
        self.assertEqual(code, 1, err)
        self.assertIn('sprite không cắt được', err)
        self.assertFalse(os.path.exists(empty))

    def test_cli_errors(self):
        code, stdout, _ = run_cmd(sprites.main, ['--help'])
        self.assertEqual(code, 0)
        self.assertIn('9-slice', stdout)
        code, _, err = run_cmd(sprites.main, [os.path.join(self.tmp, 'none.png'), '--out', self.tmp])
        self.assertEqual(code, 2)
        self.assertIn('Lỗi:', err)
        txt = self.write('notes.txt', 'x')
        code, _, err = run_cmd(sprites.main, [txt, '--out', os.path.join(self.tmp, 'o')])
        self.assertEqual(code, 2)


# ---------------------------------------------------------------- smoke (tuỳ chọn)

class TestSmoke(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('U2C_SMOKE_MESH_DIR'), 'đặt U2C_SMOKE_MESH_DIR để chạy')
    def test_decode_dir(self):
        folder = os.environ['U2C_SMOKE_MESH_DIR']
        tally = cli.Tally()
        count = 0
        for dirpath, _, files in os.walk(folder):
            for fn in files:
                if not fn.endswith('.asset'):
                    continue
                path = os.path.join(dirpath, fn)
                with open(path, 'rb') as fh:
                    if b'--- !u!43 ' not in fh.read(4096):
                        continue
                for m in mesh_decode.load_meshes(path, tally=tally):
                    data, _ = m.to_mesh_data(tally=tally)
                    g = gltf.Glb()
                    g.add_mesh_node(gltf.unity_to_gltf(data))
                    raw = g.to_bytes()
                    self.assertEqual(gltf.validate_glb(raw), [], path)
                    count += 1
        self.assertGreater(count, 0)

    @unittest.skipUnless(os.environ.get('U2C_SMOKE_MESH_GLB'), 'đặt U2C_SMOKE_MESH_GLB để chạy')
    def test_byte_identical(self):
        tmp = tempfile.mkdtemp(prefix='u2c-smoke-')
        try:
            for k, pair in enumerate(os.environ['U2C_SMOKE_MESH_GLB'].split('|')):
                srcs, _, ref = pair.rpartition('=')
                out = os.path.join(tmp, f'{k}.glb')
                code, _, err = run_cmd(mesh_glb.main, srcs.split(';') + ['--out', out])
                self.assertEqual(code, 0, err)
                with open(out, 'rb') as a, open(ref, 'rb') as b:
                    self.assertEqual(a.read(), b.read(), ref)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
