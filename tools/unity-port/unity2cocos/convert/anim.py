"""Lệnh `anim`: AnimationClip Unity (.anim YAML) -> AnimationClip Cocos Creator 3.8 (.anim JSON).

    u2c.py anim <clip.anim | thư mục>... --out <file.anim | thư mục> [--project <dự án Cocos>] [--mirror x]

Ánh xạ (curve Unity -> track Cocos):
  Transform / RectTransform
    m_PositionCurves, m_LocalPosition.xyz    -> VectorTrack position (Transform lật X: x đổi dấu; RectTransform giữ)
    m_ScaleCurves, m_LocalScale.xyz          -> VectorTrack scale
    m_RotationCurves, m_LocalRotation.xyzw   -> QuatTrack rotation (bake, xem dưới)
    m_EulerCurves, localEulerAngles*.xyz     -> VectorTrack eulerAngles khi tương đương chính xác, không thì QuatTrack
    m_AnchoredPosition.xy (RectTransform)    -> VectorTrack position x, y (ghi chú: chỉ đúng khi anchor min = max);
                                                gộp với m_LocalPosition.z, trùng thành phần thì anchored thắng
    m_SizeDelta.xy (RectTransform)           -> SizeTrack cc.UITransform.contentSize (ghi chú như trên)
  GameObject m_IsActive                      -> ObjectTrack active (đổi trạng thái đúng lúc Unity đổi)
  m_Enabled (renderer, collider, audio, UI)  -> ObjectTrack <component>.enabled
  SpriteRenderer / Image / RawImage m_Color  -> ColorTrack cc.Sprite.color (×255, §5.5 chép thẳng)
  Text / TextMeshPro m_Color, m_fontColor    -> ColorTrack cc.Label.color (×255); m_fontSize -> cc.Label.fontSize
  Image m_FillAmount                         -> RealTrack cc.Sprite.fillRange
  CanvasGroup m_Alpha                        -> RealTrack cc.UIOpacity.opacity (×255)
  AudioSource m_Volume                       -> RealTrack cc.AudioSource.volume
  field float của script dự án               -> RealTrack <tên class C#>.<field> (ghi chú: kiểm tên bên TS)
  m_PPtrCurves m_Sprite (SpriteRenderer, Image) -> ObjectTrack cc.Sprite.spriteFrame (uuid tra trong --project:
                                                theo guid:fileID mà lệnh sprites ghi trong meta ảnh, không có
                                                thì theo tên PNG chuẩn hoá như lệnh sprites)
  m_Events                                   -> _events {frame: giây, func, params}
Thứ khác (material, blendShape, humanoid, ParticleSystem, sortingOrder, flip...) vào Tally "bỏ: ...".
m_EditorCurves / m_EulerEditorCurves là bản sao cho editor: chỉ dùng classID của chúng để nhận ra node RectTransform
(con của node RectTransform cũng là UI). Export AssetRipper không có chúng: clip UI cần --ui.

Xoay (docs/06 §5.4):
- Quaternion: Unity nội suy Hermite từng thành phần rồi chuẩn hoá; cc.QuatCurve chỉ SLERP. Tool lấy mẫu đúng công
  thức Unity tại mọi key, chia đôi đoạn tới khi SLERP lệch <= --rot-tol độ (đo tại 7 điểm mỗi đoạn, biên 2%: xem
  anim_curves.bake_rotation), lật X (x, -y, -z, w).
- Euler: KHÔNG lật từng kênh. Chỉ khi m_RotationOrder = ZXY và kênh X hoặc Z luôn bằng 0 thì Euler Cocos
  (x, -y, -z) tương đương chính xác (Cocos YZX trùng Unity ZXY khi X = 0 hoặc Z = 0), giữ nguyên key + tangent.
  Còn lại bake qua rotmath thành QuatTrack như trên.
- RectTransform (UI 2D) không lật trục.

Key: slope Hermite Unity (đơn vị/giây) = tangent CUBIC của cc.RealCurve. Đoạn có slope vô cực (bậc thang) ->
CONSTANT. Weighted: TangentWeightMode cùng số với weightedMode; trọng số đổi sang độ dài tay cầm của Cocos
(w·dt·sqrt(1 + m²)). Clip Mecanim kẹp curve ngoài khoảng key; m_Pre/PostInfinity chỉ dùng cho clip legacy.

uuid = ids.stable_uuid('u2c-anim', <guid của clip>) (giống pipeline cũ), _hash suy từ uuid; chạy lại ra đúng
từng byte. Đích nằm trong dự án Cocos thì ghi .meta (meta có sẵn thì gộp, giữ uuid cũ).
"""
import argparse
import math
import os
import re
import sys
import zlib

from ..cocos import ids, jsonio
from ..core import axes, cli, guid_index, rotmath
from ..core import unity_yaml as uy
from ..core.cli import UserError
from ..core.unity_tree import class_name
from . import anim_curves as ac
from . import sprites
from .anim_json import Obj, display, find_project, flatten, output_path, write_asset, write_meta

A = 'cc.animation.'

# enum Cocos 3.8 (cocos/core/curves, cocos/animation/types.ts)
REAL_CONSTANT, REAL_CUBIC = 1, 2
QUAT_SLERP, QUAT_CONSTANT = 0, 1
EXTRAP_CLAMP, EXTRAP_LOOP, EXTRAP_PING_PONG = 1, 2, 3
WRAP_NORMAL, WRAP_LOOP, WRAP_PING_PONG = 1, 2, 22

# m_Pre/PostInfinity (InternalWrapMode: PingPong 0, Repeat 1, Clamp 2) -> ExtrapolationMode; chỉ clip legacy
UNITY_INFINITY = {0: EXTRAP_PING_PONG, 1: EXTRAP_LOOP, 2: EXTRAP_CLAMP}
# m_WrapMode của clip legacy (WrapMode: Default 0, Once 1, Loop 2, PingPong 4, ClampForever 8)
LEGACY_WRAP = {0: WRAP_NORMAL, 1: WRAP_NORMAL, 2: WRAP_LOOP, 4: WRAP_PING_PONG, 8: WRAP_NORMAL}

CLS_GAMEOBJECT, CLS_TRANSFORM, CLS_RECT, CLS_SCRIPT = 1, 4, 224, 114
CLS_SPRITE_RENDERER, CLS_CANVAS_GROUP, CLS_AUDIO = 212, 225, 82

