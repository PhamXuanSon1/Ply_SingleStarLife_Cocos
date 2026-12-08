"""Lệnh `animgraph`: AnimatorController Unity (.controller) -> Animation Graph Cocos Creator 3.8 (.animgraph).

    u2c.py animgraph <file.controller> --out <file.animgraph | thư mục> [--project <dự án Cocos>] [--clips <thư mục>]

Ánh xạ (tên class/field lấy từ engine 3.8.8, cocos/animation/marionette):
  parameter Float/Int/Bool/Trigger      -> _variables: PlainVariable (_type 0/3/1) / TriggerVariable
  layer                                  -> cc.animation.Layer (weight: layer đầu luôn 1 như Unity; additive)
  state + clip                           -> cc.animation.Motion + ClipMotion (speed, speedMultiplier)
  blend tree 1D / 2D / Direct            -> AnimationBlend1D / AnimationBlend2D / AnimationBlendDirect
  sub-state machine                      -> cc.animation.SubStateMachine
                                            (transition ra khỏi nó: m_StateMachineTransitions)
  default state, entry transition        -> Transition từ Entry (entry có điều kiện xếp trước default)
  transition                             -> AnimationTransition: điều kiện If/IfNot/Greater/Less/Equals/NotEqual,
                                            duration (giây hoặc tỉ lệ), offset, exit time; IsExit -> Exit
                                            (state machine gốc: Exit của Cocos không đi tiếp, nên nối thẳng
                                            tới các đích của Entry như Unity; xem GraphBuilder.state_machine)
  Any State                              -> transition từ Any
Bỏ (Tally): AvatarMask, synced layer, StateMachineBehaviour, mirror, cycle offset, interruption, transition
xuyên state machine, transition bị mute (Unity cũng bỏ), điều kiện dùng parameter không khai báo (bỏ cả transition).

Clip: .anim -> uuid ổn định ids.stable_uuid('u2c-anim', guid) giống lệnh `anim`, nên graph nối được clip trước cả khi
mở editor. --clips (hoặc assets/ của --project) dùng để kiểm clip đã chuyển, và để tra clip nằm trong model
(.fbx/.glb đã import: sub-asset gltf-animation theo tên clip trong .meta Unity).
uuid của graph = ids.stable_uuid('u2c-animgraph', guid controller) (giống pipeline cũ).
"""
import argparse
import os
import sys

from ..cocos import ids, jsonio
from ..core import cli, guid_index
from ..core import unity_yaml as uy
from ..core.cli import UserError
from . import anim
from .anim_json import Obj, display, find_project, flatten, output_path, write_asset, write_meta

P = 'cc.animation.'
UNITY_PARAM = {1: 'float', 3: 'int', 4: 'bool', 9: 'trigger'}
VAR_TYPE = {'float': 0, 'bool': 1, 'int': 3}                 # VariableType Cocos
COND_MODE = {1: 'if', 2: 'ifnot', 3: 'gt', 4: 'lt', 6: 'eq', 7: 'ne'}
BINARY_OP = {'eq': 0, 'ne': 1, 'lt': 2, 'gt': 4}             # BinaryOperator Cocos
BLEND_2D = {1: 0, 2: 2, 3: 1}   # BlendTreeType Unity -> Algorithm Cocos (SIMPLE_DIRECTIONAL, FREEFORM_*)
MODEL_EXTS = ('.fbx', '.obj', '.dae', '.blend', '.3ds', '.max', '.ma', '.mb', '.gltf', '.glb')
ANIM_FILE_ID = 7400000
CLS_CONTROLLER, CLS_SM, CLS_STATE, CLS_BLEND_TREE = 91, 1107, 1102, 206
MAX_DEPTH = 16


def graph_uuid(guid_or_seed):
    return ids.stable_uuid('u2c-animgraph', guid_or_seed)


def model_clip_name(model_path, file_id):
    """Tên clip của reference (model, fileID) theo .meta ModelImporter, hoặc None."""
    meta = uy.load_meta(model_path)
    imp = next((v for v in meta.values() if isinstance(v, dict)), {})
    for entry in imp.get('internalIDToNameTable') or []:
        first = entry.get('first') if isinstance(entry, dict) else None
        if isinstance(first, dict) and any(uy.as_int(v, None) == file_id for v in first.values()):
            return entry.get('second')
    for k, v in (imp.get('fileIDToRecycleName') or {}).items():
        if uy.as_int(k, None) == file_id:
            return v
    for clip in ((imp.get('animations') or {}).get('clipAnimations') or []):
        if isinstance(clip, dict) and uy.as_int(clip.get('internalID'), None) == file_id:
            return clip.get('name')
    return None


