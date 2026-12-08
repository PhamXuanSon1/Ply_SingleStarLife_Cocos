"""Test nhóm lệnh kiểm tra phía Cocos: validate, check-scripts, check-ts, cocos-scene.

Dữ liệu: scene/prefab tổng hợp trong tests/fixtures/check; dự án Cocos và "bản cài Creator" giả sinh trong thư mục
tạm. Vài test chạy chỉ đọc trên dự án base chứa bộ tool (PlayScene, script) và tự skip khi không có.
check-ts cần node + gói typescript (U2C_TSC hoặc extensions/*/node_modules/typescript của base): thiếu thì skip.
"""
import contextlib
import glob
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from unity2cocos.core import cli
from unity2cocos.core.cli import UserError
from unity2cocos.check import _creator, _ts, check_scripts, check_ts, cocos_scene, validate
from unity2cocos.cocos import ids

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, 'fixtures', 'check')
BASE = os.path.normpath(os.path.join(HERE, '..', '..', '..', '..'))
BASE_SCENE = os.path.join(BASE, 'assets', '6.Scenes', 'PlayScene.scene')
HAS_BASE = os.path.isfile(BASE_SCENE) and os.path.isfile(os.path.join(BASE, 'package.json'))

IMG_UUID = 'a1a1a1a1-0000-4000-8000-000000000001'
SCRIPT_UUID = 'b2b2b2b2-0000-4000-8000-000000000002'
INTERNAL_UUID = 'c3c3c3c3-0000-4000-8000-000000000003'
RIG_UUID = 'f5f5f5f5-0000-4000-8000-000000000005'
VERSION = '0.0.0-test'
ENGINE_TYPES = ['cc.SceneAsset', 'cc.Scene', 'cc.Node', 'cc.Sprite', 'cc.DirectionalLight', 'cc.Camera',
                'cc.SceneGlobals', 'cc.AmbientInfo', 'cc.ShadowsInfo', 'cc.SkyboxInfo', 'cc.FogInfo',
                'cc.PostSettingsInfo', 'cc.Vec2', 'cc.Vec3', 'cc.Vec4', 'cc.Quat', 'cc.Color', 'cc.Rect',
                'cc.Prefab', 'cc.PrefabInfo', 'cc.CompPrefabInfo', 'cc.PrefabInstance', 'cc.TargetInfo']


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)


def write_json(path, data):
    write(path, json.dumps(data, indent=2))


