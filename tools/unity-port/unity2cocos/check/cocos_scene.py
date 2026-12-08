"""Lệnh `cocos-scene`: in thiết lập màu/ánh sáng/camera của scene Cocos và cảnh báo theo docs/06 §5.

    u2c.py cocos-scene <scene|thư mục>... [--strict] [--no-nested]

In: HDR + tone mapping, ambient (LDR và HDR), đèn chính và đèn khác (màu, illuminance LDR/HDR, nhiệt độ màu,
bóng), Shadows của scene, fog (đủ field, kể cả fogAtten/start/end/density/type), skybox, camera (projection,
ortho height/fov, clear flags/màu, priority, visibility). Cảnh báo dẫn mục docs/06:
- §5.2: HDR bật; hai DirectionalLight cùng bật; giá trị LDR còn mặc định của base; fog bật;
- §5.3: camera vẽ sau và xoá hình camera trước (vd WCam của base còn bật cạnh camera port), priority trùng,
  camera 3D không nhỏ hơn camera UI, perspective near <= 0;
- §5.6: nhiệt độ màu bật, fog Exp/Exp2 sai start/atten, bóng thiếu bước, illuminance 1.69 mặc định.
Đèn/camera nằm trong nested prefab được mở từ file prefab (áp override _active/_enabled/_lrot một cấp; hướng chiếu
world tính cả góc của cha trong scene). Nested prefab là model (fbx/glb, importer gltf-scene) không đọc được bên trong:
đếm riêng, chỉ đọc override Cast Shadows. Field HDR / tone mapping không ghi trong scene: dùng mặc định engine (HDR bật,
ACES). File hỏng (tham chiếu sai, cây có vòng, kiểu dữ liệu lạ): báo "Lỗi" cho file đó rồi đọc tiếp file khác.
Exit 0 (cảnh báo không làm fail, trừ --strict -> 1); 2: đầu vào sai / có file không đọc được.
"""
import argparse
import os
import sys

from ..core import cli, color, rotmath
from ..core.cli import UserError
from ..cocos import cc_scene, cocos_assets, jsonio
from . import _files

CLEAR_FLAGS = {0: 'DONT_CLEAR', 6: 'DEPTH_ONLY', 7: 'SOLID_COLOR', 14: 'SKYBOX'}
PROJECTION = {0: 'ORTHO', 1: 'PERSPECTIVE'}
FOV_AXIS = {0: 'VERTICAL', 1: 'HORIZONTAL'}
FOG_TYPE = {0: 'LINEAR', 1: 'EXP', 2: 'EXP_SQUARED', 3: 'LAYERED'}
SHADOW_TYPE = {0: 'Planar', 1: 'ShadowMap'}
PCF = {0: 'HARD', 1: 'SOFT', 2: 'SOFT_2X', 3: 'SOFT_4X'}
ENV_LIGHTING = {0: 'HEMISPHERE_DIFFUSE', 1: 'AUTOGEN_HEMISPHERE_DIFFUSE_WITH_REFLECTION',
                2: 'DIFFUSEMAP_WITH_REFLECTION'}
TONE_MAPPING = {0: 'DEFAULT (ACES)', 1: 'LINEAR'}
BUILTIN_LAYERS = [(1 << 30, 'DEFAULT'), (1 << 25, 'UI_2D'), (1 << 23, 'UI_3D'), (1 << 20, 'IGNORE_RAYCAST'),
                  (1 << 21, 'GIZMOS'), (1 << 22, 'EDITOR'), (1 << 24, 'SCENE_GIZMO'), (1 << 28, 'PROFILER')]
LAYER_DEFAULT = 1 << 30
LAYER_UI_2D = 1 << 25
DIR_LIGHT = 'cc.DirectionalLight'
OTHER_LIGHTS = ('cc.SphereLight', 'cc.SpotLight', 'cc.PointLight', 'cc.RangedDirectionalLight')
POINT_LIGHTS = ('cc.SphereLight', 'cc.SpotLight', 'cc.PointLight')
RENDERERS = ('cc.MeshRenderer', 'cc.SkinnedMeshRenderer', 'cc.SkinnedMeshBatchRenderer')
BASE_LIGHT_LDR = 2.6041666666666665      # §5.2: 100000 lux
BASE_SKY_ILLUM_LDR = 2.0833333333333335  # §5.2: 80000 lux
COCOS_DEFAULT_LIGHT_LDR = 1.6927083333333335


def num(v, nd=4):
    """Số gọn: số nguyên in nguyên, số thực làm tròn `nd` chữ số (2.6041666 -> 2.6042)."""
    if isinstance(v, bool) or v is None:
        return str(v).lower() if isinstance(v, bool) else '-'
    if isinstance(v, (int, float)):
        if float(v).is_integer() and abs(v) < 1e15:
            return str(int(v))
        s = f'{float(v):.{nd}f}'.rstrip('0').rstrip('.')
        return s if s not in ('-0', '') else '0'
    return str(v)


def near(a, b, eps=1e-3):
    return isinstance(a, (int, float)) and abs(float(a) - b) <= eps


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def fnum(v, default=0.0):
    """float(v) nếu v là số (không tính bool), không thì `default` (file có chuỗi/null thay cho số)."""
    return float(v) if is_num(v) else default


