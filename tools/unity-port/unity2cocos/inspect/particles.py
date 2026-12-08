"""Lệnh `particle-info`: tóm tắt mọi ParticleSystem trong .unity/.prefab (docs/06 §7, chỉ đọc, không chuyển đổi).

    u2c.py particle-info <scene|prefab> [--object <tên|đường dẫn>]

Mỗi hệ: transform local, main module (duration, loop, start lifetime/speed/size/rotation/color, simulation space,
scaling, max particles, gravity), emission (rate, burst), shape (kiểu, kích thước, position/rotation/scale),
renderer (mode, material, mesh, sort), module bật (size/color/velocity over life, noise, limit...), sub-emitter, trail.

- Simulation space đọc từ `moveWithTransform`: 0 Local, 1 World, 2 Custom (tool cũ in ngược).
- Góc (start rotation, rotation over life) lưu bằng radian trong YAML; in thêm độ.
- PrefabInstance được mở và áp override (core.unity_tree), object stripped không làm lệnh dừng.
- Exit: 0 có ít nhất một hệ; 1 file đúng nhưng không có ParticleSystem nào (dưới --object); 2 đầu vào sai (file
  không có / sai loại, --object không có trong file).
"""
import argparse
import math
import os
import sys

from ..core import cli
from ..core import rotmath
from ..core import unity_tree
from ..core import unity_yaml as uy
from . import _common as cm

PS_CLASS = 198
PSR_CLASS = 199
SIM_SPACE = {0: 'Local', 1: 'World', 2: 'Custom'}
SCALING = {0: 'Hierarchy', 1: 'Local', 2: 'Shape'}
SHAPES = {0: 'Sphere', 1: 'SphereShell', 2: 'Hemisphere', 3: 'HemisphereShell', 4: 'Cone', 5: 'Box', 6: 'Mesh',
          7: 'ConeShell', 8: 'ConeVolume', 9: 'ConeVolumeShell', 10: 'Circle', 11: 'CircleEdge',
          12: 'SingleSidedEdge', 13: 'MeshRenderer', 14: 'SkinnedMeshRenderer', 15: 'BoxShell', 16: 'BoxEdge',
          17: 'Donut', 18: 'Rectangle', 19: 'Sprite', 20: 'SpriteRenderer'}
RENDER_MODES = {0: 'Billboard', 1: 'Stretch', 2: 'HorizontalBillboard', 3: 'VerticalBillboard', 4: 'Mesh', 5: 'None'}
ALIGN = {0: 'View', 1: 'World', 2: 'Local', 3: 'Facing', 4: 'Velocity'}
SUB_TYPES = {0: 'Birth', 1: 'Collision', 2: 'Death', 3: 'Trigger', 4: 'Manual'}
TRAIL_MODES = {0: 'PerParticle', 1: 'Ribbon'}
STOP_ACTIONS = {0: 'None', 1: 'Disable', 2: 'Destroy', 3: 'Callback'}
CULLING = {0: 'Automatic', 1: 'PauseAndCatchup', 2: 'Pause', 3: 'AlwaysSimulate'}
MODULES = (('SizeModule', 'size over lifetime'), ('RotationModule', 'rotation over lifetime'),
           ('ColorModule', 'color over lifetime'), ('VelocityModule', 'velocity over lifetime'),
           ('ForceModule', 'force over lifetime'), ('ClampVelocityModule', 'limit velocity'),
           ('NoiseModule', 'noise'), ('UVModule', 'texture sheet'), ('InheritVelocityModule', 'inherit velocity'),
           ('SizeBySpeedModule', 'size by speed'), ('RotationBySpeedModule', 'rotation by speed'),
           ('ColorBySpeedModule', 'color by speed'), ('LightsModule', 'lights'), ('CollisionModule', 'collision'),
           ('TriggerModule', 'trigger'), ('ExternalForcesModule', 'external forces'),
           ('LifetimeByEmitterSpeedModule', 'lifetime by emitter speed'), ('CustomDataModule', 'custom data'))


def f(v, d=0.0):
    return uy.as_float(v, d)


