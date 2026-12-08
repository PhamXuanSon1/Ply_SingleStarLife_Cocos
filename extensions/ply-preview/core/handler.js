'use strict';
/*
 * Lõi Ply Preview: một request handler dùng chung cho 2 cách chạy.
 *  - Trong Cocos Creator: gắn vào server preview của editor (cổng 7456) dưới tiền tố /ply-preview
 *    qua contributions.server, nên điện thoại cùng mạng LAN mở được như QR preview của Cocos.
 *  - Độc lập (cli.js): server Node riêng, tiền tố rỗng, cho UA không cài Cocos.
 * Không dùng package ngoài. Chạy được trên Node của Creator (Electron) và Node >= 16.
 */
const fs = require('fs');
const path = require('path');
const os = require('os');
const http = require('http');
const vm = require('vm');
const { scanRoot, normalizeChannel, SKIP_DIRS, looksLikePlayable, zipEntryOf } = require('./scan');
const zip = require('./zip');
const sizes = require('./sizes');

const PUBLIC = path.join(__dirname, '..', 'public');
const REVIEW_FILE = 'ply-preview-review.json';
const STATIC = { '/app.js': 'app.js', '/style.css': 'style.css', '/favicon.svg': 'favicon.svg', '/vendor/qrcode.js': 'vendor/qrcode.js' };

const MIME = {
    '.html': 'text/html; charset=utf-8', '.htm': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
    '.mjs': 'text/javascript; charset=utf-8', '.json': 'application/json; charset=utf-8', '.css': 'text/css; charset=utf-8',
    '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.gif': 'image/gif',
    '.svg': 'image/svg+xml', '.ico': 'image/x-icon', '.mp3': 'audio/mpeg', '.ogg': 'audio/ogg', '.wav': 'audio/wav',
    '.m4a': 'audio/mp4', '.mp4': 'video/mp4', '.webm': 'video/webm', '.wasm': 'application/wasm', '.txt': 'text/plain; charset=utf-8',
    '.ttf': 'font/ttf', '.otf': 'font/otf', '.woff': 'font/woff', '.woff2': 'font/woff2', '.bin': 'application/octet-stream',
};
const mimeOf = (p) => MIME[path.extname(p).toLowerCase()] || 'application/octet-stream';

const UA = {
    iPhone: 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1',
    iPad: 'Mozilla/5.0 (iPad; CPU OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1',
    android: (model) => 'Mozilla/5.0 (Linux; Android 14; ' + model + ') AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36',
};

/** U+2028/U+2029 hợp lệ trong JSON nhưng phá chuỗi JS inline. Viết bằng fromCharCode để tránh lẫn escape. */
const LINE_SEP_RE = new RegExp('[' + String.fromCharCode(0x2028, 0x2029) + ']', 'g');
const BS = String.fromCharCode(92);
function inlineJson(obj) {
    return JSON.stringify(obj).replace(/</g, BS + 'u003c').replace(LINE_SEP_RE, (c) => BS + 'u' + c.charCodeAt(0).toString(16));
}

// ---------------------------------------------------------------- QR (dùng bản browser của thư viện qrcode, chạy trong vm)
let qrLib = null;
function qrSvg(text) {
    if (!qrLib) {
        const ctx = {};
        vm.createContext(ctx);
        vm.runInContext(fs.readFileSync(path.join(PUBLIC, 'vendor', 'qrcode.js'), 'utf8') + ';this.QRCode=QRCode;', ctx);
        qrLib = ctx.QRCode;
    }
    return new Promise((resolve, reject) => {
        qrLib.toString(text, { type: 'svg', margin: 2, errorCorrectionLevel: 'M' }, (err, svg) => (err ? reject(err) : resolve(svg)));
    });
}

// ---------------------------------------------------------------- tiện ích HTTP
function send(req, res, code, body, type, extra) {
    const buf = Buffer.isBuffer(body) ? body : Buffer.from(String(body), 'utf8');
    // Server của Cocos có thể bật CORS toàn cục: không cho trang web lạ đọc dữ liệu của Ply Preview
    try { ['Access-Control-Allow-Origin', 'Access-Control-Allow-Credentials', 'Access-Control-Allow-Headers'].forEach((h) => res.removeHeader(h)); } catch (e) { /* bỏ qua */ }
    res.writeHead(code, Object.assign({ 'Content-Type': type || 'text/plain; charset=utf-8', 'Content-Length': buf.length, 'Cache-Control': 'no-store' }, extra || {}));
    res.end(req.method === 'HEAD' ? undefined : buf);
}
const sendJson = (req, res, obj, code) => send(req, res, code || 200, JSON.stringify(obj), MIME['.json']);

function sendFile(req, res, abs) {
    if (!abs) return send(req, res, 403, 'Đường dẫn không hợp lệ');
    fs.readFile(abs, (err, buf) => {
        if (err) return send(req, res, 404, 'Không tìm thấy: ' + path.basename(abs));
        send(req, res, 200, buf, mimeOf(abs));
    });
}

