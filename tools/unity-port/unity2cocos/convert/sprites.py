"""Lệnh `sprites`: cắt Sprite của Unity ra PNG (kèm border 9-slice trong .meta khi ghi vào dự án Cocos).

    u2c.py sprites <texture.png | texture.png.meta> --out <thư mục>              # sprite của một texture
    u2c.py sprites <Sprite/Btn.asset> ... --out <thư mục>                          # Sprite .asset (AssetRipper)
    u2c.py sprites <thư mục Assets> --out <thư mục> --names "Btn*" Logo            # quét thư mục, lọc theo tên
    u2c.py sprites <...> --out <dự án Cocos>/assets/3.Sprites/Gameplay/Misc         # ghi kèm .meta + border

Nguồn sprite:
- .meta của texture (project Unity, hoặc export AssetRipper xuất kiểu Texture): spriteMode 2 -> mỗi phần tử
  spriteSheet.sprites một sprite (rect, border, pivot); spriteMode 1 -> cả ảnh, border = spriteBorder.
- Sprite .asset (classID 213, export AssetRipper): cắt m_Rect trên m_RD.texture. Sprite nằm trong atlas
  (m_SpriteAtlas có dữ liệu m_RenderDataMap, hoặc settingsRaw bật packed): cắt textureRect của atlas, xoay/lật
  theo packingRotation, che theo mesh của sprite khi đóng gói tight, rồi dựng lại đủ khung m_Rect theo
  textureRectOffset. downscaleMultiplier (texture bị giới hạn maxTextureSize) nhân vào rect và border.
- Texture có alphaTexture riêng (tách alpha ETC1): kênh R của nó thành alpha.

Toạ độ rect của Unity tính từ góc dưới trái. Border = (left, bottom, right, top) như spriteBorder Unity; ghi vào
meta bằng cocos_assets.write_image_meta (gộp với meta cũ, giữ uuid). Pillow chỉ import khi chạy.

Tên file PNG = sprite_file_name(tên): Sprite .asset một sprite -> tên file .asset (m_Name của AssetRipper hay trùng),
còn lại -> tên sprite; trùng tên thì thêm _2, _3. Meta ảnh ghi kèm userData.u2cUnitySprite = '<guid>:<fileID>'
của sprite Unity gốc: lệnh `anim` tra PPtr m_Sprite theo khoá này trước, rồi mới theo tên (xem anim.Context).
"""
import argparse
import fnmatch
import math
import os
import re
import sys

from ..cocos import jsonio
from ..core import cli, guid_index
from ..core import unity_yaml as uy
from ..core.cli import UserError
from . import mesh_decode, mesh_glb

SPRITE_CLASS = 213
ATLAS_CLASS = 687078895
SINGLE_SPRITE_FILE_ID = 21300000      # sprite của texture Sprite Mode Single; Sprite .asset AssetRipper
SOURCE_KEY = 'u2cUnitySprite'         # userData của meta ảnh: '<guid>:<fileID>' sprite Unity gốc (anim tra theo)
IMAGE_EXTS = ('.png', '.jpg', '.jpeg', '.tga', '.psd', '.tif', '.tiff', '.bmp', '.gif')
# SpriteAlignment -> pivot (9 = Custom: dùng pivot ghi trong meta)
ALIGNMENT_PIVOT = {0: (0.5, 0.5), 1: (0.0, 1.0), 2: (0.5, 1.0), 3: (1.0, 1.0), 4: (0.0, 0.5), 5: (1.0, 0.5),
                   6: (0.0, 0.0), 7: (0.5, 0.0), 8: (1.0, 0.0)}
