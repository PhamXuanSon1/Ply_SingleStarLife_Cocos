'use strict';
/*
 * Kho creative của một project game:
 *   creatives/contract.json      hợp đồng của game (AI viết lúc data hoá): params, skin slot, feature, luật cốt lõi, asset
 *   creatives/levels/<id>.json   mỗi creative một file (schema pcf-creative/1)
 *   creatives/thumbs/<id>.jpg    ảnh xem nhanh (tool chụp)
 *   creatives/board.json         trạng thái duyệt (tool ghi): pending | approved | rejected | error;
 *                                hidden = đã xoá khỏi board (file vẫn còn), deleted = đã xoá hẳn (giữ id để không cấp lại)
 *   creatives/_trash/<giờ>/      bản bị loại đã dọn (vẫn khôi phục được)
 *   assets/9.Levels/creatives/active.json   creative đang chạy trong scene (nút Áp dụng)
 *   .pcf/                        dữ liệu làm việc của tool (job, log, tool cho AI), không vào git
 * Không phụ thuộc editor: dùng được từ main.js và cli.js.
 */
const fs = require('fs');
const path = require('path');
const { validateCreative, validateContract, ID_RE } = require('./validate');

const ROOT = path.join(__dirname, '..');
const RUNTIME_TPL = path.join(ROOT, 'templates', 'runtime');
const STATUSES = ['pending', 'approved', 'rejected', 'error'];

function P(project) {
    const c = path.join(project, 'creatives');
    return {
        root: c,
        contract: path.join(c, 'contract.json'),
        board: path.join(c, 'board.json'),
        levels: path.join(c, 'levels'),
        thumbs: path.join(c, 'thumbs'),
        trash: path.join(c, '_trash'),
        active: path.join(project, 'assets', '9.Levels', 'creatives', 'active.json'),
        work: path.join(project, '.pcf'),
    };
}

function readJson(f, def) { try { return JSON.parse(fs.readFileSync(f, 'utf8')); } catch (e) { return def; } }
function writeJson(f, o) { fs.mkdirSync(path.dirname(f), { recursive: true }); fs.writeFileSync(f, JSON.stringify(o, null, 2) + '\n'); }

/** Project có gameplay chưa (base trống thì không có gì để làm creative)? */
function hasGameplay(project) {
    const d = path.join(project, 'assets', '7.Scripts', 'Gameplay');
    try { return fs.readdirSync(d).some((f) => f.endsWith('.ts')); } catch (e) { return false; }
}

function isCocosProject(project) {
    return !!project && fs.existsSync(path.join(project, 'package.json')) && fs.existsSync(path.join(project, 'assets'));
}

function gameName(project) {
    const ct = readJson(P(project).contract, null);
    if (ct && ct.game) return ct.game;
    const pk = readJson(path.join(project, 'package.json'), {});
    return pk.name || path.basename(project);
}

function listFiles(dir, rel = '') {
    const out = [];
    let ents = [];
    try { ents = fs.readdirSync(path.join(dir, rel), { withFileTypes: true }); } catch (e) { return out; }
    for (const d of ents) {
        const r = rel ? rel + '/' + d.name : d.name;
        if (d.isDirectory()) out.push(...listFiles(dir, r)); else out.push(r);
    }
    return out;
}

function runtimeVersion(file) {
    try { const m = /CREATIVE_RUNTIME_VERSION\s*=\s*(\d+)/.exec(fs.readFileSync(file, 'utf8')); return m ? +m[1] : 0; } catch (e) { return 0; }
}

/** Runtime (CreativeLoader…) đã cài vào project chưa, có cũ không, scene đã gắn CreativeLoader chưa. */
function runtimeStatus(project) {
    const files = listFiles(RUNTIME_TPL);
    const missing = files.filter((f) => !fs.existsSync(path.join(project, f)));
    const tplV = runtimeVersion(path.join(RUNTIME_TPL, 'assets/7.Scripts/Creative/Creative.ts'));
    const curV = runtimeVersion(path.join(project, 'assets/7.Scripts/Creative/Creative.ts'));
    let inScene = false;
    try {
        const scenes = listFiles(path.join(project, 'assets')).filter((f) => f.endsWith('.scene'));
        inScene = scenes.some((s) => fs.readFileSync(path.join(project, 'assets', s), 'utf8').includes('b94f2ZIUfhAvJf1cn5bSxh8'));
    } catch (e) { /* bỏ qua */ }
    return { installed: missing.length === 0, missing, version: curV, latest: tplV, outdated: curV > 0 && curV < tplV, inScene };
}

