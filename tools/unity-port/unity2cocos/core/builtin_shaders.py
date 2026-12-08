"""Bảng asset built-in của Unity (shader, material, mesh) dùng chung, tra theo (guid, fileID) hoặc theo tên;
đọc tên + khối Properties của file .shader; chọn property màu/texture chính như Material.color/mainTexture.

Gộp từ: bảng BUILTIN của unity_scan (phiên port), docs/06 §3.4, SHADER_FAMILY + LEGACY_PARTICLE của
gen_materials và LEGACY của fx_prefabs (các tool port cũ).

- guid `0000000000000000f000000000000000` = unity_builtin_extra (shader, material built-in);
  guid `0000000000000000e000000000000000` = unity default resources (mesh primitive, font).
- `verified=True`: tên đã đối chiếu với danh sách shader trong LunaTemp/project-config.json của project
  thật (vật liệu có trong bản build). `verified=False`: chỉ có từ một nguồn, tên/kỹ thuật chưa chắc.
- 202 các nguồn cũ ghi khác nhau ("Alpha Blended Premultiply" / alpha-blend / add); hai project Luna có
  vật liệu 202 trong build đều liệt kê "Legacy Shaders/Particles/Additive (Soft)", nên lấy tên đó.
- Shader của package (URP...) không có fileID cố định: guid_index tra ra file .shader trong
  Library/PackageCache; ở đây chỉ có họ (family) tra theo tên.

family: 'standard' (Standard / URP Lit), 'lambert' (họ Legacy Diffuse), 'vertexlit', 'simple-lit',
'baked-lit', 'unlit', 'sprite', 'ui', 'particle', 'skybox'.
particle_tech: technique của builtin-particle Cocos ('add', 'alpha-blend', 'add-smooth',
'add-multiply', 'premultiply-blend').
"""
import re
from collections import namedtuple

from . import unity_yaml as uy

BUILTIN_EXTRA_GUID = '0000000000000000f000000000000000'
DEFAULT_RESOURCES_GUID = '0000000000000000e000000000000000'
BUILTIN_GUIDS = (BUILTIN_EXTRA_GUID, DEFAULT_RESOURCES_GUID)

Builtin = namedtuple('Builtin', 'guid file_id name kind family particle_tech verified note')

_F, _E = BUILTIN_EXTRA_GUID, DEFAULT_RESOURCES_GUID

