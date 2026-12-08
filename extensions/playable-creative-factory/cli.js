#!/usr/bin/env node
'use strict';
/*
 * Playable Creative Factory ngoài editor.
 *
 *   node cli.js --project <game> --prompt "6 level mới khó dần" --count 6 [--scope data|logic] [--base-on c0003]
 *               [--video f] [--apk f] [--unity d] [--html f] [--model claude-opus-5-5] [--effort high] [--rounds 2]
 *               [--reonboard] [--cocos <CocosCreator.exe>]
 *   node cli.js --project <game> --resume j0003           chạy tiếp job dở
 *   node cli.js --project <game> --list                   danh sách creative + trạng thái
 *   node cli.js --project <game> --render missing|all|<id,id> [--cocos …] [--no-build]   chụp thumbnail (build web-mobile; --no-build dùng bản build có sẵn)
 *   node cli.js --project <game> --approve <id,id> | --reject <id,id> | --apply <id>
 *   node cli.js --project <game> --hide <id,id> | --unhide <id,id>    xoá khỏi board / hiện lại (file giữ nguyên)
 *   node cli.js --project <game> --delete <id,id>        xoá hẳn JSON + thumbnail (không hoàn tác, không xoá creative gốc)
 *   node cli.js --project <game> --install-runtime        chỉ chép runtime Creative vào project
 *   node cli.js --project <game> --batch-build [--from build/playable/<Name>] [--out <dir>] [--ids c0001,c0002] [--channels AppLovin,Unity] [--check]
 *               build hàng loạt: từ bản playable đã build (Build panel) → mỗi creative đã duyệt (hoặc --ids) × mỗi mạng,
 *               ra build/creatives/<Name>/<Mạng>/<Mạng>_<Name>_<id>.html|zip. --check: chỉ kiểm, không ghi file.
 * Editor không được mở project này khi chạy job / chụp (Cocos CLI cần project không bị khoá).
 */
const path = require('path');
const store = require('./core/store');
const render = require('./core/render');
const { Job, validate } = require('./core/runner');

const argv = process.argv.slice(2);
const get = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
const flag = (k) => argv.includes(k);
const list = (s) => String(s || '').split(',').map((x) => x.trim()).filter(Boolean);

