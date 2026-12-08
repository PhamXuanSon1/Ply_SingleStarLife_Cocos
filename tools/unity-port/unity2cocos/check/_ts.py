"""Đọc nhanh script TypeScript của dự án Cocos (không cần node): import, class, @ccclass, chỗ dùng lúc nạp module.

Không phải parser TS đầy đủ: một lexer (bỏ comment, chuỗi, template, regex) và một bộ duyệt ngoặc đủ để biết
- các import/export ... from (kể cả `import type`, `import { type X }`), dòng của chúng;
- các class: tên, base (`extends A.B`), decorator @ccclass('Tên');
- mỗi định danh được dùng LÚC NẠP MODULE hay để sau: dùng ở top-level, trong tham số decorator, sau `extends`,
  trong khởi tạo `static` là lúc nạp; trong thân hàm/method, khởi tạo field thường, giá trị mặc định của tham số
  là để sau. Phần chú thích kiểu (`: T`, `as T`, interface, type) bị bỏ qua.
Dùng chung cho check-scripts (vòng import, Component/file) và validate (tên @ccclass của class không phải Component).
"""
import collections
import os
import re

from ..core.cli import UserError

Token = collections.namedtuple('Token', 'kind value line nl')
Import = collections.namedtuple('Import', 'spec names type_only line kind')
Import.__doc__ = """names: [(tên local, tên export hoặc '*' / 'default', chỉ là kiểu)];
kind: import | side-effect | export-from."""
Use = collections.namedtuple('Use', 'name line why imm')
Use.__doc__ = """why: extends | decorator | static | top-level | deferred; imm: True nếu chạy lúc nạp module."""


class ClassDecl:
    def __init__(self, name, line, top_level):
        self.name = name
        self.line = line
        self.top_level = top_level
        self.base = None          # chuỗi 'A' hoặc 'ns.A'
        self.ccclass = False
        self.ccname = None        # tham số chuỗi của @ccclass('...')
        self.decorators = []
        self.exported = False
        self.default = False

    def __repr__(self):
        return f'ClassDecl({self.name!r}, base={self.base!r}, ccclass={self.ccclass}, ccname={self.ccname!r})'


_P3 = ('===', '!==', '...', '**=', '<<=', '>>=', '&&=', '||=', '??=', '>>>')
_P2 = ('=>', '==', '!=', '<=', '>=', '&&', '||', '??', '?.', '++', '--', '+=', '-=', '*=', '/=', '%=', '&=', '|=',
       '^=', '**', '<<', '>>')
_REGEX_KW = {'return', 'typeof', 'case', 'do', 'else', 'in', 'of', 'new', 'delete', 'void', 'throw', 'instanceof',
             'yield', 'await'}
KEYWORDS = {
    'abstract', 'any', 'as', 'async', 'await', 'boolean', 'break', 'case', 'catch', 'class', 'const', 'constructor',
    'continue', 'debugger', 'declare', 'default', 'delete', 'do', 'else', 'enum', 'export', 'extends', 'false',
    'finally', 'for', 'from', 'function', 'get', 'if', 'implements', 'import', 'in', 'instanceof', 'interface', 'is',
    'keyof', 'let', 'module', 'namespace', 'never', 'new', 'null', 'number', 'object', 'of', 'override', 'private',
    'protected', 'public', 'readonly', 'return', 'set', 'static', 'string', 'super', 'switch', 'symbol', 'this',
    'throw', 'true', 'try', 'type', 'typeof', 'undefined', 'unknown', 'var', 'void', 'while', 'with', 'yield',
    'satisfies', 'accessor', 'global', 'asserts', 'infer', 'unique', 'bigint', 'out',
}
_CLASS_MODIFIERS = {'public', 'private', 'protected', 'readonly', 'abstract', 'declare', 'override', 'async',
                    'get', 'set', 'accessor', '*'}
# token không thể kết thúc một biểu thức / bắt đầu dòng mới mà vẫn nối với dòng trước (quy tắc ASI gần đúng)
_CONT_END = {'=', ',', '(', '[', '{', '.', '?.', '?', ':', '=>', '+', '-', '*', '/', '%', '&&', '||', '??', '|', '&',
             '<', '>', '==', '===', '!=', '!==', '<=', '>=', '!', '...', '+=', '-=', '*=', '/='}
_CONT_START = {'.', '?.', ')', ']', ',', '=>', '?', ':', '=', '&&', '||', '??', '+', '*', '/', '%', '|', '&', '==',
               '===', '!=', '!==', 'as', 'satisfies', 'instanceof', 'in'}
_ID_START = re.compile(r'[A-Za-z_$À-￿]')
_ID_CHARS = re.compile(r'[\w$À-￿]*')
_NUM = re.compile(r'(?:0[xXbBoO][\da-fA-F_]+n?|(?:\d[\d_]*\.?[\d_]*|\.\d[\d_]*)(?:[eE][+-]?\d+)?n?)')


