"""Ghi glTF 2.0 nhị phân (.glb) thuần stdlib, cho mesh port từ Unity (Cocos import .glb trực tiếp).

Luồng dùng (bộ đọc mesh YAML hoặc adapter UnityPy chỉ cần điền MeshData theo hệ trục Unity):

    mesh = MeshData(name, positions, normals=..., uv0=..., submeshes=[SubMesh(indices), ...])
    g = Glb()
    g.add_mesh_node(unity_to_gltf(mesh))   # lật X (docs/06 §5.4), đảo winding, lật V
    g.write('out.glb')

- Mỗi submesh Unity là một primitive (giữ thứ tự slot material của Renderer), mỗi primitive một material
  trắng tạm (metallic 0, roughness 1) tên "<mesh>_<i>".
- Chỉ số 16 bit khi chỉ số lớn nhất < 65535, ngược lại 32 bit (65535 là giá trị cấm của uint16 trong glTF).
- Skin: add_node() cho xương, add_mesh() có joints/weights, add_skin() với inverse bind matrices.
- Cùng đầu vào -> cùng từng byte (không ngẫu nhiên, không thời gian).
"""
import json
import math
import os
import struct
from dataclasses import dataclass, field

from ..core import axes
from ..core.cli import UserError

# componentType
BYTE, UNSIGNED_BYTE, SHORT, UNSIGNED_SHORT, UNSIGNED_INT, FLOAT = 5120, 5121, 5122, 5123, 5125, 5126
# bufferView.target
ARRAY_BUFFER, ELEMENT_ARRAY_BUFFER = 34962, 34963
# primitive.mode
POINTS, LINES, LINE_LOOP, LINE_STRIP, TRIANGLES, TRIANGLE_STRIP, TRIANGLE_FAN = 0, 1, 2, 3, 4, 5, 6

TYPE_SIZE = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT2': 4, 'MAT3': 9, 'MAT4': 16}
COMP_FMT = {BYTE: 'b', UNSIGNED_BYTE: 'B', SHORT: 'h', UNSIGNED_SHORT: 'H', UNSIGNED_INT: 'I', FLOAT: 'f'}
COMP_SIZE = {BYTE: 1, UNSIGNED_BYTE: 1, SHORT: 2, UNSIGNED_SHORT: 2, UNSIGNED_INT: 4, FLOAT: 4}

GLB_MAGIC, GLB_VERSION = 0x46546C67, 2
CHUNK_JSON, CHUNK_BIN = 0x4E4F534A, 0x004E4942

MIRROR_AXES = axes.MIRROR_AXES


@dataclass
class SubMesh:
    """Một submesh: chỉ số đỉnh tuyệt đối (đã cộng baseVertex), mode glTF, tên material tuỳ chọn."""
    indices: list
    mode: int = TRIANGLES
    material: str = None