# SpritePackingRotation
ROT_NONE, ROT_FLIP_H, ROT_FLIP_V, ROT_180, ROT_90 = 0, 1, 2, 3, 4
CROP_EPS = 1e-3                       # px: mép rect cách số nguyên ít hơn thế coi là nguyên (sai số float)
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class SpriteSpec:
    """Một sprite cần cắt. Toạ độ rect theo pixel của texture gốc (chưa downscale), gốc dưới trái."""
    __slots__ = ('name', 'file_name', 'texture', 'alpha_texture', 'rect', 'tex_rect', 'offset', 'settings', 'packed',
                 'scale', 'border', 'pivot', 'ppu', 'render_data', 'origin', 'from_asset', 'source')

    def __init__(self, name, texture, origin):
        self.name = name
        self.file_name = name           # tên file ra (Sprite .asset: tên file, vì m_Name của AssetRipper hay trùng)
        self.texture = texture          # đường dẫn tuyệt đối của ảnh
        self.alpha_texture = None
        self.rect = None                # (x, y, w, h); None = cả ảnh
        self.tex_rect = None            # vùng thật trên texture (atlas); None = rect
        self.offset = (0.0, 0.0)        # textureRectOffset: vị trí tex_rect trong rect
        self.settings = 0               # settingsRaw
        self.packed = False
        self.scale = 1.0                # downscaleMultiplier
        self.border = (0, 0, 0, 0)      # (left, bottom, right, top)
        self.pivot = (0.5, 0.5)
        self.ppu = 100.0
        self.render_data = None         # m_RD (mesh của sprite, cho mask tight)
        self.origin = origin            # chuỗi mô tả nguồn để in
        self.from_asset = False         # đọc từ Sprite .asset (thắng sprite cùng tên trong .meta)
        self.source = None              # source_key của sprite Unity (ghi vào meta, anim tra theo), None = không rõ

    @property
    def rotation(self):
        return (self.settings >> 2) & 0xF if self.packed else ROT_NONE

    @property
    def tight(self):
        return self.packed and ((self.settings >> 1) & 1) == 0


def sprite_file_name(name):
    """Tên file PNG của sprite: như extract_sprites cũ (dấu cách -> '_'), bỏ ký tự cấm.

    Dùng chung với lệnh anim (tra ảnh theo tên): hai bên luôn chuẩn hoá tên qua hàm này.
    """
    out = _BAD.sub('_', str(name or '')).replace(' ', '_').strip().rstrip('.')
    return out or 'sprite'


def source_key(guid, file_id):
    """Khoá sprite Unity '<guid chữ thường>:<fileID>' (ghi vào userData.u2cUnitySprite), None khi thiếu guid/fileID."""
    fid = uy.as_int(file_id, None)
    if not guid or not fid:
        return None
    return f'{str(guid).strip().lower()}:{fid}'


def sheet_sprite_id(imp, item, name):
    """fileID của một sprite trong spriteSheet: internalID (Unity 2019.3+), không thì tra bảng tên cũ, hoặc None."""
    fid = uy.as_int(item.get('internalID'), 0) if isinstance(item, dict) else 0
    if fid:
        return fid
    for entry in imp.get('internalIDToNameTable') or []:
        first = entry.get('first') if isinstance(entry, dict) else None
        if isinstance(first, dict) and entry.get('second') == name:
            ids = [uy.as_int(v, 0) for k, v in first.items() if str(k) == str(SPRITE_CLASS)]
            if ids and ids[0]:
                return ids[0]
    table = imp.get('fileIDToRecycleName')
    for k, v in (table.items() if isinstance(table, dict) else ()):
        fid = uy.as_int(k, 0)
        if v == name and SINGLE_SPRITE_FILE_ID <= fid < SINGLE_SPRITE_FILE_ID + 100000:
            return fid
    return None


def _rect(value):
    v = value if isinstance(value, dict) else {}
    return (uy.as_float(v.get('x')), uy.as_float(v.get('y')), uy.as_float(v.get('width')), uy.as_float(v.get('height')))


def _vec2(value, default=(0.0, 0.0)):
    if not isinstance(value, dict):
        return default
    return (uy.as_float(value.get('x'), default[0]), uy.as_float(value.get('y'), default[1]))


