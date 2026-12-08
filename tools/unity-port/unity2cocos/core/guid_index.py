"""Chỉ mục guid -> đường dẫn asset, dùng chung cho mọi lệnh.

Nhận bất kỳ đường dẫn nào nằm trong nguồn (scene, prefab, thư mục con...) rồi tự tìm thư mục gốc:
- project Unity: thư mục có Assets/ và ProjectSettings/;
- export AssetRipper: <export>/ExportedProject (có AuxiliaryFiles/ bên cạnh) hoặc chính ExportedProject/;
- thư mục asset trần (chỉ có .meta, không có ProjectSettings/).

Quét .meta trong Assets/, Packages/ (kể cả package local "file:" trong manifest.json) và
Library/PackageCache/, nên script/shader của package (uGUI, TMP, URP Lit...) cũng ra tên thay vì None.
Kết quả cache trong tiến trình theo thư mục gốc; không ghi cache ra đĩa.
"""
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor

from . import builtin_shaders
from . import cli
from . import unity_yaml as uy

BUILTIN_EXTRA_GUID = builtin_shaders.BUILTIN_EXTRA_GUID
DEFAULT_RESOURCES_GUID = builtin_shaders.DEFAULT_RESOURCES_GUID
MONO_SCRIPT_FILE_ID = 11500000          # m_Script trỏ tới file .cs
SCAN_DIRS = ('Assets', 'Packages', 'Library/PackageCache')
READ_THREADS = 32

_GUID_RE = re.compile(rb'^guid: ([0-9a-fA-F]{32})', re.M)
_CACHE = {}
_SUB_NAMES = {}

# fileID "chính" (không phải sub-asset): texture 2800000, sprite đơn 21300000, model gốc 100100000, script 11500000
MAIN_FILE_IDS = frozenset((0, 2800000, 21300000, 100100000, 11500000))
# asset mà fileID là id document trong chính file (YAML) hoặc script: không có tên sub-asset trong .meta
NO_SUB_ASSET_EXTS = ('.unity', '.prefab', '.asset', '.mat', '.controller', '.anim', '.cs')


class RootInfo:
    """Thư mục gốc của nguồn Unity. kind: 'unity-project' | 'assetripper-export' | 'assets-folder'."""
    __slots__ = ('root', 'kind', 'assets', 'opened_in_unity')

    def __init__(self, root, kind, assets, opened_in_unity):
        self.root = root
        self.kind = kind
        self.assets = assets
        self.opened_in_unity = opened_in_unity

    def __repr__(self):
        return f'<RootInfo {self.kind} {self.root}>'


def _norm(path):
    return os.path.abspath(path).replace('\\', '/')


def _info(root):
    parent = os.path.dirname(root)
    if os.path.basename(root) == 'ExportedProject' or os.path.isdir(os.path.join(parent, 'AuxiliaryFiles')):
        kind = 'assetripper-export'
    elif os.path.isdir(os.path.join(root, 'ProjectSettings')):
        kind = 'unity-project'
    else:
        kind = 'assets-folder'
    return RootInfo(_norm(root), kind, _norm(os.path.join(root, 'Assets')),
                    os.path.isdir(os.path.join(root, 'Library')))


def _has_child(parent, name):
    """Thư mục `parent` có thư mục con tên đúng `name` (phân biệt hoa thường, kể cả trên Windows/macOS):
    assets/ của dự án Cocos không được nhận là Assets/ của Unity."""
    try:
        return name in os.listdir(parent) and os.path.isdir(os.path.join(parent, name))
    except OSError:
        return False


