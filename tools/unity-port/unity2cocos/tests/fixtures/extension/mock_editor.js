'use strict';
/**
 * Editor giả để test extension/main.js ngoài Creator (tests/test_extension.py gọi).
 *
 *   node mock_editor.js <config.json>
 *
 * config:
 *   main          đường dẫn main.js
 *   project       Editor.Project.path;  appPath: Editor.App.path
 *   env           { TÊN: giá trị | null }: đặt / xoá biến môi trường trước khi gọi
 *   replies       { "<gói>:<tin nhắn>": {value} | {throw} | {hang} | {map: {tham số đầu: giá trị}} }
 *   spawn         null = spawn thật; hoặc spawn giả:
 *                   probes { "<lệnh python>": {code, out} | {error: 'ENOENT'} | {hang} }  (lệnh không có -> ENOENT)
 *                   runs   [ {chunks: [{stream, text | hex}], code, signal, hang, error} ]  (theo thứ tự chạy)
 *   platform      deps.platform cho main.js (chỉ dùng với spawn giả);  deps: ghi đè deps khác (probeMs, queryMs)
 *   calls         [ {method | internal, args, delay} ];  parallel: true -> gọi đồng thời
 *
 * In ra stdout một JSON: { results, logs: [[mức, dòng]], requests, broadcasts, spawns }.
 */
const fs = require('fs');
const { EventEmitter } = require('events');

const cfg = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const logs = [];
const requests = [];
const broadcasts = [];
const spawns = [];

for (const [key, value] of Object.entries(cfg.env || {})) {
    if (value === null) delete process.env[key];
    else process.env[key] = value;
}

for (const level of ['log', 'warn', 'error']) {
    console[level] = (...args) => logs.push([level, args.map(String).join(' ')]);
}

const replies = cfg.replies || {};
global.Editor = {
    Project: { path: cfg.project },
    App: { path: cfg.appPath || '' },
    Panel: { open() {} },
    Message: {
        async request(pkg, message, ...args) {
            requests.push([pkg, message].concat(args));
            const r = replies[`${pkg}:${message}`];
            if (!r) return undefined;
            if (r.throw) throw new Error(r.throw);
            if (r.hang) return new Promise(() => {});
            if (r.map) return Object.prototype.hasOwnProperty.call(r.map, args[0]) ? r.map[args[0]] : null;
            return r.value;
        },
        broadcast(message, data) {
            broadcasts.push([message, data]);
        },
    },
};

const main = require(cfg.main);

// ---------------------------------------------------------------- spawn giả

let nextPid = 4000;
const hanging = new Map();
const runs = (cfg.spawn && cfg.spawn.runs) ? cfg.spawn.runs.slice() : [];

function fakeChild() {
    const child = new EventEmitter();
    child.stdout = new EventEmitter();
    child.stderr = new EventEmitter();
    child.pid = nextPid++;
    child.kill = () => {
        spawns.push({ kill: child.pid });
        setImmediate(() => child.emit('close', null, 'SIGTERM'));
        return true;
    };
    return child;
}

function emitSequence(child, steps, done) {
    const next = () => {
        if (!steps.length) return done();
        const step = steps.shift();
        const data = step.hex !== undefined ? Buffer.from(step.hex, 'hex') : Buffer.from(step.text, 'utf8');
        child[step.stream || 'stdout'].emit('data', data);
        setImmediate(next);
    };
    setImmediate(next);
}

function fakeSpawn(cmd, args, opts) {
    spawns.push({ cmd, args, cwd: (opts && opts.cwd) || null, detached: !!(opts && opts.detached) });
    const child = fakeChild();
    if (cmd === 'taskkill') {
        const target = hanging.get(Number(args[args.indexOf('/pid') + 1]));
        setImmediate(() => {
            if (target) target.emit('close', 1, null);
            child.emit('close', 0, null);
        });
        return child;
    }
    if (args[args.length - 1] === '--version') {
        const key = [cmd].concat(args.slice(0, -1)).join(' ');
        const probe = (cfg.spawn.probes || {})[key] || { error: 'ENOENT' };
        setImmediate(() => {
            if (probe.error) {
                const err = new Error(`spawn ${cmd} ${probe.error}`);
                err.code = probe.error;
                child.emit('error', err);
                child.emit('close', -4058, null);
                return;
            }
            if (probe.out) child.stdout.emit('data', Buffer.from(probe.out + '\n', 'utf8'));
            if (!probe.hang) child.emit('close', probe.code === undefined ? 0 : probe.code, null);
        });
        return child;
    }
    const run = runs.length ? runs.shift() : { code: 0 };
    if (run.error) {
        setImmediate(() => {
            const err = new Error(`spawn ${cmd} ${run.error}`);
            err.code = run.error;
            child.emit('error', err);
        });
        return child;
    }
    emitSequence(child, (run.chunks || []).slice(), () => {
        if (run.hang) hanging.set(child.pid, child);
        else child.emit('close', run.code === undefined ? 0 : run.code, run.signal || null);
    });
    return child;
}

if (cfg.spawn) {
    main._test.deps.spawn = fakeSpawn;
    main._test.deps.kill = (pid, signal) => {
        spawns.push({ groupKill: pid, signal });
        const target = hanging.get(Math.abs(pid));
        if (target) setImmediate(() => target.emit('close', null, signal));
    };
}
if (cfg.platform) main._test.deps.platform = cfg.platform;
Object.assign(main._test.deps, cfg.deps || {});

// ---------------------------------------------------------------- gọi

function delay(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms || 0));
}

async function invoke(call) {
    if (call.delay) await delay(call.delay);
    const fn = call.method ? main.methods[call.method] : main._test[call.internal];
    if (typeof fn !== 'function') return { harnessError: `không có hàm ${call.method || call.internal}` };
    try {
        const value = await fn.apply(null, call.args || []);
        return { value: value === undefined ? null : value };
    } catch (e) {
        return { error: e && e.message ? e.message : String(e), userError: e instanceof main._test.UserError };
    }
}

let finished = false;
process.on('beforeExit', () => {
    if (!finished) {
        process.stderr.write('mock_editor: hết việc trong event loop mà lời gọi chưa xong (promise treo).');
        process.exitCode = 1;
    }
});

async function runAll() {
    const calls = cfg.calls || [];
    let results;
    if (cfg.parallel) results = await Promise.all(calls.map(invoke));
    else {
        results = [];
        for (const call of calls) results.push(await invoke(call));
    }
    const extra = {};
    if (cfg.listMethods) {
        extra.methods = Object.keys(main.methods);
        extra.hasLoad = typeof main.load === 'function';
        extra.hasUnload = typeof main.unload === 'function';
    }
    finished = true;
    process.stdout.write(JSON.stringify(Object.assign({ results, logs, requests, broadcasts, spawns }, extra)));
}

runAll().catch((e) => {
    process.stderr.write(String(e && e.stack ? e.stack : e));
    process.exit(1);
});
