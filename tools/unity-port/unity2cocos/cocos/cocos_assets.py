"""Ghi asset Cocos Creator 3.8.8 không cần mở editor: file .meta và dựng mới .scene/.prefab.

- AssetDB(project): uuid của asset (đọc .meta có sẵn, không có thì uuid ổn định theo đường dẫn) và các
  hàm write_*_meta. Meta đã có thì GỘP: giữ uuid và mọi giá trị đã chỉnh trong editor (filter, wrap,
  border, packable...), chỉ thêm khoá còn thiếu. force=True mới ghi đè (vẫn giữ uuid).
- ScriptIndex: tên script <-> uuid <-> class id (__type__ trong scene).
- Doc: dựng scene/prefab mới (node, component UI, MeshRenderer...), id ổn định, không ngẫu nhiên.
- material_json(): nội dung file .mtl.

Giá trị "ver" khớp meta do Creator 3.8.8 sinh (đối chiếu với meta thật trong assets/ của base).
Sub-asset của model (mesh, material trong glb/fbx) do editor sinh khi import; tool chỉ ghi meta gốc.
"""
import collections
import os
import struct

from ..core.cli import UserError
from . import ids, jsonio
from .cc_scene import (LAYER_DEFAULT, LAYER_UI_2D, Scene, asset_ref, color, color01, quat_value, ref, size,  # noqa: F401
                       vec2, vec3, vec4)

SPRITE_FRAME = 'cc.SpriteFrame'
TEXTURE_2D = 'cc.Texture2D'
TTF_FONT = 'cc.TTFFont'
AUDIO_CLIP = 'cc.AudioClip'
PREFAB = 'cc.Prefab'
JSON_ASSET = 'cc.JsonAsset'
MATERIAL = 'cc.Material'
MESH = 'cc.Mesh'
EFFECT = 'cc.EffectAsset'
ANIMATION_CLIP = 'cc.AnimationClip'

# importer -> ver (Creator 3.8.8)
META_VER = {
    'directory': '1.2.0',
    'image': '1.0.27',
    'texture': '1.0.22',
    'sprite-frame': '1.0.12',
    'gltf': '2.3.14',
    'fbx': '2.3.14',
    'animation-clip': '2.0.4',
    'animation-graph': '1.2.0',
    'prefab': '1.1.50',
    'scene': '1.1.50',
    'material': '1.0.21',
    'physics-material': '1.0.1',
    'effect': '1.7.1',
    'audio-clip': '1.0.0',
    'json': '2.0.1',
    'typescript': '4.0.24',
    'ttf-font': '1.0.1',
}

IMAGE_TYPES = ('sprite-frame', 'texture')
WRAP_MODES = ('clamp-to-edge', 'repeat', 'mirrored-repeat')
FILTERS = ('linear', 'nearest')
MIP_FILTERS = ('none', 'linear', 'nearest')
TRIM_TYPES = ('none', 'auto', 'custom')

MetaWrite = collections.namedtuple('MetaWrite', 'uuid path action kept')
MetaWrite.__doc__ = """Kết quả ghi meta. action: created | updated | unchanged | overwritten; kept: khoá giữ giá trị cũ."""


def norm_rel(rel):
    """Đường dẫn tương đối trong assets/ dạng 'a/b.png' (nhận cả 'db://assets/a/b.png')."""
    if not isinstance(rel, str) or not rel.strip():
        raise UserError('đường dẫn asset rỗng')
    r = rel.replace('\\', '/').strip()
    if r.startswith('db://assets/'):
        r = r[len('db://assets/'):]
    if r.startswith('/') or (len(r) > 1 and r[1] == ':'):
        raise UserError(f'cần đường dẫn tương đối trong assets/, nhận: {rel}')
    parts = [p for p in r.split('/') if p not in ('', '.')]
    if not parts or '..' in parts:
        raise UserError(f'đường dẫn asset không hợp lệ: {rel}')
    return '/'.join(parts)


def merge_meta(old, new, _path=''):
    """Gộp meta mới vào meta cũ: giá trị cũ thắng, khoá chỉ có trong `new` được thêm.

    Trả về (merged, kept, added): kept = khoá mà giá trị cũ khác giá trị tool muốn ghi.
    """
    kept, added = [], []

    def walk(o, n, path):
        if isinstance(o, dict) and isinstance(n, dict):
            out = dict(o)
            for k, v in n.items():
                p = f'{path}.{k}' if path else k
                if k in o:
                    out[k] = walk(o[k], v, p)
                else:
                    out[k] = v
                    added.append(p)
            return out
        if o != n:
            kept.append(path)
        return o
    merged = walk(old, new, _path)
    return merged, kept, added


