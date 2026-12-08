#!/usr/bin/env node
'use strict';
/*
 * cocos-build.js: build web-mobile của project hiện tại bằng Cocos Creator CLI (headless, không cần mở editor).
 *   node .factory/tools/cocos-build.js [--cocos <CocosCreator.exe>] [--release] [--timeout 1200]
 * Đường dẫn Cocos lấy theo thứ tự: --cocos, biến COCOS_CREATOR, .factory/config.json (Playable Factory ghi sẵn).
 * Kết quả: build/web-mobile/index.html. Log đầy đủ: .factory/logs/cocos-build.log. Exit 0 khi build xong.
 * Không chạy khi project đang mở trong một editor khác (Cocos sẽ báo project bị khoá).
 */
const fs = require('fs');
const path = require('path');
const cp = require('child_process');
let reap = null;
try { reap = require('./reap'); } catch (e) { /* bản tool cũ không có reap.js */ }

const argv = process.argv.slice(2);
const get = (k) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : undefined; };
if (argv.includes('--help') || argv.includes('-h')) {
    console.log('Dùng: node .factory/tools/cocos-build.js [--cocos <exe>] [--release] [--timeout <giây>]');
    process.exit(0);
}

const project = process.cwd();
let cfg = {};
try { cfg = JSON.parse(fs.readFileSync(path.join(project, '.factory', 'config.json'), 'utf8')); } catch (e) { /* không có */ }
const cocos = get('--cocos') || process.env.COCOS_CREATOR || cfg.cocos;
if (!cocos || !fs.existsSync(cocos)) {
    console.error('Lỗi: không tìm thấy Cocos Creator. Truyền --cocos "<đường dẫn CocosCreator.exe>"');
    process.exit(2);
}
if (!fs.existsSync(path.join(project, 'package.json')) || !fs.existsSync(path.join(project, 'assets'))) {
    console.error('Lỗi: chạy lệnh từ gốc project Cocos (có package.json và assets/)');
    process.exit(2);
}

const release = argv.includes('--release');
const timeoutSec = +(get('--timeout') || 1500);
const logDir = path.join(project, '.factory', 'logs');
fs.mkdirSync(logDir, { recursive: true });
// Tham số qua file JSON để Cocos nhận đúng kiểu boolean (chuỗi "md5Cache=false" bị coi là string)
const cfgFile = path.join(logDir, 'build-config.json');
fs.writeFileSync(cfgFile, JSON.stringify({ platform: 'web-mobile', md5Cache: false, sourceMaps: false, debug: !release }, null, 1));
const opts = 'configPath=' + cfgFile;
const logFile = path.join(logDir, 'cocos-build.log');
const log = fs.createWriteStream(logFile);
const index = path.join(project, 'build', 'web-mobile', 'index.html');
const before = fs.existsSync(index) ? fs.statSync(index).mtimeMs : 0;
const started = Date.now();

console.log('Build web-mobile bằng ' + cocos);
console.log('(lần đầu có thể mất vài phút vì import toàn bộ asset)');
const child = cp.spawn(cocos, ['--project', project, '--build', opts], { cwd: project, windowsHide: true });
// Dọn sạch tiến trình Cocos của lần build này. Cocos CLI hay để lại renderer / crashpad-handler sau khi xong; chúng
// ăn RAM và (khi project mở bằng editor) có thể hiện thành cửa sổ thừa trong Alt+Tab. Chỉ nhắm tiến trình của build
// (cây của child + con mồ côi), không đụng editor của người dùng.
let swept = false;
const sweep = () => {
    if (swept) return;
    swept = true;
    try { if (process.platform === 'win32') cp.spawnSync('taskkill', ['/pid', String(child.pid), '/T', '/F'], { windowsHide: true }); else child.kill('SIGKILL'); } catch (e) { /* đã thoát */ }
    if (reap) { try { reap.reapCocos(); } catch (e) { /* bỏ qua */ } }
};
process.on('exit', sweep);
for (const sig of ['SIGINT', 'SIGTERM', 'SIGHUP', 'SIGBREAK']) { try { process.on(sig, () => process.exit(130)); } catch (e) { /* tín hiệu không có trên nền này */ } }
let tail = [];
const onData = (d) => {
    log.write(d);
    for (const l of String(d).split(/\r?\n/)) {
        if (!l.trim()) continue;
        tail.push(l); if (tail.length > 60) tail.shift();
        if (/error|fail|exception/i.test(l)) console.log('  ' + l.slice(0, 300));
    }
};
child.stdout.on('data', onData);
child.stderr.on('data', onData);
const timer = setTimeout(() => {
    console.error('Quá ' + timeoutSec + ' giây, dừng build.');
    try { if (process.platform === 'win32') cp.spawnSync('taskkill', ['/pid', String(child.pid), '/T', '/F']); else child.kill(); } catch (e) { /* bỏ qua */ }
}, timeoutSec * 1000);

child.on('close', (code) => {
    clearTimeout(timer);
    log.end();
    const after = fs.existsSync(index) ? fs.statSync(index).mtimeMs : 0;
    const fresh = after > before && after >= started - 2000;
    // Cocos 3.x: exit 36 = build thành công; một số bản trả 0
    const ok = fresh && (code === 36 || code === 0);
    console.log((ok ? 'BUILD OK' : 'BUILD LỖI') + ' · exit ' + code + ' · ' + Math.round((Date.now() - started) / 1000) + ' s · log: ' + path.relative(project, logFile));
    if (!ok) { console.log('--- 60 dòng log cuối ---'); console.log(tail.join('\n')); }
    else console.log('Bản build: build/web-mobile/index.html → chơi thử: node .factory/tools/playtest.js');
    sweep();
    process.exit(ok ? 0 : 1);
});
