'use strict';
/*
 * Build hàng loạt: build Cocos MỘT lần (Build panel → Web Mobile + playable-ads-builder như thường), rồi nhân bản
 * đã đóng gói ra N creative bằng cách chèn JSON của từng creative vào HTML:
 *   <head><script id="pcf-creative">window.__PCF_CREATIVE__={...};</script>…
 * CreativeLoader (runtime ≥ v2) đọc biến này ở mọi bản, kể cả release, nên không phải build lại cho từng creative.
 *
 * Bản gốc:  build/playable/<Name>/<Kênh>_<Name>.html | .zip   (output mặc định của playable-ads-builder)
 * Kết quả:  build/creatives/<Name>/<Kênh>/<Kênh>_<Name>_<id>.html | .zip   + pcf-batch.json (danh sách, dung lượng)
 * Zip (Facebook, Google, Mintegral, TikTok…): vá mọi file .html có <head> trong zip, entry khác chép nguyên.
 * Không phụ thuộc editor: dùng được từ main.js và cli.js.
 */
const fs = require('fs');
const path = require('path');
const store = require('./store');
const zip = require('./zip');

const MIN_RUNTIME = 2;            // CreativeLoader v1 chỉ đọc __PCF_CREATIVE__ ở preview / debug
const FILE_RE = /^([A-Za-z0-9]+)_(.+)\.(html|zip)$/;
const MANIFEST = 'pcf-batch.json';
const TAG_RE = /<script id="pcf-creative">[\s\S]*?<\/script>/g;
/** Khoá chỉ dùng cho tool / người duyệt: không đưa vào playable (prompt, ghi chú nội bộ). */
const STRIP_KEYS = ['$schema', 'notes', 'source', 'created', 'thumb', 'tags', 'base'];
const LINE_SEP = new RegExp('[' + String.fromCharCode(0x2028, 0x2029) + ']', 'g'); // U+2028/2029 hợp lệ trong JSON, không hợp lệ trong <script>

const yieldLoop = () => new Promise((r) => setImmediate(r));
function stat(f) { try { return fs.statSync(f); } catch (e) { return null; } }
function mb(n) { return (n / 1048576).toFixed(2) + ' MB'; }
function rel(project, p) { const r = path.relative(project, p); return r && !r.startsWith('..') && !path.isAbsolute(r) ? r.split(path.sep).join('/') : p; }

/** File playable trong một thư mục: [{channel, file, base, ext, size, mtime}]. */
function scanDir(dir) {
    let names = [];
    try { names = fs.readdirSync(dir); } catch (e) { return []; }
    const out = [];
    for (const name of names) {
        const m = FILE_RE.exec(name);
        if (!m) continue;
        const file = path.join(dir, name);
        const st = stat(file);
        if (!st || !st.isFile()) continue;
        out.push({ channel: m[1], file, name, base: name.slice(0, -(m[3].length + 1)), ext: m[3], size: st.size, mtime: st.mtimeMs });
    }
    return out.sort((a, b) => a.channel.localeCompare(b.channel));
}

/** Thư mục có thể làm bản gốc: build/playable/* và Output Path trong cấu hình builder, mới nhất trước. */
function candidates(project) {
    const dirs = new Set();
    const root = path.join(project, 'build', 'playable');
    try { for (const d of fs.readdirSync(root)) dirs.add(path.join(root, d)); } catch (e) { /* chưa build */ }
    const cfg = store.readJson(path.join(project, 'settings', 'v2', 'packages', 'playable-ads-builder.json'), {});
    if (cfg && typeof cfg.outputPath === 'string' && cfg.outputPath.trim()) dirs.add(path.resolve(project, cfg.outputPath.trim()));
    const out = [];
    for (const dir of dirs) {
        const files = scanDir(dir);
        if (!files.length) continue;
        out.push({ dir, files: files.length, builtAt: Math.max(...files.map((f) => f.mtime)) });
    }
    return out.sort((a, b) => b.builtAt - a.builtAt);
}

function defaultOut(project, from) {
    return path.join(project, 'build', 'creatives', path.basename(from || 'playable'));
}