@dataclass
class MeshData:
    """Dữ liệu mesh theo đỉnh. Hệ trục do người tạo quyết định: Unity (rồi unity_to_gltf) hoặc glTF.

    positions/normals: (x,y,z); tangents: (x,y,z,w); uv0/uv1: (u,v); colors: (r,g,b[,a]) 0..1;
    joints: 4 chỉ số joint (theo thứ tự skin.joints); weights: 4 trọng số; submeshes: SubMesh hoặc list chỉ số.
    """
    name: str
    positions: list
    normals: list = None
    tangents: list = None
    uv0: list = None
    uv1: list = None
    colors: list = None
    joints: list = None
    weights: list = None
    submeshes: list = field(default_factory=list)

    @property
    def vertex_count(self):
        return len(self.positions)

    def subs(self):
        return [s if isinstance(s, SubMesh) else SubMesh(list(s)) for s in self.submeshes]

    def validate(self):
        """UserError nếu dữ liệu không ghi được thành glTF hợp lệ."""
        n = len(self.positions or [])
        if n == 0:
            raise UserError(f'mesh "{self.name}": không có đỉnh nào')
        for attr, dims in (('positions', (3,)), ('normals', (3,)), ('tangents', (4,)), ('uv0', (2,)),
                           ('uv1', (2,)), ('colors', (3, 4)), ('joints', (4,)), ('weights', (4,))):
            values = getattr(self, attr)
            if values is None:
                continue
            if len(values) != n:
                raise UserError(f'mesh "{self.name}": {attr} có {len(values)} phần tử, cần {n} (số đỉnh)')
            dim = len(values[0])
            if dim not in dims or any(len(v) != dim for v in values):
                raise UserError(f'mesh "{self.name}": mỗi phần tử {attr} phải có {" hoặc ".join(map(str, dims))} số')
            if attr == 'joints':
                if any((not isinstance(j, int)) or j < 0 or j > 65535 for v in values for j in v):
                    raise UserError(f'mesh "{self.name}": joints phải là số nguyên 0..65535')
            elif any(not math.isfinite(x) for v in values for x in v):
                raise UserError(f'mesh "{self.name}": {attr} có NaN/Inf')
        if (self.joints is None) != (self.weights is None):
            raise UserError(f'mesh "{self.name}": joints và weights phải đi cùng nhau')
        subs = self.subs()
        if not subs:
            raise UserError(f'mesh "{self.name}": không có submesh nào')
        for k, s in enumerate(subs):
            if s.mode not in (POINTS, LINES, LINE_LOOP, LINE_STRIP, TRIANGLES, TRIANGLE_STRIP, TRIANGLE_FAN):
                raise UserError(f'mesh "{self.name}" submesh {k}: mode {s.mode} không hợp lệ')
            if s.mode == TRIANGLES and len(s.indices) % 3:
                raise UserError(f'mesh "{self.name}" submesh {k}: {len(s.indices)} chỉ số, không chia hết cho 3')
            for i in s.indices:
                if not isinstance(i, int) or not 0 <= i < n:
                    raise UserError(f'mesh "{self.name}" submesh {k}: chỉ số {i!r} ngoài 0..{n - 1}')


# ---- quy đổi Unity -> glTF (lật X, docs/06 §5.4) ------------------------------
def check_mirror(axis):
    """Chỉ hỗ trợ lật trục X (quy ước của toàn bộ tool); cùng kiểm tra với core.axes.check_mirror."""
    return axes.check_mirror(axis)


def unity_pos(v):
    """Điểm/vector Unity -> glTF/Cocos (lật X)."""
    return (-v[0], v[1], v[2])


def unity_quat(q):
    """Quaternion Unity (x,y,z,w) -> glTF/Cocos khi lật X."""
    return (q[0], -q[1], -q[2], q[3])


def unity_matrix(m):
    """Ma trận 4x4 (hàng) Unity -> glTF khi lật X: S·M·S với S = diag(-1, 1, 1, 1)."""
    s = (-1, 1, 1, 1)
    return [[m[i][j] * s[i] * s[j] for j in range(4)] for i in range(4)]


def triangulate_quads(indices):
    """MeshTopology.Quads của Unity -> danh sách tam giác (a,b,c),(a,c,d) cùng chiều quay."""
    if len(indices) % 4:
        raise UserError(f'quads: {len(indices)} chỉ số, không chia hết cho 4')
    out = []
    for i in range(0, len(indices), 4):
        a, b, c, d = indices[i:i + 4]
        out += [a, b, c, a, c, d]
    return out


