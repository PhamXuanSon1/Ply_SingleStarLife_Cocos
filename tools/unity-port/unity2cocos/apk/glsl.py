"""Lệnh `glsl`: lấy GLSL (GLES) đúng biến thể keyword của một shader trong APK / bundle (docs/06 §5.7, §11.3).

    u2c.py glsl <apk|thư mục|bundle> "<tên shader>" <thư mục ra> [KEYWORD ...] [--material TÊN] [--all]
                [--tier 0|1|2]
    u2c.py glsl <apk> --list [lọc]                       liệt kê shader
    u2c.py glsl <apk> "<tên shader>" --variants [-- KEYWORD ...]   bộ keyword của từng pass
    u2c.py glsl <apk> "<tên shader>" --state             render state (blend, zwrite, ztest, cull) từng pass

- Tên shader so khớp ĐÚNG m_ParsedForm.m_Name (shaderdump.js cũ khớp chuỗi con nên lấy nhầm "X (Outline)").
  --material phải dùng đúng shader đó (khác -> lỗi, nêu shader thật của material).
- Chỉ dùng chương trình GLES (m_GpuProgramType 2-5; nền 9 = GLES3, 5 = GLES2). Bản cũ trộn GLES3 với Vulkan (25)
  cùng bộ keyword, có thể tra blob Vulkan trong bảng GLES -> sai biến thể hoặc IndexError.
- Tier phần cứng: m_PlayerSubPrograms chia theo tier (0 = Tier1 máy yếu, 1 = Tier2 GLES3/Vulkan, 2 = Tier3); cùng
  bộ keyword có thể có mã khác nhau giữa các tier (Standard tier 0 là BRDF mediump). Mặc định lấy tier cao nhất có
  trong pass, --tier để chọn; tier khác có mã khác thì in ra, đếm, và --all ghi thêm vào <pass>/tier<N>/.
- Chọn biến thể: nhiều keyword cần nhất, phạt keyword thừa. In `missing` (keyword có trong pass nhưng biến thể chọn
  thiếu: sửa danh sách rồi chạy lại), `extra` (keyword thừa) và riêng "không có trong pass" (keyword không có ở
  biến thể nào của pass, vd _FORWARD_PLUS ở ShadowCaster: không cần sửa).
- Dữ liệu Unity < 2021.2 (không có m_KeywordNames): keyword lấy từ m_NameIndices của pass hoặc từ chính blob.
  Unity 5.3-5.4 (m_SubProgramBlob) chưa hỗ trợ -> báo lỗi rõ.
- Không bao giờ ghi file .glsl rỗng: pass không giải được thì đếm lỗi, exit 1.
"""
import argparse
import collections
import os
import struct
import sys

from ..core import cli
from ..core import unity_yaml as uy
from ..core.cli import UserError
from . import loader
from .export import safe_name
from .objects import Objects, PLATFORM_NAMES, key, shader_defaults, shader_name_of

GLES_PLATFORMS = ((9, (2, 3, 4)), (5, (5,)))      # nền -> m_GpuProgramType hợp lệ (GLES31AEP, GLES31, GLES3 / GLES)
PROGRAM_TYPE_NAMES = {2: 'GLES31AEP', 3: 'GLES31', 4: 'GLES3', 5: 'GLES', 25: 'SPIRV', 23: 'MetalVS', 24: 'MetalFS'}
PASS_NORMAL, PASS_USE, PASS_GRAB = 0, 1, 2
BLEND = {0: 'Zero', 1: 'One', 2: 'DstColor', 3: 'SrcColor', 4: 'OneMinusDstColor', 5: 'SrcAlpha',
         6: 'OneMinusSrcColor', 7: 'DstAlpha', 8: 'OneMinusDstAlpha', 9: 'SrcAlphaSaturate', 10: 'OneMinusSrcAlpha'}
BLEND_OP = {0: 'Add', 1: 'Sub', 2: 'RevSub', 3: 'Min', 4: 'Max'}
ZTEST = {0: 'Disabled', 1: 'Never', 2: 'Less', 3: 'Equal', 4: 'LEqual', 5: 'Greater', 6: 'NotEqual', 7: 'GEqual',
         8: 'Always'}
CULL = {0: 'Off', 1: 'Front', 2: 'Back'}
ONOFF = {0: 'Off', 1: 'On'}
_NOPROP = ('', '<noninit>')


# ---- dữ liệu shader (hàm thuần, test bằng dict giả) ----------------------------------------------
def gles_platform(platforms):
    """(chỉ số trong `platforms`, nền, kiểu chương trình hợp lệ) của nền GLES ưu tiên GLES3; không có -> None."""
    plats = list(platforms or [])
    for plat, types in GLES_PLATFORMS:
        if plat in plats:
            return plats.index(plat), plat, types
    return None


def flatten_subprograms(prog):
    """Sub-program của một SerializedProgram: m_SubPrograms (editor / Unity cũ) hoặc gộp m_PlayerSubPrograms."""
    prog = prog or {}
    subs = list(prog.get('m_SubPrograms') or [])
    if subs:
        return subs
    return [sp for group in prog.get('m_PlayerSubPrograms') or [] for sp in group]


