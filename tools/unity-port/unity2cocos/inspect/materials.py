"""Lệnh `mat-info`: shader, keyword, màu, texture (tiling/offset), float/int của file .mat (docs/06 §5.1, §5.5, §5.6).

    u2c.py mat-info <file .mat | thư mục | gốc project/export> [lọc tên]

- Tên shader: shader built-in (bảng core.builtin_shaders), file .shader trong Assets/ Packages/
  Library/PackageCache (URP Lit...), hoặc guid shader package URP đã biết khi project chưa mở bằng Unity.
- Đánh dấu `*` property màu chính / texture chính (core.builtin_shaders.main_color_property /
  main_texture_property: [MainColor], rồi _BaseColor, rồi _Color). Property shader không khai báo (giá trị cũ
  còn sót) ghi "(shader không khai báo)". Màu in cả 0–1 lẫn ×255 (§5.5: ×255 chép thẳng).
- Shader built-in không có màu (Unlit/Texture, Unlit/Transparent, Unlit/Transparent Cutout, Mobile/Particles/*):
  không có màu chính (mainColor trắng), _Color còn sót ghi "(shader không khai báo)" (BUILTIN_PROPERTIES).
- "ghi chú": transparent khi _Surface 1, _DstBlend 10 với _SrcBlend 5 (alpha) hoặc 1 (premultiplied), Standard
  _Mode 2/3, keyword _ALPHABLEND_ON / _ALPHAPREMULTIPLY_ON / _SURFACE_TYPE_TRANSPARENT; float shader không khai
  báo không được dùng để suy cách trộn.
- Keyword: m_ValidKeywords / m_ShaderKeywords; m_InvalidKeywords in riêng (đừng port).
- Exit: 0 in được ít nhất một vật liệu; 1 thư mục đúng nhưng không có .mat (hoặc không .mat nào đọc được);
  2 đầu vào sai (đường dẫn không có, file không phải .mat, lọc tên không khớp file nào).
"""
import argparse
import json
import os
import sys

from ..core import builtin_shaders
from ..core import cli
from ..core import unity_yaml as uy
from . import _common as cm

SKIP_DIRS = {'library', 'temp', 'logs', 'usersettings', 'obj', 'build', 'builds', '.git', 'node_modules'}
# họ shader built-in -> (màu chính, texture chính) theo thứ tự ưu tiên (khối Properties của shader built-in)
BUILTIN_MAIN = {
    'skybox': (('_Tint', '_SkyTint'), ('_Tex', '_MainTex', '_FrontTex')),
    'legacy-particle': (('_TintColor',), ('_MainTex',)),
}
# Shader built-in KHÔNG có property màu: khối Properties đầy đủ (theo mã nguồn builtin_shaders của Unity), để
# _Color / float còn sót từ shader trước được ghi "(shader không khai báo)" thay vì bị coi là màu chính (§5.5:
# Unlit/Texture -> mainColor trắng).
BUILTIN_PROPERTIES = {
    'Unlit/Texture': (('_MainTex', '2D'),),
    'Unlit/Transparent': (('_MainTex', '2D'),),
    'Unlit/Transparent Cutout': (('_MainTex', '2D'), ('_Cutoff', 'Range(0,1)')),
    'Mobile/Particles/Additive': (('_MainTex', '2D'),),
    'Mobile/Particles/Alpha Blended': (('_MainTex', '2D'),),
}
# Shader built-in có cách trộn cố định trong shader (không theo _SrcBlend/_DstBlend còn sót trong vật liệu).
BUILTIN_BLEND = {
    'Unlit/Transparent': 'transparent (§5.5)',
    'Unlit/Transparent Cutout': 'cutout alphaThreshold = _Cutoff',
    'Mobile/Particles/Additive': 'cộng (add)',
    'Mobile/Particles/Alpha Blended': 'transparent (§5.5)',
}


