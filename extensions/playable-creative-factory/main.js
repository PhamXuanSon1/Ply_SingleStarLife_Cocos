'use strict';
/*
 * Playable Creative Factory (process chính của editor).
 * - Giữ job AI đang chạy (đóng panel vẫn chạy), panel hỏi trạng thái qua "state".
 * - Creative Board: phân trang, thumbnail (data URL), duyệt / loại, áp dụng, chơi thử, chụp lại,
 *   build hàng loạt (một bản build playable → mỗi creative đã duyệt × mỗi mạng, core/batch.js).
 * - Cầu nối cho AI: server HTTP 127.0.0.1 (token) để `node .pcf/tools/pcf.js refresh` bảo editor nhập lại asset,
 *   ghi ở <project>/.pcf/editor.json. Chỉ khi project đích chính là project đang mở trong editor.
 */
const fs = require('fs');
const path = require('path');
const http = require('http');
const U = require('./core/util');
const store = require('./core/store');
const render = require('./core/render');
const sources = require('./core/sources');
const batch = require('./core/batch');
const { Job, PHASES, validate, cleanPath, lastJob, MAX_COUNT } = require('./core/runner');

let job = null;
let last = null;
let selProject = '';
let task = null; // việc nền của board: chụp lại thumbnail (kind 'shoot') hoặc build hàng loạt (kind 'batch')
let bridgeSrv = null, bridgeInfo = null;
let prefill = null; // board → panel Factory ("Tạo biến thể")

