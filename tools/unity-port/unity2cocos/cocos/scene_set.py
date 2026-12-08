"""Lệnh `scene-set`: sửa nhanh một node trong .scene/.prefab Cocos mà không mở editor.

    u2c.py scene-set --scene <file.scene> "<đường dẫn node>" node pos=0,1,2 euler=0,90,0 scale=2 active=false
    u2c.py scene-set --prefab <file.prefab> "<Gốc/Con>" Label _string="Xin chào" _fontSize=48
    u2c.py scene-set --scene <file.scene> "<node>" SoundManager volume=0.5 --project <dự án Cocos>
    u2c.py scene-set --scene <file.scene> --tree [lọc]

Quy tắc:
- Kiểm tra hết mọi phép gán trước; chỉ cần một cái sai (node/component/thuộc tính không có, sai kiểu) là không ghi gì.
- Đóng scene/prefab trong editor trước khi sửa, nếu không editor lưu đè mất thay đổi.
- Giữ nguyên định dạng file; phần không sửa giữ đúng từng byte.
"""
import argparse
import copy
import json
import os
import re
import sys

from ..core import cli
from ..core.cli import UserError
from . import cocos_assets, ids, jsonio, quat
from .cc_scene import Scene, is_ref, vec3

NODE_KEYS = ('pos', 'scale', 'euler', 'active')
SYSTEM_KEYS = ('__type__', 'node', '_id', '__prefab', '__editorExtras__', '_name', '_objFlags')
VEC_FIELDS = {
    'cc.Vec2': ('x', 'y'), 'cc.Vec3': ('x', 'y', 'z'), 'cc.Vec4': ('x', 'y', 'z', 'w'),
    'cc.Quat': ('x', 'y', 'z', 'w'), 'cc.Size': ('width', 'height'), 'cc.Color': ('r', 'g', 'b', 'a'),
}
_IDX_RE = re.compile(r'^(.*?)\[(\d+)\]$')
_PART_RE = re.compile(r'^([^\[\]]+)((?:\[\d+\])*)$')


def short(v, limit=80):
    """Giá trị JSON một dòng để in."""
    s = jsonio.dumps(v, jsonio.Format(indent=None, item_sep=', ', key_sep=': '))
    return s if len(s) <= limit else s[:limit - 3] + '...'


def parse_numbers(text, count, what):
    parts = [p.strip() for p in text.split(',')]
    if len(parts) not in count:
        raise UserError(f'{what} cần {" hoặc ".join(str(c) for c in count)} số cách nhau bằng dấu phẩy, nhận "{text}"')
    out = []
    for p in parts:
        try:
            v = float(p)
        except ValueError:
            raise UserError(f'{what}: "{p}" không phải số') from None
        if v != v or v in (float('inf'), float('-inf')):
            raise UserError(f'{what}: "{p}" không hợp lệ')
        out.append(v)
    return out


def parse_bool(text, what):
    t = text.strip().lower()
    if t in ('true', '1', 'yes', 'on'):
        return True
    if t in ('false', '0', 'no', 'off'):
        return False
    raise UserError(f'{what} cần true/false, nhận "{text}"')


def _no_constant(name):
    raise ValueError(f'{name} không hợp lệ trong JSON')


def parse_json_value(text):
    """JSON nếu đọc được (không nhận NaN/Infinity), không thì giữ nguyên chuỗi."""
    try:
        return json.loads(text, parse_constant=_no_constant)
    except ValueError:
        return text


def parse_color(text, old):
    t = text.strip()
    if t.startswith('#'):
        h = t[1:]
        if len(h) not in (6, 8) or any(c not in '0123456789abcdefABCDEF' for c in h):
            raise UserError(f'màu "{text}" không hợp lệ (#RRGGBB hoặc #RRGGBBAA)')
        vals = [int(h[i:i + 2], 16) for i in range(0, len(h), 2)]
    else:
        vals = parse_numbers(t, (3, 4), 'màu')
    if len(vals) == 3:
        vals.append(old.get('a', 255))
    for v in vals:
        if not (0 <= v <= 255) or v != int(v):
            raise UserError(f'màu "{text}": mỗi kênh là số nguyên 0..255')
    return {'__type__': 'cc.Color', 'r': int(vals[0]), 'g': int(vals[1]), 'b': int(vals[2]), 'a': int(vals[3])}


