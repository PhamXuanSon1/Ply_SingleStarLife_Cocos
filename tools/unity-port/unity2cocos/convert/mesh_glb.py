"""Lệnh `mesh-glb`: Mesh .asset (YAML của project Unity hoặc export AssetRipper) -> .glb cho Cocos.

    u2c.py mesh-glb <mesh.asset> [<mesh.asset> ...] --out <file.glb>     # gộp: mỗi mesh một node
    u2c.py mesh-glb <thư mục Mesh> --out <thư mục>                        # mỗi file mesh một <tên file>.glb
    u2c.py mesh-glb Cube.asset --out <dự án Cocos>/assets/8.Models/Meshs/Main/Cube.glb   # ghi kèm .meta

- Giải mã bằng convert.mesh_decode (m_VertexData, m_CompressedMesh, chỉ số 16/32 bit, topology).
- Đổi trục bằng cocos.gltf.unity_to_gltf: lật X (docs/06 §5.4), đảo winding, v -> 1 - v. Chỉ hỗ trợ lật X.
- Mỗi submesh một primitive (đúng thứ tự slot material); lines/points không xuất nhưng vẫn giữ chỗ.
- Mặc định xuất POSITION, NORMAL, TEXCOORD_0, COLOR_0 (như unity_mesh_to_glb cũ: cùng đầu vào ra cùng từng
  byte); --tangents / --uv1 thêm TANGENT / TEXCOORD_1. Kênh không xuất được đếm vào tổng kết.
- --out nằm trong assets/ của dự án Cocos thì ghi .meta (gộp với meta cũ, giữ uuid).
"""
import argparse
import os
import re
import sys

from ..cocos import cocos_assets, gltf
from ..core import axes, cli
from ..core.cli import UserError
from . import mesh_decode

# Giữ chuỗi generator của tool cũ: glb sinh lại trùng từng byte với file đã commit ở các dự án đã port.
GENERATOR = 'unity_mesh_to_glb'
_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


# ---------------------------------------------------------------- helper dùng chung (rig-glb dùng lại)

def mesh_safe_name(name, fallback='mesh'):
    """Tên file an toàn trên mọi hệ điều hành (giữ dấu cách, bỏ ký tự cấm)."""
    out = _BAD_CHARS.sub('_', str(name or '')).strip().rstrip('.')
    return out or fallback


def mesh_unique_name(base, taken, tally=None, key='trùng tên (thêm hậu tố _n)'):
    """Tên chưa dùng (không phân biệt hoa thường) trong `taken`: base, base_2, base_3... rồi thêm vào `taken`."""
    name, n = base, 1
    while name.lower() in taken:
        n += 1
        name = f'{base}_{n}'
    if n > 1 and tally is not None:
        tally.add(key, base)
    taken.add(name.lower())
    return name


def mesh_inside(path, folder):
    """True nếu `path` nằm trong `folder` (core: cocos_assets.is_inside)."""
    return cocos_assets.is_inside(path, folder)


def mesh_show(path, root=None):
    """Đường dẫn để in: tương đối với `root` (hoặc thư mục hiện tại) nếu nằm trong đó, không thì tuyệt đối."""
    for base in ((root,) if root else ()) + (os.getcwd(),):
        if base and mesh_inside(path, base):
            return os.path.relpath(os.path.abspath(path), os.path.abspath(base)).replace('\\', '/')
    return os.path.abspath(path).replace('\\', '/')


def mesh_project(out_path, project=None):
    """AssetDB khi `out_path` nằm trong assets/ của dự án Cocos, không thì None.

    project: thư mục dự án đã chỉ định (--project): file ra phải nằm trong assets/ của nó, không thì UserError.
    """
    if project:
        db = cocos_assets.AssetDB(project)
        if not mesh_inside(out_path, db.assets):
            raise UserError(f'--out không nằm trong {mesh_show(db.assets)} của dự án --project')
        return db
    try:
        root = cocos_assets.find_project_root(os.path.dirname(os.path.abspath(out_path)))
    except UserError:
        return None
    db = cocos_assets.AssetDB(root)
    return db if mesh_inside(out_path, db.assets) else None


