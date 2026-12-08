"""Test extension Creator (tools/unity-port/extension): cú pháp JS, package.json và hành vi main.js.

main.js chạy trong Editor giả (tests/fixtures/extension/mock_editor.js) bằng node; không có node thì skip.
Không mở Creator và không chạy lệnh u2c thật: Python được dò bằng spawn giả, còn test chạy tiến trình
thật dùng một u2c.py giả trong dự án tạm (chỉ in lại tham số).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
EXT = os.path.normpath(os.path.join(HERE, '..', '..', 'extension'))
MAIN_JS = os.path.join(EXT, 'main.js')
PACKAGE_JSON = os.path.join(EXT, 'package.json')
MOCK = os.path.join(HERE, 'fixtures', 'extension', 'mock_editor.js')
NODE = shutil.which('node')

PY_OK = {'python': {'code': 0, 'out': 'Python 3.12.1'}}

FAKE_U2C = '''import json, os, sys
print('ARGV ' + json.dumps(sys.argv[1:]), flush=True)
print('CWD ' + os.getcwd(), flush=True)
print('Cảnh báo: thử cảnh báo', flush=True)
print('Lỗi: thử lỗi', file=sys.stderr, flush=True)
sys.exit(int(os.environ.get('FAKE_EXIT', '0')))
'''


def norm(p):
    return os.path.normcase(os.path.normpath(p))


def js_files():
    files = []
    for root in (EXT, os.path.dirname(MOCK)):
        for dirpath, _dirs, names in os.walk(root):
            files += [os.path.join(dirpath, n) for n in names if n.endswith('.js')]
    return sorted(files)


@unittest.skipUnless(NODE, 'không có node')
class ExtensionSyntaxTest(unittest.TestCase):
    def test_node_check_every_js(self):
        files = js_files()
        self.assertGreaterEqual(len(files), 2)
        for path in files:
            proc = subprocess.run([NODE, '--check', path], capture_output=True, timeout=60)
            self.assertEqual(proc.returncode, 0, f'{path}: {proc.stderr.decode("utf-8", "replace")}')


class PackageJsonTest(unittest.TestCase):
    def test_manifest(self):
        with open(PACKAGE_JSON, encoding='utf-8') as f:
            pkg = json.load(f)
        self.assertEqual(pkg['package_version'], 2)
        self.assertEqual(pkg['name'], 'unity-port')
        self.assertTrue(os.path.isfile(os.path.join(EXT, pkg['main'])))
        self.assertNotIn('dependencies', pkg)          # không cần npm install
        menu = pkg['contributions']['menu']
        messages = pkg['contributions']['messages']
        self.assertGreaterEqual(len(menu), 7)
        for item in menu:
            self.assertEqual(item['path'], 'Unity Port')
            self.assertIn(item['message'], messages)
        labels = ' '.join(item['label'] for item in menu)
        for word in ('validate', 'cocos-scene', 'check-scripts', 'check-ts', 'asset-db', 'Kiểm tra'):
            self.assertIn(word, labels)

    def test_no_game_specific_defaults(self):
        with open(MAIN_JS, encoding='utf-8') as f:
            src = f.read()
        for bad in ('Level_10', 'port.json', "'-m', 'unity2cocos'", 'D:\\\\', 'C:\\\\', '/Users/'):
            self.assertNotIn(bad, src)


@unittest.skipUnless(NODE, 'không có node')
class ExtensionMainTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix='u2c-ext-')
        self.tmp = self._tmp.name
        self.project = os.path.join(self.tmp, 'Game Project')
        self.scene_main = self._touch('assets', '6.Scenes', 'Main.scene')
        self.scene_l2 = self._touch('assets', 'Levels', 'L2.scene')
        self.prefab = self._touch('assets', '5.Prefabs', 'Thing.prefab')
        self._touch('assets', '.hidden', 'Skip.scene')
        self._touch('library', 'Other.scene')
        self.u2c = self._touch('tools', 'unity-port', 'u2c.py', text=FAKE_U2C)
        self.app = os.path.join(self.tmp, 'Creator', 'resources', 'app.asar')
        self._n = 0

    def tearDown(self):
        self._tmp.cleanup()

    def _touch(self, *parts, text='[]'):
        path = os.path.join(self.project, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        return path

    def harness(self, calls, env=None, replies=None, spawn='default', parallel=False, platform='win32',
                list_methods=False, node_env=None, deps=None):
        if spawn == 'default':
            spawn = {'probes': PY_OK, 'runs': []}
        cfg = {
            'main': MAIN_JS, 'project': self.project, 'appPath': self.app, 'env': env or {},
            'replies': replies or {}, 'spawn': spawn, 'platform': platform if spawn else None,
            'calls': calls, 'parallel': parallel, 'listMethods': list_methods, 'deps': deps or {},
        }
        self._n += 1
        cfg_path = os.path.join(self.tmp, f'cfg-{self._n}.json')
        with open(cfg_path, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, ensure_ascii=False)
        environ = {k: v for k, v in os.environ.items() if not k.startswith(('U2C_', 'FAKE_'))}
        environ.update(node_env or {})
        proc = subprocess.run([NODE, MOCK, cfg_path], capture_output=True, timeout=120, env=environ)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode('utf-8', 'replace'))
        return json.loads(proc.stdout.decode('utf-8'))

    def runs_of(self, out):
        """Lần chạy u2c (bỏ lần dò --version và taskkill)."""
        return [s for s in out['spawns'] if 'cmd' in s and s['cmd'] != 'taskkill' and s['args'][-1:] != ['--version']]

    def u2c_args(self, spawn_record):
        args = spawn_record['args']
        i = args.index('-P')
        self.assertEqual(args[i - 1], '-B')
        self.assertEqual(norm(args[i + 1]), norm(self.u2c))
        return args[i + 2:]

    def logs(self, out, level=None):
        return [text for lv, text in out['logs'] if level is None or lv == level]

    def current(self, path, dirty=False):
        return {
            'scene:query-current-scene': {'value': 'uuid-cur'},
            'asset-db:query-path': {'map': {'uuid-cur': path}},
            'scene:query-dirty': {'value': dirty},
        }

    # ------------------------------------------------------------ thư mục tool

    def test_methods_match_package_json(self):
        out = self.harness([], list_methods=True)
        with open(PACKAGE_JSON, encoding='utf-8') as f:
            messages = json.load(f)['contributions']['messages']
        for name, msg in messages.items():
            for method in msg['methods']:
                self.assertIn(method, out['methods'], name)
        self.assertTrue(out['hasLoad'] and out['hasUnload'])

    def test_tools_default(self):
        out = self.harness([{'internal': 'resolveTools'}])
        value = out['results'][0]['value']
        self.assertEqual(norm(value['script']), norm(self.u2c))

    def test_tools_env_dir_and_file(self):
        other = os.path.join(self.tmp, 'elsewhere', 'unity-port')
        os.makedirs(other)
        script = os.path.join(other, 'u2c.py')
        with open(script, 'w', encoding='utf-8') as f:
            f.write('')
        for env_value in (other, script):
            out = self.harness([{'internal': 'resolveTools'}], env={'U2C_TOOLS': env_value})
            self.assertEqual(norm(out['results'][0]['value']['script']), norm(script), env_value)
        # tương đối: tính từ thư mục dự án
        out = self.harness([{'internal': 'resolveTools'}], env={'U2C_TOOLS': os.path.join('tools', 'unity-port')})
        self.assertEqual(norm(out['results'][0]['value']['script']), norm(self.u2c))

    def test_tools_missing(self):
        os.remove(self.u2c)
        out = self.harness([{'internal': 'resolveTools'}, {'method': 'checkScripts'}])
        err = out['results'][0]
        self.assertTrue(err['userError'])
        self.assertIn('u2c.py', err['error'])
        self.assertIn('U2C_TOOLS', err['error'])
        self.assertEqual(out['results'][1]['value']['code'], 2)
        self.assertTrue(any(t.startswith('[unity-port] Lỗi: không tìm thấy u2c.py') for t in self.logs(out, 'error')))
        self.assertEqual(self.runs_of(out), [])

    def test_tools_env_wrong_no_fallback(self):
        out = self.harness([{'internal': 'resolveTools'}], env={'U2C_TOOLS': os.path.join(self.tmp, 'nope')})
        self.assertTrue(out['results'][0]['userError'])
        self.assertIn('U2C_TOOLS=', out['results'][0]['error'])

    # ------------------------------------------------------------ chọn Python

    def probes_of(self, out):
        return [' '.join([s['cmd']] + s['args'][:-1]) for s in out['spawns'] if s.get('args', [])[-1:] == ['--version']]

    def test_python_order_first_working(self):
        spawn = {'probes': {'python': {'error': 'ENOENT'},
                            'python3': {'code': 9009, 'out': 'Python was not found'},
                            'py -3.12': {'code': 0, 'out': 'Python 3.12.10'}}}
        out = self.harness([{'internal': 'choosePython'}], spawn=spawn)
        value = out['results'][0]['value']
        self.assertEqual((value['cmd'], value['args'], value['version']), ('py', ['-3.12'], '3.12.10'))
        self.assertEqual(self.probes_of(out), ['python', 'python3', 'py -3.12'])

    def test_python_first_ok_stops(self):
        out = self.harness([{'internal': 'choosePython'}, {'internal': 'choosePython'}])
        self.assertEqual(out['results'][0]['value']['cmd'], 'python')
        self.assertEqual(self.probes_of(out), ['python'])          # lần hai dùng cache

    def test_python_too_old_skipped(self):
        spawn = {'probes': {'python': {'code': 0, 'out': 'Python 3.10.11'},
                            'python3': {'code': 0, 'out': 'Python 3.11.0'}}}
        out = self.harness([{'internal': 'choosePython'}], spawn=spawn)
        self.assertEqual(out['results'][0]['value']['cmd'], 'python3')

    def test_python_none(self):
        spawn = {'probes': {'python': {'code': 0, 'out': 'Python 2.7.18'}}}
        out = self.harness([{'internal': 'choosePython'}], spawn=spawn)
        err = out['results'][0]
        self.assertTrue(err['userError'])
        for word in ('python:', 'python3:', 'py -3.12:', 'quá cũ', 'U2C_PYTHON'):
            self.assertIn(word, err['error'])

    def test_python_env_only(self):
        spawn = {'probes': {'mypy -X utf8': {'code': 0, 'out': 'Python 3.12.0'}, 'python': PY_OK['python']}}
        out = self.harness([{'internal': 'choosePython'}], env={'U2C_PYTHON': 'mypy -X utf8'}, spawn=spawn)
        self.assertEqual(out['results'][0]['value']['args'], ['-X', 'utf8'])
        self.assertEqual(self.probes_of(out), ['mypy -X utf8'])

    def test_python_env_broken_no_fallback(self):
        out = self.harness([{'internal': 'choosePython'}], env={'U2C_PYTHON': 'nopython'})
        self.assertTrue(out['results'][0]['userError'])
        self.assertIn('U2C_PYTHON="nopython"', out['results'][0]['error'])
        self.assertEqual(self.probes_of(out), ['nopython'])

    def test_python_env_path_with_space(self):
        exe = os.path.join(self.tmp, 'Python 312', 'python.exe')
        os.makedirs(os.path.dirname(exe))
        with open(exe, 'w') as f:
            f.write('')
        spawn = {'probes': {exe: {'code': 0, 'out': 'Python 3.12.3'}}}
        out = self.harness([{'internal': 'choosePython'}], env={'U2C_PYTHON': exe}, spawn=spawn)
        self.assertEqual(out['results'][0]['value']['cmd'], exe)
        self.assertEqual(out['results'][0]['value']['args'], [])

    # ------------------------------------------------------------ dòng lệnh của từng mục menu

    def test_menu_command_lines(self):
        replies = self.current(self.scene_l2)
        calls = [{'method': m} for m in ('validateCurrent', 'validateAll', 'cocosSceneCurrent', 'cocosSceneAll',
                                         'checkScripts', 'checkTs', 'doctor')]
        out = self.harness(calls, replies=replies)
        for r in out['results']:
            self.assertEqual(r['value']['code'], 0, out['logs'])
            self.assertFalse(r['value']['refreshed'])
        runs = self.runs_of(out)
        self.assertEqual(len(runs), 7)
        for s in runs:
            self.assertEqual(norm(s['cwd']), norm(self.project))
            self.assertEqual(s['cmd'], 'python')
        a = [self.u2c_args(s) for s in runs]
        all_scenes = [norm(self.scene_main), norm(self.scene_l2)]
        tail = ['--project', norm(self.project), '--creator', norm(self.app)]

        def normed(args):
            return [norm(x) if os.path.isabs(x) else x for x in args]

        self.assertEqual(normed(a[0]), ['validate', norm(self.scene_l2)] + tail)
        self.assertEqual(normed(a[1]), ['validate'] + all_scenes + tail)
        self.assertEqual(normed(a[2]), ['cocos-scene', norm(self.scene_l2)])
        self.assertEqual(normed(a[3]), ['cocos-scene'] + all_scenes)
        self.assertEqual(normed(a[4]), ['check-scripts', norm(self.project)])
        self.assertEqual(normed(a[5]), ['check-ts', norm(self.project)])
        self.assertEqual(a[6], ['--help'])
        # dòng lệnh in ra: đường dẫn trong dự án thành tương đối
        echo = [t for t in self.logs(out, 'log') if t.startswith('[unity-port] > ')]
        self.assertIn('validate assets/Levels/L2.scene --project . --creator', echo[0])
        self.assertIn('tools/unity-port/u2c.py', echo[0])
        self.assertNotIn('refresh-asset', [r[1] for r in out['requests']])
        self.assertTrue(any('Python: python (3.12.1)' in t for t in self.logs(out)))

    def test_validate_current_prefab(self):
        out = self.harness([{'method': 'validateCurrent'}, {'method': 'cocosSceneCurrent'}],
                           replies=self.current(self.prefab))
        runs = self.runs_of(out)
        self.assertEqual(norm(self.u2c_args(runs[0])[1]), norm(self.prefab))       # validate nhận prefab
        self.assertEqual(len(self.u2c_args(runs[1])), 3)                           # cocos-scene: mọi scene
        self.assertTrue(any('không phải .scene' in t for t in self.logs(out, 'warn')))

    def test_current_scene_fallbacks(self):
        outside = os.path.join(self.project, 'library', 'Other.scene')
        cases = [
            {'scene:query-current-scene': {'throw': 'scene chưa sẵn sàng'}},
            {'scene:query-current-scene': {'value': ''}},
            {'scene:query-current-scene': {'value': 'u1'}, 'asset-db:query-path': {'value': None}},
            self.current(outside),
            self.current(os.path.join(self.project, 'assets', 'Gone.scene')),
        ]
        for replies in cases:
            out = self.harness([{'method': 'validateCurrent'}], replies=replies)
            args = self.u2c_args(self.runs_of(out)[0])
            self.assertEqual([norm(x) for x in args[1:3]], [norm(self.scene_main), norm(self.scene_l2)], replies)
            self.assertTrue(any('chạy trên mọi scene' in t for t in self.logs(out, 'warn')), replies)

    def test_dirty_scene_warning(self):
        out = self.harness([{'method': 'validateCurrent'}], replies=self.current(self.scene_main, dirty=True))
        self.assertTrue(any('chưa lưu' in t for t in self.logs(out, 'warn')))
        self.assertIn(['scene', 'query-dirty'], out['requests'])

    def test_no_scenes(self):
        for p in (self.scene_main, self.scene_l2):
            os.remove(p)
        out = self.harness([{'method': 'validateAll'}, {'method': 'cocosSceneCurrent'}])
        for r in out['results']:
            self.assertEqual(r['value']['code'], 2)
            self.assertIn('không có file .scene', r['value']['error'])
        self.assertEqual(self.runs_of(out), [])

    def test_missing_app_path(self):
        self.app = ''
        out = self.harness([{'method': 'validateAll'}])
        self.assertNotIn('--creator', self.u2c_args(self.runs_of(out)[0]))
        self.assertTrue(any('Editor.App.path' in t for t in self.logs(out, 'warn')))

    # ------------------------------------------------------------ refresh

    def test_refresh_menu(self):
        out = self.harness([{'method': 'refresh'}])
        self.assertEqual(out['results'][0]['value'], {'code': 0})
        self.assertEqual(out['requests'], [['asset-db', 'refresh-asset', 'db://assets']])
        out = self.harness([{'method': 'refresh'}], replies={'asset-db:refresh-asset': {'throw': 'busy'}})
        self.assertEqual(out['results'][0]['value'], {'code': 1})
        self.assertTrue(any('làm mới asset-db thất bại' in t for t in self.logs(out, 'error')))

    def test_refresh_after_write_commands(self):
        calls = [
            {'method': 'run', 'args': ['scene-set', ['--scene', 'assets/6.Scenes/Main.scene', 'World', 'node', 'active=false']]},
            {'method': 'run', 'args': ['mesh-glb', ['out.glb', 'a.asset']]},
            {'method': 'run', 'args': ['validate', []]},
            {'method': 'run', 'args': ['check-ts', [], {'refresh': True}]},
            {'method': 'run', 'args': ['anim', [], {'refresh': False}]},
        ]
        spawn = {'probes': PY_OK, 'runs': [{'code': 0}, {'code': 1}, {'code': 0}, {'code': 0}, {'code': 0}]}
        out = self.harness(calls, spawn=spawn)
        refreshed = [r['value']['refreshed'] for r in out['results']]
        self.assertEqual(refreshed, [True, True, False, True, False])
        self.assertEqual(out['results'][1]['value']['code'], 1)
        self.assertEqual(sum(1 for r in out['requests'] if r[1] == 'refresh-asset'), 3)
        self.assertEqual(self.u2c_args(self.runs_of(out)[0])[:3], ['scene-set', '--scene', 'assets/6.Scenes/Main.scene'])

    def test_run_rejects_bad_input(self):
        out = self.harness([{'method': 'run', 'args': ['rm -rf', []]},
                            {'method': 'run', 'args': ['validate', 'x']},
                            {'method': 'run', 'args': [None]}])
        for r in out['results']:
            self.assertEqual(r['value']['code'], 2)
        self.assertEqual(self.runs_of(out), [])

    # ------------------------------------------------------------ output và exit

    def test_stream_levels(self):
        lo = 'Lỗi: tách byte\n'.encode('utf-8')
        cut = lo.index('ỗ'.encode('utf-8')) + 1                # cắt giữa ký tự nhiều byte
        chunks = [
            {'stream': 'stdout', 'text': 'Đang đọc scene\nnửa dò'},
            {'stream': 'stdout', 'text': 'ng\n'},
            {'stream': 'stderr', 'hex': lo[:cut].hex()},
            {'stream': 'stderr', 'hex': lo[cut:].hex()},
            {'stream': 'stdout', 'text': 'Cảnh báo: màu lệch\r\n'},
            {'stream': 'stderr', 'text': 'Bỏ qua / cảnh báo:\n  uuid thiếu: 3 (vd: a)\n  script thiếu: 1\n'},
            {'stream': 'stdout', 'text': 'Tổng: 12 node\n\n'},
            {'stream': 'stdout', 'text': '  LỖI      vòng A -> B\n             A.ts:86 dùng B\n  OK       hết\n'},
            {'stream': 'stderr', 'text': 'Traceback (most recent call last):\n  File "x.py", line 1\nValueError: hỏng\n'},
            {'stream': 'stdout', 'text': 'dòng cuối không xuống dòng'},
        ]
        out = self.harness([{'method': 'checkScripts'}], spawn={'probes': PY_OK, 'runs': [{'chunks': chunks, 'code': 0}]})
        got = [(lv, t[len('[unity-port] '):]) for lv, t in out['logs']]
        expect = [
            ('log', 'Đang đọc scene'), ('log', 'nửa dòng'), ('error', 'Lỗi: tách byte'),
            ('warn', 'Cảnh báo: màu lệch'), ('warn', 'Bỏ qua / cảnh báo:'), ('warn', '  uuid thiếu: 3 (vd: a)'),
            ('warn', '  script thiếu: 1'), ('log', 'Tổng: 12 node'), ('error', '  LỖI      vòng A -> B'),
            ('error', '             A.ts:86 dùng B'), ('log', '  OK       hết'), ('error', 'Traceback (most recent call last):'),
            ('error', '  File "x.py", line 1'), ('error', 'ValueError: hỏng'), ('log', 'dòng cuối không xuống dòng'),
        ]
        body = [g for g in got if not g[1].startswith('> ') and not g[1].startswith('check-scripts:')]
        self.assertEqual(body, expect)
        self.assertIn(('log', got[-1][1]), got)
        self.assertTrue(got[-1][1].startswith('check-scripts: xong, exit 0'))
        logs = [b[1] for b in out['broadcasts'] if b[0] == 'unity-port:log']
        self.assertEqual(len(logs), len(out['logs']))
        self.assertIn(['unity-port:done', {'cmd': 'check-scripts', 'code': 0}], out['broadcasts'])

    def test_classify_lines(self):
        lines = {
            'assets/7.Scripts/A.ts(3,5): error TS2339: Property x does not exist.': 'error',
            'ModuleNotFoundError: No module named yaml': 'error',
            'FAILED (failures=1)': 'error',
            'u2c.py check-ts: error: unrecognized arguments: --x': 'error',
            '  cảnh báo vòng import A -> B': 'warn',
            '  OK       mỗi file một Component': 'log',
            'errors: 0': 'log',
            'Warning: deprecated': 'warn',
            'warnings: 0': 'log',
            'BỎ QUA 2 mục': 'warn',
            'Đã kiểm 5 scene, 0 lỗi': 'log',
        }
        calls = [{'internal': 'classify', 'args': [line, {}]} for line in lines]
        out = self.harness(calls)
        self.assertEqual([r['value'] for r in out['results']], list(lines.values()))

    def test_query_timeout_falls_back(self):
        out = self.harness([{'method': 'validateCurrent'}], replies={'scene:query-current-scene': {'hang': True}},
                           deps={'queryMs': 50})
        self.assertEqual(out['results'][0]['value']['code'], 0)
        self.assertTrue(any('không trả lời sau' in t for t in self.logs(out, 'warn')))
        self.assertEqual(len(self.u2c_args(self.runs_of(out)[0])), 1 + 2 + 4)   # validate + 2 scene + project/creator

    def test_probe_timeout(self):
        spawn = {'probes': {'python': {'hang': True}, 'python3': {'code': 0, 'out': 'Python 3.12.1'}}}
        out = self.harness([{'internal': 'choosePython'}], spawn=spawn, deps={'probeMs': 50})
        self.assertEqual(out['results'][0]['value']['cmd'], 'python3')
        self.assertEqual(len([s for s in out['spawns'] if 'kill' in s]), 1)

    def test_exit_status_messages(self):
        runs = [{'code': 0}, {'code': 2}, {'code': 3}, {'code': 1}, {'code': None, 'signal': 'SIGKILL'}, {'error': 'EACCES'},
                {'code': 0}]
        calls = [{'method': 'checkTs'} for _ in runs]
        out = self.harness(calls, spawn={'probes': PY_OK, 'runs': runs})
        codes = [r['value']['code'] for r in out['results']]
        self.assertEqual(codes, [0, 2, 3, 1, 1, 1, 0])
        errors = self.logs(out, 'error')
        for text in ('exit 2', 'exit 3', 'setup-venv', 'thất bại, exit 1', 'SIGKILL', 'không chạy được Python'):
            self.assertTrue(any(text in t for t in errors), text)
        # lỗi khởi chạy Python -> dò lại Python lần sau
        self.assertEqual(self.probes_of(out), ['python', 'python'])

    def test_busy_and_stop(self):
        spawn = {'probes': PY_OK, 'runs': [{'chunks': [{'stream': 'stdout', 'text': 'đang chạy\n'}], 'hang': True}]}
        calls = [{'method': 'checkTs'}, {'method': 'checkScripts', 'delay': 150}, {'method': 'stop', 'delay': 300},
                 {'method': 'stop', 'delay': 600}]
        out = self.harness(calls, spawn=spawn, parallel=True)
        first, busy, stopped, idle = [r['value'] for r in out['results']]
        self.assertEqual(busy, {'code': None, 'busy': True})
        self.assertTrue(stopped)
        self.assertFalse(idle)
        self.assertNotEqual(first['code'], 0)
        self.assertEqual(len(self.runs_of(out)), 1)
        kill = [s for s in out['spawns'] if s.get('cmd') == 'taskkill']
        self.assertEqual(len(kill), 1)
        self.assertEqual(kill[0]['args'][-2:], ['/T', '/F'])
        self.assertTrue(any('đã bị dừng' in t for t in self.logs(out, 'warn')))

    def test_stop_while_querying_scene(self):
        """EXT-L16: bấm Dừng khi lệnh còn chờ scene/query-current-scene -> không khởi chạy Python."""
        out = self.harness([{'method': 'validateCurrent'}, {'method': 'stop', 'delay': 100},
                            {'method': 'checkTs', 'delay': 200}],
                           replies={'scene:query-current-scene': {'hang': True}}, parallel=True,
                           deps={'queryMs': 600})
        first, stopped, busy = [r['value'] for r in out['results']]
        self.assertTrue(stopped)
        self.assertEqual(first, {'code': 1, 'stopped': True})
        self.assertEqual(busy, {'code': None, 'busy': True})
        self.assertEqual(self.runs_of(out), [])
        self.assertTrue(any('trước khi khởi chạy Python' in t for t in self.logs(out, 'warn')))
        self.assertIn(['unity-port:done', {'cmd': 'validate', 'code': 1}], out['broadcasts'])
        self.assertFalse(any('không có lệnh nào đang chạy' in t for t in self.logs(out)))

    def test_stop_while_probing_python(self):
        spawn = {'probes': {'python': {'hang': True}, 'python3': {'code': 0, 'out': 'Python 3.12.1'}},
                 'runs': [{'code': 0}]}
        out = self.harness([{'method': 'checkTs'}, {'method': 'stop', 'delay': 100}], spawn=spawn, parallel=True,
                           deps={'probeMs': 500})
        first, stopped = [r['value'] for r in out['results']]
        self.assertTrue(stopped)
        self.assertEqual(first, {'code': 1, 'stopped': True})
        self.assertEqual(self.runs_of(out), [])

    def test_stop_posix_kills_group(self):
        spawn = {'probes': PY_OK, 'runs': [{'hang': True}]}
        out = self.harness([{'method': 'checkTs'}, {'method': 'stop', 'delay': 200}], spawn=spawn, parallel=True,
                           platform='linux')
        group = [s for s in out['spawns'] if 'groupKill' in s]
        self.assertEqual(len(group), 1)
        self.assertLess(group[0]['groupKill'], 0)
        self.assertTrue(self.runs_of(out)[0]['detached'])

    def test_real_process(self):
        """Tiến trình thật: Python đang chạy test + u2c.py giả trong dự án tạm."""
        env = {'U2C_PYTHON': sys.executable}
        out = self.harness([{'method': 'checkScripts'}], env=env, spawn=None, node_env={'FAKE_EXIT': '2'})
        self.assertEqual(out['results'][0]['value']['code'], 2, out['logs'])
        logs = [(lv, t[len('[unity-port] '):]) for lv, t in out['logs']]
        argv = [t for lv, t in logs if t.startswith('ARGV ')]
        self.assertEqual(len(argv), 1, logs)
        argv = json.loads(argv[0][5:])
        self.assertEqual(argv[0], 'check-scripts')
        self.assertEqual(norm(argv[1]), norm(self.project))
        cwd = [t for lv, t in logs if t.startswith('CWD ')][0][4:]
        self.assertEqual(norm(cwd), norm(self.project))
        self.assertIn(('warn', 'Cảnh báo: thử cảnh báo'), logs)
        self.assertIn(('error', 'Lỗi: thử lỗi'), logs)
        self.assertTrue(any(lv == 'error' and 'exit 2' in t for lv, t in logs))


if __name__ == '__main__':
    unittest.main()