/** File sửa muộn nhất trong assets/ (trừ active.json: build hàng loạt ghi đè nó bằng JSON tiêm). */
function newestAsset(project) {
    const root = path.join(project, 'assets');
    const skip = path.join(root, '9.Levels', 'creatives', 'active.json').toLowerCase();
    let best = { mtime: 0, file: '' };
    for (const r of store.listFiles(root)) {
        const f = path.join(root, r);
        if (f.toLowerCase() === skip || f.toLowerCase() === skip + '.meta') continue;
        const st = stat(f);
        if (st && st.mtimeMs > best.mtime) best = { mtime: st.mtimeMs, file: f };
    }
    return best;
}

/**
 * Bundle script của bản web-mobile có code đọc __PCF_CREATIVE__ không? Ở bản release, khối `if (DEBUG || PREVIEW)`
 * của runtime v1 bị loại khi build nên chuỗi này biến mất; runtime v2 thì luôn còn.
 * @returns {'yes'|'no'|'unknown'}
 */
function bundleHasLoader(project, builtAt) {
    const f = path.join(project, 'build', 'web-mobile', 'assets', 'main', 'index.js');
    const st = stat(f);
    // chỉ tin khi web-mobile là của chính lần build này (builder đóng gói ngay sau khi Cocos build xong)
    if (!st || st.mtimeMs > builtAt + 60e3 || builtAt - st.mtimeMs > 30 * 60e3) return 'unknown';
    try { return fs.readFileSync(f, 'utf8').includes('__PCF_CREATIVE__') ? 'yes' : 'no'; } catch (e) { return 'unknown'; }
}

/** id đã duyệt (còn file JSON). */
function approvedIds(project) {
    const b = store.readBoard(project);
    return store.creativeIds(project).filter((id) => (b.items[id] || {}).status === 'approved' && !(b.items[id] || {}).hidden);
}

/**
 * Kiểm trước khi build hàng loạt.
 * @param {{from?:string, ids?:string[], out?:string}} o
 */
function check(project, o = {}) {
    const errors = [], warnings = [];
    const cands = candidates(project);
    const from = o.from ? path.resolve(project, o.from) : (cands[0] && cands[0].dir) || '';
    const files = from ? scanDir(from) : [];
    if (!from) errors.push({ code: 'nobuild', msg: 'Chưa có bản build playable nào trong build/playable/. Build một lần ở Build panel (Web Mobile, chọn các mạng) rồi quay lại.' });
    else if (!files.length) errors.push({ code: 'nobuild', msg: 'Thư mục ' + from + ' không có file <Kênh>_<Tên>.html / .zip của playable-ads-builder.' });
    const builtAt = files.length ? Math.max(...files.map((f) => f.mtime)) : 0;
    const oldest = files.length ? Math.min(...files.map((f) => f.mtime)) : 0;
    if (files.length && builtAt - oldest > 10 * 60e3) warnings.push('Các file trong thư mục gốc không cùng một lần build (cách nhau ' + Math.round((builtAt - oldest) / 60e3) + ' phút): có thể còn file của lần build trước.');

    const rt = store.runtimeStatus(project);
    const loaderFile = path.join(project, 'assets', '7.Scripts', 'Creative', 'CreativeLoader.ts');
    if (!rt.version) errors.push({ code: 'noruntime', msg: 'Project chưa cài runtime Creative: chạy một job ở Creative Factory để data hoá game trước.' });
    else if (rt.version < MIN_RUNTIME) errors.push({ code: 'runtime', msg: 'Runtime Creative v' + rt.version + ' chỉ nhận JSON tiêm ở bản preview. Bấm "Cập nhật runtime" (chép CreativeLoader v' + rt.latest + ') rồi Build lại một lần.' });
    else if (!rt.inScene) errors.push({ code: 'noloader', msg: 'Scene chưa có CreativeLoader: creative sẽ không được áp dụng. Chạy job data hoá hoặc gắn node Creative + CreativeLoader vào scene.' });
    else if (builtAt) {
        const lst = stat(loaderFile);
        const has = bundleHasLoader(project, builtAt);
        if (has === 'no') errors.push({ code: 'rebuild', msg: 'Bản build không có CreativeLoader v' + MIN_RUNTIME + ' (build trước khi cập nhật runtime). Build lại một lần ở Build panel.' });
        else if (lst && lst.mtimeMs > builtAt) errors.push({ code: 'rebuild', msg: 'Bản build cũ hơn runtime Creative (CreativeLoader.ts sửa ' + new Date(lst.mtimeMs).toLocaleString() + '). Build lại một lần ở Build panel.' });
        else if (has === 'unknown') warnings.push('Không kiểm được bundle build/web-mobile của lần build này: hãy chắc bản gốc được build sau khi cập nhật runtime Creative v' + MIN_RUNTIME + '.');
    }
    if (builtAt) {
        const na = newestAsset(project);
        if (na.mtime > builtAt + 5e3) warnings.push('assets/ có thay đổi sau lần build (' + rel(project, na.file) + ', ' + new Date(na.mtime).toLocaleString() + '): nên Build lại để bản gốc có code / asset mới nhất.');
    }

    const contract = store.readContract(project);
    const wanted = o.ids && o.ids.length ? o.ids : approvedIds(project);
    const ids = [], skipped = [];
    for (const id of wanted) {
        const v = store.validateOne(project, id, contract);
        if (v.errors.length) skipped.push({ id, reason: v.errors[0] });
        else ids.push(id);
    }
    if (!wanted.length) errors.push({ code: 'noids', msg: o.ids ? 'Chưa chọn creative nào.' : 'Chưa có creative nào được duyệt: Duyệt các bản muốn xuất trước.' });
    else if (!ids.length) errors.push({ code: 'noids', msg: 'Mọi creative được chọn đều lỗi JSON (xem danh sách bỏ qua).' });

    const channels = [...new Set(files.map((f) => f.channel))];
    const out = o.out ? path.resolve(project, o.out) : defaultOut(project, from);
    try {
        if (from && path.resolve(out).toLowerCase() === path.resolve(from).toLowerCase()) errors.push({ code: 'out', msg: 'Thư mục kết quả trùng thư mục bản gốc.' });
        else if (fs.existsSync(out)) {
            const names = fs.readdirSync(out);
            if (names.length && !names.includes(MANIFEST)) errors.push({ code: 'out', msg: 'Thư mục kết quả ' + out + ' đã có file khác (không phải kết quả build hàng loạt): chọn thư mục khác.' });
        }
    } catch (e) { errors.push({ code: 'out', msg: 'Không đọc được thư mục kết quả: ' + e.message }); }
    return {
        ok: !errors.length, project, game: store.gameName(project), from, candidates: cands, builtAt,
        files: files.map((f) => ({ channel: f.channel, name: f.name, ext: f.ext, size: f.size })), channels,
        ids, skipped, errors, warnings, out, total: ids.length * files.length, runtime: rt,
    };
}

