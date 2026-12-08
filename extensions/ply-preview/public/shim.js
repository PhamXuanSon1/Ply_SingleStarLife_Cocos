/*
 * Ply Preview shim: server chèn file này vào ngay sau <head> của playable, chạy trước mọi script khác.
 * - Giả lập API của network (mraid, dapi, FbPlayableAd, ExitApi, install, openAppStore...) và ghi lại lời gọi CTA.
 * - Bọc PlayableSDK (download, game_end...), đọc store link.
 * - Đếm số lần chạm, bắt lỗi console / request ra ngoài, báo khi Cocos vào scene.
 * - Giả lập điện thoại: user agent, devicePixelRatio, chuyển chuột thành touch.
 * Gửi sự kiện cho trang Ply Preview bằng postMessage. Mở trực tiếp (điện thoại thật) thì hiện toast.
 * Lưu ý: không viết chuỗi đóng thẻ script hay mở comment HTML trong file này (file được nhúng inline).
 */
(function () {
    'use strict';
    if (window.__ply) return;
    var CFG = window.__PLY_CFG || {};
    var CH = CFG.channel || '';
    var t0 = performance.now();
    var P = window.__ply = { cfg: CFG, touches: 0, events: [], muted: false, hidden: false, logCount: 0 };

    var embedded = false;
    try { embedded = window.parent !== window && !!window.parent.__plyHost; } catch (e) { embedded = false; }

    function now() { return Math.round(performance.now() - t0); }
    function str(v) {
        if (v == null) return String(v);
        if (typeof v === 'string') return v;
        if (v instanceof Error) return v.name + ': ' + v.message;
        if (typeof ErrorEvent !== 'undefined' && v instanceof ErrorEvent) return (v.message || 'ErrorEvent') + (v.error && v.error.stack ? ' ' + String(v.error.stack).slice(0, 300) : '');
        if (typeof PromiseRejectionEvent !== 'undefined' && v instanceof PromiseRejectionEvent) return 'Promise bị lỗi: ' + str(v.reason);
        if (typeof Event !== 'undefined' && v instanceof Event) return v.type + (v.target && v.target.src ? ' ' + v.target.src : '');
        try { return JSON.stringify(v); } catch (e) { return String(v); }
    }
    function fmt(args) {
        var out = [];
        for (var i = 0; i < args.length; i++) out.push(str(args[i]));
        return out.join(' ').slice(0, 1500);
    }

    function emit(type, msg, extra) {
        var ev = { __ply: 1, type: type, msg: String(msg == null ? '' : msg).slice(0, 2000), t: now(), touch: P.touches };
        if (extra) for (var k in extra) if (Object.prototype.hasOwnProperty.call(extra, k)) ev[k] = extra[k];
        if (P.events.length < 5000) P.events.push(ev);
        if (embedded) {
            try { window.parent.postMessage(ev, '*'); } catch (e) { /* bỏ qua */ }
        } else {
            toast(ev);
        }
    }
    P.emit = emit;

    // ------------------------------------------------------------ toast khi mở trực tiếp (không có Ply Preview bao ngoài)
    var toastBox = null;
    function toast(ev) {
        var show = { cta: 1, end: 1, error: 1, 'console-error': 1, scene: 1, net: 1 };
        if (!show[ev.type]) return;
        if (!document.body) { setTimeout(function () { toast(ev); }, 200); return; }
        if (!toastBox) {
            toastBox = document.createElement('div');
            // Đặt ở mép trên (dưới tai thỏ) để không che nút Install thường nằm ở đáy
            toastBox.style.cssText = 'position:fixed;left:44px;right:8px;top:calc(env(safe-area-inset-top, 0px) + 8px);z-index:2147483647;pointer-events:none;' +
                'display:flex;flex-direction:column;gap:4px;font:11.5px/1.35 system-ui,sans-serif';
            document.body.appendChild(toastBox);
        }
        var colors = { cta: '#1d7a4a', end: '#2a52c2', error: '#b4322e', 'console-error': '#b4322e', scene: '#333', net: '#8f5b00' };
        var labels = { cta: 'CTA', end: 'GAME END', error: 'LỖI', 'console-error': 'LỖI', scene: 'SCENE', net: 'REQUEST NGOÀI' };
        var d = document.createElement('div');
        d.style.cssText = 'background:' + colors[ev.type] + ';color:#fff;padding:5px 8px;border-radius:7px;opacity:.88;overflow-wrap:anywhere';
        d.textContent = labels[ev.type] + ' · chạm ' + ev.touch + ' · ' + (ev.t / 1000).toFixed(1) + 's · ' + ev.msg.slice(0, 140);
        toastBox.appendChild(d);
        while (toastBox.childNodes.length > 3) toastBox.removeChild(toastBox.firstChild);
        setTimeout(function () { if (d.parentNode) d.parentNode.removeChild(d); }, ev.type === 'scene' ? 2000 : 5000);
    }

    function def(obj, key, val) {
        try { Object.defineProperty(obj, key, { configurable: true, get: function () { return val; } }); } catch (e) { /* bỏ qua */ }
    }

    // ------------------------------------------------------------ giả lập điện thoại
    if (CFG.emulate) {
        if (CFG.ua) {
            def(navigator, 'userAgent', CFG.ua);
            def(navigator, 'appVersion', CFG.ua.replace(/^Mozilla\//, ''));
            def(navigator, 'platform', CFG.platform || '');
            def(navigator, 'vendor', CFG.os === 'ios' ? 'Apple Computer, Inc.' : 'Google Inc.');
            try { if (navigator.userAgentData) def(navigator, 'userAgentData', undefined); } catch (e) { /* bỏ qua */ }
        }
        def(navigator, 'maxTouchPoints', 5);
        if (CFG.dpr) def(window, 'devicePixelRatio', CFG.dpr);
        // Màn hình của máy giả lập = khung (thay vì màn hình máy tính)
        ['width', 'availWidth'].forEach(function (k) { try { Object.defineProperty(screen, k, { configurable: true, get: function () { return window.innerWidth; } }); } catch (e) { /* bỏ qua */ } });
        ['height', 'availHeight'].forEach(function (k) { try { Object.defineProperty(screen, k, { configurable: true, get: function () { return window.innerHeight; } }); } catch (e) { /* bỏ qua */ } });
    }

    // ------------------------------------------------------------ đếm chạm (mọi loại con trỏ, chỉ ngón chính)
    window.addEventListener('pointerdown', function (e) {
        if (!e.isPrimary) return;
        // Giả lập cảm ứng: chỉ chuột trái mới thành touch, nên chỉ đếm chuột trái
        if (CFG.emulate && CFG.touch && e.pointerType === 'mouse' && e.button !== 0) return;
        P.touches++;
        emit(P.touches === 1 ? 'touch' : 'touch-n', P.touches === 1 ? 'Chạm đầu tiên' : 'Chạm #' + P.touches);
    }, true);

    // ------------------------------------------------------------ chuyển chuột thành touch (như điện thoại)
    if (CFG.emulate && CFG.touch && typeof TouchEvent === 'function' && typeof Touch === 'function') {
        try { if (document.documentElement.ontouchstart === undefined) document.documentElement.ontouchstart = null; } catch (e) { /* bỏ qua */ }
        try { if (!('ontouchstart' in window)) window.ontouchstart = null; } catch (e) { /* bỏ qua */ }
        try { if (document.ontouchstart === undefined) document.ontouchstart = null; } catch (e) { /* bỏ qua */ }

        var active = null;      // phần tử nhận touchstart
        var suppress = false;   // touchstart bị preventDefault => chặn mouse event "tương thích" như trình duyệt mobile
        var last = null;
        var makeTouch = function (e, target) {
            return new Touch({
                identifier: 1, target: target, clientX: e.clientX, clientY: e.clientY, pageX: e.pageX, pageY: e.pageY,
                screenX: e.screenX, screenY: e.screenY, radiusX: 2, radiusY: 2, rotationAngle: 0, force: 1,
            });
        };
        var fireTouch = function (type, e, target, ended) {
            var t = makeTouch(e, target);
            var ev = new TouchEvent(type, {
                bubbles: true, cancelable: true, composed: true, view: window,
                touches: ended ? [] : [t], targetTouches: ended ? [] : [t], changedTouches: [t],
            });
            target.dispatchEvent(ev);
            return ev;
        };
        window.addEventListener('pointerdown', function (e) {
            if (e.pointerType !== 'mouse' || e.button !== 0) return;
            active = e.target || document.documentElement;
            last = e;
            try { active.setPointerCapture && active.setPointerCapture(e.pointerId); } catch (er) { /* bỏ qua */ }
            suppress = fireTouch('touchstart', e, active, false).defaultPrevented;
        }, true);
        window.addEventListener('pointermove', function (e) {
            if (!active || e.pointerType !== 'mouse') return;
            last = e;
            fireTouch('touchmove', e, active, false);
        }, true);
        var finish = function (type) {
            return function (e) {
                if (!active || (e && e.pointerType && e.pointerType !== 'mouse')) return;
                fireTouch(type, e && e.clientX != null ? e : last, active, true);
                active = null;
            };
        };
        window.addEventListener('pointerup', finish('touchend'), true);
        window.addEventListener('pointercancel', finish('touchcancel'), true);
        window.addEventListener('blur', function () { if (active && last) finish('touchcancel')(last); });
        var block = function (e) {
            if (e.isTrusted && (suppress || (e.type === 'mousemove' && !active))) { e.stopImmediatePropagation(); }
        };
        ['mousedown', 'mouseup', 'mousemove', 'click', 'dblclick', 'contextmenu'].forEach(function (t) { window.addEventListener(t, block, true); });
        // Điện thoại không có con lăn chuột
        window.addEventListener('wheel', function (e) { if (e.isTrusted) e.stopImmediatePropagation(); }, { capture: true, passive: true });
    }

    // ------------------------------------------------------------ CTA / game end
    var ctaApis = [];
    function cta(api, url) {
        var u = url == null ? '' : String(url);
        ctaApis.push(api);
        emit('cta', api + '(' + u + ')', { api: api, url: u });
    }
    function gameEnd(src) { emit('end', src, { api: src }); }
    P.cta = cta;

    var all = !CH; // không rõ kênh (builder khác, ví dụ adapter ppgee): giả lập mọi API
    var has = function (list) { return all || list.indexOf(CH) >= 0; };

    // MRAID
    var mL = {}, mState = 'loading';
    function mFire(e) {
        var a = Array.prototype.slice.call(arguments, 1);
        (mL[e] || []).slice().forEach(function (f) {
            try { f.apply(null, a); } catch (x) { emit('error', 'mraid listener ' + e + ': ' + str(x)); }
        });
    }
    // IronSource cũng nhận MRAID (adapter ppgee gọi mraid.open); file có thẻ mraid.js (đã thay) thì luôn cần mraid
    var hadMraidTag = (CFG.removed || []).some(function (u) { return /mraid\.js/i.test(u); });
    if (hadMraidTag || has(['AppLovin', 'Unity', 'MRAID', 'Chartboost', 'InMobi', 'Video', 'IronSource'])) {
        var size = function () { return { width: window.innerWidth, height: window.innerHeight }; };
        var pos = function () { return { x: 0, y: 0, width: window.innerWidth, height: window.innerHeight }; };
        window.mraid = {
            getVersion: function () { return '3.0'; },
            getState: function () { return mState; },
            isViewable: function () { return !P.hidden; },
            addEventListener: function (e, f) { (mL[e] = mL[e] || []).push(f); },
            removeEventListener: function (e, f) { mL[e] = (mL[e] || []).filter(function (x) { return x !== f; }); },
            open: function (url) { cta('mraid.open', url); },
            close: function () { emit('sdk', 'mraid.close()'); },
            unload: function () { emit('sdk', 'mraid.unload()'); },
            expand: function () {}, resize: function () {}, useCustomClose: function () {},
            setOrientationProperties: function () {}, getOrientationProperties: function () { return { allowOrientationChange: true, forceOrientation: 'none' }; },
            setExpandProperties: function () {}, getExpandProperties: function () { var s = size(); return { width: s.width, height: s.height, useCustomClose: false, isModal: true }; },
            setResizeProperties: function () {}, getResizeProperties: function () { return {}; },
            getPlacementType: function () { return 'interstitial'; },
            getScreenSize: size, getMaxSize: size, getCurrentPosition: pos, getDefaultPosition: pos,
            getAudioVolume: function () { return P.muted ? 0 : 100; },
            supports: function () { return false; },
            playVideo: function (u) { emit('sdk', 'mraid.playVideo(' + u + ')'); },
            storePicture: function () {}, createCalendarEvent: function () {},
        };
        setTimeout(function () {
            mState = 'default';
            mFire('ready');
            mFire('stateChange', 'default');
        }, 60);
    }

    // IronSource DAPI
    var dL = {};
    function dFire(e, v) { (dL[e] || []).slice().forEach(function (f) { try { f(v); } catch (x) { emit('error', 'dapi listener ' + e + ': ' + str(x)); } }); }
    if (has(['IronSource'])) {
        window.dapi = {
            isReady: function () { return true; },
            isViewable: function () { return !P.hidden; },
            addEventListener: function (e, f) { (dL[e] = dL[e] || []).push(f); },
            removeEventListener: function (e, f) { dL[e] = (dL[e] || []).filter(function (x) { return x !== f; }); },
            getScreenSize: function () { return { width: window.innerWidth, height: window.innerHeight }; },
            getAudioVolume: function () { return P.muted ? 0 : 100; },
            openStoreUrl: function () { cta('dapi.openStoreUrl', ''); },
        };
    }

    if (has(['Facebook', 'Moloco', 'InMobi'])) window.FbPlayableAd = { onCTAClick: function () { cta('FbPlayableAd.onCTAClick', ''); } };
    // File có thẻ SDK của network (đã thay) thì luôn cần API tương ứng, dù tên file ghi kênh gì
    var hadTag = function (re) { return (CFG.removed || []).some(function (u) { return re.test(u); }); };
    if (has(['Google']) || hadTag(/exitapi\.js/i)) window.ExitApi = { exit: function () { cta('ExitApi.exit', ''); } };
    var ttTag = hadTag(/playable-sdk\.js/i);
    if (has(['TikTok', 'OceanEngine', 'Pangle']) || ttTag) window.openAppStore = function () { cta('openAppStore', ''); };
    if (has(['TikTok', 'OceanEngine', 'Pangle', 'Kuaishou', 'Kwai']) || ttTag) {
        window.playableSDK = {
            openAppStore: function () { cta('playableSDK.openAppStore', ''); },
            sendEvent: function (n) { emit('analytics', 'playableSDK.sendEvent ' + str(n)); },
        };
    }
    if (has(['Mintegral'])) {
        window.install = function () { cta('install', ''); };
        window.gameReady = function () {
            emit('sdk', 'gameReady()');
            setTimeout(function () { if (typeof window.gameStart === 'function') window.gameStart(); }, 0);
        };
        window.gameEnd = function () { gameEnd('gameEnd()'); };
        window.gameRetry = function () { emit('sdk', 'gameRetry()'); };
    }
    if (has(['MyTarget'])) window.MTRG = { onCTAClick: function () { cta('MTRG.onCTAClick', ''); } };
    if (has(['Snapchat'])) window.snapchatCta = function () { cta('snapchatCta', ''); };
    if (has(['BIGO'])) {
        window.BGY_MRAID = {
            open: function () { cta('BGY_MRAID.open', ''); },
            gameReady: function () { emit('sdk', 'BGY_MRAID.gameReady()'); },
            gameEnd: function () { gameEnd('BGY_MRAID.gameEnd()'); },
        };
    }
    if (has(['UnityPlayworks'])) {
        window.Luna = {
            Unity: {
                Playable: { InstallFullGame: function () { cta('Luna.InstallFullGame', ''); } },
                LifeCycle: { GameEnded: function () { gameEnd('Luna.GameEnded()'); } },
            },
        };
    }
    if (has(['Tencent'])) {
        window.GDTUnSdk = function () { this.playAble = { onClick: function () { cta('GDT.onClick', ''); } }; };
    }
    if (has(['AppLovin'])) {
        window.ALPlayableAnalytics = {
            trackEvent: function (name) { emit('analytics', String(name) + (arguments.length > 1 ? ' ' + fmt(Array.prototype.slice.call(arguments, 1)) : '')); },
        };
    }

    // File không có lớp vỏ network (ví dụ single-file của adapter ppgee): game gọi redirectStore()/onGameEnd() mà file không định nghĩa.
    // Đặt sẵn bản dự phòng gọi API của kênh đang giả lập. File có lớp vỏ thật khai báo lại các hàm này thì bản của file thắng.
    if (CFG.channelGuessed) {
        var storeUrls = { ios: '', android: '' };
        window.setStoreUrl = function (ios, android) {
            storeUrls.ios = ios || ''; storeUrls.android = android || '';
            emit('store', 'Store link', { channelSdk: '', google: storeUrls.android, apple: storeUrls.ios });
        };
        window.redirectStore = function () {
            var url = /iPhone|iPad|iPod/i.test(navigator.userAgent) ? (storeUrls.ios || storeUrls.android) : (storeUrls.android || storeUrls.ios);
            cta('redirectStore (file không có lớp network)', url);
            try {
                if (window.mraid && window.mraid.open) window.mraid.open(url);
                else if (window.ExitApi) window.ExitApi.exit();
                else if (window.FbPlayableAd) window.FbPlayableAd.onCTAClick();
                else if (window.openAppStore) window.openAppStore();
                else if (window.install) window.install();
                else if (window.dapi) window.dapi.openStoreUrl();
            } catch (e) { /* bỏ qua */ }
        };
        window.onGameEnd = function () { gameEnd('onGameEnd()'); };
        window.onGameReady = function () { emit('sdk', 'onGameReady()'); };
    }

    // window.open: không mở tab thật trong preview, chỉ ghi lại. Trả về một cửa sổ giả để code gọi .focus() không lỗi.
    window.open = function (url) {
        cta('window.open', url);
        return { closed: false, focus: function () {}, blur: function () {}, close: function () { this.closed = true; }, postMessage: function () {} };
    };

    // Liftoff / Vungle gửi parent.postMessage('download'). Khi mở trực tiếp, parent chính là window này.
    if (!embedded) {
        window.addEventListener('message', function (e) {
            if (e.data === 'download') cta('postMessage(download)', '');
            else if (e.data === 'complete') gameEnd('postMessage(complete)');
        });
    }

    // ------------------------------------------------------------ PlayableSDK
    var sdk;
    function wrapSdk(o) {
        if (!o || typeof o !== 'object' || o.__plyWrapped) return o;
        ['download', 'game_end', 'game_start', 'game_ready'].forEach(function (k) {
            if (typeof o[k] !== 'function') return;
            var f = o[k];
            o[k] = function () {
                if (k === 'game_end') gameEnd('PlayableSDK.game_end()');
                else emit('sdk', 'PlayableSDK.' + k + '()');
                return f.apply(this, arguments);
            };
        });
        ['onMute', 'onUnmute', 'onPause', 'onResume'].forEach(function (k) {
            if (typeof o[k] !== 'function') return;
            var f = o[k];
            o[k] = function () { emit('sdk', 'Game đăng ký PlayableSDK.' + k); return f.apply(this, arguments); };
        });
        try { Object.defineProperty(o, '__plyWrapped', { value: true }); } catch (e) { /* bỏ qua */ }
        emit('store', 'Store link', { channelSdk: str(o.channel || ''), google: str(o.google_url || ''), apple: str(o.apple_url || '') });
        return o;
    }
    try {
        Object.defineProperty(window, 'PlayableSDK', {
            configurable: true,
            get: function () { return sdk; },
            set: function (v) { sdk = wrapSdk(v); },
        });
    } catch (e) { /* bỏ qua */ }

    // Preview scene từ Cocos: chưa đóng gói nên không có PlayableSDK. Tạo bản giả để CTA / game_end của game được ghi lại.
    // Gán thẳng (không qua setter bọc) để mỗi lần CTA chỉ ghi 1 dòng và không có dòng store link trống.
    if (CFG.cocosPreview && sdk === undefined) {
        sdk = {
            __plyWrapped: true,
            channel: CH || 'Preview', google_url: '', apple_url: '',
            download: function () { cta('PlayableSDK.download', ''); },
            game_end: function () { gameEnd('PlayableSDK.game_end()'); },
            game_start: function () { emit('sdk', 'PlayableSDK.game_start()'); },
            game_ready: function () { emit('sdk', 'PlayableSDK.game_ready()'); },
            onMute: function () {}, onUnmute: function () {}, onPause: function () {}, onResume: function () {},
        };
    }

    // ------------------------------------------------------------ console, lỗi, request ngoài
    ['error', 'warn', 'log', 'info'].forEach(function (lv) {
        var orig = console[lv];
        if (typeof orig !== 'function') return;
        console[lv] = function () {
            try {
                if (lv === 'error') emit('console-error', fmt(arguments));
                else if (lv === 'warn') emit('console-warn', fmt(arguments));
                else if (P.logCount++ < 1500) emit('console-log', fmt(arguments));
            } catch (e) { /* bỏ qua */ }
            return orig.apply(console, arguments);
        };
    });
    window.addEventListener('error', function (e) {
        var t = e.target;
        if (t && t !== window && (t.src || t.href)) { emit('net-error', 'Không tải được: ' + (t.src || t.href)); return; }
        var fn = '';
        if (e.filename) { try { fn = new URL(e.filename).pathname.split('/').pop() || 'index.html'; } catch (x) { fn = String(e.filename); } }
        var where = fn ? ' @' + fn + ':' + e.lineno : '';
        emit('error', (e.message || 'Lỗi không rõ') + where);
    }, true);
    window.addEventListener('unhandledrejection', function (e) { emit('error', 'Promise bị lỗi: ' + str(e.reason)); });

    function external(u) {
        try {
            var s = String(u || '');
            if (!/^(https?:)?\/\//i.test(s)) return false;
            var h = new URL(s, location.href).hostname;
            // virtualHost: host ảo của bản chạy không cần server (file của game được trả về từ bộ nhớ, không ra mạng)
            return !(h === location.hostname || h === 'localhost' || h === '127.0.0.1' || (CFG.virtualHost && h === CFG.virtualHost));
        } catch (e) { return false; }
    }
    var netSeen = {};
    function netOnce(kind, u) {
        var key = String(u);
        if (netSeen[key]) return;
        netSeen[key] = 1;
        emit('net', kind + ' ' + key);
    }
    if (window.fetch) {
        var oFetch = window.fetch;
        window.fetch = function (input) {
            var u = input && typeof input === 'object' && 'url' in input ? input.url : String(input);
            if (external(u)) netOnce('fetch', u);
            return oFetch.apply(this, arguments);
        };
    }
    // Bắt mọi tài nguyên tải từ domain ngoài (ảnh, script, css, audio, font, fetch, XHR...)
    try {
        new PerformanceObserver(function (list) {
            list.getEntries().forEach(function (en) { if (external(en.name)) netOnce(en.initiatorType || 'request', en.name); });
        }).observe({ type: 'resource', buffered: true });
    } catch (e) { /* trình duyệt cũ */ }
    if (window.WebSocket) {
        var OWS = window.WebSocket;
        var WS = function (u, p) { if (external(String(u).replace(/^ws/i, 'http'))) netOnce('WebSocket', u); return p === undefined ? new OWS(u) : new OWS(u, p); };
        WS.prototype = OWS.prototype;
        ['CONNECTING', 'OPEN', 'CLOSING', 'CLOSED'].forEach(function (k) { WS[k] = OWS[k]; });
        window.WebSocket = WS;
    }
    var oOpen = XMLHttpRequest.prototype.open;
    XMLHttpRequest.prototype.open = function (m, u) {
        if (external(u)) netOnce('XHR ' + m, u);
        return oOpen.apply(this, arguments);
    };
    if (navigator.sendBeacon) {
        var oBeacon = navigator.sendBeacon.bind(navigator);
        navigator.sendBeacon = function (u) { if (external(u)) netOnce('sendBeacon', u); return oBeacon.apply(null, arguments); };
    }

    // ------------------------------------------------------------ âm thanh: gain tổng để tắt/bật từ Ply Preview
    var ctxs = [];
    var AC = window.AudioContext || window.webkitAudioContext;
    if (AC && typeof AudioNode !== 'undefined') {
        var setupGain = function (c) {
            try {
                var g = c.createGain();
                g.gain.value = P.muted ? 0 : 1;
                c.__plyGain = g;
                oConnect.call(g, c.destination);
            } catch (e) { /* bỏ qua */ }
            ctxs.push(c);
        };
        var oConnect = AudioNode.prototype.connect;
        var oDisconnect = AudioNode.prototype.disconnect;
        // Lớp con thật (giữ instanceof, new.target, static, kế thừa) thay vì hàm bọc
        var Wrapped;
        try {
            Wrapped = (new Function('AC', 'setup', 'return class PlyAudioContext extends AC { constructor() { super(...arguments); setup(this); } }'))(AC, setupGain);
        } catch (e) { Wrapped = null; }
        if (Wrapped) {
            window.AudioContext = Wrapped;
            if (window.webkitAudioContext) window.webkitAudioContext = Wrapped;
            // Nối vào destination thì đi qua gain tổng; trả về đúng node đích như API gốc
            AudioNode.prototype.connect = function (dest) {
                var c = this.context;
                if (c && c.__plyGain && dest === c.destination && this !== c.__plyGain) {
                    var a = Array.prototype.slice.call(arguments);
                    a[0] = c.__plyGain;
                    oConnect.apply(this, a);
                    return dest;
                }
                return oConnect.apply(this, arguments);
            };
            AudioNode.prototype.disconnect = function (dest) {
                var c = this.context;
                if (c && c.__plyGain && arguments.length && dest === c.destination && this !== c.__plyGain) {
                    var a = Array.prototype.slice.call(arguments);
                    a[0] = c.__plyGain;
                    return oDisconnect.apply(this, a);
                }
                return oDisconnect.apply(this, arguments);
            };
        }
    }
    var medias = [];
    if (typeof HTMLMediaElement !== 'undefined') {
        var oPlay = HTMLMediaElement.prototype.play;
        HTMLMediaElement.prototype.play = function () {
            if (medias.indexOf(this) < 0) medias.push(this);
            if (P.muted) this.muted = true;
            return oPlay.apply(this, arguments);
        };
    }

    // ------------------------------------------------------------ preview scene ở Desktop / mở thẳng: canvas theo kích thước cửa sổ
    if (CFG.cocosPreview && !CFG.emulate) {
        var fitTimer = 0;
        var fitWindow = function () {
            try {
                var cc = window.cc;
                if (!cc || !cc.screen || !cc.Size) return;
                var dpr = window.devicePixelRatio || 1;
                cc.screen.windowSize = new cc.Size(window.innerWidth * dpr, window.innerHeight * dpr);
            } catch (e) { /* bỏ qua */ }
        };
        window.addEventListener('resize', function () { clearTimeout(fitTimer); fitTimer = setTimeout(fitWindow, 150); });
    }

    // ------------------------------------------------------------ chụp màn hình canvas
    function mainCanvas() {
        var best = null, area = 0;
        Array.prototype.forEach.call(document.querySelectorAll('canvas'), function (c) { var a = c.width * c.height; if (a > area) { area = a; best = c; } });
        return best;
    }
    /** Ảnh PNG của canvas game. Với Cocos: chụp ngay sau khi vẽ xong một khung (WebGL không giữ buffer thì vẫn có hình) */
    P.capture = function () {
        return new Promise(function (resolve) {
            var cv = mainCanvas();
            if (!cv) { resolve({ error: 'Không thấy canvas' }); return; }
            var done = false;
            var grab = function () {
                if (done) return;
                done = true;
                try { resolve({ url: cv.toDataURL('image/png'), w: cv.width, h: cv.height }); } catch (e) { resolve({ error: str(e) }); }
            };
            try {
                var cc = window.cc;
                if (cc && cc.director && cc.director.once && cc.Director && cc.Director.EVENT_AFTER_DRAW) {
                    cc.director.once(cc.Director.EVENT_AFTER_DRAW, grab);
                    setTimeout(grab, 600); // game đang tạm dừng: không có khung mới
                    return;
                }
            } catch (e) { /* bỏ qua */ }
            requestAnimationFrame(grab);
        });
    };

    // ------------------------------------------------------------ ẩn/hiện trang (giả lập chuyển app)
    var hidDesc = Object.getOwnPropertyDescriptor(Document.prototype, 'hidden');
    var visDesc = Object.getOwnPropertyDescriptor(Document.prototype, 'visibilityState');
    try {
        Object.defineProperty(document, 'hidden', {
            configurable: true,
            get: function () { return P.hidden || (hidDesc ? hidDesc.get.call(document) : false); },
        });
        Object.defineProperty(document, 'visibilityState', {
            configurable: true,
            get: function () { return P.hidden ? 'hidden' : (visDesc ? visDesc.get.call(document) : 'visible'); },
        });
    } catch (e) { /* bỏ qua */ }

    // ------------------------------------------------------------ lệnh từ Ply Preview
    P.setMuted = function (m) {
        P.muted = !!m;
        ctxs.forEach(function (c) { if (c.__plyGain) c.__plyGain.gain.value = P.muted ? 0 : 1; });
        medias.forEach(function (el) { el.muted = P.muted; });
        mFire('audioVolumeChange', P.muted ? 0 : 100);
        dFire('audioVolumeChange', P.muted ? 0 : 100);
        emit('info', P.muted ? 'Đã tắt tiếng (preview)' : 'Đã bật tiếng (preview)');
    };
    P.setVisible = function (v) {
        P.hidden = !v;
        try { document.dispatchEvent(new Event('visibilitychange', { bubbles: true })); } catch (e) { /* bỏ qua */ }
        try { window.dispatchEvent(new Event(v ? 'focus' : 'blur')); } catch (e) { /* bỏ qua */ }
        mFire('viewableChange', !!v);
        dFire('viewableChange', { isViewable: !!v });
        emit('info', v ? 'Hiện lại quảng cáo (giả lập quay lại app)' : 'Ẩn quảng cáo (giả lập chuyển app / viewable=false)');
    };
    P.setOrientation = function (landscape) {
        mFire('orientationChange', landscape ? 'landscape' : 'portrait');
        try { window.dispatchEvent(new Event('orientationchange')); } catch (e) { /* bỏ qua */ }
    };

    // ------------------------------------------------------------ Cocos vào scene
    var pollStart = performance.now();
    (function poll() {
        try {
            var cc = window.cc;
            var scene = cc && cc.director && cc.director.getScene && cc.director.getScene();
            if (scene) {
                var canvas = document.querySelector('canvas');
                emit('scene', 'Vào scene ' + (scene.name || '(scene đang mở)'), {
                    scene: scene.name || '', engine: cc.ENGINE_VERSION || '',
                    canvas: canvas ? canvas.width + '×' + canvas.height : '',
                });
                // Đợi 1 frame cho view/screen của Cocos ổn định rồi đọc thông tin thiết bị mà Cocos nhìn thấy
                setTimeout(function () { reportCcInfo(cc); }, 300);
                // Danh sách biến đánh dấu bằng @plyVar (assets/7.Scripts/Tool/PlyVars.ts) cho tab Biến.
                // Chỉ preview scene có tab Biến; bản đã build không còn PlyVars nên không báo.
                if (CFG.cocosPreview) setTimeout(reportVars, 150);
                return;
            }
        } catch (e) { /* bỏ qua */ }
        if (performance.now() - pollStart < 120000) setTimeout(poll, 100);
    })();

    // ------------------------------------------------------------ điều khiển Cocos giống toolbar preview của editor
    function ccObj() { return window.cc && window.cc.game ? window.cc : null; }
    P.ccState = function () {
        var cc = ccObj();
        if (!cc) return null;
        var stats = false;
        try { stats = cc.profiler && cc.profiler.isShowingStats ? cc.profiler.isShowingStats() : (cc.debug && cc.debug.isDisplayStats ? cc.debug.isDisplayStats() : false); } catch (e) { /* bỏ qua */ }
        var paused = false;
        try { paused = cc.game.isPaused ? cc.game.isPaused() : false; } catch (e) { /* bỏ qua */ }
        var fr = 0;
        try { fr = cc.game.frameRate; } catch (e) { /* bỏ qua */ }
        return { stats: !!stats, paused: !!paused, frameRate: Number(fr) || 0, engine: cc.ENGINE_VERSION || '' };
    };
    P.ccCtl = function (action, value) {
        var cc = ccObj();
        if (!cc) return null;
        try {
            if (action === 'stats') {
                if (cc.profiler && cc.profiler.showStats) { if (value) cc.profiler.showStats(); else cc.profiler.hideStats(); }
                else if (cc.debug && cc.debug.setDisplayStats) cc.debug.setDisplayStats(!!value);
            } else if (action === 'pause') {
                if (value) cc.game.pause(); else cc.game.resume();
                emit('info', value ? 'Tạm dừng game (cc.game.pause)' : 'Chạy tiếp (cc.game.resume)');
            } else if (action === 'step') {
                if (cc.game.step) cc.game.step();
            } else if (action === 'frameRate') {
                cc.game.frameRate = Number(value) || 60;
                emit('info', 'Frame rate = ' + cc.game.frameRate);
            }
        } catch (e) { emit('console-warn', 'Không điều khiển được Cocos: ' + str(e)); }
        return P.ccState();
    };

    // ------------------------------------------------------------ thông tin thiết bị thật (điện thoại mở qua QR)
    function deviceInfo() {
        var safe = '';
        try {
            var probe = document.createElement('div');
            probe.style.cssText = 'position:fixed;left:0;top:0;visibility:hidden;pointer-events:none;' +
                'padding:env(safe-area-inset-top,0px) env(safe-area-inset-right,0px) env(safe-area-inset-bottom,0px) env(safe-area-inset-left,0px)';
            document.body.appendChild(probe);
            var cs = getComputedStyle(probe);
            safe = [cs.paddingTop, cs.paddingRight, cs.paddingBottom, cs.paddingLeft].map(function (x) { return parseFloat(x) || 0; }).join(' ');
            probe.remove();
        } catch (e) { /* bỏ qua */ }
        var o = '';
        try { o = (screen.orientation && screen.orientation.type) || ''; } catch (e) { /* bỏ qua */ }
        return {
            ua: navigator.userAgent, platform: navigator.platform || '', w: window.innerWidth, h: window.innerHeight,
            sw: screen.width, sh: screen.height, dpr: window.devicePixelRatio || 1, maxTouch: navigator.maxTouchPoints || 0,
            orientation: o, safe: safe,
        };
    }
    // ------------------------------------------------------------ biến PlyVars (tab Biến của Ply Preview)
    function reportVars() {
        var pv = window.__plyVars;
        if (!pv || typeof pv.describe !== 'function') { emit('vars', 'Không có PlyVars', { missing: true }); return; }
        try {
            var schema = pv.describe();
            emit('vars', schema.fields.length + ' biến', { schema: schema });
            if (CFG.apiBase && window.fetch && schema.fields.length) {
                try { fetch(CFG.apiBase + 'vars-schema', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ schema: schema }) }).catch(function () { /* bỏ qua */ }); } catch (e) { /* bỏ qua */ }
            }
        } catch (e) { emit('console-warn', 'PlyVars.describe lỗi: ' + str(e)); }
    }
    P.varsDescribe = reportVars;
    P.varsSet = function (vals) {
        var pv = window.__plyVars;
        if (!pv || typeof pv.set !== 'function') return 0;
        try { return pv.set(vals); } catch (e) { emit('console-warn', 'PlyVars.set lỗi: ' + str(e)); return 0; }
    };

    /** Thông tin thiết bị theo góc nhìn của Cocos: cc.sys, cc.view, cc.screen, safe area, GPU */
    function ccInfo(cc) {
        var o = {};
        var sz = function (s) { return s ? Math.round(s.width) + '×' + Math.round(s.height) : ''; };
        try { var s = cc.sys; o.os = (s.os || '') + (s.osVersion ? ' ' + s.osVersion : ''); o.isMobile = String(!!s.isMobile); o.browser = (s.browserType || '') + (s.browserVersion ? ' ' + s.browserVersion : ''); o.language = s.language || ''; } catch (e) { /* bỏ qua */ }
        try { var v = cc.view; o.visible = sz(v.getVisibleSize()); o.design = sz(v.getDesignResolutionSize()); if (v.getFrameSize) o.frame = sz(v.getFrameSize()); if (v.getScaleX) o.scale = v.getScaleX().toFixed(3); } catch (e) { /* bỏ qua */ }
        try { if (cc.screen) { o.ccDpr = String(cc.screen.devicePixelRatio); o.window = sz(cc.screen.windowSize); } } catch (e) { /* bỏ qua */ }
        try { var sa = cc.sys.getSafeAreaRect && cc.sys.getSafeAreaRect(); if (sa) o.safeArea = [sa.x, sa.y, sa.width, sa.height].map(function (n) { return Math.round(n); }).join(', '); } catch (e) { /* bỏ qua */ }
        try {
            var cv = document.querySelector('canvas');
            var gl = cv && (cv.getContext('webgl2') || cv.getContext('webgl'));
            if (gl) {
                var ext = gl.getExtension('WEBGL_debug_renderer_info');
                o.gpu = String(ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER)).slice(0, 90);
                o.maxTexture = String(gl.getParameter(gl.MAX_TEXTURE_SIZE));
                o.webgl = typeof WebGL2RenderingContext !== 'undefined' && gl instanceof WebGL2RenderingContext ? 'WebGL2' : 'WebGL1';
            }
        } catch (e) { /* bỏ qua */ }
        try { o.frameRate = String(cc.game.frameRate); } catch (e) { /* bỏ qua */ }
        return o;
    }
    function reportCcInfo(cc) {
        var o = ccInfo(cc);
        P.ccinfo = o;
        emit('ccinfo', 'Cocos thấy: ' + (o.os || '?') + ', mobile ' + o.isMobile + ', view ' + (o.visible || '?') + ' (design ' + (o.design || '?') + '), DPR Cocos ' + (o.ccDpr || '?') + (o.gpu ? ', ' + o.gpu : ''), { cc: o });
        if (!embedded && !CFG.emulate && CFG.apiBase && window.fetch) {
            try {
                var d = deviceInfo();
                d.cc = o;
                oFetch.call(window, CFG.apiBase + 'device-report', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(d) });
            } catch (e) { /* bỏ qua */ }
        }
    }

    // alert/confirm chặn cả khung preview (ví dụ GameController gọi alert khi PREVIEW): ghi vào nhật ký thay vì hiện hộp thoại
    window.alert = function (m) { emit('info', 'alert(' + str(m) + ')'); };
    window.confirm = function (m) { emit('info', 'confirm(' + str(m) + ') → true'); return true; };
    window.prompt = function (m, def) { emit('info', 'prompt(' + str(m) + ') → ' + (def == null ? 'null' : str(def))); return def == null ? null : String(def); };

    function reportDevice() {
        if (!document.body) { setTimeout(reportDevice, 200); return; }
        var d = deviceInfo();
        emit('device', 'Màn hình ' + d.w + '×' + d.h + ' (screen ' + d.sw + '×' + d.sh + ') @' + d.dpr + ', cảm ứng ' + d.maxTouch + (d.safe && d.safe !== '0 0 0 0' ? ', safe-area ' + d.safe : ''), d);
        // Mở trực tiếp trên thiết bị thật (không giả lập): báo về Ply Preview để thêm vào danh sách thiết bị
        if (!embedded && !CFG.emulate && CFG.apiBase && window.fetch) {
            try {
                oFetch.call(window, CFG.apiBase + 'device-report', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(d) });
            } catch (e) { /* bỏ qua */ }
        }
    }
    setTimeout(reportDevice, 300);

    // ------------------------------------------------------------ nút quay lại danh sách (mở trực tiếp trên điện thoại)
    if (CFG.back && !embedded) {
        var addBack = function () {
            if (!document.body) { setTimeout(addBack, 100); return; }
            var a = document.createElement('a');
            a.textContent = '‹';
            // ?list=1: ở lại danh sách (không có thì trong Cocos trang danh sách đưa điện thoại vào thẳng scene đang mở)
            a.href = location.pathname.replace(/(play\/[^\/]+|game)\/.*$/, '') + '?list=1';
            a.setAttribute('aria-label', 'Về danh sách bản');
            a.style.cssText = 'position:fixed;left:6px;top:6px;z-index:2147483647;width:32px;height:32px;border-radius:16px;' +
                'background:rgba(0,0,0,.5);color:#fff;font:bold 22px/30px system-ui,sans-serif;text-align:center;text-decoration:none;opacity:.75';
            document.body.appendChild(a);
        };
        addBack();
    }

    emit('boot', 'Shim sẵn sàng', {
        channel: CH, channelGuessed: !!CFG.channelGuessed, emulate: !!CFG.emulate, os: CFG.os || '', dpr: CFG.dpr || window.devicePixelRatio,
        touchEmu: !!(CFG.emulate && CFG.touch), removed: CFG.removed || [],
    });
})();
