'use strict';
/*
 * Level Editor (process chính của editor). Panel gửi lưới đã sửa; adapter.js chuyển lưới ↔ JSON của game.
 * Ghi file qua asset-db để Cocos cập nhật .meta.
 */
const fs = require('fs');
const path = require('path');
const C = require('./core');

function project() { try { return Editor.Project.path; } catch (e) { return C.projectRoot(); } }

function ctx() {
    const cfg = C.readConfig();
    return { cfg, adapter: C.loadAdapter(cfg), dir: C.levelsDir(cfg, project()) };
}

function dbUrl(file) {
    const rel = path.relative(project(), file).split(path.sep).join('/');
    return rel.startsWith('..') || path.isAbsolute(rel) ? '' : 'db://' + rel;
}

function describe(adapter) {
    return {
        palette: adapter.palette || [{ value: 0, color: '#222', label: 'Trống' }],
        objectTypes: adapter.objectTypes || [],
        snap: adapter.snap == null ? 1 : +adapter.snap,
    };
}

async function writeFile(file, text, isNew) {
    const url = dbUrl(file);
    if (url && typeof Editor !== 'undefined') {
        try {
            if (isNew) await Editor.Message.request('asset-db', 'create-asset', url, text);
            else { fs.writeFileSync(file, text); await Editor.Message.request('asset-db', 'refresh-asset', url); }
            return;
        } catch (e) { /* asset-db không nhận: ghi trực tiếp */ }
    }
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, text);
    if (url && typeof Editor !== 'undefined') { try { await Editor.Message.request('asset-db', 'refresh-asset', url); } catch (e) { /* bỏ qua */ } }
}

function wrap(fn) {
    return async (...a) => { try { return Object.assign({ ok: true }, await fn(...a)); } catch (e) { return { ok: false, error: String(e && e.message || e) }; } };
}

exports.methods = {
    openPanel() { Editor.Panel.open('level-editor'); },

    list: wrap(() => {
        const cfg = C.readConfig();
        return { title: cfg.title, dir: C.levelsDir(cfg, project()), files: C.listLevels(cfg, project()) };
    }),

    load: wrap((name) => {
        const { cfg, adapter } = ctx();
        const level = C.readLevel(cfg, name, project());
        return Object.assign({ name, level, grid: C.normGrid(adapter.toGrid(level)), errors: C.validateLevel(adapter, level) }, describe(adapter));
    }),

    /** Lưới (đã sửa trên panel) + level gốc → level mới. */
    compose: wrap((grid, level) => {
        const { adapter } = ctx();
        const out = adapter.fromGrid(C.normGrid(grid), JSON.parse(JSON.stringify(level)));
        return { level: out, errors: C.validateLevel(adapter, out) };
    }),

    /** JSON sửa tay trên panel → lưới. */
    parse: wrap((text) => {
        const { adapter } = ctx();
        const level = JSON.parse(text);
        return { level, grid: C.normGrid(adapter.toGrid(level)), errors: C.validateLevel(adapter, level) };
    }),

    save: wrap(async (name, level) => {
        const { cfg, adapter, dir } = ctx();
        const errors = C.validateLevel(adapter, level);
        await writeFile(path.join(dir, C.safeName(name)), C.stringify(cfg, level), false);
        return { errors };
    }),

    /** Tạo level mới: nhân bản `from` (object level) hoặc adapter.create(cols, rows). */
    create: wrap(async (from, cols, rows) => {
        const { cfg, adapter, dir } = ctx();
        let level = from ? JSON.parse(JSON.stringify(from)) : null;
        if (!level) {
            if (typeof adapter.create !== 'function') throw new Error('adapter chưa có create(cols, rows): hãy dùng Nhân bản');
            level = adapter.create(+cols || 6, +rows || 6);
        }
        const name = C.nextName(cfg, project());
        await writeFile(path.join(dir, name), C.stringify(cfg, level), true);
        return { name };
    }),
};

exports.load = function () {};
exports.unload = function () {};
