import { _decorator, CCClass, Component, Enum, sp } from 'cc';
import { DEBUG, EDITOR } from 'cc/env';
const { ccclass, property, executeInEditMode, requireComponent, menu } = _decorator;

/** Ký tự ngăn nhóm và giá trị trong tên skin Spine: "hat/2". */
const SEP = '/';
const NONE = '(none)';
/** Tên skin ghép do script tạo, dùng để nhận ra skin đã bị thay (xem update). */
const COMBINED_SKIN = 'SpineCharacter';

/** Gán danh sách dropdown cho một property của riêng object này (cách sp.Skeleton làm với Default Skin). */
function setEnumList(obj: object, prop: string, names: string[]): void {
    CCClass.Attr.setClassAttr(obj, prop, 'type', 'Enum');
    CCClass.Attr.setClassAttr(obj, prop, 'enumList', names.map((name, value) => ({ name, value })));
}

function enumIndex(options: string[], v: string): number {
    const i = options.indexOf(v);
    return i >= 0 ? i + 1 : 0;
}

function enumValue(options: string[], i: number): string {
    return i > 0 && i <= options.length ? options[i - 1] : '';
}

/** Một nhóm skin (thư mục trong Spine) và giá trị đang chọn, ví dụ clothes = 1. */
@ccclass('SpineSkinPart')
export class SpineSkinPart {
    @property({ readonly: true, tooltip: 'Thư mục skin trong Spine (tự điền)' })
    category = '';

    /** Giá trị đang chọn, '' = không dùng nhóm này. */
    @property
    _value = '';

    /** Các giá trị có trong Spine, do SpineCharacter nạp. */
    options: string[] = [];

    @property({ type: Enum({ [NONE]: 0 }), tooltip: 'Chọn skin của nhóm này. (none) = không dùng' })
    get value(): number { return enumIndex(this.options, this._value); }
    set value(i: number) { this._value = enumValue(this.options, i); }

    get skinName(): string {
        return this._value ? this.category + SEP + this._value : '';
    }
}

/** Một bộ trang phục + animation đặt tên sẵn, đổi bằng applyOutfit(name). */
@ccclass('SpineOutfit')
export class SpineOutfit {
    @property({ tooltip: 'Tên bộ, gọi bằng applyOutfit("chap1")' })
    name = '';

    @property({ type: [SpineSkinPart], tooltip: 'Chọn skin từng nhóm (danh sách nhóm tự lấy từ Spine)' })
    parts: SpineSkinPart[] = [];

    @property
    _animation = '';

    /** Tên animation có trong Spine, do SpineCharacter nạp. */
    animOptions: string[] = [];

    @property({ type: Enum({ [NONE]: 0 }), tooltip: 'Animation chạy khi áp bộ này. (none) = giữ animation đang chạy' })
    get animation(): number { return enumIndex(this.animOptions, this._animation); }
    set animation(i: number) { this._animation = enumValue(this.animOptions, i); }

    @property({ tooltip: 'Lặp animation' })
    loop = true;
}

/**
 * Gắn cùng node với sp.Skeleton. Ghép nhiều skin cùng lúc (sp.Skeleton gốc chỉ cho 1 skin)
 * và chọn animation chạy.
 *
 * Skin trong Spine đặt theo thư mục "<nhóm>/<giá trị>" (clothes/1, hat/2…). Inspector tự liệt kê
 * mỗi nhóm một dòng với dropdown giá trị; Animation cũng là dropdown. Không cần gõ tên.
 *
 * Code: setPart("hat", 3), applyOutfit("chap1"), play("sing/sing-happy"), setSkins([...]).
 * sp.Skeleton phải ở REALTIME (script tự chuyển). Đừng gọi thẳng spine.setSkin(): gọi refresh() sau đó.
 */
