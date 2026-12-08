"""Lệnh `validate`: kiểm .scene/.prefab Cocos trước khi giao cho editor.

    u2c.py validate <scene|prefab|thư mục>... [--project <dự án Cocos>] [--creator <thư mục Creator>]

Kiểm (gộp validate + check_assets của Prison và validate của PerfectAngle):
1. Cấu trúc: mọi phần tử là object có __type__, __id__ là số nguyên trong mảng, _children/_components là mảng
   tham chiếu, cây cha/con nhất quán (cả con trực tiếp của cc.Scene), component trỏ đúng node, không node mồ côi
   hay tách khỏi cây (cc_scene.check_tree); node không nằm dưới hai cha; scene có đúng một cc.Scene và _globals;
   object không ai trỏ tới, _id / fileId trùng (cảnh báo). File có dạng dữ liệu lạ: báo lỗi cho file đó, kiểm
   tiếp file khác.
2. Tham chiếu asset {"__uuid__", "__expectedType__"}: uuid và sub-asset (@f9941, @6c48a...) có trong .meta của
   dự án hoặc asset nội bộ của Creator; importer khớp kiểu mong đợi (vd cc.Sprite trỏ uuid ảnh gốc thay vì
   sprite-frame -> Sliced.updateUVs lỗi lúc chạy); meta còn mà file asset đã mất.
3. __type__: class id script (23 ký tự) phải khớp một .ts.meta hoặc .js.meta (dự án hoặc nội bộ); tên class
   không phải Component (vd PoolAmount) phải có @ccclass('Tên') trong script .ts; 'cc.X' phải là class engine đăng
   ký (cần Creator). Script .ts không đọc được (không phải UTF-8) được đếm vào tổng kết, không làm dừng lệnh.

Asset nội bộ của Creator (default_ui, effect builtin...): --creator nhận thư mục bất kỳ của bản cài (gốc cài, app
path của editor đang chạy, thư mục engine hoặc editor/assets); không truyền thì đọc COCOS_CREATOR, rồi
temp/tsconfig.cocos.json của dự án, rồi vị trí mặc định của Cocos Dashboard cho creator.version. Không tìm thấy:
uuid không có trong dự án là cảnh báo "không kiểm được", không phải lỗi.
Exit 0: không lỗi; 1: có lỗi; 2: đầu vào sai / không có file nào.
"""
import argparse
import os
import sys

from ..core import cli
from ..core.cli import UserError
from ..cocos import cc_scene, cocos_assets, ids, jsonio
from . import _creator, _files, _ts

