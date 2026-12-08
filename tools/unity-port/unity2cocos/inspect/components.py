"""Lệnh `components`: mọi component theo object trong .unity/.prefab (.asset cũng nhận), dump field (docs/06 §11.2).

    u2c.py components <scene|prefab> [Class...] [--tree] [--colors] [--object <tên|đường dẫn>] [--fields]

- Mặc định: một dòng mỗi component `đường dẫn object | kiểu | class script`.
- Có Class (kiểu Unity như Camera, hoặc tên script như DOTweenAnimation; tên script khớp cả chuỗi con) hoặc
  --fields: in thêm mọi field đã serialize (đã áp override của prefab instance; field bị override có đánh dấu).
- --tree: cây GameObject kèm TRS local (Euler suy từ quaternion, không dùng m_LocalEulerAnglesHint) và component.
- --colors: mọi màu của SpriteRenderer / UI (Image, Text, TMP...) / script / Camera / Light / TextMesh /
  LineRenderer / TrailRenderer: 0–1 và ×255 (§5.5); màu đèn kèm giá trị đã bình phương (§5.6). Nhận cả Color32
  ({rgba: N}: TextMesh, TMP m_faceColor/m_outlineColor), list màu (palette: `field[i]`), Gradient (colorGradient
  của Line/TrailRenderer: từng key kèm thời điểm) và gradient 4 góc của TMP khi m_enableVertexGradient bật.
- --object: chỉ object đó và con cháu.
- Document không thuộc GameObject (RenderSettings, LightmapSettings, ScriptableObject trong .asset) in với
  đường dẫn "(file)".
- Exit: 0 có kết quả (--tree đã in cây cũng tính); 1 đầu vào đúng nhưng không có gì để in (không màu, không
  component); 2 đầu vào sai (file, --object hay Class không có trong file: kèm gợi ý).
"""
import argparse
import os
import sys

from ..core import cli
from ..core import color
from ..core import rotmath
from ..core import unity_tree
from ..core import unity_yaml as uy
from . import _common as cm
from . import particles

SKIP_CLASSES = (1, 4, 224, 1001, 1660057539)        # GameObject, Transform, RectTransform, PrefabInstance, SceneRoots
COLOR_CLASSES = ('SpriteRenderer', 'MonoBehaviour', 'Camera', 'Light', 'TextMesh', 'LineRenderer', 'TrailRenderer')
MAX_COLOR_DEPTH = 6           # số cấp dict/list đi vào khi tìm màu
MAX_COLOR_LIST = 64           # số phần tử tối đa in cho mỗi list màu (palette)


def comp_label(comp, idx):
    return unity_tree.script_label(comp, idx)


def matches(comp, label, wanted):
    """Lọc theo Class: đúng tên kiểu (không phân biệt hoa thường) hoặc chuỗi con của tên script."""
    if not wanted:
        return True
    t = comp.type_name.lower()
    lab = label.lower()
    for w in wanted:
        wl = w.lower()
        if wl == t or (comp.class_id == 114 and wl in lab) or wl == str(comp.class_id):
            return True
    return False


def extra_info(comp, idx, tree):
    """Chú thích ngắn cho --tree: mesh, material, sprite, chữ."""
    b = comp.body
    out = []
    if comp.type_name in ('MeshFilter', 'SkinnedMeshRenderer') and cm.is_ref(b.get('m_Mesh')):
        lab = cm.ref_label(b.get('m_Mesh'), idx, tree)
        if lab:
            out.append('mesh ' + os.path.basename(lab))
    mats = b.get('m_Materials')
    if isinstance(mats, list) and comp.type_name.endswith('Renderer'):
        names = [os.path.basename(cm.ref_label(m, idx, tree)) for m in mats if cm.is_ref(m)]
        names = [n for n in names if n]
        if names:
            out.append('mat ' + ', '.join(names))
    if cm.is_ref(b.get('m_Sprite')) and uy.ref_id(b.get('m_Sprite')):
        out.append('sprite ' + os.path.basename(cm.ref_label(b.get('m_Sprite'), idx, tree)))
    for key in ('m_text', 'm_Text'):
        if isinstance(b.get(key), str) and b.get(key):
            t = b[key].replace('\n', ' ')
            out.append('"' + (t[:30] + '…' if len(t) > 30 else t) + '"')
            break
    return f'({"; ".join(out)})' if out else ''


