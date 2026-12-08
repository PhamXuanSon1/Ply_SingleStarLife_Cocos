'use strict';
/**
 * Extension Creator 3.8 cho bộ tool port Unity → Cocos (tools/unity-port/u2c.py).
 *
 * Cài: chép (hoặc symlink) thư mục tools/unity-port/extension thành <dự án>/extensions/unity-port,
 * rồi bật trong Extension Manager. Không cần npm install: chỉ dùng module có sẵn của Node.
 *
 * Menu "Unity Port" chạy `<python> -B -P <tools>/u2c.py <lệnh> ...` làm tiến trình con (cwd = dự án).
 * Output in ra Console từng dòng: "Lỗi..." / Traceback -> console.error, "Cảnh báo..." / "Bỏ qua..."
 * (kể cả các dòng thụt lề của bảng tổng kết Tally) -> console.warn, còn lại console.log.
 * Lệnh ghi file (apk-export, convert, scene-set...) chạy xong thì làm mới asset-db (db://assets).
 *
 * Biến môi trường (đọc từ môi trường của Creator; đổi xong phải mở lại Creator):
 *   U2C_TOOLS   thư mục chứa u2c.py (hoặc chính file u2c.py); đường dẫn tương đối tính từ dự án.
 *               Mặc định <dự án>/tools/unity-port.
 *   U2C_PYTHON  lệnh Python, vd "py -3.12" hoặc đường dẫn python.exe. Không đặt thì thử lần lượt
 *               python, python3, py -3.12 và lấy bản đầu tiên >= 3.11 (u2c.py chạy với cờ -P).
 *
 * Cho extension/panel khác:
 *   Editor.Message.request('unity-port', 'run', '<lệnh>', ['tham số', ...], { refresh: true|false })
 *   broadcast 'unity-port:log' { cmd, level, line } và 'unity-port:done' { cmd, code }.
 */
const childProcess = require('child_process');
const fs = require('fs');
const path = require('path');
const { StringDecoder } = require('string_decoder');

const NAME = 'unity-port';
const TAG = '[unity-port]';
const MIN_PYTHON = [3, 11];
const DEFAULT_PYTHONS = [['python'], ['python3'], ['py', '-3.12']];
// Lệnh có ghi file theo registry unity2cocos/__main__.py: xong thì làm mới asset-db.
const WRITE_COMMANDS = new Set([
    'apk-export', 'apk-audio', 'glsl', 'mesh-glb', 'rig-glb', 'anim', 'animgraph', 'sprites', 'scene-set',
]);
const MAX_CMDLINE = 30000;        // Windows giới hạn dòng lệnh 32767 ký tự

// Thay được trong test (fixtures/extension/mock_editor.js).
// probeMs: hạn chờ `python --version`; queryMs: hạn chờ scene / asset-db (panel scene chưa sẵn sàng thì không trả lời).
const deps = {
    spawn: childProcess.spawn, kill: process.kill.bind(process), platform: process.platform, probeMs: 20000, queryMs: 10000,
};
let running = null;               // { cmd, child, stopped }: mỗi lúc chỉ một lệnh
let pythonCache = null;           // Python đã dò được, theo giá trị U2C_PYTHON

class UserError extends Error {}
/** Người dùng bấm Dừng khi lệnh còn ở pha chuẩn bị (hỏi scene, dò Python): không khởi chạy Python nữa. */
class StoppedError extends Error {}

/** Đã bấm Dừng trong pha chuẩn bị -> StoppedError (gọi ngay trước mỗi bước chờ lâu và trước khi spawn). */
function throwIfStopped(cmd) {
    if (running && running.stopped) throw new StoppedError(`${cmd} đã bị dừng trước khi khởi chạy Python.`);
}

// ---------------------------------------------------------------- tiện ích

function errText(e) {
    return e && e.message ? e.message : String(e);
}

function statOf(p) {
    try {
        return fs.statSync(p);
    } catch (e) {
        if (e.code === 'ENOENT' || e.code === 'ENOTDIR') return null;
        throw e;
    }
}

