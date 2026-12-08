"""Lệnh `apk-export`: xuất cây GameObject, mesh (.glb), texture (.png) và màu material từ APK / bundle.

    u2c.py apk-export <apk|xapk|thư mục|bundle> <thư mục ra> [--root <GameObject>...] [--tree] [--meshes]
                      [--textures] [--materials] [--depth N]

- Không chọn --tree/--meshes/--textures/--materials thì xuất cả bốn.
- --root: chỉ xuất cây con của các GameObject này (tên, hoặc đường dẫn 'Cha/Con' khớp phần cuối) cùng mesh,
  material, texture mà chúng dùng: MeshRenderer / SkinnedMeshRenderer (mesh + material), SpriteRenderer (material
  + texture của sprite), ParticleSystemRenderer (material + mesh hạt), LineRenderer / TrailRenderer (material), UI
  Image / RawImage (sprite, texture, material; cần typetree). Tên bắt đầu bằng '-' viết --root=----Ten---- (lệnh
  cũng tự nhận `--root ----Ten----`). Không có --root: mọi GameObject gốc, mọi Mesh / Material / Texture2D.
- tree.txt / tree.json: TRS local CỦA UNITY (chưa đổi trục; đổi sang Cocos bằng core.axes, docs/06 §5.4).
- meshes/*.glb: qua cocos.gltf (lật X, đảo winding, lật V; mỗi submesh một primitive mang tên material của slot,
  lấy từ MeshRenderer / SkinnedMeshRenderer dùng mesh đó, kể cả khi không có --tree / --root), kiểm lại bằng
  validate_glb. Màu đỉnh / normal / UV dạng số nguyên chuẩn hoá được chia về 0..1 (-1..1).
- materials.json: màu chính chọn theo property shader khai báo ([MainColor] từ m_Flags, rồi _BaseColor, rồi _Color),
  không lấy "_Color cuối cùng" như tool cũ (docs/06 §5.1). Có cả mọi màu / float / texture, keyword.
- Mục lỗi được đếm và in cuối lệnh; có mục lỗi thật (mesh/texture không xuất được) -> exit 1. Mesh rỗng (0 đỉnh,
  0 submesh) và texture kích thước 0 chỉ đếm "bỏ qua".
"""
import argparse
import json
import os
import re
import sys

from ..core import builtin_shaders, cli, color
from ..core import unity_yaml as uy
from ..core.cli import UserError
from ..cocos import gltf
from . import loader, mesh_adapter
from .objects import TRANSFORM_TYPES, Objects, key, ref_ids, roots_by_file, scene_files, texture_format

KINDS = ('tree', 'meshes', 'textures', 'materials')
RENDERERS = ('MeshRenderer', 'SkinnedMeshRenderer')      # renderer có mesh với slot material
# renderer khác (cùng gốc Renderer, có m_Materials) mà --root thu đủ đồ: material + sprite / mesh hạt
OTHER_RENDERERS = ('SpriteRenderer', 'ParticleSystemRenderer', 'LineRenderer', 'TrailRenderer')
PARTICLE_MESHES = ('m_Mesh', 'm_Mesh1', 'm_Mesh2', 'm_Mesh3')
# script UI (MonoBehaviour) có sprite / texture / material: trường cần đọc từ typetree
UI_GRAPHICS = {'UnityEngine.UI.Image': ('m_Sprite', 'm_Material'),
               'UnityEngine.UI.RawImage': ('m_Texture', 'm_Material')}
