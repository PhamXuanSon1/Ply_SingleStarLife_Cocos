#!/usr/bin/env node
'use strict';
/*
 * pcf.js: lệnh của Playable Creative Factory cho AI (và người) chạy trong thư mục project game.
 *
 *   node .pcf/tools/pcf.js validate [<id>…|--all] [--json]   kiểm creative theo creatives/contract.json (+ creatives/validate.js)
 *   node .pcf/tools/pcf.js contract                          kiểm contract.json, in tóm tắt
 *   node .pcf/tools/pcf.js list                              danh sách creative + trạng thái duyệt
 *   node .pcf/tools/pcf.js url                               cách chạy game: URL preview của editor đang mở, hoặc thư mục build
 *   node .pcf/tools/pcf.js refresh                           bảo editor đang mở project nhập lại asset + biên dịch script
 *   node .pcf/tools/pcf.js attach-loader [--scene <file>]    gắn node Creative + CreativeLoader vào scene build (một lần)
 *   node .pcf/tools/pcf.js reap [--all]                      đóng trình duyệt headless (playtest / shoot) và tiến trình Cocos build bị bỏ lại
 *   node .pcf/tools/pcf.js shot <id>… [--out <thư mục>] [--wait ms] [--steps '<json>']
 *                                                           chụp nhanh creative (mặc định .pcf/shots/<id>.jpg) để tự xem
 * Exit 0 = OK; 1 = có lỗi; 2 = sai tham số / thiếu môi trường.
 */
const fs = require('fs');
const path = require('path');
const http = require('http');
const cp = require('child_process');

const here = __dirname;
const lib = (n) => (fs.existsSync(path.join(here, 'lib', n + '.js')) ? require(path.join(here, 'lib', n)) : require(path.join(here, '..', 'core', n)));
const store = lib('store');
const V = lib('validate');

const argv = process.argv.slice(2);
const cmd = argv[0];
const flag = (k) => argv.includes(k);
const get = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
const project = path.resolve(get('--project', process.cwd()));
const positional = argv.slice(1).filter((a, i, arr) => !a.startsWith('--') && !(i > 0 && /^--(out|wait|steps|project|scene)$/.test(arr[i - 1])));

function bridge() { return store.readJson(path.join(project, '.pcf', 'editor.json'), null); }

function req(url, timeout = 120000) {
    return new Promise((resolve) => {
        const r = http.get(url, (res) => { let b = ''; res.on('data', (d) => { b += d; }); res.on('end', () => resolve({ status: res.statusCode, body: b })); });
        r.on('error', (e) => resolve({ status: 0, body: String(e.message) }));
        r.setTimeout(timeout, () => { r.destroy(); resolve({ status: 0, body: 'timeout' }); });
    });
}

async function editorAlive() {
    const b = bridge();
    if (!b || !b.port) return null;
    const r = await req('http://127.0.0.1:' + b.port + '/ping?token=' + b.token, 3000);
    return r.status === 200 ? b : null;
}

async function runTarget() {
    const b = await editorAlive();
    if (b && b.preview) return { url: b.preview, how: 'preview của editor đang mở project' };
    const dir = path.join(project, 'build', 'web-mobile');
    if (fs.existsSync(path.join(dir, 'index.html'))) return { dir, how: 'bản build build/web-mobile (build lại sau khi sửa: node .pcf/tools/cocos-build.js)' };
    return { how: 'chưa có: editor không mở project và chưa build. Chạy node .pcf/tools/cocos-build.js' };
}

