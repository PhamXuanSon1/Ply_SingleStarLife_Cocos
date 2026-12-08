'use strict';
/*
 * Pipeline một job của Playable Creative Factory (làm việc TRÊN project game đã export, không copy):
 *   prepare  → kiểm project, git, chép tool + skill pcf-* + runtime Creative, giữ chỗ id creative
 *   ingest   → tách video / playable HTML (zip), nhận dạng APK / Unity, chấm đầu vào (nếu có đầu vào tham khảo)
 *   onboard  → (chỉ lần đầu, hoặc khi yêu cầu) AI "data hoá" gameplay: gắn CreativeLoader, mọi thứ đổi được đi qua JSON,
 *              viết creatives/contract.json + creative gốc (baseline) tái hiện đúng game hiện tại
 *   generate → AI tạo N creative JSON theo prompt + đầu vào (scope "data": chỉ JSON/asset; "logic": được thêm code sau cờ feature)
 *   render   → tool kiểm từng creative (validate) + chụp thumbnail (không gọi AI)
 *   review   → AI độc lập chấm từng creative (đúng yêu cầu, giữ luật cốt lõi, chơi được) → AI tạo sửa → chấm lại, tối đa N vòng
 *   learn    → AI rút kinh nghiệm vào bản copy skill → tool chép về thư viện skills/ (có kiểm tra)
 *   finalize → ghi board (chờ duyệt / lỗi), báo cáo, lịch sử, commit nếu repo sạch lúc bắt đầu
 * Trạng thái job ở <project>/.pcf/jobs/<job>/state.json: Dừng rồi Chạy tiếp là làm tiếp giai đoạn dở.
 */
const fs = require('fs');
const path = require('path');
const U = require('./util');
const store = require('./store');
const render = require('./render');
const { extractVideo } = require('./media');
const { extractHtml } = require('./html');
const { runClaude, buildSettings, stopChild, usageVerdict } = require('./claude');
const { validateContract } = require('./validate');
const sources = require('./sources');

/** Đóng trình duyệt headless (playtest / shoot) và tiến trình Cocos build (cocos-build.js) bị bỏ lại: AI chạy với timeout, phiên bị dừng… Không bao giờ ném lỗi. */
function reapBrowsers(log) {
    try {
        const r = require('../tools/reap').reapAll();
        if ((r.profiles || r.cocos) && log) log('Đã dọn tiến trình thừa: ' + r.profiles + ' trình duyệt headless, ' + r.cocos + ' tiến trình Cocos build.');
    } catch (e) { /* bỏ qua */ }
}

const ROOT = path.join(__dirname, '..');
const SKILLS = process.env.PCF_SKILLS_DIR || path.join(ROOT, 'skills');
const SKILL_DIR_RE = /^pcf-[a-z0-9][a-z0-9-]*$/;
const SKILL_MAX_LINES = 200;
const SKILL_HARD_LINES = 260;
const FIXED_RE = /<!-- PCF:FIXED-START[\s\S]*?<!-- PCF:FIXED-END -->/g;
const EFFORTS = ['low', 'medium', 'high', 'xhigh', 'max'];
const MAX_COUNT = 30;

const PHASES = [
    { id: 'prepare', label: 'Chuẩn bị', from: 0, to: 3 },
    { id: 'ingest', label: 'Tách đầu vào tham khảo', from: 3, to: 8 },
    { id: 'onboard', label: 'AI data hoá gameplay (lần đầu)', from: 8, to: 30 },
    { id: 'generate', label: 'AI tạo creative', from: 30, to: 62 },
    { id: 'render', label: 'Kiểm JSON + chụp thumbnail', from: 62, to: 70 },
    { id: 'review', label: 'AI duyệt độc lập & sửa', from: 70, to: 92 },
    { id: 'learn', label: 'AI rút kinh nghiệm', from: 92, to: 97 },
    { id: 'finalize', label: 'Ghi board, báo cáo', from: 97, to: 100 },
];

const REVIEW_SCHEMA = {
    type: 'object',
    properties: {
        summary: { type: 'string' },
        regression_ok: { type: 'boolean' },
        regressions: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, description: { type: 'string' } }, required: ['description'] } },
        creatives: {
            type: 'array',
            items: {
                type: 'object',
                properties: {
                    id: { type: 'string' },
                    verdict: { type: 'string', enum: ['pass', 'fail'] },
                    score: { type: 'number' },
                    prompt_match: { type: 'number' },
                    rules_ok: { type: 'boolean' },
                    playable: { type: 'boolean' },
                    visual_ok: { type: 'boolean' },
                    summary: { type: 'string' },
                    issues: {
                        type: 'array',
                        items: {
                            type: 'object',
                            properties: { severity: { type: 'string', enum: ['blocker', 'major', 'minor'] }, description: { type: 'string' }, fix_hint: { type: 'string' } },
                            required: ['severity', 'description'],
                        },
                    },
                },
                required: ['id', 'verdict', 'score', 'rules_ok', 'playable', 'summary'],
            },
        },
    },
    required: ['summary', 'creatives'],
};

