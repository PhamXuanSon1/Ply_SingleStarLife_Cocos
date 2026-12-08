'use strict';
/*
 * Chạy một phiên Claude Code không tương tác (claude -p, stream-json) và đọc luồng sự kiện:
 * - dòng "PCF_PROGRESS: <0-100> | <việc>" trong text của AI → tiến độ của giai đoạn;
 * - mỗi lần gọi tool → nhích tiến độ một chút (để thanh không đứng yên) và ghi log;
 * - sự kiện result → kết quả cuối (kèm structured_output nếu có --json-schema).
 */
const fs = require('fs');
const path = require('path');
const cp = require('child_process');
const { ruleAbs, killTree } = require('./util');

const PROGRESS_RE = /(?:PCF|PF)_PROGRESS:\s*(\d{1,3})\s*(?:\|\s*(.*))?/g;

/** Dừng khi một cửa sổ hạn mức gói đã dùng từ 90% (tính theo phần trăm của gói, không theo tiền). */
const USAGE_STOP = 0.9;

/**
 * Đọc rate_limit_info của sự kiện rate_limit_event. Trả về lý do phải dừng, hoặc '' nếu còn an toàn.
 * Mục tiêu: không bao giờ dùng extra usage (tính tiền ngoài gói) và không vượt hạn mức gói.
 */
function usageVerdict(info) {
    info = info || {};
    if (info.isUsingOverage) return 'đã bắt đầu dùng extra usage (tính tiền ngoài gói)';
    if (info.overageStatus && info.overageStatus !== 'rejected') {
        return 'extra usage đang bật trong tài khoản (overageStatus=' + info.overageStatus + '), có thể bị tính tiền ngoài gói';
    }
    // allowed_warning = đã qua mốc cảnh báo (vd. 75%) nhưng vẫn được dùng: ngưỡng dừng là USAGE_STOP bên dưới
    if (info.status && info.status !== 'allowed' && info.status !== 'allowed_warning') return 'hạn mức gói không còn ở trạng thái cho phép (status=' + info.status + ')';
    for (const [name, w] of Object.entries(info.unifiedWindows || {})) {
        let u = +(w && w.utilization) || 0;
        if (u > 1) u = u / 100; // đề phòng có nơi báo theo phần trăm
        if (u >= USAGE_STOP) return 'hạn mức "' + name + '" đã dùng ' + Math.round(u * 100) + '% (ngưỡng ' + Math.round(USAGE_STOP * 100) + '%)';
    }
    return '';
}

function short(s, n = 160) {
    s = String(s == null ? '' : s).replace(/\s+/g, ' ').trim();
    return s.length > n ? s.slice(0, n - 1) + '…' : s;
}

function describeTool(name, input) {
    input = input || {};
    switch (name) {
        case 'Bash': case 'PowerShell': return name + ': ' + short(input.command, 200);
        case 'Read': return 'Đọc ' + short(input.file_path, 200);
        case 'Write': return 'Ghi ' + short(input.file_path, 200);
        case 'Edit': case 'MultiEdit': return 'Sửa ' + short(input.file_path, 200);
        case 'Glob': return 'Tìm file ' + short(input.pattern);
        case 'Grep': return 'Tìm "' + short(input.pattern, 80) + '"' + (input.path ? ' trong ' + short(input.path, 100) : '');
        case 'Task': case 'Agent': return 'Subagent: ' + short(input.description || input.prompt, 120);
        case 'TodoWrite': return 'Cập nhật todo';
        default: return name + ' ' + short(JSON.stringify(input), 140);
    }
}

/**
 * Luật quyền cho phiên: cho phép các tool làm việc, cấm Edit/Write vào các thư mục chỉ đọc.
 * @param {string[]} readOnlyDirs  base + thư mục đầu vào
 * @param {string[]} extraDeny     luật cấm thêm (vd. verify cấm sửa assets/)
 */
function buildSettings(readOnlyDirs, extraDeny = []) {
    const deny = [];
    for (const d of readOnlyDirs.filter(Boolean)) {
        const r = ruleAbs(d);
        for (const t of ['Edit', 'Write', 'MultiEdit', 'NotebookEdit']) deny.push(`${t}(${r}/**)`);
    }
    deny.push('Bash(git push:*)', 'Bash(git push)', 'PowerShell(git push:*)');
    return {
        permissions: {
            allow: ['Read', 'Glob', 'Grep', 'Edit', 'Write', 'MultiEdit', 'Bash', 'PowerShell', 'TodoWrite', 'Task', 'Agent'],
            deny: deny.concat(extraDeny),
        },
    };
}

