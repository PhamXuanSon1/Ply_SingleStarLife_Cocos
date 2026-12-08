"""Lệnh `project-scan`: quét một lần project Unity / export AssetRipper (docs/06 §3.1, §4.1, §4.3, §5.1).

    u2c.py project-scan <project Unity | export AssetRipper | đường dẫn bất kỳ bên trong> [scene] [--deps]

In: Unity version, color space, mức quality **thật sự dùng** và render pipeline theo §5.1 (export: m_CurrentQuality;
project: m_PerPlatformDefaultQuality.Android; mức quality thắng GraphicsSettings), URP asset (HDR, bóng, renderer,
feature, volume profile), packages, scene trong build, Luna; với scene: RenderSettings (ambient, fog, skybox),
lightmap, đèn (kể cả m_Shadows.m_Type / m_Strength), camera (+ URP camera data, renderer riêng theo
m_RendererIndex), Volume, closure tham chiếu, shader của vật liệu, field override của prefab instance (trừ
transform/tên/active), UnityEvent (scene + prefab) và animation event.

API dùng lại: read_settings, select_quality, pipeline_info, renderer_info, light_info, camera_info, render_settings,
closure.
"""
import argparse
import collections
import glob
import json
import os
import re
import sys

from ..core import builtin_shaders
from ..core import cli
from ..core import color
from ..core import guid_index
from ..core import rotmath
from ..core import unity_tree
from ..core import unity_yaml as uy
from . import _common as cm

AMBIENT_MODES = {0: 'Skybox', 1: 'Trilight (Gradient)', 2: 'Equator?', 3: 'Flat (Color)', 4: 'Custom'}
FOG_MODES = {1: 'Linear', 2: 'Exponential', 3: 'ExponentialSquared'}
LIGHT_TYPES = {0: 'Spot', 1: 'Directional', 2: 'Point', 3: 'Area (Rectangle)', 4: 'Disc'}
SHADOW_TYPES = {0: 'không bóng', 1: 'Hard', 2: 'Soft'}
LIGHTMAPPING = {1: 'Mixed', 2: 'Baked', 4: 'Realtime'}
CLEAR_FLAGS = {1: 'Skybox', 2: 'SolidColor', 3: 'Depth only', 4: 'Nothing'}
RENDERING_MODES = {0: 'Forward', 1: 'Deferred', 2: 'Forward+', 3: 'Deferred+'}
BUILTIN_SHADOWS = {0: 'Disable', 1: 'Hard only', 2: 'Hard and Soft'}
FOLLOW = ('.unity', '.prefab', '.mat', '.asset', '.controller', '.overridecontroller', '.playable', '.spriteatlas',
          '.spriteatlasv2', '.rendertexture', '.lighting', '.anim', '.mask', '.physicmaterial', '.flare',
          '.guiskin', '.fontsettings', '.mixer', '.terrainlayer', '.brush', '.cubemap')
REF_RE = re.compile(r'fileID:\s*(-?\d+),\s*guid:\s*([0-9a-fA-F]{32})')
# propertyPath của override chỉ là vị trí / tên / active (không phải logic)
TRANSFORM_PATHS = ('m_LocalPosition', 'm_LocalRotation', 'm_LocalScale', 'm_LocalEulerAnglesHint', 'm_RootOrder',
                   'm_AnchorMin', 'm_AnchorMax', 'm_AnchoredPosition', 'm_SizeDelta', 'm_Pivot', 'm_Name',
                   'm_IsActive', 'm_ConstrainProportionsScale')
CLOSURE_GROUPS = ('.cs', '.cs(package)', '.dll', '.shader', '.shadergraph', '.mat', '.prefab', '.asset',
                  '.controller', '.anim', '.png', '.jpg', '.psd', '.tga', '.fbx', '.wav', '.mp3', '.ogg', '.ttf',
                  '.otf')
PACKAGES = (('com.unity.render-pipelines.universal', 'URP'), ('com.unity.textmeshpro', 'TextMeshPro'),
            ('com.unity.ugui', 'uGUI'), ('com.unity.addressables', 'Addressables'),
            ('com.unity.inputsystem', 'Input System'), ('com.unity.postprocessing', 'Post Processing v2'),
            ('com.unity.visualeffectgraph', 'VFX Graph'), ('com.unity.shadergraph', 'Shader Graph'),
            ('com.unity.timeline', 'Timeline'), ('com.unity.cinemachine', 'Cinemachine'),
            ('uk.lunalabs.luna', 'Luna'), ('com.unity.playworks.upp', 'Playworks'),
            ('com.demigiant.dotween', 'DOTween'), ('com.esotericsoftware.spine', 'Spine'))


# ---------------------------------------------------------------- ProjectSettings

def read_settings(root, name, tally=None):
    """Body document đầu của ProjectSettings/<name> (dict), hoặc None (đếm vào tally)."""
    p = os.path.join(root, 'ProjectSettings', name)
    if not os.path.isfile(p):
        if tally is not None:
            tally.add('thiếu file ProjectSettings', name)
        return None
    try:
        if name.endswith('.txt'):
            value = uy.load_yaml(p)
            return value if isinstance(value, dict) else {}
        uf = uy.load(p)
    except cli.UserError as err:
        if tally is not None:
            tally.add('không đọc được ProjectSettings', f'{name}: {err}')
        return None
    return uf.docs[0].body if uf.docs else {}


def select_quality(quality, kind):
    """§5.1: (chỉ số, dict mức, lý do) của mức quality thật sự dùng.

    Export (bản build): m_CurrentQuality (build chỉ giữ các mức của Android).
    Project Unity: m_PerPlatformDefaultQuality.Android (đếm từ 0), không dùng m_CurrentQuality (mức đang chọn trong
    editor); thiếu / ngoài phạm vi thì lùi về m_CurrentQuality và ghi lý do.
    """
    levels = [lv for lv in (quality or {}).get('m_QualitySettings') or [] if isinstance(lv, dict)]
    current = uy.as_int((quality or {}).get('m_CurrentQuality'), 0)
    if not levels:
        return None, None, 'QualitySettings không có mức nào'
    if kind == 'assetripper-export':
        idx, why = current, 'export: m_CurrentQuality'
    else:
        per = (quality or {}).get('m_PerPlatformDefaultQuality')
        android = per.get('Android') if isinstance(per, dict) else None
        if android is None:
            idx, why = current, 'project: không có m_PerPlatformDefaultQuality.Android, lùi về m_CurrentQuality'
        else:
            idx, why = uy.as_int(android, 0), 'project: m_PerPlatformDefaultQuality.Android'
            if not 0 <= idx < len(levels):
                why = (f'project: m_PerPlatformDefaultQuality.Android = {idx} ngoài phạm vi, '
                       f'lùi về m_CurrentQuality')
                idx = current
    if not 0 <= idx < len(levels):
        why += f' ({idx} ngoài phạm vi, lấy mức 0)'
        idx = 0
    return idx, levels[idx], why


