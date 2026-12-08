"""Giải mã Mesh YAML của Unity (classID 43: .asset của project Unity hoặc export AssetRipper) theo hệ trục Unity.

Dùng chung cho mesh-glb và rig-glb (chỉ stdlib):

    meshes = load_meshes('Assets/Mesh/Cube.asset', tally=tally)   # mọi document Mesh trong file
    data, notes = meshes[0].to_mesh_data()                         # cocos.gltf.MeshData, chưa lật trục

Hỗ trợ (đối chiếu AssetStudio):
- m_VertexData: 14 kênh (2018+), 8 kênh (5.x-2017) hoặc 6 kênh (4.x); stream căn 16 byte (hoặc m_Streams của 4.x);
  format Float32, Float16, UNorm8/SNorm8/UNorm16/SNorm16 (chia về 0..1 / -1..1), UInt/SInt 8/16/32.
  Bảng format theo m_VertexData.serializedVersion: 3 -> 2019+, 2 -> 2017-2018 (có kiểu Color), không có -> trước 2017.
- m_CompressedMesh (Mesh Compression): PackedBitVector của vị trí, UV (m_UVInfo, thiếu thì UV0/UV1 cũ),
  normal/tangent (dựng z từ x, y; chuẩn hoá lại khi 1 - x² - y² < 0), màu, skin, tam giác.
- m_IndexFormat 0/1 (16/32 bit); trước 2017.4 không có trường này thì là 16 bit.
- Topology submesh: 0 tam giác, 1 strip (đổi ra tam giác), 2 quads (đổi ra tam giác); 3/4/5 lines/strip/points
  không xuất: to_mesh_data() để submesh rỗng giữ chỗ cho đúng thứ tự material và đếm vào Tally.
- Skin: m_BindPose (core.unity_yaml.matrix4), BlendWeight/BlendIndices (kênh 12/13), m_Skin (trước 2018)
  hoặc m_Weights/m_BoneIndices nén.

File YAML giữ layout của Unity đã lưu nó (asset cũ nằm trong project mới không được ghi lại), nên layout đọc từ
chính m_VertexData; ProjectVersion.txt chỉ dùng cho mesh 5.x-2017 không có serializedVersion (mesh_layout).
"""
import math
import os
import re
import struct

from ..cocos import gltf
from ..core import cli, guid_index
from ..core import unity_yaml as uy
from ..core.cli import UserError

MESH_CLASS = 43

# Format chuẩn (VertexFormat 2019+): mã -> (ký tự struct, số byte, hệ số chia khi normalized hoặc None)
FORMATS = {
    0: ('f', 4, None),          # Float32
    1: ('e', 2, None),          # Float16
    2: ('B', 1, 255.0),         # UNorm8
    3: ('b', 1, 127.0),         # SNorm8
    4: ('H', 2, 65535.0),       # UNorm16
    5: ('h', 2, 32767.0),       # SNorm16
    6: ('B', 1, None),          # UInt8
    7: ('b', 1, None),          # SInt8
    8: ('H', 2, None),          # UInt16
    9: ('h', 2, None),          # SInt16
    10: ('I', 4, None),         # UInt32
    11: ('i', 4, None),         # SInt32
}
FORMAT_NAMES = {0: 'Float32', 1: 'Float16', 2: 'UNorm8', 3: 'SNorm8', 4: 'UNorm16', 5: 'SNorm16', 6: 'UInt8',
                7: 'SInt8', 8: 'UInt16', 9: 'SInt16', 10: 'UInt32', 11: 'SInt32'}
# VertexFormat 2017-2018 (có thêm kColor ở vị trí 2) -> mã chuẩn
FORMAT_2017 = {0: 0, 1: 1, 2: 2, 3: 2, 4: 3, 5: 4, 6: 5, 7: 6, 8: 7, 9: 8, 10: 9, 11: 10, 12: 11}
# VertexChannelFormat trước 2017: Float, Float16, Color, Byte, UInt32
FORMAT_LEGACY = {0: 0, 1: 1, 2: 2, 3: 6, 4: 10}

