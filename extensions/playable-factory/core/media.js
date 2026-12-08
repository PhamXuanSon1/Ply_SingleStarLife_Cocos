'use strict';
/* Tách video gameplay thành frame, contact sheet và audio để AI đọc (chỉ đọc file video gốc). */
const fs = require('fs');
const path = require('path');
const { run } = require('./util');

function parseDuration(text) {
    const m = /Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)/.exec(text || '');
    return m ? (+m[1]) * 3600 + (+m[2]) * 60 + parseFloat(m[3]) : 0;
}

function parseVideoInfo(text) {
    const v = /Stream #[^\n]*Video:[^\n]*?(\d{2,5})x(\d{2,5})[^\n]*?(?:(\d+(?:\.\d+)?) fps)?/.exec(text || '');
    return {
        width: v ? +v[1] : 0,
        height: v ? +v[2] : 0,
        fps: v && v[3] ? parseFloat(v[3]) : 0,
        hasAudio: /Stream #[^\n]*Audio:/.test(text || ''),
    };
}

/**
 * @param {string} ffmpeg
 * @param {string} video
 * @param {string} outDir  <project mới>/.factory/video
 * @param {(msg:string, pct:number)=>void} report
 * @param {(child)=>void} onSpawn
 */
async function extractVideo(ffmpeg, video, outDir, report, onSpawn) {
    fs.mkdirSync(outDir, { recursive: true });
    const probe = await run(ffmpeg, ['-hide_banner', '-i', video], { timeout: 60000, onSpawn });
    const duration = parseDuration(probe.err);
    const info = parseVideoInfo(probe.err);
    if (!duration) throw new Error('ffmpeg không đọc được video: ' + (probe.err || '').split('\n').slice(-3).join(' '));

    // Frame chi tiết: tối đa ~240 ảnh, 0.5–4 fps
    const fps = Math.max(0.5, Math.min(4, Math.floor((240 / duration) * 2) / 2 || 0.5));
    const framesDir = path.join(outDir, 'frames');
    fs.mkdirSync(framesDir, { recursive: true });
    report('Tách frame ' + fps + ' fps', 10);
    const portrait = info.height >= info.width;
    const scale = portrait ? 'scale=540:-2' : 'scale=-2:540';
    let r = await run(ffmpeg, ['-hide_banner', '-y', '-i', video, '-vf', 'fps=' + fps + ',' + scale, '-q:v', '3', path.join(framesDir, 'f_%04d.jpg')], { timeout: 600000, onSpawn });
    if (r.code !== 0) throw new Error('ffmpeg tách frame lỗi: ' + r.err.split('\n').slice(-3).join(' '));

    // Contact sheet: 1 fps, lưới 5x4 = 20 giây mỗi tấm
    report('Tạo contact sheet', 50);
    const sheetsDir = path.join(outDir, 'sheets');
    fs.mkdirSync(sheetsDir, { recursive: true });
    const tscale = portrait ? 'scale=216:-2' : 'scale=-2:216';
    // Windows không có fontconfig mặc định: chỉ rõ font
    const winFont = 'C:/Windows/Fonts/arial.ttf';
    const font = process.platform === 'win32' && fs.existsSync(winFont) ? "fontfile='C\\:/Windows/Fonts/arial.ttf':" : '';
    r = await run(ffmpeg, ['-hide_banner', '-y', '-i', video, '-vf',
        'fps=1,' + tscale + ',drawtext=' + font + "text='%{pts\\:hms}':x=4:y=4:fontsize=14:fontcolor=yellow:box=1:boxcolor=black@0.6,tile=5x4",
        '-q:v', '3', path.join(sheetsDir, 'sheet_%03d.jpg')], { timeout: 600000, onSpawn });
    if (r.code !== 0) {
        // Bản ffmpeg không có drawtext: làm lại không có nhãn giờ
        r = await run(ffmpeg, ['-hide_banner', '-y', '-i', video, '-vf', 'fps=1,' + tscale + ',tile=5x4', '-q:v', '3', path.join(sheetsDir, 'sheet_%03d.jpg')], { timeout: 600000, onSpawn });
    }

    // Âm thanh (để nghe/đo nhịp; AI không nghe được, nhưng dùng được để đo thời điểm có tiếng)
    let audio = '';
    if (info.hasAudio) {
        report('Tách audio', 80);
        audio = path.join(outDir, 'audio.mp3');
        r = await run(ffmpeg, ['-hide_banner', '-y', '-i', video, '-vn', '-ac', '1', '-b:a', '128k', audio], { timeout: 300000, onSpawn });
        if (r.code !== 0) audio = '';
        // Mốc có tiếng (onset thô) bằng silencedetect: AI dùng để khớp thời điểm phát SFX
        if (audio) {
            const s = await run(ffmpeg, ['-hide_banner', '-i', audio, '-af', 'silencedetect=noise=-35dB:d=0.08', '-f', 'null', '-'], { timeout: 300000, onSpawn });
            const ends = [...(s.err || '').matchAll(/silence_end:\s*([\d.]+)/g)].map((m) => +(+m[1]).toFixed(2));
            fs.writeFileSync(path.join(outDir, 'audio-onsets.json'), JSON.stringify({ note: 'Thời điểm (giây) âm thanh bắt đầu sau một quãng lặng, ngưỡng -35 dB', onsets: ends }, null, 1));
        }
    }

    const frames = fs.readdirSync(framesDir).filter((f) => f.endsWith('.jpg')).sort();
    const sheets = fs.readdirSync(sheetsDir).filter((f) => f.endsWith('.jpg')).sort();
    const lines = [
        '# Video gameplay đã tách',
        '',
        `- File gốc: ${video}`,
        `- Thời lượng: ${duration.toFixed(2)} s · ${info.width}x${info.height}${info.fps ? ' · ' + info.fps + ' fps' : ''} · ${info.hasAudio ? 'có tiếng' : 'không có tiếng'}`,
        `- Contact sheet (\`sheets/\`): ${sheets.length} tấm, mỗi tấm 20 frame, 1 frame/giây, đọc trái→phải, trên→dưới; tấm thứ k bắt đầu ở giây 20·(k−1)`,
        `- Frame chi tiết (\`frames/\`): ${frames.length} ảnh, ${fps} fps; ảnh f_NNNN.jpg ứng với thời điểm ≈ (NNNN − 1) / ${fps} giây`,
        audio ? '- Audio: `audio.mp3`; mốc bắt đầu có tiếng: `audio-onsets.json`' : '- Không có audio',
        '',
        'Cần xem kỹ một đoạn ngắn hơn: dùng ffmpeg tách thêm, ví dụ',
        '`ffmpeg -ss 12.0 -t 2 -i "<video>" -vf fps=15,scale=540:-2 .factory/video/zoom/z_%03d.jpg`',
        '',
        '| Frame | Giây |', '|---|---|',
        ...frames.map((f, i) => `| ${f} | ${(i / fps).toFixed(2)} |`),
    ];
    fs.writeFileSync(path.join(outDir, 'index.md'), lines.join('\n'));
    report('Xong video', 100);
    return { duration, fps, frames: frames.length, sheets: sheets.length, audio, ...info };
}

module.exports = { extractVideo, parseDuration };