def _asset_body(idx, ref, tally, what):
    """(đường dẫn, UnityFile, body MonoBehaviour chính) của asset được tham chiếu; thiếu -> (None, None, None)."""
    guid = uy.ref_guid(ref)
    if not guid or not uy.ref_id(ref):
        return None, None, None
    path = idx.get(guid) if idx is not None else None
    if not path or not os.path.isfile(path):
        if tally is not None:
            tally.add(f'không tìm thấy {what}', guid)
        return None, None, None
    try:
        uf = uy.load(path)
    except cli.UserError as err:
        if tally is not None:
            tally.add(f'không đọc được {what}', f'{os.path.basename(path)}: {err}')
        return path, None, None
    main = uf.get(uy.ref_id(ref)) or (uf.docs[0] if uf.docs else None)
    return path, uf, (main.body if main is not None else {})


def renderer_info(idx, refs, index, tally=None):
    """§5.1: renderer data thứ `index` của URP asset -> dict (path, index, mode, features [(tên, class, bật)], name),
    hoặc None khi chỉ số ngoài phạm vi / không đọc được (đếm vào tally)."""
    if not 0 <= index < len(refs):
        if tally is not None:
            tally.add('chỉ số renderer ngoài m_RendererDataList', index)
        return None
    rpath, ruf, rbody = _asset_body(idx, refs[index], tally, 'renderer data')
    if rbody is None:
        return None
    feats = []
    for ref in rbody.get('m_RendererFeatures') or []:
        fdoc = ruf.get(uy.ref_id(ref) or 0) if ruf is not None else None
        if fdoc is None:
            if tally is not None:
                tally.add('renderer feature không tìm thấy trong file renderer',
                          f'{os.path.basename(rpath)} &{uy.ref_id(ref)}')
            continue
        fb = fdoc.body
        script = fb.get('m_Script')
        cls = idx.describe_script(script) if (idx is not None and isinstance(script, dict)) else '?'
        feats.append((fb.get('m_Name') or '', cls, uy.as_bool(fb.get('m_Active'), True)))
    return {'path': rpath, 'index': index, 'mode': rbody.get('m_RenderingMode'), 'features': feats,
            'name': rbody.get('m_Name')}


def pipeline_info(root, kind, idx, tally=None):
    """§5.1: dict mô tả pipeline thật sự dùng.

    Khoá: color_space, quality_levels [(tên, ref pipeline)], quality_index, quality_name, quality_reason,
    quality (dict mức), pipeline ('Built-in' | 'URP/SRP'), pipeline_source, pipeline_ref, pipeline_path,
    urp (dict field URP asset | None), renderer (renderer_info của m_DefaultRendererIndex | None), renderer_refs,
    default_renderer, lights_linear, lights_color_temperature, global_settings_path.
    """
    out = {}
    ps = read_settings(root, 'ProjectSettings.asset', tally) or {}
    gs = read_settings(root, 'GraphicsSettings.asset', tally) or {}
    qs = read_settings(root, 'QualitySettings.asset', tally) or {}
    out['color_space'] = color.color_space(ps.get('m_ActiveColorSpace', 0)) if ps else None
    out['active_color_space'] = ps.get('m_ActiveColorSpace')
    out['product'] = ps.get('productName')
    out['company'] = ps.get('companyName')
    ident = ps.get('applicationIdentifier')
    out['android_id'] = ident.get('Android') if isinstance(ident, dict) else None
    levels = [lv for lv in qs.get('m_QualitySettings') or [] if isinstance(lv, dict)]
    out['quality_levels'] = [(lv.get('name'), lv.get('customRenderPipeline')) for lv in levels]
    qi, level, why = select_quality(qs, kind)
    out['quality_index'], out['quality'], out['quality_reason'] = qi, level, why
    out['quality_name'] = level.get('name') if level else None
    level_rp = (level or {}).get('customRenderPipeline')
    graphics_rp = gs.get('m_CustomRenderPipeline')
    if uy.ref_id(level_rp):
        out['pipeline_ref'], out['pipeline_source'] = level_rp, f'QualitySettings mức {qi}'
    elif uy.ref_id(graphics_rp):
        out['pipeline_ref'], out['pipeline_source'] = graphics_rp, 'GraphicsSettings.m_CustomRenderPipeline'
    else:
        out['pipeline_ref'], out['pipeline_source'] = None, 'QualitySettings + GraphicsSettings đều {fileID: 0}'
    out['pipeline'] = 'URP/SRP' if out['pipeline_ref'] else 'Built-in'
    out['lights_linear'] = gs.get('m_LightsUseLinearIntensity')
    out['lights_color_temperature'] = gs.get('m_LightsUseColorTemperature')
    out['urp'] = out['renderer'] = None
    out['renderer_refs'], out['default_renderer'] = [], 0
    out['pipeline_path'] = out['global_settings_path'] = None
    if out['pipeline_ref']:
        path, uf, body = _asset_body(idx, out['pipeline_ref'], tally, 'asset render pipeline')
        out['pipeline_path'] = path
        if body:
            out['urp'] = body
            rlist = body.get('m_RendererDataList') or []
            out['renderer_refs'] = rlist if isinstance(rlist, list) else []
            ri = uy.as_int(body.get('m_DefaultRendererIndex'), 0)
            out['default_renderer'] = ri
            out['renderer'] = renderer_info(idx, out['renderer_refs'], ri, tally)
    for key in ('m_SRPDefaultSettings', 'm_RenderPipelineGlobalSettingsMap'):
        mp = gs.get(key)
        if isinstance(mp, dict):
            for ref in mp.values():
                if uy.ref_guid(ref) and idx is not None:
                    out['global_settings_path'] = idx.get(uy.ref_guid(ref))
    return out