def _list(value):
    """Giá trị YAML dạng list; file hỏng (scalar/map ở chỗ cần list) -> []."""
    return value if isinstance(value, list) else []


def _clone(value):
    """Bản sao sâu của cây Obj (điều kiện dùng cho nhiều transition: mỗi transition một object riêng)."""
    if isinstance(value, Obj):
        out = Obj(value['__type__'])
        for k, v in value.items():
            out[k] = _clone(v)
        return out
    if isinstance(value, dict):
        return {k: _clone(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_clone(v) for v in value]
    return value


_REENTRY = object()     # đích "Exit của state machine gốc": Unity quay lại Entry của layer


def _pairs(value):
    """Map Unity dạng list {first, second}, dạng cũ {data: {first, second} | [...]}, hoặc dict -> [(first, second)]."""
    if isinstance(value, dict):
        if 'data' in value:
            value = value['data']
            value = value if isinstance(value, list) else [value]
        else:
            return list(value.items())
    return [(p.get('first'), p.get('second')) for p in (value or []) if isinstance(p, dict)]


class ClipIndex:
    """Tra uuid Cocos cho m_Motion trỏ vào clip (.anim hoặc clip trong model)."""

    def __init__(self, controller_path, scan_dirs, tally):
        self.path = controller_path
        self.tally = tally
        self.scan_dirs = [d for d in scan_dirs if d]
        self._unity = None
        self._unity_done = False
        self.anim_uuids = set()
        self.anim_by_stem = {}
        self.models = {}              # tên file model (chữ thường) -> [(đường dẫn, {tên clip: uuid})]
        for top in self.scan_dirs:
            self._scan(top)

    def _scan(self, top):
        for dirpath, dirnames, filenames in os.walk(top):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith('.'))
            for fn in sorted(filenames):
                if not fn.endswith('.meta'):
                    continue
                asset = fn[:-5]
                low = asset.lower()
                if not (low.endswith('.anim') or low.endswith(MODEL_EXTS)):
                    continue
                path = os.path.join(dirpath, fn)
                try:
                    meta, _ = jsonio.read(path)
                except UserError as err:
                    self.tally.add('bỏ: .meta Cocos hỏng', str(err))
                    continue
                if not isinstance(meta, dict) or not ids.is_uuid(meta.get('uuid', '')):
                    continue
                if low.endswith('.anim'):
                    self.anim_uuids.add(meta['uuid'])
                    self.anim_by_stem.setdefault(os.path.splitext(low)[0], []).append(meta['uuid'])
                else:
                    clips = {}
                    for sub in (meta.get('subMetas') or {}).values():
                        if isinstance(sub, dict) and sub.get('importer') == 'gltf-animation':
                            name = str(sub.get('name') or '')
                            name = name[:-len('.animation')] if name.endswith('.animation') else name
                            clips[name] = sub.get('uuid')
                    self.models.setdefault(low, []).append((os.path.join(dirpath, asset), clips))

    def unity(self):
        if not self._unity_done:
            self._unity_done = True
            try:
                self._unity = guid_index.load(self.path)
            except UserError as err:
                self.tally.add('ghi chú: không tìm thấy gốc Unity: clip chỉ nối theo guid', str(err))
        return self._unity

    def resolve(self, ref, label):
        """uuid AnimationClip Cocos cho reference m_Motion, hoặc None (đã ghi Tally)."""
        guid, fid = uy.ref_guid(ref), uy.ref_id(ref)
        idx = self.unity()
        upath = idx.get(guid) if idx is not None else None
        ext = os.path.splitext(upath)[1].lower() if upath else ''
        if ext == '.anim' or (upath is None and fid == ANIM_FILE_ID):
            uuid = anim.clip_uuid(guid)
            if not self.scan_dirs:
                return uuid
            if uuid in self.anim_uuids:
                return uuid
            stem = os.path.splitext(os.path.basename(upath))[0].lower() if upath else None
            same = self.anim_by_stem.get(stem, []) if stem else []
            if len(same) == 1:
                self.tally.add('ghi chú: clip có .meta uuid khác uuid ổn định: nối theo tên file', label)
                return same[0]
            self.tally.add('ghi chú: clip chưa có trong --clips (chạy lệnh anim trước); vẫn trỏ uuid ổn định',
                           os.path.basename(upath) if upath else label)
            return uuid
        if ext in MODEL_EXTS:
            return self._model_clip(upath, fid, label)
        if upath is None:
            self.tally.add('bỏ: motion trỏ guid không có trong nguồn Unity', f'{label}: {guid}')
        else:
            self.tally.add('bỏ: motion không phải .anim hay model', f'{label}: {os.path.basename(upath)}')
        return None

    def _model_clip(self, upath, fid, label):
        try:
            name = model_clip_name(upath, fid)
        except UserError as err:
            self.tally.add('bỏ: không đọc được .meta của model', f'{label}: {err}')
            return None
        base = os.path.basename(upath).lower()
        if not self.scan_dirs:
            self.tally.add('bỏ: clip nằm trong model: cần --clips hoặc --project để tra sub-asset',
                           f'{label}: {os.path.basename(upath)}')
            return None
        entries = self.models.get(base) or []
        if not entries:
            self.tally.add('bỏ: model chứa clip chưa import vào dự án Cocos', f'{label}: {os.path.basename(upath)}')
            return None
        if len(entries) > 1:
            # nhiều model cùng tên: chọn cái có đuôi đường dẫn khớp đường dẫn Unity nhiều nhất
            uparts = upath.replace('\\', '/').lower().split('/')

            def score(e):
                cparts = e[0].replace('\\', '/').lower().split('/')
                n = 0
                while n < min(len(uparts), len(cparts)) and uparts[-1 - n] == cparts[-1 - n]:
                    n += 1
                return n
            ranked = sorted(entries, key=score, reverse=True)
            if score(ranked[0]) == score(ranked[1]):
                self.tally.add('bỏ: nhiều model trùng tên, không chọn được', f'{label}: {base}')
                return None
            entries = ranked[:1]
        clips = entries[0][1]
        if name and name in clips:
            return clips[name]
        if len(clips) == 1:
            self.tally.add('ghi chú: model có một clip: dùng nó dù tên khác', f'{label}: {name} -> {next(iter(clips))}')
            return next(iter(clips.values()))
        self.tally.add('bỏ: không khớp tên clip trong model', f'{label}: {name} trong {base}')
        return None


