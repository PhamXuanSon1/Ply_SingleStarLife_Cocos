'use strict';
/*
 * Gắn Ply Preview vào server preview của Cocos Creator (contributions.server trong package.json).
 * Mọi URL nằm dưới /ply-preview, cùng cổng với preview (mặc định 7456), nên máy tính và điện thoại
 * cùng mạng LAN mở được bằng chính địa chỉ preview của Cocos + /ply-preview/: http://<IP máy>:7456/ply-preview/
 *
 * Định dạng mà server của Creator 3.8 đọc (builtin/server, hàm attach): module xuất các mảng
 *   get / post: [{ url: glob hoặc RegExp, handle(req, res, next) }], file: [{ url, path }], connection / disconnect.
 * Không dùng `exports.default`: server không đọc khoá đó.
 */

function handle(req, res, next) {
    let app;
    try {
        // require mỗi lần: sau khi reload extension (main.js xoá cache) sẽ dùng code mới
        app = require('./core/instance').getInstance();
    } catch (e) {
        res.statusCode = 500;
        res.end('Ply Preview lỗi khởi tạo: ' + (e && e.message));
        return;
    }
    Promise.resolve(app.handle(req, res, next)).catch((e) => {
        try { res.statusCode = 500; res.end('Ply Preview lỗi: ' + (e && e.message)); } catch (er) { /* bỏ qua */ }
    });
}

const routes = [
    { url: '/ply-preview', handle },
    { url: '/ply-preview/*', handle },
];

module.exports = { get: routes, post: routes };
