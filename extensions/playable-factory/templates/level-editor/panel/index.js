'use strict';
/*
 * Panel Level Editor: chọn level, vẽ lưới + object lên canvas, sửa bằng chuột, xem/sửa JSON, lưu.
 * Mọi chuyển đổi JSON ↔ lưới làm ở main.js qua adapter.js của game.
 */
const req = (m, ...a) => Editor.Message.request('level-editor', m, ...a);

const template = `
<div class="le" tabindex="0">
  <div class="bar">
    <select id="file"></select>
    <button id="reload" title="Đọc lại file từ đĩa">Tải lại</button>
    <button id="save" title="Ctrl+S">Lưu</button>
    <button id="undo" title="Ctrl+Z">Hoàn tác</button>
    <button id="dup">Nhân bản</button>
    <button id="create">Level mới</button>
    <span id="dirty" class="dirty"></span>
  </div>
  <div class="bar">
    <label><input type="radio" name="mode" id="mPaint" checked> Tô ô</label>
    <label><input type="radio" name="mode" id="mObj"> Object</label>
    <span id="chips" class="chips"></span>
  </div>
  <div class="bar">
    Cột <input id="cols" type="number" min="1" max="200">
    Hàng <input id="rows" type="number" min="1" max="200">
    <button id="resize">Đổi kích thước</button>
    <span id="info" class="muted"></span>
  </div>
  <div id="wrap" class="wrap"><canvas id="cv"></canvas></div>
  <div id="status" class="muted">Chuột trái: tô / thêm / kéo object · chuột phải: tẩy / xoá object</div>
  <div id="errors" class="errors"></div>
  <details id="jsonBox">
    <summary>JSON level</summary>
    <textarea id="json" spellcheck="false"></textarea>
    <button id="applyJson">Áp dụng JSON</button>
  </details>
</div>`;

const style = `
.le{display:flex;flex-direction:column;height:100%;padding:6px;box-sizing:border-box;gap:4px;outline:none;font-size:12px}
.bar{display:flex;flex-wrap:wrap;align-items:center;gap:6px}
.bar select{min-width:160px}
.bar input[type=number]{width:52px}
button{cursor:pointer}
.chips{display:flex;flex-wrap:wrap;gap:4px}
.chip{display:inline-flex;align-items:center;gap:4px;padding:2px 6px;border:1px solid #555;border-radius:3px;cursor:pointer;user-select:none}
.chip.on{border-color:#4aa3ff;box-shadow:0 0 0 1px #4aa3ff inset}
.chip i{display:inline-block;width:12px;height:12px;border-radius:2px;border:1px solid #0006}
.wrap{flex:1;min-height:200px;position:relative;background:#151515;border:1px solid #333}
.wrap canvas{position:absolute;left:0;top:0;width:100%;height:100%}
.muted{opacity:.7}
.dirty{color:#f0ad4e}
.errors{color:#ff6b6b;white-space:pre-wrap;max-height:80px;overflow:auto}
textarea{width:100%;height:180px;box-sizing:border-box;font-family:Consolas,monospace;font-size:11px}
`;

