'use strict';
/*
 * Nút "Ply Preview" trên thanh công cụ chính của Cocos Creator, ở giữa, ngay cạnh cụm nút preview (▶): bấm là mở Ply Preview trên trình duyệt,
 * tức chạy luôn scene đang mở trong khung điện thoại.
 *
 * Dùng điểm mở rộng contributions.toolbar (package.json), cùng cách với nút Build / nút mở thư mục dự án của Creator
 * (builtin/builder/static/toolbar.js). Điểm mở rộng này không có trong tài liệu chính thức: nếu một bản Creator không còn
 * hỗ trợ thì nút không hiện, Tools → Ply Preview vẫn dùng bình thường.
 */
exports.style = `
:host {
    display: flex;
    margin-left: 8px;
}
.open-ply {
    height: 24px;
    padding: 0 6px;
    border-color: var(--color-default-border);
    border-radius: calc(var(--size-normal-radius) * 2px);
}
.open-ply:hover {
    background-color: var(--color-hover-fill-weaker);
    color: var(--color-normal-contrast);
}
.open-ply svg {
    width: 13px;
    height: 13px;
    margin-right: 4px;
    position: relative;
    top: 2px;
}
`;

exports.template = `
<div class="ply-operation">
    <ui-button class="open-ply transparent" tooltip="Ply Preview: chạy scene đang mở trong khung điện thoại (mở trên trình duyệt)">
        <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="2" width="12" height="20" rx="3" fill="none" stroke="currentColor" stroke-width="2"/><path d="M10.5 9v6l5-3z" fill="currentColor"/></svg>
        <ui-label value="Ply Preview"></ui-label>
    </ui-button>
</div>
`;

exports.$ = { open: '.open-ply', wrap: '.ply-operation' };

exports.ready = function () {
    // Bấm đúp trên thanh công cụ là phóng to cửa sổ: không để lan ra từ nút này
    this.$.wrap.addEventListener('dblclick', (e) => { e.stopPropagation(); });
    this.$.open.addEventListener('click', () => {
        Editor.Message.request('ply-preview', 'open-browser').catch((e) => console.warn('[ply-preview] không mở được: ' + (e && e.message)));
    });
};
