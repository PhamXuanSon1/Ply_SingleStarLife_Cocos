import { _decorator, CCString, sp } from 'cc';
import { SpineCharacter } from './SpineCharacter';
import { SpineFlash } from './SpineFlash';
import { UpgradeLevel } from './UpgradeLevel';
const { ccclass, property, menu } = _decorator;

/** Một bộ đồ: skeleton của chapter chứa bộ đồ đó + các skin ghép (kể cả mic). */
@ccclass('LookOutfit')
export class LookOutfit {
    @property({ type: sp.SkeletonData, tooltip: 'Skeleton chứa bộ đồ (mỗi chapter một file Spine)' })
    skeleton: sp.SkeletonData | null = null;

    @property({ type: [CCString], tooltip: 'Skin ghép của bộ đồ, ví dụ clothes/4, hat/4, jewelry/4, mic/4' })
    skins: string[] = [];

    @property({ type: [CCString], tooltip: 'Slot ẩn khi mặc bộ này dù skin có, ví dụ glasses (mũ kèm kính)' })
    hiddenSlots: string[] = [];
}

/**
 * Bộ đồ của nhân vật, nâng như một UpgradeLevel (UpgradeAll gọi). Đổi bộ đồ có thể đổi cả skeleton
 * (bộ đồ chapter 2 nằm trong file Spine khác). Đổi xảy ra ở đỉnh lần nháy trắng của SpineFlash, animation đang chạy được giữ.
 * Gắn cùng node với sp.Skeleton + SpineCharacter.
 */
@ccclass('CharacterLook')
@menu('Gameplay/CharacterLook')
export class CharacterLook extends UpgradeLevel {
    @property({ type: SpineCharacter, tooltip: 'SpineCharacter cùng node' })
    character: SpineCharacter | null = null;

    @property({ type: SpineFlash, tooltip: 'Nháy trắng khi đổi. Để trống = đổi ngay' })
    flash: SpineFlash | null = null;

    @property({ type: [LookOutfit], tooltip: 'Bộ đồ theo level (phần tử 0 = lúc đầu)' })
    outfits: LookOutfit[] = [];

    private _outfit = 0;

    get level(): number { return this._outfit; }
    get maxLevel(): number { return this.outfits.length - 1; }

    start(): void {
        this._apply();
    }

    levelUp(): boolean {
        if (this.remaining <= 0) return false;
        this._outfit++;
        if (this.flash) this.flash.play(() => this._apply());
        else this._apply();
        return true;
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
        ch.setSkins(o.skins, o.hiddenSlots);
    }
}
