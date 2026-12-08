"""Nạp đầu vào APK / bundle vào một UnityPy Environment (dùng chung cho apk-inventory, apk-export, apk-audio, glsl).

Đầu vào nhận được:
- file zip: .apk .xapk .apks .apkm .aab .obb .zip. Đọc các mục dưới `assets/` (cả `<module>/assets/` của .aab) và mở
  đệ quy .apk/.obb lồng bên trong (bộ split đóng gói .xapk/.apks, OBB trong `Android/obb/`). Zip không có mục nào
  dưới `assets/` thì đọc mọi mục;
- thư mục: APK đã giải nén, thư mục `Data`, thư mục chứa bộ split (.apk/.obb) hoặc bundle Addressables (`aa/`);
- một file Unity: data.unity3d, .bundle, globalgamemanagers, levelN, *.assets, *.splitN. File resource cùng thư mục
  (*.resource, *.resS, kể cả dạng .splitN) được nạp kèm: AudioClip / texture / mesh đọc dữ liệu từ đó (thiếu thì
  UnityPy đọc nhầm resource cùng tên trong bundle -> FmodError).

File `*.splitN` được ghép lại trước khi nạp. `UnityPy.load(apk)` không ghép split nằm trong zip: nó tìm các phần
trên đĩa nên nạp ra file rỗng, mất cả scene lẫn sharedassets (bản APK không nén của Unity 6).
Chỉ giữ file có header Unity (bundle, SerializedFile) và file resource (.resS, .resource); phần còn lại (dex, so,
ảnh của Android...) bỏ qua và đếm. Không tìm thấy object nào -> UserError (exit 2), không bao giờ ra inventory rỗng;
thông báo lỗi kèm các mục Tally ghi nhận lúc nạp (split thiếu phần, file mã hoá / hỏng...).
UnityPy in lỗi parse bằng print() ra stdout: gom vào Tally để stdout sạch (apk-inventory --json).
Windows: file sâu hơn MAX_PATH (bundle Addressables tên ~110 ký tự) được đọc qua tiền tố "\\\\?\\".
"""
import collections
import contextlib
import io
import os
import re
import shutil
import struct
import sys
import tempfile
import zipfile
from dataclasses import dataclass, field

from ..core import cli
from ..core.cli import UserError

CONTAINER_EXTS = ('.apk', '.obb', '.xapk', '.apks', '.apkm', '.aab', '.zip')
NESTED_EXTS = ('.apk', '.obb', '.xapk', '.apks', '.apkm')     # zip lồng được mở đệ quy
RESOURCE_EXTS = ('.ress', '.resource')
BUNDLE_SIGNATURES = (b'UnityFS\x00', b'UnityWeb\x00', b'UnityRaw\x00', b'\xfa' * 8)
WEB_SIGNATURES = (b'UnityWebData', b'TuanjieWebData')
HEAD_SIZE = 64
INPUT_HELP = ('file .apk/.xapk/.apks/.aab/.obb, thư mục (APK đã giải nén, thư mục Data, bộ split) '
              'hoặc một file Unity (data.unity3d, .bundle, levelN...)')
MAX_NESTING = 3
LOAD_FAILED = 'file Unity không nạp được (mã hoá / hỏng?)'
_SPLIT_RE = re.compile(r'^(.*)\.split(\d+)$', re.I)


def classify(head, size, name):
    """Loại file Unity theo header (port check_file_type của UnityPy): 'bundle' | 'web' | 'serialized' | 'resource'
    | None (không phải file Unity). `head` là các byte đầu (>= 48 byte nếu có), `size` là kích thước cả file."""
    if any(head.startswith(s) for s in WEB_SIGNATURES):
        return 'web'
    if any(head.startswith(s) for s in BUNDLE_SIGNATURES):
        return 'bundle'
    if name.lower().endswith(RESOURCE_EXTS):
        return 'resource'
    if size < 128 or len(head) < 20:
        return None
    md, fsz, ver, doff = struct.unpack_from('>IIII', head, 0)
    if ver >= 22:
        if len(head) < 48:
            return None
        md = struct.unpack_from('>I', head, 20)[0]
        fsz, doff = struct.unpack_from('>qq', head, 24)
    if not 0 <= ver <= 100:
        return None
    if any(x < 0 or x > size for x in (fsz, md, ver, doff)) or fsz < md or fsz < doff:
        return None
    return 'serialized'