@ccclass('SpineCharacter')
@executeInEditMode
@requireComponent(sp.Skeleton)
@menu('Gameplay/SpineCharacter')
export class SpineCharacter extends Component {
    @property({ type: [SpineSkinPart], tooltip: 'Skin lúc bắt đầu, mỗi nhóm một dòng (dùng khi Start Outfit để trống)' })
    parts: SpineSkinPart[] = [];

    @property
    _animation = '';

    @property({ type: Enum({ [NONE]: 0 }), tooltip: 'Animation lúc bắt đầu (dùng khi Start Outfit để trống)' })
    get animation(): number { return enumIndex(this._animOptions, this._animation); }
    set animation(i: number) { this._animation = enumValue(this._animOptions, i); }

    @property({ tooltip: 'Lặp animation lúc bắt đầu' })
    loop = true;

    @property({ type: [SpineOutfit], tooltip: 'Các bộ skin + animation đặt tên sẵn' })
    outfits: SpineOutfit[] = [];

    @property({ tooltip: 'Tên outfit dùng lúc bắt đầu. Để trống = dùng Parts / Animation ở trên' })
    startOutfit = '';

    @property({ tooltip: 'Hiện skin + animation đang chọn ngay trong Scene editor' })
    previewInEditor = true;

    private _spine: sp.Skeleton | null = null;
    private _current: string[] = [];
    /** Slot bị ẩn hẳn (bỏ attachment khỏi skin ghép), ví dụ "glasses". */
    private _hidden: string[] = [];
    private _dirty = true;
    /** Skeleton runtime đã ghép; khác skeleton hiện tại = sp.Skeleton vừa tạo lại, phải ghép lại. */
    private _appliedSkel: sp.spine.Skeleton | null = null;
    private _editorSig = '';
    private _editorAnim = '';
    private _syncedData: sp.spine.SkeletonData | null = null;
    private _animOptions: string[] = [];
    private _categories: Map<string, string[]> = new Map();

    // ───────────── vòng đời ─────────────

    protected onLoad(): void {
        this._syncOptions();
        this._loadStart();
    }

    protected onEnable(): void {
        this._dirty = true;
    }

    protected start(): void {
        if (EDITOR) return;
        this._playStart();
    }

    protected update(): void {
        if (EDITOR) {
            this._syncOptions();
            if (!this.previewInEditor) return;
            if (this._sig() !== this._editorSig) this._loadStart();
        }
        const skel = this._runtimeSkeleton();
        // Trong editor, sp.Skeleton có thể tự đặt lại skin "default" trên cùng skeleton (vd. khi refresh asset .skel): ghép lại.
        if (skel && (this._dirty || skel !== this._appliedSkel || (EDITOR && !this._hasCombinedSkin(skel)))) this._apply();
        if (EDITOR && skel) {
            const o = this._startOutfit();
            const anim = o ? o._animation : this._animation;
            if (anim !== this._editorAnim) {
                this._editorAnim = anim;
                this._playStart();
            }
        }
    }

    // ───────────── API ─────────────

    /** sp.Skeleton trên node này. */
    get spine(): sp.Skeleton | null {
        if (!this._spine || !this._spine.isValid) this._spine = this.getComponent(sp.Skeleton);
        return this._spine;
    }

    /** Bộ skin đang ghép (bản sao). */
    get currentSkins(): string[] {
        return this._current.slice();
    }

    /**
     * Đổi một nhóm: setPart("hat", 3) → bỏ mọi "hat/…" rồi thêm "hat/3".
     * value null / rỗng = bỏ hẳn nhóm đó.
     */
    setPart(category: string, value: string | number | null): boolean {
        const prefix = category + SEP;
        this._current = this._current.filter(s => s.indexOf(prefix) !== 0);
        if (value !== null && value !== undefined && value !== '') this._current.push(prefix + value);
        return this._apply();
    }

    /** Giá trị đang dùng của một nhóm: getPart("hat") → "2", không có → null. */
    getPart(category: string): string | null {
        const prefix = category + SEP;
        const s = this._current.find(x => x.indexOf(prefix) === 0);
        return s ? s.substring(prefix.length) : null;
    }

