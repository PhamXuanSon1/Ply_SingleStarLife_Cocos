"""Lệnh `check-scripts`: kiểm script TS của dự án Cocos trước khi mở editor (không cần node).

    u2c.py check-scripts [<dự án | thư mục script>] [--strict]

Kiểm:
1. Mỗi file tối đa một Component @ccclass. Hai Component trong một file thì Cocos từ chối CẢ bundle script
   ("Each script can have at most one Component", rồi báo mọi class là missing): lỗi.
2. Tên @ccclass trùng giữa hai file (class sau đè class trước, getComponent('Tên') trả nhầm): lỗi.
   Tên file / tên class / tên @ccclass khác nhau: cảnh báo.
3. Vòng import. Chỉ tính import còn lại sau biên dịch: như Babel (preset-typescript) mà Creator dùng, import chỉ
   dùng làm kiểu hoặc không dùng bị bỏ (vd `import { PoolManager }` không dùng trong PoolControl của dự án cũ).
   Vòng chỉ dùng giá trị của nhau trong method (UI <-> PointerController của base) chạy được: cảnh báo (lỗi khi
   --strict). Vòng mà một file dùng class của file kia LÚC NẠP MODULE (`extends X`, `@property(X)`, khởi tạo
   static, câu lệnh top-level) là lỗi: tuỳ thứ tự nạp, module nạp sau chưa khởi tạo xong nên X là undefined /
   ReferenceError, class hỏng và Cocos báo thiếu class / property mất kiểu.
4. .ts thiếu .meta (scene không tham chiếu được, phải commit kèm .meta) hoặc hai .meta trùng uuid: cảnh báo / lỗi;
   .meta hỏng (JSON sai): lỗi.
File .ts không đọc được (không phải UTF-8): lỗi của riêng file đó, các file khác vẫn được kiểm.

Exit 0: không lỗi (cảnh báo không tính, trừ --strict); 1: có lỗi; 2: đầu vào sai.
"""
import argparse
import os
import sys

from ..core import cli
from ..core.cli import UserError
from ..cocos import jsonio
from . import _files, _ts

WHY_TEXT = {
    'extends': 'kế thừa (extends)',
    'decorator': 'tham số decorator',
    'static': 'khởi tạo static',
    'top-level': 'câu lệnh top-level',
}


def find_cycles(project):
    """Danh sách SCC (list Module) có vòng: >1 module, hoặc 1 module tự import. Kèm đồ thị cạnh runtime."""
    mods = list(project.modules.values())
    edges = {id(m): [] for m in mods}
    for m in mods:
        for imp in m.runtime_imports():
            target = project.resolve(m, imp.spec)
            if target is not None and target not in edges[id(m)]:
                edges[id(m)].append(target)
    # Tarjan lặp (không đệ quy)
    index, low, on_stack, stack, out = {}, {}, set(), [], []
    counter = [0]
    for root in mods:
        if id(root) in index:
            continue
        work = [(root, 0)]
        while work:
            node, pos = work.pop()
            key = id(node)
            if pos == 0:
                index[key] = low[key] = counter[0]
                counter[0] += 1
                stack.append(node)
                on_stack.add(key)
            succ = edges[key]
            if pos < len(succ):
                work.append((node, pos + 1))
                nxt = succ[pos]
                if id(nxt) not in index:
                    work.append((nxt, 0))
                elif id(nxt) in on_stack:
                    low[key] = min(low[key], index[id(nxt)])
                continue
            if low[key] == index[key]:
                comp = []
                while True:
                    w = stack.pop()
                    on_stack.discard(id(w))
                    comp.append(w)
                    if w is node:
                        break
                if len(comp) > 1 or node in edges[key]:
                    out.append(sorted(comp, key=lambda m: m.rel))
            if work:
                parent = work[-1][0]
                low[id(parent)] = min(low[id(parent)], low[key])
    out.sort(key=lambda comp: comp[0].rel)
    return out, edges


def cycle_path(comp, edges):
    """Một vòng cụ thể trong SCC, bắt đầu từ module đầu tiên: [A, B, ..., A]."""
    start = comp[0]
    if start in edges[id(start)]:
        return [start, start]
    members = {id(m) for m in comp}
    prev = {id(start): None}
    queue = [start]
    while queue:
        node = queue.pop(0)
        for nxt in edges[id(node)]:
            if id(nxt) not in members:
                continue
            if nxt is start:
                path = [node]                       # node, cha của node, ..., start
                while prev[id(path[-1])] is not None:
                    path.append(prev[id(path[-1])])
                return list(reversed(path)) + [start]
            if id(nxt) not in prev:
                prev[id(nxt)] = node
                queue.append(nxt)
    return comp + [start]