def split_key(name):
    """'x/level1.split3' -> ('x/level1', 3); không phải split -> None."""
    m = _SPLIT_RE.match(name)
    return (m.group(1), int(m.group(2))) if m else None


def in_assets(name):
    """Mục zip nằm dưới 'assets/' (APK/OBB) hoặc '<module>/assets/' (AAB)."""
    parts = name.split('/')
    return len(parts) > 1 and (parts[0] == 'assets' or (len(parts) > 2 and parts[1] == 'assets'))


@dataclass
class Entry:
    """Một file Unity sẽ nạp: tên trong nguồn, nhãn nguồn chứa nó, loại, kích thước, hàm đọc nội dung."""
    name: str
    container: str
    kind: str
    size: int
    read: object = field(repr=False, default=None)
    parts: int = 1


@dataclass
class _Raw:
    name: str
    size: int
    head: object      # () -> bytes đầu
    read: object      # () -> bytes


def _group(raws, container, out, ctx, tally):
    """Ghép split, lọc theo header, thêm Entry vào `out`; file không phải Unity đếm vào ctx['ignored']."""
    groups = collections.OrderedDict()
    for raw in raws:
        key = split_key(raw.name)
        if key:
            groups.setdefault(('split', key[0]), []).append((key[1], raw))
        else:
            groups[('file', raw.name)] = [(0, raw)]
    for (typ, name), parts in groups.items():
        parts.sort(key=lambda p: p[0])
        if typ == 'split':
            idx = [p[0] for p in parts]
            if idx != list(range(len(idx))):
                tally.add('file split thiếu phần (bỏ qua)', f'{container or "."}:{name} có {idx}')
                continue
            size = sum(p[1].size for p in parts)
            head = parts[0][1].head()

            def read(parts=parts):
                return b''.join(p[1].read() for p in parts)
        else:
            raw = parts[0][1]
            size, head, read = raw.size, raw.head(), raw.read
        kind = classify(head, size, name)
        if kind is None:
            ctx['ignored'] += 1
            continue
        out.append(Entry(name, container, kind, size, read, len(parts)))


def _zip_raws(zf, names):
    def make(name, size):
        return _Raw(name, size, lambda: _zip_head(zf, name), lambda: zf.read(name))
    infos = {i.filename: i for i in zf.infolist()}
    return [make(n, infos[n].file_size) for n in names]


def _zip_head(zf, name):
    with zf.open(name) as fh:
        return fh.read(HEAD_SIZE)


def _walk_zip(zf, label, out, ctx, tally, depth=0):
    """Duyệt một zip (APK/OBB/XAPK...): mục dưới assets/ thành Entry, .apk/.obb lồng thì mở đệ quy."""
    names = [i.filename for i in zf.infolist() if not i.is_dir()]
    ctx['containers'].append(label or '.')
    nested = [n for n in names if n.lower().endswith(NESTED_EXTS)]
    picked = [n for n in names if in_assets(n) and n not in nested]
    if not picked and not nested:
        picked = names                      # zip trần chứa file Unity (không theo cấu trúc APK)
    ctx['ignored'] += len(names) - len(picked) - len(nested)
    for n in sorted(nested):
        sub = f'{label}/{n}' if label else n
        if depth >= MAX_NESTING:
            tally.add('zip lồng quá sâu (bỏ qua)', sub)
            continue
        data = zf.read(n)
        if not data.startswith(b'PK'):
            tally.add('file .apk/.obb lồng không phải zip (bỏ qua)', sub)
            continue
        inner = zipfile.ZipFile(io.BytesIO(data))
        ctx['handles'].append(inner)
        _walk_zip(inner, sub, out, ctx, tally, depth + 1)
    _group(_zip_raws(zf, sorted(picked)), label, out, ctx, tally)


def long_path(path):
    """Windows: đường dẫn tuyệt đối có tiền tố "\\\\?\\" để đọc được file sâu hơn MAX_PATH (260 ký tự). Nơi khác: giữ."""
    if os.name != 'nt':
        return path
    full = os.path.abspath(path)
    if full.startswith('\\\\?\\'):
        return full
    if full.startswith('\\\\'):
        return '\\\\?\\UNC\\' + full[2:]
    return '\\\\?\\' + full


