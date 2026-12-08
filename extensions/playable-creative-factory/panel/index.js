'use strict';
/* Panel Creative Factory: chọn project game, viết yêu cầu, đầu vào tham khảo, model/effort → AI tạo creative JSON; tiến độ + log. */
const STYLE = require('./style');
const PKG = 'playable-creative-factory';

const MODELS = [
    { id: 'claude-opus-5-5', label: 'Opus 5.5' },
    { id: 'claude-fable-5-2', label: 'Fable 5.2' },
    { id: 'claude-sonnet-5-5', label: 'Sonnet 5.5' },
    { id: 'claude-haiku-5-5', label: 'Haiku 5.5' },
    { id: '__custom', label: 'Khác (nhập tên model)…' },
];
const EFFORTS = ['low', 'medium', 'high', 'xhigh', 'max'];
const STORE = 'pcf.form.v1';

// Chip gợi ý: bấm để chèn mẫu vào ô yêu cầu (sửa lại cho đúng ý)
const CHIPS = [
    { label: 'Level mới khó dần', scope: 'data', text: 'Tạo các level mới cùng luật chơi, độ khó tăng dần từ dễ tới khó (creative đầu dễ hơn baseline, creative cuối khó nhất). Mỗi level bố cục khác nhau rõ rệt.' },
    { label: 'Đổi vật thể A → B', scope: 'data', text: 'Giữ nguyên luật chơi và level, đổi vật thể <A> thành <B> (ví dụ: xe buýt → tàu hoả / thuyền / máy bay). Mỗi creative một kiểu vật thể khác.' },
    { label: 'Đổi màu / theme', scope: 'data', text: 'Giữ luật và level, đổi bảng màu / theme (nền, vật thể, viền) theo các chủ đề: mùa đông, neon đêm, kẹo ngọt, rừng nhiệt đới. Màu phải dễ phân biệt trên điện thoại.' },
    { label: 'Theo video / HTML tham khảo', scope: 'data', text: 'Làm creative giống đầu vào tham khảo (video / playable HTML): bố cục level, màu sắc, nhịp độ, số lượng vật thể. Ghi rõ đã lấy gì từ nguồn nào.' },
    { label: 'Kết hợp 2 thể loại', scope: 'logic', text: 'Kết hợp gameplay hiện tại với cơ chế của <thể loại / game trong video tham khảo>: giữ luật cốt lõi của game hiện tại, thêm cơ chế mới sau cờ feature. Mô tả rõ người chơi làm gì.' },
    { label: 'Level tự định nghĩa', scope: 'data', text: 'Tạo đúng level sau (mô tả bố cục):\n- Kích thước: …\n- Vật thể / màu: …\n- Mục tiêu thắng: …' },
    { label: 'Sửa logic nhỏ', scope: 'logic', text: 'Thêm luật: <mô tả> (ví dụ: giới hạn 30 giây, hết giờ thì thua). Bật bằng cờ feature, mặc định tắt để creative cũ không đổi.' },
];

