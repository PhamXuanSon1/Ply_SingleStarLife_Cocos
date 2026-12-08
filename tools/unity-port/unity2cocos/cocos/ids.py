"""Id ổn định cho asset Cocos: uuid theo seed, nén/giải nén uuid như Cocos 3.8, sub-asset id, fileId.

Không dùng uuid4/random: chạy lại tool phải ra đúng id cũ, nếu không scene/prefab mất tham chiếu
và override của nested prefab trỏ vào fileId không còn tồn tại.

- stable_uuid('u2c-anim', guid) giống hệt stable_uuid(seed) của pipeline scene cũ
  (md5 của "u2c-<loại>:<seed>"), nên chạy lại vẫn ra uuid cũ.
- compress_uuid(u, 5) = __type__ của script (23 ký tự); compress_uuid(u, 2) = _id node / fileId (22 ký tự).
"""
import hashlib
import re

from ..core.cli import UserError

BASE64_KEYS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'
BASE64_VALUES = {c: i for i, c in enumerate(BASE64_KEYS)}
HEX = '0123456789abcdef'

# sub-asset id cố định của importer Cocos 3.8
SUB_TEXTURE = '6c48a'            # image -> texture
SUB_SPRITE_FRAME = 'f9941'       # image -> sprite-frame
SUB_TEXTURE_CUBE = 'b47c0'       # image type "texture cube" -> erp-texture-cube

# reserved: số ký tự hex giữ nguyên ở đầu (EditorExtends.UuidUtils.compressUuid)
RESERVED_CLASS_ID = 5            # __type__ của script: 5 hex + 18 base64 = 23 ký tự
RESERVED_SHORT_ID = 2            # _id node, fileId prefab: 2 hex + 20 base64 = 22 ký tự

_UUID_RE = re.compile(r'^[0-9a-fA-F]{8}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{12}$')


def is_uuid(s):
    """True nếu `s` là uuid 32 hex (có hoặc không có gạch nối)."""
    return isinstance(s, str) and bool(_UUID_RE.match(s))


def format_uuid(hex32):
    h = hex32.lower()
    return f'{h[0:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:32]}'


def stable_uuid(*parts):
    """uuid dạng v4 suy ra từ md5 của các phần nối bằng ':' (cùng đầu vào -> cùng uuid).

    stable_uuid('u2c-material', seed) == gen_materials.stable_uuid(seed) của pipeline cũ.
    """
    if not parts:
        raise ValueError('stable_uuid cần ít nhất một seed')
    seed = ':'.join(str(p) for p in parts)
    h = hashlib.md5(seed.encode('utf-8')).hexdigest()
    return h[0:8] + '-' + h[8:12] + '-4' + h[13:16] + '-a' + h[17:20] + '-' + h[20:32]


def compress_uuid(u, reserved=RESERVED_CLASS_ID):
    """Port EditorExtends.UuidUtils.compressUuid: `reserved` hex đầu giữ nguyên, phần còn lại base64 theo nhóm 12 bit."""
    if not is_uuid(u):
        raise UserError(f'không phải uuid: {u!r}')
    if reserved not in (RESERVED_CLASS_ID, RESERVED_SHORT_ID):
        raise ValueError(f'reserved phải là 5 hoặc 2, nhận {reserved}')
    h = u.replace('-', '').lower()
    out = [h[:reserved]]
    for i in range(reserved, 32, 3):
        n = int(h[i:i + 3], 16)
        out.append(BASE64_KEYS[n >> 6])
        out.append(BASE64_KEYS[n & 0x3F])
    return ''.join(out)


