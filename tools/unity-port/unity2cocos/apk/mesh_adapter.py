"""Mesh UnityPy -> cocos.gltf.MeshData (hệ trục Unity; ghi glb thì qua gltf.unity_to_gltf: lật X, đảo winding, lật V).

- Mỗi submesh Unity là một SubMesh (một primitive glTF), giữ đúng thứ tự slot material (writer cũ gen_gym gộp tất
  cả vào một primitive).
- Chỉ số tuyệt đối: firstByte / (2 hoặc 4) theo định dạng chỉ số 16/32 bit, cộng baseVertex.
- Topology: Triangles giữ nguyên; Quads -> tam giác; TriangleStrip (Unity cũ) -> tam giác, bỏ tam giác suy biến;
  Lines / LineStrip / Points -> mode glTF tương ứng.
- Kênh đỉnh dạng số nguyên chuẩn hoá (UNorm8/SNorm8/UNorm16/SNorm16, vd màu Color32) UnityPy trả về số nguyên thô
  (0..255): chia lại theo định dạng của kênh (UNorm8 /255, SNorm8 /127 kẹp [-1, 1]...), đúng như GPU đọc.
- Mesh gốc rỗng (0 đỉnh hoặc 0 submesh) -> EmptyMesh: lệnh gọi đếm "bỏ qua", không tính là lỗi.
- Skin (bind pose / bone index / bone weight), blend shape và UV2..UV7 không xuất (mesh tĩnh, glb chỉ có UV0, UV1);
  có thì đếm vào Tally. Rig dùng lệnh rig-glb.
"""
from ..cocos import gltf
from ..core.cli import UserError

TRIANGLES, STRIP, QUADS, LINES, LINE_STRIP, POINTS = 0, 1, 2, 3, 4, 5
TOPOLOGY_NAMES = {TRIANGLES: 'Triangles', STRIP: 'TriangleStrip', QUADS: 'Quads', LINES: 'Lines',
                  LINE_STRIP: 'LineStrip', POINTS: 'Points'}
# định dạng kênh đỉnh số nguyên chuẩn hoá -> (số chia, có dấu)
NORMALIZED = {'unorm8': (255.0, False), 'snorm8': (127.0, True), 'unorm16': (65535.0, False),
              'snorm16': (32767.0, True)}
# m_Channels[i].format -> loại chuẩn hoá, theo enum của từng đời Unity (cùng ngưỡng với UnityPy.get_channel_dtype).
# < 2017 VertexChannelFormat: 0 Float, 1 Float16, 2 Color (UNorm8), 3 Byte (UInt8, không chuẩn hoá), 4 UInt32.
_FORMATS_5 = {2: 'unorm8'}
# 2017-2018 VertexFormat2017: 0 Float, 1 Float16, 2 Color, 3 UNorm8, 4 SNorm8, 5 UNorm16, 6 SNorm16, 7+ số nguyên.
_FORMATS_2017 = {2: 'unorm8', 3: 'unorm8', 4: 'snorm8', 5: 'unorm16', 6: 'snorm16'}
# 2019+ VertexFormat: 0 Float, 1 Float16, 2 UNorm8, 3 SNorm8, 4 UNorm16, 5 SNorm16, 6+ số nguyên.
_FORMATS_2019 = {2: 'unorm8', 3: 'snorm8', 4: 'unorm16', 5: 'snorm16'}
# thuộc tính MeshData / tên trường của MeshHandler (UnityPy)
HANDLER_FIELDS = {'positions': 'm_Vertices', 'normals': 'm_Normals', 'tangents': 'm_Tangents', 'colors': 'm_Colors',
                  **{f'uv{i}': f'm_UV{i}' for i in range(8)}}


class EmptyMesh(Exception):
    """Mesh gốc không có đỉnh hoặc không có submesh (vd mesh của prefab Spine): bỏ qua, không phải lỗi giải mã."""


def first_index(first_byte, use16):
    """Vị trí phần tử đầu của submesh trong index buffer (firstByte tính theo byte)."""
    size = 2 if use16 else 4
    if first_byte % size:
        raise UserError(f'firstByte {first_byte} không chia hết cho {size}')
    return first_byte // size


def strip_to_triangles(idx):
    """Triangle strip -> list tam giác (đảo chiều tam giác lẻ, bỏ tam giác suy biến), như UnityPy."""
    out = []
    for i in range(len(idx) - 2):
        a, b, c = idx[i:i + 3]
        if a == b or a == c or b == c:
            continue
        out += [b, a, c] if i & 1 else [a, b, c]
    return out


def _tuples(values, dims, name, fill=None):
    """List vector -> list tuple đúng `dims` thành phần (cắt bớt; thiếu thì bù `fill`, không có fill -> lỗi)."""
    if not values:
        return None
    out = []
    for v in values:
        t = tuple(float(x) for x in v)
        if len(t) < dims:
            if fill is None:
                raise UserError(f'{name}: phần tử có {len(t)} số, cần {dims}')
            t = t + tuple(fill[len(t):dims])
        out.append(t[:dims])
    return out