def tier_groups(prog):
    """[(tier, [sub-program])] theo tier phần cứng (0 = Tier1, 1 = Tier2, 2 = Tier3), theo thứ tự tier.

    m_PlayerSubPrograms (Unity 2021.2+) là list theo tier: chỉ số ngoài là tier. Các tier có thể chứa mã GLES
    KHÁC nhau cho cùng bộ keyword (Standard: tier 0 là BRDF mediump của máy yếu). m_SubPrograms (Unity cũ / editor)
    ghi tier trong m_ShaderHardwareTier của từng sub-program."""
    prog = prog or {}
    subs = list(prog.get('m_SubPrograms') or [])
    if subs:
        groups = {}
        for sp in subs:
            groups.setdefault(int(sp.get('m_ShaderHardwareTier', 0) or 0), []).append(sp)
        return sorted(groups.items())
    return [(i, list(g or [])) for i, g in enumerate(prog.get('m_PlayerSubPrograms') or [])]


def choose_tier(available, want=None):
    """Tier dùng cho một pass -> (tier, ghi chú | None). Không chỉ định: tier cao nhất có chương trình GLES
    (Tier2/Tier3: máy GLES3/Vulkan). Pass không có tier `want`: tier gần nhất bên dưới, không có thì bên trên."""
    avail = sorted(set(available))
    if not avail:
        return None, None
    if want is None:
        return avail[-1], None
    if want in avail:
        return want, None
    below = [t for t in avail if t < want]
    tier = below[-1] if below else avail[0]
    return tier, f'không có tier {want}, dùng tier {tier}'


def gles_subprograms(prog, types):
    """(sub-program GLES, số sub-program nền khác bị loại) — lọc theo m_GpuProgramType (sửa §11.3 cũ)."""
    kept, other = [], 0
    for sp in flatten_subprograms(prog):
        if sp.get('m_GpuProgramType') in types:
            kept.append(sp)
        else:
            other += 1
    return kept, other


def name_index(pass_):
    """m_NameIndices của pass (Unity < 2021.2): [(tên, chỉ số)] -> {chỉ số: tên}."""
    out = {}
    for item in pass_.get('m_NameIndices') or []:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            out[int(item[1])] = item[0]
        elif isinstance(item, dict):
            out[int(item.get('second', -1))] = item.get('first')
    return out


def keyword_set(sp, names=None, by_index=None):
    """frozenset tên keyword của sub-program; không suy được -> None (dùng keyword trong blob)."""
    if names and sp.get('m_KeywordIndices') is not None:
        return frozenset(names[i] for i in sp['m_KeywordIndices'] if 0 <= i < len(names))
    idx = list(sp.get('m_GlobalKeywordIndices') or []) + list(sp.get('m_LocalKeywordIndices') or [])
    if not idx and sp.get('m_KeywordIndices') is not None:
        idx = list(sp['m_KeywordIndices'])
    if by_index and (idx or not names):
        return frozenset(by_index[i] for i in idx if i in by_index)
    return None


def score(ks, wanted):
    return len(ks & wanted) - 100 * len(ks - wanted), -len(ks)


def pick_variant(cands, wanted):
    """cands [(frozenset keyword, sp)] -> (keyword, sp) tốt nhất: khớp nhiều keyword cần, phạt keyword thừa,
    hoà thì ít keyword hơn; vẫn hoà thì giữ ứng viên đầu (ổn định)."""
    if not cands:
        return None
    best = cands[0]
    for c in cands[1:]:
        if score(c[0], wanted) > score(best[0], wanted):
            best = c
    return best


def keyword_space(cands_by_tier):
    """Hợp mọi keyword có trong các biến thể của pass (mọi tier; bộ keyword None bị bỏ qua)."""
    return frozenset(k for cands in cands_by_tier for ks, _ in cands if ks is not None for k in ks)


def split_wanted(wanted, chosen, space):
    """(missing, extra, absent): missing = keyword cần có trong pass nhưng biến thể chọn không có (sửa được);
    absent = keyword cần không có ở biến thể nào của pass (không sửa được, bỏ qua); extra = keyword thừa."""
    wanted = set(wanted)
    return (sorted((wanted & set(space)) - set(chosen)), sorted(set(chosen) - wanted),
            sorted(wanted - set(space) - set(chosen)))


def unique_variants(cands):
    """Bỏ trùng bộ keyword trong MỘT tier (giữ thứ tự). Không gộp các tier: mã có thể khác (xem tier_groups)."""
    seen, out = set(), []
    for ks, sp in cands:
        k = ks if ks is not None else ('blob', sp.get('m_BlobIndex'))     # keyword chưa biết: bỏ trùng theo blob
        if k not in seen:
            seen.add(k)
            out.append((ks, sp))
    return out