def tokenize(text):
    """Danh sách Token: kind id | str | num | punct | regex. Bỏ comment; template literal là một token str."""
    out = []
    i, n, line, nl = 0, len(text), 1, False
    prev = None

    def regex_ok():
        if prev is None:
            return True
        if prev.kind == 'punct':
            return prev.value not in (')', ']', '}')
        return prev.kind == 'id' and prev.value in _REGEX_KW

    def skip_template(j, exprs=None):
        """j trỏ sau dấu `; trả về vị trí sau dấu ` đóng và số dòng đã qua. exprs: nhận (đầu, cuối) mỗi ${...}."""
        lines = 0
        while j < n:
            c = text[j]
            if c == '\\':
                j += 2
                continue
            if c == '\n':
                lines += 1
            if c == '`':
                return j + 1, lines
            if c == '$' and j + 1 < n and text[j + 1] == '{':
                start = j + 2
                j, more = skip_braces(j + 2)
                lines += more
                if exprs is not None:
                    exprs.append((start, j - 1))
                continue
            j += 1
        return n, lines

    def skip_string(j, q):
        lines = 0
        while j < n:
            c = text[j]
            if c == '\\':
                if j + 1 < n and text[j + 1] == '\n':
                    lines += 1
                j += 2
                continue
            if c == q:
                return j + 1, lines
            if c == '\n':     # chuỗi chưa đóng: dừng ở cuối dòng
                return j, lines
            j += 1
        return n, lines

    def skip_braces(j):
        depth, lines = 1, 0
        while j < n and depth:
            c = text[j]
            if c == '\n':
                lines += 1
            if c in '\'"':
                j, more = skip_string(j + 1, c)
                lines += more
                continue
            if c == '`':
                j, more = skip_template(j + 1)
                lines += more
                continue
            if c == '/' and j + 1 < n and text[j + 1] in '/*':
                end = text.find('\n', j) if text[j + 1] == '/' else text.find('*/', j + 2)
                end = n if end < 0 else (end if text[j + 1] == '/' else end + 2)
                lines += text.count('\n', j, end)
                j = end
                continue
            if c == '{':
                depth += 1
            elif c == '}':
                depth -= 1
            j += 1
        return j, lines

    while i < n:
        c = text[i]
        if c == '\n':
            line += 1
            nl = True
            i += 1
            continue
        if c in ' \t\r\f\v﻿ ':
            i += 1
            continue
        if c == '/' and i + 1 < n and text[i + 1] == '/':
            j = text.find('\n', i)
            i = n if j < 0 else j
            continue
        if c == '/' and i + 1 < n and text[i + 1] == '*':
            j = text.find('*/', i + 2)
            j = n if j < 0 else j + 2
            line += text.count('\n', i, j)
            nl = nl or '\n' in text[i:j]
            i = j
            continue
        start_line = line
        if c in '\'"':
            j, more = skip_string(i + 1, c)
            tok = Token('str', text[i + 1:j - 1] if j <= n and text[j - 1:j] == c else text[i + 1:j], start_line, nl)
            line += more
            i = j
        elif c == '`':
            exprs = []
            j, more = skip_template(i + 1, exprs)
            tok = Token('str', None, start_line, nl)
            out.append(tok)
            # biểu thức trong ${...} vẫn là chỗ dùng giá trị: tách token riêng, giữ số dòng
            for a, b in exprs:
                base_line = start_line + text.count('\n', i, a)
                out.extend(Token(t.kind, t.value, t.line - 1 + base_line, t.nl) for t in tokenize(text[a:b]))
            line += more
            i = j
            prev = tok
            nl = False
            continue
        elif _ID_START.match(c):
            m = _ID_CHARS.match(text, i + 1)
            tok = Token('id', text[i:m.end()], start_line, nl)
            i = m.end()
        elif c.isdigit() or (c == '.' and i + 1 < n and text[i + 1].isdigit()):
            m = _NUM.match(text, i)
            end = m.end() if m and m.end() > i else i + 1
            tok = Token('num', text[i:end], start_line, nl)
            i = end
        elif c == '/' and regex_ok():
            j, in_class = i + 1, False
            while j < n and text[j] != '\n':
                if text[j] == '\\':
                    j += 2
                    continue
                if text[j] == '[':
                    in_class = True
                elif text[j] == ']':
                    in_class = False
                elif text[j] == '/' and not in_class:
                    break
                j += 1
            j += 1
            while j < n and (text[j].isalnum() or text[j] == '_'):
                j += 1
            tok = Token('regex', text[i:j], start_line, nl)
            i = j
        else:
            for cand in _P3 + _P2:
                if text.startswith(cand, i):
                    break
            else:
                cand = c
            if cand == '?.' and i + 2 < n and text[i + 2].isdigit():
                cand = '?'
            tok = Token('punct', cand, start_line, nl)
            i += len(cand)
        out.append(tok)
        prev = tok
        nl = False
    return out


class Frame:
    __slots__ = ('kind', 'imm', 'why', 'close', 'tern', 'depth', 'until_brace', 'cls', 'static', 'mode',
                 'deco', 'deco_first', 'params', 'decl', 'fn_next', 'fn_head', 'head', 'start', 'use_start')

    def __init__(self, kind, imm, why, close=None):
        self.kind = kind
        self.imm = imm
        self.why = why
        self.close = close
        self.tern = 0            # số '?' của toán tử ba ngôi đang chờ ':'
        self.depth = 0           # độ sâu ngoặc bên trong frame kiểu (type)
        self.until_brace = False
        self.cls = None          # ClassDecl của frame class
        self.static = False
        self.mode = 'start'
        self.deco = None         # paren của decorator: tên decorator
        self.deco_first = None
        self.params = False
        self.decl = None         # let/const/var: 'name' | 'init'
        self.fn_next = False     # '{' kế tiếp là thân hàm
        self.fn_head = None      # vị trí từ khoá `function` của hàm sắp mở thân (để nhận IIFE)
        self.head = None         # frame fn/arrow: vị trí đầu biểu thức hàm (`function`, `(` tham số, tên tham số)
        self.start = None        # frame paren: vị trí dấu '('
        self.use_start = 0       # số Use lúc mở frame


class Module:
    """Kết quả phân tích một file .ts."""

    def __init__(self, path, rel):
        self.path = path
        self.rel = rel
        self.imports = []
        self.classes = []
        self.exports = {}         # tên export -> tên local
        self.export_from = []     # (tên export, tên trong module nguồn, spec)
        self.uses = []
        self.warnings = []

    @property
    def stem(self):
        name = os.path.basename(self.path)
        return name[:-3] if name.endswith('.ts') else name

    def bindings(self):
        """{tên local: (Import, tên export)} của mọi import không phải chỉ kiểu."""
        out = {}
        for imp in self.imports:
            if imp.type_only:
                continue
            for local, imported, is_type in imp.names:
                if not is_type:
                    out[local] = (imp, imported)
        return out

    def runtime_imports(self):
        """Import còn lại sau khi biên dịch (như Babel preset-typescript mà Creator dùng): `import type`, và import
        mà mọi binding không được dùng làm giá trị (chỉ làm kiểu hoặc không dùng) bị bỏ; import './x' và
        export ... from giữ nguyên."""
        used = {u.name for u in self.uses}
        out = []
        for imp in self.imports:
            if imp.type_only:
                continue
            if imp.kind == 'import' and not any(not t and local in used for local, _e, t in imp.names):
                continue
            if imp.kind == 'export-from' and imp.names and all(t for _l, _e, t in imp.names):
                continue
            out.append(imp)
        return out

    def class_by_name(self, name):
        for c in self.classes:
            if c.name == name and c.top_level:
                return c
        return None


