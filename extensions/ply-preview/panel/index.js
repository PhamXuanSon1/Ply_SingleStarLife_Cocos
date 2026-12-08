'use strict';
/* Panel Ply Preview trong Cocos: link + QR để mở trên máy tính / điện thoại, đổi thư mục tổng, preview scene đang mở. */

const template = `
<div class="pp">
  <div class="pp-head"><b>Ply Preview</b><span class="pp-mode" id="mode"></span></div>

  <div class="pp-sec">
    <div class="pp-row">
      <ui-button id="open" class="blue">Mở Ply Preview (chạy scene đang mở)</ui-button>
      <ui-button id="openGame">Chạy lại scene</ui-button>
    </div>
    <div class="pp-root">
      <span class="pp-muted">Thư mục tổng</span>
      <code id="root">…</code>
      <div class="pp-row">
        <ui-button id="pick">Đổi thư mục</ui-button>
        <ui-button id="rescan">Quét lại</ui-button>
        <span class="pp-muted" id="count"></span>
      </div>
    </div>
  </div>

  <div class="pp-sec">
    <div class="pp-title">Mở trên điện thoại (cùng Wi-Fi với máy này)</div>
    <div class="pp-row"><span class="pp-muted">Địa chỉ</span><select id="ip"></select></div>
    <div class="pp-qrs">
      <figure><img id="qrHome" alt="QR mở Ply Preview"><code id="urlHome"></code></figure>
    </div>
    <div class="pp-muted pp-small" id="lanNote"></div>
  </div>

  <div class="pp-muted pp-small">
    Cùng cổng với preview của Cocos, nên điện thoại vào được như khi quét QR preview.
    Mở tool là chạy luôn scene đang mở (PlayableSDK giả lập, bấm CTA hiện thông báo thay vì mở store), tự tải lại khi lưu scene.
    Điện thoại quét QR là chạy luôn scene đang mở; bấm ‹ ở góc trái trên để về danh sách chọn bản đã build (chạy với SDK network giả lập). Điện thoại tự báo kích thước màn hình về tool để thêm vào danh sách thiết bị.
  </div>
  <div class="pp-err" id="err"></div>
</div>`;

const style = `
.pp { padding: 10px 12px; display: flex; flex-direction: column; gap: 12px; font-size: 12px; }
.pp-head { display: flex; align-items: center; gap: 8px; font-size: 14px; }
.pp-mode { font-size: 11px; color: var(--color-normal-contrast-weakest, #888); }
.pp-sec { display: flex; flex-direction: column; gap: 8px; padding-bottom: 12px; border-bottom: 1px solid var(--color-normal-border, #333); }
.pp-row { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
.pp-root { display: flex; flex-direction: column; gap: 4px; }
.pp-root code, .pp-qrs code { word-break: break-all; font-size: 11px; }
.pp-title { font-weight: bold; }
.pp-muted { color: var(--color-normal-contrast-weakest, #888); }
.pp-small { font-size: 11px; line-height: 1.5; }
.pp-qrs { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; }
.pp-qrs figure { margin: 0; display: flex; flex-direction: column; gap: 4px; align-items: center; text-align: center; }
.pp-qrs img { width: 150px; height: 150px; background: #fff; border-radius: 6px; image-rendering: pixelated; }
.pp-err { color: #f66; white-space: pre-wrap; }
select { min-width: 160px; }
`;

module.exports = Editor.Panel.define({
    template,
    style,
    $: {
        mode: '#mode', open: '#open', openGame: '#openGame', root: '#root', pick: '#pick', rescan: '#rescan', count: '#count',
        ip: '#ip', qrHome: '#qrHome', urlHome: '#urlHome', lanNote: '#lanNote', err: '#err',
    },
    methods: {
        async refresh() {
            const $ = this.$;
            $.err.textContent = '';
            try {
                await Editor.Message.request('ply-preview', 'rescan');
                const st = await Editor.Message.request('ply-preview', 'state');
                this.info = st;
                $.mode.textContent = st.mode === 'cocos'
                    ? 'trên server preview Cocos, cổng ' + st.port
                    : 'server riêng cổng ' + st.port + ' (bản Creator này không nhận route vào server preview, nên không có Preview scene)';
                $.openGame.disabled = !st.canPreviewScene;
                $.root.textContent = st.root + (st.rootExists ? '' : '  (chưa có, build playable trước hoặc đổi thư mục)');
                $.count.textContent = st.groups + ' bản · ' + st.files + ' file' + (st.warnings ? ' · ' + st.warnings + ' cảnh báo' : '');
                this.lan = st.lan || [];
                const old = $.ip.value;
                $.ip.innerHTML = this.lan.map((u) => '<option value="' + u + '">' + u.replace(/^http:\/\//, '').replace(/\/ply-preview\/$/, '') + '</option>').join('');
                if (old && this.lan.includes(old)) $.ip.value = old;
                $.lanNote.textContent = this.lan.length
                    ? (this.lan.length > 1 ? 'Máy có nhiều địa chỉ mạng: chọn địa chỉ cùng mạng Wi-Fi với điện thoại. ' : '') + 'Lần đầu Windows có thể hỏi cho phép Cocos Creator qua tường lửa.'
                    : 'Không tìm thấy địa chỉ mạng LAN. Kiểm tra kết nối Wi-Fi/mạng của máy.';
                this.drawQr();
            } catch (e) {
                $.err.textContent = 'Không kết nối được Ply Preview: ' + (e && e.message);
            }
        },
        drawQr() {
            const $ = this.$;
            const base = $.ip.value || this.lan[0];
            if (!base || !this.info) { $.qrHome.removeAttribute('src'); $.urlHome.textContent = ''; return; }
            // Một mã duy nhất: trang tool. Trên điện thoại là danh sách để chạm chọn ("Chạy scene" hoặc bản đã build).
            // Ảnh QR lấy từ server của Ply Preview (thẻ img không cần CORS)
            $.qrHome.src = this.info.localBase + 'qr.svg?text=' + encodeURIComponent(base);
            $.urlHome.textContent = base;
        },
    },
    ready() {
        const $ = this.$;
        $.open.addEventListener('confirm', () => Editor.Message.request('ply-preview', 'open-browser', '', $.ip.value || this.lan[0] || ''));
        $.openGame.addEventListener('confirm', () => Editor.Message.request('preview', 'reload-terminal').catch(() => {}));
        $.pick.addEventListener('confirm', async () => { await Editor.Message.request('ply-preview', 'pick-root'); this.refresh(); });
        $.rescan.addEventListener('confirm', async () => { await Editor.Message.request('ply-preview', 'rescan'); this.refresh(); });
        $.ip.addEventListener('change', () => this.drawQr());
        this.refresh();
    },
    close() { },
});