def read_segments(tree, pi, decompress):
    """Giải nén các đoạn blob của nền thứ `pi`. offsets... là list theo nền, mỗi phần tử là số (Unity < 2021) hoặc
    list đoạn."""
    blob = bytes(tree.get('compressedBlob') or b'')

    def as_list(v):
        return list(v) if isinstance(v, (list, tuple)) else [v]
    offs = as_list(tree['offsets'][pi])
    clen = as_list(tree['compressedLengths'][pi])
    dlen = as_list(tree['decompressedLengths'][pi])
    return [decompress(blob[o:o + c], d) for o, c, d in zip(offs, clen, dlen)]


def blob_table(seg0, entry_size=12):
    """Bảng (offset, length, segment) đầu đoạn 0; entry_size 8 (Unity < 2019.3, không có segment) hoặc 12."""
    n = struct.unpack_from('<I', seg0, 0)[0]
    if 4 + n * entry_size > len(seg0):
        raise ValueError(f'bảng blob {n} mục vượt quá đoạn {len(seg0)} byte')
    out = []
    for i in range(n):
        if entry_size == 12:
            out.append(struct.unpack_from('<III', seg0, 4 + 12 * i))
        else:
            off, ln = struct.unpack_from('<II', seg0, 4 + 8 * i)
            out.append((off, ln, 0))
    return out


def _aligned_string(data, pos):
    n = struct.unpack_from('<I', data, pos)[0]
    pos += 4
    if pos + n > len(data):
        raise ValueError('chuỗi vượt quá blob')
    s = data[pos:pos + n].decode('utf-8', 'replace')
    pos = (pos + n + 3) & ~3
    return s, pos


def parse_entry(data):
    """Một sub-program trong blob (LoadGpuProgramFromData) -> dict version, type, keywords, local_keywords, code."""
    version, ptype = struct.unpack_from('<II', data, 0)
    pos = 8 + 12 + (4 if version >= 201608170 else 0)
    kc = struct.unpack_from('<I', data, pos)[0]
    pos += 4
    if kc > 4096:
        raise ValueError(f'số keyword {kc} bất thường')
    kws = []
    for _ in range(kc):
        s, pos = _aligned_string(data, pos)
        kws.append(s)
    local = []
    if 201806140 <= version < 202012090:
        lc = struct.unpack_from('<I', data, pos)[0]
        pos += 4
        for _ in range(lc):
            s, pos = _aligned_string(data, pos)
            local.append(s)
    n = struct.unpack_from('<I', data, pos)[0]
    pos += 4
    if pos + n > len(data):
        raise ValueError('mã chương trình vượt quá blob')
    return {'version': version, 'type': ptype, 'keywords': kws, 'local_keywords': local, 'code': data[pos:pos + n]}


def glsl_text(entry_data):
    """Mã GLSL của một sub-program GLES (từ '#ifdef VERTEX' tới NUL đầu tiên). Rỗng -> ValueError (không ghi file
    0 byte như §11.3 cũ)."""
    code = None
    try:
        code = parse_entry(entry_data)['code']
    except (struct.error, ValueError):
        code = None
    if not code or (b'#ifdef VERTEX' not in code and b'#version' not in code):
        code = entry_data            # định dạng lạ: tìm thẳng trong blob
    start = code.find(b'#ifdef VERTEX')
    if start < 0:
        start = code.find(b'#version')
    if start < 0:
        raise ValueError('không thấy mã GLSL (#ifdef VERTEX / #version) trong blob')
    text = code[start:].split(b'\x00', 1)[0].decode('utf-8', 'replace').rstrip()
    if not text:
        raise ValueError('mã GLSL rỗng')
    return text + '\n'


def state_value(v, names=None, defaults=None, material_floats=None):
    """SerializedShaderFloatValue {val, name} -> (chuỗi in, số | None nếu giá trị lấy từ property).

    Theo property ([_ZWrite]...) thì in kèm giá trị của material nếu có, không thì mặc định của shader."""
    v = v or {}
    prop = v.get('name') or ''
    x = v.get('val', 0.0)

    def label(n):
        try:
            return names.get(int(n), f'{n:g}') if names else f'{float(n):g}'
        except (TypeError, ValueError):
            return str(n)
    if prop not in _NOPROP:
        if prop in (material_floats or {}):
            return f'[{prop}] (material: {label(material_floats[prop])})', None
        if prop in (defaults or {}):
            return f'[{prop}] (mặc định shader: {label(defaults[prop][0])})', None
        return f'[{prop}]', None
    return label(x), x