_ROWS = [
    # guid, fileID, tên, loại, họ, tech particle, đã xác minh, ghi chú
    (_F, 45, 'Standard (Specular setup)', 'shader', 'standard', None, True, ''),
    (_F, 46, 'Standard', 'shader', 'standard', None, True, ''),
    (_F, 2, 'Legacy Shaders/Bumped Diffuse', 'shader', 'lambert', None, False,
     'suy từ project-config Luna (vật liệu 2 trong build, có Bumped Diffuse)'),
    (_F, 3, None, 'shader', 'lambert', None, False, 'họ lấy từ SHADER_FAMILY (gen_materials), chưa rõ tên'),
    (_F, 4, None, 'shader', 'lambert', None, False, 'họ lấy từ SHADER_FAMILY (gen_materials), chưa rõ tên'),
    (_F, 5, 'Legacy Shaders/Diffuse Detail', 'shader', 'lambert', None, False, 'theo ghi chú gen_materials'),
    (_F, 6, 'Legacy Shaders/VertexLit', 'shader', 'vertexlit', None, False, 'theo ghi chú gen_materials'),
    (_F, 7, 'Legacy Shaders/Diffuse', 'shader', 'lambert', None, True, ''),
    (_F, 10, None, 'shader', 'lambert', None, False,
     'họ lấy từ SHADER_FAMILY (gen_materials); vật liệu có _Illum (họ Self-Illumin?)'),
    (_F, 103, 'Skybox/Cubemap', 'shader', 'skybox', None, True, ''),
    (_F, 104, 'Skybox/6 Sided', 'shader', 'skybox', None, False, 'suy từ property _FrontTex/_BackTex...'),
    (_F, 106, 'Skybox/Procedural', 'shader', 'skybox', None, True, ''),
    (_F, 108, 'Skybox/Panoramic', 'shader', 'skybox', None, False,
     'suy từ keyword _MAPPING_LATITUDE_LONGITUDE_LAYOUT + _ImageType/_Layout/_Mapping'),
    (_F, 200, 'Legacy Shaders/Particles/Additive', 'shader', 'particle', 'add', True, ''),
    (_F, 201, None, 'shader', 'particle', 'add-multiply', False, 'tech theo LEGACY_PARTICLE (gen_materials)'),
    (_F, 202, 'Legacy Shaders/Particles/Additive (Soft)', 'shader', 'particle', 'add-smooth', True,
     'nguồn cũ ghi sai: unity_scan "Alpha Blended Premultiply", gen_materials alpha-blend'),
    (_F, 203, 'Legacy Shaders/Particles/Alpha Blended', 'shader', 'particle', 'alpha-blend', True, ''),
    (_F, 204, None, 'shader', 'particle', 'premultiply-blend', False, 'tech theo LEGACY_PARTICLE (gen_materials)'),
    (_F, 205, None, 'shader', 'particle', 'add-multiply', False, 'tech theo LEGACY_PARTICLE (gen_materials)'),
    (_F, 206, None, 'shader', 'particle', 'add-smooth', False, 'tech theo LEGACY_PARTICLE (gen_materials)'),
    (_F, 207, None, 'shader', 'particle', 'alpha-blend', False, 'tech theo LEGACY_PARTICLE (gen_materials)'),
    (_F, 210, 'Particles/Standard Surface', 'shader', 'particle', None, True, 'tech theo _Mode/_SrcBlend/_DstBlend'),
    (_F, 211, 'Particles/Standard Unlit', 'shader', 'particle', None, True, 'tech theo _Mode/_SrcBlend/_DstBlend'),
    (_F, 10720, 'Mobile/Particles/Additive', 'shader', 'particle', 'add', True, ''),
    (_F, 10721, 'Mobile/Particles/Alpha Blended', 'shader', 'particle', 'alpha-blend', True, ''),
    (_F, 10750, 'Unlit/Transparent', 'shader', 'unlit', None, True, ''),
    (_F, 10751, 'Unlit/Transparent Cutout', 'shader', 'unlit', None, True, ''),
    (_F, 10752, 'Unlit/Texture', 'shader', 'unlit', None, True, ''),
    (_F, 10755, 'Unlit/Color', 'shader', 'unlit', None, False, 'theo unity_scan và docs/06 §3.4'),
    (_F, 10753, 'Sprites/Default', 'shader', 'sprite', None, True, ''),
    (_F, 10760, 'UI/Unlit/Transparent', 'shader', 'ui', None, True, ''),
    (_F, 10764, 'UI/Lit/Transparent', 'shader', 'ui', None, True, ''),
    (_F, 10770, 'UI/Default', 'shader', 'ui', None, True, ''),
    # material built-in (họ = họ shader của material đó)
    (_F, 10301, 'Default-Particle', 'material', 'particle', None, False, 'theo unity_scan'),
    (_F, 10303, 'Default-Material', 'material', 'standard', None, False, 'theo unity_scan'),
    (_F, 10304, 'Default-Skybox', 'material', 'skybox', None, True, 'Skybox/Procedural (docs/06 §3.4)'),
    (_F, 10308, 'Default-ParticleSystem', 'material', 'particle', None, False, 'theo unity_scan'),
    (_F, 10754, 'Sprites-Default', 'material', 'sprite', None, True, ''),
    # sprite / font / texture built-in (tên suy từ ngữ cảnh trên project thật)
    (_F, 10905, 'UISprite', 'sprite', None, None, False, 'm_Sprite mặc định của Image uGUI'),
    (_F, 10907, 'Background', 'sprite', None, None, False, 'sprite nền mặc định của Slider uGUI'),
    (_E, 10102, 'Arial', 'font', None, None, False, 'm_Font mặc định của Text uGUI'),
    (_E, 10001, 'Soft', 'texture', None, None, False, 'm_SpotCookie mặc định của RenderSettings'),
    # mesh primitive
    (_E, 10202, 'Cube', 'mesh', None, None, True, ''),
    (_E, 10206, 'Cylinder', 'mesh', None, None, True, ''),
    (_E, 10207, 'Sphere', 'mesh', None, None, True, ''),
    (_E, 10208, 'Capsule', 'mesh', None, None, True, ''),
    (_E, 10209, 'Plane', 'mesh', None, None, True, ''),
    (_E, 10210, 'Quad', 'mesh', None, None, True, ''),
]