META_ACTION = {'created': 'mới', 'updated': 'cập nhật', 'unchanged': 'không đổi', 'overwritten': 'ghi đè'}


def meta_action(action):
    """Nhãn tiếng Việt của MetaWrite.action để in (mesh-glb, rig-glb, sprites; cùng chữ với anim/animgraph)."""
    return META_ACTION.get(action, str(action))


def mesh_write_meta(db, path):
    """Ghi meta model (.glb) cho file vừa ghi (gộp với meta cũ); trả về dòng mô tả để in."""
    res = db.write_model_meta(db.rel(path))
    return f'meta {meta_action(res.action)} (uuid {res.uuid})'


def mesh_report_notes(tally, mesh, notes):
    """Đếm các phần của mesh không xuất vào glb."""
    for note in notes:
        if note == 'tangent':
            tally.add('tangent không xuất (thêm --tangents nếu shader dùng normal map)', mesh.name)
        elif note == 'uv1':
            tally.add('UV1 không xuất (thêm --uv1 nếu cần lightmap)', mesh.name)
        else:
            tally.add('kênh UV2..UV7 không xuất', f'{mesh.name}: {note}')
    if mesh.blend_shapes:
        tally.add('blend shape không xuất', f'{mesh.name}: {mesh.blend_shapes}')


def gltf_bounds(md):
    lo = [min(v[i] for v in md.positions) for i in range(3)]
    hi = [max(v[i] for v in md.positions) for i in range(3)]
    return [round(v, 3) for v in lo], [round(v, 3) for v in hi]


# ---------------------------------------------------------------- lệnh

def _collect_inputs(paths, tally):
    """File .asset đầu vào; thư mục -> mọi .asset (đệ quy) có document Mesh trong 4 KB đầu file."""
    out = []
    for p in paths:
        if not os.path.exists(p):
            raise UserError(f'không tìm thấy: {p}')
        if os.path.isdir(p):
            found = 0
            for dirpath, dirs, files in os.walk(p):
                dirs.sort()
                for fn in sorted(files):
                    if not fn.lower().endswith('.asset'):
                        continue
                    fp = os.path.join(dirpath, fn)
                    with open(fp, 'rb') as fh:
                        head = fh.read(4096)
                    if b'--- !u!43 ' in head:
                        out.append(fp)
                        found += 1
            if not found:
                tally.add('thư mục không có Mesh .asset nào', p)
        else:
            out.append(p)
    return out


def convert(inputs, out, single, mirror='x', tangents=False, uv1=False, project_version=None, project=None,
            tally=None, log=None):
    """Chuyển các file mesh -> glb. Trả về list (đường dẫn glb, số mesh). Không ra được gì -> list rỗng."""
    tally = tally if tally is not None else cli.Tally()
    log = log or (lambda *a: print(*a))
    meshes = []                 # (MeshAsset, tên file ra khi --out là thư mục)
    for path in inputs:
        try:
            found = mesh_decode.load_meshes(path, project_version=project_version, tally=tally)
        except UserError as err:
            if len(inputs) == 1:
                raise
            tally.add('file mesh không đọc được (bỏ)', f'{os.path.basename(path)}: {err}')
            continue
        # một mesh mỗi file: đặt theo tên file (AssetRipper đặt BG_Detail_0.asset khi m_Name trùng)
        for asset in found:
            meshes.append((asset, os.path.splitext(os.path.basename(path))[0] if len(found) == 1 else asset.name))
    if not meshes:
        return []

    def build(asset):
        data, notes = asset.to_mesh_data(tangents=tangents, uv1=uv1, tally=tally)
        mesh_report_notes(tally, asset, notes)
        if asset.has_skin:
            tally.add('mesh có skin: xuất tư thế bind, không có xương (dùng rig-glb)', asset.name)
        return gltf.unity_to_gltf(data, mirror)

    result = []

    def emit(path, g, count):
        size = g.write(path)
        problems = gltf.validate_glb(path)
        if problems:
            raise UserError(f'glb ghi ra không hợp lệ ({path}): {"; ".join(problems[:3])}')
        line = f'đã ghi {mesh_show(path, project.root if project else None)} ({size // 1024} KB, {count} mesh)'
        if project is not None:
            line += ', ' + mesh_write_meta(project, path)
        log(line)
        result.append((path, count))

    if single:
        g = gltf.Glb(generator=GENERATOR)
        count = 0
        for asset, _ in meshes:
            try:
                md = build(asset)
            except UserError as err:
                tally.add('mesh bỏ qua', f'{asset.name}: {err}')
                continue
            g.add_mesh_node(md)
            count += 1
            _log_mesh(log, asset, md)
        if count:
            emit(out, g, count)
    else:
        taken = set()
        for asset, file_name in meshes:
            try:
                md = build(asset)
            except UserError as err:
                tally.add('mesh bỏ qua', f'{asset.name}: {err}')
                continue
            base = mesh_unique_name(mesh_safe_name(file_name), taken, tally, 'trùng tên file (thêm hậu tố _n)')
            g = gltf.Glb(generator=GENERATOR)
            g.add_mesh_node(md)
            _log_mesh(log, asset, md)
            emit(os.path.join(out, base + '.glb'), g, 1)
    return result


