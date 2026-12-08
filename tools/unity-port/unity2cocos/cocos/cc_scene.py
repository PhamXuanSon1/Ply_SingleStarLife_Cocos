"""Đọc/sửa file .scene/.prefab Cocos 3.8 (mảng object JSON, tham chiếu {"__id__": i}).

- Lưu lại giữ nguyên định dạng file gốc (xuống dòng, dòng cuối, số): không đổi gì thì ra đúng từng byte.
- Đường dẫn node: tên nối bằng '/', tính từ cc.Scene (scene) hoặc từ node gốc của prefab (gồm tên gốc).
  Anh em trùng tên: thêm [n] (đếm từ 0), ví dụ 'UI/Bindable/Top/Item[1]'. Trùng mà không ghi [n] -> lỗi.
- remove_subtree() gỡ cả cây con và dọn mọi object chỉ cây con dùng; tham chiếu từ ngoài vào cây con
  bị báo lỗi (hoặc đặt null nếu yêu cầu), không để lại node mồ côi.
"""
import os
import re

from ..core.cli import UserError
from . import ids, jsonio, quat

LAYER_DEFAULT = 1 << 30      # 1073741824
LAYER_UI_2D = 1 << 25        # 33554432

_SEG_RE = re.compile(r'^(.*?)(?:\[(\d+)\])?$')
_DROP = object()  # đánh dấu phần tử mảng cần bỏ


def is_ref(v):
    return isinstance(v, dict) and len(v) == 1 and '__id__' in v


def ref(i):
    return {'__id__': i}


def vec2(x=0, y=0):
    return {'__type__': 'cc.Vec2', 'x': x, 'y': y}


def vec3(x=0, y=0, z=0):
    return {'__type__': 'cc.Vec3', 'x': x, 'y': y, 'z': z}


def vec4(x=0, y=0, z=0, w=0):
    return {'__type__': 'cc.Vec4', 'x': x, 'y': y, 'z': z, 'w': w}


def quat_value(q):
    x, y, z, w = q
    return {'__type__': 'cc.Quat', 'x': x, 'y': y, 'z': z, 'w': w}


def size(w, h):
    return {'__type__': 'cc.Size', 'width': w, 'height': h}


def color(r=255, g=255, b=255, a=255):
    """cc.Color 0..255 (kẹp về 0..255: màu HDR của Unity không được tràn)."""
    def c(v):
        return max(0, min(255, int(round(v))))
    return {'__type__': 'cc.Color', 'r': c(r), 'g': c(g), 'b': c(b), 'a': c(a)}


def color01(r, g, b, a=1.0):
    return color(r * 255, g * 255, b * 255, a * 255)


def asset_ref(u, expected_type='cc.Asset'):
    return {'__uuid__': u, '__expectedType__': expected_type}


def iter_refs(value, path=()):
    """Mọi tham chiếu {"__id__": i} trong một object: (đường dẫn khoá, i)."""
    if isinstance(value, dict):
        if is_ref(value):
            yield path, value['__id__']
            return
        for k, v in value.items():
            yield from iter_refs(v, path + (k,))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from iter_refs(v, path + (i,))


def iter_asset_refs(value, path=()):
    """Mọi tham chiếu asset {"__uuid__": u, "__expectedType__": t}: (đường dẫn khoá, uuid, kiểu mong đợi hoặc None)."""
    if isinstance(value, dict):
        if '__uuid__' in value:
            yield path, value['__uuid__'], value.get('__expectedType__')
            return
        for k, v in value.items():
            yield from iter_asset_refs(v, path + (k,))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from iter_asset_refs(v, path + (i,))


def format_path(keys):
    """Đường dẫn khoá (từ iter_refs / iter_asset_refs) -> chuỗi 'a.b[0].c'."""
    return _fmt_path(keys)


def _fmt_path(keys):
    out = ''
    for k in keys:
        out += f'[{k}]' if isinstance(k, int) else ('.' + k if out else k)
    return out


