"""Curve của AnimationClip Unity: đọc keyframe, tính giá trị đúng như Unity, bake xoay thành keyframe quaternion.

Một kênh Unity là một AnimationCurve: mỗi key có time, value, inSlope, outSlope, weightedMode, inWeight, outWeight.
Unity tính giá trị trên đoạn [k0, k1] như sau:
- outSlope(k0) hoặc inSlope(k1) là ±Infinity: đoạn bậc thang, giữ value(k0) tới đúng time(k1).
- không weighted: Hermite, slope theo đơn vị/giây (cùng nghĩa với tangent CUBIC của cc.RealCurve);
- weighted (weightedMode In 1, Out 2, Both 3): Bézier bậc 3 theo thời gian, điểm điều khiển
  (t0 + w0·dt, v0 + w0·dt·m0) và (t1 − w1·dt, v1 − w1·dt·m1); phía không weighted dùng w = 1/3.
Ngoài khoảng key: kẹp (Mecanim kẹp curve trong clip; m_Pre/PostInfinity chỉ có tác dụng với clip legacy).

Quaternion (m_RotationCurves) được Unity nội suy Hermite từng thành phần rồi chuẩn hoá; Euler (m_EulerCurves)
nội suy từng kênh góc rồi dựng quaternion theo m_RotationOrder. cc.QuatCurve chỉ có SLERP/CONSTANT, nên
`bake_rotation` lấy mẫu đúng công thức Unity tại mọi thời điểm key rồi chia đôi đoạn cho tới khi SLERP giữa hai
mẫu lệch không quá `tol` độ so với giá trị Unity.
"""
import math

from ..core import rotmath
from ..core import unity_yaml as uy

WEIGHT_IN, WEIGHT_OUT = 1, 2          # bit của weightedMode Unity (= TangentWeightMode LEFT/RIGHT của Cocos)
ONE_THIRD = 1.0 / 3.0
BOOL_EPS = 0.001                       # Unity đổi float -> bool: khác 0 (|v| > 0.001) là true
MAX_DEPTH = 10                         # bake: chia đôi tối đa 2^10 lần mỗi đoạn key
STEP_EPS = 1e-5                        # bake: khoảng trước bước nhảy (s)
CHECK_POINTS = tuple(i / 8.0 for i in range(1, 8))   # bake: vị trí (tỉ lệ đoạn) đo sai số SLERP với Unity
CHECK_MARGIN = 0.98                    # bake: điểm kiểm phải <= tol·0.98 để giữa hai điểm kiểm vẫn <= tol

# m_RotationOrder (RotationOrder của Unity) -> thứ tự áp dụng trục; 4 = ZXY mặc định (q = qY·qX·qZ)
ROTATION_ORDERS = {0: 'xyz', 1: 'xzy', 2: 'yzx', 3: 'yxz', 4: 'zxy', 5: 'zyx'}
DEFAULT_ORDER = 4


class Key:
    __slots__ = ('time', 'value', 'in_slope', 'out_slope', 'weighted', 'in_weight', 'out_weight')

    def __init__(self, time, value, in_slope=0.0, out_slope=0.0, weighted=0, in_weight=ONE_THIRD,
                 out_weight=ONE_THIRD):
        self.time = time
        self.value = value
        self.in_slope = in_slope
        self.out_slope = out_slope
        self.weighted = weighted
        self.in_weight = in_weight
        self.out_weight = out_weight

    def __repr__(self):
        return f'Key({self.time}, {self.value}, {self.in_slope}, {self.out_slope}, w={self.weighted})'