# ---------------------------------------------------------------- scene

def _color_text(c, squared=False):
    rgba = color.rgba(c)
    s = f'{cm.vec(rgba[:3])} ×255 {cm.vec(cm.color255(rgba)[:3], 0)}'
    if not cm.finite(rgba):
        return s + ' (Infinity/NaN)'
    if any(v > 1.0 for v in rgba[:3]):
        s += ' (HDR > 1, ×255 bị kẹp)'
    if squared:
        sq = tuple(v * v for v in rgba[:3])
        s += f' | bình phương ×255 {cm.vec(cm.color255(sq + (1.0,))[:3], 0)}'
        m = max(sq)
        if m > 1.0:
            # §5.6: ×255 bị kẹp làm mất phần > 1 -> tách thành màu (kênh lớn nhất = 1) × hệ số vào skyIllum
            norm = tuple(v / m for v in sq)
            s += (f' (bình phương {cm.vec(sq)} > 1: = màu ×255 {cm.vec(cm.color255(norm + (1.0,))[:3], 0)} '
                  f'× {cm.num(m)}, nhân {cm.num(m)} vào skyIllum)')
    return s


def render_settings(uf, idx, tree):
    """Dòng mô tả RenderSettings (!u!104) + LightmapSettings (!u!157) của scene."""
    lines = []
    docs = uf.of_class(104)
    if not docs:
        return ['  (scene không có RenderSettings)']
    rs = docs[0].body
    mode = uy.as_int(rs.get('m_AmbientMode'), 0)
    lines.append(f'  ambient: {AMBIENT_MODES.get(mode, mode)} (m_AmbientMode {mode}), '
                 f'm_AmbientIntensity {cm.num(uy.as_float(rs.get("m_AmbientIntensity"), 1.0))}')
    for key in ('m_AmbientSkyColor', 'm_AmbientEquatorColor', 'm_AmbientGroundColor'):
        if isinstance(rs.get(key), dict):
            lines.append(f'    {key}: {_color_text(rs[key], squared=True)}')
    if mode in (1, 3):
        lines.append('    §5.6: ambient bình phương rồi nhân k (Flat: skyColor = groundAlbedo = k × Sky²; Trilight: '
                     'sky = k × Sky², ground = k × Ground², dời theo Equator); đừng nhân m_AmbientIntensity')
    elif mode == 0:
        lines.append('    §5.6: ambient Skybox -> đo pixel trên ảnh gốc rồi fit')
    sky = rs.get('m_SkyboxMaterial')
    if uy.ref_id(sky):
        label = cm.ref_label(sky, idx, tree)
        lines.append(f'  skybox: {label}')
    else:
        lines.append('  skybox: không có ({fileID: 0})')
    fog = uy.as_bool(rs.get('m_Fog'))
    fmode = uy.as_int(rs.get('m_FogMode'), 3)
    lines.append(f'  fog: {"BẬT" if fog else "tắt"} (m_Fog {rs.get("m_Fog")}), mode {FOG_MODES.get(fmode, fmode)} '
                 f'({fmode}), màu {_color_text(rs.get("m_FogColor") or {})}, density '
                 f'{cm.num(uy.as_float(rs.get("m_FogDensity")))}, linear {cm.num(uy.as_float(rs.get("m_LinearFogStart")))}'
                 f'..{cm.num(uy.as_float(rs.get("m_LinearFogEnd")))}')
    if fog and fmode in (2, 3):
        lines.append('    §5.6: Exp/Exp2 -> fogStart 0, fogAtten 4, density = m_FogDensity')
    lines.append(f'  phản xạ: m_DefaultReflectionMode {rs.get("m_DefaultReflectionMode")} (0 Skybox, 1 Custom), '
                 f'm_ReflectionIntensity {rs.get("m_ReflectionIntensity")}, m_ReflectionBounces '
                 f'{rs.get("m_ReflectionBounces")}')
    if isinstance(rs.get('m_SubtractiveShadowColor'), dict):
        lines.append(f'  m_SubtractiveShadowColor: {_color_text(rs["m_SubtractiveShadowColor"])}')
    sun = uy.ref_id(rs.get('m_Sun'))
    if sun:
        node = tree.node_of(sun) if tree is not None else None
        lines.append(f'  m_Sun: {node.path() if node is not None else "&" + str(sun)}')
    lm = uf.of_class(157)
    if lm:
        lb = lm[0].body
        lda = lb.get('m_LightingDataAsset')
        default = uy.ref_guid(lda) == builtin_shaders.BUILTIN_EXTRA_GUID and uy.ref_id(lda) == 20201
        if uy.ref_id(lda) and not default:
            lines.append(f'  lightmap: m_LightingDataAsset -> {cm.ref_label(lda, idx, tree)}; '
                         f'có texture Lightmap-* thì export lightmap dạng Image và hỏi người dùng (§5.1)')
        else:
            lines.append('  lightmap: không (m_LightingDataAsset mặc định / {fileID: 0})')
    return lines


def light_info(comp):
    """dict field của Light (!u!108): type, color, intensity, range, spot_angle, shadow_type, shadow_strength,
    lightmapping, color_temperature, use_color_temperature, render_mode, bounce."""
    b = comp.body
    sh = b.get('m_Shadows') if isinstance(b.get('m_Shadows'), dict) else {}
    return {
        'type': uy.as_int(b.get('m_Type'), 1),
        'color': color.rgba(b.get('m_Color') or {'r': 1, 'g': 1, 'b': 1}),
        'intensity': uy.as_float(b.get('m_Intensity'), 1.0),
        'range': uy.as_float(b.get('m_Range'), 10.0),
        'spot_angle': uy.as_float(b.get('m_SpotAngle'), 30.0),
        'shadow_type': uy.as_int(sh.get('m_Type'), 0),
        'shadow_strength': uy.as_float(sh.get('m_Strength'), 1.0),
        'shadow_resolution': sh.get('m_Resolution'),
        'lightmapping': uy.as_int(b.get('m_Lightmapping'), 4),
        'use_color_temperature': uy.as_bool(b.get('m_UseColorTemperature')),
        'color_temperature': uy.as_float(b.get('m_ColorTemperature'), 6570.0),
        'render_mode': uy.as_int(b.get('m_RenderMode'), 0),
        'bounce': uy.as_float(b.get('m_BounceIntensity'), 1.0),
    }


