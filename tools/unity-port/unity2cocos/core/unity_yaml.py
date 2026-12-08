"""Đọc YAML dạng text của Unity: .unity .prefab .asset .mat .controller .anim .meta, project Unity lẫn export AssetRipper.

PyYAML không đọc thẳng được (mỗi document có tag "!u!<classID>" và anchor "&<fileID>"), nên tự parse
đúng tập con Unity ghi ra:

    key: value              key có dấu cách ("orthographic size: 5")
    key:                    map con thụt sâu hơn
      nested: value
    list:                   sequence cùng mức thụt với key (kiểu Unity)
    - a
    - - {x: 1, y: 2}        sequence lồng "- -" (PolygonCollider2D m_Points.m_Paths)
    inline: {x: 1, y: [2]}  flow map / flow list, có thể xuống dòng
    text: 'dòng 1           scalar có nháy hoặc không nháy kéo dài nhiều dòng (TMP/Text)

      dòng 2'
    path:                   AssetRipper: key rỗng không có dấu cách sau ':'

Giá trị giữ dạng chuỗi (kể cả "Infinity", "-Infinity", "NaN"); `as_float`/`as_int` đổi khi cần.
Chuỗi rỗng / "~" -> None. Body của document chỉ parse khi được đọc (`Doc.body`), nên file lớn vẫn nhanh.
"""
import copy
import io
import os
import re
import struct

from . import cli

HEADER_RE = re.compile(r'^--- !u!(\d+) &(-?\d+)([^\n]*)$', re.M)

# {a: 1, b: 2} không lồng, không nháy: đường nhanh (phần lớn dòng của scene).
_FLAT_MAP_RE = re.compile(r'^\{([^{}\[\]\'"]*)\}$')
_ESCAPE_RE = re.compile(r'\\(x[0-9A-Fa-f]{2}|u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8}|.)', re.S)
_ESCAPES = {'0': '\0', 'a': '\a', 'b': '\b', 't': '\t', '\t': '\t', 'n': '\n', 'v': '\v', 'f': '\f',
            'r': '\r', 'e': '\x1b', ' ': ' ', '"': '"', '/': '/', '\\': '\\', 'N': '\x85',
            '_': '\xa0', 'L': ' ', 'P': ' '}


# ---------------------------------------------------------------- scalar / flow

def _unescape_double(text):
    def repl(m):
        e = m.group(1)
        if e[0] in 'xuU' and len(e) > 1:
            return chr(int(e[1:], 16))
        return _ESCAPES.get(e, '\\' + e)
    out = _ESCAPE_RE.sub(repl, text) if '\\' in text else text
    if any('\ud800' <= ch <= '\udfff' for ch in out):
        out = out.encode('utf-16', 'surrogatepass').decode('utf-16', 'replace')
    return out


def _find_close(text, start, quote):
    """Vị trí dấu nháy đóng từ `start`, -1 nếu chưa đóng trên dòng này."""
    i, n = start, len(text)
    if quote == "'":
        while i < n:
            j = text.find("'", i)
            if j < 0:
                return -1
            if j + 1 < n and text[j + 1] == "'":
                i = j + 2
                continue
            return j
        return -1
    while i < n:
        ch = text[i]
        if ch == '\\':
            i += 2
            continue
        if ch == '"':
            return i
        i += 1
    return -1


def _odd_backslashes(text):
    k = len(text) - len(text.rstrip('\\'))
    return k % 2 == 1


def _fold_quoted(segments, quote):
    """Ghép các dòng của scalar có nháy theo luật YAML: xuống 1 dòng -> dấu cách, dòng trống -> '\\n'."""
    dq = quote == '"'
    last = len(segments) - 1
    parts = []
    breaks = 0
    joined_escape = False
    for k, seg in enumerate(segments):
        if k > 0:
            seg = seg.lstrip(' \t')
        if k < last:
            seg = seg.rstrip(' \t')
        if k == 0:
            if dq and _odd_backslashes(seg):
                seg, joined_escape = seg[:-1], True
            parts.append(seg)
            continue
        if seg == '' and k < last:
            breaks += 1
            continue
        if joined_escape:
            sep = ''
        elif breaks:
            sep = '\n' * breaks
        else:
            sep = ' '
        breaks = 0
        joined_escape = False
        if dq and k < last and _odd_backslashes(seg):
            seg, joined_escape = seg[:-1], True
        parts.append(sep)
        parts.append(seg)
    text = ''.join(parts)
    return _unescape_double(text) if dq else text.replace("''", "'")


