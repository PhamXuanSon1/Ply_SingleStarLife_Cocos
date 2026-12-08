'use strict';
/* Tiện ích chung: tìm file chạy, chạy lệnh, kill cây tiến trình, copy base, đường dẫn cho luật quyền của Claude. */
const fs = require('fs');
const os = require('os');
const path = require('path');
const cp = require('child_process');

const IS_WIN = process.platform === 'win32';

/** Tìm file chạy trong PATH (và vài chỗ cài quen thuộc). Trả về đường dẫn tuyệt đối hoặc ''. */
function which(name, extra = []) {
    const exts = IS_WIN ? ['.exe', '.cmd', '.bat', ''] : [''];
    const dirs = (process.env.PATH || process.env.Path || '').split(path.delimiter).filter(Boolean);
    for (const d of [...extra, ...dirs]) {
        for (const e of exts) {
            const p = path.join(d, name + e);
            try { if (fs.statSync(p).isFile()) return p; } catch (err) { /* bỏ qua */ }
        }
    }
    return '';
}

function findClaude(custom) {
    if (custom && fs.existsSync(custom)) return custom;
    const home = os.homedir();
    return which('claude', [
        path.join(home, '.local', 'bin'),
        path.join(home, 'AppData', 'Roaming', 'npm'),
        path.join(home, '.claude', 'local'),
        '/usr/local/bin', '/opt/homebrew/bin',
    ]);
}

function findFfmpeg(baseDir) {
    const p = which('ffmpeg');
    if (p) return p;
    // ffmpeg-static của playable-size-inspector (nếu đã npm install)
    const s = path.join(baseDir || '', 'extensions', 'playable-size-inspector', 'node_modules', 'ffmpeg-static', IS_WIN ? 'ffmpeg.exe' : 'ffmpeg');
    return fs.existsSync(s) ? s : '';
}

/** Python >= 3.11 (cần cho tools/unity-port). Editor có thể có PATH cũ, nên dò thêm chỗ cài mặc định. */
function findPython() {
    const cands = [];
    if (IS_WIN) {
        const roots = [path.join(os.homedir(), 'AppData', 'Local', 'Programs', 'Python'), 'C:\\Program Files', 'C:\\'];
        for (const r of roots) {
            let list = [];
            try { list = fs.readdirSync(r).filter((d) => /^Python3\d+$/i.test(d)); } catch (e) { /* bỏ qua */ }
            list.sort((a, b) => +b.slice(7) - +a.slice(7));
            for (const d of list) if (+d.slice(7) >= 11) cands.push(path.join(r, d, 'python.exe'));
        }
    }
    const inPath = which('python') || which('python3');
    // python.exe trong WindowsApps là lối tắt mở Microsoft Store, không dùng được
    if (inPath && !/WindowsApps/i.test(inPath)) cands.unshift(inPath);
    return cands.find((p) => fs.existsSync(p)) || '';
}

/** Thư mục của các tool AI cần (python, ffmpeg, node, git, sh) để thêm vào PATH của phiên Claude. */
function toolDirs(baseDir) {
    const list = [findPython(), findFfmpeg(baseDir), which('node'), which('git'), findSh()].filter(Boolean).map((p) => path.dirname(p));
    const py = findPython();
    if (py && IS_WIN) list.push(path.join(path.dirname(py), 'Scripts'));
    return [...new Set(list)];
}

function findSh() {
    return which('sh', IS_WIN ? ['C:\\Program Files\\Git\\bin', 'C:\\Program Files\\Git\\usr\\bin'] : []);
}

function findBrowser() {
    const c = IS_WIN ? [
        'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
        'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
        'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
        path.join(os.homedir(), 'AppData', 'Local', 'Google', 'Chrome', 'Application', 'chrome.exe'),
    ] : [
        '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
        '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
        '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
    ];
    return c.find((p) => fs.existsSync(p)) || '';
}