def obj(v):
    """v nếu là object JSON, không thì {} (field lồng có thể là null/mảng/chuỗi trong file hỏng)."""
    return v if isinstance(v, dict) else {}


def enum_name(table, v):
    """Tên trong bảng enum (CLEAR_FLAGS...), không có thì in giá trị thô (kể cả giá trị không hash được)."""
    try:
        hit = table.get(v)
    except TypeError:
        hit = None
    return hit if hit is not None else num(v)


def col(c):
    if not isinstance(c, dict):
        return '-'
    return f'({num(c.get("r", 0))}, {num(c.get("g", 0))}, {num(c.get("b", 0))}, {num(c.get("a", 255))})'


def vec(v, keys='xyz'):
    if not isinstance(v, dict):
        return '-'
    return '(' + ', '.join(num(v.get(k, 0)) for k in keys) + ')'


def asset(v):
    if isinstance(v, dict) and '__uuid__' in v:
        return v['__uuid__']
    return '-' if v is None else str(v)


def layer_names(mask, custom):
    """Tên layer của mask; mask gần đủ (vd mặc định camera) in dạng 'ALL trừ A|B'."""
    if not isinstance(mask, int) or isinstance(mask, bool):
        return str(mask)
    mask &= 0xffffffff
    if mask == 0xffffffff:
        return 'ALL'
    if bin(mask).count('1') > 16:
        return 'ALL trừ ' + _names(~mask & 0xffffffff, custom)
    return _names(mask, custom)


def _names(mask, custom):
    names = []
    rest = mask
    for bit, name in BUILTIN_LAYERS + custom:
        if mask & bit and rest & bit:
            names.append(name)
            rest &= ~bit
    for b in range(32):
        if rest & (1 << b):
            names.append(f'bit{b}')
    return '|'.join(names) or 'NONE'


def custom_layers(project_root):
    path = os.path.join(project_root, 'settings', 'v2', 'packages', 'project.json') if project_root else None
    if not path or not os.path.isfile(path):
        return []
    data, _ = jsonio.read(path)
    out = []
    for item in (data.get('layer') or []) if isinstance(data, dict) else []:
        if isinstance(item, dict) and isinstance(item.get('value'), int) and item.get('name'):
            out.append((item['value'], str(item['name'])))
    return out


class Item:
    """Một đèn/camera: object component, đường dẫn node, bật thật hay không, nguồn (scene hoặc nested prefab)."""

    def __init__(self, comp, path, active, enabled, order, where='', rot=None):
        self.comp = comp
        self.path = path
        self.active = active
        self.enabled = enabled
        self.order = order
        self.where = where
        self.rot = rot

    @property
    def on(self):
        return self.active and self.enabled

    @property
    def type(self):
        return self.comp.get('__type__')

    def label(self):
        state = 'bật' if self.on else ('tắt (node)' if not self.active else 'tắt (component)')
        return f'{self.path}{self.where} [{state}]'


def quat_of(r, bad=None, where=None):
    """(x, y, z, w) của một cc.Quat; không phải object -> None; có thành phần không phải số -> None và ghi `where`
    vào `bad` (để báo trong tổng kết thay vì crash / tính sai im lặng)."""
    if not isinstance(r, dict):
        return None
    vals = [r.get(k, 1 if k == 'w' else 0) for k in 'xyzw']
    if not all(is_num(v) for v in vals):
        if bad is not None:
            bad.append(where)
        return None
    return tuple(float(v) for v in vals)


def world_rot(data, i, guard=0, local=None, bad=None):
    """Quaternion world (x,y,z,w) của node #i (ghép _lrot lên tới gốc).

    local(chỉ số, object) -> giá trị _lrot dùng cho node đó (vd override của nested prefab); mặc định object['_lrot'].
    _lrot có thành phần không phải số: coi như không xoay và ghi node vào `bad`.
    """
    q = (0.0, 0.0, 0.0, 1.0)
    cur = i
    seen = set()
    while isinstance(cur, int) and 0 <= cur < len(data) and isinstance(data[cur], dict) and cur not in seen \
            and guard < 500:
        seen.add(cur)
        o = data[cur]
        r = local(cur, o) if local else o.get('_lrot')
        lq = quat_of(r, bad, o.get('_name') or f'#{cur}')
        if lq is not None:
            q = rotmath.qmul(lq, q)
        p = o.get('_parent')
        cur = p.get('__id__') if isinstance(p, dict) else None
        guard += 1
    return rotmath.qnormalize(q)