def state_lines(state, defaults=None, material_floats=None):
    """Render state của một pass -> list dòng (Blend, BlendOp, ZWrite, ZTest, Cull, ColorMask, Offset, AlphaToMask)."""
    state = state or {}

    def val(v, names=None):
        return state_value(v, names, defaults, material_floats)
    lines = []
    rt = state.get('rtBlend0') or {}
    src, srcv = val(rt.get('srcBlend'), BLEND)
    dst, dstv = val(rt.get('destBlend'), BLEND)
    if srcv == 1 and dstv == 0:
        lines.append('Blend Off')
    else:
        line = f'Blend {src} {dst}'
        sa, _ = val(rt.get('srcBlendAlpha'), BLEND)
        da, _ = val(rt.get('destBlendAlpha'), BLEND)
        if (sa, da) != (src, dst):
            line += f', {sa} {da}'
        lines.append(line)
        op, opv = val(rt.get('blendOp'), BLEND_OP)
        if opv != 0:
            lines.append(f'BlendOp {op}')
    for title, field, names in (('ZWrite', 'zWrite', ONOFF), ('ZTest', 'zTest', ZTEST), ('Cull', 'culling', CULL)):
        lines.append(f'{title} {val(state.get(field), names)[0]}')
    mask = int((rt.get('colMask') or {}).get('val', 15))
    if mask != 15:
        lines.append('ColorMask ' + (''.join(c for b, c in ((8, 'R'), (4, 'G'), (2, 'B'), (1, 'A')) if mask & b) or '0'))
    of, ofv = val(state.get('offsetFactor'))
    ou, ouv = val(state.get('offsetUnits'))
    if (ofv, ouv) != (0.0, 0.0):
        lines.append(f'Offset {of}, {ou}')
    if (state.get('alphaToMask') or {}).get('val', 0):
        lines.append('AlphaToMask On')
    return lines


def tags_text(tags):
    items = (tags or {}).get('tags') if isinstance(tags, dict) else tags
    return ' '.join(f'{k}={v}' for k, v in (items or []))


# ---- chọn shader ----------------------------------------------------------------------------------
class ShaderData:
    """Một object Shader đã đọc: tree, tên, nền GLES, keyword names, số biến thể GLES."""

    def __init__(self, obj, tree):
        self.obj = obj
        self.tree = tree
        self.name = shader_name_of(tree)
        self.pf = tree.get('m_ParsedForm') or {}
        self.names = list(self.pf.get('m_KeywordNames') or [])
        self.gles = gles_platform(tree.get('platforms'))

    def passes(self):
        for si, ss in enumerate(self.pf.get('m_SubShaders') or []):
            for pj, ps in enumerate(ss.get('m_Passes') or []):
                yield si, ss, pj, ps

    def pass_tiers(self, ps):
        """([(tier, [sp GLES])] các tier có chương trình GLES, số sub-program nền khác bị loại (mọi tier))."""
        if not self.gles:
            return [], 0
        out, other = [], 0
        for tier, group in tier_groups(ps.get('progVertex')):
            kept, n = gles_subprograms({'m_SubPrograms': group}, self.gles[2])
            other += n
            if kept:
                out.append((tier, kept))
        return out, other

    def tier_variants(self, ps, sps):
        """[(keyword, sp)] của các sub-program một tier (bỏ trùng); keyword None khi phải đọc từ blob."""
        by_idx = name_index(ps)
        return unique_variants([(keyword_set(sp, self.names, by_idx), sp) for sp in sps])

    def variants(self, ps, tier=None):
        """[(keyword, sp)] GLES của pass trong một tier (mặc định: tier cao nhất có GLES, xem choose_tier), số
        sub-program nền khác."""
        tiers, other = self.pass_tiers(ps)
        if not tiers:
            return [], other
        t, _ = choose_tier([t for t, _ in tiers], tier)
        return self.tier_variants(ps, dict(tiers)[t]), other

    def variant_count(self, tier=None):
        return sum(len(self.variants(ps, tier)[0]) for _, _, _, ps in self.passes())


def _version_tuple(obj):
    v = getattr(obj, 'version', None)
    try:
        return tuple(int(x) for x in tuple(v)[:2])
    except (TypeError, ValueError):
        return None


def load_shaders(objs, want):
    """[ShaderData] có tên đúng `want`."""
    out = []
    for o in objs.of_type('Shader'):
        name, _, _ = objs.shader(o)
        if name == want:
            t = objs.tree(o, 'Shader')
            if t is not None:
                out.append(ShaderData(o, t))
    return out