/** Chạy lệnh, gom stdout/stderr. Không ném lỗi: trả về { code, out, err }. */
function run(cmd, args, opts = {}) {
    return new Promise((resolve) => {
        let out = '', err = '';
        let child;
        try {
            child = cp.spawn(cmd, args, { cwd: opts.cwd, env: opts.env || process.env, windowsHide: true });
        } catch (e) {
            resolve({ code: -1, out: '', err: String(e && e.message || e) });
            return;
        }
        const timer = opts.timeout ? setTimeout(() => killTree(child.pid), opts.timeout) : null;
        child.stdout.on('data', (d) => { out += d; if (out.length > 4e6) out = out.slice(-2e6); });
        child.stderr.on('data', (d) => { err += d; if (err.length > 4e6) err = err.slice(-2e6); });
        child.on('error', (e) => { err += String(e && e.message || e); });
        child.on('close', (code) => { if (timer) clearTimeout(timer); resolve({ code, out, err }); });
        if (opts.onSpawn) opts.onSpawn(child);
    });
}

function killTree(pid) {
    if (!pid) return;
    try {
        if (IS_WIN) cp.spawnSync('taskkill', ['/pid', String(pid), '/T', '/F'], { windowsHide: true });
        else process.kill(-pid, 'SIGTERM');
    } catch (e) {
        try { process.kill(pid); } catch (e2) { /* bỏ qua */ }
    }
}

/** Thư mục không copy sang project mới (tính từ gốc base). */
const COPY_SKIP_ROOT = new Set(['library', 'temp', 'build', 'profiles', 'local', '.git', 'funplay-cocos-mcp.config.json']);
const COPY_SKIP_REL = new Set(['extensions/playable-factory']);

/** Copy base sang project mới (chỉ đọc base). Bất đồng bộ để không đứng editor (~250 MB có node_modules). */
async function copyBase(base, out) {
    fs.mkdirSync(out, { recursive: true });
    await fs.promises.cp(base, out, {
        recursive: true,
        errorOnExist: false,
        force: false,
        filter: (src) => {
            const rel = path.relative(base, src).split(path.sep).join('/');
            if (!rel) return true;
            if (COPY_SKIP_ROOT.has(rel.split('/')[0])) return false;
            if (COPY_SKIP_REL.has(rel)) return false;
            return true;
        },
    });
}

/** Đường dẫn dạng luật quyền của Claude Code: //f/Git/Abc (đã thử trên Windows). */
function ruleAbs(p) {
    let s = path.resolve(p).split(path.sep).join('/');
    const m = /^([A-Za-z]):\/(.*)$/.exec(s);
    if (m) s = '/' + m[1].toLowerCase() + '/' + m[2];
    return '/' + s.replace(/\/+$/, '');
}

/** p nằm trong (hoặc bằng) dir? */
function isInside(p, dir) {
    const r = path.relative(path.resolve(dir), path.resolve(p));
    return r === '' || (!r.startsWith('..') && !path.isAbsolute(r));
}

/** Đổi đường dẫn dạng 8.3 (HUUKHA~1) sang dạng dài: Claude Code coi dạng 8.3 là đáng ngờ và chặn ghi. */
function longPath(p) {
    let cur = path.resolve(p);
    const rest = [];
    while (!fs.existsSync(cur)) {
        const parent = path.dirname(cur);
        if (parent === cur) return path.resolve(p);
        rest.unshift(path.basename(cur));
        cur = parent;
    }
    try { cur = fs.realpathSync.native(cur); } catch (e) { /* giữ nguyên */ }
    return path.join(cur, ...rest);
}

function isDirEmpty(dir) {
    try { return fs.readdirSync(dir).length === 0; } catch (e) { return true; }
}

function readJson(file, def) {
    try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch (e) { return def; }
}

function writeJson(file, obj) {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, JSON.stringify(obj, null, 2));
}

function uuid() {
    return require('crypto').randomUUID();
}

function safeName(s) {
    return String(s || '').trim().replace(/[^A-Za-z0-9_.-]+/g, '_').replace(/^_+|_+$/g, '') || 'NewPlayable';
}

module.exports = {
    IS_WIN, which, findClaude, findFfmpeg, findPython, toolDirs, findSh, findBrowser, run, killTree,
    copyBase, ruleAbs, isInside, longPath, isDirEmpty, readJson, writeJson, uuid, safeName,
};