# Kênh theo layout: tên -> chỉ số kênh trong m_Channels
CHANNELS_2018 = {'position': 0, 'normal': 1, 'tangent': 2, 'color': 3, 'uv0': 4, 'uv1': 5, 'uv2': 6, 'uv3': 7,
                 'uv4': 8, 'uv5': 9, 'uv6': 10, 'uv7': 11, 'weight': 12, 'index': 13}
CHANNELS_5X = {'position': 0, 'normal': 1, 'color': 2, 'uv0': 3, 'uv1': 4, 'uv2': 5, 'uv3': 6, 'tangent': 7}
CHANNELS_4X = {'position': 0, 'normal': 1, 'color': 2, 'uv0': 3, 'uv1': 4, 'tangent': 5}

# MeshTopology
TOPOLOGY = {0: 'triangles', 1: 'triangle strip', 2: 'quads', 3: 'lines', 4: 'line strip', 5: 'points'}
TRIANGLES, TRIANGLE_STRIP, QUADS = 0, 1, 2

_VERSION_RE = re.compile(r'(\d+)\.(\d+)')


# ---------------------------------------------------------------- Unity version

def parse_version(text):
    """'2019.4.31f1' / '6000.0.73f1' / '2019.4' -> (major, minor). Sai -> UserError."""
    m = _VERSION_RE.match(str(text or '').strip())
    if not m:
        raise UserError(f'Unity version không hợp lệ: "{text}" (vd 2019.4, 6000.0.73f1)')
    return int(m.group(1)), int(m.group(2))


def unity_version(path):
    """(major, minor) đọc từ ProjectSettings/ProjectVersion.txt của nguồn chứa `path`, hoặc None."""
    try:
        info = guid_index.find_root(path)
    except UserError:
        return None
    pv = os.path.join(info.root, 'ProjectSettings', 'ProjectVersion.txt')
    if not os.path.isfile(pv):
        return None
    data = uy.load_yaml(pv)
    if not isinstance(data, dict) or not data.get('m_EditorVersion'):
        return None
    try:
        return parse_version(data['m_EditorVersion'])
    except UserError:
        return None


def mesh_layout(vertex_data, project_version=None):
    """(tên kênh -> chỉ số, bảng format -> mã chuẩn hoặc None, đoán hay không) của một m_VertexData.

    File YAML giữ layout của Unity đã lưu nó (asset cũ trong project mới không được ghi lại), nên dựa vào
    m_VertexData trước, ProjectVersion sau:
    - serializedVersion 3: format 2019+; 2: format 2017-2018; không có: 4.x (có m_Streams) đến 2017;
    - số kênh: >8 layout 2018+ (14 kênh), 7-8 layout 5.x-2017, <=6 layout 4.x (kênh 5 là tangent).
    Trường hợp không có serializedVersion: ProjectVersion 2017-2018 -> format 2017, còn lại format trước 2017
    (`guessed` = True; chỉ khác nhau ở format mã >= 3).
    """
    vd = vertex_data if isinstance(vertex_data, dict) else {}
    nch = len(vd.get('m_Channels') or [])
    if nch > 8:
        names = CHANNELS_2018
    elif nch >= 7:
        names = CHANNELS_5X
    else:
        names = CHANNELS_4X
    sv = uy.as_int(vd.get('serializedVersion'), 0)
    if sv >= 3:
        return names, None, False
    if sv == 2:
        return names, FORMAT_2017, False
    if 'm_Streams' in vd:
        return names, FORMAT_LEGACY, False
    if project_version is not None and 2017 <= project_version[0] < 2019:
        return names, FORMAT_2017, False
    return names, FORMAT_LEGACY, True


def _canonical_format(fmt, table):
    if table is not None:
        if fmt not in table:
            return None
        fmt = table[fmt]
    return fmt if fmt in FORMATS else None