/**
 * Chép runtime vào project: file chưa có thì chép; script runtime (.ts) cũ hơn template thì ghi đè.
 * Không bao giờ ghi đè active.json, CreativeAssets.prefab hay meta đã có (giữ uuid và dữ liệu của project).
 */
function installRuntime(project) {
    const st = runtimeStatus(project);
    const written = [];
    for (const rel of listFiles(RUNTIME_TPL)) {
        const dst = path.join(project, rel);
        const isScript = /^assets\/7\.Scripts\/Creative\/[^/]+\.ts$/.test(rel);
        if (fs.existsSync(dst) && !(isScript && st.outdated)) continue;
        fs.mkdirSync(path.dirname(dst), { recursive: true });
        fs.copyFileSync(path.join(RUNTIME_TPL, rel), dst);
        written.push(rel);
    }
    return written;
}

function readContract(project) { return readJson(P(project).contract, null); }
function readBoard(project) { const b = readJson(P(project).board, null); return b && b.items ? b : { version: 1, items: {} }; }
function writeBoard(project, b) { writeJson(P(project).board, b); }

function creativeIds(project) {
    try { return fs.readdirSync(P(project).levels).filter((f) => f.endsWith('.json')).map((f) => f.slice(0, -5)).filter((id) => ID_RE.test(id)); } catch (e) { return []; }
}

function readCreative(project, id) { return readJson(path.join(P(project).levels, id + '.json'), null); }

/** n id mới liên tiếp (tính cả id trong thùng rác và id đã giữ chỗ để không dùng lại). */
function nextIds(project, n, reserved = []) {
    let max = 0; // c0000 luôn dành cho baseline (creative gốc), kể cả khi chưa data hoá
    const scan = (id) => { const m = /^c(\d+)$/.exec(id); if (m) max = Math.max(max, +m[1]); };
    const ct = readContract(project);
    if (ct && ct.baseline) scan(ct.baseline);
    creativeIds(project).forEach(scan);
    Object.keys(readBoard(project).items).forEach(scan);
    reserved.forEach(scan);
    for (const f of listFiles(P(project).trash)) scan(path.basename(f).replace(/\.(json|jpg|png)$/, ''));
    const out = [];
    for (let i = 1; i <= n; i++) out.push('c' + String(max + i).padStart(4, '0'));
    return out;
}

function thumbFile(project, id) {
    for (const ext of ['.jpg', '.png']) { const f = path.join(P(project).thumbs, id + ext); if (fs.existsSync(f)) return f; }
    return '';
}

/** Tóm tắt một creative cho board. */
function summary(project, id, board, contract) {
    const c = readCreative(project, id) || {};
    const b = board.items[id] || {};
    const file = path.join(P(project).levels, id + '.json');
    let mtime = 0;
    try { mtime = fs.statSync(file).mtimeMs; } catch (e) { /* bỏ qua */ }
    const tf = thumbFile(project, id);
    return {
        id,
        name: c.name || id,
        tags: Array.isArray(c.tags) ? c.tags : [],
        base: c.base || '',
        notes: c.notes || '',
        prompt: (c.source && c.source.prompt) || '',
        job: (c.source && c.source.job) || b.job || '',
        baseline: !!(contract && contract.baseline === id),
        status: STATUSES.includes(b.status) ? b.status : 'pending',
        hidden: !!b.hidden,
        score: b.score == null ? null : b.score,
        review: b.review || null,
        error: b.error || '',
        note: b.note || '',
        at: b.at || '',
        created: c.created || (mtime ? new Date(mtime).toISOString() : ''),
        mtime,
        thumb: !!tf,
        thumbMtime: tf ? fs.statSync(tf).mtimeMs : 0,
        counts: {
            params: c.params ? Object.values(c.params).reduce((n, s) => n + Object.keys(s || {}).length, 0) : 0,
            skin: c.skin ? Object.keys(c.skin).length : 0,
            features: c.features ? Object.keys(c.features).length : 0,
        },
    };
}

/**
 * Một trang của board.
 * @param {{status?:string, q?:string, sort?:string, page?:number, size?:number, job?:string}} o
 */