async function main() {
    if (!cmd || cmd === '--help' || cmd === '-h') { console.log(fs.readFileSync(__filename, 'utf8').split('*/')[0]); return 0; }
    if (!store.isCocosProject(project)) { console.error('Lỗi: chạy trong gốc project Cocos (có package.json, assets/)'); return 2; }

    if (cmd === 'contract') {
        const ct = store.readContract(project);
        if (!ct) { console.log('Chưa có creatives/contract.json'); return 1; }
        const r = V.validateContract(ct);
        console.log(`Game: ${ct.game} · ${ct.genre || ''}\nLuật cốt lõi: ${(ct.coreRules || []).length} · params: ${Object.values(ct.params || {}).reduce((n, s) => n + Object.keys(s || {}).length, 0)} · skin slot: ${Object.keys(ct.skins || {}).join(', ') || '—'} · feature: ${Object.keys(ct.features || {}).join(', ') || '—'} · baseline: ${ct.baseline || '—'}`);
        for (const e of r.errors) console.log('LỖI  ' + e);
        for (const w of r.warnings) console.log('cảnh báo  ' + w);
        return r.errors.length ? 1 : 0;
    }

    if (cmd === 'validate') {
        const ct = store.readContract(project);
        const ids = flag('--all') || !positional.length ? store.creativeIds(project) : positional;
        const out = {};
        let bad = 0;
        for (const id of ids) {
            const r = store.validateOne(project, id, ct);
            const c = store.readCreative(project, id);
            if (c) r.errors.push(...V.runGameValidator(project, c, ct));
            out[id] = r;
            if (r.errors.length) bad++;
        }
        if (flag('--json')) console.log(JSON.stringify(out));
        else {
            for (const [id, r] of Object.entries(out)) {
                console.log((r.errors.length ? 'LỖI ' : 'OK  ') + id + (r.warnings.length ? ' (' + r.warnings.length + ' cảnh báo)' : ''));
                for (const e of r.errors) console.log('   - ' + e);
                for (const w of r.warnings) console.log('   · ' + w);
            }
            console.log(ids.length + ' creative, ' + bad + ' lỗi' + (ct ? '' : ' (chưa có contract.json: chỉ kiểm cấu trúc)'));
        }
        return bad ? 1 : 0;
    }

    if (cmd === 'list') {
        const pg = store.page(project, { size: 200 });
        console.log(`${pg.game}: ${pg.counts.all} creative (chờ ${pg.counts.pending}, duyệt ${pg.counts.approved}, loại ${pg.counts.rejected}, lỗi ${pg.counts.error}) · đang áp dụng: ${pg.active || '—'}`);
        for (const s of pg.items) console.log(`${s.id}  ${s.status.padEnd(8)} ${s.score == null ? '  -' : String(s.score).padStart(3)}  ${s.name}${s.tags.length ? '  [' + s.tags.join(', ') + ']' : ''}`);
        return 0;
    }

    if (cmd === 'url') {
        const t = await runTarget();
        console.log(t.url ? 'URL: ' + t.url : t.dir ? 'DIR: ' + t.dir : 'Không có');
        console.log('(' + t.how + ')');
        console.log('Chơi thử 1 creative: node .pcf/tools/playtest.js ' + (t.url ? '--url ' + t.url : '--dir build/web-mobile') + ' --creative creatives/levels/<id>.json --stub-sdk --steps \'[…]\'');
        return t.url || t.dir ? 0 : 1;
    }

    if (cmd === 'refresh') {
        const b = await editorAlive();
        if (!b) { console.log('Editor không mở project này: không cần refresh (cocos-build.js tự nhập asset).'); return 0; }
        const r = await req('http://127.0.0.1:' + b.port + '/refresh?token=' + b.token, 300000);
        console.log(r.status === 200 ? 'Editor đã nhập lại asset: ' + r.body : 'Refresh lỗi: ' + r.body);
        return r.status === 200 ? 0 : 1;
    }

    if (cmd === 'shot') {
        if (!positional.length) { console.error('Dùng: pcf.js shot <id>…'); return 2; }
        const t = await runTarget();
        if (!t.url && !t.dir) { console.error('Lỗi: ' + t.how); return 2; }
        const outDir = path.resolve(project, get('--out', path.join('.pcf', 'shots')));
        const items = positional.map((id) => ({ id, file: path.join(project, 'creatives', 'levels', id + '.json'), out: path.join(outDir, id + '.jpg') }));
        fs.mkdirSync(outDir, { recursive: true });
        const itemsFile = path.join(outDir, '_items.json');
        fs.writeFileSync(itemsFile, JSON.stringify(items));
        const args = [path.join(here, 'shoot.js'), t.url ? '--url' : '--dir', t.url || t.dir, '--items', itemsFile, '--wait', get('--wait', '1500')];
        if (get('--steps')) args.push('--steps', get('--steps'));
        const r = cp.spawnSync(process.execPath, args, { stdio: 'inherit' });
        console.log('Ảnh: ' + items.map((i) => path.relative(project, i.out)).join(', '));
        return r.status || 0;
    }

    if (cmd === 'reap') {
        const R = require(path.join(here, 'reap.js'));
        const r = R.reapAll(flag('--all'));
        console.log('Đã dọn ' + r.profiles + ' profile trình duyệt và ' + r.cocos + ' tiến trình Cocos build thừa; còn ' + R.toolBrowsers().length + ' tiến trình của playtest/shoot đang chạy');
        return 0;
    }

    if (cmd === 'attach-loader') {
        // Gắn node "Creative" + CreativeLoader vào scene build. Editor đang mở project: dùng Scene API của editor (rồi lưu),
        // để scene đang mở không ghi đè mất thay đổi; ngược lại sửa file .scene.
        const b = await editorAlive();
        if (b) {
            const r = await req('http://127.0.0.1:' + b.port + '/attach-loader?token=' + b.token, 120000);
            console.log(r.status === 200 ? r.body : 'Lỗi (editor): ' + r.body);
            return r.status === 200 ? 0 : 1;
        }
        const scene = get('--scene') || firstScene();
        if (!scene) { console.error('Lỗi: không thấy file .scene trong assets/'); return 2; }
        const msg = attachLoaderFile(path.resolve(project, scene));
        console.log(msg);
        return 0;
    }

    console.error('Lệnh không hợp lệ: ' + cmd + ' (xem --help)');
    return 2;
}