def _flow_depth(text):
    """Độ lồng còn mở của chuỗi flow ({[ trừ }]), bỏ qua phần trong nháy."""
    depth, i, n = 0, 0, len(text)
    while i < n:
        ch = text[i]
        if ch in '{[':
            depth += 1
        elif ch in '}]':
            depth -= 1
        elif ch in '\'"' and (i == 0 or text[i - 1] in ' ,[{:'):
            j = _find_close(text, i + 1, ch)
            if j < 0:
                return depth + 1
            i = j
        i += 1
    return depth


class _Flow:
    """Parser đệ quy cho flow map/list: {a: 1, b: {c: [1, 2]}}."""
    __slots__ = ('s', 'i', 'n')

    def __init__(self, text):
        self.s, self.i, self.n = text, 0, len(text)

    def ws(self):
        s, i, n = self.s, self.i, self.n
        while i < n and s[i] in ' \t\n':
            i += 1
        self.i = i

    def value(self, stops):
        self.ws()
        if self.i >= self.n:
            return None
        ch = self.s[self.i]
        if ch == '{':
            return self.mapping()
        if ch == '[':
            return self.sequence()
        if ch in '\'"':
            j = _find_close(self.s, self.i + 1, ch)
            if j < 0:
                j = self.n
            raw = self.s[self.i + 1:j]
            self.i = j + 1
            return _unescape_double(raw) if ch == '"' else raw.replace("''", "'")
        start = self.i
        s, n = self.s, self.n
        i = start
        while i < n:
            ch = s[i]
            if ch == ':':
                # ':' chỉ kết thúc key khi theo sau là dấu cách / hết chuỗi ("http://x" vẫn là một scalar).
                if ':' in stops and (i + 1 >= n or s[i + 1] in ' ,}]'):
                    break
            elif ch in stops:
                break
            i += 1
        self.i = i
        return _plain(s[start:i])

    def mapping(self):
        self.i += 1
        out = {}
        while True:
            self.ws()
            if self.i >= self.n:
                return out
            if self.s[self.i] == '}':
                self.i += 1
                return out
            if self.s[self.i] == ',':
                self.i += 1
                continue
            key = self.value(':,}')
            self.ws()
            val = None
            if self.i < self.n and self.s[self.i] == ':':
                self.i += 1
                val = self.value(',}')
            out[str(key) if key is not None else ''] = val

    def sequence(self):
        self.i += 1
        out = []
        while True:
            self.ws()
            if self.i >= self.n:
                return out
            ch = self.s[self.i]
            if ch == ']':
                self.i += 1
                return out
            if ch == ',':
                self.i += 1
                continue
            out.append(self.value(',]'))


def _plain(text):
    text = text.strip()
    if text == '' or text == '~':
        return None
    return text


def parse_flow(text):
    """'{a: 1, b: [2, 3]}' -> dict/list; giá trị lá là chuỗi."""
    m = _FLAT_MAP_RE.match(text)
    if m:
        body = m.group(1).strip()
        out = {}
        if body:
            for part in body.split(','):
                k, sep, v = part.partition(':')
                k = k.strip()
                if k:
                    out[k] = _plain(v) if sep else None
        return out
    if text == '[]':
        return []
    return _Flow(text).value(',')


def parse_scalar(text):
    """Một giá trị viết trên một dòng: scalar, có nháy, flow map hoặc flow list. '' / '~' -> None."""
    text = text.strip()
    if not text:
        return None
    ch = text[0]
    if ch in '{[':
        return parse_flow(text)
    if ch in '\'"':
        j = _find_close(text, 1, ch)
        raw = text[1:j] if j > 0 else text[1:]
        return _unescape_double(raw) if ch == '"' else raw.replace("''", "'")
    return _plain(text)