def _border(value):
    b = uy.vec(value)
    return tuple(int(round(x)) for x in b)


def _pivot(alignment, pivot):
    a = uy.as_int(alignment, 0)
    return ALIGNMENT_PIVOT.get(a, _vec2(pivot, (0.5, 0.5)))


# ---------------------------------------------------------------- nguồn: .meta của texture

def specs_from_texture(image, tally, explicit=True):
    """SpriteSpec theo .meta của texture `image`. spriteMode 0 (không phải Sprite): explicit -> cả ảnh, không thì bỏ."""
    meta_path = image + '.meta'
    if not os.path.isfile(meta_path):
        if explicit:
            tally.add('texture không có .meta: xuất nguyên ảnh, không border', os.path.basename(image))
            return [SpriteSpec(os.path.splitext(os.path.basename(image))[0], image, 'ảnh')]
        return []
    meta = uy.load_meta(meta_path)
    imp = meta.get('TextureImporter')
    if not isinstance(imp, dict):
        kind = next((k for k in meta if k.endswith('Importer')), None)
        if explicit:
            tally.add('ảnh không dùng TextureImporter (PSD/PSB importer...) (bỏ)', f'{os.path.basename(image)}: {kind}')
        return []
    base = os.path.splitext(os.path.basename(image))[0]
    guid = guid_index.read_meta_guid(meta_path)
    mode = uy.as_int(imp.get('spriteMode'), 0)
    ppu = uy.as_float(imp.get('spritePixelsToUnits'), 100.0) or 100.0
    if mode == 2:
        sheet = imp.get('spriteSheet') if isinstance(imp.get('spriteSheet'), dict) else {}
        out = []
        for item in sheet.get('sprites') or []:
            if not isinstance(item, dict):
                continue
            s = SpriteSpec(str(item.get('name') or base), image, 'spriteSheet')
            s.source = source_key(guid, sheet_sprite_id(imp, item, s.name))
            s.rect = _rect(item.get('rect'))
            s.border = _border(item.get('border'))
            s.pivot = _pivot(item.get('alignment'), item.get('pivot'))
            s.ppu = ppu
            out.append(s)
        if not out:
            tally.add('texture spriteMode Multiple nhưng spriteSheet rỗng', os.path.basename(image))
        return out
    if mode == 1 or uy.as_int(imp.get('textureType'), 0) == 8:
        s = SpriteSpec(base, image, 'Single')
        s.source = source_key(guid, SINGLE_SPRITE_FILE_ID)
    elif explicit:
        tally.add('texture không ở chế độ Sprite: xuất nguyên ảnh', os.path.basename(image))
        s = SpriteSpec(base, image, 'ảnh')
    else:
        return []
    s.border = _border(imp.get('spriteBorder'))
    s.pivot = _pivot(imp.get('alignment'), imp.get('spritePivot'))
    s.ppu = ppu
    return [s]


# ---------------------------------------------------------------- nguồn: Sprite .asset / SpriteAtlas

def _render_key(value):
    """m_RenderDataKey ({guid: fileID} hoặc {first, second}) -> (guid, fileID)."""
    if not isinstance(value, dict) or not value:
        return None
    if 'first' in value:
        return str(value.get('first')), uy.as_int(value.get('second'))
    k, v = next(iter(value.items()))
    return str(k), uy.as_int(v)


class _Atlases:
    """Cache SpriteAtlas: guid -> {render key: SpriteAtlasData}."""

    def __init__(self, index):
        self.index = index
        self.cache = {}

    def data(self, ref, key):
        guid = uy.ref_guid(ref)
        if not guid or key is None:
            return None
        if guid not in self.cache:
            path = self.index.get(guid) if self.index is not None else None
            table = {}
            if path and os.path.isfile(path):
                try:
                    uf = uy.load(path)
                except UserError:
                    uf = None
                for doc in (uf.of_class(ATLAS_CLASS) if uf else []):
                    for entry in doc.body.get('m_RenderDataMap') or []:
                        if isinstance(entry, dict):
                            k = _render_key(entry.get('first'))
                            if k is not None and isinstance(entry.get('second'), dict):
                                table[k] = entry['second']
            self.cache[guid] = table
        return self.cache[guid].get(key)