def curve(c, deg=False):
    """MinMaxCurve ngắn gọn. minMaxState: 0 hằng, 1 curve, 2 hai curve, 3 hai hằng. deg: radian -> thêm độ."""
    if not isinstance(c, dict):
        return '?'
    st = uy.as_int(c.get('minMaxState'), 0)
    unit = (lambda x: f'{cm.num(x)} ({cm.num(math.degrees(x), 2)}°)') if deg else (lambda x: cm.num(x))
    if st == 0:
        return unit(f(c.get('scalar')))
    if st == 3:
        return f'{unit(f(c.get("minScalar")))}..{unit(f(c.get("scalar")))}'

    def keys(cv):
        pts = (cv or {}).get('m_Curve') or []
        return '[' + ' '.join(f'{cm.num(f(k.get("time")), 2)}:{cm.num(f(k.get("value")), 3)}'
                              for k in pts if isinstance(k, dict)) + ']'
    mult = unit(f(c.get('scalar')))
    if st == 1:
        return f'{mult}×curve{keys(c.get("maxCurve"))}'
    return f'{mult}×(curve{keys(c.get("minCurve"))}..curve{keys(c.get("maxCurve"))})'


def hex_color(c):
    v = [f(c.get(k), 1.0 if k == 'a' else 0.0) for k in 'rgba'] if isinstance(c, dict) else [0, 0, 0, 0]
    out = cm.hex255(cm.color255(v))
    if not cm.finite(v):
        out += '(Infinity/NaN)'
    elif any(x > 1.0 for x in v[:3]):
        out += '(HDR>1)'
    return out


def gradient(g):
    if not isinstance(g, dict):
        return '?'
    nc = uy.as_int(g.get('m_NumColorKeys'), 2)
    na = uy.as_int(g.get('m_NumAlphaKeys'), 2)
    cols = [f'{cm.num(f(g.get(f"ctime{i}")) / 65535, 2)}:{hex_color(g.get(f"key{i}"))[:7]}' for i in range(min(nc, 8))]
    alphas = [f'{cm.num(f(g.get(f"atime{i}")) / 65535, 2)}:{cm.num(f((g.get(f"key{i}") or {}).get("a"), 1.0), 2)}'
              for i in range(min(na, 8))]
    mode = ' fixed' if uy.as_int(g.get('m_Mode'), 0) == 1 else ''
    return f'rgb[{" ".join(cols)}] a[{" ".join(alphas)}]{mode}'


def color_curve(c):
    """MinMaxGradient: 0 màu, 1 gradient, 2 hai màu, 3 hai gradient, 4 màu ngẫu nhiên (gradient)."""
    if not isinstance(c, dict):
        return '?'
    st = uy.as_int(c.get('minMaxState'), 0)
    if st == 0:
        return hex_color(c.get('maxColor'))
    if st == 1:
        return 'gradient ' + gradient(c.get('maxGradient'))
    if st == 2:
        return f'{hex_color(c.get("minColor"))}..{hex_color(c.get("maxColor"))}'
    if st == 3:
        return f'gradient({gradient(c.get("minGradient"))} .. {gradient(c.get("maxGradient"))})'
    return 'random từ gradient ' + gradient(c.get('maxGradient'))


def vec3(v):
    return cm.vec(uy.vec3(v))


def find_component(tree, comp, ref, idx=None):
    """Component mà `ref` (fileID trong file định nghĩa `comp`) trỏ tới; cùng prefab đặt nhiều lần thì lấy bản gần
    `comp` nhất trong cây (_common.resolve_local)."""
    fid = uy.ref_id(ref) or 0
    hit = cm.resolve_local(tree, comp, fid, idx) if fid else None
    if hit is None or isinstance(hit[1], str):
        return None
    return hit[1]


