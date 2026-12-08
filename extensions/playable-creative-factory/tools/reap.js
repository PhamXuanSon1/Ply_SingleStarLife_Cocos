#!/usr/bin/env node
'use strict';
/*
 * reap.js: dọn trình duyệt headless (Edge/Chrome) mà playtest.js / shoot.js mở rồi bỏ lại.
 *
 * Mỗi lần chạy, playtest/shoot tạo profile tạm <tmp>/pf-playtest-xxxx hoặc <tmp>/pcf-shoot-xxxx và ghi owner.json
 * (pid của tiến trình node). Trình duyệt thuộc profile đó bị đóng khi:
 *   - tool kết thúc bình thường (closeProfile, theo tên profile: kill cả cây, kể cả tiến trình Edge tự sinh lại);
 *   - lần chạy sau thấy node chủ đã chết (bị timeout / kill cứng) → reapOrphans;
 *   - runner của Playable Factory / Creative Factory gọi sau mỗi phiên AI, hoặc chạy tay: node reap.js [--all]
 * Cũng dọn tiến trình CocosCreator.exe thừa của build CLI (cocos-build.js): con mồ côi, build mà node cha đã chết.
 * --all: đóng MỌI trình duyệt của playtest/shoot và mọi build CLI của tool (kể cả đang chạy).
 * Không đụng Edge/Chrome thường và editor Cocos của người dùng.
 */
const fs = require('fs');
const os = require('os');
const path = require('path');
const cp = require('child_process');

const PROFILE_RE = /(pf-playtest|pcf-shoot)-[A-Za-z0-9]+/;
const IS_WIN = process.platform === 'win32';

function alive(pid) {
    if (!pid) return false;
    try { process.kill(pid, 0); return true; } catch (e) { return e.code === 'EPERM'; }
}

/** [{ pid, profile }] của mọi tiến trình trình duyệt dùng profile tạm của tool. */
function toolBrowsers() {
    const out = [];
    try {
        if (IS_WIN) {
            const ps = "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe' OR Name='chrome.exe'\" | ForEach-Object { if ($_.CommandLine -match '(pf-playtest|pcf-shoot)-[A-Za-z0-9]+') { [string]$_.ProcessId + ' ' + $Matches[0] } }";
            const r = cp.spawnSync('powershell', ['-NoProfile', '-NonInteractive', '-Command', ps], { encoding: 'utf8', windowsHide: true, timeout: 30000 });
            for (const l of String(r.stdout || '').split(/\r?\n/)) { const m = /^(\d+) (\S+)$/.exec(l.trim()); if (m) out.push({ pid: +m[1], profile: m[2] }); }
        } else {
            const r = cp.spawnSync('ps', ['-eo', 'pid=,args='], { encoding: 'utf8', timeout: 15000 });
            for (const l of String(r.stdout || '').split('\n')) { const m = PROFILE_RE.exec(l); const p = /^\s*(\d+)/.exec(l); if (m && p && /chrom|edge/i.test(l)) out.push({ pid: +p[1], profile: m[0] }); }
        }
    } catch (e) { /* bỏ qua */ }
    return out;
}

function killPids(pids) {
    pids = [...new Set(pids)].filter(Boolean);
    if (!pids.length) return;
    if (IS_WIN) {
        for (let i = 0; i < pids.length; i += 40) {
            const args = ['/F', '/T'];
            for (const p of pids.slice(i, i + 40)) args.push('/PID', String(p));
            try { cp.spawnSync('taskkill', args, { windowsHide: true, timeout: 30000 }); } catch (e) { /* bỏ qua */ }
        }
    } else for (const p of pids) { try { process.kill(p, 'SIGKILL'); } catch (e) { /* bỏ qua */ } }
}

function rmDir(dir) {
    for (let i = 0; i < 5; i++) {
        try { fs.rmSync(dir, { recursive: true, force: true }); return; } catch (e) { cp.spawnSync(process.execPath, ['-e', 'setTimeout(()=>{},300)']); }
    }
}

/** Ghi pid chủ vào profile (gọi ngay sau khi tạo profile tạm). */
function markOwner(profileDir, extra) {
    try { fs.writeFileSync(path.join(profileDir, 'owner.json'), JSON.stringify(Object.assign({ pid: process.pid, at: Date.now() }, extra || {}))); } catch (e) { /* bỏ qua */ }
}

/** Đóng mọi tiến trình trình duyệt của một profile (đồng bộ) và xoá profile. */
function closeProfile(profileDir, browsers) {
    const name = path.basename(profileDir);
    killPids((browsers || toolBrowsers()).filter((b) => b.profile === name).map((b) => b.pid));
    rmDir(profileDir);
}

/**
 * Đóng trình duyệt + xoá profile của các lần chạy đã chết (node chủ không còn).
 * all = true: đóng tất cả, kể cả đang chạy. Trả về số profile đã dọn.
 */