def camera_info(comp):
    """dict field của Camera (!u!20)."""
    b = comp.body
    return {
        'clear_flags': uy.as_int(b.get('m_ClearFlags'), 1),
        'background': color.rgba(b.get('m_BackGroundColor') or {}),
        'orthographic': uy.as_bool(b.get('orthographic')),
        'ortho_size': uy.as_float(b.get('orthographic size'), 5.0),
        'fov': uy.as_float(b.get('field of view'), 60.0),
        'near': uy.as_float(b.get('near clip plane'), 0.3),
        'far': uy.as_float(b.get('far clip plane'), 1000.0),
        'depth': uy.as_float(b.get('m_Depth'), 0.0),
        'culling_mask': (b.get('m_CullingMask') or {}).get('m_Bits') if isinstance(b.get('m_CullingMask'), dict)
        else b.get('m_CullingMask'),
        'target_texture': uy.ref_id(b.get('m_TargetTexture')) or 0,
    }


def _world_line(node):
    pos, rot, _ = node.world()
    rot = rotmath.qnormalize(rot)
    e = rotmath.quat_to_unity_euler(rot)
    fwd = rotmath.qrot(rot, (0.0, 0.0, 1.0))
    return f'world pos {cm.vec(pos, 3)} euler {cm.vec(e, 2)} quat {cm.vec(rot, 4)} forward {cm.vec(fwd, 3)}'


def lights_lines(tree, settings):
    lines = []
    for node in tree.nodes():
        for c in node.components_of(108):
            li = light_info(c)
            state = '' if (c.enabled and node.active_in_hierarchy()) else ' [TẮT]'
            sq = ''
            if cm.finite(li['color']):
                rgb, factor = color.light_color(li['color'])
                sq = f' -> §5.6 bình phương {cm.vec(rgb, 0)} × {cm.num(factor)}'
            lines.append(f'  Light "{node.path()}"{state}: {LIGHT_TYPES.get(li["type"], li["type"])}, intensity '
                         f'{cm.num(li["intensity"])}, màu {_color_text(li["color"])}{sq}')
            extra = (f'    bóng: {SHADOW_TYPES.get(li["shadow_type"], li["shadow_type"])} (m_Shadows.m_Type '
                     f'{li["shadow_type"]}), m_Strength {cm.num(li["shadow_strength"])}; lightmapping '
                     f'{LIGHTMAPPING.get(li["lightmapping"], li["lightmapping"])} ({li["lightmapping"]})')
            if li['type'] in (0, 2):
                extra += f'; range {cm.num(li["range"])}'
            if li['type'] == 0:
                extra += f', spot {cm.num(li["spot_angle"])}°'
            lines.append(extra)
            if li['use_color_temperature']:
                lines.append(f'    m_UseColorTemperature 1, {cm.num(li["color_temperature"])} K: đổi nhiệt độ màu ra RGB, '
                             f'nhân vào m_Color rồi mới bình phương (§5.6)')
            if li['lightmapping'] == 2:
                lines.append('    đèn Baked: không chiếu gì lúc chạy nếu không có lightmap, đừng port thành đèn realtime')
            lines.append(f'    {_world_line(node)}')
    if lines and settings:
        lin = settings.get('lights_linear')
        lines.append(f'  GraphicsSettings: m_LightsUseLinearIntensity {lin}, m_LightsUseColorTemperature '
                     f'{settings.get("lights_color_temperature")}')
        if settings.get('pipeline') == 'Built-in' and settings.get('color_space') == 'linear' and str(lin) == '0':
            lines.append('    Built-in + Linear + m_LightsUseLinearIntensity 0: Unity nhân cường độ trong gamma, '
                         'đèn mạnh hơn con số (§5.6)')
    return lines


def cameras_lines(tree, idx, settings=None, tally=None, root=None):
    lines = []
    for node in tree.nodes():
        for c in node.components_of(20):
            ci = camera_info(c)
            state = '' if (c.enabled and node.active_in_hierarchy()) else ' [TẮT]'
            proj = (f'ortho size {cm.num(ci["ortho_size"])}' if ci['orthographic']
                    else f'perspective fov {cm.num(ci["fov"])}')
            lines.append(f'  Camera "{node.path()}"{state}: {proj}, near {cm.num(ci["near"])} far {cm.num(ci["far"])}, '
                         f'depth {cm.num(ci["depth"])}, clear {CLEAR_FLAGS.get(ci["clear_flags"], ci["clear_flags"])} '
                         f'({ci["clear_flags"]}), nền {_color_text(ci["background"])}, cullingMask {ci["culling_mask"]}')
            for mb in node.components_of(114):
                b = mb.body
                if 'm_RenderPostProcessing' in b:
                    lines.append(f'    URP camera data: m_RenderPostProcessing {b.get("m_RenderPostProcessing")}, '
                                 f'm_RenderShadows {b.get("m_RenderShadows")}, m_RendererIndex '
                                 f'{b.get("m_RendererIndex")}, m_Antialiasing {b.get("m_Antialiasing")}, '
                                 f'm_RenderType {b.get("m_CameraType", b.get("m_RenderType"))}')
                ri = uy.as_int(b.get('m_RendererIndex'), -1)
                if settings and settings.get('renderer_refs') and ri >= 0 and ri != settings.get('default_renderer'):
                    r = renderer_info(idx, settings['renderer_refs'], ri, tally)
                    lines.append(f'    camera dùng renderer [{ri}] khác mặc định [{settings.get("default_renderer")}] '
                                 f'(§5.1):')
                    if r:
                        lines.extend(renderer_lines(r, root, pad='      '))
            if ci['target_texture']:
                lines.append(f'    m_TargetTexture: {cm.ref_label(c.body.get("m_TargetTexture"), idx, tree)}')
            lines.append(f'    {_world_line(node)}')
    return lines