def material_users(objs):
    """{key shader: [tên material]} và {tên material: [(material obj, tree, shader obj)]}."""
    users = collections.defaultdict(list)
    mats = collections.defaultdict(list)
    for m in objs.of_type('Material'):
        d = objs.tree(m, 'Material')
        if d is None:
            continue
        s = objs.deref(m, d.get('m_Shader'), 'shader của material')
        if s is not None:
            users[key(s)].append(d.get('m_Name') or '')
        mats[d.get('m_Name') or ''].append((m, d, s))
    return users, mats


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py glsl',
        description='Lấy GLSL (GLES) đúng biến thể keyword của một shader trong APK / bundle Unity, kèm liệt kê '
                    'shader, bộ keyword và render state (docs/06 §5.7).',
        epilog='Ví dụ: u2c.py glsl game.apk "Universal Render Pipeline/Lit" out _MAIN_LIGHT_SHADOWS _FORWARD_PLUS | '
               'u2c.py glsl game.apk "Toony Colors Pro 2/Hybrid Shader 2" out --material Shooter | '
               'u2c.py glsl game.apk --list Toony')
    parser.add_argument('input', help=loader.INPUT_HELP)
    parser.add_argument('shader', nargs='?', help='tên shader ĐÚNG như m_ParsedForm.m_Name (xem --list); với --list '
                                                  'là chuỗi lọc')
    parser.add_argument('out', nargs='?', help='thư mục ra .glsl (không cần với --list/--variants/--state)')
    parser.add_argument('keywords', nargs='*', metavar='KEYWORD',
                        help='keyword cần bật: m_ValidKeywords của material + keyword toàn cục của pipeline')
    parser.add_argument('--material', help='lấy thêm keyword từ material này và dùng đúng bản shader nó tham chiếu')
    parser.add_argument('--file', help='chọn bản shader nằm trong file có tên chứa chuỗi này (khi trùng tên)')
    parser.add_argument('--list', action='store_true', help='liệt kê shader (tên, nền, số pass, số biến thể GLES)')
    parser.add_argument('--variants', action='store_true', help='in các bộ keyword GLES của từng pass')
    parser.add_argument('--state', action='store_true', help='in render state từng pass (blend, zwrite, ztest, cull)')
    parser.add_argument('--all', action='store_true', help='ghi MỌI biến thể GLES của mọi pass (mỗi pass một thư mục; '
                                                          'biến thể có mã khác ở tier khác ghi thêm vào tier<N>/)')
    parser.add_argument('--tier', type=int, choices=(0, 1, 2), default=None,
                        help='tier phần cứng: 0 = Tier1 (máy yếu), 1 = Tier2 (GLES3/Vulkan Android), 2 = Tier3. '
                             'Mặc định: tier cao nhất có trong pass. Lệnh báo khi tier khác có mã khác')
    parser.add_argument('--limit', type=int, default=200, help='số bộ keyword tối đa in mỗi pass với --variants '
                                                               '(0 = tất cả)')
    args = parser.parse_args(argv)
    cli.existing_path(args.input)
    writing = not (args.list or args.variants or args.state)
    if not args.list and not args.shader:
        raise UserError('cần tên shader (hoặc --list để xem danh sách)')
    if writing and not args.out:
        raise UserError('cần thư mục ra (hoặc dùng --variants / --state / --list)')
    if args.list and (args.variants or args.state or args.all):
        raise UserError('--list không dùng chung với --variants / --state / --all')
    if args.all and not writing:
        raise UserError('--all ghi file, không dùng chung với --variants / --state')
    if args.limit < 0:
        raise UserError('--limit phải >= 0')
    if writing and os.path.exists(args.out) and not os.path.isdir(args.out):
        raise UserError(f'thư mục ra là một file: {args.out}')
    if writing:
        import lz4.block  # noqa: F401  (thiếu lz4 -> exit 3 trước khi nạp APK)
    wanted = set(args.keywords)
    if not writing and args.out:
        wanted.add(args.out)        # --variants/--state: tham số thứ ba là keyword, không phải thư mục
    tally = cli.Tally()
    failures = cli.Tally()
    with loader.open_input(args.input, tally) as src:
        objs = Objects(src.objects, tally)
        print(f'Nguồn: {src.describe()}')
        print(f'Unity: {src.unity_version() or "?"}')
        if args.list:
            return list_shaders(objs, args.shader, tally)
        users, mats = material_users(objs)
        material_floats = {}
        cands = load_shaders(objs, args.shader)
        if args.material:
            found = mats.get(args.material) or []
            if not found:
                close = sorted(n for n in mats if args.material.lower() in n.lower())[:10]
                hint = f'. Gần giống: {", ".join(close)}' if close else ''
                raise UserError(f'không có material "{args.material}"{hint}')
            m, d, s = pick_material(found, cands, args.material, args.shader, objs, tally)
            valid, _ = uy.material_keywords(d)
            wanted |= set(valid)
            material_floats = uy.material_properties(d)['floats']
            print(f'Material "{args.material}" [{key(m)}]: keyword {" ".join(valid) or "(không)"}')
            if s is not None:
                cands = [c for c in cands if key(c.obj) == key(s)]
        if args.file:
            cands = [c for c in cands if args.file.lower() in key(c.obj).lower()]
        if not cands:
            names = sorted({objs.shader(o)[0] for o in objs.of_type('Shader')})
            close = [n for n in names if args.shader.lower() in n.lower()][:12]
            where = f' trong file chứa "{args.file}"' if args.file else ''
            hint = f'. Gần giống: {"; ".join(close)}' if close else '. Xem --list'
            raise UserError(f'không có shader tên đúng "{args.shader}"{where}{hint}')
        if len(cands) > 1:
            cands.sort(key=lambda c: (-len(users.get(key(c.obj), [])), -c.variant_count(), key(c.obj)))
            print(f'{len(cands)} bản shader trùng tên (chọn bằng --file hoặc --material):')
            for c in cands:
                print(f'  {key(c.obj)}: {c.variant_count()} biến thể GLES, {len(users.get(key(c.obj), []))} material')
        sd = cands[0]
        plats = '/'.join(PLATFORM_NAMES.get(p, str(p)) for p in sd.tree.get('platforms') or [])
        print(f'Shader "{sd.name}" [{key(sd.obj)}]: nền {plats}; keyword cần: {" ".join(sorted(wanted)) or "(không)"}')
        if sd.tree.get('m_SubProgramBlob') and not sd.tree.get('compressedBlob'):
            raise UserError('shader dạng Unity 5.3-5.4 (m_SubProgramBlob) chưa hỗ trợ')
        if not sd.pf:
            raise UserError('shader không có m_ParsedForm (Unity quá cũ hoặc shader chưa build)')
        if not sd.names:
            print('Lưu ý: dữ liệu shader dạng cũ (trước Unity 2021.2, không có m_KeywordNames): keyword lấy từ '
                  'm_NameIndices của pass hoặc từ blob.')
        if args.state:
            print_state(sd, material_floats)
        if args.variants:
            print_variants(sd, wanted, args.limit, args.tier)
        written = None
        if writing:
            if not sd.gles:
                raise UserError(f'shader không có chương trình GLES (nền: {plats or "-"}). Dùng AssetRipper Premium, '
                                f'Shader Export Format = Decompile (docs/06 §5.7 mục 3).')
            written = write_variants(sd, wanted, os.path.abspath(args.out), args.all, failures, tally, args.tier)
    tally.report()
    if written is None:
        return 0
    failures.report(title='Lỗi (pass không ghi được)')
    if written == 0:
        print('Lỗi: không ghi được file .glsl nào.', file=sys.stderr)
        return 1
    return 1 if failures else 0