def convert_value(old, text, label):
    """Giá trị mới cho thuộc tính đang có giá trị `old` (kiểm kiểu)."""
    if isinstance(old, dict):
        if is_ref(old):
            raise UserError(f'{label} là tham chiếu node/component trong file; sửa trong editor')
        if '__uuid__' in old:
            v = text.strip()
            if v in ('null', ''):
                return None
            if not ids.is_uuid(ids.split_sub(v)[0]):
                raise UserError(f'{label} là tham chiếu asset: cần uuid (vd <uuid> hoặc <uuid>@f9941), nhận "{text}"')
            return {'__uuid__': v, '__expectedType__': old.get('__expectedType__', 'cc.Asset')}
        typ = old.get('__type__')
        if typ == 'cc.Color':
            return parse_color(text, old)
        if typ in VEC_FIELDS:
            fields = VEC_FIELDS[typ]
            nums = parse_numbers(text, (len(fields),), label)
            out = dict(old)
            out.update(zip(fields, nums))
            return out
        new = parse_json_value(text)
        if not isinstance(new, dict):
            raise UserError(f'{label} là object ({typ or "dict"}); cần JSON object, nhận "{text}"')
        return new
    if isinstance(old, bool):
        return parse_bool(text, label)
    if isinstance(old, (int, float)):
        new = parse_json_value(text)
        if isinstance(new, bool) or not isinstance(new, (int, float)):
            raise UserError(f'{label} là số; nhận "{text}"')
        return new
    if isinstance(old, str):
        return text
    if isinstance(old, list):
        new = parse_json_value(text)
        if not isinstance(new, list):
            raise UserError(f'{label} là mảng; cần JSON array, nhận "{text}"')
        return new
    # old là null hoặc khoá mới: uuid -> tham chiếu asset (kiểu chung cc.Asset); còn lại đọc JSON
    v = text.strip()
    if '-' in v and ids.is_uuid(ids.split_sub(v)[0]):
        return {'__uuid__': v, '__expectedType__': 'cc.Asset'}
    return parse_json_value(text)


def split_key(key):
    """'a.b[2].c' -> ['a', 'b', 2, 'c']."""
    out = []
    for part in key.split('.'):
        m = _PART_RE.match(part)
        if not part or not m or not m.group(1):
            raise UserError(f'khoá "{key}" không hợp lệ')
        out.append(m.group(1))
        out.extend(int(i) for i in re.findall(r'\[(\d+)\]', m.group(2)))
    return out


def resolve_component(scene, node, name, project):
    """Chỉ số component trên node theo tên: kiểu chính xác, cc.<tên>, hoặc tên script (cần dự án)."""
    m = _IDX_RE.match(name)
    base, idx = (m.group(1), int(m.group(2))) if m else (name, None)
    candidates = [base]
    if not base.startswith('cc.'):
        candidates.append('cc.' + base)
    found = []
    for typ in candidates:
        found = scene.comps_of_type(node, typ)
        if found:
            break
    script_err = None
    if not found and not base.startswith('cc.') and not ids.is_class_id(base):
        if project is None:
            script_err = 'không biết dự án Cocos để tra tên script (thêm --project)'
        else:
            try:
                cid = project.scripts().class_id(base)
                found = scene.comps_of_type(node, cid)
            except UserError as err:
                script_err = str(err)
    if not found:
        names = project.scripts().type_names() if project else {}
        have = [names.get(scene.type_of(c), scene.type_of(c)) for c in scene.components(node)]
        hint = f' ({script_err})' if script_err else ''
        raise UserError(f'node "{scene.path_of(node)}" không có component "{name}"{hint}; đang có: '
                        + (', '.join(have) or 'không có component nào'))
    if idx is None:
        if len(found) > 1:
            raise UserError(f'node "{scene.path_of(node)}" có {len(found)} component "{base}": ghi rõ {base}[0]..'
                            f'{base}[{len(found) - 1}]')
        return found[0]
    if idx >= len(found):
        raise UserError(f'node "{scene.path_of(node)}" chỉ có {len(found)} component "{base}"')
    return found[idx]