# m_Enabled của component Unity -> component Cocos cùng vai trò (Camera/Light nằm trên node con khi lật X: bỏ)
ENABLE_COMPONENT = {
    23: 'cc.MeshRenderer', 25: 'cc.MeshRenderer', 137: 'cc.SkinnedMeshRenderer', 212: 'cc.Sprite',
    82: 'cc.AudioSource', 65: 'cc.BoxCollider', 135: 'cc.SphereCollider', 136: 'cc.CapsuleCollider',
    64: 'cc.MeshCollider', 61: 'cc.BoxCollider2D', 58: 'cc.CircleCollider2D', 60: 'cc.PolygonCollider2D',
}
# script UI built-in: guid của package uGUI/TMP (project Unity) hoặc fileID trong DLL (export AssetRipper, Unity cũ)
UI_SCRIPT_GUIDS = {
    'fe87c0e1cc204ed48ad3b37840f39efc': 'Image',
    '1344c3c82d62a2a41a3576d8abb8e3ea': 'RawImage',
    '5f7201a12d95ffc409449d95f23cf332': 'Text',
    'f4688fdb7df04437aeb418b961361dc5': 'TextMeshProUGUI',
    '9541d86e2fd84c1d9990edf0852d74ab': 'TextMeshPro',
}
DLL_SCRIPT_IDS = {-765806418: 'Image', -98529514: 'RawImage', 708705254: 'Text', 1392445389: 'Button',
                  1453722849: 'TextMeshProUGUI'}
UI_COMPONENT = {'Image': 'cc.Sprite', 'RawImage': 'cc.Sprite', 'Text': 'cc.Label',
                'TextMeshProUGUI': 'cc.Label', 'TextMeshPro': 'cc.Label'}
# m_Enabled của component uGUI -> component Cocos cùng vai trò (node port phải có component đó)
UI_ENABLE = {'Button': 'cc.Button', 'Toggle': 'cc.Toggle', 'Slider': 'cc.Slider', 'ScrollRect': 'cc.ScrollView',
             'Mask': 'cc.Mask', 'RectMask2D': 'cc.Mask', 'HorizontalLayoutGroup': 'cc.Layout',
             'VerticalLayoutGroup': 'cc.Layout', 'GridLayoutGroup': 'cc.Layout'}
# script không phải gameplay: field của chúng không có bên Cocos
NON_GAME_SCRIPTS = {'Button', 'Toggle', 'Slider', 'Scrollbar', 'ScrollRect', 'Mask', 'RectMask2D', 'Outline',
                    'Shadow', 'LayoutElement', 'ContentSizeFitter', 'AspectRatioFitter', 'CanvasScaler',
                    'GraphicRaycaster', 'HorizontalLayoutGroup', 'VerticalLayoutGroup', 'GridLayoutGroup'}

EULER_BASES = ('localEulerAnglesRaw', 'localEulerAngles', 'localEulerAnglesBaked', 'm_LocalEulerAngles',
               'm_LocalEulerAnglesRaw')
_COMPS = set('xyzwrgba')
_UNRESOLVED_RE = re.compile(r'^(path|script|typetree)_(0x[0-9A-Fa-f]{8}|\d+)(_|$)')
IMAGE_EXTS = ('.png', '.jpg', '.jpeg', '.webp')
MODEL_SPRITE_FILE_ID = 21300000          # Sprite duy nhất trong texture (Sprite Mode Single)


def clip_uuid(guid_or_seed):
    """uuid Cocos của clip: stable_uuid('u2c-anim', guid) như pipeline cũ (animgraph dùng lại)."""
    return ids.stable_uuid('u2c-anim', guid_or_seed)


def clip_hash(uuid):
    """_hash ổn định, khác nhau giữa các clip (texture khớp xương bake theo hash, xem unity_bear)."""
    return (int(uuid.replace('-', '')[:8], 16) & 0x7fffffff) or 1


def clip_seed(path):
    """(seed, guid|None): guid trong .meta; không có meta thì đường dẫn tương đối với gốc Unity / tên file."""
    guid = guid_index.read_meta_guid(path + '.meta')
    if guid:
        return guid, guid
    try:
        info = guid_index.find_root(path)
        rel = os.path.relpath(os.path.abspath(path), info.root).replace('\\', '/')
    except (UserError, ValueError):
        rel = os.path.basename(path)
    return 'path:' + rel, None


def _num(v, exact=True):
    """Số ghi ra JSON: giá trị chép thẳng giữ nguyên; giá trị tính ra làm tròn 7 chữ số có nghĩa (float32)."""
    if exact:
        return v + 0.0 if v == 0 else v
    r = float(f'{v:.7g}')
    return 0.0 if r == 0 else r


def _q(v):
    r = round(v, 7)
    return 0.0 if r == 0 else r


