import { _decorator, Component, instantiate, Label, Node, Tween, tween, UIOpacity, v3, Vec3 } from 'cc';
import { MoneyBurstFx } from './MoneyBurstFx';
const { ccclass, property, menu } = _decorator;

const UNITS = ['', 'K', 'M', 'B', 'T'];

/** 999 → "999", 12345 → "12.3K", 4.5e15 → "4.5aa" (đơn vị kiểu idle game). */
export function formatNumber(n: number): string {
    if (n < 1000) return Math.floor(Math.max(0, n)).toString();
    const k = Math.floor(Math.log10(n) / 3);
    const v = n / Math.pow(1000, k);
    let unit: string;
    if (k < UNITS.length) {
        unit = UNITS[k];
    } else {
        const i = k - UNITS.length;
        unit = String.fromCharCode(97 + Math.floor(i / 26) % 26) + String.fromCharCode(97 + i % 26);
    }
    const s = v < 100 ? (Math.floor(v * 10) / 10).toString() : Math.floor(v).toString();
    return s + unit;
}

/**
 * Tiền và Fan trên TopBar: tự tăng theo thời gian, tiền tăng nhanh khi đang giữ chạm (đọc từ MoneyBurstFx).
 * Thu nhập (tiền mỗi giây, mỗi tờ, fan) nhân với multiplier: bắt đầu rất ít rồi tăng tốc dần khi giữ chạm.
 * Chữ chạy mượt về số thật. Gameplay khác cộng một lần bằng addCash() / addFan() (không nhân multiplier).
 */
@ccclass('Economy')
@menu('Gameplay/Economy')
export class Economy extends Component {
    @property({ type: MoneyBurstFx, tooltip: 'Đọc isHolding để biết đang giữ chạm' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: Label, tooltip: 'Chữ số tiền (CashHud/Value)' })
    cashLabel: Label | null = null;

    @property({ type: Label, tooltip: 'Chữ số fan (FanHud/Value)' })
    fanLabel: Label | null = null;

    @property({ type: Node, tooltip: 'Icon tiền, đập theo nhịp khi đang giữ chạm' })
    cashIcon: Node | null = null;

    @property({ tooltip: 'Tiền lúc bắt đầu' })
    startCash = 0;

    @property({ tooltip: 'Fan lúc bắt đầu' })
    startFan = 0;

    @property({ tooltip: 'Tiền tự tăng mỗi giây (luôn chạy)' })
    cashPerSec = 1000;

    @property({ tooltip: 'Tiền cộng thêm cho mỗi tờ MoneyBurstFx bắn ra khi giữ chạm' })
    cashPerBill = 100;

    @property({ tooltip: 'Fan tăng mỗi giây khi không chạm' })
    fanPerSec = 10;

    @property({ tooltip: 'Fan tăng mỗi giây khi đang giữ chạm (thay cho fanPerSec)' })
    holdFanPerSec = 100;

    @property({ min: 0.0001, tooltip: 'Hệ số nhân thu nhập lúc bắt đầu (tiền / fan bắt đầu từ rất ít). 1 = không tăng tốc' })
    rampStartMul = 0.01;

    @property({ min: 0.0001, tooltip: 'Hệ số nhân thu nhập tối đa sau khi tăng tốc xong' })
    rampMaxMul = 2;

    @property({ min: 0, tooltip: 'Số giây giữ chạm để hệ số tăng (theo hàm mũ) từ Start Mul lên Max Mul. 0 = dùng Max Mul ngay' })
    rampTime = 7;

    @property({ min: 0, tooltip: 'Khi không chạm, đồng hồ tăng tốc chạy chậm hơn bao nhiêu lần (0 = chỉ tăng khi giữ chạm, 1 = như khi giữ)' })
    rampIdleSpeed = 0;

    @property({ min: 0, tooltip: 'Độ trễ chữ đuổi theo số thật (giây). 0 = nhảy ngay' })
    countSmoothTime = 0.15;

    @property({ min: 0.05, tooltip: 'Khoảng cách giữa 2 nhịp đập icon tiền khi giữ chạm (giây)' })
    pulseInterval = 0.25;

    @property({ tooltip: 'Độ phóng icon tiền mỗi nhịp' })
    pulseScale = 1.15;

    @property({ tooltip: 'Độ phóng chữ khi addFan(..., burst)' })
    burstScale = 1.25;

    @property({ type: Node, tooltip: 'Cha của chữ "+N" (vẽ trên cùng, ví dụ TopBar). Để trống = cùng cha với label' })
    floatParent: Node | null = null;

    @property({ tooltip: 'Chữ "+N" bắt đầu cao hơn label bao nhiêu (đơn vị UI của floatParent)' })
    floatStartOffset = 28;

    @property({ tooltip: 'Quãng bay lên của chữ "+N" (đơn vị UI)' })
    floatDistance = 28;

    @property({ tooltip: 'Tỉ lệ cỡ chữ "+N" so với label' })
    floatScale = 0.75;

    @property({ tooltip: 'Thời gian chữ "+N" bay và mờ (giây)' })
    floatDuration = 0.8;

    private _cash = 0;
    private _fan = 0;
    private _shownCash = 0;
    private _shownFan = 0;
    private _cashText = '';
    private _fanText = '';
    private _pulseTimer = 0;
    private _iconScale = new Vec3(1, 1, 1);
    private _cashLabelScale = new Vec3(1, 1, 1);
    private _fanLabelScale = new Vec3(1, 1, 1);

    private _rampClock = 0;