def _match(toks, i, value):
    return i < len(toks) and toks[i].kind == 'punct' and toks[i].value == value


def _is(tok, value):
    return tok is not None and tok.value == value and tok.kind in ('punct', 'id')


def _skip_balanced(toks, i, open_, close):
    """i trỏ vào dấu mở; trả về vị trí sau dấu đóng tương ứng."""
    depth = 0
    n = len(toks)
    while i < n:
        t = toks[i]
        if t.kind == 'punct':
            if t.value == open_:
                depth += 1
            elif t.value == close:
                depth -= 1
                if depth == 0:
                    return i + 1
            elif open_ == '<' and t.value == '>>':
                depth -= 2
                if depth <= 0:
                    return i + 1
        i += 1
    return n


def _skip_type_expr(toks, i):
    """Bỏ một biểu thức kiểu ngắn (sau `as`/`satisfies`): A.B<...>[] | {...} | (...) | 'lit'."""
    n = len(toks)
    while i < n:
        t = toks[i]
        if t.kind == 'punct' and t.value == '{':
            i = _skip_balanced(toks, i, '{', '}')
        elif t.kind == 'punct' and t.value == '(':
            i = _skip_balanced(toks, i, '(', ')')
        elif t.kind in ('id', 'str', 'num'):
            i += 1
            while _match(toks, i, '.') and i + 1 < n and toks[i + 1].kind == 'id':
                i += 2
        else:
            break
        if _match(toks, i, '<'):
            i = _skip_balanced(toks, i, '<', '>')
        while _match(toks, i, '[') and _match(toks, i + 1, ']'):
            i += 2
        if _match(toks, i, '|') or _match(toks, i, '&'):
            i += 1
            continue
        break
    return i


def _statement_end(toks, i):
    """Bỏ một câu lệnh (type X = ..., declare ...): tới ';' ở độ sâu 0 hoặc xuống dòng hết biểu thức."""
    depth = 0
    n = len(toks)
    start = i
    while i < n:
        t = toks[i]
        if t.kind == 'punct':
            if t.value in ('(', '[', '{'):
                depth += 1
            elif t.value in (')', ']', '}'):
                if depth == 0:
                    return i
                depth -= 1
                if depth == 0 and t.value == '}' and i + 1 < n and toks[i + 1].nl and \
                        toks[start].value in ('declare', 'namespace', 'module', 'global'):
                    return i + 1
            elif t.value == ';' and depth == 0:
                return i + 1
        if i > start and depth == 0 and t.nl and toks[i - 1].value not in _CONT_END and t.value not in _CONT_START:
            return i
        i += 1
    return n


def _parse_import(toks, i, mod):
    """toks[i] = 'import' ở đầu câu lệnh. Trả về vị trí sau câu import."""
    n = len(toks)
    line = toks[i].line
    j = i + 1
    type_only = False
    if j < n and toks[j].kind == 'id' and toks[j].value == 'type' and j + 1 < n and \
            not (toks[j + 1].kind == 'id' and toks[j + 1].value == 'from') and not _match(toks, j + 1, ','):
        type_only = True
        j += 1
    if j < n and toks[j].kind == 'str':
        mod.imports.append(Import(toks[j].value, [], False, line, 'side-effect'))
        return j + 1 + (1 if _match(toks, j + 1, ';') else 0)
    names = []
    while j < n:
        t = toks[j]
        if t.kind == 'id' and t.value == 'from':
            break
        if t.kind == 'punct' and t.value == '*':
            if j + 2 < n and toks[j + 1].value == 'as':
                names.append((toks[j + 2].value, '*', type_only))
                j += 3
                continue
        elif t.kind == 'punct' and t.value == '{':
            j += 1
            while j < n and not _match(toks, j, '}'):
                is_type = type_only
                if toks[j].kind == 'id' and toks[j].value == 'type' and j + 1 < n and toks[j + 1].kind in ('id', 'str') \
                        and not (toks[j + 1].value == 'as' and not (j + 2 < n and toks[j + 2].kind == 'id')):
                    is_type = True
                    j += 1
                if toks[j].kind in ('id', 'str'):
                    imported = toks[j].value
                    local = imported
                    if j + 2 < n and toks[j + 1].value == 'as' and toks[j + 2].kind == 'id':
                        local = toks[j + 2].value
                        j += 2
                    names.append((local, imported, is_type))
                j += 1
            j += 1
            continue
        elif t.kind == 'id':
            names.append((t.value, 'default', type_only))
        elif t.kind == 'punct' and t.value == ';':
            return j + 1     # import X = require(...) hoặc cú pháp lạ: bỏ
        j += 1
    if j + 1 < n and toks[j + 1].kind == 'str':
        mod.imports.append(Import(toks[j + 1].value, names, type_only, line, 'import'))
        j += 2
    else:
        mod.warnings.append(f'dòng {line}: không đọc được câu import')
    if _match(toks, j, ';'):
        j += 1
    return j


def _parse_export_clause(toks, i, mod):
    """toks[i] = '{' hoặc '*' sau `export [type]`. Trả về vị trí sau câu (gồm `from '...'` nếu có)."""
    n = len(toks)
    line = toks[i].line
    type_only = i > 0 and toks[i - 1].value == 'type'
    pairs = []
    j = i
    if toks[j].value == '*':
        j += 1
        exported = '*'
        if j + 1 < n and toks[j].value == 'as':
            exported = toks[j + 1].value
            j += 2
        pairs.append((exported, '*', type_only))
    else:
        j += 1
        while j < n and not _match(toks, j, '}'):
            is_type = type_only
            if toks[j].value == 'type' and j + 1 < n and toks[j + 1].kind in ('id', 'str') and toks[j + 1].value != 'as':
                is_type = True
                j += 1
            if toks[j].kind in ('id', 'str'):
                local = toks[j].value
                exported = local
                if j + 2 < n and toks[j + 1].value == 'as':
                    exported = toks[j + 2].value
                    j += 2
                pairs.append((exported, local, is_type))
            j += 1
        j += 1
    if j + 1 < n and toks[j].kind == 'id' and toks[j].value == 'from' and toks[j + 1].kind == 'str':
        spec = toks[j + 1].value
        names = [(exp, loc, t) for exp, loc, t in pairs]
        mod.imports.append(Import(spec, [(f'<re-export {e}>', loc, t) for e, loc, t in names],
                                  type_only, line, 'export-from'))
        for exp, loc, _t in pairs:
            mod.export_from.append((exp, loc, spec))
        j += 2
    else:
        for exp, loc, is_type in pairs:
            if not is_type:
                mod.exports[exp] = loc
    if _match(toks, j, ';'):
        j += 1
    return j