const template = `
<div class="cf"><div class="wrap">
  <div class="hero">
    <div class="logo">✦</div>
    <div><div class="title">Playable Creative Factory</div><div class="cf-muted cf-small">Một scene · creative là JSON · AI tạo hàng loạt level / skin / biến thể</div></div>
  </div>

  <div class="cf-card">
    <h3><span class="n">1</span>Project game <span class="cf-muted">(đã export bằng Playable Factory)</span></h3>
    <div class="cf-row"><input id="project" class="grow" placeholder="Thư mục project Cocos"><button id="pickProject">Chọn</button><button id="useOpen" title="Dùng project đang mở trong editor">Đang mở</button></div>
    <div class="stat" id="pinfo"><span class="cf-muted">Đang đọc…</span></div>
    <div class="cf-row"><button id="openBoard" class="primary">▦ Mở Creative Board</button><span class="cf-muted cf-small" id="boardHint"></span></div>
  </div>

  <div class="cf-card">
    <h3><span class="n">2</span>Yêu cầu tạo creative</h3>
    <textarea id="prompt" rows="6" placeholder="Bạn muốn tạo gì? VD: 6 level mới khó dần, đổi xe buýt thành tàu hoả, theme mùa đông…&#10;Có thể dán JSON level tự định nghĩa hoặc mô tả bố cục."></textarea>
    <div class="chips" id="chips"></div>
    <div class="grid2">
      <div><label>Số creative</label><input id="count" type="number" min="0" max="30" value="4"></div>
      <div><label>Dựa trên creative</label><input id="baseOn" list="idList" placeholder="baseline"><datalist id="idList"></datalist></div>
    </div>
    <div>
      <label>Phạm vi thay đổi</label>
      <div class="cf-row"><div class="seg" id="scope"><button data-v="data" class="on">Chỉ dữ liệu JSON</button><button data-v="logic">Cho phép mở rộng logic</button></div></div>
      <div class="cf-muted cf-small" id="scopeHint"></div>
    </div>
    <label class="cf-row" style="color:var(--text)"><input type="checkbox" id="reonboard" style="height:auto"> Data hoá lại (AI viết lại hợp đồng JSON của game)</label>
  </div>

  <div class="cf-card">
    <details id="inBox"><summary>3 · Đầu vào tham khảo <span class="cf-muted" id="inSum">(tuỳ chọn)</span></summary>
      <div class="col" style="margin-top:8px">
        <label>Video gameplay</label>
        <div class="cf-row"><input id="video" class="grow" placeholder=".mp4 / .mov / .webm"><button id="pickVideo">Chọn</button></div>
        <label>Playable HTML / zip</label>
        <div class="cf-row"><input id="html" class="grow" placeholder=".html / .zip"><button id="pickHtml">Chọn</button></div>
        <label>APK / XAPK</label>
        <div class="cf-row"><input id="apk" class="grow" placeholder=".apk / .xapk / .aab"><button id="pickApk">Chọn</button></div>
        <label>Project Unity / export AssetRipper (thư mục)</label>
        <div class="cf-row"><input id="unity" class="grow" placeholder="Thư mục"><button id="pickUnity">Chọn</button></div>
        <div class="cf-row"><button id="assess">Đánh giá đầu vào</button><span class="cf-muted cf-small">nguồn nào hữu ích cho phần nào (không gọi AI)</span></div>
        <div class="md cf-small scroll-x" id="assessOut"></div>
      </div>
    </details>
  </div>

  <div class="cf-card">
    <h3><span class="n">4</span>AI</h3>
    <div class="grid3">
      <div><label>Model</label><select id="model"></select><input id="modelCustom" class="cf-hidden" placeholder="tên model" style="margin-top:4px;width:100%"></div>
      <div><label>Effort</label><select id="effort"></select></div>
      <div><label>Vòng duyệt</label><input id="rounds" type="number" min="1" max="5" value="2"></div>
    </div>
    <div class="cf-muted cf-small">Dùng hạn mức gói Claude (không API key). Tool dừng khi một cửa sổ hạn mức tới 90% hoặc tài khoản dùng extra usage.</div>
  </div>

  <div class="cf-card run">
    <div class="cf-row" style="flex-wrap:wrap">
      <button id="start" class="primary big">✦ Tạo creative</button>
      <button id="resume" class="cf-hidden">↻ Chạy tiếp</button>
      <button id="stop" class="bad">■ Dừng</button>
    </div>
    <div class="bar"><div class="fill" id="fill"></div><span id="pct">0%</span></div>
    <div class="cf-row"><b id="phase">Chưa chạy</b><span class="cf-muted cf-small grow" id="msg" style="text-align:right"></span></div>
    <div class="steps" id="steps"></div>
    <div class="warn" id="warn"></div>
    <div class="err" id="err"></div>
    <div class="cf-small" id="rounds2"></div>
    <div class="cf-row cf-hidden" id="reqRow"><input id="req" class="grow" placeholder="Gửi bổ sung cho AI đang chạy…"><button id="send">Gửi</button></div>
    <div class="cf-row"><button id="openReport" disabled>Báo cáo job</button><button id="openBoard2">Creative Board</button><button id="openJob" class="ghost">Thư mục job</button></div>
  </div>

  <div class="cf-card">
    <details id="logBox" open><summary>Log</summary><pre class="log" id="log" style="margin-top:8px"></pre></details>
  </div>
  <div class="cf-card">
    <details><summary>Môi trường</summary><div class="env cf-small" id="env" style="margin-top:6px">Đang kiểm tra…</div></details>
  </div>
</div></div>`;