function page(project, o = {}) {
    const board = readBoard(project);
    const contract = readContract(project);
    const all = creativeIds(project).map((id) => summary(project, id, board, contract));
    const shown = all.filter((s) => !s.hidden);
    const counts = { all: shown.length, pending: 0, approved: 0, rejected: 0, error: 0, hidden: all.length - shown.length };
    for (const s of shown) counts[s.status] = (counts[s.status] || 0) + 1;
    let list = o.status === 'hidden' ? all.filter((s) => s.hidden) : shown;
    if (o.status && o.status !== 'all' && o.status !== 'hidden') list = list.filter((s) => s.status === o.status);
    if (o.job) list = list.filter((s) => s.job === o.job);
    if (o.q) {
        const q = String(o.q).toLowerCase();
        list = list.filter((s) => (s.id + ' ' + s.name + ' ' + s.tags.join(' ') + ' ' + s.notes + ' ' + s.prompt).toLowerCase().includes(q));
    }
    const sort = o.sort || 'new';
    const by = {
        new: (a, b) => (b.id > a.id ? 1 : -1),
        old: (a, b) => (a.id > b.id ? 1 : -1),
        score: (a, b) => ((b.score == null ? -1 : b.score) - (a.score == null ? -1 : a.score)) || (b.id > a.id ? 1 : -1),
        name: (a, b) => a.name.localeCompare(b.name),
    }[sort] || ((a, b) => (b.id > a.id ? 1 : -1));
    list.sort(by);
    const size = Math.max(1, Math.min(200, +o.size || 24));
    const pages = Math.max(1, Math.ceil(list.length / size));
    const pg = Math.max(1, Math.min(pages, +o.page || 1));
    const jobs = [...new Set(shown.map((s) => s.job).filter(Boolean))].sort().reverse();
    return { items: list.slice((pg - 1) * size, pg * size), total: list.length, counts, page: pg, pages, size, jobs, game: gameName(project), hasContract: !!contract, active: activeId(project) };
}

function setStatus(project, ids, status, note) {
    if (!STATUSES.includes(status)) throw new Error('Trạng thái không hợp lệ: ' + status);
    const b = readBoard(project);
    const at = new Date().toISOString();
    for (const id of ids) {
        const cur = b.items[id] || {};
        b.items[id] = Object.assign({}, cur, { status, at }, note != null ? { note: String(note) } : {});
        if (status !== 'error') delete b.items[id].error;
    }
    writeBoard(project, b);
    return ids.length;
}

/** Ghi kết quả của tool/AI vào board (không đè trạng thái người dùng đã duyệt, trừ khi force). */
function record(project, id, data, force = false) {
    const b = readBoard(project);
    const cur = b.items[id] || {};
    const userSet = cur.status === 'approved' || cur.status === 'rejected';
    const next = Object.assign({}, cur, data);
    if (userSet && !force && data.status) next.status = cur.status;
    if (!next.status) next.status = 'pending';
    b.items[id] = next;
    writeBoard(project, b);
}

function activeId(project) { const a = readJson(P(project).active, null); return (a && a.id) || ''; }

/** Áp dụng creative vào scene: chép vào assets/9.Levels/creatives/active.json (scene không đổi). */
function apply(project, id) {
    const c = readCreative(project, id);
    if (!c) throw new Error('Không có creative ' + id);
    if (!fs.existsSync(path.dirname(P(project).active))) throw new Error('Project chưa cài runtime Creative (assets/9.Levels/creatives). Chạy một job để data hoá trước.');
    writeJson(P(project).active, c);
    return P(project).active;
}

/** Dọn creative bị loại sang creatives/_trash/<giờ>/ (khôi phục được: chép ngược lại). */
function trashRejected(project, ids) {
    const b = readBoard(project);
    const list = ids && ids.length ? ids : Object.keys(b.items).filter((id) => b.items[id].status === 'rejected');
    if (!list.length) return { moved: 0 };
    const d = new Date(), z = (n) => String(n).padStart(2, '0');
    const dir = path.join(P(project).trash, `${d.getFullYear()}${z(d.getMonth() + 1)}${z(d.getDate())}-${z(d.getHours())}${z(d.getMinutes())}${z(d.getSeconds())}`);
    fs.mkdirSync(dir, { recursive: true });
    let moved = 0;
    for (const id of list) {
        const files = [path.join(P(project).levels, id + '.json'), thumbFile(project, id)].filter((f) => f && fs.existsSync(f));
        for (const f of files) fs.renameSync(f, path.join(dir, path.basename(f)));
        if (files.length) moved++;
        if (b.items[id]) b.items[id].trashed = path.relative(project, dir).split(path.sep).join('/');
    }
    writeBoard(project, b);
    return { moved, dir };
}

