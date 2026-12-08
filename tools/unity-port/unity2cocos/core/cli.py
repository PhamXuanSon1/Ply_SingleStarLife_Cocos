"""Tiện ích dùng chung cho mọi lệnh: stdout UTF-8, lỗi rõ ràng, đếm mục bị bỏ qua.

Quy ước cho mọi lệnh (module có `main(argv) -> int`):
- Lỗi do đầu vào (đường dẫn sai, file không đúng loại, tham số thiếu): `raise UserError(...)` -> exit 2.
- Thiếu gói Python tuỳ chọn: cứ import bình thường, `run` đổi ModuleNotFoundError thành hướng dẫn cài -> exit 3.
- Không bao giờ nuốt exception im lặng. Mục nào bị bỏ qua thì ghi vào `Tally` và in tổng kết cuối lệnh.
- Không ra được kết quả nào (0 object, 0 file) thì exit khác 0.
"""
import errno
import os
import sys


class UserError(Exception):
    """Lỗi do đầu vào. `run` in "Lỗi: ..." ra stderr, exit 2, không in traceback."""


# tên module import -> tên gói pip
PACKAGES = {
    'UnityPy': 'UnityPy',
    'PIL': 'Pillow',
    'lz4': 'lz4',
    'yaml': 'PyYAML',
    'psd_tools': 'psd-tools',
    # phụ thuộc của UnityPy, chỉ import khi giải texture / âm thanh
    'fmod_toolkit': 'fmod_toolkit',
    'pyfmodex': 'pyfmodex',
    'texture2ddecoder': 'texture2ddecoder',
    'astc_encoder': 'astc-encoder-py',
    'etcpak': 'etcpak',
}


def setup_stdio():
    """stdout/stderr UTF-8 để in tên tiếng Việt / CJK không crash trên console Windows."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, ValueError):
            pass


def missing_dependency(err):
    root = (getattr(err, 'name', None) or '').split('.')[0]
    package = PACKAGES.get(root, root or str(err))
    print(f'Lỗi: thiếu gói Python "{package}". Cài bằng setup-venv (xem tools/unity-port/README.md) '
          f'hoặc: python -m pip install -r tools/unity-port/requirements.txt', file=sys.stderr)
    return 3


def run(main_fn, argv):
    """Gọi `main_fn(argv)`, đổi UserError / thiếu gói thành exit code. Lỗi khác giữ traceback (exit 1)."""
    setup_stdio()
    try:
        code = main_fn(list(argv))
    except UserError as err:
        print(f'Lỗi: {err}', file=sys.stderr)
        return 2
    except ModuleNotFoundError as err:
        if (err.name or '').split('.')[0] in PACKAGES:
            return missing_dependency(err)
        raise
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError:
        return _stdout_closed()
    except OSError as err:
        # Windows: pipe đóng sớm (`... | head`) báo EINVAL thay vì BrokenPipeError. Chỉ coi là "stdout đã đóng" khi
        # lỗi đến từ việc ghi stdout: OSError của lệnh con (vd file tsc hỏng: WinError 216 cũng là EINVAL) vẫn văng.
        if os.name == 'nt' and err.errno == errno.EINVAL and not _isatty(sys.stdout) and _stdout_failed(err):
            return _stdout_closed()
        raise
    return int(code or 0)


def _stdout_failed(err):
    """True nếu `err` đến từ việc ghi stdout (pipe đã đóng), không phải từ lệnh con hay file khác.

    Lỗi của CreateProcess / mở file mang winerror hoặc filename; lỗi ghi stdout thì không. Còn nghi ngờ thì ghi thử
    một dấu xuống dòng thẳng vào stdout: pipe đã đóng thì lần ghi này cũng lỗi (ghi 0 byte không phát hiện được).
    """
    if getattr(err, 'filename', None) is not None or getattr(err, 'winerror', None) is not None:
        return False
    try:
        fd = sys.stdout.fileno()
    except (OSError, ValueError, AttributeError):      # stdout không phải file thật (vd StringIO): không phải pipe
        return False
    try:
        os.write(fd, b'\n')
    except OSError:
        return True
    return False


def _isatty(stream):
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


def _stdout_closed():
    """Người đọc đóng pipe sớm: không phải lỗi. Trỏ stdout vào devnull để lần flush lúc thoát không văng."""
    try:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
    except (OSError, AttributeError, ValueError):
        pass
    return 0


def existing_path(path, kind='file hoặc thư mục'):
    """Đường dẫn tuyệt đối của `path` nếu tồn tại, không thì UserError."""
    if not path or not os.path.exists(path):
        raise UserError(f'không tìm thấy {kind}: {path}')
    return os.path.abspath(path)


class Tally:
    """Đếm mục bị bỏ qua / cảnh báo theo khoá, in tổng kết cuối lệnh (không bỏ im lặng)."""

    def __init__(self):
        self.counts = {}
        self.examples = {}

    def add(self, key, example=None, n=1):
        self.counts[key] = self.counts.get(key, 0) + n
        if example is not None:
            bucket = self.examples.setdefault(key, [])
            if len(bucket) < 3:
                bucket.append(str(example))

    def __bool__(self):
        return bool(self.counts)

    def report(self, stream=None, title='Bỏ qua / cảnh báo'):
        stream = stream or sys.stderr
        if not self.counts:
            return
        print(f'{title}:', file=stream)
        for key in sorted(self.counts):
            examples = self.examples.get(key)
            suffix = f' (vd: {"; ".join(examples)})' if examples else ''
            print(f'  {key}: {self.counts[key]}{suffix}', file=stream)
