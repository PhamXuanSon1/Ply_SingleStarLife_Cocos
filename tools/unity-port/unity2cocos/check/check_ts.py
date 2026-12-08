"""Lệnh `check-ts`: type-check toàn bộ script TypeScript của dự án Cocos bằng tsc (thay cho check_ts.sh).

    u2c.py check-ts [<dự án>] [--node <node>] [--tsc <typescript | tsc.js | tsc>]

- Khai báo engine lấy từ <dự án>/temp/declarations và temp/tsconfig.cocos.json (editor sinh khi mở dự án).
- tsconfig tạm ghi vào thư mục tạm của hệ thống, không ghi vào dự án. Kế thừa temp/tsconfig.cocos.json, lấy
  compilerOptions trong tsconfig.json của dự án (strict, baseUrl/paths... đường dẫn tương đối được đổi sang tuyệt
  đối theo dự án), thêm lib "DOM.Iterable" (thiếu thì `document.fonts.add` của GameController.ts báo TS2339),
  skipLibCheck, noEmit. Kiểm mọi assets/**/*.ts.
- node: --node, không thì node trong PATH. TypeScript: --tsc, không thì <dự án>/node_modules/typescript,
  rồi <dự án>/extensions/*/node_modules/typescript (base có sẵn trong playable-ads-builder), rồi tsc trong PATH.
Lỗi in theo file. Exit 0: không lỗi; 1: có lỗi type; 2: thiếu node/tsc/khai báo hoặc đầu vào sai.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

from ..core import cli
from ..core.cli import UserError
from . import _files

HINT_DECL = 'mở project trong Cocos Creator một lần để sinh temp/declarations'
BASE_LIB = ['es2017', 'DOM', 'DOM.Iterable']
# compilerOptions của tsconfig dự án không chép sang (đã được lệnh tự đặt)
DROP_OPTIONS = {'ignoreDeprecations', 'types', 'typeRoots', 'lib', 'outDir', 'outFile', 'noEmit', 'emitDeclarationOnly',
                'declaration', 'composite', 'incremental', 'tsBuildInfoFile', 'skipLibCheck'}
_DIAG = re.compile(r'^(?P<file>.+?)\((?P<line>\d+),(?P<col>\d+)\): (?P<sev>error|warning|message) (?P<code>TS\d+): '
                   r'(?P<msg>.*)$')
_GLOBAL = re.compile(r'^(?P<sev>error|warning|message) (?P<code>TS\d+): (?P<msg>.*)$')


def strip_jsonc(text):
    """JSON có comment // /* */ và dấu phẩy thừa (tsconfig) -> JSON chuẩn."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == '\\' else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith('//', i):
            j = text.find('\n', i)
            i = n if j < 0 else j
        elif text.startswith('/*', i):
            j = text.find('*/', i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    return re.sub(r',(\s*[}\]])', r'\1', ''.join(out))


def read_jsonc(path):
    with open(path, encoding='utf-8-sig') as fh:
        text = fh.read()
    try:
        return json.loads(strip_jsonc(text))
    except ValueError as err:
        raise UserError(f'{path}: không đọc được JSON ({err})') from None


def _ts_package_version(pkg_dir):
    path = os.path.join(pkg_dir, 'package.json')
    if os.path.isfile(path):
        try:
            with open(path, encoding='utf-8-sig') as fh:
                return str(json.load(fh).get('version') or '') or None
        except ValueError:
            return None
    return None


def _from_package(pkg_dir):
    js = os.path.join(pkg_dir, 'lib', 'tsc.js')
    if os.path.isfile(js):
        return js, _ts_package_version(pkg_dir)
    return None


def find_tsc(project, arg=None):
    """(đường dẫn tsc.js hoặc file chạy tsc, version|None, nguồn). Không thấy -> UserError."""
    if arg:
        p = os.path.abspath(arg)
        if not os.path.exists(p):
            raise UserError(f'--tsc: không tìm thấy {arg}')
        if os.path.isdir(p):
            for cand in (p, os.path.join(p, 'node_modules', 'typescript')):
                found = _from_package(cand)
                if found:
                    return found + ('--tsc',)
            raise UserError(f'--tsc: {arg} không phải gói typescript (thiếu lib/tsc.js)')
        if p.lower().endswith('.js'):
            pkg = os.path.dirname(os.path.dirname(p))
            return p, _ts_package_version(pkg), '--tsc'
        shim = _shim_package(p)
        if shim:
            return shim + ('--tsc',)
        return p, None, '--tsc'
    for cand in [os.path.join(project, 'node_modules', 'typescript')] + \
            sorted(glob.glob(os.path.join(glob.escape(project), 'extensions', '*', 'node_modules', 'typescript'))):
        found = _from_package(cand)
        if found:
            return found + (_files.rel(cand, project),)
    exe = shutil.which('tsc')
    if exe:
        shim = _shim_package(exe)
        if shim:
            return shim + ('tsc trong PATH',)
        return exe, None, 'tsc trong PATH'
    raise UserError('không tìm thấy TypeScript: truyền --tsc <thư mục gói typescript>, hoặc cài vào dự án '
                    '(npm install trong extensions/playable-ads-builder có sẵn typescript), hoặc cài tsc vào PATH')


def _shim_package(exe):
    """tsc / tsc.cmd của npm: gói typescript nằm ở node_modules cạnh file shim."""
    d = os.path.dirname(exe)
    for cand in (os.path.join(d, 'node_modules', 'typescript'), os.path.join(os.path.dirname(d), 'typescript'),
                 os.path.join(os.path.dirname(d), 'lib', 'node_modules', 'typescript')):
        found = _from_package(cand)
        if found:
            return found
    return None


def find_node(arg=None):
    if arg:
        p = os.path.abspath(arg)
        if os.path.isdir(p):
            for name in ('node.exe', 'node'):
                if os.path.isfile(os.path.join(p, name)):
                    return os.path.join(p, name)
            raise UserError(f'--node: không thấy node trong {arg}')
        if not os.path.isfile(p):
            raise UserError(f'--node: không tìm thấy {arg}')
        return p
    exe = shutil.which('node')
    if not exe:
        raise UserError('không tìm thấy node trong PATH: cài Node.js hoặc truyền --node <đường dẫn node>')
    return exe


def ignore_deprecations(version):
    """Giá trị ignoreDeprecations hợp lệ cho bản TypeScript (5.x: "5.0", 6.x: "6.0"), None nếu không cần/không rõ."""
    m = re.match(r'(\d+)\.', version or '')
    if not m:
        return None
    major = int(m.group(1))
    return f'{major}.0' if major >= 5 else None


def rebase_paths(options, base_dir):
    """Đổi các compilerOptions là đường dẫn tương đối (tính từ tsconfig.json của dự án) thành đường dẫn tuyệt đối.

    tsconfig tạm nằm ngoài dự án nên tsc sẽ tính đường dẫn tương đối theo thư mục tạm: baseUrl, rootDir,
    declarationDir, rootDirs, và paths khi không có baseUrl (paths có baseUrl thì tính theo baseUrl, đã tuyệt đối).
    """
    def absolute(v):
        if not isinstance(v, str) or not v:
            return v
        return os.path.normpath(os.path.join(base_dir, v)).replace('\\', '/')
    for key in ('baseUrl', 'rootDir', 'declarationDir'):
        if key in options:
            options[key] = absolute(options[key])
    if isinstance(options.get('rootDirs'), list):
        options['rootDirs'] = [absolute(v) for v in options['rootDirs']]
    if isinstance(options.get('paths'), dict) and 'baseUrl' not in options:
        options['paths'] = {k: [absolute(v) for v in vs] if isinstance(vs, list) else vs
                            for k, vs in options['paths'].items()}
    return options


def build_config(project, version):
    """(dict tsconfig tạm, danh sách ghi chú). Thiếu temp/ -> UserError kèm gợi ý."""
    base = os.path.join(project, 'temp', 'tsconfig.cocos.json')
    decl_dir = os.path.join(project, 'temp', 'declarations')
    decls = sorted(glob.glob(os.path.join(glob.escape(decl_dir), '*.d.ts')))
    if not os.path.isfile(base) or not os.path.isfile(os.path.join(decl_dir, 'cc.d.ts')):
        raise UserError(f'thiếu {_files.rel(decl_dir, project)}/cc.d.ts hoặc temp/tsconfig.cocos.json: {HINT_DECL}')
    notes = []
    options = {}
    user_cfg = os.path.join(project, 'tsconfig.json')
    user_lib = []
    if os.path.isfile(user_cfg):
        data = read_jsonc(user_cfg)
        opts = data.get('compilerOptions') if isinstance(data, dict) else None
        if isinstance(opts, dict):
            for k, v in opts.items():
                if k == 'lib' and isinstance(v, list):
                    user_lib = [str(x) for x in v]
                elif k not in DROP_OPTIONS:
                    options[k] = v
            rebase_paths(options, project)
            if 'ignoreDeprecations' in opts:
                notes.append(f'bỏ ignoreDeprecations "{opts["ignoreDeprecations"]}" của tsconfig.json (đặt theo bản tsc)')
    lib = []
    for x in user_lib + BASE_LIB:
        if x.lower() not in [y.lower() for y in lib]:
            lib.append(x)
    options.update({'noEmit': True, 'skipLibCheck': True, 'lib': lib, 'types': []})
    ign = ignore_deprecations(version)
    if ign:
        options['ignoreDeprecations'] = ign
    fwd = lambda p: p.replace('\\', '/')  # noqa: E731
    cfg = {
        'extends': fwd(base),
        'compilerOptions': options,
        'files': [fwd(p) for p in decls],
        'include': [fwd(os.path.join(project, 'assets')) + '/**/*.ts'],
    }
    return cfg, notes


def parse_output(text):
    """{file: [(line, col, sev, code, msg)]}; lỗi không gắn file nằm dưới khoá ''."""
    groups = {}
    last = None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line:
            continue
        m = _DIAG.match(line)
        if m:
            last = [int(m['line']), int(m['col']), m['sev'], m['code'], m['msg']]
            groups.setdefault(m['file'].replace('\\', '/'), []).append(last)
            continue
        m = _GLOBAL.match(line)
        if m:
            last = [0, 0, m['sev'], m['code'], m['msg']]
            groups.setdefault('', []).append(last)
            continue
        if last is not None and raw[:1].isspace():
            last[4] += '\n' + raw.rstrip()
        else:
            last = [0, 0, 'message', '', line]
            groups.setdefault('', []).append(last)
    return groups


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py check-ts',
        description='Type-check mọi assets/**/*.ts của dự án Cocos bằng tsc với khai báo engine của editor '
                    '(temp/declarations). tsconfig tạm nằm ngoài dự án.',
        epilog='Ví dụ: u2c.py check-ts .   |   u2c.py check-ts <dự án> --tsc <thư mục node_modules/typescript>')
    parser.add_argument('project', nargs='?', default='.', help='gốc dự án Cocos (mặc định thư mục hiện tại)')
    parser.add_argument('--node', help='file chạy node (mặc định: node trong PATH)')
    parser.add_argument('--tsc', help='gói typescript (thư mục), lib/tsc.js hoặc file chạy tsc; mặc định tìm trong '
                        'dự án, extensions/*/node_modules rồi PATH')
    parser.add_argument('--show-config', action='store_true', help='in tsconfig tạm đã dùng (để chạy lại tsc bằng tay)')
    args = parser.parse_args(argv)

    start = cli.existing_path(args.project, 'dự án Cocos')
    project = start if _files.is_project_root(start) else _files.project_of(start)
    if not project:
        raise UserError(f'không tìm thấy dự án Cocos (thư mục có assets/ và package.json) ở {args.project}')
    if not glob.glob(os.path.join(glob.escape(project), 'assets', '**', '*.ts'), recursive=True):
        raise UserError(f'không có file .ts nào trong {_files.rel(os.path.join(project, "assets"), project)}')
    tsc, version, source = find_tsc(project, args.tsc)
    is_js = tsc.lower().endswith('.js')
    node = find_node(args.node) if is_js else None
    if not version:
        probe_cmd = ([node, tsc] if is_js else [tsc]) + ['--version']
        try:
            probe = subprocess.run(probe_cmd, capture_output=True)
        except OSError as err:
            raise UserError(f'không chạy được tsc ({" ".join(probe_cmd[:2])}): {err}') from None
        m = re.search(r'(\d+\.\d+\.\d+)', probe.stdout.decode('utf-8', 'replace'))
        version = m.group(1) if m else None
    cfg, notes = build_config(project, version)
    tally = cli.Tally()
    for note in notes:
        tally.add('ghi chú tsconfig', note)
    print(f'TypeScript {version or "?"} ({source}); khai báo: temp/declarations ({len(cfg["files"])} file); '
          f'lib {", ".join(cfg["compilerOptions"]["lib"])}')
    tmp = tempfile.mkdtemp(prefix='u2c-check-ts-')
    try:
        cfg_path = os.path.join(tmp, 'tsconfig.json')
        with open(cfg_path, 'w', encoding='utf-8', newline='\n') as fh:
            json.dump(cfg, fh, indent=2, ensure_ascii=False)
        if args.show_config:
            print(json.dumps(cfg, indent=2, ensure_ascii=False))
        cmd = ([node, tsc] if is_js else [tsc]) + ['-p', cfg_path, '--pretty', 'false']
        try:
            proc = subprocess.run(cmd, cwd=project, capture_output=True)
        except OSError as err:
            raise UserError(f'không chạy được tsc ({" ".join(cmd[:2])}): {err}') from None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    out = proc.stdout.decode('utf-8', 'replace') + proc.stderr.decode('utf-8', 'replace')
    groups = parse_output(out)
    n_err = sum(1 for items in groups.values() for it in items if it[2] == 'error')
    if proc.returncode == 0 and not n_err:
        print('OK: không có lỗi type.')
        tally.report(sys.stderr, title='Ghi chú')
        return 0
    for f in sorted(groups):
        items = groups[f]
        label = _files.rel(os.path.join(project, f), project) if f else '(chung, không gắn file)'
        print(f'\n{label}: {len(items)} lỗi')
        for line, col, sev, code, msg in items:
            where = f'dòng {line}:{col} ' if line else ''
            print(f'  {where}{code} {msg}'.rstrip() + ('' if sev == 'error' else f' [{sev}]'))
    if not groups:
        print(out.strip() or f'tsc thoát với mã {proc.returncode} mà không in gì')
    print(f'\nTổng: {n_err} lỗi trong {len([f for f in groups if f])} file (tsc exit {proc.returncode})')
    tally.report(sys.stderr, title='Ghi chú')
    return 1
