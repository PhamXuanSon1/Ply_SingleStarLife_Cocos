"""Quy đổi trục Unity (tay trái) -> Cocos (tay phải) theo docs/06 §5.4, quy ước **lật X** (duy nhất được hỗ trợ).

| Unity                         | Cocos (lật X)                                        |
|-------------------------------|------------------------------------------------------|
| vị trí / vector (x, y, z)     | (-x, y, z)                                           |
| quaternion (x, y, z, w)       | (x, -y, -z, w)                                       |
| Euler (x, y, z)               | qua quaternion rồi Quat.toEuler của Cocos (rotmath)  |
| scale                         | giữ nguyên                                           |
| Camera, Light                 | thêm node con xoay (0, 180, 0) mang component        |
| transform.forward / right     | -node.forward / -node.right                          |
| transform.up                  | node.up                                              |
| quay θ quanh trục v           | quay -θ quanh v' (v' = vector(v))                    |

Lối tắt Euler (x, -y, -z) chỉ đúng khi Euler Unity có x = 0 hoặc z = 0 (§5.4), nên `euler` luôn đi qua
quaternion. Quy ước lật Z chưa hỗ trợ: truyền mirror='z' -> UserError.
"""
from . import cli
from . import rotmath

MIRROR_AXES = ('x',)
DEFAULT_MIRROR = 'x'

# Node con của camera/đèn khi lật X: xoay 180° quanh Y.
CHILD_ROTATION = (0.0, 1.0, 0.0, 0.0)
CHILD_EULER = (0.0, 180.0, 0.0)
NEEDS_FLIP_CHILD = {20: 'Camera', 108: 'Light'}     # classID Unity -> tên


def check_mirror(mirror=DEFAULT_MIRROR):
    """Chuẩn hoá tên trục lật; chỉ 'x' được hỗ trợ, còn lại -> UserError."""
    m = str(mirror or DEFAULT_MIRROR).strip().lower()
    if m in MIRROR_AXES:
        return m
    if m == 'z':
        raise cli.UserError('quy ước lật trục Z chưa hỗ trợ; bộ tool chỉ dùng lật X (docs/06 §5.4)')
    raise cli.UserError(f'trục lật "{mirror}" không hợp lệ; chỉ hỗ trợ "x"')


def position(p, mirror=DEFAULT_MIRROR):
    """Vị trí Unity -> Cocos: (-x, y, z)."""
    check_mirror(mirror)
    return (-p[0], p[1], p[2])


def vector(v, mirror=DEFAULT_MIRROR):
    """Vector hướng / trục quay Unity -> Cocos: (-x, y, z)."""
    return position(v, mirror)


def quaternion(q, mirror=DEFAULT_MIRROR):
    """Quaternion Unity (x, y, z, w) -> Cocos (x, -y, -z, w)."""
    check_mirror(mirror)
    return rotmath.mirror_quat_x(tuple(q))


def euler(e, mirror=DEFAULT_MIRROR):
    """Euler Unity (độ, thứ tự ZXY) -> Euler Cocos (độ, Quat.toEuler), luôn qua quaternion."""
    check_mirror(mirror)
    return rotmath.unity_euler_to_cocos(tuple(e), mirror_x=True)


def euler_to_quaternion(e, mirror=DEFAULT_MIRROR):
    """Euler Unity -> quaternion Cocos."""
    return quaternion(rotmath.unity_euler_to_quat(e[0], e[1], e[2]), mirror)


def scale(s, mirror=DEFAULT_MIRROR):
    """Scale giữ nguyên."""
    check_mirror(mirror)
    return (s[0], s[1], s[2])


def trs(pos, rot, scl, mirror=DEFAULT_MIRROR):
    """(vị trí, quaternion, scale) local Unity -> Cocos."""
    return position(pos, mirror), quaternion(rot, mirror), scale(scl, mirror)


def needs_flip_child(class_id, mirror=DEFAULT_MIRROR):
    """True khi component (Camera 20, Light 108) phải nằm trên node con xoay (0, 180, 0)."""
    check_mirror(mirror)
    return int(class_id) in NEEDS_FLIP_CHILD


def camera_light_rotation(q, mirror=DEFAULT_MIRROR):
    """Quaternion Cocos của camera/đèn khi gộp node con (0,180,0) vào chính node: quaternion(q) × Ry(180)."""
    return rotmath.qmul(quaternion(q, mirror), CHILD_ROTATION)


def angle_axis(angle, axis, mirror=DEFAULT_MIRROR):
    """Quay `angle` độ quanh `axis` (Rotate/AngleAxis của Unity) -> (-angle, vector(axis))."""
    return -angle, vector(axis, mirror)


def forward(q_cocos):
    """Hướng Unity transform.forward biểu diễn trong Cocos từ quaternion Cocos đã quy đổi: -node.forward = +Z local."""
    return rotmath.qrot(q_cocos, (0.0, 0.0, 1.0))
