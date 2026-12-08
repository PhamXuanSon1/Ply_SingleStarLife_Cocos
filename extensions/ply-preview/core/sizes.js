'use strict';
/*
 * Chi tiết dung lượng của một bản: chia theo loại (engine, ảnh, âm thanh, script, dữ liệu, font, HTML) và các file lớn nhất.
 * Không phụ thuộc builder: đọc được
 *  - thư mục (web-mobile thô): theo kích thước file;
 *  - zip: theo dung lượng đã nén của từng entry; HTML bên trong zip cũng được phân tích như HTML đơn;
 *  - HTML đơn của playable-ads-builder (window.__zip, base122 / base64): giải mã gói zip nhúng;
 *  - HTML đơn của builder khác: ước tính theo dữ liệu nhúng dạng data URI, phần còn lại tính là script / HTML.
 */
const fs = require('fs');
const path = require('path');
const zip = require('./zip');

const LABEL = { engine: 'Engine', image: 'Ảnh', audio: 'Âm thanh', script: 'Script', data: 'Dữ liệu', font: 'Font', html: 'HTML / CSS', other: 'Khác' };
const EXT = {
    image: ['.png', '.jpg', '.jpeg', '.webp', '.gif', '.svg', '.astc', '.pkm', '.ktx', '.pvr', '.bmp'],
    audio: ['.mp3', '.ogg', '.wav', '.m4a', '.aac', '.opus'],
    script: ['.js', '.mjs'],
    data: ['.json', '.bin', '.cconb', '.atlas', '.plist', '.fnt', '.txt', '.xml', '.csv', '.skel'],
    font: ['.ttf', '.otf', '.woff', '.woff2'],
    html: ['.html', '.htm', '.css'],
};

function catOf(name) {
    const n = name.toLowerCase();
    const ext = path.posix.extname(n);
    if (ext === '.wasm' || /(^|\/)cocos-js\/|cocos2d-js|_virtual_cc|(^|\/)cc\.js$|bingoengine/.test(n)) return 'engine';
    for (const k of Object.keys(EXT)) if (EXT[k].indexOf(ext) >= 0) return k;
    return 'other';
}

function catOfMime(mime) {
    const m = mime.toLowerCase();
    if (m.startsWith('image/')) return 'image';
    if (m.startsWith('audio/') || m.startsWith('video/')) return 'audio';
    if (m.startsWith('font/') || /font/.test(m)) return 'font';
    if (/javascript|ecmascript/.test(m)) return 'script';
    if (/wasm/.test(m)) return 'engine';
    return 'data';
}

/** Giải mã base122 (cùng thuật toán với base122-decode.min.js của playable-ads-builder) */
function base122Decode(str) {
    const ILLEGAL = [0, 10, 13, 34, 38, 92, 60];
    // Mỗi ký tự mang tối đa 14 bit (ký tự 2 byte) nên kết quả không quá 2 byte / ký tự
    const out = Buffer.alloc(str.length * 2 + 8);
    let n = 0, cur = 0, bits = 0;
    const push7 = (v) => {
        v <<= 1;
        cur |= (v >>> bits);
        bits += 7;
        if (bits >= 8) { out[n++] = cur & 255; bits -= 8; cur = (v << (7 - bits)) & 255; }
    };
    for (let i = 0; i < str.length; i++) {
        const x = str.charCodeAt(i);
        if (x > 127) {
            const j = (x >>> 8) & 7;
            if (j !== 7) push7(ILLEGAL[j]);
            push7(x & 127);
        } else push7(x);
    }
    return out.subarray(0, n);
}