def pick_material(found, cands, mat_name, shader_name, objs, tally):
    """Material tên `mat_name` dùng cho `glsl`: (obj, tree, shader obj | None). Có bản trùng tên thì ưu tiên bản dùng
    shader đang hỏi. Material dùng shader khác -> UserError nêu shader thật (không áp keyword / float của nó lên
    shader khác). Shader của material không giải được -> cảnh báo, dùng mọi bản shader cùng tên."""
    cand_keys = {key(c.obj) for c in cands}
    matching = [f for f in found if f[2] is not None and key(f[2]) in cand_keys]
    unresolved = [f for f in found if f[2] is None]
    if matching:
        chosen = matching[0]
    elif unresolved:
        chosen = unresolved[0]
        print(f'Cảnh báo: không giải được shader của material "{mat_name}"; không kiểm được nó có dùng "{shader_name}" '
              f'không, dùng mọi bản shader cùng tên.')
        tally.add('--material: shader của material không giải được (không kiểm được)', mat_name)
    else:
        real = sorted({f'"{objs.shader(f[2])[0]}" [{key(f[2])}]' for f in found})
        raise UserError(f'material "{mat_name}" dùng shader {", ".join(real)}, không phải "{shader_name}". '
                        f'Chạy lại với đúng tên shader đó (keyword / render state của material chỉ đúng với shader '
                        f'của nó).')
    if len(found) > 1:
        tally.add('material trùng tên: dùng bản khớp shader đầu tiên', f'{mat_name} x{len(found)} -> {key(chosen[0])}')
    return chosen


def list_shaders(objs, flt, tally):
    users, _ = material_users(objs)
    rows = []
    for o in objs.of_type('Shader'):
        name = objs.shader(o)[0]
        if flt and flt.lower() not in name.lower():
            continue
        t = objs.tree(o, 'Shader')
        if t is None:
            continue
        sd = ShaderData(o, t)
        npass = sum(1 for _ in sd.passes())
        rows.append((name.lower(), name, key(o), '/'.join(PLATFORM_NAMES.get(p, str(p)) for p in t.get('platforms') or []),
                     npass, sd.variant_count() if sd.gles else 0, len(users.get(key(o), []))))
    if not rows:
        raise UserError(f'không có shader nào khớp "{flt}"' if flt else 'không có shader nào')
    rows.sort()
    print(f'\n== Shader ({len(rows)})')
    for _, name, k, plats, npass, nvar, nmat in rows:
        gl = f'GLES {nvar} biến thể' if nvar else 'KHÔNG có GLES'
        print(f'  "{name}"  {plats or "-"}  pass {npass}  {gl}  material {nmat}  [{k}]')
    tally.report()
    return 0


def print_state(sd, material_floats):
    defaults = shader_defaults(sd.tree)
    for si, ss, pj, ps in sd.passes():
        if pj == 0:
            print(f'\nSubShader {si}  LOD {ss.get("m_LOD", 0)}  {tags_text(ss.get("m_Tags"))}')
        st = ps.get('m_State') or {}
        typ = ps.get('m_Type', PASS_NORMAL)
        if typ == PASS_USE:
            print(f'  Pass {pj}: UsePass "{ps.get("m_UseName")}"')
            continue
        if typ == PASS_GRAB:
            print(f'  Pass {pj}: GrabPass "{ps.get("m_TextureName") or ""}"')
            continue
        print(f'  Pass {pj} "{st.get("m_Name") or ""}"  {tags_text(st.get("m_Tags"))}')
        for line in state_lines(st, defaults, material_floats):
            print(f'    {line}')


def _tier_text(tiers):
    return ', '.join(str(t) for t in tiers)