class Curve:
    """Một kênh float: list Key đã sắp theo thời gian, cùng m_PreInfinity/m_PostInfinity gốc."""
    __slots__ = ('keys', 'pre', 'post')

    def __init__(self, keys, pre=2, post=2):
        self.keys = sorted(keys, key=lambda k: k.time)
        self.pre = pre
        self.post = post

    def __len__(self):
        return len(self.keys)

    def times(self):
        return [k.time for k in self.keys]

    def evaluate(self, t, left=False):
        """Giá trị Unity tại t (kẹp ngoài khoảng key). left=True: giới hạn trái tại t (trước bước nhảy)."""
        keys = self.keys
        if not keys:
            return 0.0
        if t <= keys[0].time:
            return keys[0].value
        if t > keys[-1].time or (t == keys[-1].time and not left):
            return keys[-1].value
        lo, hi = 0, len(keys) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if keys[mid].time < t or (keys[mid].time == t and not left):
                lo = mid
            else:
                hi = mid
        return eval_segment(keys[lo], keys[hi], t, left)

    def is_zero(self, eps=1e-9):
        """True khi kênh luôn bằng 0 (mọi value và slope hữu hạn đều 0)."""
        for k in self.keys:
            if abs(k.value) > eps:
                return False
            for s in (k.in_slope, k.out_slope):
                if not math.isinf(s) and abs(s) > eps:
                    return False
        return True

    def has_nan(self):
        return any(math.isnan(v) for k in self.keys for v in (k.value, k.in_slope, k.out_slope))


def stepped(k0, k1):
    """Đoạn k0 -> k1 là bậc thang (Unity giữ value k0)."""
    return math.isinf(k0.out_slope) or math.isinf(k1.in_slope)


def eval_segment(k0, k1, t, left=False):
    """Giá trị Unity tại t trong đoạn [k0, k1]; left=True: giới hạn trái tại t (bậc thang chưa nhảy)."""
    dt = k1.time - k0.time
    if dt <= 0:
        return k1.value
    if stepped(k0, k1):
        return k0.value if (t < k1.time or left) else k1.value
    s = (t - k0.time) / dt
    m0, m1 = k0.out_slope, k1.in_slope
    if not (k0.weighted & WEIGHT_OUT or k1.weighted & WEIGHT_IN):
        s2 = s * s
        s3 = s2 * s
        return ((2 * s3 - 3 * s2 + 1) * k0.value + (s3 - 2 * s2 + s) * dt * m0
                + (-2 * s3 + 3 * s2) * k1.value + (s3 - s2) * dt * m1)
    w0 = min(max(k0.out_weight, 0.0), 1.0) if k0.weighted & WEIGHT_OUT else ONE_THIRD
    w1 = min(max(k1.in_weight, 0.0), 1.0) if k1.weighted & WEIGHT_IN else ONE_THIRD
    x1, x2 = w0, 1.0 - w1
    y0, y1 = k0.value, k0.value + w0 * dt * m0
    y2, y3 = k1.value - w1 * dt * m1, k1.value
    lo, hi = 0.0, 1.0
    for _ in range(50):            # x(u) đơn điệu khi 0 <= w <= 1: chia đôi
        u = (lo + hi) / 2
        iu = 1 - u
        x = 3 * iu * iu * u * x1 + 3 * iu * u * u * x2 + u * u * u
        if x < s:
            lo = u
        else:
            hi = u
    u = (lo + hi) / 2
    iu = 1 - u
    return iu * iu * iu * y0 + 3 * iu * iu * u * y1 + 3 * iu * u * u * y2 + u * u * u * y3


# ---------------------------------------------------------------- đọc YAML

def _component(value, comp):
    if comp is None:
        return value
    if isinstance(value, dict):
        return value.get(comp)
    return None


def read_keys(m_curve, comp=None):
    """m_Curve (list keyframe YAML) -> list Key của một thành phần (comp None: curve float).

    Nhận '-Infinity'/'Infinity' ở mọi trường (bậc thang). Thành phần thiếu -> 0.
    """
    keys = []
    for k in m_curve or []:
        if not isinstance(k, dict):
            continue
        keys.append(Key(uy.as_float(k.get('time'), 0.0),
                        uy.as_float(_component(k.get('value'), comp), 0.0),
                        uy.as_float(_component(k.get('inSlope'), comp), 0.0),
                        uy.as_float(_component(k.get('outSlope'), comp), 0.0),
                        uy.as_int(k.get('weightedMode'), 0),
                        uy.as_float(_component(k.get('inWeight'), comp), ONE_THIRD),
                        uy.as_float(_component(k.get('outWeight'), comp), ONE_THIRD)))
    return keys