def spec_from_sprite(body, index, atlases, tally, label):
    """SpriteSpec của một document Sprite (classID 213), hoặc None (đã đếm vào tally)."""
    name = str(body.get('m_Name') or label)
    rd = body.get('m_RD') if isinstance(body.get('m_RD'), dict) else {}
    data = rd
    atlas_ref = body.get('m_SpriteAtlas')
    if uy.ref_id(atlas_ref):
        found = atlases.data(atlas_ref, _render_key(body.get('m_RenderDataKey')))
        if found is not None:
            data = found
        else:
            tally.add('sprite có m_SpriteAtlas nhưng không đọc được atlas: dùng m_RD', name)
    tex_ref = data.get('texture')
    guid = uy.ref_guid(tex_ref)
    tex = index.get(guid) if (index is not None and guid) else None
    if tex is None:
        tally.add('sprite: không tìm thấy texture (bỏ)', f'{name}: guid {guid}')
        return None
    if not tex.lower().endswith(IMAGE_EXTS):
        tally.add('sprite: texture không phải ảnh đọc được (bỏ)', f'{name}: {os.path.basename(tex)}')
        return None
    s = SpriteSpec(name, tex, 'Sprite .asset' + (' (atlas)' if data is not rd else ''))
    s.from_asset = True
    alpha_guid = uy.ref_guid(data.get('alphaTexture'))
    if alpha_guid:
        s.alpha_texture = index.get(alpha_guid)
        if s.alpha_texture is None:
            tally.add('sprite: không tìm thấy alphaTexture (bỏ alpha riêng)', name)
    s.rect = _rect(body.get('m_Rect'))
    s.settings = uy.as_int(data.get('settingsRaw'), 0)
    s.packed = bool(s.settings & 1) or data is not rd
    dm = uy.as_float(data.get('downscaleMultiplier'), 1.0)
    s.scale = dm if dm > 0 else 1.0
    if s.packed:
        s.tex_rect = _rect(data.get('textureRect'))
        s.offset = _vec2(data.get('textureRectOffset'))
        s.render_data = rd
    s.border = _border(body.get('m_Border'))
    s.pivot = _vec2(body.get('m_Pivot'), (0.5, 0.5))
    s.ppu = uy.as_float(body.get('m_PixelsToUnits'), 100.0) or 100.0
    return s