# __expectedType__ -> importer hợp lệ (đối chiếu meta Creator 3.8.8 thật)
EXPECTED = {
    'cc.SpriteFrame': {'sprite-frame', 'rt-sprite-frame'},
    'cc.Texture2D': {'texture'},
    'cc.TextureBase': {'texture', 'render-texture', 'erp-texture-cube', 'texture-cube'},
    'cc.TextureCube': {'erp-texture-cube', 'texture-cube'},
    'cc.RenderTexture': {'render-texture'},
    'cc.ImageAsset': {'image', 'gltf-embeded-image', 'texture-cube-face'},
    'cc.Mesh': {'gltf-mesh'},
    'cc.Material': {'material', 'gltf-material'},
    'cc.AudioClip': {'audio-clip'},
    'cc.TTFFont': {'ttf-font'},
    'cc.BitmapFont': {'bitmap-font'},
    'cc.LabelAtlas': {'label-atlas'},
    'cc.Font': {'ttf-font', 'bitmap-font', 'label-atlas'},
    'cc.Prefab': {'prefab', 'gltf-scene'},
    'cc.SceneAsset': {'scene'},
    'cc.EffectAsset': {'effect'},
    'cc.Skeleton': {'gltf-skeleton'},
    'cc.AnimationClip': {'gltf-animation', 'animation-clip'},
    'cc.animation.AnimationGraph': {'animation-graph'},
    'cc.animation.AnimationGraphVariant': {'animation-graph-variant'},
    'cc.animation.AnimationMask': {'animation-mask'},
    'cc.SpriteAtlas': {'auto-atlas', 'sprite-atlas'},
    'cc.JsonAsset': {'json'},
    'cc.TextAsset': {'text'},
    'cc.BufferAsset': {'buffer'},
    'cc.PhysicsMaterial': {'physics-material'},
    'cc.ParticleAsset': {'particle'},
    'cc.VideoClip': {'video-clip'},
    'cc.TerrainAsset': {'terrain'},
    'cc.RenderPipeline': {'render-pipeline'},
    'cc.TiledMapAsset': {'tiled-map'},
    'sp.SkeletonData': {'spine-data'},
    'dragonBones.DragonBonesAsset': {'dragonbones'},
    'dragonBones.DragonBonesAtlasAsset': {'dragonbones-atlas'},
}
ANY_TYPES = {None, 'cc.Asset'}
# class engine đăng ký không có tiền tố 'cc.' mà scene/prefab hay chứa (dùng khi không có Creator)
ENGINE_PLAIN = {'CCPropertyOverrideInfo'}
UNKNOWN_IMPORTERS = {'*', '?', None}
SCRIPT_IMPORTERS = ('typescript', 'javascript')
SUB_HINT = {('cc.SpriteFrame', 'image'): ids.SUB_SPRITE_FRAME, ('cc.Texture2D', 'image'): ids.SUB_TEXTURE}
DEFAULT_MAX = 30
ZERO_UUID = '00000000-0000-0000-0000-000000000000'
ZERO_CLASS_ID = ids.class_id(ZERO_UUID)


class Context:
    """Chỉ mục dùng chung cho mọi file: meta dự án, meta nội bộ Creator, script, tên class engine."""

    def __init__(self, project_root, creator, tally):
        self.project_root = project_root
        self.creator = creator
        self.tally = tally
        self.version_mismatch = False
        self.project = {}
        self.internal = {}
        self.scripts = {}          # class id -> (tên, rel, nội bộ?)
        self.ccnames = None
        self.modules_by_path = {}
        self.ts_project = None
        self._engine_names = None
        self._subs = None
        if project_root:
            db = cocos_assets.AssetDB(project_root)
            self.project = db.uuid_index(tally)
            assets = os.path.join(project_root, 'assets')
            try:
                for cid, (name, rel) in db.scripts().by_class.items():
                    self.scripts[cid] = (name, rel, False)
            except UserError as err:
                tally.add('ScriptIndex không đọc được, dùng chỉ mục meta', err)
            # ScriptIndex chỉ biết .ts; script JavaScript (importer javascript) cũng là Component hợp lệ của Cocos 3.8
            for u, e in self.project.items():
                if e.importer in SCRIPT_IMPORTERS and ids.is_uuid(u) and os.path.splitext(e.path)[1] in ('.ts', '.js'):
                    self.scripts.setdefault(ids.class_id(u), (os.path.splitext(os.path.basename(e.path))[0],
                                                              _files.rel(e.path, assets), False))
        if creator:
            self.internal = cocos_assets.index_metas(creator.assets, tally)
            for u, e in self.internal.items():
                if e.importer in SCRIPT_IMPORTERS and ids.is_uuid(u):
                    self.scripts.setdefault(ids.class_id(u), (os.path.basename(e.path).rsplit('.', 1)[0],
                                                              'db://internal/' + _files.rel(e.path, creator.assets),
                                                              True))

    def lookup(self, u):
        e = self.project.get(u)
        if e is not None:
            return e, False
        e = self.internal.get(u)
        return (e, True) if e is not None else (None, None)

    def subs_of(self, base):
        if self._subs is None:
            self._subs = {}
            for index in (self.project, self.internal):
                for u in index:
                    b, sub = ids.split_sub(u)
                    if sub:
                        self._subs.setdefault(b, []).append(sub)
        return sorted(self._subs.get(base, []))

    def ccclass_names(self):
        """{tên @ccclass: [(module, ClassDecl, là Component)]} của script dự án (parse lười)."""
        if self.ccnames is None:
            self.ccnames = {}
            if self.project_root:
                decl = _ts.engine_declarations(self.project_root, self.creator.engine if self.creator else None)
                comps, _ok = _ts.cc_components(decl)
                self.ts_project = _ts.Project(os.path.join(self.project_root, 'assets'), self.project_root, comps,
                                              self.tally)
                self.ccnames = self.ts_project.ccclass_names()
                for key, mod in self.ts_project.modules.items():
                    self.modules_by_path[key] = mod
        return self.ccnames

    def engine_names(self):
        if self._engine_names is None:
            self._engine_names = _creator.engine_class_names(self.creator.engine) if self.creator else set()
        return self._engine_names