def _profile_components(uf, idx):
    """Body các component của VolumeProfile: theo list `components` (cùng file, hoặc asset riêng như export
    AssetRipper), không có list thì mọi MonoBehaviour có field `active`."""
    root = next((d for d in uf.of_class(114) if 'components' in d.body), None)
    if root is None:
        return [d.body for d in uf.of_class(114) if 'active' in d.body], 0
    out, missing = [], 0
    for ref in root.body.get('components') or []:
        guid, fid = uy.ref_guid(ref), uy.ref_id(ref) or 0
        doc = None
        if guid:
            p = idx.get(guid) if idx is not None else None
            if p and os.path.isfile(p):
                try:
                    other = uy.load(p)
                    doc = other.get(fid) or (other.docs[0] if other.docs else None)
                except cli.UserError:
                    doc = None
        else:
            doc = uf.get(fid)
        if doc is None:
            missing += 1
        else:
            out.append(doc.body)
    return out, missing


def profile_lines(path, idx, pad='      '):
    """Component của một VolumeProfile + field có m_OverrideState 1 (§5.1)."""
    try:
        uf = uy.load(path)
    except cli.UserError as err:
        return [f'{pad}(không đọc được: {err})']
    bodies, missing = _profile_components(uf, idx)
    out = []
    for b in bodies:
        fields = []
        for k, v in b.items():
            if isinstance(v, dict) and uy.as_int(v.get('m_OverrideState'), 0) == 1:
                val = v.get('m_Value')
                fields.append(f'{k}={cm._inline(val) if isinstance(val, (dict, list)) else val}')
        state = 'active' if uy.as_bool(b.get('active'), True) else 'TẮT'
        out.append(f'{pad}{b.get("m_Name") or "?"} ({state}): {", ".join(fields) if fields else "(không field override)"}')
    if missing:
        out.append(f'{pad}! {missing} component không tìm thấy')
    return out or [f'{pad}(profile không có component)']


def volumes_lines(tree, idx):
    lines = []
    for node in tree.nodes():
        for c in node.components_of(114):
            b = c.body
            if 'sharedProfile' not in b or 'm_IsGlobal' not in b:
                continue
            state = '' if (c.enabled and node.active_in_hierarchy()) else ' [TẮT]'
            prof = b.get('sharedProfile')
            lines.append(f'  Volume "{node.path()}"{state}: global {b.get("m_IsGlobal")}, priority {b.get("priority")}, '
                         f'weight {b.get("weight")}, profile {cm.ref_label(prof, idx, tree) or "(không có)"}')
            ppath = idx.get(uy.ref_guid(prof)) if (idx is not None and uy.ref_guid(prof)) else None
            if ppath and os.path.isfile(ppath):
                lines.extend(profile_lines(ppath, idx))
    return lines


def closure(start, idx, tally=None):
    """Closure tham chiếu từ một asset (scene/prefab/...): (danh sách đường dẫn tuyệt đối theo thứ tự gặp,
    Counter built-in, Counter guid không tìm thấy (guid, file nguồn))."""
    seen, order = set(), []
    builtins = collections.Counter()
    missing = collections.Counter()
    stack = [os.path.abspath(start).replace('\\', '/')]
    while stack:
        p = stack.pop()
        key = os.path.normcase(p)
        if key in seen:
            continue
        seen.add(key)
        order.append(p)
        if not p.lower().endswith(FOLLOW) or not os.path.isfile(p):
            continue
        try:
            text = uy.read_text(p)
        except cli.UserError as err:
            if tally is not None:
                tally.add('file không đọc được khi lập closure (nhị phân?)', f'{os.path.basename(p)}')
            continue
        for fid, guid in REF_RE.findall(text):
            guid = guid.lower()
            if guid.startswith('0000000000000000d'):
                continue                        # icon editor (m_Icon)
            if builtin_shaders.is_builtin_guid(guid) or guid.startswith('0000000000000000'):
                entry = builtin_shaders.lookup(guid, fid)
                builtins[entry.name if entry and entry.name else f'built-in fileID {fid}'] += 1
                continue
            target = idx.get(guid) if idx is not None else None
            if target:
                if os.path.normcase(target) not in seen:
                    stack.append(target)
            else:
                missing[(guid, os.path.basename(p))] += 1
    return order, builtins, missing


def _group(path, root):
    ext = os.path.splitext(path)[1].lower()
    if ext == '.cs' and '/library/packagecache/' in path.lower():
        return '.cs(package)'
    return ext or '(không đuôi)'


# ---------------------------------------------------------------- phần in

def print_source(info, tally):
    root = info.root
    pv = read_settings(root, 'ProjectVersion.txt', tally) or {}
    print('== Nguồn')
    print(f'  thư mục gốc: {root}')
    print(f'  loại: {info.kind}')
    ver = pv.get('m_EditorVersion') or '?'
    rev = pv.get('m_EditorVersionWithRevision')
    print(f'  Unity: {ver}' + (f' (m_EditorVersionWithRevision: {rev})' if rev else ''))
    if info.kind == 'assetripper-export' and (rev or info.opened_in_unity):
        why = ', '.join(x for x in ('có Library/' if info.opened_in_unity else '',
                                    'có m_EditorVersionWithRevision' if rev else '') if x)
        print(f'  ! export ĐÃ MỞ BẰNG UNITY ({why}): version và YAML có thể đã bị sửa; version thật xem log '
              f'AssetRipper (§3.1)')
        tally.add('export đã mở bằng Unity', why)
    return pv


def renderer_lines(r, root, pad='  '):
    mode = uy.as_int(r['mode'], 0)
    out = [f'{pad}renderer [{r["index"]}]: {cm.rel(r["path"], root)}, m_RenderingMode '
           f'{RENDERING_MODES.get(mode, mode)} ({mode})' + (' -> keyword _FORWARD_PLUS' if mode == 2 else '')]
    for name, cls, active in r['features']:
        out.append(f'{pad}  feature: {name} ({cls}){"" if active else " [tắt]"} — đổi hình ảnh, phải port')
    if not r['features']:
        out.append(f'{pad}  feature: không có')
    return out


