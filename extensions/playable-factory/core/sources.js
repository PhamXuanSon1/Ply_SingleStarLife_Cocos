'use strict';
/*
 * Đánh giá nhanh các đầu vào (không gọi AI, vài giây): mỗi nguồn hợp với mặt nào (logic, dữ liệu level, asset, màu,
 * âm thanh, timing), tốn công cỡ nào, rồi xếp hạng và chọn nguồn chính cho từng mặt.
 * Kết quả đưa vào prompt (AI đọc đúng nguồn trước, đỡ token) và hiện trên panel.
 */
const fs = require('fs');
const path = require('path');
const U = require('./util');
const zip = require('./zip');

const ASPECTS = [
    ['logic', 'Logic & luật chơi', 3],
    ['level', 'Dữ liệu level', 2],
    ['assets', 'Asset hình/âm dùng lại', 2],
    ['color', 'Màu sắc', 1],
    ['audio', 'Âm thanh', 1],
    ['timing', 'Timing / cảm giác', 1],
];
// tốc độ: càng cao càng nhanh để AI khai thác (đọc ít, đổi ít)
const SPEED_LABEL = ['rất chậm', 'chậm', 'trung bình', 'nhanh', 'rất nhanh'];

function mb(n) { return (n / 1048576).toFixed(n > 1048576 * 10 ? 0 : 1) + ' MB'; }

/** Duyệt thư mục có giới hạn số file. */
function walk(root, max = 60000, skip = new Set(['Library', 'Temp', 'Logs', 'obj', '.git', 'node_modules', 'UserSettings', 'Build', 'Builds'])) {
    const files = [];
    const stack = [''];
    while (stack.length && files.length < max) {
        const rel = stack.pop();
        let list = [];
        try { list = fs.readdirSync(path.join(root, rel), { withFileTypes: true }); } catch (e) { continue; }
        for (const d of list) {
            if (skip.has(d.name)) continue;
            const r = rel ? rel + '/' + d.name : d.name;
            if (d.isDirectory()) stack.push(r); else files.push(r);
            if (files.length >= max) break;
        }
    }
    return files;
}

function assessVideo(file, ffmpeg) {
    const r = { key: 'video', label: 'Video gameplay', ok: true, facts: [], score: { logic: 1, level: 1, assets: 0, color: 2, audio: 1, timing: 3 }, speed: 4, notes: [] };
    const size = fs.statSync(file).size;
    r.facts.push(mb(size));
    if (ffmpeg) {
        try {
            const out = require('child_process').spawnSync(ffmpeg, ['-hide_banner', '-i', file], { encoding: 'utf8', timeout: 15000, windowsHide: true });
            const t = out.stderr || '';
            const d = /Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)/.exec(t);
            if (d) { const s = +d[1] * 3600 + +d[2] * 60 + +d[3]; r.facts.push(s.toFixed(0) + ' s'); if (s > 120) { r.speed = 3; r.notes.push('video dài: chỉ xem kỹ đoạn level được dựng'); } }
            const v = /Video:.*?(\d{3,5})x(\d{3,5})/.exec(t);
            if (v) { r.facts.push(v[1] + 'x' + v[2]); if (+v[1] < 480 && +v[2] < 480) { r.score.color = 1; r.notes.push('độ phân giải thấp: đo màu kém chính xác'); } }
            if (!/Audio:/.test(t)) { r.score.audio = 0; r.facts.push('không có tiếng'); }
        } catch (e) { /* bỏ qua */ }
    }
    r.notes.push('chỉ thấy hành vi bên ngoài: luật ẩn, số liệu, xác suất phải đoán');
    return r;
}

