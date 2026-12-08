"""Quaternion/Euler theo đúng engine Cocos 3.8 (cocos/core/math/quat.ts), không phụ thuộc core/.

Cocos: Quat.fromEuler(x, y, z) quay quanh X, rồi Z, rồi Y (q = qY·qZ·qX), góc theo độ.
Unity dùng thứ tự khác (Z, X, Y), nên KHÔNG chép thẳng góc Euler Unity sang Cocos khi z != 0
(xem docs/06 §5.4); việc đổi hệ trục nằm ở core/, module này chỉ là phép tính phía Cocos.
"""
import math

_HALF_TO_RAD = 0.5 * math.pi / 180.0


def _sign(v):
    return (v > 0) - (v < 0)  # Math.sign


def from_euler(x, y, z):
    """Port Quat.fromEuler: (x, y, z) độ -> (qx, qy, qz, qw)."""
    x *= _HALF_TO_RAD
    y *= _HALF_TO_RAD
    z *= _HALF_TO_RAD
    sx, cx = math.sin(x), math.cos(x)
    sy, cy = math.sin(y), math.cos(y)
    sz, cz = math.sin(z), math.cos(z)
    return (sx * cy * cz + cx * sy * sz,
            cx * sy * cz + sx * cy * sz,
            cx * cy * sz - sx * sy * cz,
            cx * cy * cz - sx * sy * sz)


def to_euler(q, outer_z=False):
    """Port Quat.toEuler: (qx, qy, qz, qw) -> (bank, heading, attitude) = (x, y, z) độ."""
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
    if outer_z:
        bank = -180 * _sign(bank + 1e-6) + bank
        heading = -180 * _sign(heading + 1e-6) + heading
        attitude = 180 * _sign(attitude + 1e-6) - attitude
    return (bank, heading, attitude)


def multiply(a, b):
    """a·b (áp b trước rồi a)."""
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def normalize(q):
    n = math.sqrt(sum(c * c for c in q))
    if n == 0:
        raise ValueError('quaternion có độ dài 0')
    return tuple(c / n for c in q)


def same_rotation(a, b, eps=1e-6):
    """True nếu hai quaternion (đã chuẩn hoá) biểu diễn cùng phép quay (q và -q như nhau)."""
    return abs(sum(i * j for i, j in zip(a, b))) > 1 - eps


def clean(values, ndigits=None, eps=1e-12):
    """Đưa -0.0 và số rất nhỏ về 0; làm tròn nếu cần (để file scene dễ đọc)."""
    out = []
    for v in values:
        if abs(v) < eps:
            v = 0.0
        elif ndigits is not None:
            v = round(v, ndigits)
        out.append(v + 0.0)
    return tuple(out)