def unity_to_gltf(mesh, mirror='x'):
    """MeshData hệ Unity -> MeshData hệ glTF: lật X cho vị trí/normal/tangent, đảo winding, v -> 1 - v.

    Tangent: (x,y,z,w) -> (-x,y,z,-w) (lật X đổi chiều bitangent; lật V chỉ đổi gốc toạ độ ảnh).
    """
    check_mirror(mirror)
    mesh.validate()
    subs = []
    for s in mesh.subs():
        idx = list(s.indices)
        if s.mode == TRIANGLES:
            flipped = []
            for i in range(0, len(idx), 3):
                flipped += [idx[i], idx[i + 2], idx[i + 1]]
            idx = flipped
        elif s.mode in (TRIANGLE_STRIP, TRIANGLE_FAN):
            raise UserError(f'mesh "{mesh.name}": strip/fan chưa hỗ trợ khi lật trục, hãy đổi sang TRIANGLES')
        subs.append(SubMesh(idx, s.mode, s.material))
    return MeshData(
        name=mesh.name,
        positions=[unity_pos(v) for v in mesh.positions],
        normals=[unity_pos(v) for v in mesh.normals] if mesh.normals else None,
        tangents=[(-t[0], t[1], t[2], -t[3]) for t in mesh.tangents] if mesh.tangents else None,
        uv0=[(t[0], 1.0 - t[1]) for t in mesh.uv0] if mesh.uv0 else None,
        uv1=[(t[0], 1.0 - t[1]) for t in mesh.uv1] if mesh.uv1 else None,
        colors=[tuple(c) for c in mesh.colors] if mesh.colors else None,
        joints=[tuple(j) for j in mesh.joints] if mesh.joints else None,
        weights=[tuple(w) for w in mesh.weights] if mesh.weights else None,
        submeshes=subs,
    )


