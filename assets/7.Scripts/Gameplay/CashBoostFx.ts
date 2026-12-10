import { _decorator, Color, Component, Label, Node, UIOpacity, Vec3 } from 'cc';
import { MoneyBurstFx } from './MoneyBurstFx';
const { ccclass, property, menu } = _decorator;

/**
 * FX thanh HUD (tiền, fan) khi đang giữ chạm (số tăng nhanh), theo brief: số đổi sang vàng, số phóng to lên, tia sét hiện bên cạnh.
 * Mỗi hiệu ứng bật / tắt riêng. Vào / ra mượt trong fadeTime. Gắn lên CashHud và FanHud.
 */
@ccclass('CashBoostFx')
@menu('Gameplay/CashBoostFx')
export class CashBoostFx extends Component {
    @property({ type: MoneyBurstFx, tooltip: 'Nguồn trạng thái giữ chạm' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ min: 0.01, tooltip: 'Thời gian chuyển vào / ra trạng thái boost (giây)' })
    fadeTime = 0.2;

    @property({ tooltip: 'Đổi màu chữ số khi boost' })
    useColor = true;

    @property({ type: Label, tooltip: 'Chữ số (CashHud|FanHud/ValueBoost/Value)', visible(this: CashBoostFx) { return this.useColor; } })
    label: Label | null = null;

    @property({ tooltip: 'Màu chữ khi boost', visible(this: CashBoostFx) { return this.useColor; } })
    boostColor = new Color(255, 236, 110, 255);

    @property({ tooltip: 'Phóng to chữ số khi boost' })
    useGrow = true;

    @property({ type: Node, tooltip: 'Node bọc chữ số để phóng to (ValueBoost), tách khỏi nhịp nảy chữ của Economy', visible(this: CashBoostFx) { return this.useGrow; } })
    growTarget: Node | null = null;

    @property({ tooltip: 'Độ phóng khi boost', visible(this: CashBoostFx) { return this.useGrow; } })
    growScale = 1.1;

    @property({ tooltip: 'Hiện tia sét cạnh thanh khi boost' })
    useBolt = true;

    @property({ type: Node, tooltip: 'Node tia sét (BoltShape hoặc Sprite)', visible(this: CashBoostFx) { return this.useBolt; } })
    bolt: Node | null = null;

    @property({ tooltip: 'Biên độ lắc của tia sét (độ)', visible(this: CashBoostFx) { return this.useBolt; } })
    boltShake = 6;

    @property({ tooltip: 'Tốc độ lắc / nhấp nháy của tia sét (vòng mỗi giây)', visible(this: CashBoostFx) { return this.useBolt; } })
    boltSpeed = 2.5;

    private _k = 0;
    private _time = 0;
    private _baseColor = new Color();
    private _tmpColor = new Color();
    private _growBase = new Vec3(1, 1, 1);
    private _boltBase = new Vec3(1, 1, 1);
    private _boltAngle = 0;
    private _boltOpacity: UIOpacity | null = null;

    onLoad(): void {
        if (this.label) this._baseColor.set(this.label.color);
        if (this.growTarget) this._growBase.set(this.growTarget.scale);
        if (this.bolt) {
            this._boltBase.set(this.bolt.scale);
            this._boltAngle = this.bolt.angle;
            this._boltOpacity = this.bolt.getComponent(UIOpacity) || this.bolt.addComponent(UIOpacity);
            this.bolt.active = false;
        }
    }

    update(dt: number): void {
        const target = this.moneyFx?.isHolding ? 1 : 0;
        if (target === 0 && this._k === 0) return;
        const step = dt / this.fadeTime;
        this._k = target > this._k ? Math.min(1, this._k + step) : Math.max(0, this._k - step);
        this._time += dt;
        const k = this._k;
        const e = k * k * (3 - 2 * k);

        if (this.useColor && this.label) {
            Color.lerp(this._tmpColor, this._baseColor, this.boostColor, e);
            this.label.color = this._tmpColor;
        }
        if (this.useGrow && this.growTarget) {
            const s = 1 + (this.growScale - 1) * e;
            this.growTarget.setScale(this._growBase.x * s, this._growBase.y * s, this._growBase.z);
        }
        if (this.useBolt && this.bolt) {
            this.bolt.active = k > 0;
            // Bật lên bằng nhịp "pop" nhẹ (vượt 1 một chút rồi về), sau đó đung đưa chậm quanh góc gốc
            const pop = k < 1 ? e * (1 + 0.15 * Math.sin(Math.PI * k)) : 1;
            const w = this._time * this.boltSpeed * Math.PI * 2;
            this.bolt.setScale(this._boltBase.x * pop, this._boltBase.y * pop, this._boltBase.z);
            this.bolt.angle = this._boltAngle + Math.sin(w) * this.boltShake * e;
            if (this._boltOpacity) this._boltOpacity.opacity = Math.round(255 * e);
        }
        if (k === 0) this._time = 0;
    }
}