class SceneInfo:
    """Đọc đèn/camera/renderer của một scene (kể cả trong nested prefab).

    File có tham chiếu hỏng (null trong _children, __id__ ngoài mảng...) hoặc cây có vòng -> UserError cho riêng
    file đó (main báo rồi đọc tiếp file khác). Lỗi cấu trúc nhẹ hơn (cha/con lệch...) ghi vào tally.
    """

    def __init__(self, path, project_root, tally, nested=True):
        self.path = path
        self.project_root = project_root
        self.tally = tally
        self.nested = nested
        self.shown = _files.rel(path, project_root)
        data, _ = jsonio.read(path)
        self.scene = cc_scene.Scene(data, path=self.shown)     # path chỉ dùng trong thông báo lỗi
        if self.scene.is_prefab:
            raise UserError(f'{self.shown}: là prefab, cocos-scene cần file .scene')
        self.data = data
        _check_shape(self.scene, self.shown, tally, 'scene')
        self.items = []
        self.renderers = []         # (đường dẫn, object, bật)
        self.n_instances = 0        # mọi nested prefab
        self.n_opened = 0           # nested prefab đã mở được (đèn/camera/renderer bên trong đã liệt kê)
        self.n_models = 0           # nested prefab là model fbx/glb/gltf (không đọc được renderer bên trong)
        self.model_casters = 0      # model có override _shadowCastingMode = ON
        self.bad_rot = []
        self._index = None
        self.globals = self._globals()
        self._walk()
        if self.bad_rot:
            tally.add('_lrot có thành phần không phải số (coi như không xoay khi tính hướng)',
                      f'{self.shown}: {", ".join(str(x) for x in self.bad_rot[:3])}', n=len(self.bad_rot))

    def _globals(self):
        root = self.data[self.scene.root()]
        g = self.scene.deref(root.get('_globals'))
        out = {}
        if isinstance(g, dict) and g.get('__type__') == 'cc.SceneGlobals':
            for key, name in (('ambient', 'ambient'), ('shadows', 'shadows'), ('_skybox', 'skybox'), ('skybox', 'skybox'),
                              ('fog', 'fog'), ('postSettings', 'post')):
                v = self.scene.deref(g.get(key))
                if isinstance(v, dict) and name not in out:
                    out[name] = v
        return out

    def _asset_index(self):
        if self._index is None:
            self._index = cocos_assets.index_metas(os.path.join(self.project_root, 'assets'), self.tally) \
                if self.project_root else {}
        return self._index

    def _walk(self):
        data = self.data
        active = {}
        order = 0
        for i, path in self.scene.nodes():
            o = data[i]
            p = self.scene.parent(i)
            own = o.get('_active', True) is not False
            active[i] = own and active.get(p, True)
            label = path or '(scene)'
            for c in self.scene.components(i):
                comp = data[c]
                t = comp.get('__type__')
                enabled = comp.get('_enabled', True) is not False
                if t in (DIR_LIGHT, 'cc.Camera') + OTHER_LIGHTS:
                    self.items.append(Item(comp, label, active[i], enabled, order,
                                           rot=world_rot(data, i, bad=self.bad_rot)))
                    order += 1
                elif t in RENDERERS:
                    self.renderers.append((label, comp, active[i] and enabled))
            inst = self.scene.prefab_instance_of(i)
            if inst is not None and self.scene.is_instance_stub(i):
                self.n_instances += 1
                parent_path = self.scene.path_of(p) if p is not None and p != self.scene.root() else ''
                order = self._nested(i, inst, parent_path, active[i], order)

    def _overrides(self, inst_idx):
        """[(fileId, tên field, giá trị)] các propertyOverrides một cấp (localID chỉ có một fileId) của instance."""
        out = []
        inst = self.data[inst_idx]
        ovs = inst.get('propertyOverrides')
        for ov_ref in ovs if isinstance(ovs, list) else []:
            ov = self.scene.deref(ov_ref) if cc_scene.is_ref(ov_ref) else ov_ref
            if not isinstance(ov, dict):
                continue
            tinfo = ov.get('targetInfo')
            if cc_scene.is_ref(tinfo):
                tinfo = self.scene.deref(tinfo)
            local = tinfo.get('localID') if isinstance(tinfo, dict) else None
            prop = ov.get('propertyPath')
            if isinstance(local, list) and len(local) == 1 and isinstance(local[0], str) and \
                    isinstance(prop, list) and prop and isinstance(prop[0], str):
                out.append((local[0], prop[0], ov.get('value')))
        return out

    def _nested(self, node, inst_idx, parent_path, parent_active, order):
        """Đèn/camera/renderer trong prefab của một PrefabInstance.

        Áp override một cấp: _active, _enabled, _lrot (gốc instance đặt trong scene lưu góc xoay bằng override _lrot).
        Hướng chiếu world = góc world của cha trong scene * chuỗi _lrot trong prefab (đã áp override).
        """
        label = (parent_path + '/' if parent_path else '') + '<nested prefab>'
        info = self.scene.deref(self.data[node].get('_prefab'))
        ref = info.get('asset') if isinstance(info, dict) else None
        u = ref.get('__uuid__') if isinstance(ref, dict) else None
        if not self.nested:
            self.tally.add('nested prefab không mở (--no-nested)', label)
            return order
        if not isinstance(u, str) or not u or not self.project_root:
            self.tally.add('nested prefab không mở được (không có dự án hoặc uuid)', label)
            return order
        entry = self._asset_index().get(u)
        if entry is None or not os.path.isfile(entry.path):
            self.tally.add('nested prefab không có file', f'{label} ({u})')
            return order
        rel = _files.rel(entry.path, self.project_root)
        overrides = self._overrides(inst_idx)
        if entry.importer == 'gltf-scene':
            # prefab sinh từ model (fbx/glb/gltf): dữ liệu nằm trong file model nhị phân, không đọc được ở đây
            self.n_models += 1
            if parent_active and any(prop == '_shadowCastingMode' and value == 1 for _f, prop, value in overrides):
                self.model_casters += 1
            self.tally.add('nested prefab là model (fbx/glb/gltf): không đọc được MeshRenderer/đèn bên trong '
                           '(số Renderer/Cast Shadows không tính chúng)', f'{label} -> {rel}')
            return order
        if entry.importer != 'prefab':
            self.tally.add('nested prefab không phải file .prefab (bỏ qua)', f'{label} -> {rel} (importer {entry.importer})')
            return order
        ov = {(fid, prop): value for fid, prop, value in overrides if prop in ('_active', '_enabled', '_lrot')}
        try:
            pdata, _ = jsonio.read(entry.path)
            prefab = cc_scene.Scene(pdata, path=rel)
            if not prefab.is_prefab:
                raise UserError(f'{rel}: không phải prefab (object đầu là {pdata[0].get("__type__")})')
            _check_shape(prefab, rel, self.tally, 'nested prefab')
            items, renderers, bad = [], [], []
            base = world_rot(self.data, node, bad=bad)   # gốc instance (chỗ đặt, không có _lrot) + cha trong scene

            def file_id(o):
                pi = prefab.deref(o.get('_prefab') or o.get('__prefab'))
                return pi.get('fileId') if isinstance(pi, dict) else None

            def local_rot(_k, o):
                key = (file_id(o), '_lrot')
                return ov[key] if key in ov else o.get('_lrot')

            act = {}
            for i, path in prefab.nodes():
                o = pdata[i]
                p = prefab.parent(i)
                own = o.get('_active', True) is not False
                fid = file_id(o)
                if (fid, '_active') in ov:
                    own = ov[(fid, '_active')] is not False
                act[i] = own and (act[p] if p in act else parent_active)
                sub = (parent_path + '/' if parent_path else '') + path
                for c in prefab.components(i):
                    comp = pdata[c]
                    t = comp.get('__type__')
                    enabled = comp.get('_enabled', True) is not False
                    cfid = file_id(comp)
                    if (cfid, '_enabled') in ov:
                        enabled = ov[(cfid, '_enabled')] is not False
                    if t in (DIR_LIGHT, 'cc.Camera') + OTHER_LIGHTS:
                        rot = rotmath.qnormalize(rotmath.qmul(base, world_rot(pdata, i, local=local_rot, bad=bad)))
                        items.append(Item(comp, sub, act[i], enabled, order + len(items),
                                          where=f' (trong prefab {rel})', rot=rot))
                    elif t in RENDERERS:
                        renderers.append((sub, comp, act[i] and enabled))
                if prefab.prefab_instance_of(i) is not None and prefab.is_instance_stub(i):
                    self.tally.add('nested prefab lồng nhiều cấp: chỉ mở cấp đầu', f'{label} -> {rel}')
        except UserError as err:
            self.tally.add('nested prefab không đọc được', err)
            return order
        except _files.DATA_ERRORS as err:
            self.tally.add('nested prefab không đọc được', f'{rel}: dữ liệu sai dạng ({_files.data_error(err)})')
            return order
        self.n_opened += 1
        self.items.extend(items)
        self.renderers.extend(renderers)
        self.bad_rot.extend(bad)
        return order + len(items)