/** JSON creative gọn để nhúng (bỏ khoá chỉ dành cho tool). */
function payload(c) {
    const o = {};
    for (const k of Object.keys(c)) if (!STRIP_KEYS.includes(k)) o[k] = c[k];
    return o;
}

function scriptTag(c) {
    // an toàn trong <script>: không để "</script>", "<!--" hay U+2028/2029 làm vỡ thẻ
    const json = JSON.stringify(payload(c)).replace(/</g, '\\u003c').replace(LINE_SEP, (ch) => '\\u' + ch.charCodeAt(0).toString(16));
    return '<script id="pcf-creative">window.__PCF_CREATIVE__=' + json + ';</script>';
}

/** Chèn thẻ ngay sau <head> (trước mọi script của game). Thẻ cũ (nếu có) bị thay. */
function injectHtml(html, tag) {
    html = html.replace(TAG_RE, '');
    const m = /<head(\s[^>]*)?>/i.exec(html);
    if (!m) throw new Error('không thấy thẻ <head>');
    const at = m.index + m[0].length;
    return html.slice(0, at) + tag + html.slice(at);
}

/** Ghi một bản: html → chèn; zip → vá mọi .html có <head>. Trả về dung lượng. */
function writeOne(src, dst, tag) {
    if (src.ext === 'html') {
        fs.writeFileSync(dst, injectHtml(fs.readFileSync(src.file, 'utf8'), tag), 'utf8');
    } else {
        const n = zip.rewrite(src.file, dst, (name, read) => {
            if (!/\.html?$/i.test(name)) return null;
            const html = read().toString('utf8');
            return /<head(\s[^>]*)?>/i.test(html) ? Buffer.from(injectHtml(html, tag), 'utf8') : null;
        });
        if (!n) { try { fs.unlinkSync(dst); } catch (e) { /* bỏ qua */ } throw new Error('zip không có file .html nào có <head>'); }
    }
    return fs.statSync(dst).size;
}