def _key_split(t):
    """'key: value' -> (key, value), 'key:' -> (key, ''), dòng không phải key -> None.

    Key có nháy cũng có ('m_MeshMetrics[0]': 1 trong Mesh của Unity 2022+)."""
    c = t[0]
    if c == '\'' or c == '"':
        j = _find_close(t, 1, c)
        if j < 0 or t[j + 1:j + 2] != ':' or (len(t) > j + 2 and t[j + 2] != ' '):
            return None
        key = t[1:j]
        key = _unescape_double(key) if c == '"' else key.replace("''", "'")
        return key, t[j + 2:].lstrip(' ')
    if c in '{[':
        return None
    k = t.find(': ')
    if k >= 0:
        # k == 0: key rỗng (": Any" trong platformData của PluginImporter).
        return t[:k], t[k + 2:].lstrip(' ')
    if t[-1] == ':':
        return t[:-1], ''
    return None


def _is_item(t):
    return t == '-' or t.startswith('- ')


# ---------------------------------------------------------------- block parser

class _Block:
    """Parser khối theo mức thụt lề. ind/txt là mảng song song; dòng '- x' được viết lại tại chỗ."""
    __slots__ = ('ind', 'txt', 'n', 'i', 'warnings', 'base_line')

    def __init__(self, lines, base_line=0):
        txt = [line.lstrip(' ') for line in lines]
        self.ind = [len(line) - len(t) for line, t in zip(lines, txt)]
        self.txt = [t.rstrip() for t in txt]
        self.n = len(lines)
        self.i = 0
        self.warnings = []
        self.base_line = base_line

    def warn(self, i, msg):
        if len(self.warnings) < 20:
            self.warnings.append(f'dòng {self.base_line + i + 1}: {msg}: {self.txt[i][:60]!r}')

    def skip_blank(self):
        i, txt, n = self.i, self.txt, self.n
        while i < n and txt[i] == '':
            i += 1
        self.i = i
        return i

    def block(self, min_ind):
        i = self.skip_blank()
        if i >= self.n or self.ind[i] < min_ind:
            return None
        t = self.txt[i]
        if _is_item(t):
            return self.seq(self.ind[i])
        if _key_split(t) is not None:
            return self.mapping(self.ind[i])
        self.i = i + 1
        return self.value(t, min_ind)

    def mapping(self, n):
        out = {}
        ind, txt, total = self.ind, self.txt, self.n
        while True:
            i = self.i
            while i < total and txt[i] == '':
                i += 1
            if i >= total:
                self.i = i
                break
            d = ind[i]
            if d < n:
                self.i = i
                break
            t = txt[i]
            if d > n:
                # Dòng thụt sâu bất thường: bỏ dòng đó, KHÔNG bỏ các field sau.
                self.warn(i, 'dòng thụt lề không thuộc key nào')
                self.i = i + 1
                continue
            if t == '-' or t.startswith('- '):
                self.i = i
                break
            kv = _key_split(t)
            if kv is None:
                self.warn(i, 'dòng không phải "key: value"')
                self.i = i + 1
                continue
            key, rest = kv
            self.i = i + 1
            if rest:
                c = rest[0]
                if c not in '\'"{[|>' and (i + 1 >= total or (ind[i + 1] <= n and txt[i + 1] != '')):
                    out[key] = None if rest == '~' else rest      # đường nhanh: scalar một dòng
                else:
                    out[key] = self.value(rest, n + 1)
                continue
            j = self.skip_blank()
            if j < total and ind[j] == n and _is_item(txt[j]):
                out[key] = self.seq(n)
            elif j < total and ind[j] > n:
                out[key] = self.block(n + 1)
            else:
                out[key] = None
        return out

    def seq(self, n):
        out = []
        ind, txt = self.ind, self.txt
        while True:
            i = self.skip_blank()
            if i >= self.n or ind[i] != n:
                break
            t = txt[i]
            if t == '-':
                self.i = i + 1
                out.append(self.block(n + 1))
            elif t.startswith('- '):
                rest = t[2:]
                s = rest.lstrip(' ')
                ind[i] = n + 2 + len(rest) - len(s)
                txt[i] = s
                out.append(self.block(n + 1))
            else:
                break
        return out

    def value(self, first, min_ind):
        """Giá trị bắt đầu bằng `first` (đã qua dòng của nó); nuốt các dòng nối tiếp thụt >= min_ind."""
        c = first[0]
        if c == '\'' or c == '"':
            return self.quoted(first, c)
        if c == '{' or c == '[':
            if ('\'' not in first and '"' not in first and first.count('{') == first.count('}')
                    and first.count('[') == first.count(']')):
                return parse_flow(first)          # đường nhanh: flow một dòng, không có nháy
            depth = _flow_depth(first)
            if depth <= 0:
                return parse_flow(first)
            parts = [first]
            while depth > 0 and self.i < self.n:
                line = self.txt[self.i]
                self.i += 1
                if line:
                    parts.append(line)
                    depth += _flow_depth(line)
            return parse_flow(' '.join(parts))
        if c in '|>' and (len(first) == 1 or first[1] in '+-0123456789'):
            return self.block_scalar(first, min_ind)
        return self.plain(first, min_ind)

    def plain(self, first, min_ind):
        parts = [first]
        pending = 0
        j = self.i
        ind, txt, n = self.ind, self.txt, self.n
        while j < n:
            if txt[j] == '':
                pending += 1
                j += 1
                continue
            if ind[j] < min_ind:
                break
            parts.append('\n' * pending if pending else ' ')
            parts.append(txt[j])
            pending = 0
            j += 1
            self.i = j
        return _plain(''.join(parts))

    def quoted(self, first, q):
        end = _find_close(first, 1, q)
        if end > 0:
            raw = first[1:end]
            if first[end + 1:].strip():
                self.warn(max(self.i - 1, 0), 'có ký tự sau dấu nháy đóng')
            return _unescape_double(raw) if q == '"' else raw.replace("''", "'")
        segs = [first[1:]]
        start = self.i
        closed = False
        while self.i < self.n:
            line = self.txt[self.i]
            self.i += 1
            end = _find_close(line, 0, q)
            if end >= 0:
                segs.append(line[:end])
                closed = True
                break
            segs.append(line)
        if not closed:
            self.warn(max(start - 1, 0), 'chuỗi có nháy không đóng')
        return _fold_quoted(segs, q)

    def block_scalar(self, header, min_ind):
        lines = []
        j = self.i
        while j < self.n and (self.txt[j] == '' or self.ind[j] >= min_ind):
            lines.append(j)
            j += 1
        while lines and self.txt[lines[-1]] == '':
            lines.pop()
        self.i = (lines[-1] + 1) if lines else self.i
        if not lines:
            return ''
        base = min(self.ind[k] for k in lines if self.txt[k] != '')
        rows = [(' ' * (self.ind[k] - base) + self.txt[k]) if self.txt[k] else '' for k in lines]
        if header[0] == '>':
            text, prev_blank = '', True
            for r in rows:
                if r == '':
                    text += '\n'
                    prev_blank = True
                else:
                    text += ('' if prev_blank else ' ') + r
                    prev_blank = False
        else:
            text = '\n'.join(rows)
        if '-' in header:
            return text
        return text + '\n'


