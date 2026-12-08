"""Lệnh `world`: transform local + world của một GameObject trong .unity/.prefab, kèm giá trị Cocos (docs/06 §11.1).

    u2c.py world <scene|prefab> "<tên hoặc đường dẫn GameObject>" [--mirror x]

- Tìm theo tên ("Main Camera") hoặc đường dẫn ("Env/Lights/Sun", nhận cả đuôi đường dẫn). Nhiều object khớp thì
  in tất cả; không có thì exit 2 kèm tên gần giống.
- PrefabInstance được mở qua guid index (core.unity_tree) và áp override, nên cha là Transform stripped
  không làm lệnh dừng (lỗi KeyError của code §11.1 cũ).
- Euler Unity luôn suy từ quaternion (không dùng m_LocalEulerAnglesHint). Giá trị Cocos theo quy ước lật X
  (core.axes, §5.4); Camera/Light cần thêm node con xoay (0, 180, 0).
- Cảnh báo "!" khi TRS world không ghép lại được ma trận thật: tổ tiên lật gương (scale âm trên một/hai trục) mà
  bên dưới có node xoay (cảnh báo riêng, nêu tên node lật gương), hoặc cha scale không đều + con xoay (shear).
  Khi đó dựng lại cây cha thay vì đặt node ở gốc bằng TRS world.
- Tên bắt đầu bằng "-" (vạch ngăn kiểu "---UI---") nhận thẳng; viết sau "--" cũng được.
"""
import argparse
import os
import sys

from ..core import axes
from ..core import cli
from ..core import rotmath
from ..core import unity_tree
from . import _common as cm


def trs_line(label, pos, quat, scl):
    e = rotmath.quat_to_unity_euler(quat)
    return f'   {label:<14} pos {cm.vec(pos)}  quat {cm.vec(quat, 5)}  euler {cm.vec(e, 3)}  scale {cm.vec(scl)}'


def cocos_line(label, pos, quat, scl):
    e = rotmath.cocos_to_euler(quat)
    return f'   {label:<14} pos {cm.vec(pos)}  quat {cm.vec(quat, 5)}  euler {cm.vec(e, 3)}  scale {cm.vec(scl)}'


def describe(node, idx, tree, mirror, tally):
    """Các dòng in cho một node."""
    lines = []
    comps = [unity_tree.script_label(c, idx) for c in node.components]
    head = node.path()
    lines.append(f'== {head}{cm.node_flags(node)}')
    lines.append(f'   component: {", ".join(["RectTransform" if node.is_rect else "Transform"] + comps)}')
    owner = cm.owning_instance(node)
    if owner is not None:
        info = owner.instance
        src = cm.rel(info.source_path, idx.root) if (info.source_path and idx is not None) else (info.source_guid or '?')
        state = 'đã mở, override đã áp' if info.expanded else f'GIỮ CHỖ ({info.reason})'
        where = 'là gốc của' if owner is node else f'nằm trong'
        lines.append(f'   {where} prefab instance "{owner.path()}" (nguồn {src}; {state})')
        if not info.expanded:
            tally.add('object thuộc prefab instance giữ chỗ (TRS chỉ gồm override)', head)
            lines.append('   ! instance không mở được: TRS của node giữ chỗ chỉ gồm override trong file chứa; '
                         'object bên trong prefab nguồn không đọc được')

    pos, rot, scl = node.local_trs()
    rot = rotmath.qnormalize(rot)
    wpos, wrot, wscl = node.world()
    wrot = rotmath.qnormalize(wrot)
    lines.append(trs_line('Unity local', pos, rot, scl))
    lines.append(trs_line('Unity world', wpos, wrot, wscl))

    rect = [n for n in _chain(node) if n.is_rect]
    if rect:
        tally.add('RectTransform: world chỉ đúng cho Transform 3D', head)
        lines.append('   ! có RectTransform trong chuỗi cha: world chỉ đúng cho Transform 3D; UI phải tính theo anchor')
    mirror_src = mirrored_ancestor(node)
    if mirror_src is not None:
        src, rotated = mirror_src
        tally.add('TRS world sai: tổ tiên lật gương (scale âm) + con có xoay', f'{head} (lật: {src.path()})')
        lines.append(f'   ! TRS world in ra KHÔNG dùng được: tổ tiên "{src.path()}" lật gương (scale '
                     f'{cm.vec(src.local_trs()[2])}) và "{rotated.path()}" bên dưới có xoay. rotation × lossyScale '
                     f'của Unity không ghép lại đúng hướng (S·R ≠ R·S): dựng lại cây cha (giữ node lật gương), '
                     f'đừng đặt node ở gốc bằng TRS world')
    elif node.world_scale_lossy():
        tally.add('scale world không chính xác (cha scale không đều + con có xoay)', head)
        lines.append('   ! scale world không chính xác: có cha scale không đều và con có xoay (lossyScale của Unity '
                     'có shear)')

    fwd = rotmath.qrot(wrot, (0.0, 0.0, 1.0))
    cl = axes.trs(pos, rot, scl, mirror)
    cw = axes.trs(wpos, wrot, wscl, mirror)
    lines.append(f'   forward       Unity {cm.vec(fwd)}  ->  Cocos {cm.vec(axes.forward(cw[1]))}  '
                 f'(transform.forward = -node.forward)')
    lines.append(cocos_line(f'Cocos local', *cl))
    lines.append(cocos_line(f'Cocos world', *cw))

    flip = [c for c in node.components if axes.needs_flip_child(c.class_id, mirror)]
    if flip:
        names = ', '.join(sorted({axes.NEEDS_FLIP_CHILD[c.class_id] for c in flip}))
        ql = axes.camera_light_rotation(rot, mirror)
        qw = axes.camera_light_rotation(wrot, mirror)
        lines.append(f'   {names}: đặt component lên node con xoay {cm.vec(axes.CHILD_EULER)} (lật X). '
                     f'Nếu gộp vào chính node:')
        lines.append(f'   {"  gộp local":<14} quat {cm.vec(ql, 5)}  euler {cm.vec(rotmath.cocos_to_euler(ql), 3)}')
        lines.append(f'   {"  gộp world":<14} quat {cm.vec(qw, 5)}  euler {cm.vec(rotmath.cocos_to_euler(qw), 3)}')
    return lines