def tree_lines(nodes_depths, idx, tree):
    lines = []
    for node, depth in nodes_depths:
        pos, rot, scl = node.local_trs()
        parts = [f'{"  " * depth}- {node.name}{cm.node_flags(node)}']
        # ngưỡng theo số chữ số in ra, để không in "(0, 0, 0)"
        if any(abs(v) >= 5e-5 for v in pos):
            parts.append(f'pos={cm.vec(pos)}')
        e = rotmath.quat_to_unity_euler(rotmath.qnormalize(rot))
        if any(abs(v) >= 5e-4 for v in e):
            parts.append(f'euler={cm.vec(e, 3)}')
        if any(abs(v - 1.0) >= 5e-5 for v in scl):
            parts.append(f'scale={cm.vec(scl)}')
        comps = []
        for c in node.components:
            lab = comp_label(c, idx)
            extra = extra_info(c, idx, tree)
            off = '' if c.enabled else ' [tắt]'
            comps.append(f'{lab}{extra}{off}')
        if node.is_rect:
            comps.insert(0, 'RectTransform')
        if comps:
            parts.append(':: ' + ', '.join(comps))
        lines.append(' '.join(parts))
    return lines


def _is_color(v):
    return isinstance(v, dict) and {'r', 'g', 'b'} <= set(v) and set(v) <= {'r', 'g', 'b', 'a'}


def _is_color32(v):
    """Color32 serialize dạng {serializedVersion: 2, rgba: N} (TextMesh m_Color, TMP m_faceColor/m_outlineColor)."""
    return isinstance(v, dict) and 'rgba' in v and set(v) <= {'rgba', 'serializedVersion'}


def _is_gradient(v):
    """Gradient của Unity (key0..7 + ctime/atime): LineRenderer/TrailRenderer colorGradient, field Gradient của script."""
    return isinstance(v, dict) and 'key0' in v and ('ctime0' in v or 'm_NumColorKeys' in v)


def _colorish(v):
    """Dict trông như màu nhưng không phải dạng đọc được ở trên (vd chỉ có r, g)."""
    return isinstance(v, dict) and bool(v) and set(v) <= {'r', 'g', 'b', 'a', 'rgba', 'serializedVersion'} and \
        bool({'r', 'g', 'b', 'rgba'} & set(v))


def _has_color(v, depth=0):
    if _is_color(v) or _is_color32(v) or _is_gradient(v):
        return True
    if depth > 12:
        return False
    if isinstance(v, dict):
        return any(_has_color(x, depth + 1) for x in v.values())
    if isinstance(v, list):
        return any(_has_color(x, depth + 1) for x in v)
    return False