# ---- writer ---------------------------------------------------------------------------
class Glb:
    """Bộ dựng file .glb: buffer nhị phân + JSON glTF."""

    def __init__(self, generator='unity2cocos'):
        self.bin = bytearray()
        self.gltf = {'asset': {'version': '2.0', 'generator': generator},
                     'scene': 0, 'scenes': [{'nodes': []}], 'nodes': [], 'meshes': [],
                     'materials': [], 'accessors': [], 'bufferViews': [], 'buffers': []}
        self.warnings = []

    def add_view(self, raw, target=None):
        while len(self.bin) % 4:
            self.bin.append(0)
        view = {'buffer': 0, 'byteOffset': len(self.bin), 'byteLength': len(raw)}
        if target:
            view['target'] = target
        self.bin.extend(raw)
        self.gltf['bufferViews'].append(view)
        return len(self.gltf['bufferViews']) - 1

    def add_accessor(self, values, typ, comp=FLOAT, target=ARRAY_BUFFER, minmax=False, normalized=False):
        """Thêm accessor: `values` là list số (SCALAR) hoặc list tuple (VEC*/MAT*, MAT theo cột)."""
        n = TYPE_SIZE[typ]
        if not values:
            raise UserError(f'accessor {typ} rỗng')
        flat = [x for v in values for x in (v if n > 1 else (v,))]
        if len(flat) != n * len(values):
            raise UserError(f'accessor {typ}: mỗi phần tử phải có {n} số')
        raw = struct.pack('<%d%s' % (len(flat), COMP_FMT[comp]), *flat)
        acc = {'bufferView': self.add_view(raw, target), 'componentType': comp, 'count': len(values), 'type': typ}
        if normalized:
            acc['normalized'] = True
        if minmax:
            if n == 1:
                acc['min'], acc['max'] = [min(values)], [max(values)]
            else:
                acc['min'] = [min(v[i] for v in values) for i in range(n)]
                acc['max'] = [max(v[i] for v in values) for i in range(n)]
        self.gltf['accessors'].append(acc)
        return len(self.gltf['accessors']) - 1

    def add_material(self, name, base_color=(1, 1, 1, 1), metallic=0, roughness=1):
        self.gltf['materials'].append({'name': name, 'pbrMetallicRoughness': {
            'baseColorFactor': list(base_color), 'metallicFactor': metallic, 'roughnessFactor': roughness}})
        return len(self.gltf['materials']) - 1

    def add_mesh(self, mesh):
        """Thêm mesh (đã ở hệ glTF), mỗi submesh một primitive. Trả về chỉ số mesh."""
        mesh.validate()
        attrs = {'POSITION': self.add_accessor(list(mesh.positions), 'VEC3', minmax=True)}
        if mesh.normals:
            attrs['NORMAL'] = self.add_accessor(list(mesh.normals), 'VEC3')
        if mesh.tangents:
            attrs['TANGENT'] = self.add_accessor(list(mesh.tangents), 'VEC4')
        if mesh.uv0:
            attrs['TEXCOORD_0'] = self.add_accessor(list(mesh.uv0), 'VEC2')
        if mesh.uv1:
            attrs['TEXCOORD_1'] = self.add_accessor(list(mesh.uv1), 'VEC2')
        if mesh.colors:
            attrs['COLOR_0'] = self.add_accessor(list(mesh.colors), 'VEC4' if len(mesh.colors[0]) == 4 else 'VEC3')
        if mesh.joints:
            attrs['JOINTS_0'] = self.add_accessor(list(mesh.joints), 'VEC4', comp=UNSIGNED_SHORT)
            attrs['WEIGHTS_0'] = self.add_accessor(list(mesh.weights), 'VEC4')
        out = {'name': mesh.name, 'primitives': []}
        for k, s in enumerate(mesh.subs()):
            idx = list(s.indices)
            if not idx:
                # giữ đúng thứ tự slot material: primitive rỗng thay bằng 1 phần tử suy biến
                self.warnings.append(f'mesh "{mesh.name}" submesh {k} rỗng: ghi phần tử suy biến để giữ thứ tự material')
                idx = [0, 0, 0] if s.mode == TRIANGLES else [0]
            big = max(idx) >= 65535
            acc = self.add_accessor(idx, 'SCALAR', UNSIGNED_INT if big else UNSIGNED_SHORT, ELEMENT_ARRAY_BUFFER)
            mat = self.add_material(s.material or '%s_%d' % (mesh.name, len(out['primitives'])))
            prim = {'attributes': attrs, 'indices': acc, 'material': mat}
            if s.mode != TRIANGLES:
                prim['mode'] = s.mode
            out['primitives'].append(prim)
        self.gltf['meshes'].append(out)
        return len(self.gltf['meshes']) - 1

    def add_node(self, name=None, mesh=None, skin=None, translation=None, rotation=None, scale=None,
                 children=None, root=False):
        """Thêm node; root=True thì đưa vào scene. Trả về chỉ số node."""
        node = {}
        if name is not None:
            node['name'] = name
        if mesh is not None:
            node['mesh'] = mesh
        if skin is not None:
            node['skin'] = skin
        if translation is not None:
            node['translation'] = list(translation)
        if rotation is not None:
            node['rotation'] = list(rotation)
        if scale is not None:
            node['scale'] = list(scale)
        if children:
            node['children'] = list(children)
        self.gltf['nodes'].append(node)
        i = len(self.gltf['nodes']) - 1
        if root:
            self.add_root(i)
        return i

    def set_children(self, node, children):
        if children:
            self.gltf['nodes'][node]['children'] = list(children)
        else:
            self.gltf['nodes'][node].pop('children', None)

    def add_root(self, node):
        self.gltf['scenes'][0]['nodes'].append(node)

    def add_mesh_node(self, mesh):
        """add_mesh + một node gốc cùng tên trỏ vào mesh (như unity_mesh_to_glb cũ). Trả về chỉ số node."""
        m = self.add_mesh(mesh)
        return self.add_node(mesh.name, mesh=m, root=True)

    def add_skin(self, joints, inverse_bind_matrices, name=None, skeleton=None):
        """Skin: `joints` là chỉ số node xương; inverse_bind_matrices là list ma trận 4x4 theo hàng (đã ở hệ glTF)."""
        if len(joints) != len(inverse_bind_matrices):
            raise UserError(f'skin: {len(joints)} joint nhưng {len(inverse_bind_matrices)} inverse bind matrix')
        for j in joints:
            if not 0 <= j < len(self.gltf['nodes']):
                raise UserError(f'skin: joint {j} không phải node')
        cols = []
        for m in inverse_bind_matrices:
            if len(m) != 4 or any(len(r) != 4 for r in m):
                raise UserError('skin: inverse bind matrix phải là 4x4')
            cols.append(tuple(m[r][c] for c in range(4) for r in range(4)))
        acc = self.add_accessor(cols, 'MAT4', target=None)
        skin = {}
        if name is not None:
            skin['name'] = name
        skin['joints'] = list(joints)
        skin['inverseBindMatrices'] = acc
        if skeleton is not None:
            skin['skeleton'] = skeleton
        self.gltf.setdefault('skins', []).append(skin)
        return len(self.gltf['skins']) - 1

    def to_bytes(self):
        while len(self.bin) % 4:
            self.bin.append(0)
        if not self.gltf['scenes'][0]['nodes']:
            raise UserError('glb chưa có node gốc nào (add_mesh_node / add_node(root=True))')
        doc = dict(self.gltf)
        doc['buffers'] = [{'byteLength': len(self.bin)}] if self.bin else []
        for key in ('meshes', 'materials', 'accessors', 'bufferViews', 'buffers'):
            if not doc[key]:
                del doc[key]
        js = json.dumps(doc, separators=(',', ':'), allow_nan=False).encode('utf8')
        while len(js) % 4:
            js += b' '
        total = 12 + 8 + len(js) + (8 + len(self.bin) if self.bin else 0)
        out = bytearray(struct.pack('<III', GLB_MAGIC, GLB_VERSION, total))
        out += struct.pack('<II', len(js), CHUNK_JSON) + js
        if self.bin:
            out += struct.pack('<II', len(self.bin), CHUNK_BIN) + bytes(self.bin)
        return bytes(out)

    def write(self, path):
        """Ghi file .glb (tạo thư mục cha). Trả về số byte."""
        data = self.to_bytes()
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(data)
        return len(data)