function editorProject() {
    try { return Editor.Project.path; } catch (e) { return path.resolve(__dirname, '..', '..'); }
}
function project(p) {
    p = cleanPath(p) || selProject || editorProject();
    return path.resolve(p);
}
function isEditorProject(p) {
    try { return path.resolve(p).toLowerCase() === path.resolve(editorProject()).toLowerCase(); } catch (e) { return false; }
}
function cocosExe() {
    const p = process.execPath;
    if (process.platform === 'darwin') { const m = /^(.*\.app)\//.exec(p); if (m) return path.join(m[1], 'Contents', 'MacOS', 'CocosCreator'); }
    return p;
}

async function previewUrl(p) {
    if (!isEditorProject(p)) return '';
    let port = 7456;
    try { const q = await Editor.Message.request('server', 'query-port'); if (q) port = q; } catch (e) { /* dùng mặc định */ }
    return 'http://127.0.0.1:' + port + '/';
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function refreshAssets() {
    await Editor.Message.request('asset-db', 'refresh-asset', 'db://assets');
    await sleep(2500); // chờ biên dịch script sau khi nhập lại
}

function ctxFor(p) {
    const open = isEditorProject(p);
    return {
        editorOpen: open,
        getPreview: () => previewUrl(p),
        refresh: open ? refreshAssets : null,
    };
}

/** Server cho pcf.js (AI) gọi editor: /ping, /refresh. */
function startBridge(p) {
    if (!isEditorProject(p)) return;
    const write = () => {
        try { U.writeJson(path.join(p, '.pcf', 'editor.json'), bridgeInfo); } catch (e) { /* bỏ qua */ }
    };
    if (bridgeSrv) { bridgeInfo.project = p; write(); return; }
    const token = require('crypto').randomBytes(12).toString('hex');
    bridgeSrv = http.createServer(async (req, res) => {
        const u = new URL(req.url, 'http://127.0.0.1');
        if (u.searchParams.get('token') !== token) { res.writeHead(403); res.end('token'); return; }
        try {
            if (u.pathname === '/ping') { res.writeHead(200); res.end('ok'); return; }
            if (u.pathname === '/refresh') { await refreshAssets(); res.writeHead(200); res.end('db://assets'); return; }
            if (u.pathname === '/attach-loader') { const m = await attachLoaderInEditor(); res.writeHead(200); res.end(m); return; }
            res.writeHead(404); res.end('?');
        } catch (e) { res.writeHead(500); res.end(String(e && e.message || e)); }
    });
    bridgeSrv.listen(0, '127.0.0.1', async () => {
        bridgeInfo = { port: bridgeSrv.address().port, token, project: p, preview: await previewUrl(p), pid: process.pid };
        write();
    });
}

/** Gắn node Creative + CreativeLoader vào scene đang mở bằng Scene API của editor rồi lưu scene. */
async function attachLoaderInEditor() {
    await refreshAssets(); // script CreativeLoader phải được biên dịch trước
    const tree = await Editor.Message.request('scene', 'query-node-tree');
    if (!tree || !tree.uuid) throw new Error('Editor chưa mở scene nào: mở scene build (PlayScene) rồi chạy lại.');
    const find = (n, name) => { if (!n) return null; if (n.name === name) return n; for (const c of n.children || []) { const r = find(c, name); if (r) return r; } return null; };
    const has = async (n) => {
        for (const c of n.children || []) {
            const d = await Editor.Message.request('scene', 'query-node', c.uuid);
            if (d && (d.__comps__ || []).some((x) => x.type === 'CreativeLoader')) return true;
            if (await has(c)) return true;
        }
        return false;
    };
    if (await has(tree)) return 'Scene "' + tree.name + '" đã có CreativeLoader.';
    const uuid = await Editor.Message.request('scene', 'create-node', { parent: tree.uuid, name: 'Creative' });
    await Editor.Message.request('scene', 'create-component', { uuid, component: 'CreativeLoader' });
    const d = await Editor.Message.request('scene', 'query-node', uuid);
    const i = (d.__comps__ || []).findIndex((x) => x.type === 'CreativeLoader');
    if (i < 0) throw new Error('Không thêm được component CreativeLoader (script chưa biên dịch?). Thử lại sau vài giây.');
    await Editor.Message.request('scene', 'set-property', { uuid, path: '__comps__.' + i + '.source', dump: { type: 'cc.JsonAsset', value: { uuid: '8909d642-31b6-41c5-8503-55c9c2af1d01' } } });
    await Editor.Message.request('scene', 'set-property', { uuid, path: '__comps__.' + i + '.assets', dump: { type: 'cc.Prefab', value: { uuid: '5ee129c8-11bc-4cf6-ab4b-a00b02c04ee2' } } });
    // đặt trước World cho dễ nhìn (không bắt buộc: executionOrder -1000)
    const world = find(tree, 'World');
    if (world) { try { await Editor.Message.request('scene', 'set-parent', { parent: tree.uuid, uuids: [uuid], keepWorldTransform: false, index: (tree.children || []).findIndex((c) => c.uuid === world.uuid) }); } catch (e) { /* bản editor không hỗ trợ index */ } }
    await Editor.Message.request('scene', 'save-scene');
    return 'Đã gắn node Creative + CreativeLoader vào scene "' + tree.name + '" và lưu scene (qua editor).';
}

function stopBridge() {
    if (!bridgeSrv) return;
    try { bridgeSrv.close(); } catch (e) { /* bỏ qua */ }
    try { if (bridgeInfo && bridgeInfo.project) fs.unlinkSync(path.join(bridgeInfo.project, '.pcf', 'editor.json')); } catch (e) { /* bỏ qua */ }
    bridgeSrv = null; bridgeInfo = null;
}

async function version(exe) {
    if (!exe) return '';
    const r = await U.run(exe, ['--version'], { timeout: 20000 });
    return (r.out || r.err).trim().split(/\r?\n/)[0].slice(0, 80);
}

function thumbData(p, id) {
    const f = store.thumbFile(p, id);
    if (!f) return '';
    try { return 'data:image/' + (f.endsWith('.png') ? 'png' : 'jpeg') + ';base64,' + fs.readFileSync(f).toString('base64'); } catch (e) { return ''; }
}

exports.methods = {
    openPanel() { Editor.Panel.open('playable-creative-factory'); },
    openBoard() { Editor.Panel.open('playable-creative-factory.board'); },

    getProject() { return { project: project(), editor: editorProject() }; },
    setProject(p) { selProject = cleanPath(p) || ''; return { project: project() }; },

    async env() {
        const p = project();
        const claude = U.findClaude();
        const node = U.which('node');
        const [cv, nv] = await Promise.all([version(claude), version(node)]);
        const nodeMajor = +(/v(\d+)/.exec(nv) || [0, 0])[1];
        return {
            editor: editorProject(), cocos: cocosExe(), phases: PHASES, maxCount: MAX_COUNT,
            items: [
                { key: 'claude', label: 'Claude Code CLI', ok: !!claude, detail: claude ? cv + ' · ' + claude : 'chưa cài: https://claude.com/claude-code', required: true },
                { key: 'git', label: 'git', ok: !!U.which('git'), detail: U.which('git') || 'chưa cài', required: true },
                { key: 'node', label: 'Node ≥ 22 (thumbnail, playtest)', ok: nodeMajor >= 22, detail: node ? nv + ' · ' + node : 'chưa cài', required: true },
                { key: 'browser', label: 'Edge / Chrome (thumbnail)', ok: !!U.findBrowser(), detail: U.findBrowser() || 'không thấy', required: true },
                { key: 'ffmpeg', label: 'ffmpeg (video tham khảo)', ok: !!U.findFfmpeg(p), detail: U.findFfmpeg(p) || 'chưa có: winget install Gyan.FFmpeg' },
                { key: 'python', label: 'Python ≥ 3.11 (APK / Unity tham khảo)', ok: !!U.findPython(), detail: U.findPython() || 'chưa cài' },
            ],
        };
    },

    projectInfo(p) {
        p = project(p);
        const i = store.info(p);
        i.editorOpen = isEditorProject(p);
        i.lastJob = i.ok ? lastJob(p) : null;
        i.running = !!(job && job.s.status === 'running');
        return i;
    },

    setPrefill(p) { prefill = p || null; return { ok: true }; },

    state() {
        const s = job ? job.s : last;
        const pf = prefill;
        prefill = null;
        if (!s) return { status: 'idle', prefill: pf };
        return Object.assign({}, s, { logs: s.logs.slice(-300), prefill: pf });
    },

    start(opts) {
        if (job && job.s.status === 'running') return { ok: false, error: 'Đang có một job chạy. Dừng nó trước.' };
        const p = project(opts && opts.project);
        const o = Object.assign({}, opts, { project: p, cocosPath: cocosExe() });
        if (!o.resume) {
            const errs = validate(o);
            if (errs.length) return { ok: false, error: errs.join('\n') };
        }
        selProject = p;
        startBridge(p);
        job = new Job(o, ctxFor(p));
        const j = job;
        j.run().then(() => {
            last = j.s;
            try {
                if (j.s.status === 'done') console.log('[Creative Factory] Xong job ' + j.s.job + ': ' + p);
                else if (j.s.status === 'failed') console.error('[Creative Factory] Lỗi: ' + j.s.error);
            } catch (e) { /* bỏ qua */ }
        });
        return { ok: true };
    },

    stop() { if (job && job.s.status === 'running') job.stop(); return { ok: true }; },

    sendRequest(text) {
        if (!(job && job.s.status === 'running')) return { ok: false, error: 'Không có job đang chạy: viết yêu cầu vào ô Prompt rồi bấm Tạo creative.' };
        const r = job.addRequest(text);
        return r ? { ok: true, n: r.n } : { ok: false, error: 'Job chưa sẵn sàng nhận yêu cầu, thử lại sau vài giây.' };
    },

    assess(f) {
        f = f || {};
        const o = {};
        for (const k of ['video', 'apk', 'unity', 'html']) { const v = cleanPath(f[k]); if (v && fs.existsSync(v)) o[k] = v; }
        if (!Object.keys(o).length) return { ok: true, empty: true, markdown: sources.GUIDE };
        try { const a = sources.assess(o, { ffmpeg: U.findFfmpeg(project()) }); return { ok: true, markdown: sources.toMarkdown(a) }; } catch (e) { return { ok: false, error: e.message }; }
    },

    // ------------------------------------------------------------ Creative Board
    boardPage(q) {
        q = q || {};
        const p = project(q.project);
        if (!store.isCocosProject(p)) return { ok: false, error: 'Không phải project Cocos: ' + p };
        const pg = store.page(p, q);
        for (const it of pg.items) it.thumbUrl = it.thumb && !q.noThumb ? thumbData(p, it.id) : '';
        return Object.assign({ ok: true, project: p, editorOpen: isEditorProject(p), task: task ? taskView() : null, running: !!(job && job.s.status === 'running'), runningJob: job && job.s.status === 'running' ? job.s.job : '' }, pg);
    },

    boardCreative(q) {
        const p = project(q && q.project);
        const id = q && q.id;
        const c = store.readCreative(p, id);
        if (!c) return { ok: false, error: 'Không có creative ' + id };
        const b = store.readBoard(p).items[id] || {};
        const v = store.validateOne(p, id);
        const ct = store.readContract(p);
        return { ok: true, id, json: c, board: b, validation: v, thumbUrl: thumbData(p, id), baseline: !!(ct && ct.baseline === id), active: store.activeId(p) === id, file: path.join(store.P(p).levels, id + '.json') };
    },

    boardSet(q) {
        const p = project(q && q.project);
        try { const n = store.setStatus(p, q.ids || [], q.status, q.note); return { ok: true, n }; } catch (e) { return { ok: false, error: e.message }; }
    },

    async boardApply(q) {
        const p = project(q && q.project);
        try {
            const f = store.apply(p, q.id);
            if (isEditorProject(p)) { try { await Editor.Message.request('asset-db', 'refresh-asset', 'db://assets/9.Levels/creatives/active.json'); } catch (e) { /* bỏ qua */ } }
            return { ok: true, file: f };
        } catch (e) { return { ok: false, error: e.message }; }
    },

    async boardPlay(q) {
        const p = project(q && q.project);
        const r = await render.play(p, q.id, { previewUrl: await previewUrl(p), cocosPath: cocosExe() });
        return r && r.ok ? { ok: true } : { ok: false, error: (r && (r.error || (r.results && JSON.stringify(r.results)))) || 'Không mở được' };
    },

    boardTrash(q) {
        const p = project(q && q.project);
        try { return Object.assign({ ok: true }, store.trashRejected(p, q && q.ids)); } catch (e) { return { ok: false, error: e.message }; }
    },

    /** Xoá khỏi board (q.hidden = true, file giữ nguyên) hoặc hiện lại (q.hidden = false). */
    boardHide(q) {
        const p = project(q && q.project);
        try { return { ok: true, n: store.setHidden(p, (q && q.ids) || [], q.hidden !== false) }; } catch (e) { return { ok: false, error: e.message }; }
    },

    /** Xoá hẳn JSON + thumbnail của creative (không hoàn tác). */
    boardDelete(q) {
        if (task && task.running) return { ok: false, error: 'Đang chụp / build hàng loạt, đợi xong rồi xoá.' };
        const p = project(q && q.project);
        try { return Object.assign({ ok: true }, store.deleteCreatives(p, (q && q.ids) || [])); } catch (e) { return { ok: false, error: e.message }; }
    },

    /** Chụp lại thumbnail (nền): which = 'missing' | 'all' | [ids]. */
    boardRender(q) {
        if (task && task.running) return { ok: false, error: task.kind === 'batch' ? 'Đang build hàng loạt, đợi xong.' : 'Đang chụp, đợi xong.' };
        if (job && job.s.status === 'running') return { ok: false, error: 'Job AI đang chạy, đợi xong rồi chụp lại.' };
        const p = project(q && q.project);
        let ids = Array.isArray(q.which) ? q.which : store.visibleIds(p);
        if (q.which === 'missing') ids = ids.filter((id) => !store.thumbFile(p, id));
        if (!ids.length) return { ok: true, n: 0 };
        task = { kind: 'shoot', running: true, total: ids.length, done: 0, ok: 0, logs: [], error: '', startedAt: Date.now() };
        const t = task;
        (async () => {
            try {
                const r = await render.thumbs(p, ids, {
                    previewUrl: await previewUrl(p), cocosPath: cocosExe(),
                    onLog: (l) => { t.logs.push(l); if (/^\s*(OK|LỖI)\s/.test(l)) t.done++; },
                });
                if (r.error) t.error = r.error;
                for (const [id, x] of Object.entries(r.results || {})) {
                    if (x.ok) t.ok++;
                    const b = store.readBoard(p).items[id] || {};
                    if (!x.ok) store.record(p, id, { status: 'error', error: 'Chụp: ' + (x.errors || []).slice(0, 2).join('; ') });
                    else if (b.status === 'error' && /^Chụp/.test(b.error || '')) store.record(p, id, { status: 'pending', error: '' }, true);
                    else if (!x.applied) store.record(p, id, { error: 'Creative không được áp dụng khi chạy (thiếu CreativeLoader?)' });
                }
            } catch (e) { t.error = String(e && e.message || e); }
            t.running = false;
            t.endedAt = Date.now();
        })();
        return { ok: true, n: ids.length };
    },

    boardTask() { return task ? taskView() : null; },

    // ------------------------------------------------------------ Build hàng loạt
    /** Kiểm bản build gốc + creative sẽ xuất. q: {project, from?, ids?, out?} */
    boardBatchCheck(q) {
        q = q || {};
        const p = project(q.project);
        try { return Object.assign({ editorOpen: isEditorProject(p) }, batch.check(p, { from: cleanPath(q.from), ids: q.ids, out: cleanPath(q.out) })); } catch (e) { return { ok: false, errors: [{ code: 'x', msg: e.message }], warnings: [] }; }
    },

    /** Chạy nền: q = {project, from, ids?, channels?, out?}. Tiến độ qua board-task (kind 'batch'). */
    boardBatchRun(q) {
        q = q || {};
        if (task && task.running) return { ok: false, error: task.kind === 'batch' ? 'Đang build hàng loạt, đợi xong.' : 'Đang chụp thumbnail, đợi xong.' };
        const p = project(q.project);
        const o = { from: cleanPath(q.from), ids: q.ids, channels: q.channels, out: cleanPath(q.out) };
        const ck = batch.check(p, o);
        if (!ck.ok) return { ok: false, error: ck.errors.map((e) => e.msg).join(' · ') };
        const nCh = q.channels && q.channels.length ? ck.channels.filter((c) => q.channels.includes(c)).length : ck.channels.length;
        task = { kind: 'batch', running: true, total: ck.ids.length * nCh, done: 0, ok: 0, logs: [], error: '', out: ck.out, startedAt: Date.now() };
        const t = task;
        (async () => {
            try {
                const r = await batch.run(p, Object.assign({}, o, {
                    onLog: (l) => { t.logs.push(l); try { console.log('[Creative Board] ' + l); } catch (e) { /* bỏ qua */ } },
                    onProgress: (d) => { t.done = d; },
                    shouldStop: () => t.stop,
                }));
                t.ok = r.written;
                if (!r.ok) t.error = r.failed.length + ' file lỗi (xem pcf-batch.json)';
            } catch (e) { t.error = String(e && e.message || e); }
            t.running = false;
            t.endedAt = Date.now();
        })();
        return { ok: true, total: t.total, out: ck.out };
    },

    boardBatchStop() { if (task && task.running && task.kind === 'batch') task.stop = true; return { ok: true }; },

    /** Chép runtime Creative mới (CreativeLoader v2…) vào project rồi cho editor nhập lại. */
    async boardUpdateRuntime(q) {
        const p = project(q && q.project);
        try {
            const w = store.installRuntime(p);
            if (w.length && isEditorProject(p)) { try { await refreshAssets(); } catch (e) { /* bỏ qua */ } }
            return { ok: true, written: w, runtime: store.runtimeStatus(p) };
        } catch (e) { return { ok: false, error: e.message }; }
    },

    openBuildPanel() {
        try { Editor.Message.send('builder', 'open', 'default'); return { ok: true }; } catch (e) { return { ok: false, error: e.message }; }
    },

    openPath(p) {
        p = cleanPath(p);
        if (!p || !fs.existsSync(p)) return { ok: false };
        try { require('electron').shell.openPath(p); return { ok: true }; } catch (e) { return { ok: false, error: e.message }; }
    },
};

function taskView() { return { kind: task.kind, running: task.running, total: task.total, done: task.done, ok: task.ok, error: task.error, out: task.out || '', log: task.logs.slice(-6) }; }

exports.load = function () { selProject = ''; };
exports.unload = function () {
    if (job && job.s.status === 'running') job.stop();
    stopBridge();
};