class FileReport:
    def __init__(self, path, shown):
        self.path = path
        self.shown = shown
        self.errors = []
        self.warnings = []
        self.unchecked = []
        self.n_objects = 0
        self.n_refs = 0
        self.n_scripts = 0

    def err(self, text):
        self.errors.append(text)

    def warn(self, text):
        self.warnings.append(text)


def describe(data, i):
    """Mô tả ngắn object #i: 'node "A/B"', 'cc.Sprite trên "A/B"', 'cc.PrefabInfo#12'."""
    def node_path(n, guard=0):
        parts = []
        while isinstance(n, int) and 0 <= n < len(data) and isinstance(data[n], dict) and guard < 200:
            o = data[n]
            if o.get('__type__') == 'cc.Scene':
                break
            parts.append(str(o.get('_name', '?')))
            p = o.get('_parent')
            n = p.get('__id__') if isinstance(p, dict) else None
            guard += 1
        return '/'.join(reversed(parts)) or '(gốc)'
    if not (0 <= i < len(data)) or not isinstance(data[i], dict):
        return f'#{i}'
    o = data[i]
    t = o.get('__type__', '?')
    if t == 'cc.Node':
        return f'#{i} node "{node_path(i)}"'
    owner = o.get('node')
    if isinstance(owner, dict) and isinstance(owner.get('__id__'), int):
        return f'#{i} {t} trên "{node_path(owner["__id__"])}"'
    return f'#{i} {t}'


def iter_types(value):
    """Mọi giá trị __type__ (kể cả object lồng như cc.Vec3)."""
    if isinstance(value, dict):
        t = value.get('__type__')
        if isinstance(t, str):
            yield t
        for v in value.values():
            yield from iter_types(v)
    elif isinstance(value, list):
        for v in value:
            yield from iter_types(v)


