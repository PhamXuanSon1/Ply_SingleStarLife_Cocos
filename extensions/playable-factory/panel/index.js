'use strict';
/* Panel Playable Factory: chọn đầu vào, model, effort → Export Logic Game; hiện % tiến độ, log, kết quả kiểm tra. */

const MODELS = [
    { id: 'claude-opus-5-5', label: 'Opus 5.5' },
    { id: 'claude-fable-5-2', label: 'Fable 5.2' },
    { id: 'claude-sonnet-5-5', label: 'Sonnet 5.5' },
    { id: 'claude-haiku-5-5', label: 'Haiku 5.5' },
    { id: '__custom', label: 'Khác (nhập tên model)…' },
];
const EFFORTS = [
    { id: 'low', label: 'low' },
    { id: 'medium', label: 'medium' },
    { id: 'high', label: 'high' },
    { id: 'xhigh', label: 'xhigh' },
    { id: 'max', label: 'max' },
];
const STORE = 'playable-factory.form.v1';

const template = `
<div class="pf">
  <div class="pf-head"><b>Playable Factory</b><span class="pf-muted">video / APK / Unity / HTML → playable 1 level</span></div>

  <section>
    <div class="pf-title">1 · Đầu vào <span class="pf-muted">(ít nhất một; kéo thả file vào ô hoặc dán đường dẫn)</span></div>
    <label>Video gameplay</label>
    <div class="pf-row"><input id="video" placeholder="Dán đường dẫn .mp4 / .mov / .webm"><ui-button id="pickVideo">Chọn</ui-button></div>
    <label>APK / XAPK / AAB</label>
    <div class="pf-row"><input id="apk" placeholder="Dán đường dẫn .apk / .xapk / .apks / .aab"><ui-button id="pickApk">Chọn</ui-button></div>
    <label>Project Unity <span class="pf-muted">(dán đường dẫn thư mục: project Unity hoặc bản export AssetRipper, Claude tự nhận dạng)</span></label>
    <div class="pf-row"><input id="unity" placeholder="VD: D:\\Games\\MyGame hoặc D:\\Rip\\ExportedProject"><ui-button id="pickUnity">Chọn</ui-button></div>
    <label>Playable HTML mẫu <span class="pf-muted">(1 file .html hoặc .zip của một playable làm ví dụ)</span></label>
    <div class="pf-row"><input id="html" placeholder="Dán đường dẫn .html / .zip"><ui-button id="pickHtml">Chọn</ui-button></div>
    <div class="pf-hint" id="inHint"></div>
    <div class="pf-row"><ui-button id="assess">Đánh giá đầu vào</ui-button><span class="pf-muted pf-small">nguồn nào nhanh, hiệu quả nhất cho từng phần (không tốn hạn mức)</span></div>
    <div class="pf-md" id="assessOut"></div>
  </section>

  <section>
    <div class="pf-title">2 · Project mới</div>
    <div class="pf-grid">
      <label>Tên game</label><input id="name" placeholder="VD: CarParkingJam">
      <label>Thư mục</label><div class="pf-row"><input id="out"><ui-button id="pickOut">Chọn</ui-button></div>
    </div>
    <div class="pf-hint pf-muted">Tool copy base sang thư mục này rồi làm trên đó. Project base đang mở chỉ được đọc, không bị sửa hay xoá gì.</div>
    <div class="pf-hint" id="outHint"></div>
  </section>

  <section>
    <div class="pf-title">3 · AI</div>
    <div class="pf-grid">
      <label>Model</label>
      <div class="pf-row"><select id="model"></select><input id="modelCustom" placeholder="tên model, vd. claude-opus-5-5" class="pf-hidden"></div>
      <label>Effort</label><select id="effort"></select>
      <label>Vòng kiểm tra tối đa</label><input id="rounds" type="number" min="1" max="10" value="3">
    </div>
    <div class="pf-hint pf-muted">Chỉ dùng hạn mức của gói Claude (không tính tiền theo API). Tool dừng khi một cửa sổ hạn mức đạt 90% hoặc khi tài khoản bắt đầu dùng extra usage; lần gọi đang chạy có thể vượt một chút trước khi tool nhận được sự kiện.</div>
  </section>

  <section>
    <div class="pf-title">4 · Yêu cầu thêm <span class="pf-muted">(tuỳ chọn)</span></div>
    <textarea id="req" rows="3" placeholder="VD: nền dùng màu xanh như video giây 3; xe đi nhanh hơn 20%; giữ HUD đếm lượt…"></textarea>
    <div class="pf-row"><ui-button id="send">Gửi</ui-button><span class="pf-muted pf-small" id="reqHint">Trước khi Export: gửi kèm lần chạy. Đang chạy: AI đọc ở bước kế tiếp. Đã xong: AI sửa theo yêu cầu rồi chấm lại.</span></div>
    <div class="pf-reqs" id="reqList"></div>
  </section>

  <section class="pf-run">
    <div class="pf-row">
      <ui-button id="export" class="blue pf-big">Export Logic Game</ui-button>
      <ui-button id="stop">Dừng</ui-button>
    </div>
    <div class="pf-bar"><div class="pf-fill" id="fill"></div><span id="pct">0%</span></div>
    <div class="pf-phase" id="phase">Chưa chạy</div>
    <div class="pf-muted pf-small" id="msg"></div>
    <div class="pf-steps" id="steps"></div>
    <div class="pf-warn" id="warn"></div>
    <div class="pf-err" id="err"></div>
    <table class="pf-rounds" id="roundTable"></table>
    <div class="pf-row">
      <ui-button id="openOut">Mở thư mục</ui-button>
      <ui-button id="openReport">Xem báo cáo</ui-button>
      <ui-button id="openCocos">Mở project trong Cocos</ui-button>
    </div>
  </section>

  <section>
    <details id="logBox" open><summary>Log</summary><pre id="log"></pre></details>
    <details><summary>Môi trường</summary><div id="env" class="pf-env">Đang kiểm tra…</div></details>
  </section>
</div>`;