function isFile(p) {
    const st = statOf(p);
    return !!st && st.isFile();
}

function isDir(p) {
    const st = statOf(p);
    return !!st && st.isDirectory();
}

function inside(child, parent) {
    const rel = path.relative(parent, child);
    return rel === '' || (!rel.startsWith('..') && !path.isAbsolute(rel));
}

function projectPath() {
    const p = Editor.Project && Editor.Project.path;
    if (!p) throw new UserError('Editor.Project.path rỗng: chưa mở dự án nào.');
    return p;
}

/** Đường dẫn để in: trong dự án thì tương đối, dấu '/'; có dấu cách thì đặt trong ngoặc kép. */
function displayArg(arg) {
    let s = String(arg);
    if (path.isAbsolute(s)) {
        const project = Editor.Project && Editor.Project.path;
        if (project && inside(s, project)) s = path.relative(project, s) || '.';
        s = s.replace(/\\/g, '/');
    }
    return /[\s"]/.test(s) ? JSON.stringify(s) : s;
}

/** Editor.Message.request có hạn giờ: quá hạn -> lỗi, không giữ khoá menu mãi. */
function request(pkg, message, ...args) {
    return new Promise((resolve, reject) => {
        const timer = setTimeout(() => reject(new Error(`không trả lời sau ${deps.queryMs / 1000} s`)), deps.queryMs);
        Promise.resolve()
            .then(() => Editor.Message.request(pkg, message, ...args))
            .then((v) => { clearTimeout(timer); resolve(v); }, (e) => { clearTimeout(timer); reject(e); });
    });
}

function broadcast(message, data) {
    try {
        Editor.Message.broadcast(message, data);
    } catch (e) {
        console.warn(`${TAG} broadcast ${message} lỗi: ${errText(e)}`);
    }
}

function say(level, line, cmd) {
    const fn = level === 'error' ? console.error : level === 'warn' ? console.warn : console.log;
    fn(`${TAG} ${line}`);
    broadcast('unity-port:log', { cmd: cmd || null, level, line });
}

// ---------------------------------------------------------------- bộ tool và Python

/** { dir, script }: thư mục tool và u2c.py. Không thấy -> UserError (không lặng lẽ thử chỗ khác). */
function resolveTools() {
    const project = projectPath();
    const env = (process.env.U2C_TOOLS || '').trim();
    let dir = env ? path.resolve(project, env) : path.join(project, 'tools', 'unity-port');
    if (env && /\.py$/i.test(dir) && isFile(dir)) dir = path.dirname(dir);
    const script = path.join(dir, 'u2c.py');
    if (!isFile(script)) {
        const how = env ? `U2C_TOOLS=${env}` : 'mặc định <dự án>/tools/unity-port';
        throw new UserError(`không tìm thấy u2c.py trong ${displayArg(dir)} (${how}). `
            + 'Chép thư mục tools/unity-port của base vào dự án, hoặc đặt biến môi trường U2C_TOOLS '
            + 'trỏ tới thư mục chứa u2c.py rồi mở lại Creator.');
    }
    return { dir, script };
}

/** Có gì ở `p` không. Dùng lstat: python.exe của Microsoft Store là alias, stat báo EACCES. */
function pathExists(p) {
    try {
        fs.lstatSync(p);
        return true;
    } catch (e) {
        if (['ENOENT', 'ENOTDIR', 'EINVAL', 'ENAMETOOLONG'].includes(e.code)) return false;
        throw e;
    }
}

/** "py -3.12" -> { cmd: 'py', args: ['-3.12'] }; đường dẫn có sẵn (kể cả có dấu cách) giữ nguyên. */
function splitCommand(text) {
    const s = String(text).trim();
    if (pathExists(s)) return { cmd: s, args: [] };
    const parts = (s.match(/"[^"]*"|\S+/g) || []).map((p) => p.replace(/^"(.*)"$/, '$1'));
    return { cmd: parts[0], args: parts.slice(1) };
}

function pythonCandidates() {
    const env = (process.env.U2C_PYTHON || '').trim();
    if (env) return { fromEnv: env, list: [splitCommand(env)] };
    return { fromEnv: null, list: DEFAULT_PYTHONS.map(([cmd, ...args]) => ({ cmd, args })) };
}

function showCommand(cand) {
    return [cand.cmd].concat(cand.args).join(' ');
}

function pythonEnv() {
    return Object.assign({}, process.env, { PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1', PYTHONUNBUFFERED: '1' });
}

/** Chạy `<cand> --version`: { ok, version } hoặc { ok: false, reason }. */
function probePython(cand) {
    return new Promise((resolve) => {
        let out = '';
        let done = false;
        let timer = null;
        let child;
        const finish = (result) => {
            if (done) return;
            done = true;
            if (timer) clearTimeout(timer);
            resolve(result);
        };
        try {
            child = deps.spawn(cand.cmd, cand.args.concat(['--version']), { windowsHide: true, env: pythonEnv() });
        } catch (e) {
            finish({ ok: false, reason: errText(e) });
            return;
        }
        timer = setTimeout(() => {
            try {
                child.kill();
            } catch (e) {
                console.warn(`${TAG} không dừng được ${showCommand(cand)}: ${errText(e)}`);
            }
            finish({ ok: false, reason: `không trả lời sau ${deps.probeMs / 1000} s` });
        }, deps.probeMs);
        if (child.stdout) child.stdout.on('data', (d) => { out += d; });
        if (child.stderr) child.stderr.on('data', (d) => { out += d; });
        child.on('error', (e) => finish({ ok: false, reason: e.code === 'ENOENT' ? 'không có trong PATH' : errText(e) }));
        child.on('close', (code) => {
            const m = /Python\s+(\d+)\.(\d+)(?:\.(\d+))?/.exec(out);
            if (code !== 0 || !m) {
                const first = out.trim().split(/\r?\n/)[0];
                finish({ ok: false, reason: `exit ${code}` + (first ? `: ${first}` : '') });
                return;
            }
            const ver = [Number(m[1]), Number(m[2]), Number(m[3] || 0)];
            if (ver[0] < MIN_PYTHON[0] || (ver[0] === MIN_PYTHON[0] && ver[1] < MIN_PYTHON[1])) {
                finish({ ok: false, reason: `Python ${ver.join('.')} quá cũ (cần >= ${MIN_PYTHON.join('.')} vì u2c.py chạy với -P)` });
                return;
            }
            finish({ ok: true, version: ver.join('.') });
        });
    });
}

/** Python dùng để chạy u2c.py: { cmd, args, version }. Có U2C_PYTHON thì chỉ dùng nó. */
async function choosePython() {
    const { fromEnv, list } = pythonCandidates();
    const key = JSON.stringify(list);
    if (pythonCache && pythonCache.key === key) return pythonCache;
    const tried = [];
    for (const cand of list) {
        const r = await probePython(cand);
        if (r.ok) {
            pythonCache = { key, cmd: cand.cmd, args: cand.args, version: r.version };
            return pythonCache;
        }
        tried.push(`${showCommand(cand)}: ${r.reason}`);
    }
    pythonCache = null;
    if (fromEnv) {
        throw new UserError(`U2C_PYTHON="${fromEnv}" không chạy được (${tried[0]}). `
            + 'Sửa biến môi trường (vd "py -3.12" hoặc đường dẫn python.exe) rồi mở lại Creator.');
    }
    throw new UserError(`không tìm thấy Python >= ${MIN_PYTHON.join('.')} (đã thử ${tried.join('; ')}). `
        + 'Cài Python 3.12, hoặc đặt U2C_PYTHON (vd "py -3.12" hoặc đường dẫn python.exe) rồi mở lại Creator.');
}

// ---------------------------------------------------------------- scene

function listScenes() {
    const root = path.join(projectPath(), 'assets');
    if (!isDir(root)) throw new UserError(`dự án không có thư mục assets/: ${projectPath()}`);
    const found = [];
    const walk = (dir) => {
        for (const ent of fs.readdirSync(dir, { withFileTypes: true })) {
            if (ent.name.startsWith('.')) continue;
            const full = path.join(dir, ent.name);
            if (ent.isDirectory()) walk(full);
            else if (ent.isFile() && ent.name.toLowerCase().endsWith('.scene')) found.push(full);
        }
    };
    walk(root);
    const key = (p) => path.relative(root, p).replace(/\\/g, '/');
    return found.sort((a, b) => (key(a) < key(b) ? -1 : key(a) > key(b) ? 1 : 0));
}

/**
 * File của scene (hoặc prefab đang sửa) trong editor: scene/query-current-scene trả uuid,
 * asset-db/query-path đổi uuid ra đường dẫn. { file, uuid } hoặc { reason }.
 */
async function currentAsset() {
    let uuid;
    try {
        uuid = await request('scene', 'query-current-scene');
    } catch (e) {
        return { reason: `scene/query-current-scene lỗi: ${errText(e)}` };
    }
    if (!uuid || typeof uuid !== 'string') return { reason: 'chưa mở scene nào' };
    let file;
    try {
        file = await request('asset-db', 'query-path', uuid);
    } catch (e) {
        return { reason: `asset-db/query-path lỗi: ${errText(e)}` };
    }
    if (!file) return { reason: `không có file cho uuid ${uuid} (scene chưa lưu?)` };
    return { file: path.resolve(file), uuid };
}

async function warnIfDirty(cmd) {
    let dirty;
    try {
        dirty = await request('scene', 'query-dirty');
    } catch (e) {
        say('warn', `Cảnh báo: không kiểm tra được scene đã lưu chưa (${errText(e)}).`, cmd);
        return;
    }
    if (dirty) say('warn', 'Cảnh báo: scene đang mở có thay đổi chưa lưu. Tool đọc file trên đĩa: lưu scene (Ctrl+S) rồi chạy lại.', cmd);
}

/** Scene cần chạy: scene đang mở (nếu dùng được), không thì mọi .scene trong assets/. */
async function sceneTargets(cmd, useCurrent) {
    const exts = cmd === 'validate' ? ['.scene', '.prefab'] : ['.scene'];
    if (useCurrent) {
        const cur = await currentAsset();
        let reason = cur.reason;
        if (cur.file) {
            if (!exts.includes(path.extname(cur.file).toLowerCase())) reason = `file đang mở không phải ${exts.join('/')}: ${displayArg(cur.file)}`;
            else if (!inside(cur.file, path.join(projectPath(), 'assets'))) reason = `file đang mở không nằm trong assets/: ${displayArg(cur.file)}`;
            else if (!isFile(cur.file)) reason = `chưa có file trên đĩa: ${displayArg(cur.file)}`;
            else {
                await warnIfDirty(cmd);
                return [cur.file];
            }
        }
        say('warn', `Cảnh báo: không dùng được scene đang mở (${reason}), chạy trên mọi scene trong assets/.`, cmd);
    }
    const scenes = listScenes();
    if (!scenes.length) throw new UserError('không có file .scene nào trong assets/.');
    return scenes;
}

function projectArgs() {
    return ['--project', projectPath()];
}

function creatorArgs(cmd) {
    const app = Editor.App && Editor.App.path;
    if (!app) {
        say('warn', 'Cảnh báo: Editor.App.path rỗng, validate chạy không có --creator (tự tìm Creator qua temp/tsconfig.cocos.json, COCOS_CREATOR hoặc Dashboard; không thấy thì uuid asset nội bộ là "không kiểm được").', cmd);
        return [];
    }
    return ['--creator', app];
}

// Mỗi mục menu -> [lệnh u2c, tham số]. Sửa tham số của lệnh check ở đây (một chỗ duy nhất):
//   validate <scene|prefab>... --project <dự án> --creator <Editor.App.path>
//   cocos-scene <scene>...      check-scripts <dự án>      check-ts <dự án>
const MENU = {
    validateCurrent: async () => ['validate', (await sceneTargets('validate', true)).concat(projectArgs(), creatorArgs('validate'))],
    validateAll: async () => ['validate', (await sceneTargets('validate', false)).concat(projectArgs(), creatorArgs('validate'))],
    cocosSceneCurrent: async () => ['cocos-scene', await sceneTargets('cocos-scene', true)],
    cocosSceneAll: async () => ['cocos-scene', await sceneTargets('cocos-scene', false)],
    checkScripts: async () => ['check-scripts', [projectPath()]],
    checkTs: async () => ['check-ts', [projectPath()]],
    doctor: async () => {
        const tools = resolveTools();
        const python = await choosePython();
        say('log', `u2c.py: ${displayArg(tools.script)}`, 'doctor');
        say('log', `Python: ${showCommand(python)} (${python.version})`, 'doctor');
        return ['--help', []];
    },
};

// ---------------------------------------------------------------- chạy lệnh

// Đầu dòng: Lỗi / Error / FAILED / Traceback / XxxError:; giữa dòng: lỗi tsc (error TS2339) và argparse (prog: error: ...).
const ERROR_RE = /^(lỗi|error\b|fail(ed|ure)?\b|traceback\b|[\w.]*(error|exception)\s*:)|\berror TS\d+|:\s+error:\s/iu;
const WARN_RE = /^(cảnh báo|warn(ing)?\b|bỏ qua)/iu;

/**
 * Mức log của một dòng output: 'error' | 'warn' | 'log'. Các dòng thụt lề sâu hơn ngay sau một dòng
 * lỗi/cảnh báo (bảng Tally, Traceback, chi tiết của "  LỖI ...") cùng mức với dòng đó.
 */
function classify(line, state) {
    const text = line.normalize('NFC');
    const indent = text.length - text.trimStart().length;
    if (state.level && indent > state.indent) return state.level;
    const t = text.trim();
    let level = 'log';
    if (ERROR_RE.test(t)) level = 'error';
    else if (WARN_RE.test(t)) level = 'warn';
    state.level = level === 'log' ? null : level;
    state.indent = indent;
    return level;
}

/** Ghép chunk thành dòng: giữ phần dòng dở và byte UTF-8 bị cắt giữa hai chunk. */
function lineReader(cmd) {
    const decoder = new StringDecoder('utf8');
    const state = { level: null, indent: 0 };
    let rest = '';
    const emit = (line) => {
        if (line.trim() !== '') say(classify(line, state), line, cmd);
    };
    return {
        push(chunk) {
            rest += typeof chunk === 'string' ? chunk : decoder.write(chunk);
            const lines = rest.split(/\r\n|\n|\r/);
            rest = lines.pop();
            lines.forEach(emit);
        },
        end() {
            rest += decoder.end();
            if (rest) emit(rest);
            rest = '';
        },
    };
}

function spawnStreaming(file, argv, cmd) {
    return new Promise((resolve) => {
        let child;
        let done = false;
        const out = lineReader(cmd);
        const err = lineReader(cmd);
        const finish = (result) => {
            if (done) return;
            done = true;
            out.end();
            err.end();
            resolve(result);
        };
        try {
            child = deps.spawn(file, argv, {
                cwd: projectPath(), env: pythonEnv(), windowsHide: true, detached: deps.platform !== 'win32',
            });
        } catch (e) {
            finish({ code: null, error: e });
            return;
        }
        if (running) running.child = child;
        child.stdout.on('data', (d) => out.push(d));
        child.stderr.on('data', (d) => err.push(d));
        child.on('error', (e) => finish({ code: null, error: e }));
        child.on('close', (code, signal) => finish({ code, signal }));
    });
}

/** Dừng tiến trình và con của nó (u2c.py có thể chạy lại bằng python của .venv). */
function killTree(child) {
    if (deps.platform === 'win32' && child.pid) {
        try {
            const killer = deps.spawn('taskkill', ['/pid', String(child.pid), '/T', '/F'], { windowsHide: true });
            killer.on('error', (e) => {
                say('warn', `Cảnh báo: taskkill lỗi (${errText(e)}), chỉ dừng tiến trình chính.`);
                child.kill();
            });
            return;
        } catch (e) {
            say('warn', `Cảnh báo: taskkill lỗi (${errText(e)}), chỉ dừng tiến trình chính.`);
        }
    } else if (child.pid) {
        try {
            deps.kill(-child.pid, 'SIGTERM');      // cả nhóm tiến trình (spawn với detached)
            return;
        } catch (e) {
            say('warn', `Cảnh báo: không dừng được nhóm tiến trình (${errText(e)}), chỉ dừng tiến trình chính.`);
        }
    }
    child.kill();
}

/** In trạng thái thoát, trả exit code (lỗi khởi chạy / bị dừng -> 1). */
function reportExit(cmd, result, ms, stopped) {
    const t = `${(ms / 1000).toFixed(1)} s`;
    const label = cmd === '--help' ? 'u2c.py --help' : cmd;
    if (result.error) {
        say('error', `Lỗi: không chạy được Python (${errText(result.error)}).`, cmd);
        return 1;
    }
    if (stopped) {
        say('warn', `Cảnh báo: ${label} đã bị dừng (${t}).`, cmd);
        return typeof result.code === 'number' && result.code !== 0 ? result.code : 1;
    }
    if (result.code === 0) say('log', `${label}: xong, exit 0 (${t}).`, cmd);
    else if (result.code === 2) say('error', `Lỗi: ${label} báo lỗi đầu vào, exit 2 (${t}). Xem dòng "Lỗi:" ở trên.`, cmd);
    else if (result.code === 3) say('error', `Lỗi: ${label} thiếu gói Python, exit 3. Chạy setup-venv (xem tools/unity-port/README.md).`, cmd);
    else if (typeof result.code === 'number') say('error', `Lỗi: ${label} thất bại, exit ${result.code} (${t}).`, cmd);
    else say('error', `Lỗi: ${label} bị dừng bởi ${result.signal || 'tín hiệu không rõ'} (${t}).`, cmd);
    return typeof result.code === 'number' ? result.code : 1;
}

async function refreshAssets(cmd) {
    say('log', 'làm mới asset-db (db://assets)...', cmd);
    try {
        await Editor.Message.request('asset-db', 'refresh-asset', 'db://assets');
    } catch (e) {
        say('error', `Lỗi: làm mới asset-db thất bại: ${errText(e)}`, cmd);
        return false;
    }
    say('log', 'đã làm mới asset-db.', cmd);
    return true;
}

/** Chạy u2c.py (đã giữ khoá `running`). Lệnh ghi file -> làm mới asset-db, kể cả khi thất bại giữa chừng. */
async function execU2C(cmd, args, options) {
    const tools = resolveTools();
    const python = await choosePython();
    throwIfStopped(cmd);
    const argv = python.args.concat(['-B', '-P', tools.script, cmd], args);
    const length = [python.cmd].concat(argv).join(' ').length;
    if (length > MAX_CMDLINE) {
        throw new UserError(`dòng lệnh quá dài (${length} ký tự, ${args.length} tham số). Chạy ${cmd} trong terminal với ít file hơn.`);
    }
    say('log', `> ${[python.cmd].concat(argv).map(displayArg).join(' ')}`, cmd);
    const started = Date.now();
    const result = await spawnStreaming(python.cmd, argv, cmd);
    if (result.error) pythonCache = null;
    const code = reportExit(cmd, result, Date.now() - started, running && running.stopped);
    const refresh = options.refresh !== undefined ? !!options.refresh : WRITE_COMMANDS.has(cmd);
    const refreshed = refresh && !result.error ? await refreshAssets(cmd) : false;
    broadcast('unity-port:done', { cmd, code });
    return { code, refreshed };
}

function fail(e, cmd) {
    if (e instanceof StoppedError) {
        say('warn', `Cảnh báo: ${e.message}`, cmd);
        broadcast('unity-port:done', { cmd, code: 1 });
        return { code: 1, stopped: true };
    }
    if (e instanceof UserError) {
        say('error', `Lỗi: ${e.message}`, cmd);
        return { code: 2, error: e.message };
    }
    say('error', `Lỗi không mong đợi trong extension ${NAME}: ${e && e.stack ? e.stack : e}`, cmd);
    return { code: 1, error: errText(e) };
}

/** Một thao tác menu: giữ khoá, dựng [lệnh, tham số] rồi chạy. Đang có lệnh chạy -> từ chối. */
async function action(label, build, options) {
    if (running) {
        say('warn', `Cảnh báo: đang chạy ${running.cmd}; đợi xong hoặc chọn Unity Port > Dừng lệnh đang chạy.`, label);
        return { code: null, busy: true };
    }
    running = { cmd: label, child: null, stopped: false };
    try {
        const [cmd, args] = await build();
        running.cmd = cmd;
        throwIfStopped(cmd);
        return await execU2C(cmd, args, options || {});
    } catch (e) {
        return fail(e, running ? running.cmd : label);
    } finally {
        running = null;
    }
}

function stop() {
    if (!running) {
        say('log', 'không có lệnh nào đang chạy.');
        return false;
    }
    if (running.stopped) {
        say('log', `${running.cmd} đang dừng.`, running.cmd);
        return true;
    }
    running.stopped = true;
    if (!running.child) {
        // pha chuẩn bị (hỏi scene tới queryMs, dò Python tới probeMs): đánh dấu, action/execU2C không spawn nữa
        say('warn', `Cảnh báo: dừng ${running.cmd} (đang chuẩn bị, sẽ không khởi chạy Python).`, running.cmd);
        return true;
    }
    say('warn', `Cảnh báo: dừng ${running.cmd}...`, running.cmd);
    killTree(running.child);
    return true;
}

function runMessage(cmd, args, options) {
    return action(typeof cmd === 'string' ? cmd : 'run', async () => {
        if (typeof cmd !== 'string' || !/^[a-z][a-z0-9-]*$/.test(cmd)) throw new UserError(`tên lệnh không hợp lệ: ${JSON.stringify(cmd)}`);
        if (args !== undefined && (!Array.isArray(args) || args.some((a) => typeof a !== 'string'))) {
            throw new UserError('tham số của lệnh phải là mảng chuỗi.');
        }
        return [cmd, args || []];
    }, options);
}

exports.methods = {
    validateCurrent() { return action('validate', MENU.validateCurrent); },
    validateAll() { return action('validate', MENU.validateAll); },
    cocosSceneCurrent() { return action('cocos-scene', MENU.cocosSceneCurrent); },
    cocosSceneAll() { return action('cocos-scene', MENU.cocosSceneAll); },
    checkScripts() { return action('check-scripts', MENU.checkScripts); },
    checkTs() { return action('check-ts', MENU.checkTs); },
    doctor() { return action('doctor', MENU.doctor); },
    async refresh() { return { code: (await refreshAssets('refresh')) ? 0 : 1 }; },
    stop() { return stop(); },
    run(cmd, args, options) { return runMessage(cmd, args, options); },
};

exports.load = function () {};

exports.unload = function () {
    if (running && running.child) killTree(running.child);
};

// Chỉ cho test (fixtures/extension/mock_editor.js); Creator không đọc.
exports._test = {
    deps, UserError, StoppedError, MENU, WRITE_COMMANDS, DEFAULT_PYTHONS,
    resolveTools, splitCommand, pythonCandidates, choosePython, listScenes, sceneTargets, classify, displayArg,
    reset() { running = null; pythonCache = null; },
};
