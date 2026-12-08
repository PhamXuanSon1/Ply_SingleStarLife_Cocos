'use strict';
/*
 * Phần dùng chung của Level Editor (không phụ thuộc Editor): đọc config, nạp adapter, liệt kê/đọc/ghi level,
 * chuyển JSON ↔ lưới qua adapter. main.js (trong editor) và selftest.js (ngoài editor) cùng dùng file này.
 */
const fs = require('fs');
const path = require('path');

const ROOT = __dirname;

function readConfig() {
    const c = JSON.parse(fs.readFileSync(path.join(ROOT, 'config.json'), 'utf8'));
    return Object.assign({ levelsDir: 'assets/9.Levels', filePattern: '^level_\\d+\\.json$', newFileFormat: 'level_{NNN}.json', adapter: 'adapter.js', indent: 2, title: 'Level Editor' }, c);
}

/** Thư mục project chứa extension (extensions/level-editor → ../..). */
function projectRoot() { return path.resolve(ROOT, '..', '..'); }

function levelsDir(cfg, project) {
    return path.isAbsolute(cfg.levelsDir) ? cfg.levelsDir : path.join(project || projectRoot(), cfg.levelsDir);
}

/** Nạp lại adapter mỗi lần gọi để sửa adapter.js là thấy ngay, không cần reload extension. */
function loadAdapter(cfg) {
    const p = path.resolve(ROOT, cfg.adapter);
    delete require.cache[require.resolve(p)];
    const a = require(p);
    for (const fn of ['toGrid', 'fromGrid']) if (typeof a[fn] !== 'function') throw new Error('adapter thiếu hàm ' + fn + '()');
    return a;
}

function listLevels(cfg, project) {
    const dir = levelsDir(cfg, project);
    if (!fs.existsSync(dir)) return [];
    const re = new RegExp(cfg.filePattern, 'i');
    return fs.readdirSync(dir).filter((f) => re.test(f)).sort((a, b) => a.localeCompare(b, undefined, { numeric: true }));
}

function safeName(name) {
    const n = path.basename(String(name || ''));
    if (!n || n !== name || !/\.json$/i.test(n)) throw new Error('Tên file level không hợp lệ: ' + name);
    return n;
}

function readLevel(cfg, name, project) {
    return JSON.parse(fs.readFileSync(path.join(levelsDir(cfg, project), safeName(name)), 'utf8'));
}

function normGrid(g) {
    g = Object.assign({ cols: 0, rows: 0, cells: [], objects: [], info: '' }, g || {});
    g.cols = Math.max(0, Math.floor(+g.cols || 0));
    g.rows = Math.max(0, Math.floor(+g.rows || 0));
    if (!Array.isArray(g.cells)) g.cells = [];
    if (!Array.isArray(g.objects)) g.objects = [];
    return g;
}

function validateLevel(adapter, level) {
    if (typeof adapter.validate !== 'function') return [];
    try { return (adapter.validate(level) || []).map(String); } catch (e) { return ['validate() lỗi: ' + e.message]; }
}

/** Chuỗi JSON có khoá sắp xếp, để so sánh hai level bất kể thứ tự khoá. */
function canonical(v) {
    if (Array.isArray(v)) return '[' + v.map(canonical).join(',') + ']';
    if (v && typeof v === 'object') return '{' + Object.keys(v).sort().map((k) => JSON.stringify(k) + ':' + canonical(v[k])).join(',') + '}';
    return JSON.stringify(v);
}

function nextName(cfg, project) {
    const used = new Set(listLevels(cfg, project));
    for (let i = 1; i < 10000; i++) {
        const n = cfg.newFileFormat.replace('{NNN}', String(i).padStart(3, '0'));
        if (!used.has(n)) return n;
    }
    throw new Error('Không tìm được tên file trống');
}

function stringify(cfg, level) { return JSON.stringify(level, null, cfg.indent) + '\n'; }

module.exports = { readConfig, projectRoot, levelsDir, loadAdapter, listLevels, safeName, readLevel, normGrid, validateLevel, canonical, nextName, stringify };