def print_variants(sd, wanted, limit, tier=None):
    for si, ss, pj, ps in sd.passes():
        name = (ps.get('m_State') or {}).get('m_Name') or f'pass{pj}'
        tiers, other = sd.pass_tiers(ps)
        t, note = choose_tier([x for x, _ in tiers], tier)
        cands = sd.tier_variants(ps, dict(tiers)[t]) if tiers else []
        head = f'\nsub{si} p{pj} "{name}": {len(cands)} biến thể GLES'
        if len(tiers) > 1 or note:
            head += f' (tier {t}; pass có tier {_tier_text(x for x, _ in tiers)}' + (f'; {note}' if note else '') + ')'
        print(head + (f' (bỏ {other} sub-program nền khác)' if other else ''))
        if not cands:
            continue
        by_tier = [sd.tier_variants(ps, sps) for _, sps in tiers]
        if any(ks is None for c in by_tier for ks, _ in c):
            print('  (keyword theo blob: chạy không có --variants để xem bộ đã chọn)')
            continue
        freq = collections.Counter(k for ks, _ in cands for k in ks)
        print('  keyword (số biến thể có nó): ' + ', '.join(f'{k} {n}' for k, n in freq.most_common()))
        best = pick_variant(cands, wanted)
        shown = cands if not limit else cands[:limit]
        for ks, sp in shown:
            mark = ' <- chọn' if wanted and best and ks == best[0] else ''
            print(f'  [{len(ks)}] {" ".join(sorted(ks)) or "(không keyword)"}{mark}')
        if len(shown) < len(cands):
            print(f'  ... còn {len(cands) - len(shown)} bộ (--limit 0 để in hết)')
        if wanted and best:
            missing, extra, absent = split_wanted(wanted, best[0], keyword_space(by_tier))
            print(f'  chọn: [{" ".join(sorted(best[0]))}]; missing {missing}; extra {extra}'
                  + (f'; không có trong pass {absent}' if absent else ''))