def specs_from_asset(path, tally, index=None):
    """Sprite (213) hoặc SpriteAtlas (687078895, theo m_PackedSprites) trong một file .asset."""
    uf = uy.load(path)
    if index is None:
        index = guid_index.load(path)
    atlases = _Atlases(index)
    out = []
    base = os.path.splitext(os.path.basename(path))[0]
    guid = guid_index.read_meta_guid(path + '.meta')
    sprites = uf.of_class(SPRITE_CLASS)
    for doc in sprites:
        s = spec_from_sprite(doc.body, index, atlases, tally, base)
        if s is not None:
            if len(sprites) == 1:
                s.file_name = base
            s.source = source_key(guid, doc.file_id)
            out.append(s)
    for doc in uf.of_class(ATLAS_CLASS):
        packed = doc.body.get('m_PackedSprites') or []
        if not packed:
            tally.add('SpriteAtlas không có sprite đã đóng gói (project Unity: dùng texture nguồn)',
                      os.path.basename(path))
        textures = set()
        for ref in packed:
            sp = index.get(uy.ref_guid(ref)) if uy.ref_guid(ref) else None
            if sp is None:
                tally.add('SpriteAtlas: không tìm thấy Sprite theo guid', str(uy.ref_guid(ref)))
                continue
            if sp.lower().endswith(IMAGE_EXTS):
                # .spriteatlas của project Unity: sprite là sub-asset của texture nguồn -> lấy theo .meta
                if sp not in textures:
                    textures.add(sp)
                    out += specs_from_texture(sp, tally)
                continue
            docs = uy.load(sp).of_class(SPRITE_CLASS)
            picked = [d for d in docs if d.file_id == uy.ref_id(ref)] or (docs if len(docs) == 1 else [])
            if not picked:
                tally.add('SpriteAtlas: không tìm thấy Sprite theo fileID', f'{os.path.basename(sp)} &{uy.ref_id(ref)}')
            for d in picked:
                s = spec_from_sprite(d.body, index, atlases, tally, os.path.basename(sp))
                if s is not None:
                    if len(docs) == 1:
                        s.file_name = os.path.splitext(os.path.basename(sp))[0]
                    s.source = source_key(guid_index.read_meta_guid(sp + '.meta'), d.file_id)
                    out.append(s)
    if not uf.of_class(SPRITE_CLASS, ATLAS_CLASS):
        tally.add('file không có Sprite / SpriteAtlas (bỏ)', os.path.basename(path))
    return out


def _sprite_assets_of(image, index):
    """Sprite .asset trong export AssetRipper trỏ vào texture `image` (tìm theo guid)."""
    guid = index.guid_of(image)
    if not guid:
        return []
    needle = guid.encode('ascii')
    out = []
    for path in index.find('.asset'):
        try:
            with open(path, 'rb') as fh:
                if b'--- !u!213 ' not in fh.read(4096):
                    continue
                fh.seek(0)
                if needle in fh.read():
                    out.append(path)
        except OSError as err:
            raise UserError(f'không đọc được {path}: {err}') from None
    return out


def collect(inputs, tally):
    """SpriteSpec từ danh sách đầu vào (ảnh, .meta, .asset, thư mục)."""
    specs = []
    for inp in inputs:
        if not os.path.exists(inp):
            raise UserError(f'không tìm thấy: {inp}')
        path = os.path.abspath(inp)
        if os.path.isdir(path):
            specs += _collect_dir(path, tally)
            continue
        if path.lower().endswith('.meta'):
            path = path[:-5]
            if not os.path.exists(path):
                raise UserError(f'.meta không có asset đi kèm: {inp}')
        low = path.lower()
        if low.endswith(IMAGE_EXTS):
            specs += _texture_specs(path, tally)
        elif low.endswith(('.asset', '.spriteatlas')):
            specs += specs_from_asset(path, tally)
        else:
            raise UserError(f'cần ảnh texture, .meta, Sprite .asset hoặc thư mục: {inp}')
    return _dedupe(specs)


def _dedupe(specs):
    """Bỏ sprite trùng: texture có Sprite .asset trỏ vào (export AssetRipper) thì bỏ sprite đọc từ .meta của nó
    (m_Name của Sprite .asset hay khác tên texture); bỏ bản lặp khi một nguồn được đưa vào nhiều lần."""
    def tex(s):
        return os.path.normcase(os.path.abspath(s.texture))
    from_assets = {tex(s) for s in specs if s.from_asset}
    out, seen = [], set()
    for s in specs:
        if not s.from_asset and tex(s) in from_assets:
            continue
        ident = (tex(s), s.name, s.from_asset, s.file_name, s.rect)
        if ident not in seen:
            seen.add(ident)
            out.append(s)
    return out


def _texture_specs(image, tally, explicit=True):
    """Sprite của texture: export AssetRipper ưu tiên Sprite .asset trỏ vào nó, rồi tới .meta."""
    try:
        index = guid_index.load(image)
    except UserError:
        index = None
    specs = []
    if index is not None and index.kind == 'assetripper-export':
        for sp in _sprite_assets_of(image, index):
            specs += specs_from_asset(sp, tally, index)
    return specs + specs_from_texture(image, tally, explicit)