/** Phân tích nội dung một trang HTML. Trả danh sách { name, size, cat } và ghi chú cách tính. */
function analyzeHtml(buf, label) {
    const text = buf.toString('utf8');
    const total = buf.length;
    const m = /window\.__zip\s*=\s*"([^"]*)"/.exec(text);
    if (m) {
        const enc = /window\.__zipEncoding\s*=\s*"base64"/.test(text) ? 'base64' : 'base122';
        try {
            const zbuf = enc === 'base64' ? Buffer.from(m[1], 'base64') : base122Decode(m[1]);
            const entries = zip.listBuffer(zbuf);
            const files = [];
            let inner = 0;
            entries.forEach((e) => { files.push({ name: e.name, size: e.compSize, cat: catOf(e.name) }); inner += e.compSize; });
            // Phần mã hoá (base122 / base64) làm gói to hơn zip gốc: chia đều phần tăng thêm theo tỉ lệ để tổng khớp dung lượng file
            const encoded = Buffer.byteLength(m[1], 'utf8');
            const scale = inner > 0 ? encoded / inner : 1;
            files.forEach((f) => { f.size = Math.round(f.size * scale); });
            files.push({ name: (label || 'index.html') + ' (vỏ HTML, launcher)', size: Math.max(0, total - encoded), cat: 'html' });
            return { files, note: 'Gói zip nhúng (' + enc + ', playable-ads-builder), đã quy đổi theo dung lượng trong file' };
        } catch (e) { /* không giải được thì ước tính theo data URI */ }
    }
    const files = [];
    let embedded = 0;
    const re = /data:([\w.+-]+\/[\w.+-]+);base64,([A-Za-z0-9+/=]{200,})/g;
    let r;
    const byMime = {};
    while ((r = re.exec(text))) {
        const len = r[0].length;
        embedded += len;
        const k = r[1].toLowerCase();
        byMime[k] = (byMime[k] || 0) + len;
    }
    Object.keys(byMime).forEach((k) => files.push({ name: 'Nhúng ' + k, size: byMime[k], cat: catOfMime(k) }));
    files.push({ name: (label || 'HTML') + ' (script / HTML còn lại)', size: Math.max(0, total - embedded), cat: 'script' });
    return { files, note: embedded ? 'Ước tính theo dữ liệu nhúng (data URI); phần còn lại tính là script / HTML' : 'HTML đơn không có dữ liệu nhúng tách được: toàn bộ tính là script / HTML' };
}

function walkDir(dir, base, out, depth) {
    if (depth > 12 || out.length > 20000) return;
    let list;
    try { list = fs.readdirSync(dir, { withFileTypes: true }); } catch (e) { return; }
    for (const e of list) {
        const abs = path.join(dir, e.name);
        const rel = base ? base + '/' + e.name : e.name;
        if (e.isDirectory()) walkDir(abs, rel, out, depth + 1);
        else if (e.isFile()) { try { out.push({ name: rel, size: fs.statSync(abs).size, cat: catOf(rel) }); } catch (er) { /* bỏ qua */ } }
    }
}

function summarize(files, note) {
    const sums = {};
    let total = 0;
    files.forEach((f) => { sums[f.cat] = (sums[f.cat] || 0) + f.size; total += f.size; });
    const cats = Object.keys(sums).map((k) => ({ key: k, label: LABEL[k] || k, size: sums[k] })).sort((a, b) => b.size - a.size);
    const top = files.slice().sort((a, b) => b.size - a.size).slice(0, 8).map((f) => ({ name: f.name, size: f.size, cat: f.cat }));
    return { total, cats, top, note, files: files.length };
}

const cache = new Map(); // abs -> { key, result }

/** Chi tiết dung lượng của một item đã quét (kind html / zip / dir) */
function analyze(item, abs) {
    const st = fs.statSync(abs);
    const key = st.mtimeMs + ':' + st.size;
    const hit = cache.get(abs);
    if (hit && hit.key === key) return hit.result;
    let result;
    if (item.kind === 'dir') {
        const files = [];
        walkDir(abs, '', files, 0);
        result = summarize(files, 'Kích thước file trong thư mục (chưa nén); network nhận bản nén zip, nhỏ hơn');
    } else if (item.kind === 'zip') {
        const cd = zip.readCentral(abs);
        const files = [];
        let note = 'Theo dung lượng đã nén của từng file trong zip';
        cd.entries.forEach((e) => {
            // Trang HTML lớn trong zip (ví dụ bản Facebook / Google của playable-ads-builder) chứa cả game: phân tích tiếp bên trong
            if (/\.(html?|js)$/i.test(e.name) && e.size > 200000) {
                try {
                    const a = analyzeHtml(zip.readEntry(abs, e), e.name);
                    const raw = a.files.reduce((s, f) => s + f.size, 0) || 1;
                    a.files.forEach((f) => files.push({ name: f.name, size: Math.round(f.size * e.compSize / raw), cat: f.cat }));
                    note = 'Theo dung lượng đã nén trong zip; ' + e.name + ': ' + a.note.charAt(0).toLowerCase() + a.note.slice(1);
                    return;
                } catch (er) { /* đọc không được thì tính cả file */ }
            }
            files.push({ name: e.name, size: e.compSize, cat: catOf(e.name) });
        });
        result = summarize(files, note);
    } else {
        const a = analyzeHtml(fs.readFileSync(abs), item.file);
        result = summarize(a.files, a.note);
    }
    cache.set(abs, { key, result });
    return result;
}

module.exports = { analyze, base122Decode, catOf };
