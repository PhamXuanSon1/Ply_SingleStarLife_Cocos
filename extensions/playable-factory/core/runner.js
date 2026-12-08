'use strict';
/*
 * Pipeline của Playable Factory:
 *   prepare  → copy base sang project mới (base chỉ đọc), git init, chép tool vào .factory/tools
 *   video    → tách frame / contact sheet / audio (nếu có video)
 *   detect   → tools/unity-port/detect-input.sh cho APK và project Unity (nếu có)
 *   analyze  → Claude: thu bằng chứng, viết PORT_NOTES.md + .factory/spec.md (checklist L/V/A/T)
 *   build    → Claude: dựng 1 level trên project mới, tự build + playtest
 *   verify   → Claude (phiên mới, độc lập): chấm theo checklist + nguồn gốc → JSON
 *   fix      → Claude (tiếp phiên build): sửa theo issue → quay lại verify, tối đa N vòng
 *   learn    → Claude: rút kinh nghiệm, sửa bản copy skill trong .factory/learn/skills → tool chép về thư viện skills/
 *   finalize → .factory/REPORT.md, ghi lịch sử vào skills/pf-port-playbook/history.md
 * Trạng thái lưu ở <out>/.factory/state.json để bấm Export lại là chạy tiếp từ giai đoạn dở.
 */
const fs = require('fs');
const path = require('path');
const U = require('./util');
const guard = require('./guard');
const { extractVideo } = require('./media');
const { runClaude, buildSettings, stopChild, usageVerdict } = require('./claude');
const { extractHtml } = require('./html');
const sources = require('./sources');

/** Đóng trình duyệt headless (playtest / shoot) và tiến trình Cocos build (cocos-build.js) bị bỏ lại: AI chạy với timeout, phiên bị dừng… Không bao giờ ném lỗi. */
function reapBrowsers(log) {
    try {
        const r = require('../tools/reap').reapAll();
        if ((r.profiles || r.cocos) && log) log('Đã dọn tiến trình thừa: ' + r.profiles + ' trình duyệt headless, ' + r.cocos + ' tiến trình Cocos build.');
    } catch (e) { /* bỏ qua */ }
}

const ROOT = path.join(__dirname, '..');
const SKILLS = process.env.PF_SKILLS_DIR || path.join(ROOT, 'skills'); // biến môi trường chỉ để test
const SKILL_DIR_RE = /^pf-[a-z0-9][a-z0-9-]*$/;
const SKILL_MAX_LINES = 200;      // AI được dặn giữ mỗi SKILL.md dưới mức này
const SKILL_HARD_LINES = 260;     // vượt thì tool từ chối chép về
const FIXED_RE = /<!-- PF:FIXED-START[\s\S]*?<!-- PF:FIXED-END -->/g;
const EFFORTS = ['low', 'medium', 'high', 'xhigh', 'max'];

const PHASES = [
    { id: 'prepare', label: 'Chuẩn bị project mới', from: 0, to: 4 },
    { id: 'video', label: 'Tách video gameplay', from: 4, to: 7 },
    { id: 'html', label: 'Tách playable HTML mẫu', from: 7, to: 9 },
    { id: 'detect', label: 'Nhận dạng APK / project Unity', from: 9, to: 11 },
    { id: 'analyze', label: 'AI phân tích game gốc', from: 11, to: 33 },
    { id: 'build', label: 'AI dựng gameplay, màu, âm thanh', from: 33, to: 70 },
    { id: 'verify', label: 'AI kiểm tra & sửa tới khi khớp', from: 70, to: 94 },
    { id: 'learn', label: 'AI rút kinh nghiệm, cập nhật skill', from: 94, to: 98 },
    { id: 'finalize', label: 'Tổng kết', from: 98, to: 100 },
];

const VERIFY_SCHEMA = {
    type: 'object',
    properties: {
        passed: { type: 'boolean' },
        logic_match_percent: { type: 'number' },
        visual_match_percent: { type: 'number' },
        audio_match_percent: { type: 'number' },
        timing_match_percent: { type: 'number' },
        checklist: {
            type: 'array',
            items: {
                type: 'object',
                properties: { id: { type: 'string' }, status: { type: 'string', enum: ['pass', 'fail', 'unverified'] }, note: { type: 'string' } },
                required: ['id', 'status'],
            },
        },
        issues: {
            type: 'array',
            items: {
                type: 'object',
                properties: {
                    severity: { type: 'string', enum: ['blocker', 'major', 'minor'] },
                    area: { type: 'string', enum: ['logic', 'visual', 'audio', 'timing', 'build', 'rules', 'data', 'ui', 'request'] },
                    checklist_id: { type: 'string' },
                    description: { type: 'string' },
                    evidence: { type: 'string' },
                    fix_hint: { type: 'string' },
                },
                required: ['severity', 'area', 'description'],
            },
        },
        summary: { type: 'string' },
    },
    required: ['passed', 'logic_match_percent', 'visual_match_percent', 'audio_match_percent', 'timing_match_percent', 'issues', 'summary'],
};

