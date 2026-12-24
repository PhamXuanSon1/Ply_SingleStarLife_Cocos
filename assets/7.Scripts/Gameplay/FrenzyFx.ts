import { _decorator, AudioClip, Component, Label, Node, Tween, tween, UIOpacity, Vec3 } from 'cc';
import { Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { FireBorder } from './FireBorder';
import { MoneyBurstFx } from './MoneyBurstFx';
import { RunClock } from './RunClock';
const { ccclass, property, menu } = _decorator;

/**
 * Phần nhìn của Frenzy State: chớp sáng, rung cảnh, lửa quanh viền màn hình, pop up "INCOME x5" kèm đồng hồ đếm ngược,
 * tiền phụt liên tục từ nhân vật. FrenzyGame gọi begin / setTime / end.
 */
@ccclass('FrenzyFx')
@menu('Gameplay/FrenzyFx')
export class FrenzyFx extends Component {
    @property({ type: FireBorder, tooltip: 'Lửa viền màn hình' })
    fire: FireBorder | null = null;

    @property({ type: Node, tooltip: 'Pop up thu nhập x5 + đồng hồ (có PopIn). Để tắt sẵn' })
    popup: Node | null = null;

    @property({ type: Label, tooltip: 'Chữ "x5" trong pop up' })
    multiplierLabel: Label | null = null;

    @property({ type: RunClock, tooltip: 'Đồng hồ đếm ngược Frenzy trong pop up' })
    clock: RunClock | null = null;

    @property({ type: MoneyBurstFx, tooltip: 'Phụt tiền liên tục trong Frenzy' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: UIOpacity, tooltip: 'Lớp phủ chớp sáng cả màn hình' })
    flash: UIOpacity | null = null;

    @property({ min: 0, max: 255, tooltip: 'Độ sáng lúc chớp' })
    flashOpacity = 200;

    @property({ type: Node, tooltip: 'Node cảnh để rung lúc bùng lửa' })
    shakeNode: Node | null = null;

    @property({ tooltip: 'Biên độ rung (đơn vị UI)' })
    shakeAmount = 22;

    @property({ min: 0.01, tooltip: 'Thời gian rung (giây)' })
    shakeTime = 0.45;

    @property({ type: AudioClip, tooltip: 'Tiếng bùng Frenzy' })
    clip: AudioClip | null = null;

    private _shake = 0;
    private _home = new Vec3();

    begin(multiplier: number): void {
        if (this.multiplierLabel) this.multiplierLabel.string = 'x' + multiplier;
        if (this.fire) this.fire.burning = true;
        if (this.moneyFx) this.moneyFx.streaming = true;
        if (this.popup) this.popup.active = true;
        this.playFlash();
        if (this.shakeNode && this._shake <= 0) {
            this._home.set(this.shakeNode.position);
            this._shake = this.shakeTime;
        }
        Ply_SoundManager.Ins?.playClip(this.clip);
    }

    setTime(seconds: number): void {
        this.clock?.setTime(seconds);
    }

    end(): void {
        if (this.fire) this.fire.burning = false;
        if (this.moneyFx) this.moneyFx.streaming = false;
        if (this.popup) this.popup.active = false;
    }

    /** Chớp sáng cả màn hình (WinSequence cũng dùng lúc nâng cấp). */
    playFlash(): void {
        const f = this.flash;
        if (!f) return;
        Tween.stopAllByTarget(f);
        f.node.active = true;
        f.opacity = this.flashOpacity;
        tween(f).to(0.4, { opacity: 0 }, { easing: 'quadOut' }).call(() => f.node.active = false).start();
    }

    protected update(dt: number): void {
        const n = this.shakeNode;
        if (!n || this._shake <= 0) return;
        this._shake -= dt;
        const a = this._shake > 0 ? this.shakeAmount * (this._shake / this.shakeTime) : 0;
        n.setPosition(this._home.x + (Math.random() * 2 - 1) * a, this._home.y + (Math.random() * 2 - 1) * a, this._home.z);
    }
}