class Scene:
    """Một file .scene/.prefab đã nạp: `data` là mảng object, chỉ số là __id__."""

    def __init__(self, data, path=None, fmt=None):
        if not isinstance(data, list) or not data or not isinstance(data[0], dict):
            raise UserError(f'{path or "dữ liệu"}: không phải file scene/prefab Cocos (cần mảng object JSON)')
        self.data = data
        self.path = path
        self.fmt = fmt or jsonio.scene_format()
        self._needs_compact = False
        owner = os.path.basename(path) if path else data[0].get('_name', '')
        self.idgen = ids.IdGen(owner)

    @classmethod
    def load(cls, path):
        data, fmt = jsonio.read(path)
        return cls(data, path=path, fmt=fmt)

    def save(self, path=None):
        """Ghi file (mặc định đè file đã nạp). Có gỡ cây con thì compact trước. Trả về True nếu nội dung đổi."""
        target = path or self.path
        if not target:
            raise UserError('chưa có đường dẫn để lưu scene/prefab')
        if self._needs_compact:
            self.compact()
        return jsonio.write(target, self.data, self.fmt)

    def to_bytes(self):
        if self._needs_compact:
            self.compact()
        return jsonio.to_bytes(self.data, self.fmt)

    # ---- truy vấn -----------------------------------------------------------
    @property
    def is_prefab(self):
        return self.data[0].get('__type__') == 'cc.Prefab'

    def obj(self, i):
        return self.data[i]

    def type_of(self, i):
        return self.data[i].get('__type__')

    def deref(self, v):
        return self.data[v['__id__']] if is_ref(v) else None

    def root(self):
        """Chỉ số cc.Scene (scene) hoặc node gốc (prefab)."""
        if self.is_prefab:
            data_ref = self.data[0].get('data')
            if not is_ref(data_ref):
                raise UserError(f'{self.path}: cc.Prefab không có "data"')
            return data_ref['__id__']
        for i, o in enumerate(self.data):
            if o.get('__type__') == 'cc.Scene':
                return i
        raise UserError(f'{self.path}: không có cc.Scene')

    def is_node(self, i):
        return self.data[i].get('__type__') in ('cc.Node', 'cc.Scene')

    def children(self, i):
        """Chỉ số các node con. Phần tử không phải {"__id__": số nguyên} (null, chuỗi...) -> UserError."""
        return self._ref_ids(i, '_children', strict=True)

    def components(self, i):
        """Chỉ số các component. Phần tử không phải {"__id__": số nguyên} -> UserError."""
        return self._ref_ids(i, '_components', strict=True)

    def _ref_ids(self, i, key, strict):
        """__id__ trong mảng tham chiếu `key` của object #i; strict=False thì bỏ qua phần tử hỏng (để in thông báo)."""
        o = self.data[i]
        v = o.get(key) if isinstance(o, dict) else None
        if v is None:
            return []
        if not isinstance(v, list):
            if strict:
                raise UserError(f'{self.path or "scene"}: {self._describe(i)}.{key} không phải mảng '
                                f'({type(v).__name__}); chạy validate')
            return []
        out = []
        for k, c in enumerate(v):
            t = c.get('__id__') if is_ref(c) else None
            if isinstance(t, int) and not isinstance(t, bool):
                out.append(t)
            elif strict:
                raise UserError(f'{self.path or "scene"}: {self._describe(i)}.{key}[{k}] không phải tham chiếu '
                                f'__id__ ({c!r}); chạy validate')
        return out

    def parent(self, i):
        p = self.data[i].get('_parent')
        return p['__id__'] if is_ref(p) else None

    def name(self, i):
        o = self.data[i]
        return o.get('_name', '') if isinstance(o, dict) else ''

    def nodes(self):
        """Duyệt cây từ gốc (thứ tự cha trước con): (chỉ số, đường dẫn).

        Gặp lại một node (vòng _children, node nằm dưới hai cha) -> UserError thay vì lặp mãi.
        """
        root = self.root()
        stack = [(root, '' if not self.is_prefab else self.name(root))]
        seen = set()
        while stack:
            i, path = stack.pop()
            if i in seen:
                raise UserError(f'{self.path or "scene"}: node #{i} "{self.name(i)}" gặp lại khi duyệt cây '
                                '(vòng _children hoặc node nằm dưới hai cha); chạy validate')
            seen.add(i)
            yield i, path
            kids = self.children(i)
            names = [self.name(c) for c in kids]
            entries = []
            for pos, c in enumerate(kids):
                seg = self.name(c)
                if names.count(seg) > 1:
                    seg = f'{seg}[{names[:pos].count(seg)}]'
                entries.append((c, f'{path}/{seg}' if path else seg))
            stack.extend(reversed(entries))

    def path_of(self, i):
        """Đường dẫn của node (thêm [n] khi có anh em trùng tên)."""
        parts = []
        cur = i
        root = self.root()
        n = len(self.data)
        seen = set()

        def ok(k):
            return isinstance(k, int) and not isinstance(k, bool) and 0 <= k < n and isinstance(self.data[k], dict)
        while cur is not None and cur != root:
            # _parent ngoài mảng / không phải số / vòng cha: check_tree báo lỗi riêng, ở đây chỉ in cho đọc được
            if not ok(cur) or cur in seen:
                parts.append(f'<#{cur}>')
                break
            seen.add(cur)
            p = self.parent(cur)
            seg = self.name(cur)
            if ok(p):
                kids = [c for c in self._ref_ids(p, '_children', strict=False) if ok(c)]
                sibs = [self.name(c) for c in kids]
                if sibs.count(seg) > 1:
                    pos = kids.index(cur) if cur in kids else -1
                    seg = f'{seg}[{sibs[:pos].count(seg)}]' if pos >= 0 else seg
            parts.append(seg)
            cur = p
        if self.is_prefab and cur == root:
            parts.append(self.name(root))
        return '/'.join(reversed(parts))

    def find(self, path):
        """Chỉ số node theo đường dẫn. Không có hoặc nhập nhằng -> UserError."""
        segs = [s for s in path.strip('/').split('/') if s != ''] if path else []
        cur = self.root()
        if self.is_prefab:
            if not segs:
                return cur
            name, idx = self._split_seg(segs[0])
            if name != self.name(cur) or idx not in (None, 0):
                raise UserError(f'prefab: đường dẫn phải bắt đầu bằng tên node gốc "{self.name(cur)}" (nhận "{path}")')
            segs = segs[1:]
        walked = []
        for seg in segs:
            name, idx = self._split_seg(seg)
            matches = [c for c in self.children(cur) if self.name(c) == name]
            where = '/'.join(walked) or '(gốc)'
            if not matches:
                have = ', '.join(sorted({self.name(c) for c in self.children(cur)})) or 'không có node con'
                raise UserError(f'không tìm thấy node "{name}" dưới {where} (đang có: {have})')
            if idx is None:
                if len(matches) > 1:
                    raise UserError(f'có {len(matches)} node "{name}" dưới {where}: ghi rõ {name}[0]..{name}[{len(matches) - 1}]')
                cur = matches[0]
            else:
                if idx >= len(matches):
                    raise UserError(f'chỉ có {len(matches)} node "{name}" dưới {where}, không có [{idx}]')
                cur = matches[idx]
            walked.append(seg)
        return cur

    @staticmethod
    def _split_seg(seg):
        m = _SEG_RE.match(seg)
        name, idx = m.group(1), m.group(2)
        return name, (int(idx) if idx is not None else None)

    def comps_of_type(self, node, typ):
        return [c for c in self.components(node) if self.type_of(c) == typ]

    def find_comp(self, node, typ):
        """Component đầu tiên kiểu `typ` trên node (None nếu không có)."""
        found = self.comps_of_type(node, typ)
        return found[0] if found else None

    def prefab_instance_of(self, node):
        """cc.PrefabInstance nếu node là gốc một nested prefab trong file này, ngược lại None."""
        info = self.deref(self.data[node].get('_prefab'))
        if info and info.get('__type__') == 'cc.PrefabInfo':
            inst = info.get('instance')
            if is_ref(inst):
                return inst['__id__']
        return None

    def is_instance_stub(self, node):
        """Node chỉ là chỗ đặt nested prefab (dữ liệu thật nằm trong file prefab + propertyOverrides)."""
        return self.prefab_instance_of(node) is not None and '_lpos' not in self.data[node]

    # ---- sửa -------------------------------------------------------------------
    def add(self, obj):
        self.data.append(obj)
        return len(self.data) - 1

    def _prefab_info(self, node, path):
        root = self.root()
        return self.add({'__type__': 'cc.PrefabInfo', 'root': ref(root), 'asset': ref(0),
                         'fileId': self.idgen.node(path), 'instance': None, 'targetOverrides': None,
                         'nestedPrefabInstanceRoots': None})

    def add_node(self, parent, name, pos=(0, 0, 0), euler=None, rot=None, scale=(1, 1, 1), layer=None,
                 active=True):
        """Thêm node con của `parent`. Góc: `euler` (độ, Quat.fromEuler) hoặc `rot` (quaternion x,y,z,w).

        parent=None chỉ dùng để tạo node gốc của prefab mới (tài liệu mới chỉ có cc.Prefab).
        """
        if rot is not None and euler is not None:
            raise ValueError('chỉ truyền euler hoặc rot, không truyền cả hai')
        if rot is not None:
            if not any(abs(c) > 1e-12 for c in rot):
                raise UserError(f'node "{name}": quaternion (0, 0, 0, 0) không hợp lệ')
            q = quat.normalize(rot)
            euler = quat.clean(quat.to_euler(q), 6)
        else:
            euler = tuple(euler or (0, 0, 0))
            q = quat.from_euler(*euler)
        if parent is None:
            if not (self.is_prefab and len(self.data) == 1 and self.data[0].get('data') == ref(1)):
                raise UserError('chỉ node gốc của prefab mới (chưa có node nào) được tạo không có cha')
            default_layer = LAYER_DEFAULT
        else:
            if self.type_of(parent) not in ('cc.Node', 'cc.Scene'):
                raise UserError(f'object {parent} không phải node')
            default_layer = self.data[parent].get('_layer', LAYER_DEFAULT)
        node = {
            '__type__': 'cc.Node', '_name': name, '_objFlags': 0, '__editorExtras__': {},
            '_parent': ref(parent) if parent is not None else None, '_children': [], '_active': bool(active),
            '_components': [], '_prefab': None, '_lpos': vec3(*pos), '_lrot': quat_value(q),
            '_lscale': vec3(*scale), '_mobility': 0,
            '_layer': layer if layer is not None else default_layer,
            '_euler': vec3(*euler), '_id': '',
        }
        i = self.add(node)
        if parent is not None:
            self.data[parent].setdefault('_children', []).append(ref(i))
        path = self.path_of(i)
        if self.is_prefab:
            node['_prefab'] = ref(self._prefab_info(i, path))
        else:
            node['_id'] = self.idgen.node(path)
        return i

    def add_comp(self, node, typ, props=None, enabled=True):
        """Thêm component kiểu `typ` (cc.* hoặc class id script) vào node, có CompPrefabInfo nếu là prefab."""
        c = {'__type__': typ, '_name': '', '_objFlags': 0, '__editorExtras__': {},
             'node': ref(node), '_enabled': bool(enabled), '__prefab': None}
        if props:
            c.update(props)
        c['_id'] = ''
        i = self.add(c)
        self.data[node].setdefault('_components', []).append(ref(i))
        if self.is_prefab:
            c['__prefab'] = ref(self.add({'__type__': 'cc.CompPrefabInfo',
                                          'fileId': self.idgen.comp(self.path_of(node), typ)}))
        else:
            c['_id'] = self.idgen.comp(self.path_of(node), typ)
        return i

    def set_euler(self, node, euler):
        """Đặt góc node theo Euler Cocos (độ): ghi cả _lrot (Quat.fromEuler) và _euler."""
        q = quat.from_euler(*euler)
        self.data[node]['_lrot'] = quat_value(q)
        self.data[node]['_euler'] = vec3(*euler)

    def _subtree(self, node):
        out, stack = [], [node]
        while stack:
            i = stack.pop()
            out.append(i)
            stack.extend(self.children(i))
        return out

    def remove_subtree(self, node, null_external_refs=False):
        """Gỡ node và toàn bộ cây con.

        Object chỉ cây con dùng (component, PrefabInfo, ClickEvent...) bị bỏ khi lưu/compact.
        Tham chiếu từ phần còn lại vào node/component của cây con: mặc định UserError liệt kê chúng;
        null_external_refs=True thì đặt null (phần tử của nestedPrefabInstanceRoots/targetOverrides thì bị
        bỏ khỏi mảng) và trả về danh sách [(chỉ số object, khoá), ...] đã sửa.
        """
        if node == self.root():
            raise UserError('không gỡ được node gốc')
        if self.type_of(node) != 'cc.Node':
            raise UserError(f'object {node} không phải cc.Node')
        parent = self.parent(node)
        if parent is None or node not in self.children(parent):
            raise UserError(f'node "{self.name(node)}" không nằm trong _children của cha')
        sub_path = self.path_of(node)
        removed = set()
        for n in self._subtree(node):
            removed.add(n)
            removed.update(self.components(n))
        siblings = self.data[parent]['_children']
        self.data[parent]['_children'] = [c for c in siblings if c['__id__'] != node]
        keep = self._reachable(skip=removed)
        external = [(i, keys, t) for i in sorted(keep) for keys, t in iter_refs(self.data[i]) if t in removed]
        if external and not null_external_refs:
            self.data[parent]['_children'] = siblings  # hoàn tác
            lines = [f'  {self._describe(i)}.{_fmt_path(k)} -> {self._describe(t)}' for i, k, t in external[:10]]
            more = f'\n  ... và {len(external) - 10} chỗ khác' if len(external) > 10 else ''
            raise UserError(f'còn {len(external)} tham chiếu từ ngoài vào cây con "{sub_path}":\n'
                            + '\n'.join(lines) + more + '\n(dùng null_external_refs=True để đặt null)')
        fixed = []
        drop_overrides = set()
        for i, keys, _t in external:
            if self.type_of(i) == 'cc.TargetOverrideInfo':
                drop_overrides.add(i)
                fixed.append((i, 'bỏ TargetOverrideInfo'))
                continue
            holder = self.data[i]
            for k in keys[:-1]:
                holder = holder[k]
            if isinstance(holder, list) and len(keys) == 2 and keys[0] == 'nestedPrefabInstanceRoots':
                holder[keys[-1]] = _DROP
            else:
                holder[keys[-1]] = None
            fixed.append((i, _fmt_path(keys)))
        for o in self.data:
            for key in ('nestedPrefabInstanceRoots', 'targetOverrides'):
                lst = o.get(key) if isinstance(o, dict) else None
                if isinstance(lst, list):
                    o[key] = [v for v in lst if v is not _DROP and not (is_ref(v) and v['__id__'] in drop_overrides)]
        self._needs_compact = True
        return fixed

    def _describe(self, i):
        o = self.data[i]
        if not isinstance(o, dict):
            return f'#{i}'
        t = o.get('__type__')
        if t == 'cc.Scene':
            return f'cc.Scene "{self.name(i)}"' if self.name(i) else 'cc.Scene'
        if t == 'cc.Node':
            return f'node "{self.path_of(i)}"'
        n = o.get('node')
        if is_ref(n):
            return f'{t} trên "{self.path_of(n["__id__"])}"'
        return f'{t}#{i}'

    def _reachable(self, skip=()):
        seen, stack = set(), [0]
        while stack:
            i = stack.pop()
            if i in seen or i in skip:
                continue
            if not 0 <= i < len(self.data):
                raise UserError(f'{self.path}: __id__ {i} vượt quá số object ({len(self.data)})')
            seen.add(i)
            for _keys, t in iter_refs(self.data[i]):
                if t not in seen:
                    stack.append(t)
        return seen

    def compact(self):
        """Bỏ object không tới được từ object 0, đánh số lại __id__. Trả về số object đã bỏ."""
        keep = sorted(self._reachable())
        if len(keep) == len(self.data):
            self._needs_compact = False
            return 0
        remap = {old: new for new, old in enumerate(keep)}

        def fix(v):
            if isinstance(v, dict):
                if is_ref(v):
                    return {'__id__': remap[v['__id__']]}
                return {k: fix(x) for k, x in v.items()}
            if isinstance(v, list):
                return [fix(x) for x in v]
            return v
        dropped = len(self.data) - len(keep)
        self.data = [fix(self.data[i]) for i in keep]
        self._needs_compact = False
        return dropped

    def check_tree(self, with_kind=False):
        """Danh sách lỗi cấu trúc: cha/con không khớp, node mồ côi, component trỏ sai node, __id__ ngoài mảng.

        with_kind=True: trả list (loại, câu); loại là 'bad-ref' | 'id-out-of-range' | 'orphan' | 'child-parent' |
        'component-node' | 'detached-node' | 'unreachable' (để xếp mức lỗi không phụ thuộc câu chữ).
        - bad-ref: phần tử không phải object, __id__ không phải số nguyên, _children/_components không phải mảng
          tham chiếu (vd null trong _children). Có bad-ref hoặc id-out-of-range thì dừng ở đó (cây không duyệt được).
        - detached-node: cc.Node (không phải gốc prefab) có _parent null, không nằm trong _children của node nào, và
          còn được tham chiếu hoặc mang component/con: editor nạp node này ngoài cây (hoặc bỏ mất). Node rỗng không
          ai trỏ tới chỉ là 'unreachable'. Trừ node editor cố ý ghi ngoài cây: con gắn thêm vào nested prefab
          (mountedRoot / MountedChildrenInfo), prefabRootNode, node giữ chỗ không có khoá _parent.
        - unreachable: object không tới được từ object 0 (node tách rời đã báo detached-node thì không báo lại).
        """
        problems = []
        n = len(self.data)
        for i, o in enumerate(self.data):
            if not isinstance(o, dict):
                problems.append(('bad-ref', f'object #{i} không phải object JSON ({type(o).__name__})'))
                continue
            for keys, t in iter_refs(o):
                if isinstance(t, bool) or not isinstance(t, int):
                    problems.append(('bad-ref', f'{self._describe(i)}.{_fmt_path(keys)}: __id__ {t!r} không phải số nguyên'))
                elif not 0 <= t < n:
                    problems.append(('id-out-of-range', f'{self._describe(i)}.{_fmt_path(keys)} -> __id__ {t} ngoài mảng'))
            if o.get('__type__') in ('cc.Node', 'cc.Scene'):
                for key in ('_children', '_components'):
                    v = o.get(key)
                    if v is None:
                        continue
                    if not isinstance(v, list):
                        problems.append(('bad-ref', f'#{i} {self._describe(i)}.{key}: không phải mảng ({type(v).__name__})'))
                        continue
                    for k, c in enumerate(v):
                        if not is_ref(c):
                            problems.append(('bad-ref', f'#{i} {self._describe(i)}.{key}[{k}]: không phải tham chiếu '
                                                        f'__id__ ({c!r})'))
        if problems:
            return problems if with_kind else [text for _kind, text in problems]
        reach = self._reachable()
        try:
            root = self.root()
        except UserError:
            root = None
        listed = set()
        # node editor cố ý ghi ngoài cây (nested prefab của Cocos 3.8): con gắn thêm vào instance (mountedChildren,
        # _parent null + __editorExtras__.mountedRoot), prefabRootNode của PrefabInstance. Node giữ chỗ của
        # TargetOverrideInfo ({"__type__": "cc.Node"} không có khoá _parent) cũng không phải node tách rời.
        legit = set()
        for i, o in enumerate(self.data):
            t = o.get('__type__')
            if t in ('cc.Node', 'cc.Scene'):
                listed.update(self.children(i))
            elif t == 'cc.MountedChildrenInfo' and isinstance(o.get('nodes'), list):
                legit.update(r['__id__'] for r in o['nodes'] if is_ref(r))
            elif t == 'cc.PrefabInstance' and is_ref(o.get('prefabRootNode')):
                legit.add(o['prefabRootNode']['__id__'])
        detached = set()
        for i, o in enumerate(self.data):
            t = o.get('__type__')
            if t in ('cc.Node', 'cc.Scene'):
                p = self.parent(i)
                if t == 'cc.Node':
                    # cha là chỗ đặt nested prefab (không có _children): con gắn thêm nằm trong dữ liệu prefab
                    if p is not None and '_children' in self.data[p] and i not in self.children(p):
                        problems.append(('orphan', f'node mồ côi #{i} "{self.name(i)}": cha #{p} không liệt kê nó trong '
                                                   '_children'))
                    extras = o.get('__editorExtras__')
                    mounted = isinstance(extras, dict) and is_ref(extras.get('mountedRoot'))
                    # node rỗng không ai trỏ tới chỉ là rác (để 'unreachable'); còn được trỏ tới hoặc mang
                    # component/con thì scene mất nội dung thật -> detached-node
                    if '_parent' in o and o['_parent'] is None and i != root and i not in listed and \
                            i not in legit and not mounted and \
                            (i in reach or self.children(i) or self.components(i)):
                        detached.add(i)
                        problems.append(('detached-node', f'node #{i} "{self.name(i)}" tách khỏi cây: _parent null và '
                                                          'không nằm trong _children của node nào (editor nạp nó ngoài '
                                                          'cây hoặc bỏ mất)'))
                for c in self.children(i):
                    if self.parent(c) != i:
                        problems.append(('child-parent', f'node #{c} "{self.name(c)}" nằm trong _children của #{i} nhưng '
                                                         '_parent khác'))
                for c in self.components(i):
                    owner = self.data[c].get('node')
                    if not (is_ref(owner) and owner['__id__'] == i):
                        problems.append(('component-node', f'component #{c} ({self.type_of(c)}) trên #{i} nhưng "node" trỏ '
                                                           'chỗ khác'))
            if i not in reach and i not in detached:
                problems.append(('unreachable', f'object #{i} ({t}) không tới được từ gốc'))
        return problems if with_kind else [text for _kind, text in problems]

    # ---- in cây -----------------------------------------------------------------
    def format_tree(self, flt=None, type_names=None):
        """Các dòng mô tả cây node. `type_names`: {class id -> tên script} để in tên thay vì id nén."""
        type_names = type_names or {}
        lines = []
        depth_of = {}
        for i, path in self.nodes():
            p = self.parent(i)
            depth = depth_of.get(p, -1) + 1 if p is not None else 0
            depth_of[i] = depth
            if flt and flt.lower() not in path.lower():
                continue
            o = self.data[i]
            comps = []
            for c in self.components(i):
                d = self.data[c]
                t = d.get('__type__', '?')
                label = type_names.get(t, t[3:] if t.startswith('cc.') else t)
                if t == 'cc.Label':
                    label += f'({d.get("_string", "")[:30]!r})'
                comps.append(label)
            if self.is_instance_stub(i):
                comps.append('<nested prefab>')
            pos = o.get('_lpos') or {}
            sc = o.get('_lscale') or {}
            state = '' if o.get('_active', True) else ' [tắt]'
            extra = ''
            if o.get('__type__') == 'cc.Node' and pos:
                extra = (f' pos=({jsonio.js_number(float(pos.get("x", 0)))},{jsonio.js_number(float(pos.get("y", 0)))},'
                         f'{jsonio.js_number(float(pos.get("z", 0)))}) scale=({jsonio.js_number(float(sc.get("x", 1)))},'
                         f'{jsonio.js_number(float(sc.get("y", 1)))},{jsonio.js_number(float(sc.get("z", 1)))})'
                         f' layer={o.get("_layer")}')
            label = path or self.name(i) or '(scene)'
            lines.append(f'{"  " * depth}{label} [#{i}]{state}{extra} {comps}')
        return lines
