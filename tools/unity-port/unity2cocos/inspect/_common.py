"""Helper dùng chung (riêng tư) của nhóm lệnh inspect: nạp cây, tìm object, in số/vector/reference.

Không phải API công khai; lệnh khác nên dùng thẳng core/.
"""
import difflib
import math
import os
import re
import sys
import threading
import time

from ..core import builtin_shaders
from ..core import cli
from ..core import color
from ..core import guid_index
from ..core import unity_tree
from ..core import unity_yaml as uy

SCENE_EXTS = ('.unity', '.prefab')

# Shader của package URP (guid cố định, đã đối chiếu URP 14.0.12 và URP 17 / Unity 6).
# Dùng khi project chưa mở bằng Unity (không có Library/PackageCache) nên guid không có trong index.
PACKAGE_SHADER_GUIDS = {
    '933532a4fcc9baf4fa0491de14d08ed7': 'Universal Render Pipeline/Lit',
    'ee7e4c9a5f6364b688a332c67fc32cca': 'Universal Render Pipeline/Complex Lit',
    '8d2bb70cbf9db8d4da26e15b26e74248': 'Universal Render Pipeline/Simple Lit',
    '0ca6dca7396eb48e5849247ffd444914': 'Universal Render Pipeline/Baked Lit',
    '650dd9526735d5b46b79224bc6e94025': 'Universal Render Pipeline/Unlit',
    'b7839dad95683814aa64166edc107ae2': 'Universal Render Pipeline/Particles/Lit',
    '8516d7a69675844a7a0b7095af7c46af': 'Universal Render Pipeline/Particles/Simple Lit',
    '0406db5a14f94604a8c57ccfbc9f3b46': 'Universal Render Pipeline/Particles/Unlit',
    'e260cfa7296ee7642b167f1eb5be5023': 'Universal Render Pipeline/2D/Sprite-Lit-Default',
    '13c02b14c4d048fa9653293d54f6e0e1': 'Universal Render Pipeline/2D/Sprite-Unlit-Default',
    'e39bd598ce13f44ba8af997d3e42cd18': 'Universal Render Pipeline/2D/Sprite-Mask',
    '69c1f799e772cb6438f56c23efccb782': 'Universal Render Pipeline/Terrain/Lit',
}

NOISE_KEYS = ('m_ObjectHideFlags', 'm_CorrespondingSourceObject', 'm_PrefabInstance', 'm_PrefabAsset',
              'm_EditorHideFlags', 'm_EditorClassIdentifier', 'm_GameObject', 'm_PrefabInternal',
              'm_PrefabParentObject')


# ---------------------------------------------------------------- số / vector

