'use strict';
/*
 * Kiểm một creative JSON (schema pcf-creative/1) theo hợp đồng của game (creatives/contract.json, schema pcf-contract/1).
 * Thuần JS, không phụ thuộc editor: dùng trong tool (store, runner) và trong .pcf/tools/pcf.js cho AI.
 *
 * Hợp đồng (AI viết ở giai đoạn data hoá, xem skill pcf-json-contract):
 * {
 *   "$schema": "pcf-contract/1", "game": "...", "genre": "...",
 *   "coreRules": ["luật cốt lõi không được đổi"],
 *   "level": { "doc": "...", "requiredKeys": ["cabins"], "optional": false },
 *   "params":   { "<Class>": { "<prop>": { "type": "number|boolean|string|color|vec3|asset|array", "min": 0, "max": 9, "default": 1, "doc": "" } } },
 *   "skins":    { "<slot>": { "doc": "", "accepts": ["prefab","mesh","material","sprite","tint","scale","hidden"] } },
 *   "features": { "<key>": { "default": false, "doc": "" } },
 *   "palette":  { "<key>": "#rrggbb" },
 *   "texts":    { "<key>": "mặc định" },
 *   "assets":   { "prefab": ["Bus"], "mesh": [], "material": [], "sprite": [], "texture": [], "audio": [], "json": [] },
 *   "baseline": "c0000"
 * }
 * Game có luật riêng (level giải được, số khách chia hết cho 3…) thì thêm creatives/validate.js:
 *   module.exports = function (creative, contract) { return ['lỗi', …]; }   // chạy trong tiến trình node riêng
 */
const fs = require('fs');
const path = require('path');

const ID_RE = /^c\d{4,}$/;
const HEX_RE = /^#([0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$/;
const SKIN_KINDS = ['prefab', 'mesh', 'material', 'sprite', 'tint', 'scale', 'hidden'];
const ASSET_KIND_OF_SKIN = { prefab: 'prefab', mesh: 'mesh', material: 'material', sprite: 'sprite' };
const TOP_KEYS = new Set(['$schema', 'id', 'name', 'base', 'tags', 'level', 'params', 'skin', 'palette', 'features', 'text', 'notes', 'source', 'created', 'thumb']);

function isObj(v) { return v && typeof v === 'object' && !Array.isArray(v); }

/** "@prefab:Truck" | "@Truck" → { kind, name } hoặc null. */
function assetRef(v) {
    if (typeof v !== 'string' || v[0] !== '@') return null;
    const b = v.slice(1);
    const i = b.indexOf(':');
    return i > 0 ? { kind: b.slice(0, i), name: b.slice(i + 1) } : { kind: 'any', name: b };
}

function hasAsset(contract, kind, name) {
    const a = (contract && contract.assets) || {};
    if (kind === 'any') return Object.values(a).some((l) => Array.isArray(l) && l.includes(name));
    return Array.isArray(a[kind]) && a[kind].includes(name);
}

function checkType(spec, v) {
    const t = spec.type;
    if (!t) return '';
    if (t === 'number') {
        if (typeof v !== 'number' || !isFinite(v)) return 'phải là số';
        if (spec.min != null && v < spec.min) return 'nhỏ hơn min ' + spec.min;
        if (spec.max != null && v > spec.max) return 'lớn hơn max ' + spec.max;
        if (spec.integer && Math.round(v) !== v) return 'phải là số nguyên';
        return '';
    }
    if (t === 'boolean') return typeof v === 'boolean' ? '' : 'phải là true/false';
    if (t === 'string') return typeof v === 'string' ? (spec.enum && !spec.enum.includes(v) ? 'phải là một trong ' + spec.enum.join(', ') : '') : 'phải là chuỗi';
    if (t === 'color') return (typeof v === 'string' && HEX_RE.test(v)) || (Array.isArray(v) && v.length >= 3) ? '' : 'màu phải dạng #rrggbb';
    if (t === 'vec3') return (Array.isArray(v) && v.length === 3 && v.every((x) => typeof x === 'number')) ? '' : 'phải là [x, y, z]';
    if (t === 'array') return Array.isArray(v) ? '' : 'phải là mảng';
    if (t === 'asset') return assetRef(v) ? '' : 'phải là "@<loại>:<tên asset>"';
    return '';
}

