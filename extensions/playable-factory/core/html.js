'use strict';
/*
 * Tách một playable HTML (1 file .html hoặc .zip) làm ví dụ tham khảo:
 * - chép mã nguồn vào <out>/src (zip thì giải nén), luôn có src/index.html để playtest chạy được;
 * - lấy mọi data URI base64 (ảnh, âm thanh, font, JSON) ra <out>/assets, giữ tên theo khoá đường dẫn nếu có;
 * - giải nén các zip nhúng dạng base64 (launcher của playable builder) vào <out>/zip-N rồi quét tiếp;
 * - đoán engine (Cocos, Phaser, Pixi, three.js, Unity WebGL, Luna, PlayCanvas, Laya, Egret), đã minify chưa;
 * - ghi <out>/index.md cho AI và trả về tóm tắt.
 */
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const zip = require('./zip');

const EXT = {
    'image/png': 'png', 'image/jpeg': 'jpg', 'image/jpg': 'jpg', 'image/webp': 'webp', 'image/gif': 'gif', 'image/svg+xml': 'svg',
    'audio/mpeg': 'mp3', 'audio/mp3': 'mp3', 'audio/ogg': 'ogg', 'audio/wav': 'wav', 'audio/x-wav': 'wav', 'audio/mp4': 'm4a', 'audio/aac': 'aac', 'audio/x-m4a': 'm4a',
    'font/ttf': 'ttf', 'font/otf': 'otf', 'font/woff': 'woff', 'font/woff2': 'woff2', 'application/font-woff': 'woff', 'application/x-font-ttf': 'ttf',
    'application/json': 'json', 'text/plain': 'txt', 'application/javascript': 'js', 'text/javascript': 'js', 'video/mp4': 'mp4', 'application/zip': 'zip',
    'application/octet-stream': 'bin', 'application/wasm': 'wasm',
};
const TEXT_EXT = new Set(['.html', '.htm', '.js', '.mjs', '.json', '.css', '.txt']);
const ENGINES = [
    ['Cocos Creator', /\bcc\.director\b|CocosCreator|cocos2d-js|cc\._RF|\bcc\.Class\b|__cocos|COCOS_|cocos-engine/],
    ['Luna (Unity → HTML)', /\bLuna\.Unity\b|lunaPlayable|\$environment\.packageConfig|luna-playable/i],
    ['Unity WebGL', /createUnityInstance|UnityLoader|unityFramework/],
    ['Phaser', /\bPhaser\.(Game|Scene|AUTO)\b/],
    ['PixiJS', /\bPIXI\.(Application|Sprite|Container)\b/],
    ['three.js', /\bTHREE\.(WebGLRenderer|Scene|Mesh)\b/],
    ['PlayCanvas', /\bpc\.Application\b|playcanvas-stable/],
    ['LayaAir', /\bLaya\.(init|Sprite|stage)\b/],
    ['Egret', /\begret\.(DisplayObject|MainContext|Sprite)\b/],
    ['Babylon.js', /\bBABYLON\.(Engine|Scene)\b/],
];
const NETWORK_SDK = [
    ['MRAID', /\bmraid\.(getState|open|addEventListener)\b/], ['ironSource dapi', /\bdapi\.(openStoreUrl|isReady)\b/],
    ['Facebook', /FbPlayableAd/], ['Google ExitApi', /ExitApi\.exit/], ['Mintegral', /\bwindow\.install\b|mintGameStart|gameReady\(\)/],
    ['TikTok/Pangle', /playableSDK|openAppStore/], ['Unity Ads', /\bunityads\b/i], ['PlayableSDK (base này)', /PlayableSDK\.(download|game_end)/],
];

function safeRel(p) {
    return String(p).split(/[\\/]+/).filter((s) => s && s !== '.' && s !== '..').map((s) => s.replace(/[^A-Za-z0-9_.@-]+/g, '_').slice(0, 120)).join('/') || 'file';
}

function writeFile(root, rel, buf) {
    const f = path.join(root, safeRel(rel));
    fs.mkdirSync(path.dirname(f), { recursive: true });
    fs.writeFileSync(f, buf);
    return f;
}

