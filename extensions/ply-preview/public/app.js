'use strict';
/* Ply Preview: giao diện. Nói chuyện với server qua /api/*, nhận sự kiện từ shim trong iframe qua postMessage. */
(function () {
    window.__plyHost = true;
    const $ = (id) => document.getElementById(id);

    /**
     * Mẫu thiết bị: kích thước màn hình theo CSS px (dọc) và DPR. Máy cùng thông số màn hình gộp một dòng.
     * Số liệu Android là giá trị mặc định khi xuất xưởng (đổi "cỡ hiển thị" trong máy thì khác đi chút ít).
     * mk(id, nhóm, tên, rộng, cao, dpr, hệ điều hành, model trong UA, kiểu khoét: island | wide | hole | '', bo góc)
     */
    const mk = (id, group, name, w, h, ratio, os, model, notch, radius) => ({ id, group, name, w, h, ratio, os, model, notch, radius });
    const DEVICES = [
        // ---- iPhone
        mk('iphone15', 'iPhone', 'iPhone 15 / 15 Pro / 16 / 14 Pro', 393, 852, 3, 'ios', 'iPhone', 'island', 46),
        mk('iphone15pm', 'iPhone', 'iPhone 15 Plus / 15 Pro Max / 16 Plus / 14 Pro Max', 430, 932, 3, 'ios', 'iPhone', 'island', 50),
        mk('iphone17', 'iPhone', 'iPhone 17 / 17 Pro / 16 Pro', 402, 874, 3, 'ios', 'iPhone', 'island', 50),
        mk('iphone17pm', 'iPhone', 'iPhone 17 Pro Max / 16 Pro Max', 440, 956, 3, 'ios', 'iPhone', 'island', 52),
        mk('iphoneair', 'iPhone', 'iPhone Air', 420, 912, 3, 'ios', 'iPhone', 'island', 50),
        mk('iphone14', 'iPhone', 'iPhone 12 / 13 / 14 / 16e (và bản Pro 12, 13)', 390, 844, 3, 'ios', 'iPhone', 'wide', 44),
        mk('iphone14plus', 'iPhone', 'iPhone 14 Plus / 13 Pro Max / 12 Pro Max', 428, 926, 3, 'ios', 'iPhone', 'wide', 48),
        mk('iphone13mini', 'iPhone', 'iPhone 12 mini / 13 mini', 375, 812, 3, 'ios', 'iPhone', 'wide', 40),
        mk('iphonex', 'iPhone', 'iPhone X / XS / 11 Pro', 375, 812, 3, 'ios', 'iPhone', 'wide', 38),
        mk('iphone11', 'iPhone', 'iPhone XR / 11', 414, 896, 2, 'ios', 'iPhone', 'wide', 40),
        mk('iphone11pm', 'iPhone', 'iPhone XS Max / 11 Pro Max', 414, 896, 3, 'ios', 'iPhone', 'wide', 40),
        mk('iphone8plus', 'iPhone', 'iPhone 6s Plus / 7 Plus / 8 Plus', 414, 736, 3, 'ios', 'iPhone', '', 18),
        mk('iphonese', 'iPhone', 'iPhone SE 2, 3 / 6s / 7 / 8', 375, 667, 2, 'ios', 'iPhone', '', 18),
        mk('iphone5', 'iPhone', 'iPhone SE (đời đầu) / 5s', 320, 568, 2, 'ios', 'iPhone', '', 14),
        // ---- iPad
        mk('ipadmini', 'iPad', 'iPad mini 6 / 7', 744, 1133, 2, 'ios', 'iPad', '', 22),
        mk('ipad97', 'iPad', 'iPad 9.7" (5, 6) / mini 5', 768, 1024, 2, 'ios', 'iPad', '', 14),
        mk('ipad102', 'iPad', 'iPad 10.2" (7, 8, 9)', 810, 1080, 2, 'ios', 'iPad', '', 14),
        mk('ipad', 'iPad', 'iPad 10, 11 / iPad Air 4, 5 / Air 11"', 820, 1180, 2, 'ios', 'iPad', '', 22),
        mk('ipadpro11', 'iPad', 'iPad Pro 11" (2018 đến M2)', 834, 1194, 2, 'ios', 'iPad', '', 22),
        mk('ipadpro11m4', 'iPad', 'iPad Pro 11" (M4, M5)', 834, 1210, 2, 'ios', 'iPad', '', 24),
        mk('ipadpro129', 'iPad', 'iPad Pro 12.9" / iPad Air 13"', 1024, 1366, 2, 'ios', 'iPad', '', 22),
        mk('ipadpro13m4', 'iPad', 'iPad Pro 13" (M4, M5)', 1032, 1376, 2, 'ios', 'iPad', '', 24),
        // ---- Samsung
        mk('s23', 'Samsung', 'Galaxy S23 / S24 / S25', 360, 780, 3, 'android', 'SM-S911B', 'hole', 36),
        mk('s24plus', 'Samsung', 'Galaxy S22+ / S23+ / S24+ / S25+', 384, 832, 2.8125, 'android', 'SM-S926B', 'hole', 36),
        mk('s25ultra', 'Samsung', 'Galaxy S24 Ultra / S25 Ultra', 384, 832, 2.8125, 'android', 'SM-S938B', 'hole', 12),
        mk('s23ultra', 'Samsung', 'Galaxy S22 Ultra / S23 Ultra', 384, 824, 2.8125, 'android', 'SM-S918B', 'hole', 12),
        mk('s21', 'Samsung', 'Galaxy S20 / S21 / S20 FE / S21 FE', 360, 800, 3, 'android', 'SM-G991B', 'hole', 34),
        mk('s21ultra', 'Samsung', 'Galaxy S21 Ultra / S20+ (FHD+)', 384, 854, 2.8125, 'android', 'SM-G998B', 'hole', 30),
        mk('s20ultra', 'Samsung', 'Galaxy S20 Ultra (WQHD+)', 412, 915, 3.5, 'android', 'SM-G988B', 'hole', 30),
        mk('s10', 'Samsung', 'Galaxy S10 / S10e', 360, 760, 3, 'android', 'SM-G973F', 'hole', 30),
        mk('s8', 'Samsung', 'Galaxy S8 / S9', 360, 740, 4, 'android', 'SM-G960F', '', 30),
        mk('note20u', 'Samsung', 'Galaxy Note 20 Ultra (WQHD+)', 412, 883, 3.5, 'android', 'SM-N986B', 'hole', 10),
        mk('a53', 'Samsung', 'Galaxy A52 / A53 / A33 / M-series FHD+', 412, 915, 2.625, 'android', 'SM-A536B', 'hole', 30),
        mk('a51', 'Samsung', 'Galaxy A51 / A71', 412, 914, 2.625, 'android', 'SM-A515F', 'hole', 28),
        mk('a13', 'Samsung', 'Galaxy A03 / A04 / A12 / A13 / A14 (HD+)', 360, 800, 2, 'android', 'SM-A135F', '', 24),
        mk('a10', 'Samsung', 'Galaxy J / A đời cũ 16:9 (HD)', 360, 640, 2, 'android', 'SM-A105F', '', 16),
        // ---- Google Pixel
        mk('pixel9', 'Google Pixel', 'Pixel 9 / 9a / 10', 412, 923, 2.625, 'android', 'Pixel 9', 'hole', 40),
        mk('pixel9pro', 'Google Pixel', 'Pixel 9 Pro / 10 Pro', 427, 952, 3, 'android', 'Pixel 9 Pro', 'hole', 42),
        mk('pixel9xl', 'Google Pixel', 'Pixel 8 Pro / 9 Pro XL / 10 Pro XL', 448, 998, 3, 'android', 'Pixel 9 Pro XL', 'hole', 42),
        mk('pixel8', 'Google Pixel', 'Pixel 6 / 7 / 8 / 6a, 7a, 8a', 412, 915, 2.625, 'android', 'Pixel 8', 'hole', 38),
        mk('pixel7pro', 'Google Pixel', 'Pixel 6 Pro / 7 Pro', 412, 892, 3.5, 'android', 'Pixel 7 Pro', 'hole', 30),
        mk('pixel5', 'Google Pixel', 'Pixel 4a / 5', 393, 851, 2.75, 'android', 'Pixel 5', 'hole', 34),
        mk('pixel2xl', 'Google Pixel', 'Pixel 2 XL', 411, 823, 3.5, 'android', 'Pixel 2 XL', '', 22),
        mk('pixel2', 'Google Pixel', 'Pixel 2 / Pixel (16:9)', 411, 731, 2.625, 'android', 'Pixel 2', '', 8),
        // ---- Xiaomi, OPPO, vivo, realme, OnePlus, Huawei
        mk('redminote', 'Xiaomi · OPPO · vivo · khác', 'Xiaomi Redmi Note 9 đến 13 / POCO X, F (FHD+)', 393, 873, 2.75, 'android', 'Redmi Note 12', 'hole', 30),
        mk('xiaomi12', 'Xiaomi · OPPO · vivo · khác', 'Xiaomi 12 / 12T / 13T', 360, 800, 3, 'android', '2201123G', 'hole', 34),
        mk('redmia', 'Xiaomi · OPPO · vivo · khác', 'Redmi 9A / 10A / 12C / 13C (HD+)', 360, 800, 2, 'android', 'Redmi 12C', '', 22),
        mk('oppofhd', 'Xiaomi · OPPO · vivo · khác', 'OPPO Reno / vivo V / realme số (FHD+ 20:9)', 360, 800, 3, 'android', 'CPH2371', 'hole', 32),
        mk('oppohd', 'Xiaomi · OPPO · vivo · khác', 'OPPO A / vivo Y / realme C (HD+ 20:9)', 360, 800, 2, 'android', 'CPH2269', '', 22),
        mk('oneplus9', 'Xiaomi · OPPO · vivo · khác', 'OnePlus 8T / 9 / Nord', 412, 915, 2.625, 'android', 'LE2113', 'hole', 34),
        mk('p30', 'Xiaomi · OPPO · vivo · khác', 'Huawei P30 / P30 Pro / Mate 20', 360, 780, 3, 'android', 'ELE-L29', '', 30),
        mk('android18', 'Xiaomi · OPPO · vivo · khác', 'Android 18:9 đời 2018 (HD+)', 360, 720, 2, 'android', 'Redmi 5', '', 20),
        mk('android480', 'Xiaomi · OPPO · vivo · khác', 'Android màn nhỏ giá rẻ', 320, 640, 1.5, 'android', 'Android Go', '', 12),
        // ---- Màn gập, tablet Android
        mk('zflip', 'Màn gập · tablet Android', 'Galaxy Z Flip 3 / 4 / 5 / 6 (mở)', 412, 1004, 2.625, 'android', 'SM-F731B', 'hole', 30),
        mk('zfoldcover', 'Màn gập · tablet Android', 'Galaxy Z Fold 5 / 6 (màn ngoài)', 344, 882, 2.625, 'android', 'SM-F946B', 'hole', 20),
        mk('zfoldopen', 'Màn gập · tablet Android', 'Galaxy Z Fold 5 / 6 (mở)', 690, 829, 2.625, 'android', 'SM-F946B', 'hole', 20),
        mk('galaxyfold', 'Màn gập · tablet Android', 'Galaxy Fold đời đầu (màn ngoài)', 280, 653, 3, 'android', 'SM-F900U', '', 12),
        mk('tabs9', 'Màn gập · tablet Android', 'Galaxy Tab S7 / S8 / S9 (11")', 800, 1280, 2, 'android', 'SM-X710', '', 18),
        mk('taba8', 'Màn gập · tablet Android', 'Galaxy Tab A8 / A9+ / Lenovo Tab M10 (10.5")', 800, 1280, 1.5, 'android', 'SM-X200', '', 16),
        mk('taba7lite', 'Màn gập · tablet Android', 'Galaxy Tab A7 Lite / A9 (8.7")', 600, 1005, 1.3333, 'android', 'SM-T220', '', 14),
        mk('xiaomipad', 'Màn gập · tablet Android', 'Xiaomi Pad 5 / 6', 800, 1280, 2, 'android', '21051182G', '', 18),
        // ---- Theo tỉ lệ màn hình (không gắn với máy nào): phủ các tỉ lệ một network có thể gặp
        mk('r43', 'Theo tỉ lệ màn hình', 'Tỉ lệ 4:3 (tablet)', 768, 1024, 2, 'android', 'Tablet', '', 12),
        mk('r32', 'Theo tỉ lệ màn hình', 'Tỉ lệ 3:2', 480, 720, 2, 'android', 'Android', '', 12),
        mk('r1610', 'Theo tỉ lệ màn hình', 'Tỉ lệ 16:10 (tablet)', 800, 1280, 2, 'android', 'Tablet', '', 12),
        mk('r169', 'Theo tỉ lệ màn hình', 'Tỉ lệ 16:9', 360, 640, 3, 'android', 'Android', '', 12),
        mk('r189', 'Theo tỉ lệ màn hình', 'Tỉ lệ 18:9', 360, 720, 3, 'android', 'Android', '', 20),
        mk('r199', 'Theo tỉ lệ màn hình', 'Tỉ lệ 19:9', 360, 760, 3, 'android', 'Android', '', 26),
        mk('r1959', 'Theo tỉ lệ màn hình', 'Tỉ lệ 19.5:9', 360, 780, 3, 'android', 'Android', '', 30),
        mk('r209', 'Theo tỉ lệ màn hình', 'Tỉ lệ 20:9', 360, 800, 3, 'android', 'Android', '', 30),
        mk('r219', 'Theo tỉ lệ màn hình', 'Tỉ lệ 21:9 (Xperia)', 360, 840, 3, 'android', 'XQ-DQ72', '', 24),
        mk('r229', 'Theo tỉ lệ màn hình', 'Tỉ lệ 22:9 (dài nhất)', 360, 880, 3, 'android', 'Android', '', 24),
        mk('r11', 'Theo tỉ lệ màn hình', 'Vuông 1:1', 600, 600, 2, 'android', 'Android', '', 12),
    ];
    const DEVICE_GROUPS = ['iPhone', 'iPad', 'Samsung', 'Google Pixel', 'Xiaomi · OPPO · vivo · khác', 'Màn gập · tablet Android', 'Theo tỉ lệ màn hình'];
    const SHORT = {
        AppLovin: 'AL', Unity: 'UN', Google: 'GG', Facebook: 'FB', Mintegral: 'MTG', Moloco: 'MLC', TikTok: 'TT',
        IronSource: 'IS', Liftoff: 'LO', Vungle: 'VG', MRAID: 'MR', Chartboost: 'CB', InMobi: 'IM', Snapchat: 'SC',
        Pangle: 'PG', OceanEngine: 'OE', Kuaishou: 'KS', Kwai: 'KW', Tencent: 'TC', BIGO: 'BG', MyTarget: 'MT',
        UnityPlayworks: 'LUNA', Video: 'VID', PureHTML: 'HTML',
    };
    /** API mở store hợp lệ của mỗi kênh (khớp tên trong shim.js). Phần tử đầu là API chính. */
    const CTA_API = {
        AppLovin: ['mraid.open'], Unity: ['mraid.open'], MRAID: ['mraid.open'], Chartboost: ['mraid.open'],
        Video: ['mraid.open'], InMobi: ['mraid.open', 'FbPlayableAd.onCTAClick'],
        Google: ['ExitApi.exit'], Facebook: ['FbPlayableAd.onCTAClick'], Moloco: ['FbPlayableAd.onCTAClick'],
        TikTok: ['openAppStore', 'playableSDK.openAppStore'], Pangle: ['openAppStore', 'playableSDK.openAppStore'],
        OceanEngine: ['openAppStore', 'playableSDK.openAppStore'], Mintegral: ['install'],
        IronSource: ['dapi.openStoreUrl', 'mraid.open'], Liftoff: ['postMessage(download)'], Vungle: ['postMessage(download)'],
        MyTarget: ['MTRG.onCTAClick'], Snapchat: ['snapchatCta'], BIGO: ['BGY_MRAID.open'], Kuaishou: ['playableSDK.openAppStore'],
        Kwai: ['playableSDK.openAppStore'], UnityPlayworks: ['Luna.InstallFullGame'], Tencent: ['GDT.onClick'],
    };
    /** Kênh trong file (PlayableSDK.channel) tương ứng kênh trên tên file. Video là bản nhân của Unity. */
    const SDK_CHANNEL = { Video: 'Unity' };
    const RANK = { ok: 0, info: 0, wait: 0, warn: 1, fail: 2 };
    const worst = (a, b) => (RANK[b] > RANK[a] ? b : a);
    /** Tên dòng kiểm tra (tên gốc trong ngoặc) và việc cần làm khi chưa đạt */
    const CHECK_TEXT = {
        'Dung lượng': { todo: 'nén ảnh / âm thanh mạnh hơn hoặc bỏ asset thừa (Tools → Playable Size Inspector)' },
        'Số file': { todo: 'dùng bản HTML đơn hoặc gộp bớt file' },
        'Định dạng': { todo: 'gửi bản HTML đơn cho Moloco' },
        'Khởi động': { todo: 'giảm asset tải lúc đầu; nếu kẹt, xem lỗi tải trong Nhật ký' },
        'Lỗi JS': { todo: 'xem lỗi đầu tiên trong Nhật ký' },
        'Store link': { todo: 'điền đủ link iOS và Android ở Build panel rồi build lại' },
        'Kênh': { todo: 'đổi tên file cho đúng hoặc build lại đúng kênh' },
        'CTA': { name: 'Mở store', orig: 'CTA', todo: 'chỉ mở store khi người chơi bấm, qua PlayableSDK.download()' },
        'game_end': { name: 'Kết thúc', orig: 'game_end', todo: 'chỉ gọi ui.onWin() / ui.onLose() một lần' },
        'Request ngoài': { todo: 'nhúng tài nguyên vào bản build, bỏ link ngoài' },
    };
    const checkName = (c) => (CHECK_TEXT[c[1]] && CHECK_TEXT[c[1]].name) || c[1];
    const LV_ICON = { ok: '✓', warn: '!', fail: '✕', wait: '…', info: 'i' };
    const RV_TEXT = { none: 'Chưa duyệt', ok: 'Đạt', fix: 'Cần sửa', reject: 'Loại' };
    const sizeMB = (b) => (b / 1e6).toFixed(b >= 1e7 ? 0 : 1) + ' MB';

    const LS = {
        get(k, d) { try { const v = localStorage.getItem('plyp.' + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
        set(k, v) { try { localStorage.setItem('plyp.' + k, JSON.stringify(v)); } catch (e) { /* bỏ qua */ } },
    };

    const S = {
        data: null,
        review: {},
        itemId: null,
        device: LS.get('device', ''),
        landscape: LS.get('landscape', false),
        mode: LS.get('mode', 'phone'),
        dpr: LS.get('dpr', 'auto'),
        reportDevices: [],
        zoom: LS.get('zoom', 'fit'),
        notch: LS.get('notch', true),
        expTouch: LS.get('expTouch', ''),
        logFilter: LS.get('logFilter', 'main'),
        lastChannel: LS.get('lastChannel', 'AppLovin'),
        sort: LS.get('sort', 'name'),
        game: LS.get('libGame', ''),
        library: null,
        open: new Set(LS.get('libOpen', [])),   // thư viện: thư mục đang mở ('game|đường dẫn') và thẻ version đang mở (khoá nhóm)
        autoOpened: null,
        results: {},
        okOpen: LS.get('okOpen', false),
        muted: false,
        hidden: false,
        session: null,
        frame: null,
        browse: null,
    };

    // ------------------------------------------------------------ tiện ích
    const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    const fmtSize = (b) => (b / 1e6).toFixed(2) + ' MB';
    const secs = (ms) => (ms / 1000).toFixed(1) + ' s';
    const shortUrl = (u) => (u ? (u.length > 60 ? u.slice(0, 57) + '…' : u) : '(trống)');
    function relTime(ms) {
        if (!ms) return '';
        const d = (Date.now() - ms) / 1000;
        if (d < 90) return 'vừa xong';
        if (d < 3600) return Math.round(d / 60) + ' phút';
        if (d < 86400) return Math.round(d / 3600) + ' giờ';
        if (d < 86400 * 60) return Math.round(d / 86400) + ' ngày';
        return new Date(ms).toLocaleDateString('vi-VN');
    }
    /** Điện thoại thật đã mở Ply Preview qua QR */
    function fromReport(r) {
        const w = Math.min(r.w, r.h), h = Math.max(r.w, r.h);
        return {
            id: 'rp:' + r.key, name: '📱 ' + r.name, w, h, ratio: r.dpr || 2, os: r.os === 'ios' ? 'ios' : 'android',
            model: r.os === 'ios' ? (/iPad/i.test(r.ua) ? 'iPad' : 'iPhone') : (r.name.split(' ')[0] || 'Android'),
            notch: '', radius: h / w > 2 ? 40 : 18, group: 'report', ua: r.ua,
        };
    }
    const allDevices = () => (S.reportDevices || []).concat(DEVICES);
    const currentDevice = () => allDevices().find((d) => d.id === S.device) || DEVICES[0];
    /** DPR thật dùng khi giả lập: theo thiết bị (mặc định) hoặc ép 1/2/3 */
    const effDpr = () => (S.dpr === 'auto' ? Math.min(3, currentDevice().ratio || 2) : Number(S.dpr) || 2);
    const allItems = () => (S.data ? S.data.groups.flatMap((g) => g.items) : []);
    const realItems = () => allItems().filter((i) => i.kind !== 'cocos');

    /** Mở trên điện thoại thật: chỉ hiện danh sách, chạm kênh là chơi toàn màn hình (không giả lập) */
    const UI_PARAM = new URLSearchParams(location.search).get('ui');
    const PHONE_UI = UI_PARAM === 'phone' || (UI_PARAM !== 'desktop' &&
        (/Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent) || window.matchMedia('(pointer: coarse)').matches) &&
        window.matchMedia('(max-width: 1100px)').matches);
    if (PHONE_UI) document.body.classList.add('phone-ui');

    /** Mục ảo "Preview scene đang mở" khi chạy trong Cocos Creator */
    function cocosGroup(d) {
        return {
            key: '__cocos', name: 'Preview scene đang mở', virtual: true, mtime: 0, over: 0,
            dir: ((d.cocos && d.cocos.project) ? d.cocos.project + ' · ' : '') + 'Cocos Creator',
            items: [{
                id: '__cocos', rel: '', file: 'Scene đang mở trong editor', kind: 'cocos', channel: 'AppLovin', version: 'Preview',
                dir: '', size: 0, limit: 0, maxFiles: 0, limitNote: '', needsStore: false, fileCount: 0, mtime: 0,
            }],
        };
    }

    /** Ghi dữ liệu: POST JSON; nếu server ngoài (Cocos) không định tuyến POST thì gửi GET kèm header */
    async function apiWrite(endpoint, body) {
        const isJson = (r) => /json/i.test(r.headers.get('content-type') || '');
        let r = await fetch(endpoint, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
        if (!isJson(r)) r = await fetch(endpoint + '?' + new URLSearchParams(body).toString(), { headers: { 'X-Ply-Request': '1' } });
        if (!isJson(r)) return { error: 'Server trả lỗi ' + r.status + ' (không phải dữ liệu của Ply Preview)' };
        try { return await r.json(); } catch (e) { return { error: 'Dữ liệu trả về hỏng: ' + e.message }; }
    }
    const findItem = (id) => allItems().find((i) => i.id === id) || null;
    const groupOf = (id) => (S.data ? S.data.groups.find((g) => g.items.some((i) => i.id === id)) : null) || null;
    const sizeClass = (it) => (!it.limit ? '' : it.size > it.limit || (it.maxFiles && it.fileCount > it.maxFiles) ? 'over' : it.size > it.limit * 0.9 ? 'near' : '');

    // ------------------------------------------------------------ nạp danh sách
    async function load(rescan) {
        let data;
        try {
            const q = new URLSearchParams();
            if (rescan) q.set('rescan', '1');
            // Thư viện: game đang chọn; link có #id thì server tìm game của bản đó (server thường bỏ qua 2 tham số này)
            if (S.game) q.set('game', S.game);
            else if (location.hash.length > 1) q.set('item', location.hash.slice(1));
            const qs = q.toString();
            const r = await fetch('api/state' + (qs ? '?' + qs : ''), { cache: 'no-store' });
            data = await r.json();
            S.library = data.library || null;
            if (S.library && S.library.game && S.library.game !== S.game) { S.game = S.library.game; LS.set('libGame', S.game); }
        } catch (e) {
            $('summary').textContent = 'Không kết nối được server Ply Preview. Server (hoặc Cocos Creator) còn chạy không?';
            if (!S.session) showEmpty('Mất kết nối server Ply Preview. Cocos Creator (hoặc cli.js) còn chạy không?');
            return;
        }
        const realGroups = data.groups.length;
        if (data.mode === 'cocos' && data.cocos) data.groups.unshift(cocosGroup(data));
        S.data = data;
        if (S.library) fillChannelFilter();
        S.review = data.review || {};
        $('rootPath').textContent = data.root + (data.rootExists ? '' : '  (không tồn tại)');
        $('rootPath').title = data.root;
        $('btnRoot').disabled = !data.canChangeRoot;
        $('btnRoot').title = data.canChangeRoot ? 'Chọn thư mục tổng chứa các bản' : 'Chỉ đổi được trên máy đang chạy Ply Preview';
        const files = realItems().length;
        const over = realItems().filter((i) => sizeClass(i) === 'over').length;
        if (S.library && !S.game) {
            const gs = S.library.games || [];
            $('summary').innerHTML = esc(gs.length + ' game · ' + gs.reduce((n, g) => n + g.versions, 0) + ' version') + (S.library.status ? ' · <span style="color:var(--accent)">' + esc(S.library.status) + '</span>' : '');
        } else $('summary').innerHTML = esc(realGroups + ' bản · ' + files + ' file') + (S.library && S.library.status ? ' · <span style="color:var(--accent)">' + esc(S.library.status) + '</span>' : '') +
            (over ? ' · <span style="color:var(--fail)">' + over + ' file vượt giới hạn</span>' : '') +
            (data.warnings && data.warnings.length ? ' · <span title="' + esc(data.warnings.join('\n')) + '">' + data.warnings.length + ' cảnh báo</span>' : '');
        renderList();
        if (data.mode === 'cocos' && data.cocos && !S.ccLoaded) {
            S.ccLoaded = true;
            // Mở tool hoặc tải lại trang (F5): bỏ mọi giá trị đã chỉnh ở tab Biến, scene chạy với giá trị gốc như khi preview
            // trong Cocos. Giá trị chỉnh chỉ sống trong phiên đang mở (Chơi lại / Chạy lại scene vẫn giữ để áp biến không "live").
            // Điện thoại mở danh sách qua QR không xoá: nó dùng chung giá trị với máy tính đang test.
            if (!PHONE_UI) await apiWrite('api/vars', { reset: true }).catch(() => null);
            await loadVars();
        }
        setReports(data.reports || [], true);
        renderDeviceSelect();
        // Điện thoại mở link / quét QR khi tool chạy trong Cocos: vào thẳng scene đang mở, chọn bản khác thì tính sau.
        // Nút ‹ trong game về danh sách kèm ?list=1 nên không bị đưa vào scene lần nữa. Dùng replace để nút Back của
        // trình duyệt không quay về trang trung gian này.
        if (PHONE_UI && data.cocos && !new URLSearchParams(location.search).has('list')) { location.replace('game/?back=1'); return; }
        let want = PHONE_UI ? null : S.itemId && findItem(S.itemId) ? S.itemId : (location.hash.slice(1) && findItem(location.hash.slice(1)) ? location.hash.slice(1) : null);
        // Trong Cocos: mở tool là chạy luôn scene đang mở (mục đích chính: test trước khi build)
        if (!want && !PHONE_UI && data.cocos && !S.session) want = '__cocos';
        if (want && want !== (S.session && S.session.item.id)) selectItem(want);
        else if (want) {
            // Quét lại: file đang mở đã đổi thì chạy lại, không thì chỉ cập nhật thông tin
            const fresh = findItem(want);
            const old = S.session.item;
            if (fresh.size !== old.size || fresh.mtime !== old.mtime) startSession(fresh);
            else { S.session.item = fresh; renderNow(); renderAll(); }
        }
        else if (!files && data.mode !== 'cocos' && !S.library) showEmpty(data.rootExists ? 'Không tìm thấy playable nào trong thư mục này. Bấm "Đổi thư mục".' : 'Thư mục không tồn tại. Bấm "Đổi thư mục".');
    }

    function visibleGroups() {
        if (!S.data) return [];
        const q = $('search').value.trim().toLowerCase().split(/\s+/).filter(Boolean);
        const rf = $('filterReview').value;
        const lf = S.library ? libFilter() : null;
        let list = S.data.groups.filter((g) => {
            if (lf) {
                if (lf.ch && !g.items.some((i) => i.channel === lf.ch)) return false;
                if (lf.size) { const over = g.items.some((i) => sizeClass(i) === 'over'); if ((lf.size === 'over') !== over) return false; }
                if (lf.days && g.mtime < Date.now() - lf.days * 864e5) return false;
            }
            const hay = (g.name + ' ' + g.dir + ' ' + g.items.map((i) => (i.channel || '') + ' ' + (SHORT[i.channel] || '') + ' ' + i.file).join(' ')).toLowerCase();
            if (!q.every((t) => hay.includes(t))) return false;
            if (rf && g.virtual) return false;
            if (rf) {
                const st = (S.review[g.key] && S.review[g.key].status) || 'none';
                if (st !== rf) return false;
            }
            return true;
        });
        if (S.sort === 'new') list = list.slice().sort((a, b) => b.mtime - a.mtime);
        return list;
    }

    /** Chế độ thư viện, chưa chọn game: danh sách game (tìm theo tên, xếp theo mới sửa hoặc tên) */
    function renderGames() {
        const q = $('search').value.trim().toLowerCase().split(/\s+/).filter(Boolean);
        let gs = ((S.library && S.library.games) || []).filter((g) => q.every((t) => g.name.toLowerCase().includes(t)));
        if (S.sort !== 'new') gs = gs.slice().sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: 'base' }));
        const cur = S.session && S.session.item.game;
        $('groups').innerHTML = gs.map((g) => '<div class="grp game' + (g.name === cur ? ' sel' : '') + '" data-game="' + esc(g.name) + '" role="option" tabindex="-1">' +
            '<div class="g-top"><span class="g-name" title="' + esc(g.name) + '">' + esc(g.name) + '</span><span class="g-time">' + relTime(g.last) + '</span></div>' +
            '<div class="g-dir">' + (g.pending ? 'chưa quét (bấm để quét)' : g.versions + ' version · ' + g.files + ' file' + (g.bundles ? ' · ' + g.bundles + ' gói zip' : '')) + '</div></div>').join('') ||
            '<div class="muted" style="padding:10px">' + esc(S.library && S.library.status ? (/^Đang/.test(S.library.status) ? 'Đang lập mục lục, game sẽ hiện dần…' : S.library.status) : 'Không có game nào khớp.') + '</div>';
    }
    function openGame(name) {
        S.game = name;
        LS.set('libGame', name);
        $('search').value = '';
        load(false);
    }
    $('libBack').addEventListener('click', () => { S.game = ''; LS.set('libGame', ''); $('search').value = ''; renderList(); syncLibHead(); });
    function syncLibHead() {
        const on = !!S.library;
        $('libHead').hidden = !on || !S.game;
        $('libFilters').hidden = !on || !S.game;
        $('libName').textContent = S.game || '';
        $('search').placeholder = on && !S.game ? 'Tìm game…' : 'Tìm bản, kênh…';
        if (on && !S.game) {
            const gs = S.library.games || [];
            const pend = gs.filter((g) => g.pending).length;
            $('summary').innerHTML = esc(gs.length + ' game · ' + gs.reduce((n, g) => n + g.versions, 0) + ' version' + (pend ? ' · ' + pend + ' game chưa quét' : '')) + (S.library.status ? ' · <span style="color:var(--accent)">' + esc(S.library.status) + '</span>' : '');
        }
    }
    function chipsHtml(g) {
        // Cùng kênh có cả .html và .zip: ghi rõ "zip" để phân biệt
        const n = {};
        for (const it of g.items) n[it.channel] = (n[it.channel] || 0) + 1;
        return g.items.map((it) => {
            const label = (it.kind === 'cocos' ? 'Chạy scene' : it.channel ? (PHONE_UI ? it.channel : (SHORT[it.channel] || it.channel)) : '?') +
                (it.kind === 'zip' && n[it.channel] > 1 ? ' zip' : '');
            const sc = sizeClass(it);
            const unk = it.sizeUnknown && !it.size;
            const size = it.kind === 'cocos' || unk ? '' : '<i>' + sizeMB(it.size) + (sc === 'over' ? ' vượt' : sc === 'near' ? ' sát' : '') + '</i>';
            const title = it.kind === 'cocos' ? 'Chạy scene đang mở trong Cocos với PlayableSDK giả lập' : (it.channel || 'Không rõ kênh') + ' · ' + it.file + (unk ? ' · thư mục build' : ' · ' + fmtSize(it.size) + (it.limit ? ' / giới hạn ' + fmtSize(it.limit) : ''));
            return '<button type="button" class="chip ' + sc + (it.id === S.itemId ? ' sel' : '') + '" data-id="' + it.id + '" title="' + esc(title) + '">' + esc(label) + size + '</button>';
        }).join('');
    }

    // ------------------------------------------------------------ thư viện: cây thư mục của game
    // "V100", "ver105", "Ver_75" xếp theo số: bỏ tiền tố v/ver trước số khi so
    const verKey = (s) => s.replace(/^v(er)?[\s_\-.]*(?=\d)/i, 'v ');
    const natCmp = (a, b) => verKey(a).localeCompare(verKey(b), undefined, { numeric: true, sensitivity: 'base' });
    /** Bỏ tên game ở đầu ("ColonyFlow_V100" → "V100") cho dễ đọc; tên đầy đủ ở tooltip */
    function shortName(name) {
        const gm = S.game || '';
        if (gm && name.length > gm.length + 1 && name.toLowerCase().startsWith(gm.toLowerCase()) && /[\s_\-.]/.test(name[gm.length])) return name.slice(gm.length + 1);
        return name;
    }
    /** Bộ lọc riêng của thư viện: kênh, dung lượng, thời gian sửa */
    function libFilter() {
        return { ch: $('fCh').value, size: $('fSize').value, days: +$('fDays').value || 0 };
    }
    /** Danh sách kênh có trong game đang xem (giữ lựa chọn cũ nếu còn) */
    function fillChannelFilter() {
        const sel = $('fCh'), cur = sel.value;
        const chs = new Set();
        for (const g of (S.data && S.data.groups) || []) for (const i of g.items) if (i.channel) chs.add(i.channel);
        const order = Object.keys(SHORT);
        const list = Array.from(chs).sort((a, b) => ((order.indexOf(a) + 1) || 99) - ((order.indexOf(b) + 1) || 99) || a.localeCompare(b));
        sel.innerHTML = '<option value="">Mọi kênh</option>' + list.map((c) => '<option value="' + esc(c) + '">' + esc(c) + '</option>').join('');
        sel.value = list.includes(cur) ? cur : '';
    }
    ['fCh', 'fSize', 'fDays'].forEach((id) => $(id).addEventListener('change', renderList));
    function saveOpen() { LS.set('libOpen', Array.from(S.open).slice(-400)); }
    function buildTree(list) {
        const mk = (name, path) => ({ name, path, kids: new Map(), groups: [], mtime: 0, count: 0 });
        const root = mk('', '');
        for (const g of list) {
            let n = root;
            n.count++; n.mtime = Math.max(n.mtime, g.mtime);
            for (const seg of (g.path ? g.path.split('/') : [])) {
                let c = n.kids.get(seg);
                if (!c) n.kids.set(seg, c = mk(seg, n.path ? n.path + '/' + seg : seg));
                n = c;
                n.count++; n.mtime = Math.max(n.mtime, g.mtime);
            }
            n.groups.push(g);
        }
        return root;
    }
    function cardHtml(g, cur, forceOpen) {
        const rv = S.review[g.key] || {};
        const open = forceOpen || (cur && cur.key === g.key) || S.open.has(g.key);
        const over = g.items.filter((it) => sizeClass(it) === 'over').length;
        const max = g.items.reduce((m, it) => Math.max(m, it.size || 0), 0);
        const label = g.label || shortName(g.name);
        const meta = [g.items.length + ' kênh', max ? sizeMB(max) : ''].filter(Boolean).join(' · ') +
            (over ? ' · <b class="bad">' + over + ' vượt</b>' : '') +
            (g.bundle ? ' · trong gói zip' : '') + (g.hasBundle ? ' · có gói gửi UA' : '') + (g.video ? ' · video' : '');
        return '<div class="grp lib' + (open ? ' open' : '') + (cur && cur.key === g.key ? ' sel' : '') + (rv.status ? ' rv-' + esc(rv.status) : '') + '" data-key="' + esc(g.key) + '" role="option" tabindex="-1">' +
            '<div class="g-top"><button type="button" class="car" data-card="' + esc(g.key) + '" title="Mở / thu danh sách kênh">' + (open ? '▾' : '▸') + '</button>' +
            '<span class="g-name" title="' + esc((g.dir ? g.dir + ' · ' : '') + g.name) + '">' + esc(label) + '</span>' +
            (rv.status ? '<span class="rv ' + esc(rv.status) + '">' + esc(RV_TEXT[rv.status]) + '</span>' : '') + '<span class="g-time">' + relTime(g.mtime) + '</span></div>' +
            '<div class="g-meta">' + meta + '</div>' +
            (open ? '<div class="chips">' + chipsHtml(g) + '</div>' : '') +
            (rv.note ? '<div class="g-note" title="' + esc(rv.note) + '">' + esc(rv.note) + '</div>' : '') +
            '</div>';
    }
    function renderTree() {
        const list = visibleGroups();
        const cur = groupOf(S.itemId);
        // Bản đang chơi: mở sẵn các thư mục chứa nó (một lần, sau đó người dùng thu lại được)
        if (cur && S.autoOpened !== cur.key && cur.game === S.game) {
            S.autoOpened = cur.key;
            const segs = cur.path ? cur.path.split('/') : [];
            for (let i = 1; i <= segs.length; i++) S.open.add(S.game + '|' + segs.slice(0, i).join('/'));
        }
        const lf = libFilter();
        const filtering = !!$('search').value.trim() || !!$('filterReview').value || !!(lf.ch || lf.size || lf.days);
        const byNew = S.sort === 'new';
        const nodeHtml = (n) => {
            // gộp chuỗi thư mục chỉ có một thư mục con: "a / b"
            let name = n.name;
            while (!n.groups.length && n.kids.size === 1) { n = n.kids.values().next().value; name += ' / ' + n.name; }
            return { n, name };
        };
        const body = (n) => {
            const ents = [];
            for (const g of n.groups) ents.push({ g, name: g.label || shortName(g.name), mtime: g.mtime });
            for (const k of n.kids.values()) {
                const c = nodeHtml(k);
                // thư mục lá chỉ có một version: hiện thẳng thẻ version, không cần cấp thư mục
                if (!c.n.kids.size && c.n.groups.length === 1) ents.push({ g: c.n.groups[0], name: c.n.groups[0].label || shortName(c.n.groups[0].name), mtime: c.n.mtime });
                else ents.push({ node: c.n, name: shortName(c.name), mtime: c.n.mtime });
            }
            ents.sort((a, b) => byNew ? b.mtime - a.mtime : natCmp(a.name, b.name));
            return ents.map((e) => {
                if (e.g) return cardHtml(e.g, cur, false);
                const id = S.game + '|' + e.node.path;
                const open = filtering || S.open.has(id);
                return '<div class="fold' + (open ? ' open' : '') + '"><div class="f-row" data-fold="' + esc(id) + '" title="' + esc(e.node.path) + '">' +
                    '<span class="car">' + (open ? '▾' : '▸') + '</span>' + '<svg class="f-ico" viewBox="0 0 16 16" aria-hidden="true"><path d="M1.5 3.5h4.2l1.5 1.6h7.3v7.4H1.5z" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/></svg>' + '<span class="f-name">' + esc(e.name) + '</span>' +
                    '<span class="f-n">' + e.node.count + '</span><span class="g-time">' + relTime(e.node.mtime) + '</span></div>' +
                    (open ? '<div class="f-kids">' + body(e.node) + '</div>' : '') + '</div>';
            }).join('');
        };
        $('groups').innerHTML = list.length ? body(buildTree(list)) : '<div class="muted" style="padding:10px">Không có bản nào khớp bộ lọc.</div>';
        const sel = $('groups').querySelector('.grp.sel');
        if (sel) sel.scrollIntoView({ block: 'nearest' });
    }
    /** Mở hết / thu hết thư mục và thẻ version của game đang xem */
    function setAllOpen(on) {
        for (const k of Array.from(S.open)) if (k.startsWith(S.game + '|') || (S.data && S.data.groups.some((g) => g.key === k))) S.open.delete(k);
        if (on && S.data) for (const g of S.data.groups) {
            const segs = g.path ? g.path.split('/') : [];
            for (let i = 1; i <= segs.length; i++) S.open.add(S.game + '|' + segs.slice(0, i).join('/'));
            S.open.add(g.key);
        }
        S.autoOpened = groupOf(S.itemId) ? groupOf(S.itemId).key : null;
        saveOpen();
        renderList();
    }
    $('libOpenAll').addEventListener('click', () => setAllOpen(true));
    $('libCloseAll').addEventListener('click', () => setAllOpen(false));

    // ------------------------------------------------------------ kéo mép cột để đổi độ rộng (bấm đúp: về mặc định)
    /** grip: thanh kéo; cssVar: biến CSS giữ độ rộng; col: cột được đổi cỡ; fromRight: cột nằm bên phải (kéo sang trái là rộng ra) */
    function colResize(grip, cssVar, key, col, fromRight, min, max, keepFree) {
        if (!grip || !col) return;
        const apply = (w) => document.documentElement.style.setProperty(cssVar, w ? w + 'px' : '');
        const clamp = (w) => Math.round(Math.max(min, Math.min(w, Math.min(max, window.innerWidth - keepFree()))));
        const saved = LS.get(key, 0);
        if (saved) apply(clamp(saved));
        grip.addEventListener('pointerdown', (e) => {
            e.preventDefault();
            grip.setPointerCapture(e.pointerId);
            const r = col.getBoundingClientRect();
            document.body.classList.add('resizing');
            const move = (ev) => apply(clamp(fromRight ? r.right - ev.clientX : ev.clientX - r.left));
            const up = () => {
                grip.removeEventListener('pointermove', move);
                document.body.classList.remove('resizing');
                LS.set(key, col.getBoundingClientRect().width);
            };
            grip.addEventListener('pointermove', move);
            grip.addEventListener('pointerup', up, { once: true });
            grip.addEventListener('pointercancel', up, { once: true });
        });
        grip.addEventListener('dblclick', () => { apply(0); LS.set(key, 0); });
    }
    const sideCol = document.querySelector('.side'), panelCol = document.querySelector('.panel');
    // Luôn chừa ít nhất 320 px cho vùng chơi ở giữa
    colResize($('sideGrip'), '--side-w', 'sideW', sideCol, false, 220, 760, () => panelCol.getBoundingClientRect().width + 320);
    colResize($('panelGrip'), '--panel-w', 'panelW', panelCol, true, 300, 1000, () => sideCol.getBoundingClientRect().width + 320);

    // Nhật ký mở rộng: chiếm cả panel phải (ẩn các phần khác của tab Kiểm tra), nhớ trạng thái
    function setLogMax(on) {
        $('tabCheck').classList.toggle('log-max', on);
        $('btnLogMax').textContent = on ? 'Thu nhỏ' : 'Mở rộng';
        $('btnLogMax').classList.toggle('on', on);
    }
    setLogMax(LS.get('logMax', false));
    $('btnLogMax').addEventListener('click', () => { const on = !$('tabCheck').classList.contains('log-max'); LS.set('logMax', on); setLogMax(on); });

    // Thông tin: mặc định thu gọn (một dòng tóm tắt) để Nhật ký cao tối đa; nhớ trạng thái mở / thu
    $('infoBox').open = LS.get('infoOpen', false);
    $('infoBox').addEventListener('toggle', () => LS.set('infoOpen', $('infoBox').open));

    function renderList() {
        syncLibHead();
        if (S.library && !S.game) { renderGames(); return; }
        if (S.library) { renderTree(); return; }
        const cur = groupOf(S.itemId);
        const html = visibleGroups().map((g) => {
            const rv = S.review[g.key] || {};
            const chips = chipsHtml(g);
            return '<div class="grp' + (cur && cur.key === g.key ? ' sel' : '') + (rv.status ? ' rv-' + esc(rv.status) : '') + '" data-key="' + esc(g.key) + '" role="option" tabindex="-1">' +
                '<div class="g-top"><span class="g-name" title="' + esc(g.name) + '">' + esc(g.name) + '</span>' +
                (g.virtual ? '' : '<span class="rv ' + esc(rv.status || 'none') + '">' + esc(RV_TEXT[rv.status || 'none']) + '</span>') + '<span class="g-time">' + relTime(g.mtime) + '</span></div>' +
                (g.dir ? '<div class="g-dir" title="' + esc(g.dir) + '">' + esc(g.dir) + '</div>' : '') +
                (g.bundle || g.hasBundle || g.video ? '<div class="g-tags">' + (g.bundle ? '<span class="tag" title="' + esc(g.bundle) + '">trong gói zip</span>' : '') +
                    (g.hasBundle ? '<span class="tag" title="' + esc(g.hasBundle) + '">có gói gửi UA</span>' : '') + (g.video ? '<span class="tag">video</span>' : '') + '</div>' : '') +
                '<div class="chips">' + chips + '</div>' +
                (rv.note ? '<div class="g-note" title="' + esc(rv.note) + '">' + esc(rv.note) + '</div>' : '') +
                '</div>';
        }).join('');
        $('groups').innerHTML = html || '<div class="muted" style="padding:10px">Không có bản nào khớp bộ lọc.</div>';
        const sel = $('groups').querySelector('.grp.sel');
        if (sel) sel.scrollIntoView({ block: 'nearest' });
    }

    $('groups').addEventListener('click', (e) => {
        const gm = e.target.closest('[data-game]');
        if (gm) { openGame(gm.dataset.game); return; }
        const fd = e.target.closest('[data-fold]') || e.target.closest('[data-card]');
        if (fd) {
            const k = fd.dataset.fold || fd.dataset.card;
            if (S.open.has(k)) S.open.delete(k); else S.open.add(k);
            // thẻ đang chơi luôn mở; bấm mũi tên của nó thì bỏ chọn tự mở
            if (fd.dataset.card && groupOf(S.itemId) && groupOf(S.itemId).key === k) S.open.delete(k);
            saveOpen();
            renderList();
            return;
        }
        const chip = e.target.closest('.chip');
        if (chip) { selectItem(chip.dataset.id); return; }
        const g = e.target.closest('.grp');
        if (g) selectGroup(g.dataset.key);
    });

    function selectGroup(key, preferChannel) {
        const g = S.data && S.data.groups.find((x) => x.key === key);
        if (!g) return;
        const want = preferChannel || (S.library && $('fCh').value) || S.lastChannel;
        const it = g.items.find((i) => i.channel === want) || g.items.find((i) => i.channel === 'AppLovin') || g.items[0];
        if (it) selectItem(it.id);
    }

    function selectItem(id) {
        const it = findItem(id);
        if (!it) return;
        if (PHONE_UI) { location.href = deviceUrl(it); return; }
        S.itemId = id;
        if (it.channel) { S.lastChannel = it.channel; LS.set('lastChannel', it.channel); }
        try { history.replaceState(null, '', '#' + id); } catch (e) { /* bỏ qua */ }
        renderList();
        startSession(it);
        renderReview();
    }

    function step(dir) {
        const list = S.library ? Array.from($('groups').querySelectorAll('.grp[data-key]')).map((el) => ({ key: el.dataset.key })) : visibleGroups();
        if (!list.length) return;
        const cur = groupOf(S.itemId);
        let i = cur ? list.findIndex((g) => g.key === cur.key) : -1;
        i = Math.max(0, Math.min(list.length - 1, i + dir));
        selectGroup(list[i].key, S.lastChannel);
    }
    function chStep(dir) {
        const g = groupOf(S.itemId);
        if (!g) return;
        let i = g.items.findIndex((x) => x.id === S.itemId) + dir;
        i = (i + g.items.length) % g.items.length;
        selectItem(g.items[i].id);
    }

    // ------------------------------------------------------------ khung điện thoại
    function showEmpty(msg) {
        $('holder').hidden = true;
        $('empty').hidden = false;
        const acts = [];
        if (S.data && S.data.cocos && S.data.mode === 'cocos') acts.push(['scene', 'Chạy scene đang mở']);
        if (!realItems().length) acts.push(['rescan', 'Quét lại']);
        if (S.data && S.data.canChangeRoot && !realItems().length) acts.push(['root', 'Đổi thư mục']);
        $('empty').innerHTML = '<p><b>' + esc(msg || 'Chọn một bản ở cột trái để xem.') + '</b></p>' +
            (acts.length ? '<div class="row">' + acts.map((a) => '<button type="button" data-act="' + a[0] + '">' + esc(a[1]) + '</button>').join('') + '</div>' : '');
    }
    $('empty').addEventListener('click', (e) => {
        const b = e.target.closest('[data-act]');
        if (!b) return;
        if (b.dataset.act === 'scene') selectItem('__cocos');
        else if (b.dataset.act === 'rescan') load(true);
        else if (b.dataset.act === 'root') $('btnRoot').click();
    });

    /** Chế độ Điện thoại (khung + giả lập) hay Desktop (bỏ khung, game chiếm hết vùng chơi) */
    function syncMode() {
        const desk = S.mode === 'desktop';
        document.body.classList.toggle('desk', desk);
        $('modePhone').classList.toggle('on', !desk);
        $('modeDesk').classList.toggle('on', desk);
    }
    document.querySelectorAll('[data-mode]').forEach((b) => b.addEventListener('click', () => {
        if (S.mode === b.dataset.mode) return;
        $('mode').value = b.dataset.mode;
        $('mode').dispatchEvent(new Event('change'));
    }));
    function layoutPhone() {
        syncMode();
        // Desktop: kích thước do CSS (100% vùng chơi), iframe tự co giãn theo cửa sổ
        if (S.mode === 'desktop') { $('notch').className = 'notch'; return; }
        const dev = currentDevice();
        let w = dev.w, h = dev.h;
        if (S.landscape) { const t = w; w = h; h = t; }
        const B = 14;
        const screen = $('screen'), phone = $('phone');
        screen.style.width = w + 'px';
        screen.style.height = h + 'px';
        screen.style.borderRadius = dev.radius + 'px';
        phone.style.borderRadius = (dev.radius + B) + 'px';
        const pw = w + 2 * B, ph = h + 2 * B;
        phone.style.width = pw + 'px';
        phone.style.height = ph + 'px';
        let sc;
        if (S.zoom === 'fit') {
            const vr = $('viewport').getBoundingClientRect();
            sc = Math.max(0.15, Math.min((vr.width - 40) / pw, (vr.height - 40) / ph, 1));
        } else {
            sc = parseFloat(S.zoom) || 1;
        }
        phone.style.transform = 'scale(' + sc + ')';
        $('holder').style.width = Math.round(pw * sc) + 'px';
        $('holder').style.height = Math.round(ph * sc) + 'px';
        phone.classList.toggle('landscape', S.landscape);
        $('notch').className = 'notch ' + (S.notch ? dev.notch : '');
    }
    new ResizeObserver(() => { if (!$('holder').hidden && S.mode !== 'desktop') layoutPhone(); }).observe($('viewport'));

    const guessKey = (it) => 'ch.' + it.id;
    const guessedChannel = (it) => (!it.channel && it.kind !== 'cocos' ? LS.get(guessKey(it), 'AppLovin') : '');
    function playUrl(it) {
        const dev = currentDevice();
        const q = new URLSearchParams();
        if (guessedChannel(it)) q.set('ch', guessedChannel(it));
        if (S.mode === 'phone') {
            q.set('os', dev.os);
            q.set('model', dev.model);
            q.set('dpr', String(effDpr()));
            q.set('touch', '1');
        }
        const qs = q.toString();
        return pathOf(it) + (qs ? '?' + qs : '');
    }
    /** Đường dẫn tương đối tới bản (không tham số giả lập) */
    function pathOf(it) { return it.kind === 'cocos' ? 'game/' : 'play/' + it.id + '/'; }
    /** URL để mở trên thiết bị thật (điện thoại / tab mới): không giả lập, có nút quay lại danh sách */
    function deviceUrl(it) { return pathOf(it) + '?back=1' + (guessedChannel(it) ? '&ch=' + encodeURIComponent(guessedChannel(it)) : ''); }

    function newSession(it) {
        return {
            item: it, t0: performance.now(), events: [], touches: 0, booted: false, scene: null, store: null,
            clusters: [], ends: [], errors: [], warns: 0, net: [], removed: [], loads: 0, boot: null,
        };
    }

    function startSession(it) {
        loadSizes(it);
        $('empty').hidden = true;
        $('holder').hidden = false;
        S.hidden = false;
        $('btnHide').classList.remove('on');
        $('btnHide').textContent = 'Ẩn app';
        if (S.frame) { S.frame.remove(); S.frame = null; }
        S.session = newSession(it);
        $('log').innerHTML = '';
        layoutPhone();
        const f = document.createElement('iframe');
        f.title = 'Playable ' + it.file;
        // Bản chạy không cần server (PlyHost, ví dụ Ply Library một file HTML) tự nạp game vào iframe
        if (window.PlyHost && window.PlyHost.mount) window.PlyHost.mount(f, it, playUrl(it));
        else f.src = playUrl(it);
        const sess = S.session;
        f.addEventListener('load', () => {
            sess.loads++;
            // (tải lại được nhận diện qua sự kiện boot của shim ở trang mới)
            // Phím tắt vẫn chạy khi focus đang ở trong game (cùng origin)
            try { f.contentWindow.addEventListener('keydown', onKey, true); } catch (e) { /* bỏ qua */ }
        });
        $('screen').insertBefore(f, $('notch'));
        S.frame = f;
        updateTabs();
        renderNow();
        renderAll();
    }

    function reload() { const it = findItem(S.itemId); if (it) startSession(it); }

    // ------------------------------------------------------------ sự kiện từ shim
    window.addEventListener('message', (e) => {
        const s = S.session;
        if (!s || !S.frame || e.source !== S.frame.contentWindow) return;
        const d = e.data;
        if (d && d.__ply) {
            if (d.type === 'boot' && s.booted) {
                if (s.item.kind === 'cocos') {
                    // Preview Cocos có thể tự tải lại một lần ngay lúc mở: lúc đó không báo
                    const early = !s.scene && performance.now() - s.t0 < 6000;
                    S.session = newSession(s.item);
                    $('log').innerHTML = '';
                    lastChecksHtml = '';
                    if (!early) onEvent(S.session, { type: 'info', msg: 'Preview Cocos đã tải lại (lưu scene hoặc code thay đổi)', t: 0, touch: 0 });
                    onEvent(S.session, d);
                    return;
                }
                onEvent(s, { type: 'net-error', msg: 'Trang đã tải lại hoặc tự điều hướng', t: Math.round(performance.now() - s.t0), touch: s.touches });
            }
            onEvent(s, d);
            return;
        }
        const t = Math.round(performance.now() - s.t0);
        if (d === 'download') onEvent(s, { type: 'cta', msg: 'parent.postMessage(download)', api: 'postMessage(download)', url: '', t, touch: s.touches });
        else if (d === 'complete') onEvent(s, { type: 'end', msg: 'parent.postMessage(complete)', api: 'postMessage(complete)', t, touch: s.touches });
        else if (typeof d === 'string') onEvent(s, { type: 'info', msg: 'postMessage tới khung ngoài: ' + d.slice(0, 200), t, touch: s.touches });
    });

    function onEvent(s, d) {
        // Dữ liệu từ iframe: ép kiểu trước khi dùng
        d.type = String(d.type || 'info');
        d.msg = String(d.msg == null ? '' : d.msg);
        d.t = Number(d.t) || 0;
        d.touch = Number(d.touch) || 0;
        s.events.push(d);
        switch (d.type) {
            case 'boot':
                s.booted = true;
                s.boot = d;
                s.removed = d.removed || [];
                if (S.muted) callFrame('setMuted', true);
                break;
            case 'touch': case 'touch-n': s.touches = Math.max(s.touches, d.touch || 0); break;
            case 'scene': s.scene = { name: d.scene, t: d.t, engine: d.engine, canvas: d.canvas }; break;
            case 'ccinfo': s.ccinfo = d.cc || null; break;
            case 'vars': s.vars = d.schema || null; s.varsMissing = !!d.missing; if (S.session === s) renderVars(); break;
            case 'store': s.store = { google: d.google, apple: d.apple, channel: d.channelSdk }; break;
            case 'cta': {
                const last = s.clusters[s.clusters.length - 1];
                if (last && d.t - last.tEnd < 600) { last.apis.push(d.api); last.urls.push(d.url || ''); last.tEnd = d.t; }
                else s.clusters.push({ t: d.t, tEnd: d.t, touch: d.touch, apis: [d.api], urls: [d.url || ''] });
                break;
            }
            case 'end': s.ends.push(d); break;
            case 'sdk': if (/PlayableSDK\.download/.test(d.msg) && s.downloadAt == null) s.downloadAt = { t: d.t, touch: d.touch }; break;
            case 'error': case 'console-error': s.errors.push(d.msg); break;
            case 'console-warn': case 'net-error': s.warns++; break;
            case 'net': s.net.push(d.msg); break;
            default: break;
        }
        if (S.session === s) { appendLog(d); scheduleRender(); }
    }

    function callFrame(fn, arg) {
        try { const p = S.frame && S.frame.contentWindow && S.frame.contentWindow.__ply; if (p && p[fn]) p[fn](arg); } catch (e) { /* bỏ qua */ }
    }

    // ------------------------------------------------------------ nhật ký
    const LOG_MAIN_SKIP = { 'console-log': 1, 'touch-n': 1 };
    const LOG_ERR = { error: 1, 'console-error': 1, 'console-warn': 1, net: 1, 'net-error': 1 };
    function logVisible(d) {
        if (S.logFilter === 'all') return true;
        if (S.logFilter === 'err') return !!LOG_ERR[d.type];
        return !LOG_MAIN_SKIP[d.type];
    }
    /** Nội dung chữ của một dòng nhật ký (dùng cho cả hiển thị và Copy) */
    function logText(d) {
        let msg = d.msg;
        if (d.type === 'boot') {
            msg = 'Shim sẵn sàng · kênh ' + (d.channel || '?') + (d.channelGuessed ? ' (tên file không có kênh, giả lập như ' + d.channel + ')' : '') +
                (d.emulate ? ' · giả lập ' + (d.os === 'ios' ? 'iOS' : 'Android') + ', DPR ' + d.dpr + (d.touchEmu ? ', chuột → touch' : '') : ' · chế độ desktop') +
                (d.removed && d.removed.length ? ' · đã thay SDK ngoài: ' + d.removed.join(', ') : '');
        } else if (d.type === 'store') {
            msg = 'Store link · iOS: ' + (d.apple || '(trống)') + ' · Android: ' + (d.google || '(trống)');
        } else if (d.type === 'cta') {
            msg = 'CTA ' + d.msg;
        } else if (d.type === 'end') {
            msg = 'GAME END ' + d.msg;
        } else if (d.type === 'scene') {
            msg = d.msg + (d.engine ? ' · Cocos ' + d.engine : '') + (d.canvas ? ' · canvas ' + d.canvas : '');
        } else if (d.type === 'analytics') {
            msg = 'Analytics ' + d.msg;
        }
        return msg;
    }
    function logLine(d) {
        return '<div class="ln ' + esc(d.type) + '"><span class="tm">' + (d.t / 1000).toFixed(1) + '</span><span class="tc">#' + d.touch + '</span><span class="tx">' + esc(logText(d)) + '</span></div>';
    }
    function appendLog(d) {
        if (!logVisible(d)) return;
        const box = $('log');
        const stick = box.scrollTop + box.clientHeight >= box.scrollHeight - 30;
        box.insertAdjacentHTML('beforeend', logLine(d));
        while (box.childNodes.length > 2500) box.removeChild(box.firstChild);
        if (stick) box.scrollTop = box.scrollHeight;
    }
    function renderLog() {
        const s = S.session;
        $('log').innerHTML = s ? s.events.filter(logVisible).slice(-2500).map(logLine).join('') : '';
        $('log').scrollTop = $('log').scrollHeight;
    }

    // ------------------------------------------------------------ kiểm tra
    function computeChecks(s) {
        const it = s.item;
        const out = [];
        const el = performance.now() - s.t0;

        const isCocos = it.kind === 'cocos';
        if (isCocos) {
            out.push(['info', 'Preview scene', 'Chạy thẳng từ Cocos (chưa đóng gói): PlayableSDK giả lập, không có dung lượng hay store link. Kiểm file build ở danh sách bản']);
        } else {
            const pct = it.size / it.limit;
            const note = it.limitNote ? ' · ' + it.limitNote : '';
            const raw = it.kind === 'dir' && it.rawSize ? ' (ước tính khi nén zip; thư mục ' + fmtSize(it.rawSize) + ')' : '';
            if (it.size > it.limit) out.push(['fail', 'Dung lượng', fmtSize(it.size) + raw + ' vượt giới hạn ' + fmtSize(it.limit) + note]);
            else out.push([pct > 0.9 ? 'warn' : 'ok', 'Dung lượng', fmtSize(it.size) + raw + ' / ' + fmtSize(it.limit) + ' (' + Math.round(pct * 100) + '%)' + (pct > 0.9 ? ', sát giới hạn' : '') + note]);
            if (it.maxFiles && it.fileCount > it.maxFiles) out.push(['fail', 'Số file', it.fileCount + ' file, ' + it.channel + ' nhận tối đa ' + it.maxFiles]);
            if (it.channel === 'Moloco' && it.kind !== 'html') out.push(['warn', 'Định dạng', 'Moloco chỉ nhận HTML đơn, đây là ' + it.kind]);
        }

        if (s.scene) {
            const t = s.scene.t / 1000;
            out.push([t <= 6 ? 'ok' : t <= 15 ? 'warn' : 'fail', 'Khởi động', 'Vào ' + (s.scene.name ? 'scene "' + s.scene.name + '"' : 'scene') + ' sau ' + t.toFixed(1) + ' s' + (t > 6 ? ', chậm' : '')]);
        } else if (!s.booted && el > 8000) {
            out.push(['fail', 'Khởi động', 'Shim không chạy: file hỏng hoặc không phải HTML playable']);
        } else if (el < 30000) {
            out.push(['wait', 'Khởi động', 'Đang tải… ' + Math.floor(el / 1000) + ' s']);
        } else {
            out.push(['fail', 'Khởi động', 'Chưa thấy scene Cocos sau 30 s: kẹt splash hoặc lỗi tải asset (bỏ qua nếu không phải game Cocos)']);
        }

        if (s.errors.length) out.push(['fail', 'Lỗi JS', s.errors.length + ' lỗi · ' + s.errors[0].slice(0, 220)]);
        else out.push([s.scene ? 'ok' : 'wait', 'Lỗi JS', '0 lỗi' + (s.warns ? ', ' + s.warns + ' cảnh báo' : '')]);

        const st = isCocos ? null : s.store;
        if (isCocos) {
            // preview: không có store link
        } else if (!st) {
            out.push([s.scene ? 'info' : 'wait', 'Store link', s.scene ? 'Không đọc được: bản build không dùng PlayableSDK của playable-ads-builder' : 'Đang chờ PlayableSDK…']);
        } else {
            const g = st.google, a = st.apple;
            const issues = [];
            let lv = 'ok';
            if (!g && !a) {
                lv = it.needsStore ? 'fail' : 'info';
                issues.push(it.needsStore ? 'Chưa có store link: bấm CTA sẽ không mở store' : 'Không có link. Kênh này mở store qua API của network, link chỉ là dự phòng');
            } else {
                if (!a) { lv = worst(lv, 'warn'); issues.push('Thiếu link iOS: máy iOS sẽ được đưa sang Google Play'); }
                if (!g) { lv = worst(lv, 'warn'); issues.push('Thiếu link Android: máy Android sẽ được đưa sang App Store'); }
                if (a && g && a === g) { lv = worst(lv, 'fail'); issues.push('Link iOS trùng link Android'); }
                if (a && !/apps\.apple\.com|itunes\.apple\.com/i.test(a)) { lv = worst(lv, 'warn'); issues.push('Link iOS không phải App Store: ' + shortUrl(a)); }
                if (g && !/play\.google\.com|market:\/\//i.test(g)) { lv = worst(lv, 'warn'); issues.push('Link Android không phải Google Play: ' + shortUrl(g)); }
            }
            out.push([lv, 'Store link', issues.length ? issues.join(' · ') : 'iOS ' + (a || '') + ' · Android ' + (g || '')]);
        }

        // Kênh ghi trong file (PlayableSDK.channel) phải khớp kênh trên tên file
        if (!isCocos && st && st.channel && it.channel) {
            const want = SDK_CHANNEL[it.channel] || it.channel;
            if (st.channel.toLowerCase() !== want.toLowerCase()) out.push(['fail', 'Kênh', 'Tên file là ' + it.channel + ' nhưng SDK trong file là ' + st.channel + ': đặt nhầm tên hoặc đóng gói nhầm kênh']);
        }

        const chan = it.channel || (s.boot && s.boot.channel) || '';
        const c = s.clusters[0];
        if (!c) {
            if (s.downloadAt) {
                out.push(['info', 'CTA', 'Game đã gọi PlayableSDK.download() ở chạm thứ ' + s.downloadAt.touch + ' nhưng bản này không gọi API mở store nào' + (it.channel === 'PureHTML' ? ' (PureHTML không mở store)' : '')]);
            } else {
                out.push(['wait', 'CTA', s.scene ? 'Chưa mở store. Chơi tới lúc ra store hoặc bấm nút Install' : 'Chưa có']);
            }
        } else {
            let lv = 'ok';
            const parts = [];
            if (c.touch === 0) { lv = 'fail'; parts.push('Tự mở store khi chưa chạm (network cấm tự chuyển hướng)'); }
            else if (c.touch === 1) { lv = 'warn'; parts.push('Mở store ngay lần chạm đầu (network thường yêu cầu chạm đầu không mở store, AppLovin bắt buộc)'); }
            else parts.push('Lần đầu ở chạm thứ ' + c.touch + ', ' + secs(c.t));
            const exp = parseInt(S.expTouch, 10);
            if (exp > 0 && c.touch > 0) {
                if (c.touch !== exp) { lv = worst(lv, 'warn'); parts.push('kịch bản yêu cầu chạm thứ ' + exp); }
                else parts.push('đúng kịch bản');
            }
            const apis = c.apis.filter((x, i, arr) => arr.indexOf(x) === i);
            const expApis = isCocos ? ['PlayableSDK.download'] : CTA_API[chan];
            const noLink = st && !st.google && !st.apple;
            if (expApis && !apis.some((a) => expApis.indexOf(a) >= 0)) {
                lv = worst(lv, 'warn');
                if (noLink && expApis[0] === 'mraid.open' && apis.indexOf('window.open') >= 0) parts.push('SDK dùng window.open dự phòng vì file chưa có store link');
                else parts.push('gọi ' + apis.join(', ') + ' thay vì ' + expApis.join(' / '));
            } else {
                parts.push('qua ' + apis.join(', '));
            }
            const urls = c.urls.filter(Boolean);
            const mraidCalls = c.apis.map((a, i) => [a, c.urls[i]]).filter((x) => x[0] === 'mraid.open');
            if (mraidCalls.length && mraidCalls.every((x) => !x[1])) parts.push('mraid.open không kèm URL (network dùng link của campaign)');
            if (S.mode === 'phone' && urls.length) {
                const os = currentDevice().os, u = urls[0];
                if (os === 'ios' && /play\.google\.com|market:/i.test(u)) { lv = worst(lv, 'warn'); parts.push('máy iOS nhưng mở Google Play'); }
                if (os === 'android' && /apple\.com/i.test(u)) { lv = worst(lv, 'warn'); parts.push('máy Android nhưng mở App Store'); }
                if (urls.length) parts.push('mở ' + u);
            }
            out.push([lv, 'CTA', parts.join(' · ')]);
        }

        const sdkEnds = s.ends.filter((e) => /^PlayableSDK/.test(e.api || ''));
        if (!s.ends.length) out.push(['wait', 'game_end', 'Chưa gọi (nên gọi khi hiện endcard)']);
        else if (sdkEnds.length > 1) out.push(['warn', 'game_end', 'PlayableSDK.game_end gọi ' + sdkEnds.length + ' lần (nên gọi 1 lần)']);
        else out.push(['ok', 'game_end', 'Sau ' + secs(s.ends[0].t) + ', chạm thứ ' + s.ends[0].touch]);

        if (s.net.length) out.push(['warn', 'Request ngoài', s.net.length + ' request ra ngoài, network sẽ từ chối: ' + s.net[0].slice(0, 160)]);
        else out.push([s.scene ? 'ok' : 'wait', 'Request ngoài', 'Không có']);
        if (s.removed.length) out.push(['info', 'SDK ngoài', 'Đã thay bằng giả lập: ' + s.removed.map((u) => u.split('/').pop()).join(', ')]);
        return out;
    }

    let lastChecksHtml = '', lastVerdictHtml = '';
    function checkRow(c) {
        const t = CHECK_TEXT[c[1]] || {};
        const bad = c[0] === 'warn' || c[0] === 'fail';
        return '<li class="' + c[0] + '"><span class="ic">' + LV_ICON[c[0]] + '</span><div><div class="ct">' + esc(t.name || c[1]) +
            (t.orig ? ' <em>(' + esc(t.orig) + ')</em>' : '') + '</div><div class="cd">' + esc(c[2]) + '</div>' +
            (bad && t.todo ? '<div class="todo"><b>Cần làm:</b> ' + esc(t.todo) + '</div>' : '') + '</div></li>';
    }
    function renderChecks() {
        const s = S.session;
        const list = s ? computeChecks(s) : [];
        const by = (lv) => list.filter((c) => c[0] === lv);
        const ok = by('ok');
        let html = by('fail').concat(by('warn'), by('info'), by('wait')).map(checkRow).join('');
        if (ok.length) {
            html += '<li class="ok okline" data-okline><span class="ic">✓</span><div><div class="cd"><b>' + ok.length + ' mục đạt:</b> ' + esc(ok.map(checkName).join(' · ')) +
                '<span class="more">' + (S.okOpen ? 'thu gọn' : 'xem') + '</span></div></div></li>' + (S.okOpen ? ok.map(checkRow).join('').replace(/<li class="ok">/g, '<li class="ok sub">') : '');
        }
        // Chỉ vẽ lại khi nội dung đổi, để người dùng bôi đen / copy được
        if (html !== lastChecksHtml) { $('checks').innerHTML = html; lastChecksHtml = html; }
        // Kết luận: mức xấu nhất máy chấm được (kết quả duyệt của người nằm ở mục Duyệt bản)
        const n = { warn: by('warn').length, fail: by('fail').length, wait: by('wait').length };
        let cls = 'wait', head = 'Chưa chạy', sub = 'Chọn một bản để kiểm tra';
        if (s) {
            if (n.fail) { cls = 'fail'; head = 'LỖI'; sub = n.fail + ' lỗi' + (n.warn ? ', ' + n.warn + ' cần xem' : ''); }
            else if (n.warn) { cls = 'warn'; head = 'CẦN XEM'; sub = n.warn + ' mục' + (n.wait ? ', ' + n.wait + ' đang chờ' : ''); }
            else if (n.wait) { cls = 'wait'; head = 'ĐANG CHỜ'; sub = n.wait + ' mục cần chơi tới CTA / endcard'; }
            else { cls = 'ok'; head = 'ĐẠT'; sub = ok.length + ' mục'; }
        }
        const vh = '<span class="ic">' + LV_ICON[cls] + '</span><b>' + head + '</b><span>' + esc(sub) + '</span>';
        if (s && s.item.kind !== 'cocos') S.results[s.item.id] = { head, problems: by('fail').concat(by('warn')).map((c) => checkName(c) + ': ' + c[2]) };
        if (vh !== lastVerdictHtml) { $('verdict').innerHTML = vh; $('verdict').className = 'verdict ' + cls; lastVerdictHtml = vh; }
        // Viền khung điện thoại (hoặc vùng chơi ở Desktop) cùng màu kết luận: đang chơi liếc là biết
        const vp = $('viewport');
        ['v-ok', 'v-warn', 'v-fail'].forEach((c) => vp.classList.toggle(c, !!s && c === 'v-' + cls));
    }
    $('checks').addEventListener('click', (e) => {
        if (!e.target.closest('[data-okline]')) return;
        S.okOpen = !S.okOpen;
        LS.set('okOpen', S.okOpen);
        renderChecks();
    });

    /** Số trên thanh dưới: có màu khi > 0, chớp một lần khi vừa tăng */
    function setStat(id, n, cls) {
        const el = $(id), wrap = el.parentElement;
        const old = Number(el.textContent) || 0;
        el.textContent = n;
        wrap.classList.toggle(cls, n > 0);
        if (n > old) { wrap.classList.remove('bump'); void wrap.offsetWidth; wrap.classList.add('bump'); }
    }
    function renderStats() {
        const s = S.session;
        if (!s) {
            $('stTouch').textContent = '0'; $('stTime').textContent = '0.0 s'; setStat('stCta', 0, 'good'); setStat('stErr', 0, 'bad'); $('stSize').textContent = '';
            return;
        }
        $('stTouch').textContent = s.touches;
        $('stTime').textContent = secs(performance.now() - s.t0);
        setStat('stCta', s.clusters.length, 'good');
        setStat('stErr', s.errors.length, 'bad');
        const it = s.item;
        const g = groupOf(it.id);
        $('stSize').innerHTML = it.kind === 'cocos' ? 'Preview scene (Cocos)'
            : esc((g ? g.name + ' · ' : '') + (it.channel || 'Không rõ kênh')) + ' · <span class="' + (it.size > it.limit ? 'over' : '') + '">' + fmtSize(it.size) + '</span>';
        $('stSize').title = it.file;
    }

    /** Chi tiết dung lượng (engine, ảnh, âm thanh…) của bản đã build, hiện dưới mục Thông tin */
    const SIZE_ORDER = ['engine', 'image', 'audio', 'script', 'data', 'font', 'html', 'other'];
    async function loadSizes(it) {
        const box = $('sizes');
        if (!it || it.kind === 'cocos') { box.hidden = true; box.innerHTML = ''; return; }
        box.hidden = false;
        box.innerHTML = '<div class="sz-h">Dung lượng theo loại</div><div class="muted">Đang phân tích…</div>';
        let r;
        try { r = await fetch('api/sizes?id=' + encodeURIComponent(it.id)).then((x) => x.json()); } catch (e) { r = { error: e.message }; }
        if (!S.session || S.session.item.id !== it.id) return;
        if (r.error) { box.innerHTML = '<div class="sz-h">Dung lượng theo loại</div><div class="muted">Không phân tích được: ' + esc(r.error) + '</div>'; return; }
        const pct = (n) => (r.total ? n / r.total * 100 : 0);
        const kb = (n) => (n >= 1e6 ? (n / 1e6).toFixed(2) + ' MB' : Math.round(n / 1e3) + ' KB');
        const cats = r.cats.slice().sort((a, b) => b.size - a.size);
        box.innerHTML = '<div class="sz-h">Dung lượng theo loại</div>' +
            '<div class="sz-bar">' + cats.map((c) => '<i class="c-' + esc(c.key) + '" style="width:' + pct(c.size).toFixed(2) + '%" title="' + esc(c.label + ' ' + kb(c.size)) + '"></i>').join('') + '</div>' +
            '<dl class="sz-list">' + cats.map((c) => '<dt><i class="c-' + esc(c.key) + '"></i>' + esc(c.label) + '</dt><dd>' + kb(c.size) + ' <span class="muted">' + Math.round(pct(c.size)) + '%</span></dd>').join('') + '</dl>' +
            '<div class="sz-h">File lớn nhất</div><ol class="sz-top">' + r.top.slice(0, 6).map((f) => '<li><span title="' + esc(f.name) + '">' + esc(f.name) + '</span><b>' + kb(f.size) + '</b></li>').join('') + '</ol>' +
            '<div class="muted sz-note">' + esc(r.note) + '</div>';
    }
    function renderInfo() {
        const s = S.session;
        if (!s) { $('info').innerHTML = ''; $('infoBrief').textContent = ''; return; }
        const it = s.item, g = groupOf(it.id), dev = currentDevice();
        const kind = it.kind === 'cocos' ? 'Scene đang mở, chưa đóng gói' : it.kind === 'html' ? 'HTML đơn' : it.kind === 'zip' ? 'Zip, ' + it.fileCount + ' file' : 'Thư mục, ' + it.fileCount + ' file';
        // Đọc kích thước canvas hiện tại trong iframe (cùng origin), để cập nhật sau khi xoay
        let canvas = s.scene && s.scene.canvas ? s.scene.canvas : '…';
        try {
            const cv = S.frame && S.frame.contentDocument && S.frame.contentDocument.querySelector('canvas');
            if (cv && s.scene) canvas = cv.width + '×' + cv.height;
        } catch (e) { /* bỏ qua */ }
        const rows = [
            ['Bản', g ? g.name : it.version],
            ['Kênh', it.kind === 'cocos' ? 'PlayableSDK giả lập' : it.channel || ('Không rõ, giả lập như ' + ((s.boot && s.boot.channel) || 'AppLovin'))],
            ['File', it.file],
            ['Dạng', kind],
            ['Thư mục', it.dir || '(gốc)'],
            ['Sửa lúc', it.mtime ? new Date(it.mtime).toLocaleString('vi-VN') : ''],
            ['Engine', s.scene && s.scene.engine ? 'Cocos ' + s.scene.engine : '…'],
            ['Canvas', canvas],
            ...(s.ccinfo ? [
                ['Cocos thấy', [s.ccinfo.os, s.ccinfo.isMobile === 'true' ? 'mobile' : 'desktop', s.ccinfo.browser, s.ccinfo.language].filter(Boolean).join(' · ')],
                ['View', (s.ccinfo.visible || '?') + ' (design ' + (s.ccinfo.design || '?') + ', frame ' + (s.ccinfo.frame || '?') + ', scale ' + (s.ccinfo.scale || '?') + ')'],
                ['DPR Cocos', (s.ccinfo.ccDpr || '?') + (s.ccinfo.safeArea ? ' · safe area ' + s.ccinfo.safeArea : '')],
                ['GPU', [s.ccinfo.gpu, s.ccinfo.webgl, s.ccinfo.maxTexture ? 'tex ' + s.ccinfo.maxTexture : ''].filter(Boolean).join(' · ')],
            ] : []),
            ['Thiết bị', dev.name + ' · ' + (S.landscape ? dev.h + '×' + dev.w : dev.w + '×' + dev.h) + (S.mode === 'phone' ? ' · DPR ' + effDpr() + ' · cảm ứng' : ' · desktop')],
        ];
        $('info').innerHTML = rows.map((r) => '<dt>' + esc(r[0]) + '</dt><dd>' + esc(r[1]) + '</dd>').join('');
        // Dòng tóm tắt khi thu gọn: kênh · dạng · engine · thiết bị
        $('infoBrief').textContent = [it.kind === 'cocos' ? 'Scene' : it.channel || 'Không rõ kênh', kind.split(',')[0],
            s.scene && s.scene.engine ? 'Cocos ' + s.scene.engine : '', dev.w + '×' + dev.h + (S.mode === 'phone' ? ' @' + effDpr() : '')].filter(Boolean).join(' · ');
    }

    function renderNow() {
        const s = S.session;
        if (!s) { $('now').hidden = true; $('nowTitle').textContent = ''; $('channelTabs').innerHTML = ''; $('chGuessBox').hidden = true; return; }
        const it = s.item, g = groupOf(it.id);
        // Chỉ hiện hàng này khi có kênh để đổi (hoặc cần chọn kênh giả lập): Preview scene / bản 1 file thì ẩn để vùng chơi rộng hơn
        $('now').hidden = !(g && g.items.length > 1) && !guessedChannel(it);
        $('nowTitle').textContent = g ? g.name : it.version;
        $('nowTitle').title = it.file;
        $('chGuessBox').hidden = !guessedChannel(it);
        if (guessedChannel(it)) $('chGuess').value = guessedChannel(it);
        $('channelTabs').innerHTML = g ? g.items.map((x) =>
            '<button type="button" class="' + (x.id === it.id ? 'sel ' : '') + sizeClass(x) + '" data-id="' + x.id + '" title="' + esc(x.file) + '">' +
            (x.kind === 'cocos' ? 'Scene' : esc(x.channel || '?') + '<span class="sz">' + fmtSize(x.size) + '</span>') + '</button>').join('') : '';
        const selTab = $('channelTabs').querySelector('.sel');
        if (selTab) $('channelTabs').scrollLeft = Math.max(0, selTab.offsetLeft - $('channelTabs').offsetLeft - $('channelTabs').clientWidth / 2 + selTab.offsetWidth / 2);
    }
    $('channelTabs').addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) selectItem(b.dataset.id); });
    // Thanh cuộn ngang bị ẩn: lăn chuột dọc thì cuộn ngang
    $('channelTabs').addEventListener('wheel', (e) => { if (!e.deltaY || e.shiftKey) return; $('channelTabs').scrollLeft += e.deltaY; e.preventDefault(); }, { passive: false });
    $('chGuess').innerHTML = Object.keys(CTA_API).map((c) => '<option value="' + c + '">' + c + '</option>').join('');
    $('chGuess').addEventListener('change', () => {
        const it = findItem(S.itemId);
        if (!it || it.channel) return;
        LS.set(guessKey(it), $('chGuess').value);
        startSession(it);
    });

    let renderQueued = false;
    function scheduleRender() {
        if (renderQueued) return;
        renderQueued = true;
        requestAnimationFrame(() => { renderQueued = false; renderAll(); });
    }
    function renderAll() { renderChecks(); renderStats(); renderInfo(); }
    setInterval(() => { if (S.session && !document.hidden) { renderStats(); renderChecks(); } }, 500);
    // Tab hiện lại: vẽ ngay, không chờ nhịp timer kế tiếp
    document.addEventListener('visibilitychange', () => { if (!document.hidden && S.session) renderAll(); });

    // ------------------------------------------------------------ duyệt
    let reviewKey = null;     // bản đang hiện trong form duyệt
    let noteTimer = null;
    function renderReview() {
        flushNote();
        const g = groupOf(S.itemId);
        reviewKey = g && !g.virtual ? g.key : null;
        const rv = (g && S.review[g.key]) || {};
        const off = !reviewKey;
        // Chưa duyệt thì không chọn radio nào
        document.querySelectorAll('input[name="rv"]').forEach((r) => { r.checked = !!rv.status && r.value === rv.status; r.disabled = off; });
        $('rvNote').value = rv.note || '';
        $('rvNote').disabled = off;
        $('btnClearReview').disabled = off || (!rv.status && !rv.note);
        $('rvMsg').textContent = off ? (g ? 'Preview scene không lưu duyệt' : 'Chọn một bản để duyệt') : rv.at ? 'Lưu lúc ' + new Date(rv.at).toLocaleString('vi-VN') : '';
        const scene = !!(g && g.virtual);
        $('review').hidden = scene;
        $('rvOff').hidden = !scene;
        setRvTag(scene ? 'scene' : g ? rv.status || 'none' : '');
    }
    function setRvTag(st) {
        $('rvTag').hidden = !st;
        $('rvTag').className = 'rv ' + (st === 'scene' ? 'off' : st || 'none');
        $('rvTag').textContent = st === 'scene' ? 'không lưu' : RV_TEXT[st] || '';
    }
    /** Tự lưu: đổi trạng thái là lưu ngay, ghi chú lưu sau khi ngừng gõ */
    const saveQueue = {}; // key -> promise: các lần lưu cùng một bản chạy lần lượt, đúng thứ tự
    let pendingSave = null; // lần lưu chưa gửi xong, để đẩy đi khi đóng trang
    function saveReview(key, status, note) {
        if (!key) return Promise.resolve();
        pendingSave = { key, status, note };
        const run = () => doSaveReview(key, status, note);
        saveQueue[key] = (saveQueue[key] || Promise.resolve()).then(run, run);
        return saveQueue[key];
    }
    async function doSaveReview(key, status, note) {
        $('rvMsg').textContent = 'Đang lưu…';
        try {
            const r = await apiWrite('api/review', { key, status, note });
            if (pendingSave && pendingSave.key === key && pendingSave.status === status && pendingSave.note === note) pendingSave = null;
            if (r.error) { $('rvMsg').textContent = r.error; return; }
            if (r.item) S.review[key] = r.item; else delete S.review[key];
            if (key === reviewKey) {
                setRvTag((r.item && r.item.status) || 'none');
                $('rvMsg').textContent = r.item ? 'Đã lưu' : 'Đã xoá đánh giá';
                $('btnClearReview').disabled = !r.item;
            }
            renderList();
        } catch (e) {
            $('rvMsg').textContent = 'Không lưu được: ' + e.message;
        }
    }
    const formStatus = () => { const c = document.querySelector('input[name="rv"]:checked'); return c ? c.value : ''; };
    function flushNote() {
        if (!noteTimer) return;
        clearTimeout(noteTimer);
        noteTimer = null;
        saveReview(reviewKey, formStatus(), $('rvNote').value.trim());
    }
    document.querySelectorAll('input[name="rv"]').forEach((r) => r.addEventListener('change', () => {
        clearTimeout(noteTimer); noteTimer = null;
        saveReview(reviewKey, formStatus(), $('rvNote').value.trim());
    }));
    $('rvNote').addEventListener('input', () => {
        clearTimeout(noteTimer);
        $('rvMsg').textContent = 'Chưa lưu…';
        noteTimer = setTimeout(() => { noteTimer = null; saveReview(reviewKey, formStatus(), $('rvNote').value.trim()); }, 800);
    });
    $('rvNote').addEventListener('blur', flushNote);
    $('btnClearReview').addEventListener('click', () => {
        clearTimeout(noteTimer); noteTimer = null;
        document.querySelectorAll('input[name="rv"]').forEach((r) => { r.checked = false; });
        $('rvNote').value = '';
        saveReview(reviewKey, '', '');
    });

    // ------------------------------------------------------------ thiết bị
    let deviceHtml = '';
    function renderDeviceSelect() {
        const opt = (d) => '<option value="' + esc(d.id) + '">' + esc(d.name + ' · ' + d.w + '×' + d.h + (d.ratio ? ' @' + d.ratio : '')) + '</option>';
        const groups = [];
        if (S.reportDevices.length) groups.push(['Điện thoại đã kết nối', S.reportDevices]);
        DEVICE_GROUPS.forEach((g) => groups.push([g, DEVICES.filter((x) => x.group === g)]));
        const html = groups.filter((g) => g[1].length).map((g) => '<optgroup label="' + esc(g[0]) + '">' + g[1].map(opt).join('') + '</optgroup>').join('');
        // Danh sách không đổi thì không dựng lại (trang gọi hàm này mỗi lần nạp dữ liệu; dựng lại lúc ô chọn đang mở gây giật)
        if (html !== deviceHtml) { deviceHtml = html; $('device').innerHTML = html; }
        if ($('device').value !== currentDevice().id) $('device').value = currentDevice().id;
    }
    /** Điện thoại mới mở qua QR: thêm vào danh sách thiết bị và ghi vào nhật ký */
    function setReports(list, silent) {
        const before = new Set(S.reportDevices.map((d) => d.id));
        S.reportDevices = list.map(fromReport);
        const fresh = S.reportDevices.filter((d) => !before.has(d.id));
        // Máy thật gửi thêm thông tin Cocos thấy (sau khi vào scene): ghi 1 lần vào nhật ký
        S.reportCcSeen = S.reportCcSeen || new Set();
        list.forEach((r) => {
            if (!r.cc || S.reportCcSeen.has(r.key)) return;
            S.reportCcSeen.add(r.key);
            if (!silent && S.session) onEvent(S.session, { type: 'info', msg: r.name + ' · Cocos thấy: ' + Object.keys(r.cc).map((k) => k + '=' + r.cc[k]).join(', '), t: Math.round(performance.now() - S.session.t0), touch: S.session.touches });
        });
        if (fresh.length) {
            renderDeviceSelect();
            if (!silent && S.session) fresh.forEach((d) => onEvent(S.session, { type: 'info', msg: 'Điện thoại mới kết nối: ' + d.name + ' (đã thêm vào danh sách thiết bị)', t: Math.round(performance.now() - S.session.t0), touch: S.session.touches }));
        }
    }
    setInterval(async () => {
        if (document.hidden || !S.data) return;
        try {
            const r = await fetch('api/changes', { cache: 'no-store' }).then((x) => x.json());
            if (r.changedAt && r.changedAt !== S.data.changedAt) {
                await load(false);
                const sm = $('summary');
                sm.classList.add('fresh');
                setTimeout(() => sm.classList.remove('fresh'), 2500);
            }
        } catch (e) { /* server tắt: lần sau thử lại */ }
    }, 3000);
    setInterval(async () => {
        if (PHONE_UI || document.hidden || !S.data || !S.data.lan || !S.data.lan.length) return;
        try { const r = await fetch('api/reports').then((x) => x.json()); setReports(r.reports || [], false); } catch (e) { /* bỏ qua */ }
    }, 4000);

    // ------------------------------------------------------------ điều khiển Cocos (giống toolbar preview của editor)
    function ccCall(action, value) {
        try { const p = S.frame && S.frame.contentWindow && S.frame.contentWindow.__ply; return p && p.ccCtl ? p.ccCtl(action, value) : null; } catch (e) { return null; }
    }
    function ccState() {
        try { const p = S.frame && S.frame.contentWindow && S.frame.contentWindow.__ply; return p && p.ccState ? p.ccState() : null; } catch (e) { return null; }
    }
    function renderCcControls() {
        const st = ccState();
        $('ccBox').hidden = !st;
        if (!st) return;
        $('btnStats').classList.toggle('on', st.stats);
        $('btnPause').classList.toggle('on', st.paused);
        $('btnPause').textContent = st.paused ? 'Chạy tiếp' : 'Tạm dừng';
        $('btnStep').disabled = !st.paused;
        if (st.frameRate && document.activeElement !== $('fps')) $('fps').value = String(st.frameRate >= 59 ? 60 : st.frameRate <= 31 ? 30 : st.frameRate);
    }
    $('btnStats').addEventListener('click', () => { const st = ccState(); ccCall('stats', !(st && st.stats)); renderCcControls(); });
    $('btnPause').addEventListener('click', () => { const st = ccState(); ccCall('pause', !(st && st.paused)); renderCcControls(); });
    $('btnStep').addEventListener('click', () => { ccCall('step'); renderCcControls(); });
    $('fps').addEventListener('change', () => { ccCall('frameRate', Number($('fps').value)); renderCcControls(); });
    setInterval(() => { if (S.session && !document.hidden) renderCcControls(); }, 1000);

    // ------------------------------------------------------------ tab Biến (PlyVars: assets/7.Scripts/Tool/PlyVars.ts)
    const V = { sig: '', vars: {}, timer: null, tab: LS.get('rtab', 'check'), collapsed: LS.get('varsCollapsed', {}), fields: {} };
    // Trên điện thoại: bảng Biến vẽ từ danh sách biến lần chạy scene gần nhất (server nhớ), không cần đang chạy scene
    const isScene = () => (PHONE_UI ? !!S.phoneSchema : !!(S.session && S.session.item.kind === 'cocos'));

    function showTab(t, remember) {
        if (t === 'vars' && !isScene()) t = 'check';
        if (remember) { V.tab = t; LS.set('rtab', t); }
        $('tabVars').hidden = t !== 'vars';
        $('tabCheck').hidden = t !== 'check';
        $('tabBtnVars').classList.toggle('on', t === 'vars');
        $('tabBtnCheck').classList.toggle('on', t === 'check');
    }
    function updateTabs() {
        $('tabBtnVars').hidden = !isScene();
        showTab(V.tab, false);
        renderVars();
    }
    $('tabBtnVars').addEventListener('click', () => showTab('vars', true));
    $('tabBtnCheck').addEventListener('click', () => showTab('check', true));
    updateTabs();

    const sameVal = (a, b) => JSON.stringify(a) === JSON.stringify(b);
    const shownVal = (f) => (Object.prototype.hasOwnProperty.call(V.vars, f.id) ? V.vars[f.id] : f.default);

    function emptyVarsHtml(reason) {
        return '<div class="empty-vars"><p>' + esc(reason) + '</p><p>Đánh dấu biến bằng <code>@plyVar(title, order, section)</code> đặt ngay trên <code>@property</code>, giống LunaPlaygroundField:</p><pre>' + esc(
            "import { plyVar } from '../Tool/PlyVars';\n\n" +
            "@plyVar('Timer', 2, 'GameSetting')\n" +
            "@property({ type: CCInteger, range: [10, 120, 5], slide: true })\n" +
            'levelTime = 60;\n\n' +
            "@plyVar('BMG', 1, 'SoundSetting')\n" +
            '@property\n' +
            'music_on = true;') + '</pre><p>Biến chỉ chỉnh được khi chạy preview; bản build dùng giá trị lưu trong scene.</p></div>';
    }

    function fieldInput(f) {
        const v = shownVal(f);
        const id = esc(f.id);
        switch (f.type) {
            case 'bool':
                return '<label class="tgl"><input type="checkbox" role="switch" data-k="bool"' + (v ? ' checked' : '') + '><span class="tgl-track"></span><span class="tgl-txt">' + (v ? 'On' : 'Off') + '</span></label>';
            case 'enum':
                return '<select data-k="enum">' + (f.enumList || []).map((e) => '<option value="' + esc(e.value) + '"' + (Number(e.value) === Number(v) ? ' selected' : '') + '>' + esc(e.name) + '</option>').join('') + '</select>';
            case 'int': case 'float': {
                const step = f.step != null ? f.step : (f.type === 'int' ? 1 : 'any');
                const attrs = (f.min != null ? ' min="' + f.min + '"' : '') + (f.max != null ? ' max="' + f.max + '"' : '') + ' step="' + step + '"';
                const num = '<input type="number" data-k="' + f.type + '"' + attrs + ' value="' + esc(v) + '">';
                if (f.slide && f.min != null && f.max != null) return '<div class="vrow"><input type="range" data-k="' + f.type + '-range"' + attrs + ' value="' + esc(v) + '">' + num + '</div>';
                return num;
            }
            case 'string':
                return f.multiline ? '<textarea data-k="string" rows="2">' + esc(v) + '</textarea>' : '<input type="text" data-k="string" value="' + esc(v) + '">';
            case 'color': {
                const hex = String(v || '#FFFFFFFF');
                return '<div class="vrow"><input type="color" data-k="color" value="' + esc(hex.slice(0, 7).toLowerCase()) + '"><span class="muted">' + esc(hex) + '</span></div>';
            }
            case 'vec2': case 'vec3': case 'vec4': {
                const axes = f.type === 'vec2' ? ['x', 'y'] : f.type === 'vec3' ? ['x', 'y', 'z'] : ['x', 'y', 'z', 'w'];
                return '<div class="vvec" data-k="vec">' + axes.map((a) => '<label>' + a + '<input type="number" step="any" data-axis="' + a + '" value="' + esc(v && v[a] != null ? v[a] : 0) + '"></label>').join('') + '</div>';
            }
            default:
                return '<div class="hint">Kiểu này chưa chỉnh được trên bảng (chỉ hỗ trợ số, bool, enum, chữ, màu, Vec2/3/4).</div>';
        }
    }

    function fieldHtml(f) {
        const changed = Object.prototype.hasOwnProperty.call(V.vars, f.id) && !sameVal(V.vars[f.id], f.default);
        return '<div class="vfield' + (f.type === 'unsupported' ? ' unsupported' : '') + '" data-id="' + esc(f.id) + '">' +
            '<div class="vl"><span>' + esc(f.title) + '</span>' + (f.live ? '<span class="live" title="Đổi ngay, không chạy lại scene">live</span>' : '') +
            '<span class="dot" ' + (changed ? '' : 'hidden') + ' title="Khác giá trị trong scene"></span>' +
            '<button type="button" class="vrst" ' + (changed ? '' : 'hidden') + ' title="Về giá trị trong scene">↺</button>' +
            '<span class="vk" title="' + esc(f.cls + '.' + f.key + (f.instances ? ' · ' + f.instances + ' instance' : ' · chưa có instance trong scene')) + '">' + esc(f.cls + '.' + f.key) + '</span></div>' +
            '<div class="vin">' + fieldInput(f) + '</div>' + (f.hint ? '<div class="hint">' + esc(f.hint) + '</div>' : '') + '</div>';
    }

    function renderVars() {
        const s = PHONE_UI ? { vars: S.phoneSchema } : S.session;
        if (!isScene()) return;
        const box = $('vars');
        if (s.varsMissing) { V.sig = ''; box.innerHTML = emptyVarsHtml('Dự án chưa có assets/7.Scripts/Tool/PlyVars.ts (copy từ base).'); return; }
        if (!s.vars) { if (!V.sig) box.innerHTML = '<div class="empty-vars"><p>Đang chờ scene chạy…</p></div>'; return; }
        const fields = s.vars.fields || [];
        V.fields = {};
        fields.forEach((f) => { V.fields[f.id] = f; });
        updateVarsBadge();
        if (!fields.length) { V.sig = ''; box.innerHTML = emptyVarsHtml('Scene chưa có biến nào được đánh dấu.'); return; }
        const sig = fields.map((f) => f.id + ':' + f.type + ':' + f.section).join('|');
        if (sig === V.sig) { refreshVarValues(); return; }
        V.sig = sig;
        const secs = new Map();
        fields.forEach((f) => {
            if (!secs.has(f.section)) secs.set(f.section, { name: f.section, order: f.sectionOrder || 0, fields: [] });
            secs.get(f.section).fields.push(f);
        });
        const list = Array.from(secs.values()).sort((a, b) => a.order - b.order || a.name.localeCompare(b.name));
        box.innerHTML = list.map((sec) => {
            sec.fields.sort((a, b) => a.order - b.order || a.title.localeCompare(b.title));
            return '<details class="vsec" data-sec="' + esc(sec.name) + '"' + (V.collapsed[sec.name] ? '' : ' open') + '><summary>' + esc(sec.name) + '<span class="cnt">' + sec.fields.length + '</span></summary>' +
                sec.fields.map(fieldHtml).join('') + '</details>';
        }).join('');
        updateVarsMsg();
    }

    /** Scene chạy lại với cùng danh sách biến: chỉ cập nhật giá trị và dấu đã đổi, giữ nguyên ô đang nhập */
    function refreshVarValues() {
        $('vars').querySelectorAll('.vfield').forEach((el) => {
            const f = V.fields[el.dataset.id];
            if (!f) return;
            markChanged(el, f);
            const vin = el.querySelector('.vin');
            // Ô đang gõ thì để yên; công tắc bool đổi tại chỗ nên đang focus cũng được
            if (vin && (f.type === 'bool' || !vin.contains(document.activeElement))) syncInput(el, f, false);
        });
        updateVarsMsg();
    }
    /**
     * Đưa ô chỉnh về giá trị đang hiện. Công tắc bool chỉ đổi trạng thái tại chỗ để nút trượt sang trái/phải
     * (vẽ lại thì nút nhảy thẳng tới vị trí mới). force: vẽ lại kể cả khi HTML không đổi (ô đã bị gõ khác đi).
     */
    function syncInput(el, f, force) {
        const vin = el.querySelector('.vin');
        if (!vin) return;
        const cb = f.type === 'bool' && vin.querySelector('input[type="checkbox"]');
        if (cb) {
            const v = !!shownVal(f);
            cb.checked = v;
            const txt = vin.querySelector('.tgl-txt');
            if (txt) txt.textContent = v ? 'On' : 'Off';
            return;
        }
        const html = fieldInput(f);
        if (force || vin.dataset.html !== html) { vin.innerHTML = html; vin.dataset.html = html; }
    }
    function markChanged(el, f) {
        const changed = Object.prototype.hasOwnProperty.call(V.vars, f.id) && !sameVal(V.vars[f.id], f.default);
        el.querySelector('.dot').hidden = !changed;
        el.querySelector('.vrst').hidden = !changed;
    }
    function updateVarsBadge() {
        const ids = Object.keys(V.fields || {});
        $('varsCnt').textContent = ids.length;
        $('varsCnt').hidden = !ids.length;
        $('varsChg').hidden = !ids.some((id) => Object.prototype.hasOwnProperty.call(V.vars, id) && !sameVal(V.vars[id], V.fields[id].default));
    }
    function updateVarsMsg(extra) {
        updateVarsBadge();
        const n = Object.keys(V.vars).filter((id) => V.fields[id] && !sameVal(V.vars[id], V.fields[id].default)).length;
        $('varsMsg').textContent = extra || (n ? n + ' biến khác giá trị trong scene' : 'Đang dùng giá trị trong scene');
    }

    /** Đổi một biến: lưu ở server (điện thoại qua QR cũng nhận), biến live thì gán ngay, còn lại chạy lại scene sau 1 s */
    function setVar(f, value) {
        const isDefault = sameVal(value, f.default);
        if (isDefault) delete V.vars[f.id]; else V.vars[f.id] = value;
        const el = $('vars').querySelector('.vfield[data-id="' + CSS.escape(f.id) + '"]');
        if (el) markChanged(el, f);
        apiWrite('api/vars', { set: { [f.id]: isDefault ? null : value } }).then((r) => { if (r && r.error) updateVarsMsg('Không lưu được: ' + r.error); });
        if (f.live) {
            callFrame('varsSet', { [f.id]: isDefault ? null : value });
            updateVarsMsg();
        } else {
            scheduleRerun();
        }
    }
    function scheduleRerun() {
        clearTimeout(V.timer);
        if (PHONE_UI) { updateVarsMsg('Đã lưu. Bấm Chạy scene để chơi với giá trị mới'); return; }
        updateVarsMsg('Sẽ chạy lại scene…');
        V.timer = setTimeout(() => { V.timer = null; if (isScene()) reload(); }, 1000);
    }

    function readInput(f, el, target) {
        const k = target.dataset.k || '';
        if (k === 'enum') return Number(target.value);
        if (k.indexOf('int') === 0) { const n = parseInt(target.value, 10); return Number.isFinite(n) ? n : null; }
        if (k.indexOf('float') === 0) { const n = parseFloat(target.value); return Number.isFinite(n) ? n : null; }
        if (k === 'string') return target.value;
        if (k === 'color') {
            const def = String(f.default || '#FFFFFFFF');
            return (target.value + (def.length === 9 ? def.slice(7) : 'FF')).toUpperCase();
        }
        if (target.dataset.axis) {
            const o = {};
            el.querySelectorAll('[data-axis]').forEach((i) => { o[i.dataset.axis] = parseFloat(i.value) || 0; });
            return o;
        }
        return null;
    }
    $('vars').addEventListener('input', (e) => {
        const el = e.target.closest('.vfield');
        if (!el) return;
        const f = V.fields[el.dataset.id];
        if (!f) return;
        const t = e.target;
        // Thanh trượt và ô số đi cặp: kéo cái này thì cập nhật cái kia
        // Công tắc bool: đổi ngay, kèm chữ On/Off
        if (t.type === 'checkbox') {
            const txt = el.querySelector('.tgl-txt');
            if (txt) txt.textContent = t.checked ? 'On' : 'Off';
            setVar(f, t.checked);
            return;
        }
        if (t.type === 'range') { const num = el.querySelector('input[type="number"]'); if (num) num.value = t.value; }
        if (t.type === 'number' && el.querySelector('input[type="range"]')) el.querySelector('input[type="range"]').value = t.value;
        if (t.type === 'color') { const sp = el.querySelector('.vrow .muted'); if (sp) sp.textContent = readInput(f, el, t); }
        // Chữ không live: đợi rời ô (change) mới chạy lại, để gõ không bị ngắt
        if (f.type === 'string' && !f.live) return;
        const v = readInput(f, el, t);
        if (v !== null) setVar(f, v);
    });
    $('vars').addEventListener('change', (e) => {
        const el = e.target.closest('.vfield');
        if (!el) return;
        const f = V.fields[el.dataset.id];
        if (!f) return;
        if (f.type === 'string' && !f.live) setVar(f, e.target.value);
    });
    $('vars').addEventListener('click', (e) => {
        const el = e.target.closest('.vfield');
        if (!el) return;
        const f = V.fields[el.dataset.id];
        if (!f) return;
        if (e.target.closest('.vrst')) {
            delete V.vars[f.id];
            syncInput(el, f, true);
            setVar(f, f.default);
        }
    });
    $('vars').addEventListener('toggle', (e) => {
        const d = e.target;
        if (!d.classList || !d.classList.contains('vsec')) return;
        V.collapsed[d.dataset.sec] = !d.open;
        LS.set('varsCollapsed', V.collapsed);
    }, true);
    $('btnVarsReset').addEventListener('click', async () => {
        clearTimeout(V.timer);
        V.vars = {};
        await apiWrite('api/vars', { reset: true }).catch(() => null);
        V.sig = '';
        updateVarsMsg();
        if (PHONE_UI) renderVars();
        else if (isScene()) reload();
    });
    $('btnVarsRun').addEventListener('click', () => {
        clearTimeout(V.timer);
        if (PHONE_UI) { const it = findItem('__cocos'); if (it) location.href = deviceUrl(it); return; }
        if (isScene()) reload();
    });
    // Điện thoại: chuyển bảng Biến vào danh sách, nút Chạy lại thành Chạy scene
    if (PHONE_UI) {
        $('phoneVars').appendChild($('tabVars'));
        $('tabVars').hidden = false;
        $('btnVarsRun').textContent = 'Chạy scene';
        $('phoneVars').open = !!LS.get('phoneVarsOpen', true);
        $('phoneVars').addEventListener('toggle', () => LS.set('phoneVarsOpen', $('phoneVars').open));
    }
    function showPhoneVars() {
        if (!PHONE_UI) return;
        const n = S.phoneSchema ? S.phoneSchema.fields.length : 0;
        $('phoneVars').hidden = !n;
        $('pvInfo').textContent = n ? '· ' + n + ' biến' : '';
        V.sig = '';
        renderVars();
    }

    async function loadVars() {
        try {
            const r = await fetch('api/vars').then((x) => x.json());
            V.vars = (r && r.vars) || {};
            S.phoneSchema = r && r.schema && Array.isArray(r.schema.fields) ? r.schema : null;
        } catch (e) { V.vars = {}; }
        showPhoneVars();
    }

    // ------------------------------------------------------------ thanh công cụ
    function fillToolbar() {
        renderDeviceSelect();
        $('device').value = currentDevice().id;
        $('mode').value = S.mode;
        $('dpr').value = String(S.dpr);
        $('zoom').value = S.zoom;
        $('notchToggle').checked = S.notch;
        $('expTouch').value = S.expTouch;
        $('logFilter').value = S.logFilter;
        $('sort').value = S.sort;
        $('btnRotate').classList.toggle('on', S.landscape);
        $('dpr').disabled = S.mode !== 'phone';
        syncMode();
    }
    $('device').addEventListener('change', () => { S.device = $('device').value; LS.set('device', S.device); reload(); });
    $('mode').addEventListener('change', () => { S.mode = $('mode').value; LS.set('mode', S.mode); $('dpr').disabled = S.mode !== 'phone'; syncMode(); reload(); });
    $('dpr').addEventListener('change', () => { S.dpr = $('dpr').value === 'auto' ? 'auto' : (parseFloat($('dpr').value) || 2); LS.set('dpr', S.dpr); reload(); renderInfo(); });
    $('zoom').addEventListener('change', () => { S.zoom = $('zoom').value; LS.set('zoom', S.zoom); layoutPhone(); });
    $('notchToggle').addEventListener('change', () => { S.notch = $('notchToggle').checked; LS.set('notch', S.notch); layoutPhone(); });
    $('expTouch').addEventListener('input', () => { S.expTouch = $('expTouch').value; LS.set('expTouch', S.expTouch); renderChecks(); });
    $('logFilter').addEventListener('change', () => { S.logFilter = $('logFilter').value; LS.set('logFilter', S.logFilter); renderLog(); });
    $('sort').addEventListener('change', () => { S.sort = $('sort').value; LS.set('sort', S.sort); renderList(); });
    $('search').addEventListener('input', renderList);
    $('filterReview').addEventListener('change', () => {
        document.querySelectorAll('#rvChips button').forEach((b) => b.classList.toggle('on', b.dataset.v === $('filterReview').value));
        renderList();
    });
    $('rvChips').addEventListener('click', (e) => {
        const b = e.target.closest('button');
        if (!b) return;
        $('filterReview').value = b.dataset.v;
        $('filterReview').dispatchEvent(new Event('change'));
    });
    $('btnRescan').addEventListener('click', () => load(true));
    $('btnReport').addEventListener('click', openReport);

    // ------------------------------------------------------------ chụp màn hình game
    function fileStem() {
        const s = S.session;
        if (!s) return 'ply';
        const g = groupOf(s.item.id), d = new Date();
        const pad = (n) => String(n).padStart(2, '0');
        const dev = S.mode === 'desktop' ? 'desktop' : currentDevice().name;
        return [g && !g.virtual ? g.name : 'scene', s.item.channel || '', dev, d.getFullYear() + pad(d.getMonth() + 1) + pad(d.getDate()) + '-' + pad(d.getHours()) + pad(d.getMinutes()) + pad(d.getSeconds())]
            .filter(Boolean).join('_').replace(/[^\w.-]+/g, '-');
    }
    const note = (type, msg) => { if (S.session) onEvent(S.session, { type, msg, t: Math.round(performance.now() - S.session.t0), touch: S.session.touches }); };
    $('btnShot').addEventListener('click', async () => {
        let P = null;
        try { P = S.frame && S.frame.contentWindow && S.frame.contentWindow.__ply; } catch (e) { P = null; }
        if (!P || !P.capture) { note('console-warn', 'Không chụp được: game chưa sẵn sàng'); return; }
        const r = await P.capture();
        if (r.error) { note('console-warn', 'Không chụp được: ' + r.error); return; }
        const name = fileStem() + '.png';
        const a = document.createElement('a');
        a.href = r.url;
        a.download = name;
        document.body.appendChild(a);
        a.click();
        a.remove();
        // Ảnh gần như đen: engine không giữ khung hình WebGL, chụp lại lúc game đang chạy
        const img = new Image();
        img.onload = () => {
            let dark = false;
            try {
                const c = document.createElement('canvas'); c.width = 24; c.height = 24;
                const x = c.getContext('2d'); x.drawImage(img, 0, 0, 24, 24);
                const px = x.getImageData(0, 0, 24, 24).data;
                let lit = 0;
                for (let i = 0; i < px.length; i += 4) if (px[i + 3] > 10 && px[i] + px[i + 1] + px[i + 2] > 30) lit++;
                dark = lit < 6;
            } catch (e) { /* bỏ qua */ }
            note(dark ? 'console-warn' : 'info', 'Đã chụp ' + r.w + '×' + r.h + ' → ' + name + (dark ? ' (ảnh gần như đen: engine không giữ khung hình, thử lúc game đang chạy)' : ''));
        };
        img.src = r.url;
    });

    /** Báo cáo các bản: mở trang HTML ở tab mới (in / gửi được), trong đó có link tải CSV (mở được bằng Excel) */
    function reportRows() {
        const rows = [];
        (S.data ? S.data.groups : []).filter((g) => !g.virtual).forEach((g) => {
            const rv = S.review[g.key] || {};
            g.items.forEach((it) => {
                const sc = sizeClass(it), res = S.results[it.id];
                rows.push({
                    group: g.name, dir: g.dir || '', channel: it.channel || '(không rõ)', file: it.file, kind: it.kind,
                    size: it.size, limit: it.limit, sizeState: sc === 'over' ? 'Vượt' : sc === 'near' ? 'Sát' : 'Đạt',
                    review: RV_TEXT[rv.status || 'none'], note: rv.note || '', at: rv.at ? new Date(rv.at).toLocaleString('vi-VN') : '',
                    check: res ? res.head : 'Chưa mở', problems: res ? res.problems.join(' | ') : '',
                });
            });
        });
        return rows;
    }
    function openReport() {
        const rows = reportRows();
        const cols = [['group', 'Bản'], ['channel', 'Kênh'], ['file', 'File'], ['size', 'Dung lượng (MB)'], ['limit', 'Giới hạn (MB)'], ['sizeState', 'Dung lượng'],
            ['review', 'Duyệt'], ['note', 'Ghi chú'], ['at', 'Lúc duyệt'], ['check', 'Máy chấm'], ['problems', 'Vấn đề']];
        const val = (r, k) => (k === 'size' || k === 'limit' ? (r[k] ? (r[k] / 1e6).toFixed(2) : '') : r[k]);
        const csvCell = (v) => { const t = String(v == null ? '' : v); return /[",;\n\r]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t; };
        const csv = String.fromCharCode(0xFEFF) + [cols.map((c) => c[1])].concat(rows.map((r) => cols.map((c) => val(r, c[0])))).map((l) => l.map(csvCell).join(',')).join(String.fromCharCode(13, 10));
        const count = (k, v) => rows.filter((r) => r[k] === v).length;
        const root = (S.data && S.data.root) || '';
        const name = 'ply-report-' + (root.split(/[\\/]/).filter(Boolean).pop() || 'playable') + '.csv';
        const cls = { 'Vượt': 'fail', 'Sát': 'warn', 'Đạt': 'ok', 'Cần sửa': 'warn', 'Loại': 'fail', 'LỖI': 'fail', 'CẦN XEM': 'warn', 'ĐẠT': 'ok' };
        const html = '<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>Báo cáo Ply Preview</title><style>' +
            'body{font:13px/1.45 "Segoe UI",system-ui,sans-serif;margin:24px;color:#111}h1{font-size:18px;margin:0 0 4px}p{margin:0 0 12px;color:#555}' +
            'table{border-collapse:collapse;width:100%}th,td{border:1px solid #ddd;padding:5px 7px;text-align:left;vertical-align:top}th{background:#f3f4f6;font-weight:600}' +
            'td.n{text-align:right;font-variant-numeric:tabular-nums}.ok{color:#15803d;font-weight:600}.warn{color:#a15c07;font-weight:600}.fail{color:#b91c1c;font-weight:600}' +
            'a.btn{display:inline-block;margin:0 0 14px;padding:6px 12px;border:1px solid #2563eb;border-radius:6px;color:#2563eb;text-decoration:none}@media print{a.btn{display:none}}</style></head><body>' +
            '<h1>Báo cáo Ply Preview</h1><p>' + esc(root) + ' · ' + new Date().toLocaleString('vi-VN') + ' · ' + rows.length + ' file · duyệt: ' + count('review', 'Đạt') + ' đạt, ' +
            count('review', 'Cần sửa') + ' cần sửa, ' + count('review', 'Loại') + ' loại, ' + count('review', 'Chưa duyệt') + ' chưa duyệt · dung lượng vượt: ' + count('sizeState', 'Vượt') +
            '. Cột "Máy chấm" chỉ có với bản đã mở trong phiên này.</p>' +
            '<a class="btn" download="' + esc(name) + '" href="data:text/csv;charset=utf-8,' + encodeURIComponent(csv) + '">Tải CSV</a>' +
            '<table><thead><tr>' + cols.map((c) => '<th>' + esc(c[1]) + '</th>').join('') + '</tr></thead><tbody>' +
            rows.map((r) => '<tr>' + cols.map((c) => { const v = val(r, c[0]); return '<td class="' + (c[0] === 'size' || c[0] === 'limit' ? 'n' : cls[v] || '') + '">' + esc(v) + '</td>'; }).join('') + '</tr>').join('') +
            '</tbody></table></body></html>';
        const url = URL.createObjectURL(new Blob([html], { type: 'text/html;charset=utf-8' }));
        const w = window.open(url, '_blank');
        if (!w) location.href = url;
        setTimeout(() => URL.revokeObjectURL(url), 60000);
    }

    function rotate() {
        S.landscape = !S.landscape;
        LS.set('landscape', S.landscape);
        $('btnRotate').classList.toggle('on', S.landscape);
        layoutPhone();
        callFrame('setOrientation', S.landscape);
        renderInfo();
        setTimeout(renderInfo, 500);
    }
    function toggleMute() {
        S.muted = !S.muted;
        $('btnMute').classList.toggle('on', S.muted);
        $('btnMute').textContent = S.muted ? 'Bật tiếng' : 'Tắt tiếng';
        callFrame('setMuted', S.muted);
    }
    function toggleHide() {
        if (!S.session) return;
        S.hidden = !S.hidden;
        $('btnHide').classList.toggle('on', S.hidden);
        $('btnHide').textContent = S.hidden ? 'Hiện app' : 'Ẩn app';
        if (S.frame) S.frame.style.visibility = S.hidden ? 'hidden' : '';
        callFrame('setVisible', !S.hidden);
    }
    $('btnRotate').addEventListener('click', rotate);
    $('btnReload').addEventListener('click', reload);
    $('btnMute').addEventListener('click', toggleMute);
    $('btnHide').addEventListener('click', toggleHide);
    $('btnTab').addEventListener('click', () => { const it = findItem(S.itemId); if (it) window.open(deviceUrl(it), '_blank'); });

    // ------------------------------------------------------------ QR mở trên điện thoại
    function renderQr() {
        const lan = (S.data && S.data.lan) || [];
        const it = findItem(S.itemId);
        if (!lan.length) {
            $('qrIpRow').hidden = true;
            $('qrHint').textContent = S.data && S.data.mode === 'standalone'
                ? 'Server đang chỉ mở cho máy này. Chạy lại với --lan (hoặc mở Ply Preview trong Cocos Creator) để điện thoại vào được.'
                : 'Không tìm thấy địa chỉ mạng LAN của máy này. Kiểm tra kết nối Wi-Fi/mạng.';
            $('qrGrid').innerHTML = '';
            return;
        }
        $('qrIpRow').hidden = lan.length < 2;
        $('qrHint').textContent = 'Điện thoại và máy này phải cùng mạng Wi-Fi. Quét bằng camera: ' +
            (S.data.cocos ? 'điện thoại chạy luôn scene đang mở; bấm ‹ ở góc trái trên để về danh sách chọn bản khác.' : 'chạm bản / kênh muốn chơi trong danh sách.') + (lan.length > 1 ? ' Máy có nhiều địa chỉ: chọn địa chỉ cùng mạng với điện thoại.' : '');
        const sel = $('qrIp');
        if (!lan.includes(sel.value)) sel.innerHTML = lan.map((u) => '<option value="' + esc(u) + '">' + esc(u.replace(/^https?:\/\//, '')) + '</option>').join('');
        const base = sel.value || lan[0];
        // Một mã duy nhất: trang tool. Điện thoại hiện danh sách để chạm chọn (kể cả "Chạy scene" khi mở trong Cocos);
        // máy tính khác mở link này thì vào thẳng bản đang xem (#id).
        const url = base + (it && it.kind !== 'cocos' ? '#' + it.id : '');
        $('qrGrid').innerHTML = '<figure><img alt="QR mở Ply Preview" src="qr.svg?text=' + encodeURIComponent(url) + '"><code>' + esc(url) + '</code>' +
            '<button type="button" data-copy="' + esc(url) + '" title="Copy link để gửi cho máy khác cùng mạng">Copy link</button></figure>';
    }
    $('btnQr').addEventListener('click', () => { $('qrModal').hidden = false; renderQr(); });
    $('qrIp').addEventListener('change', renderQr);
    $('qrGrid').addEventListener('click', (e) => { const b = e.target.closest('[data-copy]'); if (b) copyText(b.dataset.copy, b); });
    $('btnQrClose').addEventListener('click', () => { $('qrModal').hidden = true; });
    $('btnCopyLog').addEventListener('click', () => {
        const s = S.session;
        if (!s) return;
        const lines = s.events.filter(logVisible).map((d) => (d.t / 1000).toFixed(1) + 's\t#' + d.touch + '\t' + d.type + '\t' + logText(d));
        copyText((s.item.rel || 'Preview scene (Cocos)') + '\n' + lines.join('\n'), $('btnCopyLog'));
    });
    function copyText(text, btn) {
        const done = (ok) => { const old = btn.textContent; btn.textContent = ok ? 'Đã copy' : 'Không copy được'; setTimeout(() => { btn.textContent = old; }, 1400); };
        // Trang mở qua http://<IP LAN> không có navigator.clipboard: dùng textarea + execCommand ngay trong lúc click
        const legacy = () => {
            const ta = document.createElement('textarea');
            ta.value = text;
            ta.style.cssText = 'position:fixed;left:-9999px;top:0;opacity:0';
            document.body.appendChild(ta);
            ta.select();
            let ok = false;
            try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
            ta.remove();
            return ok;
        };
        if (navigator.clipboard && navigator.clipboard.writeText && window.isSecureContext) {
            navigator.clipboard.writeText(text).then(() => done(true), () => done(legacy()));
        } else {
            done(legacy());
        }
    }

    // Đóng / tải lại trang khi ghi chú còn đang chờ lưu: gửi nốt (keepalive cho phép request chạy sau khi trang đóng)
    window.addEventListener('pagehide', () => {
        if (noteTimer) { clearTimeout(noteTimer); noteTimer = null; pendingSave = { key: reviewKey, status: formStatus(), note: $('rvNote').value.trim() }; }
        if (!pendingSave || !pendingSave.key) return;
        try {
            fetch('api/review', { method: 'POST', keepalive: true, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(pendingSave) });
        } catch (e) { /* bỏ qua */ }
    });

    // ------------------------------------------------------------ chọn thư mục tổng
    async function browseTo(p) {
        let r;
        p = String(p || '').trim().replace(/^["']+|["']+$/g, '');
        try { r = await fetch('api/browse?path=' + encodeURIComponent(p)).then((x) => x.json()); } catch (e) { r = { error: e.message }; }
        if (r.error) { $('browseInfo').textContent = r.error; S.browse = null; $('btnRootPick').disabled = true; return; }
        S.browse = r;
        $('rootInput').value = r.path || '';
        // Đường dẫn bấm được từng đoạn
        const sep = (r.path || '').indexOf('\\') >= 0 ? '\\' : '/';
        const parts = (r.path || '').split(/[\\/]/).filter(Boolean);
        let acc = (r.path || '').startsWith('/') ? '/' : '';
        $('browsePath').innerHTML = '<button type="button" data-path="">Ổ đĩa</button>' + parts.map((seg) => {
            acc = acc ? (acc.endsWith(sep) ? acc + seg : acc + sep + seg) : (/^[A-Za-z]:$/.test(seg) ? seg + sep : seg);
            return '<i>›</i><button type="button" data-path="' + esc(acc) + '">' + esc(seg) + '</button>';
        }).join('');
        // Gợi ý nhanh: build/playable của project + các thư mục đã chọn gần đây
        const recent = LS.get('recentRoots', []).filter((x) => typeof x === 'string');
        const quick = (r.suggest || []).map((x) => [x.label, x.path]).concat(recent.filter((x) => !(r.suggest || []).some((s) => s.path === x)).map((x) => [x.split(/[\\/]/).filter(Boolean).pop() || x, x]));
        $('rootQuick').innerHTML = quick.map((q) => '<button type="button" data-path="' + esc(q[1]) + '" title="' + esc(q[1]) + '" class="' + (q[1] === r.path ? 'cur' : '') + '">' + esc(q[0]) + '</button>').join('');
        const up = r.parent !== null && r.parent !== undefined ? '<div class="brow"><button type="button" class="go" data-path="' + esc(r.parent) + '">⬆ <span>Lên thư mục cha</span></button></div>' : '';
        $('browseList').innerHTML = up + r.dirs.map((d) => '<div class="brow' + (d.count ? ' has' : '') + (d.system ? ' sys' : '') + '">' +
            '<button type="button" class="go" data-path="' + esc(d.path) + '">📁 <span>' + esc(d.name) + '</span>' + (d.count ? '<b class="cnt">' + (d.count >= 99 ? '99+' : d.count) + ' bản</b>' : '') + '</button>' +
            '<button type="button" class="pick" data-pick="' + esc(d.path) + '" title="Chọn thư mục này làm thư mục tổng">Chọn</button></div>').join('');
        $('browseInfo').textContent = r.playableFiles ? r.playableFiles + ' bản ngay trong thư mục này' : '';
        $('btnRootPick').disabled = !r.path;
    }
    /** Đặt thư mục tổng và nạp lại danh sách */
    async function pickRoot(p) {
        if (!p) return;
        const r = await apiWrite('api/root', { path: p }).catch((e) => ({ error: e.message }));
        if (r.error) { $('browseInfo').textContent = r.error; return; }
        LS.set('recentRoots', [r.root || p].concat(LS.get('recentRoots', []).filter((x) => x !== (r.root || p))).slice(0, 5));
        $('rootModal').hidden = true;
        flushNote();
        S.itemId = null;
        S.session = null;
        if (S.frame) { S.frame.remove(); S.frame = null; }
        try { history.replaceState(null, '', location.pathname); } catch (e) { /* bỏ qua */ }
        showEmpty('Chọn một bản ở cột trái để xem.');
        renderNow(); renderAll(); renderLog(); renderReview();
        load(false);
    }
    $('btnRoot').addEventListener('click', () => {
        if (window.PlyHost && window.PlyHost.pickRoot) { window.PlyHost.pickRoot(); return; }
        $('rootModal').hidden = false;
        $('btnRootNative').hidden = !(S.data && S.data.canNativePick);
        browseTo(S.data ? S.data.root : '');
    });
    $('browseList').addEventListener('click', (e) => {
        const pk = e.target.closest('[data-pick]');
        if (pk) { pickRoot(pk.dataset.pick); return; }
        const b = e.target.closest('[data-path]');
        if (b) browseTo(b.dataset.path);
    });
    $('browsePath').addEventListener('click', (e) => { const b = e.target.closest('[data-path]'); if (b) browseTo(b.dataset.path); });
    $('rootQuick').addEventListener('click', (e) => { const b = e.target.closest('[data-path]'); if (b) browseTo(b.dataset.path); });
    $('btnRootNative').addEventListener('click', async () => {
        $('browseInfo').textContent = 'Đang mở hộp thoại của Windows (có thể nằm sau cửa sổ trình duyệt)…';
        const r = await apiWrite('api/pick-native', {}).catch((e) => ({ error: e.message }));
        if (r.error) { $('browseInfo').textContent = r.error; return; }
        if (r.canceled) { $('browseInfo').textContent = ''; return; }
        pickRoot(r.path);
    });
    $('btnRootGo').addEventListener('click', () => browseTo($('rootInput').value.trim()));
    $('rootInput').addEventListener('keydown', (e) => { if (e.key === 'Enter') browseTo($('rootInput').value.trim()); });
    $('btnRootCancel').addEventListener('click', () => { $('rootModal').hidden = true; });
    // Bấm ra nền ngoài thì đóng hộp thoại
    ['rootModal', 'qrModal'].forEach((id) => $(id).addEventListener('click', (e) => { if (e.target === $(id)) $(id).hidden = true; }));
    $('btnRootPick').addEventListener('click', async () => {
        const typed = $('rootInput').value.trim().replace(/^["']+|["']+$/g, '');
        // Ô nhập khác thư mục đang duyệt: dùng đường dẫn đã gõ
        const p = typed && (!S.browse || typed !== S.browse.path) ? typed : (S.browse && S.browse.path);
        pickRoot(p);
    });

    // ------------------------------------------------------------ phím tắt (cả trang này lẫn trong iframe game)
    function onKey(e) {
        // F5 không bị chặn: trình duyệt tải lại trang (quét lại thư mục, chạy lại bản / scene đang mở từ đầu, biến về giá trị của scene)
        if (!$('qrModal').hidden) { if (e.key === 'Escape') $('qrModal').hidden = true; return; }
        if (!$('rootModal').hidden) { if (e.key === 'Escape') $('rootModal').hidden = true; return; }
        if (e.ctrlKey || e.metaKey || e.altKey || (e.target && e.target.closest && e.target.closest('input, textarea, select'))) return;
        const k = e.key.toLowerCase();
        // Phím bấm thay nút: chỉ có tác dụng khi nút đó đang hiện và bấm được
        const press = (id) => { const b = $(id); if (!b || b.disabled || b.offsetParent === null) return false; b.click(); return true; };
        if (e.key === ' ' || e.code === 'Space') {
            // Space = Tạm dừng / chạy tiếp (game Cocos). Nút đang giữ focus thì bỏ focus để Space không bấm luôn nút đó.
            if ($('btnPause').offsetParent === null) return;
            e.preventDefault();
            if (e.repeat) return;
            const t = e.target;
            if (t && t.closest && t.closest('button, summary, a, label')) { try { (t.closest('button, summary, a, label')).blur(); } catch (er) { /* bỏ qua */ } }
            press('btnPause');
            return;
        }
        // Giữ phím: chỉ lặp cho đổi bản (↑ ↓) và chạy từng frame (N); các phím bật / tắt không lặp
        if (e.repeat && !['n', 'arrowdown', 'arrowup'].includes(k)) return;
        if (e.key === 'ArrowDown') { e.preventDefault(); step(1); }
        else if (e.key === 'ArrowUp') { e.preventDefault(); step(-1); }
        else if (e.key === ']') chStep(1);
        else if (e.key === '[') chStep(-1);
        else if (k === 'r') reload();
        else if (k === 'm') toggleMute();
        else if (k === 'h') toggleHide();
        else if (k === 'o') rotate();
        else if (k === 'n') press('btnStep');
        else if (k === 'f') press('btnStats');
        else if (k === 's') press('btnShot');
        else if (k === 'd') press(S.mode === 'desktop' ? 'modePhone' : 'modeDesk');
        else if (k === 'l') press('btnLogMax');
        else if (k === 'q') press('btnQr');
        else if (k === 't') press('btnTab');
    }
    document.addEventListener('keydown', onKey);

    fillToolbar();
    renderReview();
    showEmpty();
    renderChecks();
    // Mở / tải lại trang thì quét lại thư mục, để thấy ngay bản vừa build
    load(true);
})();