def print_pipeline(info, idx, tally):
    st = pipeline_info(info.root, info.kind, idx, tally)
    print('== Màu và pipeline (docs/06 §5.1)')
    if st['product'] or st['company']:
        print(f'  game: {st["product"]} / {st["company"]}' + (f' / {st["android_id"]}' if st['android_id'] else ''))
    if st['color_space']:
        print(f'  color space: {st["color_space"].capitalize()} (m_ActiveColorSpace {st["active_color_space"]})')
    levels = st['quality_levels']
    if levels:
        names = ', '.join(f'{k}{"*" if k == st["quality_index"] else ""} {n}' for k, (n, _) in enumerate(levels))
        print(f'  quality: {len(levels)} mức [{names}]')
        print(f'  mức dùng: {st["quality_index"]} "{st["quality_name"]}" ({st["quality_reason"]})')
        if 'lùi về' in (st['quality_reason'] or ''):
            tally.add('mức quality: lùi về m_CurrentQuality', st['quality_reason'])
    rp_label = ''
    if st['pipeline_ref']:
        rp_label = cm.rel(st['pipeline_path'], info.root) if st['pipeline_path'] else \
            f'<không tìm thấy guid {uy.ref_guid(st["pipeline_ref"])}>'
    print(f'  pipeline: {st["pipeline"]}' + (f' — {rp_label}' if rp_label else '') + f' (nguồn: {st["pipeline_source"]})')
    other = sorted({uy.ref_guid(r) for _, r in levels if uy.ref_id(r)} - {uy.ref_guid(st['pipeline_ref'])})
    if other:
        print(f'  (mức khác dùng asset khác: {len(other)} — không dùng cho Android)')
    q = st['quality'] or {}
    if st['pipeline'] == 'Built-in' and q:
        print(f'  Built-in (mức dùng): shadows {BUILTIN_SHADOWS.get(uy.as_int(q.get("shadows")), q.get("shadows"))} '
              f'({q.get("shadows")}), shadowResolution {q.get("shadowResolution")}, shadowDistance '
              f'{q.get("shadowDistance")}, shadowCascades {q.get("shadowCascades")}, antiAliasing '
              f'{q.get("antiAliasing")}, pixelLightCount {q.get("pixelLightCount")}')
    u = st['urp']
    if u:
        print(f'  URP asset: HDR {u.get("m_SupportsHDR")}, MSAA {u.get("m_MSAA")}, renderScale {u.get("m_RenderScale")}, '
              f'main light shadows {u.get("m_MainLightShadowsSupported")} (res {u.get("m_MainLightShadowmapResolution")}, '
              f'soft {u.get("m_SoftShadowsSupported")}), shadowDistance {u.get("m_ShadowDistance")}, cascades '
              f'{u.get("m_ShadowCascadeCount")}, additional light shadows {u.get("m_AdditionalLightShadowsSupported")}')
        vp = u.get('m_VolumeProfile')
        if uy.ref_id(vp):
            print(f'  URP asset m_VolumeProfile: {cm.ref_label(vp, idx)}')
            p = idx.get(uy.ref_guid(vp)) if idx is not None else None
            if p and os.path.isfile(p):
                for line in profile_lines(p, idx, pad='    '):
                    print(line)
    if st['renderer']:
        for line in renderer_lines(st['renderer'], info.root):
            print(line)
    if st['global_settings_path']:
        print(f'  URP global settings: {cm.rel(st["global_settings_path"], info.root)}')
        try:
            gb = uy.load(st['global_settings_path']).docs[0].body
        except (cli.UserError, IndexError):
            gb = {}
        for k, v in gb.items():
            if 'VolumeProfile' in k and uy.ref_id(v):
                print(f'    {k}: {cm.ref_label(v, idx)}')
    print(f'  GraphicsSettings: m_LightsUseLinearIntensity {st["lights_linear"]}, m_LightsUseColorTemperature '
          f'{st["lights_color_temperature"]}')
    return st


def print_packages(root):
    path = os.path.join(root, 'Packages', 'manifest.json')
    if not os.path.isfile(path):
        return
    try:
        with open(path, encoding='utf-8-sig') as fh:
            deps = (json.load(fh) or {}).get('dependencies') or {}
    except (OSError, ValueError) as err:
        print(f'== Packages: không đọc được manifest.json ({err})')
        return
    found = [f'{label} {deps[name]}' for name, label in PACKAGES if name in deps]
    print('== Packages (Packages/manifest.json)')
    print('  ' + (', '.join(found) if found else f'{len(deps)} package, không có package đáng chú ý'))


def build_scenes(root, idx, tally):
    ebs = read_settings(root, 'EditorBuildSettings.asset', tally) or {}
    out = []
    for k, s in enumerate(ebs.get('m_Scenes') or []):
        if not isinstance(s, dict):
            continue
        path = s.get('path') or ''
        guid = s.get('guid')
        actual = idx.get(guid) if (idx is not None and guid) else None
        if actual is None and path:
            p = os.path.join(root, path)
            actual = p if os.path.isfile(p) else None
        out.append((uy.as_bool(s.get('enabled')), path, actual))
    return out


def print_build_scenes(root, idx, tally):
    scenes = build_scenes(root, idx, tally)
    print('== Scene trong build (EditorBuildSettings)')
    if not scenes:
        print('  (không có)')
    for k, (enabled, path, actual) in enumerate(scenes):
        miss = '' if actual else '  (KHÔNG có file)'
        if not actual:
            tally.add('scene trong build không có file', path)
        print(f'  [{"x" if enabled else " "}] {k} {path}{miss}')
    assets = os.path.join(root, 'Assets')
    n = sum(1 for _ in glob.iglob(os.path.join(glob.escape(assets), '**', '*.unity'), recursive=True))
    print(f'  {n} file .unity trong Assets/')
    return scenes


def luna_info(root):
    """dict luna.json (hoặc None) + đường dẫn playground/project-config."""
    p = os.path.join(root, 'luna.json')
    data = None
    if os.path.isfile(p):
        try:
            with open(p, encoding='utf-8-sig') as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            data = {'_error': 'không đọc được luna.json'}
    return data