/**
 * @returns {{errors: string[], warnings: string[]}}
 */
function validateCreative(c, contract, opts = {}) {
    const errors = [], warnings = [];
    const E = (m) => errors.push(m), W = (m) => warnings.push(m);
    if (!isObj(c)) return { errors: ['creative phải là một object JSON'], warnings };
    contract = isObj(contract) ? contract : null;

    if (c.$schema !== 'pcf-creative/1') W('thiếu hoặc sai "$schema" (cần "pcf-creative/1")');
    if (!c.id || !ID_RE.test(c.id)) E('id phải dạng c0001 (nhận ' + JSON.stringify(c.id) + ')');
    if (opts.fileId && c.id !== opts.fileId) E('id "' + c.id + '" không khớp tên file ' + opts.fileId + '.json');
    if (!c.name || typeof c.name !== 'string') E('thiếu "name" (tên ngắn hiện trên board)');
    else if (c.name.length > 80) W('"name" dài quá 80 ký tự');
    if (c.tags != null && !(Array.isArray(c.tags) && c.tags.every((t) => typeof t === 'string'))) E('"tags" phải là mảng chuỗi');
    for (const k of Object.keys(c)) if (!TOP_KEYS.has(k)) W('khoá lạ ở gốc: "' + k + '" (runtime bỏ qua)');

    // level
    const lvSpec = (contract && contract.level) || {};
    if (c.level === undefined || c.level === null) {
        if (!lvSpec.optional) E('thiếu "level" (dữ liệu level theo schema của game)');
    } else if (typeof c.level !== 'object') E('"level" phải là object hoặc mảng');
    else if (Array.isArray(lvSpec.requiredKeys) && isObj(c.level)) {
        for (const k of lvSpec.requiredKeys) if (c.level[k] === undefined) E('level thiếu trường bắt buộc "' + k + '"');
    }

    // params
    if (c.params != null) {
        if (!isObj(c.params)) E('"params" phải là object { <Class>: { <prop>: giá trị } }');
        else for (const [sec, vals] of Object.entries(c.params)) {
            if (!isObj(vals)) { E('params.' + sec + ' phải là object'); continue; }
            const secSpec = contract && contract.params ? contract.params[sec] : undefined;
            if (contract && contract.params && !secSpec) { E('params.' + sec + ': component không có trong hợp đồng'); continue; }
            for (const [k, v] of Object.entries(vals)) {
                const spec = secSpec ? secSpec[k] : undefined;
                if (secSpec && !spec) { E('params.' + sec + '.' + k + ': tham số không có trong hợp đồng'); continue; }
                const why = spec ? checkType(spec, v) : '';
                if (why) E('params.' + sec + '.' + k + ' ' + why);
                const ref = assetRef(v);
                if (ref && contract && !hasAsset(contract, ref.kind, ref.name)) E('params.' + sec + '.' + k + ': asset "' + ref.name + '" không có trong contract.assets (thêm vào CreativeAssets.prefab và contract)');
            }
        }
    }

    // skin
    if (c.skin != null) {
        if (!isObj(c.skin)) E('"skin" phải là object { <slot>: { prefab|mesh|material|sprite|tint|scale|hidden } }');
        else for (const [slot, def] of Object.entries(c.skin)) {
            const spec = contract && contract.skins ? contract.skins[slot] : undefined;
            if (contract && contract.skins && !spec) { E('skin.' + slot + ': slot không có trong hợp đồng'); continue; }
            if (!isObj(def)) { E('skin.' + slot + ' phải là object'); continue; }
            const accepts = spec && Array.isArray(spec.accepts) ? spec.accepts : SKIN_KINDS;
            for (const [k, v] of Object.entries(def)) {
                if (!SKIN_KINDS.includes(k)) { W('skin.' + slot + '.' + k + ': khoá lạ (runtime chỉ hiểu ' + SKIN_KINDS.join(', ') + ')'); continue; }
                if (!accepts.includes(k)) E('skin.' + slot + '.' + k + ': slot này không nhận ' + k + ' (chỉ ' + accepts.join(', ') + ')');
                if (ASSET_KIND_OF_SKIN[k]) {
                    if (typeof v !== 'string' || !v) E('skin.' + slot + '.' + k + ' phải là tên asset');
                    else if (contract && !hasAsset(contract, ASSET_KIND_OF_SKIN[k], v)) E('skin.' + slot + '.' + k + ': asset "' + v + '" không có trong contract.assets.' + ASSET_KIND_OF_SKIN[k]);
                }
                if (k === 'tint' && !(typeof v === 'string' && HEX_RE.test(v))) E('skin.' + slot + '.tint phải dạng #rrggbb');
                if (k === 'scale' && !(typeof v === 'number' || (Array.isArray(v) && v.length === 3))) E('skin.' + slot + '.scale phải là số hoặc [x,y,z]');
                if (k === 'hidden' && typeof v !== 'boolean') E('skin.' + slot + '.hidden phải là true/false');
            }
        }
    }

    // features
    if (c.features != null) {
        if (!isObj(c.features)) E('"features" phải là object');
        else for (const k of Object.keys(c.features)) {
            if (contract && contract.features && !contract.features[k]) E('features.' + k + ': cờ tính năng không có trong hợp đồng (scope "chỉ dữ liệu" không được thêm logic mới)');
        }
    }

    // palette / text
    if (c.palette != null) {
        if (!isObj(c.palette)) E('"palette" phải là object');
        else for (const [k, v] of Object.entries(c.palette)) if (!(typeof v === 'string' && HEX_RE.test(v))) E('palette.' + k + ' phải dạng #rrggbb');
    }
    if (c.text != null && !isObj(c.text)) E('"text" phải là object { khoá: chuỗi }');

    return { errors, warnings };
}