def _collect_dir(folder, tally):
    specs, seen_tex = [], set()
    sprite_files = []
    for dirpath, dirs, files in os.walk(folder):
        dirs.sort()
        for fn in sorted(files):
            fp = os.path.join(dirpath, fn)
            low = fn.lower()
            if low.endswith('.asset'):
                with open(fp, 'rb') as fh:
                    if b'--- !u!213 ' in fh.read(4096):
                        sprite_files.append(fp)
            elif low.endswith(IMAGE_EXTS):
                seen_tex.add(fp)
    index = None
    if sprite_files:
        index = guid_index.load(sprite_files[0])
    for fp in sprite_files:
        specs += specs_from_asset(fp, tally, index)
    for fp in sorted(seen_tex):
        specs += specs_from_texture(fp, tally, explicit=False)
    return specs


# ---------------------------------------------------------------- cắt ảnh

class _Images:
    """Mở texture (giữ ảnh gần nhất), đổi mode để không mất trong suốt khi cắt."""

    def __init__(self):
        self.key = None
        self.img = None

    def get(self, spec, tally):
        from PIL import Image
        key = (spec.texture, spec.alpha_texture)
        if key == self.key:
            return self.img
        img = Image.open(spec.texture)
        img.load()
        if img.mode == 'P' or img.mode not in ('RGB', 'RGBA', 'L', 'LA'):
            img = img.convert('RGBA')
        elif 'transparency' in img.info and img.mode in ('RGB', 'L'):
            img = img.convert('RGBA')
        if spec.alpha_texture:
            alpha = Image.open(spec.alpha_texture).convert('RGB').getchannel('R')
            if alpha.size != img.size:
                tally.add('alphaTexture khác kích thước texture (co giãn cho khớp)',
                          os.path.basename(spec.alpha_texture))
                alpha = alpha.resize(img.size)
            img = img.convert('RGBA')
            img.putalpha(alpha)
        self.key, self.img = key, img
        return img


def render(spec, images, tally):
    """Ảnh PIL của sprite (khung đủ rect × downscaleMultiplier). Rect rỗng -> UserError."""
    from PIL import Image
    img = images.get(spec, tally)
    tw, th = img.size
    k = spec.scale
    if spec.rect is None:
        spec.rect = (0.0, 0.0, tw / k, th / k)
    x, y, w, h = spec.tex_rect if spec.tex_rect is not None else spec.rect
    # mép rect có sai số float (vd x + w = 1377.00007): làm tròn ra pixel nguyên với dung sai CROP_EPS
    left, right = math.floor(x * k + CROP_EPS), math.ceil((x + w) * k - CROP_EPS)
    y0, y1 = math.floor(y * k + CROP_EPS), math.ceil((y + h) * k - CROP_EPS)
    if left < 0 or y0 < 0 or right > tw or y1 > th:
        tally.add('rect sprite vượt ngoài texture (cắt bớt)', f'{spec.name}: {(x, y, w, h)} trên {tw}x{th}')
        left, y0, right, y1 = max(0, left), max(0, y0), min(tw, right), min(th, y1)
    if right <= left or y1 <= y0:
        raise UserError(f'sprite "{spec.name}": rect rỗng {(x, y, w, h)}')
    crop = img.crop((left, th - y1, right, th - y0))
    rot = spec.rotation
    if rot == ROT_FLIP_H:
        crop = crop.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    elif rot == ROT_FLIP_V:
        crop = crop.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    elif rot == ROT_180:
        crop = crop.transpose(Image.Transpose.ROTATE_180)
    elif rot == ROT_90:
        crop = crop.transpose(Image.Transpose.ROTATE_270)
    elif rot:
        tally.add('packingRotation không biết (giữ nguyên)', f'{spec.name}: {rot}')
    if spec.tight:
        crop = _tight_mask(spec, crop, tally)
    rw, rh = spec.rect[2], spec.rect[3]
    full_w, full_h = int(round(rw * k)), int(round(rh * k))
    ox, oy = spec.offset
    if spec.tex_rect is not None and (crop.size != (full_w, full_h) or ox or oy):
        # lệch đúng 1 px do làm tròn rect lẻ (textureRect = m_Rect) không phải trim: chỉ chỉnh khung, không báo
        if ox or oy or abs(crop.width - full_w) > 1 or abs(crop.height - full_h) > 1:
            tally.add('sprite bị trim trong atlas: dựng lại đủ khung m_Rect', spec.name)
        canvas = Image.new('RGBA' if crop.mode in ('RGB', 'RGBA', 'P') else 'LA', (full_w, full_h))
        px = int(round(ox * k))
        py = full_h - int(round(oy * k)) - crop.height
        canvas.paste(crop.convert(canvas.mode), (px, py))
        crop = canvas
    return crop