def load_time_uses(project, comp):
    """[(module, Use, module nguồn, tên export)] các chỗ dùng lúc nạp một binding import từ module cùng vòng."""
    members = {id(m) for m in comp}
    hits = []
    for m in comp:
        binds = m.bindings()
        targets = {}
        for local, (imp, imported) in binds.items():
            t = project.resolve(m, imp.spec)
            if t is not None and id(t) in members:
                targets[local] = (t, imported)
        seen = set()
        for u in m.uses:
            if u.imm and u.name in targets and (u.name, u.line) not in seen:
                seen.add((u.name, u.line))
                hits.append((m, u) + targets[u.name])
    return hits


def check_metas(project, report):
    by_uuid = {}
    for m in sorted(project.modules.values(), key=lambda m: m.rel):
        meta = m.path + '.meta'
        if not os.path.isfile(meta):
            report.warn(f'{m.rel}: thiếu .meta (mở editor để sinh, rồi commit kèm .ts; scene chưa tham chiếu được)')
            continue
        try:
            data, _ = jsonio.read(meta)
        except UserError as err:
            # .meta hỏng: editor không nạp được script này (scene mất tham chiếu) -> lỗi của mục này, kiểm tiếp
            why = str(err)
            why = why[len(meta) + 2:] if why.startswith(meta + ': ') else why
            report.error(f'{m.rel}.meta: {why}')
            continue
        u = data.get('uuid') if isinstance(data, dict) else None
        if not u:
            report.error(f'{m.rel}.meta: không có uuid')
            continue
        by_uuid.setdefault(u, []).append(m.rel)
    for u, rels in sorted(by_uuid.items()):
        if len(rels) > 1:
            report.error(f'uuid {u} trùng ở {", ".join(rels)} (chép file kèm .meta?): hai script cùng class id, '
                         'scene trỏ nhầm; xoá .meta của bản chép để editor sinh uuid mới')