# ---------------------------------------------------------------- dữ liệu thô

def mesh_bytes(value, what):
    """Chuỗi hex của YAML (hoặc list byte của typetree UnityPy) -> bytes."""
    if value is None:
        return b''
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    if isinstance(value, list):
        try:
            return bytes(uy.as_int(v) for v in value)
        except ValueError:
            raise UserError(f'{what}: list byte không hợp lệ') from None
    text = str(value).strip()
    if not text:
        return b''
    try:
        return bytes.fromhex(text)
    except ValueError:
        raise UserError(f'{what}: không phải chuỗi hex') from None


class PackedBits:
    """PackedBitVector của m_CompressedMesh: m_NumItems, m_Range, m_Start, m_Data, m_BitSize."""
    __slots__ = ('num', 'range', 'start', 'data', 'bits', 'name')

    def __init__(self, value, name):
        value = value if isinstance(value, dict) else {}
        self.name = name
        self.num = uy.as_int(value.get('m_NumItems'), 0)
        self.range = uy.as_float(value.get('m_Range'), 0.0)
        self.start = uy.as_float(value.get('m_Start'), 0.0)
        self.data = mesh_bytes(value.get('m_Data'), name)
        self.bits = uy.as_int(value.get('m_BitSize'), 0)
        if self.bits < 0 or self.bits > 32:
            raise UserError(f'{name}: m_BitSize {self.bits} không hợp lệ')

    def ints(self, count=None, first=0):
        """`count` số nguyên không dấu `bits` bit, bắt đầu từ phần tử `first` (bit LSB trước, như AssetStudio)."""
        count = self.num - first if count is None else count
        bits = self.bits
        if count <= 0:
            return []
        if bits == 0:
            return [0] * count
        need = (first + count) * bits
        if need > len(self.data) * 8:
            raise UserError(f'{self.name}: dữ liệu ngắn hơn {first + count} phần tử x {bits} bit')
        data = self.data
        mask = (1 << bits) - 1
        pos = first * bits
        i = pos >> 3
        acc = data[i] >> (pos & 7)
        nacc = 8 - (pos & 7)
        i += 1
        out = []
        append = out.append
        for _ in range(count):
            while nacc < bits:
                acc |= data[i] << nacc
                nacc += 8
                i += 1
            append(acc & mask)
            acc >>= bits
            nacc -= bits
        return out

    def floats(self, dim, count, first=0):
        """`count` tuple `dim` số thực: raw * range / (2^bits - 1) + start (bits = 0 -> start)."""
        if count <= 0:
            return []
        if not self.bits:
            return [(self.start,) * dim for _ in range(count)]
        scale = self.range / ((1 << self.bits) - 1)
        raw = self.ints(dim * count, first)
        start = self.start
        return [tuple(raw[i * dim + k] * scale + start for k in range(dim)) for i in range(count)]


class MeshSub:
    """Submesh đã giải: chỉ số tuyệt đối (đã cộng baseVertex) theo topology gốc của Unity."""
    __slots__ = ('indices', 'topology')

    def __init__(self, indices, topology):
        self.indices = indices
        self.topology = topology