/** Đường dẫn con nằm trong base (chặn ../ và đường dẫn tuyệt đối) */
function safeJoin(base, sub) {
    const p = path.resolve(base, sub);
    const rel = path.relative(base, p);
    if (!rel || rel.startsWith('..') || path.isAbsolute(rel)) return null;
    return p;
}

function readBody(req, limit) {
    // Server của Cocos (express) có thể đã đọc sẵn body (body-parser đặt req._body = true)
    if (req.body && typeof req.body === 'object' && !Buffer.isBuffer(req.body) && (req._body === true || Object.keys(req.body).length)) return Promise.resolve(req.body);
    return new Promise((resolve, reject) => {
        let size = 0;
        const chunks = [];
        req.on('data', (c) => {
            size += c.length;
            if (size > limit) { reject(new Error('Body quá lớn')); req.destroy(); return; }
            chunks.push(c);
        });
        req.on('end', () => {
            try { resolve(chunks.length ? JSON.parse(Buffer.concat(chunks).toString('utf8')) : {}); } catch (e) { reject(e); }
        });
        req.on('error', reject);
    });
}

function isLoopback(req) {
    const a = String((req.socket && req.socket.remoteAddress) || '').replace(/^::ffff:/, '');
    // Mở bằng IP LAN của chính máy này (link gửi được cho máy khác) vẫn tính là máy chạy tool
    return a === '127.0.0.1' || a === '::1' || lanIps().includes(a);
}

/** Host hợp lệ: localhost / 127.0.0.1 / IP LAN của máy (chặn DNS rebinding) */
function hostOk(req) {
    const host = String(req.headers.host || '').replace(/:\d+$/, '').replace(/^\[|\]$/g, '').toLowerCase();
    if (!host) return true;
    return host === 'localhost' || host === '127.0.0.1' || host === '::1' || lanIps().includes(host);
}

/** Thao tác ghi chỉ nhận từ chính trang Ply Preview: Origin (nếu có) phải trùng Host */
function sameOrigin(req) {
    const origin = req.headers.origin;
    if (!origin || origin === 'null') return !origin;
    try { return new URL(origin).host === req.headers.host; } catch (e) { return false; }
}

