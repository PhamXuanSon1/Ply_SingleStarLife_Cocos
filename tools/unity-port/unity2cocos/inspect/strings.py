"""Lệnh `strings`: tìm chuỗi ASCII / UTF-16LE trong file nhị phân, in cửa sổ ±N ký tự quanh mỗi hit (docs/06 §6.1 #10).

    u2c.py strings <file> <mẫu>... [--ascii | --utf16 | --both] [-i] [--context N] [--max N] [--entry <đường dẫn trong zip>]

- Mẫu là biểu thức chính quy Python (vd 'Mat_', 'Resources/\\w+', 'https?://').
- Mẫu chạy trên từng đoạn ký tự in được (ASCII 0x20–0x7e, hoặc UTF-16LE của chúng), không lọc theo độ dài đoạn:
  trong global-metadata.dat của IL2CPP các chuỗi nằm liền nhau thành đoạn rất dài (tool cũ bỏ hit trong đoạn
  ≥ 400 ký tự). Vì chạy theo đoạn nên hit không bao giờ dính byte không in được (chuỗi ASCII nằm sát chuỗi UTF-8
  tiếng Việt/CJK vẫn ra hit), và `^` / `$` khớp đầu / cuối từng đoạn.
- Cửa sổ ngữ cảnh dừng ở byte không in được; hit được bọc «...». In offset (hex) của hit trong file.
- --entry: đọc thẳng một file bên trong zip/APK (vd assets/bin/Data/Managed/Metadata/global-metadata.dat),
  không cần giải nén.
- Không có hit nào -> exit 1.
"""
import argparse
import os
import re
import sys
import zipfile

from ..core import cli

ASCII_RUN = re.compile(rb'[\x20-\x7e]+')
UTF16_RUN = re.compile(rb'(?:[\x20-\x7e]\x00){3,}')


def read_data(path, entry=None):
    """Bytes của file, hoặc của một mục trong zip (`entry`)."""
    if entry is None:
        with open(path, 'rb') as fh:
            return fh.read()
    if not zipfile.is_zipfile(path):
        raise cli.UserError(f'--entry cần file zip/APK: {path}')
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        name = entry.replace('\\', '/').lstrip('/')
        if name not in names:
            near = [n for n in names if n.endswith('/' + os.path.basename(name)) or n == os.path.basename(name)]
            hint = f' Có: {", ".join(near[:5])}' if near else ''
            raise cli.UserError(f'không có mục "{entry}" trong {os.path.basename(path)}.{hint}')
        return zf.read(name)


def _window(text, start, end, context, ok):
    """Cửa sổ quanh text[start:end], mở rộng tối đa `context` ký tự mỗi bên, dừng ở ký tự không in được."""
    a = start
    while a > 0 and start - a < context and ok(text[a - 1]):
        a -= 1
    b = end
    while b < len(text) and b - end < context and ok(text[b]):
        b += 1
    left = ('…' if a > 0 and ok(text[a - 1]) else '') + text[a:start]
    right = text[end:b] + ('…' if b < len(text) and ok(text[b]) else '')
    return f'{left}«{text[start:end]}»{right}'


def _printable(ch):
    return ' ' <= ch <= '~'


def ascii_hits(data, regex, context):
    r"""(offset, cửa sổ) cho mỗi hit ASCII. Mẫu chạy trên từng đoạn byte in được (như utf16_hits), không chạy trên
    cả file: chạy cả file thì \w, \S, `.` khớp cả byte đầu UTF-8 (0xC2–0xF4 giải latin-1 ra chữ cái) nên hit
    dính chuỗi tiếng Việt/CJK liền sau bị mất, và `^`/`$` chỉ khớp đầu/cuối file."""
    for run in ASCII_RUN.finditer(data):
        text = run.group().decode('ascii')
        for m in regex.finditer(text):
            s, e = m.span()
            if s == e:
                continue
            yield run.start() + s, _window(text, s, e, context, _printable)


