'use strict';
/*
 * Canh project base: chụp danh sách file (kích thước + mtime) trước khi chạy, so lại sau mỗi giai đoạn.
 * Chỉ đọc. Bỏ qua các thư mục Cocos tự sinh (library, temp, …) và node_modules.
 */
const fs = require('fs');
const path = require('path');

const SKIP = new Set(['library', 'temp', 'build', 'profiles', 'local', '.git', 'node_modules']);

/** @param {string[]} [skipRel] đường dẫn tương đối (dạng a/b) bỏ qua, ví dụ thư viện skill của tool */
function snapshot(root, skipRel = []) {
    const skipR = new Set(skipRel);
    const map = new Map();
    const walk = (dir, rel) => {
        let list;
        try { list = fs.readdirSync(dir, { withFileTypes: true }); } catch (e) { return; }
        for (const d of list) {
            if (SKIP.has(d.name)) continue;
            const r = rel ? rel + '/' + d.name : d.name;
            if (skipR.has(r)) continue;
            const full = path.join(dir, d.name);
            if (d.isDirectory()) walk(full, r);
            else {
                try {
                    const st = fs.statSync(full);
                    map.set(r, st.size + ':' + Math.round(st.mtimeMs));
                } catch (e) { /* bỏ qua */ }
            }
        }
    };
    walk(root, '');
    return map;
}

/** Trả về { added, removed, changed } (mảng đường dẫn tương đối). */
function diff(before, after) {
    const added = [], removed = [], changed = [];
    for (const [k, v] of after) {
        if (!before.has(k)) added.push(k);
        else if (before.get(k) !== v) changed.push(k);
    }
    for (const k of before.keys()) if (!after.has(k)) removed.push(k);
    return { added, removed, changed, count: added.length + removed.length + changed.length };
}

module.exports = { snapshot, diff };
