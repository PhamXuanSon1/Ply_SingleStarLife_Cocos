"""Phần dùng chung của lệnh `anim` và `animgraph`: dựng mảng JSON kiểu Cocos, ghi file và .meta với uuid ổn định.

Cocos lưu asset dạng mảng object; object tham chiếu nhau bằng {"__id__": n}. Ở đây dựng cây Python:
`Obj` (dict) là object riêng trong mảng, dict thường là giá trị nhúng tại chỗ (cc.Quat, cc.animation.TrackBinding,
cc.RealKeyframeValue...). `flatten` đánh số theo thứ tự duyệt sâu trước như serializer của editor, một Obj
được tham chiếu nhiều lần (state làm from/to của transition) chỉ ghi một lần.
"""
import os

from ..cocos import cocos_assets, jsonio
from ..core.cli import UserError


class Obj(dict):
    """Object Cocos ghi thành phần tử riêng của mảng (tham chiếu bằng {"__id__": n})."""

    def __init__(self, type_name, **fields):
        super().__init__()
        self['__type__'] = type_name
        self.update(fields)

    __hash__ = object.__hash__          # so theo danh tính, không theo nội dung

    def __eq__(self, other):
        return self is other


def flatten(root):
    """Cây Obj -> list JSON của Cocos (root ở chỉ số 0)."""
    out = []
    ids = {}

    def visit(v):
        if isinstance(v, Obj):
            key = id(v)
            if key in ids:
                return {'__id__': ids[key]}
            idx = len(out)
            ids[key] = idx
            out.append(None)
            out[idx] = {k: visit(x) for k, x in v.items()}
            return {'__id__': idx}
        if isinstance(v, dict):
            return {k: visit(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return [visit(x) for x in v]
        return v

    visit(root)
    return out


def find_project(start, explicit=None):
    """AssetDB của dự án Cocos: `explicit` (--project) hoặc đi lên từ `start`; không thấy -> None."""
    if explicit:
        return cocos_assets.AssetDB(explicit)
    try:
        return cocos_assets.AssetDB.find(start)
    except UserError:
        return None


def display(path, db=None):
    """Đường dẫn để in: tương đối với dự án Cocos nếu nằm trong đó, không thì với thư mục hiện tại."""
    ap = os.path.abspath(path)
    base = db.root if db is not None else os.getcwd()
    try:
        rel = os.path.relpath(ap, base)
    except ValueError:              # khác ổ đĩa
        return ap.replace('\\', '/')
    if rel.startswith('..'):
        return ap.replace('\\', '/')
    return rel.replace('\\', '/')


def write_asset(path, data, db=None, dry_run=False):
    """Ghi file JSON asset (.anim/.animgraph). Trả về 'mới' | 'cập nhật' | 'không đổi' | 'dry-run'."""
    existed = os.path.isfile(path)
    if dry_run:
        return 'dry-run'
    if db is not None:
        changed = db.write_json_asset(db.rel(path), data)
    else:
        changed = jsonio.write(path, data, jsonio.scene_format())
    if not changed:
        return 'không đổi'
    return 'cập nhật' if existed else 'mới'


def write_meta(db, path, importer, uuid, files, user_data, tally, dry_run=False):
    """Ghi .meta với `uuid` ổn định (meta đã có thì gộp, giữ uuid cũ). Trả về uuid thật của asset.

    Ngoài dự án Cocos (db None) vẫn ghi .meta cạnh file: chép cả hai vào dự án thì editor giữ uuid,
    animgraph và scene vẫn nối được.
    """
    meta = {'ver': cocos_assets.META_VER[importer], 'importer': importer, 'imported': True, 'uuid': uuid,
            'files': files, 'subMetas': {}, 'userData': user_data}
    if db is None:
        real = _write_loose_meta(path + '.meta', meta, dry_run)
    elif dry_run:
        old = db.read_meta(db.rel(path))
        real = old['uuid'] if old else uuid
    else:
        real = db.write_meta(db.rel(path), meta).uuid
    if real != uuid:
        tally.add('ghi chú: .meta có sẵn mang uuid khác uuid ổn định (giữ uuid cũ; animgraph tra theo tên)',
                  display(path, db))
    return real


def _write_loose_meta(meta_path, meta, dry_run):
    """.meta ngoài dự án (core: cocos_assets.write_loose_meta)."""
    return cocos_assets.write_loose_meta(meta_path, meta, dry_run)


def output_path(out, name, ext, many):
    """Đường dẫn file đích: --out là file `ext` (một đầu vào) hoặc thư mục (đặt theo `name`)."""
    if out.lower().endswith(ext):
        if many:
            raise UserError(f'nhiều đầu vào thì --out phải là thư mục, nhận file: {out}')
        return os.path.abspath(out)
    return os.path.abspath(os.path.join(out, name + ext))
