import { Color, Component, js, MeshRenderer, Node, Prefab, Sprite, Vec2, Vec3 } from 'cc';
import { DEBUG, PREVIEW } from 'cc/env';

/**
 * Runtime của Playable Creative Factory (tool cài, không sửa tay: lần cài sau sẽ ghi đè khi đổi phiên bản).
 *
 * Mỗi creative là MỘT file JSON (`creatives/levels/<id>.json`, schema `pcf-creative/1`). Scene chỉ có một,
 * creative đang dùng được chép vào `assets/9.Levels/creatives/active.json` (nút "Áp dụng" của Creative Board).
 * Gameplay đọc mọi thứ có thể thay đổi qua singleton `creative`:
 *
 *   creative.level(this.level.json)            dữ liệu level (schema riêng của game), không có thì dùng fallback
 *   creative.applyParams(this)                 ghi đè các @property của component bằng params[<tên class>]
 *   creative.feature('timer')                  cờ tính năng (logic mở rộng bật/tắt bằng JSON, mặc định = hành vi cũ)
 *   creative.color('red', fallback)            bảng màu
 *   creative.skin('bus') / applySkin / prefabFor  đổi vật thể A thành B (prefab, mesh, material, sprite, tint, scale)
 *   creative.text('win', 'Level Win!')         chữ
 *
 * Đọc creative trong start() (hoặc onLoad của node nằm SAU node Creative trên Hierarchy): CreativeLoader chạy onLoad
 * với executionOrder -1000. Trang có `window.__PCF_CREATIVE__` thì dùng nó thay active.json, ở mọi bản (tool chụp thumbnail,
 * playtest --creative, và Build hàng loạt của Creative Board: build một lần rồi chèn JSON từng creative vào HTML).
 * v2: CreativeLoader nhận `window.__PCF_CREATIVE__` cả ở bản release (v1 chỉ preview/debug).
 */
export const CREATIVE_RUNTIME_VERSION = 2;

export interface SkinDef {
    prefab?: string;
    mesh?: string;
    material?: string;
    sprite?: string;
    tint?: string;
    scale?: number | number[];
    hidden?: boolean;
    [k: string]: any;
}

export interface CreativeData {
    $schema?: string;
    id?: string;
    name?: string;
    base?: string;
    tags?: string[];
    level?: any;
    params?: Record<string, Record<string, any>>;
    skin?: Record<string, SkinDef>;
    palette?: Record<string, string>;
    features?: Record<string, any>;
    text?: Record<string, string>;
    notes?: string;
    [k: string]: any;
}

/** Kho asset đặt tên (CreativeAssets): creative chỉ tham chiếu asset bằng tên, asset phải nằm trong kho mới vào build. */
export interface CreativeAssetLookup {
    find(kind: string, name: string): any;
}

const warn = (msg: string) => { if (DEBUG || PREVIEW) console.warn('[Creative] ' + msg); };