def read_curve(curve_body, comp=None):
    """Khối `curve:` (AnimationCurve) -> Curve."""
    body = curve_body if isinstance(curve_body, dict) else {}
    return Curve(read_keys(body.get('m_Curve'), comp),
                 uy.as_int(body.get('m_PreInfinity'), 2), uy.as_int(body.get('m_PostInfinity'), 2))


def read_vector_curve(curve_body, comps):
    """Curve vector (m_PositionCurves, m_RotationCurves...) -> {thành phần: Curve}."""
    return {c: read_curve(curve_body, c) for c in comps}


def rotation_order(curve_body):
    body = curve_body if isinstance(curve_body, dict) else {}
    return uy.as_int(body.get('m_RotationOrder'), DEFAULT_ORDER)


# ---------------------------------------------------------------- xoay

_AXES = {'x': 0, 'y': 1, 'z': 2}


def _axis_quat(axis, deg):
    h = math.radians(deg) / 2.0
    q = [0.0, 0.0, 0.0, math.cos(h)]
    q[_AXES[axis]] = math.sin(h)
    return tuple(q)


def euler_quat(x, y, z, order=DEFAULT_ORDER):
    """Euler Unity (độ) -> quaternion Unity theo m_RotationOrder (4 = ZXY: Quaternion.Euler)."""
    if order == DEFAULT_ORDER:
        return rotmath.unity_euler_to_quat(x, y, z)
    seq = ROTATION_ORDERS.get(order)
    if seq is None:
        raise ValueError(f'm_RotationOrder không hợp lệ: {order}')
    angles = {'x': x, 'y': y, 'z': z}
    q = (0.0, 0.0, 0.0, 1.0)
    for axis in seq:                 # trục áp dụng trước nằm bên phải
        q = rotmath.qmul(_axis_quat(axis, angles[axis]), q)
    return q


def quat_angle(a, b):
    """Góc (độ) giữa hai quaternion đơn vị (bỏ dấu q / -q)."""
    d = abs(sum(i * j for i, j in zip(a, b)))
    return 2.0 * math.degrees(math.acos(min(1.0, d)))


def slerp(a, b, t):
    """Quat.slerp của Cocos (đi đường ngắn)."""
    d = sum(i * j for i, j in zip(a, b))
    if d < 0:
        b = tuple(-c for c in b)
        d = -d
    if 1.0 - d > 1e-6:
        omega = math.acos(min(1.0, d))
        s = math.sin(omega)
        wa, wb = math.sin((1 - t) * omega) / s, math.sin(t * omega) / s
    else:
        wa, wb = 1.0 - t, t
    return rotmath.qnormalize(tuple(wa * i + wb * j for i, j in zip(a, b)))


def union_times(curves, start=0.0, end=None):
    """Mọi thời điểm key của các kênh (đã sắp, bỏ trùng), kẹp trong [start, end]."""
    ts = set()
    for c in curves:
        if c is not None:
            ts.update(k.time for k in c.keys)
    out = sorted(t for t in ts if t >= start - 1e-9 and (end is None or t <= end + 1e-9))
    return out