def build_meshdata(name, positions, indices, submeshes, normals=None, tangents=None, uv0=None, uv1=None,
                   colors=None, tally=None):
    """Dữ liệu mesh Unity -> gltf.MeshData (vẫn hệ trục Unity).

    indices: index buffer đã giải (list int). submeshes: list (first_index, index_count, topology, base_vertex)
    với first_index tính theo phần tử (xem first_index()). Topology Unity: 0 Triangles, 1 TriangleStrip, 2 Quads,
    3 Lines, 4 LineStrip, 5 Points.
    """
    subs = []
    n_idx = len(indices or [])
    for k, (first, count, topology, base) in enumerate(submeshes):
        if first < 0 or count < 0 or first + count > n_idx:
            raise UserError(f'mesh "{name}" submesh {k}: đoạn chỉ số [{first}, {first + count}) ngoài index buffer '
                            f'({n_idx} phần tử)')
        idx = [int(i) + int(base or 0) for i in indices[first:first + count]]
        topology = int(topology or 0)
        if topology == TRIANGLES:
            mode = gltf.TRIANGLES
        elif topology == QUADS:
            idx, mode = gltf.triangulate_quads(idx), gltf.TRIANGLES
        elif topology == STRIP:
            idx, mode = strip_to_triangles(idx), gltf.TRIANGLES
        elif topology == LINES:
            mode = gltf.LINES
        elif topology == LINE_STRIP:
            mode = gltf.LINE_STRIP
        elif topology == POINTS:
            mode = gltf.POINTS
        else:
            raise UserError(f'mesh "{name}" submesh {k}: topology {topology} không biết')
        if topology not in (TRIANGLES,) and tally is not None:
            tally.add(f'submesh topology {TOPOLOGY_NAMES[topology]} (đã đổi/giữ mode glTF)', f'{name}#{k}')
        subs.append(gltf.SubMesh(idx, mode))
    mesh = gltf.MeshData(
        name=name,
        positions=_tuples(positions, 3, 'positions'),
        normals=_tuples(normals, 3, 'normals'),
        tangents=_tuples(tangents, 4, 'tangents', fill=(0.0, 0.0, 0.0, 1.0)),
        uv0=_tuples(uv0, 2, 'uv0'),
        uv1=_tuples(uv1, 2, 'uv1'),
        colors=_tuples(colors, 4, 'colors', fill=(0.0, 0.0, 0.0, 1.0)),
        submeshes=subs,
    )
    mesh.validate()
    return mesh


def channel_attributes(version):
    """Chỉ số kênh trong m_VertexData.m_Channels -> thuộc tính MeshData (như UnityPy.assign_channel_vertex_data)."""
    major = int(version[0])
    if major >= 2018:
        out = {0: 'positions', 1: 'normals', 2: 'tangents', 3: 'colors'}
        out.update({4 + i: f'uv{i}' for i in range(8)})
        return out
    out = {0: 'positions', 1: 'normals', 2: 'colors', 3: 'uv0', 4: 'uv1', 6: 'uv3', 7: 'tangents'}
    out[5] = 'uv2' if major >= 5 else 'tangents'
    return out


def format_kind(version, fmt):
    """m_Channels[i].format -> 'unorm8' | 'snorm8' | 'unorm16' | 'snorm16' | None (float hoặc số nguyên thường)."""
    major = int(version[0])
    table = _FORMATS_5 if major < 2017 else _FORMATS_2017 if major < 2019 else _FORMATS_2019
    return table.get(int(fmt or 0))


def channel_kinds(version, channels):
    """{thuộc tính: loại chuẩn hoá} của các kênh số nguyên chuẩn hoá. channels None (Unity < 4: kênh suy từ stream,
    chỉ màu là byte) -> {'colors': 'unorm8'}."""
    if channels is None:
        return {'colors': 'unorm8'}
    attrs = channel_attributes(version)
    out = {}
    for i, ch in enumerate(channels):
        dim = int(getattr(ch, 'dimension', 0) or 0) & 0xF
        name = attrs.get(i)
        kind = format_kind(version, getattr(ch, 'format', 0))
        if dim and name and kind:
            out[name] = kind
    return out


def normalize_values(values, kind):
    """Giá trị kênh số nguyên thô (UnityPy chưa chia) -> float theo định dạng chuẩn hoá. Dữ liệu đã là float (giải
    từ m_CompressedMesh, hoặc kênh Float/Float16) giữ nguyên, để không chia hai lần."""
    if not values or kind not in NORMALIZED:
        return values
    first = values[0]
    sample = first[0] if isinstance(first, (list, tuple)) and len(first) else first
    if isinstance(sample, bool) or not isinstance(sample, int):
        return values
    div, signed = NORMALIZED[kind]
    lo = -1.0 if signed else 0.0
    return [tuple(max(lo, min(1.0, x / div)) for x in v) for v in values]