def find_materials(target, name_filter=None):
    """Đường dẫn .mat dưới `target` (file hoặc thư mục, bỏ Library/Temp...), lọc theo chuỗi con của tên."""
    if os.path.isfile(target):
        return [target] if target.lower().endswith('.mat') else []
    flt = (name_filter or '').lower()
    out = []
    for dp, dn, fn in os.walk(target):
        dn[:] = sorted(d for d in dn if d.lower() not in SKIP_DIRS and not d.startswith('.'))
        for n in sorted(fn):
            if n.lower().endswith('.mat') and (not flt or flt in n.lower()):
                out.append(os.path.join(dp, n))
    return out


def read_shadergraph(path):
    """Property của Shader Graph (.shadergraph/.shadersubgraph, JSON) -> list builtin_shaders.ShaderProp.

    Tên = m_OverrideReferenceName (nếu có) hoặc m_DefaultReferenceName; isMainColor/isMainTexture -> attribute
    'MainColor'/'MainTexture'. Đọc cả định dạng nhiều object (SG ≥ 10) lẫn m_SerializedProperties (bản cũ).
    File hỏng -> None.
    """
    try:
        text = uy.read_text(path)
    except cli.UserError:
        return None
    dec = json.JSONDecoder()
    objs, pos = [], 0
    while True:
        while pos < len(text) and text[pos].isspace():
            pos += 1
        if pos >= len(text):
            break
        try:
            obj, pos = dec.raw_decode(text, pos)
        except ValueError:
            return None
        objs.append(obj)
    props = []

    def add(o, typ):
        name = o.get('m_OverrideReferenceName') or o.get('m_DefaultReferenceName')
        if not name:
            return
        attrs = []
        if o.get('isMainColor'):
            attrs.append('MainColor')
        if o.get('isMainTexture'):
            attrs.append('MainTexture')
        if o.get('m_Hidden') or o.get('m_GeneratePropertyBlock') is False:
            attrs.append('HideInInspector')
        kind = typ.rsplit('.', 1)[-1].replace('ShaderProperty', '')
        props.append(builtin_shaders.ShaderProp(name, o.get('m_Name') or '', kind, attrs))

    for o in objs:
        if not isinstance(o, dict):
            continue
        typ = str(o.get('m_Type') or '')
        if typ.endswith('ShaderProperty'):
            add(o, typ)
        for item in o.get('m_SerializedProperties') or []:          # Shader Graph cũ: JSON lồng trong chuỗi
            if not isinstance(item, dict):
                continue
            try:
                inner = json.loads(item.get('JSONnodeData') or '{}')
            except ValueError:
                continue
            add(inner, str((item.get('typeInfo') or {}).get('fullName') or ''))
    return props


def shader_of(material, idx):
    """(tên hiển thị, ShaderInfo | None, ghi chú) của m_Shader."""
    ref = material.get('m_Shader')
    guid, fid = uy.ref_guid(ref), uy.ref_id(ref)
    if not guid or not fid:
        return '<không có shader>', None, ''
    if builtin_shaders.is_builtin_guid(guid):
        bi = cm.builtin_info(guid, fid)
        name = bi[1] if bi else f'<built-in fileID {fid}>'
        known = BUILTIN_PROPERTIES.get(name)
        props = [builtin_shaders.ShaderProp(n, '', t, []) for n, t in known] if known else None
        info = builtin_shaders.ShaderInfo(bi[1] if bi else None, props, bi[2] if bi else None, True, None)
        return name, info, 'built-in'
    info = idx.shader_info(guid, fid) if idx is not None else None
    if info is not None and info.properties is None and info.path and             info.path.lower().endswith(('.shadergraph', '.shadersubgraph')):
        sg = read_shadergraph(info.path)
        if sg is not None:
            name = 'Shader Graphs/' + os.path.splitext(os.path.basename(info.path))[0]
            info = builtin_shaders.ShaderInfo(name, sg, None, False, info.path)
    if info is not None:
        where = cm.rel(info.path, idx.root) if info.path else ''
        if info.name:
            return info.name, info, where
        return f'<{os.path.basename(info.path)}>' if info.path else '<?>', info, where
    known = cm.PACKAGE_SHADER_GUIDS.get(guid)
    if known:
        return known, builtin_shaders.ShaderInfo(known, None, builtin_shaders.family(name=known), False, None), \
            'package (guid đã biết; không có file trong project)'
    return f'<không tìm thấy shader guid {guid}>', None, ''