def check_structure(data, rep, is_scene_file):
    """Kiểm cấu trúc. Trả về Scene nếu đủ điều kiện chạy check_tree, không thì None."""
    n = len(data)
    clean = True
    for i, o in enumerate(data):
        if not isinstance(o, dict):
            rep.err(f'#{i}: không phải object ({type(o).__name__})')
            clean = False
        elif not isinstance(o.get('__type__'), str):
            rep.err(f'#{i}: thiếu __type__')
    if not clean:
        return None
    for i, o in enumerate(data):
        for keys, t in cc_scene.iter_refs(o):
            if isinstance(t, bool) or not isinstance(t, int):
                rep.err(f'{describe(data, i)}.{cc_scene.format_path(keys)}: __id__ {t!r} không phải số nguyên')
                clean = False
    if not clean:
        return None
    first = data[0].get('__type__')
    if is_scene_file:
        if first != 'cc.SceneAsset':
            rep.err(f'object đầu là {first}, scene cần cc.SceneAsset')
        scenes = [i for i, o in enumerate(data) if o.get('__type__') == 'cc.Scene']
        if len(scenes) != 1:
            rep.err(f'có {len(scenes)} cc.Scene (cần đúng 1)')
            if not scenes:
                return None
        g = data[scenes[0]].get('_globals')
        gi = g.get('__id__') if isinstance(g, dict) else None
        if not isinstance(gi, int) or not (0 <= gi < n) or data[gi].get('__type__') != 'cc.SceneGlobals':
            rep.err('cc.Scene không có _globals trỏ tới cc.SceneGlobals')
    else:
        if first != 'cc.Prefab':
            rep.err(f'object đầu là {first}, prefab cần cc.Prefab')
            return None
        d = data[0].get('data')
        di = d.get('__id__') if isinstance(d, dict) else None
        if not isinstance(di, int) or not (0 <= di < n) or data[di].get('__type__') != 'cc.Node':
            rep.err('cc.Prefab.data không trỏ tới node gốc')
            return None
    try:
        scene = cc_scene.Scene(data)
        problems = scene.check_tree(with_kind=True)
    except UserError as err:
        rep.err(str(err))
        return None
    for kind, p in problems:
        # object rác không ai trỏ tới: editor bỏ qua khi nạp, không làm hỏng scene -> cảnh báo. Mọi loại khác
        # (bad-ref, id-out-of-range, orphan, child-parent, component-node, detached-node) là lỗi.
        (rep.warn if kind == 'unreachable' else rep.err)(p)
    if any(kind in ('id-out-of-range', 'bad-ref') for kind, _p in problems):
        return None
    # node nằm dưới nhiều cha / phần tử _children không phải node / component trên hai node
    parents, owners = {}, {}
    for i, o in enumerate(data):
        if o.get('__type__') not in ('cc.Node', 'cc.Scene'):
            continue
        for c in o.get('_children') or []:
            ci = c.get('__id__') if isinstance(c, dict) else None
            if isinstance(ci, int):
                parents.setdefault(ci, []).append(i)
                if data[ci].get('__type__') != 'cc.Node':
                    rep.err(f'{describe(data, i)}: _children có #{ci} kiểu {data[ci].get("__type__")}')
        for c in o.get('_components') or []:
            ci = c.get('__id__') if isinstance(c, dict) else None
            if isinstance(ci, int):
                owners.setdefault(ci, []).append(i)
    for ci, ps in sorted(parents.items()):
        if len(ps) > 1:
            rep.err(f'{describe(data, ci)} nằm trong _children của {len(ps)} node: {", ".join(f"#{p}" for p in ps)}')
    for ci, ps in sorted(owners.items()):
        if len(ps) > 1:
            rep.err(f'{describe(data, ci)} nằm trong _components của {len(ps)} node')
    # id trùng. fileId chỉ xét object của chính prefab này (PrefabInfo.root = gốc, không phải gốc nested
    # instance): các instance của cùng một prefab lồng mang fileId giống nhau là bình thường.
    seen_id, seen_file = {}, {}
    for i, o in enumerate(data):
        _id = o.get('_id')
        if isinstance(_id, str) and _id and o.get('__type__') != 'cc.Scene':
            seen_id.setdefault(_id, []).append(i)
    if not is_scene_file:
        root = data[0]['data']['__id__']
        for i, o in enumerate(data):
            if o.get('__type__') != 'cc.Node':
                continue
            info = scene.deref(o.get('_prefab')) if cc_scene.is_ref(o.get('_prefab')) else None
            if not isinstance(info, dict) or info.get('instance') is not None or info.get('root') != cc_scene.ref(root):
                continue
            own = [(i, info)]
            for c in scene.components(i):
                cp = data[c].get('__prefab')
                if cc_scene.is_ref(cp):
                    own.append((c, data[cp['__id__']]))
            for idx, pinfo in own:
                fid = pinfo.get('fileId')
                if isinstance(fid, str) and fid:
                    seen_file.setdefault(fid, []).append(idx)
    for key, idx in sorted(seen_id.items()):
        if len(idx) > 1:
            rep.warn(f'_id "{key}" trùng ở {", ".join(describe(data, i) for i in idx[:4])}')
    for key, idx in sorted(seen_file.items()):
        if len(idx) > 1:
            rep.warn(f'fileId "{key}" trùng ở {", ".join(f"#{i}" for i in idx[:4])}: override của nested prefab '
                     'có thể trỏ nhầm')
    return scene