def _tight_mask(spec, crop, tally):
    """Đóng gói tight: chỉ giữ pixel nằm trong mesh của sprite (atlas có thể chứa sprite khác trong bounding box)."""
    from PIL import Image, ImageChops, ImageDraw
    try:
        mesh = mesh_decode.decode_mesh(spec.render_data, spec.name, tally=cli.Tally(), label=f'{spec.name} m_RD')
    except UserError as err:
        tally.add('sprite tight: không đọc được mesh để che (giữ nguyên vùng chữ nhật)', f'{spec.name}: {err}')
        return crop
    k = spec.scale
    rw, rh = spec.rect[2], spec.rect[3]
    ox, oy = spec.offset
    pts = [((v[0] * spec.ppu + rw * spec.pivot[0] - ox) * k,
            crop.height - (v[1] * spec.ppu + rh * spec.pivot[1] - oy) * k) for v in mesh.positions]
    mask = Image.new('L', crop.size, 0)
    draw = ImageDraw.Draw(mask)
    for sub in mesh.submeshes:
        idx = sub.indices
        for t in range(0, len(idx) - 2, 3):
            draw.polygon([pts[idx[t]], pts[idx[t + 1]], pts[idx[t + 2]]], fill=255)
    out = crop.convert('RGBA')
    out.putalpha(ImageChops.multiply(out.getchannel('A'), mask))
    return out


# ---------------------------------------------------------------- lệnh

def record_source(meta_path, source):
    """Ghi userData.u2cUnitySprite = `source` vào meta ảnh vừa ghi (PNG vừa ghi đè thì khoá theo nguồn mới;
    nguồn không rõ thì xoá khoá cũ). Trả về True nếu meta đổi."""
    data, fmt = jsonio.read(meta_path)
    if not isinstance(data, dict):
        raise UserError(f'{meta_path}: meta không phải object JSON')
    user = data.get('userData')
    if not isinstance(user, dict):
        user = data['userData'] = {}
    if user.get(SOURCE_KEY) == source:
        return False
    if source is None:
        user.pop(SOURCE_KEY, None)
    else:
        user[SOURCE_KEY] = source
    return jsonio.write(meta_path, data, fmt)


