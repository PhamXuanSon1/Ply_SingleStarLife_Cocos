"""Truy cập object UnityPy cho các lệnh apk: tên, khoá ổn định, đọc typetree, giải PPtr, shader, script, scene.

Mọi lỗi đọc (PPtr trỏ file thiếu, typetree hỏng...) được đếm vào Tally kèm ví dụ, không nuốt im lặng.
Giá trị trả về là dict typetree của UnityPy (PPtr dạng {'m_FileID', 'm_PathID'}).
"""
import collections
import os
import re

from ..core import builtin_shaders

TRANSFORM_TYPES = ('Transform', 'RectTransform')
# ShaderCompilerPlatform (Shader.platforms)
PLATFORM_NAMES = {0: 'GL', 4: 'D3D11', 5: 'GLES20', 9: 'GLES3', 14: 'Metal', 15: 'GLCore', 18: 'Vulkan'}
_SHADER_SRC_RE = re.compile(r'^\s*Shader\s*"([^"]+)"', re.M)


def _basename(name):
    return os.path.basename((name or '').replace('\\', '/'))


def file_label(obj):
    """Tên ngắn của SerializedFile chứa object (CAB-..., level0, sharedassets0.assets...)."""
    return _basename(getattr(obj.assets_file, 'name', '')) or '?'


def key(obj):
    """Khoá ổn định của object: '<file>:<path_id>'."""
    return f'{file_label(obj)}:{obj.path_id}'


def ref_ids(ref):
    """PPtr (dict typetree hoặc object PPtr) -> (file_id, path_id)."""
    if ref is None:
        return 0, 0
    if isinstance(ref, dict):
        return int(ref.get('m_FileID', 0) or 0), int(ref.get('m_PathID', 0) or 0)
    return int(getattr(ref, 'm_FileID', 0) or 0), int(getattr(ref, 'm_PathID', 0) or 0)


def texture_format(value):
    """m_TextureFormat (int hoặc enum) -> tên (ASTC_RGB_6x6...)."""
    try:
        from UnityPy.enums import TextureFormat
        return TextureFormat(int(value)).name
    except (ImportError, ValueError, TypeError):
        return str(getattr(value, 'name', value))


def shader_name_of(tree):
    """Tên shader từ typetree Shader: m_ParsedForm.m_Name (bản build để m_Name rỗng), rồi m_Name, rồi m_Script."""
    pf = tree.get('m_ParsedForm') if isinstance(tree, dict) else None
    if isinstance(pf, dict) and pf.get('m_Name'):
        return pf['m_Name']
    if isinstance(tree, dict) and tree.get('m_Name'):
        return tree['m_Name']
    script = tree.get('m_Script') if isinstance(tree, dict) else None
    if script:
        text = bytes(script).decode('utf-8', 'replace') if not isinstance(script, str) else script
        m = _SHADER_SRC_RE.search(text)
        if m:
            return m.group(1)
    return ''


def shader_props(tree):
    """Property của shader đã build -> [(tên, [attribute])] cho builtin_shaders.main_color_property.

    Attribute = flag_attributes(m_Flags) (MainColor, MainTexture, HDR...) + m_Attributes (chuỗi khai báo).
    Không có m_ParsedForm (Unity < 5.5) -> None.
    """
    pf = tree.get('m_ParsedForm') if isinstance(tree, dict) else None
    if not isinstance(pf, dict):
        return None
    props = (pf.get('m_PropInfo') or {}).get('m_Props') or []
    return [(p.get('m_Name'), builtin_shaders.flag_attributes(p.get('m_Flags')) + list(p.get('m_Attributes') or []))
            for p in props if p.get('m_Name')]


def shader_defaults(tree):
    """{tên property: (4 giá trị mặc định)} từ m_PropInfo (dùng khi material không lưu property đó)."""
    pf = tree.get('m_ParsedForm') if isinstance(tree, dict) else None
    out = {}
    if isinstance(pf, dict):
        for p in (pf.get('m_PropInfo') or {}).get('m_Props') or []:
            vals = tuple(float(p.get(f'm_DefValue[{i}]', 0.0) or 0.0) for i in range(4))
            out[p.get('m_Name')] = vals
    return out


