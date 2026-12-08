"""Đọc/ghi JSON của Cocos (.scene, .prefab, .meta, .anim, .mtl...) giữ nguyên định dạng.

Cocos ghi bằng JSON.stringify(obj, null, 2): số theo kiểu JavaScript (0.00007 chứ không 7e-05, 1 chứ không 1.0),
không escape ký tự Unicode. Module này:
- giữ chữ gốc của mọi số thực đọc vào (RawFloat), nên lưu lại file không đổi thì ra đúng từng byte;
- số mới (float Python) được in theo quy tắc Number.prototype.toString của JavaScript;
- nhớ thụt lề, kiểu xuống dòng (LF/CRLF), dòng trống cuối file, BOM, escape ASCII của file gốc.
"""
import json
import math
import os
import re

from ..core.cli import UserError


class RawFloat(float):
    """float nhớ chữ gốc trong file; phép tính trên nó trả về float thường."""
    __slots__ = ('raw',)

    def __new__(cls, text):
        obj = super().__new__(cls, text)
        obj.raw = text
        return obj


class Format:
    """Định dạng một file JSON. Mặc định = file .scene/.prefab Cocos mới: indent 2, LF, không xuống dòng cuối."""

    def __init__(self, indent=2, newline='\n', final_newline=False, bom=False, ensure_ascii=False,
                 item_sep=',', key_sep=': '):
        self.indent = indent
        self.newline = newline
        self.final_newline = final_newline
        self.bom = bom
        self.ensure_ascii = ensure_ascii
        self.item_sep = item_sep
        self.key_sep = key_sep

    def __repr__(self):
        return (f'Format(indent={self.indent!r}, newline={self.newline!r}, final_newline={self.final_newline}, '
                f'bom={self.bom}, ensure_ascii={self.ensure_ascii})')


def scene_format():
    """Định dạng Cocos ghi .scene/.prefab/.anim: indent 2, LF, không có dòng trống cuối."""
    return Format()


def meta_format():
    """Định dạng Cocos ghi .meta: indent 2, LF, có '\\n' cuối file."""
    return Format(final_newline=True)


_NON_ASCII_ESCAPE = re.compile(r'\\u(?:00[89a-fA-F][0-9a-fA-F]|0[1-9a-fA-F][0-9a-fA-F]{2}|[1-9a-fA-F][0-9a-fA-F]{3})')
_LONE_SURROGATE = re.compile(r'[\ud800-\udfff]')


def detect_format(text):
    """Đoán định dạng từ nội dung file (đã decode)."""
    fmt = Format()
    fmt.bom = text.startswith('﻿')
    if fmt.bom:
        text = text[1:]
    fmt.newline = '\r\n' if '\r\n' in text else '\n'
    body = text.replace('\r\n', '\n')
    fmt.final_newline = body.endswith('\n')
    stripped = body.rstrip('\n')
    if '\n' in stripped:
        m = re.search(r'\n([ \t]+)\S', stripped)
        fmt.indent = m.group(1) if m and m.group(1).startswith('\t') else (len(m.group(1)) if m else 0)
        fmt.item_sep, fmt.key_sep = ',', ': '
    else:
        fmt.indent = None
        # JSON.stringify gọn: "a":1,"b":2 ; json.dumps mặc định của Python: "a": 1, "b": 2
        spaced = re.search(r'"\s*:\s+', stripped) is not None
        fmt.item_sep, fmt.key_sep = (', ', ': ') if spaced else (',', ':')
    fmt.ensure_ascii = stripped.isascii() and _NON_ASCII_ESCAPE.search(stripped) is not None
    return fmt


def loads(text):
    """(data, Format) từ chuỗi JSON. Số thực giữ chữ gốc."""
    fmt = detect_format(text)
    body = text[1:] if fmt.bom else text
    try:
        data = json.loads(body, parse_float=RawFloat)
    except json.JSONDecodeError as err:
        raise UserError(f'JSON hỏng ({err})') from err
    return data, fmt


def read(path):
    """(data, Format) của file JSON. File không tồn tại hoặc hỏng -> UserError."""
    if not os.path.isfile(path):
        raise UserError(f'không tìm thấy file: {path}')
    with open(path, 'rb') as f:
        raw = f.read()
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError as err:
        raise UserError(f'{path}: không phải UTF-8 ({err})') from err
    try:
        return loads(text)
    except UserError as err:
        raise UserError(f'{path}: {err}') from err