def load_json(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def run(main_fn, argv):
    """(exit code, stdout, stderr) của một lệnh chạy qua cli.run."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.run(main_fn, argv)
    return code, out.getvalue(), err.getvalue()


def image_meta(u):
    return {'ver': '1.0.27', 'importer': 'image', 'imported': True, 'uuid': u, 'files': ['.json', '.png'],
            'subMetas': {'6c48a': {'importer': 'texture', 'uuid': u + '@6c48a', 'subMetas': {}},
                         'f9941': {'importer': 'sprite-frame', 'uuid': u + '@f9941', 'subMetas': {}}},
            'userData': {'type': 'sprite-frame'}}


def find_typescript():
    env = os.environ.get('U2C_TSC')
    if env and os.path.isdir(env):
        return env
    for cand in sorted(glob.glob(os.path.join(BASE, 'extensions', '*', 'node_modules', 'typescript'))):
        if os.path.isfile(os.path.join(cand, 'lib', 'tsc.js')):
            return cand
    return None


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='u2c-check-')
        env = {k: v for k, v in os.environ.items() if k != _creator.ENV}
        env['ProgramData'] = os.path.join(self.tmp, 'no-programdata')
        self.env = mock.patch.dict(os.environ, env, clear=True)
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make_project(self, name='proj', scenes=()):
        root = os.path.join(self.tmp, name)
        write_json(os.path.join(root, 'package.json'),
                   {'name': name, 'uuid': '11111111-2222-4333-8444-555555555555', 'creator': {'version': VERSION}})
        assets = os.path.join(root, 'assets')
        from unity2cocos.tests.test_cocos import make_png
        os.makedirs(assets, exist_ok=True)
        make_png(os.path.join(assets, 'img.png'), 4, 4)
        write_json(os.path.join(assets, 'img.png.meta'), image_meta(IMG_UUID))
        write(os.path.join(assets, 'Comp.ts'),
              "import { _decorator, Component } from 'cc';\nconst { ccclass, property } = _decorator;\n"
              "@ccclass('Payload')\nexport class Payload { value = 0; }\n"
              "@ccclass('Comp')\nexport class Comp extends Component {\n"
              "    @property(Payload) payload: Payload = null;\n}\n")
        write_json(os.path.join(assets, 'Comp.ts.meta'),
                   {'ver': '4.0.24', 'importer': 'typescript', 'imported': True, 'uuid': SCRIPT_UUID, 'files': [],
                    'subMetas': {}, 'userData': {}})
        shutil.copy(os.path.join(FIX, 'rig.prefab'), os.path.join(assets, 'rig.prefab'))
        write_json(os.path.join(assets, 'rig.prefab.meta'),
                   {'ver': '1.1.50', 'importer': 'prefab', 'imported': True, 'uuid': RIG_UUID, 'files': ['.json'],
                    'subMetas': {}, 'userData': {'syncNodeName': 'Rig'}})
        for s in scenes:
            shutil.copy(os.path.join(FIX, s), os.path.join(assets, s))
        return root

    def make_creator(self, version=VERSION):
        """Bản cài Creator giả: <gốc>/resources/app.asar + resources/resources/3d/engine/editor/assets."""
        root = os.path.join(self.tmp, 'Creator', version)
        engine = os.path.join(root, 'resources', 'resources', '3d', 'engine')
        write(os.path.join(root, 'resources', 'app.asar'), '')
        write_json(os.path.join(engine, 'package.json'), {'name': 'cocos-creator', 'version': version})
        assets = os.path.join(engine, 'editor', 'assets')
        os.makedirs(os.path.join(assets, 'effects'))
        write_json(os.path.join(assets, 'effects.meta'), {'uuid': 'e0e0e0e0-0000-4000-8000-000000000000',
                                                          'importer': 'directory'})
        write_json(os.path.join(assets, 'default_ui.meta'), {'uuid': 'e1e1e1e1-0000-4000-8000-000000000000',
                                                             'importer': 'directory'})
        write(os.path.join(assets, 'default_ui', 'sprite.png'), '')
        write_json(os.path.join(assets, 'default_ui', 'sprite.png.meta'), image_meta(INTERNAL_UUID))
        write(os.path.join(engine, 'cocos', 'names.ts'),
              '\n'.join(f"@ccclass('{t}')\nclass X{i} {{}}" for i, t in enumerate(ENGINE_TYPES)) + '\n')
        return root


# ---------------------------------------------------------------------------
class TestTsAnalysis(unittest.TestCase):
    SRC = r'''
import { _decorator, Component } from 'cc';
import type { OnlyType } from './t';
import { type AlsoType, Val } from './v';
import * as NS from './ns';
import Def, { A as AA } from './ab';
import './side';
export { Z } from './z';
const { ccclass, property } = _decorator;
const re = /a\/b[/]c/g; const s = `x ${Val.q} y`; const d = 4 / 2 / 1;
let typed: TypeAnn = null;
const top = AA.make();
function later(p: ParamT = DefVal): RetT { return Late.x; }
const arrow = (a: ArrT) => ArrowBody.y;
interface I extends IfaceBase { x: IfaceT }
type T = Alias | Other;
export type ET = ExpAlias | ExpOther;
export namespace NSX { export const k = NsInit.v; }
enum E { M = EnumInit.v, N }
@ccclass('Foo')
export class Foo extends NS.Base<Gen> implements Impl {
    static inst: StaticT = StaticInit.make();
    @property({ type: DecoType, tooltip: 'x' })
    field: FieldT = FieldInit.v;
    @property([ArrDeco])
    list: ListT[] = [];
    static { StaticBlock.run(); }
    constructor(c: CtorT = CtorDefault) { super(); }
    method(x: MT = MDef): MR { const y = InMethod.z as AsT; return y; }
    arrowField = () => ArrowField.v;
}
@ccclass
class Bar extends Component {}
export default Bar;
'''

    def test_imports_classes_and_load_time_uses(self):
        m = _ts.analyze(self.SRC, 'x.ts')
        specs = {i.spec: i for i in m.imports}
        self.assertTrue(specs['./t'].type_only)
        self.assertEqual(specs['./v'].names, [('AlsoType', 'AlsoType', True), ('Val', 'Val', False)])
        self.assertEqual(specs['./ns'].names, [('NS', '*', False)])
        self.assertEqual(specs['./ab'].names, [('Def', 'default', False), ('AA', 'A', False)])
        self.assertEqual(specs['./side'].kind, 'side-effect')
        self.assertEqual(specs['./z'].kind, 'export-from')
        self.assertEqual(m.exports, {'NSX': 'NSX', 'Foo': 'Foo', 'default': 'Bar'})
        foo, bar = m.classes
        self.assertEqual((foo.name, foo.base, foo.ccclass, foo.ccname), ('Foo', 'NS.Base', True, 'Foo'))
        self.assertEqual((bar.name, bar.base, bar.ccclass, bar.ccname), ('Bar', 'Component', True, None))
        imm = {u.name: u.why for u in m.uses if u.imm}
        for name, why in (('AA', 'top-level'), ('NS', 'extends'), ('Component', 'extends'), ('DecoType', 'decorator'),
                          ('ArrDeco', 'decorator'), ('StaticInit', 'static'), ('StaticBlock', 'static'),
                          ('EnumInit', 'top-level'), ('NsInit', 'top-level'), ('Bar', 'top-level')):
            self.assertEqual(imm.get(name), why, name)
        later = {u.name for u in m.uses if not u.imm}
        for name in ('Late', 'ArrowBody', 'FieldInit', 'CtorDefault', 'MDef', 'InMethod', 'ArrowField', 'DefVal'):
            self.assertIn(name, later)
            self.assertNotIn(name, imm)
        for name in ('OnlyType', 'TypeAnn', 'ParamT', 'RetT', 'ArrT', 'IfaceBase', 'IfaceT', 'Alias', 'ExpAlias',
                     'ExpOther', 'StaticT',
                     'FieldT', 'ListT', 'CtorT', 'MT', 'MR', 'AsT', 'Gen', 'Impl', 'M', 'N'):
            self.assertNotIn(name, imm, name)

    def test_tokenizer_regex_division_template(self):
        toks = _ts.tokenize("const r = /x\\/y/g; const d = a / b / c; const t = `a ${`b ${c}`} d`; // x\n/* y */ e")
        kinds = [(t.kind, t.value) for t in toks]
        self.assertIn(('regex', '/x\\/y/g'), kinds)
        self.assertEqual(sum(1 for k, v in kinds if k == 'punct' and v == '/'), 2)
        self.assertEqual(sum(1 for k, _v in kinds if k == 'str'), 2)       # template ngoài + template lồng
        self.assertIn(('id', 'c'), kinds)                                     # biểu thức trong ${...} vẫn là token
        self.assertEqual(toks[-1].value, 'e')
        self.assertEqual(toks[-1].line, 2)


# ---------------------------------------------------------------------------
class TestCheckScripts(TempDirCase):
    def ts_project(self, files, metas=True):
        root = os.path.join(self.tmp, 'tsproj')
        write_json(os.path.join(root, 'package.json'), {'name': 't', 'creator': {'version': VERSION}})
        for i, (rel, text) in enumerate(sorted(files.items())):
            path = os.path.join(root, 'assets', *rel.split('/'))
            write(path, text)
            if metas:
                write_json(path + '.meta', {'importer': 'typescript', 'uuid': f'{i:08x}-0000-4000-8000-000000000000'})
        return root

    HEAD = "import { _decorator, Component } from 'cc';\nconst { ccclass, property } = _decorator;\n"

    def test_method_only_cycle_is_warning(self):
        root = self.ts_project({
            'A.ts': self.HEAD + "import { b } from './B';\n@ccclass('A')\nexport class A extends Component {"
                                " start() { b.x(); } }\nexport let a: A = null;\n",
            'B.ts': self.HEAD + "import { a, A } from './A';\n@ccclass('B')\nexport class B extends Component {"
                                " t: A = null; start() { a.y(); } }\nexport let b: B = null;\n",
        })
        code, out, err = run(check_scripts.main, [root])
        self.assertEqual(code, 0, out + err)
        self.assertIn('vòng assets/A.ts -> assets/B.ts -> assets/A.ts', out)
        self.assertIn('cảnh báo', out)
        self.assertIn('dùng danh sách Component dựng sẵn', err)
        code, out, _ = run(check_scripts.main, [root, '--strict'])
        self.assertEqual(code, 1)

    def test_load_time_cycle_is_error(self):
        root = self.ts_project({
            'Base.ts': self.HEAD + "import { Child } from './Child';\n@ccclass('Base')\nexport class Base extends "
                                   "Component { make() { return new Child(); } }\n",
            'Child.ts': self.HEAD + "import { Base } from './Base';\n@ccclass('Child')\nexport class Child extends "
                                    "Base {}\n",
            'Holder.ts': self.HEAD + "import { Child } from './Child';\nimport { Base } from './Base';\n"
                                     "@ccclass('Holder')\nexport class Holder extends Component {\n"
                                     "  @property(Child) c: Child = null;\n}\n",
        })
        code, out, _ = run(check_scripts.main, [os.path.join(root, 'assets')])
        self.assertEqual(code, 1, out)
        self.assertIn('assets/Child.ts:5 dùng Base (kế thừa (extends)) từ assets/Base.ts; '
                      'hỏng khi assets/Base.ts được import trước assets/Child.ts', out)
        self.assertIn('LỖI', out)
        # Holder không nằm trong vòng: @property(Child) không phải lỗi
        self.assertNotIn('Holder.ts:', out)

    def test_unused_or_type_only_import_is_no_edge(self):
        # như PoolControl <-> PoolManager của dự án cũ: PoolControl import PoolManager nhưng không dùng (Babel bỏ)
        root = self.ts_project({
            'PoolControl.ts': self.HEAD + "import { PoolManager } from './PoolManager';\n"
                                          "import type { Hint } from './PoolManager';\n"
                                          "@ccclass\nexport default class PoolControl extends Component {\n"
                                          "  pm: PoolManager = null; hint: Hint = null;\n"
                                          "  log() { console.log(`${'x'}`); }\n}\n",
            'PoolManager.ts': self.HEAD + "import PoolControl from './PoolControl';\nexport type Hint = number;\n"
                                          "@ccclass\nexport class PoolManager extends Component {\n"
                                          "  @property(PoolControl) poolControll: PoolControl = null;\n}\n",
        })
        code, out, _ = run(check_scripts.main, [root, '--strict'])
        self.assertEqual(code, 0, out)
        self.assertIn('không có vòng import', out)
        # dùng giá trị trong template literal vẫn là dùng thật -> có vòng, và @property(PoolControl) thành lỗi
        path = os.path.join(root, 'assets', 'PoolControl.ts')
        with open(path, encoding='utf-8') as fh:
            text = fh.read().replace("`${'x'}`", '`${PoolManager.name}`')
        write(path, text)
        code, out, _ = run(check_scripts.main, [root])
        self.assertEqual(code, 1, out)
        self.assertIn('assets/PoolManager.ts:7 dùng PoolControl (tham số decorator)', out)

    def test_two_components_duplicate_name_and_meta(self):
        root = self.ts_project({
            'Two.ts': self.HEAD + "@ccclass('One')\nexport class One extends Component {}\n"
                                  "@ccclass('Other')\nexport class Other extends Component {}\n",
            'X.ts': self.HEAD + "@ccclass('Same')\nexport class X extends Component {}\n",
            'Y.ts': self.HEAD + "@ccclass('Same')\nexport class Y extends Component {}\n",
            'Data.ts': self.HEAD + "@ccclass('Data')\nexport class Data { v = 1; }\n",
        })
        os.remove(os.path.join(root, 'assets', 'Data.ts.meta'))
        code, out, _ = run(check_scripts.main, [root])
        self.assertEqual(code, 1, out)
        self.assertIn('assets/Two.ts: 2 Component @ccclass', out)
        self.assertIn('tên @ccclass "Same" trùng', out)
        self.assertIn('assets/Data.ts: thiếu .meta', out)
        self.assertIn('@ccclass("Same") khác tên class "X"', out)

    def test_indirect_component_and_bad_input(self):
        root = self.ts_project({
            'Base.ts': self.HEAD + "export class Base extends Component {}\n",
            'Two.ts': self.HEAD + "import { Base } from './Base';\n@ccclass('Two')\nexport class Two extends Base {}\n"
                                  "@ccclass('Two2')\nexport class Two2 extends Base {}\n",
        })
        code, out, _ = run(check_scripts.main, [root])
        self.assertEqual(code, 1)
        self.assertIn('assets/Two.ts: 2 Component', out)
        code, _, err = run(check_scripts.main, [os.path.join(self.tmp, 'missing')])
        self.assertEqual(code, 2)
        self.assertIn('Lỗi:', err)
        os.makedirs(os.path.join(self.tmp, 'empty'))
        code, _, err = run(check_scripts.main, [os.path.join(self.tmp, 'empty')])
        self.assertEqual(code, 2)

    @unittest.skipUnless(HAS_BASE, 'không có dự án base')
    def test_base_project_passes(self):
        code, out, err = run(check_scripts.main, [BASE])
        self.assertEqual(code, 0, out + err)
        self.assertIn('Tổng: 0 lỗi', out)


# ---------------------------------------------------------------------------
class TestValidate(TempDirCase):
    def test_good_scene_with_creator(self):
        root = self.make_project(scenes=['good.scene'])
        creator = self.make_creator()
        code, out, err = run(validate.main, [os.path.join(root, 'assets', 'good.scene'), '--creator', creator])
        self.assertEqual(code, 0, out + err)
        self.assertIn('assets/good.scene: 16 object, 3 tham chiếu asset, 1 script -> OK', out)
        self.assertIn('tìm qua --creator', out)

    def test_without_creator_internal_is_unchecked(self):
        root = self.make_project(scenes=['good.scene'])
        code, out, err = run(validate.main, [root])
        self.assertEqual(code, 0, out + err)
        self.assertIn('không kiểm được', out)
        self.assertIn(INTERNAL_UUID + '@f9941', out)
        self.assertIn('--creator', out)
        self.assertIn('kiểu engine không kiểm được', err)

    def test_creator_from_env(self):
        root = self.make_project(scenes=['good.scene'])
        creator = self.make_creator()
        with mock.patch.dict(os.environ, {_creator.ENV: os.path.join(creator, 'resources', 'app.asar')}):
            code, out, _ = run(validate.main, [root])
        self.assertEqual(code, 0)
        self.assertIn(f'tìm qua {_creator.ENV}', out)

    def test_bad_scene(self):
        root = self.make_project(scenes=['bad.scene'])
        creator = self.make_creator()
        code, out, err = run(validate.main, [os.path.join(root, 'assets', 'bad.scene'), '--creator', creator])
        self.assertEqual(code, 1, out + err)
        for text in ('__id__ 99 ngoài mảng',
                     f'cần cc.SpriteFrame nhưng {IMG_UUID} là image (assets/img.png); dùng {IMG_UUID}@f9941',
                     'sub-asset @ffff1 không có trong meta của assets/img.png (có: @6c48a, @f9941)',
                     'uuid eeeeeeee-0000-4000-8000-00000000000e (cc.AudioClip) không có trong dự án lẫn asset nội bộ',
                     '__type__ "Ghost" (1 chỗ): không có class @ccclass("Ghost")',
                     '__type__ d4d4dTUAABAAIAAAAAAAAAE (uuid d4d4d4d4-0000-4000-8000-000000000004',
                     '__type__ "cc.MeshRender"'):
            self.assertIn(text, out)
        # không có Creator: uuid lạ là "không kiểm được", kiểu engine không kiểm, các lỗi khác vẫn là lỗi
        code, out, _ = run(validate.main, [os.path.join(root, 'assets', 'bad.scene')])
        self.assertEqual(code, 1)
        self.assertIn('không kiểm được: #4', out)
        self.assertIn('không kiểm được: kiểu "Ghost" (1 chỗ)', out)
        self.assertNotIn('cc.MeshRender', out)

    def test_outside_project_with_creator(self):
        # không có dự án: uuid dự án là "không kiểm được" (không phải lỗi) dù đã có Creator; uuid nội bộ vẫn kiểm
        path = os.path.join(self.tmp, 'loose', 'good.scene')
        os.makedirs(os.path.dirname(path))
        shutil.copy(os.path.join(FIX, 'good.scene'), path)
        code, out, err = run(validate.main, [path, '--creator', self.make_creator()])
        self.assertEqual(code, 0, out + err)
        self.assertIn(f'{IMG_UUID}@f9941 (không có dự án)', out)
        self.assertNotIn(INTERNAL_UUID, out)
        self.assertIn('(không có dự án)', out)

    def test_zero_uuid_is_error_without_creator(self):
        # tool sinh scene cũ trả uuid 0 khi thiếu .meta: luôn là lỗi, kể cả khi không có Creator để tra
        root = self.make_project()
        with open(os.path.join(FIX, 'good.scene'), encoding='utf-8') as fh:
            text = fh.read().replace(IMG_UUID + '@6c48a', '00000000-0000-0000-0000-000000000000@6c48a')
        path = os.path.join(root, 'assets', 'zero.scene')
        write(path, text)
        code, out, _ = run(validate.main, [path])
        self.assertEqual(code, 1, out)
        self.assertIn('uuid toàn số 0 (00000000-0000-0000-0000-000000000000@6c48a)', out)
        # script có class id của uuid 0 (pool_setup cũ khi thiếu .ts.meta): lỗi kể cả khi không tìm thấy dự án
        data = json.loads(text)
        script = next(o for o in data if o.get('__type__') == ids.class_id(SCRIPT_UUID))
        script['__type__'] = validate.ZERO_CLASS_ID
        loose = os.path.join(self.tmp, 'loose', 'zero.scene')
        write_json(loose, data)
        code, out, _ = run(validate.main, [loose])
        self.assertEqual(code, 1, out)
        self.assertIn(f'__type__ {validate.ZERO_CLASS_ID} (1 chỗ): class id của uuid toàn số 0', out)

    def test_engine_plain_type_and_nested_file_ids(self):
        """CCPropertyOverrideInfo (class engine không có 'cc.') hợp lệ; fileId trùng giữa hai instance của cùng
        một prefab lồng là bình thường, chỉ fileId trùng của chính prefab mới bị cảnh báo."""
        root = self.make_project()
        data = json.load(open(os.path.join(FIX, 'rig.prefab'), encoding='utf-8'))
        n = len(data)
        data[1]['_children'] += [{'__id__': n}, {'__id__': n + 3}]
        for k in range(2):        # hai instance của cùng prefab, PrefabInfo cùng fileId
            base = n + 3 * k
            data += [{'__type__': 'cc.Node', '_parent': {'__id__': 1}, '_prefab': {'__id__': base + 1}, '_id': ''},
                     {'__type__': 'cc.PrefabInfo', 'root': {'__id__': base}, 'asset': {'__uuid__': RIG_UUID,
                      '__expectedType__': 'cc.Prefab'}, 'fileId': 'same-nested', 'instance': {'__id__': base + 2}},
                     {'__type__': 'cc.PrefabInstance', 'fileId': f'inst-{k}', 'propertyOverrides': [
                         {'__type__': 'CCPropertyOverrideInfo', 'propertyPath': ['_name'], 'value': f'R{k}'}]}]
        path = os.path.join(root, 'assets', 'outer.prefab')
        write_json(path, data)
        code, out, err = run(validate.main, [path])
        self.assertEqual(code, 0, out + err)
        self.assertNotIn('trùng', out)
        self.assertNotIn('CCPropertyOverrideInfo', out)

    def test_bad_prefab(self):
        root = self.make_project(scenes=['bad.prefab'])
        code, out, _ = run(validate.main, [os.path.join(root, 'assets', 'bad.prefab'), '--creator', self.make_creator()])
        self.assertEqual(code, 1)
        self.assertIn('node #2 "Child" nằm trong _children của #1 nhưng _parent khác', out)
        self.assertIn(f'cần cc.SpriteFrame nhưng {IMG_UUID}@6c48a là texture', out)
        self.assertIn('fileId "dup-file-id" trùng', out)

    def test_creator_resolution(self):
        creator = self.make_creator()
        engine = os.path.join(creator, 'resources', 'resources', '3d', 'engine')
        assets = os.path.join(engine, 'editor', 'assets')
        for start in (creator, os.path.join(creator, 'resources', 'app.asar'),
                      os.path.join(creator, 'resources', 'app.asar', 'dist', 'main.js'), engine, assets,
                      os.path.join(engine, 'cocos'), os.path.dirname(creator)):
            self.assertEqual(os.path.normcase(_creator.resolve(start)), os.path.normcase(assets), start)
        found = _creator.find(creator)
        self.assertEqual(found.version, VERSION)
        self.assertEqual(found.source, '--creator')
        with self.assertRaises(UserError):
            _creator.find(os.path.join(self.tmp, 'nope'))
        self.assertIsNone(_creator.find(None, None, VERSION))
        names = _creator.engine_class_names(engine)
        self.assertIn('cc.SceneGlobals', names)
        # vị trí Cocos Dashboard theo version của dự án
        with mock.patch.dict(os.environ, {'ProgramData': os.path.join(self.tmp, 'pd')}):
            dash = os.path.join(self.tmp, 'pd', 'cocos', 'editors', 'Creator')
            shutil.copytree(os.path.dirname(creator), dash)
            found = _creator.find(None, None, VERSION)
            self.assertEqual(found.source, 'Cocos Dashboard')

    def test_inputs(self):
        root = self.make_project(scenes=['good.scene', 'bad.prefab'])
        code, out, _ = run(validate.main, [root, '--creator', self.make_creator(), '-q'])
        self.assertEqual(code, 1)
        self.assertIn('Tổng: 3 file', out)
        code, _, err = run(validate.main, [os.path.join(self.tmp, 'missing.scene')])
        self.assertEqual(code, 2)
        self.assertIn('Lỗi: không tìm thấy', err)
        os.makedirs(os.path.join(self.tmp, 'empty'))
        code, _, err = run(validate.main, [os.path.join(self.tmp, 'empty')])
        self.assertEqual(code, 2)
        code, _, err = run(validate.main, [os.path.join(root, 'assets', 'img.png')])
        self.assertEqual(code, 2)
        with self.assertRaises(SystemExit) as cm:
            run(validate.main, ['--help'])
        self.assertEqual(cm.exception.code, 0)

    @unittest.skipUnless(HAS_BASE, 'không có dự án base')
    def test_base_scene_and_prefabs(self):
        version = json.load(open(os.path.join(BASE, 'package.json'), encoding='utf-8'))['creator']['version']
        if _creator.find(None, BASE, version) is None:
            self.skipTest('không tìm thấy Creator của dự án base')
        code, out, err = run(validate.main, [BASE_SCENE])
        self.assertEqual(code, 0, out + err)
        self.assertIn('PlayScene.scene', out)
        code, out, err = run(validate.main, [os.path.join(BASE, 'assets'), '-q'])
        # Base đã dọn đồ cũ (2026-10-28, xoá SandSimulation.prefab): mọi scene/prefab phải sạch.
        self.assertEqual(code, 0, out + err)


# ---------------------------------------------------------------------------
class TestCheckTs(TempDirCase):
    def test_helpers(self):
        text = '{\n  // comment\n  "a": "http://x", /* b */ "c": [1, 2,],\n}\n'
        self.assertEqual(json.loads(check_ts.strip_jsonc(text)), {'a': 'http://x', 'c': [1, 2]})
        self.assertEqual(check_ts.ignore_deprecations('5.9.3'), '5.0')
        self.assertEqual(check_ts.ignore_deprecations('6.0.1'), '6.0')
        self.assertIsNone(check_ts.ignore_deprecations('4.9.5'))
        groups = check_ts.parse_output('assets/a.ts(3,5): error TS2322: Type x.\n  detail\n'
                                       'error TS5023: Unknown compiler option.\n')
        self.assertEqual(groups['assets/a.ts'][0][:4], [3, 5, 'error', 'TS2322'])
        self.assertIn('detail', groups['assets/a.ts'][0][4])
        self.assertEqual(groups[''][0][3], 'TS5023')

    def make_ts_project(self):
        root = os.path.join(self.tmp, 'tsp')
        write_json(os.path.join(root, 'package.json'), {'name': 't', 'creator': {'version': VERSION}})
        write(os.path.join(root, 'tsconfig.json'),
              '{\n  /* như tsconfig của dự án Cocos */\n  "extends": "./temp/tsconfig.cocos.json",\n'
              '  "compilerOptions": { "strict": false, "ignoreDeprecations": "6.0", "lib": ["es2017", "DOM"], },\n}\n')
        write_json(os.path.join(root, 'temp', 'tsconfig.cocos.json'),
                   {'compilerOptions': {'target': 'ES2015', 'module': 'ES2015', 'strict': True,
                                        'types': ['./temp/declarations/cc'], 'experimentalDecorators': True,
                                        'isolatedModules': True, 'moduleResolution': 'node', 'noEmit': True}})
        write(os.path.join(root, 'temp', 'declarations', 'cc.d.ts'),
              "declare module 'cc' {\n  export class Component { node: any; }\n"
              "  export const _decorator: { ccclass: any; property: any };\n}\n")
        write(os.path.join(root, 'assets', 'Ok.ts'),
              "import { _decorator, Component } from 'cc';\nconst { ccclass } = _decorator;\n"
              "@ccclass('Ok')\nexport class Ok extends Component {\n"
              "  start() { document.fonts.add(new FontFace('f', 'url(x)')); let n: number = null; return n; }\n}\n")
        return root

    def test_missing_declarations_hint(self):
        root = os.path.join(self.tmp, 'nodecl')
        write_json(os.path.join(root, 'package.json'), {'name': 't'})
        write(os.path.join(root, 'assets', 'a.ts'), 'export const a = 1;\n')
        with self.assertRaises(UserError) as cm:
            check_ts.build_config(root, '5.9.3')
        self.assertIn('mở project trong Cocos Creator một lần để sinh temp/declarations', str(cm.exception))
        root = self.make_ts_project()
        cfg, notes = check_ts.build_config(root, '5.9.3')
        self.assertEqual(cfg['compilerOptions']['lib'], ['es2017', 'DOM', 'DOM.Iterable'])
        self.assertEqual(cfg['compilerOptions']['ignoreDeprecations'], '5.0')
        self.assertFalse(cfg['compilerOptions']['strict'])
        self.assertTrue(notes)

    def test_tsc_run(self):
        ts = find_typescript()
        if not ts or not shutil.which('node'):
            self.skipTest('thiếu node hoặc gói typescript')
        root = self.make_ts_project()
        code, out, err = run(check_ts.main, [root, '--tsc', ts])
        self.assertEqual(code, 0, out + err)         # có DOM.Iterable nên document.fonts.add không lỗi
        self.assertIn('OK: không có lỗi type', out)
        write(os.path.join(root, 'assets', 'sub', 'Bad.ts'), "export const x: number = 'text';\n")
        code, out, _ = run(check_ts.main, [root, '--tsc', ts])
        self.assertEqual(code, 1)
        self.assertIn('assets/sub/Bad.ts: 1 lỗi', out)
        self.assertIn('dòng 1:14 TS2322', out)
        self.assertFalse(os.path.exists(os.path.join(root, 'tsconfig.check.json')))
        code, _, err = run(check_ts.main, [root, '--tsc', os.path.join(self.tmp, 'none')])
        self.assertEqual(code, 2)

    @unittest.skipUnless(HAS_BASE, 'không có dự án base')
    def test_base_passes(self):
        if not os.path.isfile(os.path.join(BASE, 'temp', 'declarations', 'cc.d.ts')):
            self.skipTest('dự án base chưa có temp/declarations')
        if not find_typescript() or not shutil.which('node'):
            self.skipTest('thiếu node hoặc gói typescript')
        code, out, err = run(check_ts.main, [BASE])
        self.assertEqual(code, 0, out + err)


# ---------------------------------------------------------------------------
class TestCocosScene(TempDirCase):
    def test_good_scene_has_no_warnings(self):
        code, out, err = run(cocos_scene.main, [os.path.join(FIX, 'good.scene'), '--strict'])
        self.assertEqual(code, 0, out + err)
        self.assertIn('Tổng: 1 scene, 0 cảnh báo', out)
        self.assertIn('illuminance LDR 3 (= 115200 lux)  HDR 115200', out)
        self.assertIn('LDR: skyColor (0.16, 0.16, 0.16) w 1  skyIllum 1  groundAlbedo (0.09, 0.09, 0.09)', out)
        self.assertIn('hướng chiếu (world) (0, -0.7071, -0.7071)', out)
        self.assertIn('Camera [bật]: PERSPECTIVE fov 45 (VERTICAL) near 0.3 far 1000; clear SOLID_COLOR', out)

    def test_lights_warnings(self):
        code, out, err = run(cocos_scene.main, [os.path.join(FIX, 'lights.scene')])
        self.assertEqual(code, 0, out + err)
        for text in ('§5.2: HDR đang bật', '§5.2: 2 DirectionalLight cùng bật', 'đèn bật sau cùng thắng (Sun)',
                     '§5.6: Directional Light: Use Color Temperature',
                     '§5.6: fog EXP cần fogStart 0 và fogAtten 4 (đang start 0.5, atten 5)',
                     'Fog: BẬT, type EXP, màu (128, 128, 128, 255), density 0.02, start 0.5, end 300, atten 5',
                     '§5.6: Shadows (ShadowMap) bật nhưng không DirectionalLight nào bật Shadow Enabled',
                     '§5.6: Shadows (ShadowMap) bật nhưng không MeshRenderer nào Cast Shadows',
                     '§5.3: World/WCam (priority 1, clear SOLID_COLOR) vẽ sau PortCam (priority 0)',
                     '§5.3: PortCam: camera PERSPECTIVE có near 0',
                     '§5.2/§5.3: camera World/WCam của base vẫn bật cạnh camera port (PortCam)',
                     '§5.2: còn giá trị LDR mặc định của base (skyIllum 2.0833)'):
            self.assertIn(text, out)
        code, _, _ = run(cocos_scene.main, [os.path.join(FIX, 'lights.scene'), '--strict'])
        self.assertEqual(code, 1)

    def test_point_light_fields(self):
        # SphereLight mang field của DirectionalLight (lỗi emit_scene cũ) -> cảnh báo; đủ field -> không cảnh báo
        data = json.load(open(os.path.join(FIX, 'good.scene'), encoding='utf-8'))
        n = len(data)
        data[1]['_children'].append({'__id__': n})
        data += [{'__type__': 'cc.Node', '_name': 'Lamp', '_parent': {'__id__': 1}, '_children': [], '_active': True,
                  '_components': [{'__id__': n + 1}], '_prefab': None, '_id': 'n-lamp'},
                 {'__type__': 'cc.SphereLight', 'node': {'__id__': n}, '_enabled': True,
                  '_color': {'__type__': 'cc.Color', 'r': 255, 'g': 200, 'b': 100, 'a': 255},
                  '_illuminanceLDR': 1.6927083333333335, '_illuminanceHDR': 65000, '_size': 0.15}]
        path = os.path.join(self.tmp, 'lamp.scene')
        write_json(path, data)
        code, out, _ = run(cocos_scene.main, [path])
        self.assertEqual(code, 0, out)
        self.assertIn('§5.6: Lamp: SphereLight thiếu _luminanceLDR, _luminanceHDR, _range; có _illuminanceLDR, '
                      '_illuminanceHDR của DirectionalLight', out)
        lamp = data[n + 1]
        for k in ('_illuminanceLDR', '_illuminanceHDR'):
            del lamp[k]
        lamp.update({'_luminanceLDR': 0.5, '_luminanceHDR': 1700, '_range': 4})
        write_json(path, data)
        code, out, _ = run(cocos_scene.main, [path, '--strict'])
        self.assertEqual(code, 0, out)
        self.assertIn('luminance LDR 0.5  HDR 1700  range 4  size 0.15', out)

    def test_nested_prefab_light(self):
        root = self.make_project(scenes=['nested.scene'])
        scene = os.path.join(root, 'assets', 'nested.scene')
        code, out, _ = run(cocos_scene.main, [scene])
        self.assertEqual(code, 0)
        self.assertIn('2 DirectionalLight cùng bật (Light, Rig/Sun2 (trong prefab assets/rig.prefab))', out)
        # override _enabled = false trên component đèn trong prefab -> chỉ còn một đèn. Override đúng kiểu engine
        # đăng ký (CCPropertyOverrideInfo + cc.TargetInfo, prefab-info.ts): validate cũng phải nhận file này
        data = load_json(scene)
        data[6]['propertyOverrides'] = [{'__id__': len(data)}]
        data.append({'__type__': 'CCPropertyOverrideInfo', 'targetInfo': {'__id__': len(data) + 1},
                     'propertyPath': ['_enabled'], 'value': False})
        data.append({'__type__': 'cc.TargetInfo', 'localID': ['rig-sun-light']})
        write_json(scene, data)
        code, out, err = run(validate.main, [scene, '--creator', self.make_creator()])
        self.assertEqual(code, 0, out + err)
        code, out, _ = run(cocos_scene.main, [scene])
        self.assertNotIn('cùng bật', out)
        self.assertIn('Rig/Sun2 (trong prefab assets/rig.prefab) [tắt (component)]', out)
        code, out, err = run(cocos_scene.main, [scene, '--no-nested'])
        self.assertIn('nested prefab không mở (--no-nested)', err)

    def test_bad_input(self):
        code, _, err = run(cocos_scene.main, [os.path.join(FIX, 'rig.prefab')])
        self.assertEqual(code, 2)
        code, _, err = run(cocos_scene.main, [os.path.join(self.tmp, 'none.scene')])
        self.assertEqual(code, 2)
        with self.assertRaises(SystemExit) as cm:
            run(cocos_scene.main, ['--help'])
        self.assertEqual(cm.exception.code, 0)

    @unittest.skipUnless(HAS_BASE, 'không có dự án base')
    def test_base_values_match_file(self):
        data = json.load(open(BASE_SCENE, encoding='utf-8'))
        light = next(o for o in data if o.get('__type__') == 'cc.DirectionalLight')
        amb = next(o for o in data if o.get('__type__') == 'cc.AmbientInfo')
        sky = next(o for o in data if o.get('__type__') == 'cc.SkyboxInfo')
        code, out, err = run(cocos_scene.main, [BASE_SCENE])
        self.assertEqual(code, 0, out + err)
        self.assertIn(f'illuminance LDR {cocos_scene.num(light["_illuminanceLDR"])} ', out)
        self.assertIn(f'skyIllum {cocos_scene.num(amb["_skyIllumLDR"])} ', out)
        self.assertIn('HDR: BẬT' if sky['_useHDR'] else 'HDR: tắt', out)


# ---------------------------------------------------------------------------
# Hồi quy của đợt review "check" (CHK-1..19): dữ liệu tổng hợp, không dùng asset game thật.
MODEL_UUID = 'f6f6f6f6-0000-4000-8000-000000000006'
JS_UUID = 'd1d1d1d1-0000-4000-8000-000000000001'


def quat_y(deg):
    import math
    h = math.radians(deg) / 2
    return {'__type__': 'cc.Quat', 'x': 0, 'y': math.sin(h), 'z': 0, 'w': math.cos(h)}


class TestSceneTreeRobust(TempDirCase):
    """cc_scene.check_tree / validate với tham chiếu hỏng, cây có vòng, node tách khỏi cây."""

    def good(self):
        return load_json(os.path.join(FIX, 'good.scene'))

    def save(self, name, data, root=None):
        path = os.path.join(root or self.tmp, name)
        write_json(path, data)
        return path

    def test_bad_ref_lists_reported_not_crash(self):
        """CHK-1: null / không phải mảng trong _children, _components -> lỗi từng mục, file sau vẫn được kiểm."""
        from unity2cocos.cocos import cc_scene
        root = self.make_project(scenes=['good.scene'])
        assets = os.path.join(root, 'assets')
        d1 = self.good()
        d1[1]['_children'].append(None)
        d2 = self.good()
        d2[2]['_components'].append('x')
        d3 = self.good()
        d3[2]['_children'] = {'__id__': 3}
        paths = [self.save(n, d, assets) for n, d in (('a_null.scene', d1), ('b_comp.scene', d2), ('c_dict.scene', d3))]
        code, out, err = run(validate.main, paths + [os.path.join(assets, 'good.scene')])
        self.assertEqual(code, 1, out + err)
        self.assertNotIn('Traceback', err)
        self.assertIn('#1 cc.Scene "good"._children[3]: không phải tham chiếu __id__ (None)', out)
        self.assertIn('#2 node "Root"._components[2]: không phải tham chiếu __id__ (\'x\')', out)
        self.assertIn('#2 node "Root"._children: không phải mảng (dict)', out)
        self.assertIn('assets/good.scene: 16 object', out)
        self.assertIn('Tổng: 4 file', out)
        # API: children() báo UserError rõ ràng thay vì TypeError; check_tree trả loại 'bad-ref'
        scene = cc_scene.Scene(d1, path='a_null.scene')
        with self.assertRaises(UserError) as cm:
            scene.children(1)
        self.assertIn('_children[3]', str(cm.exception))
        self.assertEqual({k for k, _p in scene.check_tree(with_kind=True)}, {'bad-ref'})
        # prefab cũng vậy
        prefab = load_json(os.path.join(FIX, 'rig.prefab'))
        prefab[1]['_children'].append(None)
        code, out, err = run(validate.main, [self.save('bad.prefab', prefab, assets)])
        self.assertEqual(code, 1, out + err)
        self.assertIn('#1 node "Rig"._children[1]: không phải tham chiếu __id__ (None)', out)

    def test_scene_child_parent_detached_and_labels(self):
        """CHK-12, CHK-13, CHK-19."""
        root = self.make_project()
        assets = os.path.join(root, 'assets')
        # CHK-12: con trực tiếp của cc.Scene có _parent null
        d = self.good()
        d[6]['_parent'] = None
        code, out, _ = run(validate.main, [self.save('scene_child.scene', d, assets)])
        self.assertEqual(code, 1, out)
        self.assertIn('node #6 "Light" nằm trong _children của #1 nhưng _parent khác', out)
        # CHK-13a: node tách khỏi cây nhưng còn được tham chiếu (vd field của script) -> lỗi
        d = self.good()
        d[1]['_children'] = [{'__id__': 2}, {'__id__': 8}]
        d[6]['_parent'] = None
        d[4]['target'] = {'__id__': 6}
        code, out, _ = run(validate.main, [self.save('detached_ref.scene', d, assets)])
        self.assertEqual(code, 1, out)
        self.assertIn('LỖI: node #6 "Light" tách khỏi cây', out)
        # CHK-13b: không ai tham chiếu -> lỗi cho node, component của nó chỉ là cảnh báo "không tới được"
        d = self.good()
        d[1]['_children'] = [{'__id__': 6}, {'__id__': 8}]
        d[2]['_parent'] = None
        code, out, _ = run(validate.main, [self.save('lost.scene', d, assets)])
        self.assertEqual(code, 1, out)
        self.assertIn('LỖI: node #2 "Root" tách khỏi cây', out)
        self.assertIn('cảnh báo: object #3 (cc.Sprite) không tới được từ gốc', out)
        self.assertNotIn('object #2 (cc.Node) không tới được', out)
        # node rỗng (không component, không con) không ai trỏ tới: chỉ là rác -> cảnh báo, không phải lỗi
        d = self.good()
        d.append({'__type__': 'cc.Node', '_name': 'Junk', '_parent': None, '_children': [], '_components': []})
        code, out, _ = run(validate.main, [self.save('junk.scene', d, assets)])
        self.assertEqual(code, 0, out)
        self.assertIn('cảnh báo: object #16 (cc.Node) không tới được từ gốc', out)
        # node editor cố ý ghi ngoài cây (con gắn thêm vào nested prefab, node giữ chỗ của TargetOverrideInfo):
        # không phải lỗi
        d = self.good()
        n = len(d)
        d += [{'__type__': 'cc.Node', '_name': 'Mounted', '_parent': None, '_children': [], '_components': [],
               '__editorExtras__': {'mountedRoot': {'__id__': 2}}, '_id': 'mounted'},
              {'__type__': 'cc.MountedChildrenInfo', 'targetInfo': None, 'nodes': [{'__id__': n}]},
              {'__type__': 'cc.Node', '__editorExtras__': {}}]
        d[4]['extra'] = [{'__id__': n + 1}, {'__id__': n + 2}]
        code, out, _ = run(validate.main, [self.save('mounted.scene', d, assets)])
        self.assertNotIn('tách khỏi cây', out)
        # CHK-19: thông báo về cc.Scene ghi tên scene, không phải node ""
        d = self.good()
        d[1]['_globals'] = {'__id__': 99999}
        code, out, _ = run(validate.main, [self.save('globals.scene', d, assets)])
        self.assertIn('cc.Scene "good"._globals -> __id__ 99999 ngoài mảng', out)
        self.assertNotIn('node ""', out)

    def test_javascript_component_and_unreadable_script(self):
        """CHK-14: component .js (importer javascript) không phải "Script missing"; CHK-10: .ts không phải UTF-8
        không làm dừng validate."""
        root = self.make_project(scenes=['good.scene'])
        assets = os.path.join(root, 'assets')
        write(os.path.join(assets, 'Mover.js'), "cc.Class({ extends: cc.Component });\n")
        write_json(os.path.join(assets, 'Mover.js.meta'),
                   {'ver': '4.0.24', 'importer': 'javascript', 'imported': True, 'uuid': JS_UUID, 'files': ['.js'],
                    'subMetas': {}, 'userData': {}})
        with open(os.path.join(assets, 'Latin1.ts'), 'wb') as fh:
            fh.write(b'// caf\xe9\nexport const x = 1;\n')
        d = load_json(os.path.join(assets, 'good.scene'))
        d[4]['__type__'] = ids.class_id(JS_UUID)
        path = os.path.join(assets, 'js.scene')
        write_json(path, d)
        code, out, err = run(validate.main, [path, os.path.join(assets, 'good.scene')])
        self.assertEqual(code, 0, out + err)
        self.assertNotIn('Script missing', out)
        self.assertIn('2 script)', out)
        self.assertIn('script JavaScript: không phân tích @ccclass', err)
        self.assertIn('script không đọc được (bỏ qua khi phân tích): 1 (vd: assets/Latin1.ts: không phải UTF-8', err)
        # uuid script thật sự không có .meta vẫn là lỗi
        d[4]['__type__'] = ids.class_id('d9d9d9d9-0000-4000-8000-000000000009')
        write_json(path, d)
        code, out, _ = run(validate.main, [path])
        self.assertEqual(code, 1)
        self.assertIn('Script missing', out)


class TestCheckRobust(TempDirCase):
    def test_iife_top_level_is_load_time(self):
        """CHK-16: hàm bọc ngoặc gọi ngay ở top-level chạy lúc nạp module."""
        def uses(src):
            return [(u.why, u.imm) for u in _ts.analyze("import { X } from './X';\n" + src).uses if u.name == 'X']
        for src in ('(() => { X.init(); })();\n', '(function () { X.init(); })();\n',
                    '(function () { X.init(); }());\n', '(async () => { X.init(); })();\n', '(() => X.init())();\n',
                    'const v = (() => { return X.a; })();\n', '(() => { (() => { X.a(); })(); })();\n'):
            self.assertEqual(uses(src), [('top-level', True)], src)
        for src in ('(() => { const f = () => X.a; })();\n', 'foo(function () { X.init(); })(1);\n',
                    'foo(() => { X.init(); });\n', 'class A { m() { (() => { X.a(); })(); } }\n',
                    'const f = () => { X.init(); };\n'):
            self.assertEqual(uses(src), [('deferred', False)], src)

    def test_check_scripts_unreadable_ts_and_broken_meta(self):
        """CHK-10, CHK-11: lỗi của từng file, lệnh vẫn chạy hết các mục và in dòng Tổng."""
        root = os.path.join(self.tmp, 'cs')
        write_json(os.path.join(root, 'package.json'), {'name': 'cs'})
        write(os.path.join(root, 'assets', 'A.ts'),
              "import { _decorator, Component } from 'cc';\nconst { ccclass } = _decorator;\n"
              "@ccclass('A')\nexport class A extends Component {}\n")
        write(os.path.join(root, 'assets', 'A.ts.meta'), '{ broken')
        with open(os.path.join(root, 'assets', 'Latin1.ts'), 'wb') as fh:
            fh.write(b'// caf\xe9\nexport const x = 1;\n')
        code, out, err = run(check_scripts.main, [root])
        self.assertEqual(code, 1, out + err)
        self.assertIn('LỖI      assets/Latin1.ts: không phải UTF-8', out)
        self.assertIn('LỖI      assets/A.ts.meta: JSON hỏng', out)
        self.assertIn('Tổng: 2 lỗi', out)
        self.assertNotIn('Lỗi:', err)

    def test_check_ts_paths_and_brackets(self):
        """CHK-8, CHK-9: thư mục có '[...]' không bị đọc như glob; baseUrl/paths tương đối tính theo dự án."""
        root = os.path.join(self.tmp, 'game [v2]')
        write_json(os.path.join(root, 'package.json'), {'name': 't'})
        write(os.path.join(root, 'tsconfig.json'),
              '{ "compilerOptions": { "baseUrl": ".", "paths": { "@s/*": ["assets/lib/*"] }, '
              '"rootDirs": ["assets", "gen"] } }\n')
        write_json(os.path.join(root, 'temp', 'tsconfig.cocos.json'),
                   {'compilerOptions': {'target': 'ES2015', 'module': 'ES2015', 'experimentalDecorators': True,
                                        'moduleResolution': 'node', 'noEmit': True}})
        write(os.path.join(root, 'temp', 'declarations', 'cc.d.ts'),
              "declare module 'cc' {\n  export class Component { node: any; }\n}\n")
        write(os.path.join(root, 'assets', 'lib', 'Util.ts'), 'export const k = 1;\n')
        write(os.path.join(root, 'assets', 'Use.ts'), "import { k } from '@s/Util';\nexport const v: number = k;\n")
        cfg, _notes = check_ts.build_config(root, '5.9.3')
        opts = cfg['compilerOptions']
        fwd = root.replace('\\', '/')
        self.assertEqual(os.path.normcase(opts['baseUrl']), os.path.normcase(fwd))
        self.assertEqual(opts['paths'], {'@s/*': ['assets/lib/*']})          # theo baseUrl (đã tuyệt đối)
        self.assertEqual([os.path.normcase(x) for x in opts['rootDirs']],
                         [os.path.normcase(fwd + '/assets'), os.path.normcase(fwd + '/gen')])
        self.assertEqual(len(cfg['files']), 1)                                 # glob trong thư mục có [v2]
        # không có baseUrl: từng đường dẫn trong paths đổi sang tuyệt đối
        opts = check_ts.rebase_paths({'paths': {'@s/*': ['./assets/lib/*']}}, root)
        self.assertEqual(os.path.normcase(opts['paths']['@s/*'][0]), os.path.normcase(fwd + '/assets/lib/*'))
        ts = find_typescript()
        if not ts or not shutil.which('node'):
            self.skipTest('thiếu node hoặc gói typescript')
        code, out, err = run(check_ts.main, [root, '--tsc', ts])
        self.assertEqual(code, 0, out + err)
        self.assertIn('OK: không có lỗi type', out)

    def test_check_ts_tsc_not_runnable(self):
        """CHK-7, CHK-17: --tsc trỏ file không chạy được -> 'Lỗi: không chạy được tsc', exit 2 (không traceback,
        không exit 0 im lặng)."""
        root = os.path.join(self.tmp, 'p')
        write_json(os.path.join(root, 'package.json'), {'name': 't'})
        write(os.path.join(root, 'assets', 'a.ts'), 'export const a = 1;\n')
        for name in ('fake_tsc.exe', 'fake_tsc.py'):
            fake = os.path.join(self.tmp, name)
            write(fake, 'notatsc\n')
            code, out, err = run(check_ts.main, [root, '--tsc', fake])
            self.assertEqual(code, 2, out + err)
            self.assertIn('Lỗi: không chạy được tsc', err)

    def test_cli_einval_of_subprocess_not_swallowed(self):
        """CHK-7: OSError EINVAL của lệnh con (WinError 216) không bị coi là 'stdout đã đóng'."""
        import errno

        def main(_argv):
            raise OSError(errno.EINVAL, 'not a valid application', None, 216)
        with self.assertRaises(OSError):
            run(main, [])


class TestCocosSceneRobust(TempDirCase):
    def good(self):
        return load_json(os.path.join(FIX, 'good.scene'))

    def test_broken_scenes_reported_per_file(self):
        """CHK-2, CHK-3: vòng _children không treo; tham chiếu hỏng / số sai dạng báo lỗi cho file đó rồi đọc tiếp."""
        folder = os.path.join(self.tmp, 'scenes')
        cases = {}
        d = self.good()
        d[2]['_children'] = [{'__id__': 2}]
        cases['self_child'] = d
        d = self.good()
        d[2]['_children'] = [{'__id__': 6}]           # Light nằm dưới cả Scene và Root
        cases['two_parents'] = d
        d = self.good()
        d[1]['_children'].append(None)
        cases['children_null'] = d
        d = self.good()
        d[10]['postSettings'] = {'__id__': 99}
        cases['dangling_globals'] = d
        for name, data in cases.items():
            write_json(os.path.join(folder, name + '.scene'), data)
        d = self.good()
        d[9]['_priority'] = 'high'
        d[6]['_lrot'] = {'__type__': 'cc.Quat', 'x': None, 'y': None, 'z': None, 'w': None}
        d[9]['_clearFlags'] = [7]
        write_json(os.path.join(folder, 'z_odd_values.scene'), d)
        shutil.copy(os.path.join(FIX, 'good.scene'), os.path.join(folder, 'zz_good.scene'))
        code, out, err = run(cocos_scene.main, [folder])
        self.assertEqual(code, 2, out + err)
        self.assertNotIn('Traceback', err)
        self.assertIn('self_child.scene: node #2 "Root" gặp lại khi duyệt cây', err)
        self.assertIn('two_parents.scene: node #6 "Light" gặp lại khi duyệt cây', err)
        self.assertIn('children_null.scene: scene hỏng cấu trúc: #1 cc.Scene "good"._children[3]', err)
        self.assertIn('dangling_globals.scene: scene hỏng cấu trúc: cc.SceneGlobals#10.postSettings -> __id__ 99 '
                      'ngoài mảng', err)
        # giá trị sai dạng không làm hỏng cả file: priority chuỗi, quaternion null, clear flags mảng
        self.assertIn('z_odd_values.scene', out)
        self.assertIn('priority high', out)
        self.assertIn('_lrot có thành phần không phải số', err)
        self.assertIn('zz_good.scene', out)
        self.assertIn('Tổng: 2 scene, 0 cảnh báo, 4 file lỗi', out)
        # một file: UserError -> exit 2
        code, _, err = run(cocos_scene.main, [os.path.join(folder, 'self_child.scene')])
        self.assertEqual(code, 2)
        self.assertIn('Lỗi:', err)

    def test_hdr_engine_defaults_and_tone_mapping_text(self):
        """CHK-4: thiếu _useHDR / _toneMappingType / _globals -> mặc định engine (HDR bật, ACES).
        CHK-15: HDR bật + LINEAR không nhắc ACES."""
        d = self.good()
        del d[13]['_useHDR']
        del d[15]['_toneMappingType']
        path = os.path.join(self.tmp, 'nokey.scene')
        write_json(path, d)
        code, out, _ = run(cocos_scene.main, [path])
        self.assertEqual(code, 0, out)
        self.assertIn('HDR: BẬT (_useHDR không ghi trong scene: mặc định engine) -> giá trị HDR có hiệu lực; tone '
                      'mapping DEFAULT (ACES) (mặc định engine)', out)
        self.assertIn('§5.2: HDR đang bật (Use HDR không ghi trong scene, engine mặc định bật) -> ACES tone-map', out)
        d = self.good()
        del d[1]['_globals']
        write_json(path, d)
        code, out, _ = run(cocos_scene.main, [path])
        self.assertIn('HDR: BẬT (_useHDR không ghi trong scene: mặc định engine)', out)
        self.assertIn('§5.2: scene không có _globals', out)
        d = self.good()
        d[13]['_useHDR'] = True                                          # tone mapping LINEAR trong good.scene
        write_json(path, d)
        code, out, _ = run(cocos_scene.main, [path])
        self.assertIn('tone mapping LINEAR', out)
        self.assertIn('§5.2: HDR đang bật (tone mapping LINEAR: không có ACES)', out)
        self.assertNotIn('ACES tone-map', out)

    def nested_project(self):
        root = self.make_project(scenes=['nested.scene'])
        assets = os.path.join(root, 'assets')
        with open(os.path.join(assets, 'model.fbx'), 'wb') as fh:
            fh.write(b'Kaydara FBX Binary  \x00\x1a\x00\x91\xff\xfe')
        write_json(os.path.join(assets, 'model.fbx.meta'),
                   {'ver': '2.3.12', 'importer': 'fbx', 'imported': True, 'uuid': MODEL_UUID, 'files': [],
                    'subMetas': {'fc879': {'importer': 'gltf-scene', 'uuid': MODEL_UUID + '@fc879', 'subMetas': {}}},
                    'userData': {}})
        return root, os.path.join(assets, 'nested.scene')

    def test_nested_model_prefab_is_counted_not_misread(self):
        """CHK-5: nested prefab là model (importer gltf-scene) không bị đọc như JSON."""
        root, scene = self.nested_project()
        d = load_json(scene)
        d[5]['asset']['__uuid__'] = MODEL_UUID + '@fc879'
        d[6]['propertyOverrides'] = [{'__id__': len(d)}]
        d += [{'__type__': 'CCPropertyOverrideInfo', 'targetInfo': {'__id__': len(d) + 1},
               'propertyPath': ['_shadowCastingMode'], 'value': 1},
              {'__type__': 'cc.TargetInfo', 'localID': ['model-mesh']}]
        write_json(scene, d)
        code, out, err = run(cocos_scene.main, [scene])
        self.assertEqual(code, 0, out + err)
        self.assertNotIn('UTF-8', err)
        self.assertNotIn('không đọc được: ', err.split('nested prefab là model')[0])
        self.assertIn('nested prefab là model (fbx/glb/gltf)', err)
        self.assertIn('Nested prefab: 1: 1 là model fbx/glb (không đọc được bên trong)', out)
        self.assertNotIn('đã liệt kê', out)
        self.assertIn('1 nested model fbx/glb (MeshRenderer bên trong không đọc được, không tính ở trên; 1 có override '
                      'Cast Shadows)', out)

    def test_nested_light_world_direction(self):
        """CHK-6: hướng chiếu của đèn trong nested prefab tính cả cha xoay trong scene và override _lrot của gốc."""
        root, scene = self.nested_project()
        d = load_json(scene)
        n = len(d)
        d.append({'__type__': 'cc.Node', '_name': 'Holder', '_objFlags': 0, '_parent': {'__id__': 1},
                  '_children': [{'__id__': 4}], '_active': True, '_components': [], '_prefab': None,
                  '_lrot': quat_y(90), '_layer': 1073741824, '_id': 'holder'})
        d[1]['_children'] = [{'__id__': 2}, {'__id__': n}]
        d[4]['_parent'] = {'__id__': n}
        d[6]['propertyOverrides'] = [{'__id__': n + 1}]
        d += [{'__type__': 'CCPropertyOverrideInfo', 'targetInfo': {'__id__': n + 2}, 'propertyPath': ['_lrot'],
               'value': quat_y(90)},
              {'__type__': 'cc.TargetInfo', 'localID': ['rig-root']}]
        write_json(scene, d)
        creator = self.make_creator()
        code, out, err = run(validate.main, [scene, '--creator', creator])
        self.assertEqual(code, 0, out + err)
        code, out, err = run(cocos_scene.main, [scene])
        self.assertEqual(code, 0, out + err)
        self.assertIn('Đèn chính: Holder/Rig/Sun2 (trong prefab assets/rig.prefab) [bật]', out)
        self.assertIn('hướng chiếu (world) (0, -0.866, 0.5)', out)
        # kiểu override sai (cc.PropertyOverrideInfo không phải class engine): validate báo lỗi
        d[n + 1]['__type__'] = 'cc.PropertyOverrideInfo'
        write_json(scene, d)
        code, out, _ = run(validate.main, [scene, '--creator', creator])
        self.assertEqual(code, 1, out)
        self.assertIn('__type__ "cc.PropertyOverrideInfo"', out)


class TestHelp(unittest.TestCase):
    def test_help_exits_zero(self):
        for mod in (validate, check_scripts, check_ts, cocos_scene):
            with self.assertRaises(SystemExit) as cm:
                run(mod.main, ['--help'])
            self.assertEqual(cm.exception.code, 0, mod.__name__)


if __name__ == '__main__':
    unittest.main()