def module_line(key, label, m, tree, comp, idx):
    if key == 'SizeModule':
        sep = uy.as_bool(m.get('separateAxes'))
        return f'{label}: {curve(m.get("curve"))}' + (f' y={curve(m.get("y"))} z={curve(m.get("z"))} (3D)' if sep else '')
    if key == 'RotationModule':
        return f'{label}: z={curve(m.get("curve"), deg=True)}' + (
            f' x={curve(m.get("x"), deg=True)} y={curve(m.get("y"), deg=True)} (3D)'
            if uy.as_bool(m.get('separateAxes')) else '')
    if key == 'ColorModule':
        return f'{label}: {color_curve(m.get("gradient"))}'
    if key == 'VelocityModule':
        space = 'World' if uy.as_bool(m.get('inWorldSpace')) else 'Local'
        return (f'{label}: x={curve(m.get("x"))} y={curve(m.get("y"))} z={curve(m.get("z"))} '
                f'speedModifier={curve(m.get("speedModifier"))} radial={curve(m.get("radial"))} '
                f'orbital=({curve(m.get("orbitalX"))}, {curve(m.get("orbitalY"))}, {curve(m.get("orbitalZ"))}) '
                f'space={space}')
    if key == 'ForceModule':
        space = 'World' if uy.as_bool(m.get('inWorldSpace')) else 'Local'
        return f'{label}: x={curve(m.get("x"))} y={curve(m.get("y"))} z={curve(m.get("z"))} space={space}'
    if key == 'ClampVelocityModule':
        return (f'{label}: magnitude={curve(m.get("magnitude"))} dampen={cm.num(f(m.get("dampen")))} '
                f'drag={curve(m.get("drag"))} separateAxes={m.get("separateAxis")}')
    if key == 'NoiseModule':
        return (f'{label}: strength={curve(m.get("strength"))} frequency={cm.num(f(m.get("frequency")))} '
                f'scrollSpeed={curve(m.get("scrollSpeed"))} octaves={m.get("octaveCount")}')
    if key == 'UVModule':
        return (f'{label}: {m.get("tilesX")}x{m.get("tilesY")} mode={m.get("mode")} animation={m.get("animationType")} '
                f'frameOverTime={curve(m.get("frameOverTime"))} startFrame={curve(m.get("startFrame"))} '
                f'cycles={m.get("cycles")} row={m.get("rowIndex")}')
    if key == 'InheritVelocityModule':
        return f'{label}: mode={m.get("m_Mode")} {curve(m.get("m_Curve"))}'
    if key == 'CollisionModule':
        return (f'{label}: type={m.get("type")} dampen={curve(m.get("m_Dampen"))} bounce={curve(m.get("m_Bounce"))} '
                f'lifetimeLoss={curve(m.get("m_EnergyLossOnCollision"))}')
    return f'{label}: bật'


