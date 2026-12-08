'use strict';
/*
 * Ply Preview trong Cocos Creator.
 * - Đường chính: route /ply-preview trên server preview của Cocos (server-contribution.js).
 * - Dự phòng: nếu bản Creator không nạp contributions.server, tự mở server riêng (cổng 7720+, mở cho LAN).
 *   Ở chế độ dự phòng không có "Preview scene" (cần chạy cùng server với preview của Cocos).
 */
const fs = require('fs');
const http = require('http');
const path = require('path');
const { lanIps } = require('./core/handler');

const PKG = 'ply-preview';
let fallback = null; // { server, port }

const instance = () => require('./core/instance').getInstance();

function pingOnce(port) {
    return new Promise((resolve) => {
        const r = http.get({ host: '127.0.0.1', port, path: '/ply-preview/api/ping', timeout: 1500 }, (res) => {
            let b = '';
            res.on('data', (c) => { b += c; });
            res.on('end', () => { try { resolve(JSON.parse(b).ok === true); } catch (e) { resolve(false); } });
        });
        r.on('error', () => resolve(false));
        r.on('timeout', () => { r.destroy(); resolve(false); });
    });
}

/** Thử vài lần trước khi kết luận route không chạy (server Cocos có thể đang bận) */
async function ping(port) {
    for (let i = 0; i < 3; i++) {
        if (await pingOnce(port)) return true;
        await new Promise((r) => setTimeout(r, 300));
    }
    return false;
}

async function cocosPort() {
    try {
        const p = await Editor.Message.request('server', 'query-port');
        if (p) return p;
    } catch (e) { /* bỏ qua */ }
    return 7456;
}

function startFallback() {
    if (fallback) return Promise.resolve(fallback);
    const app = instance();
    return new Promise((resolve, reject) => {
        const server = http.createServer((req, res) => {
            Promise.resolve(app.handle(req, res)).catch(() => { try { res.writeHead(500); res.end(); } catch (e) { /* bỏ qua */ } });
        });
        let port = 7720;
        const tryListen = () => {
            server.once('error', (e) => {
                if (e.code === 'EADDRINUSE' && port < 7740) { port++; tryListen(); } else reject(e);
            });
            server.listen(port, '0.0.0.0', () => {
                fallback = { server, port };
                app.fallbackPort = port;
                resolve(fallback);
            });
        };
        tryListen();
    });
}

function stopFallback() {
    if (!fallback) return;
    try { fallback.server.close(); } catch (e) { /* bỏ qua */ }
    try { instance().fallbackPort = 0; } catch (e) { /* bỏ qua */ }
    fallback = null;
}

async function info() {
    const port = await cocosPort();
    if (await ping(port)) {
        stopFallback();
        return { mode: 'cocos', port, localBase: 'http://127.0.0.1:' + port + '/ply-preview/' };
    }
    const fb = await startFallback();
    console.warn('[' + PKG + '] Server preview của Cocos không nhận route /ply-preview, dùng server riêng cổng ' + fb.port);
    return { mode: 'fallback', port: fb.port, localBase: 'http://127.0.0.1:' + fb.port + '/ply-preview/' };
}

/** Thông tin cho panel (panel không gọi HTTP để tránh lỗi khác origin) */
async function state() {
    const i = await info();
    const app = instance();
    if (!app.state.scannedAt) app.rescan();
    return Object.assign({}, i, {
        root: app.state.root,
        rootExists: fs.existsSync(app.state.root),
        groups: app.state.groups.length,
        files: app.state.items.size,
        warnings: app.state.warnings.length,
        lan: lanIps().map((ip) => 'http://' + ip + ':' + i.port + '/ply-preview/'),
        canPreviewScene: i.mode === 'cocos',
    });
}

exports.methods = {
    openPanel() {
        Editor.Panel.open(PKG);
    },
    info,
    state,
    /** Mở trình duyệt bằng link IP LAN (copy thanh địa chỉ gửi máy khác là mở được); máy không có mạng thì dùng 127.0.0.1 */
    async openBrowser(hash, base) {
        const i = await info();
        const lan = lanIps().map((ip) => 'http://' + ip + ':' + i.port + '/ply-preview/');
        const url = (typeof base === 'string' && lan.includes(base) ? base : lan[0] || i.localBase) + (typeof hash === 'string' ? hash : '');
        await require('electron').shell.openExternal(url);
        return Object.assign({}, i, { opened: url });
    },
    async pickRoot() {
        const r = await Editor.Dialog.select({ title: 'Chọn thư mục tổng chứa các bản playable', type: 'directory', path: instance().state.root });
        const picked = r && !r.canceled && r.filePaths && r.filePaths[0];
        if (!picked) return null;
        instance().setRoot(picked);
        return picked;
    },
    rescan() {
        const app = instance();
        app.rescan();
        return { root: app.state.root, groups: app.state.groups.length, files: app.state.items.size };
    },
};

exports.load = function () { };

exports.unload = function () {
    stopFallback();
    try { require('./core/instance').dropInstance(); } catch (e) { /* bỏ qua */ }
    // Nạp lại code mới khi reload extension (server của Cocos detach rồi attach lại server-contribution.js)
    const dir = __dirname + path.sep;
    Object.keys(require.cache).forEach((k) => { if (k.startsWith(dir)) delete require.cache[k]; });
};