def find_colors(body, prefix='', depth=0, tally=None, where=''):
    """(đường dẫn field, kiểu, giá trị) cho mọi màu trong body component, tới độ sâu MAX_COLOR_DEPTH:
    kiểu 'color' (dict {r,g,b,a} 0–1), 'color32' (tuple 0–255 từ {rgba: N}, §5.5), 'gradient' (dict Gradient).

    Đi cả vào list (palette của script: `field[i]`, tối đa MAX_COLOR_LIST phần tử mỗi list, phần còn lại đếm vào
    tally). m_fontColorGradient của TMP chỉ lấy khi m_enableVertexGradient bật; m_fontColor32 (bản sao của
    m_fontColor) bỏ khi có m_fontColor. Key đuôi 'Curve' (AnimationCurve) và 'Module' (module ParticleSystem)
    không chứa màu cần port ở đây. Giá trị giống màu mà không đọc được, hay màu quá sâu: đếm vào tally.
    """
    out = []

    def skip(key, field, n=1):
        if tally is not None:
            tally.add(key, f'{where} {field}'.strip(), n)

    def visit(k, v, field, d):
        if _is_color(v):
            try:
                for ch in v.values():
                    float(ch)
            except (TypeError, ValueError):
                skip('giá trị giống màu không đọc được (bỏ qua)', field)
                return
            out.append((field, 'color', v))
        elif _is_color32(v):
            n = uy.as_int(v.get('rgba'), None)
            if n is None:
                skip('giá trị giống màu không đọc được (bỏ qua)', field)
                return
            out.append((field, 'color32', color.color32(n)))
        elif _is_gradient(v):
            out.append((field, 'gradient', v))
        elif _colorish(v):
            skip('giá trị giống màu không đọc được (bỏ qua)', field)
        elif isinstance(v, (dict, list)) and v and not str(k).endswith(('Module', 'Curve')):
            if d >= MAX_COLOR_DEPTH:
                if _has_color(v):
                    skip(f'màu nằm sâu hơn {MAX_COLOR_DEPTH} cấp (không in)', field)
                return
            if isinstance(v, dict):
                for kk, vv in v.items():
                    visit(kk, vv, f'{field}.{kk}', d + 1)
                return
            for i, item in enumerate(v):
                if i >= MAX_COLOR_LIST:
                    n = sum(1 for x in v[i:] if _has_color(x))
                    if n:
                        skip(f'phần tử list có màu không in (vượt {MAX_COLOR_LIST})', field, n)
                    break
                visit(k, item, f'{field}[{i}]', d + 1)

    for k, v in (body or {}).items():
        if k == 'm_fontColorGradient' and uy.as_int(body.get('m_enableVertexGradient'), 0) == 0:
            continue
        if k == 'm_fontColor32' and 'm_fontColor' in body:
            continue
        visit(k, v, prefix + str(k), depth)
    return out


def _gradient_lines(head, field, g, tail):
    """Một dòng tóm tắt Gradient (particles.gradient) + một dòng mỗi key màu (0–1 và ×255, kèm thời điểm)."""
    lines = [f'{head} | {field} | gradient {particles.gradient(g)}{tail}']
    nc = max(0, min(uy.as_int(g.get('m_NumColorKeys'), 2), 8))
    for i in range(nc):
        key = g.get(f'key{i}')
        if not isinstance(key, dict):
            continue
        rgb = color.rgba(key)[:3]
        c255 = cm.color255(rgb + (1.0,))[:3]
        t = uy.as_float(g.get(f'ctime{i}'), 0.0) / 65535.0
        lines.append(f'{head} | {field}.key{i} (màu t={cm.num(t, 3)}) | {cm.vec(rgb)} | ×255 {cm.vec(c255, 0)} '
                     f'{cm.hex255(c255)}{tail}')
    return lines