# Shader package URP: tên lấy từ dòng `Shader "..."` trong com.unity.render-pipelines.universal.
_NAMED = [
    ('Universal Render Pipeline/Lit', 'standard'),
    ('Universal Render Pipeline/Complex Lit', 'standard'),
    ('Universal Render Pipeline/Simple Lit', 'simple-lit'),
    ('Universal Render Pipeline/Baked Lit', 'baked-lit'),
    ('Universal Render Pipeline/Unlit', 'unlit'),
    ('Universal Render Pipeline/Particles/Lit', 'particle'),
    ('Universal Render Pipeline/Particles/Simple Lit', 'particle'),
    ('Universal Render Pipeline/Particles/Unlit', 'particle'),
    ('Universal Render Pipeline/2D/Sprite-Lit-Default', 'sprite'),
    ('Universal Render Pipeline/2D/Sprite-Unlit-Default', 'sprite'),
]

TABLE = [Builtin(*row) for row in _ROWS] + [Builtin(None, None, name, 'shader', fam, None, True, 'package URP')
                                           for name, fam in _NAMED]
_BY_REF = {(b.guid, b.file_id): b for b in TABLE if b.guid}
_BY_NAME = {}
for _b in TABLE:
    if _b.name and _b.name.lower() not in _BY_NAME:
        _BY_NAME[_b.name.lower()] = _b

# Bảng dạng cũ để code port từ các tool cũ (gen_materials, fx_prefabs) dùng lại.
SHADER_FAMILY = {b.file_id: b.family for b in TABLE
                 if b.guid == BUILTIN_EXTRA_GUID and b.kind == 'shader' and b.family in ('standard', 'lambert', 'vertexlit')}
LEGACY_PARTICLE = {b.file_id: b.particle_tech for b in TABLE
                   if b.guid == BUILTIN_EXTRA_GUID and b.particle_tech and 200 <= b.file_id <= 209}


def is_builtin_guid(guid):
    return guid in BUILTIN_GUIDS


def lookup(guid, file_id):
    """Builtin của reference (guid, fileID), hoặc None. Nhận fileID dạng chuỗi."""
    try:
        fid = int(file_id)
    except (TypeError, ValueError):
        return None
    return _BY_REF.get((guid, fid))


def lookup_ref(ref):
    """Builtin của dict reference {fileID, guid}, hoặc None."""
    if not isinstance(ref, dict):
        return None
    return lookup(ref.get('guid'), ref.get('fileID'))


def by_name(name):
    """Builtin theo tên shader/material Unity (không phân biệt hoa thường), hoặc None."""
    if not name:
        return None
    return _BY_NAME.get(str(name).strip().lower())


def family(guid=None, file_id=None, name=None):
    """Họ shader theo (guid, fileID) hoặc theo tên; None nếu không biết."""
    entry = lookup(guid, file_id) if guid else None
    if entry is None and name:
        entry = by_name(name)
    return entry.family if entry else None


# ---------------------------------------------------------------- file .shader (ShaderLab)

ShaderProp = namedtuple('ShaderProp', 'name display type attributes')
ShaderProp.__doc__ = """Một property trong khối Properties: tên (_BaseColor), tên hiển thị, kiểu (Color, 2D,
Range(0, 1)...), attributes (list chuỗi không có ngoặc vuông: 'MainColor', 'HDR', 'Toggle(_EMISSION)')."""

ShaderInfo = namedtuple('ShaderInfo', 'name properties family builtin path')
ShaderInfo.__doc__ = """Thông tin shader của một material: name (None nếu không biết), properties (list ShaderProp,
None nếu không đọc được: shader built-in, Shader Graph), family (họ theo bảng, None nếu không biết),
builtin (True nếu là asset built-in), path (file .shader/.shadergraph, None nếu built-in)."""