class Context:
    """Tuỳ chọn + tra cứu dùng chung cho mọi clip của một lần chạy."""

    def __init__(self, db=None, mirror='x', tol=0.1, tally=None, all_ui=False):
        self.db = db
        self.all_ui = all_ui
        self.mirror = axes.check_mirror(mirror)
        self.tol = tol
        self.tally = tally if tally is not None else cli.Tally()
        self._sprites = None
        self._suffix_cache = {}
        self._no_root = set()

    def unity_index(self, path):
        """GuidIndex của nguồn chứa `path`, hoặc None (Tally) khi không tìm được gốc Unity."""
        try:
            return guid_index.load(path)
        except UserError as err:
            key = os.path.dirname(os.path.abspath(path))
            if key not in self._no_root:
                self._no_root.add(key)
                self.tally.add('ghi chú: không tìm thấy gốc Unity, không tra được guid', str(err))
            return None

    def sprite_index(self):
        """Ảnh trong assets/ của --project: (theo tên, theo nguồn).

        theo tên: {sprites.sprite_file_name(tên file không đuôi).lower(): [SpriteImage]} (chuẩn hoá như lệnh
        sprites đặt tên PNG); theo nguồn: {userData.u2cUnitySprite: [SpriteImage]} (meta do lệnh sprites ghi).
        """
        if self._sprites is None:
            by_name, by_source = {}, {}
            for dirpath, dirnames, filenames in os.walk(self.db.assets):
                dirnames[:] = sorted(d for d in dirnames if not d.startswith('.'))
                for fn in sorted(filenames):
                    if not fn.lower().endswith(IMAGE_EXTS):
                        continue
                    path = os.path.join(dirpath, fn)
                    rel = self.db.rel(path)
                    sf = source = None
                    if os.path.isfile(path + '.meta'):
                        meta, _ = jsonio.read(path + '.meta')
                        meta = meta if isinstance(meta, dict) else {}
                        subs = meta.get('subMetas') if isinstance(meta.get('subMetas'), dict) else {}
                        for sub in subs.values():
                            if isinstance(sub, dict) and sub.get('importer') == 'sprite-frame':
                                sf = sub.get('uuid')
                                break
                        user = meta.get('userData') if isinstance(meta.get('userData'), dict) else {}
                        source = user.get(sprites.SOURCE_KEY) or None
                    stem = os.path.splitext(fn)[0]
                    img = SpriteImage(rel, sf, source, stem)
                    by_name.setdefault(sprites.sprite_file_name(stem).lower(), []).append(img)
                    if source:
                        by_source.setdefault(str(source).lower(), []).append(img)
            self._sprites = (by_name, by_source)
        return self._sprites

    def sprite_frame(self, clip_path, ref):
        """(asset ref | None, lý do lỗi | None) cho reference m_Sprite của PPtr curve.

        Tra theo nguồn Unity (guid:fileID mà lệnh sprites ghi trong meta) trước; không có thì theo tên PNG chuẩn
        hoá như lệnh sprites (bỏ qua ảnh ghi từ sprite Unity khác). Khớp chỉ sau chuẩn hoá -> ghi chú Tally.
        """
        guid, fid = uy.ref_guid(ref), uy.ref_id(ref)
        if not guid and not fid:
            return None, None                    # key xoá sprite (null)
        if self.db is None:
            return None, 'cần --project (hoặc --out trong dự án Cocos) để tra uuid sprite'
        by_name, by_source = self.sprite_index()
        key = sprites.source_key(guid, fid)
        hit = by_source.get(key, []) if key else []
        if len(hit) > 1:
            return None, f'nhiều ảnh cùng sprite Unity {key}: ' + ', '.join(i.rel for i in hit[:3])
        if hit:
            return self._frame_ref(hit[0])
        idx = self.unity_index(clip_path)
        if idx is None:
            return None, 'không có index guid Unity'
        upath = idx.get(guid)
        if not upath:
            return None, f'guid {guid} không có trong nguồn Unity'
        try:
            name = sprite_name(upath, fid)
        except UserError as err:
            return None, str(err)
        if not name:
            return None, f'không đọc được tên sprite fileID {fid} trong {os.path.basename(upath)}'
        want = sprites.sprite_file_name(name)
        named = by_name.get(want.lower(), [])
        # ảnh mang khoá nguồn khác là của sprite Unity khác trùng tên (lệnh sprites đã đổi tên ảnh của sprite này)
        found = [i for i in named if not i.source or (key and str(i.source).lower() == key)]
        if not found:
            if named:
                return None, (f'ảnh "{want}" trong dự án là của sprite Unity khác ({named[0].source}); chạy lại '
                              f'lệnh sprites cho {os.path.basename(upath)}')
            return None, f'không có ảnh "{want}" (sprite "{name}") trong dự án Cocos'
        if len(found) > 1:
            return None, f'nhiều ảnh tên "{want}": ' + ', '.join(i.rel for i in found[:3])
        img = found[0]
        if img.stem != name:
            self.tally.add('ghi chú: ảnh sprite khớp theo tên đã chuẩn hoá (dấu cách -> _, hoa thường): kiểm lại',
                           f'"{name}" -> {img.rel}')
        if not img.source and self._suffixed(want.lower()):
            # lệnh sprites đặt <tên>_2, _3... cho sprite trùng tên file: không có khoá nguồn thì không biết ảnh nào
            self.tally.add('ghi chú: ảnh khớp theo tên nhưng có ảnh cùng tên thêm hậu tố _n (sprite trùng tên): có '
                           'thể sai sprite, chạy lại lệnh sprites để ghi khoá nguồn', f'"{name}" -> {img.rel}')
        return self._frame_ref(img)

    def _suffixed(self, want):
        """True nếu dự án có ảnh tên `want`_<số> (hậu tố lệnh sprites thêm khi trùng tên)."""
        if want not in self._suffix_cache:
            pat = re.compile(re.escape(want) + r'_\d+$')
            self._suffix_cache[want] = any(pat.match(k) for k in self.sprite_index()[0])
        return self._suffix_cache[want]

    @staticmethod
    def _frame_ref(img):
        if not img.sf:
            return None, f'{img.rel} chưa có .meta sprite-frame (mở editor để import hoặc chạy lệnh sprites)'
        return {'__uuid__': img.sf, '__expectedType__': 'cc.SpriteFrame'}, None


class SpriteImage:
    """Một ảnh trong dự án Cocos: rel trong assets/, uuid sprite-frame (None = chưa có meta), khoá nguồn, tên file."""
    __slots__ = ('rel', 'sf', 'source', 'stem')

    def __init__(self, rel, sf, source, stem):
        self.rel, self.sf, self.source, self.stem = rel, sf, source, stem


def sprite_name(asset_path, file_id):
    """Tên sprite của reference (asset_path, fileID), theo đúng cách lệnh sprites đặt tên PNG (chưa chuẩn hoá):
    Sprite .asset một sprite -> tên file .asset (m_Name của AssetRipper hay trùng giữa các file: '1_0.asset' có
    m_Name '1'); nhiều sprite -> m_Name của sprite có fileID đó; texture Single -> tên texture; texture Multiple
    -> tên sprite trong bảng tên của .meta. Không xác định được -> None."""
    ext = os.path.splitext(asset_path)[1].lower()
    stem = os.path.splitext(os.path.basename(asset_path))[0]
    if ext == '.asset':
        docs = uy.load(asset_path).of_class(213)
        if len(docs) == 1:
            return stem
        doc = next((d for d in docs if d.file_id == file_id), None)
        return (str(doc.body.get('m_Name') or '') or None) if doc is not None else None
    meta = uy.load_meta(asset_path)
    imp = next((v for v in meta.values() if isinstance(v, dict)), {})
    if uy.as_int(imp.get('spriteMode'), 0) != 2 and file_id in (None, MODEL_SPRITE_FILE_ID):
        return stem
    for entry in _as_list(imp.get('internalIDToNameTable')):
        first = entry.get('first') if isinstance(entry, dict) else None
        if isinstance(first, dict) and any(uy.as_int(v, None) == file_id for v in first.values()):
            return entry.get('second')
    for k, v in _as_dict(imp.get('fileIDToRecycleName')).items():
        if uy.as_int(k, None) == file_id:
            return v
    for sp in _as_list(_as_dict(imp.get('spriteSheet')).get('sprites')):
        if isinstance(sp, dict) and uy.as_int(sp.get('internalID'), None) == file_id:
            return sp.get('name')
    return None


def _as_list(value):
    """Giá trị YAML dạng list; file hỏng (scalar/map ở chỗ cần list) -> []."""
    return value if isinstance(value, list) else []


def _as_dict(value):
    return value if isinstance(value, dict) else {}


def curve_path(entry):
    """'path' của một curve: chuỗi ('' = node gốc), hoặc None khi không phải chuỗi (file hỏng)."""
    v = entry.get('path')
    if v is None:
        return ''
    return v if isinstance(v, str) else None


class ClipResult:
    __slots__ = ('data', 'name', 'uuid', 'guid', 'tracks', 'events', 'duration', 'wrap')

    def __init__(self, data, name, uuid, guid, tracks, events, duration, wrap):
        self.data = data
        self.name = name
        self.uuid = uuid
        self.guid = guid
        self.tracks = tracks
        self.events = events
        self.duration = duration
        self.wrap = wrap


