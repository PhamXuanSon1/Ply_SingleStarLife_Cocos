"""Unit test cho lệnh anim / animgraph (unity2cocos.convert.anim, animgraph, anim_curves).

Dữ liệu tổng hợp trong tests/fixtures/convert_anim/ (Clip.anim, UiClip.anim, Simple/Nested.controller), chép vào
một project Unity giả trong thư mục tạm. Kết quả .anim được tính lại bằng bản port Python của
RealCurve/QuatCurve.evaluate của Cocos 3.8.8 rồi so với công thức Unity (Hermite, Euler ZXY) làm chuẩn.
"""
import contextlib
import io
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from unity2cocos.cocos import ids
from unity2cocos.convert import anim
from unity2cocos.convert import anim_curves as ac
from unity2cocos.convert import animgraph, sprites
from unity2cocos.core import axes, cli, rotmath

try:
    import PIL  # noqa: F401
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures', 'convert_anim')
U2C = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'u2c.py')
G_CLIP = 'a0000000000000000000000000000001'
G_UI = 'a0000000000000000000000000000002'
G_SIMPLE = 'a0000000000000000000000000000010'


# ---------------------------------------------------------------- port phía Cocos (chuẩn để so)

def _bezier(p0, p1, p2, p3, t):
    u = 1 - t
    return u * u * u * p0 + 3 * u * u * t * p1 + 3 * u * t * t * p2 + t * t * t * p3


def cc_real(curve, t):
    """RealCurve.evaluate (CLAMP) + evalBetweenTwoKeyFrames của Cocos 3.8.8."""
    times, vals = curve['_times'], curve['_values']
    if not times:
        return None
    if t <= times[0]:
        return vals[0]['value']
    if t >= times[-1]:
        return vals[-1]['value']
    i = max(j for j in range(len(times)) if times[j] <= t)
    a, b = vals[i], vals[i + 1]
    dt = times[i + 1] - times[i]
    r = (t - times[i]) / dt
    if a['interpolationMode'] == 1:
        return a['value']
    if a['interpolationMode'] == 0:
        return a['value'] + (b['value'] - a['value']) * r
    m0, m1 = a['rightTangent'], b['leftTangent']
    wa, wb = a['tangentWeightMode'] & 2, b['tangentWeightMode'] & 1
    if not wa and not wb:
        return _bezier(a['value'], a['value'] + m0 * dt / 3, b['value'] - m1 * dt / 3, b['value'], r)
    w0 = a['rightTangentWeight'] if wa else math.hypot(dt, dt * m0) / 3
    w1 = b['leftTangentWeight'] if wb else math.hypot(dt, dt * m1) / 3
    tx0 = math.cos(math.atan(m0)) * w0 + times[i]
    ty0 = math.sin(math.atan(m0)) * w0 + a['value']
    tx1 = -math.cos(math.atan(m1)) * w1 + times[i + 1]
    ty1 = -math.sin(math.atan(m1)) * w1 + b['value']
    u0x, u1x = (tx0 - times[i]) / dt, (tx1 - times[i]) / dt
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if _bezier(0, u0x, u1x, 1, mid) < r:
            lo = mid
        else:
            hi = mid
    return _bezier(a['value'], ty0, ty1, b['value'], (lo + hi) / 2)


def cc_quat(curve, t):
    """QuatCurve.evaluate (CLAMP, SLERP/CONSTANT)."""
    times, vals = curve['_times'], curve['_values']
    q = lambda v: tuple(v['value'][c] for c in 'xyzw')
    if t <= times[0]:
        return q(vals[0])
    if t >= times[-1]:
        return q(vals[-1])
    i = max(j for j in range(len(times)) if times[j] <= t)
    if vals[i]['interpolationMode'] == 1:
        return q(vals[i])
    return ac.slerp(q(vals[i]), q(vals[i + 1]), (t - times[i]) / (times[i + 1] - times[i]))


def hermite(keys, t):
    """Hermite Unity độc lập với anim_curves: keys = [(time, value, in, out)]."""
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0, _, m0), (t1, v1, m1, _) in zip(keys, keys[1:]):
        if t0 <= t <= t1:
            dt = t1 - t0
            s = (t - t0) / dt
            return ((2 * s ** 3 - 3 * s ** 2 + 1) * v0 + (s ** 3 - 2 * s ** 2 + s) * dt * m0
                    + (-2 * s ** 3 + 3 * s ** 2) * v1 + (s ** 3 - s ** 2) * dt * m1)
    return keys[-1][1]


def angle(a, b):
    return ac.quat_angle(rotmath.qnormalize(a), rotmath.qnormalize(b))


# ---------------------------------------------------------------- truy vấn kết quả

def deref(data, v):
    return data[v['__id__']] if isinstance(v, dict) and '__id__' in v else v


def tracks(data):
    """{(kiểu track, đường dẫn node, component, thuộc tính): track}"""
    out = {}
    for ref in data[0]['_tracks']:
        tr = deref(data, ref)
        hpath, comp, prop = '', None, None
        for p in deref(data, tr['_binding']['path'])['_paths']:
            p = deref(data, p)
            if isinstance(p, dict) and p['__type__'] == 'cc.animation.HierarchyPath':
                hpath = p['path']
            elif isinstance(p, dict):
                comp = p['component']
            else:
                prop = p
        out[(tr['__type__'].split('.')[-1], hpath, comp, prop)] = tr
    return out


def channel(data, track, i=None):
    ch = deref(data, track['_channel'] if i is None else track['_channels'][i])
    return deref(data, ch['_curve'])


def quiet(fn, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.run(fn, list(args))
    return code, out.getvalue(), err.getvalue()


class TempCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='u2c-anim-')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        root = os.path.join(self.tmp, 'Game Project')
        os.makedirs(os.path.join(root, 'ProjectSettings'))
        self.src = os.path.join(root, 'Assets', 'Anim')
        os.makedirs(self.src)
        for name in os.listdir(FIX):
            shutil.copy(os.path.join(FIX, name), self.src)

    def unity(self, name):
        return os.path.join(self.src, name)

    def convert(self, name, **kw):
        tally = cli.Tally()
        ctx = anim.Context(tally=tally, **kw)
        return anim.convert_clip(self.unity(name), ctx), tally

    def cocos_project(self):
        root = os.path.join(self.tmp, 'Cocos Game')
        os.makedirs(os.path.join(root, 'assets'))
        with open(os.path.join(root, 'package.json'), 'w', encoding='utf-8') as fh:
            json.dump({'name': 'game', 'uuid': '11111111-2222-4333-8444-555555555555'}, fh)
        return root


# ---------------------------------------------------------------- curve