def plan_node_edit(scene, node, key, text):
    """[(object, field, old, new)] cho một phép gán node."""
    o = scene.obj(node)
    if key == 'pos':
        nums = parse_numbers(text, (3,), 'pos')
        return [(o, '_lpos', o.get('_lpos'), vec3(*nums))]
    if key == 'scale':
        nums = parse_numbers(text, (1, 3), 'scale')
        if len(nums) == 1:
            nums = nums * 3
        return [(o, '_lscale', o.get('_lscale'), vec3(*nums))]
    if key == 'euler':
        nums = parse_numbers(text, (3,), 'euler')
        q = quat.from_euler(*nums)
        return [(o, '_lrot', o.get('_lrot'), {'__type__': 'cc.Quat', 'x': q[0], 'y': q[1], 'z': q[2], 'w': q[3]}),
                (o, '_euler', o.get('_euler'), vec3(*nums))]
    if key == 'active':
        return [(o, '_active', o.get('_active'), parse_bool(text, 'active'))]
    raise UserError(f'khoá node "{key}" không hỗ trợ; dùng: {", ".join(NODE_KEYS)}')


def plan_comp_edit(comp_obj, key, text, label, allow_new):
    keys = split_key(key)
    if keys[0] in SYSTEM_KEYS:
        raise UserError(f'{label}: không sửa khoá hệ thống "{key}"')
    holder = comp_obj
    for k in keys[:-1]:
        try:
            holder = holder[k]
        except (KeyError, IndexError, TypeError):
            raise UserError(f'{label}: không có "{key}"') from None
        if is_ref(holder) or not isinstance(holder, (dict, list)):
            raise UserError(f'{label}: "{key}" đi qua giá trị không phải object/mảng')
    last = keys[-1]
    if isinstance(holder, list):
        if not isinstance(last, int) or last >= len(holder):
            raise UserError(f'{label}: chỉ số "{key}" ngoài mảng')
        old = holder[last]
    elif last in holder:
        old = holder[last]
    elif allow_new:
        old = None
    else:
        avail = [k for k in holder if isinstance(k, str) and not k.startswith('__') and k not in SYSTEM_KEYS]
        raise UserError(f'{label}: không có thuộc tính "{key}" (thêm --allow-new nếu script mới thêm property). '
                        f'Đang có: {", ".join(avail) or "không có thuộc tính nào ngoài khoá hệ thống"}')
    return [(holder, last, old, convert_value(old, text, f'{label}.{key}'))]


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py scene-set',
        description='Sửa nhanh position/scale/euler/active của node hoặc thuộc tính component trong .scene/.prefab.',
        epilog='Ví dụ: u2c.py scene-set --scene assets/6.Scenes/PlayScene.scene "World/WCam" node pos=0,0,100 '
               'euler=-30,0,0 | ... "UI/Endcard/Win/Sprite/Text-001" Label _string="You Win!" | ... --tree Endcard')
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument('--scene', help='file .scene cần sửa')
    src.add_argument('--prefab', help='file .prefab cần sửa')
    parser.add_argument('node_path', nargs='?', help='đường dẫn node: "A/B/C" (scene: từ dưới cc.Scene; prefab: '
                        'bắt đầu bằng tên node gốc). Anh em trùng tên: "Item[1]"')
    parser.add_argument('target', nargs='?', help='"node" (pos, scale, euler, active) hoặc tên component: cc.Label, '
                        'Label, tên script (SoundManager), class id; trùng kiểu: "Sprite[1]"')
    parser.add_argument('assignments', nargs='*', metavar='key=value',
                        help='node: pos=x,y,z scale=x,y,z|s euler=x,y,z (độ, Euler Cocos) active=true|false. '
                             'component: tên thuộc tính (vd _string, _color=#ff0000, _contentSize=100,50, a.b[0]=1); '
                             'giá trị đọc như JSON, không được thì là chuỗi; asset: uuid hoặc null')
    parser.add_argument('--project', help='dự án Cocos (thư mục có assets/) để tra tên script; mặc định đi lên từ file')
    parser.add_argument('--allow-new', action='store_true', help='cho phép thêm thuộc tính component chưa có trong file')
    parser.add_argument('--dry-run', action='store_true', help='chỉ in thay đổi, không ghi file')
    parser.add_argument('--tree', nargs='?', const='', metavar='LỌC', help='in cây node (lọc theo chuỗi) rồi thoát')
    args = parser.parse_args(argv)

    path = args.scene or args.prefab
    want_ext = '.scene' if args.scene else '.prefab'
    if not os.path.isfile(path):
        raise UserError(f'không tìm thấy file: {path}')
    if os.path.splitext(path)[1].lower() != want_ext:
        raise UserError(f'{"--scene" if args.scene else "--prefab"} cần file {want_ext}: {path}')
    scene = Scene.load(path)
    if args.prefab and not scene.is_prefab:
        raise UserError(f'{path}: không phải prefab (object đầu không phải cc.Prefab)')
    if args.scene and scene.is_prefab:
        raise UserError(f'{path}: là prefab, dùng --prefab')

    project = None
    if args.project:
        project = cocos_assets.AssetDB(args.project)
    else:
        try:
            project = cocos_assets.AssetDB.find(path)
        except UserError:
            project = None

    if args.tree is not None:
        names = project.scripts().type_names() if project else {}
        lines = scene.format_tree(args.tree or None, names)
        for line in lines:
            print(line)
        if not lines:
            raise UserError(f'không có node nào khớp "{args.tree}"')
        return 0

    if not args.node_path or not args.target or not args.assignments:
        raise UserError('cần: "<đường dẫn node>" <node|Component> key=value [...] (hoặc --tree)')

    node = scene.find(args.node_path)
    if scene.type_of(node) != 'cc.Node':
        raise UserError('đường dẫn trỏ vào cc.Scene; chỉ sửa được node')
    node_label = scene.path_of(node)
    tally = cli.Tally()

    edits = []
    if args.target == 'node':
        if scene.is_instance_stub(node):
            raise UserError(f'node "{node_label}" là nested prefab: transform nằm trong propertyOverrides của '
                            'PrefabInstance; sửa trong editor')
        target_label = 'node'
        for a in args.assignments:
            key, sep, value = a.partition('=')
            if not sep or not key:
                raise UserError(f'phép gán phải có dạng key=value, nhận "{a}"')
            for e in plan_node_edit(scene, node, key.strip(), value):
                edits.append((key.strip(),) + e)
    else:
        comp = resolve_component(scene, node, args.target, project)
        target_label = scene.type_of(comp)
        if project:
            target_label = project.scripts().type_names().get(target_label, target_label)
        for a in args.assignments:
            key, sep, value = a.partition('=')
            if not sep or not key:
                raise UserError(f'phép gán phải có dạng key=value, nhận "{a}"')
            for e in plan_comp_edit(scene.obj(comp), key.strip(), value, f'{node_label} {target_label}', args.allow_new):
                edits.append((key.strip(),) + e)

    changed = 0
    for key, holder, field, old, new in edits:
        if old == new and (field in holder if isinstance(holder, dict) else True):
            tally.add('giữ nguyên (giá trị như cũ)', f'{key}')
            continue
        print(f'{node_label}  {target_label}.{field}: {short(old)} -> {short(new)}')
        holder[field] = copy.deepcopy(new)
        changed += 1

    if changed and not args.dry_run:
        scene.save()
        print(f'Đã ghi {path} ({changed} thay đổi). Nhớ đóng scene/prefab này trong editor trước khi mở lại.')
    elif changed:
        print(f'--dry-run: không ghi ({changed} thay đổi).')
    else:
        print('Không có gì thay đổi.')
    tally.report(sys.stderr, title='Ghi chú')
    return 0