def check_assets(data, rep, ctx):
    for i, o in enumerate(data):
        for keys, u, exp in cc_scene.iter_asset_refs(o):
            rep.n_refs += 1
            where = f'{describe(data, i)}.{cc_scene.format_path(keys)}'
            if not isinstance(u, str) or not u:
                rep.err(f'{where}: __uuid__ rỗng hoặc không phải chuỗi ({u!r})')
                continue
            base, sub = ids.split_sub(u)
            if base == ZERO_UUID:
                # tool sinh scene trả uuid 0 khi thiếu .meta (vd build_scene.asset_uuid cũ): không bao giờ hợp lệ
                rep.err(f'{where}: uuid toàn số 0 ({u}): tool sinh scene không tìm thấy .meta của asset này')
                continue
            entry, internal = ctx.lookup(u)
            if entry is not None:
                if not internal and not os.path.exists(entry.path):
                    rep.err(f'{where}: {u} có .meta nhưng file asset mất ({_files.rel(entry.path, ctx.project_root)})')
                    continue
                allowed = EXPECTED.get(exp)
                if allowed is None:
                    if exp not in ANY_TYPES:
                        ctx.tally.add('kiểu asset chưa có trong bảng importer (không kiểm kiểu)', exp)
                    continue
                if entry.importer in UNKNOWN_IMPORTERS:
                    ctx.tally.add('asset không có importer (không kiểm kiểu)', u)
                    continue
                if entry.importer not in allowed:
                    hint = SUB_HINT.get((exp, entry.importer))
                    tip = f'; dùng {base}@{hint}' if hint and not sub else ''
                    rep.err(f'{where}: cần {exp} nhưng {u} là {entry.importer} '
                            f'({_files.rel(entry.path, ctx.project_root) if not internal else "nội bộ Creator"}){tip}')
                continue
            base_entry, base_internal = ctx.lookup(base) if sub else (None, None)
            if base_entry is not None:
                have = ', '.join('@' + s for s in ctx.subs_of(base)) or 'không có sub-asset nào'
                label = 'nội bộ Creator' if base_internal else _files.rel(base_entry.path, ctx.project_root)
                rep.err(f'{where}: sub-asset @{sub} không có trong meta của {label} (có: {have})')
            elif not ctx.project_root:
                rep.unchecked.append(f'{where}: {u} (không có dự án)')
            elif ctx.creator:
                rep.err(f'{where}: uuid {u} ({exp or "?"}) không có trong dự án lẫn asset nội bộ Creator')
            else:
                rep.unchecked.append(f'{where}: {u} ({exp or "?"}) không có trong dự án; có thể là asset nội bộ '
                                     'Creator')


