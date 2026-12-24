import { _decorator, Component, Label, Node, Tween, tween, UITransform, Vec3 } from 'cc';
import { Economy, formatShort } from './Economy';
const { ccclass, property, menu } = _decorator;

/** Thanh tiền: phần đầy theo số tiền đang hiện / đích (Economy.goal), chữ đích ở bên phải. Đầy thì cả thanh nảy lên. */
@ccclass('CashGoalBar')
@menu('Gameplay/CashGoalBar')
export class CashGoalBar extends Component {
    @property({ type: Economy, tooltip: 'Nguồn tiền và đích' })
    economy: Economy | null = null;

    @property({ type: UITransform, tooltip: 'Phần đầy (Sprite sliced, neo mép trái). Bề rộng trong scene = lúc đầy hết' })
    fill: UITransform | null = null;

    @property({ min: 0, tooltip: 'Bề rộng nhỏ nhất của phần đầy, để góc bo không méo' })
    minWidth = 44;

    @property({ type: Label, tooltip: 'Chữ đích (ví dụ $5K)' })
    goalLabel: Label | null = null;

    @property({ tooltip: 'Chữ đứng trước đích' })
    prefix = '$';

    @property({ type: Node, tooltip: 'Node nảy lên khi đầy' })
    bounceTarget: Node | null = null;

    @property({ tooltip: 'Độ phóng khi đầy' })
    fullScale = 1.1;

    private _fullWidth = 0;
    private _goal = -1;
    private _full = false;
    private _base = new Vec3(1, 1, 1);

    onLoad(): void {
        if (this.fill) this._fullWidth = this.fill.width;
        if (this.bounceTarget) this._base.set(this.bounceTarget.scale);
    }

    /** Sau Economy.update để dùng số tiền của đúng frame này. */
    lateUpdate(): void {
        const e = this.economy;
        if (!e) return;
        if (e.goal !== this._goal) {
            this._goal = e.goal;
            if (this.goalLabel) this.goalLabel.string = e.goal > 0 ? this.prefix + formatShort(e.goal) : '';
        }
        if (this.fill) {
            const k = e.goal > 0 ? Math.min(1, e.shown / e.goal) : 1;
            this.fill.node.active = k > 0;
            this.fill.width = Math.max(this.minWidth, this._fullWidth * k);
        }
        if (e.full !== this._full) {
            this._full = e.full;
            if (this._full) this._bounce();
        }
    }

    private _bounce(): void {
        const n = this.bounceTarget, b = this._base;
        if (!n) return;
        Tween.stopAllByTarget(n);
        n.setScale(b);
        tween(n)
            .to(0.12, { scale: new Vec3(b.x * this.fullScale, b.y * this.fullScale, b.z) }, { easing: 'quadOut' })
            .to(0.25, { scale: b }, { easing: 'backOut' })
            .start();
    }
}
