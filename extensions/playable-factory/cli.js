#!/usr/bin/env node
'use strict';
/*
 * Chạy Playable Factory ngoài editor (cùng pipeline với panel):
 *   node extensions/playable-factory/cli.js --video "<mp4>" --apk "<apk>" --unity "<thư mục>" --html "<playable.html>" \
 *        --name MyGame --out "F:/Git/MyGame" --model claude-opus-5-5 --effort high [--rounds 3]
 * Tuỳ chọn khác: --base <project base> (mặc định: project chứa extension này), --cocos <CocosCreator.exe>,
 *   --claude <claude.exe>, --stop-after detect (chỉ chuẩn bị: copy base, tách video/HTML, nhận dạng, đánh giá đầu vào; không gọi AI).
 *   --request "<yêu cầu>": project mới → gửi kèm lần export; project đã dựng xong → chỉ làm theo yêu cầu, chấm lại, rút kinh nghiệm.
 *   --assess: chỉ in bảng đánh giá đầu vào rồi thoát.
 */
const path = require('path');
const { Job, validate } = require('./core/runner');

const argv = process.argv.slice(2);
const o = { base: path.resolve(__dirname, '..', '..'), cocosPath: process.env.COCOS_CREATOR || '' };
const map = { '--video': 'video', '--apk': 'apk', '--unity': 'unity', '--html': 'html', '--request': 'request', '--name': 'name', '--out': 'out', '--model': 'model', '--effort': 'effort', '--rounds': 'maxRounds', '--base': 'base', '--cocos': 'cocosPath', '--claude': 'claudePath', '--stop-after': 'stopAfter' };
for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '-h' || argv[i] === '--help') {
        console.log(require('fs').readFileSync(__filename, 'utf8').split('*/')[0].replace(/^[\s\S]*?\/\*/, '').replace(/^ \* ?/gm, ''));
        process.exit(0);
    }
    if (argv[i] === '--assess') { o.assess = true; continue; }
    const k = map[argv[i]];
    if (!k) { console.error('Lỗi: không hiểu tham số ' + argv[i]); process.exit(2); }
    o[k] = argv[++i];
}
o.maxRounds = +o.maxRounds || 3;
if (o.assess) {
    const S = require('./core/sources');
    const has = ['video', 'apk', 'unity', 'html'].some((k) => o[k]);
    console.log(has ? S.toMarkdown(S.assess(o, { ffmpeg: require('./core/util').findFfmpeg(o.base) })) : S.GUIDE);
    process.exit(0);
}
// --request trên project đã dựng xong → chế độ yêu cầu (dùng lại đầu vào của lần trước)
if (o.request && o.out) {
    const { inspectOutput } = require('./core/runner');
    const ins = inspectOutput(o.out);
    if (ins.kind === 'resume' && ins.built) {
        const prev = ins.opts || {};
        for (const k of ['video', 'apk', 'unity', 'html', 'name', 'model', 'effort']) if (!o[k] && prev[k]) o[k] = prev[k];
        o.mode = 'request';
    }
}
if (o.stopAfter) { o.model = o.model || '-'; o.effort = o.effort || '-'; }

const errs = validate(o);
if (errs.length) { console.error('Lỗi:\n- ' + errs.join('\n- ')); process.exit(2); }

const job = new Job(o);
let printed = 0, lastPct = -1;
job.onChange((s) => {
    const n = (s.logCount || 0) - printed;
    if (n > 0) { for (const l of s.logs.slice(-n)) console.log(l); printed = s.logCount; }
    const p = Math.floor(s.percent);
    if (p !== lastPct) { lastPct = p; process.stderr.write(`[${String(p).padStart(3)}%] ${s.phaseLabel}${s.message ? ' · ' + s.message : ''}\n`); }
});
process.on('SIGINT', () => job.stop());
job.run().then(() => {
    const s = job.s;
    console.log('\nTrạng thái: ' + s.status + (s.error ? '\n' + s.error : '') + (s.warning ? '\n' + s.warning : ''));
    process.exit(s.status === 'done' ? 0 : 1);
});
