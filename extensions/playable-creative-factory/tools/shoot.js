#!/usr/bin/env node
'use strict';
/*
 * shoot.js (Playable Creative Factory): chụp thumbnail cho nhiều creative bằng MỘT bản chạy của game.
 * Mỗi creative: mở tab mới, tiêm window.__PCF_CREATIVE__ = <JSON> trước khi trang chạy (CreativeLoader dùng nó ở bản
 * preview/debug), chờ game sẵn sàng, chạy các bước chạm (nếu có), chụp riêng vùng canvas thành JPEG.
 * Không cần thư viện ngoài (Node >= 22: WebSocket có sẵn).
 *
 *   node shoot.js --url http://127.0.0.1:7456/ --items items.json [--size 405x880] [--wait 1500] [--width 360]
 *   node shoot.js --dir build/web-mobile --creative creatives/levels/c0003.json --out thumb.jpg
 *   node shoot.js --url ... --creative c.json --play           mở cửa sổ thật để chơi thử (không tự đóng)
 *
 * items.json: [{ "id": "c0003", "file": "creatives/levels/c0003.json", "out": "creatives/thumbs/c0003.jpg" }, …]
 * --steps '[{"tap":[0.5,0.6]},{"wait":500}]' chạy trước khi chụp (toạ độ 0..1 theo canvas), ví dụ để qua màn hướng dẫn.
 * Kết quả: dòng cuối stdout "PCF_SHOOT <json>" = { ok, results: { id: { ok, applied, errors[], out, ms } } }.
 */
const fs = require('fs');
const os = require('os');
const path = require('path');
const http = require('http');
const cp = require('child_process');
let reap = null;
try { reap = require('./reap'); } catch (e) { /* bản tool cũ không có reap.js */ }

const argv = process.argv.slice(2);
const opt = { size: '405x880', wait: 1500, width: 360, boot: 45000, quality: 82 };
for (let i = 0; i < argv.length; i++) {
    const a = argv[i], next = () => argv[++i];
    if (a === '--url') opt.url = next();
    else if (a === '--dir') opt.dir = next();
    else if (a === '--items') opt.items = next();
    else if (a === '--creative') opt.creative = next();
    else if (a === '--out') opt.out = next();
    else if (a === '--size') opt.size = next();
    else if (a === '--wait') opt.wait = +next();
    else if (a === '--width') opt.width = +next();
    else if (a === '--boot') opt.boot = +next();
    else if (a === '--quality') opt.quality = +next();
    else if (a === '--steps') opt.steps = next();
    else if (a === '--browser') opt.browser = next();
    else if (a === '--play') opt.play = true;
    else if (a === '--help' || a === '-h') { console.log(fs.readFileSync(__filename, 'utf8').split('*/')[0]); process.exit(0); }
    else { console.error('Lỗi: không hiểu tham số ' + a); process.exit(2); }
}
if (typeof WebSocket === 'undefined') { console.error('Lỗi: cần Node >= 22 (WebSocket có sẵn). Node hiện tại ' + process.version); process.exit(2); }
if (!opt.url && !opt.dir) { console.error('Lỗi: cần --url (server preview của Cocos) hoặc --dir (bản build web-mobile)'); process.exit(2); }

let items = [];
if (opt.items) items = JSON.parse(fs.readFileSync(opt.items, 'utf8'));
else if (opt.creative) items = [{ id: path.basename(opt.creative, '.json'), file: opt.creative, out: opt.out || path.basename(opt.creative, '.json') + '.jpg' }];
if (!items.length && !opt.play) { console.error('Lỗi: không có creative nào (--items hoặc --creative)'); process.exit(2); }
let steps = [];
if (opt.steps) { const s = opt.steps.trim(); steps = JSON.parse(s.startsWith('[') ? s : fs.readFileSync(s, 'utf8')); }
const [W, H] = opt.size.split('x').map(Number);

function findBrowser() {
    if (opt.browser) return opt.browser;
    const c = process.platform === 'win32' ? [
        'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
        'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
        'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
        path.join(os.homedir(), 'AppData', 'Local', 'Google', 'Chrome', 'Application', 'chrome.exe'),
    ] : [
        '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
        '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
        '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
    ];
    return c.find((p) => fs.existsSync(p));
}