const style = `
.pf { padding: 10px 12px 20px; display: flex; flex-direction: column; gap: 12px; font-size: 12px; overflow-y: auto; height: 100%; box-sizing: border-box; }
.pf-head { display: flex; align-items: baseline; gap: 8px; font-size: 14px; }
section { display: flex; flex-direction: column; gap: 5px; padding-bottom: 12px; border-bottom: 1px solid var(--color-normal-border, #333); }
.pf-title { font-weight: bold; margin-bottom: 2px; }
.pf-row { display: flex; gap: 6px; align-items: center; }
.pf-row input, .pf-row select { flex: 1; min-width: 0; }
.pf-grid { display: grid; grid-template-columns: auto 1fr; gap: 6px 10px; align-items: center; }
input, select { background: var(--color-normal-fill, #1e1e1e); color: var(--color-normal-contrast, #ddd); border: 1px solid var(--color-normal-border, #444); border-radius: 3px; padding: 4px 6px; font-size: 12px; height: 24px; box-sizing: border-box; }
input.pf-drop { border-color: #4a9eff; }
input.pf-bad { border-color: #e55; }
.pf-hidden { display: none; }
.pf-muted { color: var(--color-normal-contrast-weakest, #888); font-weight: normal; }
.pf-small, .pf-hint { font-size: 11px; line-height: 1.5; }
.pf-big { min-width: 170px; font-weight: bold; }
.pf-bar { position: relative; height: 20px; background: var(--color-normal-fill-weaker, #2a2a2a); border-radius: 4px; overflow: hidden; margin-top: 6px; }
.pf-fill { position: absolute; left: 0; top: 0; bottom: 0; width: 0; background: linear-gradient(90deg, #2f7de1, #34b36b); transition: width .4s; }
.pf-bar span { position: absolute; inset: 0; text-align: center; line-height: 20px; font-weight: bold; color: #fff; text-shadow: 0 1px 2px #000; }
.pf-phase { font-weight: bold; }
.pf-steps { display: flex; flex-wrap: wrap; gap: 4px; }
.pf-steps span { padding: 1px 6px; border-radius: 8px; font-size: 10px; background: var(--color-normal-fill-weaker, #2a2a2a); color: #888; }
.pf-steps span.done { background: #1f5133; color: #9fe0b5; }
.pf-steps span.cur { background: #1d4a80; color: #cfe4ff; }
.pf-warn { color: #e6b450; white-space: pre-wrap; }
.pf-err { color: #f66; white-space: pre-wrap; }
.pf-rounds { border-collapse: collapse; font-size: 11px; }
.pf-rounds td, .pf-rounds th { border: 1px solid var(--color-normal-border, #444); padding: 2px 6px; text-align: center; }
.pf-rounds .ok { color: #5fd38d; font-weight: bold; }
pre#log { max-height: 320px; min-height: 120px; overflow: auto; white-space: pre-wrap; word-break: break-all; font-size: 11px; line-height: 1.45; background: var(--color-normal-fill, #1a1a1a); padding: 6px; border-radius: 4px; margin: 4px 0 0; }
.pf-env div { padding: 2px 0; }
textarea { background: var(--color-normal-fill, #1e1e1e); color: var(--color-normal-contrast, #ddd); border: 1px solid var(--color-normal-border, #444); border-radius: 3px; padding: 4px 6px; font-size: 12px; resize: vertical; font-family: inherit; }
.pf-md { font-size: 11px; line-height: 1.5; overflow-x: auto; }
.pf-md:empty { display: none; }
.pf-md table { border-collapse: collapse; margin: 4px 0; }
.pf-md td, .pf-md th { border: 1px solid var(--color-normal-border, #444); padding: 2px 5px; vertical-align: top; }
.pf-md ul { margin: 2px 0; padding-left: 16px; }
.pf-md p { margin: 3px 0; }
.pf-reqs div { font-size: 11px; padding: 2px 0; border-top: 1px dashed var(--color-normal-border, #333); white-space: pre-wrap; }
.pf-reqs .done { color: #5fd38d; }
.pf-reqs .pending { color: #e6b450; }
.pf-env .ok::before { content: '✔ '; color: #5fd38d; }
.pf-env .no::before { content: '✖ '; color: #e55; }
.pf-env .opt::before { content: '• '; color: #e6b450; }
summary { cursor: pointer; font-weight: bold; }
`;

