'use strict';
/*
 * Quét một thư mục tổng, tìm các file playable và gom theo version.
 * Nhận 3 dạng: HTML đơn (*.html), zip có trang HTML (*.zip), thư mục có index.html.
 * Kênh lấy từ tên file/thư mục: AppLovin_X.html, X_AppLovin.html, X_Tiktok/...
 */
const fs = require('fs');
const path = require('path');
const zlib = require('zlib');
const crypto = require('crypto');
const zip = require('./zip');

const CHANNELS = [
    'UnityPlayworks', 'AppLovin', 'Unity', 'Google', 'Facebook', 'IronSource', 'Mintegral', 'Moloco',
    'TikTok', 'Liftoff', 'Vungle', 'MRAID', 'Chartboost', 'InMobi', 'Snapchat', 'PureHTML', 'Video',
    'OceanEngine', 'Pangle', 'Kuaishou', 'Kwai', 'Tencent', 'BIGO', 'MyTarget',
];
const ALIASES = { fb: 'Facebook', admob: 'Google', mtg: 'Mintegral', ironsrc: 'IronSource' };
const LOOKUP = new Map();
CHANNELS.forEach((c) => LOOKUP.set(c.toLowerCase(), c));
Object.keys(ALIASES).forEach((k) => LOOKUP.set(k, ALIASES[k]));

/** Thứ tự hiện kênh trong một version */
const ORDER = ['AppLovin', 'Unity', 'Google', 'Facebook', 'Mintegral', 'Moloco', 'TikTok', 'IronSource', 'Liftoff',
    'Vungle', 'MRAID', 'Chartboost', 'InMobi', 'Snapchat', 'Pangle', 'OceanEngine', 'Kuaishou', 'Kwai', 'Tencent',
    'BIGO', 'MyTarget', 'UnityPlayworks', 'Video', 'PureHTML'];

/** Kênh mở store bằng chính link trong PlayableSDK (docs/03 §2): thiếu link là lỗi */
const NEEDS_STORE = new Set(['AppLovin', 'Unity', 'MRAID', 'Chartboost', 'InMobi', 'Video']);

const MB = 1000 * 1000;
function limitFor(channel, kind) {
    const lim = { bytes: 5 * MB, maxFiles: 0, note: '' };
    if (channel === 'Facebook') {
        if (kind === 'html') { lim.bytes = 2 * MB; lim.note = 'Meta: HTML đơn nên dưới 2 MB (developer docs)'; }
        lim.maxFiles = 100;
    } else if (channel === 'Google') {
        lim.maxFiles = 512; lim.note = 'Google Ads: zip ≤ 5 MB, ≤ 512 file';
    } else if (channel === 'IronSource') {
        lim.note = 'ironSource Ads direct đã ngừng từ 30/4/2026';
    }
    return lim;
}

const SKIP_DIRS = new Set(['node_modules', '.git', 'library', 'temp', 'local', 'profiles', 'web-mobile',
    'web-desktop', 'settings', 'assets', 'extensions']);
const MAX_DEPTH = 6;
/** Dấu hiệu kỹ thuật của một trang playable (không dùng chữ chung chung như "cocos" để tránh nhận nhầm trang tài liệu) */
const PLAYABLE_MARK = /window\.__zip|__adapter_zip__|PlayableSDK|System\.import|GameCanvas|<canvas/i;

function idOf(rel) {
    // hex: chạy được cả Node 14 (Creator 3.6), base64url thì không
    return crypto.createHash('sha1').update(rel).digest('hex').slice(0, 12);
}

function escapeRe(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }

/** Chuẩn hoá tên kênh (không phân biệt hoa thường, nhận alias). Không có thì trả null. */
function normalizeChannel(name) {
    return LOOKUP.get(String(name || '').toLowerCase()) || null;
}

/** Tách kênh và tên version từ tên file (không đuôi). Ưu tiên token đầu và cuối (quy ước đặt tên), rồi mới tới giữa. */
function splitName(base) {
    const tokens = base.split(/[_\-.\s]+/).filter(Boolean);
    const order = tokens.length ? [0, tokens.length - 1].concat(tokens.map((_, i) => i).slice(1, -1)) : [];
    for (const i of order) {
        const t = tokens[i];
        const ch = LOOKUP.get(t.toLowerCase());
        if (!ch) continue;
        const re = new RegExp('(^|[_\\-.\\s])' + escapeRe(t) + '(?=$|[_\\-.\\s])', 'i');
        const version = base.replace(re, '').replace(/^[_\-.\s]+|[_\-.\s]+$/g, '');
        return { channel: ch, version: version || base };
    }
    return { channel: null, version: base };
}