def _file_raw(path, name):
    def head():
        with open(path, 'rb') as fh:
            return fh.read(HEAD_SIZE)

    def read():
        with open(path, 'rb') as fh:
            return fh.read()
    try:
        size = os.path.getsize(path)
    except OSError as err:
        raise UserError(f'không đọc được {name}: {err}. Đường dẫn quá dài hoặc không có quyền đọc? Chép đầu vào ra '
                        f'thư mục ngắn hơn rồi chạy lại.') from None
    return _Raw(name, size, head, read)


def _is_resource_name(name):
    """File resource (kể cả dạng split của nó): x.resource, x.assets.resS, x.resS.split0..."""
    sk = split_key(name)
    return (sk[0] if sk else name).lower().endswith(RESOURCE_EXTS)


def collect(path, tally=None):
    """Liệt kê file Unity trong đầu vào -> (list Entry, info {'kind', 'containers', 'handles', 'ignored'}).

    Chỉ đọc header, chưa nạp; Entry.read() đọc nội dung khi cần. Gọi close_handles(info) khi xong. Không cần UnityPy."""
    tally = tally if tally is not None else cli.Tally()
    path = cli.existing_path(path)
    out = []
    ctx = {'containers': [], 'handles': [], 'ignored': 0}
    if os.path.isdir(path):
        kind = 'thư mục'
        raws = []
        top = long_path(path)
        for root, dirs, files in os.walk(top):
            dirs[:] = sorted(d for d in dirs if d not in ('.git', '__pycache__'))
            for f in sorted(files):
                full = os.path.join(root, f)
                rel = os.path.relpath(full, top).replace(os.sep, '/')
                if f.lower().endswith(CONTAINER_EXTS) and zipfile.is_zipfile(full):
                    zf = zipfile.ZipFile(full)
                    ctx['handles'].append(zf)
                    _walk_zip(zf, rel, out, ctx, tally, 1)
                else:
                    raws.append(_file_raw(full, rel))
        ctx['containers'].insert(0, '.')
        _group(raws, '', out, ctx, tally)
    elif zipfile.is_zipfile(path):
        kind = 'zip ' + (os.path.splitext(path)[1].lower() or '(không đuôi)')
        zf = zipfile.ZipFile(path)
        ctx['handles'].append(zf)
        _walk_zip(zf, '', out, ctx, tally)
    else:
        kind = 'file'
        base = os.path.basename(path)
        key = split_key(base)
        folder = long_path(os.path.dirname(path))
        siblings = sorted(os.listdir(folder))
        if key:
            own = [f for f in siblings if split_key(f) and split_key(f)[0] == key[0]]
        else:
            own = [base]
        raws = [_file_raw(os.path.join(folder, f), f) for f in own]
        # resource cùng thư mục: dữ liệu ngoài (m_Resource / m_StreamData) của object trong file này
        raws += [_file_raw(os.path.join(folder, f), f) for f in siblings
                 if f not in own and _is_resource_name(f) and os.path.isfile(os.path.join(folder, f))]
        ctx['containers'].append('.')
        _group(raws, '', out, ctx, tally)
    return out, {'kind': kind, 'containers': ctx['containers'], 'handles': ctx['handles'], 'ignored': ctx['ignored']}


def close_handles(info):
    """Đóng các zip collect() đã mở."""
    for zf in info.get('handles', ()):
        zf.close()
    info['handles'] = []


