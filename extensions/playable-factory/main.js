'use strict';
/*
 * Playable Factory (process chính của editor): giữ job đang chạy để đóng panel vẫn chạy tiếp.
 * Panel hỏi trạng thái qua message "state" (poll). Không ghi gì vào project đang mở (base).
 */
const fs = require('fs');
const path = require('path');
const cp = require('child_process');
const U = require('./core/util');
const { Job, PHASES, validate, inspectOutput, cleanPath } = require('./core/runner');
const sources = require('./core/sources');

let job = null;
let last = null; // trạng thái của job gần nhất (sau khi xong)

function projectPath() {
    try { return Editor.Project.path; } catch (e) { return path.resolve(__dirname, '..', '..'); }
}

function cocosExe() {
    // process.execPath của editor chính là CocosCreator.exe (Windows) / Electron trong .app (macOS)
    const p = process.execPath;
    if (process.platform === 'darwin') {
        const m = /^(.*\.app)\//.exec(p);
        if (m) return path.join(m[1], 'Contents', 'MacOS', 'CocosCreator');
    }
    return p;
}

async function version(exe, args) {
    if (!exe) return '';
    const r = await U.run(exe, args || ['--version'], { timeout: 20000 });
    return (r.out || r.err).trim().split(/\r?\n/)[0].slice(0, 80);
}