const LOADER_TYPE = 'b94f2ZIUfhAvJf1cn5bSxh8';
const ACTIVE_UUID = '8909d642-31b6-41c5-8503-55c9c2af1d01';
const ASSETS_PREFAB_UUID = '5ee129c8-11bc-4cf6-ab4b-a00b02c04ee2';

function firstScene() {
    const all = store.listFiles(path.join(project, 'assets')).filter((f) => f.endsWith('.scene'));
    const play = all.find((f) => /PlayScene\.scene$/.test(f)) || all[0];
    return play ? path.join('assets', play) : '';
}

/** id 22 ký tự như Cocos (_id node/component): compressUuid(uuid, 2). */
function shortId() {
    const K = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
    const h = require('crypto').randomUUID().replace(/-/g, '');
    let o = h.slice(0, 2);
    for (let i = 2; i < 32; i += 3) {
        const a = parseInt(h[i], 16), b = parseInt(h[i + 1], 16), c = parseInt(h[i + 2], 16);
        o += K[(a << 2) | (b >> 2)] + K[((b & 3) << 4) | c];
    }
    return o;
}

function attachLoaderFile(file) {
    const raw = fs.readFileSync(file, 'utf8');
    if (raw.includes(LOADER_TYPE)) return 'Scene đã có CreativeLoader: ' + path.relative(project, file);
    const a = JSON.parse(raw);
    const si = a.findIndex((o) => o && o.__type__ === 'cc.Scene');
    if (si < 0) throw new Error('không thấy cc.Scene trong ' + file);
    const scene = a[si];
    const ni = a.length, ci = a.length + 1;
    const v3 = (x, y, z) => ({ __type__: 'cc.Vec3', x, y, z });
    a.push({
        __type__: 'cc.Node', _name: 'Creative', _objFlags: 0, __editorExtras__: {}, _parent: { __id__: si }, _children: [], _active: true,
        _components: [{ __id__: ci }], _prefab: null, _lpos: v3(0, 0, 0), _lrot: { __type__: 'cc.Quat', x: 0, y: 0, z: 0, w: 1 }, _lscale: v3(1, 1, 1),
        _mobility: 0, _layer: 1073741824, _euler: v3(0, 0, 0), _id: shortId(),
    });
    a.push({
        __type__: LOADER_TYPE, _name: '', _objFlags: 0, __editorExtras__: {}, node: { __id__: ni }, _enabled: true, __prefab: null,
        source: { __uuid__: ACTIVE_UUID, __expectedType__: 'cc.JsonAsset' },
        assets: { __uuid__: ASSETS_PREFAB_UUID, __expectedType__: 'cc.Prefab' }, _id: shortId(),
    });
    // đặt trước node World (onLoad vẫn chạy trước nhờ executionOrder -1000; thứ tự chỉ để dễ nhìn)
    const kids = scene._children || (scene._children = []);
    const wi = kids.findIndex((r) => a[r.__id__] && a[r.__id__]._name === 'World');
    kids.splice(wi < 0 ? 0 : wi, 0, { __id__: ni });
    fs.writeFileSync(file, JSON.stringify(a, null, 2));
    return 'Đã gắn node Creative + CreativeLoader vào ' + path.relative(project, file) + ' (chạy validate assets để kiểm)';
}

main().then((c) => process.exit(c || 0), (e) => { console.error(e && e.stack || e); process.exit(2); });