    /** Các giá trị có của một nhóm: getPartOptions("hat") → ["1", "2", "3"]. */
    getPartOptions(category: string): string[] {
        this._syncOptions();
        return (this._categories.get(category) || []).slice();
    }

    /** Các nhóm skin trong Spine: ["clothes", "hat", "jewelry", "mic"]. */
    getCategories(): string[] {
        this._syncOptions();
        return Array.from(this._categories.keys());
    }

    /** Tên mọi animation trong Spine. */
    getAnimationNames(): string[] {
        this._syncOptions();
        return this._animOptions.slice();
    }

    /**
     * Thay toàn bộ bộ skin, ví dụ setSkins(["clothes/1", "hat/2", "mic/2"]).
     * hiddenSlots: slot bỏ trống dù skin có attachment, ví dụ ["glasses"] để dùng mũ mà không đeo kính.
     */
    setSkins(names: string[], hiddenSlots: string[] = []): boolean {
        this._current = this._unique(names);
        this._hidden = this._unique(hiddenSlots);
        return this._apply();
    }

    /** Áp outfit theo tên: đổi bộ skin, và chạy animation của outfit nếu có. */
    applyOutfit(name: string): boolean {
        const o = this._findOutfit(name);
        if (!o) {
            if (DEBUG || EDITOR) console.warn(`[SpineCharacter] Không có outfit "${name}" trên ${this.node.name}`);
            return false;
        }
        const ok = this.setSkins(this._partSkins(o.parts));
        if (o._animation) this.play(o._animation, o.loop);
        return ok;
    }

    /** Chạy animation trên track 0. */
    play(animation: string, loop = true): sp.spine.TrackEntry | null {
        const spine = this.spine;
        if (!spine || !animation || !spine.skeletonData) return null;
        if (!spine.findAnimation(animation)) {
            if (DEBUG || EDITOR) console.warn(`[SpineCharacter] Không có animation "${animation}" trên ${this.node.name}`);
            return null;
        }
        return spine.setAnimation(0, animation, loop);
    }

    /** Ghép lại bộ skin hiện tại (sau khi code khác gọi spine.setSkin). */
    refresh(): boolean {
        return this._apply();
    }

    // ───────────── nội bộ ─────────────

    /** Đọc nhóm skin + animation từ Spine, dựng dòng cho từng nhóm và gán danh sách dropdown. */
    private _syncOptions(): void {
        const skel = this._runtimeSkeleton();
        const data = skel ? skel.data : null;
        if (!data || data === this._syncedData) return;
        this._syncedData = data;

        this._categories.clear();
        for (const s of data.skins) {
            const i = s.name.indexOf(SEP);
            if (i <= 0) continue;
            const cat = s.name.substring(0, i);
            if (!this._categories.has(cat)) this._categories.set(cat, []);
            this._categories.get(cat)!.push(s.name.substring(i + 1));
        }
        this._animOptions = data.animations.map(a => a.name);

        if (!EDITOR) return;
        const animNames = [NONE, ...this._animOptions];
        setEnumList(this, 'animation', animNames);
        this.parts = this._syncParts(this.parts);
        for (const o of this.outfits) {
            if (!o) continue;
            o.animOptions = this._animOptions;
            setEnumList(o, 'animation', animNames);
            o.parts = this._syncParts(o.parts);
        }
    }

    /** Một dòng cho mỗi nhóm trong Spine (theo thứ tự Spine), giữ giá trị đã chọn. */
    private _syncParts(parts: SpineSkinPart[]): SpineSkinPart[] {
        const out: SpineSkinPart[] = [];
        this._categories.forEach((options, cat) => {
            let p = (parts || []).find(x => x && x.category === cat);
            if (!p) {
                p = new SpineSkinPart();
                p.category = cat;
            }
            p.options = options;
            setEnumList(p, 'value', [NONE, ...options]);
            CCClass.Attr.setClassAttr(p, 'value', 'displayName', cat);
            out.push(p);
        });
        return out;
    }