class Report:
    def __init__(self):
        self.errors = []
        self.warnings = []

    def error(self, text):
        self.errors.append(text)
        print(f'  LỖI      {text}')

    def warn(self, text):
        self.warnings.append(text)
        print(f'  cảnh báo {text}')

    def ok(self, text):
        print(f'  OK       {text}')


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py check-scripts',
        description='Kiểm script TypeScript của dự án Cocos: mỗi file một Component @ccclass, tên @ccclass trùng, '
                    'tên file/class, vòng import (lỗi khi dùng class của nhau lúc nạp module), .ts thiếu .meta.',
        epilog='Ví dụ: u2c.py check-scripts .   |   u2c.py check-scripts assets/7.Scripts --strict')
    parser.add_argument('path', nargs='?', default='.',
                        help='gốc dự án Cocos (quét assets/) hoặc thư mục chứa script; mặc định thư mục hiện tại')
    parser.add_argument('--strict', action='store_true',
                        help='cảnh báo (vòng import chỉ dùng trong method, tên file khác tên class...) cũng tính là lỗi')
    args = parser.parse_args(argv)

    path = cli.existing_path(args.path, 'dự án hoặc thư mục script')
    if not os.path.isdir(path):
        raise UserError(f'cần thư mục (gốc dự án hoặc thư mục script): {args.path}')
    if _files.is_project_root(path):
        project_root, top = path, os.path.join(path, 'assets')
    else:
        project_root, top = _files.project_of(path), path
    tally = cli.Tally()
    decl = _ts.engine_declarations(project_root)
    cc_comps, from_decl = _ts.cc_components(decl)
    if not from_decl:
        tally.add('không có khai báo engine (temp/declarations): dùng danh sách Component dựng sẵn',
                  'mở dự án trong Cocos Creator một lần để sinh temp/declarations')
    project = _ts.Project(top, project_root, cc_comps, tally)
    if not project.modules and not project.unreadable:
        raise UserError(f'không có file .ts nào dưới {args.path}')
    shown_root = project_root or top
    print(f'Script: {len(project.modules)} file .ts dưới {_files.rel(top, shown_root) if project_root else top}'
          + (f' (+ {len(project.unreadable)} file không đọc được)' if project.unreadable else ''))
    report = Report()
    if project.unreadable:
        print('\n0. Đọc script')
        for rel, why in project.unreadable:
            report.error(f'{rel}: {why}: không kiểm được file này (mục 1-4); Creator đọc script dạng UTF-8, lưu lại '
                         'file bằng UTF-8')

    # 1. mỗi file một Component
    print('\n1. Mỗi file tối đa một Component @ccclass')
    n_comp_files = 0
    bad = 0
    for m in sorted(project.modules.values(), key=lambda m: m.rel):
        comps = project.components(m)
        real = [c for c, k in comps if k == 'component']
        for c, k in comps:
            if k == 'unknown':
                tally.add('class @ccclass có base không xác định (không tính là Component)',
                          f'{m.rel}:{c.line} {c.name} extends {c.base}')
        if real:
            n_comp_files += 1
        if len(real) > 1:
            bad += 1
            names = ', '.join(f'{c.name} (dòng {c.line})' for c in real)
            report.error(f'{m.rel}: {len(real)} Component @ccclass: {names}. Cocos từ chối cả bundle script '
                         '("Each script can have at most one Component") và báo mọi class là missing; tách ra file riêng')
    if not bad:
        report.ok(f'{n_comp_files} file có Component, mỗi file đúng một')

    # 2. tên
    print('\n2. Tên @ccclass, tên file, tên class')
    names = project.ccclass_names()
    n_issue = 0
    for name, owners in sorted(names.items()):
        if len(owners) > 1:
            n_issue += 1
            where = ', '.join(f'{m.rel}:{c.line}' for m, c, _comp in owners)
            report.error(f'tên @ccclass "{name}" trùng ở {where}: class nạp sau đè class trước '
                         f'("A Class already exists with the same name"), getComponent("{name}") trả nhầm')
    for m in sorted(project.modules.values(), key=lambda m: m.rel):
        real = [c for c, k in project.components(m) if k == 'component']
        if len(real) != 1:
            continue
        c = real[0]
        if c.name and c.name != '<default>' and c.name != m.stem:
            n_issue += 1
            report.warn(f'{m.rel}: tên file "{m.stem}" khác tên class "{c.name}" (dòng {c.line})')
        if c.ccname and c.name and c.name != '<default>' and c.ccname != c.name:
            n_issue += 1
            report.warn(f'{m.rel}: @ccclass("{c.ccname}") khác tên class "{c.name}" (getComponent theo chuỗi '
                        f'phải dùng "{c.ccname}")')
    if not n_issue:
        report.ok(f'{len(names)} tên @ccclass, không trùng; tên file khớp tên class')

    # 3. vòng import
    print('\n3. Vòng import')
    cycles, edges = find_cycles(project)
    if not cycles:
        report.ok('không có vòng import')
    for comp in cycles:
        path_mods = cycle_path(comp, edges)
        label = ' -> '.join(m.rel for m in path_mods)
        if len(comp) > len(path_mods) - 1:
            label += f'  (cả nhóm {len(comp)} file: {", ".join(m.rel for m in comp)})'
        hits = load_time_uses(project, comp)
        if hits:
            # module nguồn S bắt đầu nạp trước M: S nạp các phụ thuộc trước, theo vòng tới M; thân M chạy khi thân S
            # chưa chạy -> binding của S còn undefined. M nạp trước S thì S đã xong khi thân M chạy.
            lines = [f'{m.rel}:{u.line} dùng {u.name} ({WHY_TEXT.get(u.why, u.why)}) từ {src.rel}; '
                     f'hỏng khi {src.rel} được import trước {m.rel}'
                     for m, u, src, _exp in hits]
            report.error(f'vòng {label}\n'
                         + ''.join(f'             {x}\n' for x in lines)
                         + '           Dùng class của file cùng vòng lúc nạp module: kết quả tuỳ thứ tự Cocos nạp script. '
                           'Thứ tự xấu thì giá trị còn undefined (hoặc ReferenceError), class hỏng, Cocos báo thiếu '
                           'class / property mất kiểu. Sửa: tách phần dùng chung ra file thứ ba không import ngược, hoặc '
                           'chỉ dùng trong method.')
        elif args.strict:
            report.error(f'vòng {label} (chỉ dùng giá trị của nhau trong method; --strict)')
        else:
            report.warn(f'vòng {label} (chỉ dùng giá trị của nhau trong method/khởi tạo field: chạy được)')

    # 4. meta
    print('\n4. .meta của script')
    before = len(report.errors) + len(report.warnings)
    check_metas(project, report)
    if len(report.errors) + len(report.warnings) == before:
        report.ok(f'{len(project.modules)} file có .meta, uuid không trùng')

    n_err = len(report.errors) + (len(report.warnings) if args.strict else 0)
    print(f'\nTổng: {len(report.errors)} lỗi, {len(report.warnings)} cảnh báo'
          + (' (--strict: cảnh báo tính là lỗi)' if args.strict and report.warnings else ''))
    tally.report(sys.stderr)
    return 1 if n_err else 0