def is_inside(path, folder):
    """True nếu `path` nằm trong `folder` (khác ổ đĩa -> False, không văng như os.path.relpath)."""
    a = os.path.normcase(os.path.abspath(path))
    b = os.path.normcase(os.path.abspath(folder))
    try:
        return os.path.commonpath([a, b]) == b
    except ValueError:
        return False


def write_loose_meta(meta_path, meta, dry_run=False):
    """Ghi .meta cạnh file nằm ngoài dự án Cocos (chép vào dự án sau mà uuid không đổi). Trả về uuid thật.

    Có sẵn thì gộp như AssetDB.write_meta (giữ uuid và giá trị cũ, chỉ ghi khi có khoá mới, giữ Format cũ);
    chưa có thì tạo. Meta có sẵn không có uuid hợp lệ -> UserError.
    """
    if os.path.isfile(meta_path):
        old, fmt = jsonio.read(meta_path)
        if not isinstance(old, dict) or not ids.is_uuid(old.get('uuid', '')):
            raise UserError(f'{meta_path}: meta không có uuid hợp lệ')
        merged, _, added = merge_meta(old, meta)
        if added and not dry_run:
            jsonio.write(meta_path, merged, fmt)
        return old['uuid']
    if not dry_run:
        jsonio.write(meta_path, meta, jsonio.meta_format())
    return meta['uuid']


def image_info(path):
    """(width, height, has_alpha) của PNG/JPEG đọc từ header (stdlib). Định dạng khác -> UserError."""
    with open(path, 'rb') as f:
        head = f.read(32)
        if head[:8] == b'\x89PNG\r\n\x1a\n':
            w, h = struct.unpack('>II', head[16:24])
            color_type = head[25]
            if color_type in (4, 6):
                return w, h, True
            f.seek(8)
            while True:
                chunk = f.read(8)
                if len(chunk) < 8:
                    return w, h, False
                length, typ = struct.unpack('>I4s', chunk)
                if typ == b'tRNS':
                    return w, h, True
                if typ in (b'IDAT', b'IEND'):
                    return w, h, False
                f.seek(length + 4, 1)
        if head[:2] == b'\xff\xd8':
            f.seek(2)
            while True:
                b = f.read(1)
                while b and b != b'\xff':
                    b = f.read(1)
                while b == b'\xff':
                    b = f.read(1)
                if not b:
                    break
                marker = b[0]
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                    continue
                seg = f.read(2)
                if len(seg) < 2:
                    break
                length = struct.unpack('>H', seg)[0]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    data = f.read(5)
                    h, w = struct.unpack('>HH', data[1:5])
                    return w, h, False
                f.seek(length - 2, 1)
            raise UserError(f'không đọc được kích thước JPEG: {path}')
    raise UserError(f'chỉ đọc được kích thước PNG/JPEG, hãy truyền width/height: {path}')


MetaEntry = collections.namedtuple('MetaEntry', 'path importer')
MetaEntry.__doc__ = """Một uuid trong chỉ mục meta: path = file asset (tuyệt đối, dấu '/'), importer = importer của
asset hoặc sub-asset ('sprite-frame', 'gltf-mesh'...)."""


def index_metas(top, tally=None):
    """{uuid: MetaEntry} cho mọi .meta dưới `top`, gồm sub-asset trong subMetas (đệ quy, uuid dạng 'u@sub').

    Dùng cho kiểm tra tham chiếu (check validate): thư mục assets/ của dự án, hoặc thư mục asset nội bộ của
    Creator (db://internal). Meta không đọc được: có `tally` thì đếm vào tally, không thì UserError.
    """
    if not os.path.isdir(top):
        raise UserError(f'không thấy thư mục: {top}')
    out = {}

    def walk(subs, asset):
        for sub in (subs or {}).values():
            if not isinstance(sub, dict):
                continue
            if sub.get('uuid'):
                out[str(sub['uuid'])] = MetaEntry(asset, sub.get('importer') or '?')
            walk(sub.get('subMetas'), asset)

    for dirpath, dirnames, filenames in os.walk(top):
        dirnames.sort()
        for fn in sorted(filenames):
            if not fn.endswith('.meta'):
                continue
            path = os.path.join(dirpath, fn)
            asset = path[:-5].replace('\\', '/')
            try:
                data, _ = jsonio.read(path)
            except UserError as err:
                if tally is None:
                    raise
                tally.add('meta không đọc được', err)
                continue
            if not isinstance(data, dict) or not data.get('uuid'):
                if tally is None:
                    raise UserError(f'{path}: meta không có uuid')
                tally.add('meta không có uuid', path)
                continue
            out[str(data['uuid'])] = MetaEntry(asset, data.get('importer') or '?')
            walk(data.get('subMetas'), asset)
    return out