def summary(node, comp, tree, idx, tally):
    """Các dòng tóm tắt một ParticleSystem."""
    p = comp.body
    lines = []
    state = '' if (comp.enabled and node.active_in_hierarchy()) else ' [TẮT]'
    lines.append(f'== {node.path()}{state}')
    pos, rot, scl = node.local_trs()
    lines.append(f'   transform local: pos {cm.vec(pos)} euler {cm.vec(rotmath.quat_to_unity_euler(rot), 2)} '
                 f'scale {cm.vec(scl)}')
    im = p.get('InitialModule') if isinstance(p.get('InitialModule'), dict) else {}
    space = uy.as_int(p.get('moveWithTransform'), 0)
    sp = SIM_SPACE.get(space, space)
    if space == 2:
        sp += f' ({cm.ref_label(p.get("moveWithCustomTransform"), idx, tree, comp) or "?"})'
    size = curve(im.get('startSize'))
    if uy.as_bool(im.get('size3D')):
        size = f'x={size} y={curve(im.get("startSizeY"))} z={curve(im.get("startSizeZ"))}'
    rotation = curve(im.get('startRotation'), deg=True)
    if uy.as_bool(im.get('rotation3D')):
        rotation = (f'x={curve(im.get("startRotationX"), deg=True)} y={curve(im.get("startRotationY"), deg=True)} '
                    f'z={rotation}')
    lines.append(f'   main: duration {cm.num(f(p.get("lengthInSec"), 5.0))} loop {p.get("looping")} prewarm '
                 f'{p.get("prewarm")} playOnAwake {p.get("playOnAwake")} delay {curve(p.get("startDelay"))} '
                 f'speed {cm.num(f(p.get("simulationSpeed"), 1.0))}')
    lines.append(f'         simulation space {sp} (moveWithTransform {space}), scaling '
                 f'{SCALING.get(uy.as_int(p.get("scalingMode"), 0), p.get("scalingMode"))}, max particles '
                 f'{im.get("maxNumParticles")}, stopAction {STOP_ACTIONS.get(uy.as_int(p.get("stopAction"), 0))}, '
                 f'culling {CULLING.get(uy.as_int(p.get("cullingMode"), 0))}')
    lines.append(f'         start lifetime {curve(im.get("startLifetime"))}, speed {curve(im.get("startSpeed"))}, '
                 f'size {size}, rotation {rotation}')
    lines.append(f'         start color {color_curve(im.get("startColor"))}, gravity {curve(im.get("gravityModifier"))}')

    em = p.get('EmissionModule') if isinstance(p.get('EmissionModule'), dict) else {}
    if uy.as_bool(em.get('enabled'), True):
        bursts = []
        for b in em.get('m_Bursts') or []:
            if isinstance(b, dict):
                bursts.append(f't={cm.num(f(b.get("time")))} n={curve(b.get("countCurve"))} cycles={b.get("cycleCount")} '
                              f'interval={cm.num(f(b.get("repeatInterval")))} p={cm.num(f(b.get("probability"), 1.0))}')
        lines.append(f'   emission: rate/time {curve(em.get("rateOverTime"))}, rate/distance '
                     f'{curve(em.get("rateOverDistance"))}' + (f', burst [{"; ".join(bursts)}]' if bursts else ''))
    else:
        lines.append('   emission: tắt')

    sh = p.get('ShapeModule') if isinstance(p.get('ShapeModule'), dict) else {}
    if uy.as_bool(sh.get('enabled')):
        st = uy.as_int(sh.get('type'), 0)
        radius = sh.get('radius') if isinstance(sh.get('radius'), dict) else {}
        arc = sh.get('arc') if isinstance(sh.get('arc'), dict) else {}
        parts = [f'{SHAPES.get(st, st)} ({st})', f'radius {cm.num(f(radius.get("value"), 1.0))}',
                 f'thickness {cm.num(f(sh.get("radiusThickness"), 1.0))}']
        if st in (4, 7, 8, 9):
            parts += [f'angle {cm.num(f(sh.get("angle")))}°', f'length {cm.num(f(sh.get("length")))}']
        if st in (0, 1, 2, 3, 4, 7, 8, 9, 10, 11, 17):
            parts.append(f'arc {cm.num(f(arc.get("value"), 360.0))}° mode {arc.get("mode")}')
        if st in (5, 15, 16):
            parts.append(f'boxThickness {vec3(sh.get("boxThickness"))}')
        if st == 17:
            parts.append(f'donutRadius {cm.num(f(sh.get("donutRadius")))}')
        if st in (6, 13, 14):
            ref = sh.get('m_Mesh') if st == 6 else sh.get('m_MeshRenderer' if st == 13 else 'm_SkinnedMeshRenderer')
            parts.append(f'mesh {cm.ref_label(ref, idx, tree, comp) or "?"}')
        lines.append('   shape: ' + ', '.join(parts))
        lines.append(f'          position {vec3(sh.get("m_Position"))} rotation (Euler Unity) {vec3(sh.get("m_Rotation"))} '
                     f'scale {cm.vec(uy.vec3(sh.get("m_Scale"), 1.0))}, alignToDirection {sh.get("alignToDirection")}, '
                     f'randomDirection {cm.num(f(sh.get("randomDirectionAmount")))}, sphericalDirection '
                     f'{cm.num(f(sh.get("sphericalDirectionAmount")))}')
    else:
        lines.append('   shape: tắt (phát từ một điểm)')

    for key, label in MODULES:
        m = p.get(key)
        if isinstance(m, dict) and uy.as_bool(m.get('enabled')):
            lines.append('   ' + module_line(key, label, m, tree, comp, idx))

    sub = p.get('SubModule') if isinstance(p.get('SubModule'), dict) else {}
    if uy.as_bool(sub.get('enabled')):
        subs = []
        for s in sub.get('subEmitters') or []:
            if not isinstance(s, dict):
                continue
            target = find_component(tree, comp, s.get('emitter'), idx)
            if target is None and uy.ref_id(s.get('emitter')):
                tally.add('sub-emitter không tìm thấy', f'{node.path()} &{uy.ref_id(s.get("emitter"))}')
            where = target.node.path() if target is not None else '?'
            subs.append(f'{SUB_TYPES.get(uy.as_int(s.get("type"), 0), s.get("type"))} -> {where} '
                        f'(inherit {s.get("properties")}, p {cm.num(f(s.get("emitProbability"), 1.0))})')
        lines.append('   sub emitters: ' + ('; '.join(subs) if subs else '(trống)'))

    tr = p.get('TrailModule') if isinstance(p.get('TrailModule'), dict) else {}
    if uy.as_bool(tr.get('enabled')):
        lines.append(f'   trail: mode {TRAIL_MODES.get(uy.as_int(tr.get("mode"), 0))}, ratio {cm.num(f(tr.get("ratio"), 1.0))}, '
                     f'lifetime {curve(tr.get("lifetime"))}, minVertexDistance {cm.num(f(tr.get("minVertexDistance")))}, '
                     f'worldSpace {tr.get("worldSpace")}, dieWithParticles {tr.get("dieWithParticles")}, width '
                     f'{curve(tr.get("widthOverTrail"))}, color/life {color_curve(tr.get("colorOverLifetime"))}, '
                     f'color/trail {color_curve(tr.get("colorOverTrail"))}')

    rends = node.components_of(PSR_CLASS)
    if not rends:
        lines.append('   renderer: không có ParticleSystemRenderer')
        tally.add('ParticleSystem không có renderer', node.path())
    for r in rends:
        rb = r.body
        mode = uy.as_int(rb.get('m_RenderMode'), 0)
        mats = [cm.ref_label(m, idx, tree) or '(trống)' for m in rb.get('m_Materials') or [] if isinstance(m, dict)]
        mat_text = ', '.join(f'[{k}{" trail" if k == 1 else ""}] {m}' for k, m in enumerate(mats)) or '(không)'
        lines.append(f'   renderer: {RENDER_MODES.get(mode, mode)} ({mode}), align '
                     f'{ALIGN.get(uy.as_int(rb.get("m_RenderAlignment"), 0))}, material {mat_text}'
                     + ('' if r.enabled else ' [renderer TẮT]'))
        extra = [f'sortingOrder {rb.get("m_SortingOrder")}', f'sortingFudge {rb.get("m_SortingFudge")}',
                 f'minSize {rb.get("m_MinParticleSize")}', f'maxSize {rb.get("m_MaxParticleSize")}',
                 f'pivot {vec3(rb.get("m_Pivot"))}']
        if mode == 1:
            extra += [f'velocityScale {rb.get("m_VelocityScale")}', f'lengthScale {rb.get("m_LengthScale")}']
        if mode == 4:
            extra.append(f'mesh {cm.ref_label(rb.get("m_Mesh"), idx, tree) or "?"}')
        if isinstance(rb.get('m_Flip'), dict):
            extra.append(f'flip {vec3(rb.get("m_Flip"))}')
        lines.append('             ' + ', '.join(extra))
    return lines


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py particle-info',
        description='Tóm tắt mọi ParticleSystem trong scene/prefab Unity: main, emission, shape, renderer, module bật, '
                    'sub-emitter, trail (chỉ đọc, không chuyển đổi).',
        epilog='Ví dụ: u2c.py particle-info Assets/Prefabs/FX/Explosion.prefab | '
               'u2c.py particle-info Assets/Scenes/Game.unity --object "FX/Star Burst". Tên bắt đầu bằng "-" '
               '(vạch ngăn kiểu "---FX---"): --object "---FX---" nhận thẳng, hoặc --object="---FX---"')
    parser.add_argument('file', help='file .unity hoặc .prefab')
    parser.add_argument('--object', metavar='TÊN', help='chỉ hệ nằm trong object này (tên hoặc đường dẫn) và con cháu')
    cm.vi_parser(parser)
    args = parser.parse_args(cm.dash_safe_argv(parser, argv))

    path = cm.scene_file(args.file)
    tally = cli.Tally()
    idx, tree = cm.load_tree(path, tally)
    label = cm.rel(path, idx.root if idx is not None else None)
    nodes = cm.subtree(tree, args.object, label) if args.object else tree.nodes()
    count = 0
    for node in nodes:
        for comp in node.components_of(PS_CLASS):
            if count:
                print()
            print('\n'.join(summary(node, comp, tree, idx, tally)))
            count += 1
    where = f' dưới "{args.object}"' if args.object else ''
    print(f'# {count} ParticleSystem{where}', file=sys.stderr)
    tally.report(sys.stderr)
    if not count:
        print(f'không có ParticleSystem nào{where} trong {label}', file=sys.stderr)
        return 1
    return 0