const style = STYLE + `
.wrap { padding: 12px; display: flex; flex-direction: column; gap: 10px; }
.hero { display: flex; align-items: center; gap: 10px; padding: 4px 2px 2px; }
.hero .logo { width: 34px; height: 34px; border-radius: 10px; background: linear-gradient(135deg, #4f8cff, #a77bff); display: flex; align-items: center; justify-content: center; font-size: 18px; color: #fff; box-shadow: 0 4px 14px rgba(79,140,255,.35); }
.hero .title { font-size: 15px; font-weight: 700; letter-spacing: .2px; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.grid3 { display: grid; grid-template-columns: 1.4fr 1fr .8fr; gap: 8px; }
.grid2 > div, .grid3 > div { display: flex; flex-direction: column; gap: 3px; }
.grid2 input, .grid3 input, .grid3 select { width: 100%; }
.col { display: flex; flex-direction: column; gap: 5px; }
.run { border-color: #3a4560; background: linear-gradient(180deg, #252a35, #23262c); }
`;

function load() { try { return JSON.parse(localStorage.getItem(STORE) || '{}'); } catch (e) { return {}; } }
function save(v) { try { localStorage.setItem(STORE, JSON.stringify(v)); } catch (e) { /* bỏ qua */ } }
function clean(p) { return String(p || '').trim().replace(/^["']+|["']+$/g, '').trim(); }
function esc(t) { return String(t == null ? '' : t).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }
function md(text) {
    const inline = (t) => esc(t).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/`([^`]+)`/g, '<code>$1</code>');
    const out = []; let table = null, list = null;
    const flush = () => {
        if (table) { out.push('<table>' + table.map((r, i) => '<tr>' + r.map((c) => (i ? '<td>' : '<th>') + inline(c) + (i ? '</td>' : '</th>')).join('') + '</tr>').join('') + '</table>'); table = null; }
        if (list) { out.push('<ul>' + list.map((l) => '<li>' + inline(l) + '</li>').join('') + '</ul>'); list = null; }
    };
    for (const line of String(text || '').split('\n')) {
        if (/^\|/.test(line)) { if (/^\|[\s|:-]+\|?$/.test(line)) continue; if (list) flush(); (table = table || []).push(line.replace(/^\||\|$/g, '').split('|').map((c) => c.trim())); }
        else if (/^\s*- /.test(line)) { if (table) flush(); (list = list || []).push(line.replace(/^\s*- /, '')); }
        else { flush(); if (line.trim()) out.push('<p>' + inline(line) + '</p>'); }
    }
    flush();
    return out.join('');
}
const req = (msg, ...a) => Editor.Message.request(PKG, msg, ...a);

module.exports = Editor.Panel.define({
    template,
    style,
    $: {
        project: '#project', pickProject: '#pickProject', useOpen: '#useOpen', pinfo: '#pinfo', openBoard: '#openBoard', openBoard2: '#openBoard2', boardHint: '#boardHint',
        prompt: '#prompt', chips: '#chips', count: '#count', baseOn: '#baseOn', idList: '#idList', scope: '#scope', scopeHint: '#scopeHint', reonboard: '#reonboard',
        inBox: '#inBox', inSum: '#inSum', video: '#video', html: '#html', apk: '#apk', unity: '#unity',
        pickVideo: '#pickVideo', pickHtml: '#pickHtml', pickApk: '#pickApk', pickUnity: '#pickUnity', assess: '#assess', assessOut: '#assessOut',
        model: '#model', modelCustom: '#modelCustom', effort: '#effort', rounds: '#rounds',
        start: '#start', resume: '#resume', stop: '#stop', fill: '#fill', pct: '#pct', phase: '#phase', msg: '#msg', steps: '#steps',
        warn: '#warn', err: '#err', rounds2: '#rounds2', reqRow: '#reqRow', req: '#req', send: '#send', openReport: '#openReport', openJob: '#openJob',
        log: '#log', env: '#env',
    },
    methods: {
        scopeVal() { const b = this.$.scope.querySelector('button.on'); return b ? b.dataset.v : 'data'; },
        setScope(v) {
            for (const b of this.$.scope.querySelectorAll('button')) b.classList.toggle('on', b.dataset.v === v);
            this.$.scopeHint.textContent = v === 'logic'
                ? 'AI được sửa script gameplay, nhưng mọi luật mới nằm sau cờ feature trong JSON (mặc định tắt): creative cũ chạy y như trước. Tốn thời gian hơn.'
                : 'AI chỉ tạo JSON (level, tham số, skin, màu, chữ) và thêm asset nếu cần. Không sửa code: an toàn, nhanh, luật cốt lõi giữ nguyên.';
        },
        form() {
            const $ = this.$;
            return {
                project: clean($.project.value), prompt: $.prompt.value.trim(), count: Math.max(0, Math.min(30, parseInt($.count.value, 10) || 0)),
                baseOn: clean($.baseOn.value), scope: this.scopeVal(), reonboard: $.reonboard.checked,
                video: clean($.video.value), html: clean($.html.value), apk: clean($.apk.value), unity: clean($.unity.value),
                model: $.model.value === '__custom' ? clean($.modelCustom.value) : $.model.value, effort: $.effort.value,
                maxRounds: Math.max(1, Math.min(5, parseInt($.rounds.value, 10) || 2)),
            };
        },
        persist() {
            const $ = this.$;
            save({ project: $.project.value, prompt: $.prompt.value, count: $.count.value, baseOn: $.baseOn.value, scope: this.scopeVal(), video: $.video.value, html: $.html.value, apk: $.apk.value, unity: $.unity.value, model: $.model.value, modelCustom: $.modelCustom.value, effort: $.effort.value, rounds: $.rounds.value });
        },
        validateForm() {
            const $ = this.$, f = this.form(), running = this.status === 'running';
            const miss = [];
            const pi = this.pinfo;
            if (!f.project) miss.push('project');
            else if (pi && !pi.ok) miss.push('project hợp lệ');
            else if (pi && !pi.gameplay) miss.push('project có gameplay');
            if (f.count > 0 && !f.prompt) miss.push('yêu cầu');
            if (!f.model) miss.push('model');
            const claudeOk = !this.envInfo || this.envInfo.items.find((i) => i.key === 'claude').ok;
            if (!claudeOk) miss.push('Claude Code CLI');
            const needOnboard = pi && pi.ok && (!pi.contract || !pi.runtime.inScene);
            $.start.innerHTML = f.count === 0 ? '✦ Chỉ data hoá' : '✦ Tạo ' + f.count + ' creative' + (needOnboard || f.reonboard ? ' (kèm data hoá)' : '');
            $.start.disabled = running || miss.length > 0;
            $.start.title = miss.length ? 'Còn thiếu: ' + miss.join(', ') : '';
            $.stop.disabled = !running;
            $.reqRow.classList.toggle('cf-hidden', !running);
            $.modelCustom.classList.toggle('cf-hidden', $.model.value !== '__custom');
            const lj = pi && pi.lastJob;
            const canResume = !running && !(pi && pi.running) && lj && lj.status !== 'done';
            $.resume.classList.toggle('cf-hidden', !canResume);
            if (canResume) $.resume.textContent = '↻ Chạy tiếp job ' + lj.id + ' (' + (lj.status || 'dở') + ')';
            const ins = [f.video && 'video', f.html && 'HTML', f.apk && 'APK', f.unity && 'Unity'].filter(Boolean);
            $.inSum.textContent = ins.length ? '· ' + ins.join(' + ') : '(tuỳ chọn)';
            return miss;
        },
        async loadProject() {
            const $ = this.$;
            const p = clean($.project.value);
            try { await req('set-project', p); } catch (e) { /* bỏ qua */ }
            let i;
            try { i = await req('project-info', p); } catch (e) { i = { ok: false, error: e.message }; }
            this.pinfo = i;
            if (!i.ok) { $.pinfo.innerHTML = '<span class="bad-t">' + esc(i.error) + '</span>'; this.validateForm(); return; }
            const ct = i.contract, rt = i.runtime, c = i.counts;
            const yes = (b, t, f) => '<span class="' + (b ? 'ok-t">✔ ' + t : 'bad-t">✖ ' + f) + '</span>';
            $.pinfo.innerHTML = [
                ['Game', '<b>' + esc(i.game) + '</b>' + (i.editorOpen ? ' <span class="pill info">đang mở trong editor</span>' : ' <span class="pill">không mở: sẽ build bằng Cocos CLI</span>')],
                ['Gameplay', yes(i.gameplay, 'có script gameplay', 'chưa có: export bằng Playable Factory trước') + (i.levels ? ' <span class="cf-muted">· ' + i.levels + ' level JSON gốc</span>' : '')],
                ['Data hoá', ct ? yes(true, 'contract: ' + ct.params + ' tham số · ' + ct.skins + ' skin slot · ' + ct.features + ' feature · ' + ct.rules + ' luật cốt lõi', '') + (ct.check.errors.length ? ' <span class="bad-t">(' + ct.check.errors.length + ' lỗi)</span>' : '') : '<span class="warn-t">chưa: job đầu tiên sẽ data hoá (AI gắn CreativeLoader, viết contract + baseline)</span>'],
                ['Runtime', rt.inScene ? yes(true, 'CreativeLoader trong scene' + (rt.outdated ? ' (runtime cũ: sẽ cập nhật)' : ''), '') : (rt.installed ? '<span class="warn-t">đã cài script, chưa gắn vào scene</span>' : '<span class="cf-muted">chưa cài (tool tự cài)</span>')],
                ['Creative', '<b>' + c.all + '</b> <span class="pill pending">' + c.pending + ' chờ</span> <span class="pill approved">' + c.approved + ' duyệt</span> <span class="pill rejected">' + c.rejected + ' loại</span>' + (c.error ? ' <span class="pill error">' + c.error + ' lỗi</span>' : '') + (i.active ? ' <span class="cf-muted">· đang áp dụng ' + esc(i.active) + '</span>' : '')],
            ].map(([k, v]) => '<span class="cf-muted">' + k + '</span><span>' + v + '</span>').join('');
            $.boardHint.textContent = c.all ? c.pending + ' creative đang chờ duyệt' : '';
            try {
                const pg = await req('board-page', { project: p, size: 200, noThumb: true, sort: 'new' });
                if (pg.ok) $.idList.innerHTML = pg.items.filter((x) => x.status !== 'rejected').map((x) => '<option value="' + x.id + '">' + esc(x.name) + '</option>').join('');
            } catch (e) { /* bỏ qua */ }
            this.validateForm();
        },
        async start(resume) {
            const $ = this.$;
            if (!resume && this.validateForm().length) return;
            const f = this.form();
            $.err.textContent = '';
            if (resume) Object.assign(f, { resume: this.pinfo.lastJob.id });
            const r = await req('start', f);
            if (!r.ok) { $.err.textContent = r.error; return; }
            this.poll();
        },
        async send() {
            const $ = this.$;
            const t = $.req.value.trim();
            if (!t) return;
            const r = await req('send-request', t);
            $.msg.textContent = r.ok ? 'Đã gửi bổ sung #' + r.n + ': AI đọc ở mốc tiến độ kế tiếp.' : '⚠ ' + r.error;
            if (r.ok) $.req.value = '';
        },
        async runAssess() {
            const $ = this.$;
            $.assessOut.innerHTML = '<p class="cf-muted">Đang đánh giá…</p>';
            try { const r = await req('assess', this.form()); $.assessOut.innerHTML = r.ok ? (r.empty ? '<p><b>Chưa có đầu vào.</b> Xếp hạng chung:</p>' : '') + md(r.markdown) : '<p class="err">' + esc(r.error) + '</p>'; } catch (e) { $.assessOut.textContent = 'Lỗi: ' + e.message; }
        },
        async pick(target, opts) {
            const r = await Editor.Dialog.select(opts);
            if (r && !r.canceled && r.filePaths && r.filePaths[0]) { this.$[target].value = r.filePaths[0]; this.onChange(target); }
        },
        onChange(k) {
            this.persist();
            this.validateForm();
            if (k === 'project') { clearTimeout(this._pT); this._pT = setTimeout(() => this.loadProject(), 300); }
        },
        render(s) {
            const $ = this.$;
            if (s.prefill && s.prefill.baseOn) {
                $.baseOn.value = s.prefill.baseOn;
                $.prompt.focus();
                this.persist();
            }
            const was = this.status;
            this.status = s.status;
            this.report = s.report || '';
            this.jobDir = s.job && s.project ? s.project + (s.project.includes('\\') ? '\\.pcf\\jobs\\' : '/.pcf/jobs/') + s.job : '';
            const pct = Math.round(s.percent || 0);
            $.fill.style.width = pct + '%';
            $.pct.textContent = pct + '%';
            const st = { idle: 'Chưa chạy', running: 'Đang chạy', done: 'Hoàn tất', failed: 'Lỗi', stopped: 'Đã dừng' }[s.status] || s.status;
            $.phase.textContent = st + (s.job ? ' · ' + s.job : '') + (s.phaseLabel && s.status !== 'idle' ? ' · ' + s.phaseLabel : '') + (s.startedAt ? ' · ' + this.elapsed(s) : '');
            $.msg.textContent = s.message || '';
            $.warn.textContent = s.warning || '';
            if (s.status !== 'idle') $.err.textContent = s.error || '';
            if (this.envInfo) {
                const ids = this.envInfo.phases.map((p) => p.id), cur = ids.indexOf(s.phase);
                $.steps.innerHTML = this.envInfo.phases.map((p, i) => '<span class="' + (s.status === 'done' || i < cur ? 'done' : (i === cur && s.status === 'running' ? 'cur' : '')) + '">' + p.label + '</span>').join('');
            }
            $.rounds2.innerHTML = (s.rounds || []).map((r) => '<div>Duyệt vòng ' + r.round + ': <b class="' + (r.passed === r.reviewed ? 'ok-t' : 'warn-t') + '">' + r.passed + '/' + r.reviewed + ' đạt</b>' + (r.regression_ok ? '' : ' <span class="bad-t">· creative cũ bị hỏng</span>') + '</div>').join('');
            const logs = (s.logs || []).join('\n');
            if (logs !== this._lastLog) {
                const atBottom = $.log.scrollTop + $.log.clientHeight >= $.log.scrollHeight - 20;
                $.log.textContent = logs;
                if (atBottom) $.log.scrollTop = $.log.scrollHeight;
                this._lastLog = logs;
            }
            $.openReport.disabled = !this.report;
            $.openJob.disabled = !this.jobDir;
            if (was === 'running' && s.status !== 'running') this.loadProject();
            this.validateForm();
        },
        elapsed(s) {
            const ms = (s.endedAt && s.status !== 'running' ? s.endedAt : Date.now()) - s.startedAt;
            const m = Math.floor(ms / 60000), h = Math.floor(m / 60);
            return (h ? h + 'h' : '') + (m % 60) + 'm' + String(Math.floor(ms / 1000) % 60).padStart(2, '0') + 's';
        },
        async poll() {
            clearTimeout(this._pollT);
            try { this.render(await req('state')); } catch (e) { /* editor bận */ }
            this._pollT = setTimeout(() => this.poll(), this.status === 'running' ? 1000 : 3000);
        },
        async loadEnv() {
            try {
                const e = await req('env');
                this.envInfo = e;
                this.$.env.innerHTML = e.items.map((i) => '<div class="' + (i.ok ? 'ok' : (i.required ? 'no' : 'opt')) + '"><b>' + i.label + '</b> <span class="cf-muted">' + esc(i.detail) + '</span></div>').join('') + '<div class="cf-muted">Editor: ' + esc(e.editor) + '</div>';
                if (!this.$.project.value) this.$.project.value = e.editor;
                this.loadProject();
            } catch (err) { this.$.env.textContent = 'Không đọc được môi trường: ' + (err && err.message); }
        },
    },
    ready() {
        const $ = this.$;
        $.model.innerHTML = MODELS.map((m) => '<option value="' + m.id + '">' + m.label + '</option>').join('');
        $.effort.innerHTML = EFFORTS.map((e) => '<option value="' + e + '">' + e + '</option>').join('');
        $.chips.innerHTML = CHIPS.map((c, i) => '<button class="chip" data-i="' + i + '" title="' + esc(c.text) + '">' + esc(c.label) + '</button>').join('');
        const v = load();
        for (const k of ['project', 'prompt', 'baseOn', 'video', 'html', 'apk', 'unity', 'modelCustom']) if (v[k] != null) $[k].value = v[k];
        $.count.value = v.count || '4';
        $.model.value = v.model || 'claude-opus-5-5';
        $.effort.value = v.effort || 'high';
        $.rounds.value = v.rounds || '2';
        this.setScope(v.scope || 'data');

        for (const k of ['project', 'prompt', 'count', 'baseOn', 'video', 'html', 'apk', 'unity', 'modelCustom', 'rounds']) $[k].addEventListener('input', () => this.onChange(k));
        for (const k of ['project', 'video', 'html', 'apk', 'unity']) {
            $[k].addEventListener('change', () => { $[k].value = clean($[k].value); this.onChange(k); });
            $[k].addEventListener('dragover', (e) => { e.preventDefault(); $[k].classList.add('drop'); });
            $[k].addEventListener('dragleave', () => $[k].classList.remove('drop'));
            $[k].addEventListener('drop', (e) => {
                e.preventDefault(); $[k].classList.remove('drop');
                const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
                const p = f && f.path ? f.path : (e.dataTransfer.getData('text/plain') || '');
                if (p) { $[k].value = clean(p); this.onChange(k); }
            });
        }
        for (const k of ['model', 'effort', 'reonboard']) $[k].addEventListener('change', () => this.onChange(k));
        $.scope.addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) { this.setScope(b.dataset.v); this.onChange('scope'); } });
        $.chips.addEventListener('click', (e) => {
            const b = e.target.closest('.chip'); if (!b) return;
            const c = CHIPS[+b.dataset.i];
            $.prompt.value = ($.prompt.value.trim() ? $.prompt.value.trim() + '\n\n' : '') + c.text;
            if (c.scope === 'logic') this.setScope('logic');
            $.prompt.focus();
            this.onChange('prompt');
        });
        $.pickProject.addEventListener('click', () => this.pick('project', { title: 'Chọn thư mục project game (Cocos)', type: 'directory' }));
        $.useOpen.addEventListener('click', () => { if (this.envInfo) { $.project.value = this.envInfo.editor; this.onChange('project'); } });
        $.pickVideo.addEventListener('click', () => this.pick('video', { title: 'Chọn video gameplay', type: 'file', filters: [{ name: 'Video', extensions: ['mp4', 'mov', 'webm', 'mkv', 'avi', 'm4v'] }] }));
        $.pickHtml.addEventListener('click', () => this.pick('html', { title: 'Chọn playable HTML / zip', type: 'file', filters: [{ name: 'Playable', extensions: ['html', 'htm', 'zip'] }] }));
        $.pickApk.addEventListener('click', () => this.pick('apk', { title: 'Chọn APK / XAPK', type: 'file', filters: [{ name: 'Android', extensions: ['apk', 'xapk', 'apks', 'apkm', 'aab', 'zip'] }] }));
        $.pickUnity.addEventListener('click', () => this.pick('unity', { title: 'Chọn thư mục project Unity / export AssetRipper', type: 'directory' }));
        $.assess.addEventListener('click', () => this.runAssess());
        $.start.addEventListener('click', () => this.start(false));
        $.resume.addEventListener('click', () => this.start(true));
        $.stop.addEventListener('click', () => req('stop'));
        $.send.addEventListener('click', () => this.send());
        $.req.addEventListener('keydown', (e) => { if (e.key === 'Enter') this.send(); });
        const board = () => Editor.Message.send(PKG, 'open-board');
        $.openBoard.addEventListener('click', board);
        $.openBoard2.addEventListener('click', board);
        $.openReport.addEventListener('click', () => this.report && req('open-path', this.report));
        $.openJob.addEventListener('click', () => this.jobDir && req('open-path', this.jobDir));
        this.validateForm();
        this.loadEnv();
        this.poll();
    },
    close() { clearTimeout(this._pollT); clearTimeout(this._pT); },
});
