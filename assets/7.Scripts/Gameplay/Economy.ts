import { _decorator, Component, Label, Node, Tween, tween, v3, Vec3 } from 'cc';
import { TapMeter } from './TapMeter';
const { ccclass, property, menu } = _decorator;

/** 5240 → "5,240". */
export function formatCash(n: number): string {
    return Math.floor(Math.max(0, n)).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',');
}

/** 10000 → "10K", 1500000 → "1.5M". */
export function formatShort(n: number): string {
    const units = ['', 'K', 'M', 'B'];
    let k = 0;
    while (n >= 1000 && k < units.length - 1) { n /= 1000; k++; }
    return (Math.floor(n * 10) / 10).toString() + units[k];
}

/**
 * Tiền trên HUD. Mỗi lần chạm cộng tapCash, chạm càng nhanh nhân càng cao (tới fastTapMultiplier);
 * nhân vật tự rap (TapMeter.autoRap) thì tiền tự chảy theo autoRapPerSec. Mọi khoản nhân với incomeMultiplier (FrenzyGame đặt).
 * Chữ chạy mượt về số thật, dạng "$5,240".
 */
@ccclass('Economy')
@menu('Gameplay/Economy')
export class Economy extends Component {
    @property({ type: TapMeter, tooltip: 'Tốc độ chạm và trạng thái tự rap' })
    meter: TapMeter | null = null;

    @property({ type: Label, tooltip: 'Chữ số tiền' })
    cashLabel: Label | null = null;

    @property({ type: Node, tooltip: 'Icon tiền, đập theo nhịp khi đang rap' })
    cashIcon: Node | null = null;

    @property({ tooltip: 'Chữ đứng trước số tiền' })
    cashPrefix = '$';

    @property({ tooltip: 'Tiền lúc bắt đầu' })
    startCash = 0;

    @property({ tooltip: 'Tiền mỗi lần chạm khi chạm chậm' })
    tapCash = 40;

    @property({ min: 1, tooltip: 'Chạm nhanh hết cỡ thì mỗi lần chạm được nhân bao nhiêu' })
    fastTapMultiplier = 3;

    @property({ tooltip: 'Tiền mỗi giây khi nhân vật tự rap (trước hệ số Frenzy)' })
    autoRapPerSec = 420;

    @property({ min: 0, tooltip: 'Độ trễ chữ đuổi theo số thật (giây). 0 = nhảy ngay' })
    countSmoothTime = 0.12;

    @property({ min: 0.05, tooltip: 'Khoảng cách giữa 2 nhịp đập icon tiền (giây)' })
    pulseInterval = 0.25;

    @property({ tooltip: 'Độ phóng icon tiền mỗi nhịp' })
    pulseScale = 1.15;

    /** Hệ số thu nhập (x5 trong Frenzy). */
    incomeMultiplier = 1;

    private _cash = 0;
    private _shown = 0;
    private _text = '';
    private _pulseTimer = 0;
    private _iconScale = new Vec3(1, 1, 1);

    get cash(): number { return this._cash; }

    protected onLoad(): void {
        this._cash = this._shown = this.startCash;
        if (this.cashIcon) this._iconScale.set(this.cashIcon.scale);
        this._render(true);
    }

    /** Cộng tiền một lần chạm theo tốc độ chạm hiện tại, trả về số tiền đã cộng (tròn 5$). */
    earnTap(): number {
        const speed = this.meter ? this.meter.speed : 0;
        const raw = this.tapCash * (1 + (this.fastTapMultiplier - 1) * speed) * this.incomeMultiplier;
        const amount = Math.max(5, Math.round(raw / 5) * 5);
        this._cash += amount;
        return amount;
    }

    protected update(dt: number): void {
        if (this.meter?.autoRap) this._cash += this.autoRapPerSec * this.incomeMultiplier * dt;

        const k = this.countSmoothTime > 0 ? 1 - Math.exp(-dt / this.countSmoothTime) : 1;
        this._shown += (this._cash - this._shown) * k;
        if (Math.abs(this._cash - this._shown) < 1) this._shown = this._cash;
        this._render(false);

        if (this.meter?.isRapping) {
            this._pulseTimer -= dt;
            if (this._pulseTimer <= 0) {
                this._pulseTimer = this.pulseInterval;
                this._pulseIcon();
            }
        } else {
            this._pulseTimer = 0;
        }
    }

    private _render(force: boolean): void {
        const c = this.cashPrefix + formatCash(this._shown);
        if (this.cashLabel && (force || c !== this._text)) {
            this._text = c;
            this.cashLabel.string = c;
        }
    }

    private _pulseIcon(): void {
        const node = this.cashIcon;
        if (!node) return;
        const base = this._iconScale;
        const mul = this.pulseScale;
        Tween.stopAllByTarget(node);
        node.setScale(base);
        tween(node)
            .to(0.08, { scale: v3(base.x * mul, base.y * mul, base.z) }, { easing: 'quadOut' })
            .to(0.12, { scale: base }, { easing: 'quadIn' })
            .start();
    }
}