def _check_shape(scene, shown, tally, what):
    """Tham chiếu hỏng / __id__ ngoài mảng -> UserError (không duyệt được); lỗi cấu trúc khác -> tally."""
    problems = scene.check_tree(with_kind=True)
    fatal = [p for kind, p in problems if kind in ('bad-ref', 'id-out-of-range')]
    if fatal:
        more = f' (và {len(fatal) - 1} lỗi khác)' if len(fatal) > 1 else ''
        raise UserError(f'{shown}: {what} hỏng cấu trúc: {fatal[0]}{more}; chạy validate để xem đủ')
    for kind, p in problems:
        if kind != 'unreachable':
            tally.add(f'{what} có lỗi cấu trúc (kết quả có thể thiếu; chạy validate)', f'{shown}: {p}')


def light_lines(it, main=False, custom=()):
    c = it.comp
    out = []
    head = 'Đèn chính' if main else it.type.replace('cc.', '')
    out.append(f'  {head}: {it.label()}')
    fwd = rotmath.qrot(it.rot, (0.0, 0.0, -1.0)) if it.rot else None
    temp = f'{num(c.get("_colorTemperature"))}K ' + ('BẬT' if c.get('_useColorTemperature') else 'tắt')
    out.append(f'    color {col(c.get("_color"))}  nhiệt độ màu {temp}'
               + (f'  hướng chiếu (world) {vec(dict(zip("xyz", fwd)))}' if fwd else ''))
    if it.type in (DIR_LIGHT, 'cc.RangedDirectionalLight'):
        ldr = c.get('_illuminanceLDR')
        lux = f' (= {num(color.ldr_to_lux(ldr), 1)} lux)' if is_num(ldr) else ''
        out.append(f'    illuminance LDR {num(ldr)}{lux}  HDR {num(c.get("_illuminanceHDR"))}'
                   f'  visibility {layer_names(c.get("_visibility"), list(custom))}')
    else:
        out.append(f'    luminance LDR {num(c.get("_luminanceLDR"))}  HDR {num(c.get("_luminanceHDR"))}  '
                   f'range {num(c.get("_range"))}  size {num(c.get("_size"))}'
                   + (f'  spotAngle {num(c.get("_spotAngle"))}' if 'cc.SpotLight' == it.type else ''))
    if it.type == DIR_LIGHT:
        fixed = (f'fixed area BẬT (near {num(c.get("_shadowNear"))}, far {num(c.get("_shadowFar"))}, '
                 f'ortho {num(c.get("_shadowOrthoSize"))})') if c.get('_shadowFixedArea') else 'fixed area tắt'
        pcf = c.get('_shadowPcf')
        out.append(f'    shadow {"BẬT" if c.get("_shadowEnabled") else "tắt"}, PCF {enum_name(PCF, pcf)}, '
                   f'saturation {num(c.get("_shadowSaturation"))}, distance {num(c.get("_shadowDistance"))}, '
                   f'bias {num(c.get("_shadowBias"))}/{num(c.get("_shadowNormalBias"))}, '
                   f'csm {num(c.get("_csmLevel"))}, {fixed}')
    elif 'cc.SpotLight' == it.type or c.get('_shadowEnabled') is not None:
        out.append(f'    shadow {"BẬT" if c.get("_shadowEnabled") else "tắt"}')
    return out