def utf16_hits(data, regex, context):
    """(offset, cửa sổ) cho mỗi hit trong đoạn UTF-16LE (ký tự ASCII xen byte 0)."""
    for run in UTF16_RUN.finditer(data):
        text = run.group().decode('utf-16le')
        for m in regex.finditer(text):
            s, e = m.span()
            if s == e:
                continue
            yield run.start() + 2 * s, _window(text, s, e, context, _printable)


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py strings',
        description='Tìm chuỗi ASCII và UTF-16LE trong file nhị phân (global-metadata.dat, .so, bundle...), in cửa sổ '
                    '±N ký tự quanh mỗi hit kể cả khi hit nằm giữa đoạn chuỗi rất dài (docs/06 §6.1 #10).',
        epilog='Ví dụ: u2c.py strings global-metadata.dat "Mat_" "Resources" -i | '
               'u2c.py strings game.apk "https?://" --entry assets/bin/Data/Managed/Metadata/global-metadata.dat')
    parser.add_argument('file', help='file nhị phân (hoặc zip/APK khi dùng --entry)')
    parser.add_argument('patterns', nargs='+', metavar='mẫu', help='biểu thức chính quy (Python), một hoặc nhiều')
    enc = parser.add_mutually_exclusive_group()
    enc.add_argument('--ascii', dest='mode', action='store_const', const='ascii', help='chỉ ASCII')
    enc.add_argument('--utf16', dest='mode', action='store_const', const='utf16', help='chỉ UTF-16LE')
    enc.add_argument('--both', dest='mode', action='store_const', const='both', help='cả hai (mặc định)')
    parser.add_argument('-i', '--ignore-case', action='store_true', help='không phân biệt hoa thường')
    parser.add_argument('--context', type=int, default=40, metavar='N', help='số ký tự ngữ cảnh mỗi bên (mặc định 40)')
    parser.add_argument('--max', type=int, default=100, metavar='N',
                        help='số hit in tối đa cho mỗi mẫu và mỗi kiểu mã hoá (0 = không giới hạn, mặc định 100)')
    parser.add_argument('--entry', metavar='ĐƯỜNG_DẪN', help='đọc mục này bên trong file zip/APK thay vì cả file')
    args = parser.parse_args(argv)

    path = cli.existing_path(args.file, 'file')
    if not os.path.isfile(path):
        raise cli.UserError(f'cần một file, nhận thư mục: {args.file}')
    if args.context < 0 or args.max < 0:
        raise cli.UserError('--context và --max phải ≥ 0')
    flags = re.I if args.ignore_case else 0
    regexes = []
    for p in args.patterns:
        if not p:
            raise cli.UserError('mẫu rỗng')
        try:
            regexes.append((p, re.compile(p, flags)))
        except re.error as err:
            raise cli.UserError(f'mẫu không hợp lệ "{p}": {err}') from None
    data = read_data(path, args.entry)
    mode = args.mode or 'both'
    kinds = [('A', ascii_hits), ('U', utf16_hits)]
    if mode == 'ascii':
        kinds = kinds[:1]
    elif mode == 'utf16':
        kinds = kinds[1:]
    tally = cli.Tally()
    total = 0
    src = f'{os.path.basename(path)}' + (f':{args.entry}' if args.entry else '')
    for pat, rx in regexes:
        for tag, finder in kinds:
            n = 0
            for off, window in finder(data, rx, args.context):
                n += 1
                if args.max and n > args.max:
                    continue
                print(f'{tag} 0x{off:08x}  {window}')
            total += n
            label = 'ASCII' if tag == 'A' else 'UTF-16'
            print(f'# "{pat}" {label}: {n} hit', file=sys.stderr)
            if args.max and n > args.max:
                tally.add(f'hit không in (vượt --max {args.max})', f'"{pat}" {label}', n - args.max)
    print(f'# {src}: {len(data)} byte, tổng {total} hit', file=sys.stderr)
    tally.report(sys.stderr)
    if not total:
        print('Không có hit nào.', file=sys.stderr)
        return 1
    return 0