/** Id đang hiện trên board (bỏ các creative đã xoá khỏi board). */
function visibleIds(project) {
    const b = readBoard(project);
    return creativeIds(project).filter((id) => !(b.items[id] || {}).hidden);
}

/** Xoá khỏi board / hiện lại: chỉ đánh dấu trong board.json, JSON + thumbnail giữ nguyên. */
function setHidden(project, ids, hidden) {
    const b = readBoard(project);
    const at = new Date().toISOString();
    let n = 0;
    for (const id of ids || []) {
        if (!ID_RE.test(id) || !readCreative(project, id)) continue;
        const cur = b.items[id] || { status: 'pending' };
        if (hidden) b.items[id] = Object.assign({}, cur, { hidden: at });
        else { b.items[id] = Object.assign({}, cur); delete b.items[id].hidden; }
        n++;
    }
    writeBoard(project, b);
    return n;
}

/**
 * Xoá hẳn: creatives/levels/<id>.json + thumbnail (không vào _trash, không hoàn tác).
 * Board giữ một dòng { deleted } để id không bị cấp lại. Không xoá creative gốc (baseline của hợp đồng).
 * active.json là bản chép riêng: không đụng tới (scene vẫn chạy creative đang áp dụng).
 */
function deleteCreatives(project, ids) {
    const ct = readContract(project);
    const b = readBoard(project);
    const at = new Date().toISOString();
    const deleted = [], skipped = [];
    for (const id of ids || []) {
        if (!ID_RE.test(id)) { skipped.push({ id, reason: 'id không hợp lệ' }); continue; }
        if (ct && ct.baseline === id) { skipped.push({ id, reason: 'creative gốc của hợp đồng' }); continue; }
        const files = [path.join(P(project).levels, id + '.json'), path.join(P(project).thumbs, id + '.jpg'), path.join(P(project).thumbs, id + '.png')];
        let any = false;
        for (const f of files) { if (fs.existsSync(f)) { fs.unlinkSync(f); any = true; } }
        if (!any) { skipped.push({ id, reason: 'không còn file' }); continue; }
        b.items[id] = { deleted: at };
        deleted.push(id);
    }
    writeBoard(project, b);
    return { deleted, skipped, active: deleted.includes(activeId(project)) ? activeId(project) : '' };
}

function validateOne(project, id, contract) {
    const c = readCreative(project, id);
    if (!c) return { errors: ['không đọc được creatives/levels/' + id + '.json (thiếu file hoặc JSON hỏng)'], warnings: [] };
    return validateCreative(c, contract === undefined ? readContract(project) : contract, { fileId: id });
}

/** Thông tin project cho panel. */
function info(project) {
    if (!isCocosProject(project)) return { ok: false, error: 'Không phải project Cocos (cần package.json và assets/): ' + project };
    const ct = readContract(project);
    const board = readBoard(project);
    const ids = creativeIds(project).filter((id) => !(board.items[id] || {}).hidden);
    const counts = { all: ids.length, pending: 0, approved: 0, rejected: 0, error: 0 };
    for (const id of ids) { const s = (board.items[id] || {}).status || 'pending'; counts[s] = (counts[s] || 0) + 1; }
    return {
        ok: true, project, game: gameName(project), gameplay: hasGameplay(project),
        contract: ct ? { game: ct.game, genre: ct.genre || '', rules: (ct.coreRules || []).length, params: Object.values(ct.params || {}).reduce((n, s) => n + Object.keys(s || {}).length, 0), skins: Object.keys(ct.skins || {}).length, features: Object.keys(ct.features || {}).length, baseline: ct.baseline || '', check: validateContract(ct) } : null,
        runtime: runtimeStatus(project),
        counts, active: activeId(project),
        levels: listFiles(path.join(project, 'assets', '9.Levels')).filter((f) => /^level_.*\.json$/.test(path.basename(f))).length,
    };
}

module.exports = {
    P, STATUSES, readJson, writeJson, hasGameplay, isCocosProject, gameName, runtimeStatus, installRuntime,
    readContract, readBoard, writeBoard, creativeIds, readCreative, nextIds, thumbFile, summary, page, setStatus, record,
    activeId, apply, trashRejected, visibleIds, setHidden, deleteCreatives, validateOne, info, listFiles,
};
