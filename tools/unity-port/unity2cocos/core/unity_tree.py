"""Cây GameObject/Transform của một .unity/.prefab: component theo object, TRS local, active/layer/tag,
mở PrefabInstance (áp m_Modifications, m_RemovedComponents, m_RemovedGameObjects, object/component thêm
vào instance).

    from unity2cocos.core import guid_index, unity_tree
    idx = guid_index.load(scene_path)                 # có thể None: instance thành node giữ chỗ
    tree = unity_tree.load_tree(scene_path, idx)
    for node, depth in tree.walk():
        print('  ' * depth + node.name, node.kind, [c.type_name for c in node.components])
    tree.tally.report()

Không bao giờ văng vì object stripped, cha không tồn tại hay prefab nguồn thiếu: những chỗ đó thành node
`kind='prefab-placeholder'` / gốc phụ, và được đếm trong `tree.tally` (cli.Tally).

TRS trong node là TRS local **của Unity** (chưa đổi trục); đổi sang Cocos bằng core.axes.
Node.world() tính TRS world của Unity theo docs/06 §11.1 (chỉ đúng cho Transform 3D, không cho RectTransform).
"""
import copy
import os

from . import cli
from . import rotmath
from . import unity_yaml as uy

MASK63 = 0x7FFFFFFFFFFFFFFF
GAMEOBJECT = 1
TRANSFORM = 4
RECT_TRANSFORM = 224
TRANSFORM_CLASSES = (TRANSFORM, RECT_TRANSFORM)
PREFAB_INSTANCE = 1001
SCENE_ROOTS = 1660057539
UI_LAYER = 5
MODEL_EXTS = ('.fbx', '.obj', '.blend', '.dae', '.3ds', '.max', '.ma', '.mb', '.gltf', '.glb')

KIND_OBJECT = 'object'                  # GameObject bình thường trong file
KIND_INSTANCE = 'prefab-instance'       # gốc của một PrefabInstance đã mở
KIND_PLACEHOLDER = 'prefab-placeholder'  # PrefabInstance không mở được / không mở: node giữ chỗ
KIND_MISSING = 'missing-gameobject'     # Transform có m_GameObject không tồn tại

# classID Unity -> tên (để in khi document không ghi tên kiểu)
UNITY_CLASS = {
    1: 'GameObject', 4: 'Transform', 8: 'Behaviour', 20: 'Camera', 23: 'MeshRenderer', 25: 'Renderer', 33: 'MeshFilter',
    50: 'Rigidbody2D', 54: 'Rigidbody', 58: 'CircleCollider2D', 60: 'PolygonCollider2D', 61: 'BoxCollider2D',
    64: 'MeshCollider', 65: 'BoxCollider', 68: 'EdgeCollider2D', 70: 'CapsuleCollider2D', 82: 'AudioSource',
    81: 'AudioListener', 95: 'Animator', 96: 'TrailRenderer', 102: 'TextMesh', 104: 'RenderSettings',
    108: 'Light', 111: 'Animation', 114: 'MonoBehaviour', 120: 'LineRenderer', 124: 'Behaviour',
    135: 'SphereCollider', 136: 'CapsuleCollider', 137: 'SkinnedMeshRenderer', 138: 'FixedJoint',
    143: 'CharacterController', 144: 'CharacterJoint', 153: 'ConfigurableJoint', 157: 'LightmapSettings',
    196: 'NavMeshSettings', 198: 'ParticleSystem', 199: 'ParticleSystemRenderer', 205: 'LODGroup',
    210: 'SortingGroup', 212: 'SpriteRenderer', 222: 'CanvasRenderer', 223: 'Canvas', 224: 'RectTransform',
    225: 'CanvasGroup', 320: 'PlayableDirector', 331: 'SpriteMask', 1001: 'PrefabInstance',
    1660057539: 'SceneRoots',
}

_GO_PROPS = ('m_Name', 'm_IsActive', 'm_Layer', 'm_TagString')
_TR_AXES = {'m_LocalPosition': 'pos', 'm_LocalScale': 'scale', 'm_LocalRotation': 'rot'}


def class_name(class_id):
    return UNITY_CLASS.get(class_id, f'Class{class_id}')


# Unity 2018.3+ / định dạng cũ (5.x - 2018.2: document 'Prefab', m_PrefabParentObject, m_PrefabInternal).
def _instance_of(body):
    return uy.ref_id(body.get('m_PrefabInstance') or body.get('m_PrefabInternal'))


def _source_of(body):
    return uy.ref_id(body.get('m_CorrespondingSourceObject') or body.get('m_PrefabParentObject'))


def _source_prefab(body):
    return body.get('m_SourcePrefab') or body.get('m_ParentPrefab')