function readHeadTail(abs, size) {
    const fd = fs.openSync(abs, 'r');
    try {
        const head = Buffer.alloc(Math.min(size, 128 * 1024));
        fs.readSync(fd, head, 0, head.length, 0);
        let tail = Buffer.alloc(0);
        if (size > head.length) {
            tail = Buffer.alloc(Math.min(size - head.length, 64 * 1024));
            fs.readSync(fd, tail, 0, tail.length, size - tail.length);
        }
        return head.toString('latin1') + tail.toString('latin1');
    } finally {
        fs.closeSync(fd);
    }
}

const htmlCache = new Map(); // abs -> { mtimeMs, size, ok }
function looksLikePlayable(abs, st) {
    const hit = htmlCache.get(abs);
    if (hit && hit.mtimeMs === st.mtimeMs && hit.size === st.size) return hit.ok;
    let ok = false;
    try { ok = PLAYABLE_MARK.test(readHeadTail(abs, st.size)); } catch (e) { ok = false; }
    htmlCache.set(abs, { mtimeMs: st.mtimeMs, size: st.size, ok });
    return ok;
}

/** Thư mục có index.html chỉ tính là playable khi tên có kênh hoặc index.html là trang game */
function isPlayableDir(dir) {
    if (splitName(path.basename(dir)).channel) return true;
    try {
        const p = path.join(dir, 'index.html');
        return PLAYABLE_MARK.test(readHeadTail(p, fs.statSync(p).size));
    } catch (e) {
        return false;
    }
}

const dirCache = new Map(); // dir -> { sig, stats }
/** Tổng dung lượng thư mục và ước lượng dung lượng khi nén zip (network nhận thư mục dạng zip) */
function dirStats(dir) {
    const files = [];
    let mtime = 0;
    const stack = [dir];
    while (stack.length && files.length < 5000) {
        const d = stack.pop();
        let ents;
        try { ents = fs.readdirSync(d, { withFileTypes: true }); } catch (e) { continue; }
        for (const e of ents) {
            const p = path.join(d, e.name);
            if (e.isDirectory()) stack.push(p);
            else if (e.isFile()) {
                try { const st = fs.statSync(p); files.push({ p, size: st.size, mtime: st.mtimeMs }); if (st.mtimeMs > mtime) mtime = st.mtimeMs; } catch (er) { /* bỏ qua */ }
            }
        }
    }
    const size = files.reduce((n, f) => n + f.size, 0);
    const sig = files.length + ':' + size + ':' + mtime;
    const hit = dirCache.get(dir);
    if (hit && hit.sig === sig) return hit.stats;
    let zipSize = 22;
    // Thư mục quá lớn thì không ước lượng nén (tránh treo editor), dùng kích thước thô
    if (size > 60 * MB || files.length > 3000) {
        const stats0 = { size, files: files.length, mtime, zipSize: size };
        dirCache.set(dir, { sig, stats: stats0 });
        return stats0;
    }
    for (const f of files) {
        const nameLen = Buffer.byteLength(path.relative(dir, f.p));
        let comp = f.size;
        try { comp = Math.min(f.size, zlib.deflateRawSync(fs.readFileSync(f.p), { level: 6 }).length); } catch (e) { /* giữ kích thước thô */ }
        zipSize += comp + 30 + 46 + 2 * nameLen;
    }
    const stats = { size, files: files.length, mtime, zipSize };
    dirCache.set(dir, { sig, stats });
    return stats;
}

/** Trang HTML của một zip: index.html nông nhất, không có thì file HTML nông nhất (zip Mintegral chỉ chứa <Name>.html) */
function zipEntryOf(cd) {
    let entry = null;
    for (const name of cd.entries.keys()) {
        if (!/(^|\/)index\.html?$/i.test(name) || name.split('/').length > 3) continue;
        if (entry === null || name.length < entry.length) entry = name;
    }
    if (entry === null) {
        const htmls = Array.from(cd.entries.keys()).filter((n) => /\.html?$/i.test(n) && n.split('/').length <= 2);
        htmls.sort((a, b) => a.split('/').length - b.split('/').length || a.length - b.length);
        entry = htmls[0] || null;
    }
    const prefix = entry && entry.includes('/') ? entry.slice(0, entry.lastIndexOf('/') + 1) : '';
    return { entry, prefix, configJson: entry !== null && cd.entries.has(prefix + 'config.json') };
}