function cleanPath(p) {
    let s = String(p || '').trim().replace(/^["']+|["']+$/g, '').trim();
    if (/^file:\/\//i.test(s)) { try { s = require('url').fileURLToPath(s); } catch (e) { /* giữ nguyên */ } }
    if (s.length > 3) s = s.replace(/[\\/]+$/, '');
    return s;
}

function validate(o) {
    o = Object.assign({}, o);
    for (const k of ['video', 'apk', 'unity', 'html', 'project']) o[k] = cleanPath(o[k]);
    const err = [];
    const has = (p) => p && fs.existsSync(p);
    if (!o.project) err.push('Chưa chọn project game.');
    else if (!store.isCocosProject(o.project)) err.push('Không phải project Cocos (cần package.json và assets/): ' + o.project);
    else if (!store.hasGameplay(o.project)) err.push('Project chưa có gameplay (assets/7.Scripts/Gameplay trống). Dùng Playable Factory export game trước, rồi mở project đó.');
    if (o.html && !has(o.html)) err.push('Không thấy file playable HTML / zip: ' + o.html);
    if (o.html && has(o.html) && !/\.(html?|zip)$/i.test(o.html)) err.push('Playable HTML phải là .html, .htm hoặc .zip.');
    if (o.video && !has(o.video)) err.push('Không thấy file video: ' + o.video);
    if (o.apk && !has(o.apk)) err.push('Không thấy file APK: ' + o.apk);
    if (o.unity && !has(o.unity)) err.push('Không thấy thư mục Unity: ' + o.unity);
    if (o.unity && has(o.unity) && !fs.statSync(o.unity).isDirectory()) err.push('Project Unity phải là thư mục.');
    for (const k of ['video', 'apk', 'html', 'unity']) if (o[k] && o.project && U.isInside(o[k], o.project)) err.push('Đầu vào tham khảo không được nằm trong project game: ' + o[k]);
    const n = +o.count;
    if (!(n >= 0 && n <= MAX_COUNT)) err.push('Số creative phải từ 0 đến ' + MAX_COUNT + '.');
    if (n > 0 && !String(o.prompt || '').trim()) err.push('Chưa nhập yêu cầu (prompt) cho creative.');
    if (!o.model) err.push('Chưa chọn model AI.');
    if (!o.effort) err.push('Chưa chọn effort.');
    return err;
}

/** Job gần nhất của project (để panel hiện "Chạy tiếp"). */
function lastJob(project) {
    const s = store.readJson(path.join(project, '.pcf', 'state.json'), null);
    if (!s || !s.lastJob) return null;
    const st = store.readJson(path.join(project, '.pcf', 'jobs', s.lastJob, 'state.json'), null);
    if (!st) return null;
    return { id: s.lastJob, status: st.status || '', done: Object.keys(st.done || {}), opts: st.opts || {}, ids: st.ids || [] };
}

class Job {
    /**
     * @param {object} opts  project, video, apk, unity, html, prompt, count, scope ('data'|'logic'), baseOn, model, effort,
     *                       maxRounds, reonboard, cocosPath, resume (id job), claudePath
     * @param {object} ctx   getPreview(): Promise<string|''> (URL preview nếu editor đang mở project), refresh(): Promise
     */
    constructor(opts, ctx = {}) {
        this.o = Object.assign({ maxRounds: 2, count: 3, scope: 'data' }, opts);
        for (const k of ['video', 'apk', 'unity', 'html', 'project']) this.o[k] = cleanPath(this.o[k]);
        for (const k of ['video', 'apk', 'unity', 'html', 'project']) if (this.o[k]) this.o[k] = U.longPath(this.o[k]);
        this.o.count = Math.max(0, Math.min(MAX_COUNT, parseInt(this.o.count, 10) || 0));
        this.ctx = ctx;
        this.child = null;
        this.stopped = false;
        this.lastUsage = null;
        this.s = {
            status: 'idle', phase: '', phaseLabel: '', percent: 0, message: '', error: '', warning: '',
            startedAt: 0, endedAt: 0, logs: [], project: this.o.project, job: '', report: '', rounds: [], created: [], requests: [],
        };
    }

    // ---------------------------------------------------------------- tiện ích
    log(line) {
        const l = new Date().toTimeString().slice(0, 8) + ' ' + line;
        this.s.logs.push(l);
        if (this.s.logs.length > 800) this.s.logs.splice(0, this.s.logs.length - 800);
        if (this.logPath) { try { fs.mkdirSync(path.dirname(this.logPath), { recursive: true }); fs.appendFileSync(this.logPath, l + '\n'); } catch (e) { /* bỏ qua */ } }
    }

    setPhase(id, extra) {
        const p = PHASES.find((x) => x.id === id);
        this.cur = p;
        this.s.phase = id;
        this.s.phaseLabel = p.label + (extra ? ' · ' + extra : '');
        this.s.percent = Math.max(this.s.percent, p.from);
        this.s.message = '';
        this.log('== ' + this.s.phaseLabel);
    }

    progress(pct, msg, sub) {
        const p = this.cur;
        const [a, b] = sub || [p.from, p.to];
        const v = a + (b - a) * Math.max(0, Math.min(100, pct)) / 100;
        this.s.percent = Math.max(this.s.percent, Math.min(p.to, Math.round(v * 10) / 10));
        if (msg) this.s.message = msg;
    }

    stop() { this.stopped = true; stopChild(this.child); this.log('Đang dừng theo yêu cầu…'); }
    checkStop() { if (this.stopped) throw new Error('__stopped__'); }
    saveState() { this.st.status = this.s.status; this.st.rounds = this.s.rounds; U.writeJson(this.statePath, this.st); }
    markDone(id) { this.st.done[id] = new Date().toISOString(); this.saveState(); }

    git(args) { return U.run('git', args, { cwd: this.o.project, timeout: 120000 }); }

    async commit(msg) {
        if (!this.st.cleanStart) return;
        await this.git(['add', '-A']);
        const r = await this.git([...(this.gitIdent || []), 'commit', '-q', '-m', msg]);
        if (r.code === 0) this.log('git commit: ' + msg);
    }

    rel(p) { return path.relative(this.o.project, p).split(path.sep).join('/'); }

    prompt(file, vars) {
        const read = (f) => fs.readFileSync(path.join(ROOT, 'prompts', f), 'utf8');
        let s = read('common.md') + '\n\n---\n\n' + read(file);
        const all = Object.assign({}, this.vars, vars || {});
        return s.replace(/\{\{(\w+)\}\}/g, (m, k) => (all[k] != null ? String(all[k]) : m));
    }

    deny(kind) {
        const pj = this.o.project;
        const R = (rel) => U.ruleAbs(path.join(pj, rel));
        const W = (rule) => ['Edit', 'Write', 'MultiEdit'].map((t) => `${t}(${rule})`);
        const d = [];
        // script lõi của base, runtime Creative (tool cài), file tool tự ghi
        for (const f of ['assets/7.Scripts/Manager/UI.ts', 'assets/7.Scripts/Manager/SoundManager.ts', 'assets/7.Scripts/Manager/PointerController.ts', 'assets/7.Scripts/Tool/GameController.ts']) d.push(...W(R(f)));
        for (const dir of ['assets/7.Scripts/Pool', 'assets/7.Scripts/Creative']) d.push(...W(R(dir) + '/**'));
        d.push(...W(R('creatives/board.json')), ...W(R('assets/9.Levels/creatives/active.json')));
        if ((kind === 'generate' || kind === 'fix') && this.o.scope !== 'logic') d.push(...W(R('assets') + '/**/*.ts'));
        if (kind === 'review') for (const dir of ['assets', 'settings', 'creatives', 'extensions', 'tools']) d.push(...W(R(dir) + '/**'));
        if (kind === 'learn') for (const dir of ['assets', 'settings', 'creatives', 'extensions', 'tools', '.claude']) d.push(...W(R(dir) + '/**'));
        return d;
    }

    async claude(phaseId, kind, promptText, extra = {}) {
        const why = usageVerdict(this.lastUsage);
        if (why) throw new Error('Dừng để không vượt hạn mức gói: ' + why + '. Chờ hạn mức reset rồi bấm Chạy tiếp.');
        const r = await runClaude({
            claude: this.claudePath,
            cwd: this.o.project,
            prompt: promptText,
            model: this.o.model,
            effort: extra.effort || this.o.effort,
            addDirs: this.addDirs,
            extraPath: this.extraPath,
            settings: buildSettings(this.readOnlyDirs, this.deny(kind)),
            sessionId: extra.sessionId,
            resume: extra.resume,
            jsonSchema: extra.jsonSchema,
            logFile: path.join(this.jobDir, 'logs', phaseId + '.jsonl'),
            onProgress: (pct, msg) => this.progress(pct, msg, extra.sub),
            onLog: (l) => this.log(l),
            onUsage: (info) => { this.lastUsage = info; },
            onSpawn: (c) => { this.child = c; },
        });
        this.child = null;
        reapBrowsers((l) => this.log(l));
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
        try {
            await this.pipeline();
            this.s.status = 'done';
            this.s.percent = 100;
            this.s.message = 'Hoàn tất';
        } catch (e) {
            if ((e && e.message === '__stopped__') || this.stopped) {
                this.s.status = 'stopped';
                this.s.message = 'Đã dừng. Bấm "Chạy tiếp job" để làm tiếp từ giai đoạn dở.';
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
        }
    }

    // ---------------------------------------------------------------- giai đoạn
    async pipeline() {
        await this.prepare();
        await this.ingest();
        await this.onboard();
        await this.generate();
        await this.renderPhase();
        await this.review();
        await this.learnPhase();
        await this.finalize();
    }

    async prepare() {
        const o = this.o;
        this.setPhase('prepare');
        if (!o.resume) { const errs = validate(o); if (errs.length) throw new Error(errs.join('\n')); }
        this.claudePath = U.findClaude(o.claudePath);
        if (!this.claudePath) throw new Error('Không tìm thấy Claude Code CLI (claude). Cài: https://claude.com/claude-code rồi đăng nhập (chạy `claude` một lần trong terminal).');
        const pj = o.project;
        const work = path.join(pj, '.pcf');

        // job mới hoặc chạy tiếp
        let jobId = o.resume || '';
        if (jobId && !fs.existsSync(path.join(work, 'jobs', jobId, 'state.json'))) throw new Error('Không có job ' + jobId + ' để chạy tiếp.');
        if (!jobId) {
            let n = 0;
            try { for (const d of fs.readdirSync(path.join(work, 'jobs'))) { const m = /^j(\d+)$/.exec(d); if (m) n = Math.max(n, +m[1]); } } catch (e) { /* chưa có */ }
            jobId = 'j' + String(n + 1).padStart(4, '0');
        }
        this.jobId = jobId;
        this.s.job = jobId;
        this.jobDir = path.join(work, 'jobs', jobId);
        this.statePath = path.join(this.jobDir, 'state.json');
        this.logPath = path.join(this.jobDir, 'logs', 'factory.log');
        fs.mkdirSync(this.jobDir, { recursive: true });
        U.writeJson(path.join(work, 'state.json'), { lastJob: jobId });

        if (o.resume) {
            this.st = store.readJson(this.statePath, {});
            this.o = Object.assign({}, this.st.opts, { model: o.model || this.st.opts.model, effort: o.effort || this.st.opts.effort, maxRounds: o.maxRounds || this.st.opts.maxRounds, cocosPath: o.cocosPath, claudePath: o.claudePath, project: pj });
            this.o.count = this.st.opts.count || 0;
            this.s.rounds = this.st.rounds || [];
            const errs = validate(this.o);
            if (errs.length) throw new Error(errs.join('\n'));
            this.log('Chạy tiếp job ' + jobId + ' (đã xong: ' + (Object.keys(this.st.done || {}).join(', ') || 'chưa có') + ')');
        } else {
            this.st = { tool: 'playable-creative-factory', version: 1, job: jobId, created: new Date().toISOString(), opts: this.publicOpts(), done: {}, sessions: {}, rounds: [], stats: {}, ids: [], requests: [] };
            this.log('Job ' + jobId + ' trên ' + pj);
        }
        this.st.done = this.st.done || {};
        this.st.sessions = this.st.sessions || {};
        this.st.stats = this.st.stats || {};
        this.st.requests = this.st.requests || [];
        this.s.requests = this.st.requests;

        // git của project game
        if (!fs.existsSync(path.join(pj, '.git'))) {
            await this.git(['init', '-q']);
            this.log('Project chưa có git: đã git init để theo dõi thay đổi của AI.');
        }
        {
            const ex = path.join(pj, '.git', 'info', 'exclude');
            fs.mkdirSync(path.dirname(ex), { recursive: true });
            const cur = fs.existsSync(ex) ? fs.readFileSync(ex, 'utf8') : '';
            const need = ['.pcf/', '.claude/skills/pcf-*/'].filter((l) => !cur.split(/\r?\n/).includes(l));
            if (need.length) fs.appendFileSync(ex, (cur.includes('# Creative Factory') ? '' : '\n# Creative Factory\n') + need.join('\n') + '\n');
        }
        const gname = (await this.git(['config', 'user.name'])).out.trim();
        this.gitIdent = gname ? [] : ['-c', 'user.name=Creative Factory', '-c', 'user.email=creative-factory@localhost'];
        if (this.st.cleanStart == null) {
            const head = await this.git(['rev-parse', '--verify', 'HEAD']);
            const dirty = (await this.git(['status', '--porcelain'])).out.trim();
            if (head.code !== 0 && dirty) {
                // repo mới tạo: chụp trạng thái hiện tại làm mốc
                await this.git(['add', '-A']);
                await this.git([...this.gitIdent, 'commit', '-q', '-m', 'Snapshot trước Creative Factory']);
                this.st.cleanStart = true;
            } else this.st.cleanStart = !dirty;
            if (!this.st.cleanStart) {
                this.s.warning = 'Project có thay đổi chưa commit: tool sẽ không tự commit job này (xem thay đổi bằng git diff).';
                this.log(this.s.warning);
            }
        }

        // tool cho AI
        const tools = path.join(work, 'tools');
        fs.mkdirSync(path.join(tools, 'lib'), { recursive: true });
        for (const f of ['pcf.js', 'shoot.js', 'playtest.js', 'cocos-build.js', 'reap.js', 'windows.ps1']) fs.copyFileSync(path.join(ROOT, 'tools', f), path.join(tools, f));
        for (const f of ['store.js', 'validate.js']) fs.copyFileSync(path.join(ROOT, 'core', f), path.join(tools, 'lib', f));
        U.writeJson(path.join(work, 'config.json'), { cocos: o.cocosPath || '' });

        // runtime Creative (chỉ chép file còn thiếu / script runtime cũ)
        const written = store.installRuntime(pj);
        if (written.length) this.log('Cài runtime Creative: ' + written.join(', '));

        // skill
        if (!this.st.skillBase) this.installSkills();

        // id creative
        if (!this.st.ids.length && this.o.count > 0) this.st.ids = store.nextIds(pj, this.o.count);
        this.s.created = this.st.ids;
        fs.writeFileSync(path.join(this.jobDir, 'prompt.md'), '# Yêu cầu của job ' + jobId + '\n\n' + (this.o.prompt || '(không có)') + '\n');

        this.readOnlyDirs = [o.unity, path.join(pj, 'extensions', 'playable-creative-factory'), path.join(pj, 'extensions', 'playable-factory')].filter(Boolean);
        this.addDirs = [...new Set([o.video && path.dirname(o.video), o.apk && path.dirname(o.apk), o.html && path.dirname(o.html), o.unity].filter(Boolean))];
        this.extraPath = U.toolDirs(pj);
        this.vars = this.makeVars();
        this.saveState();
        this.progress(100, 'Sẵn sàng');
    }

    makeVars() {
        const o = this.o, pj = o.project;
        const none = '_(không có)_';
        const J = this.rel(this.jobDir);
        const has = (d) => fs.existsSync(path.join(this.jobDir, d));
        const inputs = [
            o.video && `- Video tham khảo: \`${o.video}\`` + (has('video/index.md') ? ` → đã tách: \`${J}/video/index.md\` (contact sheet, frame, audio)` : ''),
            o.html && `- Playable HTML / zip tham khảo: \`${o.html}\`` + (has('html/index.md') ? ` → đã tách: \`${J}/html/index.md\` (mã nguồn \`${J}/html/src/\`, asset \`${J}/html/assets/\`)` : ''),
            o.apk && `- APK tham khảo: \`${o.apk}\`` + (has('detect/apk.txt') ? ` → nhận dạng: \`${J}/detect/apk.txt\`` : ''),
            o.unity && `- Project Unity / AssetRipper tham khảo (chỉ đọc): \`${o.unity}\`` + (has('detect/unity.txt') ? ` → nhận dạng: \`${J}/detect/unity.txt\`` : ''),
        ].filter(Boolean);
        const ct = store.readContract(pj);
        return {
            PROJECT: pj,
            GAME: store.gameName(pj),
            JOB: this.jobId,
            JOBDIR: J,
            COCOS: o.cocosPath || '(chưa biết)',
            COUNT: o.count,
            IDS: this.st.ids.length ? this.st.ids.map((x) => '`' + x + '`').join(', ') : none,
            SCOPE: o.scope === 'logic' ? 'logic' : 'data',
            SCOPE_RULES: o.scope === 'logic'
                ? '**Được mở rộng logic** (scope `logic`): được sửa/thêm script gameplay, nhưng mọi hành vi mới phải nằm sau **cờ feature** trong JSON (`creative.feature(\'<key>\')`), mặc định tắt = hành vi cũ; khai báo cờ và tham số mới trong `creatives/contract.json`. Mọi creative cũ (nhất là baseline và bản đã duyệt) phải chạy y như trước. Không đổi luật cốt lõi khi cờ tắt.'
                : '**Chỉ dữ liệu** (scope `data`): KHÔNG sửa file `.ts` nào (tool chặn). Chỉ tạo creative JSON, và nếu cần vật thể/hình mới thì thêm asset (prefab, sprite, material, mesh…) + đăng ký vào `CreativeAssets.prefab` và `contract.assets`. Mọi thứ phải diễn đạt được bằng các params / skin slot / feature / palette có sẵn trong hợp đồng. Yêu cầu nào cần logic mới: làm phần làm được, ghi phần thiếu vào báo cáo mục "Cần scope logic".',
            BASE_ON: o.baseOn ? '`' + o.baseOn + '` (`creatives/levels/' + o.baseOn + '.json`)' : (ct && ct.baseline ? '`' + ct.baseline + '` (baseline)' : 'baseline trong contract'),
            USER_PROMPT: String(o.prompt || '').trim() || '(không có: chỉ data hoá)',
            INPUTS: inputs.length ? inputs.join('\n') : '_(không có đầu vào tham khảo: chỉ dựa vào game hiện có và yêu cầu)_',
            SOURCE_PLAN: has('sources.md') ? fs.readFileSync(path.join(this.jobDir, 'sources.md'), 'utf8').replace(/^# .*\n+/, '') : '',
            RUN_HINT: this.runHint(),
            MAX_LINES: SKILL_MAX_LINES,
        };
    }

    runHint() {
        if (this.ctx.editorOpen) {
            return 'Editor Cocos **đang mở** project này: KHÔNG chạy `cocos-build.js` (project bị khoá). Sau khi sửa asset/script chạy `node .pcf/tools/pcf.js refresh` (editor nhập lại + biên dịch), rồi chạy game bằng preview: `node .pcf/tools/pcf.js url` cho URL; `node .pcf/tools/pcf.js shot <id>` chụp nhanh; `node .pcf/tools/playtest.js --url <URL> --creative creatives/levels/<id>.json --stub-sdk --steps …` để chơi thử. Không lưu/đè scene đang mở trong editor: sửa file `.scene`/`.prefab` xong là refresh.';
        }
        return 'Editor không mở project này: build bằng `node .pcf/tools/cocos-build.js` (lần đầu ~1,5 phút), rồi `node .pcf/tools/pcf.js shot <id>` chụp nhanh, `node .pcf/tools/playtest.js --creative creatives/levels/<id>.json --stub-sdk --steps …` để chơi thử (bản build debug nhận creative tiêm vào).';
    }

    async ingest() {
        const o = this.o;
        this.setPhase('ingest');
        if (!o.video && !o.html && !o.apk && !o.unity) { this.log('Không có đầu vào tham khảo: bỏ qua.'); this.progress(100); return; }
        if (o.video && !this.st.done.video) {
            const ff = U.findFfmpeg(o.project);
            if (!ff) this.log('Không có ffmpeg: AI tự xem video (chậm hơn). Cài: winget install Gyan.FFmpeg');
            else {
                const info = await extractVideo(ff, o.video, path.join(this.jobDir, 'video'), (m, p) => this.progress(p * 0.5, m), (c) => { this.child = c; });
                this.child = null;
                this.checkStop();
                this.log(`Video ${info.duration.toFixed(1)} s → ${info.frames} frame, ${info.sheets} contact sheet`);
                this.markDone('video');
            }
        }
        if (o.html && !this.st.done.html) {
            const info = extractHtml(o.html, path.join(this.jobDir, 'html'), (m, p) => this.progress(50 + p * 0.25, m));
            this.log(`Playable HTML: engine ${info.engine.join(', ') || 'chưa rõ'} · zip nhúng ${info.zips}`);
            this.markDone('html');
        }
        if ((o.apk || o.unity) && !this.st.done.detect) {
            const sh = U.findSh();
            const script = path.join(o.project, 'tools', 'unity-port', 'detect-input.sh');
            fs.mkdirSync(path.join(this.jobDir, 'detect'), { recursive: true });
            for (const [k, p] of [['apk', o.apk], ['unity', o.unity]]) {
                if (!p) continue;
                if (!sh || !fs.existsSync(script)) { this.log('Không có sh / tools/unity-port/detect-input.sh: AI tự nhận dạng ' + k + '.'); continue; }
                this.progress(80, 'Nhận dạng ' + k);
                const r = await U.run(sh, [script, p], { cwd: o.project, timeout: 300000, onSpawn: (c) => { this.child = c; } });
                this.child = null;
                this.checkStop();
                fs.writeFileSync(path.join(this.jobDir, 'detect', k + '.txt'), `# detect-input.sh "${p}" (exit ${r.code})\n\n${r.out}\n${r.err}`);
            }
            this.markDone('detect');
        }
        try {
            const a = sources.assess(o, { ffmpeg: U.findFfmpeg(o.project), htmlInfo: store.readJson(path.join(this.jobDir, 'html', 'info.json'), null) });
            fs.writeFileSync(path.join(this.jobDir, 'sources.md'), '# Đánh giá đầu vào (tool tự tính)\n\n' + sources.toMarkdown(a) + '\n');
        } catch (e) { this.log('Không đánh giá được đầu vào: ' + e.message); }
        this.vars = this.makeVars();
        this.progress(100);
    }

    needOnboard() {
        const pj = this.o.project;
        const ct = store.readContract(pj);
        if (!ct || this.o.reonboard) return true;
        if (!store.runtimeStatus(pj).inScene) return true;
        return !fs.existsSync(path.join(store.P(pj).levels, (ct.baseline || 'c0000') + '.json'));
    }

    async onboard() {
        this.setPhase('onboard');
        if (this.st.done.onboard) { this.log('Đã data hoá ở lần trước.'); return; }
        if (!this.needOnboard()) { this.log('Project đã data hoá (có contract.json, CreativeLoader trong scene, baseline). Bỏ qua.'); this.progress(100); return; }
        const pj = this.o.project;
        const sid = this.st.sessions.onboard || U.uuid();
        const resume = !!this.st.sessions.onboard;
        this.st.sessions.onboard = sid; this.saveState();
        const p = this.prompt('onboard.md');
        await this.claude('onboard', 'onboard', resume ? 'Lần chạy trước bị ngắt. Kiểm tra trạng thái và làm tiếp cho xong giai đoạn data hoá:\n\n' + p : p, resume ? { resume: sid } : { sessionId: sid });
        const ct = store.readContract(pj);
        if (!ct) throw new Error('AI chưa tạo creatives/contract.json. Xem log ' + this.rel(path.join(this.jobDir, 'logs', 'onboard.jsonl')) + ' rồi bấm Chạy tiếp.');
        const cv = validateContract(ct);
        if (cv.errors.length) throw new Error('contract.json chưa hợp lệ: ' + cv.errors.join('; '));
        const base = ct.baseline || 'c0000';
        const bv = store.validateOne(pj, base, ct);
        if (bv.errors.length) throw new Error('Creative gốc ' + base + ' lỗi: ' + bv.errors.join('; '));
        if (!store.activeId(pj)) { store.apply(pj, base); this.log('Áp dụng baseline ' + base + ' vào active.json'); }
        store.record(pj, base, { status: 'approved', job: this.jobId, note: 'Baseline: tái hiện game gốc' });
        if (!store.runtimeStatus(pj).inScene) this.s.warning = 'Chưa thấy CreativeLoader trong scene: creative sẽ không được áp dụng khi chạy. Xem báo cáo data hoá.';
        await this.refreshEditor();
        await this.commit('Creative Factory: data hoá gameplay (contract + baseline ' + base + ')');
        this.st.onboarded = true;
        this.markDone('onboard');
        this.vars = this.makeVars();
    }

    async generate() {
        this.setPhase('generate');
        if (!this.o.count) { this.log('Số creative = 0: chỉ data hoá.'); this.progress(100); return; }
        if (this.st.done.generate) { this.log('Đã tạo creative ở lần trước.'); return; }
        const sid = this.st.sessions.generate || U.uuid();
        const resume = !!this.st.sessions.generate;
        this.st.sessions.generate = sid; this.saveState();
        const p = this.prompt('generate.md');
        await this.claude('generate', 'generate', resume ? 'Lần chạy trước bị ngắt. Kiểm tra creative nào đã có trong creatives/levels/ và làm tiếp cho đủ:\n\n' + p : p, resume ? { resume: sid } : { sessionId: sid });
        const made = this.st.ids.filter((id) => store.readCreative(this.o.project, id));
        const miss = this.st.ids.filter((id) => !made.includes(id));
        this.log('AI đã tạo ' + made.length + '/' + this.st.ids.length + ' creative' + (miss.length ? ' (thiếu ' + miss.join(', ') + ')' : ''));
        if (!made.length) throw new Error('AI chưa tạo creative nào trong creatives/levels/. Xem log rồi bấm Chạy tiếp.');
        for (const id of made) {
            // gắn nguồn gốc job/prompt vào creative (board hiện)
            const f = path.join(store.P(this.o.project).levels, id + '.json');
            const c = store.readCreative(this.o.project, id);
            if (c && (!c.source || c.source.job !== this.jobId)) {
                c.source = Object.assign({}, c.source, { job: this.jobId, prompt: String(this.o.prompt || '').slice(0, 2000) });
                if (!c.created) c.created = new Date().toISOString();
                store.writeJson(f, c);
            }
        }
        await this.refreshEditor();
        await this.commit('Creative Factory ' + this.jobId + ': AI tạo ' + made.length + ' creative');
        this.markDone('generate');
    }

    /** Kiểm (trong tiến trình node riêng, chạy cả creatives/validate.js) + chụp thumbnail. */
    async checkAndShoot(ids, sub, label) {
        const pj = this.o.project;
        ids = ids.filter((id) => store.readCreative(pj, id) || fs.existsSync(path.join(store.P(pj).levels, id + '.json')));
        const res = {};
        if (!ids.length) return res;
        const node = render.nodeExe();
        let v = {};
        if (node) {
            const r = await U.run(node, [path.join(ROOT, 'tools', 'pcf.js'), 'validate', '--project', pj, '--json', ...ids], { cwd: pj, timeout: 120000 });
            try { v = JSON.parse((r.out.trim().split(/\r?\n/).pop()) || '{}'); } catch (e) { this.log('validate không trả JSON: ' + (r.err || r.out).slice(0, 300)); }
        }
        for (const id of ids) {
            if (!v[id]) v[id] = store.validateOne(pj, id);
            res[id] = { errors: v[id].errors || [], warnings: v[id].warnings || [], render: null };
            if (res[id].errors.length) this.log('  ' + id + ': ' + res[id].errors.length + ' lỗi JSON · ' + res[id].errors[0]);
        }
        this.progress(30, 'Kiểm JSON xong', sub);
        const okIds = ids.filter((id) => !res[id].errors.length);
        if (okIds.length) {
            await this.refreshEditor();
            const previewUrl = this.ctx.getPreview ? await this.ctx.getPreview() : '';
            this.log((label || 'Chụp thumbnail') + ' ' + okIds.length + ' creative' + (previewUrl ? ' qua preview ' + previewUrl : ' (build web-mobile)'));
            const r = await render.thumbs(pj, okIds, { previewUrl, cocosPath: this.o.cocosPath, onLog: (l) => this.log(l), onSpawn: (c) => { this.child = c; } });
            this.child = null;
            this.checkStop();
            if (r.error) this.log('Không chụp được: ' + r.error);
            for (const id of okIds) res[id].render = (r.results && r.results[id]) || { ok: false, errors: [r.error || 'không chụp được'] };
        }
        this.progress(100, '', sub);
        return res;
    }

    async renderPhase() {
        this.setPhase('render');
        if (this.st.done.render) { this.log('Đã kiểm + chụp ở lần trước.'); return; }
        const pj = this.o.project;
        const ct = store.readContract(pj);
        const ids = [...this.st.ids];
        if (ct && ct.baseline && !store.thumbFile(pj, ct.baseline) && !ids.includes(ct.baseline)) ids.unshift(ct.baseline);
        if (!ids.length) { this.progress(100); return; }
        const res = await this.checkAndShoot(ids, [0, 100]);
        this.st.check = Object.assign({}, this.st.check, res);
        for (const [id, r] of Object.entries(res)) this.recordCheck(id, r);
        this.saveState();
        const bad = Object.entries(res).filter(([, r]) => r.errors.length || (r.render && !r.render.ok));
        this.log('Kiểm + chụp: ' + (Object.keys(res).length - bad.length) + ' OK, ' + bad.length + ' lỗi');
        const notApplied = Object.entries(res).filter(([, r]) => r.render && r.render.ok && !r.render.applied).map(([id]) => id);
        if (notApplied.length) this.s.warning = 'Thumbnail của ' + notApplied.join(', ') + ' chụp được nhưng creative không được áp dụng (window.__pcf.id khác): kiểm tra CreativeLoader trong scene.';
        // commit thumbnail + board trước khi người duyệt chạy: sau đó mọi thay đổi trong project là của người duyệt
        await this.commit('Creative Factory ' + this.jobId + ': kiểm JSON + thumbnail');
        this.markDone('render');
    }

    recordCheck(id, r) {
        const pj = this.o.project;
        const err = r.errors.length ? 'JSON: ' + r.errors.slice(0, 3).join('; ') : (r.render && !r.render.ok ? 'Chụp: ' + (r.render.errors || []).slice(0, 2).join('; ') : '');
        const data = { job: this.jobId, warnings: r.warnings.slice(0, 5) };
        if (err) Object.assign(data, { status: 'error', error: err });
        else Object.assign(data, { error: '', status: 'pending' });
        if (r.render && r.render.ok && !r.render.applied) data.error = 'Creative không được áp dụng khi chạy (thiếu CreativeLoader?)';
        store.record(pj, id, data);
    }

    async review() {
        this.setPhase('review');
        if (!this.st.ids.length) { this.progress(100); return; }
        if (this.st.done.review) { this.log('Đã duyệt ở lần trước.'); return; }
        const pj = this.o.project;
        const max = Math.max(1, Math.min(5, +this.o.maxRounds || 2));
        const span = 100 / max;
        let todo = this.st.reviewTodo || this.st.ids.filter((id) => store.readCreative(pj, id));
        for (let k = (this.st.reviewRound || 0) + 1; k <= max && todo.length; k++) {
            const a = (k - 1) * span;
            this.s.phaseLabel = PHASES[5].label + ' · vòng ' + k + '/' + max;
            const ready = todo.filter((id) => { const c = (this.st.check || {})[id]; return c && !c.errors.length && c.render && c.render.ok; });
            const broken = todo.filter((id) => !ready.includes(id));
            let verdicts = {};
            if (ready.length) verdicts = await this.reviewOnce(k, ready, [a, a + span * 0.5]);
            const failing = [];
            for (const id of todo) {
                const v = verdicts[id];
                const c = (this.st.check || {})[id] || { errors: ['chưa kiểm'], warnings: [] };
                if (v) store.record(pj, id, { score: Math.round(+v.score || 0), review: { verdict: v.verdict, summary: v.summary || '', issues: (v.issues || []).slice(0, 8), prompt_match: v.prompt_match, rules_ok: v.rules_ok, playable: v.playable, round: k } });
                if (broken.includes(id) || !v || v.verdict !== 'pass') failing.push({ id, verdict: v || null, check: c });
            }
            this.log('Vòng ' + k + ': ' + (todo.length - failing.length) + ' đạt, ' + failing.length + ' chưa đạt');
            this.st.reviewRound = k;
            todo = failing.map((f) => f.id);
            this.st.reviewTodo = todo;
            this.saveState();
            if (!failing.length || k === max) break;
            // AI tạo sửa (tiếp phiên generate để giữ ngữ cảnh)
            const fp = this.prompt('fix.md', {
                ROUND: k, MAX_ROUNDS: max,
                FAILING: failing.map((f) => `### ${f.id}\n` +
                    (f.check.errors.length ? '- Lỗi JSON (tool kiểm):\n' + f.check.errors.map((e) => '  - ' + e).join('\n') + '\n' : '') +
                    (f.check.render && !f.check.render.ok ? '- Lỗi khi chạy/chụp: ' + (f.check.render.errors || []).join(' | ') + '\n' : '') +
                    (f.verdict ? `- Người duyệt: ${f.verdict.verdict}, điểm ${f.verdict.score}. ${f.verdict.summary || ''}\n` + (f.verdict.issues || []).map((i) => `  - [${i.severity}] ${i.description}${i.fix_hint ? ' → ' + i.fix_hint : ''}`).join('\n') : '')).join('\n\n'),
            });
            const sid = this.st.sessions.generate;
            if (!sid) { this.st.sessions.generate = U.uuid(); this.saveState(); }
            await this.claude('fix-' + k, 'fix', fp, sid ? { resume: sid, sub: [a + span * 0.5, a + span * 0.8] } : { sessionId: this.st.sessions.generate, sub: [a + span * 0.5, a + span * 0.8] });
            await this.commit('Creative Factory ' + this.jobId + ': sửa theo duyệt vòng ' + k);
            const res = await this.checkAndShoot(todo, [a + span * 0.8, a + span], 'Chụp lại');
            this.st.check = Object.assign({}, this.st.check, res);
            for (const [id, r] of Object.entries(res)) this.recordCheck(id, r);
            this.saveState();
            await this.commit('Creative Factory ' + this.jobId + ': chụp lại sau sửa vòng ' + k);
        }
        this.markDone('review');
    }

    async reviewOnce(k, ids, sub) {
        const pj = this.o.project;
        const dir = path.join(this.jobDir, 'review', 'round-' + k);
        fs.mkdirSync(dir, { recursive: true });
        // logic: chụp lại baseline + bản đã duyệt để người duyệt so (phát hiện creative cũ bị hỏng)
        let regress = '';
        if (this.o.scope === 'logic') {
            const b = store.readBoard(pj);
            const ct = store.readContract(pj) || {};
            const keep = store.creativeIds(pj).filter((id) => ((b.items[id] || {}).status === 'approved' && !(b.items[id] || {}).hidden) || id === ct.baseline).slice(0, 12);
            if (keep.length) {
                const previewUrl = this.ctx.getPreview ? await this.ctx.getPreview() : '';
                const rr = await render.thumbs(pj, keep, { previewUrl, cocosPath: this.o.cocosPath, outDir: path.join(dir, 'regress'), build: !previewUrl, onLog: (l) => this.log(l), onSpawn: (c) => { this.child = c; } });
                this.child = null;
                regress = '\n## Kiểm hồi quy (scope logic)\n\nẢnh chụp lại SAU khi sửa code: `' + this.rel(path.join(dir, 'regress')) + '/<id>.jpg`; ảnh trước: `creatives/thumbs/<id>.jpg`. Creative: ' + keep.join(', ') +
                    (rr.error ? '\n(Chụp lại lỗi: ' + rr.error + ')' : '') + '\nSo từng cặp; khác đi mà không do creative đó yêu cầu → ghi vào `regressions` và đặt `regression_ok: false`.\n';
            }
        }
        const list = ids.map((id) => {
            const c = this.st.check[id] || {};
            return `- \`${id}\`: JSON \`creatives/levels/${id}.json\` · thumbnail \`creatives/thumbs/${id}.jpg\`` + ((c.warnings || []).length ? ' · cảnh báo: ' + c.warnings.slice(0, 3).join('; ') : '');
        }).join('\n');
        const vp = this.prompt('review.md', { ROUND: k, REVIEW_IDS: list, REVIEW_DIR: this.rel(dir), REGRESSION: regress });
        const r = await this.claude('review-' + k, 'review', vp, { sessionId: U.uuid(), jsonSchema: REVIEW_SCHEMA, sub });
        const dirty = (await this.git(['status', '--porcelain', '--', 'assets', 'settings', 'creatives'])).out.trim();
        if (dirty && this.st.cleanStart) {
            await this.git([...(this.gitIdent || []), 'stash', 'push', '-u', '-q', '-m', 'Creative Factory: thay đổi của người duyệt vòng ' + k + ' (đã hoàn tác)', '--', 'assets', 'settings', 'creatives']);
            this.log('Người duyệt đã sửa file project: đã hoàn tác (cất trong git stash).');
        }
        const v = r.structured || {};
        U.writeJson(path.join(dir, 'result.json'), v);
        const out = {};
        for (const c of Array.isArray(v.creatives) ? v.creatives : []) if (c && c.id) out[c.id] = c;
        const rec = { round: k, reviewed: ids.length, passed: Object.values(out).filter((c) => c.verdict === 'pass').length, regression_ok: v.regression_ok !== false, summary: String(v.summary || '').slice(0, 800) };
        this.s.rounds.push(rec);
        if (!rec.regression_ok) {
            this.s.warning = 'Người duyệt thấy creative cũ bị đổi sau khi sửa logic: ' + (v.regressions || []).map((x) => (x.id || '') + ' ' + x.description).join('; ').slice(0, 400);
            this.log(this.s.warning);
            for (const id of ids) if (out[id] && out[id].verdict === 'pass') { out[id].verdict = 'fail'; (out[id].issues = out[id].issues || []).push({ severity: 'blocker', description: 'Sửa logic làm hỏng creative cũ: ' + (v.regressions || []).map((x) => x.description).join('; ') }); }
        }
        this.log(`Duyệt vòng ${k}: ${rec.passed}/${ids.length} đạt${rec.regression_ok ? '' : ' · HỎNG creative cũ'}`);
        return out;
    }

    async learnPhase() {
        this.setPhase('learn');
        if (this.st.done.learn) { this.log('Đã cập nhật skill ở lần trước.'); return; }
        if (!this.st.ids.length && !this.st.onboarded) { this.progress(100); return; }
        const work = path.join(this.jobDir, 'learn', 'skills');
        try {
            fs.mkdirSync(work, { recursive: true });
            const src = path.join(this.o.project, '.claude', 'skills');
            if (fs.existsSync(src)) for (const d of fs.readdirSync(src)) if (SKILL_DIR_RE.test(d)) fs.cpSync(path.join(src, d), path.join(work, d), { recursive: true, force: true });
            const i = EFFORTS.indexOf(this.o.effort);
            const effort = i < 0 || i > 1 ? 'medium' : this.o.effort;
            const p = this.prompt('learn.md', { STATS: this.statsTable(), DATE: new Date().toISOString().slice(0, 10), RESULT: this.resultLine() });
            this.st.sessions.learn = U.uuid(); this.saveState();
            await this.claude('learn', 'learn', p, { sessionId: this.st.sessions.learn, effort });
            const r = this.syncSkills(work);
            this.st.skillSync = r;
            this.log(`Skill: cập nhật ${r.updated.length}, mới ${r.added.length}, chờ gộp tay ${r.pending.length}, từ chối ${r.rejected.length}`);
            for (const x of r.rejected) this.log('  từ chối ' + x);
            this.installSkills();
            this.markDone('learn');
        } catch (e) {
            if (this.stopped || e.message === '__stopped__') throw e;
            this.s.warning = 'Chưa cập nhật được skill: ' + e.message;
            this.log(this.s.warning);
        }
    }

    resultLine() {
        const b = store.readBoard(this.o.project);
        const ids = this.st.ids;
        const pass = ids.filter((id) => ((b.items[id] || {}).review || {}).verdict === 'pass').length;
        const err = ids.filter((id) => (b.items[id] || {}).status === 'error').length;
        return `${ids.length} creative: ${pass} đạt duyệt AI, ${err} lỗi${this.st.onboarded ? ' · có data hoá lần đầu' : ''}`;
    }

    async finalize() {
        this.setPhase('finalize');
        const pj = this.o.project;
        if (!this.st.done.history) { this.appendHistory(); this.markDone('history'); }
        this.writeReport();
        await this.commit('Creative Factory ' + this.jobId + ': ' + this.resultLine());
        this.markDone('finalize');
        this.st.status = 'done';
        const b = store.readBoard(pj);
        const errs = this.st.ids.filter((id) => (b.items[id] || {}).status === 'error');
        if (errs.length) this.s.warning = (this.s.warning ? this.s.warning + '\n' : '') + errs.length + ' creative lỗi (' + errs.join(', ') + '): xem trên Board, mục "Lỗi".';
        this.progress(100, 'Hoàn tất: mở Creative Board để duyệt');
    }

    // ---------------------------------------------------------------- yêu cầu bổ sung khi đang chạy
    addRequest(text) {
        text = String(text || '').trim();
        if (!text || !this.st) return null;
        const r = { n: this.st.requests.length + 1, at: new Date().toLocaleString(), text };
        this.st.requests.push(r);
        this.s.requests = this.st.requests;
        const f = path.join(this.jobDir, 'requests.md');
        if (!fs.existsSync(f)) fs.writeFileSync(f, '# Yêu cầu bổ sung của người dùng (gửi trong lúc job chạy)\n');
        fs.appendFileSync(f, `\n## #${r.n} · ${r.at}\n\n${text}\n`);
        this.saveState();
        this.log('Yêu cầu bổ sung #' + r.n + ': ' + text.slice(0, 200));
        return r;
    }

    async refreshEditor() {
        if (!this.ctx.refresh) return;
        try { await this.ctx.refresh(); this.log('Editor đã nhập lại asset.'); } catch (e) { this.log('Không refresh được editor: ' + e.message); }
    }

    // ---------------------------------------------------------------- skill (giống Playable Factory, tiền tố pcf-)
    installSkills() {
        const dst = path.join(this.o.project, '.claude', 'skills');
        this.st.skillBase = {};
        if (fs.existsSync(SKILLS)) {
            for (const d of fs.readdirSync(SKILLS)) {
                if (!SKILL_DIR_RE.test(d) || !fs.statSync(path.join(SKILLS, d)).isDirectory()) continue;
                fs.cpSync(path.join(SKILLS, d), path.join(dst, d), { recursive: true, force: true });
            }
            for (const rel of listSkillFiles(SKILLS)) this.st.skillBase[rel] = sha1(fs.readFileSync(path.join(SKILLS, rel)));
        }
        this.saveState();
        this.log('Đã chép ' + Object.keys(this.st.skillBase).length + ' file skill pcf-* vào .claude/skills/');
    }

    syncSkills(work) {
        const res = { updated: [], added: [], pending: [], rejected: [] };
        const d = new Date(), z = (n) => String(n).padStart(2, '0');
        const stamp = `${d.getFullYear()}${z(d.getMonth() + 1)}${z(d.getDate())}-${z(d.getHours())}${z(d.getMinutes())}${z(d.getSeconds())}_` + U.safeName(store.gameName(this.o.project)) + '_' + this.jobId;
        const eol = (t) => t.replace(/\r\n/g, '\n');
        for (const rel of listSkillFiles(work)) {
            const top = rel.split('/')[0];
            if (!SKILL_DIR_RE.test(top) || path.basename(rel) === 'history.md') continue;
            if (!/\.md$/i.test(rel)) { res.rejected.push(rel + ' (chỉ nhận .md)'); continue; }
            const text = eol(fs.readFileSync(path.join(work, rel), 'utf8'));
            const lib = path.join(SKILLS, rel);
            const oldRaw = fs.existsSync(lib) ? fs.readFileSync(lib, 'utf8') : null;
            const old = oldRaw == null ? null : eol(oldRaw);
            if (old === text) continue;
            const lines = text.split('\n').length;
            if (lines > SKILL_HARD_LINES || text.length > 40000) { res.rejected.push(rel + ' (' + lines + ' dòng, quá dài)'); continue; }
            if (old != null && (old.match(FIXED_RE) || []).join('\n') !== (text.match(FIXED_RE) || []).join('\n')) { res.rejected.push(rel + ' (khối PCF:FIXED bị sửa)'); continue; }
            if (old == null && path.basename(rel) === 'SKILL.md' && !/^---\s*\n[\s\S]*?\bname:\s*\S[\s\S]*?\bdescription:\s*\S[\s\S]*?\n---/.test(text)) { res.rejected.push(rel + ' (SKILL.md mới thiếu frontmatter)'); continue; }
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

    // ---------------------------------------------------------------- số liệu, báo cáo
    addStats(phaseId, s) {
        if (!s) return;
        const key = phaseId.replace(/-\d+$/, '');
        const a = this.st.stats[key] = this.st.stats[key] || { ms: 0, calls: 0, turns: 0, tools: 0, inTok: 0, cacheTok: 0, outTok: 0 };
        a.calls++; a.ms += s.ms || 0; a.turns += s.turns || 0; a.tools += s.tools || 0;
        a.inTok += s.inTok || 0; a.cacheTok += s.cacheTok || 0; a.outTok += s.outTok || 0;
        if (s.usageStart && !this.st.usageStart) this.st.usageStart = s.usageStart;
        if (s.usageEnd) this.st.usageEnd = s.usageEnd;
    }

    statsTable() {
        const st = this.st.stats || {};
        const order = ['onboard', 'generate', 'review', 'fix', 'learn'];
        const keys = Object.keys(st).sort((a, b) => order.indexOf(a) - order.indexOf(b));
        if (!keys.length) return '_(chưa có số liệu)_';
        const k = (n) => (n >= 1000 ? Math.round(n / 1000) + 'k' : String(n));
        const rows = keys.map((x) => { const a = st[x]; return `| ${x} | ${a.calls} | ${(a.ms / 60000).toFixed(1)} | ${a.turns} | ${a.tools} | ${k(a.inTok)} (+${k(a.cacheTok)} cache) | ${k(a.outTok)} |`; });
        const pct = (w) => (w ? Object.entries(w).map(([n, v]) => n + ' ' + Math.round(v * 100) + '%').join(', ') : '?');
        return ['| Giai đoạn | Số phiên | Phút | Lượt | Lần gọi tool | Token vào | Token ra |', '|---|---|---|---|---|---|---|', ...rows, '', `Hạn mức gói: đầu job ${pct(this.st.usageStart)} → cuối ${pct(this.st.usageEnd)}.`].join('\n');
    }

    appendHistory() {
        try {
            const f = path.join(SKILLS, 'pcf-creative-playbook', 'history.md');
            if (!fs.existsSync(f)) return;
            const st = this.st.stats || {};
            const total = Object.values(st).reduce((n, a) => n + a.ms, 0);
            const per = Object.entries(st).map(([k, a]) => k + ' ' + Math.round(a.ms / 60000)).join(', ');
            const out = Object.values(st).reduce((n, a) => n + a.outTok, 0);
            const w = (n) => { const a = this.st.usageStart && this.st.usageStart[n], b = this.st.usageEnd && this.st.usageEnd[n]; return a == null || b == null ? '?' : Math.round(a * 100) + '→' + Math.round(b * 100) + '%'; };
            const cell = (s) => String(s).replace(/\|/g, '/').replace(/\s+/g, ' ');
            const row = `| ${new Date().toISOString().slice(0, 10)} | ${cell(store.gameName(this.o.project))} | ${cell(this.o.model)} · ${cell(this.o.effort)} | ${this.o.scope} | ${cell(this.resultLine())} | ${Math.round(total / 60000)} | ${per} | ${Math.round(out / 1000)}k | ${w('five_hour')} | ${w('seven_day')} | ${cell(String(this.o.prompt || '').slice(0, 80))} |`;
            fs.appendFileSync(f, row + '\n');
        } catch (e) { this.log('Không ghi được history.md: ' + e.message); }
    }

    publicOpts() {
        const o = this.o;
        return { project: o.project, video: o.video || '', apk: o.apk || '', unity: o.unity || '', html: o.html || '', prompt: o.prompt || '', count: o.count, scope: o.scope, baseOn: o.baseOn || '', model: o.model, effort: o.effort, maxRounds: o.maxRounds, reonboard: !!o.reonboard };
    }

    writeReport() {
        const o = this.o, pj = o.project;
        const b = store.readBoard(pj);
        const rows = this.st.ids.map((id) => {
            const it = b.items[id] || {};
            const c = store.readCreative(pj, id);
            const rv = it.review || {};
            return `| ${id} | ${c ? String(c.name || '').replace(/\|/g, '/') : '_(AI chưa tạo)_'} | ${it.status || '—'} | ${it.score == null ? '—' : it.score} | ${String(rv.summary || it.error || '').replace(/\|/g, '/').replace(/\s+/g, ' ').slice(0, 200)} |`;
        });
        const md = [
            '# Creative Factory · job ' + this.jobId + ' · ' + store.gameName(pj),
            '',
            `- Thời gian: ${new Date(this.s.startedAt).toLocaleString()} → ${new Date().toLocaleString()}`,
            `- Model: \`${o.model}\` · effort \`${o.effort}\` · scope \`${o.scope}\` · dựa trên: ${o.baseOn || 'baseline'}`,
            `- Đầu vào tham khảo: video ${o.video || '—'} · APK ${o.apk || '—'} · Unity ${o.unity || '—'} · HTML ${o.html || '—'}`,
            `- Kết quả: **${this.resultLine()}**`,
            '',
            '## Yêu cầu',
            '',
            '```',
            String(o.prompt || '(không có)'),
            '```',
            '',
            this.st.requests.length ? '## Yêu cầu bổ sung khi chạy\n\n' + this.st.requests.map((r) => `- #${r.n} (${r.at}): ${r.text.replace(/\s+/g, ' ').slice(0, 300)}`).join('\n') + '\n' : '',
            '## Creative',
            '',
            '| Id | Tên | Trạng thái | Điểm AI | Nhận xét |',
            '|---|---|---|---|---|',
            ...rows,
            '',
            '## Các vòng duyệt',
            '',
            this.s.rounds.length ? this.s.rounds.map((r) => `- Vòng ${r.round}: ${r.passed}/${r.reviewed} đạt${r.regression_ok ? '' : ' · creative cũ bị hỏng'} · ${r.summary}`).join('\n') : '- Không có.',
            '',
            '## Thời gian và token',
            '',
            this.statsTable(),
            '',
            '## Skill',
            '',
            this.st.skillSync ? `- Cập nhật: ${this.st.skillSync.updated.join(', ') || '—'}\n- Mới: ${this.st.skillSync.added.join(', ') || '—'}\n- Chờ gộp tay: ${this.st.skillSync.pending.join(', ') || '—'}\n- Từ chối: ${this.st.skillSync.rejected.join(', ') || '—'}` : '- Chưa cập nhật.',
            '',
            '## File',
            '',
            '- `creatives/contract.json`: hợp đồng của game (params, skin slot, feature, luật cốt lõi)',
            '- `creatives/levels/<id>.json`: creative; `creatives/thumbs/<id>.jpg`: thumbnail; `creatives/board.json`: trạng thái duyệt',
            `- \`${this.rel(this.jobDir)}/generate-report.md\`: báo cáo của AI tạo; \`review/round-*/\`: báo cáo người duyệt`,
            `- \`${this.rel(this.jobDir)}/logs/\`: log từng phiên Claude`,
            '',
            '## Phiên Claude (`claude --resume <id>` trong thư mục project)',
            '',
            ...Object.entries(this.st.sessions || {}).map(([k, v]) => `- ${k}: \`${v}\``),
            '',
            '## Việc cho người',
            '',
            '1. Mở **Tools → Creative Board**: xem thumbnail, Chơi thử, **Duyệt** / **Loại**.',
            '2. Creative muốn xuất: bấm **Áp dụng** (ghi vào `active.json`), rồi Build như thường (docs/03).',
        ].join('\n');
        const p = path.join(this.jobDir, 'report.md');
        fs.writeFileSync(p, md);
        this.s.report = p;
        this.log('Báo cáo: ' + p);
    }
}

function sha1(buf) { return require('crypto').createHash('sha1').update(buf).digest('hex'); }

function listSkillFiles(dir, rel = '') {
    const out = [];
    let list = [];
    try { list = fs.readdirSync(path.join(dir, rel), { withFileTypes: true }); } catch (e) { return out; }
    for (const d of list) {
        if (d.name.startsWith('.')) continue;
        const r = rel ? rel + '/' + d.name : d.name;
        if (d.isDirectory()) out.push(...listSkillFiles(dir, r)); else out.push(r);
    }
    return out;
}

module.exports = { Job, PHASES, validate, cleanPath, lastJob, REVIEW_SCHEMA, MAX_COUNT };