exports.methods = {
    openPanel() { Editor.Panel.open('playable-factory'); },

    async env() {
        const base = projectPath();
        const claude = U.findClaude();
        const ffmpeg = U.findFfmpeg(base);
        const node = U.which('node');
        const python = U.findPython();
        const sh = U.findSh();
        const browser = U.findBrowser();
        const git = U.which('git');
        const [cv, nv, pv] = await Promise.all([version(claude), version(node), version(python)]);
        const nodeMajor = +(/v(\d+)/.exec(nv) || [0, 0])[1];
        return {
            base,
            parent: path.dirname(base),
            cocos: cocosExe(),
            items: [
                { key: 'claude', label: 'Claude Code CLI', ok: !!claude, detail: claude ? cv + ' · ' + claude : 'chưa cài: https://claude.com/claude-code', required: true },
                { key: 'git', label: 'git', ok: !!git, detail: git || 'chưa cài', required: true },
                { key: 'ffmpeg', label: 'ffmpeg (tách video)', ok: !!ffmpeg, detail: ffmpeg || 'chưa có: winget install Gyan.FFmpeg' },
                { key: 'node', label: 'Node ≥ 22 (playtest)', ok: nodeMajor >= 22, detail: node ? nv + ' · ' + node : 'chưa cài' },
                { key: 'browser', label: 'Edge / Chrome (playtest)', ok: !!browser, detail: browser || 'không thấy' },
                { key: 'python', label: 'Python ≥ 3.11 (unity-port)', ok: !!python, detail: python ? pv + ' · ' + python : 'chưa cài' },
                { key: 'sh', label: 'sh / Git Bash (detect-input)', ok: !!sh, detail: sh || 'không thấy' },
            ],
            phases: PHASES,
        };
    },

    state() {
        const s = job ? job.s : last;
        if (!s) return { status: 'idle' };
        return Object.assign({}, s, { logs: s.logs.slice(-300) });
    },

    inspectOutput(out) {
        return inspectOutput(cleanPath(out));
    },

    start(opts) {
        if (job && job.s.status === 'running') return { ok: false, error: 'Đang có một lần chạy. Dừng nó trước.' };
        const o = Object.assign({}, opts, { base: projectPath(), cocosPath: cocosExe() });
        const errs = validate(o);
        if (errs.length) return { ok: false, error: errs.join('\n') };
        job = new Job(o);
        const j = job;
        j.run().then(() => {
            last = j.s;
            const ok = j.s.status === 'done';
            try {
                if (ok) console.log('[Playable Factory] Xong: ' + j.o.out);
                else if (j.s.status === 'failed') console.error('[Playable Factory] Lỗi: ' + j.s.error);
            } catch (e) { /* bỏ qua */ }
        });
        return { ok: true };
    },

    /** Chấm nhanh các đầu vào trên form (không gọi AI). */
    assess(f) {
        f = f || {};
        const o = {};
        for (const k of ['video', 'apk', 'unity', 'html']) { const p = cleanPath(f[k]); if (p && fs.existsSync(p)) o[k] = p; }
        if (!Object.keys(o).length) return { ok: true, empty: true, markdown: sources.GUIDE };
        try {
            const a = sources.assess(o, { ffmpeg: U.findFfmpeg(projectPath()) });
            return { ok: true, markdown: sources.toMarkdown(a), primary: a.primary };
        } catch (e) { return { ok: false, error: e.message }; }
    },

    /**
     * Ô "Yêu cầu thêm" → nút Gửi.
     * - Đang chạy: ghi vào .factory/user-requests.md, AI đọc ở mốc tiến độ kế tiếp (yêu cầu tới muộn được làm riêng ở cuối).
     * - Không chạy, project đã dựng xong: chạy chế độ yêu cầu (AI sửa theo yêu cầu → chấm lại → rút kinh nghiệm).
     * - Project chưa dựng xong: chỉ ghi lại, bấm Export để chạy tiếp.
     * - Chưa có project: báo bấm Export (yêu cầu sẽ được gửi kèm).
     */
    sendRequest(f) {
        f = f || {};
        const text = String(f.request || '').trim();
        if (!text) return { ok: false, error: 'Chưa nhập yêu cầu.' };
        if (job && job.s.status === 'running') {
            if (cleanPath(f.out) && path.resolve(cleanPath(f.out)) !== path.resolve(job.o.out)) return { ok: false, error: 'Đang chạy project khác (' + job.o.out + '). Đợi xong hoặc dừng nó trước.' };
            const r = job.addRequest(text);
            return { ok: true, mode: 'live', n: r && r.n };
        }
        const out = cleanPath(f.out);
        const ins = inspectOutput(out);
        if (ins.kind !== 'resume') return { ok: true, mode: 'with-export' };
        if (!ins.built) {
            const r = Job.queueRequest(out, text, null);
            return { ok: true, mode: 'queued', n: r.n };
        }
        // dùng lại đầu vào của lần export trước, model/effort lấy theo form hiện tại
        const prev = ins.opts || {};
        const o = Object.assign({}, prev, {
            model: f.model || prev.model, effort: f.effort || prev.effort, maxRounds: prev.maxRounds || 3,
            out, base: projectPath(), cocosPath: cocosExe(), mode: 'request', request: text,
        });
        const errs = validate(o);
        if (errs.length) return { ok: false, error: errs.join('\n') };
        job = new Job(o);
        const j = job;
        j.run().then(() => { last = j.s; });
        return { ok: true, mode: 'run' };
    },

    stop() {
        if (job && job.s.status === 'running') job.stop();
        return { ok: true };
    },

    openPath(p) {
        p = cleanPath(p);
        if (!p || !fs.existsSync(p)) return { ok: false };
        try { require('electron').shell.openPath(p); return { ok: true }; } catch (e) { return { ok: false, error: e.message }; }
    },

    openInCocos(out) {
        out = cleanPath(out);
        if (!out || !fs.existsSync(path.join(out, 'package.json'))) return { ok: false, error: 'Chưa có project ở ' + out };
        try {
            const c = cp.spawn(cocosExe(), ['--project', out], { detached: true, stdio: 'ignore' });
            c.unref();
            return { ok: true };
        } catch (e) { return { ok: false, error: e.message }; }
    },
};

exports.load = function () { };
exports.unload = function () {
    // Tắt editor: dừng phiên Claude đang chạy (bấm Export lại để chạy tiếp từ giai đoạn dở)
    if (job && job.s.status === 'running') job.stop();
};