class Objects:
    """Chỉ mục object của một Source với cache đọc; mọi lỗi vào `tally`."""

    def __init__(self, objects, tally):
        self.all = list(objects)
        self.tally = tally
        self._by_type = None
        self._dicts = {}
        self._names = {}
        self._scripts = {}
        self._shaders = {}

    # ---- chỉ mục -----------------------------------------------------------------
    def by_type(self):
        if self._by_type is None:
            idx = collections.defaultdict(list)
            for o in self.all:
                idx[o.type.name].append(o)
            self._by_type = idx
        return self._by_type

    def of_type(self, *names):
        idx = self.by_type()
        return [o for n in names for o in idx.get(n, [])]

    def counts(self):
        return collections.Counter({k: len(v) for k, v in self.by_type().items()})

    # ---- đọc -----------------------------------------------------------------------
    def tree(self, obj, what=None):
        """Typetree dạng dict (cache). Lỗi -> None + tally."""
        k = (id(obj.assets_file), obj.path_id)
        if k in self._dicts:
            return self._dicts[k]
        try:
            d = obj.parse_as_dict()
        except Exception as err:
            self.tally.add(f'{what or obj.type.name} không đọc được typetree',
                           f'{key(obj)}: {type(err).__name__}: {err}')
            d = None
        self._dicts[k] = d
        return d

    def name(self, obj):
        """m_Name của object (peek nhanh, không được thì đọc cả typetree). Không có -> ''."""
        k = (id(obj.assets_file), obj.path_id)
        if k in self._names:
            return self._names[k]
        n = None
        try:
            n = obj.peek_name()
        except Exception:
            n = None       # không peek được: đọc cả typetree ở dưới (lỗi thật được tree() đếm)
        if n is None:
            d = self.tree(obj)
            n = (d or {}).get('m_Name')
        n = n if isinstance(n, str) else ''
        self._names[k] = n
        return n

    def deref(self, owner, ref, what='tham chiếu'):
        """PPtr của `owner` -> ObjectReader; ref null -> None (không đếm); không giải được -> None + tally."""
        fid, pid = ref_ids(ref)
        if not pid:
            return None
        from UnityPy.classes import PPtr
        try:
            return PPtr(m_FileID=fid, m_PathID=pid, assetsfile=owner.assets_file).deref()
        except Exception as err:
            ext = ''
            try:
                if fid:
                    ext = ' -> ' + owner.assets_file.externals[fid - 1].path
            except Exception:
                ext = ''
            self.tally.add(f'{what} không giải được (file ngoài thiếu?)',
                           f'{key(owner)} ({fid}, {pid}){ext}: {type(err).__name__}')
            return None

    # ---- shader / script -------------------------------------------------------------
    def shader(self, shader_obj):
        """(tên, props [(tên, attrs)] | None, defaults) của object Shader (cache)."""
        k = (id(shader_obj.assets_file), shader_obj.path_id)
        if k not in self._shaders:
            d = self.tree(shader_obj, 'Shader')
            if d is None:
                self._shaders[k] = ('', None, {})
            else:
                name = shader_name_of(d)
                if not name:
                    self.tally.add('shader không có tên', key(shader_obj))
                self._shaders[k] = (name, shader_props(d), shader_defaults(d))
        return self._shaders[k]

    def material_shader(self, mat_obj, mat_tree):
        """(tên shader, props, defaults) của material; shader không giải được -> ('', None, {})."""
        sobj = self.deref(mat_obj, (mat_tree or {}).get('m_Shader'), 'shader của material')
        if sobj is None:
            return '', None, {}
        return self.shader(sobj)

    def script_name(self, mb_obj):
        """Tên class script của MonoBehaviour ('Namespace.Class'); không đọc được -> '?'."""
        try:
            head = mb_obj.parse_monobehaviour_head()
            ref = head.m_Script
        except Exception as err:
            self.tally.add('MonoBehaviour không đọc được phần đầu', f'{key(mb_obj)}: {type(err).__name__}: {err}')
            return '?'
        fid, pid = ref_ids(ref)
        if not pid:
            self.tally.add('MonoBehaviour không có script (m_Script null)', key(mb_obj))
            return '?'
        sk = (id(mb_obj.assets_file), fid, pid)
        if sk not in self._scripts:
            sobj = self.deref(mb_obj, ref, 'm_Script của MonoBehaviour')
            d = self.tree(sobj, 'MonoScript') if sobj is not None else None
            if d is None:
                self._scripts[sk] = '?'
            else:
                ns, cls = d.get('m_Namespace') or '', d.get('m_ClassName') or ''
                self._scripts[sk] = f'{ns}.{cls}' if ns and cls else (cls or '?')
        return self._scripts[sk]

    # ---- GameObject / Transform ------------------------------------------------------
    def components(self, go_obj, go_tree):
        """[ObjectReader] component của GameObject theo thứ tự (bỏ PPtr không giải được, đã đếm)."""
        out = []
        for item in (go_tree or {}).get('m_Component') or []:
            if isinstance(item, dict):
                ref = item.get('component')
            elif isinstance(item, (list, tuple)) and len(item) == 2:     # định dạng cũ: (classID, PPtr)
                ref = item[1]
            else:
                ref = None
            c = self.deref(go_obj, ref, 'component')
            if c is not None:
                out.append(c)
        return out

    def transform_of(self, go_obj, go_tree=None):
        go_tree = go_tree if go_tree is not None else self.tree(go_obj, 'GameObject')
        for c in self.components(go_obj, go_tree):
            if c.type.name in TRANSFORM_TYPES:
                return c
        return None

    def game_object_of(self, tr_obj, tr_tree):
        return self.deref(tr_obj, (tr_tree or {}).get('m_GameObject'), 'm_GameObject của Transform')

    def path_of(self, tr_obj, limit=64):
        """Đường dẫn 'Cha/Con' của một Transform (đi lên theo m_Father)."""
        names = []
        cur = tr_obj
        for _ in range(limit):
            t = self.tree(cur, 'Transform')
            if t is None:
                break
            go = self.game_object_of(cur, t)
            names.append(self.name(go) if go is not None else '?')
            father = self.deref(cur, t.get('m_Father'), 'm_Father của Transform')
            if father is None:
                break
            cur = father
        return '/'.join(reversed(names))