function cleanPath(p) {
    return String(p || '').trim().replace(/^["']+|["']+$/g, '').trim();
}

function lanIps() {
    const out = [];
    const nets = os.networkInterfaces();
    for (const name of Object.keys(nets)) {
        for (const n of nets[name] || []) {
            if ((n.family === 'IPv4' || n.family === 4) && !n.internal && !/^169\.254\./.test(n.address)) out.push(n.address);
        }
    }
    const rank = (ip) => (/^192\.168\./.test(ip) ? 0 : /^10\./.test(ip) ? 1 : /^172\.(1[6-9]|2\d|3[01])\./.test(ip) ? 2 : 3);
    return out.sort((a, b) => rank(a) - rank(b));
}

function httpGet(url) {
    return new Promise((resolve, reject) => {
        const r = http.get(url, { headers: { 'Accept': 'text/html' } }, (res) => {
            const chunks = [];
            res.on('data', (c) => chunks.push(c));
            res.on('end', () => resolve({ status: res.statusCode, body: Buffer.concat(chunks) }));
        });
        r.on('error', reject);
        r.setTimeout(8000, () => { r.destroy(new Error('Hết thời gian chờ')); });
    });
}

// ---------------------------------------------------------------- chèn shim

function buildCfg(base, q) {
    const cfg = Object.assign({ emulate: false, os: '', ua: '', platform: '', dpr: 0, touch: false, back: q.get('back') === '1' }, base);
    const osName = q.get('os');
    if (osName === 'ios' || osName === 'android') {
        const model = (q.get('model') || '').replace(/[^\w .\-]/g, '').slice(0, 40);
        cfg.emulate = true;
        cfg.os = osName;
        if (osName === 'ios') {
            const ipad = /ipad/i.test(model);
            cfg.ua = ipad ? UA.iPad : UA.iPhone;
            cfg.platform = ipad ? 'iPad' : 'iPhone';
        } else {
            cfg.ua = UA.android(model || 'Pixel 8');
            cfg.platform = 'Linux armv8l';
        }
        const dpr = parseFloat(q.get('dpr'));
        cfg.dpr = dpr > 0 && dpr <= 4 ? dpr : 0;
        cfg.touch = q.get('touch') === '1';
    }
    return cfg;
}

function shimTag(cfg, extraHead) {
    const shim = fs.readFileSync(path.join(PUBLIC, 'shim.js'), 'utf8');
    return Buffer.from((extraHead || '') + '<script>window.__PLY_CFG=' + inlineJson(cfg) + ';</script><script>' + shim + '\n</script>', 'utf8');
}

/**
 * Chèn cấu hình + shim ngay sau <head>, thay thẻ <script src> trỏ ra ngoài (SDK của network, mraid.js) bằng comment
 * vì shim đã giả lập các API đó. Làm trên chuỗi latin1 để giữ nguyên từng byte của payload base122.
 */
/** SDK của network mà shim đã giả lập: thay thẻ script của chúng. Script ngoài khác giữ nguyên để bị báo là request ngoài. */
const KNOWN_SDK = /(^|\/)mraid\.js(\?|$)|exitapi\.js|playable-sdk\.js|lunalabs\.io|unsdk\.js|bgy-mraid|playable-sdk/i;

function injectHtml(buf, cfgBase, q, opt) {
    let html = buf.toString('latin1');
    const removed = [];
    if (!opt || opt.removeExternal !== false) {
        html = html.replace(/<script\b[^>]*?\bsrc\s*=\s*(["'])([^"']+)\1[^>]*>\s*<\/script>/gi, (m, quote, src) => {
            if (KNOWN_SDK.test(src) && (/^(https?:)?\/\//i.test(src) || /(^|\/)mraid\.js(\?|$)/i.test(src))) {
                removed.push(src);
                return '<!-- ply-preview: removed ' + src.replace(/--/g, '') + ' -->';
            }
            return m;
        });
    }
    const cfg = buildCfg(Object.assign({}, cfgBase, { removed }), q);
    const tag = shimTag(cfg, opt && opt.extraHead);
    let at = -1;
    for (const re of [/<head\b[^>]*>/i, /<html\b[^>]*>/i, /<!doctype[^>]*>/i]) {
        const m = re.exec(html);
        if (m) { at = m.index + m[0].length; break; }
    }
    if (at < 0) at = 0;
    return Buffer.concat([Buffer.from(html.slice(0, at), 'latin1'), tag, Buffer.from(html.slice(at), 'latin1')]);
}

/** CSS chèn vào trang preview của Cocos: ẩn thanh công cụ, cho game chiếm hết khung */
const COCOS_PREVIEW_HEAD = '<base href="/"><style id="ply-preview-css">' +
    'body>.toolbar{display:none!important}' +
    'html,body{margin:0!important;padding:0!important;width:100%!important;height:100%!important;overflow:hidden!important;background:#000!important}' +
    '</style>';

// ---------------------------------------------------------------- handler

/**
 * @param {object} opts
 * @param {string} opts.root            thư mục tổng ban đầu
 * @param {string} [opts.prefix]        tiền tố URL, ví dụ '/ply-preview' khi chạy trong Cocos
 * @param {'cocos'|'standalone'} [opts.mode]
 * @param {boolean} [opts.lan]          độc lập: server có mở cho LAN không
 * @param {string} [opts.project]       đường dẫn project Cocos (chế độ cocos)
 * @param {(root:string)=>void} [opts.onRootChange]
 * @param {object} [opts.initialVars]               biến đang chỉnh (PlyVars) đã lưu lần trước
 * @param {(vars:object)=>void} [opts.onVarsChange]
 */
function createPlyPreview(opts) {
    const prefix = (opts.prefix || '').replace(/\/+$/, '');
    const mode = opts.mode || 'standalone';
    const state = { root: path.resolve(opts.root || process.cwd()), items: new Map(), groups: [], warnings: [], scannedAt: 0, scanMs: 0, reports: [], vars: Object.assign({}, opts.initialVars || {}), varsSchema: opts.initialVarsSchema || null };
    /** Điện thoại thật đã mở Ply Preview (qua QR) tự báo thông tin màn hình */
    function addReport(b, req) {
        const num = (v, lo, hi) => { const n = Number(v); return Number.isFinite(n) && n >= lo && n <= hi ? Math.round(n * 100) / 100 : 0; };
        const r = {
            ua: String(b.ua || '').slice(0, 300),
            platform: String(b.platform || '').slice(0, 40),
            w: num(b.w, 100, 4000), h: num(b.h, 100, 4000), dpr: num(b.dpr, 0.5, 6),
            sw: num(b.sw, 100, 4000), sh: num(b.sh, 100, 4000),
            touch: num(b.maxTouch, 0, 20), orientation: String(b.orientation || '').slice(0, 30),
            safe: String(b.safe || '').slice(0, 60),
            // Thông tin Cocos thấy trên máy đó (cc.sys, cc.view, cc.screen, GPU): chỉ nhận chuỗi ngắn
            cc: b.cc && typeof b.cc === 'object' ? Object.keys(b.cc).slice(0, 20).reduce((o, k) => { o[String(k).slice(0, 20)] = String(b.cc[k]).slice(0, 100); return o; }, {}) : null,
            ip: String((req.socket && req.socket.remoteAddress) || '').replace(/^::ffff:/, ''),
            at: Date.now(),
        };
        if (!r.w || !r.h) return null;
        const ios = /iPhone|iPad|iPod/i.test(r.ua);
        const m = /Android [0-9.]+; ([^;)]+)/.exec(r.ua);
        r.os = ios ? 'ios' : /Android/i.test(r.ua) ? 'android' : 'other';
        r.name = (ios ? (/iPad/i.test(r.ua) ? 'iPad' : 'iPhone') : m ? m[1].trim() : r.os === 'android' ? 'Android' : 'Thiết bị') +
            ' ' + Math.min(r.sw || r.w, r.sh || r.h) + '×' + Math.max(r.sw || r.w, r.sh || r.h) + ' @' + r.dpr;
        r.key = r.name + '|' + r.ua;
        const prev = state.reports.find((x) => x.key === r.key);
        if (!r.cc && prev && prev.cc) r.cc = prev.cc; // báo lại không kèm cc thì giữ cc cũ
        state.reports = [r].concat(state.reports.filter((x) => x.key !== r.key)).slice(0, 12);
        return r;
    }

    function rescan() {
        const r = opts.scan ? opts.scan(state.root) : scanRoot(state.root);
        state.items = new Map(r.items.map((i) => [i.id, i]));
        state.groups = r.groups;
        state.warnings = r.warnings;
        state.scanMs = r.scanMs;
        state.scannedAt = Date.now();
        // changedAt chỉ đổi khi danh sách / dung lượng / thời gian sửa thật sự khác: trang chỉ tải lại khi cần
        const sig = r.items.map((i) => i.id + ':' + i.size + ':' + i.mtime).sort().join('|') + '#' + r.warnings.length;
        if (sig !== state.sig) { state.sig = sig; state.changedAt = state.scannedAt; }
        ensureWatch();
    }

    // ---------------------------------------------------------------- tự quét khi thư mục tổng đổi (build xong)
    // fs.watch (đệ quy trên Windows / macOS); nền không hỗ trợ hoặc ổ mạng lỗi thì quét định kỳ, chỉ khi có trang đang mở.
    let watcher = null, watchedRoot = '', pollTimer = null, debounce = null, lastClientAt = 0;
    function unwatch() {
        if (watcher) { try { watcher.close(); } catch (e) { /* bỏ qua */ } watcher = null; }
        if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
        clearTimeout(debounce);
        watchedRoot = '';
    }
    function onFsChange(name) {
        if (name) {
            const parts = String(name).split(/[\\/]/);
            if (parts[parts.length - 1].toLowerCase() === REVIEW_FILE) return; // file duyệt do tool tự ghi
            // Thư mục lúc quét cũng bỏ qua (library, temp, node_modules, .git…): editor ghi liên tục vào đây
            if (parts.slice(0, -1).some((d) => d.startsWith('.') || SKIP_DIRS.has(d.toLowerCase()))) return;
        }
        clearTimeout(debounce);
        // Builder ghi nhiều file liên tiếp: đợi yên 1,5 s rồi mới quét
        debounce = setTimeout(() => { try { rescan(); } catch (e) { /* bỏ qua */ } }, 1500);
    }
    function ensureWatch() {
        if (opts.watch === false || watchedRoot === state.root) return;
        unwatch();
        watchedRoot = state.root;
        state.watchMode = '';
        if (!fs.existsSync(state.root)) return;
        try {
            watcher = fs.watch(state.root, { recursive: true }, (ev, name) => onFsChange(name));
            watcher.on('error', () => { if (watcher) { try { watcher.close(); } catch (e) { /* bỏ qua */ } watcher = null; } startPoll(); });
            state.watchMode = 'watch';
        } catch (e) {
            startPoll();
        }
    }
    function startPoll() {
        if (pollTimer) return;
        state.watchMode = 'poll';
        pollTimer = setInterval(() => { if (Date.now() - lastClientAt < 15000) { try { rescan(); } catch (e) { /* bỏ qua */ } } }, 5000);
        if (pollTimer.unref) pollTimer.unref();
    }

    function setRoot(abs) {
        state.root = path.resolve(abs);
        rescan();
        if (opts.onRootChange) { try { opts.onRootChange(state.root); } catch (e) { /* bỏ qua */ } }
    }

    const reviewPath = () => opts.reviewPath || path.join(state.root, REVIEW_FILE);
    /** Thư mục tổng cố định (tool thư viện): không đổi / duyệt thư mục từ giao diện */
    const canChangeRoot = (req) => !opts.lockRoot && isLoopback(req);
    /** Đọc file duyệt. Trả { data, error }: file hỏng thì báo lỗi chứ không coi là rỗng (tránh ghi đè mất dữ liệu). */
    function readReviewFile() {
        const f = reviewPath();
        let text;
        try { text = fs.readFileSync(f, 'utf8'); } catch (e) { return { data: { version: 1, items: {} } }; }
        try {
            const data = JSON.parse(text.charCodeAt(0) === 0xFEFF ? text.slice(1) : text);
            if (!data || typeof data !== 'object') throw new Error('không phải object');
            if (!data.items || typeof data.items !== 'object') data.items = {};
            return { data };
        } catch (e) {
            return { data: { version: 1, items: {} }, error: REVIEW_FILE + ' bị lỗi (' + e.message + '). Sửa hoặc xoá file rồi thử lại.' };
        }
    }

    function lanBases(req) {
        if (mode === 'standalone' && !opts.lan) return [];
        const port = req.socket && req.socket.localPort;
        return lanIps().map((ip) => 'http://' + ip + ':' + port + prefix + '/');
    }

    function servePlay(req, res, id, rest, q) {
        const item = state.items.get(id);
        if (!item) return send(req, res, 404, 'Không tìm thấy bản này. Bấm "Quét lại" trong Ply Preview.');
        const abs = path.join(state.root, item.rel);
        // Kênh không đọc được từ tên file: giả lập như kênh người dùng chọn (?ch=), mặc định AppLovin (MRAID)
        const guessed = !item.channel;
        const ch = item.channel || normalizeChannel(q.get('ch')) || 'AppLovin';
        const cfgBase = { id: item.id, channel: ch, channelGuessed: guessed, kind: item.kind, file: item.file, apiBase: prefix + '/api/' };
        // Không phục vụ file ẩn, file duyệt của tool, và tên lạ trên Windows (ADS "a:b", đuôi chấm/khoảng trắng)
        const blocked = (r) => /:/.test(r) || r.split(/[\\/]/).some((s) => s.startsWith('.') || /[. ]$/.test(s)) ||
            path.basename(r).toLowerCase() === REVIEW_FILE;
        try {
            if (item.kind === 'html') {
                if (!rest || rest === item.file || rest === 'index.html') return send(req, res, 200, injectHtml(fs.readFileSync(abs), cfgBase, q), MIME['.html']);
                if (blocked(rest)) return send(req, res, 403, 'Không phục vụ file này');
                return sendFile(req, res, safeJoin(path.dirname(abs), rest));
            }
            if (item.kind === 'dir') {
                if (!rest || rest === 'index.html') return send(req, res, 200, injectHtml(fs.readFileSync(path.join(abs, 'index.html')), cfgBase, q), MIME['.html']);
                if (blocked(rest)) return send(req, res, 403, 'Không phục vụ file này');
                return sendFile(req, res, safeJoin(abs, rest));
            }
            if (item.kind === 'zip') {
                const cd = zip.readCentral(abs);
                if (item.entry === undefined) Object.assign(item, zipEntryOf(cd));
                const pre = item.prefix || '';
                const entry = item.entry || pre + 'index.html';
                const wantsIndex = !rest || rest === 'index.html' || pre + rest === entry;
                const name = wantsIndex ? entry : pre + rest;
                if (name.split('/').some((s) => s === '..')) return send(req, res, 403, 'Đường dẫn không hợp lệ');
                const ent = cd.entries.get(name);
                if (!ent) return send(req, res, 404, 'Zip không có file: ' + name);
                const data = zip.readEntry(abs, ent);
                if (wantsIndex) return send(req, res, 200, injectHtml(data, cfgBase, q), MIME['.html']);
                return send(req, res, 200, data, mimeOf(name));
            }
        } catch (e) {
            return send(req, res, 500, 'Lỗi đọc file: ' + e.message);
        }
        return send(req, res, 404, 'Không tìm thấy');
    }

    /** Preview scene đang mở trong Cocos (chỉ chế độ cocos): lấy trang preview gốc, chèn shim + CSS toàn màn hình */
    /** Request đang đi qua server dự phòng của extension (không phải server preview của Cocos) */
    const viaFallback = (req) => !!(api.fallbackPort && req.socket && req.socket.localPort === api.fallbackPort);
    const cocosAvailable = (req) => mode === 'cocos' && !viaFallback(req);

    async function serveGame(req, res, q) {
        if (!cocosAvailable(req)) return send(req, res, 404, 'Preview scene chỉ có khi Ply Preview chạy trên server preview của Cocos Creator');
        const port = req.socket && req.socket.localPort;
        let r;
        try { r = await httpGet('http://127.0.0.1:' + port + '/'); } catch (e) { return send(req, res, 502, 'Không lấy được trang preview của Cocos: ' + e.message); }
        if (r.status !== 200) return send(req, res, 502, 'Trang preview của Cocos trả về ' + r.status);
        const ch = normalizeChannel(q.get('ch')) || 'AppLovin';
        // vars: giá trị đang chỉnh trên tab Biến, PlyVars gán trước onLoad (cả trên điện thoại mở qua QR)
        const cfgBase = { id: '__cocos', channel: ch, kind: 'cocos', file: 'Preview Cocos', cocosPreview: true, apiBase: prefix + '/api/', vars: state.vars };
        // Chọn thiết bị của toolbar preview (đã ẩn) để game chiếm hết khung:
        //  - giả lập điện thoại (touch=1): "Full Screen", Cocos coi là máy mobile nên lấy đúng kích thước khung;
        //  - Desktop / mở thẳng: "Webpage Full Screen" lấy kích thước cửa sổ ("Full Screen" trên máy tính rơi về 960×640).
        //    Khi cửa sổ đổi cỡ, shim gán lại cc.screen.windowSize (preview của Cocos không tự làm cho chế độ này).
        const device = q.get('touch') === '1' ? 'FullScreen' : 'WebpageFullScreen';
        const page = Buffer.from(r.body.toString('utf8').replace(/(id="view-select"[^>]*?\bvalue=")[^"]*(")/, '$1' + device + '$2'), 'utf8');
        return send(req, res, 200, injectHtml(page, cfgBase, q, { removeExternal: false, extraHead: COCOS_PREVIEW_HEAD }), MIME['.html']);
    }

    function browse(p) {
        if (!p) {
            if (process.platform === 'win32') {
                const drives = [];
                for (let c = 65; c <= 90; c++) {
                    const d = String.fromCharCode(c) + ':\\';
                    try { if (fs.existsSync(d)) drives.push({ name: d, path: d }); } catch (e) { /* bỏ qua */ }
                }
                return { path: '', parent: null, dirs: drives, playableFiles: 0 };
            }
            p = '/';
        }
        let abs = path.resolve(p);
        // Dán đường dẫn file: mở thư mục chứa nó
        try { if (fs.statSync(abs).isFile()) abs = path.dirname(abs); } catch (e) { throw new Error('Không tìm thấy: ' + p); }
        const ents = fs.readdirSync(abs, { withFileTypes: true });
        const byName = (a, b) => a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: 'base' });
        const dirs = ents.filter((e) => e.isDirectory() && !e.name.startsWith('.') && !e.name.startsWith('$'))
            .map((e) => {
                const system = SKIP_DIRS.has(e.name.toLowerCase());
                const d = { name: e.name, path: path.join(abs, e.name), system };
                if (!system) d.count = countPlayables(d.path);
                return d;
            })
            // Thư mục có bản build lên đầu, thư mục hệ thống (library, temp…) xuống cuối
            .sort((a, b) => (a.system - b.system) || ((b.count > 0) - (a.count > 0)) || byName(a, b));
        const parent = path.dirname(abs);
        const files = countPlayables(abs, 0);
        return { path: abs, parent: parent === abs ? (process.platform === 'win32' ? '' : null) : parent, dirs, playableFiles: files, suggest: suggestRoots() };
    }

    /** Đếm nhanh số file playable (html / zip) trong thư mục, sâu tối đa maxDepth cấp, bỏ thư mục hệ thống */
    function countPlayables(dir, maxDepth) {
        const limitDepth = maxDepth === undefined ? 3 : maxDepth;
        let n = 0, visited = 0;
        const walk = (d, depth) => {
            if (n >= 99 || visited > 1500) return;
            let list;
            try { list = fs.readdirSync(d, { withFileTypes: true }); } catch (e) { return; }
            for (const e of list) {
                if (++visited > 1500 || n >= 99) return;
                const p = path.join(d, e.name);
                if (e.isDirectory()) {
                    if (depth < limitDepth && !e.name.startsWith('.') && !SKIP_DIRS.has(e.name.toLowerCase())) walk(p, depth + 1);
                } else if (e.isFile()) {
                    if (/\.zip$/i.test(e.name)) n++;
                    else if (/\.html?$/i.test(e.name)) { try { if (looksLikePlayable(p, fs.statSync(p))) n++; } catch (er) { /* bỏ qua */ } }
                }
            }
        };
        walk(dir, 0);
        return n;
    }

    /** Gợi ý nhanh: build/playable của project, thư mục build, thư mục project */
    function suggestRoots() {
        const out = [];
        const add = (label, p) => { try { if (p && fs.statSync(p).isDirectory() && !out.some((x) => x.path === p)) out.push({ label, path: p }); } catch (e) { /* bỏ qua */ } };
        if (opts.project) {
            add('build/playable của project', path.join(opts.project, 'build', 'playable'));
            add('build của project', path.join(opts.project, 'build'));
            add('Thư mục project', opts.project);
        }
        return out;
    }

    /** Thao tác ghi: POST JSON, hoặc GET kèm header X-Ply-Request (dự phòng khi server ngoài chỉ định tuyến GET) */
    async function writeParams(req, url) {
        if (!sameOrigin(req)) throw Object.assign(new Error('Chỉ nhận yêu cầu từ trang Ply Preview'), { code: 403 });
        if (req.method === 'POST') {
            // Bắt buộc JSON: trang ở origin khác muốn gửi JSON thì trình duyệt phải hỏi trước (preflight) và bị chặn
            if (!/application\/json/i.test(String(req.headers['content-type'] || ''))) throw Object.assign(new Error('Cần Content-Type: application/json'), { code: 415 });
            return readBody(req, 64 * 1024);
        }
        if (req.headers['x-ply-request'] !== '1') throw Object.assign(new Error('Thiếu header X-Ply-Request'), { code: 400 });
        const o = {};
        url.searchParams.forEach((v, k) => { o[k] = v; });
        return o;
    }

    async function handle(req, res, next) {
        let url;
        try { url = new URL(req.originalUrl || req.url || '/', 'http://localhost'); } catch (e) { return send(req, res, 400, 'URL hỏng'); }
        let p = url.pathname;
        if (prefix) {
            if (p !== prefix && !p.startsWith(prefix + '/')) { if (next) return next(); return send(req, res, 404, 'Không tìm thấy'); }
            if (p === prefix) { res.writeHead(302, { Location: prefix + '/' + url.search }); return res.end(); }
            p = p.slice(prefix.length);
        }
        if (!hostOk(req)) return send(req, res, 403, 'Host không hợp lệ');
        try {
            if (req.method === 'GET' || req.method === 'HEAD') {
                if (p === '/' || p === '/index.html') return sendFile(req, res, path.join(PUBLIC, 'index.html'));
                if (STATIC[p]) return sendFile(req, res, path.join(PUBLIC, STATIC[p]));
                if (p === '/favicon.ico') return send(req, res, 204, '');
                if (p === '/api/ping') return sendJson(req, res, { ok: true, mode, prefix });
                // Trang hỏi định kỳ: có bản mới / bản đổi không (không quét lại, chỉ đọc kết quả của lần quét gần nhất)
                if (p === '/api/changes') {
                    lastClientAt = Date.now();
                    if (!state.scannedAt) rescan();
                    return sendJson(req, res, { changedAt: state.changedAt || 0, watch: state.watchMode || '' });
                }
                if (p === '/api/sizes') {
                    const item = state.items.get(url.searchParams.get('id') || '');
                    if (!item) return sendJson(req, res, { error: 'Không tìm thấy bản này' }, 404);
                    return sendJson(req, res, sizes.analyze(item, path.join(state.root, item.rel)));
                }
                if (p === '/api/state') {
                    if (opts.library) {
                        if (url.searchParams.get('rescan') === '1' && opts.library.refresh) opts.library.refresh(url.searchParams.get('game') || '');
                    } else if (url.searchParams.get('rescan') === '1' || !state.scannedAt) rescan();
                    if (!state.scannedAt) rescan();
                    const rf = readReviewFile();
                    let groups = state.groups, game = '';
                    if (opts.library) {
                        game = url.searchParams.get('game') || '';
                        const want = url.searchParams.get('item');
                        if (!game && want && state.items.get(want)) game = state.items.get(want).game || '';
                        groups = game ? state.groups.filter((g) => g.game === game) : [];
                    }
                    return sendJson(req, res, {
                        library: opts.library ? { games: opts.library.games(), game, status: opts.library.status ? opts.library.status() : '' } : null,
                        mode: viaFallback(req) ? 'fallback' : mode, root: state.root, rootExists: fs.existsSync(state.root), lan: lanBases(req),
                        canChangeRoot: canChangeRoot(req), canNativePick: !!opts.pickFolder && canChangeRoot(req), scannedAt: state.scannedAt, changedAt: state.changedAt || 0, scanMs: state.scanMs,
                        groups, warnings: rf.error ? state.warnings.concat(rf.error) : state.warnings, review: rf.data.items,
                        cocos: cocosAvailable(req) ? { project: opts.project ? path.basename(opts.project) : '' } : null,
                        reports: state.reports,
                    });
                }
                if (p === '/api/reports') return sendJson(req, res, { reports: state.reports });
                if (p === '/api/vars') return sendJson(req, res, { vars: state.vars, schema: state.varsSchema });
                if (p === '/api/browse') {
                    if (!canChangeRoot(req)) return send(req, res, 403, 'Chỉ đổi thư mục từ máy chạy tool');
                    const bp = cleanPath(url.searchParams.get('path'));
                    if (/^\\\\/.test(bp)) return sendJson(req, res, { error: 'Không hỗ trợ đường dẫn mạng (\\\\máy\\thư mục)' }, 400);
                    try { return sendJson(req, res, browse(bp)); } catch (e) { return sendJson(req, res, { error: 'Không mở được thư mục: ' + bp }, 400); }
                }
                if (p === '/qr.svg') {
                    const text = (url.searchParams.get('text') || '').slice(0, 1000);
                    if (!text) return send(req, res, 400, 'Thiếu text');
                    try { return send(req, res, 200, await qrSvg(text), MIME['.svg']); } catch (e) { return send(req, res, 500, 'Không tạo được QR: ' + e.message); }
                }
                if (p === '/game' || p.startsWith('/game/')) {
                    if (p === '/game') { res.writeHead(302, { Location: prefix + '/game/' + url.search }); return res.end(); }
                    // Chỉ /game/ là trang preview; URL con (nếu có code tính theo location) chuyển về tài nguyên gốc của Cocos
                    if (p !== '/game/') { res.writeHead(302, { Location: p.slice('/game'.length) + url.search }); return res.end(); }
                    return serveGame(req, res, url.searchParams);
                }
                const m = /^\/play\/([\w-]+)(\/.*)?$/.exec(p);
                if (m) {
                    if (!m[2]) { res.writeHead(302, { Location: prefix + '/play/' + m[1] + '/' + url.search }); return res.end(); }
                    let rest;
                    try { rest = decodeURIComponent(m[2].slice(1)); } catch (e) { return send(req, res, 400, 'URL hỏng'); }
                    return servePlay(req, res, m[1], rest, url.searchParams);
                }
            }
            if (p === '/api/root' && (req.method === 'POST' || req.method === 'GET')) {
                if (!canChangeRoot(req)) return send(req, res, 403, 'Chỉ đổi thư mục từ máy chạy tool');
                const body = await writeParams(req, url);
                const raw = cleanPath(body.path);
                if (!raw || /^\\\\/.test(raw)) return sendJson(req, res, { error: 'Nhập đường dẫn thư mục trên máy này' }, 400);
                const abs = path.resolve(raw);
                let isDir = false;
                try { isDir = fs.statSync(abs).isDirectory(); } catch (e) { isDir = false; }
                if (!isDir) return sendJson(req, res, { error: 'Không tìm thấy thư mục: ' + raw }, 400);
                setRoot(abs);
                return sendJson(req, res, { ok: true, root: state.root });
            }
            if (p === '/api/pick-native' && req.method === 'POST') {
                if (!isLoopback(req) || !opts.pickFolder) return send(req, res, 403, 'Chỉ chọn thư mục từ máy chạy tool');
                await writeParams(req, url);
                let picked = null;
                try { picked = await opts.pickFolder(state.root); } catch (e) { return sendJson(req, res, { error: 'Không mở được hộp thoại: ' + e.message }, 500); }
                return sendJson(req, res, picked ? { path: picked } : { canceled: true });
            }
            if (p === '/api/vars' && req.method === 'POST') {
                // { set: { "Class.field": giá trị | null } } hoặc { reset: true }
                const body = await writeParams(req, url);
                if (body.reset === true) state.vars = {};
                const setv = body.set && typeof body.set === 'object' ? body.set : {};
                for (const id of Object.keys(setv).slice(0, 500)) {
                    if (!/^[A-Za-z0-9_$.]{1,200}$/.test(id)) continue;
                    const v = setv[id];
                    if (v === null) delete state.vars[id];
                    else if (['number', 'boolean', 'string'].includes(typeof v) || (v && typeof v === 'object' && !Array.isArray(v))) state.vars[id] = v;
                }
                if (opts.onVarsChange) { try { opts.onVarsChange(state.vars); } catch (e) { /* bỏ qua */ } }
                return sendJson(req, res, { ok: true, vars: state.vars });
            }
            // Danh sách biến (@plyVar) do shim gửi lên mỗi lần scene chạy: điện thoại vẽ bảng Biến từ đây mà không cần chạy scene
            if (p === '/api/vars-schema' && req.method === 'POST') {
                const body = await writeParams(req, url);
                const sc = body && body.schema;
                if (!sc || !Array.isArray(sc.fields) || sc.fields.length > 300) return sendJson(req, res, { error: 'schema không hợp lệ' }, 400);
                const fields = sc.fields.filter((f) => f && typeof f.id === 'string' && /^[A-Za-z0-9_$.]{1,200}$/.test(f.id));
                // Scene chạy lại với cùng danh sách biến (thường gặp): không ghi lại file cài đặt
                if (!state.varsSchema || JSON.stringify(state.varsSchema.fields) !== JSON.stringify(fields)) {
                    state.varsSchema = { version: 1, at: Date.now(), fields };
                    if (opts.onSchemaChange) { try { opts.onSchemaChange(state.varsSchema); } catch (e) { /* bỏ qua */ } }
                }
                return sendJson(req, res, { ok: true, count: state.varsSchema.fields.length });
            }
            if (p === '/api/device-report' && req.method === 'POST') {
                const body = await writeParams(req, url);
                const r = addReport(body || {}, req);
                return sendJson(req, res, r ? { ok: true, name: r.name } : { error: 'Thiếu kích thước màn hình' }, r ? 200 : 400);
            }
            if (p === '/api/review' && (req.method === 'POST' || req.method === 'GET')) {
                const body = await writeParams(req, url);
                const key = String(body.key || '').slice(0, 1000);
                if (!key || !state.groups.some((g) => g.key === key)) return sendJson(req, res, { error: 'Không có bản này trong thư mục tổng' }, 400);
                if (body.status && !['ok', 'fix', 'reject'].includes(body.status)) return sendJson(req, res, { error: 'Trạng thái không hợp lệ' }, 400);
                const rf = readReviewFile();
                if (rf.error) return sendJson(req, res, { error: rf.error }, 409);
                const data = rf.data;
                const status = body.status || '';
                const note = String(body.note || '').slice(0, 4000);
                if (!status && !note) delete data.items[key];
                else data.items[key] = { status, note, at: new Date().toISOString() };
                const file = reviewPath();
                try {
                    // Ghi ra file tạm rồi đổi tên: không để lại file ghi dở
                    const tmp = file + '.tmp';
                    fs.writeFileSync(tmp, JSON.stringify(data, null, 2), 'utf8');
                    fs.renameSync(tmp, file);
                } catch (e) {
                    return sendJson(req, res, { error: 'Không ghi được ' + REVIEW_FILE + ': ' + e.message }, 500);
                }
                return sendJson(req, res, { ok: true, item: data.items[key] || null });
            }
            if (next) return next();
            return send(req, res, 404, 'Không tìm thấy');
        } catch (e) {
            const code = e && e.code >= 400 && e.code < 600 ? e.code : 500;
            if (/\/api\//.test(p)) return sendJson(req, res, { error: e.message }, code);
            return send(req, res, code, 'Lỗi: ' + e.message);
        }
    }

    const api = { handle, rescan, setRoot, state, prefix, mode, fallbackPort: 0, close: unwatch };
    return api;
}

module.exports = { createPlyPreview, qrSvg, lanIps };