def analyze(info, custom):
    """(dòng in, cảnh báo, ghi chú) của một scene."""
    lines, warns, notes = [], [], []
    g = info.globals
    sky = g.get('skybox') or {}
    amb = g.get('ambient') or {}
    sh = g.get('shadows') or {}
    fog = g.get('fog') or {}
    post = g.get('post') or {}
    if not g:
        warns.append('§5.2: scene không có _globals (cc.SceneGlobals): engine dùng giá trị mặc định (HDR bật, tone '
                     'mapping ACES, ambient/fog/bóng mặc định)')
    # thiếu field (hoặc thiếu cả SkyboxInfo / PostSettingsInfo / _globals) thì engine dùng giá trị mặc định:
    # SkyboxInfo._useHDR = true, PostSettingsInfo._toneMappingType = DEFAULT (ACES) (scene-globals.ts của Creator 3.8)
    hdr_default = '_useHDR' not in sky
    hdr = True if hdr_default else sky.get('_useHDR')
    tm_default = '_toneMappingType' not in post
    tm = 0 if tm_default else post.get('_toneMappingType')
    aces = tm == 0 and not isinstance(tm, bool)
    hdr_src = '_useHDR không ghi trong scene: mặc định engine' if hdr_default else f'_useHDR {num(hdr)}'
    lines.append(f'  HDR: {"BẬT" if hdr else "tắt"} ({hdr_src}) -> giá trị {"HDR" if hdr else "LDR"} có hiệu lực;'
                 f' tone mapping {enum_name(TONE_MAPPING, tm)}' + (' (mặc định engine)' if tm_default else '')
                 + ('' if hdr else ' (chỉ có tác dụng khi HDR bật)'))
    if hdr:
        why = ' (Use HDR không ghi trong scene, engine mặc định bật)' if hdr_default else ''
        if aces:
            warns.append(f'§5.2: HDR đang bật{why} -> ACES tone-map mọi effect 3D (trắng 255 hiện 229, xám 128 hiện '
                         '157); tắt Use HDR (Skybox) trừ khi đang tái tạo hậu kỳ gốc')
        else:
            warns.append(f'§5.2: HDR đang bật{why} (tone mapping {enum_name(TONE_MAPPING, tm)}: không có ACES) -> giá '
                         'trị HDR của đèn/ambient có hiệu lực, giá trị LDR quy đổi theo §5.6 bị bỏ qua; tắt Use HDR '
                         '(Skybox) trừ khi đang tái tạo hậu kỳ gốc')

    # ambient
    lines.append('  Ambient:')
    lines.append(f'    LDR: skyColor {vec(amb.get("_skyColorLDR"))} w {num(obj(amb.get("_skyColorLDR")).get("w"))}'
                 f'  skyIllum {num(amb.get("_skyIllumLDR"))}  groundAlbedo {vec(amb.get("_groundAlbedoLDR"))}')
    lines.append(f'    HDR: skyColor {vec(amb.get("_skyColorHDR"))} w {num(obj(amb.get("_skyColorHDR")).get("w"))}'
                 f'  skyIllum {num(amb.get("_skyIllumHDR"))}  groundAlbedo {vec(amb.get("_groundAlbedoHDR"))}')

    # đèn
    dirs = [it for it in info.items if it.type == DIR_LIGHT]
    on_dirs = [it for it in dirs if it.on]
    main = on_dirs[-1] if on_dirs else None
    if main:
        lines.extend(light_lines(main, main=True, custom=custom))
    else:
        lines.append('  Đèn chính: không có DirectionalLight bật')
        notes.append('không có DirectionalLight bật: vật builtin-standard chỉ nhận ambient')
    others = [it for it in info.items if it.type in (DIR_LIGHT,) + OTHER_LIGHTS and it is not main]
    if others:
        lines.append('  Đèn khác:')
        for it in others:
            lines.extend(['  ' + x for x in light_lines(it, custom=custom)])
    else:
        lines.append('  Đèn khác: không có')
    if len(on_dirs) > 1:
        names = ', '.join(it.path + it.where for it in on_dirs)
        warns.append(f'§5.2: {len(on_dirs)} DirectionalLight cùng bật ({names}); đèn bật sau cùng thắng '
                     f'({main.path}). Xoá hoặc tắt đèn của base khi đã thêm đèn quy đổi')
    for it in [x for x in info.items if x.type in (DIR_LIGHT,) + OTHER_LIGHTS and x.on]:
        if it.comp.get('_useColorTemperature'):
            warns.append(f'§5.6: {it.path}: Use Color Temperature đang bật; đổi nhiệt độ màu ra RGB, nhân vào màu '
                         'rồi bình phương, và tắt tuỳ chọn này')
    # Sphere/Spot/Point: tool port cũ ghi field của DirectionalLight, mất luminance/range/spotAngle
    for it in [x for x in info.items if x.type in POINT_LIGHTS and x.on]:
        need = ['_luminanceLDR', '_luminanceHDR', '_range'] + (['_spotAngle'] if it.type == 'cc.SpotLight' else [])
        missing = [k for k in need if k not in it.comp]
        wrong = [k for k in ('_illuminanceLDR', '_illuminanceHDR') if k in it.comp]
        if missing or wrong:
            parts = ([f'thiếu {", ".join(missing)}'] if missing else []) + \
                ([f'có {", ".join(wrong)} của DirectionalLight (Cocos bỏ qua)'] if wrong else [])
            what = '; '.join(parts)
            warns.append(f'§5.6: {it.path}{it.where}: {it.type[3:]} {what}: cường độ/tầm chiếu đang là mặc định; quy '
                         'đổi lại từ m_Intensity/m_Range/m_SpotAngle, màu bình phương')
    ldr_tail = ' (có hiệu lực khi tắt HDR)' if hdr else ''
    if main is not None:
        ldr = main.comp.get('_illuminanceLDR')
        if near(ldr, COCOS_DEFAULT_LIGHT_LDR):
            notes.append('§5.6: illuminance LDR = 1.6927 (mặc định Cocos): với đèn Unity I = 1 mặt trắng chỉ ~187/255; '
                         'đặt theo điểm xuất phát/fit của §5.6' + ldr_tail)
    base_ldr = main is not None and near(main.comp.get('_illuminanceLDR'), BASE_LIGHT_LDR)
    base_amb = near(amb.get('_skyIllumLDR'), BASE_SKY_ILLUM_LDR)
    if base_ldr or base_amb:
        what = ', '.join(x for x, ok in (('đèn 2.6042', base_ldr), ('skyIllum 2.0833', base_amb)) if ok)
        notes.append(f'§5.2: còn giá trị LDR mặc định của base ({what}); scene port phải ghi đè theo §5.6 '
                     '(skyIllum LDR = 1, màu đèn/ambient bình phương)' + ldr_tail)
    elif is_num(amb.get('_skyIllumLDR')) and not near(amb.get('_skyIllumLDR'), 1.0) and not hdr:
        notes.append(f'§5.6: skyIllum LDR = {num(amb.get("_skyIllumLDR"))}, quy ước port là 1 (màu ambient đã nhân k)')

    # shadows
    sh_on = sh.get('_enabled') is True
    sh_type = sh.get('_type')
    size = obj(sh.get('_size'))
    lines.append(f'  Shadows (scene): {"BẬT" if sh_on else "tắt"}, type {enum_name(SHADOW_TYPE, sh_type)}, '
                 f'map {num(size.get("x"))}x{num(size.get("y"))}, maxReceived {num(sh.get("_maxReceived"))}, '
                 f'planar: normal {vec(sh.get("_normal"))} distance {num(sh.get("_distance"))} '
                 f'màu {col(sh.get("_shadowColor"))}')
    casters = [r for r in info.renderers if r[2] and r[1].get('_shadowCastingMode') == 1]
    lines.append(f'  Renderer: {len(info.renderers)} MeshRenderer, {len(casters)} bật Cast Shadows'
                 + (f'; {info.n_models} nested model fbx/glb (MeshRenderer bên trong không đọc được, không tính ở '
                    f'trên; {info.model_casters} có override Cast Shadows)' if info.n_models else ''))
    if sh_on and sh_type == 1:
        if not any(it.on and it.comp.get('_shadowEnabled') for it in info.items if it.type == DIR_LIGHT):
            warns.append('§5.6: Shadows (ShadowMap) bật nhưng không DirectionalLight nào bật Shadow Enabled: không có bóng')
        if not casters and not info.model_casters:
            warns.append('§5.6: Shadows (ShadowMap) bật nhưng không MeshRenderer nào Cast Shadows (Cocos mặc định OFF, '
                         'Unity mặc định On): đặt theo m_CastShadows'
                         + (f' (chưa tính MeshRenderer bên trong {info.n_models} nested model fbx/glb)'
                            if info.n_models else ''))
        if main is not None and main.comp.get('_shadowEnabled') and main.comp.get('_shadowFixedArea'):
            notes.append('§5.6: đèn chính bật Fixed Area: Shadow Distance bị bỏ qua; tắt Fixed Area nếu dùng lại đèn base')
    elif main is not None and main.comp.get('_shadowEnabled') and not sh_on:
        notes.append('§5.6: đèn chính bật Shadow nhưng Scene → Shadows tắt: không có bóng '
                     '(đúng nếu game gốc không có bóng)')

    # fog
    f_on = fog.get('_enabled') is True
    ft = fog.get('_type')
    lines.append(f'  Fog: {"BẬT" if f_on else "tắt"}, type {enum_name(FOG_TYPE, ft)}, màu {col(fog.get("_fogColor"))}, '
                 f'density {num(fog.get("_fogDensity"))}, start {num(fog.get("_fogStart"))}, '
                 f'end {num(fog.get("_fogEnd"))}, '
                 f'atten {num(fog.get("_fogAtten"))}, top {num(fog.get("_fogTop"))}, range {num(fog.get("_fogRange"))}, '
                 f'accurate {num(fog.get("_accurate"))}')
    if f_on:
        notes.append('§5.2: fog đang bật: chỉ giữ khi game gốc có fog')
        if ft in (1, 2) and (not near(fog.get('_fogStart'), 0.0) or not near(fog.get('_fogAtten'), 4.0)):
            warns.append(f'§5.6: fog {enum_name(FOG_TYPE, ft)} cần fogStart 0 và fogAtten 4 (đang start {num(fog.get("_fogStart"))}, '
                         f'atten {num(fog.get("_fogAtten"))})')

    # skybox
    env = sky.get('_envLightingType')
    lines.append(f'  Skybox: {"BẬT" if sky.get("_enabled") else "tắt"}, env lighting {enum_name(ENV_LIGHTING, env)}, '
                 f'envmap LDR {asset(sky.get("_envmapLDR"))} HDR {asset(sky.get("_envmapHDR"))}, '
                 f'diffuseMap LDR {asset(sky.get("_diffuseMapLDR"))}, material {asset(sky.get("_editableMaterial"))}, '
                 f'rotation {num(sky.get("_rotationAngle"))}')

    # camera
    cams = [it for it in info.items if it.type == 'cc.Camera']
    lines.append(f'  Camera ({len(cams)}):')
    for it in sorted(cams, key=lambda x: (_prio(x), x.order)):
        c = it.comp
        proj = c.get('_projection')
        size_txt = (f'orthoHeight {num(c.get("_orthoHeight"))}' if proj == 0 else
                    f'fov {num(c.get("_fov"))} ({enum_name(FOV_AXIS, c.get("_fovAxis"))})')
        target = c.get('_targetTexture')
        lines.append(f'    {it.label()}: {enum_name(PROJECTION, proj)} {size_txt} near {num(c.get("_near"))} '
                     f'far {num(c.get("_far"))}; clear {enum_name(CLEAR_FLAGS, c.get("_clearFlags"))} '
                     f'{col(c.get("_color"))}; priority {num(c.get("_priority"))}; visibility '
                     f'{layer_names(c.get("_visibility"), custom)}'
                     + (f'; targetTexture {asset(target)}' if target else ''))
    warns.extend(camera_warnings(cams, sky))
    return lines, warns, notes