def _log_mesh(log, asset, md):
    lo, hi = gltf_bounds(md)
    tris = sum(len(s.indices) // 3 for s in md.subs())
    extra = ' (nén)' if asset.compressed else ''
    log(f'  {asset.name}: {md.vertex_count} đỉnh, {tris} tam giác, {len(md.subs())} submesh{extra}, '
        f'bounds {lo}..{hi}')


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py mesh-glb',
        description='Mesh .asset (YAML Unity, cả export AssetRipper và m_CompressedMesh) -> .glb cho Cocos: '
                    'lật X (docs/06 §5.4), đảo winding, lật V; mỗi submesh một primitive.',
        epilog='Ví dụ: u2c.py mesh-glb <Mesh/Bear.asset> <Mesh/Ear.asset> --out <dự án>/assets/8.Models/Bear.glb | '
               'u2c.py mesh-glb <thư mục Mesh> --out <thư mục ra>')
    parser.add_argument('inputs', nargs='+', metavar='mesh.asset',
                        help='file Mesh .asset (YAML) hoặc thư mục chứa chúng')
    parser.add_argument('--out', required=True,
                        help='file .glb (gộp mọi mesh, mỗi mesh một node) hoặc thư mục (mỗi file mesh một '
                             '<tên file>.glb)')
    parser.add_argument('--project', help='dự án Cocos (thư mục có assets/): ghi .meta; mặc định tự tìm từ --out')
    parser.add_argument('--mirror', default='x', help='trục lật Unity -> Cocos; chỉ hỗ trợ x (docs/06 §5.4)')
    parser.add_argument('--tangents', action='store_true',
                        help='xuất cả TANGENT (mặc định bỏ: playable ít dùng normal map, glb nhỏ hơn)')
    parser.add_argument('--uv1', action='store_true', help='xuất cả UV1 / TEXCOORD_1 (lightmap)')
    parser.add_argument('--unity-version', metavar='X.Y',
                        help='Unity version của nguồn (vd 5.6, 2017.4) cho mesh rất cũ khi không có '
                             'ProjectSettings/ProjectVersion.txt')
    args = parser.parse_args(argv)

    mirror = axes.check_mirror(args.mirror)
    version = mesh_decode.parse_version(args.unity_version) if args.unity_version else None
    tally = cli.Tally()
    inputs = _collect_inputs(args.inputs, tally)
    out = args.out
    single = out.lower().endswith('.glb') and not os.path.isdir(out)
    if not single and os.path.isfile(out):
        raise UserError(f'--out là file nhưng không phải .glb: {out}')
    project = mesh_project(out if single else os.path.join(out, 'x.glb'), args.project)
    # thư mục --out do Glb.write tạo khi có glb để ghi: không xuất được gì thì không để lại thư mục rỗng
    result = convert(inputs, out, single, mirror, args.tangents, args.uv1, version, project, tally)
    sys.stdout.flush()
    tally.report()
    if not result:
        print('Lỗi: không xuất được mesh nào.', file=sys.stderr)
        return 1
    return 0