# ---- đọc lại để kiểm tra ------------------------------------------------------------
def load_glb(data):
    """(json, bin) từ bytes hoặc đường dẫn .glb. Sai cấu trúc -> UserError."""
    if isinstance(data, (str, os.PathLike)):
        with open(data, 'rb') as f:
            data = f.read()
    if len(data) < 20:
        raise UserError('glb quá ngắn')
    magic, version, total = struct.unpack_from('<III', data, 0)
    if magic != GLB_MAGIC or version != GLB_VERSION:
        raise UserError('không phải glb 2.0')
    if total != len(data):
        raise UserError(f'header ghi {total} byte nhưng file có {len(data)} byte')
    jlen, jtype = struct.unpack_from('<II', data, 12)
    if jtype != CHUNK_JSON:
        raise UserError('chunk đầu không phải JSON')
    doc = json.loads(data[20:20 + jlen].decode('utf8'))
    off = 20 + jlen
    binary = b''
    if off < len(data):
        blen, btype = struct.unpack_from('<II', data, off)
        if btype != CHUNK_BIN:
            raise UserError('chunk thứ hai không phải BIN')
        binary = data[off + 8:off + 8 + blen]
    return doc, binary


def read_accessor(doc, binary, index):
    """Giá trị của accessor `index`: list số (SCALAR) hoặc list tuple."""
    acc = doc['accessors'][index]
    view = doc['bufferViews'][acc['bufferView']]
    n = TYPE_SIZE[acc['type']]
    off = view.get('byteOffset', 0) + acc.get('byteOffset', 0)
    flat = struct.unpack_from('<%d%s' % (acc['count'] * n, COMP_FMT[acc['componentType']]), binary, off)
    if n == 1:
        return list(flat)
    return [tuple(flat[k * n:(k + 1) * n]) for k in range(acc['count'])]


def _f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