def main_props(info, props):
    """(màu chính, texture chính, đoán?) theo khối Properties; shader không đọc được thì đoán theo property
    có trong vật liệu (core: 'Lệnh gọi phải kiểm tra property có trong material')."""
    if info is not None and info.properties is not None:
        return (builtin_shaders.main_color_property(info.properties),
                builtin_shaders.main_texture_property(info.properties), False)
    if info is not None and info.builtin:
        # Shader built-in không có khối Properties: core trả _Color/_MainTex. Skybox dùng _Tint (Procedural:
        # _SkyTint), particle legacy dùng _TintColor: chọn property đầu tiên vật liệu có.
        key = 'legacy-particle' if (info.name or '').startswith('Legacy Shaders/Particles/') else info.family
        colors, texs = BUILTIN_MAIN.get(key, ((), ()))
        main_c = next((n for n in colors if n in props['colors']), builtin_shaders.main_color_property(None))
        main_t = next((n for n in texs if n in props['textures'] and uy.ref_id(props['textures'][n]['texture'])),
                      builtin_shaders.main_texture_property(None))
        return main_c, main_t, False
    have = [(n, []) for n in list(props['colors']) + list(props['textures'])]
    return (builtin_shaders.main_color_property(have), builtin_shaders.main_texture_property(have), True)