class Source:
    """Đầu vào đã nạp vào UnityPy. Dùng `with open_input(path) as src:` để dọn thư mục tạm."""

    def __init__(self, path, env, entries, info, tally, tmpdir=None):
        self.path = path
        self.env = env
        self.entries = entries
        self.info = info
        self.tally = tally
        self._tmpdir = tmpdir
        self._objects = None

    @property
    def objects(self):
        if self._objects is None:
            with contextlib.redirect_stdout(sys.stderr):    # thông báo của UnityPy không làm bẩn stdout
                self._objects = list(self.env.objects)
        return self._objects

    def versions(self):
        """Counter phiên bản Unity của các SerializedFile (bỏ '0.0.0' của bundle đã strip version)."""
        c = collections.Counter()
        for f in self.env.assets:
            v = getattr(f, 'unity_version', None)
            if v and v != '0.0.0':
                c[v] += 1
        return c

    def unity_version(self):
        c = self.versions()
        return c.most_common(1)[0][0] if c else None

    def describe(self):
        """Một dòng mô tả nguồn: loại, số file theo loại, số split đã ghép, số phần lồng."""
        kinds = collections.Counter(e.kind for e in self.entries)
        merged = sum(1 for e in self.entries if e.parts > 1)
        parts = ', '.join(f'{n} {k}' for k, n in sorted(kinds.items()))
        extra = f'; ghép {merged} file split' if merged else ''
        nested = [c for c in self.info['containers'] if c != '.']
        if nested:
            extra += f'; mở {len(nested)} gói lồng: {", ".join(nested[:4])}{"..." if len(nested) > 4 else ""}'
        if self.info.get('ignored'):
            extra += f'; bỏ {self.info["ignored"]} file không phải dữ liệu Unity'
        return f'{self.info["kind"]}: {len(self.entries)} file Unity ({parts}){extra}'

    def close(self):
        if self._tmpdir and os.path.isdir(self._tmpdir):
            shutil.rmtree(self._tmpdir, ignore_errors=False)
        self._tmpdir = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def build_env(entries, search_path, tally):
    """Nạp các Entry vào UnityPy.Environment. Tên trùng giữa hai gói -> thêm tiền tố gói, đếm vào tally."""
    import UnityPy
    env = UnityPy.Environment(path=search_path)
    seen = {}
    for e in entries:
        name = e.name
        base = os.path.basename(name).lower()
        if name in env.files or base in seen:
            tally.add('file Unity trùng tên giữa các gói (tham chiếu ngoài trỏ vào bản nạp sau)',
                      f'{seen.get(base, "?")} / {e.container}:{name}')
            name = f'{e.container}!{name}' if e.container else f'{len(seen)}!{name}'
        seen[base] = f'{e.container}:{e.name}' if e.container else e.name
        printed = io.StringIO()
        try:
            with contextlib.redirect_stdout(printed):      # UnityPy print() lỗi parse ra stdout
                env.load_file(io.BytesIO(e.read()), name=name)
        except Exception as err:   # file hỏng / mã hoá: đếm, không dừng cả lệnh
            tally.add(LOAD_FAILED, f'{name}: {type(err).__name__}: {_first_line(err)}')
            continue
        if printed.getvalue().strip():
            tally.add('UnityPy báo khi nạp file', f'{name}: {_first_line(printed.getvalue())}')
    return env


def _first_line(text):
    lines = [x.strip() for x in str(text).splitlines() if x.strip()]
    return lines[0] if lines else ''


def tally_summary(tally):
    """Mục Tally ghi nhận lúc nạp -> một đoạn cho thông báo lỗi (lỗi "không có dữ liệu" nêu được nguyên nhân)."""
    if not tally:
        return ''
    parts = []
    for k in sorted(tally.counts):
        ex = tally.examples.get(k) or []
        parts.append(f'{tally.counts[k]} {k}' + (f' (vd: {"; ".join(ex[:2])})' if ex else ''))
    return ' Ghi nhận khi nạp: ' + ' | '.join(parts) + '.'


def open_input(path, tally=None):
    """Nạp đầu vào -> Source. 0 file Unity hoặc 0 object -> UserError có gợi ý (docs/06 §2.4)."""
    tally = tally if tally is not None else cli.Tally()
    entries, info = collect(path, tally)
    hint = ('Kiểm tra: đây có phải APK Unity không, có phải base APK của bộ split (cần đủ bộ .apk / .xapk), '
            'có thiếu OBB hay asset pack không (docs/06 §1, §2.4).')
    if not entries:
        close_handles(info)
        raise UserError(f'không thấy file dữ liệu Unity nào trong {path}.{tally_summary(tally)} {hint}')
    full = os.path.abspath(path)
    tmpdir = None
    if os.path.isdir(full):
        search = full
    elif info['kind'] == 'file':
        search = os.path.dirname(full)
    else:
        # thư mục rỗng: UnityPy tìm file phụ thuộc còn thiếu trong đây thay vì quét cwd
        tmpdir = tempfile.mkdtemp(prefix='u2c-apk-')
        search = tmpdir
    try:
        env = build_env(entries, search, tally)
        close_handles(info)
        src = Source(full, env, entries, info, tally, tmpdir)
        if not src.objects:
            raise UserError(f'nạp {len(entries)} file nhưng không có object Unity nào trong {path}.'
                            f'{tally_summary(tally)} {hint}')
    except BaseException:
        close_handles(info)
        if tmpdir:
            shutil.rmtree(tmpdir, ignore_errors=True)
        raise
    return src