def _parse_lines(lines, base_line=0):
    p = _Block(lines, base_line)
    value = p.block(0)
    rest = p.skip_blank()
    if rest < p.n:
        p.warn(rest, 'dữ liệu thừa sau document')
    return value, p.warnings


def parse_text(text):
    """YAML thường (không có header !u!, vd .meta, ProjectVersion.txt) -> giá trị gốc (thường là dict)."""
    lines = [ln for ln in text.split('\n') if not ln.startswith('%') and not ln.startswith('---')]
    value, _ = _parse_lines(lines)
    return value


# ---------------------------------------------------------------- file / document

def read_text(path):
    """Đọc file text UTF-8 (bỏ BOM, đổi CRLF). File nhị phân (Asset Serialization = Binary) -> UserError."""
    if not os.path.isfile(path):
        raise cli.UserError(f'không tìm thấy file: {path}')
    with open(path, 'rb') as fh:
        head = fh.read(4096)
    if b'\0' in head:
        raise cli.UserError(f'file không phải YAML dạng text (Unity lưu nhị phân? cần Asset Serialization = '
                            f'Force Text): {path}')
    with io.open(path, encoding='utf-8-sig', errors='replace', newline=None) as fh:
        return fh.read()


class Doc:
    """Một document `--- !u!<class_id> &<file_id>`; `body` là dict dưới key tên kiểu, parse lần đầu khi đọc."""
    __slots__ = ('class_id', 'file_id', 'stripped', 'type_name', 'line', '_text', '_start', '_end',
                 '_body', 'warnings')

    def __init__(self, class_id, file_id, stripped, type_name, line, text, start, end):
        self.class_id = class_id
        self.file_id = file_id
        self.stripped = stripped
        self.type_name = type_name
        self.line = line            # số dòng (1-based) của header
        self._text = text
        self._start = start
        self._end = end
        self._body = None
        self.warnings = []

    @property
    def body(self):
        if self._body is None:
            lines = self._text[self._start:self._end].split('\n')
            value, self.warnings = _parse_lines(lines, self.line)
            body = None
            if isinstance(value, dict) and value:
                if self.type_name in value:
                    body = value[self.type_name]
                else:
                    body = next(iter(value.values()))
            self._body = body if isinstance(body, dict) else {}
        return self._body

    @property
    def raw(self):
        """Text gốc của document (không gồm header)."""
        return self._text[self._start:self._end]

    def __repr__(self):
        s = ' stripped' if self.stripped else ''
        return f'<Doc !u!{self.class_id} &{self.file_id}{s} {self.type_name}>'