class MeshAsset:
    """Một Mesh Unity đã giải mã (hệ trục Unity). uvs: list 8 kênh (list tuple hoặc None)."""

    def __init__(self, name):
        self.name = name
        self.path = None
        self.file_id = None
        self.format_guessed = False       # format kênh đoán (không rõ Unity version, xem mesh_layout)
        self.compressed = False
        self.vertex_count = 0
        self.positions = None
        self.normals = None
        self.tangents = None
        self.colors = None
        self.uvs = [None] * 8
        self.weights = None             # list tuple trọng số (chưa chuẩn hoá) hoặc None
        self.bone_indices = None        # list tuple chỉ số xương (theo m_Bones của SkinnedMeshRenderer)
        self.bind_poses = []            # list ma trận 4x4 hàng (Unity)
        self.submeshes = []             # list MeshSub
        self.blend_shapes = 0
        self.variable_bone_weights = False

    @property
    def has_skin(self):
        return self.bone_indices is not None

    def to_mesh_data(self, tangents=False, uv1=False, colors=True, tally=None):
        """cocos.gltf.MeshData hệ trục Unity (chưa lật) + list ghi chú các phần không xuất.

        Lines/points: submesh rỗng giữ chỗ (Glb ghi một tam giác suy biến để giữ thứ tự material).
        Không có submesh tam giác nào -> UserError.
        """
        tally = tally if tally is not None else cli.Tally()
        label = self.name
        subs, drawable = [], 0
        for k, s in enumerate(self.submeshes):
            idx = list(s.indices)
            if s.topology == TRIANGLES:
                tri = idx[:len(idx) - len(idx) % 3]
                if len(tri) != len(idx):
                    tally.add('submesh tam giác thừa chỉ số (bỏ phần lẻ)', f'{label}#{k}')
            elif s.topology == TRIANGLE_STRIP:
                tri = strip_to_triangles(idx)
            elif s.topology == QUADS:
                if len(idx) % 4:
                    tally.add('submesh quads thừa chỉ số (bỏ phần lẻ)', f'{label}#{k}')
                    idx = idx[:len(idx) - len(idx) % 4]
                tri = gltf.triangulate_quads(idx)
            else:
                tally.add('submesh lines/points không xuất (giữ chỗ material bằng tam giác suy biến)',
                          f'{label}#{k} ({TOPOLOGY.get(s.topology, s.topology)})')
                subs.append(gltf.SubMesh([]))
                continue
            if not tri:
                tally.add('submesh rỗng (giữ chỗ material bằng tam giác suy biến)', f'{label}#{k}')
            else:
                drawable += 1
            subs.append(gltf.SubMesh(tri))
        if not drawable:
            raise UserError(f'mesh "{label}": không có submesh tam giác nào để xuất')
        notes = []
        n = self.vertex_count
        uv0 = self._uv2(0, tally)
        out_uv1 = self._uv2(1, tally) if uv1 else None
        if self.uvs[1] is not None and not uv1:
            notes.append('uv1')
        extra = [k for k in range(2, 8) if self.uvs[k] is not None]
        if extra:
            notes.append('uv' + '/uv'.join(str(k) for k in extra))
        out_tan = None
        if self.tangents is not None:
            if tangents:
                out_tan = [tuple(t[:4]) if len(t) >= 4 else tuple(t[:3]) + (1.0,) for t in self.tangents]
            else:
                notes.append('tangent')
        out_col = None
        if self.colors is not None and colors:
            dim = len(self.colors[0]) if self.colors else 0
            if dim in (3, 4):
                out_col = [tuple(c) for c in self.colors]
            else:
                tally.add('màu đỉnh không phải 3/4 thành phần (bỏ)', label)
        normals = [tuple(v[:3]) for v in self.normals] if self.normals is not None else None
        data = gltf.MeshData(self.name, [tuple(v[:3]) for v in self.positions], normals=normals, tangents=out_tan,
                             uv0=uv0, uv1=out_uv1, colors=out_col, submeshes=subs)
        if len(data.positions) != n:
            raise UserError(f'mesh "{label}": {len(data.positions)} vị trí, cần {n}')
        return data, notes

    def _uv2(self, k, tally):
        uv = self.uvs[k]
        if uv is None:
            return None
        if uv and len(uv[0]) < 2:
            tally.add(f'UV{k} chỉ có 1 thành phần (bỏ)', self.name)
            return None
        return [(t[0], t[1]) for t in uv]


def strip_to_triangles(idx):
    """Triangle strip -> tam giác, đổi chiều mỗi tam giác lẻ, bỏ tam giác suy biến (như AssetStudio)."""
    out = []
    for i in range(len(idx) - 2):
        a, b, c = idx[i], idx[i + 1], idx[i + 2]
        if a == b or a == c or b == c:
            continue
        out += [b, a, c] if i & 1 else [a, b, c]
    return out