def analyze(text, path='<ts>', rel=None):
    """Phân tích một file TS -> Module."""
    mod = Module(path, rel or path)
    toks = tokenize(text)
    n = len(toks)
    frames = [Frame('top', True, 'top-level')]
    pending_decos = []
    deco_wait = False
    export_next = None        # None | 'named' | 'default'
    i = 0

    def cur():
        return frames[-1]

    def imm_now():
        f = frames[-1]
        if f.kind == 'class':
            return f.imm and f.mode == 'init' and f.static
        return f.imm

    def why_now():
        f = frames[-1]
        if f.kind == 'class':
            return 'static'
        return f.why if f.imm else 'deferred'

    def push(kind, close, imm=None, why=None):
        f = Frame(kind, imm_now() if imm is None else imm, why or why_now(), close)
        f.use_start = len(mod.uses)
        frames.append(f)
        return f

    owner_of = {}             # chỉ số Use -> frame hàm/class trong cùng lúc ghi (để đổi khi hàm là IIFE)

    def owner():
        for fr in reversed(frames):
            if fr.kind in ('fn', 'arrow', 'class'):
                return fr
        return frames[0]

    def add_use(use):
        owner_of[len(mod.uses)] = owner()
        mod.uses.append(use)

    def record(tok):
        add_use(Use(tok.value, tok.line, why_now() if imm_now() else 'deferred', imm_now()))

    def close_iife(fr, after):
        """Frame hàm `fr` vừa đóng; toks[after] là token ngay sau nó. Hàm bọc ngoặc và gọi ngay
        (`(() => {...})()`, `(function () {...})()`, `(function () {...}())`) chạy lúc frame cha chạy: dùng bên trong
        (trừ hàm lồng chưa gọi) theo frame cha. Ở top-level -> load-time."""
        parent = cur()
        if fr.head is None or parent.kind != 'paren' or parent.start is None:
            return
        j = fr.head - 1
        if j >= 0 and toks[j].kind == 'id' and toks[j].value == 'async':
            j -= 1
        if j != parent.start:
            return
        # ngoặc gọi hàm `foo(function () {...})(x)`: hàm là callback, không biết lúc nào chạy -> giữ 'deferred'
        before = toks[j - 1] if j > 0 else None
        if before is not None and (
                (before.kind == 'id' and (before.value not in KEYWORDS or before.value in ('super', 'import', 'this')))
                or (before.kind == 'punct' and before.value in (')', ']', '?.', '>')) or before.kind == 'str'):
            return
        if not ((_match(toks, after, ')') and _match(toks, after + 1, '(')) or
                (fr.kind == 'fn' and _match(toks, after, '('))):
            return
        new_owner = owner()
        imm, why = imm_now(), why_now()
        for k in range(fr.use_start, len(mod.uses)):
            if owner_of.get(k) is fr:
                owner_of[k] = new_owner
                if imm:
                    mod.uses[k] = mod.uses[k]._replace(imm=True, why=why)

    def arrow_head(k):
        """toks[k] = '=>': vị trí đầu danh sách tham số của arrow."""
        if k > 0 and _match(toks, k - 1, ')'):
            depth = 0
            j = k - 1
            while j >= 0:
                if toks[j].kind == 'punct':
                    if toks[j].value == ')':
                        depth += 1
                    elif toks[j].value == '(':
                        depth -= 1
                        if depth == 0:
                            return j
                j -= 1
            return None
        return k - 1 if k > 0 and toks[k - 1].kind == 'id' else None

    def class_member_end(f):
        f.static = False
        f.mode = 'start'

    def parse_class(i, f_ctx):
        """toks[i] = 'class'. Trả về (vị trí '{' thân class hoặc n, ClassDecl)."""
        line = toks[i].line
        j = i + 1
        name = None
        if j < n and toks[j].kind == 'id' and toks[j].value not in ('extends', 'implements'):
            name = toks[j].value
            j += 1
        decl = ClassDecl(name, line, top_level=(len(frames) == 1))
        if _match(toks, j, '<'):
            j = _skip_balanced(toks, j, '<', '>')
        if j < n and toks[j].kind == 'id' and toks[j].value == 'extends':
            j += 1
            parts = []
            if j < n and toks[j].kind == 'id':
                record_tok = toks[j]
                parts.append(toks[j].value)
                j += 1
                while _match(toks, j, '.') and j + 1 < n and toks[j + 1].kind == 'id':
                    parts.append(toks[j + 1].value)
                    j += 2
                if f_ctx:
                    add_use(Use(record_tok.value, record_tok.line, 'extends', True))
                else:
                    add_use(Use(record_tok.value, record_tok.line, 'deferred', False))
            decl.base = '.'.join(parts) if parts else None
            if _match(toks, j, '<'):
                j = _skip_balanced(toks, j, '<', '>')
            if _match(toks, j, '('):       # extends Mixin(Base): chỉ ghi tên hàm
                k = j
                j = _skip_balanced(toks, j, '(', ')')
                for t in toks[k:j]:
                    if t.kind == 'id' and t.value not in KEYWORDS:
                        add_use(Use(t.value, t.line, 'extends' if f_ctx else 'deferred', bool(f_ctx)))
        while j < n and not _match(toks, j, '{'):
            j += 1
        return j, decl

    while i < n:
        t = toks[i]
        f = cur()
        prev = toks[i - 1] if i else None
        v = t.value if t.kind == 'punct' else None

        # ---- frame kiểu: bỏ qua tới hết chú thích kiểu ----
        if f.kind == 'type':
            if v in ('(', '[', '{', '<'):
                if v == '{' and f.depth == 0 and f.until_brace:
                    frames.pop()
                    cur().fn_next = True
                    continue
                f.depth += 1
            elif v in (')', ']', '}', '>', '>>'):
                if f.depth == 0 and v in (')', ']', '}'):
                    frames.pop()
                    continue
                f.depth = max(0, f.depth - (2 if v == '>>' else 1))
            elif f.depth == 0:
                if v in ('=', ',', ';') or (v == '=>' and not _is(prev, ')')):
                    frames.pop()
                    if v == '=>' and f.until_brace:
                        pass
                    continue
                if t.nl and prev is not None and prev.value not in _CONT_END and \
                        (t.kind != 'punct' or t.value not in ('|', '&', '.', '[', '<', '=>', '?', ':')):
                    frames.pop()
                    continue
            i += 1
            continue

        # ---- arrow có thân là biểu thức: chạy lúc gọi ----
        if f.kind == 'arrow':
            if v in (',', ';', ')', ']', '}') or (t.nl and prev is not None and prev.value not in _CONT_END and
                                                   t.value not in _CONT_START):
                frames.pop()
                close_iife(f, i)
                continue

        # ---- class body ----
        if f.kind == 'class':
            if v == '}':
                frames.pop()
                i += 1
                continue
            if t.nl and f.mode in ('key', 'init') and prev is not None and prev.value not in _CONT_END and \
                    t.value not in _CONT_START:
                class_member_end(f)
            if v == ';':
                class_member_end(f)
                i += 1
                continue
            if v == '@':
                j = i + 1
                name = None
                while j < n and toks[j].kind == 'id':
                    name = toks[j].value
                    if _match(toks, j + 1, '.'):
                        j += 2
                    else:
                        j += 1
                        break
                if _match(toks, j, '('):
                    p = push('paren', ')', imm=f.imm, why='decorator')
                    p.deco = name or '?'
                    i = j + 1
                else:
                    i = j
                continue
            if f.mode == 'start':
                if t.kind == 'id' and t.value == 'static' and not _match(toks, i + 1, '(') and \
                        not _match(toks, i + 1, '=') and not _match(toks, i + 1, ':'):
                    f.static = True
                    if _match(toks, i + 1, '{'):
                        push('block', '}', imm=f.imm, why='static')
                        i += 2
                        continue
                    i += 1
                    continue
                if t.kind == 'id' and t.value in _CLASS_MODIFIERS and i + 1 < n and \
                        (toks[i + 1].kind in ('id', 'str', 'num') or toks[i + 1].value in ('[', '*', '#')):
                    i += 1
                    continue
                if v == '[':
                    push('bracket', ']', imm=f.imm, why='decorator')
                    f.mode = 'key'
                    i += 1
                    continue
                if t.kind in ('id', 'str', 'num') or v in ('#', '*'):
                    f.mode = 'key'
                    i += 1
                    continue
            if f.mode == 'key':
                if v in ('?', '!'):
                    i += 1
                    continue
                if v == ':':
                    push('type', None, imm=False, why='deferred')
                    i += 1
                    continue
                if v == '=':
                    f.mode = 'init'
                    i += 1
                    continue
                if v in ('(', '<'):
                    if v == '<':
                        i = _skip_balanced(toks, i, '<', '>')
                        continue
                    p = push('paren', ')', imm=False, why='deferred')
                    p.params = True
                    f.mode = 'method'
                    i += 1
                    continue
            if f.mode == 'method':
                if v == ':':
                    tf = push('type', None, imm=False, why='deferred')
                    tf.until_brace = True
                    i += 1
                    continue
                if v == '{' or f.fn_next:
                    f.fn_next = False
                    if v == '{':
                        push('fn', '}', imm=False, why='deferred')
                        f.mode = 'member-done'
                        i += 1
                        continue
                if v == ';':
                    class_member_end(f)
                    i += 1
                    continue
            if f.mode == 'member-done':
                class_member_end(f)
                continue
            # mode init (và mọi thứ khác): rơi xuống xử lý biểu thức chung bên dưới

        # ---- đóng ngoặc ----
        if v in (')', ']', '}'):
            if f.kind == 'top':
                i += 1
                continue
            frames.pop()
            if f.deco is not None:
                pending_decos.append((f.deco, f.deco_first))
                deco_wait = True
            parent = cur()
            if f.params:
                parent.fn_next = True if _match(toks, i + 1, '{') or _match(toks, i + 1, ':') else parent.fn_next
            if parent.kind == 'class' and f.kind == 'fn':
                class_member_end(parent)
            if f.kind == 'fn':
                close_iife(f, i + 1)
            i += 1
            continue

        # ---- chuỗi: tham số đầu của decorator ----
        if t.kind == 'str':
            if f.deco is not None and f.deco_first is None and prev is not None and prev.value == '(':
                f.deco_first = t.value
            i += 1
            continue

        if t.kind == 'id':
            word = t.value
            after_dot = prev is not None and prev.kind == 'punct' and prev.value in ('.', '?.')
            # `export type X = ...`, `declare namespace N {...}`: từ khoá đứng sau export/declare vẫn mở câu lệnh
            stmt_start = prev is None or (prev.kind == 'punct' and prev.value in (';', '{', '}')) or \
                (t.nl and (prev.value not in _CONT_END)) or (prev.kind == 'id' and prev.value in ('export', 'declare'))
            if not after_dot:
                if word == 'import' and f.kind in ('top', 'block') and not _match(toks, i + 1, '(') and \
                        not _match(toks, i + 1, '.'):
                    i = _parse_import(toks, i, mod)
                    continue
                if word == 'export' and f.kind == 'top':
                    j = i + 1
                    if j < n and toks[j].value == 'type' and j + 1 < n and toks[j + 1].value in ('{', '*'):
                        j += 1
                    if j < n and toks[j].value in ('{', '*'):
                        i = _parse_export_clause(toks, j, mod)
                        continue
                    if j < n and toks[j].value == 'default':
                        export_next = 'default'
                        i = j + 1
                        if i < n and toks[i].kind == 'id' and _match(toks, i + 1, ';'):
                            mod.exports['default'] = toks[i].value
                        continue
                    if j < n and toks[j].value == '=':      # export = X
                        i = j + 1
                        continue
                    export_next = 'named'
                    i = j
                    continue
                if word in ('interface',) and i + 1 < n and toks[i + 1].kind == 'id':
                    j = i + 1
                    while j < n and not _match(toks, j, '{'):
                        j += 1
                    i = _skip_balanced(toks, j, '{', '}')
                    export_next = None
                    continue
                if word == 'type' and stmt_start and i + 1 < n and toks[i + 1].kind == 'id' and \
                        (_match(toks, i + 2, '=') or _match(toks, i + 2, '<')):
                    i = _statement_end(toks, i)
                    export_next = None
                    continue
                if word == 'declare' and i + 1 < n and toks[i + 1].kind == 'id' and \
                        not _match(toks, i + 1, '('):
                    i = _statement_end(toks, i)
                    export_next = None
                    continue
                if word in ('namespace', 'module') and stmt_start and i + 1 < n and \
                        toks[i + 1].kind in ('id', 'str') and f.kind in ('top', 'block'):
                    if export_next == 'named' and toks[i + 1].kind == 'id':
                        mod.exports[toks[i + 1].value] = toks[i + 1].value
                    export_next = None
                    j = i + 1
                    while j < n and not _match(toks, j, '{'):
                        j += 1
                    push_ns = push('block', '}')
                    push_ns.why = f.why
                    i = j + 1
                    continue
                if word == 'abstract' and i + 1 < n and toks[i + 1].value == 'class':
                    i += 1
                    continue
                if word == 'class':
                    j, decl = parse_class(i, imm_now())
                    for name, first in pending_decos:
                        decl.decorators.append(name)
                        if name == 'ccclass':
                            decl.ccclass = True
                            decl.ccname = first
                    pending_decos = []
                    deco_wait = False
                    if export_next and decl.top_level:
                        decl.exported = True
                        if export_next == 'default':
                            decl.default = True
                            mod.exports['default'] = decl.name or '<default>'
                            if decl.name is None:
                                decl.name = '<default>'
                        else:
                            mod.exports[decl.name] = decl.name
                    export_next = None
                    mod.classes.append(decl)
                    if j < n:
                        cf = push('class', '}', imm=imm_now(), why='static')
                        cf.cls = decl
                        i = j + 1
                    else:
                        i = j
                    continue
                if word in ('function',):
                    f.fn_next = True
                    f.fn_head = i
                    if export_next and i + 1 < n and toks[i + 1].kind == 'id':
                        if export_next == 'named':
                            mod.exports[toks[i + 1].value] = toks[i + 1].value
                    export_next = None
                    i += 1
                    if i < n and toks[i].kind == 'id':
                        i += 1
                    if _match(toks, i, '<'):
                        i = _skip_balanced(toks, i, '<', '>')
                    if _match(toks, i, '('):
                        p = push('paren', ')', imm=False, why='deferred')
                        p.params = True
                        i += 1
                    continue
                if word in ('const', 'let', 'var') and f.kind in ('top', 'block', 'fn'):
                    f.decl = 'name'
                    if word == 'const' and i + 1 < n and toks[i + 1].value == 'enum':
                        i += 1
                    if export_next == 'named':
                        j = i + 1
                        if j < n and toks[j].kind == 'id':
                            mod.exports[toks[j].value] = toks[j].value
                    export_next = None
                    i += 1
                    continue
                if word == 'enum' and i + 1 < n and toks[i + 1].kind == 'id':
                    export_next = None
                    i += 2
                    if _match(toks, i, '{'):
                        push('enum', '}')
                        i += 1
                    continue
                if word in ('as', 'satisfies') and prev is not None and prev.kind in ('id', 'punct', 'str', 'num'):
                    i = _skip_type_expr(toks, i + 1)
                    continue
                if word == 'implements':
                    while i < n and not _match(toks, i, '{'):
                        i += 1
                    continue
                if word in ('if', 'for', 'while', 'switch', 'catch', 'with') and _match(toks, i + 1, '('):
                    p = push('paren', ')')
                    p.until_brace = True      # dấu hiệu: '{' sau ')' là block, không phải hàm
                    i += 2
                    continue
                if word in ('else', 'try', 'finally', 'do') and _match(toks, i + 1, '{'):
                    push('block', '}')
                    i += 2
                    continue
                if word == 'new' or word == 'typeof' or word == 'void' or word == 'delete':
                    i += 1
                    continue
            if deco_wait and f.kind in ('top', 'block') and word not in ('export', 'default', 'abstract', 'class'):
                pending_decos = []
                deco_wait = False
            if export_next and word not in ('async', 'abstract', 'class', 'function'):
                export_next = None
            if after_dot or word in KEYWORDS:
                i += 1
                continue
            # tên thành viên enum: { A = 1, B }
            if f.kind == 'enum' and prev is not None and prev.value in ('{', ','):
                i += 1
                continue
            # khoá của object literal: { key: value }
            if f.kind == 'obj' and _match(toks, i + 1, ':') and f.tern == 0 and \
                    prev is not None and prev.value in ('{', ','):
                i += 1
                continue
            # tên method trong object literal: { foo() {...} }
            if f.kind == 'obj' and _match(toks, i + 1, '(') and prev is not None and prev.value in ('{', ','):
                k = _skip_balanced(toks, i + 1, '(', ')')
                if k < n and toks[k].value in ('{', ':'):
                    i += 1
                    continue
            if f.kind == 'class' and f.mode != 'init':
                i += 1
                continue
            record(t)
            i += 1
            continue

        if t.kind in ('num', 'regex'):
            i += 1
            continue

        # ---- dấu câu ----
        if v == '@':
            j = i + 1
            name = None
            while j < n and toks[j].kind == 'id':
                name = toks[j].value
                if _match(toks, j + 1, '.'):
                    j += 2
                else:
                    j += 1
                    break
            if _match(toks, j, '('):
                p = push('paren', ')', why='decorator' if imm_now() else 'deferred')
                p.deco = name or '?'
                i = j + 1
            else:
                pending_decos.append((name or '?', None))
                deco_wait = True
                i = j
            continue
        if v == '?':
            if not (_match(toks, i + 1, ':') or _match(toks, i + 1, ',') or _match(toks, i + 1, ')')):
                f.tern += 1
            i += 1
            continue
        if v == ':':
            if f.tern > 0:
                f.tern -= 1
            elif _is(prev, ')'):
                tf = push('type', None, imm=False, why='deferred')
                tf.until_brace = True
            elif f.kind == 'obj':
                pass
            elif f.kind in ('top', 'block', 'fn') and f.decl != 'name':
                pass               # nhãn / case X:
            else:
                push('type', None, imm=False, why='deferred')
            i += 1
            continue
        if v == '=':
            if f.decl == 'name':
                f.decl = 'init'
            i += 1
            continue
        if v == ';':
            f.decl = None
            f.tern = 0
            i += 1
            continue
        if v == ',':
            if f.decl == 'init' and f.kind in ('top', 'block', 'fn'):
                f.decl = 'name'
            i += 1
            continue
        if v == '=>':
            head = arrow_head(i)
            if _match(toks, i + 1, '{'):
                push('fn', '}', imm=False, why='deferred').head = head
                i += 2
            else:
                push('arrow', None, imm=False, why='deferred').head = head
                i += 1
            continue
        if v == '(':
            push('paren', ')').start = i
            i += 1
            continue
        if v == '[':
            push('bracket', ']')
            i += 1
            continue
        if v == '{':
            if f.fn_next:
                f.fn_next = False
                push('fn', '}', imm=False, why='deferred').head = f.fn_head
                f.fn_head = None
            elif prev is not None and prev.value == ')' and prev.kind == 'punct':
                # ')' của if/for/while -> block; còn lại (method rút gọn, hàm) -> thân hàm
                push('block' if _closed_control(toks, i - 1) else 'fn', '}',
                     imm=None if _closed_control(toks, i - 1) else False,
                     why=None if _closed_control(toks, i - 1) else 'deferred')
            elif prev is None or prev.value in (';', '{', '}') or (prev.kind == 'id' and prev.value not in KEYWORDS
                                                                  and f.kind != 'obj' and t.nl):
                push('block', '}')
            elif prev.kind == 'punct' or (prev.kind == 'id' and prev.value in ('return', 'yield', 'await', 'in',
                                                                                'of', 'typeof', 'case')):
                push('obj', '}')
            else:
                push('block', '}')
            i += 1
            continue
        if v == '<' and prev is not None and prev.kind == 'id' and _looks_generic_call(toks, i):
            i = _skip_balanced(toks, i, '<', '>')
            continue
        i += 1
    return mod