def _project_uuid(root):
    path = os.path.join(root, 'package.json')
    if not os.path.isfile(path):
        return ''
    data, _ = jsonio.read(path)
    return str(data.get('uuid') or '') if isinstance(data, dict) else ''


def find_project_root(start):
    """Đi lên từ `start` (file hoặc thư mục) tới thư mục có assets/ và package.json của Creator."""
    cur = os.path.abspath(start)
    if os.path.isfile(cur):
        cur = os.path.dirname(cur)
    while True:
        if os.path.isdir(os.path.join(cur, 'assets')) and os.path.isfile(os.path.join(cur, 'package.json')):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            raise UserError(f'không tìm thấy dự án Cocos (thư mục có assets/ và package.json) phía trên {start}')
        cur = parent


class AssetDB:
    """uuid và meta của asset trong một dự án Cocos (thư mục chứa assets/)."""

    def __init__(self, project_root, salt=None):
        root = os.path.abspath(project_root)
        assets = os.path.join(root, 'assets')
        if not os.path.isdir(assets):
            raise UserError(f'không thấy thư mục assets/ trong {root}')
        self.root = root
        self.assets = assets
        # muối uuid = uuid dự án (package.json): game khác nhau sinh uuid khác nhau cho cùng đường dẫn
        self.salt = _project_uuid(root) if salt is None else str(salt)
        self._scripts = None

    @classmethod
    def find(cls, start, salt=None):
        return cls(find_project_root(start), salt=salt)

    def abs(self, rel):
        return os.path.join(self.assets, *norm_rel(rel).split('/'))

    def rel(self, abs_path):
        try:
            r = os.path.relpath(os.path.abspath(abs_path), self.assets).replace('\\', '/')
        except ValueError:          # khác ổ đĩa (Windows)
            r = '..'
        if r.startswith('../') or r == '..':
            raise UserError(f'file không nằm trong assets/: {abs_path}')
        return r

    # ---- uuid -------------------------------------------------------------------
    def read_meta(self, rel):
        """Nội dung .meta (dict) hoặc None nếu chưa có. Meta hỏng -> UserError (không đoán uuid mới)."""
        path = self.abs(rel) + '.meta'
        if not os.path.isfile(path):
            return None
        data, _ = jsonio.read(path)
        if not isinstance(data, dict) or not ids.is_uuid(data.get('uuid', '')):
            raise UserError(f'{path}: meta không có uuid hợp lệ')
        return data

    def stable_uuid(self, rel):
        """uuid tool gán cho asset chưa có meta (cố định theo đường dẫn + uuid dự án)."""
        return ids.stable_uuid('u2c-asset', self.salt, norm_rel(rel))

    def uuid(self, rel):
        meta = self.read_meta(rel)
        return meta['uuid'] if meta else self.stable_uuid(rel)

    def uuid_index(self, tally=None):
        """{uuid: MetaEntry} của mọi asset và sub-asset trong assets/ (xem index_metas)."""
        return index_metas(self.assets, tally)

    def texture_uuid(self, rel):
        return ids.texture_uuid(self.uuid(rel))

    def sprite_frame_uuid(self, rel):
        return ids.sprite_frame_uuid(self.uuid(rel))

    # ---- ghi meta -----------------------------------------------------------------
    def write_meta(self, rel, meta, force=False):
        """Ghi meta cho asset `rel`; meta cũ thì gộp (giữ giá trị cũ) trừ khi force=True."""
        path = self.abs(rel) + '.meta'
        if os.path.isfile(path):
            old, fmt = jsonio.read(path)
            if not isinstance(old, dict):
                raise UserError(f'{path}: meta không phải object JSON')
            if force:
                data = dict(meta)
                data['uuid'] = old.get('uuid', meta['uuid'])
                changed = jsonio.write(path, data, fmt)
                return MetaWrite(data['uuid'], path, 'overwritten' if changed else 'unchanged', [])
            merged, kept, added = merge_meta(old, meta)
            if not added:
                return MetaWrite(old['uuid'], path, 'unchanged', kept)
            jsonio.write(path, merged, fmt)
            return MetaWrite(old['uuid'], path, 'updated', kept)
        jsonio.write(path, meta, jsonio.meta_format())
        return MetaWrite(meta['uuid'], path, 'created', [])

    def _simple(self, rel, importer, files, user_data=None, imported=True, force=False, uuid=None):
        meta = {'ver': META_VER[importer], 'importer': importer, 'imported': imported, 'uuid': uuid or self.uuid(rel),
                'files': files, 'subMetas': {}, 'userData': user_data if user_data is not None else {}}
        return self.write_meta(rel, meta, force)

    def ensure_dir(self, rel_dir):
        """Tạo thư mục (và mọi thư mục cha) trong assets/ kèm meta directory. Trả về list MetaWrite."""
        out = []
        cur = ''
        for part in norm_rel(rel_dir).split('/'):
            cur = f'{cur}/{part}' if cur else part
            os.makedirs(self.abs(cur), exist_ok=True)
            out.append(self._simple(cur, 'directory', []))
        return out

    def _ensure_parent(self, rel):
        parent = norm_rel(rel).rpartition('/')[0]
        if parent:
            self.ensure_dir(parent)

    def write_image_meta(self, rel, width=None, height=None, image_type='sprite-frame', border=(0, 0, 0, 0),
                         packable=True, has_alpha=None, wrap='clamp-to-edge', filter='linear', mipfilter='none',
                         trim_type='none', fix_alpha=True, pixels_to_unit=100, pivot=(0.5, 0.5), force=False):
        """Meta ảnh PNG/JPEG. border = (left, bottom, right, top) px như spriteBorder (x,y,z,w) của Unity.

        width/height/has_alpha không truyền thì đọc từ file. trim_type mặc định 'none' để kích thước sprite
        khớp rect của Unity (trim 'auto' làm lệch layout khi sizeMode CUSTOM).
        """
        rel = norm_rel(rel)
        if image_type not in IMAGE_TYPES:
            raise UserError(f'image_type "{image_type}" chưa hỗ trợ (chỉ: {", ".join(IMAGE_TYPES)})')
        for name, value, allowed in (('wrap', wrap, WRAP_MODES), ('filter', filter, FILTERS),
                                     ('mipfilter', mipfilter, MIP_FILTERS), ('trim_type', trim_type, TRIM_TYPES)):
            if value not in allowed:
                raise UserError(f'{name}="{value}" không hợp lệ (chỉ: {", ".join(allowed)})')
        ext = os.path.splitext(rel)[1].lower()
        if width is None or height is None or has_alpha is None:
            src = self.abs(rel)
            if not os.path.isfile(src):
                raise UserError(f'không thấy ảnh {src} để đọc kích thước; truyền width/height')
            w, h, a = image_info(src)
            width = w if width is None else width
            height = h if height is None else height
            has_alpha = a if has_alpha is None else has_alpha
        if width <= 0 or height <= 0:
            raise UserError(f'kích thước ảnh không hợp lệ: {width}x{height}')
        left, bottom, right, top = border
        u = self.uuid(rel)
        name = os.path.splitext(os.path.basename(rel))[0]
        tex = ids.texture_uuid(u)
        sub = {
            ids.SUB_TEXTURE: {
                'importer': 'texture', 'uuid': tex, 'displayName': name, 'id': ids.SUB_TEXTURE, 'name': 'texture',
                'userData': {
                    'wrapModeS': wrap, 'wrapModeT': wrap, 'imageUuidOrDatabaseUri': u, 'isUuid': True,
                    'visible': False, 'minfilter': filter, 'magfilter': filter, 'mipfilter': mipfilter,
                    'anisotropy': 0,
                },
                'ver': META_VER['texture'], 'imported': True, 'files': ['.json'], 'subMetas': {},
            },
        }
        if image_type == 'sprite-frame':
            hw, hh = width / 2, height / 2
            sub[ids.SUB_SPRITE_FRAME] = {
                'importer': 'sprite-frame', 'uuid': ids.sprite_frame_uuid(u), 'displayName': name,
                'id': ids.SUB_SPRITE_FRAME, 'name': 'spriteFrame',
                'userData': {
                    'trimThreshold': 1, 'rotated': False, 'offsetX': 0, 'offsetY': 0, 'trimX': 0, 'trimY': 0,
                    'width': width, 'height': height, 'rawWidth': width, 'rawHeight': height,
                    'borderTop': top, 'borderBottom': bottom, 'borderLeft': left, 'borderRight': right,
                    'packable': bool(packable), 'pixelsToUnit': pixels_to_unit, 'pivotX': pivot[0], 'pivotY': pivot[1],
                    'meshType': 0,
                    'vertices': {
                        'rawPosition': [-hw, -hh, 0, hw, -hh, 0, -hw, hh, 0, hw, hh, 0],
                        'indexes': [0, 1, 2, 2, 1, 3],
                        'uv': [0, height, width, height, 0, 0, width, 0],
                        'nuv': [0, 0, 1, 0, 0, 1, 1, 1],
                        'minPos': [-hw, -hh, 0], 'maxPos': [hw, hh, 0],
                    },
                    'isUuid': True, 'imageUuidOrDatabaseUri': tex, 'atlasUuid': '', 'trimType': trim_type,
                },
                'ver': META_VER['sprite-frame'], 'imported': True, 'files': ['.json'], 'subMetas': {},
            }
        meta = {
            'ver': META_VER['image'], 'importer': 'image', 'imported': True, 'uuid': u,
            'files': sorted(['.json', ext]), 'subMetas': sub,
            'userData': {'type': image_type, 'hasAlpha': bool(has_alpha), 'fixAlphaTransparencyArtifacts': bool(fix_alpha),
                         'redirect': tex},
        }
        return self.write_meta(rel, meta, force)

    def write_model_meta(self, rel, force=False):
        """Meta .glb/.gltf/.fbx: chỉ chốt uuid; sub-asset (mesh, material, prefab) do editor sinh khi import."""
        ext = os.path.splitext(rel)[1].lower()
        importer = {'.glb': 'gltf', '.gltf': 'gltf', '.fbx': 'fbx'}.get(ext)
        if importer is None:
            raise UserError(f'không phải model glb/gltf/fbx: {rel}')
        user = {'imageMetas': []}
        if importer == 'fbx':
            user['fbx'] = {'smartMaterialEnabled': True}
        user['lods'] = {'enable': False, 'hasBuiltinLOD': False, 'options': [
            {'screenRatio': 0.25, 'faceCount': 1}, {'screenRatio': 0.125, 'faceCount': 0.25},
            {'screenRatio': 0.01, 'faceCount': 0.1}]}
        return self._simple(rel, importer, [], user, imported=False, force=force)

    def write_anim_meta(self, rel, name=None, force=False, uuid=None):
        """uuid: uuid cho meta mới (vd ids.stable_uuid theo guid Unity); meta đã có thì vẫn giữ uuid cũ."""
        name = name or os.path.splitext(os.path.basename(rel))[0]
        return self._simple(rel, 'animation-clip', ['.bin'], {'name': name}, force=force, uuid=uuid)

    def write_animgraph_meta(self, rel, force=False, uuid=None):
        return self._simple(rel, 'animation-graph', ['.json'], force=force, uuid=uuid)

    def write_prefab_meta(self, rel, sync_node_name=None, force=False):
        name = sync_node_name or os.path.splitext(os.path.basename(rel))[0]
        return self._simple(rel, 'prefab', ['.json'], {'syncNodeName': name}, force=force)

    def write_scene_meta(self, rel, force=False):
        return self._simple(rel, 'scene', ['.json'], force=force)

    def write_material_meta(self, rel, force=False):
        return self._simple(rel, 'material', ['.json'], force=force)

    def write_physics_material_meta(self, rel, force=False):
        return self._simple(rel, 'physics-material', ['.json'], force=force)

    def write_effect_meta(self, rel, force=False):
        return self._simple(rel, 'effect', ['.json'], force=force)

    def write_audio_meta(self, rel, force=False):
        ext = os.path.splitext(rel)[1].lower()
        return self._simple(rel, 'audio-clip', sorted(['.json', ext]), {'downloadMode': 0}, force=force)

    def write_json_meta(self, rel, force=False):
        return self._simple(rel, 'json', ['.json'], force=force)

    def write_ts_meta(self, rel, force=False):
        return self._simple(rel, 'typescript', [], force=force)

    def write_ttf_meta(self, rel, force=False):
        return self._simple(rel, 'ttf-font', sorted(['.json', os.path.basename(rel)]), force=force)

    def write_json_asset(self, rel, data, fmt=None):
        """Ghi file JSON (scene/prefab/anim/mtl...) theo định dạng Cocos; file cũ thì giữ định dạng cũ."""
        path = self.abs(rel)
        if fmt is None and os.path.isfile(path):
            _, fmt = jsonio.read(path)
        self._ensure_parent(rel)
        return jsonio.write(path, data, fmt or jsonio.scene_format())

    # ---- script -----------------------------------------------------------------
    def scripts(self, refresh=False):
        if self._scripts is None or refresh:
            self._scripts = ScriptIndex(self)
        return self._scripts