def validate_glb(data):
    """Danh sách lỗi cấu trúc của glb (rỗng = ổn): header, căn lề, bufferView/accessor trong buffer, chỉ số."""
    problems = []
    raw = data
    if isinstance(data, (str, os.PathLike)):
        with open(data, 'rb') as f:
            raw = f.read()
    try:
        doc, binary = load_glb(raw)
    except UserError as err:
        return [str(err)]
    jlen = struct.unpack_from('<I', raw, 12)[0]
    if jlen % 4:
        problems.append(f'chunk JSON dài {jlen}, không chia hết cho 4')
    if len(binary) % 4:
        problems.append(f'chunk BIN dài {len(binary)}, không chia hết cho 4')
    buffers = doc.get('buffers', [])
    if buffers and buffers[0].get('byteLength', -1) > len(binary):
        problems.append('buffers[0].byteLength lớn hơn chunk BIN')
    for i, v in enumerate(doc.get('bufferViews', [])):
        if v.get('byteOffset', 0) % 4:
            problems.append(f'bufferView {i}: byteOffset {v.get("byteOffset")} không căn 4')
        if v.get('byteOffset', 0) + v['byteLength'] > len(binary):
            problems.append(f'bufferView {i} vượt quá buffer')
    for i, a in enumerate(doc.get('accessors', [])):
        v = doc['bufferViews'][a['bufferView']]
        need = a['count'] * TYPE_SIZE[a['type']] * COMP_SIZE[a['componentType']]
        if a.get('byteOffset', 0) + need > v['byteLength']:
            problems.append(f'accessor {i}: cần {need} byte, bufferView chỉ có {v["byteLength"]}')
            continue
        if 'min' in a or 'max' in a:
            vals = read_accessor(doc, binary, i)
            cols = [vals] if a['type'] == 'SCALAR' else list(zip(*vals))
            is_float = a['componentType'] == FLOAT
            for k, col in enumerate(cols):
                lo, hi = min(col), max(col)
                if 'min' in a and (_f32(a['min'][k]) if is_float else a['min'][k]) > lo:
                    problems.append(f'accessor {i}: min[{k}]={a["min"][k]} lớn hơn giá trị nhỏ nhất {lo}')
                if 'max' in a and (_f32(a['max'][k]) if is_float else a['max'][k]) < hi:
                    problems.append(f'accessor {i}: max[{k}]={a["max"][k]} nhỏ hơn giá trị lớn nhất {hi}')
    for mi, m in enumerate(doc.get('meshes', [])):
        for pi, p in enumerate(m['primitives']):
            count = doc['accessors'][p['attributes']['POSITION']]['count']
            for name, ai in p['attributes'].items():
                if doc['accessors'][ai]['count'] != count:
                    problems.append(f'mesh {mi} prim {pi}: {name} có số phần tử khác POSITION')
            if 'indices' in p:
                a = doc['accessors'][p['indices']]
                if a['componentType'] not in (UNSIGNED_BYTE, UNSIGNED_SHORT, UNSIGNED_INT):
                    problems.append(f'mesh {mi} prim {pi}: kiểu chỉ số {a["componentType"]} không hợp lệ')
                    continue
                idx = read_accessor(doc, binary, p['indices'])
                limit = {UNSIGNED_BYTE: 255, UNSIGNED_SHORT: 65535, UNSIGNED_INT: 4294967295}[a['componentType']]
                if idx and max(idx) >= count:
                    problems.append(f'mesh {mi} prim {pi}: chỉ số {max(idx)} >= số đỉnh {count}')
                if limit in idx:
                    problems.append(f'mesh {mi} prim {pi}: có chỉ số {limit} (giá trị cấm)')
                if p.get('mode', TRIANGLES) == TRIANGLES and len(idx) % 3:
                    problems.append(f'mesh {mi} prim {pi}: số chỉ số không chia hết cho 3')
    for si, s in enumerate(doc.get('skins', [])):
        a = doc['accessors'][s['inverseBindMatrices']]
        if a['type'] != 'MAT4' or a['count'] != len(s['joints']):
            problems.append(f'skin {si}: inverseBindMatrices không khớp số joint')
    for i in doc.get('scenes', [{}])[doc.get('scene', 0)].get('nodes', []):
        if not 0 <= i < len(doc.get('nodes', [])):
            problems.append(f'scene trỏ node {i} không tồn tại')
    return problems