async function main() {
    if (flag('--help') || flag('-h') || !argv.length) { console.log(require('fs').readFileSync(__filename, 'utf8').split('*/')[0]); return 0; }
    const project = path.resolve(get('--project', process.cwd()));
    const cocos = get('--cocos', process.env.COCOS_CREATOR || 'C:/ProgramData/cocos/editors/Creator/3.8.8/CocosCreator.exe');

    if (flag('--list')) {
        const pg = store.page(project, { size: 500 });
        console.log(`${pg.game}: ${pg.counts.all} creative (chờ ${pg.counts.pending}, duyệt ${pg.counts.approved}, loại ${pg.counts.rejected}, lỗi ${pg.counts.error}${pg.counts.hidden ? ', đã ẩn ' + pg.counts.hidden : ''}) · đang áp dụng ${pg.active || '—'}`);
        for (const s of pg.items) console.log(`${s.id}  ${s.status.padEnd(8)} ${s.score == null ? '  -' : String(s.score).padStart(3)}  ${s.thumb ? '▣' : '□'}  ${s.name}`);
        return 0;
    }
    if (flag('--install-runtime')) { const w = store.installRuntime(project); console.log(w.length ? 'Đã chép: ' + w.join(', ') : 'Runtime đã đủ.'); return 0; }
    if (flag('--batch-build')) {
        const batch = require('./core/batch');
        const o = { from: get('--from', ''), out: get('--out', ''), ids: get('--ids') ? list(get('--ids')) : undefined, channels: get('--channels') ? list(get('--channels')) : undefined };
        const ck = batch.check(project, o);
        console.log('Bản gốc: ' + (ck.from || '—') + (ck.builtAt ? ' (' + new Date(ck.builtAt).toLocaleString() + ')' : '') + ' · mạng: ' + (ck.channels.join(', ') || '—'));
        console.log('Creative: ' + (ck.ids.join(', ') || '—') + (ck.skipped.length ? ' · bỏ qua ' + ck.skipped.map((s) => s.id + ' (' + s.reason + ')').join(', ') : ''));
        for (const w of ck.warnings) console.log('⚠ ' + w);
        for (const e of ck.errors) console.error('✖ ' + e.msg);
        if (!ck.ok) return 1;
        if (flag('--check')) { console.log('OK, sẽ ghi ' + ck.total + ' file vào ' + ck.out); return 0; }
        const r = await batch.run(project, Object.assign(o, { onLog: (l) => console.log(l) }));
        return r.ok ? 0 : 1;
    }
    if (get('--approve')) { store.setStatus(project, list(get('--approve')), 'approved'); console.log('OK'); return 0; }
    if (get('--reject')) { store.setStatus(project, list(get('--reject')), 'rejected'); console.log('OK'); return 0; }
    if (get('--hide')) { console.log('Đã xoá khỏi board ' + store.setHidden(project, list(get('--hide')), true)); return 0; }
    if (get('--unhide')) { console.log('Đã hiện lại ' + store.setHidden(project, list(get('--unhide')), false)); return 0; }
    if (get('--delete')) {
        const r = store.deleteCreatives(project, list(get('--delete')));
        console.log('Đã xoá hẳn: ' + (r.deleted.join(', ') || '—') + (r.skipped.length ? ' · bỏ qua ' + r.skipped.map((s) => s.id + ' (' + s.reason + ')').join(', ') : ''));
        return 0;
    }
    if (get('--apply')) { console.log('Đã ghi ' + store.apply(project, get('--apply'))); return 0; }
    if (get('--render')) {
        const w = get('--render');
        let ids = w === 'all' || w === 'missing' ? store.visibleIds(project) : list(w);
        if (w === 'missing') ids = ids.filter((id) => !store.thumbFile(project, id));
        const r = await render.thumbs(project, ids, { cocosPath: cocos, build: !flag('--no-build'), onLog: (l) => console.log(l) });
        if (r.error) console.error('Lỗi: ' + r.error);
        return r.ok ? 0 : 1;
    }

    const o = {
        project, prompt: get('--prompt', ''), count: +get('--count', 3), scope: get('--scope', 'data'), baseOn: get('--base-on', ''),
        video: get('--video', ''), apk: get('--apk', ''), unity: get('--unity', ''), html: get('--html', ''),
        // chạy tiếp: giữ model / effort / số vòng đã lưu của job, trừ khi truyền rõ
        model: get('--model', flag('--resume') ? '' : 'claude-opus-5-5'), effort: get('--effort', flag('--resume') ? '' : 'high'),
        maxRounds: get('--rounds') ? +get('--rounds') : (flag('--resume') ? 0 : 2),
        reonboard: flag('--reonboard'), cocosPath: cocos, resume: get('--resume', ''),
    };
    if (!o.resume) { const errs = validate(o); if (errs.length) { console.error(errs.join('\n')); return 2; } }
    const job = new Job(o, { editorOpen: false, getPreview: async () => '', refresh: null });
    let shown = 0, lastLine = '';
    const timer = setInterval(() => {
        const s = job.s;
        if (shown > s.logs.length) shown = s.logs.length; // log cũ đã bị cắt bớt
        while (shown < s.logs.length) console.log(s.logs[shown++]);
        const line = `[${Math.round(s.percent)}%] ${s.phaseLabel} ${s.message || ''}`;
        if (line !== lastLine && s.status === 'running') { process.stdout.write(line + '\n'); lastLine = line; }
    }, 1000);
    process.on('SIGINT', () => job.stop());
    await job.run();
    clearInterval(timer);
    while (shown < job.s.logs.length) console.log(job.s.logs[shown++]);
    console.log('Trạng thái: ' + job.s.status + (job.s.error ? ' · ' + job.s.error : '') + (job.s.warning ? '\n' + job.s.warning : ''));
    if (job.s.report) console.log('Báo cáo: ' + job.s.report);
    return job.s.status === 'done' ? 0 : 1;
}

main().then((c) => process.exit(c || 0), (e) => { console.error(e && e.stack || e); process.exit(2); });
