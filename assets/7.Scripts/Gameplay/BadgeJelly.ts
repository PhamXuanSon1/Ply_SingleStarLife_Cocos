import { _decorator, Component, Tween, tween, v3, Vec3 } from 'cc';
const { ccclass, property, menu } = _decorator;

/**
 * Nhịp "jelly" của badge số trên nút, dựng lại từ clip gốc anim_0 (noti.controller):
 * scale (1,1) → (0.8,1.2) → (1.2,0.8) → (0.9,1.1) → (1,1) trong 0.667s, đứng yên tới 1.683s rồi lặp.
 */
@ccclass('BadgeJelly')
@menu('Gameplay/BadgeJelly')
export class BadgeJelly extends Component {
    @property({ tooltip: 'Độ dài một vòng lặp (giây), gốc 1.683' })
    period = 1.683;

    @property({ tooltip: 'Trễ trước vòng đầu (giây), lệch pha giữa các badge nếu muốn' })
    startDelay = 0;

    @property({ tooltip: 'Nhân biên độ co dãn (1 = như gốc)' })
    strength = 1;

    private _base = new Vec3();

    onEnable(): void {
        this._base.set(this.node.scale);
        const k = this.strength;
        const s = (x: number, y: number) => v3(this._base.x * (1 + (x - 1) * k), this._base.y * (1 + (y - 1) * k), this._base.z);
        // Mốc thời gian gốc: 0, 0.15, 0.383, 0.533, 0.667
        const loop = () => tween(this.node)
            .to(0.15, { scale: s(0.8, 1.2) }, { easing: 'sineOut' })
            .to(0.233, { scale: s(1.2, 0.8) }, { easing: 'sineInOut' })
            .to(0.15, { scale: s(0.9, 1.1) }, { easing: 'sineInOut' })
            .to(0.134, { scale: s(1, 1) }, { easing: 'sineOut' })
            .delay(Math.max(0, this.period - 0.667))
            .union()
            .repeatForever()
            .start();
        if (this.startDelay > 0) this.scheduleOnce(loop, this.startDelay);
        else loop();
    }

    onDisable(): void {
        this.unscheduleAllCallbacks();
        Tween.stopAllByTarget(this.node);
        this.node.setScale(this._base);
    }
}