class ScriptIndex:
    """Script TypeScript trong assets/: tên file <-> uuid <-> class id (__type__)."""

    def __init__(self, db):
        self.by_name = {}
        self.by_class = {}
        self.missing_meta = []
        for dirpath, dirnames, filenames in os.walk(db.assets):
            dirnames.sort()
            for fn in sorted(filenames):
                if not fn.endswith('.ts') or fn.endswith('.d.ts'):
                    continue
                path = os.path.join(dirpath, fn)
                rel = db.rel(path)
                meta = db.read_meta(rel)
                if meta is None:
                    self.missing_meta.append(rel)
                    continue
                cid = ids.class_id(meta['uuid'])
                name = fn[:-3]
                self.by_name.setdefault(name, []).append((rel, meta['uuid'], cid))
                self.by_class[cid] = (name, rel)

    def class_id(self, name):
        """Class id của script tên `name` (tên file không đuôi). Không có / trùng tên -> UserError."""
        found = self.by_name.get(name, [])
        if not found:
            raise UserError(f'không có script "{name}.ts" (có meta) trong assets/')
        if len(found) > 1:
            raise UserError(f'có {len(found)} script tên "{name}.ts": ' + ', '.join(r for r, _, _ in found))
        return found[0][2]

    def type_names(self):
        """{class id: tên script} để in cây scene dễ đọc."""
        return {cid: name for cid, (name, _rel) in self.by_class.items()}