_COMMENT_RE = re.compile(r'"(?:\\.|[^"\\\n])*"|//[^\n]*|/\*.*?\*/', re.S)
_SHADER_NAME_RE = re.compile(r'^[ \t]*Shader\s*"([^"]+)"', re.M)
_PROPERTIES_RE = re.compile(r'\bProperties\s*\{')
_PROP_RE = re.compile(r'((?:\[[^\]\n]*\]\s*)*)([A-Za-z_][A-Za-z0-9_]*)\s*\(\s*"([^"]*)"\s*,\s*'
                      r'([A-Za-z0-9]+(?:\s*\([^)]*\))?)\s*\)')
_ATTR_RE = re.compile(r'\[([^\]\n]*)\]')


def _strip_comments(text):
    return _COMMENT_RE.sub(lambda m: m.group(0) if m.group(0).startswith('"') else ' ', text)


def parse_shader_source(text):
    """Text ShaderLab -> (tên shader hoặc None, [ShaderProp]) theo dòng `Shader "..."` và khối Properties."""
    src = _strip_comments(text)
    m = _SHADER_NAME_RE.search(src)
    name = m.group(1) if m else None
    props = []
    pm = _PROPERTIES_RE.search(src, m.end() if m else 0)
    if pm:
        depth, i = 1, pm.end()
        while i < len(src) and depth:
            ch = src[i]
            if ch == '"':
                j = src.find('"', i + 1)
                i = len(src) if j < 0 else j
            elif ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
            i += 1
        block = src[pm.end():i - 1]
        for pm2 in _PROP_RE.finditer(block):
            attrs = [a.strip() for a in _ATTR_RE.findall(pm2.group(1))]
            props.append(ShaderProp(pm2.group(2), pm2.group(3), re.sub(r'\s+', ' ', pm2.group(4)), attrs))
    return name, props


def read_shader_file(path):
    """ShaderInfo của file .shader (text ShaderLab). Không có file / file nhị phân -> cli.UserError."""
    name, props = parse_shader_source(uy.read_text(path))
    return ShaderInfo(name, props, family(name=name) if name else None, False, path)


def _prop_items(props):
    for p in props:
        if hasattr(p, 'name'):
            yield p.name, list(getattr(p, 'attributes', None) or [])
        else:
            yield p[0], list(p[1] or []) if len(p) > 1 else []


def _main_property(props, attribute, fallbacks, builtin):
    if props is None:
        return builtin
    names = []
    for name, attrs in _prop_items(props):
        if any(a.split('(')[0].strip() == attribute for a in attrs):
            return name
        names.append(name)
    return next((f for f in fallbacks if f in names), None)


# ShaderPropertyFlags của Unity (m_ParsedForm.m_PropInfo.m_Props[i].m_Flags trong bản build)
PROP_FLAG_ATTRIBUTES = ((1, 'HideInInspector'), (2, 'PerRendererData'), (4, 'NoScaleOffset'), (8, 'Normal'),
                        (16, 'HDR'), (32, 'Gamma'), (128, 'MainTexture'), (256, 'MainColor'))


def flag_attributes(flags):
    """m_Flags (ShaderPropertyFlags) của property trong shader đã build -> list attribute ('MainColor'...)."""
    try:
        f = int(flags or 0)
    except (TypeError, ValueError):
        return []
    return [name for bit, name in PROP_FLAG_ATTRIBUTES if f & bit]


def main_color_property(props):
    """Tên property màu chính của material (docs/06 §5.1): property có [MainColor]; không có thì '_BaseColor',
    rồi '_Color', nếu shader khai báo; không có cái nào -> None. props=None (không đọc được shader, vd shader
    built-in) -> '_Color'.

    props: list ShaderProp, hoặc cặp (tên, [attribute]) (bản build: attribute lấy từ m_Flags qua
    flag_attributes). _BaseColor đứng trước _Color vì URP Lit/TCP2 còn khai báo _Color [HideInInspector] (giá
    trị cũ), và shader do AssetRipper dịch ngược bỏ mất [MainColor].
    """
    return _main_property(props, 'MainColor', ('_BaseColor', '_Color'), '_Color')


def main_texture_property(props):
    """Như main_color_property cho texture chính: [MainTexture], rồi '_BaseMap', rồi '_MainTex'."""
    return _main_property(props, 'MainTexture', ('_BaseMap', '_MainTex'), '_MainTex')