def source_vertex_count(mesh):
    """Số đỉnh khai báo trong mesh gốc: m_VertexData.m_VertexCount, rồi m_CompressedMesh, rồi m_Vertices (rất cũ)."""
    vd = getattr(mesh, 'm_VertexData', None)
    n = int(getattr(vd, 'm_VertexCount', 0) or 0) if vd is not None else 0
    if n:
        return n
    cm = getattr(mesh, 'm_CompressedMesh', None)
    items = getattr(getattr(cm, 'm_Vertices', None), 'm_NumItems', 0) if cm is not None else 0
    n = int(items or 0) // 3
    if n:
        return n
    return len(getattr(mesh, 'm_Vertices', None) or [])


def empty_reason(mesh):
    """Lý do mesh gốc rỗng ('0 submesh' / '0 đỉnh') hoặc None."""
    if not (getattr(mesh, 'm_SubMeshes', None) or []):
        return '0 submesh'
    if not source_vertex_count(mesh):
        return '0 đỉnh'
    return None


def has_skin(mesh, handler=None):
    """Mesh có skin: bind pose / hash tên xương (cùng tiêu chí apk-inventory), hoặc kênh bone index / weight khác 0.
    Skin cứng (mỗi đỉnh một xương) không có kênh bone weight nhưng vẫn có bind pose và bone index."""
    if getattr(mesh, 'm_BindPose', None) or getattr(mesh, 'm_BoneNameHashes', None):
        return True
    for field in ('m_BoneWeights', 'm_BoneIndices'):
        data = getattr(handler, field, None) if handler is not None else None
        if data and any(any(v) for v in data):
            return True
    return False


def from_handler(mesh, h, name, tally=None):
    """Mesh UnityPy đã đọc + MeshHandler đã process() -> MeshData hệ Unity (kênh số nguyên đã chuẩn hoá)."""
    if not h.m_Vertices:
        raise UserError(f'mesh "{name}": không giải được đỉnh nào (dữ liệu stream thiếu?)')
    vd = getattr(mesh, 'm_VertexData', None)
    kinds = channel_kinds(h.version, getattr(vd, 'm_Channels', None) if vd is not None else None)
    attr = {a: normalize_values(getattr(h, field, None), kinds.get(a)) for a, field in HANDLER_FIELDS.items()}
    use16 = bool(h.m_Use16BitIndices)
    subs = [(first_index(int(sm.firstByte), use16), int(sm.indexCount), int(sm.topology or 0),
             int(getattr(sm, 'baseVertex', 0) or 0)) for sm in (mesh.m_SubMeshes or [])]
    if tally is not None:
        if has_skin(mesh, h):
            tally.add('mesh có skin: xuất tĩnh, bỏ bone weight (rig dùng rig-glb)', name)
        shapes = getattr(getattr(mesh, 'm_Shapes', None), 'shapes', None)
        if shapes:
            tally.add('mesh có blend shape: bỏ qua blend shape', name)
        extra = [f'UV{i}' for i in range(2, 8) if attr[f'uv{i}']]
        if extra:
            tally.add('mesh có UV2..UV7: bỏ (glb chỉ ghi UV0, UV1)', f'{name} ({", ".join(extra)})')
    return build_meshdata(name, attr['positions'], list(h.m_IndexBuffer or []), subs, normals=attr['normals'],
                          tangents=attr['tangents'], uv0=attr['uv0'], uv1=attr['uv1'], colors=attr['colors'],
                          tally=tally)


def from_unitypy(mesh_obj, tally=None, name=None):
    """ObjectReader Mesh của UnityPy -> MeshData hệ Unity. Mesh gốc rỗng -> EmptyMesh (lệnh gọi đếm "bỏ qua");
    lỗi giải mã -> exception khác (lệnh gọi đếm là lỗi)."""
    mesh = mesh_obj.read()
    name = name or mesh.m_Name or f'mesh_{mesh_obj.path_id}'
    reason = empty_reason(mesh)
    if reason:
        raise EmptyMesh(f'mesh "{name}": {reason}')
    from UnityPy.helpers.MeshHelper import MeshHandler
    h = MeshHandler(mesh)
    h.process()
    return from_handler(mesh, h, name, tally)


def write_glb(meshdata, path, material_names=None, mirror='x'):
    """MeshData hệ Unity -> file .glb (lật trục §5.4). material_names: tên theo slot submesh. Trả về (byte, cảnh báo)."""
    out = gltf.unity_to_gltf(meshdata, mirror)
    if material_names:
        for k, s in enumerate(out.submeshes):
            if k < len(material_names) and material_names[k]:
                s.material = material_names[k]
    g = gltf.Glb()
    g.add_mesh_node(out)
    size = g.write(path)
    return size, list(g.warnings)