const MIME = {
    '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
    '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.mp3': 'audio/mpeg',
    '.ogg': 'audio/ogg', '.wav': 'audio/wav', '.m4a': 'audio/mp4', '.wasm': 'application/wasm', '.bin': 'application/octet-stream',
    '.cconb': 'application/octet-stream', '.ttf': 'font/ttf', '.woff': 'font/woff', '.woff2': 'font/woff2',
};
function serve(root) {
    return new Promise((resolve) => {
        const server = http.createServer((req, res) => {
            let p = decodeURIComponent((req.url || '/').split('?')[0]);
            if (p.endsWith('/')) p += 'index.html';
            const file = path.join(root, p);
            if (!file.startsWith(root)) { res.writeHead(403); res.end(); return; }
            fs.readFile(file, (err, data) => {
                if (err) { res.writeHead(404); res.end('not found'); return; }
                res.writeHead(200, { 'Content-Type': MIME[path.extname(file).toLowerCase()] || 'application/octet-stream', 'Cache-Control': 'no-store' });
                res.end(data);
            });
        });
        server.listen(0, '127.0.0.1', () => resolve(server));
    });
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// PlayableSDK giả: bản preview không có SDK; nút CTA chỉ ghi log
const SDK_STUB = `if(!window.PlayableSDK)window.PlayableSDK={channel:'Preview',download:function(){console.log('[PCF-CTA] download')},game_end:function(){},game_start:function(){}};`;

class CDP {
    constructor(ws) {
        this.ws = ws; this.id = 0; this.pending = new Map(); this.handlers = [];
        ws.addEventListener('message', (e) => {
            const msg = JSON.parse(typeof e.data === 'string' ? e.data : Buffer.from(e.data).toString());
            if (msg.id && this.pending.has(msg.id)) {
                const { resolve, reject } = this.pending.get(msg.id);
                this.pending.delete(msg.id);
                if (msg.error) reject(new Error(msg.error.message)); else resolve(msg.result);
            } else if (msg.method) for (const h of this.handlers) h(msg);
        });
    }
    send(method, params = {}, sessionId) {
        const id = ++this.id;
        this.ws.send(JSON.stringify({ id, method, params, sessionId }));
        return new Promise((resolve, reject) => {
            const timer = setTimeout(() => { if (this.pending.has(id)) { this.pending.delete(id); reject(new Error('CDP timeout: ' + method)); } }, 60000);
            timer.unref();
            this.pending.set(id, { resolve: (v) => { clearTimeout(timer); resolve(v); }, reject: (e) => { clearTimeout(timer); reject(e); } });
        });
    }
    on(fn) { this.handlers.push(fn); }
}

// Tìm canvas game (trang preview của Cocos có thanh công cụ, có thể đặt game trong iframe cùng origin)
const FIND_CANVAS = `(function(){
  function best(doc){var b=null,a=0;Array.prototype.forEach.call(doc.querySelectorAll('canvas'),function(c){var r=c.getBoundingClientRect(),s=r.width*r.height;if(s>a){a=s;b=c;}});return b;}
  var c=document.getElementById('GameCanvas')||best(document),ox=0,oy=0,win=window;
  if(!c){var f=document.querySelector('iframe');if(f&&f.contentDocument){c=f.contentDocument.getElementById('GameCanvas')||best(f.contentDocument);var fr=f.getBoundingClientRect();ox=fr.left;oy=fr.top;win=f.contentWindow;}}
  if(!c)return null;var r=c.getBoundingClientRect();
  var pcf=null;try{pcf=win.__pcf?{id:win.__pcf.id,applied:!!win.__pcf.applied}:null}catch(e){}
  var ready=false;try{var cc=win.cc;ready=!!(cc&&cc.director&&cc.director.getScene()&&cc.director.getTotalFrames()>30)}catch(e){}
  return {x:r.left+ox,y:r.top+oy,w:r.width,h:r.height,pcf:pcf,ready:ready};
})()`;

// Ẩn bảng FPS / profiler (bản build debug và preview có thể bật) để thumbnail sạch
const HIDE_STATS = `(function(){function h(w){try{var cc=w.cc;if(cc&&cc.profiler&&cc.profiler.hideStats)cc.profiler.hideStats();}catch(e){}}
  h(window);var f=document.querySelector('iframe');if(f){try{h(f.contentWindow)}catch(e){}}return true;})()`;

async function main() {
    const browser = findBrowser();
    if (!browser) { console.error('Lỗi: không tìm thấy Edge/Chrome. Dùng --browser <exe>.'); process.exit(2); }
    let server = null, url = opt.url;
    if (!url) {
        const root = path.resolve(opt.dir);
        if (!fs.existsSync(path.join(root, 'index.html'))) { console.error('Lỗi: không có ' + path.join(root, 'index.html')); process.exit(2); }
        server = await serve(root);
        url = 'http://127.0.0.1:' + server.address().port + '/index.html';
    }

    // dọn trình duyệt mà các lần chạy trước bỏ lại (node bị timeout / kill cứng thì không kịp dọn)
    if (reap) { try { const n = reap.reapOrphans(); if (n) console.log('Đã dọn ' + n + ' trình duyệt headless bị bỏ lại từ lần chạy trước'); } catch (e) { /* bỏ qua */ } }
    const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'pcf-shoot-'));
    if (reap) reap.markOwner(profile, { play: !!opt.play });
    const bargs = [opt.play ? '' : '--headless=new', '--remote-debugging-port=0', '--user-data-dir=' + profile, '--no-first-run',
        '--no-default-browser-check', '--disable-extensions', opt.play ? '' : '--mute-audio', '--autoplay-policy=no-user-gesture-required',
        '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--window-size=' + (opt.play ? 460 : W) + ',' + (opt.play ? 940 : H), 'about:blank'].filter(Boolean);
    const proc = cp.spawn(browser, bargs, { stdio: 'ignore', windowsHide: !opt.play, detached: !!opt.play });
    const cleanup = () => {
        if (opt.play) return;
        try { proc.kill(); } catch (e) { /* bỏ qua */ }
        if (process.platform === 'win32') { try { cp.spawnSync('taskkill', ['/pid', String(proc.pid), '/T', '/F'], { windowsHide: true }); } catch (e) { /* bỏ qua */ } }
        if (reap) { try { reap.closeProfile(profile); } catch (e) { /* bỏ qua */ } }
        if (server) { server.close(); if (server.closeAllConnections) server.closeAllConnections(); }
        setTimeout(() => { try { fs.rmSync(profile, { recursive: true, force: true }); } catch (e) { /* bỏ qua */ } }, 500);
    };
    let cleaned = false;
    const cleanupOnce = () => { if (cleaned) return; cleaned = true; cleanup(); };
    process.on('exit', cleanupOnce);
    for (const sig of ['SIGINT', 'SIGTERM', 'SIGHUP', 'SIGBREAK']) { try { process.on(sig, () => process.exit(130)); } catch (e) { /* tín hiệu không có trên nền này */ } }

    const summary = { ok: true, url, results: {} };
    try {
        const portFile = path.join(profile, 'DevToolsActivePort');
        let lines = null;
        for (let i = 0; i < 200 && !lines; i++) {
            await sleep(100);
            try { const t = fs.readFileSync(portFile, 'utf8').trim().split(/\r?\n/); if (t.length >= 2) lines = t; } catch (e) { /* chưa có */ }
        }
        if (!lines) throw new Error('trình duyệt không mở cổng debug');
        const ws = new WebSocket('ws://127.0.0.1:' + lines[0] + lines[1]);
        await new Promise((res, rej) => { ws.addEventListener('open', res); ws.addEventListener('error', () => rej(new Error('không kết nối được CDP'))); });
        const cdp = new CDP(ws);

        if (opt.play) {
            // Chơi thử: tiêm creative vào tab đang mở rồi để người dùng chơi (cửa sổ không tự đóng)
            const { targetInfos } = await cdp.send('Target.getTargets');
            const page = targetInfos.find((t) => t.type === 'page');
            const { sessionId } = await cdp.send('Target.attachToTarget', { targetId: page.targetId, flatten: true });
            const S = (m, p) => cdp.send(m, p, sessionId);
            await S('Page.enable');
            await S('Page.addScriptToEvaluateOnNewDocument', { source: SDK_STUB });
            if (items[0]) await S('Page.addScriptToEvaluateOnNewDocument', { source: 'window.__PCF_CREATIVE__=' + fs.readFileSync(items[0].file, 'utf8') + ';' });
            await S('Page.navigate', { url });
            console.log('PCF_SHOOT ' + JSON.stringify({ ok: true, play: true, url }));
            ws.close();
            if (!server) { proc.unref(); process.exit(0); }
            // bản build: giữ server tới khi người dùng đóng trình duyệt
            proc.on('exit', () => { server.close(); process.exit(0); });
            return;
        }

        for (const it of items) {
            const r = { ok: false, applied: false, errors: [], out: it.out, ms: 0 };
            const t0 = Date.now();
            let targetId = null;
            try {
                const data = fs.readFileSync(it.file, 'utf8');
                JSON.parse(data);
                ({ targetId } = await cdp.send('Target.createTarget', { url: 'about:blank' }));
                const { sessionId } = await cdp.send('Target.attachToTarget', { targetId, flatten: true });
                const S = (m, p) => cdp.send(m, p, sessionId);
                cdp.on((msg) => {
                    if (msg.sessionId !== sessionId) return;
                    if (msg.method === 'Runtime.exceptionThrown') {
                        const d = msg.params.exceptionDetails;
                        r.errors.push(((d.exception && d.exception.description) || d.text || 'exception').slice(0, 600));
                    } else if (msg.method === 'Runtime.consoleAPICalled' && msg.params.type === 'error') {
                        r.errors.push(msg.params.args.map((a) => a.value !== undefined ? String(a.value) : (a.description || a.type)).join(' ').slice(0, 600));
                    }
                });
                await S('Runtime.enable'); await S('Page.enable');
                await S('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: 1, mobile: true });
                await S('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
                await S('Page.addScriptToEvaluateOnNewDocument', { source: SDK_STUB + 'window.__PCF_CREATIVE__=' + data + ';' });
                await S('Page.navigate', { url });
                const ev = async (expr) => {
                    const x = await S('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
                    return x.exceptionDetails ? null : x.result.value;
                };
                let info = null;
                while (Date.now() - t0 < opt.boot) {
                    info = await ev(FIND_CANVAS).catch(() => null);
                    if (info && info.ready) break;
                    await sleep(250);
                }
                if (!info || !info.ready) throw new Error('game chưa sẵn sàng sau ' + opt.boot + ' ms');
                r.applied = !!(info.pcf && info.pcf.applied && info.pcf.id === JSON.parse(data).id);
                if (!r.applied) r.errors.push('creative không được áp dụng (window.__pcf.id = ' + JSON.stringify(info.pcf && info.pcf.id) + '): scene chưa có CreativeLoader, hoặc đang chạy bản build release');
                for (const st of steps) {
                    if (st.wait != null) await sleep(st.wait);
                    else if (st.tap) {
                        const x = info.x + st.tap[0] * info.w, y = info.y + st.tap[1] * info.h;
                        await S('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y, id: 1 }] });
                        await sleep(60);
                        await S('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
                    }
                }
                await ev(HIDE_STATS);
                await sleep(opt.wait);
                info = (await ev(FIND_CANVAS)) || info;
                const scale = info.w > 0 ? Math.min(1, opt.width / info.w) : 1;
                const { data: jpg } = await S('Page.captureScreenshot', {
                    format: 'jpeg', quality: opt.quality,
                    clip: { x: Math.max(0, info.x), y: Math.max(0, info.y), width: Math.max(1, info.w), height: Math.max(1, info.h), scale },
                });
                fs.mkdirSync(path.dirname(path.resolve(it.out)), { recursive: true });
                fs.writeFileSync(it.out, Buffer.from(jpg, 'base64'));
                r.ok = true;
            } catch (e) {
                r.errors.unshift(String(e && e.message || e));
            } finally {
                r.ms = Date.now() - t0;
                if (targetId) { try { await cdp.send('Target.closeTarget', { targetId }); } catch (e) { /* bỏ qua */ } }
            }
            summary.results[it.id] = r;
            if (!r.ok) summary.ok = false;
            console.log((r.ok ? 'OK  ' : 'LỖI ') + it.id + ' · ' + r.ms + ' ms' + (r.applied ? '' : ' · chưa áp dụng creative') + (r.errors.length ? ' · ' + r.errors[0].slice(0, 160) : ''));
        }
        ws.close();
    } catch (e) {
        summary.ok = false;
        summary.error = String(e && e.message || e);
        console.error('Lỗi: ' + summary.error);
    } finally {
        cleanupOnce();
    }
    console.log('PCF_SHOOT ' + JSON.stringify(summary));
    setTimeout(() => process.exit(summary.ok ? 0 : 1), 300);
}

main();