def run(specs, out_dir, project=None, tally=None, log=None):
    """Cắt và ghi PNG (+ meta nếu `project`). Trả về list (đường dẫn, spec)."""
    tally = tally if tally is not None else cli.Tally()
    log = log or (lambda *a: print(*a))
    images = _Images()
    ordered = sorted(specs, key=lambda s: (os.path.normcase(s.texture), s.file_name))
    # tên gốc giữ trước cho mọi sprite, hậu tố _n chỉ dành cho sprite trùng tên
    taken = {sprite_file_name(s.file_name).lower() for s in ordered}
    first = set()
    written = []
    for spec in ordered:
        base = sprite_file_name(spec.file_name)
        if base.lower() in first:
            base = mesh_glb.mesh_unique_name(base, taken, tally, 'trùng tên sprite (thêm hậu tố _n)')
        first.add(base.lower())
        try:
            img = render(spec, images, tally)
        except (UserError, OSError) as err:
            tally.add('sprite không cắt được (bỏ)', f'{spec.name}: {err}')
            continue
        path = os.path.join(out_dir, base + '.png')
        os.makedirs(out_dir, exist_ok=True)          # chỉ tạo thư mục khi có ảnh để ghi
        img.save(path)
        k = spec.scale
        border = tuple(int(round(b * k)) for b in spec.border)
        if k != 1.0:
            tally.add('texture bị thu nhỏ (downscaleMultiplier): PNG và border theo kích thước thật', spec.name)
        line = (f'  {base}.png <- {os.path.basename(spec.texture)} [{spec.origin}'
                f'{"" if spec.name == spec.file_name else ", " + spec.name}] {img.size[0]}x{img.size[1]}')
        if any(border):
            line += f' border(l,b,r,t)={border}'
        if project is not None:
            rel = project.rel(path)
            res = project.write_image_meta(rel, width=img.size[0], height=img.size[1], border=border,
                                           has_alpha=img.mode in ('RGBA', 'LA'), pixels_to_unit=spec.ppu,
                                           pivot=spec.pivot)
            action = res.action
            if record_source(res.path, spec.source) and action == 'unchanged':
                action = 'updated'
            line += f', meta {mesh_glb.meta_action(action)}'
            if res.kept:
                line += f' (giữ chỉnh sửa: {", ".join(res.kept[:3])})'
        log(line)
        written.append((path, spec))
    return written


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py sprites',
        description='Cắt Sprite Unity ra PNG: spriteSheet trong .meta của texture, Sprite .asset của AssetRipper '
                    '(kể cả trong atlas: textureRect, xoay, tight, downscaleMultiplier). Ghi vào assets/ của dự án '
                    'Cocos thì kèm .meta có border 9-slice.',
        epilog='Ví dụ: u2c.py sprites <Texture2D/UI.png> --out <dự án>/assets/3.Sprites/Gameplay/Misc | '
               'u2c.py sprites <Assets> --out <thư mục> --names "Btn*" Logo')
    parser.add_argument('inputs', nargs='+', metavar='nguồn',
                        help='ảnh texture, .meta của nó, Sprite/SpriteAtlas .asset, hoặc thư mục để quét')
    parser.add_argument('--out', required=True, help='thư mục ghi PNG')
    parser.add_argument('--names', nargs='+', metavar='TÊN', help='chỉ xuất sprite có tên khớp (nhận *, ?)')
    parser.add_argument('--project', help='dự án Cocos (thư mục có assets/): ghi .meta; mặc định tự tìm từ --out')
    args = parser.parse_args(argv)

    if os.path.isfile(args.out):
        raise UserError(f'--out phải là thư mục: {args.out}')
    tally = cli.Tally()
    specs = collect(args.inputs, tally)
    if args.names:
        keep = []
        for pat in args.names:
            hit = [s for s in specs if fnmatch.fnmatchcase(s.name, pat) or fnmatch.fnmatchcase(s.file_name, pat)]
            if not hit:
                tally.add('không có sprite khớp tên', pat)
            keep += [s for s in hit if s not in keep]
        specs = keep
    if not specs:
        sys.stdout.flush()
        tally.report()
        print('Lỗi: không có sprite nào để xuất.', file=sys.stderr)
        return 1
    import PIL  # noqa: F401  (thiếu Pillow -> exit 3 trước khi tạo thư mục)
    project = mesh_glb.mesh_project(os.path.join(args.out, 'x.png'), args.project)
    written = run(specs, args.out, project, tally)
    print(f'đã ghi {len(written)} PNG vào {mesh_glb.mesh_show(args.out, project.root if project else None)}')
    sys.stdout.flush()
    tally.report()
    return 0 if written else 1