def color_lines(nodes, idx, tally, tree=None):
    lines = []
    for node in nodes:
        for c in node.components:
            if c.type_name not in COLOR_CLASSES:
                continue
            label = comp_label(c, idx)
            head = f'{node.path()} | {label}'
            off = '' if c.enabled else ' [tắt]'
            body = c.body
            tmp_grad = 'm_fontColor' in body and uy.as_int(body.get('m_enableVertexGradient'), 0) != 0
            for field, kind, v in find_colors(body, tally=tally, where=node.path()):
                if kind == 'gradient':
                    lines.extend(_gradient_lines(head, field, v, off))
                    continue
                if kind == 'color32':
                    c255 = tuple(v)
                    rgba = tuple(x / 255.0 for x in c255)
                else:
                    rgba = color.rgba(v)
                    c255 = cm.color255(rgba)
                hexs = cm.hex255(c255)
                extra = '  (Color32)' if kind == 'color32' else ''
                if not cm.finite(rgba):
                    extra += '  không hữu hạn (Infinity/NaN)'
                    tally.add('màu có Infinity/NaN', f'{node.path()} {field}')
                elif any(x > 1.0 for x in rgba[:3]):
                    extra += '  HDR>1 (×255 bị kẹp)'
                    tally.add('màu HDR > 1 (×255 bị kẹp)', f'{node.path()} {field}')
                if c.type_name == 'Light' and field == 'm_Color' and cm.finite(rgba):
                    rgb, f = color.light_color(rgba)
                    extra += f'  đèn §5.6: bình phương -> {cm.vec(rgb, 0)} × hệ số {cm.num(f)} vào illuminance'
                if field == 'm_Color' and 'm_fontColor' in body:
                    extra += ('  (TMP: màu chữ là m_fontColor × m_fontColorGradient)' if tmp_grad
                              else '  (TMP: màu chữ là m_fontColor)')
                if tmp_grad and (field == 'm_fontColor' or field.startswith('m_fontColorGradient.')):
                    extra += '  (TMP gradient bật: màu mỗi góc = m_fontColor × góc gradient)'
                lines.append(f'{head} | {field} | {cm.vec(rgba)} | ×255 {cm.vec(c255, 0)} {hexs}{off}{extra}')
            preset = body.get('m_fontColorGradientPreset')
            if tmp_grad and cm.is_ref(preset) and uy.ref_id(preset):
                lab = cm.ref_label(preset, idx, tree) or '?'
                lines.append(f'{head} | m_fontColorGradientPreset | -> {lab} | TMP lấy gradient từ preset này '
                             f'(TMP_ColorGradient), không phải m_fontColorGradient: xem màu trong file preset{off}')
                tally.add('TMP dùng preset gradient (màu nằm trong file preset)', f'{node.path()} {lab}')
    return lines