class Component:
    """Một component của node. `body` đọc lười; ghi đè (m_Modifications) làm trên bản sao riêng."""
    __slots__ = ('class_id', 'type_name', 'file_id', 'doc', 'file', 'node', 'added', 'part', '_body')

    def __init__(self, doc, file, node, added=False):
        self.class_id = doc.class_id
        self.type_name = doc.type_name or class_name(doc.class_id)
        self.file_id = doc.file_id
        self.doc = doc
        self.file = file
        self.node = node
        self.added = added          # thêm vào object của một prefab instance (không có trong prefab nguồn)
        self.part = None            # node giữ chỗ: fileID (trong nguồn) của object được thêm component
        self._body = None

    @property
    def body(self):
        return self._body if self._body is not None else self.doc.body

    def own_body(self):
        if self._body is None:
            self._body = copy.deepcopy(self.doc.body)
        return self._body

    @property
    def enabled(self):
        return uy.as_bool(self.body.get('m_Enabled'), True)

    @property
    def script(self):
        """Reference m_Script {fileID, guid} của MonoBehaviour, hoặc None."""
        ref = self.body.get('m_Script')
        return ref if isinstance(ref, dict) else None

    def __repr__(self):
        return f'<Component {self.type_name} &{self.file_id}>'


class InstanceInfo:
    """Thông tin một PrefabInstance (gắn vào node gốc của nó qua `node.instance`)."""
    __slots__ = ('file_id', 'file', 'source_guid', 'source_path', 'modifications', 'expanded', 'reason',
                 'stripped', 'unresolved')

    def __init__(self, file_id, file, source_guid, source_path, modifications):
        self.file_id = file_id
        self.file = file
        self.source_guid = source_guid
        self.source_path = source_path
        self.modifications = modifications      # list dict thô của m_Modifications
        self.expanded = False
        self.reason = None                      # lý do không mở (khi expanded=False)
        self.stripped = []                      # Doc stripped thuộc instance này trong file chứa
        self.unresolved = 0                     # số modification không áp được


class Node:
    """Một GameObject (hoặc node giữ chỗ). pos/rot/scale là TRS local của Unity, chưa đổi trục."""
    __slots__ = ('name', 'active', 'layer', 'tag', 'pos', 'rot', 'scale', 'is_rect', 'root_order',
                 'components', 'children', 'parent', 'kind', 'file', 'go_id', 'tr_id', 'go_doc', 'tr_doc',
                 '_go_body', '_tr_body', 'instance', 'note')

    def __init__(self, kind=KIND_OBJECT, file=None):
        self.name = 'GameObject'
        self.active = True
        self.layer = 0
        self.tag = 'Untagged'
        self.pos = (0.0, 0.0, 0.0)
        self.rot = (0.0, 0.0, 0.0, 1.0)
        self.scale = (1.0, 1.0, 1.0)
        self.is_rect = False
        self.root_order = 0
        self.components = []
        self.children = []
        self.parent = None
        self.kind = kind
        self.file = file            # UnityFile nơi object được định nghĩa
        self.go_id = 0              # fileID trong `file`
        self.tr_id = 0
        self.go_doc = None
        self.tr_doc = None
        self._go_body = None
        self._tr_body = None
        self.instance = None        # InstanceInfo khi node là gốc của PrefabInstance
        self.note = None

    # -- body (đã áp override nếu có)
    @property
    def go_body(self):
        if self._go_body is not None:
            return self._go_body
        return self.go_doc.body if self.go_doc is not None else {}

    @property
    def tr_body(self):
        if self._tr_body is not None:
            return self._tr_body
        return self.tr_doc.body if self.tr_doc is not None else {}

    def own_go_body(self):
        if self._go_body is None:
            self._go_body = copy.deepcopy(self.go_doc.body) if self.go_doc is not None else {}
        return self._go_body

    def own_tr_body(self):
        if self._tr_body is None:
            self._tr_body = copy.deepcopy(self.tr_doc.body) if self.tr_doc is not None else {}
        return self._tr_body

    # -- cây
    def path(self, sep='/'):
        names = []
        n = self
        while n is not None:
            names.append(n.name)
            n = n.parent
        return sep.join(reversed(names))

    def walk(self, depth=0):
        """(node, độ sâu) theo thứ tự trước."""
        stack = [(self, depth)]
        while stack:
            n, d = stack.pop()
            yield n, d
            stack.extend((c, d + 1) for c in reversed(n.children))

    def active_in_hierarchy(self):
        n = self
        while n is not None:
            if not n.active:
                return False
            n = n.parent
        return True

    @property
    def is_ui(self):
        return self.is_rect or self.layer == UI_LAYER

    def components_of(self, *names):
        """Component có type_name hoặc classID nằm trong `names`."""
        return [c for c in self.components if c.type_name in names or c.class_id in names]

    # -- transform
    def local_trs(self):
        return self.pos, self.rot, self.scale

    def local_euler(self):
        """Euler Unity (độ) suy từ quaternion local (không dùng m_LocalEulerAnglesHint)."""
        return rotmath.quat_to_unity_euler(self.rot)

    def world(self):
        """(pos, quat, scale) world của Unity: ghép từ gốc xuống (docs/06 §11.1).

        Quaternion local được chuẩn hoá trước khi ghép (YAML làm tròn; (0,0,0,0) -> đơn vị như qnormalize).
        """
        chain = []
        n = self
        while n is not None:
            chain.append(n)
            n = n.parent
        p, q, s = chain[-1].local_trs()
        trs = (p, rotmath.qnormalize(q), s)
        for n in reversed(chain[:-1]):
            p, q, s = n.local_trs()
            trs = rotmath.compose_trs(trs, (p, rotmath.qnormalize(q), s))
        return trs

    def world_scale_lossy(self):
        """True khi scale world không chính xác (có tổ tiên scale không đều + con có xoay)."""
        n = self
        while n.parent is not None:
            p = n.parent
            if rotmath.lossy_scale(p.world()[2], n.rot):
                return True
            n = p
        return False

    def __repr__(self):
        return f'<Node {self.name!r} {self.kind}>'