def find_root(path):
    """RootInfo cho một đường dẫn bất kỳ bên trong nguồn Unity. Không tìm thấy -> UserError."""
    start = os.path.abspath(cli.existing_path(path))
    cur = start if os.path.isdir(start) else os.path.dirname(start)
    first_assets = None
    while True:
        exported = os.path.join(cur, 'ExportedProject')
        if _has_child(cur, 'ExportedProject') and _has_child(exported, 'Assets'):
            return _info(exported)
        if _has_child(cur, 'Assets'):
            # Assets/ lồng nhau (Assets/Assets/...) có thật: ưu tiên thư mục có cả ProjectSettings/.
            if os.path.isdir(os.path.join(cur, 'ProjectSettings')):
                return _info(cur)
            if first_assets is None:
                first_assets = cur
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    if first_assets is not None:
        return _info(first_assets)
    # Thư mục asset trần: chính thư mục được đưa vào (hoặc thư mục chứa file) có .meta.
    base = start if os.path.isdir(start) else os.path.dirname(start)
    try:
        has_meta = any(name.endswith('.meta') for name in os.listdir(base))
    except OSError:
        has_meta = False
    if has_meta:
        return RootInfo(_norm(base), 'assets-folder', _norm(base), False)
    raise cli.UserError(f'không tìm thấy thư mục gốc Unity (cần Assets/ hoặc file .meta) từ: {path}')


def read_meta_guid(meta_path):
    """guid trong file .meta, hoặc None."""
    try:
        with open(meta_path, 'rb') as fh:
            head = fh.read(512)
    except OSError:
        return None
    m = _GUID_RE.search(head)
    return m.group(1).decode('ascii').lower() if m else None


def _walk_metas(top):
    stack = [top]
    while stack:
        d = stack.pop()
        try:
            it = os.scandir(d)
        except OSError:
            continue
        with it:
            subdirs = []
            for e in it:
                name = e.name
                if name.startswith('.') or name.endswith('~'):
                    continue
                if e.is_dir(follow_symlinks=False):
                    subdirs.append(e.path)
                elif name.endswith('.meta') and not name.startswith('._'):
                    yield e.path
            stack.extend(reversed(subdirs))


def _local_packages(root):
    """Thư mục package local ("file:...") khai báo trong Packages/manifest.json."""
    manifest = os.path.join(root, 'Packages', 'manifest.json')
    try:
        with open(manifest, encoding='utf-8-sig') as fh:
            deps = (json.load(fh) or {}).get('dependencies') or {}
    except (OSError, ValueError, AttributeError):
        return []
    out = []
    for value in deps.values():
        if isinstance(value, str) and value.startswith('file:') and not value.endswith(('.tgz', '.tar.gz')):
            p = os.path.normpath(os.path.join(root, 'Packages', value[5:]))
            if os.path.isdir(p):
                out.append(p)
    return out