/** Giải mã base122 (cùng thuật toán playable-ads-builder/playable-engine/base122-decode.min.js). */
function base122Decode(d) {
    const S = 7, I = [0, 10, 13, 34, 38, 92, 60];
    const r = [];
    let c = 0, b = 0;
    const p = (v) => { v <<= 1; c |= (v >>> b); b += 7; if (b >= 8) { r.push(c & 255); b -= 8; c = (v << (7 - b)) & 255; } };
    for (let i = 0; i < d.length; i++) {
        const x = d.charCodeAt(i);
        if (x > 127) { const j = (x >>> 8) & 7; if (j !== S) p(I[j]); p(x & 127); } else p(x);
    }
    return Buffer.from(r);
}

function isZip(buf) { return buf.length > 4 && buf.readUInt32LE(0) === 0x04034b50; }

/**
 * @param {string} file  .html / .htm / .zip
 * @param {string} out   thư mục đích (.factory/html)
 * @param {(msg:string, pct:number)=>void} [onProgress]
 */
function extractHtml(file, out, onProgress) {
    const prog = onProgress || (() => {});
    fs.mkdirSync(out, { recursive: true });
    const src = path.join(out, 'src');
    const info = { file, bytes: fs.statSync(file).size, engine: [], engineVersion: '', sdk: [], minified: false, textFiles: [], assets: {}, assetFiles: [], zips: 0, jsonFiles: [], entry: '' };
    const seen = new Set();
    let n = 0;

    // 1. mã nguồn
    prog('Chép mã nguồn playable', 5);
    if (/\.zip$/i.test(file)) {
        zip.each(file, (name, buf) => writeFile(src, name, buf));
        const htmls = listAll(src).filter((r) => /\.html?$/i.test(r));
        info.entry = htmls.find((r) => /(^|\/)index\.html?$/i.test(r)) || htmls[0] || '';
        if (info.entry && info.entry !== 'index.html') {
            // playtest cần src/index.html: tạo trang chuyển hướng tới file html thật
            if (!fs.existsSync(path.join(src, 'index.html'))) fs.writeFileSync(path.join(src, 'index.html'), `<!doctype html><meta charset="utf-8"><script>location.replace(${JSON.stringify(info.entry)})</script>`);
        }
    } else {
        fs.mkdirSync(src, { recursive: true });
        fs.copyFileSync(file, path.join(src, 'index.html'));
        info.entry = 'index.html';
    }

    // 2. quét text: data URI, zip base64 nhúng, engine
    const scan = (root, rel, depth) => {
        const full = path.join(root, rel);
        let st;
        try { st = fs.statSync(full); } catch (e) { return; }
        if (st.size > 80e6) return;
        const text = fs.readFileSync(full, 'utf8');
        const relOut = path.relative(out, full).split(path.sep).join('/');
        const lines = text.split('\n');
        const avg = text.length / Math.max(1, lines.length);
        info.textFiles.push({ path: relOut, bytes: st.size, avgLine: Math.round(avg) });
        if (/\.m?js$|\.html?$/i.test(rel) && st.size > 20000 && avg > 800) info.minified = true;
        if (/\.json$/i.test(rel)) info.jsonFiles.push({ path: relOut, bytes: st.size });
        for (const [name, re] of ENGINES) if (re.test(text) && !info.engine.includes(name)) info.engine.push(name);
        for (const [name, re] of NETWORK_SDK) if (re.test(text) && !info.sdk.includes(name)) info.sdk.push(name);
        if (!info.engineVersion) {
            const m = /Cocos Creator v?(\d+\.\d+\.\d+)/.exec(text) || /ENGINE_VERSION\s*[=:]\s*["'](\d+\.\d+\.\d+)/.exec(text) || /"engineVersion"\s*:\s*"(\d+\.\d+\.\d+)"/.exec(text) || /["'](\d\.\d+\.\d+)["']\);?\s*\w+\.CocosEngine\s*=/.exec(text) || /CocosEngine\s*=\s*\w+\.ENGINE_VERSION[^;]{0,20}["'](\d\.\d+\.\d+)/.exec(text);
            if (m) info.engineVersion = m[1];
        }
        const re = /data:([a-z]+\/[a-z0-9.+-]+)(?:;[a-z-]+=[^;,"']+)*;base64,([A-Za-z0-9+/=]{64,})/gi;
        let m;
        while ((m = re.exec(text))) {
            const buf = Buffer.from(m[2], 'base64');
            const h = crypto.createHash('sha1').update(buf).digest('hex');
            if (seen.has(h)) continue;
            seen.add(h);
            const mime = m[1].toLowerCase();
            // tên gốc: khoá chuỗi đứng ngay trước data URI, vd "assets/main/native/ab/abcd.png":"data:…"
            const before = text.slice(Math.max(0, m.index - 220), m.index);
            const k = /["']([^"'\n]{1,200}\.[A-Za-z0-9]{2,5})["']\s*[:=,]\s*["']?$/.exec(before);
            if (isZip(buf)) { unzipNested(buf, depth); continue; }
            const kind = mime.split('/')[0] === 'application' ? (EXT[mime] || 'bin') : mime.split('/')[0];
            const relA = k ? 'by-path/' + k[1] : kind + '/' + String(++n).padStart(4, '0') + '.' + (EXT[mime] || 'bin');
            const f = writeFile(path.join(out, 'assets'), relA, buf);
            info.assets[kind] = (info.assets[kind] || 0) + 1;
            info.assetFiles.push({ path: path.relative(out, f).split(path.sep).join('/'), mime, bytes: buf.length });
            if (depth < 2 && (mime === 'application/json' || mime === 'text/plain' || EXT[mime] === 'js')) scan(path.join(out, 'assets'), safeRel(relA), depth + 1);
        }
        // zip của playable-ads-builder (base này): window.__zip="…" mã base122 hoặc base64
        const zm = /__zip\s*=\s*"/.exec(text);
        if (zm) {
            const startQ = zm.index + zm[0].length, endQ = text.indexOf('"', startQ);
            if (endQ > startQ) {
                const enc = (/__zipEncoding\s*=\s*"(\w+)"/.exec(text) || [])[1] || 'base122';
                const body = text.slice(startQ, endQ);
                let buf = null;
                try { buf = enc === 'base64' ? Buffer.from(body, 'base64') : base122Decode(body); } catch (e) { /* bỏ qua */ }
                if (buf && isZip(buf)) {
                    const h = crypto.createHash('sha1').update(buf).digest('hex');
                    if (!seen.has(h)) { seen.add(h); unzipNested(buf, depth); }
                }
            }
        }
        // zip base64 không có tiền tố data: (UEsDB… = "PK\3\4")
        const zre = /["'`](UEsDB[A-Za-z0-9+/=]{200,})["'`]/g;
        while ((m = zre.exec(text))) {
            const buf = Buffer.from(m[1], 'base64');
            const h = crypto.createHash('sha1').update(buf).digest('hex');
            if (seen.has(h) || !isZip(buf)) continue;
            seen.add(h);
            unzipNested(buf, depth);
        }
    };
    const unzipNested = (buf, depth) => {
        const dir = path.join(out, 'zip-' + (++info.zips));
        try { zip.each(buf, (name, b) => writeFile(dir, name, b)); } catch (e) { return; }
        if (depth < 2) for (const r of listAll(dir)) if (TEXT_EXT.has(path.extname(r).toLowerCase())) scan(dir, r, depth + 1);
        for (const r of listAll(dir)) {
            const ext = path.extname(r).toLowerCase().slice(1);
            const kind = ['png', 'jpg', 'jpeg', 'webp', 'gif'].includes(ext) ? 'image' : ['mp3', 'ogg', 'wav', 'm4a'].includes(ext) ? 'audio' : ['ttf', 'otf', 'woff', 'woff2'].includes(ext) ? 'font' : '';
            if (kind) { info.assets[kind] = (info.assets[kind] || 0) + 1; info.assetFiles.push({ path: path.relative(out, path.join(dir, r)).split(path.sep).join('/'), mime: ext, bytes: fs.statSync(path.join(dir, r)).size }); }
        }
    };
    prog('Quét asset nhúng', 30);
    for (const r of listAll(src)) if (TEXT_EXT.has(path.extname(r).toLowerCase())) scan(src, r, 0);
    for (const r of listAll(src)) {
        const ext = path.extname(r).toLowerCase().slice(1);
        const kind = ['png', 'jpg', 'jpeg', 'webp', 'gif'].includes(ext) ? 'image' : ['mp3', 'ogg', 'wav', 'm4a'].includes(ext) ? 'audio' : '';
        if (kind) { info.assets[kind] = (info.assets[kind] || 0) + 1; info.assetFiles.push({ path: 'src/' + r, mime: ext, bytes: fs.statSync(path.join(src, r)).size }); }
    }
    info.isCocos = info.engine.includes('Cocos Creator');
    prog('Ghi index.md', 90);
    fs.writeFileSync(path.join(out, 'index.md'), indexMd(info));
    fs.writeFileSync(path.join(out, 'info.json'), JSON.stringify(info, null, 1));
    prog('Xong', 100);
    return info;
}

function listAll(dir, rel = '') {
    const out = [];
    let list = [];
    try { list = fs.readdirSync(path.join(dir, rel), { withFileTypes: true }); } catch (e) { return out; }
    for (const d of list) {
        const r = rel ? rel + '/' + d.name : d.name;
        if (d.isDirectory()) out.push(...listAll(dir, r)); else out.push(r);
    }
    return out;
}

function kb(n) { return n >= 1048576 ? (n / 1048576).toFixed(1) + ' MB' : Math.round(n / 1024) + ' KB'; }

function indexMd(i) {
    const assets = Object.entries(i.assets).map(([k, v]) => k + ': ' + v).join(', ') || 'không có';
    const big = i.assetFiles.slice().sort((a, b) => b.bytes - a.bytes).slice(0, 40);
    const tf = i.textFiles.slice().sort((a, b) => b.bytes - a.bytes).slice(0, 25);
    const js = i.jsonFiles.slice().sort((a, b) => b.bytes - a.bytes).slice(0, 25);
    return [
        '# Playable HTML tham khảo',
        '',
        `- File: \`${i.file}\` (${kb(i.bytes)})`,
        `- Engine: **${i.engine.join(', ') || 'không nhận ra'}**${i.engineVersion ? ' · version ' + i.engineVersion : ''}`,
        `- SDK network: ${i.sdk.join(', ') || 'không thấy'}`,
        `- Mã JS đã minify: ${i.minified ? 'có (đọc theo từ khoá, dùng `grep -o` lấy đoạn quanh từ khoá thay vì đọc cả dòng)' : 'không rõ / không'}`,
        `- Asset đã tách: ${assets}; zip nhúng đã giải nén: ${i.zips}`,
        `- Chạy thử bằng playtest: \`node .factory/tools/playtest.js --dir .factory/html/src --stub-sdk --boot 8000 --steps '[{"wait":2000},{"shot":"start"}]' --out .factory/html/play\` (chưa phải Cocos thì thêm \`--ready "document.readyState==='complete'"\`).`,
        '',
        i.isCocos ? '## Cocos\n\nĐây là bản build Cocos: ảnh/âm thanh trong `native`/`raw-assets` dùng lại thẳng được; JSON trong `import` là scene/prefab đã serialize (uuid nén) — đọc để lấy vị trí, màu, kích thước node, thông số component. Cùng engine với base nên ưu tiên tái dùng asset và số liệu.\n' : '',
        '## Asset lớn nhất',
        '',
        '| File | Loại | Dung lượng |', '|---|---|---|',
        ...big.map((a) => `| \`${a.path}\` | ${a.mime} | ${kb(a.bytes)} |`),
        '',
        '## File mã / dữ liệu',
        '',
        '| File | Dung lượng | Độ dài dòng TB |', '|---|---|---|',
        ...tf.map((t) => `| \`${t.path}\` | ${kb(t.bytes)} | ${t.avgLine} |`),
        '',
        js.length ? '## JSON (tìm dữ liệu level ở đây trước)\n\n' + js.map((j) => `- \`${j.path}\` (${kb(j.bytes)})`).join('\n') : '',
        '',
        'Playable quảng cáo thường là bản rút gọn của game (1 level, luật đơn giản hoá). Khi khác với game thật (APK/Unity/video), ghi rõ vào PORT_NOTES và theo thứ tự ưu tiên nguồn trong `.factory/sources.md`.',
    ].join('\n');
}

module.exports = { extractHtml };