function load() {
    try { return JSON.parse(localStorage.getItem(STORE) || '{}'); } catch (e) { return {}; }
}
function save(v) {
    try { localStorage.setItem(STORE, JSON.stringify(v)); } catch (e) { /* bỏ qua */ }
}
function clean(p) {
    return String(p || '').trim().replace(/^["']+|["']+$/g, '').trim();
}
function esc(t) { return String(t).replace(/&/g, '&amp;').replace(/</g, '&lt;'); }
/** Markdown tối giản (bảng, gạch đầu dòng, đậm, code) cho bảng đánh giá đầu vào. */
function md(text) {
    const inline = (t) => esc(t).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/`([^`]+)`/g, '<code>$1</code>');
    const out = [];
    let table = null, list = null;
    const flush = () => {
        if (table) { out.push('<table>' + table.map((r, i) => '<tr>' + r.map((c) => (i ? '<td>' : '<th>') + inline(c) + (i ? '</td>' : '</th>')).join('') + '</tr>').join('') + '</table>'); table = null; }
        if (list) { out.push('<ul>' + list.map((l) => '<li>' + inline(l) + '</li>').join('') + '</ul>'); list = null; }
    };
    for (const line of String(text || '').split('\n')) {
        if (/^\|/.test(line)) {
            if (/^\|[\s|:-]+\|?$/.test(line)) continue;
            if (list) flush();
            (table = table || []).push(line.replace(/^\||\|$/g, '').split('|').map((c) => c.trim()));
        } else if (/^\s*- /.test(line)) { if (table) flush(); (list = list || []).push(line.replace(/^\s*- /, '')); }
        else { flush(); if (line.trim()) out.push('<p>' + inline(line) + '</p>'); }
    }
    flush();
    return out.join('');
}
function joinPath(dir, name) {
    if (!dir) return '';
    const sep = dir.includes('\\') ? '\\' : '/';
    return dir.replace(/[\\/]+$/, '') + sep + name;
}

module.exports = Editor.Panel.define({
    template,
    style,
    $: {
        video: '#video', apk: '#apk', unity: '#unity', pickVideo: '#pickVideo', pickApk: '#pickApk', pickUnity: '#pickUnity', inHint: '#inHint',
        html: '#html', pickHtml: '#pickHtml', assess: '#assess', assessOut: '#assessOut', req: '#req', send: '#send', reqHint: '#reqHint', reqList: '#reqList',
        name: '#name', out: '#out', pickOut: '#pickOut', outHint: '#outHint',
        model: '#model', modelCustom: '#modelCustom', effort: '#effort', rounds: '#rounds',
        export: '#export', stop: '#stop', fill: '#fill', pct: '#pct', phase: '#phase', msg: '#msg', steps: '#steps',
        warn: '#warn', err: '#err', roundsTable: '#roundTable', openOut: '#openOut', openReport: '#openReport', openCocos: '#openCocos',
        log: '#log', env: '#env',
    },
    methods: {
        form() {
            const $ = this.$;
            const model = $.model.value === '__custom' ? clean($.modelCustom.value) : $.model.value;
            return {
                video: clean($.video.value), apk: clean($.apk.value), unity: clean($.unity.value), html: clean($.html.value),
                request: $.req.value.trim(),
                name: $.name.value.trim(), out: clean($.out.value),
                model, effort: $.effort.value,
                maxRounds: Math.max(1, Math.min(10, parseInt($.rounds.value, 10) || 3)),
            };
        },
        persist() {
            const $ = this.$;
            save({
                video: $.video.value, apk: $.apk.value, unity: $.unity.value, html: $.html.value, req: $.req.value, name: $.name.value, out: $.out.value,
                outTouched: this.outTouched, model: $.model.value, modelCustom: $.modelCustom.value,
                effort: $.effort.value, rounds: $.rounds.value,
            });
        },
        validateForm() {
            const $ = this.$;
            const f = this.form();
            const running = this.status === 'running';
            const hasIn = !!(f.video || f.apk || f.unity || f.html);
            const miss = [];
            if (!hasIn) miss.push('một đầu vào');
            if (!f.name) miss.push('tên game');
            if (!f.out) miss.push('thư mục project mới');
            if (!f.model) miss.push('model');
            if (!f.effort) miss.push('effort');
            const claudeOk = !this.envInfo || this.envInfo.items.find((i) => i.key === 'claude').ok;
            if (!claudeOk) miss.push('Claude Code CLI (xem Môi trường)');
            $.inHint.textContent = hasIn ? 'Đầu vào: ' + [f.video && 'video', f.apk && 'APK', f.unity && 'Unity', f.html && 'HTML'].filter(Boolean).join(' + ') : 'Chưa có đầu vào nào.';
            $.send.disabled = !f.request;
            $.export.disabled = running || miss.length > 0;
            $.export.setAttribute('tooltip', miss.length ? 'Còn thiếu: ' + miss.join(', ') : '');
            $.stop.disabled = !running;
            $.modelCustom.classList.toggle('pf-hidden', $.model.value !== '__custom');
            return miss;
        },
        async checkOut() {
            const $ = this.$;
            const out = clean($.out.value);
            if (!out) { $.outHint.textContent = ''; return; }
            try {
                const r = await Editor.Message.request('playable-factory', 'inspect-output', out);
                this.outInfo = r;
                if (this.status !== 'running') this.renderRequests(r.requests || []);
                $.outHint.textContent = r.kind === 'new' ? 'Thư mục mới: sẽ tạo project từ base.'
                    : r.kind === 'resume' ? 'Đã có project của Playable Factory ở đây (xong: ' + (r.done.join(', ') || 'chưa có') + '). Export sẽ chạy tiếp.'
                    : '⚠ Thư mục đã có dữ liệu khác: chọn thư mục trống (tool không ghi đè).';
            } catch (e) { $.outHint.textContent = ''; }
        },
        autoOut() {
            if (this.outTouched || !this.envInfo) return;
            const name = (this.$.name.value || '').trim().replace(/[^A-Za-z0-9_.-]+/g, '_');
            this.$.out.value = name ? joinPath(this.envInfo.parent, name) : '';
        },
        async pick(target, opts) {
            const r = await Editor.Dialog.select(opts);
            if (r && !r.canceled && r.filePaths && r.filePaths[0]) {
                this.$[target].value = r.filePaths[0];
                if (target === 'out') this.outTouched = true;
                this.onFormChange();
            }
        },
        onFormChange() {
            this.persist();
            this.validateForm();
            clearTimeout(this._outT);
            this._outT = setTimeout(() => this.checkOut(), 300);
        },
        async start() {
            const $ = this.$;
            if (this.validateForm().length) return;
            const f = this.form();
            $.err.textContent = '';
            const ins = await Editor.Message.request('playable-factory', 'inspect-output', f.out);
            if (ins.kind === 'busy') { $.err.textContent = 'Thư mục project mới đã có dữ liệu khác. Chọn thư mục trống hoặc chưa tồn tại.'; return; }
            if (ins.kind === 'resume') {
                const r = await Editor.Dialog.info('Thư mục này đã có project của Playable Factory.\nĐã xong: ' + (ins.done.join(', ') || 'chưa có') + '.\nChạy tiếp từ giai đoạn còn dở?', { buttons: ['Chạy tiếp', 'Huỷ'], default: 0, cancel: 1 });
                if (!r || r.response !== 0) return;
            }
            const res = await Editor.Message.request('playable-factory', 'start', f);
            if (!res.ok) { $.err.textContent = res.error; return; }
            if (f.request) { $.req.value = ''; this.persist(); }
            this.poll();
        },
        async runAssess() {
            const $ = this.$;
            $.assessOut.innerHTML = '<p class="pf-muted">Đang đánh giá…</p>';
            try {
                const r = await Editor.Message.request('playable-factory', 'assess', this.form());
                $.assessOut.innerHTML = r.ok ? (r.empty ? '<p><b>Chưa có đầu vào.</b> Xếp hạng chung:</p>' : '') + md(r.markdown) : '<p class="pf-err">' + esc(r.error) + '</p>';
            } catch (e) { $.assessOut.textContent = 'Lỗi: ' + e.message; }
        },
        async send() {
            const $ = this.$;
            const f = this.form();
            if (!f.request) return;
            if (this.status !== 'running' && this.outInfo && this.outInfo.kind === 'resume' && this.outInfo.built) {
                const c = await Editor.Dialog.info('AI sẽ sửa project ở\n' + f.out + '\ntheo yêu cầu, chấm lại rồi rút kinh nghiệm (dùng hạn mức gói). Chạy?', { buttons: ['Chạy', 'Huỷ'], default: 0, cancel: 1 });
                if (!c || c.response !== 0) return;
            }
            const r = await Editor.Message.request('playable-factory', 'send-request', f);
            if (!r.ok) { $.reqHint.textContent = '⚠ ' + r.error; return; }
            const msg = {
                live: 'Đã gửi yêu cầu #' + r.n + ': AI đọc ở mốc tiến độ kế tiếp; nếu tới muộn sẽ được làm riêng ở cuối.',
                run: 'Đang chạy: AI làm theo yêu cầu → chấm lại → rút kinh nghiệm.',
                queued: 'Đã ghi yêu cầu #' + r.n + '. Project chưa dựng xong: bấm Export Logic Game để chạy tiếp, AI sẽ đọc yêu cầu.',
                'with-export': 'Chưa có project: yêu cầu sẽ được gửi kèm khi bấm Export Logic Game.',
            }[r.mode] || 'Đã gửi.';
            $.reqHint.textContent = msg;
            if (r.mode !== 'with-export') { $.req.value = ''; this.persist(); }
            this.validateForm();
            this.checkOut();
            this.poll();
        },
        renderRequests(list) {
            this.$.reqList.innerHTML = (list || []).map((r) => '<div class="' + (r.status === 'done' ? 'done' : 'pending') + '">#' + r.n + ' · ' + esc(r.at) + ' · ' + (r.status === 'done' ? 'AI đã làm' : 'đang chờ') + '\n' + esc(r.text) + '</div>').join('');
        },
        render(s) {
            const $ = this.$;
            this.status = s.status;
            this.lastOut = s.out || this.lastOut;
            this.report = s.report || '';
            const pct = Math.round(s.percent || 0);
            $.fill.style.width = pct + '%';
            $.pct.textContent = pct + '%';
            const st = { idle: 'Chưa chạy', running: 'Đang chạy', done: 'Hoàn tất', failed: 'Lỗi', stopped: 'Đã dừng' }[s.status] || s.status;
            $.phase.textContent = st + (s.phaseLabel && s.status !== 'idle' ? ' · ' + s.phaseLabel : '') + (s.startedAt ? ' · ' + this.elapsed(s) : '');
            $.msg.textContent = s.message || '';
            $.warn.textContent = s.warning || '';
            $.err.textContent = s.error || ($.err.textContent && s.status === 'idle' ? $.err.textContent : '');
            if (this.envInfo) {
                const ids = this.envInfo.phases.map((p) => p.id);
                const cur = ids.indexOf(s.phase);
                $.steps.innerHTML = this.envInfo.phases.map((p, i) => {
                    const cls = s.status === 'done' || i < cur ? 'done' : (i === cur && s.status === 'running' ? 'cur' : '');
                    return '<span class="' + cls + '">' + p.label + '</span>';
                }).join('');
            }
            const rounds = s.rounds || [];
            $.roundsTable.innerHTML = rounds.length ? '<tr><th>Vòng</th><th>Logic</th><th>Hình</th><th>Âm</th><th>Timing</th><th>Issue</th><th></th></tr>' + rounds.map((r) =>
                '<tr><td>' + (r.final ? 'cuối' : r.round) + '</td><td class="' + (r.logic >= 100 ? 'ok' : '') + '">' + r.logic + '%</td><td>' + r.visual + '%</td><td>' + r.audio + '%</td><td>' + r.timing + '%</td><td>' + r.issues + (r.serious ? ' (' + r.serious + '!)' : '') + '</td><td class="' + (r.passed ? 'ok' : '') + '">' + (r.passed ? 'ĐẠT' : '') + '</td></tr>').join('') : '';
            const logs = (s.logs || []).join('\n');
            if (logs !== this._lastLog) {
                const atBottom = $.log.scrollTop + $.log.clientHeight >= $.log.scrollHeight - 20;
                $.log.textContent = logs;
                if (atBottom) $.log.scrollTop = $.log.scrollHeight;
                this._lastLog = logs;
            }
            $.openReport.disabled = !this.report;
            if (s.requests && (s.status === 'running' || s.requests.length)) this.renderRequests(s.requests);
            if (s.sources && s.sources.markdown && !$.assessOut.innerHTML) $.assessOut.innerHTML = md(s.sources.markdown);
            // cocos-build.js của AI cần project mới không bị editor khác khoá
            $.openCocos.disabled = s.status === 'running';
            this.validateForm();
        },
        elapsed(s) {
            const ms = (s.endedAt && s.status !== 'running' ? s.endedAt : Date.now()) - s.startedAt;
            const m = Math.floor(ms / 60000), h = Math.floor(m / 60);
            return (h ? h + 'h' : '') + (m % 60) + 'm' + String(Math.floor(ms / 1000) % 60).padStart(2, '0') + 's';
        },
        async poll() {
            clearTimeout(this._pollT);
            try {
                const s = await Editor.Message.request('playable-factory', 'state');
                this.render(s);
            } catch (e) { /* editor bận */ }
            this._pollT = setTimeout(() => this.poll(), this.status === 'running' ? 1000 : 3000);
        },
        async loadEnv() {
            const $ = this.$;
            try {
                const e = await Editor.Message.request('playable-factory', 'env');
                this.envInfo = e;
                $.env.innerHTML = e.items.map((i) => '<div class="' + (i.ok ? 'ok' : (i.required ? 'no' : 'opt')) + '"><b>' + i.label + '</b> <span class="pf-muted">' + String(i.detail).replace(/</g, '&lt;') + '</span></div>').join('') +
                    '<div class="pf-muted">Base: ' + e.base + '</div><div class="pf-muted">Cocos: ' + e.cocos + '</div>';
                this.autoOut();
                this.onFormChange();
            } catch (err) { $.env.textContent = 'Không đọc được môi trường: ' + (err && err.message); }
        },
    },
    ready() {
        const $ = this.$;
        $.model.innerHTML = MODELS.map((m) => '<option value="' + m.id + '">' + m.label + (m.id.startsWith('claude') ? '  (' + m.id + ')' : '') + '</option>').join('');
        $.effort.innerHTML = EFFORTS.map((m) => '<option value="' + m.id + '">' + m.label + '</option>').join('');
        const v = load();
        for (const k of ['video', 'apk', 'unity', 'html', 'name', 'out', 'modelCustom']) if (v[k] != null) $[k].value = v[k];
        if (v.req) $.req.value = v.req;
        $.model.value = v.model || 'claude-opus-5-5';
        $.effort.value = v.effort || 'high';
        $.rounds.value = v.rounds || '3';
        this.outTouched = !!v.outTouched;

        for (const k of ['video', 'apk', 'unity', 'html', 'req', 'name', 'out', 'modelCustom', 'rounds']) {
            $[k].addEventListener('input', () => {
                if (k === 'out') this.outTouched = !!$.out.value.trim();
                if (k === 'name') this.autoOut();
                this.onFormChange();
            });
        }
        // Dán đường dẫn có nháy (Copy as path của Explorer): tự bỏ nháy
        for (const k of ['video', 'apk', 'unity', 'html', 'out']) {
            $[k].addEventListener('change', () => { $[k].value = clean($[k].value); this.onFormChange(); });
            $[k].addEventListener('dragover', (e) => { e.preventDefault(); $[k].classList.add('pf-drop'); });
            $[k].addEventListener('dragleave', () => $[k].classList.remove('pf-drop'));
            $[k].addEventListener('drop', (e) => {
                e.preventDefault();
                $[k].classList.remove('pf-drop');
                const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
                const p = f && f.path ? f.path : (e.dataTransfer.getData('text/plain') || '');
                if (p) { $[k].value = clean(p); if (k === 'out') this.outTouched = true; this.onFormChange(); }
            });
        }
        $.model.addEventListener('change', () => this.onFormChange());
        $.effort.addEventListener('change', () => this.onFormChange());

        $.pickVideo.addEventListener('confirm', () => this.pick('video', { title: 'Chọn video gameplay', type: 'file', filters: [{ name: 'Video', extensions: ['mp4', 'mov', 'webm', 'mkv', 'avi', 'm4v'] }] }));
        $.pickApk.addEventListener('confirm', () => this.pick('apk', { title: 'Chọn APK / XAPK', type: 'file', filters: [{ name: 'Android', extensions: ['apk', 'xapk', 'apks', 'apkm', 'aab', 'obb', 'zip'] }] }));
        $.pickHtml.addEventListener('confirm', () => this.pick('html', { title: 'Chọn playable HTML mẫu', type: 'file', filters: [{ name: 'Playable', extensions: ['html', 'htm', 'zip'] }] }));
        $.assess.addEventListener('confirm', () => this.runAssess());
        $.send.addEventListener('confirm', () => this.send());
        $.pickUnity.addEventListener('confirm', () => this.pick('unity', { title: 'Chọn thư mục project Unity / export AssetRipper', type: 'directory' }));
        $.pickOut.addEventListener('confirm', () => this.pick('out', { title: 'Chọn thư mục cho project mới (trống hoặc chưa tồn tại)', type: 'directory' }));

        $.export.addEventListener('confirm', () => this.start());
        $.stop.addEventListener('confirm', () => Editor.Message.request('playable-factory', 'stop'));
        $.openOut.addEventListener('confirm', () => Editor.Message.request('playable-factory', 'open-path', this.lastOut || clean($.out.value)));
        $.openReport.addEventListener('confirm', () => this.report && Editor.Message.request('playable-factory', 'open-path', this.report));
        $.openCocos.addEventListener('confirm', async () => {
            const r = await Editor.Message.request('playable-factory', 'open-in-cocos', this.lastOut || clean($.out.value));
            if (!r.ok) $.err.textContent = r.error || 'Không mở được';
        });

        this.validateForm();
        this.loadEnv().then(() => {
            // mở panel luôn bắt đầu từ phần Đầu vào
            const root = $.video.closest('.pf');
            if (root) root.scrollTop = 0;
        });
        this.poll();
    },
    close() {
        clearTimeout(this._pollT);
        clearTimeout(this._outT);
    },
});