# ---- số kiểu JavaScript -------------------------------------------------------
def js_number(x):
    """Chuỗi của số thực theo Number.prototype.toString (chữ số ngắn nhất, như JSON.stringify)."""
    if isinstance(x, RawFloat):
        return x.raw
    if math.isnan(x) or math.isinf(x):
        raise ValueError(f'JSON không biểu diễn được {x!r}')
    if x == 0:
        return '0'
    sign = '-' if x < 0 else ''
    mant, _, exp = repr(abs(float(x))).partition('e')
    ip, _, fp = mant.partition('.')
    allds = ip + fp
    lead = len(allds) - len(allds.lstrip('0'))
    digits = allds.lstrip('0').rstrip('0')
    n = len(ip) + (int(exp) if exp else 0) - lead  # giá trị = 0.digits × 10^n
    k = len(digits)
    if k <= n <= 21:
        s = digits + '0' * (n - k)
    elif 0 < n <= 21:
        s = digits[:n] + '.' + digits[n:]
    elif -6 < n <= 0:
        s = '0.' + '0' * (-n) + digits
    else:
        e = n - 1
        es = ('+' if e >= 0 else '-') + str(abs(e))
        s = (digits if k == 1 else digits[0] + '.' + digits[1:]) + 'e' + es
    return sign + s


def _encode_str(s, ensure_ascii):
    out = json.dumps(s, ensure_ascii=ensure_ascii)
    if not ensure_ascii and _LONE_SURROGATE.search(out):
        # JSON.stringify escape surrogate lẻ; ghi thẳng thì không encode được UTF-8
        out = _LONE_SURROGATE.sub(lambda m: '\\u%04x' % ord(m.group(0)), out)
    return out


def dumps(data, fmt=None):
    """Chuỗi JSON theo `fmt` (mặc định scene_format), chưa đổi kiểu xuống dòng."""
    fmt = fmt or scene_format()
    indent = fmt.indent
    if isinstance(indent, int):
        unit = ' ' * indent if indent > 0 else ''
    else:
        unit = indent or ''
    pretty = indent is not None and unit != ''
    out = []
    write = out.append

    def enc(v, level):
        if v is None:
            write('null')
        elif v is True:
            write('true')
        elif v is False:
            write('false')
        elif isinstance(v, str):
            write(_encode_str(v, fmt.ensure_ascii))
        elif isinstance(v, int):
            write(str(int(v)))
        elif isinstance(v, float):
            write(js_number(v))
        elif isinstance(v, dict):
            if not v:
                write('{}')
                return
            write('{')
            first = True
            for k, x in v.items():
                if not isinstance(k, str):
                    raise TypeError(f'khoá JSON phải là chuỗi: {k!r}')
                if not first:
                    write(fmt.item_sep)
                first = False
                if pretty:
                    write('\n' + unit * (level + 1))
                write(_encode_str(k, fmt.ensure_ascii))
                write(fmt.key_sep)
                enc(x, level + 1)
            if pretty:
                write('\n' + unit * level)
            write('}')
        elif isinstance(v, (list, tuple)):
            if not v:
                write('[]')
                return
            write('[')
            for i, x in enumerate(v):
                if i:
                    write(fmt.item_sep)
                if pretty:
                    write('\n' + unit * (level + 1))
                enc(x, level + 1)
            if pretty:
                write('\n' + unit * level)
            write(']')
        else:
            raise TypeError(f'kiểu không ghi được ra JSON: {type(v).__name__}')

    enc(data, 0)
    return ''.join(out)


def to_bytes(data, fmt=None):
    fmt = fmt or scene_format()
    text = dumps(data, fmt)
    if fmt.final_newline:
        text += '\n'
    if fmt.newline != '\n':
        text = text.replace('\n', fmt.newline)
    if fmt.bom:
        text = '﻿' + text
    return text.encode('utf-8')


def write(path, data, fmt=None):
    """Ghi file (tạo thư mục cha). Trả về True nếu nội dung thay đổi, False nếu giống hệt nên không ghi."""
    raw = to_bytes(data, fmt)
    if os.path.isfile(path):
        with open(path, 'rb') as f:
            if f.read() == raw:
                return False
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, 'wb') as f:
        f.write(raw)
    return True