def mirrored_ancestor(node):
    """(tổ tiên lật gương, node có xoay bên dưới nó) khi TRS world của `node` sai vì lật gương, hoặc None.

    Xét từng cạnh cha -> con trên đường lên gốc: cha có scale world âm trên một/hai trục (không phải -k·I) và con có
    xoay thì rotation × scale từng thành phần (core.rotmath.compose_trs) không còn là ma trận thật. Tổ tiên được
    nêu là node gần nhất (từ cha đó lên) có scale local âm: nơi lật gương.
    """
    n = node
    while n.parent is not None:
        p = n.parent
        ps = p.world()[2]
        if any(v < 0 for v in ps) and rotmath.lossy_scale(ps, n.rot):
            src = p
            while src is not None and not any(v < 0 for v in src.local_trs()[2]):
                src = src.parent
            return (src or p), n
        n = p
    return None


def _chain(node):
    n = node
    while n is not None:
        yield n
        n = n.parent


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py world',
        description='Transform local + world (pos, quaternion, Euler suy từ quaternion, scale, forward) của một '
                    'GameObject trong scene/prefab Unity, kèm giá trị Cocos theo quy ước lật X (docs/06 §5.4, §11.1).',
        epilog='Ví dụ: u2c.py world Assets/Scenes/Main.unity "Directional Light" | '
               'u2c.py world Assets/Prefabs/Car.prefab "Car/Body/Wheel". Tên bắt đầu bằng "-" (vạch ngăn kiểu '
               '"---UI---") nhận thẳng, hoặc đặt sau "--": u2c.py world Main.unity -- "---UI---/Panel"')
    parser.add_argument('file', help='file .unity hoặc .prefab (project Unity hoặc export AssetRipper)')
    parser.add_argument('object', help='tên GameObject hoặc đường dẫn "Cha/Con" (nhận cả đuôi đường dẫn)')
    parser.add_argument('--mirror', default='x', help='trục lật khi đổi sang Cocos; chỉ hỗ trợ "x" (mặc định)')
    cm.vi_parser(parser, cm.DASH_HINT_POSITIONAL)
    args = parser.parse_args(cm.dash_safe_argv(parser, argv))

    mirror = axes.check_mirror(args.mirror)
    path = cm.scene_file(args.file)
    tally = cli.Tally()
    idx, tree = cm.load_tree(path, tally)
    label = cm.rel(path, idx.root if idx is not None else None)
    nodes = cm.require_nodes(tree, args.object, label)
    if len(nodes) > 1:
        print(f'{len(nodes)} object khớp "{args.object}" trong {label}:')
    for k, node in enumerate(nodes):
        if k:
            print()
        print('\n'.join(describe(node, idx, tree, mirror, tally)))
    tally.report(sys.stderr)
    return 0