def print_luna(root, tally):
    data = luna_info(root)
    svc = os.path.isfile(os.path.join(root, 'Assets', 'SVC_Luna.asset'))
    pg = os.path.join(root, 'LunaTemp', 'stage4', 'develop', 'js', 'playground.json')
    cfg = os.path.join(root, 'LunaTemp', 'project-config.json')
    if data is None and not svc and not os.path.isfile(pg):
        return None
    print('== Luna (docs/06 §4.1)')
    if isinstance(data, dict):
        if '_error' in data:
            tally.add('luna.json không đọc được', root)
            print('  luna.json: không đọc được')
        else:
            unity = data.get('unity') or {}
            print(f'  luna.json: version {data.get("version")}, creativeName {data.get("creativeName")!r}, '
                  f'scenes {unity.get("scenes")}')
            for key in ('unusedModules', 'enableRealtimeShadows', 'disableAntiAliasing'):
                val = unity.get(key, data.get(key))
                if isinstance(val, list) and all(isinstance(m, dict) for m in val):
                    off = [str(m.get('name')) for m in val if m.get('excluded') and not m.get('forceIncluded')]
                    print(f'    {key}: bị bỏ khỏi bản build: {", ".join(off) if off else "(không)"}')
                elif val is not None:
                    print(f'    {key}: {val}')
            if not unity.get('scenes'):
                print('    scenes rỗng: hỏi người dùng scene của quảng cáo')
    if svc:
        print('  Assets/SVC_Luna.asset: có')
    if os.path.isfile(cfg):
        print('  LunaTemp/project-config.json: có (danh sách asset thật của quảng cáo)')
    if os.path.isfile(pg):
        try:
            with open(pg, encoding='utf-8-sig') as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            d = {}
            tally.add('playground.json không đọc được', pg)
        title = d.get('title')
        print(f'  playground.json (bản phát hành, thắng giá trị trong code): title {title!r}')
        if isinstance(data, dict) and data.get('creativeName') and title and title != data.get('creativeName'):
            print('    ! title khác creativeName: bản develop có thể là creative khác hoặc bản cũ')
            tally.add('Luna playground.json khác creativeName', title)
        for cls, flds in (d.get('fields') or {}).items():
            if isinstance(flds, dict):
                vals = {k: (v.get('defaultValue') if isinstance(v, dict) else v) for k, v in flds.items()}
                print(f'    {cls}: {vals}')
    return data


def print_assetripper_log(info):
    if info.kind != 'assetripper-export':
        return
    export = os.path.dirname(info.root) if os.path.basename(info.root) == 'ExportedProject' else info.root
    aux = os.path.join(export, 'AuxiliaryFiles', 'GameAssemblies', '__Generated.dll')
    lines = []
    if os.path.isfile(aux):
        with open(aux, 'rb') as fh:
            il2cpp = b'__Il2Cpp' in fh.read()
        lines.append(f'  backend (AuxiliaryFiles/__Generated.dll): {"IL2CPP" if il2cpp else "không thấy __Il2Cpp*"}')
    name = os.path.basename(export)
    pat = re.compile(r'Attempting to export assets to .*' + re.escape(name))
    keys = re.compile(r'AssetRipper Version|ScriptContentLevel|ShaderExportMode|Attempting to read files from|'
                      r'Android game structure has been found|scripting backend|Exporting to Unity version|'
                      r'found Unity version')
    for log in sorted(glob.glob(os.path.join(glob.escape(os.path.dirname(export)), 'AssetRipper_*.log'))):
        try:
            with open(log, encoding='utf-8', errors='replace') as fh:
                text = fh.read()
        except OSError:
            continue
        if not pat.search(text):
            continue
        lines.append(f'  log: {os.path.basename(log)}')
        seen = set()
        for ln in text.splitlines():
            if keys.search(ln) and ln.strip() not in seen:
                seen.add(ln.strip())
                lines.append('    ' + ln.strip()[:200])
    if lines:
        print('== AssetRipper (docs/06 §3.1, §3.2)')
        for ln in lines:
            print(ln)
    else:
        print('== AssetRipper: không thấy log cạnh thư mục export (§3.1: hỏi người dùng log / APK gốc)')


def resolve_scene(arg, info, idx):
    if os.path.isfile(arg):
        return os.path.abspath(arg)
    p = os.path.join(info.root, arg)
    if os.path.isfile(p):
        return os.path.abspath(p)
    want = os.path.basename(arg).lower()
    if not want.endswith('.unity'):
        want += '.unity'
    cands = [p for p in (idx.find('.unity') if idx is not None else []) if os.path.basename(p).lower() == want]
    if len(cands) == 1:
        return cands[0]
    if len(cands) > 1:
        raise cli.UserError(f'nhiều scene tên {want}: ' + '; '.join(cm.rel(c, info.root) for c in cands))
    raise cli.UserError(f'không tìm thấy scene: {arg}')