# ---------------------------------------------------------------- vertex data

def _streams(vd, channels, vcount, data_len, what):
    """{stream: (offset, stride)} của vertex data."""
    explicit = vd.get('m_Streams')
    if isinstance(explicit, list) and explicit:
        out = {}
        for s, info in enumerate(explicit):
            if isinstance(info, dict):
                out[s] = (uy.as_int(info.get('offset')), uy.as_int(info.get('stride')))
        return out
    strides = {}
    for ch in channels:
        if ch is None:
            continue
        s, off, size = ch['stream'], ch['offset'], ch['size']
        strides[s] = max(strides.get(s, 0), off + size)
    out, pos = {}, 0
    for s in sorted(strides):
        pos = (pos + 15) // 16 * 16 if s else 0
        out[s] = (pos, strides[s])
        pos += strides[s] * vcount
    if pos > data_len and vcount:
        raise UserError(f'{what}: vertex data có {data_len} byte, layout kênh cần {pos} byte')
    return out


def _read_vertex_data(mesh, body, project_version, tally, label):
    vd = body.get('m_VertexData')
    if not isinstance(vd, dict):
        return
    vcount = uy.as_int(vd.get('m_VertexCount'), 0)
    raw_channels = vd.get('m_Channels') or []
    data = mesh_bytes(vd.get('_typelessdata'), f'{label}: _typelessdata')
    if vcount and not data:
        stream = body.get('m_StreamData') or {}
        ext = stream.get('path') if isinstance(stream, dict) else None
        if ext:
            raise UserError(f'{label}: dữ liệu đỉnh nằm ở file stream ngoài ({ext}); export lại để có _typelessdata')
        raise UserError(f'{label}: m_VertexCount {vcount} nhưng _typelessdata rỗng')
    if not vcount:
        return
    names, table, guessed = mesh_layout(vd, project_version)
    channels = []
    for k, ch in enumerate(raw_channels):
        if not isinstance(ch, dict):
            channels.append(None)
            continue
        dim = uy.as_int(ch.get('dimension'), 0) & 0xF
        if not dim:
            channels.append(None)
            continue
        raw_fmt = uy.as_int(ch.get('format'), 0)
        fmt = _canonical_format(raw_fmt, table)
        if fmt is None:
            raise UserError(f'{label}: kênh {k} có format {raw_fmt} không biết')
        if guessed and raw_fmt >= 3:
            mesh.format_guessed = True
        char, size, norm = FORMATS[fmt]
        channels.append({'stream': uy.as_int(ch.get('stream')), 'offset': uy.as_int(ch.get('offset')),
                         'fmt': fmt, 'dim': dim, 'size': size * dim, 'struct': struct.Struct('<' + char * dim),
                         'norm': norm})
    streams = _streams(vd, channels, vcount, len(data), label)

    def read(name):
        k = names.get(name)
        if k is None or k >= len(channels) or channels[k] is None:
            return None
        ch = channels[k]
        start, stride = streams.get(ch['stream'], (0, 0))
        base = start + ch['offset']
        last = base + (vcount - 1) * stride + ch['size']
        if last > len(data):
            raise UserError(f'{label}: kênh {name} vượt quá vertex data ({last} > {len(data)} byte)')
        unpack = ch['struct'].unpack_from
        norm = ch['norm']
        out = []
        for v in range(vcount):
            vals = unpack(data, base + v * stride)
            if norm:
                vals = tuple(max(-1.0, x / norm) for x in vals)
            out.append(vals)
        return out

    mesh.vertex_count = vcount
    mesh.positions = read('position')
    mesh.normals = read('normal')
    mesh.tangents = read('tangent')
    mesh.colors = read('color')
    for k in range(8):
        mesh.uvs[k] = read(f'uv{k}')
    if 'index' in names:
        weights = read('weight')
        indices = read('index')
        if indices is not None:
            k = names['index']
            if channels[k]['norm']:
                raise UserError(f'{label}: BlendIndices dùng format normalized ({FORMAT_NAMES[channels[k]["fmt"]]})')
            mesh.bone_indices = [tuple(int(i) for i in v) for v in indices]
            # một xương mỗi đỉnh: Unity bỏ kênh BlendWeight, trọng số ngầm là 1
            mesh.weights = weights if weights is not None else [(1.0,)] * vcount
        elif weights is not None:
            tally.add('mesh có BlendWeight nhưng không có BlendIndices (bỏ skin)', label)
    if mesh.positions is None:
        raise UserError(f'{label}: vertex data không có kênh vị trí')
    skin = body.get('m_Skin')
    if mesh.bone_indices is None and isinstance(skin, list) and skin:
        # trước 2018: BoneInfluence {weight[0..3], boneIndex[0..3]} mỗi đỉnh
        if len(skin) != vcount or not all(isinstance(x, dict) for x in skin):
            tally.add('m_Skin không khớp số đỉnh / sai dạng (bỏ skin)', f'{label}: {len(skin)}/{vcount}')
        else:
            mesh.weights = [tuple(uy.as_float(b.get(f'weight[{j}]')) for j in range(4)) for b in skin]
            mesh.bone_indices = [tuple(uy.as_int(b.get(f'boneIndex[{j}]')) for j in range(4)) for b in skin]


