'use strict';
/*
 * Creative Board: mọi creative của project game, thumbnail, phân trang, lọc theo trạng thái / job / từ khoá,
 * Duyệt / Loại (từng cái hoặc nhiều cái), Xoá (chỉ khỏi board: file giữ nguyên, hiện lại ở tab "Đã ẩn"; hoặc xoá hẳn file),
 * Chơi thử, Áp dụng vào scene, xem chi tiết (đánh giá AI, JSON), chụp lại thumbnail,
 * Build hàng loạt (một bản build playable → mỗi creative đã duyệt / đang chọn × mỗi mạng, chỉ chèn JSON vào HTML).
 * Phím tắt trong khung chi tiết: A = duyệt, R = loại, Delete = xoá, ← / → = creative trước / sau, Esc = đóng.
 */
const STYLE = require('./style');
const PKG = 'playable-creative-factory';
const STORE = 'pcf.board.v1';
const req = (msg, ...a) => Editor.Message.request(PKG, msg, ...a);

const STATUS = {
    all: { label: 'Tất cả' },
    pending: { label: 'Chờ duyệt' },
    approved: { label: 'Đã duyệt' },
    rejected: { label: 'Bị loại' },
    error: { label: 'Lỗi' },
    hidden: { label: 'Đã ẩn' },
};

const template = `
<div class="cf board">
  <header class="top">
    <div class="ttl">
      <div class="logo">▦</div>
      <div class="grow" style="min-width:0">
        <div class="name"><span id="game">Creative Board</span> <span class="pill info cf-hidden" id="runPill"></span></div>
        <div class="cf-muted cf-small path" id="proj"></div>
      </div>
    </div>
    <div class="cf-row acts">
      <button id="refresh" title="Tải lại">↻ Làm mới</button>
      <button id="shootMissing" title="Chụp thumbnail cho creative chưa có ảnh">◎ Chụp ảnh thiếu</button>
      <button id="shootAll" title="Chụp lại thumbnail cho tất cả">⟳ Chụp lại tất cả</button>
      <button id="trash" class="bad" title="Chuyển creative bị loại vào creatives/_trash (khôi phục được)">🗑 Dọn bản bị loại</button>
      <button id="batch" class="ok" title="Build một lần ở Build panel, rồi xuất mọi creative đã duyệt cho từng mạng (mỗi mạng một thư mục)">📦 Build hàng loạt</button>
      <button id="factory" class="primary">✦ Tạo thêm</button>
    </div>
  </header>

  <div class="tools">
    <div class="tabs" id="tabs"></div>
    <div class="cf-row filt">
      <input id="q" placeholder="Tìm id, tên, tag, ghi chú…" style="width:200px">
      <select id="job" title="Lọc theo job"><option value="">Mọi job</option></select>
      <select id="sort" title="Sắp xếp">
        <option value="new">Mới nhất</option><option value="old">Cũ nhất</option><option value="score">Điểm AI cao</option><option value="name">Tên A→Z</option>
      </select>
      <select id="size" title="Số creative mỗi trang"><option>12</option><option selected>24</option><option>48</option><option>96</option></select>
      <div class="seg" id="zoom" title="Cỡ ảnh"><button data-v="s">S</button><button data-v="m" class="on">M</button><button data-v="l">L</button></div>
    </div>
  </div>

  <div class="selbar cf-hidden" id="selbar">
    <b id="selN"></b>
    <button class="ok" id="selOk">✔ Duyệt</button>
    <button class="bad" id="selNo">✖ Loại</button>
    <button id="selPending">↺ Về chờ duyệt</button>
    <button id="selShoot">◎ Chụp lại</button>
    <button id="selBatch" title="Build hàng loạt chỉ các creative đang chọn">📦 Build bản đã chọn</button>
    <button id="selUnhide" class="cf-hidden" title="Đưa các creative đang chọn trở lại board">↺ Hiện lại</button>
    <button class="bad" id="selDel" title="Xoá khỏi board hoặc xoá hẳn các creative đang chọn">🗑 Xoá…</button>
    <span class="grow"></span>
    <button class="ghost" id="selAll">Chọn cả trang</button>
    <button class="ghost" id="selNone">Bỏ chọn</button>
  </div>

  <div class="task cf-hidden" id="task"><div class="bar"><div class="fill" id="taskFill"></div><span id="taskTxt"></span></div></div>
  <div class="err" id="err"></div>

  <main class="grid zm" id="grid"></main>
  <div class="empty cf-hidden" id="empty"></div>

  <footer class="pager" id="pager"></footer>

  <div class="modal cf-hidden" id="modal">
    <div class="sheet">
      <div class="shot"><img id="dImg"><div class="noimg cf-hidden" id="dNoImg">Chưa có thumbnail</div></div>
      <div class="info">
        <div class="cf-row"><button class="icon ghost" id="dPrev" title="Trước (←)">‹</button><div class="grow"><div class="dname" id="dName"></div><div class="cf-muted cf-small" id="dSub"></div></div><button class="icon ghost" id="dNext" title="Sau (→)">›</button><button class="icon ghost" id="dClose" title="Đóng (Esc)">✕</button></div>
        <div class="cf-row" style="flex-wrap:wrap">
          <button class="ok" id="dOk">✔ Duyệt <span class="k">A</span></button>
          <button class="bad" id="dNo">✖ Loại <span class="k">R</span></button>
          <button id="dPlay">▶ Chơi thử</button>
          <button id="dApply" title="Ghi creative này vào assets/9.Levels/creatives/active.json (scene không đổi)">⤓ Áp dụng vào scene</button>
          <button id="dVariant" title="Mở Creative Factory với 'Dựa trên' = creative này">✦ Tạo biến thể</button>
          <button class="ghost" id="dFile">Mở JSON</button>
          <button class="cf-hidden" id="dUnhide" title="Đưa creative này trở lại board">↺ Hiện lại</button>
          <button class="bad" id="dDel" title="Xoá khỏi board hoặc xoá hẳn (Delete)">🗑 Xoá…</button>
        </div>
        <input id="dNote" placeholder="Ghi chú của người duyệt (lưu cùng trạng thái)…">
        <div id="dBody" class="dbody"></div>
      </div>
    </div>
  </div>
  <div class="modal cf-hidden" id="bmodal">
    <div class="bsheet">
      <div class="cf-row"><div class="grow"><div class="dname">📦 Build hàng loạt</div><div class="cf-muted cf-small">Build Cocos một lần, rồi mỗi creative × mỗi mạng ra một file: tool chỉ chèn JSON creative vào HTML / zip đã đóng gói, không build lại.</div></div><button class="icon ghost" id="bClose" title="Đóng (Esc)">✕</button></div>
      <div id="bBody" class="dbody"></div>
      <div class="cf-row bfoot">
        <button class="ghost" id="bBuildPanel" title="Build panel → Web Mobile: Name, store link, chọn mạng → Build">⚙ Mở Build panel</button>
        <button class="ghost" id="bRecheck">↻ Kiểm lại</button>
        <span class="grow"></span>
        <button class="ghost cf-hidden" id="bOpenOut">📂 Mở thư mục kết quả</button>
        <button class="bad cf-hidden" id="bStop">■ Dừng</button>
        <button class="primary big" id="bRun">Build</button>
      </div>
    </div>
  </div>
  <div class="toast cf-hidden" id="toast"></div>
</div>`;