def check_types(data, rep, ctx):
    seen = {}
    for o in data:
        for t in iter_types(o):
            seen[t] = seen.get(t, 0) + 1
    for t in sorted(seen):
        if t.startswith(_creator.ENGINE_PREFIXES):
            if not ctx.creator:
                ctx.tally.add('kiểu engine không kiểm được (không có Creator)', t)
                continue
            if t in ctx.engine_names() or t.startswith(_creator.DYNAMIC_PREFIXES):
                continue
            text = f'__type__ "{t}" ({seen[t]} chỗ) không phải class engine đăng ký trong Creator ' \
                   f'{ctx.creator.version or "?"}: editor không đọc được object này'
            (rep.warn if ctx.version_mismatch else rep.err)(text)
        elif ids.is_class_id(t):
            rep.n_scripts += seen[t]
            if t == ZERO_CLASS_ID:
                rep.err(f'__type__ {t} ({seen[t]} chỗ): class id của uuid toàn số 0, tool sinh scene không tìm thấy '
                        '.ts.meta của script')
                continue
            if not ctx.project_root:
                rep.unchecked.append(f'script {t} (không có dự án)')
                continue
            hit = ctx.scripts.get(t)
            if hit is None:
                try:
                    u = ids.decompress_uuid(t)
                except UserError:
                    u = '?'
                rep.err(f'__type__ {t} (uuid {u}, {seen[t]} chỗ): không có .ts.meta/.js.meta nào khớp, script đã bị '
                        'xoá/đổi uuid -> editor báo "Script missing"')
                continue
            name, rel, internal = hit
            if internal:
                continue
            if rel.endswith('.js'):
                ctx.tally.add('script JavaScript: không phân tích @ccclass (chỉ kiểm uuid)', rel)
                continue
            ctx.ccclass_names()
            mod = ctx.modules_by_path.get(os.path.normcase(os.path.abspath(
                os.path.join(ctx.project_root, 'assets', *rel.split('/')))))
            if mod is not None and ctx.ts_project is not None:
                kinds = [k for _c, k in ctx.ts_project.components(mod)]
                if 'component' not in kinds and 'unknown' not in kinds:
                    rep.warn(f'__type__ {t} trỏ tới {rel} nhưng file không khai báo Component @ccclass nào')
        else:
            # tên không namespace: @ccclass('Tên') của script dự án, hoặc class engine không có tiền tố 'cc.'
            # (vd CCPropertyOverrideInfo của nested prefab)
            if t in ENGINE_PLAIN or (ctx.project_root and t in ctx.ccclass_names()):
                continue
            if ctx.creator and t in ctx.engine_names():
                continue
            if not ctx.project_root:
                rep.unchecked.append(f'kiểu "{t}" (không có dự án)')
            elif ctx.creator:
                rep.err(f'__type__ "{t}" ({seen[t]} chỗ): không có class @ccclass("{t}") trong script của dự án '
                        'lẫn engine')
            else:
                rep.unchecked.append(f'kiểu "{t}" ({seen[t]} chỗ): không có @ccclass("{t}") trong script dự án; có thể '
                                     'là class engine (cần Creator để kiểm)')