/** Đường dẫn dán từ Explorer / terminal: bỏ nháy, khoảng trắng, dấu / cuối. */
function cleanPath(p) {
    let s = String(p || '').trim().replace(/^["']+|["']+$/g, '').trim();
    if (/^file:\/\//i.test(s)) { try { s = require('url').fileURLToPath(s); } catch (e) { /* giữ nguyên */ } }
    if (s.length > 3) s = s.replace(/[\\/]+$/, '');
    return s;
}

/** Kiểm tra cấu hình trước khi chạy. Trả về danh sách lỗi (rỗng = hợp lệ). */
function validate(o) {
    o = Object.assign({}, o);
    for (const k of ['video', 'apk', 'unity', 'html', 'out', 'base']) o[k] = cleanPath(o[k]);
    const err = [];
    const has = (p) => p && fs.existsSync(p);
    if (!o.video && !o.apk && !o.unity && !o.html) err.push('Cần ít nhất một đầu vào: video, APK, project Unity hoặc playable HTML.');
    if (o.html && !has(o.html)) err.push('Không thấy file playable HTML: ' + o.html);
    if (o.html && has(o.html) && !/\.(html?|zip)$/i.test(o.html)) err.push('Playable HTML phải là file .html, .htm hoặc .zip.');
    if (o.video && !has(o.video)) err.push('Không thấy file video: ' + o.video);
    if (o.apk && !has(o.apk)) err.push('Không thấy file APK: ' + o.apk);
    if (o.unity && !has(o.unity)) err.push('Không thấy thư mục Unity: ' + o.unity);
    if (o.unity && has(o.unity) && !fs.statSync(o.unity).isDirectory()) err.push('Project Unity phải là thư mục.');
    if (!o.model) err.push('Chưa chọn model AI.');
    if (!o.effort) err.push('Chưa chọn effort.');
    if (!o.name) err.push('Chưa đặt tên game.');
    if (!o.out) err.push('Chưa chọn thư mục project mới.');
    if (o.out) {
        if (U.isInside(o.out, o.base) || U.isInside(o.base, o.out)) err.push('Thư mục project mới không được nằm trong project base (hoặc chứa base). Chọn thư mục khác, ví dụ cạnh base.');
        if (o.unity && (U.isInside(o.out, o.unity) || U.isInside(o.unity, o.out))) err.push('Thư mục project mới không được nằm trong / chứa thư mục Unity đầu vào.');
        for (const f of [o.video, o.apk, o.html]) if (f && U.isInside(f, o.out)) err.push('File đầu vào không được nằm trong thư mục project mới: ' + f);
    }
    return err;
}

/** Thư mục đích đã có gì? → 'new' | 'resume' | 'busy' */
function inspectOutput(out) {
    if (!out || !fs.existsSync(out) || U.isDirEmpty(out)) return { kind: 'new' };
    const st = U.readJson(path.join(out, '.factory', 'state.json'), null);
    if (st && st.tool === 'playable-factory') return { kind: 'resume', done: Object.keys(st.done || {}), built: !!(st.done && st.done.build), rounds: (st.rounds || []).length, name: st.opts && st.opts.name, opts: st.opts || {}, requests: st.requests || [] };
    return { kind: 'busy' };
}

class Job {
    constructor(opts) {
        this.o = Object.assign({ maxRounds: 3 }, opts);
        for (const k of ['video', 'apk', 'unity', 'html', 'out', 'base']) this.o[k] = cleanPath(this.o[k]);
        for (const k of ['video', 'apk', 'unity', 'html']) if (this.o[k]) this.o[k] = U.longPath(this.o[k]);
        this.o.out = U.longPath(this.o.out);
        this.o.base = U.longPath(this.o.base);
        this.child = null;
        this.stopped = false;
        this.lastUsage = null; // rate_limit_info mới nhất của Claude
        this.listeners = [];
        this.s = {
            status: 'idle', phase: '', phaseLabel: '', percent: 0, message: '', error: '', warning: '',
            startedAt: 0, endedAt: 0, cost: 0, rounds: [], logs: [], out: this.o.out, report: '', requests: [], sources: null, mode: this.o.mode || 'export',
        };
        this.fac = path.join(this.o.out, '.factory');
        this.statePath = path.join(this.fac, 'state.json');
        this.logPath = path.join(this.fac, 'logs', 'factory.log');
    }

    onChange(fn) { this.listeners.push(fn); }
    changed() { for (const f of this.listeners) { try { f(this.s); } catch (e) { /* bỏ qua */ } } }

    log(line) {
        const t = new Date().toTimeString().slice(0, 8);
        const l = t + ' ' + line;
        this.s.logs.push(l);
        this.s.logCount = (this.s.logCount || 0) + 1;
        if (this.s.logs.length > 600) this.s.logs.splice(0, this.s.logs.length - 600);
        try { fs.mkdirSync(path.dirname(this.logPath), { recursive: true }); fs.appendFileSync(this.logPath, l + '\n'); } catch (e) { /* chưa có thư mục */ }
        this.changed();
    }

    setPhase(id, extra) {
        const base = PHASES.find((x) => x.id === id);
        const m = this.phaseMap && this.phaseMap[id];
        const p = m ? Object.assign({}, base, { from: m[0], to: m[1] }) : base;
        this.cur = p;
        this.s.phase = id;
        this.s.phaseLabel = p.label + (extra ? ' · ' + extra : '');
        this.s.percent = Math.max(this.s.percent, p.from);
        this.s.message = '';
        this.log('== ' + this.s.phaseLabel);
    }

    /** pct: 0–100 trong giai đoạn hiện tại (hoặc trong khoảng con [a,b] của giai đoạn). */
    progress(pct, msg, sub) {
        const p = this.cur;
        const [a, b] = sub || [p.from, p.to];
        const v = a + (b - a) * Math.max(0, Math.min(100, pct)) / 100;
        this.s.percent = Math.max(this.s.percent, Math.min(p.to, Math.round(v * 10) / 10));
        if (msg) this.s.message = msg;
        this.changed();
    }

    stop() {
        this.stopped = true;
        stopChild(this.child);
        this.log('Đang dừng theo yêu cầu…');
    }

    checkStop() { if (this.stopped) throw new Error('__stopped__'); }

    saveState() {
        this.st.cost = this.s.cost;
        this.st.rounds = this.s.rounds;
        U.writeJson(this.statePath, this.st);
    }

    markDone(id) { this.st.done[id] = new Date().toISOString(); this.saveState(); }

    async git(args) {
        return U.run('git', args, { cwd: this.o.out, timeout: 120000 });
    }

    async commit(msg) {
        await this.git(['add', '-A']);
        const ident = this.gitIdent || [];
        const r = await this.git([...ident, 'commit', '-q', '-m', msg]);
        if (r.code === 0) this.log('git commit: ' + msg);
    }

    /** Base có bị đổi không (so với lúc bắt đầu)? Đổi thì dừng. */
    checkBase(after) {
        const d = guard.diff(this.baseSnap, guard.snapshot(this.o.base, this.baseSkip));
        if (!d.count) return;
        const list = [...d.added.map((x) => '+ ' + x), ...d.changed.map((x) => '~ ' + x), ...d.removed.map((x) => '- ' + x)].slice(0, 30);
        throw new Error('Project base đã thay đổi trong lúc chạy (' + after + '):\n' + list.join('\n') +
            '\nTool đã dừng để bảo vệ base. Nếu thay đổi do bạn thao tác trong editor thì bấm Export lại để chạy tiếp; nếu không, khôi phục bằng git trong project base.');
    }

    prompt(file, vars) {
        const read = (f) => fs.readFileSync(path.join(ROOT, 'prompts', f), 'utf8');
        let s = read('common.md') + '\n\n---\n\n' + read(file);
        const all = Object.assign({}, this.vars, vars || {});
        s = s.replace(/\{\{(\w+)\}\}/g, (m, k) => (all[k] != null ? String(all[k]) : m));
        return s;
    }

    async claude(phaseId, promptText, extra = {}) {
        // Không mở thêm lần gọi nào khi hạn mức gói đã tới ngưỡng
        const why = usageVerdict(this.lastUsage);
        if (why) throw new Error('Dừng để không vượt hạn mức gói: ' + why + '. Chờ hạn mức reset rồi bấm Export lại để chạy tiếp.');
        const sub = extra.sub;
        const r = await runClaude({
            claude: this.claudePath,
            cwd: this.o.out,
            prompt: promptText,
            model: this.o.model,
            effort: extra.effort || this.o.effort,
            addDirs: this.addDirs,
            extraPath: this.extraPath,
            settings: buildSettings(this.readOnlyDirs, extra.deny || []),
            sessionId: extra.sessionId,
            resume: extra.resume,
            jsonSchema: extra.jsonSchema,
            logFile: path.join(this.fac, 'logs', phaseId + '.jsonl'),
            onProgress: (pct, msg) => this.progress(pct, msg, sub),
            onLog: (l) => this.log(l),
            onUsage: (info) => { this.lastUsage = info; },
            onSpawn: (c) => { this.child = c; },
        });
        this.child = null;
        reapBrowsers((l) => this.log(l));
        this.s.cost += r.cost || 0;
        this.addStats(phaseId, r.stats);
        this.saveState();
        this.checkStop();
        if (!r.ok) throw new Error(r.error || 'Claude lỗi');
        this.log('Xong phiên ' + r.sessionId);
        return r;
    }

    async run() {
        this.s.status = 'running';
        this.s.startedAt = Date.now();
        this.s.error = ''; this.s.warning = '';
        this.changed();
        try {
            await this.pipeline();
            this.s.status = 'done';
            this.s.percent = 100;
            this.s.message = 'Hoàn tất';
        } catch (e) {
            if (e && e.message === '__stopped__' || this.stopped) {
                this.s.status = 'stopped';
                this.s.message = 'Đã dừng. Bấm Export Logic Game với cùng thư mục để chạy tiếp.';
                this.log(this.s.message);
            } else {
                this.s.status = 'failed';
                this.s.error = String(e && e.message || e);
                this.log('LỖI: ' + this.s.error);
            }
        } finally {
            this.child = null;
            reapBrowsers((l) => this.log(l));
            this.s.endedAt = Date.now();
            try { if (this.st) this.saveState(); } catch (e) { /* bỏ qua */ }
            this.changed();
        }
    }

    /** Kiểm tra, nạp/khởi tạo state, chuẩn bị project mới (dùng chung cho Export và chế độ yêu cầu). */
    async setup() {
        const o = this.o;
        const errs = validate(o);
        if (errs.length) throw new Error(errs.join('\n'));

        this.claudePath = U.findClaude(o.claudePath);
        if (!this.claudePath) throw new Error('Không tìm thấy Claude Code CLI (claude). Cài: https://claude.com/claude-code rồi đăng nhập (chạy `claude` một lần trong terminal).');

        const ins = inspectOutput(o.out);
        if (ins.kind === 'busy') throw new Error('Thư mục project mới đã có dữ liệu không phải của Playable Factory: ' + o.out + '\nChọn thư mục trống hoặc thư mục chưa tồn tại (tool không ghi đè, không xoá gì).');

        this.extraPath = U.toolDirs(o.base);
        // thư viện skill của tool nằm trong base (extensions/playable-factory/skills): tool tự cập nhật ở cuối, không tính là base bị đổi
        const skillsRel = path.relative(o.base, SKILLS).split(path.sep).join('/');
        this.baseSkip = skillsRel && !skillsRel.startsWith('..') && !path.isAbsolute(skillsRel) ? [skillsRel] : [];
        this.baseSnap = guard.snapshot(o.base, this.baseSkip);
        this.readOnlyDirs = [o.base, o.unity].filter(Boolean);
        this.readOnlyFiles = [o.video, o.apk, o.html].filter(Boolean);
        this.addDirs = [...new Set([o.video && path.dirname(o.video), o.apk && path.dirname(o.apk), o.html && path.dirname(o.html), o.unity].filter(Boolean))];

        const none = '_(không có)_';
        this.vars = {
            OUT: o.out, BASE: o.base, NAME: o.name, COCOS: o.cocosPath || '(chưa biết)',
            VIDEO: o.video ? '`' + o.video + '`' : none,
            APK: o.apk ? '`' + o.apk + '`' : none,
            UNITY: o.unity ? '`' + o.unity + '`' : none,
            HTML: o.html ? '`' + o.html + '`' : none,
            SOURCE_PLAN: fs.existsSync(path.join(this.fac, 'sources.md')) ? fs.readFileSync(path.join(this.fac, 'sources.md'), 'utf8').replace(/^# .*\n+/, '') : '_(chưa đánh giá)_',
            INPUT_SUMMARY: [o.video && 'video gameplay', o.apk && 'APK', o.unity && 'project Unity / export AssetRipper', o.html && 'playable HTML mẫu'].filter(Boolean).join(', ') +
                '. Thiếu: ' + ([!o.video && 'video', !o.apk && 'APK', !o.unity && 'project Unity', !o.html && 'playable HTML'].filter(Boolean).join(', ') || 'không') +
                '. Thiếu nguồn nào thì bù bằng nguồn còn lại và ghi rõ giới hạn vào PORT_NOTES.md.',
        };

        // ---------- prepare ----------
        this.setPhase('prepare');
        if (ins.kind === 'resume') {
            this.st = U.readJson(this.statePath, {});
            this.st.done = this.st.done || {};
            this.st.sessions = this.st.sessions || {};
            this.s.rounds = this.st.rounds || [];
            this.s.cost = this.st.cost || 0;
            this.s.requests = this.st.requests || [];
            this.st.opts = Object.assign({}, this.st.opts, this.publicOpts());
            this.log('Chạy tiếp project đã có: ' + o.out + ' (đã xong: ' + (Object.keys(this.st.done).join(', ') || 'chưa có') + ')');
        } else {
            this.log('Copy base → ' + o.out + ' (chỉ đọc base; bỏ library/temp/build/profiles/.git)');
            this.progress(10, 'Copy base');
            await U.copyBase(o.base, o.out);
            this.st = { tool: 'playable-factory', version: 2, created: new Date().toISOString(), opts: this.publicOpts(), done: {}, sessions: {}, rounds: [], cost: 0, stats: {} };
            this.saveState();
        }
        this.checkStop();
        this.st.stats = this.st.stats || {};
        // git riêng của project mới
        if (!fs.existsSync(path.join(o.out, '.git'))) await this.git(['init', '-q']);
        {
            const ex = path.join(o.out, '.git', 'info', 'exclude');
            fs.mkdirSync(path.dirname(ex), { recursive: true });
            const cur = fs.existsSync(ex) ? fs.readFileSync(ex, 'utf8') : '';
            const need = ['.factory/', '.claude/skills/pf-*/'].filter((l) => !cur.split(/\r?\n/).includes(l));
            if (need.length) fs.appendFileSync(ex, (cur.includes('# Playable Factory') ? '' : '\n# Playable Factory\n') + need.join('\n') + '\n');
        }
        const name = (await this.git(['config', 'user.name'])).out.trim();
        this.gitIdent = name ? [] : ['-c', 'user.name=Playable Factory', '-c', 'user.email=playable-factory@localhost'];
        // tool cho AI
        fs.mkdirSync(path.join(this.fac, 'tools'), { recursive: true });
        for (const f of ['playtest.js', 'cocos-build.js', 'reap.js', 'windows.ps1']) fs.copyFileSync(path.join(ROOT, 'tools', f), path.join(this.fac, 'tools', f));
        U.writeJson(path.join(this.fac, 'config.json'), { cocos: o.cocosPath || '', base: o.base, name: o.name });
        // template Level Editor + skill rút ra từ các lần export trước
        if (fs.existsSync(path.join(ROOT, 'templates'))) fs.cpSync(path.join(ROOT, 'templates'), path.join(this.fac, 'templates'), { recursive: true, force: true });
        if (!this.st.skillBase) this.installSkills();
        // yêu cầu thêm gõ trong ô của panel lúc bấm Export
        if (o.request && o.mode !== 'request') this.addRequest(o.request);
        if (!this.st.done.prepare) {
            await this.commit('Base snapshot (Playable Factory)');
            this.markDone('prepare');
        }
        this.progress(100, 'Project mới sẵn sàng');
        this.checkBase('chuẩn bị');
    }

    async pipeline() {
        if (this.o.mode === 'request') return this.requestPipeline();
        await this.setup();
        const o = this.o;

        // ---------- video ----------
        this.setPhase('video');
        if (!o.video) this.log('Không có video: bỏ qua.');
        else if (this.st.done.video) this.log('Đã tách video ở lần trước.');
        else {
            const ff = U.findFfmpeg(o.base);
            if (!ff) {
                this.s.warning = 'Không tìm thấy ffmpeg: AI sẽ tự xử lý video (chậm hơn). Cài ffmpeg (winget install Gyan.FFmpeg) để tốt hơn.';
                this.log(this.s.warning);
            } else {
                const info = await extractVideo(ff, o.video, path.join(this.fac, 'video'), (m, p) => this.progress(p, m), (c) => { this.child = c; });
                this.child = null;
                this.checkStop();
                this.log(`Video ${info.duration.toFixed(1)} s → ${info.frames} frame, ${info.sheets} contact sheet${info.audio ? ', có audio' : ''}`);
                this.markDone('video');
            }
        }
        this.progress(100);

        // ---------- html ----------
        this.setPhase('html');
        if (!o.html) this.log('Không có playable HTML: bỏ qua.');
        else if (this.st.done.html) this.log('Đã tách playable HTML ở lần trước.');
        else {
            const info = extractHtml(o.html, path.join(this.fac, 'html'), (m, p) => this.progress(p, m));
            this.log(`Playable HTML: engine ${info.engine.join(', ') || 'chưa rõ'}${info.engineVersion ? ' ' + info.engineVersion : ''} · asset ${Object.entries(info.assets).map(([k, v]) => k + ' ' + v).join(', ') || 'không có'} · zip nhúng ${info.zips}`);
            this.markDone('html');
        }
        this.progress(100);

        // ---------- detect ----------
        this.setPhase('detect');
        if (!this.st.done.detect && (o.apk || o.unity)) {
            const sh = U.findSh();
            const script = path.join(o.out, 'tools', 'unity-port', 'detect-input.sh');
            fs.mkdirSync(path.join(this.fac, 'detect'), { recursive: true });
            for (const [k, p] of [['apk', o.apk], ['unity', o.unity]]) {
                if (!p) continue;
                if (!sh || !fs.existsSync(script)) { this.log('Không có sh / detect-input.sh: AI sẽ tự nhận dạng ' + k + '.'); continue; }
                this.progress(k === 'apk' ? 20 : 60, 'Nhận dạng ' + k);
                const r = await U.run(sh, [script, p], { cwd: o.out, timeout: 300000, onSpawn: (c) => { this.child = c; } });
                this.child = null;
                this.checkStop();
                fs.writeFileSync(path.join(this.fac, 'detect', k + '.txt'), `# detect-input.sh "${p}" (exit ${r.code})\n\n${r.out}\n${r.err}`);
                this.log('detect ' + k + ': exit ' + r.code + ' · ' + (r.out.split('\n').find((l) => l.trim()) || '').slice(0, 160));
            }
            this.markDone('detect');
        }
        this.progress(100);
        this.checkBase('nhận dạng');
        this.assessSources();
        if (o.stopAfter === 'detect') { this.log('Dừng sau bước nhận dạng (stopAfter).'); return; }

        // ---------- analyze ----------
        this.setPhase('analyze');
        if (!this.st.done.analyze) {
            const sid = U.uuid();
            this.st.sessions.analyze = sid; this.saveState();
            await this.claude('analyze', this.prompt('analyze.md'), { sessionId: sid });
            if (!fs.existsSync(path.join(this.fac, 'spec.md'))) throw new Error('AI chưa tạo .factory/spec.md ở giai đoạn phân tích. Xem log .factory/logs/analyze.jsonl rồi bấm Export lại để chạy lại giai đoạn này.');
            await this.commit('Phân tích game gốc: PORT_NOTES.md (Playable Factory)');
            this.markDone('analyze');
        } else this.log('Đã phân tích ở lần trước.');
        this.progress(100);
        this.checkBase('phân tích');

        // ---------- build ----------
        this.setPhase('build');
        if (!this.st.done.build) {
            const sid = this.st.sessions.build || U.uuid();
            const resume = !!this.st.sessions.build;
            this.st.sessions.build = sid; this.saveState();
            const p = this.prompt('build.md');
            const reqIds = this.pendingIds();
            await this.claude('build', resume ? 'Lần chạy trước bị ngắt giữa chừng. Kiểm tra trạng thái project và làm tiếp cho xong giai đoạn dựng:\n\n' + p : p,
                resume ? { resume: sid } : { sessionId: sid });
            this.markRequests(reqIds, 'done');
            await this.commit('Dựng gameplay level 1 (Playable Factory)');
            this.markDone('build');
        } else this.log('Đã dựng ở lần trước.');
        this.progress(100);
        this.checkBase('dựng game');

        // ---------- verify / fix ----------
        this.setPhase('verify');
        const max = Math.max(1, +o.maxRounds || 3);
        const span = 100 / max;
        let final = this.s.rounds.length ? this.s.rounds[this.s.rounds.length - 1] : null;
        if (!(final && final.passed)) {
            // Đếm vòng đã chạy (không tính lần chấm cuối) để bấm Export lại với số vòng lớn hơn là chạy tiếp
            const doneRounds = this.s.rounds.filter((r) => !r.final).length;
            if (doneRounds >= max) this.log('Đã chạy đủ ' + max + ' vòng ở lần trước. Tăng "Vòng kiểm tra tối đa" để AI sửa tiếp.');
            for (let k = doneRounds + 1; k <= max; k++) {
                const a = (k - 1) * span;
                this.s.phaseLabel = PHASES[5].label + ' · vòng ' + k + '/' + max;
                this.log('== Kiểm tra vòng ' + k + '/' + max);
                const rec = await this.verifyOnce(k, max, false, [a, a + span * 0.5]);
                final = rec;
                if (rec.passed) break;
                this.checkBase('kiểm tra vòng ' + k);

                // sửa: tiếp phiên build để giữ ngữ cảnh
                const fp = this.prompt('fix.md', {
                    ROUND: rec.round, MAX_ROUNDS: max, LOGIC: rec.logic, VISUAL: rec.visual, AUDIO: rec.audio, TIMING: rec.timing,
                    SUMMARY: rec.summary || '(không có)', ISSUES: JSON.stringify(rec.issueList, null, 1),
                });
                const sub = [a + span * 0.5, a + span];
                const fixSid = this.st.sessions.build;
                const fixReq = this.pendingIds();
                if (!fixSid) { this.st.sessions.build = U.uuid(); this.saveState(); }
                await this.claude('fix-' + rec.round, fp, fixSid ? { resume: fixSid, sub } : { sessionId: this.st.sessions.build, sub });
                this.markRequests(fixReq, 'done');
                await this.commit('Sửa theo kiểm tra vòng ' + rec.round + ' (Playable Factory)');
                this.checkBase('sửa vòng ' + rec.round);
                if (k === max) {
                    // lần chấm cuối không kèm sửa, để báo cáo phản ánh đúng bản cuối
                    this.log('Đã hết ' + max + ' vòng. Chấm lần cuối sau khi sửa…');
                    final = await this.verifyOnce(k, max, true, [97, 97]);
                }
            }
        } else this.log('Đã đạt ở lần trước.');
        this.markDone('verify');
        // yêu cầu gửi lúc AI không còn sửa (đang chấm…): làm riêng rồi chấm lại
        const fr = await this.handlePendingRequests();
        if (fr) final = fr;

        // ---------- learn ----------
        this.setPhase('learn');
        if (!this.st.done.learn) await this.learn(final);
        else this.log('Đã cập nhật skill ở lần trước.');
        this.progress(100);

        // ---------- finalize ----------
        this.setPhase('finalize');
        if (!this.st.done.history) { this.appendHistory(final); this.markDone('history'); }
        this.writeReport(final);
        await this.commit('Báo cáo Playable Factory');
        this.markDone('finalize');
        this.checkBase('tổng kết');
        if (final && !final.passed) this.s.warning = 'Chưa đạt 100% logic sau ' + this.s.rounds.length + ' lần chấm. Xem báo cáo; tăng "Vòng kiểm tra tối đa" rồi bấm Export lại để AI sửa tiếp.';
        this.progress(100, 'Hoàn tất');
    }

    /** Một lần chấm độc lập (phiên Claude mới, cấm sửa assets/settings). Ghi kết quả vào state. */
    async verifyOnce(k, max, isFinal, sub) {
        const o = this.o;
        const round = this.s.rounds.length + 1; // số thứ tự lần chấm (đặt tên thư mục / log)
        const prev = this.s.rounds[this.s.rounds.length - 1];
        const vp = this.prompt('verify.md', {
            ROUND: round, MAX_ROUNDS: max,
            PREV_ISSUES_NOTE: prev ? ', báo cáo lần chấm trước `.factory/verify/round-' + prev.round + '/report.md` (kiểm lại xem các issue đó đã được sửa thật chưa)' : '',
        });
        const deny = [];
        for (const d of ['assets', 'settings']) {
            const r = U.ruleAbs(path.join(o.out, d));
            deny.push(`Edit(${r}/**)`, `Write(${r}/**)`, `MultiEdit(${r}/**)`);
        }
        const r = await this.claude('verify-' + round, vp, { sessionId: U.uuid(), jsonSchema: VERIFY_SCHEMA, deny, sub });
        // người kiểm không được sửa project: hoàn tác nếu lỡ sửa (cất vào git stash, không mất)
        const dirty = (await this.git(['status', '--porcelain'])).out.trim();
        if (dirty) {
            await this.git([...(this.gitIdent || []), 'stash', 'push', '-u', '-q', '-m', 'Playable Factory: thay đổi của người kiểm lần ' + round + ' (đã hoàn tác)']);
            this.log('Người kiểm đã sửa file project: đã hoàn tác (cất trong git stash).');
        }
        const v = r.structured || {};
        if (!r.structured) this.log('Cảnh báo: người kiểm không trả JSON hợp lệ, coi như chưa đạt.');
        const issues = Array.isArray(v.issues) ? v.issues : [];
        const serious = issues.filter((i) => i.severity === 'blocker' || i.severity === 'major');
        const logic = Math.floor(+v.logic_match_percent || 0);
        const rec = {
            round, final: !!isFinal,
            logic,
            visual: Math.floor(+v.visual_match_percent || 0),
            audio: Math.floor(+v.audio_match_percent || 0),
            timing: Math.floor(+v.timing_match_percent || 0),
            issues: issues.length, serious: serious.length,
            summary: String(v.summary || '').slice(0, 1000),
            passed: !!v.passed && logic >= 100 && serious.length === 0,
        };
        const dir = path.join(this.fac, 'verify', 'round-' + round);
        fs.mkdirSync(dir, { recursive: true });
        U.writeJson(path.join(dir, 'result.json'), v);
        this.s.rounds.push(rec);
        this.saveState();
        this.log(`${isFinal ? 'Chấm lần cuối' : 'Kết quả vòng ' + k}: logic ${rec.logic}% · hình ${rec.visual}% · âm ${rec.audio}% · timing ${rec.timing}% · ${rec.issues} issue (${rec.serious} nghiêm trọng)${rec.passed ? ' → ĐẠT' : ''}`);
        return Object.assign({ issueList: issues }, rec);
    }

    /** Chế độ "Gửi yêu cầu" trên project đã dựng: AI làm theo yêu cầu → chấm lại → rút kinh nghiệm → báo cáo. */
    async requestPipeline() {
        this.phaseMap = { prepare: [0, 3], build: [3, 55], verify: [55, 90], learn: [90, 97], finalize: [97, 100] };
        await this.setup();
        this.addRequest(this.o.request);
        if (!this.st.done.build) throw new Error('Project chưa dựng xong nên chưa làm theo yêu cầu riêng được. Yêu cầu đã được ghi: bấm Export Logic Game với cùng thư mục, AI sẽ đọc nó khi chạy tiếp.');
        let final = await this.handlePendingRequests();
        if (!final) final = this.s.rounds[this.s.rounds.length - 1] || null;
        this.setPhase('learn');
        await this.learn(final);
        this.setPhase('finalize');
        this.appendHistory(final, ' (yêu cầu)');
        this.writeReport(final);
        await this.commit('Báo cáo Playable Factory');
        this.checkBase('tổng kết');
        if (final && !final.passed) this.s.warning = (this.s.warning ? this.s.warning + '\n' : '') + 'Sau yêu cầu, người kiểm vẫn chưa cho đạt (logic ' + final.logic + '%). Xem báo cáo vòng cuối rồi gửi yêu cầu tiếp.';
        this.progress(100, 'Hoàn tất');
    }

    /** Làm các yêu cầu còn chờ (tối đa 3 lượt nếu người dùng gửi thêm trong lúc chạy). Trả về kết quả chấm cuối hoặc null. */
    async handlePendingRequests() {
        let rec = null;
        for (let turn = 0; turn < 3; turn++) {
            const pend = (this.st.requests || []).filter((r) => r.status === 'pending');
            if (!pend.length) break;
            const ids = pend.map((r) => r.n);
            const tag = '#' + ids.join(', #');
            this.setPhase('build', 'làm theo yêu cầu ' + tag);
            const p = this.prompt('request.md', { REQ_IDS: tag, REQUESTS: pend.map((r) => `### Yêu cầu #${r.n} (${r.at})\n\n${r.text}`).join('\n\n') });
            const sid = this.st.sessions.build;
            if (!sid) { this.st.sessions.build = U.uuid(); this.saveState(); }
            await this.claude('request-' + ids[ids.length - 1], p, sid ? { resume: sid } : { sessionId: this.st.sessions.build });
            this.markRequests(ids, 'done');
            await this.commit('Làm theo yêu cầu ' + tag + ' (Playable Factory)');
            this.checkBase('yêu cầu ' + tag);
            this.setPhase('verify', 'chấm lại sau yêu cầu ' + tag);
            rec = await this.verifyOnce(1, 1, true, null);
            this.checkBase('chấm sau yêu cầu ' + tag);
        }
        return rec;
    }

    /** Ghi yêu cầu vào state + .factory/user-requests.md (AI đọc file này trong lúc chạy). */
    addRequest(text) {
        text = String(text || '').trim();
        if (!text) return null;
        const r = Job.queueRequest(this.o.out, text, this.st);
        this.s.requests = this.st.requests;
        this.saveState();
        this.log('Yêu cầu #' + r.n + ': ' + text.replace(/\s+/g, ' ').slice(0, 200));
        return r;
    }

    pendingIds() { return (this.st.requests || []).filter((r) => r.status === 'pending').map((r) => r.n); }

    markRequests(ids, status) {
        if (!ids || !ids.length) return;
        for (const r of this.st.requests || []) if (ids.includes(r.n)) { r.status = status; r.doneAt = new Date().toLocaleString(); }
        this.s.requests = this.st.requests;
        this.saveState();
    }

    /** Ghi yêu cầu khi không có job đang chạy (st = null: đọc/ghi state.json trực tiếp). */
    static queueRequest(out, text, st) {
        const fac = path.join(out, '.factory');
        const statePath = path.join(fac, 'state.json');
        const own = !st;
        if (own) st = U.readJson(statePath, null);
        if (!st) throw new Error('Chưa có project Playable Factory ở ' + out);
        st.requests = st.requests || [];
        const r = { n: st.requests.length + 1, at: new Date().toLocaleString(), text: String(text).trim(), status: 'pending' };
        st.requests.push(r);
        fs.mkdirSync(fac, { recursive: true });
        const f = path.join(fac, 'user-requests.md');
        if (!fs.existsSync(f)) fs.writeFileSync(f, '# Yêu cầu thêm của người dùng (người kiểm duyệt cuối)\n\nYêu cầu mới được thêm ở cuối file, kể cả trong lúc AI đang chạy.\n');
        fs.appendFileSync(f, `\n## Yêu cầu #${r.n} · ${r.at}\n\n${r.text}\n`);
        if (own) U.writeJson(statePath, st);
        return r;
    }

    /** Chấm nhanh các đầu vào (không gọi AI), ghi .factory/sources.md cho prompt và panel. */
    assessSources() {
        try {
            const o = this.o;
            const htmlInfo = U.readJson(path.join(this.fac, 'html', 'info.json'), null);
            const a = sources.assess(o, { ffmpeg: U.findFfmpeg(o.base), htmlInfo });
            const md = sources.toMarkdown(a);
            fs.writeFileSync(path.join(this.fac, 'sources.md'), '# Đánh giá đầu vào (tool tự tính)\n\n' + md + '\n');
            U.writeJson(path.join(this.fac, 'sources.json'), a);
            this.vars.SOURCE_PLAN = md;
            this.s.sources = { primary: a.primary, markdown: md };
            this.log('Đánh giá đầu vào: nguồn chính ' + ((a.sources[0] || {}).label || '—') + ' · ' + a.sources.map((x) => x.key + ' ' + x.total).join(', '));
        } catch (e) { this.log('Không đánh giá được đầu vào: ' + e.message); }
    }

    addStats(phaseId, s) {
        if (!s) return;
        const key = phaseId.replace(/-\d+$/, ''); // verify-3 → verify, fix-2 → fix
        const a = this.st.stats[key] = this.st.stats[key] || { ms: 0, calls: 0, turns: 0, tools: 0, inTok: 0, cacheTok: 0, outTok: 0 };
        a.calls++; a.ms += s.ms || 0; a.turns += s.turns || 0; a.tools += s.tools || 0;
        a.inTok += s.inTok || 0; a.cacheTok += s.cacheTok || 0; a.outTok += s.outTok || 0;
        if (s.usageStart && !this.st.usageStart) this.st.usageStart = s.usageStart;
        if (s.usageEnd) this.st.usageEnd = s.usageEnd;
    }

    statsTable() {
        const st = this.st.stats || {};
        const order = ['analyze', 'build', 'verify', 'fix', 'learn'];
        const keys = Object.keys(st).sort((a, b) => order.indexOf(a) - order.indexOf(b));
        if (!keys.length) return '_(chưa có số liệu)_';
        const k = (n) => (n >= 1000 ? Math.round(n / 1000) + 'k' : String(n));
        const rows = keys.map((x) => { const a = st[x]; return `| ${x} | ${a.calls} | ${(a.ms / 60000).toFixed(1)} | ${a.turns} | ${a.tools} | ${k(a.inTok)} (+${k(a.cacheTok)} cache) | ${k(a.outTok)} |`; });
        const pct = (w) => (w ? Object.entries(w).map(([n, v]) => n + ' ' + Math.round(v * 100) + '%').join(', ') : '?');
        return ['| Giai đoạn | Số phiên | Phút | Lượt | Lần gọi tool | Token vào | Token ra |', '|---|---|---|---|---|---|---|', ...rows, '',
            `Hạn mức gói: đầu job ${pct(this.st.usageStart)} → cuối ${pct(this.st.usageEnd)}.`].join('\n');
    }

    /** Chép skill pf-* của thư viện vào .claude/skills của project mới; nhớ hash để phát hiện xung đột khi chép ngược. */
    installSkills() {
        const dst = path.join(this.o.out, '.claude', 'skills');
        this.st.skillBase = {};
        if (!fs.existsSync(SKILLS)) { this.saveState(); return; }
        for (const d of fs.readdirSync(SKILLS)) {
            if (!SKILL_DIR_RE.test(d) || !fs.statSync(path.join(SKILLS, d)).isDirectory()) continue;
            fs.cpSync(path.join(SKILLS, d), path.join(dst, d), { recursive: true, force: true });
        }
        for (const rel of listFiles(SKILLS)) this.st.skillBase[rel] = sha1(fs.readFileSync(path.join(SKILLS, rel)));
        this.saveState();
        this.log('Đã chép ' + Object.keys(this.st.skillBase).length + ' file skill vào .claude/skills/');
    }

    /** Giai đoạn rút kinh nghiệm. Lỗi ở đây không làm hỏng job (chỉ cảnh báo). */
    async learn(final) {
        const work = path.join(this.fac, 'learn', 'skills');
        try {
            fs.mkdirSync(work, { recursive: true });
            const src = path.join(this.o.out, '.claude', 'skills');
            if (fs.existsSync(src)) {
                for (const d of fs.readdirSync(src)) if (SKILL_DIR_RE.test(d)) fs.cpSync(path.join(src, d), path.join(work, d), { recursive: true, force: true });
            }
            const i = EFFORTS.indexOf(this.o.effort);
            const effort = i < 0 || i > 1 ? 'medium' : this.o.effort; // đủ để tổng hợp, đỡ tốn hạn mức
            const deny = [];
            for (const d of ['assets', 'settings', 'extensions', 'tools', '.claude']) {
                const r = U.ruleAbs(path.join(this.o.out, d));
                deny.push(`Edit(${r}/**)`, `Write(${r}/**)`, `MultiEdit(${r}/**)`);
            }
            const p = this.prompt('learn.md', {
                RESULT: final && final.passed ? 'ĐẠT' : 'CHƯA ĐẠT (' + (final ? 'logic ' + final.logic + '%' : 'chưa chấm') + ')',
                STATS: this.statsTable(), DATE: new Date().toISOString().slice(0, 10), MAX_LINES: SKILL_MAX_LINES,
            });
            this.st.sessions.learn = U.uuid(); this.saveState();
            await this.claude('learn', p, { sessionId: this.st.sessions.learn, effort, deny });
            const r = this.syncSkills(work);
            this.st.skillSync = r;
            this.log(`Skill: cập nhật ${r.updated.length}, mới ${r.added.length}, chờ gộp tay ${r.pending.length}, từ chối ${r.rejected.length}`);
            for (const x of r.rejected) this.log('  từ chối ' + x);
            if (r.pending.length) this.s.warning = 'Thư viện skill đã bị lần export khác đổi trong lúc chạy: bản mới để ở skills/.pending/, cần gộp tay.';
            this.installSkills(); // project và hash gốc khớp thư viện mới, lần rút kinh nghiệm sau không xung đột với chính mình
            this.markDone('learn');
        } catch (e) {
            if (this.stopped || e.message === '__stopped__') throw e;
            this.s.warning = 'Chưa cập nhật được skill: ' + e.message + '. Export lại với cùng thư mục để thử lại.';
            this.log(this.s.warning);
        }
    }

    /** Chép bản skill AI đã sửa về thư viện (kiểm tra khối cố định, độ dài, xung đột; sao lưu bản cũ). */
    syncSkills(work) {
        const res = { updated: [], added: [], pending: [], rejected: [] };
        const d = new Date(), z = (n) => String(n).padStart(2, '0');
        const stamp = `${d.getFullYear()}${z(d.getMonth() + 1)}${z(d.getDate())}-${z(d.getHours())}${z(d.getMinutes())}${z(d.getSeconds())}_` + U.safeName(this.o.name);
        for (const rel of listFiles(work)) {
            const top = rel.split('/')[0];
            if (!SKILL_DIR_RE.test(top) || path.basename(rel) === 'history.md') continue;
            if (!/\.md$/i.test(rel)) { res.rejected.push(rel + ' (chỉ nhận .md)'); continue; }
            // so sánh không phụ thuộc kiểu xuống dòng (git trên Windows có thể đổi LF ↔ CRLF)
            const eol = (t) => t.replace(/\r\n/g, '\n');
            const text = eol(fs.readFileSync(path.join(work, rel), 'utf8'));
            const lib = path.join(SKILLS, rel);
            const oldRaw = fs.existsSync(lib) ? fs.readFileSync(lib, 'utf8') : null;
            const old = oldRaw == null ? null : eol(oldRaw);
            if (old === text) continue;
            const lines = text.split('\n').length;
            if (lines > SKILL_HARD_LINES || text.length > 40000) { res.rejected.push(rel + ' (' + lines + ' dòng, quá dài)'); continue; }
            if (old != null && (old.match(FIXED_RE) || []).join('\n') !== (text.match(FIXED_RE) || []).join('\n')) { res.rejected.push(rel + ' (khối PF:FIXED bị sửa)'); continue; }
            if (old == null && path.basename(rel) === 'SKILL.md' && !/^---\s*\n[\s\S]*?\bname:\s*\S[\s\S]*?\bdescription:\s*\S[\s\S]*?\n---/.test(text)) { res.rejected.push(rel + ' (SKILL.md mới thiếu frontmatter name/description)'); continue; }
            const base = (this.st.skillBase || {})[rel] || null;
            const cur = oldRaw == null ? null : sha1(oldRaw);
            if (base !== cur) {
                const p = path.join(SKILLS, '.pending', stamp, rel);
                fs.mkdirSync(path.dirname(p), { recursive: true });
                fs.writeFileSync(p, text);
                res.pending.push(rel);
                continue;
            }
            if (old != null) {
                const b = path.join(SKILLS, '.backup', stamp, rel);
                fs.mkdirSync(path.dirname(b), { recursive: true });
                fs.writeFileSync(b, oldRaw);
            }
            fs.mkdirSync(path.dirname(lib), { recursive: true });
            fs.writeFileSync(lib, text);
            (old == null ? res.added : res.updated).push(rel);
        }
        return res;
    }

    /** Một dòng vào skills/pf-port-playbook/history.md (tool ghi, AI không sửa). */
    appendHistory(final, suffix = '') {
        try {
            const f = path.join(SKILLS, 'pf-port-playbook', 'history.md');
            if (!fs.existsSync(f)) return;
            const st = this.st.stats || {};
            const total = Object.values(st).reduce((n, a) => n + a.ms, 0);
            const per = Object.entries(st).map(([k, a]) => k + ' ' + Math.round(a.ms / 60000)).join(', ');
            const out = Object.values(st).reduce((n, a) => n + a.outTok, 0);
            const w = (n) => { const a = this.st.usageStart && this.st.usageStart[n], b = this.st.usageEnd && this.st.usageEnd[n]; return a == null || b == null ? '?' : Math.round(a * 100) + '→' + Math.round(b * 100) + '%'; };
            const res = final ? (final.passed ? 'ĐẠT' : 'chưa (logic ' + final.logic + '%)') : '?';
            const cell = (s) => String(s).replace(/\|/g, '/');
            const row = `| ${new Date().toISOString().slice(0, 10)} | ${cell(this.o.name + suffix)} | ${cell(this.o.model)} · ${cell(this.o.effort)} | ${res} | ${this.s.rounds.length} | ${Math.round(total / 60000)} | ${per} | ${Math.round(out / 1000)}k | ${w('five_hour')} | ${w('seven_day')} |`;
            fs.appendFileSync(f, row + '\n');
        } catch (e) { this.log('Không ghi được history.md: ' + e.message); }
    }

    publicOpts() {
        const o = this.o;
        return { video: o.video || '', apk: o.apk || '', unity: o.unity || '', html: o.html || '', name: o.name, model: o.model, effort: o.effort, maxRounds: o.maxRounds };
    }

    writeReport(final) {
        const o = this.o;
        const rows = this.s.rounds.map((r) => `| ${r.final ? 'cuối' : r.round} | ${r.logic}% | ${r.visual}% | ${r.audio}% | ${r.timing}% | ${r.issues} (${r.serious} nghiêm trọng) | ${r.passed ? 'ĐẠT' : 'chưa'} |`);
        const md = [
            '# Playable Factory: ' + o.name,
            '',
            `- Thời gian: ${new Date(this.s.startedAt).toLocaleString()} → ${new Date().toLocaleString()}`,
            `- Model: \`${o.model}\` · effort: \`${o.effort}\` `,
            `- Đầu vào: video ${o.video || '—'} · APK ${o.apk || '—'} · Unity ${o.unity || '—'} · HTML ${o.html || '—'}`,
            `- Kết quả: **${final && final.passed ? 'ĐẠT: logic khớp 100% theo người kiểm' : 'CHƯA ĐẠT 100% logic'}**`,
            '',
            '## Các lần kiểm tra',
            '',
            '| Vòng | Logic | Hình ảnh | Âm thanh | Timing | Issue | Kết quả |',
            '|---|---|---|---|---|---|---|',
            ...rows,
            '',
            final && final.summary ? '**Nhận xét cuối của người kiểm:** ' + final.summary : '',
            '',
            '## Yêu cầu thêm của người dùng',
            '',
            (this.st.requests || []).length ? this.st.requests.map((r) => `- #${r.n} (${r.at}) [${r.status === 'done' ? 'AI đã làm' : 'chưa làm'}]: ${r.text.replace(/\s+/g, ' ').slice(0, 300)}`).join('\n') : '- Không có.',
            '',
            '## Thời gian và token',
            '',
            this.statsTable(),
            '',
            '## Skill (rút kinh nghiệm cho lần export sau)',
            '',
            this.st.skillSync ? `- Cập nhật: ${this.st.skillSync.updated.join(', ') || '—'}\n- Mới: ${this.st.skillSync.added.join(', ') || '—'}\n- Chờ gộp tay (skills/.pending): ${this.st.skillSync.pending.join(', ') || '—'}\n- Bị từ chối: ${this.st.skillSync.rejected.join(', ') || '—'}\n- Chi tiết: \`.factory/learn/summary.md\`` : '- Chưa cập nhật skill.',
            '',
            '## File quan trọng',
            '',
            '- `PORT_NOTES.md`: nguồn, ánh xạ logic, chỗ khác gốc, **giả định và câu hỏi còn mở (cần người xem lại)**',
            '- `.factory/spec.md`: đặc tả level và checklist D/U/L/V/A/T (R = yêu cầu thêm)',
            '- `.factory/sources.md`: đánh giá đầu vào, nguồn nào dùng cho mặt nào',
            '- `assets/9.Levels/`: dữ liệu level JSON; `tools/level-convert/`: script chuyển đổi từ nguồn gốc',
            '- `extensions/level-editor/`: Level Editor (Tools → Level Editor) để xem/sửa map',
            '- `.factory/build-report.md`: báo cáo của AI dựng',
            '- `.factory/verify/round-*/report.md`, `result.json`: báo cáo từng vòng kiểm tra',
            '- `.factory/logs/`: log từng phiên Claude (jsonl), `factory.log`',
            '',
            '## Phiên Claude (mở lại để hỏi tiếp: `claude --resume <id>` trong thư mục project này)',
            '',
            ...Object.entries(this.st.sessions || {}).map(([k, v]) => `- ${k}: \`${v}\``),
            '',
            '## Việc còn lại cho người',
            '',
            '1. Mở project này bằng Cocos Creator 3.8.8, chờ import, chạy Preview và chơi thử.',
            '2. Đọc mục "Giả định" và "Câu hỏi còn mở" trong `PORT_NOTES.md`.',
            '3. Build panel: điền Name, store link iOS/Android, chọn network (docs/03).',
        ].join('\n');
        const p = path.join(this.fac, 'REPORT.md');
        fs.writeFileSync(p, md);
        this.s.report = p;
        this.log('Báo cáo: ' + p);
    }
}

function sha1(buf) { return require('crypto').createHash('sha1').update(buf).digest('hex'); }

/** Mọi file dưới dir (đường dẫn tương đối dạng a/b), bỏ thư mục bắt đầu bằng dấu chấm (.backup, .pending). */
function listFiles(dir, rel = '') {
    const out = [];
    let list = [];
    try { list = fs.readdirSync(path.join(dir, rel), { withFileTypes: true }); } catch (e) { return out; }
    for (const d of list) {
        if (d.name.startsWith('.')) continue;
        const r = rel ? rel + '/' + d.name : d.name;
        if (d.isDirectory()) out.push(...listFiles(dir, r));
        else out.push(r);
    }
    return out;
}

module.exports = { Job, PHASES, validate, inspectOutput, cleanPath, VERIFY_SCHEMA };