const style = STYLE + `
.board { display: flex; flex-direction: column; }
.top { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 12px 14px 8px; flex-wrap: wrap; }
.ttl { display: flex; align-items: center; gap: 10px; min-width: 220px; flex: 1; }
.ttl .logo { width: 34px; height: 34px; border-radius: 10px; background: linear-gradient(135deg, #2fbf71, #4f8cff); display: flex; align-items: center; justify-content: center; font-size: 17px; color: #fff; flex: none; box-shadow: 0 4px 14px rgba(47,191,113,.3); }
.ttl .name { font-size: 15px; font-weight: 700; display: flex; align-items: center; gap: 8px; }
.ttl .path { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.acts { flex-wrap: wrap; }
.tools { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 4px 14px 10px; flex-wrap: wrap; border-bottom: 1px solid var(--line); }
.tabs { display: flex; gap: 4px; flex-wrap: wrap; }
.tabs button { height: 30px; border-radius: 15px; background: transparent; border-color: transparent; color: var(--muted); }
.tabs button .c { min-width: 20px; height: 18px; padding: 0 6px; border-radius: 9px; background: var(--panel2); font-size: 10.5px; display: inline-flex; align-items: center; justify-content: center; color: var(--text); }
.tabs button.on { background: var(--panel2); border-color: var(--line); color: var(--text); }
.tabs button.on[data-s=pending] .c { background: var(--amber); color: #201400; }
.tabs button.on[data-s=approved] .c { background: var(--green); color: #00210f; }
.tabs button.on[data-s=rejected] .c { background: var(--red); color: #fff; }
.tabs button.on[data-s=error] .c { background: #ff8a3c; color: #2a1000; }
.tabs button.on[data-s=all] .c { background: var(--blue2); color: #fff; }
.filt { flex-wrap: wrap; }
.selbar { display: flex; align-items: center; gap: 6px; padding: 8px 14px; background: rgba(79,140,255,.1); border-bottom: 1px solid rgba(79,140,255,.35); }
.task { padding: 8px 14px 0; }
.board > .err { padding: 6px 14px 0; }
.grid { display: grid; gap: 14px; padding: 14px; align-content: start; }
.grid.zs { grid-template-columns: repeat(auto-fill, minmax(120px, 1fr)); }
.grid.zm { grid-template-columns: repeat(auto-fill, minmax(168px, 1fr)); }
.grid.zl { grid-template-columns: repeat(auto-fill, minmax(236px, 1fr)); }
.card { position: relative; background: var(--panel); border: 1px solid var(--line); border-radius: 12px; overflow: hidden; display: flex; flex-direction: column; transition: transform .12s, border-color .12s, box-shadow .12s; }
.card:hover { transform: translateY(-2px); border-color: #4a5468; box-shadow: 0 8px 22px rgba(0,0,0,.35); }
.card.sel { border-color: var(--blue); box-shadow: 0 0 0 2px rgba(79,140,255,.45); }
.card.approved { border-color: rgba(47,191,113,.55); }
.card.rejected { opacity: .62; }
.card.rejected:hover { opacity: 1; }
.thumb { position: relative; aspect-ratio: 1080 / 2350; background: #121418 center/cover no-repeat; cursor: zoom-in; overflow: hidden; }
.zs .thumb { aspect-ratio: 9 / 16; }
.thumb img { width: 100%; height: 100%; object-fit: cover; object-position: center top; display: block; }
.thumb .ph { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px; color: var(--weak); font-size: 11px; text-align: center; padding: 10px; background: repeating-linear-gradient(45deg, #15171b, #15171b 10px, #181a1f 10px, #181a1f 20px); }
.thumb .ph b { font-size: 26px; color: #3b4252; }
.badge { position: absolute; top: 8px; left: 8px; display: flex; gap: 4px; flex-wrap: wrap; max-width: calc(100% - 50px); }
.badge .pill { backdrop-filter: blur(4px); background: rgba(20,22,26,.78); }
.score { position: absolute; top: 8px; right: 8px; min-width: 34px; height: 22px; padding: 0 6px; border-radius: 11px; font-size: 11px; font-weight: 700; display: flex; align-items: center; justify-content: center; background: rgba(20,22,26,.8); border: 1px solid var(--line); }
.score.hi { color: #84e6ae; border-color: rgba(47,191,113,.5); } .score.mid { color: #ffd08a; border-color: rgba(242,169,59,.5); } .score.lo { color: #ff9f9d; border-color: rgba(239,83,80,.5); }
.check { position: absolute; bottom: 8px; left: 8px; width: 22px; height: 22px; border-radius: 6px; border: 2px solid rgba(255,255,255,.55); background: rgba(0,0,0,.35); display: flex; align-items: center; justify-content: center; color: #fff; font-size: 13px; cursor: pointer; opacity: 0; transition: opacity .12s; }
.card:hover .check, .card.sel .check, .board.selecting .check { opacity: 1; }
.card.sel .check { background: var(--blue2); border-color: var(--blue2); }
.meta { padding: 8px 10px 6px; display: flex; flex-direction: column; gap: 4px; min-height: 52px; }
.meta .nm { font-weight: 600; font-size: 12px; line-height: 1.35; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.meta .id { font-size: 10.5px; color: var(--weak); font-family: ui-monospace, Consolas, monospace; }
.meta .tags { display: flex; gap: 3px; flex-wrap: wrap; }
.meta .tags span { font-size: 10px; padding: 0 6px; border-radius: 8px; background: var(--panel2); color: var(--muted); }
.meta .er { font-size: 10.5px; color: #ffb37a; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.cacts { display: grid; grid-template-columns: 1fr 1fr auto auto; gap: 4px; padding: 0 8px 8px; }
.cacts.hid { grid-template-columns: 1fr auto auto; }
.card.hidden { opacity: .7; } .card.hidden:hover { opacity: 1; }
.cacts button { height: 26px; padding: 0 6px; justify-content: center; font-size: 11px; }
.zs .cacts { grid-template-columns: 1fr 1fr; } .zs .cacts .play, .zs .cacts .del { display: none; } .zs .cacts.hid { grid-template-columns: 1fr; } .zs .meta .tags { display: none; }
.empty { margin: 40px auto; text-align: center; color: var(--muted); max-width: 420px; line-height: 1.7; }
.empty .big { font-size: 44px; color: #3b4252; }
.pager { display: flex; align-items: center; justify-content: center; gap: 4px; padding: 6px 14px 16px; flex-wrap: wrap; }
.pager button { min-width: 30px; height: 30px; padding: 0 8px; justify-content: center; }
.pager button.on { background: var(--blue2); border-color: var(--blue2); color: #fff; font-weight: 700; }
.pager .dots { color: var(--weak); padding: 0 4px; }
.pager .info { margin-left: 10px; }
.modal { position: fixed; inset: 0; background: rgba(8,9,12,.72); backdrop-filter: blur(3px); display: flex; align-items: center; justify-content: center; padding: 18px; z-index: 50; }
.sheet { width: min(1040px, 100%); height: min(760px, 100%); background: var(--panel); border: 1px solid var(--line); border-radius: 14px; display: grid; grid-template-columns: minmax(220px, 36%) 1fr; overflow: hidden; box-shadow: 0 20px 60px rgba(0,0,0,.5); }
.shot { background: #101215; display: flex; align-items: center; justify-content: center; padding: 14px; min-height: 0; }
.shot img { max-width: 100%; max-height: 100%; border-radius: 10px; box-shadow: 0 6px 24px rgba(0,0,0,.6); }
.shot .noimg { color: var(--weak); }
.info { padding: 14px; display: flex; flex-direction: column; gap: 10px; min-height: 0; overflow: hidden; }
.dname { font-size: 15px; font-weight: 700; }
.dbody { overflow-y: auto; display: flex; flex-direction: column; gap: 10px; padding-right: 4px; min-height: 0; flex: 1; }
.sec { background: var(--bg); border: 1px solid var(--line); border-radius: 9px; padding: 10px; display: flex; flex-direction: column; gap: 6px; }
.sec h4 { margin: 0; font-size: 11.5px; color: var(--muted); font-weight: 600; text-transform: uppercase; letter-spacing: .4px; }
.sec ul { margin: 0; padding-left: 18px; line-height: 1.55; }
.sec pre { margin: 0; max-height: 320px; overflow: auto; font-size: 10.5px; line-height: 1.5; white-space: pre-wrap; word-break: break-all; font-family: ui-monospace, Consolas, monospace; color: #c9d1e0; }
.kv { display: grid; grid-template-columns: auto 1fr; gap: 3px 12px; font-size: 11.5px; }
.kv span:nth-child(odd) { color: var(--muted); }
.sev-blocker { color: #ff8a87; } .sev-major { color: #ffc56b; } .sev-minor { color: var(--muted); }
.k { font-size: 9.5px; padding: 0 4px; border-radius: 3px; border: 1px solid currentColor; opacity: .7; }
.toast { position: fixed; bottom: 18px; left: 50%; transform: translateX(-50%); background: #2b3140; border: 1px solid #44506a; color: var(--text); padding: 8px 14px; border-radius: 8px; box-shadow: 0 8px 24px rgba(0,0,0,.45); z-index: 60; max-width: 80%; }
.bsheet { width: min(760px, 100%); max-height: min(780px, 100%); background: var(--panel); border: 1px solid var(--line); border-radius: 14px; display: flex; flex-direction: column; gap: 12px; padding: 16px; overflow: hidden; box-shadow: 0 20px 60px rgba(0,0,0,.5); }
.bfoot { padding-top: 10px; border-top: 1px solid var(--line); flex-wrap: wrap; }
.btbl { width: 100%; border-collapse: collapse; font-size: 11.5px; }
.btbl td { padding: 3px 6px; border-bottom: 1px solid var(--line); }
.btbl td.sz { text-align: right; color: var(--muted); white-space: nowrap; }
.btbl label { display: inline-flex; align-items: center; gap: 6px; color: var(--text); font-size: 11.5px; cursor: pointer; }
.bids { display: flex; flex-wrap: wrap; gap: 4px; max-height: 84px; overflow-y: auto; }
.bids span { font-size: 10.5px; padding: 1px 7px; border-radius: 8px; background: var(--panel2); color: var(--muted); font-family: ui-monospace, Consolas, monospace; }
.bmsg { display: flex; align-items: flex-start; gap: 8px; padding: 7px 9px; border-radius: 8px; line-height: 1.5; }
.bmsg.e { background: rgba(239,83,80,.1); border: 1px solid rgba(239,83,80,.35); color: #ffb0ae; }
.bmsg.w { background: rgba(242,169,59,.08); border: 1px solid rgba(242,169,59,.3); color: #ffd59a; }
.bmsg.o { background: rgba(47,191,113,.08); border: 1px solid rgba(47,191,113,.3); color: #9be8bc; }
.bmsg > span { flex: 1; }
.bmsg button { height: 24px; font-size: 11px; flex: none; }
.bguide { margin: 0; padding-left: 18px; line-height: 1.7; color: var(--muted); }
.bguide b { color: var(--text); font-weight: 600; }
.bprog { display: flex; flex-direction: column; gap: 6px; }
.bprog pre { margin: 0; max-height: 150px; overflow: auto; font-size: 10.5px; line-height: 1.5; white-space: pre-wrap; font-family: ui-monospace, Consolas, monospace; color: #c9d1e0; background: #15171a; border: 1px solid var(--line); border-radius: 7px; padding: 6px 8px; }
@media (max-width: 760px) { .sheet { grid-template-columns: 1fr; grid-template-rows: 40% 1fr; } .tools { flex-direction: column; align-items: stretch; } }
`;