def num(x, nd=4):
    """Số gọn: làm tròn `nd` chữ số, bỏ số 0 thừa, -0 -> 0."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return str(x)
    if v != v or v in (float('inf'), float('-inf')):
        return str(v)
    s = f'{round(v, nd):.{nd}f}'
    if '.' in s:
        s = s.rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


def vec(v, nd=4):
    return '(' + ', '.join(num(x, nd) for x in v) + ')'


def finite(c):
    """True nếu mọi kênh là số hữu hạn (vật liệu hạt hay có _CameraFadeParams {g: Infinity})."""
    return all(math.isfinite(v) for v in c)


def color255(c):
    """core.color.color_to255 (Infinity -> 255, -Infinity/NaN -> 0)."""
    return color.color_to255(c)


def hex255(c255):
    return '#' + ''.join(f'{x:02X}' for x in c255)


def rel(path, root=None):
    """Đường dẫn để in: tương đối với thư mục gốc nếu nằm trong đó, dấu '/'."""
    if not path:
        return str(path)
    p = os.path.abspath(path)
    if root:
        try:
            r = os.path.relpath(p, root)
        except ValueError:          # khác ổ đĩa (Windows)
            r = None
        if r is not None and not r.startswith('..'):
            return r.replace('\\', '/')
    return p.replace('\\', '/')


# ---------------------------------------------------------------- tham số dòng lệnh

DASH_HINT_OPTION = 'tên GameObject bắt đầu bằng "-" (vd "---UI---"): viết --object="---UI---"'
DASH_HINT_POSITIONAL = ('tên GameObject bắt đầu bằng "-" (vd "---UI---"): đặt tên sau "--" '
                        '(vd: u2c.py world scene.unity -- "---UI---/Panel")')
_OPTION_LIKE = re.compile(r'--?[a-z][a-z0-9-]*[a-z0-9](=.*)?\Z|-[a-zA-Z]\Z')
_ARGPARSE_VI = (
    (re.compile(r'the following arguments are required: (.*)'), r'thiếu tham số: \1'),
    (re.compile(r'argument (\S+): expected one argument'), r'tham số \1 cần một giá trị'),
    (re.compile(r'argument (\S+): invalid (\w+) value: (.*)'), r'tham số \1: giá trị \3 không hợp lệ (cần \2)'),
    (re.compile(r'argument (\S+): invalid choice: (.*)'), r'tham số \1: lựa chọn không hợp lệ \2'),
    (re.compile(r'argument (\S+): not allowed with argument (\S+)'), r'không dùng \1 cùng với \2'),
    (re.compile(r'unrecognized arguments: (.*)'), r'tham số không nhận ra: \1'),
    (re.compile(r'ambiguous option: (.*)'), r'option viết tắt không rõ: \1'),
)


def vi_parser(parser, dash_hint=DASH_HINT_OPTION):
    """Lỗi tham số của argparse -> cli.UserError tiếng Việt (exit 2), kèm gợi ý `dash_hint` (None: không gợi ý)
    cho tên GameObject bắt đầu bằng '-'."""
    prog = parser.prog

    def error(message):
        msg = message
        for rx, repl in _ARGPARSE_VI:
            if rx.search(msg):
                msg = rx.sub(repl, msg)
                break
        hint = f'. Gợi ý: {dash_hint}' if dash_hint else ''
        raise cli.UserError(f'{prog}: {msg}{hint} (xem {prog} --help)')

    parser.error = error
    return parser


def dash_safe_argv(parser, argv):
    """argv an toàn cho parser.parse_args khi tên GameObject bắt đầu bằng '-' ('---UI2---', '----Manager----' hay
    dùng làm vạch ngăn trong Hierarchy), vì argparse coi các token đó là option:
    - option nhận một giá trị (`--object X`, kể cả viết tắt `--obj X`) -> `--object=X`;
    - token bắt đầu bằng '-' mà không phải option đã khai báo và không giống tên option (chữ thường, vd `--colours`
      gõ sai vẫn để argparse báo lỗi) -> chuyển ra sau '--', giữ thứ tự, nên thành tham số vị trí.
    Phần sau '--' của người dùng giữ nguyên.
    """
    opts = parser._option_string_actions          # noqa: SLF001 (argparse không có API công khai cho việc này)
    out, tail = [], []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--':
            tail.extend(argv[i + 1:])
            break
        name = a
        if a.startswith('--') and '=' not in a and a not in opts:
            cands = [o for o in opts if o.startswith(a)]
            if len(cands) == 1:
                name = cands[0]
        action = opts.get(name)
        if action is not None and action.nargs is None and i + 1 < len(argv) and argv[i + 1] != '--':
            out.append(f'{name}={argv[i + 1]}')
            i += 2
            continue
        if a.startswith('-') and len(a) > 1 and action is None and a.split('=', 1)[0] not in opts \
                and not _OPTION_LIKE.match(a):
            tail.append(a)
        else:
            out.append(a)
        i += 1
    return out + ['--'] + tail if tail else out


# ---------------------------------------------------------------- nạp nguồn

def scene_file(path, exts=SCENE_EXTS, kind='scene/prefab'):
    """Đường dẫn tuyệt đối của file đầu vào; sai đuôi / không có -> UserError."""
    p = cli.existing_path(path, 'file')
    if not os.path.isfile(p):
        raise cli.UserError(f'cần file {kind} ({", ".join(exts)}), nhận thư mục: {path}')
    if exts and os.path.splitext(p)[1].lower() not in exts:
        raise cli.UserError(f'cần file {kind} ({", ".join(exts)}): {path}')
    return p


INDEX_NOTICE_SECONDS = 2.0


def load_guid_index(path, stream=None, notice_after=None):
    """core.guid_index.load(path), kèm thông báo ra stderr khi lập chỉ mục lâu hơn `notice_after` giây.

    Lần đầu trên project lớn (hàng trăm nghìn .meta, cache đĩa nguội) việc quét có thể mất vài phút; không báo gì
    thì lệnh trông như bị treo. Thông báo in khi đã quá INDEX_NOTICE_SECONDS, và in tổng kết khi xong.
    UserError (không tìm thấy thư mục gốc) văng nguyên.
    """
    info = guid_index.find_root(path)
    stream = stream or sys.stderr
    delay = INDEX_NOTICE_SECONDS if notice_after is None else notice_after
    fired = threading.Event()

    def notice():
        fired.set()
        print(f'# đang lập chỉ mục guid của {info.root} (đọc mọi .meta trong Assets/, Packages/, '
              f'Library/PackageCache/; project lớn lần đầu có thể mất vài phút)...', file=stream, flush=True)

    timer = threading.Timer(delay, notice)
    timer.daemon = True
    t0 = time.monotonic()
    timer.start()
    try:
        idx = guid_index.load(path)
    finally:
        timer.cancel()
    if fired.is_set():
        print(f'# chỉ mục guid xong: {len(idx)} asset, {time.monotonic() - t0:.1f} s', file=stream, flush=True)
    return idx


def load_index(path, tally):
    """GuidIndex của nguồn chứa `path`, hoặc None (đếm vào tally) khi không tìm thấy thư mục gốc Unity."""
    try:
        return load_guid_index(path)
    except cli.UserError:
        tally.add('không tìm thấy thư mục gốc Unity (Assets/ hoặc .meta): không mở prefab instance, '
                  'không tra tên script/asset', os.path.basename(path))
        return None


def load_tree(path, tally):
    """(index, tree) của một .unity/.prefab. Index None thì PrefabInstance thành node giữ chỗ."""
    idx = load_index(path, tally)
    tree = unity_tree.load_tree(path, idx, tally=tally)
    return idx, tree


# ---------------------------------------------------------------- tìm object

def find_nodes(tree, query):
    """Node theo đường dẫn ('A/B/C', cũng nhận đuôi đường dẫn 'B/C') hoặc theo tên; khớp đúng trước,
    không có thì không phân biệt hoa thường."""
    q = (query or '').strip().strip('/')
    if not q:
        raise cli.UserError('tên / đường dẫn GameObject rỗng')
    nodes = tree.nodes()
    for fold in (False, True):
        norm = (lambda s: s.lower()) if fold else (lambda s: s)
        qq = norm(q)
        if '/' in q:
            hit = [n for n in nodes if norm(n.path()) == qq]
            if not hit:
                hit = [n for n in nodes if norm(n.path()).endswith('/' + qq)]
        else:
            hit = [n for n in nodes if norm(n.name) == qq]
        if hit:
            return hit
    return []


def suggestions(tree, query, n=6):
    """Tên / đường dẫn gần giống `query` (để báo khi không tìm thấy)."""
    q = (query or '').strip().strip('/')
    nodes = tree.nodes()
    pool = sorted({x.path() for x in nodes}) if '/' in q else sorted({x.name for x in nodes})
    lower = {p.lower(): p for p in pool}
    out = [lower[m] for m in difflib.get_close_matches(q.lower(), list(lower), n=n, cutoff=0.5)]
    if len(out) < n:
        for p in pool:
            if q.lower() in p.lower() and p not in out:
                out.append(p)
                if len(out) >= n:
                    break
    return out


def require_nodes(tree, query, path_label):
    hit = find_nodes(tree, query)
    if hit:
        return hit
    near = suggestions(tree, query)
    hint = f' Gần giống: {", ".join(near)}' if near else ''
    raise cli.UserError(f'không tìm thấy GameObject "{query}" trong {path_label}.{hint}')


def subtree(tree, query, path_label):
    """Mọi node của các object khớp `query` và con cháu (không trùng), theo thứ tự cây."""
    roots = require_nodes(tree, query, path_label)
    seen, out = set(), []
    for r in roots:
        for n, _ in r.walk():
            if id(n) not in seen:
                seen.add(id(n))
                out.append(n)
    return out


def owning_instance(node):
    """Node gần nhất (kể cả chính nó) là gốc của một PrefabInstance, hoặc None."""
    n = node
    while n is not None:
        if n.instance is not None:
            return n
        n = n.parent
    return None


def node_flags(node):
    out = []
    if not node.active:
        out.append('TẮT')
    elif not node.active_in_hierarchy():
        out.append('tắt theo cha')
    if node.kind == unity_tree.KIND_INSTANCE:
        src = node.instance.source_path if node.instance else None
        out.append(f'prefab {os.path.basename(src)}' if src else 'prefab instance')
    elif node.kind == unity_tree.KIND_PLACEHOLDER:
        reason = node.instance.reason if node.instance else None
        out.append(f'prefab giữ chỗ: {reason}' if reason else 'prefab giữ chỗ')
    elif node.kind == unity_tree.KIND_MISSING:
        out.append('thiếu GameObject')
    if node.note:
        out.append(node.note)
    return f' [{"; ".join(out)}]' if out else ''


# ---------------------------------------------------------------- reference

def is_ref(value):
    return isinstance(value, dict) and 'fileID' in value and set(value) <= {'fileID', 'guid', 'type'}


def builtin_info(guid, fid):
    """(loại, tên, họ) của asset built-in theo core.builtin_shaders; không biết -> None."""
    entry = builtin_shaders.lookup(guid, fid)
    if entry is not None and entry.name:
        return entry.kind, entry.name, entry.family
    return None


def builtin_label(guid, fid):
    info = builtin_info(guid, fid)
    return f'<built-in {info[0]} {info[1]}>' if info else f'<built-in fileID {fid}>'


def shader_name_of(idx, ref):
    """Tên shader của m_Shader: built-in, file .shader trong index, guid package URP đã biết, hoặc None."""
    guid, fid = uy.ref_guid(ref), uy.ref_id(ref)
    if not guid:
        return None
    if builtin_shaders.is_builtin_guid(guid):
        info = builtin_info(guid, fid)
        return info[1] if info else f'<built-in fileID {fid}>'
    info = idx.shader_info(guid, fid) if idx is not None else None
    if info is not None and info.name:
        return info.name
    return PACKAGE_SHADER_GUIDS.get(guid)


def sub_asset_names(path):
    """{fileID: tên} của sub-asset trong .meta (core.guid_index.sub_asset_names)."""
    return guid_index.sub_asset_names(path)


_LOCAL = {}


def _local_index(tree):
    """(id(UnityFile), fileID) -> [(node, 'GameObject' | 'Transform' | Component)] cho mọi object của cây,
    kể cả object lấy từ prefab nguồn (fileID của chúng là fileID trong file prefab đó)."""
    key = id(tree)
    if key not in _LOCAL:
        out = {}
        for n in tree.nodes():
            f = id(n.file) if n.file is not None else None
            if n.go_id:
                out.setdefault((f, n.go_id), []).append((n, 'GameObject'))
            if n.tr_id:
                out.setdefault((f, n.tr_id), []).append((n, 'Transform'))
            for c in n.components:
                out.setdefault((id(c.file), c.file_id), []).append((n, c))
        files = {}
        for n in tree.nodes():
            for f in [n.file] + [c.file for c in n.components]:
                if f is not None and getattr(f, 'path', None):
                    files.setdefault(os.path.normcase(os.path.abspath(f.path)), f)
        _LOCAL.clear()
        _LOCAL[key] = (tree, out, files)
    return _LOCAL[key][1]


def _file_of(tree, path):
    _local_index(tree)
    return _LOCAL[id(tree)][2].get(os.path.normcase(os.path.abspath(path))) if path else None


def _ancestors(node):
    out = []
    while node is not None:
        out.append(node)
        node = node.parent
    return out


def resolve_local(tree, context, fid, idx=None):
    """Object mà reference {fileID: fid} (không có guid) của component `context` trỏ tới -> (node, kind) hoặc None.

    fileID là id trong file định nghĩa `context` (scene, hoặc prefab nguồn của instance). Cùng prefab được đặt
    nhiều lần thì chọn bản gần `context` nhất trong cây. fileID là object stripped (thuộc prefab lồng) thì đi
    theo m_CorrespondingSourceObject sang prefab nguồn (cần `idx` để đổi guid ra file)."""
    mine = {id(n): k for k, n in enumerate(_ancestors(context.node))}

    def closeness(cand):
        for n in _ancestors(cand[0]):
            if id(n) in mine:
                return -mine[id(n)]
        return -len(mine) - 1

    def follow(uf, fid):
        depth = 0
        while uf is not None and fid and depth < 16:
            cands = _local_index(tree).get((id(uf), fid)) or []
            if cands:
                return max(cands, key=closeness) if len(cands) > 1 else cands[0]
            doc = uf.get(fid)
            if doc is None or not doc.stripped or idx is None:
                return None
            src = doc.body.get('m_CorrespondingSourceObject')
            fid, path = uy.ref_id(src), idx.get(uy.ref_guid(src) or '')
            uf, depth = _file_of(tree, path), depth + 1
        return None

    # Giá trị bị override (m_Modifications.objectReference) mang fileID của file chứa PrefabInstance: thử tiếp
    # file của các node cha (instance ngoài, rồi scene).
    tried = set()
    for uf in [context.file] + [n.file for n in _ancestors(context.node)] + [tree.file]:
        if uf is None or id(uf) in tried:
            continue
        tried.add(id(uf))
        hit = follow(uf, fid)
        if hit is not None:
            return hit
    return None


def ref_label(value, idx=None, tree=None, context=None):
    """Nhãn ngắn của reference: '' (fileID 0), asset (đường dẫn tương đối / built-in), object trong file.
    Sub-asset (sprite trong texture Multiple, mesh trong FBX) thêm ' [tên]' lấy từ .meta."""
    fid = uy.ref_id(value)
    guid = uy.ref_guid(value)
    if guid:
        if builtin_shaders.is_builtin_guid(guid):
            return builtin_label(guid, fid)
        if idx is not None:
            label = idx.describe(guid, fid)        # sub-asset: ' [tên]' theo .meta (core.guid_index)
            if label.startswith('<không tìm thấy') and guid in PACKAGE_SHADER_GUIDS:
                return f'<shader package {PACKAGE_SHADER_GUIDS[guid]}>'
            return label
        return f'<guid {guid}>'
    if not fid:
        return ''
    if tree is not None and context is not None and getattr(context, 'node', None) is not None:
        hit = resolve_local(tree, context, fid, idx)
        if hit is not None:
            node, what = hit
            kind = what if isinstance(what, str) else unity_tree.script_label(what, idx)
            return f'-> {node.path()} ({kind})'
    if tree is not None and (context is None or getattr(context, 'file', None) is tree.file):
        comp = tree.comp_map.get(fid)
        if comp is not None:
            return f'-> {comp.node.path()} ({unity_tree.script_label(comp, idx)})'
        node = tree.node_of(fid)
        if node is not None:
            kind = 'GameObject' if fid in tree.go_map else 'Transform'
            return f'-> {node.path()} ({kind})'
    src = getattr(context, 'file', None)
    if tree is not None and src is not None and src is not tree.file and getattr(src, 'path', None):
        return f'-> &{fid} (trong {os.path.basename(src.path)}, không có trong cây)'
    return f'-> &{fid}'


# ---------------------------------------------------------------- in body YAML

def _scalar(v):
    if v is None:
        return ''
    s = str(v)
    if '\n' in s or s != s.strip():
        return repr(s)
    return s


def _is_flow(v):
    return isinstance(v, dict) and len(v) <= 8 and all(not isinstance(x, (dict, list)) for x in v.values())


def _flow(v):
    return '{' + ', '.join(f'{k}: {_scalar(x)}' for k, x in v.items()) + '}'


def _inline(x):
    if isinstance(x, dict):
        return _flow(x) if _is_flow(x) else '{...}'
    if isinstance(x, list):
        return '[' + ', '.join(_inline(i) for i in x[:8]) + (', ...]' if len(x) > 8 else ']')
    return _scalar(x)


def dump_body(body, idx=None, tree=None, skip=NOISE_KEYS, indent='    ', max_items=50, marks=None, context=None):
    """Body YAML (dict đã parse) -> list dòng kiểu Unity. Reference có chú thích '# ...'; list dài cắt ở
    `max_items` (0 = không cắt). `marks`: tập key cấp 1 cần đánh dấu '(override)'. `context`: component chứa
    body, để tra reference cục bộ trong đúng file định nghĩa nó (prefab nguồn của instance)."""

    def note(v):
        if is_ref(v):
            label = ref_label(v, idx, tree, context)
            return f'  # {label}' if label else ''
        return ''

    def block(d, pad, top=False):
        out = []
        for k, x in d.items():
            if top and (k in skip or (k == 'm_Name' and x in (None, ''))):
                continue
            mark = '  # (override)' if top and marks and k in marks else ''
            if isinstance(x, dict) and x and not _is_flow(x):
                out.append(f'{pad}{k}:{mark}')
                out.extend(block(x, pad + '  '))
            elif isinstance(x, list) and x:
                out.append(f'{pad}{k}:{mark}')
                out.extend(seq(x, pad))
            else:
                text = _flow(x) if isinstance(x, dict) and x else ('{}' if isinstance(x, dict)
                                                                  else '[]' if isinstance(x, list) else _scalar(x))
                out.append(f'{pad}{k}: {text}{note(x)}{mark}'.rstrip() if not mark and not note(x)
                           else f'{pad}{k}: {text}{note(x)}{mark}')
        return out

    def seq(items, pad):
        out = []
        shown = items if not max_items or len(items) <= max_items else items[:max_items]
        for item in shown:
            if isinstance(item, dict) and item and not _is_flow(item):
                sub = block(item, pad + '  ')
                if sub:
                    sub[0] = pad + '- ' + sub[0][len(pad) + 2:]
                out.extend(sub)
            else:
                out.append(f'{pad}- {_inline(item)}{note(item)}')
        if len(shown) < len(items):
            out.append(f'{pad}  ... (+{len(items) - len(shown)} mục, tăng --max-items)')
        return out

    return block(body or {}, indent, top=True)


def changed_keys(comp):
    """Key cấp 1 của body component khác bản gốc (do m_Modifications của prefab instance)."""
    own = getattr(comp, '_body', None)
    if own is None:
        return set()
    base = comp.doc.body
    return {k for k in set(own) | set(base) if own.get(k) != base.get(k)}
