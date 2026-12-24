import { _decorator, Component } from 'cc';
import { MoneyBurstFx } from './MoneyBurstFx';
const { ccclass, property, menu } = _decorator;

/**
 * Đo tốc độ chạm: rate = số lần chạm trong 1 cửa sổ thời gian, speed = 0..1 giữa Slow Rate và Fast Rate.
 * isRapping = vừa chạm trong Keep Alive giây, hoặc đang tự rap (autoRap, FrenzyGame bật trong Frenzy).
 * CharacterManager, RapSound, CashBoostFx đọc isRapping.
 */
@ccclass('TapMeter')
@menu('Gameplay/TapMeter')
export class TapMeter extends Component {
    @property({ type: MoneyBurstFx, tooltip: 'Nguồn chạm (onPress)' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ min: 0.2, tooltip: 'Cửa sổ đếm số lần chạm (giây)' })
    window = 1;

    @property({ min: 0, tooltip: 'Số lần chạm / giây tính là chậm (speed = 0)' })
    slowRate = 2;

    @property({ min: 0, tooltip: 'Số lần chạm / giây tính là nhanh hết cỡ (speed = 1)' })
    fastRate = 8;

    @property({ min: 0, tooltip: 'Sau lần chạm cuối bao lâu thì coi là ngừng rap (giây)' })
    keepAlive = 0.5;

    /** Gọi mỗi lần chạm, sau khi đã tính lại tốc độ. */
    onTap: (() => void) | null = null;
    /** Nhân vật tự rap, không cần chạm. */
    autoRap = false;

    private _time = 0;
    private _taps: number[] = [];
    private _last = -1000;

    /** Số lần chạm / giây. */
    get rate(): number { return this._taps.length / this.window; }

    get speed(): number {
        const range = Math.max(0.01, this.fastRate - this.slowRate);
        return Math.min(1, Math.max(0, (this.rate - this.slowRate) / range));
    }

    get isRapping(): boolean { return this.autoRap || this._time - this._last < this.keepAlive; }

    protected onEnable(): void {
        if (this.moneyFx) this.moneyFx.onPress = this._onPress;
    }

    protected onDisable(): void {
        if (this.moneyFx && this.moneyFx.onPress === this._onPress) this.moneyFx.onPress = null;
    }

    protected update(dt: number): void {
        this._time += dt;
        while (this._taps.length && this._time - this._taps[0] > this.window) this._taps.shift();
    }

    private _onPress = (): void => {
        this._last = this._time;
        this._taps.push(this._time);
        this.onTap?.();
    };
}