/** Thư mục xuất chỉ được xoá khi là kết quả cũ của build hàng loạt (có pcf-batch.json) hoặc rỗng. */
function prepareOut(out, from) {
    if (path.resolve(out).toLowerCase() === path.resolve(from).toLowerCase()) throw new Error('Thư mục xuất trùng thư mục bản gốc.');
    if (fs.existsSync(out)) {
        const names = fs.readdirSync(out);
        if (names.length && !names.includes(MANIFEST)) throw new Error('Thư mục xuất ' + out + ' đã có file khác (không phải kết quả build hàng loạt): chọn thư mục khác hoặc tự dọn.');
        fs.rmSync(out, { recursive: true, force: true });
    }
    fs.mkdirSync(out, { recursive: true });
}

/**
 * Build hàng loạt.
 * @param {{from?:string, ids?:string[], channels?:string[], out?:string, onLog?:(l:string)=>void, onProgress?:(done:number,total:number)=>void, shouldStop?:()=>boolean}} o
 */
async function run(project, o = {}) {
    const log = o.onLog || (() => {});
    const ck = check(project, o);
    if (!ck.ok) throw new Error(ck.errors.map((e) => e.msg).join('\n'));
    const files = scanDir(ck.from).filter((f) => !o.channels || !o.channels.length || o.channels.includes(f.channel));
    if (!files.length) throw new Error('Không có mạng nào được chọn.');
    for (const w of ck.warnings) log('⚠ ' + w);
    for (const s of ck.skipped) log('Bỏ qua ' + s.id + ': ' + s.reason);
    const t0 = Date.now();
    prepareOut(ck.out, ck.from);
    const total = files.length * ck.ids.length;
    log('Bản gốc: ' + rel(project, ck.from) + ' (' + new Date(ck.builtAt).toLocaleString() + ') · ' + ck.ids.length + ' creative × ' + files.length + ' mạng = ' + total + ' file');
    const manifest = {
        tool: 'playable-creative-factory', game: ck.game, from: rel(project, ck.from), builtAt: new Date(ck.builtAt).toISOString(),
        createdAt: new Date().toISOString(), creatives: [], channels: {}, failed: [],
    };
    const tags = {};
    for (const id of ck.ids) {
        const c = store.readCreative(project, id);
        tags[id] = scriptTag(c);
        manifest.creatives.push({ id, name: c.name || id });
    }
    let done = 0;
    for (const src of files) {
        const dir = path.join(ck.out, src.channel);
        fs.mkdirSync(dir, { recursive: true });
        const ch = manifest.channels[src.channel] = { template: src.name, templateSize: src.size, files: [] };
        for (const id of ck.ids) {
            if (o.shouldStop && o.shouldStop()) throw new Error('Đã dừng.');
            const name = src.base + '_' + id + '.' + src.ext;
            try {
                const size = writeOne(src, path.join(dir, name), tags[id]);
                ch.files.push({ id, file: src.channel + '/' + name, size });
            } catch (e) {
                manifest.failed.push({ id, channel: src.channel, error: String(e && e.message || e) });
                log('LỖI ' + src.channel + ' ' + id + ': ' + (e && e.message || e));
            }
            done++;
            if (o.onProgress) o.onProgress(done, total);
            await yieldLoop();
        }
        const max = ch.files.reduce((m, f) => Math.max(m, f.size), 0);
        log('OK ' + src.channel + ': ' + ch.files.length + ' file' + (max ? ', lớn nhất ' + mb(max) : ''));
    }
    manifest.ms = Date.now() - t0;
    fs.writeFileSync(path.join(ck.out, MANIFEST), JSON.stringify(manifest, null, 2) + '\n');
    const ok = total - manifest.failed.length;
    log('Xong ' + ok + '/' + total + ' file trong ' + (manifest.ms / 1000).toFixed(1) + ' s → ' + rel(project, ck.out));
    return { ok: !manifest.failed.length, out: ck.out, total, written: ok, failed: manifest.failed, channels: Object.keys(manifest.channels), ms: manifest.ms };
}

module.exports = { check, run, candidates, scanDir, defaultOut, injectHtml, scriptTag, payload, approvedIds, MIN_RUNTIME, MANIFEST };
