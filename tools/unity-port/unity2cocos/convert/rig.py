"""Lệnh `rig-glb`: SkinnedMeshRenderer + xương dưới một GameObject của scene/prefab Unity -> .glb có skin.

    u2c.py rig-glb <file.prefab|file.unity> "<GameObject gốc>" --out <file.glb>
    u2c.py rig-glb House.prefab "Bear Anim" --out <dự án Cocos>/assets/8.Models/Meshs/Main/BearRig.glb

- glb biểu diễn không gian local của GameObject gốc (transform của chính gốc không nằm trong glb): node xương
  mang TRS local của Unity đã đổi trục (lật X, docs/06 §5.4), mesh skinned là node con cấp cao nhất.
- Xương lấy từ m_Bones (thứ tự = chỉ số trong BlendIndices và m_BindPose của mesh), thêm các node trung gian
  giữa xương và gốc. Node sắp theo (độ sâu, đường dẫn) như unity_bear cũ: cùng đầu vào ra cùng từng byte.
- Inverse bind matrix = S·m_BindPose·S (S = diag(-1, 1, 1, 1)). Nhiều SkinnedMeshRenderer có bind pose khớp nhau
  dùng chung một skin "Skin-0"; không khớp thì mỗi renderer một skin.
- Không chuyển clip (dùng lệnh `anim`). Mesh trong FBX không đọc được ở đây (Cocos import FBX trực tiếp).
"""
import argparse
import os
import sys

from ..cocos import gltf
from ..core import axes, builtin_shaders, cli, guid_index, unity_tree
from ..core import unity_yaml as uy
from ..core.cli import UserError
from . import mesh_decode, mesh_glb

SKINNED = ('SkinnedMeshRenderer', 137)
STATIC = ('MeshFilter', 33)
BIND_EPS = 1e-4


# ---------------------------------------------------------------- cây Unity

def find_root(tree, spec):
    """Node gốc theo đường dẫn hoặc tên. Không có / nhập nhằng -> UserError.

    Thứ tự: đường dẫn đầy đủ tính từ object gốc của file ('A/B'; object gốc: đường dẫn = tên của nó) khớp chính
    xác trước, rồi mới tới tên ('B') hoặc đuôi đường dẫn ('A/B' khớp 'X/A/B'). '/' ở đầu ('/Coin') chỉ nhận đường
    dẫn đầy đủ: chọn được object gốc khi con của nó trùng tên (prefab từ FBX hay có 'Coin' và 'Coin/Coin').
    """
    raw = str(spec or '').strip()
    anchored = raw.startswith('/')
    spec = raw.strip('/')
    if not spec:
        raise UserError('cần tên GameObject gốc')
    cands = tree.find(path=spec)
    if not cands and not anchored:
        if '/' in spec:
            cands = [n for n in tree.nodes() if n.path().endswith('/' + spec)]
        else:
            cands = tree.find(name=spec)
    spec = raw
    name = os.path.basename(tree.path or '')
    if not cands:
        raise UserError(f'không có GameObject "{spec}" trong {name}')
    if len(cands) > 1:
        paths = ', '.join(f'"{n.path()}"' for n in cands[:5])
        raise UserError(f'"{spec}" khớp {len(cands)} GameObject ({paths}); truyền đường dẫn đầy đủ')
    return cands[0]


def resolve_ref(tree, comp, ref):
    """Node của reference Transform/GameObject {fileID} trong body của `comp` (core: Tree.resolve)."""
    return tree.resolve(comp, ref)


def _rel_path(node, root):
    names = []
    n = node
    while n is not None and n is not root:
        names.append(n.name)
        n = n.parent
    return '/'.join(reversed(names)) if n is root else None


def _same_matrix(a, b):
    return all(abs(a[r][c] - b[r][c]) <= BIND_EPS * max(1.0, abs(a[r][c])) for r in range(4) for c in range(4))


# ---------------------------------------------------------------- dựng rig

class RigMesh:
    """Một SkinnedMeshRenderer dùng được: node, mesh đã giải, node xương (theo m_Bones, None nếu thiếu)."""
    __slots__ = ('node', 'comp', 'mesh', 'bones', 'binds', 'root_bone', 'skin')

    def __init__(self, node, comp, mesh, bones, root_bone):
        self.node, self.comp, self.mesh, self.bones = node, comp, mesh, bones
        self.binds = mesh.bind_poses
        self.root_bone = root_bone
        self.skin = 0