def _closed_control(toks, close_idx):
    """True nếu dấu ')' ở close_idx đóng ngoặc của if/for/while/switch/catch/with."""
    depth = 0
    j = close_idx
    while j >= 0:
        t = toks[j]
        if t.kind == 'punct':
            if t.value == ')':
                depth += 1
            elif t.value == '(':
                depth -= 1
                if depth == 0:
                    return j > 0 and toks[j - 1].kind == 'id' and toks[j - 1].value in (
                        'if', 'for', 'while', 'switch', 'catch', 'with')
        j -= 1
    return False


def _looks_generic_call(toks, i):
    """`foo<T>(...)` hoặc `new Foo<T>()`: '<' là mở tham số kiểu nếu khớp '>' ngay trước '('."""
    j = _skip_balanced(toks, i, '<', '>')
    if j >= len(toks) or j - i > 40:
        return False
    for t in toks[i + 1:j - 1]:
        if t.kind == 'punct' and t.value in (';', '{', '}', '=', '&&', '||', '(', ')'):
            return False
    return _match(toks, j, '(')


# ---------------------------------------------------------------------------
# dự án: đọc mọi script, giải base class, tập Component của engine
# ---------------------------------------------------------------------------
# Component của engine hay được kế thừa (dùng khi không có khai báo của editor)
FALLBACK_CC_COMPONENTS = {
    'Component', 'Renderer', 'ModelRenderer', 'MeshRenderer', 'SkinnedMeshRenderer', 'UIRenderer', 'Renderable2D',
    'Sprite', 'Label', 'RichText', 'Graphics', 'Mask', 'UITransform', 'UIOpacity', 'Widget', 'Layout', 'Button',
    'Toggle', 'ToggleContainer', 'Slider', 'ProgressBar', 'ScrollView', 'ScrollBar', 'PageView', 'EditBox', 'Canvas',
    'Camera', 'Light', 'DirectionalLight', 'SphereLight', 'SpotLight', 'Animation', 'SkeletalAnimation',
    'AudioSource', 'ParticleSystem', 'ParticleSystem2D', 'Collider', 'BoxCollider', 'SphereCollider',
    'MeshCollider', 'RigidBody', 'Collider2D', 'RigidBody2D', 'Billboard', 'Line', 'UIMeshRenderer', 'BlockInputEvents',
    'SafeArea', 'VideoPlayer', 'WebView', 'LabelOutline', 'LabelShadow', 'UIStaticBatch', 'UICoordinateTracker',
    'animation.AnimationController', 'AnimationController',
}
_CC_CLASS_RE = re.compile(r'^\s*export\s+(?:declare\s+)?(?:abstract\s+)?class\s+(\w+)(?:\s*<[^{]*?>)?\s+extends\s+'
                          r'([\w.$]+)', re.M)
