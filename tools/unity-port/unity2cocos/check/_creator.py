"""Tìm bản cài Cocos Creator: thư mục engine và asset nội bộ (db://internal = <engine>/editor/assets).

Thứ tự tìm (dừng ở chỗ đầu tiên tìm thấy):
1. tham số --creator: thư mục bất kỳ của bản cài (gốc cài đặt, CocosCreator.app, Editor.App.path của editor
   đang chạy, thư mục engine hoặc chính editor/assets); file (vd app.asar) thì lấy thư mục chứa nó;
2. biến môi trường COCOS_CREATOR (cùng quy tắc);
3. temp/tsconfig.cocos.json của dự án: editor ghi đường dẫn db://internal của bản đã mở dự án gần nhất;
4. vị trí cài mặc định của Cocos Dashboard cho đúng creator.version của dự án
   (Windows: %ProgramData%/cocos/editors/Creator/<ver>; macOS: /Applications/Cocos/Creator/<ver>/CocosCreator.app).
"""
import collections
import json
import os
import re
import sys

from ..core.cli import UserError

ENV = 'COCOS_CREATOR'
# đường dẫn tương đối từ thư mục được đưa tới editor/assets của engine
RELATIVE = (
    '',
    'editor/assets',
    'engine/editor/assets',
    '3d/engine/editor/assets',
    'resources/3d/engine/editor/assets',
    'resources/resources/3d/engine/editor/assets',
    'Resources/resources/3d/engine/editor/assets',
    'Contents/Resources/resources/3d/engine/editor/assets',
)
SKIP = {'node_modules', '.git', '__pycache__', 'temp', 'library', 'native', 'bin', 'tests', 'docs'}
MAX_DEPTH = 8
MAX_DIRS = 20000

Creator = collections.namedtuple('Creator', 'assets engine version source')
Creator.__doc__ = """assets = <engine>/editor/assets; engine = thư mục engine (có package.json); version theo package.json
của engine (None nếu không đọc được); source = nơi tìm thấy."""


def is_editor_assets(d):
    """Thư mục asset nội bộ của engine: tên editor/assets, có effects/ và default_ui/ kèm .meta."""
    if not os.path.isdir(d):
        return False
    norm = os.path.normpath(d).replace('\\', '/')
    if not norm.lower().endswith('editor/assets'):
        return False
    return os.path.isfile(os.path.join(d, 'effects.meta')) and os.path.isdir(os.path.join(d, 'default_ui'))


def _engine_version(engine):
    path = os.path.join(engine, 'package.json')
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding='utf-8-sig') as fh:
            return str(json.load(fh).get('version') or '') or None
    except ValueError:
        return None


def _make(assets, source):
    assets = os.path.abspath(assets)
    engine = os.path.dirname(os.path.dirname(assets))
    return Creator(assets, engine, _engine_version(engine), source)


def _version_key(assets, prefer):
    v = _engine_version(os.path.dirname(os.path.dirname(assets))) or ''
    nums = tuple(int(x) for x in re.findall(r'\d+', v)[:3])
    return (0 if prefer and v == prefer else 1, tuple(-x for x in nums), assets)


def resolve(path, prefer=None):
    """Thư mục editor/assets tìm được từ `path` (file hoặc thư mục bất kỳ của bản cài), hoặc None.

    Thư mục chứa nhiều bản cài (vd .../Creator): chọn bản đúng version `prefer`, không thì bản mới nhất.
    """
    p = os.path.abspath(path)
    # Editor.App.path có thể là file app.asar hoặc đường dẫn ảo bên trong asar: lấy thư mục chứa file .asar
    m = re.match(r'^(.*?)[\\/][^\\/]*\.asar(?:[\\/].*)?$', p)
    if m and not os.path.isdir(p):
        p = m.group(1)
    elif os.path.isfile(p):
        p = os.path.dirname(p)
    if not os.path.isdir(p):
        return None
    # chính nó / bên dưới theo vị trí chuẩn / các thư mục cha gần (vd đưa vào <engine>/cocos)
    cur = p
    for _up in range(5):
        for r in RELATIVE:
            cand = os.path.join(cur, *r.split('/')) if r else cur
            if is_editor_assets(cand):
                return cand
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    # tìm có giới hạn bên dưới
    seen = 0
    stack = [(p, 0)]
    found = []
    while stack:
        d, depth = stack.pop()
        seen += 1
        if seen > MAX_DIRS:
            break
        try:
            entries = sorted(os.scandir(d), key=lambda e: e.name)
        except OSError:
            continue
        for e in entries:
            if not e.is_dir(follow_symlinks=False) or e.name in SKIP or e.name.startswith('.'):
                continue
            if e.name == 'assets' and os.path.basename(d) == 'editor' and is_editor_assets(e.path):
                found.append(e.path)
                continue
            if depth + 1 < MAX_DEPTH:
                stack.append((e.path, depth + 1))
    if found:
        found.sort(key=lambda x: _version_key(x, prefer))
        return found[0]
    return None