class UnityFile:
    """Một file YAML Unity, tra document theo fileID. Ví dụ: `uf = UnityFile(path); uf.body(fid)`."""

    def __init__(self, path=None, text=None):
        if text is None:
            text = read_text(path)
        self.path = os.path.abspath(path) if path else None
        self.text = text
        self.docs = []
        self.by_id = {}
        self.duplicates = 0
        matches = list(HEADER_RE.finditer(text))
        line = 1
        prev = 0
        for k, m in enumerate(matches):
            line += text.count('\n', prev, m.start())
            prev = m.start()
            start = m.end() + 1
            end = matches[k + 1].start() if k + 1 < len(matches) else len(text)
            nl = text.find('\n', start, end)
            first = text[start:nl if nl >= 0 else end].strip()
            type_name = first[:-1] if first.endswith(':') else first
            doc = Doc(int(m.group(1)), int(m.group(2)), 'stripped' in m.group(3), type_name, line,
                      text, start, end)
            self.docs.append(doc)
            if doc.file_id in self.by_id:
                self.duplicates += 1
            else:
                self.by_id[doc.file_id] = doc
        if not matches and text.strip() and path and not path.endswith('.meta'):
            first = text.lstrip()[:200]
            if not (first.startswith('%YAML') or ':' in first.split('\n', 1)[0]):
                raise cli.UserError(f'không phải file YAML của Unity: {path}')

    def __iter__(self):
        return iter(self.docs)

    def __len__(self):
        return len(self.docs)

    def get(self, file_id):
        return self.by_id.get(file_id)

    def body(self, file_id):
        doc = self.by_id.get(file_id)
        return doc.body if doc is not None else None

    def cls(self, file_id):
        doc = self.by_id.get(file_id)
        return doc.class_id if doc is not None else None

    def of_class(self, *class_ids):
        return [d for d in self.docs if d.class_id in class_ids]

    def of_type(self, *type_names):
        return [d for d in self.docs if d.type_name in type_names]

    def warnings(self):
        """Cảnh báo parse của các document đã đọc body."""
        return [w for d in self.docs if d._body is not None for w in d.warnings]


def load(path):
    """UnityFile của `path` (UserError nếu không có file / không phải YAML text)."""
    return UnityFile(path)


def load_documents(path):
    """[(class_id, file_id, stripped, type_name, body)] theo thứ tự trong file (API cũ, parse hết)."""
    return [(d.class_id, d.file_id, d.stripped, d.type_name, d.body) for d in UnityFile(path)]


def load_yaml(path):
    """File YAML thường (.meta, ProjectVersion.txt, ProjectSettings không có header) -> giá trị gốc."""
    text = read_text(path)
    if HEADER_RE.search(text):
        uf = UnityFile(path, text=text)
        return {d.type_name: d.body for d in uf.docs}
    return parse_text(text)