class GraphBuilder:
    def __init__(self, path, clips, tally):
        self.path = path
        self.label = os.path.basename(path)
        self.clips = clips
        self.tally = tally
        self.uf = uy.load(path)
        ctrls = self.uf.of_class(CLS_CONTROLLER)
        if not ctrls:
            if self.uf.of_class(221):
                raise UserError(f'{path}: là AnimatorOverrideController, chưa hỗ trợ (dùng controller gốc rồi '
                                f'thay clip trong editor)')
            raise UserError(f'{path}: không có AnimatorController (!u!91)')
        self.ctrl = ctrls[0].body
        self.params = {}
        self.state_owner = {}         # fileID state/sub-machine -> fileID state machine chứa nó
        for doc in self.uf.of_class(CLS_SM):
            body = doc.body
            for child in _list(body.get('m_ChildStates')):
                if isinstance(child, dict):
                    self.state_owner[uy.ref_id(child.get('m_State'))] = doc.file_id
            for child in _list(body.get('m_ChildStateMachines')):
                if isinstance(child, dict):
                    self.state_owner[uy.ref_id(child.get('m_StateMachine'))] = doc.file_id

    def drop(self, key, example=None):
        self.tally.add('bỏ: ' + key, f'{self.label}: {example}' if example else self.label)

    def note(self, key, example=None):
        self.tally.add('ghi chú: ' + key, f'{self.label}: {example}' if example else self.label)

    # ---- parameter
    def variables(self):
        out = {}
        for prm in _list(self.ctrl.get('m_AnimatorParameters')):
            if not isinstance(prm, dict):
                continue
            name = str(prm.get('m_Name') or '')
            kind = UNITY_PARAM.get(uy.as_int(prm.get('m_Type'), 0))
            if not name or kind is None:
                self.drop('parameter kiểu lạ', f'{name} m_Type={prm.get("m_Type")}')
                continue
            self.params[name] = kind
            if kind == 'trigger':
                out[name] = Obj(P + 'TriggerVariable', _flags=0)
            else:
                if kind == 'float':
                    value = uy.as_float(prm.get('m_DefaultFloat'), 0.0)
                elif kind == 'int':
                    value = uy.as_int(prm.get('m_DefaultInt'), 0)
                else:
                    value = uy.as_bool(prm.get('m_DefaultBool'))
                out[name] = Obj(P + 'PlainVariable', _type=VAR_TYPE[kind], _value=value)
        return out

    # ---- motion
    def motion(self, ref, label, depth=0):
        guid, fid = uy.ref_guid(ref), uy.ref_id(ref)
        if not guid and not fid:
            return None
        if guid:
            uuid = self.clips.resolve(ref, label)
            if not uuid:
                return None
            return Obj(P + 'ClipMotion', clip={'__uuid__': uuid, '__expectedType__': 'cc.AnimationClip'})
        doc = self.uf.get(fid)
        if doc is not None and doc.class_id == 74:
            self.drop('clip nhúng trong .controller (Auto Generate Animation): chưa hỗ trợ, tách ra .anim trong Unity',
                      f'{label}: {doc.body.get("m_Name")}')
            return None
        if doc is None or doc.class_id != CLS_BLEND_TREE:
            self.drop('motion trỏ object không có trong file', f'{label}: fileID {fid}')
            return None
        if depth > MAX_DEPTH:
            self.drop('blend tree lồng quá sâu / vòng', label)
            return None
        return self.blend_tree(doc.body, label, depth)

    def param_ref(self, name, label):
        if name and name not in self.params:
            self.note('blend tree dùng parameter không khai báo', f'{label}: {name}')
        elif name and self.params[name] not in ('float', 'int'):
            self.note('blend tree dùng parameter không phải số', f'{label}: {name}')
        return Obj(P + 'BindableNumber', variable=str(name or ''), value=0.0)

    def blend_tree(self, tree, label, depth):
        btype = uy.as_int(tree.get('m_BlendType'), 0)
        name = str(tree.get('m_Name') or '')
        children = []
        for ch in _list(tree.get('m_Childs')):
            if not isinstance(ch, dict):
                continue
            sub = self.motion(ch.get('m_Motion') or {}, label, depth + 1)
            if sub is None:
                self.drop('phần tử blend tree không có motion', label)
                continue
            if abs(uy.as_float(ch.get('m_TimeScale'), 1.0) - 1.0) > 1e-6:
                self.note('m_TimeScale của phần tử blend tree (Cocos không có)', label)
            if uy.as_float(ch.get('m_CycleOffset'), 0.0) or uy.as_bool(ch.get('m_Mirror')):
                self.note('cycle offset / mirror của phần tử blend tree (Cocos không có)', label)
            children.append((ch, sub))
        if btype == 0:
            items = [(uy.as_float(ch.get('m_Threshold'), 0.0), sub) for ch, sub in children]
            items.sort(key=lambda it: it[0])
            return Obj(P + 'AnimationBlend1D', name=name,
                       _items=[Obj(P + 'AnimationBlend1DItem', motion=sub, threshold=thr) for thr, sub in items],
                       param=self.param_ref(tree.get('m_BlendParameter'), label))
        if btype in BLEND_2D:
            items = []
            for ch, sub in children:
                pos = uy.vec(ch.get('m_Position'))
                items.append(Obj(P + 'AnimationBlend2DItem', motion=sub,
                                 threshold={'__type__': 'cc.Vec2', 'x': pos[0], 'y': pos[1]}))
            return Obj(P + 'AnimationBlend2D', name=name, _items=items,
                       paramX=self.param_ref(tree.get('m_BlendParameter'), label),
                       paramY=self.param_ref(tree.get('m_BlendParameterY'), label), _algorithm=BLEND_2D[btype])
        if btype == 4:
            items = [Obj(P + 'AnimationBlendDirectItem', motion=sub,
                         weight=self.param_ref(ch.get('m_DirectBlendParameter'), label)) for ch, sub in children]
            return Obj(P + 'AnimationBlendDirect', name=name, _items=items)
        self.drop('kiểu blend tree lạ', f'{label}: m_BlendType={btype}')
        return None

    # ---- state
    def motion_state(self, st):
        name = str(st.get('m_Name') or 'State')
        motion = self.motion(st.get('m_Motion') or {}, name)
        if motion is None and not (uy.ref_guid(st.get('m_Motion')) or uy.ref_id(st.get('m_Motion'))):
            self.note('state không có motion (state rỗng)', name)
        mult = ''
        if uy.as_bool(st.get('m_SpeedParameterActive')):
            mult = str(st.get('m_SpeedParameter') or '')
            if self.params.get(mult) not in ('float', 'int'):
                self.drop('speed parameter không phải float đã khai báo', f'{name}: {mult}')
                mult = ''
        if uy.as_float(st.get('m_CycleOffset'), 0.0) or uy.as_bool(st.get('m_CycleOffsetParameterActive')):
            self.note('cycle offset của state (Cocos không có)', name)
        if uy.as_bool(st.get('m_Mirror')) or uy.as_bool(st.get('m_MirrorParameterActive')):
            self.note('mirror của state (Cocos không có)', name)
        if uy.as_bool(st.get('m_TimeParameterActive')):
            self.drop('motion time parameter của state', name)
        if st.get('m_StateMachineBehaviours'):
            self.drop('StateMachineBehaviour (port bằng code)', name)
        return Obj(P + 'Motion', name=name, _components=[], motion=motion,
                   speed=uy.as_float(st.get('m_Speed'), 1.0), speedMultiplier=mult,
                   speedMultiplierEnabled=bool(mult),
                   transitionInEventBinding=Obj(P + 'AnimationGraphEventBinding', methodName=''),
                   transitionOutEventBinding=Obj(P + 'AnimationGraphEventBinding', methodName=''))

    # ---- điều kiện
    def conditions(self, tr, label):
        """List Obj điều kiện, hoặc None khi có điều kiện không dịch được (bỏ cả transition)."""
        out = []
        for c in _list(tr.get('m_Conditions')):
            if not isinstance(c, dict):
                continue
            mode = COND_MODE.get(uy.as_int(c.get('m_ConditionMode'), 0))
            pname = str(c.get('m_ConditionEvent') or '')
            kind = self.params.get(pname)
            if kind is None:
                self.drop('transition có điều kiện dùng parameter không khai báo', f'{label}: {pname}')
                return None
            if mode is None:
                self.drop('transition có kiểu điều kiện lạ', f'{label}: {c.get("m_ConditionMode")}')
                return None
            if kind == 'trigger' and mode == 'if':
                out.append(Obj(P + 'TriggerCondition', trigger=pname))
            elif kind == 'bool' and mode in ('if', 'ifnot'):
                out.append(Obj(P + 'UnaryCondition', operator=0 if mode == 'if' else 1,
                               operand=Obj(P + 'BindableBoolean', variable=pname, value=False)))
            elif kind in ('float', 'int') and mode in BINARY_OP:
                out.append(Obj(P + 'BinaryCondition', operator=BINARY_OP[mode], lhs=0.0,
                               lhsBinding=Obj(P + 'TCVariableBinding', type=VAR_TYPE[kind], variableName=pname),
                               rhs=uy.as_float(c.get('m_EventTreshold'), 0.0)))
            else:
                self.drop('điều kiện không hợp với kiểu parameter', f'{label}: {pname} ({kind}) {mode}')
                return None
        return out

    # ---- state machine
    def state_machine(self, sm_fid, path, depth=0):
        """StateMachine Cocos của một AnimatorStateMachine (depth 0 = state machine gốc của layer).

        Exit của state machine gốc: Unity quay lại Entry (chạy lại entry transition / default state), còn Exit gốc
        của Cocos không có transition đi tiếp (layer kẹt ở state nguồn). Transition IsExit ở gốc vì vậy được nối
        thẳng tới từng đích của Entry: điều kiện = điều kiện transition + điều kiện entry transition, cùng
        duration / exit time; thứ tự entry có điều kiện trước, default sau (Cocos chọn transition đầu tiên thoả).
        Sub-state machine có transition ra Exit mà state machine cha không có transition ra từ nó: Unity cũng
        quay lại Entry của cha, nên nối node sub-state machine tới các đích Entry của cha.
        """
        body = self.uf.body(sm_fid)
        entry = Obj(P + 'State', name='Entry')
        exit_ = Obj(P + 'State', name='Exit')
        any_ = Obj(P + 'State', name='Any')
        states, transitions = [entry, exit_, any_], []
        sm = Obj(P + 'StateMachine', _states=states, _transitions=transitions, _entryState=entry,
                 _exitState=exit_, _anyState=any_)
        motion_states, subs = {}, {}
        reentry = []        # [(đích, điều kiện)]: nơi Unity đi tiếp khi vào lại Entry của state machine này
        for child in _list(body.get('m_ChildStates')):
            fid = uy.ref_id(child.get('m_State')) if isinstance(child, dict) else None
            doc = self.uf.get(fid)
            if doc is None or doc.class_id != CLS_STATE:
                self.drop('state không có trong file', f'{path}: fileID {fid}')
                continue
            motion_states[fid] = self.motion_state(doc.body)
            states.append(motion_states[fid])
        for child in _list(body.get('m_ChildStateMachines')):
            fid = uy.ref_id(child.get('m_StateMachine')) if isinstance(child, dict) else None
            doc = self.uf.get(fid)
            if doc is None or doc.class_id != CLS_SM or depth >= MAX_DEPTH:
                self.drop('sub-state machine không có trong file / lồng quá sâu', f'{path}: fileID {fid}')
                continue
            name = str(doc.body.get('m_Name') or 'StateMachine')
            subs[fid] = Obj(P + 'SubStateMachine', name=name, _components=[],
                            _stateMachine=self.state_machine(fid, f'{path}/{name}', depth + 1))
            states.append(subs[fid])
            if doc.body.get('m_StateMachineBehaviours'):
                self.drop('StateMachineBehaviour (port bằng code)', name)

        def target(tr, label):
            if uy.as_bool(tr.get('m_IsExit')):
                return _REENTRY if depth == 0 else exit_
            dst = uy.ref_id(tr.get('m_DstState'))
            dsm = uy.ref_id(tr.get('m_DstStateMachine'))
            if dst:
                if dst in motion_states:
                    return motion_states[dst]
                if dst in self.state_owner:
                    self.drop('transition xuyên state machine (Cocos không có)', label)
                else:
                    self.drop('transition trỏ state không có', label)
                return None
            if dsm:
                if dsm in subs:
                    return subs[dsm]
                self.drop('transition tới state machine không phải con trực tiếp', label)
                return None
            self.drop('transition không có đích', label)
            return None

        def transition_bodies(refs):
            out = []
            for ref in _list(refs):
                doc = self.uf.get(uy.ref_id(ref))
                if doc is None:
                    self.drop('transition không có trong file', f'{path}: {ref}')
                    continue
                out.append(doc.body)
            solo = [b for b in out if uy.as_bool(b.get('m_Solo'))]
            if solo:
                self.note('có transition Solo: chỉ giữ các transition Solo như Unity', path)
                out = solo
            kept = []
            for b in out:
                if uy.as_bool(b.get('m_Mute')):
                    self.note('transition bị mute (Unity bỏ qua)', path)
                else:
                    kept.append(b)
            return kept

        def to_entry(src, conds, label, make):
            """Transition tới Exit của state machine gốc -> một transition tới mỗi đích của Entry."""
            if not reentry:
                self.drop('transition tới Exit của state machine gốc: không có default state để quay lại '
                          '(Exit gốc của Cocos không đi tiếp)', label)
                return
            self.note('transition tới Exit của state machine gốc -> nối thẳng tới đích của Entry (Unity quay lại '
                      'Entry; Exit gốc của Cocos không đi tiếp)', label)
            for dst, extra in reentry:
                if dst is src and src['__type__'] == P + 'Motion':
                    self.note('Exit -> Entry quay về chính state nguồn: Cocos giữ state (không chạy lại như Unity)',
                              label)
                make(dst, _clone(conds) + _clone(extra))

        def plain(src, tr, label):
            """Transition (không blend) từ Entry / node sub-state machine. Trả về Obj đã thêm, hoặc None."""
            dst = target(tr, label)
            conds = self.conditions(tr, label) if dst is not None else None
            if conds is None:
                return None

            def make(to, cs):
                t = Obj(P + 'Transition', **{'from': src}, to=to, conditions=cs)
                transitions.append(t)
                return t
            if dst is _REENTRY:
                if src is entry:
                    self.drop('entry transition trỏ Exit', label)
                else:
                    to_entry(src, conds, label, make)
                return None
            return make(dst, conds)

        def animated(src, tr, label):
            dst = target(tr, label)
            if dst is None:
                return
            conds = self.conditions(tr, label)
            if conds is None:
                return
            has_exit = uy.as_bool(tr.get('m_HasExitTime'))
            if not conds and not has_exit:
                self.drop('transition không điều kiện và không exit time (Unity bỏ qua)', label)
                return
            if uy.as_int(tr.get('m_InterruptionSource'), 0):
                self.note('interruption source của transition (Cocos không có)', label)
            fixed = uy.as_bool(tr.get('m_HasFixedDuration'), True)

            def make(to, cs):
                transitions.append(Obj(
                    P + 'AnimationTransition', **{'from': src}, to=to, conditions=cs,
                    destinationStart=uy.as_float(tr.get('m_TransitionOffset'), 0.0), relativeDestinationStart=True,
                    startEventBinding=Obj(P + 'AnimationGraphEventBinding', methodName=''),
                    endEventBinding=Obj(P + 'AnimationGraphEventBinding', methodName=''),
                    duration=max(0.0, uy.as_float(tr.get('m_TransitionDuration'), 0.25)), relativeDuration=not fixed,
                    exitConditionEnabled=has_exit, _exitCondition=max(0.0, uy.as_float(tr.get('m_ExitTime'), 1.0))))
            if dst is _REENTRY:
                to_entry(src, conds, label, make)
            else:
                make(dst, conds)

        # Entry: transition có điều kiện trước, default sau (Cocos chọn transition đầu tiên thoả)
        for tr in transition_bodies(body.get('m_EntryTransitions')):
            t = plain(entry, tr, f'{path}/Entry')
            if t is not None:
                reentry.append((t['to'], t['conditions']))
        default = uy.ref_id(body.get('m_DefaultState'))
        if default in motion_states:
            transitions.append(Obj(P + 'Transition', **{'from': entry}, to=motion_states[default], conditions=[]))
            reentry.append((motion_states[default], []))
        elif motion_states or subs:
            self.note('state machine không có default state', path)
        for child in _list(body.get('m_ChildStates')):
            fid = uy.ref_id(child.get('m_State')) if isinstance(child, dict) else None
            if fid not in motion_states:
                continue
            st = self.uf.body(fid)
            label = f'{path}/{st.get("m_Name")}'
            for tr in transition_bodies(st.get('m_Transitions')):
                animated(motion_states[fid], tr, label)
        has_out = set()
        for first, second in _pairs(body.get('m_StateMachineTransitions')):
            if not second:
                continue
            sub_fid = uy.ref_id(first) if isinstance(first, dict) else uy.as_int(first, None)
            if sub_fid not in subs:
                self.drop('transition ra từ sub-state machine không thuộc state machine này', path)
                continue
            bodies = transition_bodies(second)
            if bodies:
                has_out.add(sub_fid)
            for tr in bodies:
                plain(subs[sub_fid], tr, f'{path}/{subs[sub_fid]["name"]}')
        # sub-state machine ra Exit nhưng cha không có transition ra từ nó: Unity vào lại Entry của cha
        for fid, sub in subs.items():
            inner = sub['_stateMachine']
            if fid in has_out or not any(t['to'] is inner['_exitState'] for t in inner['_transitions']):
                continue
            label = f'{path}/{sub["name"]}'
            if not reentry:
                self.drop('sub-state machine ra Exit nhưng không có transition ra và state machine cha không có '
                          'default state (Cocos kẹt ở Exit)', label)
                continue
            self.note('sub-state machine ra Exit mà state machine cha không có transition ra từ nó: nối về Entry '
                      'của cha như Unity', label)
            for dst, extra in reentry:
                transitions.append(Obj(P + 'Transition', **{'from': sub}, to=dst, conditions=_clone(extra)))
        for tr in transition_bodies(body.get('m_AnyStateTransitions')):
            animated(any_, tr, f'{path}/Any')
        return sm

    def build(self):
        name = str(self.ctrl.get('m_Name') or os.path.splitext(self.label)[0])
        variables = self.variables()
        layers = []
        for i, layer in enumerate(_list(self.ctrl.get('m_AnimatorLayers'))):
            if not isinstance(layer, dict):
                continue
            lname = str(layer.get('m_Name') or f'Layer {i}')
            if uy.as_int(layer.get('m_SyncedLayerIndex'), -1) >= 0:
                self.drop('synced layer (Cocos không có)', lname)
                continue
            sm_fid = uy.ref_id(layer.get('m_StateMachine'))
            doc = self.uf.get(sm_fid)
            if doc is None or doc.class_id != CLS_SM:
                self.drop('layer không có state machine', lname)
                continue
            if uy.ref_id(layer.get('m_Mask')) or uy.ref_guid(layer.get('m_Mask')):
                self.drop('AvatarMask của layer (tạo cc.animation.AnimationMask bằng tay)', lname)
            if uy.as_bool(layer.get('m_IKPass')):
                self.note('IK pass của layer (Cocos không có)', lname)
            weight = 1.0 if not layers else uy.as_float(layer.get('m_DefaultWeight'), 0.0)
            layers.append(Obj(P + 'Layer', _stateMachine=self.state_machine(sm_fid, lname), name=lname,
                              weight=weight, mask=None, additive=uy.as_int(layer.get('m_BlendingMode'), 0) == 1,
                              _stashes={}))
        if not layers:
            raise UserError(f'{self.path}: controller không có layer nào dùng được')
        root = Obj(P + 'AnimationGraph', _name=name, _objFlags=0, _native='', _layers=layers,
                   _variables=variables)
        return name, flatten(root)