class TestCurves(unittest.TestCase):
    def test_hermite_stepped_left_limit(self):
        c = ac.Curve([ac.Key(0, 1, 0, 2), ac.Key(1, 3, -1, math.inf), ac.Key(2, 0, math.inf, 0)])
        for t in (0.0, 0.3, 0.5, 0.9):
            self.assertAlmostEqual(c.evaluate(t), hermite([(0, 1, 0, 2), (1, 3, -1, 0)], t), places=9)
        self.assertEqual(c.evaluate(1.5), 3)              # bậc thang giữ value key trước
        self.assertEqual(c.evaluate(2.0), 0)              # tới đúng key sau mới nhảy
        self.assertEqual(c.evaluate(2.0, left=True), 3)   # giới hạn trái
        self.assertEqual(c.evaluate(-1), 1)
        self.assertEqual(c.evaluate(5), 0)

    def test_weighted_matches_cocos_handles(self):
        # weighted Unity (Bézier theo thời gian) == RealCurve Cocos với trọng số w·dt·sqrt(1+m²)
        k0 = ac.Key(0, 0, 0, 3, weighted=2, out_weight=0.7)
        k1 = ac.Key(2, 1, -2, 0, weighted=1, in_weight=0.1)
        dt = 2.0
        cc = {'_times': [0, 2], '_values': [
            {'interpolationMode': 2, 'tangentWeightMode': 2, 'value': 0, 'rightTangent': 3,
             'rightTangentWeight': 0.7 * dt * math.sqrt(1 + 9), 'leftTangent': 0, 'leftTangentWeight': 1},
            {'interpolationMode': 2, 'tangentWeightMode': 1, 'value': 1, 'rightTangent': 0, 'rightTangentWeight': 1,
             'leftTangent': -2, 'leftTangentWeight': 0.1 * dt * math.sqrt(1 + 4)}]}
        for t in (0.1, 0.5, 1.0, 1.7, 1.95):
            self.assertAlmostEqual(ac.eval_segment(k0, k1, t), cc_real(cc, t), places=6)

    def test_bool_keys_exact_switch(self):
        stepped = ac.Curve([ac.Key(0, 1, 0, math.inf), ac.Key(0.4, 0, math.inf, math.inf), ac.Key(0.8, 1, math.inf, 0)])
        self.assertEqual(ac.bool_keys(stepped), [(0, True), (0.4, False), (0.8, True)])
        smooth = ac.Curve([ac.Key(0, 0, 0, 0), ac.Key(1, 1, 0, 0)])     # Unity: true ngay khi > 0.001
        keys = ac.bool_keys(smooth)
        self.assertEqual(keys[0], (0, False))
        self.assertTrue(keys[1][1])
        self.assertLess(keys[1][0], 0.05)

    def test_euler_order_default_matches_rotmath(self):
        for e in ((10, 20, 30), (-45, 170, 80), (89, -30, 12)):
            self.assertTrue(rotmath.same_rotation(ac.euler_quat(*e, order=4), rotmath.unity_euler_to_quat(*e)))
        # XYZ: X trước, rồi Y, rồi Z -> q = qZ·qY·qX
        qx, qy, qz = ac._axis_quat('x', 10), ac._axis_quat('y', 20), ac._axis_quat('z', 30)
        self.assertTrue(rotmath.same_rotation(ac.euler_quat(10, 20, 30, order=0),
                                              rotmath.qmul(qz, rotmath.qmul(qy, qx))))

    def test_bake_rotation_within_tol_between_check_points(self):
        # 4 kênh Hermite có ease mạnh: kiểm sai số chỉ ở 1/4, 1/2, 3/4 đoạn thì SLERP vượt tol (~0.105° với tol 0.1)
        rows = [[(0.0, 0.044, 3.68, 5.526), (0.5, -0.4207, 3.193, 2.451), (1.0, 0.3228, -4.678, -5.677)],
                [(0.0, -0.2317, 2.957, -2.971), (0.5, 0.0032, -2.191, 4.156), (1.0, 0.8904, -1.181, 5.981)],
                [(0.0, -0.8756, 3.751, 4.504), (0.5, -0.6982, 2.467, 0.707), (1.0, 0.9104, -3.48, 0.48)],
                [(0.0, 0.7649, 1.665, -2.29), (0.5, -0.8363, 5.277, -0.311), (1.0, 0.9927, -4.301, 3.746)]]
        chans = [ac.Curve([ac.Key(*k) for k in row]) for row in rows]

        def sample(t, left=False):
            return rotmath.qnormalize(tuple(c.evaluate(t, left) for c in chans))

        def worst(keys):
            cc = {'_times': [t for t, _, _ in keys],
                  '_values': [{'interpolationMode': 1 if c else 0, 'value': dict(zip('xyzw', q))} for _, q, c in keys]}
            return max(angle(cc_quat(cc, i / 4000), sample(i / 4000)) for i in range(4001))

        self.assertLessEqual(worst(ac.bake_rotation(sample, [0.0, 0.5, 1.0], 0.1)), 0.1)
        old = ac.CHECK_POINTS, ac.CHECK_MARGIN                          # case đủ khó: bản kiểm 3 điểm vượt tol
        try:
            ac.CHECK_POINTS, ac.CHECK_MARGIN = (0.25, 0.5, 0.75), 1.0
            self.assertGreater(worst(ac.bake_rotation(sample, [0.0, 0.5, 1.0], 0.1)), 0.1)
        finally:
            ac.CHECK_POINTS, ac.CHECK_MARGIN = old

    def test_infinity_strings(self):
        keys = ac.read_keys([{'time': '0', 'value': {'x': '1'}, 'inSlope': {'x': '-Infinity'},
                              'outSlope': {'x': 'Infinity'}}], 'x')
        self.assertTrue(math.isinf(keys[0].in_slope) and keys[0].in_slope < 0)
        self.assertTrue(math.isinf(keys[0].out_slope))


# ---------------------------------------------------------------- anim