def describe(path, idx, root, tally):
    """Các dòng in cho một file .mat."""
    try:
        uf = uy.load(path)
    except cli.UserError as err:
        tally.add('không đọc được .mat', f'{os.path.basename(path)}: {err}')
        return []
    mats = uf.of_class(21)
    if not mats:
        tally.add('file .mat không có Material (!u!21)', os.path.basename(path))
        return []
    lines = []
    for doc in mats:
        m = doc.body
        props = uy.material_properties(m)
        if props['unparsed']:
            tally.add('property vật liệu không đọc được', f'{os.path.basename(path)}', props['unparsed'])
        name, info, where = shader_of(m, idx)
        if name.startswith('<không tìm thấy'):
            tally.add('shader không tìm thấy (thiếu file / package)', os.path.basename(path))
        lines.append(f'== {cm.rel(path, root)}' + (f'  ({m.get("m_Name")})' if m.get('m_Name') and
                                                     m.get('m_Name') != os.path.splitext(os.path.basename(path))[0]
                                                     else ''))
        fam = info.family if info is not None else None
        lines.append(f'   shader: {name}' + (f'  [{where}]' if where else '') + (f'  họ {fam}' if fam else ''))
        parent = m.get('m_Parent')
        if uy.ref_id(parent):
            lines.append(f'   material variant của {cm.ref_label(parent, idx)}: property thiếu lấy từ vật liệu cha')
        queue = uy.as_int(m.get('m_CustomRenderQueue'), -1)
        tags = m.get('stringTagMap')
        tag_text = ', '.join(f'{k}={v}' for k, v in tags.items()) if isinstance(tags, dict) and tags else ''
        lines.append(f'   queue: {queue if queue >= 0 else "theo shader (-1)"}' + (f'  tags: {tag_text}' if tag_text
                                                                                    else ''))
        valid, invalid = uy.material_keywords(m)
        lines.append(f'   keywords: {" ".join(valid) if valid else "(không)"}')
        if invalid:
            lines.append(f'   keyword không hợp lệ (m_InvalidKeywords, shader không có, đừng port): {" ".join(invalid)}')
        main_c, main_t, guessed = main_props(info, props)
        declared = {p.name for p in info.properties} if (info is not None and info.properties is not None) else None
        # Shader Graph: float trạng thái vẽ (_Surface, _Cull, _ZWrite...) do target sinh ra, không nằm trong
        # m_Properties của graph -> không đánh dấu float.
        is_sg = bool(info is not None and info.path and info.path.lower().endswith(('.shadergraph', '.shadersubgraph')))
        declared_f = None if is_sg else declared
        guess = ' (đoán: shader không đọc được Properties)' if guessed else ''

        def tag(prop):
            if declared is not None and prop not in declared:
                return '  (shader không khai báo)'
            return ''

        types = {p.name: str(p.type) for p in info.properties} if (info is not None and info.properties) else {}
        # Shader khai báo Vector: có thể là vector thật (_ClipRect) hoặc màu (shader dummy của AssetRipper ghi mọi
        # màu thành Vector) -> vẫn in ×255. Mọi property màu đều là Vector thì ghi chú một lần.
        is_vec = {n for n in props['colors'] if types.get(n, '').lower().startswith('vector')}
        all_vec = len(is_vec) > 1 and is_vec == {n for n in props['colors'] if n in types}
        if props['colors']:
            lines.append('   colors:' + (guess if main_c in props['colors'] else '')
                         + ('  (shader khai báo mọi màu là Vector: shader dummy của AssetRipper?)' if all_vec else ''))
        for n, c in props['colors'].items():
            mark = '*' if n == main_c else ' '
            vec_note = '  (shader khai báo Vector)' if n in is_vec and not all_vec else ''
            if not cm.finite(c):
                hdr = '  không hữu hạn (Infinity/NaN: thường là vector tham số, không phải màu)'
                if n not in is_vec:
                    tally.add('property màu có Infinity/NaN', f'{os.path.basename(path)} {n}')
            else:
                hdr = '  HDR>1' if any(v > 1.0 for v in c[:3]) and not vec_note else ''
            lines.append(f'   {mark} {n:<22} {cm.vec(c)}  ×255 {cm.vec(cm.color255(c), 0)}{hdr}{tag(n)}'
                         f'{vec_note}')
        if main_c and main_c not in props['colors']:
            hint = ' (particle legacy dùng _TintColor)' if '_TintColor' in props['colors'] else ''
            lines.append(f'   màu chính {main_c}: vật liệu không có property này{hint}')
        elif main_c is None and declared:              # declared rỗng: khối Properties không đọc được, đừng kết luận
            old = [n for n in props['colors'] if n not in declared]
            kind = 'shader built-in' if info.builtin else 'shader'
            lines.append(f'   màu chính: không có ({kind} không có property màu: mainColor trắng'
                         + (f'; {", ".join(old)} là giá trị cũ' if old else '') + ')')
        used = {n: t for n, t in props['textures'].items() if uy.ref_id(t['texture'])}
        empty = [n for n in props['textures'] if n not in used]
        if used:
            lines.append('   textures:')
        for n, t in used.items():
            mark = '*' if n == main_t else ' '
            label = cm.ref_label(t['texture'], idx) or '?'
            lines.append(f'   {mark} {n:<22} {label}  tiling {cm.vec(t["scale"])} offset {cm.vec(t["offset"])}{tag(n)}')
        if main_t and main_t not in used:
            t = props['textures'].get(main_t)
            if t is not None:
                lines.append(f'   * {main_t:<22} (không có texture)  tiling {cm.vec(t["scale"])} offset '
                             f'{cm.vec(t["offset"])}')
                empty = [n for n in empty if n != main_t]
        if empty:
            lines.append(f'     texture trống: {" ".join(empty)}')
        if props['floats']:
            parts = [f'{n}={cm.num(v)}{"?" if declared_f is not None and n not in declared_f else ""}'
                     for n, v in props['floats'].items()]
            lines.append('   floats: ' + ' '.join(parts))
        if props['ints']:
            lines.append('   ints: ' + ' '.join(f'{n}={v}' for n, v in props['ints'].items()))
        hints = []
        # Float shader không khai báo là giá trị cũ: không suy cách trộn từ chúng.
        f = {n: v for n, v in props['floats'].items() if declared_f is None or n in declared_f}
        fixed = BUILTIN_BLEND.get(name) if (info is not None and info.builtin) else None
        if fixed:
            hints.append(fixed + (f' {cm.num(f.get("_Cutoff", 0.5))}' if fixed.startswith('cutout') else '')
                         + ' (cố định trong shader built-in)')
        else:
            src, dst = f.get('_SrcBlend'), f.get('_DstBlend')
            # Standard built-in: _Mode 0 Opaque, 1 Cutout, 2 Fade (5/10), 3 Transparent (premultiplied 1/10)
            std_mode = f.get('_Mode') if name.startswith('Standard') else None
            premul = (src == 1 and dst == 10) or '_ALPHAPREMULTIPLY_ON' in valid or std_mode == 3
            if premul or f.get('_Surface') == 1 or (src == 5 and dst == 10) or std_mode == 2 or                     '_ALPHABLEND_ON' in valid or '_SURFACE_TYPE_TRANSPARENT' in valid:
                hints.append('transparent (premultiplied, §5.5)' if premul else 'transparent (§5.5)')
            if dst == 1:
                hints.append('cộng (add)')
            if '_ALPHATEST_ON' in valid or f.get('_AlphaClip') == 1:
                hints.append(f'cutout alphaThreshold = _Cutoff {cm.num(f.get("_Cutoff", 0.5))}')
        lit = fam in ('standard', 'simple-lit') or name.startswith(('Universal Render Pipeline/', 'Standard'))
        if lit and any(props['colors'].get('_EmissionColor', (0, 0, 0))[:3]) and '_EMISSION' not in valid:
            hints.append('_EmissionColor KHÔNG có tác dụng (thiếu keyword _EMISSION, §5.6)')
        if hints:
            lines.append('   ghi chú: ' + '; '.join(hints))
        if declared is not None:
            extra = sorted(n for n in list(props['colors']) + list(props['textures']) +
                           (list(props['floats']) if declared_f is not None else []) if n not in declared)
            if extra:
                lines.append(f'   (? / "(shader không khai báo)": {len(extra)} property shader không có, giá trị cũ còn sót)')
    return lines


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py mat-info',
        description='In shader, keyword, mọi màu (0–1 và ×255), texture kèm tiling/offset, float/int của vật liệu '
                    'Unity (.mat); đánh dấu * màu/texture chính (docs/06 §5.1, §5.5, §5.6).',
        epilog='Ví dụ: u2c.py mat-info Assets/Materials/Wall.mat | u2c.py mat-info <export AssetRipper> bus | '
               'u2c.py mat-info <project Unity>/Assets/_Game/Materials')
    parser.add_argument('target', help='file .mat, thư mục chứa .mat, hoặc gốc project/export')
    parser.add_argument('filter', nargs='?', help='chỉ vật liệu có tên chứa chuỗi này (không phân biệt hoa thường)')
    args = parser.parse_args(argv)

    target = cli.existing_path(args.target)
    if os.path.isfile(target) and not target.lower().endswith('.mat'):
        raise cli.UserError(f'cần file .mat hoặc thư mục: {args.target}')
    tally = cli.Tally()
    idx = cm.load_index(target, tally)
    root = idx.root if idx is not None else (target if os.path.isdir(target) else os.path.dirname(target))
    search = target
    if os.path.isdir(target) and idx is not None and os.path.normcase(os.path.abspath(target)) == \
            os.path.normcase(os.path.abspath(idx.root)) and os.path.isdir(os.path.join(target, 'Assets')):
        search = os.path.join(target, 'Assets')
    elif os.path.isdir(target) and os.path.isdir(os.path.join(target, 'ExportedProject', 'Assets')):
        search = os.path.join(target, 'ExportedProject', 'Assets')
    paths = find_materials(search, args.filter)
    if not paths and args.filter:
        raise cli.UserError(f'không có file .mat nào chứa "{args.filter}" trong {args.target}')
    if not paths:
        print(f'không có file .mat nào trong {args.target}', file=sys.stderr)
        tally.report(sys.stderr)
        return 1
    shown = 0
    for p in paths:
        lines = describe(p, idx, root, tally)
        if lines:
            shown += 1
            print('\n'.join(lines))
    print(f'# {shown}/{len(paths)} vật liệu', file=sys.stderr)
    tally.report(sys.stderr)
    return 0 if shown else 1