def decompress_uuid(s):
    """Ngược của compress_uuid: chuỗi 23 ký tự (class id) hoặc 22 ký tự (_id/fileId) -> uuid có gạch nối.

    Giữ nguyên hậu tố "@sub" nếu có (giống decode-uuid.ts). Chuỗi đã là uuid thì trả về dạng chuẩn.
    """
    if not isinstance(s, str):
        raise UserError(f'không phải chuỗi id: {s!r}')
    base, sep, sub = s.partition('@')
    if is_uuid(base):
        return format_uuid(base.replace('-', '')) + sep + sub
    if len(base) == 23:
        reserved = RESERVED_CLASS_ID
    elif len(base) == 22:
        reserved = RESERVED_SHORT_ID
    else:
        raise UserError(f'id nén phải dài 22 hoặc 23 ký tự: {s!r}')
    head, body = base[:reserved], base[reserved:]
    if any(c not in HEX for c in head.lower()) or any(c not in BASE64_VALUES for c in body):
        raise UserError(f'id nén có ký tự không hợp lệ: {s!r}')
    out = [head.lower()]
    for i in range(0, len(body), 2):
        n = (BASE64_VALUES[body[i]] << 6) | BASE64_VALUES[body[i + 1]]
        out.append(f'{n:03x}')
    return format_uuid(''.join(out)) + sep + sub


def class_id(script_uuid):
    """__type__ của component script (uuid trong file .ts.meta)."""
    return compress_uuid(script_uuid, RESERVED_CLASS_ID)


def is_class_id(s):
    """True nếu `s` có dạng class id nén của script (23 ký tự, 5 hex đầu)."""
    return (isinstance(s, str) and len(s) == 23 and all(c in HEX for c in s[:5])
            and all(c in BASE64_VALUES for c in s[5:]))


def short_id(*parts):
    """Id 22 ký tự ổn định (dạng _id node / fileId Cocos sinh) từ các seed."""
    return compress_uuid(stable_uuid('u2c-id', *parts), RESERVED_SHORT_ID)


# ---- sub-asset ----------------------------------------------------------------
def sub_uuid(u, sub_id):
    """'<uuid>@<sub>'."""
    if not is_uuid(u):
        raise UserError(f'không phải uuid: {u!r}')
    if not sub_id or '@' in sub_id:
        raise UserError(f'sub-asset id không hợp lệ: {sub_id!r}')
    return f'{u}@{sub_id}'


def texture_uuid(u):
    return sub_uuid(u, SUB_TEXTURE)


def sprite_frame_uuid(u):
    return sub_uuid(u, SUB_SPRITE_FRAME)


def texture_cube_uuid(u):
    return sub_uuid(u, SUB_TEXTURE_CUBE)


def split_sub(u):
    """'<uuid>@<sub>' -> (uuid, sub hoặc None)."""
    base, sep, sub = u.partition('@')
    return base, (sub if sep else None)


# ---- fileId cho node/component trong prefab --------------------------------------
def node_file_id(owner, node_path, ordinal=0):
    """fileId ổn định của node trong prefab `owner` (uuid hoặc đường dẫn asset).

    `node_path` là đường dẫn tên từ root prefab; `ordinal` phân biệt các node anh em trùng tên.
    Giữ nguyên khi chạy lại nên override của nested prefab (localID) không bị gãy.
    """
    return short_id(owner, 'node', node_path, ordinal)


def comp_file_id(owner, node_path, comp_type, ordinal=0):
    """fileId ổn định của component `comp_type` thứ `ordinal` trên node `node_path`."""
    return short_id(owner, 'comp', node_path, comp_type, ordinal)


class IdGen:
    """Sinh id ổn định trong một tài liệu: cùng khoá + cùng thứ tự gọi -> cùng id; khoá trùng tự đánh số."""

    def __init__(self, owner):
        self.owner = str(owner)
        self.used = {}
        self.ids = set()

    def make(self, *key):
        k = tuple(str(x) for x in key)
        n = self.used.get(k, 0)
        self.used[k] = n + 1
        value = short_id(self.owner, *k, n)
        while value in self.ids:  # md5 trùng 120 bit: gần như không xảy ra, vẫn chặn cho chắc
            n += 1
            value = short_id(self.owner, *k, n)
        self.ids.add(value)
        return value

    def node(self, node_path):
        return self.make('node', node_path)

    def comp(self, node_path, comp_type):
        return self.make('comp', node_path, comp_type)
