import { _decorator, Component, Node, Vec3 } from 'cc';
import { MoneyBurstFx } from './MoneyBurstFx';
const { ccclass, property, menu } = _decorator;

/**
 * Số tiền trên HUD phóng to lên trong lúc đang giữ chạm (tiền tăng nhanh), thả tay thì về cỡ cũ. Vào / ra mượt trong fadeTime.
 * Gắn lên CashHud; growTarget là node bọc chữ số (ValueBoost), tách khỏi nhịp nảy chữ của Economy.
 */
@ccclass('CashBoostFx')
@menu('Gameplay/CashBoostFx')
export class CashBoostFx extends Component {
    @property({ type: MoneyBurstFx, tooltip: 'Nguồn trạng thái giữ chạm' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ min: 0.01, tooltip: 'Thời gian chuyển vào / ra trạng thái boost (giây)' })
    fadeTime = 0.2;

    @property({ type: Node, tooltip: 'Node bọc chữ số để phóng to (ValueBoost)' })
    growTarget: Node | null = null;

    @property({ tooltip: 'Độ phóng khi boost' })
    growScale = 1.1;

    private _k = 0;
    private _growBase = new Vec3(1, 1, 1);

    onLoad(): void {
        if (this.growTarget) this._growBase.set(this.growTarget.scale);
    }

    update(dt: number): void {
        const target = this.moneyFx?.isHolding ? 1 : 0;
        if (target === this._k) return;
        const step = dt / this.fadeTime;
        this._k = target > this._k ? Math.min(1, this._k + step) : Math.max(0, this._k - step);
        const k = this._k;
        const e = k * k * (3 - 2 * k);
        if (this.growTarget) {
            const s = 1 + (this.growScale - 1) * e;
            this.growTarget.setScale(this._growBase.x * s, this._growBase.y * s, this._growBase.z);
        }
    }
}
