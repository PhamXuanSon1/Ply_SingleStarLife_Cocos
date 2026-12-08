"""Tiện ích chung của nhóm lệnh check: gom file đầu vào, tìm dự án Cocos, in đường dẫn tương đối."""
import os
import traceback

from ..core.cli import UserError
from ..cocos import cocos_assets, jsonio

# lỗi Python khi một file có dạng dữ liệu lạ (null thay cho object, chuỗi thay cho số...): lệnh báo lỗi cho riêng
# file đó (kèm vị trí trong code để còn sửa tool) rồi kiểm tiếp file khác, không văng traceback giữa chừng
DATA_ERRORS = (KeyError, IndexError, TypeError, ValueError, AttributeError, RecursionError)


def data_error(err):
    """'TypeError: ... (tại cocos_scene.py:151)': mô tả ngắn một lỗi thuộc DATA_ERRORS."""
    frames = traceback.extract_tb(err.__traceback__)
    where = f' (tại {os.path.basename(frames[-1].filename)}:{frames[-1].lineno})' if frames else ''
    return f'{type(err).__name__}: {err}{where}'


def project_of(path):
    """Gốc dự án Cocos chứa `path` (thư mục có assets/ và package.json), hoặc None."""
    try:
        return cocos_assets.find_project_root(path)
    except UserError:
        return None


def is_project_root(path):
    return os.path.isdir(os.path.join(path, 'assets')) and os.path.isfile(os.path.join(path, 'package.json'))


def creator_version(project_root):
    """creator.version trong package.json của dự án (None nếu không có)."""
    if not project_root:
        return None
    path = os.path.join(project_root, 'package.json')
    if not os.path.isfile(path):
        return None
    data, _ = jsonio.read(path)
    creator = data.get('creator') if isinstance(data, dict) else None
    version = creator.get('version') if isinstance(creator, dict) else None
    return str(version) if version else None


def collect(paths, exts, what):
    """Mọi file có đuôi trong `exts` từ danh sách file/thư mục (thư mục: quét đệ quy; gốc dự án: chỉ assets/).

    Đường dẫn không tồn tại hoặc file sai đuôi -> UserError. Trả về list đường dẫn tuyệt đối (không trùng).
    """
    out, seen = [], set()

    def add(p):
        key = os.path.normcase(os.path.abspath(p))
        if key not in seen:
            seen.add(key)
            out.append(os.path.abspath(p))

    for raw in paths:
        if not os.path.exists(raw):
            raise UserError(f'không tìm thấy {what}: {raw}')
        if os.path.isfile(raw):
            if os.path.splitext(raw)[1].lower() not in exts:
                raise UserError(f'{raw}: cần file {" / ".join(exts)} hoặc thư mục')
            add(raw)
            continue
        top = os.path.join(raw, 'assets') if is_project_root(raw) else raw
        for dirpath, dirnames, filenames in os.walk(top):
            dirnames[:] = sorted(d for d in dirnames if d not in ('node_modules', '.git', 'library', 'temp', 'build'))
            for fn in sorted(filenames):
                if os.path.splitext(fn)[1].lower() in exts:
                    add(os.path.join(dirpath, fn))
    return out


def rel(path, root):
    """Đường dẫn tương đối với `root` (dấu '/') nếu nằm trong root, không thì đường dẫn như nhận."""
    if root:
        try:
            r = os.path.relpath(path, root)
        except ValueError:      # khác ổ đĩa
            return path.replace('\\', '/')
        if not r.startswith('..'):
            return r.replace('\\', '/')
    return path.replace('\\', '/')