# ---------------------------------------------------------------------------
# material (.mtl) và MeshRenderer
# ---------------------------------------------------------------------------
def material_json(effect_uuid, tech=0, defines=None, props=None, states=None):
    """Nội dung file .mtl. defines/props/states: dict (1 pass) hoặc list dict (mỗi pass một dict).

    states: ghi đè depthStencilState/rasterizerState/blendState theo pass, ví dụ
    [{'depthStencilState': {'depthTest': True, 'depthWrite': False}}].
    """
    if not ids.is_uuid(ids.split_sub(effect_uuid)[0]):
        raise UserError(f'uuid effect không hợp lệ: {effect_uuid!r}')
    props = props if isinstance(props, list) else [props or {}]
    defines = defines if isinstance(defines, list) else [defines or {}] * len(props)
    if len(defines) != len(props):
        raise UserError(f'số pass của defines ({len(defines)}) khác props ({len(props)})')
    states = states if isinstance(states, list) else [states or {}] * len(props)
    if len(states) != len(props):
        raise UserError(f'số pass của states ({len(states)}) khác props ({len(props)})')
    out_states = []
    for st in states:
        out_states.append({'rasterizerState': dict(st.get('rasterizerState', {})),
                           'depthStencilState': dict(st.get('depthStencilState', {})),
                           'blendState': st.get('blendState', {'targets': [{}]})})
    return {'__type__': 'cc.Material', '_name': '', '_objFlags': 0, '__editorExtras__': {}, '_native': '',
            '_effectAsset': asset_ref(effect_uuid, EFFECT), '_techIdx': tech, '_defines': [dict(d) for d in defines],
            '_states': out_states, '_props': [dict(p) for p in props]}