class GuidIndex:
    """guid -> đường dẫn asset. Dùng như dict: `idx.get(guid)` trả đường dẫn tuyệt đối (dấu '/')."""

    def __init__(self, info, scan_dirs=SCAN_DIRS):
        self.info = info
        self.root = info.root
        self.kind = info.kind
        self._paths = {}            # guid -> đường dẫn tuyệt đối
        self._by_path = {}          # đường dẫn tuyệt đối -> guid
        self.duplicates = {}        # guid -> [đường dẫn bị bỏ (đã có bản trước)]
        self.scanned = []
        self._shaders = {}          # guid -> ShaderInfo (shader_info)
        dirs = [info.assets] if info.kind == 'assets-folder' else [os.path.join(info.root, d) for d in scan_dirs]
        if info.kind != 'assets-folder':
            dirs += _local_packages(info.root)
        for top in dirs:
            if os.path.isdir(top):
                self.scanned.append(_norm(top))
                self._scan(top)

    def _scan(self, top):
        paths, by_path, dup = self._paths, self._by_path, self.duplicates
        metas = list(_walk_metas(top))
        # Đọc song song: lần đầu (cache đĩa nguội) mỗi file mất cỡ 10 ms, đọc tuần tự rất chậm.
        with ThreadPoolExecutor(max_workers=READ_THREADS) as pool:
            guids = list(pool.map(read_meta_guid, metas, chunksize=64))
        for meta, guid in zip(metas, guids):
            if not guid:
                continue
            asset = meta[:-5].replace('\\', '/')
            if guid in paths:
                if paths[guid] != asset:
                    dup.setdefault(guid, []).append(asset)
                continue
            paths[guid] = asset
            by_path[os.path.normcase(asset)] = guid

    # -- tra cứu
    def __len__(self):
        return len(self._paths)

    def __contains__(self, guid):
        return guid in self._paths

    def __getitem__(self, guid):
        return self._paths[guid]

    def get(self, guid, default=None):
        """Đường dẫn tuyệt đối của asset (dấu '/'), hoặc `default`."""
        return self._paths.get(guid, default) if guid else default

    path = get

    def items(self):
        return self._paths.items()

    def rel(self, guid):
        """Đường dẫn tương đối so với thư mục gốc, hoặc None."""
        p = self._paths.get(guid) if guid else None
        if p is None:
            return None
        return os.path.relpath(p, self.root).replace('\\', '/')

    def guid_of(self, path):
        """guid của một asset (đường dẫn tuyệt đối hoặc tương đối với gốc), hoặc None."""
        p = path if os.path.isabs(path) else os.path.join(self.root, path)
        key = os.path.normcase(os.path.abspath(p).replace('\\', '/'))
        guid = self._by_path.get(key)
        return guid if guid else read_meta_guid(p + '.meta')

    def script_class(self, guid, file_id=MONO_SCRIPT_FILE_ID):
        """Tên class của m_Script: tên file .cs (MonoScript), None nếu là DLL / không tìm thấy."""
        p = self._paths.get(guid) if guid else None
        if p and p.endswith('.cs') and int(file_id or MONO_SCRIPT_FILE_ID) == MONO_SCRIPT_FILE_ID:
            return os.path.splitext(os.path.basename(p))[0]
        return None

    def describe_script(self, ref):
        """Nhãn của m_Script {fileID, guid}: 'Class', 'X.dll (fileID N)' hoặc '<thiếu script guid G>'."""
        if not isinstance(ref, dict):
            return '<không có script>'
        guid = ref.get('guid')
        try:
            fid = int(ref.get('fileID') or 0)
        except (TypeError, ValueError):
            fid = 0
        cls = self.script_class(guid, fid)
        if cls:
            return cls
        p = self._paths.get(guid) if guid else None
        if p:
            return f'{os.path.basename(p)} (fileID {fid})'
        return f'<thiếu script guid {guid}>' if guid else '<không có script>'

    def describe(self, guid, file_id=None):
        """Nhãn cho một reference: asset built-in, đường dẫn tương đối, hoặc '<không tìm thấy guid G>'."""
        if not guid:
            return '<không có>'
        if guid in (BUILTIN_EXTRA_GUID, DEFAULT_RESOURCES_GUID):
            entry = builtin_shaders.lookup(guid, file_id)
            if entry and entry.name:
                return f'<built-in {entry.kind} {entry.name}>'
            return f'<built-in fileID {file_id}>'
        rel = self.rel(guid)
        if not rel:
            return f'<không tìm thấy guid {guid}>'
        name = self.sub_asset_name(guid, file_id)
        return f'{rel} [{name}]' if name else rel

    def sub_asset_name(self, guid, file_id):
        """Tên sub-asset (sprite của texture Multiple, mesh/material trong FBX) theo .meta, hoặc None.

        None khi file_id là id chính của asset, hoặc asset là YAML (.prefab, .asset...: fileID là document).
        """
        try:
            fid = int(file_id)
        except (TypeError, ValueError):
            return None
        p = self._paths.get(guid) if guid else None
        if not p or fid in MAIN_FILE_IDS or p.lower().endswith(NO_SUB_ASSET_EXTS):
            return None
        return sub_asset_names(p).get(fid)

    def shader_info(self, guid, file_id=None):
        """builtin_shaders.ShaderInfo của m_Shader {fileID, guid}; None nếu guid không có trong index.

        Built-in: tên/họ theo bảng, properties None. File .shader: tên dòng `Shader "..."` + khối Properties
        (đọc một lần rồi cache). File text khác có khai báo `Shader "..."` (shader của ScriptedImporter, vd
        .tcp2shader) đọc như .shader. Shader Graph / file nhị phân: chỉ có path. File .shader nhị phân -> UserError.
        """
        if not guid:
            return None
        if guid in (BUILTIN_EXTRA_GUID, DEFAULT_RESOURCES_GUID):
            entry = builtin_shaders.lookup(guid, file_id)
            if entry is None:
                return builtin_shaders.ShaderInfo(None, None, None, True, None)
            return builtin_shaders.ShaderInfo(entry.name, None, entry.family, True, None)
        p = self._paths.get(guid)
        if p is None:
            return None
        cache = self._shaders
        if guid not in cache:
            ext = os.path.splitext(p)[1].lower()
            bare = builtin_shaders.ShaderInfo(None, None, None, False, p)
            if ext == '.shader':
                cache[guid] = builtin_shaders.read_shader_file(p)
            elif ext in ('.shadergraph', '.shadersubgraph') or not os.path.isfile(p):
                cache[guid] = bare
            else:
                try:
                    info = builtin_shaders.read_shader_file(p)
                except cli.UserError:       # file nhị phân: không phải ShaderLab
                    info = bare
                cache[guid] = info if info.name else bare
        return cache[guid]

    def find(self, suffix):
        """Mọi đường dẫn có đuôi `suffix` (vd '.prefab'), sắp xếp."""
        s = suffix.lower()
        return sorted(p for p in self._paths.values() if p.lower().endswith(s))