function scanRoot(root) {
    const t0 = Date.now();
    const items = [];
    const warnings = [];
    const toRel = (abs) => path.relative(root, abs).split(path.sep).join('/') || '.';

    function add(abs, kind, extra) {
        const rel = toRel(abs);
        const base = kind === 'dir' ? path.basename(abs) : path.basename(abs).replace(/\.(html?|zip)$/i, '');
        let { channel, version } = splitName(base);
        if (!channel && kind === 'zip' && extra.configJson) channel = 'TikTok';
        const lim = limitFor(channel, kind);
        const dirRel = rel === '.' ? '' : path.posix.dirname(rel);
        items.push(Object.assign({
            id: idOf(rel), rel, file: path.basename(abs), kind, channel, version,
            dir: dirRel === '.' ? '' : dirRel,
            limit: lim.bytes, maxFiles: lim.maxFiles, limitNote: lim.note,
            needsStore: channel ? NEEDS_STORE.has(channel) : false,
        }, extra));
    }

    function addDir(dir) {
        const s = dirStats(dir);
        add(dir, 'dir', { size: s.zipSize, rawSize: s.size, fileCount: s.files, mtime: s.mtime, entry: 'index.html' });
    }

    function addZip(abs, st) {
        let cd;
        try { cd = zip.readCentral(abs); } catch (er) { warnings.push(toRel(abs) + ': ' + er.message); return; }
        const z = zipEntryOf(cd);
        if (z.entry === null) { warnings.push(toRel(abs) + ': zip không có trang HTML, bỏ qua'); return; }
        add(abs, 'zip', { size: st.size, fileCount: cd.entries.size, mtime: st.mtimeMs, prefix: z.prefix, entry: z.entry, configJson: z.configJson });
    }

    const seen = new Set();
    function walk(dir, depth) {
        let real;
        try { real = fs.realpathSync(dir); } catch (e) { return; }
        if (seen.has(real)) return;
        seen.add(real);
        let ents;
        try { ents = fs.readdirSync(dir, { withFileTypes: true }); } catch (e) { warnings.push('Không đọc được ' + toRel(dir)); return; }
        if (ents.some((e) => e.isFile() && e.name.toLowerCase() === 'index.html') && isPlayableDir(dir)) {
            addDir(dir);
            return;
        }
        for (const e of ents) {
            const abs = path.join(dir, e.name);
            const low = e.name.toLowerCase();
            let isDir = e.isDirectory();
            if (e.isSymbolicLink()) { try { isDir = fs.statSync(abs).isDirectory(); } catch (er) { continue; } }
            if (isDir) {
                if (depth < MAX_DEPTH && !SKIP_DIRS.has(low) && !low.startsWith('.')) walk(abs, depth + 1);
                continue;
            }
            const isHtml = low.endsWith('.html') || low.endsWith('.htm');
            const isZip = low.endsWith('.zip');
            if (!isHtml && !isZip) continue;
            let st;
            try { st = fs.statSync(abs); } catch (er) { continue; }
            if (!st.isFile()) continue;
            if (isHtml) {
                if (looksLikePlayable(abs, st)) add(abs, 'html', { size: st.size, fileCount: 1, mtime: st.mtimeMs });
            } else {
                addZip(abs, st);
            }
        }
    }

    if (fs.existsSync(root)) walk(root, 0);

    const groups = new Map();
    for (const it of items) {
        const key = (it.dir ? it.dir + '/' : '') + it.version.toLowerCase();
        let g = groups.get(key);
        if (!g) {
            g = { key, name: it.version, dir: it.dir, items: [], mtime: 0 };
            groups.set(key, g);
        }
        g.items.push(it);
        if (it.mtime > g.mtime) g.mtime = it.mtime;
    }
    const rank = (c) => { const i = ORDER.indexOf(c); return i < 0 ? 99 : i; };
    const list = Array.from(groups.values());
    for (const g of list) {
        g.items.sort((a, b) => rank(a.channel) - rank(b.channel) || a.file.localeCompare(b.file));
        g.over = g.items.filter((i) => i.size > i.limit || (i.maxFiles && i.fileCount > i.maxFiles)).length;
    }
    list.sort((a, b) => (a.dir + '/' + a.name).localeCompare(b.dir + '/' + b.name, undefined, { numeric: true, sensitivity: 'base' }));
    return { items, groups: list, warnings, scanMs: Date.now() - t0 };
}

module.exports = { scanRoot, splitName, normalizeChannel, CHANNELS, NEEDS_STORE, SKIP_DIRS, looksLikePlayable, zipEntryOf, idOf, limitFor, ORDER };
