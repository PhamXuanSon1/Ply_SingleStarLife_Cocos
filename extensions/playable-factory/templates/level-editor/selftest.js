#!/usr/bin/env node
'use strict';
/*
 * Kiểm tra Level Editor không cần mở Cocos:
 *   node extensions/level-editor/selftest.js [--dir <thư mục level>]
 * Với mỗi level: đọc JSON → toGrid → fromGrid phải ra đúng JSON cũ; lưới hợp lệ; validate() không báo lỗi.
 * Exit 0 = đạt, 1 = có lỗi, 2 = cấu hình/adapter hỏng.
 */
const fs = require('fs');
const path = require('path');
const C = require('./core');

const argv = process.argv.slice(2);
let cfg, adapter;
try {
    cfg = C.readConfig();
    const i = argv.indexOf('--dir');
    if (i >= 0) cfg.levelsDir = path.resolve(argv[i + 1]);
    adapter = C.loadAdapter(cfg);
} catch (e) { console.error('Cấu hình/adapter hỏng: ' + e.message); process.exit(2); }

const files = C.listLevels(cfg);
const dir = C.levelsDir(cfg);
if (!files.length) { console.error('Không có level nào khớp ' + cfg.filePattern + ' trong ' + dir); process.exit(1); }

let bad = 0;
for (const f of files) {
    const errs = [];
    let level;
    try { level = C.readLevel(cfg, f); } catch (e) { errs.push('JSON lỗi: ' + e.message); }
    if (level) {
        try {
            const g = C.normGrid(adapter.toGrid(JSON.parse(JSON.stringify(level))));
            if (g.cells.length && (g.cells.length !== g.rows || g.cells.some((r) => !Array.isArray(r) || r.length !== g.cols))) errs.push('cells không đúng kích thước rows×cols (' + g.rows + '×' + g.cols + ')');
            if (!g.cols || !g.rows) errs.push('cols/rows = 0');
            for (const o of g.objects) if (typeof o.x !== 'number' || typeof o.y !== 'number' || !o.type) errs.push('object thiếu type/x/y: ' + JSON.stringify(o));
            const back = adapter.fromGrid(JSON.parse(JSON.stringify(g)), JSON.parse(JSON.stringify(level)));
            if (C.canonical(back) !== C.canonical(level)) errs.push('toGrid → fromGrid làm đổi dữ liệu (mất hoặc sai trường)');
            const pal = new Set((adapter.palette || []).map((p) => JSON.stringify(p.value)));
            const unknown = new Set();
            for (const r of g.cells) for (const v of r) if (!pal.has(JSON.stringify(v))) unknown.add(JSON.stringify(v));
            if (unknown.size) errs.push('giá trị ô chưa có trong palette: ' + [...unknown].slice(0, 10).join(', '));
            const types = new Set((adapter.objectTypes || []).map((t) => t.type));
            const ut = [...new Set(g.objects.map((o) => o.type))].filter((t) => !types.has(t));
            if (ut.length) errs.push('loại object chưa có trong objectTypes: ' + ut.join(', '));
        } catch (e) { errs.push('adapter lỗi: ' + e.message); }
        errs.push(...C.validateLevel(adapter, level).map((x) => 'validate: ' + x));
    }
    if (errs.length) { bad++; console.log('✗ ' + f + '\n  - ' + errs.join('\n  - ')); } else console.log('✓ ' + f);
}
console.log((bad ? 'LỖI' : 'OK') + ': ' + (files.length - bad) + '/' + files.length + ' level đạt (' + dir + ')');
process.exit(bad ? 1 : 0);