def scene_files(objs):
    """{SerializedFile: nhãn scene} cho file scene: levelN (tên theo BuildSettings.scenes) và scene trong bundle
    (AssetBundle có m_IsStreamedSceneAssetBundle). Nhãn scene bundle: đường dẫn .unity trong m_Container; Addressables
    đặt tên băm thì dùng tên file bundle trong APK (thường chứa tên scene) kèm khoá trong m_SceneHashes.

    `objs` là Objects. File có GameObject mà không phải scene (sharedassets, resources, bundle prefab) không có ở đây.
    """
    build_scenes = []
    for o in objs.of_type('BuildSettings'):
        d = objs.tree(o, 'BuildSettings') or {}
        build_scenes = list(d.get('scenes') or d.get('levels') or [])
        break
    out = {}
    files_by_parent = collections.defaultdict(list)
    for f in {id(o.assets_file): o.assets_file for o in objs.all}.values():
        files_by_parent[id(getattr(f, 'parent', None))].append(f)
        base = os.path.basename((f.name or '').replace('\\', '/')).lower()
        m = re.fullmatch(r'level(\d+)', base)
        if m:
            i = int(m.group(1))
            out[f] = build_scenes[i] if i < len(build_scenes) else f'level{i}'
    for ab in objs.of_type('AssetBundle'):
        d = objs.tree(ab, 'AssetBundle') or {}
        if not d.get('m_IsStreamedSceneAssetBundle'):
            continue
        parent = getattr(ab.assets_file, 'parent', None)
        bundle = _basename(getattr(parent, 'name', ''))
        cab_key = {str(cab).lower(): str(k) for k, cab in (d.get('m_SceneHashes') or [])}
        scenes = sorted({str(k) for k, _ in (d.get('m_Container') or []) if str(k).lower().endswith('.unity')})
        for f in files_by_parent[id(parent)]:
            fname = _basename(f.name)
            if f is ab.assets_file or fname.lower().endswith(('.sharedassets', '.ress', '.resource')):
                continue
            if len(scenes) == 1:
                out[f] = scenes[0]
            elif scenes:
                out[f] = ', '.join(scenes)
            else:
                k = cab_key.get(fname.lower())
                out[f] = (bundle or d.get('m_AssetBundleName') or 'scene bundle') + (f' (khoá {k})' if k else '')
    return out


def roots_by_file(objs, files=None):
    """{SerializedFile: [(Transform obj, GameObject obj)]} của Transform gốc (m_Father null), theo path_id."""
    out = collections.defaultdict(list)
    for tr in sorted(objs.of_type(*TRANSFORM_TYPES), key=lambda o: o.path_id):
        if files is not None and tr.assets_file not in files:
            continue
        t = objs.tree(tr, 'Transform')
        if t is None:
            continue
        if ref_ids(t.get('m_Father'))[1]:
            continue
        go = objs.game_object_of(tr, t)
        if go is not None:
            out[tr.assets_file].append((tr, go))
    return out