def collect(tree, root, index, project_version=None, tally=None):
    """Các SkinnedMeshRenderer dưới `root` đọc được (RigMesh). Renderer bỏ qua được đếm vào tally."""
    tally = tally if tally is not None else cli.Tally()
    cache = {}
    out = []
    for node, _ in root.walk():
        if node.components_of(*STATIC):
            tally.add('MeshFilter tĩnh dưới gốc không xuất (dùng mesh-glb)', node.path())
        for comp in node.components_of(*SKINNED):
            label = node.path()
            b = comp.body
            ref = b.get('m_Mesh')
            fid, guid = uy.ref_id(ref), uy.ref_guid(ref)
            if not fid:
                tally.add('SkinnedMeshRenderer không có mesh (bỏ)', label)
                continue
            if guid:
                path = index.get(guid) if index is not None else None
                if builtin_shaders.is_builtin_guid(guid):
                    tally.add('SkinnedMeshRenderer dùng mesh built-in (bỏ)', label)
                    continue
                if path is None:
                    tally.add('không tìm thấy mesh theo guid (bỏ)', f'{label}: {guid}')
                    continue
            else:
                path = comp.file.path
            if path.lower().endswith(unity_tree.MODEL_EXTS):
                tally.add('mesh nằm trong model FBX/OBJ: Cocos import model trực tiếp (bỏ)',
                          f'{label}: {os.path.basename(path)}')
                continue
            key = (os.path.normcase(path), fid)
            if key not in cache:
                try:
                    cache[key] = mesh_decode.load_meshes(path, file_id=fid, project_version=project_version,
                                                         tally=tally)[0]
                except UserError as err:
                    cache[key] = err
            mesh = cache[key]
            if isinstance(mesh, UserError):
                tally.add('mesh không đọc được (bỏ renderer)', f'{label}: {mesh}')
                continue
            if not mesh.has_skin:
                tally.add('mesh không có trọng số xương (bỏ renderer; dùng mesh-glb)', f'{label}: {mesh.name}')
                continue
            if mesh.variable_bone_weights:
                tally.add('m_VariableBoneCountWeights (>4 xương/đỉnh) chưa đọc: dùng 4 trọng số của vertex data',
                          mesh.name)
            refs = b.get('m_Bones') or []
            if len(refs) != len(mesh.bind_poses):
                tally.add('số m_Bones khác số m_BindPose của mesh (bỏ renderer)',
                          f'{label}: {len(refs)} xương, {len(mesh.bind_poses)} bind pose')
                continue
            bones = []
            for r in refs:
                bone = resolve_ref(tree, comp, r)
                if bone is not None:
                    if bone is root:
                        raise UserError(f'xương "{bone.path()}" là chính gốc; chọn GameObject cha của nó làm gốc')
                    if _rel_path(bone, root) is None:
                        raise UserError(f'xương "{bone.path()}" của "{label}" nằm ngoài "{root.path()}"; '
                                        f'chọn gốc cao hơn')
                elif uy.ref_id(r):
                    tally.add('xương không tìm thấy trong cây (trọng số của nó bị bỏ)',
                              f'{label}: fileID {uy.ref_id(r)}')
                bones.append(bone)
            if not any(bones):
                tally.add('SkinnedMeshRenderer không có xương nào tìm được (bỏ)', label)
                continue
            root_bone = resolve_ref(tree, comp, b.get('m_RootBone'))
            out.append(RigMesh(node, comp, mesh, bones, root_bone))
    return out


def joint_nodes(root, rig_meshes):
    """Node xương + node trung gian tới gốc, sắp theo (độ sâu, đường dẫn tương đối, thứ tự cây)."""
    order = {id(n): k for k, (n, _) in enumerate(root.walk())}
    picked = {}
    for rm in rig_meshes:
        for bone in rm.bones:
            n = bone
            while n is not None and n is not root:
                picked[id(n)] = n
                n = n.parent
    return sorted(picked.values(), key=lambda n: (_rel_path(n, root).count('/'), _rel_path(n, root), order[id(n)]))