def print_scene(scene, info, idx, settings, args, tally):
    label = cm.rel(scene, info.root)
    print(f'== Scene {label}')
    tree = unity_tree.load_tree(scene, idx, tally=tally)
    uf = tree.file
    print('-- RenderSettings / lightmap (§5.1, §5.6)')
    for line in render_settings(uf, idx, tree):
        print(line)
    lights = lights_lines(tree, settings)
    print(f'-- Đèn ({sum(1 for n in tree.nodes() for _ in n.components_of(108))})')
    for line in lights:
        print(line)
    cams = cameras_lines(tree, idx, settings, tally, info.root)
    print(f'-- Camera ({sum(1 for n in tree.nodes() for _ in n.components_of(20))})')
    for line in cams:
        print(line)
    post = [mb.body.get('m_RenderPostProcessing') for n in tree.nodes() if n.components_of(20)
            for mb in n.components_of(114) if 'm_RenderPostProcessing' in mb.body]
    if post and all(uy.as_int(v, 0) == 0 for v in post):
        print('  mọi camera m_RenderPostProcessing 0: không có hậu kỳ/tonemap, bỏ qua Volume và profile (§5.1)')
    elif post:
        print('  có camera m_RenderPostProcessing 1: hậu kỳ từ Volume trong scene và volume profile mặc định của '
              'URP asset / global settings (§5.1, §5.2)')
    vols = volumes_lines(tree, idx)
    if vols:
        print('-- Volume (hậu kỳ chỉ có hiệu lực khi có camera m_RenderPostProcessing 1)')
        for line in vols:
            print(line)

    order, builtins, missing = closure(scene, idx, tally)
    groups = collections.defaultdict(list)
    for p in order[1:]:
        groups[_group(p, info.root)].append(p)
    print(f'-- Closure tham chiếu từ scene: {len(order) - 1} asset')
    parts = [f'{ext} {len(groups[ext])}' for ext in CLOSURE_GROUPS if groups.get(ext)]
    parts += [f'{ext} {len(v)}' for ext, v in sorted(groups.items()) if ext not in CLOSURE_GROUPS]
    print('  ' + (', '.join(parts) if parts else '(không có)'))
    if builtins:
        print('  built-in: ' + ', '.join(f'{k} ×{n}' for k, n in builtins.most_common(12)))
    if missing:
        guids = collections.Counter()
        for (g, _), n in missing.items():
            guids[g] += n
        tally.add('guid không tìm thấy trong closure (script/shader/plugin thiếu)', n=len(guids))
        print(f'  ! {len(guids)} guid không tìm thấy (script/shader/plugin thiếu trong bản này):')
        for (g, src), n in missing.most_common(8):
            print(f'    {g} ×{n} từ {src}')
    if args.deps:
        for ext in sorted(groups):
            print(f'  {ext} ({len(groups[ext])}):')
            for p in sorted(groups[ext]):
                print(f'    {cm.rel(p, info.root)}')
    shaders = collections.Counter()
    for p in groups.get('.mat', []):
        try:
            mats = uy.load(p).of_class(21)
        except cli.UserError as err:
            tally.add('.mat không đọc được khi đếm shader', f'{os.path.basename(p)}: {err}')
            continue
        for d in mats:
            ref = d.body.get('m_Shader')
            name = cm.shader_name_of(idx, ref)
            if not name:
                guid = uy.ref_guid(ref)
                p2 = idx.get(guid) if (idx is not None and guid) else None
                name = cm.rel(p2, info.root) if p2 else f'<không tìm thấy shader {guid}>'
            shaders[name] += 1
    if shaders:
        print('  shader của vật liệu: ' + ', '.join(f'{k} ×{n}' for k, n in shaders.most_common(20)))
    text = uf.text
    calls = re.findall(r'm_MethodName: (\w+)', text)
    print(f'  UnityEvent trong scene: {len(calls)} lời gọi'
          + (f' ({", ".join(f"{k} ×{n}" for k, n in collections.Counter(calls).most_common(8))})' if calls else ''))
    mods = re.findall(r'^\s*propertyPath: ([^\n]+)\n\s*value: ([^\n]*)', text, re.M)
    logic = [(k.strip(), v.strip()) for k, v in mods if not k.strip().strip("'").startswith(TRANSFORM_PATHS)]
    print(f'  override prefab instance: {len(mods)} ({len(logic)} không phải transform/tên/active)')
    by_key = collections.Counter(k for k, _ in logic)
    example = {}
    for k, v in logic:
        example.setdefault(k, v)
    for k, n in by_key.most_common(12):
        print(f'    {k} ×{n} (vd = {example[k][:60]})')
    if len(by_key) > 12:
        print(f'    ... (+{len(by_key) - 12} field; xem giá trị đã áp: u2c.py components <scene> <Class>)')
    pf_calls, anim_events = [], collections.Counter()
    for p in groups.get('.prefab', []):
        try:
            n = len(re.findall(r'm_MethodName: \w', uy.read_text(p)))
        except cli.UserError:
            tally.add('prefab không đọc được khi đếm UnityEvent', os.path.basename(p))
            continue
        if n:
            pf_calls.append((n, p))
    for p in groups.get('.anim', []):
        try:
            for name in re.findall(r'functionName: (\S+)', uy.read_text(p)):
                anim_events[(name, os.path.basename(p))] += 1
        except cli.UserError:
            tally.add('.anim không đọc được khi đếm animation event', os.path.basename(p))
    print(f'  UnityEvent trong prefab của closure: {sum(n for n, _ in pf_calls)}; animation event: '
          f'{sum(anim_events.values())} (§6.1 #5, #11)')
    for n, p in sorted(pf_calls, reverse=True)[:10]:
        print(f'    prefab {cm.rel(p, info.root)}: {n} lời gọi')
    for (name, clip), n in anim_events.most_common(10):
        print(f'    anim event {name} ×{n} trong {clip}')


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py project-scan',
        description='Quét một lần project Unity hoặc export AssetRipper: Unity version, color space, mức quality và '
                    'render pipeline thật sự dùng (docs/06 §5.1), URP asset, packages, scene trong build, Luna; với '
                    'scene: RenderSettings, lightmap, đèn (kể cả bóng), camera, Volume, closure tham chiếu.',
        epilog='Ví dụ: u2c.py project-scan <project Unity> | u2c.py project-scan <export AssetRipper> '
               'Assets/_Game/Scenes/Game.unity | u2c.py project-scan <scene.unity>')
    parser.add_argument('path', help='project Unity, thư mục export AssetRipper, hoặc đường dẫn bất kỳ bên trong '
                                     '(file .unity thì quét luôn scene đó)')
    parser.add_argument('scene', nargs='?', help='scene: đường dẫn (tuyệt đối / tương đối với gốc) hoặc tên file; '
                                                 'mặc định: scene đầu trong luna.json nếu có')
    parser.add_argument('--deps', action='store_true', help='in đủ danh sách closure theo loại file')
    args = parser.parse_args(argv)

    start = cli.existing_path(args.path)
    info = guid_index.find_root(start)
    tally = cli.Tally()
    idx = cm.load_guid_index(info.root)            # thông báo ra stderr nếu lập chỉ mục lâu (project lớn)
    has_settings = os.path.isdir(os.path.join(info.root, 'ProjectSettings'))
    print_source(info, tally)
    settings = None
    if has_settings:
        settings = print_pipeline(info, idx, tally)
        print_packages(info.root)
        print_build_scenes(info.root, idx, tally)
    else:
        tally.add('không có ProjectSettings/ (thư mục asset trần): bỏ qua version, pipeline, quality', info.root)
    luna = print_luna(info.root, tally)
    print_assetripper_log(info)

    scene = None
    if args.scene:
        scene = resolve_scene(args.scene, info, idx)
    elif start.lower().endswith('.unity'):
        scene = start
    elif isinstance(luna, dict) and (luna.get('unity') or {}).get('scenes'):
        first = luna['unity']['scenes'][0]
        try:
            scene = resolve_scene(first, info, idx)
            print(f'(scene lấy từ luna.json: {first})')
        except cli.UserError:
            tally.add('scene trong luna.json không có file', first)
    if scene is not None:
        print_scene(scene, info, idx, settings, args, tally)
    elif not has_settings:
        tally.report(sys.stderr)
        raise cli.UserError(f'{info.root}: không có ProjectSettings/ và không có scene, không có gì để quét')
    else:
        print('(chưa chọn scene: thêm tham số [scene] để in RenderSettings, đèn, camera, closure)')
    tally.report(sys.stderr)
    return 0