class ClipConverter:
    """Một file .anim Unity -> cây Obj của cc.AnimationClip."""

    def __init__(self, path, ctx):
        self.path = os.path.abspath(path)
        self.ctx = ctx
        self.tally = ctx.tally
        self.label = os.path.basename(path)
        self.tracks = []
        self.emitted = set()
        self.start = 0.0
        self.legacy = False
        self.max_time = 0.0
        self.ui_paths = set()
        self.parts = {}
        self.guessed = set()
        self.has_editor_curves = True

    # ---- tiện ích
    def drop(self, key, example=None):
        self.tally.add('bỏ: ' + key, f'{self.label}: {example}' if example else self.label)

    def note(self, key, example=None):
        self.tally.add('ghi chú: ' + key, f'{self.label}: {example}' if example else self.label)

    def curve(self, body, comp=None):
        c = ac.read_curve(body, comp)
        if self.start:
            for k in c.keys:
                k.time -= self.start
        if c.keys:
            self.max_time = max(self.max_time, c.keys[-1].time)
        return c

    def extrapolation(self, mode):
        if self.legacy:
            return UNITY_INFINITY.get(mode, EXTRAP_CLAMP)
        if mode != 2:
            self.note('m_Pre/PostInfinity khác Clamp (Mecanim kẹp curve, ghi CLAMP)')
        return EXTRAP_CLAMP

    def usable(self, curve, what):
        if curve is None:
            return True
        if curve.has_nan() or any(math.isinf(k.value) for k in curve.keys):
            self.drop('curve có NaN/Infinity ở value', what)
            return False
        return True

    # ---- dựng object Cocos
    def binding(self, hpath, component, prop):
        paths = []
        if hpath:
            paths.append(Obj(A + 'HierarchyPath', path=hpath))
        if component:
            paths.append(Obj(A + 'ComponentPath', component=component))
        paths.append(prop)
        return {'__type__': A + 'TrackBinding', 'path': Obj(A + 'TrackPath', _paths=paths), 'proxy': None}

    def claim(self, hpath, component, prop):
        key = (hpath, component, prop)
        if key in self.emitted:
            self.drop('track trùng thuộc tính (đã có track khác cho cùng thuộc tính)', f'{hpath or "<gốc>"} {prop}')
            return False
        self.emitted.add(key)
        return True

    def real_curve(self, curve, scale=1.0):
        if curve is None or not curve.keys:
            return Obj('cc.RealCurve', _times=[], _values=[], preExtrapolation=EXTRAP_CLAMP,
                       postExtrapolation=EXTRAP_CLAMP)
        exact = scale in (1.0, -1.0)
        keys = curve.keys
        values = []
        for i, k in enumerate(keys):
            prv = keys[i - 1] if i > 0 else None
            nxt = keys[i + 1] if i + 1 < len(keys) else None
            if nxt is not None:
                mode = REAL_CONSTANT if ac.stepped(k, nxt) else REAL_CUBIC
            else:
                mode = REAL_CONSTANT if math.isinf(k.out_slope) else REAL_CUBIC
            rt = 0.0 if math.isinf(k.out_slope) else k.out_slope * scale
            lt = 0.0 if math.isinf(k.in_slope) else k.in_slope * scale
            wm = k.weighted & 3
            rw = lw = 1.0
            if wm & ac.WEIGHT_OUT and nxt is not None:
                rw = _num(k.out_weight * (nxt.time - k.time) * math.sqrt(1 + rt * rt), False)
            if wm & ac.WEIGHT_IN and prv is not None:
                lw = _num(k.in_weight * (k.time - prv.time) * math.sqrt(1 + lt * lt), False)
            values.append({'__type__': 'cc.RealKeyframeValue', 'interpolationMode': mode, 'tangentWeightMode': wm,
                           'value': _num(k.value * scale, exact), 'rightTangent': _num(rt, exact),
                           'rightTangentWeight': rw, 'leftTangent': _num(lt, exact), 'leftTangentWeight': lw,
                           'easingMethod': 0, '__editorExtras__': None})
        return Obj('cc.RealCurve', _times=[_num(k.time, not self.start) for k in keys], _values=values,
                   preExtrapolation=self.extrapolation(curve.pre), postExtrapolation=self.extrapolation(curve.post))

    def add_track(self, track):
        self.tracks.append(track)

    def vector_track(self, kind, hpath, component, prop, chans, n_components=None, n_channels=4):
        """chans: [(Curve | None, scale)]; kênh thiếu = rỗng (Cocos giữ giá trị hiện tại của thành phần đó)."""
        if not any(c is not None and c.keys for c, _ in chans):
            return
        for c, _ in chans:
            if not self.usable(c, f'{hpath or "<gốc>"} {prop}'):
                return
        if not self.claim(hpath, component, prop):
            return
        channels = []
        for i in range(n_channels):
            c, s = chans[i] if i < len(chans) else (None, 1.0)
            channels.append(Obj(A + 'Channel', _curve=self.real_curve(c, s)))
        track = Obj(A + kind, _binding=self.binding(hpath, component, prop), _channels=channels)
        if n_components is not None:
            track['_nComponents'] = n_components
        self.add_track(track)

    def real_track(self, hpath, component, prop, curve, scale=1.0):
        if curve is None or not curve.keys or not self.usable(curve, f'{hpath or "<gốc>"} {prop}'):
            return
        if not self.claim(hpath, component, prop):
            return
        self.add_track(Obj(A + 'RealTrack', _binding=self.binding(hpath, component, prop),
                           _channel=Obj(A + 'Channel', _curve=self.real_curve(curve, scale))))

    def object_track(self, hpath, component, prop, keys):
        """keys: [(time, giá trị JSON)]."""
        if not keys or not self.claim(hpath, component, prop):
            return
        curve = Obj('cc.ObjectCurve', _times=[_num(t, False) for t, _ in keys], _values=[v for _, v in keys])
        self.add_track(Obj(A + 'ObjectTrack', _binding=self.binding(hpath, component, prop),
                           _channel=Obj(A + 'Channel', _curve=curve)))

    def bool_track(self, hpath, component, prop, curve):
        if curve is None or not curve.keys or not self.usable(curve, f'{hpath or "<gốc>"} {prop}'):
            return
        if any(abs(k.value) > ac.BOOL_EPS and abs(k.value - 1) > 1e-6 for k in curve.keys):
            self.note('curve bool có giá trị khác 0/1 (khác 0 = true)', f'{hpath or "<gốc>"} {prop}')
        self.object_track(hpath, component, prop, ac.bool_keys(curve))

    def quat_track(self, hpath, sample, times):
        if not times or not self.claim(hpath, None, 'rotation'):
            return 0
        keys = ac.bake_rotation(sample, times, self.ctx.tol)
        values = [{'__type__': 'cc.QuatKeyframeValue',
                   'interpolationMode': QUAT_CONSTANT if constant else QUAT_SLERP,
                   'value': {'__type__': 'cc.Quat', 'x': _q(q[0]), 'y': _q(q[1]), 'z': _q(q[2]), 'w': _q(q[3])},
                   'easingMethod': 0} for _, q, constant in keys]
        curve = Obj('cc.QuatCurve', _times=[_num(round(t, 6), False) for t, _, _ in keys], _values=values,
                    preExtrapolation=EXTRAP_CLAMP, postExtrapolation=EXTRAP_CLAMP)
        self.add_track(Obj(A + 'QuatTrack', _binding=self.binding(hpath, None, 'rotation'),
                           _channel=Obj(A + 'Channel', _curve=curve)))
        return len(keys) - len(times)

    # ---- xoay
    def is_ui(self, hpath):
        """Node UI: chính nó hoặc một node cha trong clip là RectTransform (con của RectTransform là UI)."""
        if self.ctx.all_ui or hpath in self.ui_paths or '' in self.ui_paths:
            return True
        parts = str(hpath).split('/')
        return any('/'.join(parts[:i]) in self.ui_paths for i in range(1, len(parts)))

    def mirrored(self, hpath):
        if self.is_ui(hpath):
            return False
        if not self.has_editor_curves and hpath not in self.guessed:
            self.guessed.add(hpath)
            self.note('không biết node là UI hay 3D (không có m_EditorCurves/binding 224): coi là 3D, lật X; '
                      'clip UI thì chạy lại với --ui', hpath or '<gốc>')
        return True

    def rotation_quat(self, hpath, curves):
        """Quaternion Unity (4 kênh) -> QuatTrack (bake)."""
        what = f'{hpath or "<gốc>"} rotation'
        if any(curves.get(c) is None for c in 'xyzw'):
            self.drop('m_LocalRotation thiếu thành phần', what)
            return
        if not all(self.usable(curves[c], what) for c in 'xyzw'):
            return
        mirror = self.mirrored(hpath)

        def sample(t, left=False):
            q = rotmath.qnormalize(tuple(curves[c].evaluate(t, left) for c in 'xyzw'))
            return axes.quaternion(q, self.ctx.mirror) if mirror else q

        extra = self.quat_track(hpath, sample, ac.union_times(curves.values()))
        if extra > 0:
            self.tally.add('ghi chú: key quaternion thêm khi bake (Hermite -> SLERP)', n=extra)

    def rotation_euler(self, hpath, curves, order):
        what = f'{hpath or "<gốc>"} eulerAngles'
        for c in 'xyz':
            if curves.get(c) is None:
                self.note('kênh Euler thiếu, coi bằng 0', what)
                curves[c] = ac.Curve([ac.Key(0.0, 0.0)])
            elif not self.usable(curves[c], what):
                return
        x, y, z = curves['x'], curves['y'], curves['z']
        mirror = self.mirrored(hpath)
        if order == ac.DEFAULT_ORDER and (x.is_zero() or z.is_zero()):
            s = -1.0 if mirror else 1.0
            self.vector_track('VectorTrack', hpath, None, 'eulerAngles', [(x, 1.0), (y, s), (z, s)], 3)
            return
        if order not in ac.ROTATION_ORDERS:
            self.drop('m_RotationOrder không hợp lệ', f'{what} order={order}')
            return
        reason = 'X và Z cùng khác 0' if order == ac.DEFAULT_ORDER else f'm_RotationOrder={order}'
        self.note(f'Euler -> QuatTrack (bake qua rotmath: {reason})', what)

        def sample(t, left=False):
            q = ac.euler_quat(x.evaluate(t, left), y.evaluate(t, left), z.evaluate(t, left), order)
            return axes.quaternion(q, self.ctx.mirror) if mirror else q

        extra = self.quat_track(hpath, sample, ac.union_times((x, y, z)))
        if extra > 0:
            self.tally.add('ghi chú: key quaternion thêm khi bake (Hermite -> SLERP)', n=extra)

    # ---- các nhóm curve
    # position/scale gom theo thành phần trước khi ghi: UI hay có m_AnchoredPosition.xy + m_LocalPosition.z, đôi khi
    # trùng thành phần với m_PositionCurves. Ưu tiên (số nhỏ thắng): m_AnchoredPosition 0, curve vector 1, float 2.
    def add_parts(self, hpath, prop, chans, prio):
        entry = self.parts.setdefault((hpath, prop), {})
        for comp, (curve, scale) in chans.items():
            if curve is None or not curve.keys:
                continue
            old = entry.get(comp)
            if old is not None:
                self.note('nhiều curve cho cùng thành phần (giữ m_AnchoredPosition, rồi curve vector)',
                          f'{hpath or "<gốc>"} {prop}.{comp}')
                if old[0] <= prio:
                    continue
            entry[comp] = (prio, curve, scale)

    def flush_parts(self):
        for (hpath, prop), entry in self.parts.items():
            chans = [(entry[c][1], entry[c][2]) if c in entry else (None, 1.0) for c in 'xyz']
            self.vector_track('VectorTrack', hpath, None, prop, chans, 3)
        self.parts = {}

    def position(self, hpath, curves, prio=1):
        s = -1.0 if self.mirrored(hpath) else 1.0
        self.add_parts(hpath, 'position', {'x': (curves.get('x'), s), 'y': (curves.get('y'), 1.0),
                                           'z': (curves.get('z'), 1.0)}, prio)

    def scale(self, hpath, curves, prio=1):
        self.add_parts(hpath, 'scale', {c: (curves.get(c), 1.0) for c in 'xyz'}, prio)

    def vector_curves(self, section):
        """[(path, curve body, entry)] của m_PositionCurves / m_RotationCurves..., bỏ path AssetRipper chưa giải."""
        out = []
        for entry in _as_list(self.clip.get(section)):
            if not isinstance(entry, dict):
                continue
            hpath = curve_path(entry)
            if self.bad_path(hpath, section) or self.unresolved(hpath, section):
                continue
            out.append((hpath, entry.get('curve') or {}, entry))
        return out

    def bad_path(self, hpath, what):
        """path không phải chuỗi (file hỏng): bỏ curve, đếm vào Tally."""
        if hpath is None:
            self.drop('curve có path không phải chuỗi (file .anim hỏng?)', what)
            return True
        return False

    def unresolved(self, hpath, what):
        for part in str(hpath).split('/'):
            if _UNRESOLVED_RE.match(part):
                self.drop('đường dẫn node chưa giải được (path_0x…: AssetRipper không tìm ra tên)', f'{what} {hpath}')
                return True
        return False

    def script_name(self, guid, fid):
        if guid in UI_SCRIPT_GUIDS:
            return UI_SCRIPT_GUIDS[guid]
        idx = self.ctx.unity_index(self.path) if guid else None
        if idx is not None:
            name = idx.script_class(guid, fid if fid else guid_index.MONO_SCRIPT_FILE_ID)
            if name:
                return name
        return DLL_SCRIPT_IDS.get(fid)

    def float_group(self, hpath, cls, guid, fid, base, comps, order):
        what = f'{hpath or "<gốc>"} {base}'
        single = comps.get(None)
        rgba = [(comps.get(c), 255.0) for c in 'rgba']
        if cls in (CLS_TRANSFORM, CLS_RECT):
            if base == 'm_LocalPosition':
                self.position(hpath, comps, 2)
            elif base == 'm_LocalScale':
                self.scale(hpath, comps, 2)
            elif base in EULER_BASES:
                self.rotation_euler(hpath, dict(comps), order)
            elif base == 'm_LocalRotation':
                self.rotation_quat(hpath, comps)
            elif base == 'm_AnchoredPosition':
                self.note('m_AnchoredPosition -> position (đúng khi anchor min = max, kiểm lại)', what)
                self.add_parts(hpath, 'position', {'x': (comps.get('x'), 1.0), 'y': (comps.get('y'), 1.0)}, 0)
            elif base == 'm_SizeDelta':
                self.note('m_SizeDelta -> UITransform.contentSize (đúng khi anchor min = max, kiểm lại)', what)
                self.vector_track('SizeTrack', hpath, 'cc.UITransform', 'contentSize',
                                  [(comps.get('x'), 1.0), (comps.get('y'), 1.0)], None, 2)
            else:
                self.drop(f'{class_name(cls)}.{base}', what)
        elif cls == CLS_GAMEOBJECT and base == 'm_IsActive':
            self.bool_track(hpath, None, 'active', single)
        elif base == 'm_Enabled' and cls in ENABLE_COMPONENT:
            self.bool_track(hpath, ENABLE_COMPONENT[cls], 'enabled', single)
        elif cls == CLS_SPRITE_RENDERER and base == 'm_Color':
            self.note('SpriteRenderer.m_Color -> cc.Sprite.color (node phải port thành cc.Sprite)', what)
            self.vector_track('ColorTrack', hpath, 'cc.Sprite', 'color', rgba)
        elif cls == CLS_CANVAS_GROUP and base == 'm_Alpha':
            self.real_track(hpath, 'cc.UIOpacity', 'opacity', single, 255.0)
        elif cls == CLS_AUDIO and base == 'm_Volume':
            self.real_track(hpath, 'cc.AudioSource', 'volume', single)
        elif cls == CLS_SCRIPT:
            self.script_group(hpath, guid, fid, base, comps, what)
        elif base.startswith('material.'):
            self.drop('thuộc tính material (Cocos cần UniformProxyFactory theo effect: làm tay)', what)
        elif base.startswith('blendShape.'):
            self.drop('blendShape (cần chỉ số morph của mesh Cocos: làm tay)', what)
        elif cls == 95:
            self.drop('curve Animator (humanoid/muscle, root motion): không chuyển được', what)
        else:
            self.drop(f'{class_name(cls)}.{base}', what)

    def script_group(self, hpath, guid, fid, base, comps, what):
        script = self.script_name(guid, fid)
        if _UNRESOLVED_RE.match(base):
            self.drop('thuộc tính script chưa giải được (AssetRipper)', what)
            return
        if script is None:
            self.drop('script không xác định (không có trong index guid)', what)
            return
        component = UI_COMPONENT.get(script)
        single = comps.get(None)
        rgba = [(comps.get(c), 255.0) for c in 'rgba']
        if component == 'cc.Sprite':
            if base == 'm_Color':
                self.vector_track('ColorTrack', hpath, component, 'color', rgba)
            elif base == 'm_FillAmount':
                self.real_track(hpath, component, 'fillRange', single)
            elif base == 'm_Enabled':
                self.bool_track(hpath, component, 'enabled', single)
            else:
                self.drop(f'{script}.{base}', what)
        elif component == 'cc.Label':
            if base in ('m_Color', 'm_fontColor'):
                self.vector_track('ColorTrack', hpath, component, 'color', rgba)
            elif base == 'm_fontSize':
                self.real_track(hpath, component, 'fontSize', single)
            elif base == 'm_Enabled':
                self.bool_track(hpath, component, 'enabled', single)
            else:
                self.drop(f'{script}.{base}', what)
        elif script in NON_GAME_SCRIPTS:
            if base == 'm_Enabled' and script in UI_ENABLE:
                self.note(f'{script}.m_Enabled -> {UI_ENABLE[script]}.enabled (node port phải có component này)', what)
                self.bool_track(hpath, UI_ENABLE[script], 'enabled', single)
            elif base == 'm_Enabled':
                self.drop(f'{script}.m_Enabled (component UI không có bản Cocos tương ứng 1-1)', what)
            else:
                self.drop(f'{script}.{base}', what)
        elif base == 'm_Enabled':
            self.note('script dự án: enabled theo tên class C# (kiểm tên class TS)', f'{script} {hpath or "<gốc>"}')
            self.bool_track(hpath, script, 'enabled', single)
        elif single is not None and len(comps) == 1:
            self.note('script dự án: field float theo tên C# (kiểm tên class/field TS)', f'{script}.{base}')
            self.real_track(hpath, script, base, single)
        else:
            self.drop('field vector/màu của script dự án', f'{script}.{base}')

    def float_curves(self):
        groups = {}
        for fc in _as_list(self.clip.get('m_FloatCurves')):
            if not isinstance(fc, dict):
                continue
            attr = str(fc.get('attribute') or '')
            hpath = curve_path(fc)
            cls = uy.as_int(fc.get('classID'), 0)
            script = fc.get('script') or {}
            if self.bad_path(hpath, attr) or self.unresolved(hpath, attr):
                continue
            head, _, tail = attr.rpartition('.')
            base, comp = (head, tail) if head and tail in _COMPS else (attr, None)
            key = (hpath, cls, uy.ref_guid(script) or '', uy.ref_id(script) or 0, base)
            body = fc.get('curve') or {}
            group = groups.setdefault(key, [{}, ac.rotation_order(body)])
            if comp in group[0]:
                self.drop('curve trùng thuộc tính', f'{hpath} {attr}')
                continue
            group[0][comp] = self.curve(body)
        for (hpath, cls, guid, fid, base), (comps, order) in groups.items():
            self.float_group(hpath, cls, guid, fid, base, comps, order)

    def pptr_curves(self):
        for pc in _as_list(self.clip.get('m_PPtrCurves')):
            if not isinstance(pc, dict):
                continue
            attr = str(pc.get('attribute') or '')
            hpath = curve_path(pc)
            cls = uy.as_int(pc.get('classID'), 0)
            if self.bad_path(hpath, attr) or self.unresolved(hpath, attr):
                continue
            what = f'{hpath or "<gốc>"} {attr}'
            script = pc.get('script') or {}
            is_image = cls == CLS_SCRIPT and UI_COMPONENT.get(
                self.script_name(uy.ref_guid(script), uy.ref_id(script))) == 'cc.Sprite'
            if attr != 'm_Sprite' or not (cls == CLS_SPRITE_RENDERER or is_image):
                self.drop(f'PPtr {class_name(cls)}.{attr}', what)
                continue
            keys, errors = [], []
            for k in pc.get('curve') or []:
                if not isinstance(k, dict):
                    continue
                t = uy.as_float(k.get('time'), 0.0) - self.start
                self.max_time = max(self.max_time, t)
                value, err = self.ctx.sprite_frame(self.path, k.get('value'))
                if err:
                    errors.append(err)
                keys.append((t, value))
            if errors:
                self.drop('PPtr m_Sprite: không tra được uuid sprite', f'{what}: {errors[0]}')
                continue
            keys.sort(key=lambda kv: kv[0])
            self.object_track(hpath, 'cc.Sprite', 'spriteFrame', keys)

    def events(self):
        out = []
        for ev in _as_list(self.clip.get('m_Events')):
            if not isinstance(ev, dict):
                continue
            func = ev.get('functionName') or ''
            t = uy.as_float(ev.get('time'), 0.0) - self.start
            if not func:
                self.drop('event không có functionName', f't={t}')
                continue
            data = ev.get('data')
            fp = uy.as_float(ev.get('floatParameter'), 0.0)
            ip = uy.as_int(ev.get('intParameter'), 0)
            given = [p for p in ((data not in (None, '')) and str(data), fp != 0 and fp, ip != 0 and ip)
                     if p is not False]
            if len(given) > 1:
                self.note('event có nhiều tham số (Unity chọn theo chữ ký hàm): giữ cái đầu (string, float, int)',
                          func)
            if uy.ref_id(ev.get('objectReferenceParameter')):
                self.drop('tham số object của event (sự kiện vẫn giữ)', func)
            out.append({'frame': _num(t, not self.start), 'func': func, 'params': given[:1]})
        out.sort(key=lambda e: e['frame'])
        return out

    # ---- chạy
    def run(self):
        uf = uy.load(self.path)
        docs = uf.of_class(74)
        if not docs:
            raise UserError(f'{self.path}: không có AnimationClip (!u!74)')
        if len(docs) > 1:
            self.note('file có nhiều AnimationClip, chỉ đọc cái đầu')
        clip = self.clip = docs[0].body
        stem = os.path.splitext(os.path.basename(self.path))[0]
        name = str(clip.get('m_Name') or stem)
        seed, guid = clip_seed(self.path)
        if guid is None:
            self.note('clip không có .meta: uuid theo đường dẫn (animgraph không nối được)')
        uuid = clip_uuid(seed)
        settings = _as_dict(clip.get('m_AnimationClipSettings'))
        self.start = uy.as_float(settings.get('m_StartTime'), 0.0)
        stop = uy.as_float(settings.get('m_StopTime'), 0.0)
        self.legacy = uy.as_bool(clip.get('m_Legacy'))
        if self.start:
            self.note('m_StartTime khác 0: dời mọi key về 0')

        # path nào là RectTransform: classID 224 ở float curve, hoặc typeID 224 trong genericBindings (path = crc32)
        hashes = {}
        for b in _as_list(_as_dict(clip.get('m_ClipBindingConstant')).get('genericBindings')):
            if isinstance(b, dict) and uy.as_int(b.get('typeID'), 0) == CLS_RECT:
                hashes[uy.as_int(b.get('path'), -1) & 0xffffffff] = True
        # (genericBindings ghi typeID 4 cho position/rotation/scale kể cả trên RectTransform; m_EditorCurves ghi 224)
        for section in ('m_PositionCurves', 'm_RotationCurves', 'm_EulerCurves', 'm_ScaleCurves', 'm_FloatCurves',
                        'm_EditorCurves', 'm_EulerEditorCurves'):
            for entry in _as_list(clip.get(section)):
                if not isinstance(entry, dict):
                    continue
                hpath = curve_path(entry)
                if hpath is None:
                    continue                    # path hỏng: curve bị bỏ (và đếm) khi đọc nhóm của nó
                if (uy.as_int(entry.get('classID'), 0) == CLS_RECT
                        or zlib.crc32(str(hpath).encode('utf-8')) in hashes):
                    self.ui_paths.add(hpath)

        self.has_editor_curves = bool(clip.get('m_EditorCurves') or clip.get('m_EulerEditorCurves'))
        if uy.as_bool(clip.get('m_Compressed')) or clip.get('m_CompressedRotationCurves'):
            self.drop('m_CompressedRotationCurves (clip nén: bỏ nén trong Unity rồi xuất lại)')
        for hpath, body, _ in self.vector_curves('m_PositionCurves'):
            self.position(hpath, {c: self.curve(body, c) for c in 'xyz'})
        for hpath, body, _ in self.vector_curves('m_RotationCurves'):
            self.rotation_quat(hpath, {c: self.curve(body, c) for c in 'xyzw'})
        for hpath, body, _ in self.vector_curves('m_EulerCurves'):
            self.rotation_euler(hpath, {c: self.curve(body, c) for c in 'xyz'}, ac.rotation_order(body))
        for hpath, body, _ in self.vector_curves('m_ScaleCurves'):
            self.scale(hpath, {c: self.curve(body, c) for c in 'xyz'})
        self.float_curves()
        self.flush_parts()
        self.pptr_curves()
        events = self.events()
        for hpath, comp, prop in sorted(self.emitted, key=str):
            if prop == 'eulerAngles' and (hpath, None, 'rotation') in self.emitted:
                self.note('node có cả track rotation và eulerAngles (track sau thắng)', hpath or '<gốc>')
        if uy.as_bool(clip.get('m_HasGenericRootTransform')):
            self.note('clip có curve trên node gốc (root motion): kiểm Animator.applyRootMotion của game gốc')
        for key, label in (('m_CycleOffset', 'Cycle Offset'), ('m_Mirror', 'Mirror'),
                           ('m_HasAdditiveReferencePose', 'Additive Reference Pose'), ('m_LoopBlend', 'Loop Pose')):
            if uy.as_float(settings.get(key), 0.0):
                self.note(f'thiết lập clip không có bên Cocos: {label}')

        if self.legacy:
            wm = uy.as_int(clip.get('m_WrapMode'), 0)
            wrap = LEGACY_WRAP.get(wm, WRAP_NORMAL)
            if wm == 8:
                self.note('clip legacy ClampForever -> Normal (giữ frame cuối)')
        else:
            wrap = WRAP_LOOP if uy.as_bool(settings.get('m_LoopTime')) else WRAP_NORMAL
        duration = stop - self.start if stop - self.start > 0 else self.max_time
        rate = uy.as_float(clip.get('m_SampleRate'), 60.0)
        sample = int(round(rate)) if rate > 0 else 60
        if duration < 1e-3 and (self.tracks or events):
            self.note('clip dài gần 0 giây (pose tĩnh): đặt dài 1 frame', f'{duration:.3g}s')
            duration = round(1.0 / sample, 6)
        root = Obj('cc.AnimationClip', _name=name, _objFlags=0, __editorExtras__={'embeddedPlayerGroups': []},
                   _native='', sample=sample, speed=1, wrapMode=wrap, enableTrsBlending=False,
                   _duration=_num(duration, not self.start), _hash=clip_hash(uuid), _tracks=self.tracks,
                   _exoticAnimation=None, _events=events, _embeddedPlayers=[],
                   _additiveSettings=Obj('cc.AnimationClipAdditiveSettings', enabled=False, refClip=None),
                   _auxiliaryCurveEntries=[])
        return ClipResult(flatten(root), name, uuid, guid, len(self.tracks), len(events), duration, wrap)