def loose_docs(tree):
    """Document không gắn GameObject (RenderSettings, ScriptableObject...) -> list Doc."""
    out = []
    for doc in tree.file.docs:
        if doc.class_id in SKIP_CLASSES or doc.stripped or doc.file_id in tree.comp_map:
            continue
        body = doc.body
        if uy.ref_id(body.get('m_GameObject')):
            continue                    # component mồ côi: core.unity_tree đã đếm vào tally
        out.append(doc)
    return out


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py components',
        description='Liệt kê component theo object trong scene/prefab Unity (đã mở prefab instance và áp override), '
                    'dump field, cây GameObject, màu UI ×255 (docs/06 §11.2, §5.5).',
        epilog='Ví dụ: u2c.py components Assets/Scenes/Main.unity | ... Main.unity DOTweenAnimation Camera | '
               '... Main.unity --tree --object Canvas | ... Main.unity --colors. Tên object bắt đầu bằng "-" '
               '(vạch ngăn kiểu "---UI---"): --object "---UI---" nhận thẳng, hoặc --object="---UI---"')
    parser.add_argument('file', help='file .unity, .prefab hoặc .asset')
    parser.add_argument('classes', nargs='*', metavar='Class',
                        help='lọc: kiểu Unity (Camera, Light, ParticleSystem, 114...) hoặc tên script (chuỗi con); '
                             'có lọc thì in kèm field')
    parser.add_argument('--tree', action='store_true', help='in cây GameObject + TRS local + component')
    parser.add_argument('--colors', action='store_true', help='in mọi màu (sprite/UI/camera/đèn) 0–1 và ×255')
    parser.add_argument('--object', metavar='TÊN', help='chỉ object này (tên hoặc đường dẫn) và con cháu')
    parser.add_argument('--fields', action='store_true', help='in field của mọi component được liệt kê')
    parser.add_argument('--max-items', type=int, default=50, metavar='N',
                        help='số phần tử tối đa in cho mỗi list khi dump field (0 = không giới hạn, mặc định 50)')
    cm.vi_parser(parser)
    args = parser.parse_args(cm.dash_safe_argv(parser, argv))

    path = cm.scene_file(args.file, exts=('.unity', '.prefab', '.asset'), kind='scene/prefab/asset')
    tally = cli.Tally()
    idx, tree = cm.load_tree(path, tally)
    label = cm.rel(path, idx.root if idx is not None else None)

    if args.object:
        nodes = cm.subtree(tree, args.object, label)
        walk = [(n, _depth(n)) for n in nodes]
        base = min(d for _, d in walk) if walk else 0
        walk = [(n, d - base) for n, d in walk]
    else:
        walk = list(tree.walk())
        nodes = [n for n, _ in walk]

    printed = 0
    if args.tree:
        for line in tree_lines(walk, idx, tree):
            print(line)
        printed += len(walk)
        if not walk:
            _summary(tree, nodes, tally, idx)
            print(f'{label}: không có GameObject nào', file=sys.stderr)
            return 1
        if not args.colors and not args.classes and not args.fields:
            _summary(tree, nodes, tally, idx)
            return 0

    if args.colors:
        lines = color_lines(nodes, idx, tally, tree)
        if args.tree:
            print()
        print('đường dẫn | component | field | 0–1 | ×255')
        for line in lines:
            print(line)
        printed += len(lines)
        if not lines:
            tally.add('không có màu nào trong phần được chọn')
        if not args.classes and not args.fields:
            _summary(tree, nodes, tally, idx)
            return 0 if (lines or args.tree) else 1       # --tree đã in cây: vẫn là kết quả

    show_fields = bool(args.classes) or args.fields
    count = 0
    if args.tree or args.colors:
        print()
    for node in nodes:
        for comp in node.components:
            lab = comp_label(comp, idx)
            if not matches(comp, lab, args.classes):
                continue
            count += 1
            kind = comp.type_name if comp.class_id != 114 else 'MonoBehaviour'
            script = lab if comp.class_id == 114 else ''
            off = '' if comp.enabled else ' [tắt]'
            added = ' [thêm trong instance]' if comp.added else ''
            print(f'{node.path()} | {kind} | {script}{off}{added}')
            if show_fields:
                marks = cm.changed_keys(comp)
                for line in cm.dump_body(comp.body, idx, tree, max_items=args.max_items, marks=marks, context=comp):
                    print(line)
    if not args.object:
        for doc in loose_docs(tree):
            fake = _LooseComp(doc)
            lab = fake.label(idx)
            if not matches(fake, lab, args.classes):
                continue
            count += 1
            print(f'(file) | {fake.type_name} | {lab if fake.class_id == 114 else ""}')
            if show_fields:
                for line in cm.dump_body(doc.body, idx, tree, max_items=args.max_items):
                    print(line)
    _summary(tree, nodes, tally, idx)
    if count == 0:
        if args.classes:
            types = sorted({comp_label(c, idx) for n in nodes for c in n.components})
            shown = ', '.join(types[:30]) + (' ...' if len(types) > 30 else '')
            raise cli.UserError(f'không có component nào khớp {" ".join(args.classes)} trong {label}. '
                                f'Có: {shown or "(trống)"}')
        print(f'{label}: không có component nào', file=sys.stderr)
        return 0 if printed else 1
    return 0


class _LooseComp:
    """Bọc Doc không thuộc GameObject để dùng chung bộ lọc."""

    def __init__(self, doc):
        self.doc = doc
        self.class_id = doc.class_id
        self.type_name = doc.type_name or unity_tree.class_name(doc.class_id)
        self.body = doc.body

    def label(self, idx):
        ref = self.body.get('m_Script') if self.class_id == 114 else None
        if isinstance(ref, dict):
            return idx.describe_script(ref) if idx is not None else f'MonoBehaviour(guid {ref.get("guid")})'
        return self.type_name


def _depth(node):
    d = 0
    n = node.parent
    while n is not None:
        d += 1
        n = n.parent
    return d


def _summary(tree, nodes, tally, idx=None):
    comps = sum(len(n.components) for n in nodes)
    for n in nodes:
        for c in n.components:
            if c.class_id == 114 and idx is not None and comp_label(c, idx).startswith('<thiếu script'):
                tally.add('MonoBehaviour thiếu script (guid không có trong project/export)',
                          f'{n.path()} {(c.script or {}).get("guid")}')
    stats = tree.stats
    print(f'# {len(nodes)} object, {comps} component; prefab instance đã mở {stats.get("prefab instance đã mở", 0)}, '
          f'giữ chỗ {stats.get("prefab instance giữ chỗ", 0)}', file=sys.stderr)
    tally.report(sys.stderr)