def from_tsconfig(project_root):
    """Đường dẫn db://internal trong temp/tsconfig.cocos.json (do editor ghi), nếu còn hợp lệ."""
    if not project_root:
        return None
    path = os.path.join(project_root, 'temp', 'tsconfig.cocos.json')
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding='utf-8-sig') as fh:
            data = json.load(fh)
    except ValueError:
        return None
    paths = ((data.get('compilerOptions') or {}).get('paths') or {}) if isinstance(data, dict) else {}
    for value in paths.get('db://internal/*') or []:
        cand = re.sub(r'[\\/]*\*$', '', str(value))
        if is_editor_assets(cand):
            return cand
    return None


def dashboard_dirs(version):
    """Vị trí cài mặc định của Cocos Dashboard cho một version (theo quy ước Dashboard, không theo máy)."""
    if not version:
        return []
    out = []
    program_data = os.environ.get('ProgramData') or os.environ.get('PROGRAMDATA')
    if program_data:
        out.append(os.path.join(program_data, 'cocos', 'editors', 'Creator', version))
    if sys.platform == 'darwin':
        out.append(os.path.join('/Applications', 'Cocos', 'Creator', version, 'CocosCreator.app'))
    return out


def find(arg=None, project_root=None, version=None, tally=None):
    """Creator hoặc None. --creator sai -> UserError; COCOS_CREATOR sai -> ghi tally rồi tìm tiếp."""
    if arg:
        found = resolve(arg, version)
        if not found:
            raise UserError(f'--creator: không thấy thư mục engine "editor/assets" của Cocos Creator dưới {arg} '
                            '(đưa thư mục cài Creator, CocosCreator.app hoặc Editor.App.path)')
        return _make(found, '--creator')
    env = os.environ.get(ENV)
    if env:
        found = resolve(env, version)
        if found:
            return _make(found, ENV)
        if tally is not None:
            tally.add(f'{ENV} không trỏ tới bản cài Creator', env)
    found = from_tsconfig(project_root)
    if found:
        return _make(found, 'temp/tsconfig.cocos.json')
    for d in dashboard_dirs(version):
        found = resolve(d, version) if os.path.isdir(d) else None
        if found:
            return _make(found, 'Cocos Dashboard')
    return None


# ---------------------------------------------------------------------------
# tên class đã đăng ký trong engine (để kiểm __type__ 'cc.X')
# ---------------------------------------------------------------------------
_CLASS_RE = re.compile(r"""(?:ccclass|fastDefine|setClassName|_setClassId)\s*\(\s*['"]([A-Za-z_$][\w.$]*)['"]""")
ENGINE_PREFIXES = ('cc.', 'sp.', 'dragonBones.')
DYNAMIC_PREFIXES = ('cc.animation.',)     # đăng ký qua hằng CLASS_NAME_PREFIX_ANIM, regex không thấy


def engine_class_names(engine):
    """Tập tên class engine đăng ký bằng @ccclass('cc.X') / fastDefine / setClassName.

    Đọc bản engine đã bundle của editor (bin/.cache/dev/editor/bundled/index.js, một file, editor sinh ở lần chạy
    đầu) nếu có, cộng script trong editor/assets; không có thì quét toàn bộ source .ts của engine (chậm khi đĩa nguội).
    """
    names = set()
    bundle = os.path.join(engine, 'bin', '.cache', 'dev', 'editor', 'bundled', 'index.js')
    tops = ('cocos', 'extensions', 'editor/assets', 'exports', 'pal')
    if os.path.isfile(bundle):
        with open(bundle, encoding='utf-8', errors='replace') as fh:
            names.update(_CLASS_RE.findall(fh.read()))
        tops = ('editor/assets',)
    for top in tops:
        base = os.path.join(engine, *top.split('/'))
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d != 'node_modules']
            for fn in filenames:
                if fn.endswith('.ts') and not fn.endswith('.d.ts'):
                    with open(os.path.join(dirpath, fn), encoding='utf-8', errors='replace') as fh:
                        names.update(_CLASS_RE.findall(fh.read()))
    return names