# ---------------------------------------------------------------- m_CompressedMesh

def _decompress(mesh, body, tally, label):
    cm = body.get('m_CompressedMesh')
    if not isinstance(cm, dict):
        return False
    verts = PackedBits(cm.get('m_Vertices'), f'{label}: m_Vertices')
    if verts.num <= 0:
        return False
    mesh.compressed = True
    vcount = verts.num // 3
    mesh.vertex_count = vcount
    mesh.positions = verts.floats(3, vcount)

    uv = PackedBits(cm.get('m_UV'), f'{label}: m_UV')
    if uv.num > 0:
        info = uy.as_int(cm.get('m_UVInfo'), 0) if cm.get('m_UVInfo') is not None else 0
        if info:
            offset = 0
            for k in range(8):
                bits = (info >> (k * 4)) & 0xF
                if bits & 4:
                    dim = 1 + (bits & 3)
                    mesh.uvs[k] = uv.floats(dim, vcount, offset)
                    offset += dim * vcount
        else:
            # Không có m_UVInfo (bản cũ) hoặc = 0: UV0, và UV1 nếu đủ dữ liệu
            mesh.uvs[0] = uv.floats(2, vcount, 0)
            if uv.num >= vcount * 4:
                mesh.uvs[1] = uv.floats(2, vcount, vcount * 2)

    nrm = PackedBits(cm.get('m_Normals'), f'{label}: m_Normals')
    if nrm.num > 0:
        count = nrm.num // 2
        signs = PackedBits(cm.get('m_NormalSigns'), f'{label}: m_NormalSigns').ints(count)
        mesh.normals = [_unit_z(x, y, sign) for (x, y), sign in zip(nrm.floats(2, count), signs)]

    tan = PackedBits(cm.get('m_Tangents'), f'{label}: m_Tangents')
    if tan.num > 0:
        count = tan.num // 2
        signs = PackedBits(cm.get('m_TangentSigns'), f'{label}: m_TangentSigns').ints(count * 2)
        out = []
        for i, (x, y) in enumerate(tan.floats(2, count)):
            v = _unit_z(x, y, signs[i * 2])
            out.append(v + (1.0 if signs[i * 2 + 1] > 0 else -1.0,))
        mesh.tangents = out

    fcol = PackedBits(cm.get('m_FloatColors'), f'{label}: m_FloatColors')
    if fcol.num > 0:
        flat = [v[0] for v in fcol.floats(1, fcol.num)]
        mesh.colors = [tuple(flat[i * 4:i * 4 + 4]) for i in range(fcol.num // 4)]

    wts = PackedBits(cm.get('m_Weights'), f'{label}: m_Weights')
    if wts.num > 0:
        weights = wts.ints()
        bones = PackedBits(cm.get('m_BoneIndices'), f'{label}: m_BoneIndices').ints()
        w_out, i_out = _compressed_skin(weights, bones, label)
        mesh.weights, mesh.bone_indices = w_out, i_out
    return True


def _unit_z(x, y, sign):
    """(x, y) nén + bit dấu -> vector đơn vị: z = ±sqrt(1 - x² - y²); âm thì chuẩn hoá (x, y, 0)."""
    zsqr = 1.0 - x * x - y * y
    if zsqr >= 0.0:
        z = math.sqrt(zsqr)
    else:
        length = math.sqrt(x * x + y * y)
        if length > 0:
            x, y = x / length, y / length
        z = 0.0
    return (x, y, z if sign else -z)


def _compressed_skin(weights, bones, label):
    """m_Weights (5 bit, tổng 31) + m_BoneIndices -> (trọng số, chỉ số) 4 phần tử mỗi đỉnh (như AssetStudio)."""
    w_out, i_out = [], []
    cur_w, cur_i = [0.0] * 4, [0] * 4
    j = total = bi = 0

    def bone():
        nonlocal bi
        if bi >= len(bones):
            raise UserError(f'{label}: m_BoneIndices ít hơn số trọng số')
        bi += 1
        return bones[bi - 1]

    for w in weights:
        cur_w[j] = w / 31.0
        cur_i[j] = bone()
        j += 1
        total += w
        if total >= 31:
            w_out.append(tuple(cur_w[:j] + [0.0] * (4 - j)))
            i_out.append(tuple(cur_i[:j] + [0] * (4 - j)))
            cur_w, cur_i, j, total = [0.0] * 4, [0] * 4, 0, 0
        elif j == 3:
            cur_w[3] = (31 - total) / 31.0
            cur_i[3] = bone()
            w_out.append(tuple(cur_w))
            i_out.append(tuple(cur_i))
            cur_w, cur_i, j, total = [0.0] * 4, [0] * 4, 0, 0
    return w_out, i_out


# ---------------------------------------------------------------- mesh

def decode_mesh(body, name=None, project_version=None, tally=None, label=None):
    """Body của document Mesh (dict) -> MeshAsset. Dữ liệu hỏng / thiếu -> UserError.

    project_version: (major, minor) của nguồn, chỉ dùng khi m_VertexData không tự nói layout (mesh_layout).
    """
    tally = tally if tally is not None else cli.Tally()
    if not isinstance(body, dict):
        raise UserError(f'{label or name}: không phải Mesh')
    name = name or str(body.get('m_Name') or 'Mesh')
    label = label or name
    mesh = MeshAsset(name)
    _read_vertex_data(mesh, body, project_version, tally, label)
    compressed_tris = False
    if _decompress(mesh, body, tally, label):
        compressed_tris = True
    if not mesh.vertex_count or mesh.positions is None:
        raise UserError(f'{label}: mesh không có đỉnh nào')
    n = mesh.vertex_count
    for attr in ('normals', 'tangents', 'colors', 'weights', 'bone_indices'):
        values = getattr(mesh, attr)
        if values is not None and len(values) != n:
            tally.add(f'mesh có số {attr} khác số đỉnh (bỏ kênh)', f'{label}: {len(values)}/{n}')
            setattr(mesh, attr, None)
    for k in range(8):
        if mesh.uvs[k] is not None and len(mesh.uvs[k]) != n:
            tally.add('mesh có số UV khác số đỉnh (bỏ kênh)', f'{label} uv{k}: {len(mesh.uvs[k])}/{n}')
            mesh.uvs[k] = None
    if (mesh.weights is None) != (mesh.bone_indices is None):
        mesh.weights = mesh.bone_indices = None

    # chỉ số
    if 'm_IndexFormat' in body:
        wide = uy.as_int(body.get('m_IndexFormat'), 0) == 1
    else:
        wide = not uy.as_bool(body.get('m_Use16BitIndices'), True)
    if compressed_tris:
        tri = PackedBits((body.get('m_CompressedMesh') or {}).get('m_Triangles'), f'{label}: m_Triangles')
        index_buffer = tri.ints()
    else:
        ib = mesh_bytes(body.get('m_IndexBuffer'), f'{label}: m_IndexBuffer')
        size = 4 if wide else 2
        if len(ib) % size:
            raise UserError(f'{label}: m_IndexBuffer {len(ib)} byte không chia hết cho {size}')
        index_buffer = list(struct.unpack('<%d%s' % (len(ib) // size, 'I' if wide else 'H'), ib))
    for k, sm in enumerate(body.get('m_SubMeshes') or []):
        if not isinstance(sm, dict):
            continue
        first_byte = uy.as_int(sm.get('firstByte'), 0)
        count = uy.as_int(sm.get('indexCount'), 0)
        topo = uy.as_int(sm.get('topology'), 0)
        base = uy.as_int(sm.get('baseVertex'), 0)
        first = first_byte // (4 if wide else 2)
        if first + count > len(index_buffer):
            raise UserError(f'{label} submesh {k}: cần chỉ số {first}..{first + count - 1}, index buffer có '
                            f'{len(index_buffer)}')
        idx = [i + base for i in index_buffer[first:first + count]]
        bad = [i for i in idx if not 0 <= i < n]
        if bad:
            raise UserError(f'{label} submesh {k}: chỉ số {bad[0]} ngoài 0..{n - 1}')
        mesh.submeshes.append(MeshSub(idx, topo))
    if not mesh.submeshes:
        raise UserError(f'{label}: mesh không có submesh nào')

    # skin, blend shape
    mesh.bind_poses = [uy.matrix4(m) for m in (body.get('m_BindPose') or []) if isinstance(m, dict)]
    if mesh.bone_indices is not None and not mesh.bind_poses:
        tally.add('mesh có trọng số xương nhưng không có m_BindPose', label)
    shapes = body.get('m_Shapes') or {}
    mesh.blend_shapes = len(shapes.get('shapes') or []) if isinstance(shapes, dict) else 0
    vbw = body.get('m_VariableBoneCountWeights') or {}
    mesh.variable_bone_weights = bool(isinstance(vbw, dict) and vbw.get('m_Data'))
    return mesh


def load_meshes(path, file_id=None, project_version=None, tally=None):
    """Mọi Mesh (classID 43) trong file YAML `path` (hoặc chỉ document `file_id`). Không có -> UserError.

    project_version: (major, minor); None thì đọc ProjectVersion.txt của nguồn (chỉ cần cho mesh rất cũ).
    """
    tally = tally if tally is not None else cli.Tally()
    uf = uy.load(path)
    docs = [d for d in uf.of_class(MESH_CLASS) if not d.stripped]
    if file_id is not None:
        docs = [d for d in docs if d.file_id == int(file_id)]
        if not docs:
            raise UserError(f'{path}: không có Mesh fileID {file_id}')
    if not docs:
        raise UserError(f'{path}: không có document Mesh (!u!43) nào')
    if project_version is None:
        project_version = unity_version(path)
    out = []
    for doc in docs:
        body = doc.body
        name = str(body.get('m_Name') or os.path.splitext(os.path.basename(path))[0])
        label = name if len(docs) == 1 else f'{name} (&{doc.file_id})'
        mesh = decode_mesh(body, name, project_version, tally, label)
        if mesh.format_guessed:
            tally.add('mesh cũ không ghi rõ bảng format kênh: giả định trước 2017 (truyền --unity-version)', label)
        mesh.path = os.path.abspath(path)
        mesh.file_id = doc.file_id
        out.append(mesh)
    return out
