import { _decorator, CCString, Component, Node, sp, Tween, tween, Vec3 } from 'cc';
import { SpineCharacter } from './SpineCharacter';
import { SpineFlash } from './SpineFlash';
const { ccclass, property, menu } = _decorator;

/** Một bộ đồ: skeleton của chapter chứa bộ đồ đó + các skin ghép, và skin mic ứng với từng level mic. */
@ccclass('LookOutfit')
export class LookOutfit {
    @property({ type: sp.SkeletonData, tooltip: 'Skeleton chứa bộ đồ (mỗi chapter một file Spine)' })
    skeleton: sp.SkeletonData | null = null;

    @property({ type: [CCString], tooltip: 'Skin ghép của bộ đồ, ví dụ clothes/4, hat/4, jewelry/4' })
    skins: string[] = [];

    @property({ type: [CCString], tooltip: 'Skin mic theo level mic (phần tử 0 = mic lúc đầu). Thiếu thì dùng phần tử cuối' })
    micSkins: string[] = [];

    @property({ type: [CCString], tooltip: 'Slot ẩn khi mặc bộ này dù skin có, ví dụ glasses (mũ hat/7 kèm kính)' })
    hiddenSlots: string[] = [];

    @property({ type: [Node], tooltip: 'Mic đứng (node ngoài Spine) theo level mic khi mặc bộ này, cho skeleton không có skin mic cầm tay. Thiếu thì dùng phần tử cuối' })
    micProps: Node[] = [];
}

/**
 * Ngoại hình nhân vật theo 2 đường nâng cấp: bộ đồ (Outfit) và mic (Mic). Đổi bộ đồ có thể đổi cả skeleton
 * (bộ đồ chapter 2 nằm trong file Spine khác). Đổi xảy ra ở đỉnh lần nháy trắng của SpineFlash, animation đang chạy được giữ.
 * Bộ đồ có Mic Props thì mic là node riêng (mic đứng) bật theo level mic, node của bộ khác tắt; node vừa hiện thì nảy lên.
 * Gắn cùng node với sp.Skeleton + SpineCharacter. LookLevel nối các đường này vào nút nâng cấp.
 */
@ccclass('CharacterLook')
@menu('Gameplay/CharacterLook')
export class CharacterLook extends Component {
    @property({ type: SpineCharacter, tooltip: 'SpineCharacter cùng node' })
    character: SpineCharacter | null = null;

    @property({ type: SpineFlash, tooltip: 'Nháy trắng khi đổi. Để trống = đổi ngay' })
    flash: SpineFlash | null = null;

    @property({ type: [LookOutfit], tooltip: 'Bộ đồ theo level (phần tử 0 = lúc đầu)' })
    outfits: LookOutfit[] = [];

    @property({ tooltip: 'Số level mic (kể cả level 0)' })
    micLevels = 3;

    @property({ tooltip: 'Thời gian nảy khi mic đứng hiện ra (giây)' })
    propPop = 0.35;

    private _outfit = 0;
    private _mic = 0;
    private _started = false;
    private _propScale = new Map<Node, Vec3>();

    get outfitLevel(): number { return this._outfit; }
    get micLevel(): number { return this._mic; }

    start(): void {
        for (const o of this.outfits) for (const n of o?.micProps || []) if (n && !this._propScale.has(n)) this._propScale.set(n, n.scale.clone());
        this._apply();
        this._started = true;
    }

    setOutfit(level: number): boolean {
        if (level === this._outfit || level < 0 || level >= this.outfits.length) return false;
        this._outfit = level;
        this._change();
        return true;
    }

    setMic(level: number): boolean {
        if (level === this._mic || level < 0 || level >= this.micLevels) return false;
        this._mic = level;
        this._change();
        return true;
    }

    private _change(): void {
        if (this.flash) this.flash.play(() => this._apply());
        else this._apply();
    }

    private _apply(): void {
        const ch = this.character;
        const o = this.outfits[this._outfit];
        const spine = ch?.spine;
        if (!ch || !o || !spine) return;
        if (o.skeleton && spine.skeletonData !== o.skeleton) {
            const cur = spine.getCurrent(0);
            const anim = cur ? cur.animation.name : '';
            const loop = cur ? cur.loop : true;
            spine.skeletonData = o.skeleton;
            if (anim) ch.play(anim, loop);
        }
        const mics = o.micSkins;
        const mic = mics.length ? mics[Math.min(this._mic, mics.length - 1)] : '';
        ch.setSkins(mic ? o.skins.concat(mic) : o.skins, o.hiddenSlots);
        this._applyProps(o);
    }

    private _applyProps(o: LookOutfit): void {
        const props = o.micProps;
        const show = props.length ? props[Math.min(this._mic, props.length - 1)] : null;
        this._propScale.forEach((base, n) => {
            if (!n || !n.isValid) return;
            const on = n === show;
            if (on === n.active) return;
            n.active = on;
            if (!on || !this._started || this.propPop <= 0) return;
            Tween.stopAllByTarget(n);
            n.setScale(base.x * 0.6, base.y * 0.6, base.z);
            tween(n).to(this.propPop, { scale: base }, { easing: 'backOut' }).start();
        });
    }
}