    private _playStart(): void {
        const spine = this.spine;
        if (!spine || !spine.skeletonData) return;
        const o = this._startOutfit();
        const anim = o ? o._animation : this._animation;
        const loop = o ? o.loop : this.loop;
        if (anim) this.play(anim, loop);
        else if (EDITOR) spine.clearTracks();
        if (EDITOR) spine.updateAnimation(0);
    }

    private _loadStart(): void {
        const o = this._startOutfit();
        this._current = this._unique(this._partSkins(o ? o.parts : this.parts));
        this._editorSig = this._sig();
        this._dirty = true;
    }

    private _partSkins(parts: SpineSkinPart[]): string[] {
        return (parts || []).map(p => p ? p.skinName : '').filter(n => !!n);
    }

    private _startOutfit(): SpineOutfit | null {
        return this.startOutfit ? this._findOutfit(this.startOutfit) : null;
    }

    private _findOutfit(name: string): SpineOutfit | null {
        return this.outfits.find(x => x && x.name === name) || null;
    }

    private _unique(names: string[]): string[] {
        const out: string[] = [];
        for (const n of names || []) if (n && out.indexOf(n) < 0) out.push(n);
        return out;
    }

    private _sig(): string {
        const outfits = this.outfits.map(o => o ? o.name + ':' + this._partSkins(o.parts).join(',') : '').join(';');
        return this._partSkins(this.parts).join(',') + '#' + this.startOutfit + '#' + outfits;
    }

    private _runtimeSkeleton(): sp.spine.Skeleton | null {
        const spine = this.spine;
        return spine && spine.skeletonData ? spine._skeleton || null : null;
    }

    /** Skeleton đang dùng skin ghép của script này (so theo tên: runtime wasm trả về object skin mới mỗi lần đọc). */
    private _hasCombinedSkin(skel: sp.spine.Skeleton): boolean {
        const s = skel.skin;
        return !!s && s.name === COMBINED_SKIN;
    }

    /** Ghép skin. Trả về false nếu skeleton chưa sẵn sàng (update sẽ ghép ở frame sau). */
    private _apply(): boolean {
        this._dirty = true;
        const spine = this.spine;
        if (!spine || !this.enabledInHierarchy) return false;
        if (EDITOR && !this.previewInEditor) return false;

        // Chế độ cache bake theo tên skin nên không hiểu skin ghép.
        if (spine.isAnimationCached()) {
            if (DEBUG || EDITOR) console.warn(`[SpineCharacter] ${this.node.name}: chuyển Spine sang REALTIME để ghép skin`);
            spine.setAnimationCacheMode(sp.Skeleton.AnimationCacheMode.REALTIME);
        }

        const skel = this._runtimeSkeleton();
        if (!skel) return false;

        const data = skel.data;
        const combined = new sp.spine.Skin(COMBINED_SKIN);
        for (const name of this._current) {
            const s = data.findSkin(name);
            if (s) combined.addSkin(s);
            else if (DEBUG || EDITOR) console.warn(`[SpineCharacter] Không có skin "${name}" trong ${spine.skeletonData.name}`);
        }

        for (const slotName of this._hidden) {
            const slot = data.findSlot(slotName);
            if (!slot) {
                if (DEBUG || EDITOR) console.warn(`[SpineCharacter] Không có slot "${slotName}" trong ${spine.skeletonData.name}`);
                continue;
            }
            const names: string[] = [];
            for (const e of combined.getAttachments()) if (e.slotIndex === slot.index) names.push(e.name);
            for (const n of names) combined.removeAttachment(slot.index, n);
        }

        skel.setSkin(combined);
        skel.setSlotsToSetupPose();
        const state = spine.getState();
        if (state) state.apply(skel);
        spine.updateAnimation(0);

        this._appliedSkel = skel;
        this._dirty = false;
        return true;
    }
}