def write_variants(sd, wanted, out_dir, all_variants, failures, tally, tier=None):
    """Ghi .glsl từng pass (biến thể chọn, trong một tier) hoặc mọi biến thể (--all). Trả về số file đã ghi.

    Tier: `tier` hoặc tier cao nhất có GLES của pass. Biến thể chọn có mã khác ở tier khác -> in ra và đếm vào Tally;
    với --all, biến thể có mã khác ở tier khác được ghi thêm vào <pass>/tier<N>/."""
    import lz4.block
    pi, plat, types = sd.gles
    try:
        segs = read_segments(sd.tree, pi, lambda b, n: lz4.block.decompress(b, uncompressed_size=n))
        ver = _version_tuple(sd.obj)
        table = blob_table(segs[0], 8 if ver and ver < (2019, 3) else 12)
    except Exception as err:
        raise UserError(f'không giải được blob GLES của shader: {type(err).__name__}: {err}') from None
    os.makedirs(out_dir, exist_ok=True)
    written = 0
    texts = {}

    def entry(sp):
        bi = sp.get('m_BlobIndex')
        if bi is None or not 0 <= bi < len(table):
            raise ValueError(f'm_BlobIndex {bi} ngoài bảng ({len(table)} mục)')
        off, ln, seg = table[bi]
        if seg >= len(segs) or off + ln > len(segs[seg]):
            raise ValueError(f'mục blob {bi} vượt quá đoạn {seg}')
        return segs[seg][off:off + ln]

    def text_of(sp):
        """Mã GLSL của sub-program (cache theo blob)."""
        bi = sp.get('m_BlobIndex')
        if bi not in texts:
            texts[bi] = glsl_text(entry(sp))
        return texts[bi]

    def resolve(cands):
        """Keyword None (Unity cũ) -> đọc từ blob."""
        out = []
        for ks, sp in cands:
            if ks is None:
                e = parse_entry(entry(sp))
                ks = frozenset(e['keywords'] + e['local_keywords'])
            out.append((ks, sp))
        return unique_variants(out)

    def same_code(sp_a, sp_b):
        if sp_a.get('m_BlobIndex') == sp_b.get('m_BlobIndex'):
            return True
        return text_of(sp_a) == text_of(sp_b)

    for si, ss, pj, ps in sd.passes():
        st = ps.get('m_State') or {}
        name = st.get('m_Name') or f'pass{pj}'
        label = f'sub{si}_p{pj}_{safe_name(name)}'
        typ = ps.get('m_Type', PASS_NORMAL)
        if typ != PASS_NORMAL:
            print(f'{label}: {"UsePass " + str(ps.get("m_UseName")) if typ == PASS_USE else "GrabPass"} (không có mã)')
            continue
        tiers, other = sd.pass_tiers(ps)
        if not tiers:
            msg = 'không có chương trình GLES' + (f' ({other} sub-program nền khác)' if other else '')
            print(f'{label}: {msg}')
            if other:
                tally.add('pass không có biến thể GLES', label)
            continue
        t, note = choose_tier([x for x, _ in tiers], tier)
        if note:
            tally.add('pass không có tier yêu cầu (dùng tier gần nhất)', f'{label}: {note}')
        try:
            by_tier = {x: resolve(sd.tier_variants(ps, sps)) for x, sps in tiers}
        except Exception as err:
            failures.add('không đọc được keyword từ blob', f'{label}: {type(err).__name__}: {err}')
            continue
        cands = by_tier[t]
        space = keyword_space(by_tier.values())
        tier_note = f' | tier {t}' if len(tiers) > 1 or t else ''
        header = (f'// u2c glsl: shader "{sd.name}" | SubShader {si} ({tags_text(ss.get("m_Tags"))}) | Pass {pj} '
                  f'"{name}"{tier_note}')
        if all_variants:
            written += write_all(label, header, t, cands, by_tier, out_dir, text_of, same_code, failures, tally)
            continue
        ks, sp = pick_variant(cands, wanted)
        missing, extra, absent = split_wanted(wanted, ks, space)
        line = f'{label}: {len(cands)} biến thể'
        if len(tiers) > 1:
            line += f' (tier {t}; pass có tier {_tier_text(by_tier)})'
        line += f'; chọn [{" ".join(sorted(ks))}]; missing {missing}; extra {extra}'
        if absent:
            line += f'; không có trong pass (bỏ qua) {absent}'
        print(line)
        try:
            text = text_of(sp)
        except Exception as err:
            failures.add('pass không giải được GLSL', f'{label}: {type(err).__name__}: {err}')
            continue
        differ = []
        for x, other_cands in by_tier.items():
            if x == t:
                continue
            twin = next((c for c in other_cands if c[0] == ks), None)
            try:
                if twin is not None and not same_code(twin[1], sp):
                    differ.append(x)
            except Exception as err:
                failures.add('biến thể tier khác không giải được', f'{label} tier {x}: {type(err).__name__}: {err}')
        if differ:
            print(f'   tier {_tier_text(differ)} có mã KHÁC cho cùng bộ keyword (đang ghi tier {t}; --tier N để lấy '
                  f'bản kia, --all ghi cả hai)')
            tally.add('biến thể có mã khác giữa các tier (đã ghi tier cao nhất; xem --tier)',
                      f'{label}: tier {t} vs {_tier_text(differ)}')
        fn = label + '.glsl'
        with open(os.path.join(out_dir, fn), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(f'{header} | keyword: {" ".join(sorted(ks)) or "(không)"} | missing: {" ".join(missing) or "-"} '
                     f'| extra: {" ".join(extra) or "-"}'
                     + (f' | không có trong pass: {" ".join(absent)}' if absent else '')
                     + (f' | tier khác mã: {_tier_text(differ)}' if differ else '') + f'\n{text}')
        written += 1
        print(f'   -> {fn} ({len(text)} ký tự)')
    return written


def write_all(label, header, tier, cands, by_tier, out_dir, text_of, same_code, failures, tally):
    """--all: mọi biến thể của tier chọn vào <pass>/vNNNN.glsl + index.txt; biến thể của tier khác có mã khác (hoặc
    bộ keyword không có ở tier chọn) vào <pass>/tier<N>/vNNNN.glsl + index.txt. Trả về số file đã ghi."""
    written = 0

    def dump(folder, items, tier_label):
        nonlocal written
        os.makedirs(folder, exist_ok=True)
        index = []
        for k, (ks, sp) in items:
            fn = f'v{k:04d}.glsl'
            try:
                text = text_of(sp)
            except Exception as err:
                failures.add('biến thể không giải được', f'{label}/{tier_label}{fn}: {type(err).__name__}: {err}')
                continue
            with open(os.path.join(folder, fn), 'w', encoding='utf-8', newline='\n') as fh:
                fh.write(f'{header} | keyword: {" ".join(sorted(ks)) or "(không)"}\n{text}')
            index.append(f'{fn}\t{" ".join(sorted(ks))}')
            written += 1
        with open(os.path.join(folder, 'index.txt'), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write('\n'.join(index) + '\n')
        return len(index)

    pdir = os.path.join(out_dir, label)
    n = dump(pdir, list(enumerate(cands)), '')
    extra = []
    chosen = {ks: sp for ks, sp in cands}
    for x, other_cands in by_tier.items():
        if x == tier:
            continue
        items = []
        for k, (ks, sp) in enumerate(other_cands):
            twin = chosen.get(ks)
            try:
                if twin is None or not same_code(twin, sp):
                    items.append((k, (ks, sp)))
            except Exception as err:
                failures.add('biến thể không giải được', f'{label}/tier{x}/v{k:04d}: {type(err).__name__}: {err}')
        if items:
            m = dump(os.path.join(pdir, f'tier{x}'), items, f'tier{x}/')
            extra.append(f'tier{x}/ {m}')
            tally.add('biến thể có mã khác giữa các tier (--all ghi thêm tier<N>/)', f'{label}: tier{x} {m}')
    more = f'; mã khác ở tier khác: {", ".join(extra)}' if extra else ''
    print(f'{label}: {n}/{len(cands)} biến thể tier {tier} -> {label}/{more}')
    return written