/** '#rgb' | '#rrggbb' | '#rrggbbaa' | [r,g,b,a] → Color; sai định dạng → null. */
export function parseColor(v: any): Color | null {
    if (v instanceof Color) return v.clone();
    if (Array.isArray(v) && v.length >= 3) return new Color(+v[0] || 0, +v[1] || 0, +v[2] || 0, v.length > 3 ? +v[3] : 255);
    if (typeof v !== 'string') return null;
    let h = v.trim().replace(/^#/, '');
    if (h.length === 3 || h.length === 4) h = h.split('').map((c) => c + c).join('');
    if (!/^[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$/.test(h)) return null;
    const n = (i: number) => parseInt(h.substr(i, 2), 16);
    return new Color(n(0), n(2), n(4), h.length === 8 ? n(6) : 255);
}

class CreativeRuntime {
    private _data: CreativeData = {};
    private _assets: CreativeAssetLookup | null = null;
    private _ready = false;

    /** CreativeLoader gọi một lần lúc onLoad. */
    init(data: CreativeData, assets: CreativeAssetLookup | null) {
        this._data = data || {};
        this._assets = assets;
        this._ready = true;
        if (DEBUG || PREVIEW) (globalThis as any).__pcf = { id: this._data.id || '', applied: true, version: CREATIVE_RUNTIME_VERSION, data: this._data };
    }

    get ready() { return this._ready; }
    get data(): CreativeData { return this._data; }
    get id(): string { return this._data.id || ''; }

    /** Dữ liệu level của creative (schema riêng của game, giống assets/9.Levels/level_NNN.json). */
    level<T = any>(fallback?: T): T {
        const lv = this._data.level;
        return (lv === undefined || lv === null ? fallback : lv) as T;
    }

    /** Một tham số trong params[section][key]; không có thì def. */
    param<T>(section: string, key: string, def: T): T {
        const s = this._data.params && this._data.params[section];
        return s && s[key] !== undefined ? (s[key] as T) : def;
    }

    /** Cờ tính năng: giá trị trong features (bool hoặc object cấu hình), không có thì def (= hành vi gốc). */
    feature<T = boolean>(key: string, def: T = false as any): T {
        const f = this._data.features;
        return f && f[key] !== undefined ? (f[key] as T) : def;
    }

    /** Màu theo khoá trong palette, hoặc chuỗi '#rrggbb' viết thẳng. */
    color(key: string, def?: Color): Color {
        const p = this._data.palette;
        const raw = p && p[key] !== undefined ? p[key] : (key && key[0] === '#' ? key : undefined);
        const c = raw !== undefined ? parseColor(raw) : null;
        if (raw !== undefined && !c) warn('màu sai định dạng: ' + key + ' = ' + raw);
        return c || (def ? def.clone() : Color.WHITE.clone());
    }

    text(key: string, def = ''): string {
        const t = this._data.text;
        return t && t[key] !== undefined ? String(t[key]) : def;
    }

    skin(slot: string): SkinDef | null {
        const s = this._data.skin;
        return (s && s[slot]) || null;
    }

    /** Asset trong kho CreativeAssets theo loại (prefab, sprite, material, mesh, texture, audio, json, any) và tên. */
    asset<T = any>(kind: string, name: string): T | null {
        if (!name) return null;
        const a = this._assets ? this._assets.find(kind, name) : null;
        if (!a) warn('không có asset "' + name + '" (' + kind + ') trong CreativeAssets.prefab');
        return a as T;
    }

    prefab(name: string): Prefab | null { return this.asset<Prefab>('prefab', name); }

    /** Prefab của skin slot (skin.<slot>.prefab), không có thì fallback. */
    prefabFor(slot: string, fallback: Prefab): Prefab {
        const sk = this.skin(slot);
        return (sk && sk.prefab && this.prefab(sk.prefab)) || fallback;
    }

    /**
     * Ghi đè @property của component bằng params[section] (mặc định section = tên class).
     * Giá trị chuỗi "@<tên>" hoặc "@<loại>:<tên>" = asset trong kho (đổi prefab/sprite/material… mà không sửa code).
     * Trả về danh sách khoá đã ghi.
     */
    applyParams(comp: Component, section?: string): string[] {
        const name = section || js.getClassName(comp);
        const p = this._data.params && this._data.params[name];
        if (!p) return [];
        const done: string[] = [];
        const target = comp as any;
        for (const key of Object.keys(p)) {
            if (!(key in target)) { warn(name + '.' + key + ' không có trên component'); continue; }
            const v = this.convert(target[key], p[key]);
            if (v === undefined) { warn(name + '.' + key + ': giá trị không hợp kiểu'); continue; }
            target[key] = v;
            done.push(key);
        }
        return done;
    }

    /** Áp skin slot lên node: hidden, mesh, material, sprite, tint, scale (trên node và các con). */
    applySkin(slot: string, node: Node): void {
        const sk = this.skin(slot);
        if (!sk || !node) return;
        if (sk.hidden) { node.active = false; return; }
        const mrs = node.getComponentsInChildren(MeshRenderer);
        if (sk.mesh) { const m = this.asset<any>('mesh', sk.mesh); if (m) for (const r of mrs) r.mesh = m; }
        if (sk.material) { const m = this.asset<any>('material', sk.material); if (m) for (const r of mrs) r.setMaterial(m, 0); }
        if (sk.sprite) {
            const f = this.asset<any>('sprite', sk.sprite);
            if (f) for (const s of node.getComponentsInChildren(Sprite)) s.spriteFrame = f;
        }
        if (sk.tint) {
            const c = parseColor(sk.tint);
            if (c) {
                for (const s of node.getComponentsInChildren(Sprite)) s.color = c;
                for (const r of mrs) {
                    const mat = r.getMaterialInstance(0);
                    if (!mat) continue;
                    for (const prop of ['mainColor', 'albedo', 'baseColor', 'u_color']) {
                        try { mat.setProperty(prop, c); break; } catch (e) { /* effect không có uniform này */ }
                    }
                }
            } else warn('tint sai định dạng ở skin ' + slot);
        }
        if (sk.scale !== undefined) {
            const s = node.scale;
            const k = Array.isArray(sk.scale) ? sk.scale : [sk.scale, sk.scale, sk.scale];
            node.setScale(s.x * (+k[0] || 1), s.y * (+k[1] || 1), s.z * (+k[2] || 1));
        }
    }

    private convert(cur: any, v: any): any {
        if (typeof v === 'string' && v[0] === '@') {
            const body = v.slice(1);
            const i = body.indexOf(':');
            return this.asset(i > 0 ? body.slice(0, i) : 'any', i > 0 ? body.slice(i + 1) : body) || undefined;
        }
        if (cur instanceof Color) return parseColor(v) || undefined;
        if (cur instanceof Vec3) return Array.isArray(v) ? new Vec3(+v[0] || 0, +v[1] || 0, +v[2] || 0) : (v && typeof v === 'object' ? new Vec3(+v.x || 0, +v.y || 0, +v.z || 0) : undefined);
        if (cur instanceof Vec2) return Array.isArray(v) ? new Vec2(+v[0] || 0, +v[1] || 0) : (v && typeof v === 'object' ? new Vec2(+v.x || 0, +v.y || 0) : undefined);
        if (typeof cur === 'number') return typeof v === 'number' || (typeof v === 'string' && v.trim() !== '' && !isNaN(+v)) ? +v : undefined;
        if (typeof cur === 'boolean') return !!v;
        if (typeof cur === 'string') return String(v);
        if (Array.isArray(cur)) return Array.isArray(v) ? v.slice() : undefined;
        return v;
    }
}

/** Singleton creative đang chạy. */
export const creative = new CreativeRuntime();