function reapOrphans(all = false) {
    const tmp = os.tmpdir();
    let dirs = [];
    try { dirs = fs.readdirSync(tmp).filter((d) => PROFILE_RE.test(d) && new RegExp('^' + PROFILE_RE.source + '$').test(d)); } catch (e) { /* bỏ qua */ }
    const browsers = toolBrowsers();
    const dead = new Set();
    for (const d of dirs) {
        let owner = null;
        try { owner = JSON.parse(fs.readFileSync(path.join(tmp, d, 'owner.json'), 'utf8')); } catch (e) { /* profile cũ chưa có owner.json */ }
        const age = (() => { try { return Date.now() - fs.statSync(path.join(tmp, d)).mtimeMs; } catch (e) { return 0; } })();
        // cửa sổ "Chơi thử" của người dùng: chỉ dọn thư mục khi người dùng đã đóng trình duyệt (hoặc --all)
        const playing = owner && owner.play && browsers.some((b) => b.profile === d);
        const orphan = all || (owner ? !alive(owner.pid) && !playing : age > 10 * 60 * 1000);
        if (orphan) dead.add(d);
    }
    // trình duyệt còn chạy mà profile đã bị xoá (không có thư mục) cũng là mồ côi
    const known = new Set(dirs);
    for (const b of browsers) if (all || !known.has(b.profile)) dead.add(b.profile);
    if (!dead.size) return 0;
    killPids(browsers.filter((b) => dead.has(b.profile)).map((b) => b.pid));
    for (const d of dead) if (known.has(d)) rmDir(path.join(tmp, d));
    return dead.size;
}

/**
 * Tiến trình CocosCreator.exe thừa do build CLI (cocos-build.js) bỏ lại. Chỉ nhắm vào:
 *   - tiến trình con (--type=renderer / gpu-process / crashpad-handler…) mà tiến trình cha đã chết;
 *   - tiến trình `--build … build-config.json` (build CLI của tool) mà cha (node cocos-build.js) đã chết,
 *     hoặc mọi build của tool khi all = true.
 * KHÔNG bao giờ đụng editor của người dùng: editor không có `--build`, và con của nó có cha còn sống.
 * @returns {{pid:number, ppid:number, build:boolean, type:string}[]}
 */
function cocosOrphans(all = false) {
    const rows = [];
    try {
        if (IS_WIN) {
            const ps = "$live=@{}; Get-Process | ForEach-Object { $live[[int]$_.Id]=1 }; " +
                "Get-CimInstance Win32_Process -Filter \"Name='CocosCreator.exe'\" | ForEach-Object { " +
                "[string]$_.ProcessId + '|' + [string]$_.ParentProcessId + '|' + $(if ($live.ContainsKey([int]$_.ParentProcessId)) {1} else {0}) + '|' + $_.CommandLine }";
            const r = cp.spawnSync('powershell', ['-NoProfile', '-NonInteractive', '-Command', ps], { encoding: 'utf8', windowsHide: true, timeout: 30000 });
            for (const l of String(r.stdout || '').split(/\r?\n/)) {
                const m = /^(\d+)\|(\d+)\|([01])\|(.*)$/.exec(l.trim());
                if (m) rows.push({ pid: +m[1], ppid: +m[2], parentLive: m[3] === '1', cmd: m[4] });
            }
        } else {
            const r = cp.spawnSync('ps', ['-eo', 'pid=,ppid=,args='], { encoding: 'utf8', timeout: 15000 });
            const live = new Set();
            const all0 = [];
            for (const l of String(r.stdout || '').split('\n')) { const m = /^\s*(\d+)\s+(\d+)\s+(.*)$/.exec(l); if (m) { live.add(+m[1]); all0.push({ pid: +m[1], ppid: +m[2], cmd: m[3] }); } }
            for (const x of all0) if (/CocosCreator/i.test(x.cmd)) rows.push({ pid: x.pid, ppid: x.ppid, parentLive: live.has(x.ppid), cmd: x.cmd });
        }
    } catch (e) { /* bỏ qua */ }
    const out = [];
    for (const x of rows) {
        const type = (/--type=([\w-]+)/.exec(x.cmd) || [])[1] || '';
        const toolBuild = !type && /--build\b/.test(x.cmd) && /build-config\.json/.test(x.cmd);
        if (toolBuild && (all || !x.parentLive)) out.push({ pid: x.pid, ppid: x.ppid, build: true, type: '' });
        else if (type && !x.parentLive) out.push({ pid: x.pid, ppid: x.ppid, build: false, type });
    }
    return out;
}

/** Tắt tiến trình Cocos thừa của build CLI. Trả về số tiến trình đã tắt. */
function reapCocos(all = false) {
    const list = cocosOrphans(all);
    killPids(list.map((x) => x.pid));
    return list.length;
}

/** Dọn cả trình duyệt headless lẫn tiến trình Cocos build thừa. */
function reapAll(all = false) {
    return { profiles: reapOrphans(all), cocos: reapCocos(all) };
}

module.exports = { markOwner, closeProfile, reapOrphans, toolBrowsers, cocosOrphans, reapCocos, reapAll, killPids };

if (require.main === module) {
    const all = process.argv.includes('--all');
    const before = toolBrowsers().length;
    const r = reapAll(all);
    console.log('Đã dọn ' + r.profiles + ' profile trình duyệt (' + before + ' → ' + toolBrowsers().length + ' tiến trình playtest/shoot) và ' + r.cocos + ' tiến trình Cocos build thừa');
}