def convert_controller(path, clips=None, tally=None):
    """(tên, list JSON .animgraph) của một .controller. clips: ClipIndex (None = chỉ nối theo guid)."""
    tally = tally if tally is not None else cli.Tally()
    clips = clips or ClipIndex(path, [], tally)
    return GraphBuilder(path, clips, tally).build()


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py animgraph',
        description='Chuyển AnimatorController Unity (.controller) sang Animation Graph Cocos 3.8 (.animgraph): '
                    'parameter, layer, state, blend tree, sub-state machine, transition (điều kiện, exit time, '
                    'duration). Clip .anim nối bằng uuid ổn định của lệnh anim.',
        epilog='Ví dụ: u2c.py animgraph <Player.controller> --out <dự án Cocos>/assets/1.Animations/Gameplay '
               '--clips <dự án Cocos>/assets/1.Animations/Gameplay')
    parser.add_argument('controller', help='file .controller Unity')
    parser.add_argument('--out', required=True, help='file .animgraph hoặc thư mục đích')
    parser.add_argument('--project', help='dự án Cocos: ghi .meta, tra clip trong assets/ (mặc định đi lên từ --out)')
    parser.add_argument('--clips', action='append', default=[], metavar='THƯ_MỤC',
                        help='thư mục chứa .anim đã chuyển và model đã import (lặp được); mặc định assets/ của '
                             'dự án Cocos nếu có')
    parser.add_argument('--strict', action='store_true', help='exit 1 nếu có phần bị bỏ')
    parser.add_argument('--dry-run', action='store_true', help='chỉ chuyển và in kết quả, không ghi file')
    args = parser.parse_args(argv)

    path = cli.existing_path(args.controller, 'file .controller')
    if os.path.isdir(path) or not path.lower().endswith('.controller'):
        raise UserError(f'cần file .controller: {args.controller}')
    for d in args.clips:
        if not os.path.isdir(d):
            raise UserError(f'--clips không phải thư mục: {d}')
    tally = cli.Tally()
    db = find_project(args.out, args.project)
    scan = list(args.clips) or ([db.assets] if db is not None else [])
    if not scan:
        tally.add('ghi chú: không có --clips/--project: không kiểm được clip, clip trong model bị bỏ')
    clips = ClipIndex(path, scan, tally)
    name, data = convert_controller(path, clips, tally)
    stem = os.path.splitext(os.path.basename(path))[0]
    out = output_path(args.out, stem, '.animgraph', False)
    if db is not None:
        db.rel(out)
    action = write_asset(out, data, db, args.dry_run)
    seed = guid_index.read_meta_guid(path + '.meta')
    if not seed:
        tally.add('ghi chú: controller không có .meta: uuid theo tên file')
        seed = 'path:' + os.path.basename(path)
    uuid = write_meta(db, out, 'animation-graph', graph_uuid(seed), ['.json'], {}, tally, args.dry_run)
    if db is None:
        tally.add('ghi chú: --out không nằm trong dự án Cocos: .meta ghi cạnh file')
    n_states = sum(1 for o in data if o.get('__type__') in (P + 'Motion', P + 'SubStateMachine'))
    n_tr = sum(1 for o in data if o.get('__type__') in (P + 'Transition', P + 'AnimationTransition'))
    n_clip = sum(1 for o in data if o.get('__type__') == P + 'ClipMotion')
    print(f'{display(out, db)}  {name}: {len(data)} object, {n_states} state, {n_tr} transition, '
          f'{n_clip} clip, uuid {uuid}  [{action}]')
    sys.stdout.flush()                                   # dòng kết quả in trước tổng kết (stderr)
    tally.report()
    if n_states == 0:
        print('Lỗi: controller không có state nào.', file=sys.stderr)
        return 1
    if args.strict and any(k.startswith('bỏ:') for k in tally.counts):
        return 1
    return 0