# trường giữ lại trong tree.json theo loại component (PPtr được đổi thành tên object)
FIELDS = {
    'MeshRenderer': ('m_Enabled', 'm_CastShadows', 'm_ReceiveShadows', 'm_SortingOrder'),
    'SkinnedMeshRenderer': ('m_Enabled', 'm_CastShadows', 'm_ReceiveShadows', 'm_RootBone', 'm_UpdateWhenOffscreen'),
    'BoxCollider': ('m_Enabled', 'm_IsTrigger', 'm_Center', 'm_Size'),
    'SphereCollider': ('m_Enabled', 'm_IsTrigger', 'm_Center', 'm_Radius'),
    'CapsuleCollider': ('m_Enabled', 'm_IsTrigger', 'm_Center', 'm_Radius', 'm_Height', 'm_Direction'),
    'MeshCollider': ('m_Enabled', 'm_IsTrigger', 'm_Convex', 'm_Mesh'),
    'Rigidbody': ('m_Mass', 'm_IsKinematic', 'm_UseGravity', 'm_Constraints'),
    'Light': ('m_Enabled', 'm_Type', 'm_Color', 'm_Intensity', 'm_Range', 'm_SpotAngle', 'm_Shadows',
              'm_UseColorTemperature', 'm_ColorTemperature', 'm_CullingMask'),
    'Camera': ('m_Enabled', 'm_ClearFlags', 'm_BackGroundColor', 'orthographic', 'orthographic size',
               'field of view', 'near clip plane', 'far clip plane', 'm_CullingMask', 'm_Depth'),
    'SpriteRenderer': ('m_Enabled', 'm_Sprite', 'm_Color', 'm_FlipX', 'm_FlipY', 'm_SortingOrder', 'm_DrawMode',
                       'm_Size'),
    'AudioSource': ('m_Enabled', 'm_audioClip', 'm_PlayOnAwake', 'm_Volume', 'Loop', 'Mute'),
    'Animator': ('m_Enabled', 'm_Controller', 'm_Avatar', 'm_ApplyRootMotion'),
    'Animation': ('m_Enabled', 'm_Animation', 'm_Animations', 'm_PlayAutomatically', 'm_WrapMode'),
}
_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {'con', 'prn', 'aux', 'nul'} | {f'com{i}' for i in range(1, 10)} | {f'lpt{i}' for i in range(1, 10)}


def safe_name(name, fallback='unnamed', limit=100):
    """Tên file an toàn trên Windows/macOS/Linux."""
    s = _BAD_CHARS.sub('_', str(name or '')).strip().rstrip('. ')
    s = s[:limit] or fallback
    if s.lower() in _RESERVED:
        s += '_'
    return s


class UniqueNames:
    """Cấp tên file không trùng (không phân biệt hoa thường): 'A', 'A_2', 'A_3'..."""

    def __init__(self):
        self.used = set()

    def get(self, name, ext):
        base = safe_name(name)
        cand, n = base, 1
        while (cand + ext).lower() in self.used:
            n += 1
            cand = f'{base}_{n}'
        self.used.add((cand + ext).lower())
        return cand + ext


def _num(v, nd=6):
    return round(float(v), nd)


def _vec(d, keys, nd=6):
    return [_num((d or {}).get(k, 0.0), nd) for k in keys]


def _failed(tally, what, label, err):
    """Đếm một lỗi theo object; thiếu gói Python thì không nuốt (để lệnh thoát 3)."""
    if isinstance(err, ModuleNotFoundError):
        raise err
    tally.add(what, f'{label}: {type(err).__name__}: {err}')


def _plain(value):
    """Typetree -> dạng so sánh được (tuple -> list) để so khoá m_RenderDataKey."""
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value