_CC_ALIAS_RE = re.compile(r'export\s*\{([^}]*)\}\s*from\s*["\']cc["\']')
_REF_PATH_RE = re.compile(r'<reference\s+path\s*=\s*"([^"]+)"')


def engine_declarations(project_root=None, engine_dir=None):
    """Đường dẫn cc.d.ts của engine: theo temp/declarations/cc.d.ts của dự án (do editor sinh) hoặc <engine>/bin."""
    if project_root:
        local = os.path.join(project_root, 'temp', 'declarations', 'cc.d.ts')
        if os.path.isfile(local):
            with open(local, encoding='utf-8', errors='replace') as fh:
                text = fh.read()
            m = _REF_PATH_RE.search(text)
            if m and os.path.isfile(m.group(1)):
                return m.group(1)
            if 'export class Component' in text:
                return local
    if engine_dir:
        cand = os.path.join(engine_dir, 'bin', '.declarations', 'cc.d.ts')
        if os.path.isfile(cand):
            return cand
    return None


def cc_components(decl_path):
    """Tập tên class của 'cc' là Component (đọc chuỗi extends trong cc.d.ts). Không có file -> FALLBACK."""
    if not decl_path:
        return set(FALLBACK_CC_COMPONENTS), False
    with open(decl_path, encoding='utf-8', errors='replace') as fh:
        text = fh.read()
    parent = {}
    for name, base in _CC_CLASS_RE.findall(text):
        parent.setdefault(name, base.split('.')[-1])
    comps = set()

    def is_comp(name, depth=0):
        if name == 'Component':
            return True
        if depth > 30 or name not in parent:
            return False
        return is_comp(parent[name], depth + 1)
    for name in parent:
        if is_comp(name):
            comps.add(name)
    comps.add('Component')
    for block in _CC_ALIAS_RE.findall(text):
        for part in block.split(','):
            bits = part.split()
            if len(bits) == 3 and bits[1] == 'as' and bits[0] in comps:
                comps.add(bits[2])
    if len(comps) < 10:          # khai báo lạ: dùng danh sách dựng sẵn
        return set(FALLBACK_CC_COMPONENTS), False
    return comps, True