def load_meta(path):
    """Dict của file .meta (nhận đường dẫn asset hoặc chính file .meta)."""
    meta = path if path.endswith('.meta') else path + '.meta'
    value = load_yaml(meta)
    return value if isinstance(value, dict) else {}


# ---------------------------------------------------------------- truy cập giá trị

def ref_id(value):
    """fileID của reference {fileID: N, guid: ..., type: M}, hoặc None."""
    if isinstance(value, dict) and 'fileID' in value:
        try:
            return int(value['fileID'])
        except (TypeError, ValueError):
            return None
    return None


def ref_guid(value):
    if isinstance(value, dict):
        return value.get('guid')
    return None


def as_float(value, default=0.0):
    """Số thực; nhận cả 'Infinity', '-Infinity', 'NaN'. Không đọc được -> default."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def as_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        try:
            return int(float(value))
        except (TypeError, ValueError, OverflowError):
            return default


def as_bool(value, default=False):
    if value is None:
        return default
    return as_int(value, 1 if default else 0) != 0


def vec(value, default=0.0):
    """{x,y,z,w} -> tuple 4 số thực, thành phần thiếu = `default`."""
    if not isinstance(value, dict):
        return (default, default, default, default)
    return (as_float(value.get('x'), default),
            as_float(value.get('y'), default),
            as_float(value.get('z'), default),
            as_float(value.get('w'), default))


def vec3(value, default=0.0):
    return vec(value, default)[:3]


def quat(value):
    """{x,y,z,w} -> quaternion; thiếu w thì w = 1 (đơn vị)."""
    v = vec(value, 0.0)
    w = as_float(value.get('w'), 1.0) if isinstance(value, dict) else 1.0
    return (v[0], v[1], v[2], w)


def matrix4(value):
    """Matrix4x4 Unity {e00, e01, ..., e33} (eRC = hàng R, cột C; vd m_BindPose) -> list 4 hàng x 4 cột.

    Dùng được cho cả YAML lẫn typetree UnityPy. Phần tử thiếu: 1 trên đường chéo, 0 ở chỗ khác.
    """
    if not isinstance(value, dict):
        raise cli.UserError(f'không phải Matrix4x4: {value!r}')
    return [[as_float(value.get(f'e{r}{c}'), 1.0 if r == c else 0.0) for c in range(4)] for r in range(4)]


def get_path(body, path, default=None):
    """Đọc theo đường dẫn chấm của Unity: 'm_Colors.m_NormalColor.r', 'm_Materials.Array.data[0]'."""
    cur = body
    for kind, key in _path_tokens(path):
        if kind == 'key':
            if not isinstance(cur, dict) or key not in cur:
                return default
            cur = cur[key]
        elif kind == 'size':
            return len(cur) if isinstance(cur, list) else default
        else:
            if not isinstance(cur, list) or key >= len(cur):
                return default
            cur = cur[key]
    return cur


def set_path(body, path, value):
    """Ghi `value` theo propertyPath của m_Modifications (tạo nhánh thiếu, xử lý Array.size/Array.data[i])."""
    tokens = _path_tokens(path)
    if not tokens:
        return
    cur = body
    for k, (kind, key) in enumerate(tokens):
        last = k == len(tokens) - 1
        if kind == 'size':
            size = as_int(value, 0)
            if isinstance(cur, list):
                del cur[size:]
                cur.extend([None] * (size - len(cur)))
            return
        if kind == 'key':
            if not isinstance(cur, dict):
                return
            if last:
                cur[key] = value
                return
            nxt = cur.get(key)
            if not isinstance(nxt, (dict, list)):
                nxt = [] if tokens[k + 1][0] in ('index', 'size') else {}
                cur[key] = nxt
            cur = nxt
        else:
            if not isinstance(cur, list):
                return
            while len(cur) <= key:
                cur.append(None)
            if last:
                cur[key] = value
                return
            nxt = cur[key]
            if not isinstance(nxt, (dict, list)):
                nxt = [] if tokens[k + 1][0] in ('index', 'size') else {}
                cur[key] = nxt
            cur = nxt


_DATA_RE = re.compile(r'^data\[(\d+)\]$')


def _path_tokens(path):
    out = []
    parts = (path or '').split('.')
    k = 0
    while k < len(parts):
        part = parts[k]
        if part == 'Array' and k + 1 < len(parts):
            nxt = parts[k + 1]
            m = _DATA_RE.match(nxt)
            if m:
                out.append(('index', int(m.group(1))))
                k += 2
                continue
            if nxt == 'size':
                out.append(('size', None))
                k += 2
                continue
        if part:
            out.append(('key', part))
        k += 1
    return out


def deep_copy(value):
    return copy.deepcopy(value)


# ---------------------------------------------------------------- helper gộp từ parser regex cũ

def parse_int_list(value, size=4, signed=True):
    """List số nguyên của Unity: chuỗi hex little-endian ('000000005a000000', §5.5) hoặc list YAML.

    `size` = số byte mỗi phần tử khi là hex (4 = int32). Không đọc được -> [].
    """
    if value is None:
        return []
    if isinstance(value, list):
        return [as_int(v) for v in value if v is not None]
    text = str(value).strip()
    if not text or text == '[]':
        return []
    if re.fullmatch(r'[0-9a-fA-F]+', text) and len(text) % (2 * size) == 0:
        fmt = {1: 'b', 2: 'h', 4: 'i', 8: 'q'}[size]
        if not signed:
            fmt = fmt.upper()
        data = bytes.fromhex(text)
        return list(struct.unpack('<%d%s' % (len(data) // size, fmt), data))
    return []


def parse_persistent_calls(event):
    """UnityEvent (dict có m_PersistentCalls) -> list dict cho từng call.

    Mỗi dict: target (fileID int), target_guid, type (tên class, bỏ assembly), method, mode, bool, float,
    int, string, object (reference), call_state.
    """
    if not isinstance(event, dict):
        return []
    calls = ((event.get('m_PersistentCalls') or {}).get('m_Calls')) or []
    out = []
    for call in calls:
        if not isinstance(call, dict):
            continue
        args = call.get('m_Arguments') or {}
        type_name = call.get('m_TargetAssemblyTypeName') or ''
        out.append({
            'target': ref_id(call.get('m_Target')) or 0,
            'target_guid': ref_guid(call.get('m_Target')),
            'type': type_name.split(',')[0].strip(),
            'method': call.get('m_MethodName') or '',
            'mode': as_int(call.get('m_Mode'), 0),
            'bool': as_bool(args.get('m_BoolArgument')),
            'float': as_float(args.get('m_FloatArgument')),
            'int': as_int(args.get('m_IntArgument')),
            'string': args.get('m_StringArgument') or '',
            'object': args.get('m_ObjectArgument'),
            'call_state': as_int(call.get('m_CallState'), 2),
        })
    return out


def persistent_set_active(event):
    """UnityEvent -> (fileID bật, fileID tắt) của các call GameObject.SetActive(bool)."""
    on, off = [], []
    for call in parse_persistent_calls(event):
        if call['method'] == 'SetActive':
            (on if call['bool'] else off).append(call['target'])
    return on, off


def sprite_border(meta_path):
    """spriteBorder trong .meta của texture: (left, bottom, right, top) pixel = Unity (x, y, z, w)."""
    meta = load_meta(meta_path)
    importer = next((v for v in meta.values() if isinstance(v, dict) and 'spriteBorder' in v), None)
    if importer is None:
        return (0, 0, 0, 0)
    b = vec(importer.get('spriteBorder'))
    return tuple(int(v) for v in b)


def psb_sprite_rects(meta_path):
    """Tên layer -> (w, h) pixel từ .meta của PSD importer (rigSpriteImportData, rồi spriteImportData...)."""
    meta = load_meta(meta_path)
    importer = next((v for v in meta.values() if isinstance(v, dict)), {})
    for key in ('rigSpriteImportData', 'spriteImportData', 'mosaicSpriteImportData', 'sharedRigSpriteImportData'):
        items = importer.get(key)
        if isinstance(items, list) and items:
            out = {}
            for item in items:
                if isinstance(item, dict) and item.get('name') is not None:
                    rect = item.get('rect') or {}
                    out[str(item['name'])] = (as_int(rect.get('width')), as_int(rect.get('height')))
            if out:
                return out
    return {}


# ---------------------------------------------------------------- Material (.mat, !u!21)

def _prop_entries(value):
    """List property của m_SavedProperties -> ([(tên, giá trị)], số mục không đọc được)."""
    if isinstance(value, dict):
        return [(str(k), v) for k, v in value.items()], 0
    out, bad = [], 0
    for item in value or []:
        if isinstance(item, (tuple, list)) and len(item) == 2:      # UnityPy typetree: cặp (tên, giá trị)
            key, val = item
        elif isinstance(item, dict) and 'first' in item:            # serializedVersion 2: first/second
            key, val = item.get('first'), item.get('second')
        elif isinstance(item, dict) and len(item) == 1:             # serializedVersion 3: "- _MainTex: ..."
            (key, val), = item.items()
        else:
            bad += 1
            continue
        if isinstance(key, dict):                                   # FastPropertyName {name: ...}
            key = key.get('name')
        if not key:
            bad += 1
            continue
        out.append((str(key), val))
    return out, bad


def _vec2(value, default):
    if isinstance(value, dict):
        return (as_float(value.get('x'), default), as_float(value.get('y'), default))
    return (default, default)


def material_properties(material):
    """m_SavedProperties của Material -> dict chuẩn hoá (docs/06 §5.1: property, tiling/offset).

    `material`: body của doc !u!21 (hoặc chính dict m_SavedProperties, hoặc typetree UnityPy).
    Đọc được cả ba dạng: serializedVersion 3 (`- _MainTex: {...}`), serializedVersion 2 (`first: {name}` /
    `second`) và cặp (tên, giá trị) của UnityPy. Trả về:
        {'textures': {tên: {'texture': ref thô, 'scale': (x, y), 'offset': (x, y)}},
         'floats': {tên: float}, 'ints': {tên: int}, 'colors': {tên: (r, g, b, a)},
         'unparsed': số mục không đọc được (đếm vào Tally ở lệnh gọi)}
    Giá trị giữ nguyên như file (màu 0–1, có thể > 1 với HDR); chọn property nào thì xem
    builtin_shaders.main_color_property / main_texture_property.
    """
    saved = material.get('m_SavedProperties', material) if isinstance(material, dict) else {}
    if not isinstance(saved, dict):
        saved = {}
    out = {'textures': {}, 'floats': {}, 'ints': {}, 'colors': {}, 'unparsed': 0}
    entries, bad = _prop_entries(saved.get('m_TexEnvs'))
    out['unparsed'] += bad
    for name, val in entries:
        val = val if isinstance(val, dict) else {}
        out['textures'][name] = {'texture': val.get('m_Texture'), 'scale': _vec2(val.get('m_Scale'), 1.0),
                                 'offset': _vec2(val.get('m_Offset'), 0.0)}
    for key, kind in (('m_Floats', 'floats'), ('m_Ints', 'ints'), ('m_Colors', 'colors')):
        entries, bad = _prop_entries(saved.get(key))
        out['unparsed'] += bad
        for name, val in entries:
            if kind == 'floats':
                out[kind][name] = as_float(val)
            elif kind == 'ints':
                out[kind][name] = as_int(val)
            elif isinstance(val, dict):
                out[kind][name] = (as_float(val.get('r')), as_float(val.get('g')), as_float(val.get('b')),
                                   as_float(val.get('a'), 1.0))
            else:
                out['unparsed'] += 1
    return out


def material_keywords(material):
    """(keyword đang bật, keyword không hợp lệ) của Material (docs/06 §5.1).

    Unity 2021.2+: m_ValidKeywords / m_InvalidKeywords (list); bản cũ: m_ShaderKeywords (chuỗi cách nhau
    bằng dấu cách). Keyword trong m_InvalidKeywords là keyword shader không có, đừng port.
    """
    if not isinstance(material, dict):
        return [], []

    def words(v):
        if v is None:
            return []
        if isinstance(v, (list, tuple)):
            return [str(x) for x in v if x]
        return str(v).split()
    if 'm_ValidKeywords' in material:
        return words(material.get('m_ValidKeywords')), words(material.get('m_InvalidKeywords'))
    return words(material.get('m_ShaderKeywords')), []