def build(tree, root, index, mirror='x', tangents=False, uv1=False, project_version=None, tally=None, log=None):
    """Glb skinned của `root`. Trả về (Glb, dict thông tin). Không có renderer nào dùng được -> UserError."""
    mirror = axes.check_mirror(mirror)
    tally = tally if tally is not None else cli.Tally()
    log = log or (lambda *a: None)
    rig_meshes = collect(tree, root, index, project_version, tally)
    if not rig_meshes:
        raise UserError(f'không có SkinnedMeshRenderer nào dùng được dưới "{root.path()}"')
    nodes = joint_nodes(root, rig_meshes)
    pos_of = {id(n): k for k, n in enumerate(nodes)}

    # skin: chung khi bind pose của mọi xương dùng chung khớp nhau, không thì mỗi renderer một skin
    binds = {}
    shared = True
    for rm in rig_meshes:
        for bone, m in zip(rm.bones, rm.binds):
            if bone is None:
                continue
            old = binds.get(id(bone))
            if old is not None and not _same_matrix(old, m):
                shared = False
            binds[id(bone)] = m          # bản sau thắng (như unity_bear cũ)
    skins = []                          # list (joints: [node], ibm: [matrix])
    if shared:
        joints = [n for n in nodes if id(n) in binds]
        skins.append((joints, [binds[id(n)] for n in joints]))
    else:
        tally.add('bind pose của xương dùng chung không khớp giữa các renderer: mỗi renderer một skin',
                  ', '.join(rm.node.name for rm in rig_meshes))
        for k, rm in enumerate(rig_meshes):
            own = {}
            for bone, m in zip(rm.bones, rm.binds):
                if bone is not None:
                    own[id(bone)] = m
            joints = [n for n in nodes if id(n) in own]
            skins.append((joints, [own[id(n)] for n in joints]))
            rm.skin = k

    g = gltf.Glb(generator=mesh_glb.GENERATOR)
    for n in nodes:
        children = [pos_of[id(c)] for c in nodes if c.parent is n]
        g.add_node(n.name, translation=gltf.unity_pos(n.pos), rotation=gltf.unity_quat(n.rot), scale=list(n.scale),
                   children=children, root=n.parent is root)
    info = {'joints': [_rel_path(n, root) for n in nodes], 'meshes': [], 'skins': len(skins)}
    for rm in rig_meshes:
        joints, _ = skins[rm.skin]
        slot = {id(n): k for k, n in enumerate(joints)}
        remap = [slot.get(id(b)) if b is not None else None for b in rm.bones]
        fallback = slot.get(id(rm.root_bone)) if rm.root_bone is not None else None
        if fallback is None:
            fallback = next(r for r in remap if r is not None)
        jnt, wgt = _skin_weights(rm, remap, fallback, tally)
        data, notes = rm.mesh.to_mesh_data(tangents=tangents, uv1=uv1, tally=tally)
        mesh_glb.mesh_report_notes(tally, rm.mesh, notes)
        data.joints, data.weights = jnt, wgt
        m = g.add_mesh(gltf.unity_to_gltf(data, mirror))
        g.add_node(rm.node.name, mesh=m, skin=rm.skin, root=True)
        used = sorted({j for v, w in zip(jnt, wgt) for j, x in zip(v, w) if x > 0})
        info['meshes'].append((rm.node.name, rm.mesh.name, rm.mesh.vertex_count, [joints[j].name for j in used]))
        state = '' if rm.node.active_in_hierarchy() and rm.comp.enabled else ' (đang tắt)'
        log(f'  {rm.node.name}{state}: mesh {rm.mesh.name}, {rm.mesh.vertex_count} đỉnh, '
            f'xương {[rm.bones[i].name if rm.bones[i] is not None else None for i in range(len(rm.bones))]}')
    for k, (joints, ibms) in enumerate(skins):
        top = [pos_of[id(n)] for n in nodes if n.parent is root]
        g.add_skin([pos_of[id(n)] for n in joints], [gltf.unity_matrix(m) for m in ibms], name=f'Skin-{k}',
                   skeleton=top[0] if len(top) == 1 else None)
    return g, info