def bake_settings():
    return {'__type__': 'cc.ModelBakeSettings', 'texture': None, 'uvParam': vec4(0, 0, 0, 0), '_bakeable': False,
            '_castShadow': False, '_receiveShadow': False, '_recieveShadow': False, '_lightmapSize': 64,
            '_useLightProbe': False, '_bakeToLightProbe': True, '_reflectionProbeType': 0, '_bakeToReflectionProbe': True}


def mesh_renderer_props(mesh_uuid, material_uuids, bake_ref, cast_shadows=False, receive_shadows=True):
    """Thuộc tính cc.MeshRenderer (mặc định editor: không đổ bóng, có nhận bóng)."""
    return {'_materials': [asset_ref(u, MATERIAL) if u else None for u in material_uuids], '_visFlags': 0,
            'bakeSettings': bake_ref, '_mesh': asset_ref(mesh_uuid, MESH) if mesh_uuid else None,
            '_shadowCastingMode': 1 if cast_shadows else 0, '_shadowReceivingMode': 1 if receive_shadows else 0,
            '_shadowBias': 0, '_shadowNormalBias': 0, '_reflectionProbeId': -1, '_reflectionProbeBlendId': -1,
            '_reflectionProbeBlendWeight': 0, '_enabledGlobalStandardSkinObject': False, '_enableMorph': True}