class Exporter:
    def __init__(self, objs, tally):
        self.objs = objs
        self.tally = tally
        self.meshes = {}         # key -> (obj, [tên material theo slot] | None)
        self.materials = {}      # key -> obj
        self.textures = {}       # key -> obj: texture của sprite / RawImage (ngoài texture của material)
        self.lines = []
        # thu cả đồ của renderer không phải Mesh và UI Image (chỉ cần với --root; không --root thì xuất mọi thứ)
        self.collect_extras = True

    # ---- thu mesh / material / texture -------------------------------------------------
    def add_mesh(self, mesh_obj, mats=None):
        """Ghi nhận mesh cùng tên material theo slot (giữ bản đầu tiên có tên slot)."""
        if mesh_obj is None:
            return
        names = [self.objs.name(m) if m is not None else None for m in mats] if mats else None
        prev = self.meshes.get(key(mesh_obj))
        if prev is None or (prev[1] is None and names):
            self.meshes[key(mesh_obj)] = (mesh_obj, names)

    def add_materials(self, mats):
        for m in mats or []:
            if m is not None and m.type.name == 'Material':
                self.materials[key(m)] = m

    def add_texture(self, tex):
        if tex is not None and tex.type.name == 'Texture2D':
            self.textures[key(tex)] = tex

    def sprite_textures(self, owner, ref, what):
        """Texture của Sprite mà `owner` tham chiếu: m_RD.texture (+ alphaTexture), sprite trong SpriteAtlas thì
        lấy texture của atlas theo m_RenderDataKey."""
        sp = self.objs.deref(owner, ref, what)
        if sp is None or sp.type.name != 'Sprite':
            return []
        d = self.objs.tree(sp, 'Sprite')
        if d is None:
            return []
        rd = d.get('m_RD') or {}
        out = [t for t in (self.objs.deref(sp, rd.get(f), f'{f} của Sprite') for f in ('texture', 'alphaTexture'))
               if t is not None]
        if not out and ref_ids(d.get('m_SpriteAtlas'))[1]:
            atlas = self.objs.deref(sp, d.get('m_SpriteAtlas'), 'm_SpriteAtlas của Sprite')
            ad = self.objs.tree(atlas, 'SpriteAtlas') if atlas is not None else None
            entries = list((ad or {}).get('m_RenderDataMap') or [])
            want = _plain(d.get('m_RenderDataKey'))
            hit = [e for e in entries if isinstance(e, (list, tuple)) and len(e) == 2 and _plain(e[0]) == want]
            for _, data in hit or entries:      # không khớp khoá: lấy mọi trang của atlas
                for f in ('texture', 'alphaTexture'):
                    t = self.objs.deref(atlas, (data or {}).get(f), f'{f} của SpriteAtlas')
                    if t is not None:
                        out.append(t)
        if not out:
            self.tally.add('Sprite không có texture (bỏ qua)', key(sp))
        return out

    def mesh_of_filter(self, renderer, rtree):
        """Mesh của MeshFilter cùng GameObject với MeshRenderer."""
        go = self.objs.deref(renderer, (rtree or {}).get('m_GameObject'), 'm_GameObject của MeshRenderer')
        g = self.objs.tree(go, 'GameObject') if go is not None else None
        if g is None:
            return None
        for c in self.objs.components(go, g):
            if c.type.name == 'MeshFilter':
                d = self.objs.tree(c, 'MeshFilter')
                return self.objs.deref(c, (d or {}).get('m_Mesh'), 'm_Mesh của MeshFilter')
        return None

    def collect_renderer_slots(self):
        """Tên material theo slot cho mọi mesh có renderer (MeshFilter + MeshRenderer, SkinnedMeshRenderer), không
        cần duyệt cây: primitive trong glb mang đúng tên material của slot cả khi không dùng --tree / --root."""
        for r in self.objs.of_type(*RENDERERS):
            typ = r.type.name
            d = self.objs.tree(r, typ)
            if d is None:
                continue
            if typ == 'SkinnedMeshRenderer':
                mesh = self.objs.deref(r, d.get('m_Mesh'), 'm_Mesh của SkinnedMeshRenderer')
            else:
                mesh = self.mesh_of_filter(r, d)
            mats = [self.objs.deref(r, m, 'material của renderer') for m in d.get('m_Materials') or []]
            self.add_mesh(mesh, mats)

    def collect_ui_graphic(self, mb, script):
        """Image / RawImage: sprite, texture, material đọc từ typetree của MonoBehaviour."""
        d = self.objs.tree(mb, f'{script.split(".")[-1]} (sprite/texture/material chưa thu)')
        if d is None:
            return
        for f in UI_GRAPHICS[script]:
            if f == 'm_Sprite':
                for t in self.sprite_textures(mb, d.get(f), f'm_Sprite của {script}'):
                    self.add_texture(t)
            elif f == 'm_Texture':
                self.add_texture(self.objs.deref(mb, d.get(f), f'm_Texture của {script}'))
            else:
                self.add_materials([self.objs.deref(mb, d.get(f), f'm_Material của {script}')])

    def collect_component(self, c, typ, d):
        """Material / texture / mesh của renderer không phải Mesh (--root): SpriteRenderer, ParticleSystemRenderer,
        LineRenderer, TrailRenderer. Renderer loại khác: thu material, phần riêng của nó thì đếm vào Tally."""
        if 'm_Materials' not in d or typ in RENDERERS:
            return
        self.add_materials([self.objs.deref(c, m, f'material của {typ}') for m in d.get('m_Materials') or []])
        if typ == 'SpriteRenderer':
            for t in self.sprite_textures(c, d.get('m_Sprite'), 'm_Sprite của SpriteRenderer'):
                self.add_texture(t)
        elif typ == 'ParticleSystemRenderer':
            for f in PARTICLE_MESHES:
                self.add_mesh(self.objs.deref(c, d.get(f), f'{f} của ParticleSystemRenderer'))
        elif typ not in OTHER_RENDERERS:
            self.tally.add('renderer loại khác: chỉ thu material (texture/mesh riêng chưa xuất)', f'{typ} {key(c)}')

    # ---- giá trị ----------------------------------------------------------------------
    def simplify(self, owner, value, depth=0):
        """Typetree -> JSON gọn: PPtr -> tên object đích (hoặc null), vector/màu giữ dạng dict số."""
        if isinstance(value, dict):
            if set(value) == {'m_FileID', 'm_PathID'}:
                target = self.objs.deref(owner, value)
                if target is None:
                    return None
                return {'name': self.objs.name(target), 'type': target.type.name, 'key': key(target)}
            if depth > 4:
                return '...'
            return {k: self.simplify(owner, v, depth + 1) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [self.simplify(owner, v, depth + 1) for v in value[:64]]
        if isinstance(value, float):
            return _num(value)
        if isinstance(value, (bytes, bytearray)):
            return f'<{len(value)} byte>'
        return value

    # ---- cây ----------------------------------------------------------------------------
    def node(self, tr, depth=0, collect=True, seen=None):
        """Transform -> dict node (đệ quy theo m_Children); thu mesh/material nếu collect."""
        seen = set() if seen is None else seen
        k = (id(tr.assets_file), tr.path_id)
        if k in seen:
            self.tally.add('Transform lặp (vòng cha-con) bỏ qua', key(tr))
            return None
        seen.add(k)
        t = self.objs.tree(tr, 'Transform')
        go = self.objs.game_object_of(tr, t) if t else None
        g = self.objs.tree(go, 'GameObject') if go is not None else None
        if t is None or g is None:
            return None
        n = {'name': g.get('m_Name') or '', 'key': key(go), 'active': bool(g.get('m_IsActive', 1)),
             'layer': g.get('m_Layer', 0), 'tag': g.get('m_TagString') or g.get('m_Tag'),
             'pos': _vec(t.get('m_LocalPosition'), 'xyz'), 'rot': _vec(t.get('m_LocalRotation'), 'xyzw'),
             'scale': _vec(t.get('m_LocalScale'), 'xyz'), 'components': []}
        if tr.type.name == 'RectTransform':
            n['rect'] = {f: _vec(t.get(f), 'xy') for f in ('m_AnchorMin', 'm_AnchorMax', 'm_AnchoredPosition',
                                                           'm_SizeDelta', 'm_Pivot')}
        comps = self.objs.components(go, g)
        mesh_obj, mats = None, None
        for c in comps:
            typ = c.type.name
            if typ in TRANSFORM_TYPES:
                continue
            entry = {'type': typ}
            if typ == 'MonoBehaviour':
                entry['script'] = self.objs.script_name(c)
                if collect and self.collect_extras and entry['script'] in UI_GRAPHICS:
                    self.collect_ui_graphic(c, entry['script'])
            else:
                d = self.objs.tree(c, typ)
                if d is not None:
                    if typ in ('MeshFilter', 'SkinnedMeshRenderer'):
                        m = self.objs.deref(c, d.get('m_Mesh'), f'm_Mesh của {typ}')
                        if m is not None:
                            mesh_obj = m
                    if typ in RENDERERS:
                        mats = [self.objs.deref(c, r, 'material của renderer') for r in d.get('m_Materials') or []]
                    elif collect and self.collect_extras:
                        self.collect_component(c, typ, d)
                    fields = {f: self.simplify(c, d[f]) for f in FIELDS.get(typ, ()) if f in d}
                    if fields:
                        entry['fields'] = fields
            n['components'].append(entry)
        if mesh_obj is not None:
            n['mesh'] = {'name': self.objs.name(mesh_obj), 'key': key(mesh_obj)}
        if mats is not None:
            n['materials'] = [{'name': self.objs.name(m), 'key': key(m)} if m is not None else None for m in mats]
        if collect:
            self.add_mesh(mesh_obj, mats)
            self.add_materials(mats)
        n['children'] = []
        for ch in t.get('m_Children') or []:
            cobj = self.objs.deref(tr, ch, 'm_Children của Transform')
            if cobj is None:
                continue
            sub = self.node(cobj, depth + 1, collect, seen)
            if sub is not None:
                n['children'].append(sub)
        return n

    def text(self, n, depth=0, max_depth=None, out=None):
        """Dòng text kiểu apk_room_dump."""
        out = out if out is not None else []
        if max_depth is not None and depth > max_depth:
            return out
        f = lambda v: '(' + ', '.join(f'{x:g}' for x in (round(y, 4) for y in v)) + ')'  # noqa: E731
        parts = ['  ' * depth + n['name'] + ('' if n['active'] else ' (inactive)'),
                 f'pos={f(n["pos"])} rot={f(n["rot"])} scale={f(n["scale"])}']
        if 'mesh' in n:
            parts.append(f'mesh={n["mesh"]["name"]}')
        if n.get('materials'):
            parts.append('mat=' + ','.join(m['name'] if m else 'null' for m in n['materials']))
        other = [c.get('script') or c['type'] for c in n['components']
                 if c['type'] not in ('MeshFilter', 'MeshRenderer')]
        if other:
            parts.append('comps=' + ','.join(other))
        out.append(' '.join(parts))
        for ch in n['children']:
            self.text(ch, depth + 1, max_depth, out)
        return out


def find_roots(objs, wanted, tally):
    """GameObject theo tên (hoặc 'Cha/Con' khớp phần cuối đường dẫn) -> [(Transform, nhãn)]."""
    by_last = {}
    for w in wanted:
        by_last.setdefault(w.rstrip('/').split('/')[-1], []).append(w)
    found, hit = [], set()
    for go in objs.of_type('GameObject'):
        nm = objs.name(go)
        if nm not in by_last:
            continue
        tr = objs.transform_of(go)
        if tr is None:
            tally.add('GameObject không có Transform', key(go))
            continue
        path = None
        for w in by_last[nm]:
            if '/' in w:
                path = path or objs.path_of(tr)
                if not (path == w or path.endswith('/' + w)):
                    continue
            found.append((tr, w))
            hit.add(w)
            break
    missing = [w for w in wanted if w not in hit]
    return found, missing


def material_record(objs, mobj, tally, tex_files):
    """Dict JSON của một material: shader, keyword, màu chính (theo property shader khai báo), mọi property."""
    d = objs.tree(mobj, 'Material')
    if d is None:
        return None
    name = d.get('m_Name') or ''
    sname, props, defaults = objs.material_shader(mobj, d)
    p = uy.material_properties(d)
    if p['unparsed']:
        tally.add('property material không đọc được', f'{name}: {p["unparsed"]}')
    valid, invalid = uy.material_keywords(d)
    rec = {'name': name, 'key': key(mobj), 'shader': sname, 'keywords': valid, 'invalid_keywords': invalid,
           'render_queue': d.get('m_CustomRenderQueue')}
    names_in_shader = None if props is None else {n for n, _ in props}

    def pick(kind, prop_fn, store):
        if props is None:
            cands = ('_BaseColor', '_Color') if kind == 'color' else ('_BaseMap', '_MainTex')
            prop = next((c for c in cands if c in store), None)
            src = 'đoán (không đọc được shader)' if prop else None
            if kind == 'color':          # đếm một lần mỗi material (pick gọi cho cả màu lẫn texture)
                tally.add('material không đọc được shader: màu/texture chính là đoán', name)
            return prop, src
        prop = prop_fn(props)
        return prop, ('shader' if prop else None)

    cprop, csrc = pick('color', builtin_shaders.main_color_property, p['colors'])
    rec['main_color_property'] = cprop
    rec['main_color_from'] = csrc
    value = None
    if cprop:
        if cprop in p['colors']:
            value = p['colors'][cprop]
        elif cprop in defaults:
            value, rec['main_color_from'] = defaults[cprop], 'mặc định shader (material không lưu)'
    rec['main_color'] = [_num(v) for v in value] if value else None
    rec['main_color_255'] = list(color.color_to255(value)) if value else None

    tprop, _ = pick('texture', builtin_shaders.main_texture_property, p['textures'])
    rec['main_texture_property'] = tprop
    textures = {}
    for tname, tv in p['textures'].items():
        tobj = objs.deref(mobj, tv['texture'], 'texture của material')
        entry = {'scale': [_num(x) for x in tv['scale']], 'offset': [_num(x) for x in tv['offset']]}
        if tobj is not None:
            entry.update({'texture': objs.name(tobj), 'key': key(tobj), 'type': tobj.type.name,
                          'file': tex_files.get(key(tobj))})
        else:
            entry['texture'] = None
        textures[tname] = entry
    rec['main_texture'] = textures.get(tprop) if tprop else None
    if names_in_shader is not None:
        stale = sorted(set(p['colors']) - names_in_shader)
        if stale:
            rec['colors_not_in_shader'] = stale       # giá trị cũ còn lưu trong material, shader không dùng (§5.1)
    rec['colors'] = {k: [_num(x) for x in v] for k, v in p['colors'].items()}
    rec['floats'] = {k: _num(v) for k, v in p['floats'].items()}
    if p['ints']:
        rec['ints'] = p['ints']
    rec['textures'] = textures
    return rec


def material_textures(objs, mobj):
    """Texture2D mà material tham chiếu (mọi tex env)."""
    d = objs.tree(mobj, 'Material')
    out = []
    if d is None:
        return out
    for tv in uy.material_properties(d)['textures'].values():
        t = objs.deref(mobj, tv['texture'], 'texture của material')
        if t is not None and t.type.name == 'Texture2D':
            out.append(t)
    return out


def _write_json(path, data):
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
        fh.write('\n')


def join_dash_roots(argv, parser):
    """`--root ----GamePlay----` -> `--root=----GamePlay----`: argparse coi giá trị bắt đầu bằng '-' là option.
    Chỉ ghép khi giá trị không phải (tiền tố của) một option của lệnh."""
    options = [o for o in parser._option_string_actions if o.startswith('--')]
    out, i = [], 0
    argv = list(argv)
    while i < len(argv):
        a = argv[i]
        nxt = argv[i + 1] if i + 1 < len(argv) else None
        is_option = nxt is not None and any(o.startswith(nxt.split('=', 1)[0]) for o in options + ['-h'])
        if a == '--root' and nxt and nxt.startswith('-') and nxt != '--' and not is_option:
            out.append(f'--root={nxt}')
            i += 2
            continue
        out.append(a)
        i += 1
    return out


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py apk-export',
        description='Xuất cây GameObject (tree.txt/json), mesh (.glb), texture (.png) và màu material '
                    '(materials.json) từ APK / XAPK / thư mục / bundle Unity.',
        epilog='Ví dụ: u2c.py apk-export game.apk out --root Level_01 Player | '
               'u2c.py apk-export game.apk out --root=----GamePlay---- | '
               'u2c.py apk-export game.apk out --meshes --materials')
    parser.add_argument('input', help=loader.INPUT_HELP)
    parser.add_argument('out', help='thư mục ra (tạo nếu chưa có; file cùng tên bị ghi đè)')
    parser.add_argument('--root', nargs='+', action='extend', default=[], metavar='GAMEOBJECT',
                        help='chỉ xuất cây con của các GameObject này (tên, hoặc "Cha/Con") cùng mesh, material, '
                             'texture chúng dùng. Tên bắt đầu bằng "-": --root=----Ten----')
    parser.add_argument('--tree', action='store_true', help='tree.txt + tree.json (TRS local của Unity)')
    parser.add_argument('--meshes', action='store_true', help='meshes/*.glb + meshes.json')
    parser.add_argument('--textures', action='store_true', help='textures/*.png + textures.json')
    parser.add_argument('--materials', action='store_true', help='materials.json (shader, keyword, màu chính...)')
    parser.add_argument('--depth', type=int, default=None, help='độ sâu tối đa khi in cây ra màn hình / tree.txt')
    args = parser.parse_args(join_dash_roots(argv, parser))
    if args.depth is not None and args.depth < 0:
        raise UserError('--depth phải >= 0')
    kinds = {k for k in KINDS if getattr(args, k)} or set(KINDS)
    out_dir = os.path.abspath(args.out)
    cli.existing_path(args.input)
    if os.path.isfile(out_dir):
        raise UserError(f'thư mục ra là một file: {args.out}')
    if 'textures' in kinds:
        # thiếu Pillow / bộ giải nén texture của UnityPy -> exit 3 ngay, trước khi nạp APK
        import PIL.Image  # noqa: F401
        import UnityPy.export.Texture2DConverter  # noqa: F401  (astc_encoder, texture2ddecoder, etcpak)
    tally = cli.Tally()
    failures = cli.Tally()
    written = {}
    with loader.open_input(args.input, tally) as src:
        objs = Objects(src.objects, tally)
        ex = Exporter(objs, tally)
        ex.collect_extras = bool(args.root)
        print(f'Nguồn: {src.describe()}')
        print(f'Unity: {src.unity_version() or "?"}')
        os.makedirs(out_dir, exist_ok=True)

        # ---- gốc cây ----
        groups = []          # (nhãn nhóm, [Transform])
        if args.root:
            found, missing = find_roots(objs, args.root, tally)
            if missing:
                similar = sorted({objs.name(g) for g in objs.of_type('GameObject')
                                  if any(m.split('/')[-1].lower() in objs.name(g).lower() for m in missing)})[:15]
                hint = f' Tên gần giống: {", ".join(similar)}' if similar else ''
                if not found:
                    raise UserError(f'không tìm thấy GameObject: {", ".join(missing)}.{hint}')
                tally.add('--root không tìm thấy', ', '.join(missing))
            for tr, w in found:
                groups.append((f'{w} (file {key(tr).split(":")[0]})', [tr]))
        elif 'tree' in kinds:
            scenes = scene_files(objs)
            roots = roots_by_file(objs)
            order = sorted(roots, key=lambda f: (f not in scenes, os.path.basename((f.name or '')).lower()))
            for f in order:
                label = scenes.get(f) or 'asset (prefab / resources)'
                groups.append((f'{os.path.basename(f.name or "")}: {label}', [tr for tr, _ in roots[f]]))

        tree_doc = []
        for label, trs in groups:
            nodes = [n for n in (ex.node(tr, collect=True) for tr in trs) if n is not None]
            if args.root:
                for tr, n in zip(trs, nodes):
                    n['path'] = objs.path_of(tr)
            tree_doc.append({'group': label, 'roots': nodes})
            ex.lines.append(f'==== {label}')
            for n in nodes:
                ex.text(n, 0, args.depth, ex.lines)

        if 'tree' in kinds:
            if not tree_doc:
                tally.add('không có GameObject gốc nào để dump')
            else:
                with open(os.path.join(out_dir, 'tree.txt'), 'w', encoding='utf-8', newline='\n') as fh:
                    fh.write('\n'.join(ex.lines) + '\n')
                _write_json(os.path.join(out_dir, 'tree.json'),
                            {'note': 'TRS local của Unity (chưa đổi trục), rot = quaternion (x,y,z,w)',
                             'groups': tree_doc})
                written['tree'] = sum(len(g['roots']) for g in tree_doc)
                if args.root:
                    print('\n'.join(ex.lines))
                else:
                    for g in tree_doc:
                        print(f'  {g["group"]}: {len(g["roots"])} gốc')
                print(f'-> tree.txt, tree.json ({written["tree"]} gốc)')

        # ---- danh sách mesh / material / texture ----
        if args.root:
            meshes = ex.meshes
            mats = ex.materials
        else:
            if 'meshes' in kinds and not groups:
                # không duyệt cây: vẫn lấy tên material theo slot từ mọi renderer (primitive glb mang tên slot)
                ex.collect_renderer_slots()
            meshes = {key(o): ex.meshes.get(key(o), (o, None)) for o in objs.of_type('Mesh')}
            mats = {key(o): o for o in objs.of_type('Material')}
        texs = {}
        if 'textures' in kinds:
            if args.root:
                for m in mats.values():
                    for t in material_textures(objs, m):
                        texs[key(t)] = t
                texs.update(ex.textures)         # sprite (SpriteRenderer, Image) / RawImage
            else:
                texs = {key(o): o for o in objs.of_type('Texture2D')}

        # ---- texture ----
        tex_files = {}
        if 'textures' in kinds:
            tdir = os.path.join(out_dir, 'textures')
            os.makedirs(tdir, exist_ok=True)
            names = UniqueNames()
            rows = []
            for k, t in sorted(texs.items(), key=lambda kv: (objs.name(kv[1]).lower(), kv[0])):
                nm = objs.name(t)
                try:
                    tex = t.read()
                    if not tex.m_Width or not tex.m_Height:
                        tally.add('texture kích thước 0 (bỏ qua)', nm)
                        continue
                    img = tex.image
                    fname = names.get(nm, '.png')
                    img.save(os.path.join(tdir, fname))
                except Exception as err:
                    _failed(failures, 'texture không xuất được', f'{nm} [{k}]', err)
                    continue
                tex_files[k] = f'textures/{fname}'
                rows.append({'name': nm, 'key': k, 'file': tex_files[k], 'width': tex.m_Width, 'height': tex.m_Height,
                             'format': texture_format(tex.m_TextureFormat)})
            _write_json(os.path.join(out_dir, 'textures.json'), rows)
            written['textures'] = len(rows)
            print(f'-> textures/: {len(rows)}/{len(texs)} PNG')

        # ---- material ----
        if 'materials' in kinds:
            recs = []
            for k, m in sorted(mats.items(), key=lambda kv: (objs.name(kv[1]).lower(), kv[0])):
                try:
                    rec = material_record(objs, m, tally, tex_files)
                except Exception as err:
                    _failed(failures, 'material không đọc được', f'{objs.name(m)} [{k}]', err)
                    continue
                if rec is not None:
                    recs.append(rec)
            _write_json(os.path.join(out_dir, 'materials.json'), recs)
            written['materials'] = len(recs)
            print(f'-> materials.json: {len(recs)}/{len(mats)} material')

        # ---- mesh ----
        if 'meshes' in kinds:
            mdir = os.path.join(out_dir, 'meshes')
            os.makedirs(mdir, exist_ok=True)
            names = UniqueNames()
            rows = []
            for k, (mobj, slots) in sorted(meshes.items(), key=lambda kv: (objs.name(kv[1][0]).lower(), kv[0])):
                nm = objs.name(mobj) or f'mesh_{mobj.path_id}'
                try:
                    md = mesh_adapter.from_unitypy(mobj, tally, nm)
                except mesh_adapter.EmptyMesh as err:
                    tally.add('mesh rỗng (bỏ qua)', f'{err} [{k}]')
                    continue
                except Exception as err:
                    _failed(failures, 'mesh không xuất được', f'{nm} [{k}]', err)
                    continue
                try:
                    fname = names.get(nm, '.glb')
                    path = os.path.join(mdir, fname)
                    size, warns = mesh_adapter.write_glb(md, path, slots)
                    for w in warns:
                        tally.add('cảnh báo glb', w)
                    problems = gltf.validate_glb(path)
                    if problems:
                        raise UserError('validate_glb: ' + '; '.join(problems[:3]))
                except Exception as err:
                    _failed(failures, 'mesh không xuất được', f'{nm} [{k}]', err)
                    continue
                rows.append({'name': nm, 'key': k, 'file': f'meshes/{fname}', 'vertices': md.vertex_count,
                             'submeshes': len(md.submeshes), 'materials': slots, 'bytes': size})
            _write_json(os.path.join(out_dir, 'meshes.json'), rows)
            written['meshes'] = len(rows)
            print(f'-> meshes/: {len(rows)}/{len(meshes)} glb')

    tally.report()
    failures.report(title='Lỗi (mục không xuất được)')
    if not any(written.values()):
        print('Lỗi: không xuất được gì (0 cây, 0 mesh, 0 texture, 0 material).', file=sys.stderr)
        return 1
    return 1 if failures else 0