class _FileTree:
    """Kết quả dựng một file: gốc + bảng fileID (trong file đó) -> node / component."""
    __slots__ = ('file', 'roots', 'go_map', 'tr_map', 'comp_map', 'instances')

    def __init__(self, file):
        self.file = file
        self.roots = []
        self.go_map = {}
        self.tr_map = {}
        self.comp_map = {}
        self.instances = []

    def clone(self):
        """Bản sao độc lập (node/component mới, body ghi đè chép sâu) để áp override cho một instance."""
        node_map, comp_map = {}, {}

        def dup(n, parent):
            m = Node.__new__(Node)
            for slot in Node.__slots__:
                setattr(m, slot, getattr(n, slot))
            m._go_body = copy.deepcopy(n._go_body) if n._go_body is not None else None
            m._tr_body = copy.deepcopy(n._tr_body) if n._tr_body is not None else None
            m.parent = parent
            m.components = []
            for c in n.components:
                d = Component.__new__(Component)
                for slot in Component.__slots__:
                    setattr(d, slot, getattr(c, slot))
                d._body = copy.deepcopy(c._body) if c._body is not None else None
                d.node = m
                comp_map[id(c)] = d
                m.components.append(d)
            node_map[id(n)] = m
            m.children = [dup(ch, m) for ch in n.children]
            return m

        out = _FileTree(self.file)
        out.roots = [dup(r, None) for r in self.roots]
        out.go_map = {k: node_map[id(v)] for k, v in self.go_map.items() if id(v) in node_map}
        out.tr_map = {k: node_map[id(v)] for k, v in self.tr_map.items() if id(v) in node_map}
        out.comp_map = {k: comp_map[id(v)] for k, v in self.comp_map.items() if id(v) in comp_map}
        out.instances = list(self.instances)
        return out


class Tree:
    """Cây của một file. roots: list Node; tally: cli.Tally các chỗ không giải được; stats: số đếm."""

    def __init__(self, file, roots, file_tree, tally, stats, builder):
        self.file = file
        self.path = file.path
        self.roots = roots
        self.go_map = file_tree.go_map          # fileID trong file -> Node (cả object stripped đã ánh xạ)
        self.tr_map = file_tree.tr_map
        self.comp_map = file_tree.comp_map
        self.instances = file_tree.instances
        self.tally = tally
        self.stats = stats
        self.builder = builder

    def walk(self):
        """(node, độ sâu) cho mọi node, theo thứ tự cây."""
        for r in self.roots:
            yield from r.walk(0)

    def nodes(self):
        return [n for n, _ in self.walk()]

    def find(self, name=None, path=None):
        """Node có tên `name` hoặc đường dẫn `path` ('A/B/C')."""
        out = []
        for n, _ in self.walk():
            if name is not None and n.name != name:
                continue
            if path is not None and n.path() != path:
                continue
            out.append(n)
        return out

    def node_of(self, file_id):
        """Node của một fileID (GameObject, Transform hoặc component) trong file này."""
        n = self.go_map.get(file_id) or self.tr_map.get(file_id)
        if n is None:
            c = self.comp_map.get(file_id)
            n = c.node if c is not None else None
        return n

    def resolve(self, comp, ref):
        """Node của reference Transform/GameObject {fileID} đọc từ body của `comp` (kể cả component của prefab
        lồng), hoặc None (reference có guid, fileID 0, không có trong cây).

        fileID trong body thuộc file định nghĩa component; object của prefab lồng trong file chứa có
        fileID = (fileID trong nguồn ^ fileID instance) & MASK63, áp từ instance trong cùng ra ngoài.
        Giá trị do m_Modifications của file ngoài ghi đè mang fileID của file đó: hàm này không xử lý.
        """
        fid = uy.ref_id(ref)
        if not fid or uy.ref_guid(ref):
            return None
        if comp.file is not self.file:
            key = os.path.normcase(os.path.abspath(comp.file.path or ''))
            chain = []
            n = comp.node
            while n is not None:
                if n.kind == KIND_INSTANCE and n.instance is not None:
                    chain.append(n.instance)
                n = n.parent
            start = next((i for i, info in enumerate(chain) if info.source_path
                          and os.path.normcase(os.path.abspath(info.source_path)) == key), None)
            if start is None:
                return None
            for info in chain[start:]:
                fid = (fid ^ info.file_id) & MASK63
        return self.tr_map.get(fid) or self.go_map.get(fid)


