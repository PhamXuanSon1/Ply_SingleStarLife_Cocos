import { _decorator, Component, sp } from 'cc';
const { ccclass, property, menu, executeInEditMode, requireComponent } = _decorator;

/**
 * Chọn bản Spine của bạn gái: bản gốc hay bản áo che ngực (Covered), và có nảy ngực hay không (Chest Bounce).
 * Nảy ngực là physics constraint "chest" trong Spine; bản "still" là file .skel copy với mix của constraint đó = 0,
 * dùng chung atlas/ảnh với bản gốc. Đổi trong Inspector là thấy ngay trong Scene; đổi lúc chạy thì giữ animation đang chạy.
 */
@ccclass('GirlfriendStyle')
@menu('Gameplay/GirlfriendStyle')
@executeInEditMode
@requireComponent(sp.Skeleton)
export class GirlfriendStyle extends Component {
    @property({ tooltip: 'Dùng bản áo che ngực' })
    get covered(): boolean { return this._covered; }
    set covered(v: boolean) { this._covered = v; this.apply(); }
    @property
    private _covered = true;

    @property({ tooltip: 'Ngực nảy theo nhịp nhảy (physics "chest" của Spine). Tắt = đứng yên' })
    get chestBounce(): boolean { return this._chestBounce; }
    set chestBounce(v: boolean) { this._chestBounce = v; this.apply(); }
    @property
    private _chestBounce = false;

    @property({ type: sp.SkeletonData, tooltip: 'Bản gốc, có nảy' })
    original: sp.SkeletonData | null = null;

    @property({ type: sp.SkeletonData, tooltip: 'Bản gốc, không nảy' })
    originalStill: sp.SkeletonData | null = null;

    @property({ type: sp.SkeletonData, tooltip: 'Bản áo che ngực, có nảy' })
    coveredBounce: sp.SkeletonData | null = null;

    @property({ type: sp.SkeletonData, tooltip: 'Bản áo che ngực, không nảy' })
    coveredStill: sp.SkeletonData | null = null;

    onLoad(): void {
        this.apply();
    }

    /** Bản Spine theo hai lựa chọn hiện tại. */
    get selected(): sp.SkeletonData | null {
        if (this._covered) return this._chestBounce ? this.coveredBounce : this.coveredStill;
        return this._chestBounce ? this.original : this.originalStill;
    }

    apply(): void {
        const sk = this.getComponent(sp.Skeleton);
        const data = this.selected;
        if (!sk || !data || sk.skeletonData === data) return;
        const cur = sk.skeletonData ? sk.getCurrent(0) : null;
        const anim = cur ? cur.animation.name : sk.animation;
        const loop = cur ? cur.loop : sk.loop;
        sk.skeletonData = data;
        if (anim && sk.findAnimation(anim)) sk.setAnimation(0, anim, loop);
    }
}
