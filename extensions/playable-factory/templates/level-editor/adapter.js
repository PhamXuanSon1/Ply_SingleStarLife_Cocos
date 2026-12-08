'use strict';
/*
 * ADAPTER MẪU: thay bằng adapter cho dữ liệu level của game (xem skill pf-level-data).
 * Định dạng mẫu: { "cols": 6, "rows": 8, "cells": [[0,1,…], …], "objects": [{ "type": "car", "x": 1, "y": 2 }], "moves": 20 }
 *
 * Hợp đồng:
 *   palette      [{ value, color, label }]  giá trị ô và màu vẽ (phần tử đầu = tẩy khi chuột phải)
 *   objectTypes  [{ type, color, label }]   loại object đặt tự do (tuỳ chọn)
 *   snap         bước đặt object theo đơn vị lưới (0 = tự do)
 *   toGrid(level)          → { cols, rows, cells: rows×cols (hàng 0 ở trên), objects: [{ type, x, y, props? }], info? }
 *   fromGrid(grid, level)  → level mới (giữ các trường không hiện trên lưới). fromGrid(toGrid(L), L) phải bằng L.
 *   validate(level)        → [chuỗi lỗi] (tuỳ chọn)
 *   create(cols, rows)     → level trống (tuỳ chọn)
 */
module.exports = {
    palette: [
        { value: 0, color: '#2b2b2b', label: 'Trống' },
        { value: 1, color: '#7f8c8d', label: 'Tường' },
        { value: 2, color: '#e74c3c', label: 'Đỏ' },
        { value: 3, color: '#3498db', label: 'Xanh' },
        { value: 4, color: '#2ecc71', label: 'Lục' },
    ],
    objectTypes: [
        { type: 'car', color: '#f1c40f', label: 'Xe' },
        { type: 'exit', color: '#9b59b6', label: 'Lối ra' },
    ],
    snap: 1,

    toGrid(level) {
        return {
            cols: level.cols, rows: level.rows,
            cells: level.cells.map((r) => r.slice()),
            objects: (level.objects || []).map((o) => ({ type: o.type, x: o.x, y: o.y })),
            info: 'Số lượt: ' + level.moves,
        };
    },

    fromGrid(grid, level) {
        const out = Object.assign({}, level);
        out.cols = grid.cols; out.rows = grid.rows;
        out.cells = [];
        for (let y = 0; y < grid.rows; y++) {
            const row = [];
            for (let x = 0; x < grid.cols; x++) row.push(grid.cells[y] && grid.cells[y][x] != null ? grid.cells[y][x] : 0);
            out.cells.push(row);
        }
        out.objects = grid.objects.map((o) => ({ type: o.type, x: o.x, y: o.y }));
        return out;
    },

    validate(level) {
        const e = [];
        if (!(level.moves > 0)) e.push('moves phải > 0');
        if (!level.objects || !level.objects.some((o) => o.type === 'exit')) e.push('Thiếu lối ra');
        for (const o of level.objects || []) if (o.x < 0 || o.y < 0 || o.x >= level.cols || o.y >= level.rows) e.push(o.type + ' nằm ngoài lưới (' + o.x + ',' + o.y + ')');
        return e;
    },

    create(cols, rows) {
        return { cols, rows, cells: Array.from({ length: rows }, () => Array(cols).fill(0)), objects: [{ type: 'exit', x: cols - 1, y: 0 }], moves: 10 };
    },
};