def read_ts(path):
    with open(path, 'rb') as fh:
        raw = fh.read()
    if raw.startswith(b'\xef\xbb\xbf'):
        raw = raw[3:]
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        raise UserError(f'{path}: không phải UTF-8') from None


class Project:
    """Mọi file .ts (trừ .d.ts) dưới một thư mục, đã phân tích, kèm cách giải import và base class.

    File không đọc được (không phải UTF-8...) không làm dừng: nằm trong `unreadable` [(rel, lý do)] và tally
    'script không đọc được'; các file khác vẫn được phân tích.
    """

    def __init__(self, top, project_root=None, cc_comps=None, tally=None):
        self.top = os.path.abspath(top)
        self.project_root = project_root
        self.assets = os.path.join(project_root, 'assets') if project_root else None
        self.cc_comps = cc_comps if cc_comps is not None else set(FALLBACK_CC_COMPONENTS)
        self.tally = tally
        self.modules = {}
        self.unreadable = []
        for dirpath, dirnames, filenames in os.walk(self.top):
            dirnames[:] = sorted(d for d in dirnames if d not in ('node_modules', '.git'))
            for fn in sorted(filenames):
                if fn.endswith('.ts') and not fn.endswith('.d.ts'):
                    path = os.path.join(dirpath, fn)
                    rel = os.path.relpath(path, project_root or self.top).replace('\\', '/')
                    try:
                        text = read_ts(path)
                    except (UserError, OSError) as err:
                        why = str(err)
                        why = why[len(path) + 2:] if why.startswith(path + ': ') else why
                        self.unreadable.append((rel, why))
                        if tally is not None:
                            tally.add('script không đọc được (bỏ qua khi phân tích)', f'{rel}: {why}')
                        continue
                    mod = analyze(text, path, rel)
                    self.modules[os.path.normcase(os.path.abspath(path))] = mod
                    if tally is not None:
                        for w in mod.warnings:
                            tally.add('cú pháp không đọc được', f'{rel}: {w}')

    def resolve(self, mod, spec):
        """Module đích của spec ('./A', '../B/C', 'db://assets/X') hoặc None (cc, gói ngoài, không thấy)."""
        if spec.startswith('db://assets/') and self.assets:
            base = os.path.join(self.assets, *spec[len('db://assets/'):].split('/'))
        elif spec.startswith('.'):
            base = os.path.join(os.path.dirname(mod.path), *spec.split('/'))
        else:
            return None
        base = os.path.normpath(base)
        for cand in (base, base + '.ts', os.path.join(base, 'index.ts')):
            key = os.path.normcase(os.path.abspath(cand))
            if key in self.modules:
                return self.modules[key]
        if spec.endswith('.js'):
            key = os.path.normcase(os.path.abspath(base[:-3] + '.ts'))
            return self.modules.get(key)
        return None

    def exported_class(self, mod, export, depth=0):
        """ClassDecl được `mod` export dưới tên `export` (theo cả re-export), hoặc None."""
        if depth > 10:
            return None
        local = mod.exports.get(export)
        if local:
            c = mod.class_by_name(local)
            if c:
                return c
            bind = mod.bindings().get(local)
            if bind:
                imp, imported = bind
                target = self.resolve(mod, imp.spec)
                if target and imported != '*':
                    return self.exported_class(target, imported, depth + 1)
        for exp, loc, spec in mod.export_from:
            if exp == export or (exp == '*' and loc == '*'):
                target = self.resolve(mod, spec)
                if target:
                    found = self.exported_class(target, export if exp == '*' else loc, depth + 1)
                    if found:
                        return found
        return None

    def base_kind(self, mod, decl, depth=0):
        """'component' | 'other' | 'unknown' cho base class của decl (đi theo chuỗi kế thừa)."""
        if depth > 20:
            return 'unknown'
        if not decl.base:
            return 'other'
        parts = decl.base.split('.')
        head = parts[0]
        local = mod.class_by_name(head) if len(parts) == 1 else None
        if local and local is not decl:
            return self.base_kind(mod, local, depth + 1)
        bind = mod.bindings().get(head)
        if bind is None:
            # type-only import hoặc tên toàn cục
            for imp in mod.imports:
                for loc, imported, _t in imp.names:
                    if loc == head and imp.spec == 'cc':
                        return 'component' if imported in self.cc_comps else 'other'
            return 'unknown'
        imp, imported = bind
        if imp.spec == 'cc':
            name = parts[-1] if imported == '*' else imported
            return 'component' if name in self.cc_comps else 'other'
        target = self.resolve(mod, imp.spec)
        if target is None:
            return 'unknown'
        export = parts[1] if imported == '*' and len(parts) > 1 else imported
        cls = self.exported_class(target, export)
        if cls is None:
            return 'unknown'
        return self.base_kind(target, cls, depth + 1)

    def components(self, mod):
        """[(ClassDecl, kind)] các class @ccclass top-level của module, kind theo base_kind."""
        return [(c, self.base_kind(mod, c)) for c in mod.classes if c.ccclass and c.top_level]

    def ccclass_names(self):
        """{tên ccclass: [(module, ClassDecl, là Component)]}; Component không đặt tên dùng tên file (như engine)."""
        out = {}
        for mod in self.modules.values():
            for c, kind in self.components(mod):
                name = c.ccname or (mod.stem if kind == 'component' else None)
                if name:
                    out.setdefault(name, []).append((mod, c, kind == 'component'))
        return out