def convert_clip(path, ctx=None):
    """Chuyển một file .anim Unity -> ClipResult (data = list JSON của .anim Cocos). Không ghi file."""
    ctx = ctx or Context()
    return ClipConverter(path, ctx).run()


def collect_inputs(paths, tally, suffix='.anim'):
    """File `suffix` từ danh sách file/thư mục (đệ quy, bỏ file AppleDouble ._*). Không có -> UserError."""
    out = []
    for p in paths:
        cli.existing_path(p)
        if os.path.isdir(p):
            for dirpath, dirnames, filenames in os.walk(p):
                dirnames[:] = sorted(d for d in dirnames
                                     if not d.startswith('.') and d not in ('Library', 'Temp', 'Logs', 'obj'))
                for fn in sorted(filenames):
                    if fn.lower().endswith(suffix):
                        if fn.startswith('._'):
                            tally.add('ghi chú: bỏ qua file AppleDouble ._* (rác macOS)', fn)
                        else:
                            out.append(os.path.join(dirpath, fn))
        elif os.path.basename(p).startswith('._'):
            tally.add('ghi chú: bỏ qua file AppleDouble ._* (rác macOS)', os.path.basename(p))
        else:
            if not p.lower().endswith(suffix):
                raise UserError(f'cần file {suffix} hoặc thư mục: {p}')
            out.append(p)
    if not out:
        raise UserError(f'không có file {suffix} nào trong: ' + ', '.join(paths))
    return out


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py anim',
        description='Chuyển AnimationClip Unity (.anim YAML) sang .anim của Cocos Creator 3.8. Xoay theo docs/06 §5.4 '
                    '(lật X), Euler không bao giờ lật từng kênh; curve không chuyển được thì đếm vào Tally.',
        epilog='Ví dụ: u2c.py anim <Assets/AnimationClip> --out <dự án Cocos>/assets/1.Animations/Gameplay | '
               'u2c.py anim <clip.anim> --out <out.anim> --project <dự án Cocos>')
    parser.add_argument('inputs', nargs='+', metavar='clip', help='file .anim Unity hoặc thư mục (đệ quy)')
    parser.add_argument('--out', required=True, help='file .anim (một đầu vào) hoặc thư mục đích')
    parser.add_argument('--project', help='dự án Cocos (thư mục có assets/): ghi .meta và tra uuid sprite; '
                                          'mặc định đi lên từ --out')
    parser.add_argument('--mirror', default='x', help='trục lật Unity -> Cocos (chỉ hỗ trợ x, docs/06 §5.4)')
    parser.add_argument('--ui', action='store_true',
                        help='mọi node trong clip là UI/RectTransform: không lật trục (dùng khi export AssetRipper '
                             'không có m_EditorCurves để tự nhận ra)')
    parser.add_argument('--rot-tol', type=float, default=0.1, metavar='ĐỘ',
                        help='sai số góc tối đa khi bake xoay sang quaternion (mặc định 0.1 độ)')
    parser.add_argument('--strict', action='store_true', help='exit 1 nếu có curve/track bị bỏ')
    parser.add_argument('--dry-run', action='store_true', help='chỉ chuyển và in kết quả, không ghi file')
    args = parser.parse_args(argv)
    if not args.rot_tol > 0:
        raise UserError('--rot-tol phải > 0')

    tally = cli.Tally()
    inputs = collect_inputs(args.inputs, tally)
    many = len(inputs) > 1 or any(os.path.isdir(p) for p in args.inputs)
    db = find_project(args.out, args.project)
    if db is not None:
        db.rel(output_path(args.out, 'x', '.anim', many))     # --out phải nằm trong assets/ của dự án
    else:
        tally.add('ghi chú: --out không nằm trong dự án Cocos: .meta ghi cạnh file, không tra được uuid sprite')
    ctx = Context(db, args.mirror, args.rot_tol, tally, args.ui)

    used = {}
    produced = 0
    for path in inputs:
        try:
            res = convert_clip(path, ctx)
        except UserError as err:
            if not many:
                raise
            tally.add('bỏ: file lỗi', str(err))
            continue
        stem = os.path.splitext(os.path.basename(path))[0]
        out = output_path(args.out, stem, '.anim', many)
        key = os.path.normcase(out)
        if key in used and used[key] != res.uuid:
            out = output_path(args.out, f'{stem}_{res.uuid[:6]}', '.anim', many)
            tally.add('ghi chú: trùng tên file đích, thêm hậu tố uuid', os.path.basename(out))
        used[os.path.normcase(out)] = res.uuid
        action = write_asset(out, res.data, db, args.dry_run)
        uuid = write_meta(db, out, 'animation-clip', res.uuid, ['.bin'],
                          {'name': os.path.splitext(os.path.basename(out))[0]}, tally, args.dry_run)
        loop = {WRAP_LOOP: 'loop', WRAP_PING_PONG: 'pingpong'}.get(res.wrap, 'một lần')
        print(f'{display(out, db)}  {res.tracks} track, {res.events} event, {res.duration:.3g}s, {loop}, '
              f'uuid {uuid}  [{action}]')
        if res.tracks or res.events:
            produced += 1
        else:
            tally.add('ghi chú: clip rỗng (0 track, 0 event), vẫn ghi file', os.path.basename(path))

    sys.stdout.flush()                                   # kết quả từng clip in trước tổng kết (stderr)
    tally.report()
    if not produced:
        print('Lỗi: không clip nào ra được track hoặc event.', file=sys.stderr)
        return 1
    if args.strict and any(k.startswith('bỏ:') for k in tally.counts):
        return 1
    return 0