class TreeBuilder:
    """Dựng cây, cache file đã đọc và prefab nguồn (mỗi prefab dựng một lần, mỗi instance là bản sao)."""

    def __init__(self, guid_index=None, expand_prefabs=True, tally=None):
        self.index = guid_index
        self.expand = expand_prefabs
        self.tally = tally if tally is not None else cli.Tally()
        self.stats = {}
        self._files = {}
        self._templates = {}
        self._building = []

    def _count(self, key, n=1):
        self.stats[key] = self.stats.get(key, 0) + n

    def file(self, path):
        key = os.path.normcase(os.path.abspath(path))
        uf = self._files.get(key)
        if uf is None:
            uf = uy.UnityFile(path)
            self._files[key] = uf
        return uf

    def load(self, path):
        """Tree của file .unity/.prefab tại `path`."""
        uf = self.file(path)
        ft = self._build(uf)
        return Tree(uf, ft.roots, ft, self.tally, self.stats, self)

    def _template(self, path):
        key = os.path.normcase(os.path.abspath(path))
        if key not in self._templates:
            self._building.append(key)
            try:
                self._templates[key] = self._build(self.file(path))
            finally:
                self._building.pop()
        return self._templates[key]

    # ---------------------------------------------------------------- dựng một file
    def _build(self, uf):
        ft = _FileTree(uf)
        name = os.path.basename(uf.path or '<text>')
        listed = set()
        internal = set()            # định dạng cũ: m_PrefabInternal của object thường (instance đã trải phẳng)
        plain_tr, instances, legacy, stripped_by_inst, others = [], [], [], {}, []
        for doc in uf.docs:
            if doc.stripped:
                stripped_by_inst.setdefault(_instance_of(doc.body), []).append(doc)
                self._count('object stripped')
            elif doc.class_id in TRANSFORM_CLASSES:
                plain_tr.append(doc)
                internal.add(uy.ref_id(doc.body.get('m_PrefabInternal')))
            elif doc.class_id == GAMEOBJECT:
                internal.add(uy.ref_id(doc.body.get('m_PrefabInternal')))
                for entry in doc.body.get('m_Component') or []:
                    cid = uy.ref_id(entry.get('component') if isinstance(entry, dict) else None)
                    if cid:
                        listed.add(cid)
            elif doc.class_id == PREFAB_INSTANCE:
                b = doc.body
                if doc.type_name == 'PrefabInstance' or 'm_SourcePrefab' in b:
                    instances.append(doc)
                elif (uy.ref_guid(b.get('m_ParentPrefab')) and not uy.as_bool(b.get('m_IsPrefabParent'))
                      and not uy.as_bool(b.get('m_IsPrefabAsset'))):
                    legacy.append(doc)
                else:
                    self._count('document Prefab của chính prefab (định dạng cũ)')
            else:
                others.append(doc)
        for doc in legacy:
            if doc.file_id in internal:
                self._count('instance định dạng cũ đã trải phẳng trong file')
            else:
                instances.append(doc)

        # 1. Node cho mọi Transform thường.
        for tdoc in plain_tr:
            node = self._node_from_transform(uf, tdoc, ft, name)
            ft.tr_map[tdoc.file_id] = node

        # 2. PrefabInstance: mở hoặc giữ chỗ, rồi ánh xạ object stripped vào node của nó.
        inst_roots = []
        for idoc in instances:
            root = self._instance(uf, idoc, stripped_by_inst.get(idoc.file_id, []), ft, name)
            if root is not None:
                inst_roots.append((idoc, root))
        for pi, docs in stripped_by_inst.items():
            if pi is None or uf.get(pi) is None:
                self.tally.add('object stripped không có PrefabInstance', f'{name} &{docs[0].file_id}', len(docs))

        # 3. Component không nằm trong m_Component của GameObject nào: thêm vào object của instance.
        for doc in others:
            if doc.file_id in listed or doc.class_id in (SCENE_ROOTS,):
                continue
            body = doc.body
            if 'm_GameObject' not in body:
                continue                                  # RenderSettings, LightmapSettings...
            go = uy.ref_id(body.get('m_GameObject')) or 0
            if not go:
                self._count('document không thuộc GameObject')
                continue
            owner = ft.go_map.get(go)
            if owner is None:
                self.tally.add('component mồ côi (m_GameObject không tồn tại)', f'{name} &{doc.file_id}')
                continue
            comp = Component(doc, uf, owner, added=True)
            if owner.kind == KIND_PLACEHOLDER:
                gdoc = uf.get(go)
                if gdoc is not None and gdoc.stripped:
                    comp.part = _source_of(gdoc.body)
            owner.components.append(comp)
            ft.comp_map[doc.file_id] = comp
            self._count('component thêm vào prefab instance')

        # 4. Nối cha - con.
        self._link(uf, ft, plain_tr, inst_roots, name)
        return ft

    def _node_from_transform(self, uf, tdoc, ft, name):
        tb = tdoc.body
        go_id = uy.ref_id(tb.get('m_GameObject')) or 0
        gdoc = uf.get(go_id) if go_id else None
        node = Node(KIND_OBJECT, uf)
        node.tr_id = tdoc.file_id
        node.tr_doc = tdoc
        node.is_rect = tdoc.class_id == RECT_TRANSFORM
        node.pos = uy.vec3(tb.get('m_LocalPosition'))
        node.rot = uy.quat(tb.get('m_LocalRotation'))
        node.scale = uy.vec3(tb.get('m_LocalScale'), 1.0)
        node.root_order = uy.as_int(tb.get('m_RootOrder'), 0)
        self._count('transform')
        if gdoc is None or gdoc.class_id != GAMEOBJECT or gdoc.stripped:
            node.kind = KIND_MISSING
            node.name = f'<thiếu GameObject &{go_id}>'
            self.tally.add('Transform có m_GameObject không tồn tại', f'{name} &{tdoc.file_id}')
            return node
        node.go_id = go_id
        node.go_doc = gdoc
        gb = gdoc.body
        node.name = gb.get('m_Name') or ''
        node.active = uy.as_bool(gb.get('m_IsActive'), True)
        node.layer = uy.as_int(gb.get('m_Layer'), 0)
        node.tag = gb.get('m_TagString') or 'Untagged'
        ft.go_map[go_id] = node
        self._count('gameobject')
        for entry in gb.get('m_Component') or []:
            cid = uy.ref_id(entry.get('component') if isinstance(entry, dict) else None)
            if not cid or cid == tdoc.file_id:
                continue
            cdoc = uf.get(cid)
            if cdoc is None:
                self.tally.add('component không tồn tại trong file', f'{name} &{cid}')
                continue
            if cdoc.class_id in TRANSFORM_CLASSES:
                continue
            comp = Component(cdoc, uf, node)
            node.components.append(comp)
            ft.comp_map[cid] = comp
            self._count('component')
        return node

    # ---------------------------------------------------------------- PrefabInstance
    def _instance(self, uf, idoc, stripped, ft, name):
        body = idoc.body
        mod = body.get('m_Modification') or {}
        mods = [m for m in (mod.get('m_Modifications') or []) if isinstance(m, dict)]
        guid = uy.ref_guid(_source_prefab(body))
        source = self.index.get(guid) if (self.index is not None and guid) else None
        info = InstanceInfo(idoc.file_id, uf, guid, source, mods)
        info.stripped = stripped
        ft.instances.append(info)

        reason = None
        if not self.expand:
            reason = 'không mở prefab (tắt)'
        elif self.index is None:
            reason = 'không có guid index'
        elif source is None:
            reason = 'không tìm thấy guid prefab nguồn'
        elif source.lower().endswith(MODEL_EXTS):
            reason = 'nguồn là model (FBX...)'
        elif not source.lower().endswith('.prefab'):
            reason = 'nguồn không phải .prefab'
        elif os.path.normcase(os.path.abspath(source)) in self._building:
            reason = 'prefab lồng vòng tròn'
        elif not os.path.isfile(source):
            reason = 'file prefab nguồn không tồn tại'

        tmpl = None
        if reason is None:
            try:
                tmpl = self._template(source)
            except cli.UserError as err:
                reason = f'không đọc được prefab nguồn ({err})'
            else:
                if not tmpl.roots:
                    reason = 'prefab nguồn không có object gốc'

        if reason is not None:
            info.reason = reason
            if reason != 'không mở prefab (tắt)':
                self.tally.add(f'prefab instance không mở được: {reason}', f'{name} &{idoc.file_id} '
                               f'({os.path.basename(source) if source else guid})')
            self._count('prefab instance giữ chỗ')
            return self._placeholder(uf, idoc, info, stripped, ft)

        tree = tmpl.clone()
        if len(tree.roots) > 1:
            self.tally.add('prefab nguồn có nhiều object gốc (lấy cái đầu)', os.path.basename(source))
        root = tree.roots[0]
        for m in mods:
            if not self._apply_mod(tree, m):
                info.unresolved += 1
                self.tally.add('modification không áp được (target không có trong prefab nguồn)',
                               f'{name} &{idoc.file_id}: {m.get("propertyPath")}')
        for ref in mod.get('m_RemovedComponents') or []:
            comp = tree.comp_map.get(uy.ref_id(ref) or 0)
            if comp is not None and comp in comp.node.components:
                comp.node.components.remove(comp)
                self._count('component bị xoá trong instance')
        for ref in mod.get('m_RemovedGameObjects') or []:
            gone = tree.go_map.get(uy.ref_id(ref) or 0)
            if gone is not None and gone.parent is not None and gone in gone.parent.children:
                gone.parent.children.remove(gone)
                gone.parent = None
                self._count('GameObject bị xoá trong instance')
        root.kind = KIND_INSTANCE
        root.instance = info
        info.expanded = True
        self._count('prefab instance đã mở')

        # fileID của object prefab lồng trong file chứa = (fileID trong nguồn ^ fileID instance) & 2^63-1.
        pid = idoc.file_id
        for src, dst in ((tree.go_map, ft.go_map), (tree.tr_map, ft.tr_map), (tree.comp_map, ft.comp_map)):
            for k, v in src.items():
                dst[(k ^ pid) & MASK63] = v
        holders = None
        for sdoc in stripped:
            src_id = _source_of(sdoc.body) or 0
            if sdoc.class_id == GAMEOBJECT:
                target, table = tree.go_map.get(src_id), ft.go_map
            elif sdoc.class_id in TRANSFORM_CLASSES:
                target, table = tree.tr_map.get(src_id), ft.tr_map
            else:
                target, table = tree.comp_map.get(src_id), ft.comp_map
            if target is None:
                # Object nằm trong một instance lồng không mở được (model FBX...) của prefab nguồn.
                if holders is None:
                    holders = [n for r in tree.roots for n, _ in r.walk() if n.kind == KIND_PLACEHOLDER]
                holder = self._holder_of(holders, src_id)
                if holder is not None:
                    if table is not ft.comp_map:
                        table[sdoc.file_id] = holder
                    self._count('object stripped thuộc instance lồng giữ chỗ')
                    continue
                self.tally.add('object stripped không khớp object nào trong prefab nguồn',
                               f'{name} &{sdoc.file_id}')
                continue
            table[sdoc.file_id] = target
        return root

    @staticmethod
    def _holder_of(holders, src_id):
        """Node giữ chỗ (instance lồng không mở) chứa object `src_id` của prefab nguồn, hoặc None."""
        if len(holders) == 1:
            return holders[0]
        for h in holders:
            info = h.instance
            inner = (src_id ^ info.file_id) & MASK63
            known = {uy.ref_id(m.get('target')) for m in info.modifications}
            known |= {_source_of(d.body) for d in info.stripped}
            if inner in known:
                return h
        return None

    def _placeholder(self, uf, idoc, info, stripped, ft):
        node = Node(KIND_PLACEHOLDER, uf)
        node.instance = info
        mods = info.modifications
        root_tr = self._instance_root_stripped(uf, idoc, stripped)
        root_src = _source_of(root_tr.body) if root_tr is not None else None
        names = [m for m in mods if m.get('propertyPath') == 'm_Name' and m.get('value') is not None]
        go_target = uy.ref_id(names[0].get('target')) if names else None
        if names:
            node.name = str(names[0].get('value'))
        elif info.source_path:
            node.name = os.path.splitext(os.path.basename(info.source_path))[0]
        else:
            node.name = '<prefab instance>'
        pos, rot, scl = list(node.pos), list(node.rot), list(node.scale)
        for m in mods:
            path = m.get('propertyPath') or ''
            target = uy.ref_id(m.get('target'))
            value = m.get('value')
            if path in ('m_IsActive', 'm_Layer', 'm_TagString') and (go_target is None or target == go_target):
                if path == 'm_IsActive':
                    node.active = uy.as_bool(value, True)
                elif path == 'm_Layer':
                    node.layer = uy.as_int(value, 0)
                else:
                    node.tag = value or 'Untagged'
                continue
            head, _, axis = path.partition('.')
            if head in _TR_AXES and axis in ('x', 'y', 'z', 'w') and (root_src is None or target == root_src):
                vec = {'pos': pos, 'rot': rot, 'scale': scl}[_TR_AXES[head]]
                k = 'xyzw'.index(axis)
                if k < len(vec):
                    vec[k] = uy.as_float(value, vec[k])
            elif head == 'm_RootOrder' and (root_src is None or target == root_src):
                node.root_order = uy.as_int(value, 0)
        node.pos, node.rot, node.scale = tuple(pos), tuple(rot), tuple(scl)
        node.is_rect = root_tr is not None and root_tr.class_id == RECT_TRANSFORM
        if root_tr is not None:
            node.tr_id = root_tr.file_id
        # Mọi object stripped của instance trỏ về node giữ chỗ.
        for sdoc in stripped:
            if sdoc.class_id == GAMEOBJECT:
                ft.go_map[sdoc.file_id] = node
            elif sdoc.class_id in TRANSFORM_CLASSES:
                ft.tr_map[sdoc.file_id] = node
        return node

    def _instance_root_stripped(self, uf, idoc, stripped):
        """Transform stripped đứng làm gốc instance trong file chứa (nằm trong m_Children của cha / SceneRoots)."""
        trs = [d for d in stripped if d.class_id in TRANSFORM_CLASSES]
        if len(trs) <= 1:
            return trs[0] if trs else None
        parent = uy.ref_id(((idoc.body.get('m_Modification') or {}).get('m_TransformParent'))) or 0
        listed = set()
        pdoc = uf.get(parent) if parent else None
        if pdoc is not None and not pdoc.stripped:
            listed = {uy.ref_id(c) for c in pdoc.body.get('m_Children') or []}
        else:
            for d in uf.of_class(SCENE_ROOTS):
                listed |= {uy.ref_id(c) for c in d.body.get('m_Roots') or []}
        for d in trs:
            if d.file_id in listed:
                return d
        return trs[0]

    def _apply_mod(self, tree, m):
        target = uy.ref_id(m.get('target'))
        path = m.get('propertyPath') or ''
        value = m.get('value')
        objref = m.get('objectReference')
        is_ref = isinstance(objref, dict) and (uy.ref_id(objref) or 0) != 0
        node = tree.go_map.get(target)
        if node is not None:
            if path == 'm_Name':
                node.name = '' if value is None else str(value)
            elif path == 'm_IsActive':
                node.active = uy.as_bool(value, True)
            elif path == 'm_Layer':
                node.layer = uy.as_int(value, 0)
            elif path == 'm_TagString':
                node.tag = value or 'Untagged'
            uy.set_path(node.own_go_body(), path, objref if is_ref else value)
            return True
        node = tree.tr_map.get(target)
        if node is not None:
            head, _, axis = path.partition('.')
            if head in _TR_AXES and axis in ('x', 'y', 'z', 'w'):
                attr = _TR_AXES[head]
                vec = list(getattr(node, attr))
                k = 'xyzw'.index(axis)
                if k < len(vec):
                    vec[k] = uy.as_float(value, vec[k])
                    setattr(node, attr, tuple(vec))
            elif head == 'm_RootOrder':
                node.root_order = uy.as_int(value, 0)
            if head != 'm_LocalEulerAnglesHint':
                uy.set_path(node.own_tr_body(), path, objref if is_ref else value)
            return True
        comp = tree.comp_map.get(target)
        if comp is not None:
            body = comp.own_body()
            if not is_ref and isinstance(uy.get_path(body, path), dict) and value in (None, ''):
                uy.set_path(body, path, objref if isinstance(objref, dict) else value)
            else:
                uy.set_path(body, path, objref if is_ref else value)
            return True
        return False

    # ---------------------------------------------------------------- cha - con
    def _link(self, uf, ft, plain_tr, inst_roots, name):
        roots = []
        child_order = {}        # id(parent) -> {fileID con trong m_Children: vị trí}
        added_index = {}        # fileID object thêm vào instance -> insertIndex (Unity 2022+)
        for idoc, _ in inst_roots:
            mod = idoc.body.get('m_Modification') or {}
            for entry in mod.get('m_AddedGameObjects') or []:
                if isinstance(entry, dict):
                    added_index[uy.ref_id(entry.get('addedObject'))] = uy.as_int(entry.get('insertIndex'), -1)

        def order_of(parent):
            key = id(parent)
            if key not in child_order:
                tb = parent.tr_doc.body if (parent.tr_doc is not None and parent.kind != KIND_INSTANCE
                                            and parent.file is uf) else {}
                child_order[key] = {uy.ref_id(c): k for k, c in enumerate(tb.get('m_Children') or [])}
            return child_order[key]

        pending = []            # (parent, node, khoá thứ tự)
        for tdoc in plain_tr:
            node = ft.tr_map[tdoc.file_id]
            father = uy.ref_id(tdoc.body.get('m_Father')) or 0
            pending.append((father, node, tdoc.file_id))
        for idoc, root in inst_roots:
            father = uy.ref_id((idoc.body.get('m_Modification') or {}).get('m_TransformParent')) or 0
            key = (root.tr_id or None) if root.kind == KIND_PLACEHOLDER else None
            if key is None:
                for sdoc in root.instance.stripped:
                    if sdoc.class_id in TRANSFORM_CLASSES and ft.tr_map.get(sdoc.file_id) is root:
                        key = sdoc.file_id
                        break
            pending.append((father, root, key))

        attach = []
        for father, node, key in pending:
            if not father:
                roots.append((node, key))
                continue
            parent = ft.tr_map.get(father)
            if parent is None:
                self.tally.add('cha không tồn tại (đưa lên làm gốc)', f'{name} {node.name}')
                node.note = f'cha &{father} không tồn tại'
                roots.append((node, key))
                continue
            if parent.kind == KIND_PLACEHOLDER and father != parent.tr_id:
                fdoc = uf.get(father)
                src = _source_of(fdoc.body) if fdoc is not None else None
                node.note = f'gắn vào object &{src} bên trong prefab instance không mở'
            attach.append((parent, node, key))

        # Con của Transform thường: theo m_Children; con thêm vào object của instance: theo insertIndex.
        groups = {}
        for parent, node, key in attach:
            groups.setdefault(id(parent), (parent, []))[1].append((node, key))
        for parent, items in groups.values():
            order = order_of(parent)
            inside = parent.file is not uf or parent.kind == KIND_INSTANCE or parent.kind == KIND_PLACEHOLDER
            if inside:
                items.sort(key=lambda it: (added_index.get(it[1], -1) < 0, added_index.get(it[1], -1)))
                for node, key in items:
                    idx = added_index.get(key, -1)
                    node.parent = parent
                    if 0 <= idx <= len(parent.children):
                        parent.children.insert(idx, node)
                    else:
                        parent.children.append(node)
                continue
            listed = sorted((it for it in items if it[1] in order), key=lambda it: order[it[1]])
            unlisted = [it for it in items if it[1] not in order]
            # Instance không có Transform stripped thì cha không liệt kê nó: xếp theo m_RootOrder (sibling index).
            plain = [it for it in unlisted if it[1] is not None]
            if plain:
                self.tally.add('con không nằm trong m_Children của cha (thêm vào cuối)',
                               f'{name} {plain[0][0].name}', len(plain))
            for node, _ in listed:
                node.parent = parent
                parent.children.append(node)
            for node, _ in sorted(unlisted, key=lambda it: it[0].root_order):
                node.parent = parent
                if node.instance is not None and 0 <= node.root_order < len(parent.children):
                    parent.children.insert(node.root_order, node)
                else:
                    parent.children.append(node)
            dangling = [k for k in order if k not in {it[1] for it in items}]
            if dangling:
                self.tally.add('m_Children trỏ tới Transform không tồn tại', f'{name} {parent.name}', len(dangling))

        # Thứ tự gốc: SceneRoots (Unity 2022+), không có thì m_RootOrder, rồi thứ tự trong file.
        scene_roots = []
        for d in uf.of_class(SCENE_ROOTS):
            scene_roots += [uy.ref_id(r) for r in d.body.get('m_Roots') or []]
        pos = {fid: k for k, fid in enumerate(scene_roots)}
        indexed = list(enumerate(roots))
        indexed.sort(key=lambda it: (pos.get(it[1][1], len(pos) + it[1][0].root_order) if pos
                                     else it[1][0].root_order, it[0]))
        ft.roots = [node for _, (node, _) in indexed]

        # Vòng cha - con (dữ liệu hỏng): node không tới được từ gốc -> tách ra làm gốc.
        reach = set()
        for r in ft.roots:
            for n, _ in r.walk():
                reach.add(id(n))
        for _, node, _ in attach:
            if id(node) not in reach:
                self.tally.add('vòng cha - con (tách ra làm gốc)', f'{name} {node.name}')
                if node.parent is not None and node in node.parent.children:
                    node.parent.children.remove(node)
                node.parent = None
                ft.roots.append(node)
                for n, _ in node.walk():
                    reach.add(id(n))


def load_tree(path, guid_index=None, expand_prefabs=True, tally=None):
    """Tree của `path` (.unity/.prefab). Không truyền guid_index thì PrefabInstance thành node giữ chỗ."""
    return TreeBuilder(guid_index, expand_prefabs, tally).load(path)


def script_label(component, guid_index=None):
    """Tên hiển thị của component: tên kiểu, hoặc tên class script với MonoBehaviour."""
    ref = component.script if component.class_id == 114 else None
    if ref is None:
        return component.type_name
    if guid_index is not None:
        return guid_index.describe_script(ref)
    return f'MonoBehaviour(guid {ref.get("guid")})'