def validate_file(path, ctx):
    shown = _files.rel(path, ctx.project_root) if ctx.project_root else path
    rep = FileReport(path, shown)
    try:
        data, _fmt = jsonio.read(path)
    except UserError as err:
        rep.err(str(err))
        return rep
    if not isinstance(data, list) or not data:
        rep.err('không phải scene/prefab Cocos (cần mảng object JSON)')
        return rep
    rep.n_objects = len(data)
    is_scene = path.lower().endswith('.scene')
    try:
        check_structure(data, rep, is_scene)
        if all(isinstance(o, dict) for o in data):
            check_assets(data, rep, ctx)
            check_types(data, rep, ctx)
    except UserError as err:
        rep.err(str(err))
    except _files.DATA_ERRORS as err:
        # dạng dữ liệu chưa lường trước: báo lỗi cho file này, kiểm tiếp file khác (không văng giữa chừng)
        rep.err(f'dừng kiểm file giữa chừng vì dữ liệu sai dạng ({_files.data_error(err)})')
    return rep


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py validate',
        description='Kiểm .scene/.prefab Cocos: cấu trúc __id__/cây node, uuid asset + sub-asset + đúng loại importer '
                    '(kể cả asset nội bộ Creator), __type__ script/engine.',
        epilog='Ví dụ: u2c.py validate assets/6.Scenes/PlayScene.scene | u2c.py validate assets '
               '| u2c.py validate <file.prefab> --project <dự án> --creator <thư mục cài Creator>')
    parser.add_argument('inputs', nargs='+', metavar='scene|prefab|thư mục',
                        help='file .scene/.prefab hoặc thư mục (quét đệ quy; gốc dự án thì quét assets/)')
    parser.add_argument('--project', help='gốc dự án Cocos (mặc định đi lên từ file đầu tiên)')
    parser.add_argument('--creator', help='thư mục bất kỳ của bản cài Cocos Creator (gốc cài, CocosCreator.app, '
                        'Editor.App.path, thư mục engine hoặc engine/editor/assets) để kiểm asset nội bộ; '
                        f'mặc định: biến {_creator.ENV}, temp/tsconfig.cocos.json, vị trí Cocos Dashboard')
    parser.add_argument('--max', type=int, default=DEFAULT_MAX, help=f'số lỗi in tối đa mỗi file (mặc định {DEFAULT_MAX})')
    parser.add_argument('-q', '--quiet', action='store_true', help='chỉ in file có lỗi/cảnh báo và dòng tổng')
    args = parser.parse_args(argv)

    files = _files.collect(args.inputs, ('.scene', '.prefab'), 'scene/prefab')
    if not files:
        raise UserError('không có file .scene/.prefab nào trong: ' + ', '.join(args.inputs))
    if args.project:
        project_root = cli.existing_path(args.project, 'dự án Cocos')
        if not _files.is_project_root(project_root):
            raise UserError(f'--project: {args.project} không có assets/ và package.json')
    else:
        project_root = _files.project_of(files[0])
    tally = cli.Tally()
    for f in files:
        if project_root and _files.project_of(f) not in (None, project_root):
            tally.add('file thuộc dự án khác (vẫn kiểm theo dự án đầu tiên)', f)
    version = _files.creator_version(project_root)
    creator = _creator.find(args.creator, project_root, version, tally)
    ctx = Context(project_root, creator, tally)
    if creator and version and creator.version and creator.version != version:
        ctx.version_mismatch = True
        tally.add('Creator khác version dự án (kiểu engine lạ chỉ là cảnh báo)',
                  f'dự án {version}, Creator {creator.version}')

    print(f'Dự án: {project_root or "(không tìm thấy: chỉ kiểm cấu trúc)"}'
          + (f'  ({len(ctx.project)} uuid, {sum(1 for s in ctx.scripts.values() if not s[2])} script)'
             if project_root else ''))
    if creator:
        print(f'Asset nội bộ Creator {creator.version or "?"}: {creator.assets} ({len(ctx.internal)} uuid, '
              f'tìm qua {creator.source})')
    else:
        print('Asset nội bộ Creator: không tìm thấy -> uuid không có trong dự án là "không kiểm được" '
              f'(truyền --creator <thư mục cài Creator> hoặc đặt {_creator.ENV})')

    total_err = total_warn = total_unchecked = 0
    for f in files:
        rep = validate_file(f, ctx)
        total_err += len(rep.errors)
        total_warn += len(rep.warnings)
        total_unchecked += len(rep.unchecked)
        status = 'OK' if not rep.errors else f'{len(rep.errors)} lỗi'
        if rep.warnings:
            status += f', {len(rep.warnings)} cảnh báo'
        if rep.unchecked:
            status += f', {len(rep.unchecked)} không kiểm được'
        if args.quiet and not (rep.errors or rep.warnings or rep.unchecked):
            continue
        print(f'{rep.shown}: {rep.n_objects} object, {rep.n_refs} tham chiếu asset, {rep.n_scripts} script -> {status}')
        for label, items in (('LỖI', rep.errors), ('cảnh báo', rep.warnings), ('không kiểm được', rep.unchecked)):
            for text in items[:args.max]:
                print(f'  {label}: {text}')
            if len(items) > args.max:
                print(f'  ... và {len(items) - args.max} mục "{label}" khác')
    print(f'\nTổng: {len(files)} file, {total_err} lỗi, {total_warn} cảnh báo, {total_unchecked} không kiểm được')
    if total_unchecked and not creator:
        print(f'Gợi ý: truyền --creator <thư mục cài Creator> (hoặc đặt {_creator.ENV}) để kiểm cả asset nội bộ.')
    tally.report(sys.stderr)
    return 1 if total_err else 0
