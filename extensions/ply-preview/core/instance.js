'use strict';
/*
 * Một instance Ply Preview cho cả editor (dùng chung giữa server contribution và main.js).
 * Thư mục tổng mặc định: <project>/build/playable.
 * Lưu ở <project>/local/ply-preview.json (local/ đã gitignore): thư mục tổng đã chọn và các biến đang chỉnh trên tab Biến.
 */
const fs = require('fs');
const path = require('path');
const { createPlyPreview } = require('./handler');

const KEY = '__plyPreviewInstance';

function projectPath() {
    try { if (typeof Editor !== 'undefined' && Editor.Project && Editor.Project.path) return Editor.Project.path; } catch (e) { /* bỏ qua */ }
    return process.cwd();
}

function settingsFile(project) {
    return path.join(project, 'local', 'ply-preview.json');
}

function readSettings(project) {
    try {
        const s = JSON.parse(fs.readFileSync(settingsFile(project), 'utf8'));
        return s && typeof s === 'object' ? s : {};
    } catch (e) {
        return {};
    }
}

function writeSettings(project, patch) {
    try {
        const s = Object.assign(readSettings(project), patch);
        fs.mkdirSync(path.dirname(settingsFile(project)), { recursive: true });
        fs.writeFileSync(settingsFile(project), JSON.stringify(s, null, 2), 'utf8');
    } catch (e) { /* không ghi được thì chỉ nhớ trong phiên */ }
}

function getInstance() {
    if (global[KEY]) return global[KEY];
    const project = projectPath();
    const saved = readSettings(project);
    const root = saved.root && fs.existsSync(saved.root) ? saved.root : path.join(project, 'build', 'playable');
    // Biến chỉnh trên tab Biến không lưu ra file nữa (chỉ sống trong phiên): xoá giá trị bản cũ đã lưu
    if (saved.vars !== undefined) writeSettings(project, { vars: undefined });
    global[KEY] = createPlyPreview({
        root,
        prefix: '/ply-preview',
        mode: 'cocos',
        project,
        initialVarsSchema: saved.varsSchema && Array.isArray(saved.varsSchema.fields) ? saved.varsSchema : null,
        onRootChange(r) { writeSettings(project, { root: r }); },
        // Hộp thoại chọn thư mục của hệ điều hành (trang trên chính máy này bấm "Hộp thoại Windows…")
        pickFolder: typeof Editor !== 'undefined' && Editor.Dialog ? async (cur) => {
            const r = await Editor.Dialog.select({ title: 'Chọn thư mục tổng chứa các bản playable', type: 'directory', path: cur });
            return r && !r.canceled && r.filePaths && r.filePaths[0] ? r.filePaths[0] : null;
        } : null,
        onSchemaChange(varsSchema) { writeSettings(project, { varsSchema }); },
    });
    return global[KEY];
}

function dropInstance() {
    // Dừng theo dõi thư mục trước khi bỏ instance (tắt / nạp lại extension)
    if (global[KEY] && global[KEY].close) { try { global[KEY].close(); } catch (e) { /* bỏ qua */ } }
    delete global[KEY];
}

module.exports = { getInstance, dropInstance, projectPath };