# ---------------------------------------------------------------------------
# Doc: dựng scene/prefab
# ---------------------------------------------------------------------------
class Doc(Scene):
    """Dựng mới tài liệu scene/prefab (Scene + các hàm tạo component hay dùng)."""

    def node(self, name, parent=None, pos=(0, 0, 0), scale=(1, 1, 1), angle=0.0, euler=None, rot=None,
             active=True, layer=LAYER_DEFAULT, obj_flags=0):
        """Thêm node (parent=None: node gốc của prefab mới).

        Góc: `rot` (quaternion), `euler` (độ, Quat.fromEuler) hoặc `angle` (quay quanh Z, cho 2D).
        """
        if euler is None and rot is None:
            euler = (0, 0, angle)
        i = self.add_node(parent, name, pos=pos, euler=euler, rot=rot, scale=scale, layer=layer, active=active)
        if obj_flags:
            self.data[i]['_objFlags'] = obj_flags
        return i

    def comp(self, node, type_name, props=None, enabled=True):
        return self.add_comp(node, type_name, props, enabled)

    def ui_transform(self, node, w=100, h=100, ax=0.5, ay=0.5):
        return self.comp(node, 'cc.UITransform', {'_contentSize': size(w, h), '_anchorPoint': vec2(ax, ay)})

    def sprite(self, node, sf_uuid=None, col=None, size_mode=0, stype=0, fill_type=0, fill_start=0.0, fill_range=0.0,
               trimmed=True, grayscale=False):
        """size_mode: 0 CUSTOM, 1 TRIMMED, 2 RAW. stype: 0 SIMPLE, 1 SLICED, 2 TILED, 3 FILLED."""
        return self.comp(node, 'cc.Sprite', {
            '_customMaterial': None, '_srcBlendFactor': 2, '_dstBlendFactor': 4,
            '_color': col or color(),
            '_spriteFrame': asset_ref(sf_uuid, SPRITE_FRAME) if sf_uuid else None,
            '_type': stype, '_fillType': fill_type, '_sizeMode': size_mode,
            '_fillCenter': vec2(0, 0), '_fillStart': fill_start, '_fillRange': fill_range,
            '_isTrimmedMode': trimmed, '_useGrayscale': grayscale, '_atlas': None,
        })

    def label(self, node, text, font_uuid=None, font_size=40, line_height=None, col=None, h_align=1, v_align=1,
              overflow=0, wrap=True, bold=False, outline=False, outline_color=None, outline_width=2,
              shadow=False, shadow_color=None, shadow_offset=(2, -2)):
        """h_align: 0 LEFT 1 CENTER 2 RIGHT; v_align: 0 TOP 1 CENTER 2 BOTTOM; overflow: 0 NONE 1 CLAMP 2 SHRINK 3 RESIZE_HEIGHT."""
        return self.comp(node, 'cc.Label', {
            '_customMaterial': None, '_srcBlendFactor': 2, '_dstBlendFactor': 4,
            '_color': col or color(), '_string': text, '_horizontalAlign': h_align, '_verticalAlign': v_align,
            '_actualFontSize': font_size, '_fontSize': font_size, '_fontFamily': 'Arial',
            '_lineHeight': line_height if line_height is not None else font_size, '_overflow': overflow,
            '_enableWrapText': wrap, '_font': asset_ref(font_uuid, TTF_FONT) if font_uuid else None,
            '_isSystemFontUsed': font_uuid is None, '_spacingX': 0, '_isItalic': False, '_isBold': bold,
            '_isUnderline': False, '_underlineHeight': 2, '_cacheMode': 0,
            '_enableOutline': outline, '_outlineColor': outline_color or color(0, 0, 0, 255), '_outlineWidth': outline_width,
            '_enableShadow': shadow, '_shadowColor': shadow_color or color(0, 0, 0, 128),
            '_shadowOffset': vec2(*shadow_offset), '_shadowBlur': 2,
        })

    def click_event(self, target_node, comp_type, handler, data='', comp_name=''):
        """cc.ClickEvent (UnityEvent -> gọi method `handler` của component `comp_type` trên target_node)."""
        return ref(self.add({'__type__': 'cc.ClickEvent', 'target': ref(target_node), 'component': comp_name,
                             '_componentId': comp_type, 'handler': handler, 'customEventData': data}))

    def button(self, node, click_events=(), transition=0, zoom=1.1, target=None, interactable=True):
        """click_events: list (target_node, component_type, handler, customData)."""
        evs = [self.click_event(tn, ctype, handler, data) for tn, ctype, handler, data in click_events]
        return self.comp(node, 'cc.Button', {
            'clickEvents': evs, '_interactable': interactable, '_transition': transition,
            '_normalColor': color(255, 255, 255, 255), '_hoverColor': color(211, 211, 211, 255),
            '_pressedColor': color(255, 255, 255, 255), '_disabledColor': color(124, 124, 124, 255),
            '_normalSprite': None, '_hoverSprite': None, '_pressedSprite': None, '_disabledSprite': None,
            '_duration': 0.1, '_zoomScale': zoom, '_target': ref(target) if target is not None else None,
        })

    def ui_opacity(self, node, opacity=255):
        return self.comp(node, 'cc.UIOpacity', {'_opacity': opacity})

    def render_root_2d(self, node):
        return self.comp(node, 'cc.RenderRoot2D', {})

    def layout(self, node, ltype=1, resize=1, padding=(0, 0, 0, 0), spacing=(0, 0), h_dir=0, v_dir=1, cell=(40, 40),
               start_axis=0, constraint=0, constraint_num=2, affected_by_scale=False, align_h=False, align_v=False):
        """ltype: 0 NONE 1 HORIZONTAL 2 VERTICAL 3 GRID; resize: 0 NONE 1 CONTAINER 2 CHILDREN; padding (l,r,t,b)."""
        left, right, top, bottom = padding
        return self.comp(node, 'cc.Layout', {
            '_resizeMode': resize, '_layoutType': ltype, '_cellSize': size(*cell), '_startAxis': start_axis,
            '_paddingLeft': left, '_paddingRight': right, '_paddingTop': top, '_paddingBottom': bottom,
            '_spacingX': spacing[0], '_spacingY': spacing[1], '_verticalDirection': v_dir, '_horizontalDirection': h_dir,
            '_constraint': constraint, '_constraintNum': constraint_num, '_affectedByScale': affected_by_scale,
            '_isAlign': align_h or align_v,
        })

    def mask(self, node, mtype=0):
        """mtype: 0 GRAPHICS_RECT 1 GRAPHICS_ELLIPSE 2 GRAPHICS_STENCIL 3 SPRITE_STENCIL."""
        return self.comp(node, 'cc.Mask', {'_type': mtype, '_inverted': False, '_segments': 64, '_alphaThreshold': 0.1})

    def scroll_view(self, node, content_node, horizontal=True, vertical=False, inertia=True, brake=0.5, elastic=True,
                    bounce=1.0):
        return self.comp(node, 'cc.ScrollView', {
            'bounceDuration': bounce, 'brake': brake, 'elastic': elastic, 'inertia': inertia,
            'horizontal': horizontal, 'vertical': vertical, 'cancelInnerEvents': True, 'scrollEvents': [],
            '_content': ref(content_node), '_horizontalScrollBar': None, '_verticalScrollBar': None,
        })

    def audio_source(self, node, clip_uuid, loop=False, volume=1.0, play_on_awake=False):
        return self.comp(node, 'cc.AudioSource', {
            '_clip': asset_ref(clip_uuid, AUDIO_CLIP) if clip_uuid else None,
            '_loop': loop, '_playOnAwake': play_on_awake, '_volume': volume,
        })

    def animation(self, node, clip_uuids, default_clip=None, play_on_load=True):
        return self.comp(node, 'cc.Animation', {
            'playOnLoad': play_on_load,
            '_clips': [asset_ref(u, ANIMATION_CLIP) for u in clip_uuids],
            '_defaultClip': asset_ref(default_clip or clip_uuids[0], ANIMATION_CLIP) if clip_uuids else None,
        })

    def mesh_renderer(self, node, mesh_uuid, material_uuids, cast_shadows=False, receive_shadows=True):
        """cc.MeshRenderer + cc.ModelBakeSettings (object riêng, như editor ghi)."""
        bake = self.add(bake_settings())
        return self.comp(node, 'cc.MeshRenderer',
                         mesh_renderer_props(mesh_uuid, material_uuids, ref(bake), cast_shadows, receive_shadows))

    def script(self, node, type_str, props=None, enabled=True):
        return self.comp(node, type_str, props or {}, enabled)

    def find_node(self, name, parent=None):
        """Node đầu tiên tên `name` (và cha `parent` nếu truyền); None nếu không có."""
        for i, o in enumerate(self.data):
            if o.get('__type__') == 'cc.Node' and o.get('_name') == name:
                if parent is None or self.parent(i) == parent:
                    return i
        return None

    def comp_of(self, node, type_str):
        """Component đầu tiên kiểu `type_str` trên node (None nếu không có)."""
        return self.find_comp(node, type_str)


def new_prefab_doc(name, owner=None):
    """Prefab mới: object 0 = cc.Prefab; tạo node gốc bằng doc.node(name) (parent=None)."""
    doc = Doc([{'__type__': 'cc.Prefab', '_name': name, '_objFlags': 0, '__editorExtras__': {}, '_native': '',
                'data': ref(1), 'optimizationPolicy': 0, 'persistent': False}])
    doc.idgen = ids.IdGen(owner or name)
    return doc


def load_doc(path):
    data, fmt = jsonio.read(path)
    return Doc(data, path=path, fmt=fmt)


def hex_color(r01, g01, b01, a01=1.0):
    def c(v):
        return max(0, min(255, int(round(v * 255))))
    return '#%02x%02x%02x%02x' % (c(r01), c(g01), c(b01), c(a01))
