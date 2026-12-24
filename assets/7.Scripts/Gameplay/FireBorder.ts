import { _decorator, Component, Sprite } from 'cc';
const { ccclass, property, menu, requireComponent } = _decorator;

/** Lửa cháy quanh viền màn hình (FireBorder.effect vẽ theo mép màn hình thật, không phụ thuộc cỡ node). Bật / tắt bằng burning. */
@ccclass('FireBorder')
@menu('Gameplay/FireBorder')
@requireComponent(Sprite)
export class FireBorder extends Component {
    @property({ min: 0.01, tooltip: 'Thời gian lửa bùng lên (giây)' })
    fadeIn = 0.25;

    @property({ min: 0.01, tooltip: 'Thời gian lửa tắt (giây)' })
    fadeOut = 0.4;

    burning = false;

    private _k = 0;
    private _sprite: Sprite = null!;

    protected onLoad(): void {
        this._sprite = this.getComponent(Sprite)!;
        this._sprite.enabled = false;
    }

    protected update(dt: number): void {
        const target = this.burning ? 1 : 0;
        if (this._k === target) return;
        this._k = this.burning ? Math.min(1, this._k + dt / this.fadeIn) : Math.max(0, this._k - dt / this.fadeOut);
        this._sprite.enabled = this._k > 0;
        this._sprite.getMaterialInstance(0)?.setProperty('intensity', this._k);
    }
}