    /** Hệ số nhân thu nhập hiện tại: tăng theo hàm mũ từ rampStartMul lên rampMaxMul trong rampTime giây giữ chạm. */
    get multiplier(): number {
        if (this.rampTime <= 0) return this.rampMaxMul;
        const k = Math.min(1, this._rampClock / this.rampTime);
        return this.rampStartMul * Math.pow(this.rampMaxMul / this.rampStartMul, k);
    }

    get cash(): number { return this._cash; }
    get fan(): number { return this._fan; }

    protected onLoad(): void {
        this._cash = this._shownCash = this.startCash;
        this._fan = this._shownFan = this.startFan;
        if (this.cashIcon) this._iconScale.set(this.cashIcon.scale);
        if (this.cashLabel) this._cashLabelScale.set(this.cashLabel.node.scale);
        if (this.fanLabel) this._fanLabelScale.set(this.fanLabel.node.scale);
        this._render(true);
    }

    protected onEnable(): void {
        if (this.moneyFx) this.moneyFx.onBillEmitted = this._onBill;
    }

    protected onDisable(): void {
        if (this.moneyFx && this.moneyFx.onBillEmitted === this._onBill) this.moneyFx.onBillEmitted = null;
    }

    private _onBill = (): void => {
        this._cash += this.cashPerBill * this.multiplier;
    };

    protected update(dt: number): void {
        const holding = !!this.moneyFx && this.moneyFx.isHolding;
        this._rampClock += holding ? dt : dt * this.rampIdleSpeed;
        const mul = this.multiplier;
        this._cash += this.cashPerSec * mul * dt;
        this._fan += (holding ? this.holdFanPerSec : this.fanPerSec) * mul * dt;

        const k = this.countSmoothTime > 0 ? 1 - Math.exp(-dt / this.countSmoothTime) : 1;
        this._shownCash += (this._cash - this._shownCash) * k;
        this._shownFan += (this._fan - this._shownFan) * k;
        this._render(false);

        if (holding) {
            this._pulseTimer -= dt;
            if (this._pulseTimer <= 0) {
                this._pulseTimer = this.pulseInterval;
                this._pulse(this.cashIcon, this._iconScale, this.pulseScale);
            }
        } else {
            this._pulseTimer = 0;
        }
    }

    /** Cộng tiền một lần (thưởng). burst = nảy chữ + hiện "+N". */
    addCash(amount: number, burst = true): void {
        this._cash = Math.max(0, this._cash + amount);
        if (burst && this.cashLabel) this._burst(this.cashLabel, this._cashLabelScale, amount);
    }

    /** Trừ tiền nếu đủ (mua / nâng cấp), hiện "-N". Trả về false nếu không đủ tiền. */
    trySpend(amount: number, burst = true): boolean {
        if (amount < 0 || this._cash < amount) return false;
        this.addCash(-amount, burst);
        return true;
    }

    /** Cộng fan một lần (mở bài nhạc, bạn gái lên cấp…). burst = nảy chữ + hiện "+N". */
    addFan(amount: number, burst = true): void {
        this._fan = Math.max(0, this._fan + amount);
        if (burst && this.fanLabel) this._burst(this.fanLabel, this._fanLabelScale, amount);
    }

    private _render(force: boolean): void {
        const c = formatNumber(this._shownCash);
        if (this.cashLabel && (force || c !== this._cashText)) {
            this._cashText = c;
            this.cashLabel.string = c;
        }
        const f = formatNumber(this._shownFan);
        if (this.fanLabel && (force || f !== this._fanText)) {
            this._fanText = f;
            this.fanLabel.string = f;
        }
    }

    private _pulse(node: Node | null, base: Vec3, mul: number): void {
        if (!node) return;
        Tween.stopAllByTarget(node);
        node.setScale(base);
        tween(node)
            .to(0.08, { scale: v3(base.x * mul, base.y * mul, base.z) }, { easing: 'quadOut' })
            .to(0.12, { scale: base }, { easing: 'quadIn' })
            .start();
    }

    private _burst(label: Label, base: Vec3, amount: number): void {
        const node = label.node;
        Tween.stopAllByTarget(node);
        node.setScale(base);
        tween(node)
            .to(0.12, { scale: v3(base.x * this.burstScale, base.y * this.burstScale, base.z) }, { easing: 'quadOut' })
            .to(0.25, { scale: base }, { easing: 'backOut' })
            .start();
        this._floatText(label, (amount >= 0 ? '+' : '-') + formatNumber(Math.abs(amount)));
    }

    /** Chữ "+N" nhân bản từ label, xuất hiện phía trên label, bay lên rồi mờ dần, tự huỷ. */
    private _floatText(label: Label, text: string): void {
        const src = label.node;
        const fx = instantiate(src);
        Tween.stopAllByTarget(fx);
        fx.setParent(this.floatParent || src.parent);
        fx.setWorldPosition(src.worldPosition);
        fx.setWorldScale(src.worldScale);
        const s = fx.scale;
        fx.setScale(s.x * this.floatScale, s.y * this.floatScale, s.z);
        const p = fx.position.clone();
        fx.setPosition(p.x, p.y + this.floatStartOffset, p.z);
        fx.getComponent(Label).string = text;
        const op = fx.getComponent(UIOpacity) || fx.addComponent(UIOpacity);
        op.opacity = 255;
        const to = v3(p.x, p.y + this.floatStartOffset + this.floatDistance, p.z);
        tween(fx).to(this.floatDuration, { position: to }, { easing: 'quadOut' }).start();
        tween(op)
            .delay(this.floatDuration * 0.5)
            .to(this.floatDuration * 0.5, { opacity: 0 })
            .call(() => fx.destroy())
            .start();
    }
}