def _rect(c):
    r = obj(c.get('_rect'))
    return (fnum(r.get('x', 0)), fnum(r.get('y', 0)), fnum(r.get('width', 1), 1.0), fnum(r.get('height', 1), 1.0))


def _prio(it):
    """priority của camera; không phải số (file hỏng) thì 0 như mặc định engine."""
    p = it.comp.get('_priority', 0)
    return p if is_num(p) else 0


def _overlap(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def camera_warnings(cams, sky):
    out = []
    on = [it for it in cams if it.on and not it.comp.get('_targetTexture')]

    pr = _prio

    def vis(it):
        v = it.comp.get('_visibility')
        return v if isinstance(v, int) and not isinstance(v, bool) else 0

    for it in on:
        c = it.comp
        if c.get('_projection') == 1 and is_num(c.get('_near')) and c.get('_near') <= 0:
            out.append(f'§5.3: {it.path}: camera PERSPECTIVE có near {num(c.get("_near"))}; cần near > 0')
        if c.get('_clearFlags') == 14 and not sky.get('_enabled'):
            out.append(f'§5.3: {it.path}: clear SKYBOX nhưng Skybox của scene tắt; dùng SOLID_COLOR hoặc bật Skybox')
    # camera vẽ sau (priority lớn hơn) mà clear màu thì xoá hình camera vẽ trước
    for a in on:
        for b in on:
            if a is b or pr(b) <= pr(a):
                continue
            if b.comp.get('_clearFlags') in (7, 14) and _overlap(_rect(a.comp), _rect(b.comp)):
                clear = enum_name(CLEAR_FLAGS, b.comp.get('_clearFlags'))
                out.append(f'§5.3: {b.path} (priority {num(pr(b))}, clear {clear}) vẽ sau '
                           f'{a.path} (priority {num(pr(a))}) và xoá mất hình của nó (trừ khi script gán targetTexture '
                           'cho camera trước lúc chạy); tắt camera thừa hoặc đổi clear của camera vẽ sau thành DEPTH_ONLY')
    seen = {}
    for it in on:
        seen.setdefault(pr(it), []).append(it)
    for p, group in sorted(seen.items()):
        if len(group) > 1:
            out.append(f'§5.3: {len(group)} camera cùng priority {num(p)} ({", ".join(x.path for x in group)}): thứ tự vẽ '
                       'không xác định; xếp priority theo thứ tự m_Depth của Unity')
    ui = [it for it in on if vis(it) & LAYER_UI_2D and not vis(it) & LAYER_DEFAULT]
    for it in on:
        if not vis(it) & LAYER_DEFAULT or it in ui:
            continue
        for u in ui:
            if pr(it) >= pr(u):
                out.append(f'§5.3: camera 3D {it.path} priority {num(pr(it))} không nhỏ hơn camera UI {u.path} '
                           f'(priority {num(pr(u))}): nó vẽ sau và che UI')
    wcam = [it for it in on if it.path.split('/')[-1] == 'WCam' and it.where == '']
    others = [it for it in on if it not in wcam and vis(it) & LAYER_DEFAULT]
    for w in wcam:
        if others:
            out.append(f'§5.2/§5.3: camera {w.path} của base vẫn bật cạnh camera port '
                       f'({", ".join(x.path + x.where for x in others)}); tắt hoặc xoá WCam như đèn của base')
    return out


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py cocos-scene',
        description='In HDR, ambient, đèn, bóng, fog, skybox, camera của scene Cocos và cảnh báo theo '
                    'docs/06 §5.2/§5.3/§5.6.',
        epilog='Ví dụ: u2c.py cocos-scene assets/6.Scenes/PlayScene.scene   |   u2c.py cocos-scene <dự án> --strict')
    parser.add_argument('inputs', nargs='+', metavar='scene|thư mục',
                        help='file .scene hoặc thư mục (quét đệ quy; gốc dự án thì quét assets/)')
    parser.add_argument('--strict', action='store_true', help='có cảnh báo thì exit 1')
    parser.add_argument('--no-nested', action='store_true', help='không mở nested prefab để tìm đèn/camera bên trong')
    args = parser.parse_args(argv)

    files = _files.collect(args.inputs, ('.scene',), 'scene')
    if not files:
        raise UserError('không có file .scene nào trong: ' + ', '.join(args.inputs))
    tally = cli.Tally()
    total_warn = 0
    failed = 0
    layers = {}
    for f in files:
        project_root = _files.project_of(f)
        shown = _files.rel(f, project_root)
        try:
            if project_root not in layers:
                try:
                    layers[project_root] = custom_layers(project_root)
                except UserError as err:
                    tally.add('settings/v2/packages/project.json không đọc được (layer tự đặt in dạng bitN)', err)
                    layers[project_root] = []
            info = SceneInfo(f, project_root, tally, nested=not args.no_nested)
            lines, warns, notes = analyze(info, layers[project_root])
        except (UserError,) + _files.DATA_ERRORS as err:
            # một file hỏng không làm dừng cả lượt: báo lỗi cho file đó, đọc tiếp file khác, exit 2 ở cuối
            msg = str(err) if isinstance(err, UserError) else \
                f'{shown}: dữ liệu sai dạng, không đọc hết được ({_files.data_error(err)}); chạy validate'
            if len(files) == 1:
                raise UserError(msg) from None
            print(f'Lỗi: {msg}', file=sys.stderr)
            failed += 1
            continue
        print(shown)
        for line in lines:
            print(line)
        if info.n_instances:
            rest = info.n_instances - info.n_opened - info.n_models
            parts = []
            if info.n_opened:
                parts.append(f'{info.n_opened} đã mở (đèn/camera/renderer bên trong đã liệt kê kèm "trong prefab ...")')
            if info.n_models:
                parts.append(f'{info.n_models} là model fbx/glb (không đọc được bên trong)')
            if rest:
                parts.append(f'{rest} không mở được (xem tổng kết)')
            print(f'  Nested prefab: {info.n_instances}: ' + ', '.join(parts))
        for w in warns:
            print(f'  cảnh báo: {w}')
        for n in notes:
            print(f'  ghi chú: {n}')
        print()
        total_warn += len(warns)
    print(f'Tổng: {len(files) - failed} scene, {total_warn} cảnh báo' + (f', {failed} file lỗi' if failed else ''))
    tally.report(sys.stderr)
    if failed:
        return 2
    return 1 if args.strict and total_warn else 0