def sub_asset_names(path):
    """{fileID: tên} của sub-asset trong .meta của asset `path`: spriteSheet.sprites[].internalID,
    internalIDToNameTable (2019.3+), fileIDToRecycleName (bản cũ). Không có / hỏng .meta -> {}. Cache theo đường dẫn."""
    key = os.path.normcase(os.path.abspath(path))
    if key in _SUB_NAMES:
        return _SUB_NAMES[key]
    out = {}
    try:
        meta = uy.load_meta(path) if os.path.isfile(path + '.meta') else {}
    except cli.UserError:
        meta = {}
    for imp in meta.values():
        if not isinstance(imp, dict):
            continue
        sheet = imp.get('spriteSheet')
        for s in ((sheet.get('sprites') or []) if isinstance(sheet, dict) else []):
            if isinstance(s, dict) and s.get('name') and s.get('internalID') not in (None, ''):
                out.setdefault(uy.as_int(s.get('internalID')), str(s.get('name')))
        for item in imp.get('internalIDToNameTable') or []:
            if isinstance(item, dict) and isinstance(item.get('first'), dict) and item.get('second'):
                for v in item['first'].values():
                    out.setdefault(uy.as_int(v), str(item['second']))
        recycle = imp.get('fileIDToRecycleName')
        if isinstance(recycle, dict):
            for k, v in recycle.items():
                if v:
                    out.setdefault(uy.as_int(k), str(v))
    _SUB_NAMES[key] = out
    return out


def load(path, scan_dirs=SCAN_DIRS, cache=True):
    """GuidIndex cho nguồn chứa `path` (tự tìm thư mục gốc). Cache trong tiến trình."""
    info = find_root(path)
    key = (info.root, tuple(scan_dirs))
    if cache and key in _CACHE:
        return _CACHE[key]
    index = GuidIndex(info, scan_dirs)
    if cache:
        _CACHE[key] = index
    return index


def clear_cache():
    _CACHE.clear()
    _SUB_NAMES.clear()