def bake_rotation(sample, times, tol=0.1):
    """Bake xoay thành key quaternion cho cc.QuatCurve.

    sample(t, left=False) -> quaternion Cocos (đã đổi trục, đơn vị). `times`: thời điểm key gốc.
    Trả về list (time, quat, constant): constant=True nghĩa là giữ giá trị tới key sau (bậc thang).
    Mỗi đoạn được chia đôi (tối đa MAX_DEPTH lần) tới khi SLERP lệch <= tol·CHECK_MARGIN độ tại 7 điểm 1/8 ... 7/8
    của đoạn. Giữa hai điểm kiểm sai số không được đo, nên cận <= tol là thực nghiệm: biên 2% bù phần lệch thêm
    giữa các điểm kiểm (chỉ kiểm 1/4, 1/2, 3/4 như bản đầu thì vượt tol tới ~6%).
    """
    if not times:
        return []
    out = []

    def push(t, q, constant=False):
        if out:
            prev = out[-1][1]
            if sum(i * j for i, j in zip(prev, q)) < 0:      # cùng bán cầu với key trước cho dễ đọc
                q = tuple(-c for c in q)
        out.append((t, q, constant))

    limit = tol * CHECK_MARGIN

    def ok(t0, q0, t1, q1):
        for f in CHECK_POINTS:
            t = t0 + (t1 - t0) * f
            if quat_angle(slerp(q0, q1, f), sample(t)) > limit:
                return False
        return True

    def refine(t0, q0, t1, q1, depth):
        if depth >= MAX_DEPTH or ok(t0, q0, t1, q1):
            return
        tm = (t0 + t1) / 2.0
        qm = sample(tm)
        refine(t0, q0, tm, qm, depth + 1)
        push(tm, qm)
        refine(tm, qm, t1, q1, depth + 1)

    t0 = times[0]
    q0 = sample(t0)
    push(t0, q0)
    for t1 in times[1:]:
        if t1 - t0 <= 1e-9:
            continue
        q1_left = sample(t1, left=True)
        q1 = sample(t1)
        if quat_angle(q1_left, q1) <= tol:
            refine(t0, out[-1][1], t1, q1, 0)
        else:
            # bước nhảy tại t1 (tangent vô cực): đoạn trước giữ nguyên thì đánh dấu CONSTANT
            mid = sample((t0 + t1) / 2.0)
            if quat_angle(out[-1][1], mid) <= tol and quat_angle(out[-1][1], q1_left) <= tol:
                out[-1] = (out[-1][0], out[-1][1], True)
            else:
                te = max(t0 + (t1 - t0) / 2.0, t1 - STEP_EPS)
                refine(t0, out[-1][1], te, q1_left, 0)
                push(te, q1_left, True)
        push(t1, q1)
        t0 = t1
    return out


# ---------------------------------------------------------------- bool

def to_bool(v):
    return abs(v) > BOOL_EPS


def bool_keys(curve, subdivisions=32):
    """Kênh float của thuộc tính bool (m_IsActive, m_Enabled) -> [(time, bool)] đổi đúng lúc Unity đổi.

    Đoạn không bậc thang được dò `subdivisions` điểm, điểm đổi trạng thái tìm bằng chia đôi.
    """
    keys = curve.keys
    if not keys:
        return []
    out = [(keys[0].time, to_bool(keys[0].value))]

    def add(t, b):
        if out[-1][1] != b:
            if abs(out[-1][0] - t) < 1e-9:
                out[-1] = (t, b)
            else:
                out.append((t, b))

    for k0, k1 in zip(keys, keys[1:]):
        if k1.time - k0.time > 0 and not stepped(k0, k1):
            prev_t, prev_b = k0.time, to_bool(k0.value)
            for i in range(1, subdivisions):
                t = k0.time + (k1.time - k0.time) * i / subdivisions
                b = to_bool(eval_segment(k0, k1, t))
                if b != prev_b:
                    lo, hi = prev_t, t
                    for _ in range(40):
                        mid = (lo + hi) / 2
                        if to_bool(eval_segment(k0, k1, mid)) == prev_b:
                            lo = mid
                        else:
                            hi = mid
                    add(round(hi, 6), b)
                    prev_b = b
                prev_t = t
        add(k1.time, to_bool(k1.value))
    return out