/** Kiểm cả hợp đồng (lỗi cấu trúc thường gặp khi AI viết tay). */
function validateContract(ct) {
    const errors = [], warnings = [];
    if (!isObj(ct)) return { errors: ['contract.json phải là object'], warnings };
    if (ct.$schema !== 'pcf-contract/1') warnings.push('contract thiếu "$schema": "pcf-contract/1"');
    if (!ct.game) warnings.push('contract thiếu "game"');
    if (!Array.isArray(ct.coreRules) || !ct.coreRules.length) errors.push('contract cần "coreRules" (luật cốt lõi, mọi creative phải giữ)');
    for (const k of ['params', 'skins', 'features', 'palette', 'texts', 'assets']) if (ct[k] != null && !isObj(ct[k])) errors.push('"' + k + '" phải là object');
    if (isObj(ct.assets)) for (const [k, l] of Object.entries(ct.assets)) if (!Array.isArray(l)) errors.push('assets.' + k + ' phải là mảng tên');
    if (!ct.baseline) warnings.push('contract thiếu "baseline" (id creative tái hiện đúng game gốc)');
    return { errors, warnings };
}

/** Chạy creatives/validate.js riêng của game (nếu có). Gọi trong tiến trình node riêng (pcf.js), không trong editor. */
function runGameValidator(project, c, contract) {
    const f = path.join(project, 'creatives', 'validate.js');
    if (!fs.existsSync(f)) return [];
    try {
        delete require.cache[require.resolve(f)];
        const fn = require(f);
        const r = typeof fn === 'function' ? fn(c, contract) : [];
        return Array.isArray(r) ? r.map(String) : [];
    } catch (e) {
        return ['creatives/validate.js lỗi: ' + (e && e.message || e)];
    }
}

module.exports = { validateCreative, validateContract, runGameValidator, assetRef, ID_RE, SKIN_KINDS };