function esc(t) { return String(t == null ? '' : t).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
function load() { try { return JSON.parse(localStorage.getItem(STORE) || '{}'); } catch (e) { return {}; } }
function save(v) { try { localStorage.setItem(STORE, JSON.stringify(v)); } catch (e) { /* bỏ qua */ } }
function mb(n) { return (n / 1048576).toFixed(2) + ' MB'; }
function scoreCls(s) { return s >= 80 ? 'hi' : s >= 60 ? 'mid' : 'lo'; }
function ago(iso) {
    if (!iso) return '';
    const s = (Date.now() - new Date(iso).getTime()) / 1000;
    if (s < 60) return 'vừa xong';
    if (s < 3600) return Math.floor(s / 60) + ' phút trước';
    if (s < 86400) return Math.floor(s / 3600) + ' giờ trước';
    return new Date(iso).toLocaleDateString();
}

module.exports = Editor.Panel.define({
    template,
    style,
    $: {
        root: '.board', game: '#game', proj: '#proj', runPill: '#runPill', refresh: '#refresh', shootMissing: '#shootMissing', shootAll: '#shootAll', trash: '#trash', factory: '#factory', batch: '#batch',
        tabs: '#tabs', q: '#q', job: '#job', sort: '#sort', size: '#size', zoom: '#zoom',
        selbar: '#selbar', selN: '#selN', selOk: '#selOk', selNo: '#selNo', selPending: '#selPending', selShoot: '#selShoot', selBatch: '#selBatch', selUnhide: '#selUnhide', selDel: '#selDel', selAll: '#selAll', selNone: '#selNone',
        bmodal: '#bmodal', bBody: '#bBody', bClose: '#bClose', bBuildPanel: '#bBuildPanel', bRecheck: '#bRecheck', bOpenOut: '#bOpenOut', bStop: '#bStop', bRun: '#bRun',
        task: '#task', taskFill: '#taskFill', taskTxt: '#taskTxt', err: '#err', grid: '#grid', empty: '#empty', pager: '#pager',
        modal: '#modal', dImg: '#dImg', dNoImg: '#dNoImg', dName: '#dName', dSub: '#dSub', dPrev: '#dPrev', dNext: '#dNext', dClose: '#dClose',
        dOk: '#dOk', dNo: '#dNo', dPlay: '#dPlay', dApply: '#dApply', dVariant: '#dVariant', dFile: '#dFile', dUnhide: '#dUnhide', dDel: '#dDel', dNote: '#dNote', dBody: '#dBody', toast: '#toast',
    },
    methods: {
        q() { return { project: this.project, status: this.status, q: this.$.q.value.trim(), job: this.$.job.value, sort: this.$.sort.value, size: +this.$.size.value, page: this.page }; },
        persist() { save({ status: this.status, sort: this.$.sort.value, size: this.$.size.value, zoom: this.zoom }); },
        toast(t) {
            const el = this.$.toast;
            el.textContent = t; el.classList.remove('cf-hidden');
            clearTimeout(this._toastT); this._toastT = setTimeout(() => el.classList.add('cf-hidden'), 2600);
        },
        async reload(keepPage) {
            const $ = this.$;
            try {
                const p = await req('get-project');
                this.project = p.project;
                if (!keepPage) this.page = this.page || 1;
                const r = await req('board-page', this.q());
                if (!r.ok) { $.err.textContent = r.error; $.grid.innerHTML = ''; return; }
                $.err.textContent = '';
                this.data = r;
                this.page = r.page;
                this.renderAll();
            } catch (e) { $.err.textContent = 'Lỗi: ' + (e && e.message || e); }
        },
        renderAll() {
            const $ = this.$, r = this.data;
            $.game.textContent = r.game + ' · Creative Board';
            $.proj.textContent = r.project + (r.editorOpen ? '  ·  đang mở trong editor' : '');
            $.runPill.classList.toggle('cf-hidden', !r.running);
            $.runPill.textContent = r.running ? '● Job ' + r.runningJob + ' đang chạy' : '';
            $.tabs.innerHTML = Object.entries(STATUS).filter(([k]) => k !== 'hidden' || r.counts.hidden || this.status === 'hidden').map(([k, s]) => '<button data-s="' + k + '" class="' + (this.status === k ? 'on' : '') + '">' + s.label + ' <span class="c">' + (r.counts[k] || 0) + '</span></button>').join('');
            const jobs = ['<option value="">Mọi job</option>'].concat(r.jobs.map((j) => '<option' + ($.job.value === j ? ' selected' : '') + '>' + esc(j) + '</option>'));
            $.job.innerHTML = jobs.join('');
            $.trash.disabled = !r.counts.rejected;
            $.shootAll.disabled = $.shootMissing.disabled = !r.counts.all;
            $.batch.textContent = '📦 Build hàng loạt' + (r.counts.approved ? ' (' + r.counts.approved + ')' : '');
            this.renderGrid();
            this.renderPager();
            this.renderTask(r.task);
        },
        renderGrid() {
            const $ = this.$, r = this.data;
            const items = r.items;
            if (!items.length) {
                $.grid.innerHTML = '';
                $.empty.classList.remove('cf-hidden');
                $.empty.innerHTML = r.counts.all
                    ? '<div class="big">⌕</div>Không có creative nào khớp bộ lọc.'
                    : '<div class="big">✦</div><b>Chưa có creative nào.</b><br>Mở <b>Creative Factory</b>, viết yêu cầu (ví dụ "6 level mới khó dần") rồi bấm Tạo creative.' + (r.hasContract ? '' : '<br><span class="cf-muted">Job đầu tiên sẽ data hoá game (hợp đồng JSON + creative gốc).</span>');
                return;
            }
            $.empty.classList.add('cf-hidden');
            const sel = this.sel;
            $.grid.innerHTML = items.map((it) => {
                const badges = ['<span class="pill ' + it.status + '">' + STATUS[it.status].label + '</span>'];
                if (it.hidden) badges.unshift('<span class="pill">Đã ẩn</span>');
                if (it.baseline) badges.push('<span class="pill info">Gốc</span>');
                if (r.active === it.id) badges.push('<span class="pill info">Đang dùng</span>');
                const img = it.thumbUrl ? '<img loading="lazy" src="' + it.thumbUrl + '">' : '<div class="ph"><b>▦</b>' + (it.status === 'error' ? 'Lỗi, chưa có ảnh' : 'Chưa có thumbnail') + '</div>';
                return '<div class="card ' + it.status + (it.hidden ? ' hidden' : '') + (sel.has(it.id) ? ' sel' : '') + '" data-id="' + it.id + '">' +
                    '<div class="thumb" data-act="open">' + img +
                    '<div class="badge">' + badges.join('') + '</div>' +
                    (it.score != null ? '<div class="score ' + scoreCls(it.score) + '" title="Điểm người duyệt AI">' + it.score + '</div>' : '') +
                    '<div class="check" data-act="sel">' + (sel.has(it.id) ? '✓' : '') + '</div></div>' +
                    '<div class="meta"><div class="nm" title="' + esc(it.name) + '">' + esc(it.name) + '</div>' +
                    '<div class="id">' + it.id + (it.job ? ' · ' + esc(it.job) : '') + ' · ' + ago(it.created) + '</div>' +
                    (it.tags.length ? '<div class="tags">' + it.tags.slice(0, 4).map((t) => '<span>' + esc(t) + '</span>').join('') + '</div>' : '') +
                    (it.error ? '<div class="er" title="' + esc(it.error) + '">⚠ ' + esc(it.error) + '</div>' : '') + '</div>' +
                    (it.hidden
                        ? '<div class="cacts hid"><button data-act="unhide" title="Đưa trở lại board">↺ Hiện lại</button>'
                        : '<div class="cacts">' +
                        (it.status === 'approved'
                            ? '<button class="ghost" data-act="unapprove" title="Bỏ duyệt: về Chờ duyệt">↺ Bỏ duyệt</button>'
                            : '<button class="ok" data-act="approved" title="Duyệt">✔ Duyệt</button>') +
                        '<button class="bad" data-act="rejected" title="Loại"' + (it.status === 'rejected' ? ' disabled' : '') + '>✖ Loại</button>') +
                    '<button class="play icon" data-act="play" title="Chơi thử">▶</button>' +
                    '<button class="del icon ghost" data-act="del" title="Xoá…">🗑</button></div></div>';
            }).join('');
            this.renderSel();
        },
        renderPager() {
            const $ = this.$, r = this.data;
            if (r.pages <= 1) { $.pager.innerHTML = r.total ? '<span class="cf-muted info">' + r.total + ' creative</span>' : ''; return; }
            const p = r.page, n = r.pages, list = [];
            const add = (i) => list.push('<button data-p="' + i + '" class="' + (i === p ? 'on' : '') + '">' + i + '</button>');
            list.push('<button data-p="' + Math.max(1, p - 1) + '"' + (p === 1 ? ' disabled' : '') + '>‹</button>');
            const pages = new Set([1, n, p - 1, p, p + 1, p - 2, p + 2].filter((i) => i >= 1 && i <= n));
            let prev = 0;
            for (const i of [...pages].sort((a, b) => a - b)) { if (i - prev > 1) list.push('<span class="dots">…</span>'); add(i); prev = i; }
            list.push('<button data-p="' + Math.min(n, p + 1) + '"' + (p === n ? ' disabled' : '') + '>›</button>');
            list.push('<span class="cf-muted info">Trang ' + p + '/' + n + ' · ' + r.total + ' creative</span>');
            $.pager.innerHTML = list.join('');
        },
        renderSel() {
            const $ = this.$, n = this.sel.size;
            $.selbar.classList.toggle('cf-hidden', !n);
            $.root.classList.toggle('selecting', !!n);
            $.selN.textContent = 'Đã chọn ' + n;
            const onHidden = this.status === 'hidden';
            $.selUnhide.classList.toggle('cf-hidden', !onHidden);
            for (const b of [$.selOk, $.selNo, $.selPending]) b.classList.toggle('cf-hidden', onHidden);
        },
        renderTask(t) {
            const $ = this.$;
            if (!t) { $.task.classList.add('cf-hidden'); return; }
            $.task.classList.toggle('cf-hidden', !t.running && Date.now() - (this._taskSeen || 0) > 6000);
            const pct = t.total ? Math.round(t.done / t.total * 100) : 0;
            $.taskFill.style.width = (t.running ? pct : 100) + '%';
            if (t.kind === 'batch') $.taskTxt.textContent = t.running ? 'Đang build hàng loạt ' + t.done + '/' + t.total + ' file' : 'Build hàng loạt: ' + t.ok + '/' + t.total + ' file' + (t.error ? ' · ' + t.error : '');
            else $.taskTxt.textContent = t.running ? 'Đang chụp thumbnail ' + t.done + '/' + t.total : 'Đã chụp ' + t.ok + '/' + t.total + (t.error ? ' · ' + t.error : '');
            if (t.kind === 'batch') this.renderBatchTask(t);
            if (t.running) { this._taskSeen = Date.now(); clearTimeout(this._taskT); this._taskT = setTimeout(() => this.pollTask(), 1200); }
        },
        async pollTask() {
            const t = await req('board-task');
            const wasRunning = this._taskRunning;
            this._taskRunning = !!(t && t.running);
            this.renderTask(t);
            if (wasRunning && !this._taskRunning) {
                this.reload(true);
                if (t && t.kind === 'batch') this.toast(t.error ? '⚠ Build hàng loạt: ' + t.error : '📦 Xong ' + t.ok + ' file → ' + t.out);
            }
        },
        async setStatus(ids, status) {
            if (!ids.length) return;
            const note = this.detailId && ids.length === 1 && ids[0] === this.detailId ? this.$.dNote.value : undefined;
            const r = await req('board-set', { project: this.project, ids, status, note });
            if (!r.ok) { this.toast('⚠ ' + r.error); return; }
            this.toast((status === 'approved' ? '✔ Đã duyệt ' : status === 'rejected' ? '✖ Đã loại ' : '↺ Về chờ duyệt ') + ids.length + ' creative');
            await this.reload(true);
        },
        /**
         * Xoá creative: hỏi chỉ xoá khỏi board (file giữ nguyên, hiện lại được ở tab "Đã ẩn") hay xoá hẳn file.
         * Trả về true nếu đã xoá.
         */
        async removeCreatives(ids) {
            if (!ids.length) return false;
            const items = (this.data && this.data.items) || [];
            const d = this.detail;
            const info = (id) => items.find((x) => x.id === id) || (d && d.id === id ? { id, name: d.json.name, baseline: d.baseline, hidden: !!(d.board || {}).hidden } : { id });
            const list = ids.map(info);
            const who = ids.length === 1 ? ids[0] + (list[0].name && list[0].name !== ids[0] ? ' "' + list[0].name + '"' : '') : ids.length + ' creative';
            const allHidden = list.every((x) => x.hidden);
            const base = list.filter((x) => x.baseline).map((x) => x.id);
            const active = this.data && ids.includes(this.data.active) ? this.data.active : '';
            const HIDE = 'Chỉ xoá khỏi board', DEL = 'Xoá hoàn toàn';
            const buttons = allHidden ? [DEL, 'Huỷ'] : [HIDE, DEL, 'Huỷ'];
            const c = await Editor.Dialog.info('Xoá ' + who + '?', {
                title: 'Xoá creative',
                detail: (allHidden ? '' : '• ' + HIDE + ': ẩn khỏi Creative Board và Build hàng loạt, JSON + thumbnail vẫn nằm trong creatives/. Hiện lại ở tab "Đã ẩn".\n') +
                    '• ' + DEL + ': xoá hẳn creatives/levels/<id>.json và thumbnail, không hoàn tác được.' +
                    (base.length ? '\n\nCreative gốc (' + base.join(', ') + ') không xoá hoàn toàn được.' : '') +
                    (active ? '\n\n' + active + ' đang áp dụng trong scene: active.json giữ nguyên.' : ''),
                buttons, default: buttons.length - 1, cancel: buttons.length - 1,
            });
            const pick = c ? buttons[c.response] : '';
            if (pick === HIDE) {
                const r = await req('board-hide', { project: this.project, ids, hidden: true });
                if (!r.ok) { this.toast('⚠ ' + r.error); return false; }
                for (const id of ids) this.sel.delete(id);
                this.toast('Đã xoá ' + r.n + ' creative khỏi board (file giữ nguyên, xem ở tab "Đã ẩn")');
                await this.reload(true);
                return r.n > 0;
            }
            if (pick !== DEL) return false;
            const sure = await Editor.Dialog.warn('Xoá hẳn ' + who + '? Không hoàn tác được.', { title: DEL, buttons: ['Xoá hẳn', 'Huỷ'], default: 1, cancel: 1 });
            if (!sure || sure.response !== 0) return false;
            const r = await req('board-delete', { project: this.project, ids });
            if (!r.ok) { this.toast('⚠ ' + r.error); return false; }
            for (const id of r.deleted) this.sel.delete(id);
            this.toast('🗑 Đã xoá hẳn ' + r.deleted.length + ' creative' + (r.skipped.length ? ' · bỏ qua ' + r.skipped.map((x) => x.id + ' (' + x.reason + ')').join(', ') : ''));
            await this.reload(true);
            return r.deleted.length > 0;
        },
        async unhide(ids) {
            if (!ids.length) return;
            const r = await req('board-hide', { project: this.project, ids, hidden: false });
            if (!r.ok) { this.toast('⚠ ' + r.error); return; }
            for (const id of ids) this.sel.delete(id);
            this.toast('↺ Đã đưa ' + r.n + ' creative trở lại board');
            await this.reload(true);
        },
        async shoot(which) {
            const r = await req('board-render', { project: this.project, which });
            if (!r.ok) { this.toast('⚠ ' + r.error); return; }
            if (!r.n) { this.toast('Không có creative cần chụp'); return; }
            this.toast('Đang chụp ' + r.n + ' thumbnail…');
            this._taskRunning = true;
            this.pollTask();
        },
        async play(id) {
            this.toast('Đang mở ' + id + '…');
            const r = await req('board-play', { project: this.project, id });
            if (!r.ok) this.toast('⚠ ' + r.error);
        },
        // ------------------------------------------------ build hàng loạt
        /** ids = null → mọi creative đã duyệt; mảng → đúng các id đó. */
        async openBatch(ids) {
            this.bt = { ids: ids && ids.length ? ids : null, from: '', out: '', off: new Set(), res: null, outTouched: false };
            this.$.bmodal.classList.remove('cf-hidden');
            this.$.bmodal.focus();
            this.$.bOpenOut.classList.add('cf-hidden');
            const t = await req('board-task');
            this._lastBatch = t && t.kind === 'batch' ? t : null;
            await this.batchCheck();
        },
        closeBatch() { this.$.bmodal.classList.add('cf-hidden'); },
        async batchCheck() {
            const bt = this.bt;
            const r = await req('board-batch-check', { project: this.project, from: bt.from, ids: bt.ids, out: bt.outTouched ? bt.out : '' });
            bt.res = r;
            if (r.from) bt.from = r.from;
            if (!bt.outTouched && r.out) bt.out = r.out;
            this.renderBatch();
        },
        batchChannels() {
            const r = this.bt.res || {};
            return (r.channels || []).filter((c) => !this.bt.off.has(c));
        },
        renderBatch() {
            const $ = this.$, bt = this.bt, r = bt.res || { errors: [], warnings: [] };
            const secs = [];
            // 1. creative
            const ids = r.ids || [];
            secs.push('<div class="sec"><h4>1 · Creative ' + (bt.ids ? 'đang chọn' : 'đã duyệt') + ' · ' + ids.length + '</h4>' +
                (ids.length ? '<div class="bids">' + ids.map((id) => '<span>' + esc(id) + '</span>').join('') + '</div>'
                    : '<div class="cf-muted">Không có creative nào.' + (bt.ids ? '' : ' Bấm ✔ Duyệt các bản muốn xuất, hoặc chọn nhiều rồi bấm "Build bản đã chọn".') + '</div>') +
                ((r.skipped || []).length ? '<div class="warn-t cf-small">Bỏ qua (JSON lỗi): ' + r.skipped.map((x) => esc(x.id) + ' (' + esc(x.reason) + ')').join(' · ') + '</div>' : '') + '</div>');
            // 2. bản build gốc
            const cands = r.candidates || [];
            const opts = cands.map((c) => '<option value="' + esc(c.dir) + '"' + (c.dir === r.from ? ' selected' : '') + '>' + esc(c.dir) + ' · ' + c.files + ' file · ' + new Date(c.builtAt).toLocaleString() + '</option>');
            if (r.from && !cands.some((c) => c.dir === r.from)) opts.unshift('<option value="' + esc(r.from) + '" selected>' + esc(r.from) + '</option>');
            const files = r.files || [];
            secs.push('<div class="sec"><h4>2 · Bản build gốc' + (r.builtAt ? ' · build lúc ' + new Date(r.builtAt).toLocaleString() : '') + '</h4>' +
                '<div class="cf-row"><select id="bFrom" class="grow" style="min-width:0">' + (opts.length ? opts.join('') : '<option value="">(chưa có bản build nào trong build/playable)</option>') + '</select><button id="bPick">Chọn thư mục…</button></div>' +
                (files.length ? '<table class="btbl">' + files.map((f) => '<tr><td><label><input type="checkbox" data-ch="' + esc(f.channel) + '"' + (bt.off.has(f.channel) ? '' : ' checked') + '> <b>' + esc(f.channel) + '</b></label></td><td class="cf-muted">' + esc(f.name) + '</td><td class="sz">' + mb(f.size) + '</td></tr>').join('') + '</table>' : '') +
                '<ol class="bguide"><li><b>Build panel → Web Mobile</b>: Name, store link iOS / Android, chọn các mạng (chip), MD5 Cache tắt → <b>Build</b> (một lần).</li>' +
                '<li>Quay lại đây, <b>Kiểm lại</b> rồi bấm <b>Build</b>: mỗi creative × mỗi mạng ra một file.</li></ol></div>');
            // 3. kiểm tra
            const msgs = [];
            for (const e of r.errors || []) {
                let act = '';
                if (e.code === 'runtime') act = '<button data-bact="runtime">⤒ Cập nhật runtime</button>';
                else if (e.code === 'rebuild' || e.code === 'nobuild') act = '<button data-bact="build">⚙ Mở Build panel</button>';
                msgs.push('<div class="bmsg e"><span>✖ ' + esc(e.msg) + '</span>' + act + '</div>');
            }
            for (const w of r.warnings || []) msgs.push('<div class="bmsg w"><span>⚠ ' + esc(w) + '</span></div>');
            if (r.ok && !(r.warnings || []).length) msgs.push('<div class="bmsg o"><span>✔ Sẵn sàng: bản gốc có CreativeLoader v2, creative hợp lệ.</span></div>');
            secs.push('<div class="sec"><h4>3 · Kiểm tra</h4>' + msgs.join('') + '</div>');
            // 4. kết quả
            const chs = this.batchChannels();
            const n = ids.length * chs.length;
            secs.push('<div class="sec"><h4>4 · Kết quả · ' + n + ' file</h4>' +
                '<div class="cf-row"><input id="bOut" class="grow" value="' + esc(bt.out) + '" title="Thư mục kết quả (xoá và ghi lại mỗi lần build hàng loạt)"><button id="bPickOut">Chọn…</button></div>' +
                '<div class="cf-muted cf-small">Mỗi mạng một thư mục: <code>&lt;thư mục&gt;/&lt;Mạng&gt;/&lt;Mạng&gt;_&lt;Tên&gt;_&lt;id&gt;.html | .zip</code>, kèm <code>pcf-batch.json</code> (danh sách creative, dung lượng). Thư mục này bị xoá và ghi lại mỗi lần build.</div>' +
                '<div class="bprog cf-hidden" id="bProg"><div class="bar"><div class="fill" id="bFill"></div><span id="bTxt"></span></div><pre id="bLog"></pre></div></div>');
            $.bBody.innerHTML = secs.join('');
            $.bRun.textContent = n ? 'Build ' + ids.length + ' creative × ' + chs.length + ' mạng' : 'Build';
            $.bRun.disabled = !r.ok || !n || !!(this._lastBatch && this._lastBatch.running);
            if (this._lastBatch) this.renderBatchTask(this._lastBatch);
        },
        renderBatchTask(t) {
            this._lastBatch = t;
            const $ = this.$;
            if ($.bmodal.classList.contains('cf-hidden')) return;
            const box = $.bBody.querySelector('#bProg');
            if (!box) return;
            box.classList.remove('cf-hidden');
            const pct = t.total ? Math.round(t.done / t.total * 100) : 0;
            box.querySelector('#bFill').style.width = (t.running ? pct : 100) + '%';
            box.querySelector('#bTxt').textContent = t.running ? t.done + '/' + t.total + ' file' : (t.error ? '⚠ ' + t.error : '✔ Xong ' + t.ok + '/' + t.total + ' file');
            box.querySelector('#bLog').textContent = (t.log || []).join('\n');
            $.bStop.classList.toggle('cf-hidden', !t.running);
            $.bOpenOut.classList.toggle('cf-hidden', !!t.running || !t.out);
            const r = this.bt && this.bt.res;
            $.bRun.disabled = !!t.running || !(r && r.ok && r.ids.length && this.batchChannels().length);
        },
        async batchRun() {
            const bt = this.bt;
            const r = await req('board-batch-run', { project: this.project, from: bt.from, ids: bt.ids, channels: this.batchChannels(), out: bt.out });
            if (!r.ok) { this.toast('⚠ ' + r.error); return; }
            this.renderBatchTask({ kind: 'batch', running: true, total: r.total, done: 0, ok: 0, out: r.out, log: [] });
            const box = this.$.bBody.querySelector('#bProg');
            if (box) box.scrollIntoView({ block: 'nearest' });
            this._taskRunning = true;
            this.pollTask();
        },
        // ------------------------------------------------ chi tiết
        async openDetail(id) {
            const $ = this.$;
            this.detailId = id;
            const r = await req('board-creative', { project: this.project, id });
            if (!r.ok) { this.toast('⚠ ' + r.error); return; }
            this.detail = r;
            const wasOpen = !$.modal.classList.contains('cf-hidden');
            $.modal.classList.remove('cf-hidden');
            if (!wasOpen || !$.modal.contains(document.activeElement)) $.modal.focus();
            $.dImg.src = r.thumbUrl || '';
            $.dImg.classList.toggle('cf-hidden', !r.thumbUrl);
            $.dNoImg.classList.toggle('cf-hidden', !!r.thumbUrl);
            const c = r.json, b = r.board || {}, st = b.status || 'pending';
            $.dName.innerHTML = esc(c.name || id) + ' <span class="pill ' + st + '">' + STATUS[st].label + '</span>' + (r.baseline ? ' <span class="pill info">Gốc</span>' : '') + (r.active ? ' <span class="pill info">Đang dùng</span>' : '');
            $.dSub.textContent = id + (c.base ? ' · dựa trên ' + c.base : '') + ((c.source && c.source.job) ? ' · ' + c.source.job : '') + (c.created ? ' · ' + new Date(c.created).toLocaleString() : '');
            // đã duyệt → nút thành "Bỏ duyệt" (về Chờ duyệt)
            $.dOk.innerHTML = st === 'approved' ? '↺ Bỏ duyệt <span class="k">A</span>' : '✔ Duyệt <span class="k">A</span>';
            $.dOk.classList.toggle('ok', st !== 'approved');
            $.dOk.classList.toggle('ghost', st === 'approved');
            $.dNo.disabled = st === 'rejected';
            $.dNote.value = b.note || '';
            $.dUnhide.classList.toggle('cf-hidden', !b.hidden);
            const rv = b.review || {};
            const secs = [];
            if (b.score != null || rv.summary) {
                secs.push('<div class="sec"><h4>Đánh giá AI' + (b.score != null ? ' · <span class="' + (b.score >= 80 ? 'ok-t' : b.score >= 60 ? 'warn-t' : 'bad-t') + '">' + b.score + '/100</span>' : '') + (rv.verdict ? ' · ' + (rv.verdict === 'pass' ? '<span class="ok-t">đạt</span>' : '<span class="bad-t">chưa đạt</span>') : '') + '</h4>' +
                    '<div class="kv">' + (rv.prompt_match != null ? '<span>Khớp yêu cầu</span><span>' + rv.prompt_match + '%</span>' : '') + (rv.rules_ok != null ? '<span>Giữ luật cốt lõi</span><span>' + (rv.rules_ok ? '<span class="ok-t">có</span>' : '<span class="bad-t">không</span>') + '</span>' : '') + (rv.playable != null ? '<span>Chơi được</span><span>' + (rv.playable ? '<span class="ok-t">có</span>' : '<span class="bad-t">không</span>') + '</span>' : '') + '</div>' +
                    (rv.summary ? '<div>' + esc(rv.summary) + '</div>' : '') +
                    ((rv.issues || []).length ? '<ul>' + rv.issues.map((i) => '<li class="sev-' + esc(i.severity) + '">[' + esc(i.severity) + '] ' + esc(i.description) + (i.fix_hint ? ' <span class="cf-muted">→ ' + esc(i.fix_hint) + '</span>' : '') + '</li>').join('') + '</ul>' : '') + '</div>');
            }
            const v = r.validation || { errors: [], warnings: [] };
            if (b.error || v.errors.length || v.warnings.length) {
                secs.push('<div class="sec"><h4>Kiểm tra JSON / chạy thử</h4>' + (b.error ? '<div class="warn-t">⚠ ' + esc(b.error) + '</div>' : '') +
                    (v.errors.length ? '<ul>' + v.errors.map((e) => '<li class="bad-t">' + esc(e) + '</li>').join('') + '</ul>' : '') +
                    (v.warnings.length ? '<ul>' + v.warnings.map((e) => '<li class="cf-muted">' + esc(e) + '</li>').join('') + '</ul>' : '') + '</div>');
            }
            const sum = [];
            if (c.tags && c.tags.length) sum.push('<span>Tag</span><span>' + c.tags.map(esc).join(', ') + '</span>');
            if (c.params) sum.push('<span>Tham số</span><span>' + Object.entries(c.params).map(([k, o]) => esc(k) + ': ' + Object.entries(o || {}).map(([a, x]) => esc(a) + '=' + esc(JSON.stringify(x))).join(', ')).join(' · ') + '</span>');
            if (c.skin) sum.push('<span>Skin</span><span>' + Object.entries(c.skin).map(([k, o]) => esc(k) + ' → ' + esc(Object.entries(o || {}).map(([a, x]) => a + ' ' + (typeof x === 'string' ? x : JSON.stringify(x))).join(', '))).join(' · ') + '</span>');
            if (c.features) sum.push('<span>Feature</span><span>' + Object.entries(c.features).map(([k, x]) => esc(k) + '=' + esc(JSON.stringify(x))).join(', ') + '</span>');
            if (c.palette) sum.push('<span>Màu</span><span>' + Object.entries(c.palette).map(([k, x]) => '<span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:' + esc(x) + ';vertical-align:middle"></span> ' + esc(k)).join('&nbsp; ') + '</span>');
            if (sum.length) secs.push('<div class="sec"><h4>Thay đổi so với gốc</h4><div class="kv">' + sum.join('') + '</div></div>');
            if (c.notes) secs.push('<div class="sec"><h4>Ghi chú của AI</h4><div>' + esc(c.notes) + '</div></div>');
            if (c.source && c.source.prompt) secs.push('<div class="sec"><h4>Yêu cầu của job</h4><div style="white-space:pre-wrap">' + esc(c.source.prompt) + '</div></div>');
            secs.push('<div class="sec"><details><summary>JSON</summary><pre style="margin-top:6px">' + esc(JSON.stringify(c, null, 2)) + '</pre></details></div>');
            $.dBody.innerHTML = secs.join('');
            $.dBody.scrollTop = 0;
        },
        closeDetail() { this.$.modal.classList.add('cf-hidden'); this.detailId = ''; },
        stepDetail(d) {
            const items = this.data.items, i = items.findIndex((x) => x.id === this.detailId);
            const n = items[i + d];
            if (n) this.openDetail(n.id);
        },
        async detailRemove() {
            const id = this.detailId;
            const items = this.data.items, i = items.findIndex((x) => x.id === id);
            const next = (items[i + 1] || items[i - 1] || {}).id;
            if (!(await this.removeCreatives([id]))) return;
            if (next && this.data.items.some((x) => x.id === next)) this.openDetail(next);
            else this.closeDetail();
        },
        async toggleApprove() {
            const st = ((this.detail && this.detail.board) || {}).status || 'pending';
            if (st !== 'approved') return this.detailStatus('approved');
            // bỏ duyệt: ở lại creative này, không nhảy sang cái kế tiếp
            const id = this.detailId;
            await this.setStatus([id], 'pending');
            if (this.data.items.some((x) => x.id === id)) this.openDetail(id); else this.closeDetail();
        },
        async detailStatus(status) {
            const id = this.detailId;
            const items = this.data.items, i = items.findIndex((x) => x.id === id);
            const next = (items[i + 1] || items[i - 1] || {}).id;
            await this.setStatus([id], status);
            // duyệt nhanh: sang creative kế tiếp của trang
            const still = this.data.items.some((x) => x.id === id);
            if (next && this.data.items.some((x) => x.id === next)) this.openDetail(next);
            else if (still) this.openDetail(id);
            else this.closeDetail();
        },
    },
    ready() {
        const $ = this.$;
        const v = load();
        this.status = v.status || 'all';
        this.zoom = v.zoom || 'm';
        if (v.sort) $.sort.value = v.sort;
        if (v.size) $.size.value = v.size;
        this.sel = new Set();
        this.page = 1;
        const setZoom = (z) => { this.zoom = z; $.grid.className = 'grid z' + z; for (const b of $.zoom.querySelectorAll('button')) b.classList.toggle('on', b.dataset.v === z); };
        setZoom(this.zoom);

        $.tabs.addEventListener('click', (e) => { const b = e.target.closest('button'); if (!b) return; this.status = b.dataset.s; this.page = 1; this.sel.clear(); this.persist(); this.reload(); });
        $.q.addEventListener('input', () => { clearTimeout(this._qT); this._qT = setTimeout(() => { this.page = 1; this.reload(); }, 250); });
        for (const k of ['job', 'sort', 'size']) $[k].addEventListener('change', () => { this.page = 1; this.persist(); this.reload(); });
        $.zoom.addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) { setZoom(b.dataset.v); this.persist(); } });
        $.pager.addEventListener('click', (e) => { const b = e.target.closest('button[data-p]'); if (!b || b.disabled) return; this.page = +b.dataset.p; this.reload(true); $.grid.scrollIntoView(); });
        $.grid.addEventListener('click', (e) => {
            const card = e.target.closest('.card'); if (!card) return;
            const id = card.dataset.id;
            const actEl = e.target.closest('[data-act]');
            const act = actEl ? actEl.dataset.act : '';
            if (act === 'sel' || (e.ctrlKey || e.metaKey || e.shiftKey)) {
                if (this.sel.has(id)) this.sel.delete(id); else this.sel.add(id);
                card.classList.toggle('sel', this.sel.has(id));
                card.querySelector('.check').textContent = this.sel.has(id) ? '✓' : '';
                this.renderSel();
                return;
            }
            if (act === 'approved' || act === 'rejected') this.setStatus([id], act);
            else if (act === 'unapprove') this.setStatus([id], 'pending');
            else if (act === 'play') this.play(id);
            else if (act === 'del') this.removeCreatives([id]);
            else if (act === 'unhide') this.unhide([id]);
            else if (act === 'open') this.openDetail(id);
        });
        $.selOk.addEventListener('click', () => { const ids = [...this.sel]; this.sel.clear(); this.setStatus(ids, 'approved'); });
        $.selNo.addEventListener('click', () => { const ids = [...this.sel]; this.sel.clear(); this.setStatus(ids, 'rejected'); });
        $.selPending.addEventListener('click', () => { const ids = [...this.sel]; this.sel.clear(); this.setStatus(ids, 'pending'); });
        $.selShoot.addEventListener('click', () => { const ids = [...this.sel]; this.sel.clear(); this.renderGrid(); this.shoot(ids); });
        $.selBatch.addEventListener('click', () => this.openBatch([...this.sel]));
        $.selDel.addEventListener('click', () => this.removeCreatives([...this.sel]));
        $.selUnhide.addEventListener('click', () => this.unhide([...this.sel]));
        $.batch.addEventListener('click', () => this.openBatch(null));
        // build hàng loạt
        $.bClose.addEventListener('click', () => this.closeBatch());
        $.bmodal.addEventListener('click', (e) => { if (e.target === $.bmodal) this.closeBatch(); });
        $.bmodal.tabIndex = -1;
        $.bmodal.addEventListener('keydown', (e) => { if (e.key === 'Escape') { this.closeBatch(); e.preventDefault(); } });
        $.bRecheck.addEventListener('click', () => this.batchCheck());
        $.bBuildPanel.addEventListener('click', () => req('open-build-panel'));
        $.bRun.addEventListener('click', () => this.batchRun());
        $.bStop.addEventListener('click', () => req('board-batch-stop'));
        $.bOpenOut.addEventListener('click', () => { const o = (this._lastBatch && this._lastBatch.out) || (this.bt && this.bt.out); if (o) req('open-path', o); });
        $.bBody.addEventListener('change', (e) => {
            const el = e.target;
            if (el.id === 'bFrom') { this.bt.from = el.value; this.batchCheck(); }
            else if (el.id === 'bOut') { this.bt.out = el.value.trim(); this.bt.outTouched = !!this.bt.out; this.batchCheck(); }
            else if (el.dataset && el.dataset.ch) { if (el.checked) this.bt.off.delete(el.dataset.ch); else this.bt.off.add(el.dataset.ch); this.renderBatch(); }
        });
        $.bBody.addEventListener('click', async (e) => {
            const b = e.target.closest('button'); if (!b) return;
            if (b.id === 'bPick' || b.id === 'bPickOut') {
                const isFrom = b.id === 'bPick';
                const r = await Editor.Dialog.select({ title: isFrom ? 'Thư mục bản build playable (có <Kênh>_<Tên>.html / .zip)' : 'Thư mục kết quả', path: (isFrom ? this.bt.from : this.bt.out) || this.project, type: 'directory' });
                const f = r && !r.canceled && r.filePaths && r.filePaths[0];
                if (!f) return;
                if (isFrom) this.bt.from = f; else { this.bt.out = f; this.bt.outTouched = true; }
                this.batchCheck();
            } else if (b.dataset.bact === 'runtime') {
                const c = await Editor.Dialog.info('Chép runtime Creative mới (CreativeLoader v2: nhận JSON creative ở bản release) vào assets/7.Scripts/Creative?\nScene và creative không đổi. Sau đó cần Build lại một lần ở Build panel.', { buttons: ['Cập nhật', 'Huỷ'], default: 0, cancel: 1 });
                if (!c || c.response !== 0) return;
                const r = await req('board-update-runtime', { project: this.project });
                this.toast(r.ok ? (r.written.length ? '⤒ Đã cập nhật ' + r.written.length + ' file runtime: Build lại một lần ở Build panel' : 'Runtime đã mới nhất') : '⚠ ' + r.error);
                this.batchCheck();
            } else if (b.dataset.bact === 'build') req('open-build-panel');
        });
        $.selAll.addEventListener('click', () => { for (const it of this.data.items) this.sel.add(it.id); this.renderGrid(); });
        $.selNone.addEventListener('click', () => { this.sel.clear(); this.renderGrid(); });
        $.refresh.addEventListener('click', () => this.reload(true));
        $.shootMissing.addEventListener('click', () => this.shoot('missing'));
        $.shootAll.addEventListener('click', () => this.shoot('all'));
        $.factory.addEventListener('click', () => Editor.Message.send(PKG, 'open-panel'));
        $.trash.addEventListener('click', async () => {
            const n = this.data.counts.rejected;
            const c = await Editor.Dialog.info('Chuyển ' + n + ' creative bị loại (JSON + thumbnail) vào creatives/_trash/?\nVẫn khôi phục được bằng cách chép ngược lại.', { buttons: ['Dọn', 'Huỷ'], default: 0, cancel: 1 });
            if (!c || c.response !== 0) return;
            const r = await req('board-trash', { project: this.project });
            this.toast(r.ok ? 'Đã dọn ' + r.moved + ' creative' : '⚠ ' + r.error);
            this.reload();
        });
        // chi tiết
        $.dClose.addEventListener('click', () => this.closeDetail());
        $.modal.addEventListener('click', (e) => { if (e.target === $.modal) this.closeDetail(); });
        $.dPrev.addEventListener('click', () => this.stepDetail(-1));
        $.dNext.addEventListener('click', () => this.stepDetail(1));
        $.dOk.addEventListener('click', () => this.toggleApprove());
        $.dNo.addEventListener('click', () => this.detailStatus('rejected'));
        $.dPlay.addEventListener('click', () => this.play(this.detailId));
        $.dApply.addEventListener('click', async () => {
            const r = await req('board-apply', { project: this.project, id: this.detailId });
            this.toast(r.ok ? '⤓ Đã áp dụng ' + this.detailId + ' vào active.json: Build như thường để xuất playable' : '⚠ ' + r.error);
            if (r.ok) this.reload(true).then(() => this.openDetail(this.detailId));
        });
        $.dVariant.addEventListener('click', async () => {
            await req('set-prefill', { baseOn: this.detailId });
            Editor.Message.send(PKG, 'open-panel');
            this.toast('Creative Factory: "Dựa trên" = ' + this.detailId + '. Viết yêu cầu biến thể rồi bấm Tạo.');
        });
        $.dDel.addEventListener('click', () => this.detailRemove());
        $.dUnhide.addEventListener('click', async () => { const id = this.detailId; await this.unhide([id]); this.openDetail(id); });
        $.dFile.addEventListener('click', () => this.detail && req('open-path', this.detail.file));
        $.dNote.addEventListener('change', () => {
            const b = (this.detail && this.detail.board) || {};
            req('board-set', { project: this.project, ids: [this.detailId], status: b.status || 'pending', note: $.dNote.value });
        });
        $.modal.tabIndex = -1;
        $.modal.addEventListener('keydown', (e) => {
            if (e.target && /INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) return;
            if (e.key === 'Escape') this.closeDetail();
            else if (e.key === 'ArrowLeft') this.stepDetail(-1);
            else if (e.key === 'ArrowRight') this.stepDetail(1);
            else if (e.key === 'a' || e.key === 'A') this.toggleApprove();
            else if (e.key === 'r' || e.key === 'R') this.detailStatus('rejected');
            else if (e.key === 'Delete') this.detailRemove();
            else return;
            e.preventDefault();
        });
        this.reload();
        // tự làm mới khi job AI đang chạy (creative mới xuất hiện dần)
        this._auto = setInterval(() => { if (this.data && this.data.running && $.modal.classList.contains('cf-hidden')) this.reload(true); }, 8000);
        this.pollTask();
    },
    close() {
        clearInterval(this._auto);
        clearTimeout(this._taskT);
        clearTimeout(this._qT);
    },
});