function assessApk(file) {
    const r = { key: 'apk', label: 'APK', ok: true, facts: [], score: { logic: 1, level: 2, assets: 3, color: 2, audio: 3, timing: 1 }, speed: 1, notes: [] };
    const size = fs.statSync(file).size;
    r.facts.push(mb(size));
    let names = [];
    try {
        names = zip.list(file).map((e) => e.name);
        // XAPK / APKS: zip chứa các apk con → đọc apk chính (base.apk hoặc lớn nhất)
        const inner = zip.list(file).filter((e) => /\.apk$/i.test(e.name)).sort((a, b) => b.size - a.size);
        if (inner.length && !names.some((n) => n === 'AndroidManifest.xml')) {
            r.facts.push('gói nhiều apk (' + inner.length + ')');
            const main = inner.find((e) => /base\.apk$/i.test(e.name)) || inner[0];
            if (main.size < 1.2e9) { const buf = zip.read(file, main.name); names = names.concat(zip.list(buf).map((e) => e.name)); }
            if (names.some((n) => /\.obb$/i.test(n))) r.facts.push('có OBB');
        }
    } catch (e) { r.notes.push('không đọc được zip: ' + e.message); r.ok = false; return r; }
    const il2cpp = names.some((n) => /libil2cpp\.so$/.test(n)) || names.some((n) => /global-metadata\.dat$/.test(n));
    const mono = names.some((n) => /Managed\/Assembly-CSharp\.dll$/.test(n));
    const unity = il2cpp || mono || names.some((n) => /assets\/bin\/Data\//.test(n));
    const cocos = names.some((n) => /libcocos/.test(n)) || names.some((n) => /^assets\/(main|resources)\/(import|native)\//.test(n));
    if (unity) r.facts.push('Unity ' + (il2cpp ? 'IL2CPP' : mono ? 'Mono' : '?'));
    if (cocos) r.facts.push('Cocos');
    if (mono) { r.score.logic = 2; r.notes.push('Mono: có Assembly-CSharp.dll, decompile được logic (cần ILSpy/dnSpy hoặc đọc qua AssetRipper)'); }
    else if (il2cpp) r.notes.push('IL2CPP: không có mã C#; logic chỉ suy ra từ tên hàm/chuỗi (global-metadata) + video');
    if (cocos) { r.score.logic = 2; r.score.level = 3; r.notes.push('game Cocos: JSON scene/level đọc thẳng được, asset cùng engine'); r.speed = 2; }
    if (!unity && !cocos) { r.score.assets = 2; r.notes.push('không nhận ra engine: asset trong assets/ có thể đọc, logic khó'); }
    if (size > 300 * 1048576) { r.speed = Math.max(0, r.speed - 1); r.notes.push('gói lớn: xuất asset lâu, chỉ lấy phần của level được dựng'); }
    return r;
}

function assessUnity(dir) {
    const r = { key: 'unity', label: 'Project Unity / AssetRipper', ok: true, facts: [], score: { logic: 3, level: 3, assets: 3, color: 3, audio: 3, timing: 2 }, speed: 2, notes: [] };
    const files = walk(dir);
    const has = (re) => files.some((f) => re.test(f));
    const isProject = has(/^ProjectSettings\/ProjectVersion\.txt$/);
    const ripper = has(/^(ExportedProject\/)?Assets\/Scripts\/Assembly-CSharp\//) || has(/AssetRipper/i);
    const cs = files.filter((f) => /\.cs$/i.test(f) && !/\/(Plugins|Editor|ThirdParty|Packages)\//i.test(f));
    const scenes = files.filter((f) => /\.unity$/i.test(f));
    const levelish = files.filter((f) => /(level|stage|map|puzzle)[^/]*\.(asset|json|txt|bytes|prefab)$/i.test(f));
    const audio = files.filter((f) => /\.(wav|mp3|ogg|aif|aiff)$/i.test(f));
    r.facts.push(isProject ? 'project Unity' : ripper ? 'export AssetRipper' : 'thư mục (chưa rõ loại)');
    r.facts.push(cs.length + ' script', scenes.length + ' scene', levelish.length + ' file level?', audio.length + ' âm thanh');
    if (files.length >= 60000) r.facts.push('≥ 60000 file');
    // script rỗng (export IL2CPP của AssetRipper chỉ có khung hàm)
    let stub = 0, sampled = 0;
    for (const f of cs.slice(0, 400).filter((_, i) => i % Math.max(1, Math.floor(Math.min(cs.length, 400) / 40)) === 0)) {
        try {
            const t = fs.readFileSync(path.join(dir, f), 'utf8');
            sampled++;
            const methods = (t.match(/\)\s*\{/g) || []).length;
            const empty = (t.match(/\)\s*\{\s*\}/g) || []).length + (t.match(/throw null;|=> throw null/g) || []).length;
            if (methods > 0 && empty / methods > 0.8) stub++;
        } catch (e) { /* bỏ qua */ }
    }
    if (!cs.length) { r.score.logic = 1; r.notes.push('không có script C#: logic phải suy từ dữ liệu + video'); }
    else if (sampled && stub / sampled > 0.6) { r.score.logic = 1; r.facts.push('script chỉ có khung (IL2CPP)'); r.notes.push('script không có thân hàm: logic suy từ tên hàm, dữ liệu, video'); }
    if (!levelish.length) { r.score.level = 2; r.notes.push('chưa thấy file tên level/stage/map: dữ liệu có thể nằm trong prefab/scene hoặc ScriptableObject tên khác'); }
    if (!audio.length) r.score.audio = 1;
    if (files.length > 30000) r.speed = 1;
    if (!isProject && !ripper && !cs.length && !scenes.length) { r.ok = false; r.score = { logic: 0, level: 0, assets: 1, color: 1, audio: 1, timing: 0 }; r.notes.push('không giống project Unity hay export AssetRipper'); }
    return r;
}

function assessHtml(file, info) {
    const r = { key: 'html', label: 'Playable HTML mẫu', ok: true, facts: [], score: { logic: 2, level: 2, assets: 3, color: 3, audio: 3, timing: 3 }, speed: 4, notes: [] };
    const size = fs.statSync(file).size;
    r.facts.push(mb(size));
    let i = info;
    if (!i) {
        // chưa tách: tách thử vào thư mục tạm (vài trăm ms, nhớ theo kích thước + thời gian sửa file)
        try {
            const st = fs.statSync(file);
            const key = require('crypto').createHash('sha1').update(file + ':' + st.size + ':' + st.mtimeMs).digest('hex').slice(0, 16);
            const dir = path.join(require('os').tmpdir(), 'pf-assess-' + key);
            i = U.readJson(path.join(dir, 'info.json'), null) || require('./html').extractHtml(file, dir);
        } catch (e) { i = { engine: [], minified: false, assets: {} }; r.notes.push('không tách thử được: ' + e.message); }
    }
    r.facts.push(i.engine.join(', ') || 'engine chưa rõ');
    if (i.engineVersion) r.facts.push('v' + i.engineVersion);
    if (i.minified) { r.facts.push('JS minify'); r.notes.push('JS đã minify: đọc theo từ khoá (grep), không đọc cả file'); }
    const isCocos = i.engine.some((e) => /Cocos/.test(e));
    if (isCocos) { r.score.logic = 3; r.score.level = 3; r.speed = 4; r.notes.push('cùng engine Cocos: dùng lại asset, đọc JSON scene/prefab lấy vị trí, màu, thông số'); }
    else if (i.engine.some((e) => /Luna/.test(e))) { r.score.logic = 2; r.notes.push('Luna: Unity đã chuyển sang JS, asset dùng lại được, logic đọc khó'); }
    if (!i.minified && !isCocos && i.engine.length) r.score.logic = 3;
    if (!((i.assets.image || 0) + (i.assets.audio || 0))) { r.score.assets = 2; r.notes.push('chưa thấy asset nhúng (có thể nằm trong zip nhúng)'); }
    if (!i.assets.audio) r.score.audio = 2;
    r.notes.push('đúng định dạng playable (1 level, đã tối ưu dung lượng), chạy được để đo timing; có thể đơn giản hoá so với game thật');
    return r;
}

/**
 * @param {{video?:string, apk?:string, unity?:string, html?:string}} o
 * @param {{ffmpeg?:string, htmlInfo?:object}} [ctx]
 */
function assess(o, ctx = {}) {
    const list = [];
    const safe = (fn) => { try { const r = fn(); if (r) list.push(r); } catch (e) { /* đầu vào hỏng: validate sẽ báo */ } };
    if (o.html && fs.existsSync(o.html)) safe(() => assessHtml(o.html, ctx.htmlInfo));
    if (o.unity && fs.existsSync(o.unity)) safe(() => assessUnity(o.unity));
    if (o.apk && fs.existsSync(o.apk)) safe(() => assessApk(o.apk));
    if (o.video && fs.existsSync(o.video)) safe(() => assessVideo(o.video, ctx.ffmpeg));
    for (const r of list) {
        r.total = ASPECTS.reduce((n, [k, , w]) => n + r.score[k] * w, 0) + r.speed; // tối đa 3*10 + 4 = 34
        r.speedLabel = SPEED_LABEL[r.speed];
    }
    list.sort((a, b) => b.total - a.total);
    const plan = {};
    for (const [k, label] of ASPECTS) {
        const ranked = list.filter((r) => r.ok && r.score[k] > 0).sort((a, b) => b.score[k] - a.score[k] || b.speed - a.speed);
        plan[k] = { label, order: ranked.map((r) => r.key), best: ranked[0] ? ranked[0].key : '' };
    }
    const missing = [];
    const keys = new Set(list.filter((r) => r.ok).map((r) => r.key));
    if (!keys.has('html')) missing.push('Playable HTML của chính game này (nếu có): nhanh nhất, đúng định dạng, asset dùng lại ngay, chạy được để đo timing.');
    if (!keys.has('unity') && !(list.find((r) => r.key === 'apk') || {}).facts?.includes('Unity Mono')) missing.push('Project Unity / export AssetRipper (bản Mono): đọc được logic và dữ liệu level đầy đủ nhất.');
    if (!keys.has('video')) missing.push('Video gameplay: chuẩn để so timing, phản hồi chạm, thứ tự sự kiện.');
    return { sources: list, plan, missing, primary: list[0] ? list[0].key : '' };
}

const LABEL = { video: 'Video', apk: 'APK', unity: 'Unity', html: 'HTML' };

function toMarkdown(a) {
    if (!a.sources.length) return '_(chưa có đầu vào)_';
    const head = '| Nguồn | ' + ASPECTS.map(([, l]) => l).join(' | ') + ' | Tốc độ | Điểm |';
    const sep = '|' + '---|'.repeat(ASPECTS.length + 3);
    const stars = (n) => ['–', '★', '★★', '★★★'][n] || '–';
    const rows = a.sources.map((r) => `| **${r.label}**${r.ok ? '' : ' ⚠'} (${r.facts.join(', ')}) | ` + ASPECTS.map(([k]) => stars(r.score[k])).join(' | ') + ` | ${r.speedLabel} | ${r.total} |`);
    const plan = ASPECTS.map(([k, l]) => `- **${l}**: ${a.plan[k].order.map((x) => LABEL[x]).join(' → ') || '(không có nguồn)'}`);
    const notes = a.sources.map((r) => `- ${r.label}: ${r.notes.join('; ')}`);
    return [
        `Nguồn chính: **${(a.sources[0] || {}).label || '—'}**.`, '',
        head, sep, ...rows, '',
        'Thứ tự nguồn nên dùng cho từng mặt (đọc nguồn đầu trước, nguồn sau chỉ để đối chiếu / bù chỗ thiếu):', ...plan, '',
        'Ghi chú:', ...notes,
        a.missing.length ? '\nNếu bổ sung được (lần sau):\n' + a.missing.map((m) => '- ' + m).join('\n') : '',
    ].join('\n');
}

/** Bảng xếp hạng chung khi chưa có đầu vào (để người dùng biết nên chuẩn bị gì). */
const GUIDE = [
    '| Hạng | Đầu vào | Mạnh ở | Yếu ở |',
    '|---|---|---|---|',
    '| 1 | Playable HTML của game (nhất là bản Cocos) | asset dùng lại ngay, màu/âm/timing đúng, đã gọn 1 level, nhanh nhất | có thể đơn giản hoá so với game thật |',
    '| 2 | Project Unity / AssetRipper (Mono) | logic C# đầy đủ, dữ liệu level, số liệu chính xác | đọc lâu, asset phải chuyển đổi/nén |',
    '| 3 | Video gameplay | timing, phản hồi, thứ tự sự kiện; luôn nên có để so | luật ẩn và số liệu phải đoán |',
    '| 4 | APK | asset + âm thanh gốc, dữ liệu level | IL2CPP không có logic, xuất chậm |',
    '',
    'Tốt nhất: **HTML hoặc Unity làm nguồn chính + video để đối chiếu**.',
].join('\n');

module.exports = { assess, toMarkdown, GUIDE, ASPECTS };
