'use strict';
/*
 * Chụp thumbnail creative và mở "Chơi thử", không gọi AI.
 * Nguồn chạy game:
 *   - editor đang mở chính project đó → server preview của editor (http://127.0.0.1:<port>/), không cần build;
 *   - ngược lại → build web-mobile bằng Cocos CLI (.pcf/tools/cocos-build.js) rồi phục vụ build/web-mobile.
 * Tool tiêm creative JSON vào trang (window.__PCF_CREATIVE__), nên một bản chạy dùng cho mọi creative.
 */
const fs = require('fs');
const path = require('path');
const cp = require('child_process');
const U = require('./util');
const store = require('./store');

const TOOLS = path.join(__dirname, '..', 'tools');

function nodeExe() {
    // Node của editor (Electron) có thể cũ, không có WebSocket: dùng node của hệ thống (>= 22)
    return U.which('node') || '';
}

/** Chạy node <script> và lấy dòng "PCF_SHOOT {json}" cuối. */
function runShoot(args, opts = {}) {
    return new Promise((resolve) => {
        const node = nodeExe();
        if (!node) { resolve({ ok: false, error: 'Không tìm thấy node (cần Node >= 22 trong PATH để chụp thumbnail).' }); return; }
        let out = '', err = '', done = false;
        const child = cp.spawn(node, [path.join(TOOLS, 'shoot.js'), ...args], { cwd: opts.cwd, windowsHide: true, detached: !!opts.early });
        if (opts.onSpawn) opts.onSpawn(child);
        child.stdout.on('data', (d) => {
            out += d;
            if (opts.early && !done && out.includes('PCF_SHOOT ')) {
                // chơi thử: báo ngay khi cửa sổ đã mở, tiến trình chạy tiếp tới khi người dùng đóng trình duyệt
                done = true;
                const line = out.split(/\r?\n/).find((l) => l.startsWith('PCF_SHOOT ')) || '';
                try { resolve(JSON.parse(line.slice(10))); } catch (e) { resolve({ ok: true }); }
                child.unref();
            }
            for (const l of String(d).split(/\r?\n/)) if (l.trim() && !l.startsWith('PCF_SHOOT ') && opts.onLog) opts.onLog('  ' + l.trim());
        });
        child.stderr.on('data', (d) => { err += d; });
        child.on('error', (e) => { err += e.message; });
        child.on('close', (code) => {
            if (done) return;
            const line = out.split(/\r?\n/).reverse().find((l) => l.startsWith('PCF_SHOOT '));
            let res = null;
            try { res = line ? JSON.parse(line.slice(10)) : null; } catch (e) { /* bỏ qua */ }
            if (!res) res = { ok: false, error: 'shoot.js thoát (code ' + code + '): ' + (err || out).slice(-800) };
            resolve(res);
        });
    });
}

/** Build web-mobile (khi editor không mở project). */
function build(project, cocosPath, opts = {}) {
    return new Promise((resolve) => {
        const node = nodeExe();
        if (!node) { resolve({ ok: false, error: 'Không tìm thấy node' }); return; }
        const script = fs.existsSync(path.join(project, '.pcf', 'tools', 'cocos-build.js')) ? path.join(project, '.pcf', 'tools', 'cocos-build.js') : path.join(TOOLS, 'cocos-build.js');
        const args = [script];
        if (cocosPath) args.push('--cocos', cocosPath);
        const child = cp.spawn(node, args, { cwd: project, windowsHide: true });
        if (opts.onSpawn) opts.onSpawn(child);
        let tail = '';
        const on = (d) => { tail = (tail + d).slice(-4000); for (const l of String(d).split(/\r?\n/)) if (l.trim() && opts.onLog) opts.onLog('  ' + l.trim()); };
        child.stdout.on('data', on); child.stderr.on('data', on);
        child.on('close', (code) => resolve({ ok: code === 0, error: code === 0 ? '' : 'Build lỗi (exit ' + code + '): ' + tail.slice(-600) }));
    });
}

/**
 * Nguồn chạy game cho project.
 * @param {object} ctx { previewUrl?: string, cocosPath?: string, build?: boolean, onLog, onSpawn }
 */
async function target(project, ctx = {}) {
    if (ctx.previewUrl) return { url: ctx.previewUrl, how: 'preview editor' };
    const dir = path.join(project, 'build', 'web-mobile');
    if (ctx.build !== false || !fs.existsSync(path.join(dir, 'index.html'))) {
        if (ctx.onLog) ctx.onLog('Build web-mobile để chụp (editor không mở project này)…');
        const r = await build(project, ctx.cocosPath, ctx);
        if (!r.ok) return { error: r.error };
    }
    return { dir, how: 'build/web-mobile' };
}

/**
 * Chụp thumbnail cho các creative → creatives/thumbs/<id>.jpg (hoặc outDir).
 * @returns {Promise<{ok:boolean, error?:string, results:Object<string,{ok,applied,errors,out}>}>}
 */
async function thumbs(project, ids, ctx = {}) {
    ids = (ids || []).filter((id) => fs.existsSync(path.join(store.P(project).levels, id + '.json')));
    if (!ids.length) return { ok: true, results: {} };
    const t = ctx.target || await target(project, ctx);
    if (t.error) return { ok: false, error: t.error, results: {} };
    const outDir = ctx.outDir || store.P(project).thumbs;
    const items = ids.map((id) => ({ id, file: path.join(store.P(project).levels, id + '.json'), out: path.join(outDir, id + '.jpg') }));
    const work = path.join(project, '.pcf', 'render');
    fs.mkdirSync(work, { recursive: true });
    const itemsFile = path.join(work, 'items-' + Date.now() + '.json');
    fs.writeFileSync(itemsFile, JSON.stringify(items));
    const ct = store.readContract(project) || {};
    const th = ct.thumb || {};
    const args = [t.url ? '--url' : '--dir', t.url || t.dir, '--items', itemsFile, '--wait', String(th.wait || 1500)];
    if (Array.isArray(th.steps) && th.steps.length) args.push('--steps', JSON.stringify(th.steps));
    const r = await runShoot(args, { cwd: project, onLog: ctx.onLog, onSpawn: ctx.onSpawn });
    try { fs.unlinkSync(itemsFile); } catch (e) { /* bỏ qua */ }
    if (!r.results) r.results = {};
    // ảnh .png cũ của cùng id (nếu có) không còn đúng
    if (!ctx.outDir) for (const id of ids) if (r.results[id] && r.results[id].ok) { try { fs.unlinkSync(path.join(outDir, id + '.png')); } catch (e) { /* không có */ } }
    return r;
}

/** Mở cửa sổ trình duyệt thật chạy creative (không tự đóng). */
async function play(project, id, ctx = {}) {
    const file = path.join(store.P(project).levels, id + '.json');
    if (!fs.existsSync(file)) return { ok: false, error: 'Không có creative ' + id };
    const t = await target(project, Object.assign({}, ctx, { build: false }));
    if (t.error) return { ok: false, error: t.error };
    return runShoot([t.url ? '--url' : '--dir', t.url || t.dir, '--creative', file, '--play'], { cwd: project, early: true });
}

module.exports = { thumbs, play, target, build, nodeExe };
