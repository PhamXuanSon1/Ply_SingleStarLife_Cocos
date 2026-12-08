#!/usr/bin/env node
'use strict';
/*
 * Ply Preview chạy độc lập, không cần Cocos Creator (cho UA, hoặc máy chỉ có file build).
 *
 *   node extensions/ply-preview/cli.js [thư mục] [--port 7700] [--lan] [--open]
 *
 * Thư mục mặc định: ./build/playable nếu có, rồi build/playable của project chứa extension, rồi thư mục hiện tại.
 */
const http = require('http');
const fs = require('fs');
const path = require('path');
const { exec } = require('child_process');
const { createPlyPreview, lanIps } = require('./core/handler');

function parseArgs(argv) {
    const o = { root: null, port: 7700, lan: false, open: false, help: false };
    for (let i = 0; i < argv.length; i++) {
        const a = argv[i];
        if (a === '--port' || a === '-p') o.port = parseInt(argv[++i], 10) || o.port;
        else if (a.startsWith('--port=')) o.port = parseInt(a.slice(7), 10) || o.port;
        else if (a === '--lan') o.lan = true;
        else if (a === '--open') o.open = true;
        else if (a === '-h' || a === '--help') o.help = true;
        else if (!a.startsWith('-') && !o.root) o.root = a;
    }
    return o;
}

const args = parseArgs(process.argv.slice(2));
if (args.help) {
    console.log([
        'Ply Preview: xem thử playable trong khung điện thoại giả lập.',
        '',
        '  node extensions/ply-preview/cli.js [thư mục] [--port 7700] [--lan] [--open]',
        '',
        '  thư mục   thư mục tổng chứa các bản (mặc định build/playable)',
        '  --port    cổng HTTP (bận thì tự thử cổng kế tiếp)',
        '  --lan     mở cho điện thoại / máy khác cùng mạng LAN (có QR trong giao diện)',
        '  --open    tự mở trình duyệt',
        '',
        'Trong Cocos Creator không cần lệnh này: mở menu Tools > Ply Preview.',
    ].join('\n'));
    process.exit(0);
}

function defaultRoot() {
    const cands = [path.resolve(process.cwd(), 'build/playable'), path.resolve(__dirname, '../../build/playable'), process.cwd()];
    return cands.find((p) => fs.existsSync(p)) || process.cwd();
}

const app = createPlyPreview({ root: args.root ? path.resolve(args.root) : defaultRoot(), mode: 'standalone', lan: args.lan });
const server = http.createServer((req, res) => {
    Promise.resolve(app.handle(req, res)).catch((e) => {
        console.error('[ply-preview] ' + (e && e.stack || e));
        try { if (!res.headersSent) res.writeHead(500); res.end(); } catch (er) { /* bỏ qua */ }
    });
});
process.on('unhandledRejection', (e) => console.error('[ply-preview] ' + (e && e.stack || e)));

function openBrowser(u) {
    const cmd = process.platform === 'win32' ? 'start "" "' + u + '"' : process.platform === 'darwin' ? 'open "' + u + '"' : 'xdg-open "' + u + '"';
    exec(cmd, () => { /* không mở được thì người dùng tự mở */ });
}

function listen(port, triesLeft) {
    server.once('error', (e) => {
        if (e.code === 'EADDRINUSE' && triesLeft > 0) return listen(port + 1, triesLeft - 1);
        console.error('Không mở được cổng ' + port + ': ' + e.message);
        process.exit(1);
    });
    server.listen(port, args.lan ? '0.0.0.0' : '127.0.0.1', () => {
        app.rescan();
        const local = 'http://localhost:' + port + '/';
        console.log('Ply Preview đang chạy: ' + local);
        console.log('Thư mục: ' + app.state.root + (fs.existsSync(app.state.root) ? '' : '  (không tồn tại, đổi trong giao diện)'));
        console.log('Tìm thấy ' + app.state.groups.length + ' bản, ' + app.state.items.size + ' file (' + app.state.scanMs + ' ms)');
        if (args.lan) for (const ip of lanIps()) console.log('Điện thoại cùng mạng LAN: http://' + ip + ':' + port + '/');
        console.log('Ctrl+C để dừng.');
        if (args.open) openBrowser(local);
    });
}

listen(args.port, 20);