/**
 * @param {object} o
 * @param {string} o.claude      đường dẫn claude.exe
 * @param {string} o.cwd         thư mục làm việc (project mới)
 * @param {string} o.prompt
 * @param {string} o.model
 * @param {string} o.effort
 * @param {string[]} o.addDirs
 * @param {object} o.settings
 * @param {string[]} [o.extraPath] thư mục thêm vào đầu PATH
 * @param {string} [o.sessionId] tạo phiên mới với id này
 * @param {string} [o.resume]    tiếp tục phiên cũ
 * @param {object} [o.jsonSchema]
 * @param {string} o.logFile     ghi luồng thô (jsonl)
 * @param {(pct:number,msg:string)=>void} o.onProgress
 * @param {(line:string)=>void} o.onLog
 * @param {(child)=>void} o.onSpawn
 * @param {(info:object)=>void} [o.onUsage] nhận rate_limit_info mỗi lần Claude báo hạn mức
 * @returns {Promise<{ok:boolean, result:string, structured:any, cost:number, sessionId:string, error?:string, stats:object}>}
 */
function runClaude(o) {
    return new Promise((resolve) => {
        const args = ['-p', '--output-format', 'stream-json', '--verbose',
            '--permission-mode', 'acceptEdits', '--permission-prompts', 'none',
            '--settings', JSON.stringify(o.settings)];
        if (o.model) args.push('--model', o.model);
        if (o.effort) args.push('--effort', o.effort);
        if (o.resume) args.push('--resume', o.resume);
        else if (o.sessionId) args.push('--session-id', o.sessionId);
        for (const d of (o.addDirs || []).filter(Boolean)) args.push('--add-dir', d);
        if (o.jsonSchema) args.push('--json-schema', JSON.stringify(o.jsonSchema));

        fs.mkdirSync(path.dirname(o.logFile), { recursive: true });
        const raw = fs.createWriteStream(o.logFile, { flags: 'a' });
        raw.write(JSON.stringify({ pf: 'start', at: new Date().toISOString(), args: args.filter((a) => !a.startsWith('{')) }) + '\n');

        const env = Object.assign({}, process.env);
        // Phiên con không được nghĩ mình đang chạy lồng trong một phiên Claude Code khác
        delete env.CLAUDECODE; delete env.CLAUDE_CODE_ENTRYPOINT;
        // Chỉ dùng đăng nhập gói (Pro/Max/Ultra) của Claude Code. Nếu có API key trong máy, CLI sẽ tính tiền theo API.
        delete env.ANTHROPIC_API_KEY; delete env.ANTHROPIC_AUTH_TOKEN;
        // PATH của editor có thể thiếu python/ffmpeg…: bổ sung thư mục đã dò được
        if (o.extraPath && o.extraPath.length) {
            const key = Object.keys(env).find((k) => k.toUpperCase() === 'PATH') || 'PATH';
            env[key] = o.extraPath.join(path.delimiter) + path.delimiter + (env[key] || '');
        }

        let child;
        try {
            child = cp.spawn(o.claude, args, { cwd: o.cwd, env, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'] });
        } catch (e) {
            resolve({ ok: false, error: 'Không chạy được claude: ' + e.message, result: '', structured: null, cost: 0, sessionId: '' });
            return;
        }
        if (o.onSpawn) o.onSpawn(child);
        child.stdin.on('error', () => {});
        child.stdin.end(o.prompt);

        let buf = '', errBuf = '';
        let finalEv = null;
        let usageStop = '';
        let sessionId = o.resume || o.sessionId || '';
        const t0 = Date.now();
        let tools = 0, uFirst = null, uLast = null;
        const windows = (info) => {
            const w = {};
            for (const [k, v] of Object.entries(info.unifiedWindows || {})) { let u = +(v && v.utilization) || 0; if (u > 1) u /= 100; w[k] = u; }
            return w;
        };
        const stats = () => {
            const u = (finalEv && finalEv.usage) || {};
            return {
                ms: Date.now() - t0, turns: (finalEv && finalEv.num_turns) || 0, tools,
                inTok: (u.input_tokens || 0) + (u.cache_creation_input_tokens || 0), cacheTok: u.cache_read_input_tokens || 0, outTok: u.output_tokens || 0,
                usageStart: uFirst, usageEnd: uLast,
            };
        };
        let creep = 0; // tiến độ nhích theo số tool đã gọi (tiệm cận 90)
        let marker = 0;
        const emit = (msg) => o.onProgress && o.onProgress(Math.max(marker, creep), msg);

        const handle = (line) => {
            if (!line.trim()) return;
            raw.write(line + '\n');
            let ev;
            try { ev = JSON.parse(line); } catch (e) { o.onLog && o.onLog(short(line, 300)); return; }
            if (ev.session_id) sessionId = ev.session_id;
            if (ev.type === 'system' && ev.subtype === 'init') {
                o.onLog && o.onLog('Phiên Claude ' + ev.session_id + ' · model ' + (ev.model || o.model));
            } else if (ev.type === 'assistant' && ev.message && Array.isArray(ev.message.content)) {
                if (ev.parent_tool_use_id) return; // tin nhắn của subagent: bỏ qua cho gọn log
                for (const c of ev.message.content) {
                    if (c.type === 'text' && c.text) {
                        let m, last = null;
                        PROGRESS_RE.lastIndex = 0;
                        while ((m = PROGRESS_RE.exec(c.text))) last = m;
                        if (last) {
                            marker = Math.max(marker, Math.min(100, +last[1]));
                            creep = Math.max(creep, marker);
                            emit(short(last[2] || '', 120));
                        }
                        const txt = c.text.replace(PROGRESS_RE, '').trim();
                        if (txt) o.onLog && o.onLog('AI: ' + short(txt, 400));
                    } else if (c.type === 'tool_use') {
                        tools++;
                        creep = creep + (90 - creep) * 0.012;
                        o.onLog && o.onLog('  › ' + describeTool(c.name, c.input));
                        emit('');
                    }
                }
            } else if (ev.type === 'rate_limit_event') {
                const info = ev.rate_limit_info || {};
                const w = windows(info);
                if (Object.keys(w).length) { if (!uFirst) uFirst = w; uLast = w; }
                if (o.onUsage) o.onUsage(info);
                const why = usageVerdict(info);
                if (why && !usageStop) {
                    usageStop = why;
                    o.onLog && o.onLog('DỪNG để không vượt hạn mức gói: ' + why);
                    stopChild(child);
                }
            } else if (ev.type === 'result') {
                finalEv = ev;
            }
        };

        child.stdout.on('data', (d) => {
            buf += d;
            let i;
            while ((i = buf.indexOf('\n')) >= 0) { handle(buf.slice(0, i)); buf = buf.slice(i + 1); }
        });
        child.stderr.on('data', (d) => { errBuf += d; if (errBuf.length > 20000) errBuf = errBuf.slice(-10000); });
        child.on('error', (e) => { errBuf += '\n' + e.message; });
        child.on('close', (code) => {
            if (buf) handle(buf);
            raw.write(JSON.stringify({ pf: 'end', code, at: new Date().toISOString(), stderr: errBuf.slice(-4000) }) + '\n');
            raw.end();
            if (usageStop) {
                resolve({ ok: false, error: 'Dừng để không vượt hạn mức gói: ' + usageStop, result: '', structured: null, cost: 0, sessionId, stats: stats() });
                return;
            }
            if (!finalEv) {
                resolve({ ok: false, error: 'Claude thoát (code ' + code + ') không có kết quả. ' + short(errBuf, 600), result: '', structured: null, cost: 0, sessionId, stats: stats() });
                return;
            }
            let structured = finalEv.structured_output || null;
            if (!structured && o.jsonSchema && finalEv.result) {
                try { structured = JSON.parse(finalEv.result); } catch (e) {
                    const m = /\{[\s\S]*\}/.exec(finalEv.result);
                    if (m) { try { structured = JSON.parse(m[0]); } catch (e2) { /* bỏ qua */ } }
                }
            }
            const ok = finalEv.subtype === 'success' && !finalEv.is_error;
            resolve({
                ok,
                error: ok ? '' : ('Claude báo lỗi: ' + (finalEv.subtype || '') + ' ' + short(finalEv.result || errBuf, 600)),
                result: finalEv.result || '',
                structured,
                cost: finalEv.total_cost_usd || 0,
                sessionId,
                stats: stats(),
            });
        });
    });
}

function stopChild(child) {
    if (child && child.pid) killTree(child.pid);
}

module.exports = { runClaude, buildSettings, stopChild, describeTool, usageVerdict, USAGE_STOP };
