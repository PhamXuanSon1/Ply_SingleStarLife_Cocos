"""Euler angles across the two engines, with the scene's X mirror applied.

Unity:  Quaternion.Euler(x, y, z) = Ry * Rx * Rz   (applies Z, then X, then Y)
Cocos:  Quat.fromEuler(x, y, z)   = Ry * Rz * Rx   (engine/cocos/core/math/quat.ts)
The two agree only while z == 0, so a script field holding Unity euler angles is
converted through a quaternion: build Unity's rotation, mirror it the same way the
scene's node rotations are mirrored, and read it back with Cocos' own toEuler.
"""
import math


def _axis(ax, deg):
    h = math.radians(deg) / 2.0
    s, c = math.sin(h), math.cos(h)
    return {"x": (s, 0.0, 0.0, c), "y": (0.0, s, 0.0, c), "z": (0.0, 0.0, s, c)}[ax]


def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def unity_euler_to_quat(x, y, z):
    return qmul(qmul(_axis("y", y), _axis("x", x)), _axis("z", z))


def cocos_from_euler(x, y, z):
    """Port of Quat.fromEuler, for checking round trips."""
    hx, hy, hz = math.radians(x) / 2, math.radians(y) / 2, math.radians(z) / 2
    sx, cx, sy, cy, sz, cz = math.sin(hx), math.cos(hx), math.sin(hy), math.cos(hy), math.sin(hz), math.cos(hz)
    return (sx * cy * cz + cx * sy * sz,
            cx * sy * cz + sx * cy * sz,
            cx * cy * sz - sx * sy * cz,
            cx * cy * cz - sx * sy * sz)


def cocos_to_euler(q):
    """Port of Quat.toEuler (bank, heading, attitude) -> (x, y, z) degrees."""
    x, y, z, w = q
    test = x * y + z * w
    if test > 0.499999:
        return (0.0, math.degrees(2 * math.atan2(x, w)), 90.0)
    if test < -0.499999:
        return (0.0, -math.degrees(2 * math.atan2(x, w)), -90.0)
    sqx, sqy, sqz = x * x, y * y, z * z
    bank = math.degrees(math.atan2(2 * x * w - 2 * y * z, 1 - 2 * sqx - 2 * sqz))
    heading = math.degrees(math.atan2(2 * y * w - 2 * x * z, 1 - 2 * sqy - 2 * sqz))
    attitude = math.degrees(math.asin(max(-1.0, min(1.0, 2 * test))))
    return (bank, heading, attitude)


def mirror_quat_x(q):
    """Reflection through the YZ plane, as applied to every node rotation."""
    return (q[0], -q[1], -q[2], q[3])


def unity_euler_to_cocos(e, mirror_x=True):
    q = unity_euler_to_quat(e[0], e[1], e[2])
    if mirror_x:
        q = mirror_quat_x(q)
    out = cocos_to_euler(q)
    return tuple(0.0 if abs(v) < 1e-9 else round(v, 6) for v in out)


def same_rotation(a, b, eps=1e-6):
    return abs(sum(i * j for i, j in zip(a, b))) > 1 - eps


# ---- Thêm cho bộ tool chung (phần trên giữ nguyên bản gốc: 500 round-trip đã kiểm).

def qconj(q):
    return (-q[0], -q[1], -q[2], q[3])


def qnormalize(q):
    n = math.sqrt(sum(c * c for c in q))
    if n < 1e-12:
        return (0.0, 0.0, 0.0, 1.0)
    return tuple(c / n for c in q)


def qrot(q, v):
    """Quay vector v (x, y, z) bằng quaternion q (x, y, z, w)."""
    r = qmul(qmul(q, (v[0], v[1], v[2], 0.0)), qconj(q))
    return (r[0], r[1], r[2])


def quat_to_unity_euler(q):
    """Quaternion -> góc Euler kiểu Unity (Transform.eulerAngles, thứ tự ZXY: q = qY*qX*qZ), độ.

    Không dùng m_LocalEulerAnglesHint (docs/06 §5.1). Gimbal (x = ±90) thì đặt z = 0.
    """
    x, y, z, w = qnormalize(q)
    sx = max(-1.0, min(1.0, 2.0 * (w * x - y * z)))
    ex = math.degrees(math.asin(sx))
    if abs(sx) > 0.9999995:
        ey = math.degrees(math.atan2(2.0 * (w * y - x * z), 1.0 - 2.0 * (y * y + z * z)))
        ez = 0.0
    else:
        ey = math.degrees(math.atan2(2.0 * (w * y + x * z), 1.0 - 2.0 * (x * x + y * y)))
        ez = math.degrees(math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (x * x + z * z)))
    return (ex, ey, ez)


def compose_trs(parent, local):
    """TRS world của con: pos = P.pos + P.rot·(P.scale ⊙ local.pos), rot = P.rot × local.rot,
    scale = P.scale ⊙ local.scale (docs/06 §11.1). Mỗi TRS là (pos, quat, scale).

    Scale world là tích từng thành phần: sai (mất shear) khi cha scale không đều và con có xoay,
    xem `lossy_scale`.
    """
    pp, pq, ps = parent
    lp, lq, ls = local
    d = qrot(pq, (ps[0] * lp[0], ps[1] * lp[1], ps[2] * lp[2]))
    return ((pp[0] + d[0], pp[1] + d[1], pp[2] + d[2]),
            qmul(pq, lq),
            (ps[0] * ls[0], ps[1] * ls[1], ps[2] * ls[2]))


def lossy_scale(parent_scale, local_rot, eps=1e-6):
    """True khi TRS world tính theo compose_trs không ghép lại được ma trận thật: cha scale không đều và con có
    xoay. So sánh có dấu: cha lật gương trên một/hai trục (vd (-1, 1, 1)) cũng là không đều (S·R ≠ R·S nên
    rotation × scale từng thành phần sai hướng); (-2, -2, -2) là đều (-2·I giao hoán với mọi phép xoay)."""
    sx, sy, sz = (float(v) for v in parent_scale)
    m = max(1.0, abs(sx), abs(sy), abs(sz))
    uniform = abs(sx - sy) <= eps * m and abs(sy - sz) <= eps * m
    rotated = not same_rotation(qnormalize(local_rot), (0.0, 0.0, 0.0, 1.0), 1e-9)
    return (not uniform) and rotated