module.exports = Editor.Panel.define({
    template,
    style,
    $: {
        root: '.le', file: '#file', reload: '#reload', save: '#save', undo: '#undo', dup: '#dup', create: '#create', dirty: '#dirty',
        mPaint: '#mPaint', mObj: '#mObj', chips: '#chips', cols: '#cols', rows: '#rows', resize: '#resize', info: '#info',
        wrap: '#wrap', cv: '#cv', status: '#status', errors: '#errors', json: '#json', applyJson: '#applyJson',
    },

    async ready() {
        const $ = this.$;
        const S = this.S = { name: '', level: null, grid: null, palette: [], objectTypes: [], snap: 1, sel: 0, selType: 0, undo: [], dirty: false, mode: 'paint', drag: null, painting: false, editVer: 0 };
        const palKey = (v) => JSON.stringify(v);

        const setDirty = (d) => { S.dirty = d; $.dirty.textContent = d ? '● chưa lưu' : ''; };
        const showErrors = (e) => { $.errors.textContent = (e || []).length ? '⚠ ' + e.join('\n⚠ ') : ''; };
        const fail = (r) => { if (r && !r.ok) { $.errors.textContent = '✗ ' + r.error; return true; } return false; };

        const chips = () => {
            const list = S.mode === 'paint' ? S.palette.map((p) => ({ color: p.color, label: p.label != null ? p.label : String(p.value) }))
                : S.objectTypes.map((t) => ({ color: t.color, label: t.label || t.type }));
            const on = S.mode === 'paint' ? S.sel : S.selType;
            $.chips.innerHTML = list.length ? list.map((c, i) => `<span class="chip${i === on ? ' on' : ''}" data-i="${i}"><i style="background:${c.color}"></i>${String(c.label).replace(/</g, '&lt;')}</span>`).join('')
                : '<span class="muted">' + (S.mode === 'paint' ? 'adapter chưa có palette' : 'adapter chưa có objectTypes') + '</span>';
        };
        $.chips.addEventListener('click', (e) => {
            const c = e.target.closest('.chip'); if (!c) return;
            if (S.mode === 'paint') S.sel = +c.dataset.i; else S.selType = +c.dataset.i;
            chips();
        });
        $.mPaint.addEventListener('change', () => { S.mode = 'paint'; chips(); });
        $.mObj.addEventListener('change', () => { S.mode = 'obj'; chips(); });

        // ---------- vẽ ----------
        const layout = () => {
            const g = S.grid, W = $.cv.width, H = $.cv.height;
            if (!g || !g.cols || !g.rows) return null;
            const cell = Math.min(W / g.cols, H / g.rows) * 0.96;
            return { cell, ox: (W - cell * g.cols) / 2, oy: (H - cell * g.rows) / 2 };
        };
        const draw = () => {
            const c = $.cv.getContext('2d'), W = $.cv.width, H = $.cv.height;
            c.fillStyle = '#151515'; c.fillRect(0, 0, W, H);
            const L = layout(); if (!L) return;
            const g = S.grid, { cell, ox, oy } = L;
            const pal = new Map(S.palette.map((p) => [palKey(p.value), p]));
            c.textAlign = 'center'; c.textBaseline = 'middle'; c.font = Math.max(9, cell * 0.3) + 'px sans-serif';
            for (let y = 0; y < g.rows; y++) for (let x = 0; x < g.cols; x++) {
                const v = g.cells[y] ? g.cells[y][x] : undefined;
                const p = pal.get(palKey(v));
                c.fillStyle = p ? p.color : (v === undefined ? '#151515' : '#555');
                c.fillRect(ox + x * cell, oy + y * cell, cell, cell);
                if (!p && v !== undefined) { c.fillStyle = '#fff'; c.fillText(String(v).slice(0, 4), ox + (x + 0.5) * cell, oy + (y + 0.5) * cell); }
            }
            c.strokeStyle = 'rgba(255,255,255,.15)'; c.lineWidth = 1; c.beginPath();
            for (let x = 0; x <= g.cols; x++) { c.moveTo(ox + x * cell + 0.5, oy); c.lineTo(ox + x * cell + 0.5, oy + g.rows * cell); }
            for (let y = 0; y <= g.rows; y++) { c.moveTo(ox, oy + y * cell + 0.5); c.lineTo(ox + g.cols * cell, oy + y * cell + 0.5); }
            c.stroke();
            const types = new Map(S.objectTypes.map((t) => [t.type, t]));
            for (const o of g.objects) {
                const t = types.get(o.type) || { color: '#fff', label: o.type };
                const px = ox + (o.x + 0.5) * cell, py = oy + (o.y + 0.5) * cell, r = cell * 0.36;
                c.beginPath(); c.arc(px, py, r, 0, Math.PI * 2); c.fillStyle = t.color; c.fill();
                c.lineWidth = 2; c.strokeStyle = S.drag && S.drag.o === o ? '#4aa3ff' : '#000a'; c.stroke();
                c.fillStyle = '#000'; c.font = Math.max(8, cell * 0.22) + 'px sans-serif';
                c.fillText(String(t.label || o.type).slice(0, 3), px, py);
            }
        };
        const fit = () => {
            const r = $.wrap.getBoundingClientRect(), d = window.devicePixelRatio || 1;
            $.cv.width = Math.max(1, Math.round(r.width * d)); $.cv.height = Math.max(1, Math.round(r.height * d));
            draw();
        };
        this.ro = new ResizeObserver(fit); this.ro.observe($.wrap);

        // ---------- dữ liệu ----------
        const applyLoaded = (r) => {
            S.level = r.level; S.grid = r.grid;
            if (r.palette) { S.palette = r.palette; S.objectTypes = r.objectTypes; S.snap = r.snap; }
            S.sel = Math.min(S.sel, Math.max(0, S.palette.length - 1)); S.selType = Math.min(S.selType, Math.max(0, S.objectTypes.length - 1));
            $.cols.value = S.grid.cols; $.rows.value = S.grid.rows;
            $.info.textContent = S.grid.info || '';
            $.json.value = JSON.stringify(S.level, null, 2);
            showErrors(r.errors); chips(); draw();
        };
        const compose = async () => {
            const ver = ++S.editVer;
            const r = await req('compose', S.grid, S.level);
            if (ver !== S.editVer || fail(r)) return;
            S.level = r.level; $.json.value = JSON.stringify(S.level, null, 2); showErrors(r.errors);
        };
        const edited = () => { setDirty(true); draw(); compose(); };
        const pushUndo = () => { S.undo.push(JSON.stringify(S.grid)); if (S.undo.length > 80) S.undo.shift(); };

        const askDiscard = async () => {
            if (!S.dirty) return true;
            try {
                const r = await Editor.Dialog.warn('Level "' + S.name + '" chưa lưu. Bỏ thay đổi?', { buttons: ['Bỏ thay đổi', 'Huỷ'], cancel: 1 });
                return r.response === 0;
            } catch (e) { return window.confirm('Bỏ thay đổi chưa lưu?'); }
        };
        const open = async (name) => {
            const r = await req('load', name);
            if (fail(r)) return;
            S.name = name; S.undo = []; setDirty(false); applyLoaded(r);
            $.status.textContent = 'Đã mở ' + name;
        };
        const refreshList = async (select) => {
            const r = await req('list');
            if (fail(r)) return;
            $.file.innerHTML = r.files.map((f) => `<option>${f}</option>`).join('') || '<option value="">(chưa có level)</option>';
            if (!r.files.length) { $.status.textContent = 'Không có level trong ' + r.dir; return; }
            const pick = select && r.files.includes(select) ? select : (r.files.includes(S.name) ? S.name : r.files[0]);
            $.file.value = pick;
            await open(pick);
        };

        $.file.addEventListener('change', async () => {
            if (!(await askDiscard())) { $.file.value = S.name; return; }
            await open($.file.value);
        });
        $.reload.addEventListener('click', async () => { if (await askDiscard()) await refreshList(S.name); });
        const save = async () => {
            if (!S.name || !S.level) return;
            await compose();
            const r = await req('save', S.name, S.level);
            if (fail(r)) return;
            setDirty(false); showErrors(r.errors);
            $.status.textContent = 'Đã lưu ' + S.name + (r.errors.length ? ' (còn ' + r.errors.length + ' cảnh báo)' : '');
        };
        $.save.addEventListener('click', save);
        const undo = () => { if (!S.undo.length) return; S.grid = JSON.parse(S.undo.pop()); $.cols.value = S.grid.cols; $.rows.value = S.grid.rows; edited(); };
        $.undo.addEventListener('click', undo);
        $.dup.addEventListener('click', async () => {
            if (!S.level) return;
            await compose();
            const r = await req('create', S.level);
            if (fail(r)) return;
            setDirty(false); await refreshList(r.name); $.status.textContent = 'Đã tạo ' + r.name + ' (bản sao)';
        });
        $.create.addEventListener('click', async () => {
            if (!(await askDiscard())) return;
            const r = await req('create', null, +$.cols.value || 6, +$.rows.value || 6);
            if (fail(r)) return;
            setDirty(false); await refreshList(r.name); $.status.textContent = 'Đã tạo ' + r.name;
        });
        $.resize.addEventListener('click', () => {
            if (!S.grid) return;
            const cols = Math.max(1, Math.min(200, +$.cols.value | 0)), rows = Math.max(1, Math.min(200, +$.rows.value | 0));
            if (cols === S.grid.cols && rows === S.grid.rows) return;
            pushUndo();
            const empty = S.palette.length ? S.palette[0].value : 0;
            if (S.grid.cells.length) S.grid.cells = Array.from({ length: rows }, (_, y) => Array.from({ length: cols }, (_, x) => (S.grid.cells[y] && S.grid.cells[y][x] !== undefined ? S.grid.cells[y][x] : empty)));
            S.grid.cols = cols; S.grid.rows = rows;
            edited();
        });
        $.applyJson.addEventListener('click', async () => {
            const r = await req('parse', $.json.value);
            if (fail(r)) return;
            pushUndo(); applyLoaded(r); setDirty(true); $.status.textContent = 'Đã áp dụng JSON (chưa lưu)';
        });
        $.root.addEventListener('keydown', (e) => {
            if (!(e.ctrlKey || e.metaKey) || e.target === $.json) return;
            if (e.key === 'z') { e.preventDefault(); undo(); } else if (e.key === 's') { e.preventDefault(); save(); }
        });

        // ---------- chuột ----------
        const at = (e) => {
            const L = layout(); if (!L) return null;
            const r = $.cv.getBoundingClientRect(), d = window.devicePixelRatio || 1;
            const px = (e.clientX - r.left) * d, py = (e.clientY - r.top) * d;
            const fx = (px - L.ox) / L.cell - 0.5, fy = (py - L.oy) / L.cell - 0.5;
            return { px, py, fx, fy, x: Math.round(fx), y: Math.round(fy), L };
        };
        const inside = (p) => p && p.x >= 0 && p.y >= 0 && p.x < S.grid.cols && p.y < S.grid.rows;
        const snap = (v) => (S.snap > 0 ? Math.round(v / S.snap) * S.snap : Math.round(v * 100) / 100);
        const hit = (p) => {
            for (let i = S.grid.objects.length - 1; i >= 0; i--) {
                const o = S.grid.objects[i];
                if (Math.hypot(o.x - p.fx, o.y - p.fy) <= 0.4) return o;
            }
            return null;
        };
        const paint = (p, right) => {
            if (!inside(p) || !S.grid.cells.length || !S.palette.length) return false;
            const v = right ? S.palette[0].value : S.palette[S.sel].value;
            const row = S.grid.cells[p.y];
            if (!row || palKey(row[p.x]) === palKey(v)) return false;
            row[p.x] = JSON.parse(JSON.stringify(v));
            return true;
        };
        $.cv.addEventListener('contextmenu', (e) => e.preventDefault());
        $.cv.addEventListener('mousedown', (e) => {
            const p = at(e); if (!p) return;
            $.root.focus();
            const right = e.button === 2;
            if (S.mode === 'paint') {
                pushUndo(); S.painting = { right, changed: paint(p, right) }; draw();
            } else {
                const o = hit(p);
                if (right) { if (o) { pushUndo(); S.grid.objects.splice(S.grid.objects.indexOf(o), 1); edited(); } return; }
                if (o) { pushUndo(); S.drag = { o, moved: false }; draw(); return; }
                const t = S.objectTypes[S.selType];
                if (!t) return;
                pushUndo(); S.grid.objects.push({ type: t.type, x: snap(p.fx), y: snap(p.fy) }); edited();
            }
        });
        this.onMove = (e) => {
            const p = at(e);
            if (p && inside(p) && S.grid) {
                const v = S.grid.cells[p.y] ? S.grid.cells[p.y][p.x] : undefined;
                $.status.textContent = `ô (${p.x}, ${p.y})` + (v !== undefined ? ' = ' + JSON.stringify(v) : '') + (S.name ? ' · ' + S.name : '');
            }
            if (!p) return;
            if (S.painting) { if (paint(p, S.painting.right)) { S.painting.changed = true; draw(); } }
            else if (S.drag) {
                const nx = snap(p.fx), ny = snap(p.fy);
                if (nx !== S.drag.o.x || ny !== S.drag.o.y) { S.drag.o.x = nx; S.drag.o.y = ny; S.drag.moved = true; draw(); }
            }
        };
        this.onUp = () => {
            if (S.painting) { const ch = S.painting.changed; S.painting = false; if (ch) edited(); else S.undo.pop(); }
            if (S.drag) { const mv = S.drag.moved; S.drag = null; if (mv) edited(); else { S.undo.pop(); draw(); } }
        };
        window.addEventListener('mousemove', this.onMove);
        window.addEventListener('mouseup', this.onUp);

        chips();
        await refreshList();
    },

    close() {
        if (this.ro) this.ro.disconnect();
        window.removeEventListener('mousemove', this.onMove);
        window.removeEventListener('mouseup', this.onUp);
    },
});