def _skin_weights(rm, remap, fallback, tally):
    """JOINTS_0/WEIGHTS_0: bỏ trọng số <= 0 và xương thiếu, chuẩn hoá tổng = 1, đệm đủ 4 (như unity_bear cũ)."""
    jnt, wgt = [], []
    label = rm.node.name
    dropped = empty = 0
    for w, idx in zip(rm.mesh.weights, rm.mesh.bone_indices):
        pairs = []
        for wi, ii in zip(w, idx):
            if wi <= 0:
                continue
            j = remap[ii] if 0 <= ii < len(remap) else None
            if j is None:
                dropped += 1
                continue
            pairs.append((wi, j))
        if not pairs:
            empty += 1
            pairs = [(1.0, fallback)]
        total = sum(wi for wi, _ in pairs) or 1.0
        pairs = (pairs + [(0.0, 0)] * 4)[:4]
        jnt.append(tuple(j for _, j in pairs))
        wgt.append(tuple(wi / total for wi, _ in pairs))
    if dropped:
        tally.add('trọng số trỏ vào xương thiếu / ngoài m_Bones (bỏ)', label, dropped)
    if empty:
        tally.add('đỉnh không còn trọng số nào: gắn vào xương gốc của renderer', label, empty)
    return jnt, wgt


# ---------------------------------------------------------------- lệnh

def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py rig-glb',
        description='SkinnedMeshRenderer + xương dưới một GameObject của scene/prefab Unity -> .glb có skin '
                    '(lật X theo docs/06 §5.4, IBM = S·m_BindPose·S). Không chuyển clip: dùng lệnh anim.',
        epilog='Ví dụ: u2c.py rig-glb <House.prefab> "Bear Anim" --out <dự án>/assets/8.Models/Meshs/Main/BearRig.glb')
    parser.add_argument('source', metavar='scene|prefab', help='file .unity hoặc .prefab (YAML)')
    parser.add_argument('root', metavar='gốc',
                        help='đường dẫn ("A/B") hoặc tên GameObject chứa renderer và xương; đường dẫn đầy đủ khớp '
                             'trước (object gốc "A" thắng con trùng tên "A/A"), "/A" chỉ nhận đường dẫn đầy đủ')
    parser.add_argument('--out', required=True, help='file .glb cần ghi')
    parser.add_argument('--project', help='dự án Cocos (thư mục có assets/): ghi .meta; mặc định tự tìm từ --out')
    parser.add_argument('--mirror', default='x', help='trục lật Unity -> Cocos; chỉ hỗ trợ x (docs/06 §5.4)')
    parser.add_argument('--tangents', action='store_true', help='xuất cả TANGENT (mặc định bỏ)')
    parser.add_argument('--uv1', action='store_true', help='xuất cả UV1 / TEXCOORD_1')
    parser.add_argument('--unity-version', metavar='X.Y', help='Unity version của nguồn cho mesh rất cũ (vd 5.6)')
    args = parser.parse_args(argv)

    mirror = axes.check_mirror(args.mirror)
    source = cli.existing_path(args.source, 'scene/prefab')
    if os.path.isdir(source) or os.path.splitext(source)[1].lower() not in ('.unity', '.prefab'):
        raise UserError(f'cần file .unity hoặc .prefab: {args.source}')
    if not args.out.lower().endswith('.glb'):
        raise UserError(f'--out phải là file .glb: {args.out}')
    version = mesh_decode.parse_version(args.unity_version) if args.unity_version else None
    project = mesh_glb.mesh_project(args.out, args.project)

    tally = cli.Tally()
    index = guid_index.load(source)
    tree_tally = cli.Tally()
    tree = unity_tree.load_tree(source, index, tally=tree_tally)
    root = find_root(tree, args.root)
    g, info = build(tree, root, index, mirror, args.tangents, args.uv1, version, tally, log=print)
    size = g.write(args.out)
    problems = gltf.validate_glb(args.out)
    if problems:
        raise UserError(f'glb ghi ra không hợp lệ: {"; ".join(problems[:3])}')
    print(f'xương ({len(info["joints"])}): {", ".join(info["joints"])}')
    line = (f'đã ghi {mesh_glb.mesh_show(args.out, project.root if project else None)} ({size // 1024} KB, '
            f'{len(info["meshes"])} mesh, {info["skins"]} skin)')
    if project is not None:
        line += ', ' + mesh_glb.mesh_write_meta(project, args.out)
    print(line)
    sys.stdout.flush()
    tree_tally.report(title=f'Cảnh báo khi dựng cây {os.path.basename(source)}')
    tally.report()
    return 0