class TestAnimClip(TempCase):
    def test_position_hermite_and_mirror(self):
        res, _ = self.convert('Clip.anim')
        tr = tracks(res.data)[('VectorTrack', 'Body', None, 'position')]
        cx, cy, cz = (channel(res.data, tr, i) for i in range(3))
        self.assertEqual(tr['_nComponents'], 3)
        self.assertEqual(channel(res.data, tr, 3)['_times'], [])
        self.assertEqual(cx['_times'], [0, 0.5, 1])
        self.assertEqual([v['value'] for v in cx['_values']], [-1.0, -2.5, -3.0])     # lật X
        self.assertEqual(cx['_values'][1]['rightTangent'], -1.0)                       # tangent cũng đổi dấu
        self.assertEqual(cx['_values'][0]['tangentWeightMode'], 2)
        unity_x = ac.read_curve(self.position_body(), 'x')
        for t in (0.05, 0.2, 0.45, 0.6, 0.8, 0.99):                                    # cả đoạn weighted
            self.assertAlmostEqual(cc_real(cx, t), -unity_x.evaluate(t), places=5)
            self.assertAlmostEqual(cc_real(cz, t), ac.read_curve(self.position_body(), 'z').evaluate(t), places=5)
        self.assertEqual(cy['_values'][0]['interpolationMode'], 2)

    def position_body(self):
        from unity2cocos.core import unity_yaml as uy
        clip = uy.load(self.unity('Clip.anim')).of_class(74)[0].body
        return clip['m_PositionCurves'][0]['curve']

    def test_quaternion_hermite_baked(self):
        res, _ = self.convert('Clip.anim')
        curve = channel(res.data, tracks(res.data)[('QuatTrack', 'Body', None, 'rotation')])
        self.assertGreater(len(curve['_times']), 2)             # key thêm để giữ ease của Hermite
        end = (0.3, 0.5, 0.1, 0.806226)
        for t in (0.0, 0.1, 0.33, 0.5, 0.77, 1.0):
            q = rotmath.qnormalize(tuple(hermite([(0, a, 0, 0), (1, b, 0, 0)], t) for a, b in zip((0, 0, 0, 1), end)))
            self.assertLess(angle(cc_quat(curve, t), axes.quaternion(q)), 0.1 + 1e-6)

    def test_euler_x_and_z_baked_through_rotmath(self):
        res, tally = self.convert('Clip.anim')
        found = tracks(res.data)
        self.assertNotIn(('VectorTrack', 'Body/Arm', None, 'eulerAngles'), found)
        curve = channel(res.data, found[('QuatTrack', 'Body/Arm', None, 'rotation')])
        kx = [(0, 0, 60, 60), (0.5, 40, 0, 0), (1, 10, -80, -80)]
        ky = [(0, 0, 120, 120), (0.5, 90, 30, 30), (1, 30, -100, -100)]
        kz = [(0, 0, -40, -40), (0.5, -30, 50, 50), (1, 60, 200, 200)]
        worst_shortcut = 0.0
        for t in (0.0, 0.1, 0.25, 0.4, 0.5, 0.63, 0.8, 0.95, 1.0):
            e = (hermite(kx, t), hermite(ky, t), hermite(kz, t))
            truth = axes.euler_to_quaternion(e)
            self.assertLess(angle(cc_quat(curve, t), truth), 0.1 + 1e-6, t)
            # lối tắt lật từng kênh (x, -y, -z) của tool cũ sai khi X và Z cùng khác 0
            worst_shortcut = max(worst_shortcut, angle(rotmath.cocos_from_euler(e[0], -e[1], -e[2]), truth))
        self.assertGreater(worst_shortcut, 5.0)
        self.assertTrue(any('Euler -> QuatTrack' in k for k in tally.counts))

    def test_euler_shortcut_only_when_exact(self):
        res, _ = self.convert('Clip.anim')
        tr = tracks(res.data)[('VectorTrack', 'Body/Leg', None, 'eulerAngles')]
        cx, cy, cz = (channel(res.data, tr, i) for i in range(3))
        self.assertEqual([v['value'] for v in cy['_values']], [0, -120.0])
        self.assertEqual([v['value'] for v in cz['_values']], [-10.0, -45.0])
        self.assertEqual(cz['_values'][0]['rightTangent'], -70.0)
        ky, kz = [(0, 0, 0, 240), (1, 120, 0, 0)], [(0, 10, 0, 70), (1, 45, 0, 0)]
        for t in (0.0, 0.3, 0.7, 1.0):
            truth = axes.euler_to_quaternion((0.0, hermite(ky, t), hermite(kz, t)))
            got = rotmath.cocos_from_euler(cc_real(cx, t), cc_real(cy, t), cc_real(cz, t))
            self.assertLess(angle(got, truth), 1e-4)            # chính xác (sai số làm tròn acos)

    def test_root_path_infinity_active_events(self):
        res, tally = self.convert('Clip.anim')
        found = tracks(res.data)
        scale = found[('VectorTrack', '', None, 'scale')]          # AssetRipper "path:" rỗng = node gốc
        path = deref(res.data, scale['_binding']['path'])
        self.assertEqual(path['_paths'], ['scale'])
        sx = channel(res.data, scale, 0)
        self.assertEqual([v['interpolationMode'] for v in sx['_values']], [1, 2, 2])   # -Infinity -> CONSTANT
        self.assertEqual(sx['_values'][0]['rightTangent'], 0.0)
        self.assertEqual(cc_real(sx, 0.49), 1)
        active = channel(res.data, found[('ObjectTrack', 'Body/Fx', None, 'active')])
        self.assertEqual(active['_times'], [0, 0.4, 0.8])
        self.assertEqual(active['_values'], [True, False, True])
        self.assertEqual(res.data[0]['_events'], [{'frame': 0.25, 'func': 'Step', 'params': [1.5]},
                                                  {'frame': 0.5, 'func': 'OnHit', 'params': ['boom']}])
        self.assertEqual(res.data[0]['wrapMode'], anim.WRAP_LOOP)
        self.assertEqual(res.data[0]['sample'], 30)
        self.assertEqual(res.tracks, 6)
        self.assertEqual(tally.counts.get('bỏ: thuộc tính material (Cocos cần UniformProxyFactory theo effect: '
                                          'làm tay)'), 1)
        self.assertTrue(any(k.startswith('bỏ: đường dẫn node chưa giải được') for k in tally.counts))
        text = json.dumps(res.data, allow_nan=False)                # không còn Infinity/NaN
        self.assertNotIn('Infinity', text)

    def test_ui_clip_not_mirrored(self):
        res, _ = self.convert('UiClip.anim')
        found = tracks(res.data)
        pos = found[('VectorTrack', 'Icon', None, 'position')]
        self.assertEqual([v['value'] for v in channel(res.data, pos, 0)['_values']], [5, -5])
        euler = found[('VectorTrack', 'Icon', None, 'eulerAngles')]
        self.assertEqual([v['value'] for v in channel(res.data, euler, 2)['_values']], [0, 90])
        root = found[('VectorTrack', '', None, 'position')]
        self.assertEqual(channel(res.data, root, 0)['_times'], [])            # anchoredPosition chỉ có y
        self.assertEqual([v['value'] for v in channel(res.data, root, 1)['_values']], [-100, 50])
        opacity = channel(res.data, found[('RealTrack', '', 'cc.UIOpacity', 'opacity')])
        self.assertEqual([v['value'] for v in opacity['_values']], [0, 255])
        self.assertEqual(res.data[0]['wrapMode'], anim.WRAP_NORMAL)

    def test_ui_position_parts_merged(self):
        # UI hay có m_AnchoredPosition.xy + m_LocalPosition.z: gộp thành một track position; trùng y thì anchored thắng
        extra = ''.join(
            '  - serializedVersion: 2\n    curve:\n      serializedVersion: 2\n      m_Curve:\n'
            f'      - serializedVersion: 3\n        time: 0\n        value: {v}\n        inSlope: 0\n        outSlope: 0\n'
            '        tangentMode: 0\n        weightedMode: 0\n        inWeight: 0.33333334\n        outWeight: 0.33333334\n'
            f'      m_PreInfinity: 2\n      m_PostInfinity: 2\n      m_RotationOrder: 4\n    attribute: m_LocalPosition.{c}\n'
            '    path:\n    classID: 224\n    script: {fileID: 0}\n    flags: 0\n' for c, v in (('z', 7), ('y', 999)))
        with open(self.unity('UiClip.anim'), encoding='utf-8') as fh:
            text = fh.read().replace('  m_PPtrCurves: []\n', extra + '  m_PPtrCurves: []\n')
        with open(self.unity('UiMerge.anim'), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(text)
        res, tally = self.convert('UiMerge.anim')
        found = tracks(res.data)
        self.assertEqual(sum(1 for k in found if k[1] == '' and k[3] == 'position'), 1)
        root = found[('VectorTrack', '', None, 'position')]
        self.assertEqual([v['value'] for v in channel(res.data, root, 1)['_values']], [-100, 50])   # anchored
        self.assertEqual([v['value'] for v in channel(res.data, root, 2)['_values']], [7])          # local z
        self.assertTrue(any(k.startswith('ghi chú: nhiều curve cho cùng thành phần') for k in tally.counts))

    def test_cli_twice_byte_identical(self):
        out = os.path.join(self.tmp, 'out')
        code, stdout, _ = quiet(anim.main, self.src, '--out', out)
        self.assertEqual(code, 0)
        files = sorted(os.listdir(out))
        self.assertEqual(files, ['Clip.anim', 'Clip.anim.meta', 'UiClip.anim', 'UiClip.anim.meta'])
        first = {f: open(os.path.join(out, f), 'rb').read() for f in files}
        code, stdout, _ = quiet(anim.main, self.src, '--out', out)
        self.assertEqual(code, 0)
        self.assertIn('[không đổi]', stdout)
        for f in files:
            self.assertEqual(open(os.path.join(out, f), 'rb').read(), first[f], f)
        meta = json.loads(first['Clip.anim.meta'])
        self.assertEqual(meta['uuid'], ids.stable_uuid('u2c-anim', G_CLIP))
        self.assertEqual(meta['importer'], 'animation-clip')
        data = json.loads(first['Clip.anim'])
        self.assertEqual(data[0]['_hash'], anim.clip_hash(meta['uuid']))
        # chạy riêng một file ra file .anim: cùng nội dung
        single = os.path.join(self.tmp, 'single', 'X.anim')
        self.assertEqual(quiet(anim.main, self.unity('Clip.anim'), '--out', single)[0], 0)
        self.assertEqual(open(single, 'rb').read(), first['Clip.anim'])

    def test_cli_errors(self):
        self.assertEqual(quiet(anim.main, os.path.join(self.tmp, 'nope.anim'), '--out', self.tmp)[0], 2)
        self.assertEqual(quiet(anim.main, self.unity('Simple.controller'), '--out', self.tmp)[0], 2)
        self.assertEqual(quiet(anim.main, self.unity('Clip.anim'), '--out', self.tmp, '--mirror', 'z')[0], 2)
        self.assertEqual(quiet(anim.main, self.src, '--out', os.path.join(self.tmp, 'one.anim'))[0], 2)
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stdout(io.StringIO()):
            anim.main(['--help'])
        self.assertEqual(cm.exception.code, 0)
        empty = self.unity('Empty.anim')
        with open(self.unity('Clip.anim'), encoding='utf-8') as fh:
            text = fh.read()
        head, _, _ = text.partition('  m_RotationCurves:')
        with open(empty, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(head + '  m_RotationCurves: []\n  m_PositionCurves: []\n  m_Events: []\n')
        code, _, err = quiet(anim.main, empty, '--out', os.path.join(self.tmp, 'e'))
        self.assertEqual(code, 1)                                    # 0 track, 0 event -> exit khác 0
        self.assertIn('clip rỗng', err)
        code, _, _ = quiet(anim.main, self.unity('Clip.anim'), '--out', os.path.join(self.tmp, 's'), '--strict')
        self.assertEqual(code, 1)                                    # có curve bị bỏ

    def test_project_meta_and_sprite_swap(self):
        root = self.cocos_project()
        img_dir = os.path.join(root, 'assets', 'Sprites')
        os.makedirs(img_dir)
        open(os.path.join(img_dir, 'hand_open.png'), 'wb').write(b'\x89PNG')
        sf = '0d000000-0000-4000-a000-000000000001@f9941'
        with open(os.path.join(img_dir, 'hand_open.png.meta'), 'w', encoding='utf-8') as fh:
            json.dump({'ver': '1.0.27', 'importer': 'image', 'uuid': sf.split('@')[0],
                       'subMetas': {'f9941': {'importer': 'sprite-frame', 'uuid': sf}}}, fh)
        # texture Unity có 2 sprite (Sprite Mode Multiple) + clip đổi sprite trên SpriteRenderer
        tex = self.unity('hand.png')
        open(tex, 'wb').write(b'\x89PNG')
        with open(tex + '.meta', 'w', encoding='utf-8', newline='\n') as fh:
            fh.write('fileFormatVersion: 2\nguid: b0000000000000000000000000000001\nTextureImporter:\n'
                     '  internalIDToNameTable:\n  - first:\n      213: 111\n    second: hand_open\n'
                     '  - first:\n      213: 222\n    second: hand_closed\n')
        with open(self.unity('UiClip.anim'), encoding='utf-8') as fh:
            text = fh.read()
        swap = text.replace('  m_PPtrCurves: []\n', (
            '  m_PPtrCurves:\n  - curve:\n    - time: 0\n      value: {fileID: 111, guid: b0000000000000000000000000000001, '
            'type: 3}\n    - time: 0.5\n      value: {fileID: 222, guid: b0000000000000000000000000000001, type: 3}\n'
            '    attribute: m_Sprite\n    path: Icon\n    classID: 212\n    script: {fileID: 0}\n'))
        with open(self.unity('Swap.anim'), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(swap.replace('m_Name: UiClip', 'm_Name: Swap'))
        out_dir = os.path.join(root, 'assets', 'Anims')
        code, _, err = quiet(anim.main, self.unity('Swap.anim'), '--out', out_dir)
        self.assertEqual(code, 0)
        self.assertIn('PPtr m_Sprite', err)                           # hand_closed chưa có trong dự án
        self.assertTrue(os.path.isfile(os.path.join(root, 'assets', 'Anims.meta')))
        # thêm ảnh còn thiếu rồi chạy lại: track spriteFrame trỏ đúng uuid@f9941
        sf2 = '0d000000-0000-4000-a000-000000000002@f9941'
        open(os.path.join(img_dir, 'hand_closed.png'), 'wb').write(b'\x89PNG')
        with open(os.path.join(img_dir, 'hand_closed.png.meta'), 'w', encoding='utf-8') as fh:
            json.dump({'uuid': sf2.split('@')[0], 'subMetas': {'f9941': {'importer': 'sprite-frame', 'uuid': sf2}}},
                      fh)
        code, _, err = quiet(anim.main, self.unity('Swap.anim'), '--out', out_dir)
        self.assertEqual(code, 0)
        data = json.load(open(os.path.join(out_dir, 'Swap.anim'), encoding='utf-8'))
        curve = channel(data, tracks(data)[('ObjectTrack', 'Icon', 'cc.Sprite', 'spriteFrame')])
        self.assertEqual(curve['_times'], [0, 0.5])
        self.assertEqual([v['__uuid__'] for v in curve['_values']], [sf, sf2])
        meta = json.load(open(os.path.join(out_dir, 'Swap.anim.meta'), encoding='utf-8'))
        self.assertEqual(meta['uuid'], anim.clip_uuid(anim.clip_seed(self.unity('Swap.anim'))[0]))

    def test_corrupt_path_no_traceback(self):
        # 'path' là map (file hỏng): bỏ curve đó và đếm, không TypeError (unhashable dict)
        with open(self.unity('Clip.anim'), encoding='utf-8') as fh:
            text = fh.read()
        text = text.replace('    path: Body\n', '    path: {fileID: 0}\n', 1).replace(
            '    path: Body/Fx\n', '    path: {fileID: 0}\n')
        with open(self.unity('Bad.anim'), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(text)
        res, tally = self.convert('Bad.anim')
        self.assertEqual(tally.counts.get('bỏ: curve có path không phải chuỗi (file .anim hỏng?)'), 2)
        found = tracks(res.data)
        self.assertNotIn(('QuatTrack', 'Body', None, 'rotation'), found)
        self.assertIn(('VectorTrack', 'Body', None, 'position'), found)               # curve khác vẫn chuyển
        code, _, err = quiet(anim.main, self.unity('Bad.anim'), '--out', os.path.join(self.tmp, 'bad'), '--dry-run')
        self.assertEqual(code, 0, err)

    def test_report_after_results_when_piped(self):
        # stdout qua pipe có buffer: kết quả từng file phải in ra trước tổng kết Tally (stderr)
        cases = ((['anim', self.unity('Clip.anim'), '--out', os.path.join(self.tmp, 'piped')], 'Clip.anim'),
                 (['animgraph', self.unity('Simple.controller'), '--out', os.path.join(self.tmp, 'piped')],
                  'Simple.animgraph'))
        for argv, marker in cases:
            proc = subprocess.run([sys.executable, '-B', '-P', U2C] + argv, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, cwd=self.tmp, timeout=120)
            text = proc.stdout.decode('utf-8', 'replace')
            self.assertEqual(proc.returncode, 0, text)
            self.assertIn('Bỏ qua / cảnh báo', text)
            self.assertLess(text.index(marker), text.index('Bỏ qua / cảnh báo'), text)


SPRITE_ASSET = """%YAML 1.1
%TAG !u! tag:unity3d.com,2011:
--- !u!213 &21300000
Sprite:
  m_Name: {name}
  m_Rect:
    serializedVersion: 2
    x: {x}
    y: 0
    width: 4
    height: 4
  m_Offset: {{x: 0, y: 0}}
  m_Border: {{x: 0, y: 0, z: 0, w: 0}}
  m_PixelsToUnits: 100
  m_Pivot: {{x: 0.5, y: 0.5}}
  m_SpriteAtlas: {{fileID: 0}}
  m_RD:
    serializedVersion: 3
    texture: {{fileID: 2800000, guid: b1000000000000000000000000000001, type: 3}}
    alphaTexture: {{fileID: 0}}
    settingsRaw: 0
    downscaleMultiplier: 1
"""


@unittest.skipUnless(HAS_PIL, 'cần Pillow')
class TestSpriteSwapNames(TempCase):
    """anim tra PPtr m_Sprite ra đúng PNG mà lệnh sprites ghi (export AssetRipper: m_Name trùng, tên có dấu cách)."""
    SPRITES = (('1', '1', 0, 'c1000000000000000000000000000001'),            # (file .asset, m_Name, x, guid)
               ('1_0', '1', 4, 'c1000000000000000000000000000002'),          # AssetRipper: m_Name trùng '1'
               ('Hand Open', 'Hand Open', 8, 'c1000000000000000000000000000003'))

    def make_export(self):
        from PIL import Image
        assets = os.path.dirname(self.src)
        tex = os.path.join(assets, 'Texture2D', 'atlas.png')
        os.makedirs(os.path.dirname(tex))
        img = Image.new('RGBA', (12, 4))
        for x in range(12):
            for y in range(4):
                img.putpixel((x, y), ((255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 255))[x // 4])
        img.save(tex)
        with open(tex + '.meta', 'w', encoding='utf-8', newline='\n') as fh:
            fh.write('fileFormatVersion: 2\nguid: b1000000000000000000000000000001\n')
        sprite_dir = os.path.join(assets, 'Sprite')
        os.makedirs(sprite_dir)
        for stem, name, x, guid in self.SPRITES:
            path = os.path.join(sprite_dir, stem + '.asset')
            with open(path, 'w', encoding='utf-8', newline='\n') as fh:
                fh.write(SPRITE_ASSET.format(name=name, x=x))
            with open(path + '.meta', 'w', encoding='utf-8', newline='\n') as fh:
                fh.write(f'fileFormatVersion: 2\nguid: {guid}\nNativeFormatImporter:\n  mainObjectFileID: 21300000\n')
        # texture Multiple có sprite cũng tên '1' (internalID 777): không có PNG riêng trong dự án
        sheet = os.path.join(assets, 'Texture2D', 'sheet.png')
        img.save(sheet)
        with open(sheet + '.meta', 'w', encoding='utf-8', newline='\n') as fh:
            fh.write('fileFormatVersion: 2\nguid: b1000000000000000000000000000002\nTextureImporter:\n'
                     '  internalIDToNameTable:\n  - first:\n      213: 777\n    second: 1\n  spriteMode: 2\n')
        return sprite_dir

    def clip(self, name, refs):
        with open(self.unity('UiClip.anim'), encoding='utf-8') as fh:
            text = fh.read()
        keys = ''.join(f'    - time: {t}\n      value: {{fileID: {fid}, guid: {guid}, type: 2}}\n'
                       for t, (fid, guid) in zip((0, 0.25, 0.5), refs))
        text = text.replace('  m_PPtrCurves: []\n', '  m_PPtrCurves:\n  - curve:\n' + keys +
                            '    attribute: m_Sprite\n    path: Icon\n    classID: 212\n    script: {fileID: 0}\n')
        with open(self.unity(name + '.anim'), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(text.replace('m_Name: UiClip', f'm_Name: {name}'))
        return self.unity(name + '.anim')

    def frames(self, out_dir, name):
        data = json.load(open(os.path.join(out_dir, name + '.anim'), encoding='utf-8'))
        found = tracks(data)
        key = ('ObjectTrack', 'Icon', 'cc.Sprite', 'spriteFrame')
        return [v['__uuid__'] for v in channel(data, found[key])['_values']] if key in found else None

    def test_sprites_then_anim(self):
        sprite_dir = self.make_export()
        root = self.cocos_project()
        img_dir = os.path.join(root, 'assets', 'sprites')
        code, stdout, err = quiet(sprites.main, sprite_dir, '--out', img_dir)
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(f for f in os.listdir(img_dir) if f.endswith('.png')),
                         ['1.png', '1_0.png', 'Hand_Open.png'])
        self.assertIn('meta mới', stdout)
        sf, metas = {}, {}
        for stem, _, _, guid in self.SPRITES:
            path = os.path.join(img_dir, sprites.sprite_file_name(stem) + '.png.meta')
            metas[stem] = path
            meta = json.load(open(path, encoding='utf-8'))
            self.assertEqual(meta['userData'][sprites.SOURCE_KEY], f'{guid}:21300000')     # nguồn Unity
            sf[stem] = meta['subMetas']['f9941']['uuid']
        # chạy lại sprites: meta không đổi (khoá nguồn giữ nguyên)
        code, stdout, _ = quiet(sprites.main, sprite_dir, '--out', img_dir)
        self.assertEqual(code, 0)
        self.assertIn('meta không đổi', stdout)
        self.assertNotIn('meta mới', stdout)

        refs = [(21300000, g) for _, _, _, g in (self.SPRITES[1], self.SPRITES[0], self.SPRITES[2])]
        clip = self.clip('Swap', refs)
        out_dir = os.path.join(root, 'assets', 'anims')
        code, _, err = quiet(anim.main, clip, '--out', out_dir)
        self.assertEqual(code, 0, err)
        self.assertNotIn('PPtr m_Sprite', err)
        expect = [sf['1_0'], sf['1'], sf['Hand Open']]
        self.assertEqual(self.frames(out_dir, 'Swap'), expect)               # 1_0.asset -> 1_0.png, không phải 1.png

        # PNG không có khoá nguồn (sprites bản cũ / ảnh chép tay): tra theo tên chuẩn hoá như lệnh sprites
        for path in metas.values():
            meta = json.load(open(path, encoding='utf-8'))
            del meta['userData'][sprites.SOURCE_KEY]
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump(meta, fh)
        code, _, err = quiet(anim.main, clip, '--out', out_dir)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.frames(out_dir, 'Swap'), expect)
        self.assertIn('tên đã chuẩn hoá', err)                                # "Hand Open" -> Hand_Open.png

        # 1.png mang khoá nguồn của 1.asset: sprite '1' của sheet.png (cùng tên) không được trỏ nhầm vào nó
        meta = json.load(open(metas['1'], encoding='utf-8'))
        meta['userData'][sprites.SOURCE_KEY] = f'{self.SPRITES[0][3]}:21300000'
        with open(metas['1'], 'w', encoding='utf-8') as fh:
            json.dump(meta, fh)
        other = self.clip('Other', [(777, 'b1000000000000000000000000000002')])
        code, _, err = quiet(anim.main, other, '--out', out_dir)
        self.assertEqual(code, 0, err)
        self.assertIsNone(self.frames(out_dir, 'Other'))
        self.assertIn('sprite Unity khác', err)


# ---------------------------------------------------------------- animgraph

class TestAnimGraph(TempCase):
    def graph(self, name, clips=()):
        tally = cli.Tally()
        index = animgraph.ClipIndex(self.unity(name), list(clips), tally)
        _, data = animgraph.convert_controller(self.unity(name), index, tally)
        return data, tally

    def by_type(self, data, suffix):
        return [o for o in data if o['__type__'].endswith(suffix)]

    def test_simple_controller(self):
        data, _ = self.graph('Simple.controller')
        g = data[0]
        self.assertEqual(g['__type__'], 'cc.animation.AnimationGraph')
        var = deref(data, g['_variables']['Run'])
        self.assertEqual((var['__type__'], var['_type'], var['_value']), ('cc.animation.PlainVariable', 1, False))
        layer = deref(data, g['_layers'][0])
        self.assertEqual((layer['name'], layer['weight']), ('Base Layer', 1.0))       # layer đầu luôn 1
        sm = deref(data, layer['_stateMachine'])
        names = [deref(data, s)['name'] for s in sm['_states']]
        self.assertEqual(names, ['Entry', 'Exit', 'Any', 'Idle', 'Run'])
        clips = [deref(data, deref(data, s)['motion'])['clip']['__uuid__'] for s in sm['_states'][3:]]
        self.assertEqual(clips, [anim.clip_uuid(G_CLIP), anim.clip_uuid(G_UI)])          # cùng uuid lệnh anim
        trs = [deref(data, t) for t in sm['_transitions']]
        self.assertEqual(trs[0]['__type__'], 'cc.animation.Transition')
        self.assertEqual(deref(data, trs[0]['to'])['name'], 'Idle')
        go = trs[1]
        self.assertEqual(go['__type__'], 'cc.animation.AnimationTransition')
        self.assertEqual((deref(data, go['from'])['name'], deref(data, go['to'])['name']), ('Idle', 'Run'))
        cond = deref(data, go['conditions'][0])
        self.assertEqual((cond['__type__'], cond['operator']), ('cc.animation.UnaryCondition', 0))
        self.assertEqual(deref(data, cond['operand'])['variable'], 'Run')
        self.assertEqual((go['duration'], go['relativeDuration'], go['exitConditionEnabled']), (0.25, False, False))
        back = trs[2]
        self.assertEqual(deref(data, back['conditions'][0])['operator'], 1)              # IfNot -> FALSY
        self.assertEqual((back['relativeDuration'], back['exitConditionEnabled'], back['_exitCondition'],
                          back['destinationStart']), (True, True, 0.9, 0.2))

    def test_nested_controller(self):
        data, tally = self.graph('Nested.controller')
        g = data[0]
        self.assertEqual(sorted(g['_variables']), ['Grounded', 'Jump', 'Level', 'Speed'])
        self.assertEqual(deref(data, g['_variables']['Jump'])['__type__'], 'cc.animation.TriggerVariable')
        self.assertEqual(deref(data, g['_variables']['Level'])['_value'], 2)
        base, upper = (deref(data, l) for l in g['_layers'])
        self.assertEqual((upper['weight'], upper['additive']), (0.4, True))
        sm = deref(data, base['_stateMachine'])
        states = {deref(data, s)['name']: deref(data, s) for s in sm['_states']}
        self.assertEqual(states['Combo']['__type__'], 'cc.animation.SubStateMachine')
        inner = deref(data, states['Combo']['_stateMachine'])
        self.assertIn('Hit', [deref(data, s)['name'] for s in inner['_states']])
        loco = states['Locomotion']
        self.assertEqual((loco['speedMultiplier'], loco['speedMultiplierEnabled']), ('Speed', True))
        blend = deref(data, loco['motion'])
        self.assertEqual(blend['__type__'], 'cc.animation.AnimationBlend1D')
        items = [deref(data, i) for i in blend['_items']]
        self.assertEqual([i['threshold'] for i in items], [0, 1])                        # sắp theo ngưỡng
        self.assertEqual(deref(data, items[0]['motion'])['clip']['__uuid__'], anim.clip_uuid(G_CLIP))
        self.assertEqual(deref(data, blend['param'])['variable'], 'Speed')
        trs = [deref(data, t) for t in sm['_transitions']]
        pairs = [(deref(data, t['from'])['name'], deref(data, t['to'])['name'], t['__type__'].split('.')[-1])
                 for t in trs]
        # entry có điều kiện xếp trước default; transition mute / param thiếu bị bỏ.
        # Air -> Exit ở state machine gốc: Unity quay lại Entry (Air nếu !Grounded, không thì Locomotion); Exit gốc của
        # Cocos không đi tiếp nên transition được nối thẳng tới các đích của Entry, cùng thứ tự.
        self.assertEqual(pairs, [('Entry', 'Air', 'Transition'), ('Entry', 'Locomotion', 'Transition'),
                                 ('Locomotion', 'Air', 'AnimationTransition'), ('Air', 'Air', 'AnimationTransition'),
                                 ('Air', 'Locomotion', 'AnimationTransition'),
                                 ('Combo', 'Locomotion', 'Transition'), ('Any', 'Air', 'AnimationTransition')])
        self.assertNotIn('Exit', [deref(data, t['to'])['name'] for t in trs])
        jump = trs[2]
        kinds = [deref(data, c)['__type__'].split('.')[-1] for c in jump['conditions']]
        self.assertEqual(kinds, ['TriggerCondition', 'BinaryCondition'])
        binary = deref(data, jump['conditions'][1])
        self.assertEqual((binary['operator'], binary['rhs']), (4, 1.0))
        self.assertEqual(deref(data, binary['lhsBinding']), {'__type__': 'cc.animation.TCVariableBinding',
                                                             'type': 3, 'variableName': 'Level'})
        self.assertEqual(tally.counts.get('ghi chú: transition bị mute (Unity bỏ qua)'), 1)
        self.assertEqual(tally.counts.get('bỏ: transition có điều kiện dùng parameter không khai báo'), 1)

    def pairs(self, data, sm):
        out = []
        for t in sm['_transitions']:
            t = deref(data, t)
            conds = []
            for c in t['conditions']:
                c = deref(data, c)
                if c['__type__'].endswith('UnaryCondition'):
                    conds.append(('!' if c['operator'] else '') + deref(data, c['operand'])['variable'])
                else:
                    conds.append(c['__type__'].split('.')[-1])
            out.append((deref(data, t['from'])['name'], deref(data, t['to'])['name'], conds))
        return out

    def variant(self, name, *edits):
        with open(self.unity('Nested.controller'), encoding='utf-8') as fh:
            text = fh.read()
        for old, new in edits:
            self.assertIn(old, text)
            text = text.replace(old, new)
        with open(self.unity(name), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(text)
        return self.graph(name)

    def test_root_exit_goes_back_to_entry(self):
        # Exit của state machine gốc: Cocos 3.8.8 không có transition ra từ Exit gốc (state-machine-eval bỏ đường
        # đi dở, layer kẹt ở state nguồn); Unity quay lại Entry. Transition IsExit phải được nối tới đích của Entry.
        data, tally = self.graph('Nested.controller')
        base = deref(data, deref(data, data[0]['_layers'][0])['_stateMachine'])
        trs = [deref(data, t) for t in base['_transitions']]
        back = [t for t in trs if deref(data, t['from'])['name'] == 'Air']
        self.assertEqual([(deref(data, t['to'])['name'], [deref(data, c)['__type__'] for c in t['conditions']])
                          for t in back],
                         [('Air', ['cc.animation.UnaryCondition']), ('Locomotion', [])])
        self.assertEqual(deref(data, back[0]['conditions'][0])['operator'], 1)          # !Grounded như entry
        for t in back:                                                                    # cùng exit time / duration
            self.assertEqual((t['exitConditionEnabled'], t['_exitCondition'], t['duration']), (True, 1.0, 0.25))
        self.assertNotEqual(back[0]['conditions'][0]['__id__'], trs[0]['conditions'][0]['__id__'])   # object riêng
        self.assertTrue(any(k.startswith('ghi chú: transition tới Exit của state machine gốc') for k in tally.counts))
        self.assertTrue(any('quay về chính state nguồn' in k for k in tally.counts))
        # Exit trong sub-state machine giữ nguyên (Cocos đi tiếp theo transition ra từ node Combo của cha)
        combo = next(deref(data, s) for s in base['_states'] if deref(data, s)['name'] == 'Combo')
        inner = deref(data, combo['_stateMachine'])
        self.assertIn(('Hit', 'Exit', []), self.pairs(data, inner))

    def test_sub_state_machine_exit_without_outgoing(self):
        # Combo ra Exit nhưng cha không có transition ra từ Combo: Unity vào lại Entry của cha
        data, tally = self.variant('NoOut.controller', (
            '  m_StateMachineTransitions:\n  - first: {fileID: 1107000000000000030}\n    second:\n'
            '    - {fileID: 1109000000000000002}\n', '  m_StateMachineTransitions: {}\n'))
        base = deref(data, deref(data, data[0]['_layers'][0])['_stateMachine'])
        pairs = self.pairs(data, base)
        self.assertIn(('Combo', 'Air', ['!Grounded']), pairs)
        self.assertIn(('Combo', 'Locomotion', []), pairs)
        self.assertLess(pairs.index(('Combo', 'Air', ['!Grounded'])), pairs.index(('Combo', 'Locomotion', [])))
        self.assertTrue(any(k.startswith('ghi chú: sub-state machine ra Exit') for k in tally.counts))
        # gốc không có default state và entry transition: không nối được, phải báo (không âm thầm kẹt ở Exit)
        data, tally = self.variant('NoDefault.controller', (
            '  m_EntryTransitions:\n  - {fileID: 1109000000000000001}\n', '  m_EntryTransitions: []\n'), (
            '  m_DefaultState: {fileID: 1102000000000000011}\n', '  m_DefaultState: {fileID: 0}\n'))
        base = deref(data, deref(data, data[0]['_layers'][0])['_stateMachine'])
        self.assertNotIn('Exit', [p[1] for p in self.pairs(data, base)])
        self.assertTrue(any(k.startswith('bỏ: transition tới Exit của state machine gốc') for k in tally.counts))

    def test_corrupt_values_no_traceback(self):
        # giá trị YAML sai kiểu (file hỏng): không traceback, chỉ bỏ phần hỏng
        for i, bad in enumerate(('-1', '{x: 1}')):
            name = f'Bad{i}.controller'
            data, tally = self.variant(name, ('  m_ChildStates:\n  - serializedVersion: 1\n'
                                              '    m_State: {fileID: 1102000000000000011}\n'
                                              '    m_Position: {x: 0, y: 0, z: 0}\n'
                                              '  - serializedVersion: 1\n'
                                              '    m_State: {fileID: 1102000000000000012}\n'
                                              '    m_Position: {x: 0, y: 0, z: 0}\n', f'  m_ChildStates: {bad}\n'))
            self.assertEqual(data[0]['__type__'], 'cc.animation.AnimationGraph')
            code, _, err = quiet(animgraph.main, self.unity(name), '--out', os.path.join(self.tmp, 'x.animgraph'),
                                 '--dry-run')
            self.assertIn(code, (0, 1), err)
            self.assertNotIn('Traceback', err)

    def test_state_machine_transition_map_formats(self):
        ref = {'fileID': '5'}
        self.assertEqual(animgraph._pairs([{'first': ref, 'second': [ref]}]), [(ref, [ref])])
        self.assertEqual(animgraph._pairs({'data': {'first': ref, 'second': None}}), [(ref, None)])   # Unity 5
        self.assertEqual(animgraph._pairs(None), [])

    def test_clip_lookup_and_cli(self):
        root = self.cocos_project()
        out_dir = os.path.join(root, 'assets', 'Anim')
        self.assertEqual(quiet(anim.main, self.src, '--out', out_dir)[0], 0)
        graph_path = os.path.join(out_dir, 'Simple.animgraph')
        code, stdout, err = quiet(animgraph.main, self.unity('Simple.controller'), '--out', graph_path)
        self.assertEqual(code, 0, err)
        self.assertNotIn('chưa có trong --clips', err)                                # clip tìm thấy trong assets/
        first = open(graph_path, 'rb').read()
        meta = json.load(open(graph_path + '.meta', encoding='utf-8'))
        self.assertEqual(meta['uuid'], ids.stable_uuid('u2c-animgraph', G_SIMPLE))
        self.assertEqual(meta['importer'], 'animation-graph')
        code, stdout, _ = quiet(animgraph.main, self.unity('Simple.controller'), '--out', graph_path)
        self.assertEqual(open(graph_path, 'rb').read(), first)
        self.assertIn('[không đổi]', stdout)
        # clip chưa chuyển: vẫn trỏ uuid ổn định nhưng ghi Tally
        os.remove(os.path.join(out_dir, 'UiClip.anim.meta'))
        os.remove(os.path.join(out_dir, 'UiClip.anim'))
        code, _, err = quiet(animgraph.main, self.unity('Simple.controller'), '--out', graph_path)
        self.assertEqual(code, 0)
        self.assertIn('chưa có trong --clips', err)
        self.assertEqual(quiet(animgraph.main, self.unity('Clip.anim'), '--out', graph_path)[0], 2)
        self.assertEqual(quiet(animgraph.main, os.path.join(self.tmp, 'x.controller'), '--out', graph_path)[0], 2)

    def test_model_clip_by_name(self):
        # state trỏ clip trong FBX: tên clip theo .meta Unity, uuid theo sub-asset gltf-animation của Cocos
        fbx = self.unity('Hero.fbx')
        open(fbx, 'wb').write(b'Kaydara FBX Binary')
        with open(fbx + '.meta', 'w', encoding='utf-8', newline='\n') as fh:
            fh.write('fileFormatVersion: 2\nguid: c0000000000000000000000000000001\nModelImporter:\n'
                     '  internalIDToNameTable:\n  - first:\n      74: 555\n    second: Run\n'
                     '  - first:\n      74: 666\n    second: Idle\n')
        with open(self.unity('Simple.controller'), encoding='utf-8') as fh:
            text = fh.read()
        text = text.replace('{fileID: 7400000, guid: a0000000000000000000000000000002, type: 2}',
                            '{fileID: 555, guid: c0000000000000000000000000000001, type: 3}')
        with open(self.unity('Model.controller'), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(text)
        models = os.path.join(self.tmp, 'models')
        os.makedirs(models)
        sub = 'e0000000-0000-4000-a000-000000000001@7a1b2'
        with open(os.path.join(models, 'Hero.fbx.meta'), 'w', encoding='utf-8') as fh:
            json.dump({'uuid': 'e0000000-0000-4000-a000-000000000001', 'importer': 'fbx', 'subMetas': {
                '7a1b2': {'importer': 'gltf-animation', 'name': 'Run.animation', 'uuid': sub},
                '7a1b3': {'importer': 'gltf-animation', 'name': 'Idle.animation', 'uuid': sub[:-1] + '3'}}}, fh)
        data, tally = self.graph('Model.controller', [models])
        uuids = [o['clip']['__uuid__'] for o in data if o['__type__'] == 'cc.animation.ClipMotion']
        self.assertIn(sub, uuids)
        data, tally = self.graph('Model.controller')                  # không có --clips: bỏ và báo
        self.assertTrue(any('clip nằm trong model' in k for k in tally.counts))


class TestSmoke(unittest.TestCase):
    """Chạy trên dữ liệu thật (chỉ đọc), skip khi không đặt biến môi trường:
    U2C_SMOKE_ANIM_DIR = thư mục có .anim Unity; U2C_SMOKE_CONTROLLER = một file .controller."""

    def test_real_clips(self):
        src = os.environ.get('U2C_SMOKE_ANIM_DIR')
        if not src:
            self.skipTest('đặt U2C_SMOKE_ANIM_DIR để chạy')
        tally = cli.Tally()
        ctx = anim.Context(tally=tally)
        done = 0
        for path in anim.collect_inputs([src], tally):
            res = anim.convert_clip(path, ctx)
            json.dumps(res.data, allow_nan=False)
            done += 1 if (res.tracks or res.events) else 0
        self.assertGreater(done, 0)

    def test_real_controller(self):
        src = os.environ.get('U2C_SMOKE_CONTROLLER')
        if not src:
            self.skipTest('đặt U2C_SMOKE_CONTROLLER để chạy')
        _, data = animgraph.convert_controller(src)
        self.assertEqual(data[0]['__type__'], 'cc.animation.AnimationGraph')
        json.dumps(data, allow_nan=False)


if __name__ == '__main__':
    unittest.main()
