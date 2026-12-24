import { _decorator, Component, instantiate, Label, Node, Tween, tween, UIOpacity, v3, Vec3 } from 'cc';
import { pc } from '../Manager/PointerController';
import { MoneyBurstFx } from './MoneyBurstFx';
const { ccclass, property, menu } = _decorator;

/** 5240 → "5,240". */
export function formatCash(n: number): string {
    return Math.floor(Math.max(0, n)).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',');
}

/** Số tiền ngắn: 950.7 → "950", 5000 → "5K", 1500000 → "1.5M". */
export function formatShort(n: number): string {
    const units = ['', 'K', 'M', 'B'];
    let k = 0;
    while (n >= 1000 && k < units.length - 1) { n /= 1000; k++; }
    return (k > 0 ? Math.floor(n * 10) / 10 : Math.floor(Math.max(0, n))).toString() + units[k];
}

/**
 * Tiền trên HUD. Giữ chạm (MoneyBurstFx.isHolding) thì tiền chảy theo holdPerSec, mỗi lần chạm cộng thêm tapCash,
 * không chạm thì chảy chậm theo idlePerSec. Mọi khoản nhân với incomeMultiplier (UpgradeShop đặt theo số lần nâng cấp).
 * Có goal (UpgradeShop đặt theo mốc) thì tiền dừng ở goal. Chữ chạy mượt về số thật, dạng "$5,240", bật Short Format thì "$5.2K".
 */
@ccclass('Economy')
@menu('Gameplay/Economy')
export class Economy extends Component {
    @property({ type: MoneyBurstFx, tooltip: 'Nguồn chạm: isHolding và onPress' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: Label, tooltip: 'Chữ số tiền' })
    cashLabel: Label | null = null;

    @property({ type: Node, tooltip: 'Icon tiền, đập theo nhịp khi đang giữ chạm' })
    cashIcon: Node | null = null;

    @property({ tooltip: 'Chữ đứng trước số tiền' })
    cashPrefix = '$';

    @property({ tooltip: 'Chữ số tiền dạng ngắn "$5.2K" thay cho "$5,240"' })
    shortFormat = true;

    @property({ tooltip: 'Tiền lúc bắt đầu' })
    startCash = 0;

    @property({ tooltip: 'Chỉ bắt đầu tăng tiền sau lần chạm đầu tiên' })
    waitFirstTouch = true;

    @property({ tooltip: 'Tiền mỗi giây khi đang giữ chạm (trước hệ số)' })
    holdPerSec = 1500;

    @property({ tooltip: 'Tiền cộng mỗi lần chạm (trước hệ số), để chạm liên tục cũng kiếm được như giữ' })
    tapCash = 300;

    @property({ tooltip: 'Tiền mỗi giây khi không chạm (trước hệ số)' })
    idlePerSec = 120;

    @property({ min: 0, tooltip: 'Độ trễ chữ đuổi theo số thật (giây). 0 = nhảy ngay' })
    countSmoothTime = 0.12;

    @property({ min: 0.05, tooltip: 'Khoảng cách giữa 2 nhịp đập icon tiền khi giữ chạm (giây)' })
    pulseInterval = 0.25;

    @property({ tooltip: 'Độ phóng icon tiền mỗi nhịp' })
    pulseScale = 1.15;

    @property({ tooltip: 'Độ phóng chữ khi trừ / cộng một khoản' })
    burstScale = 1.2;

    @property({ type: Node, tooltip: 'Cha của chữ "-N" bay lên. Để trống = cùng cha với label' })
    floatParent: Node | null = null;

    @property({ tooltip: 'Chữ "-N" bắt đầu thấp hơn label bao nhiêu (đơn vị UI)' })
    floatStartOffset = 40;

    @property({ tooltip: 'Quãng bay xuống của chữ "-N" (đơn vị UI)' })
    floatDistance = 40;

    @property({ tooltip: 'Tỉ lệ cỡ chữ "-N" so với label' })
    floatScale = 0.8;

    @property({ tooltip: 'Thời gian chữ "-N" bay và mờ (giây)' })
    floatDuration = 0.8;

    /** Hệ số thu nhập, UpgradeShop đặt theo số lần nâng cấp. */
    incomeMultiplier = 1;

    /** Đích của thanh tiền, tiền không vượt quá. 0 = không giới hạn. */
    goal = 0;

    /** Dừng thu nhập (lúc popup chọn thẻ hiện). */
    paused = false;

    private _cash = 0;
    private _shown = 0;
    private _text = '';
    private _pulseTimer = 0;
    private _iconScale = new Vec3(1, 1, 1);
    private _labelScale = new Vec3(1, 1, 1);

    get cash(): number { return this._cash; }
    /** Số tiền đang hiện trên chữ và thanh (đuổi theo số thật). */
    get shown(): number { return this._shown; }
    /** Đã đủ goal và chữ cũng đã chạy tới nơi. */
    get full(): boolean { return this.goal > 0 && this._shown >= this.goal; }

    protected onLoad(): void {
        this._cash = this._shown = this.startCash;
        if (this.cashIcon) this._iconScale.set(this.cashIcon.scale);
        if (this.cashLabel) this._labelScale.set(this.cashLabel.node.scale);
        this._render(true);
    }

    protected onEnable(): void {
        if (this.moneyFx) this.moneyFx.onPress = this._onPress;
    }

    protected onDisable(): void {
        if (this.moneyFx && this.moneyFx.onPress === this._onPress) this.moneyFx.onPress = null;
    }

    private _onPress = (): void => {
        this._earn(this.tapCash);
    };

    protected update(dt: number): void {
        if (this.waitFirstTouch && (!pc || pc.first)) return;
        const holding = !!this.moneyFx && this.moneyFx.isHolding;
        this._earn((holding ? this.holdPerSec : this.idlePerSec) * dt);

        const k = this.countSmoothTime > 0 ? 1 - Math.exp(-dt / this.countSmoothTime) : 1;
        this._shown += (this._cash - this._shown) * k;
        if (Math.abs(this._cash - this._shown) < 1) this._shown = this._cash;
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

    /** Trừ tiền, hiện "-N". */
    spend(amount: number): void {
        this._cash = Math.max(0, this._cash - amount);
        if (this.cashLabel) this._burst(this.cashLabel, '-' + this.cashPrefix + formatShort(amount));
    }

    private _earn(amount: number): void {
        if (this.paused) return;
        this._cash += amount * this.incomeMultiplier;
        if (this.goal > 0) this._cash = Math.min(this._cash, this.goal);
    }

    private _render(force: boolean): void {
        const c = this.cashPrefix + (this.shortFormat ? formatShort(this._shown) : formatCash(this._shown));
        if (this.cashLabel && (force || c !== this._text)) {
            this._text = c;
            this.cashLabel.string = c;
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

    private _burst(label: Label, text: string): void {
        const node = label.node;
        const base = this._labelScale;
        Tween.stopAllByTarget(node);
        node.setScale(base);
        tween(node)
            .to(0.12, { scale: v3(base.x * this.burstScale, base.y * this.burstScale, base.z) }, { easing: 'quadOut' })
            .to(0.25, { scale: base }, { easing: 'backOut' })
            .start();
        this._floatText(label, text);
    }

    /** Chữ "-N" nhân bản từ label, hiện dưới label, trôi xuống rồi mờ dần, tự huỷ. */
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
        fx.setPosition(p.x, p.y - this.floatStartOffset, p.z);
        const l = fx.getComponent(Label)!;
        l.string = text;
        l.color = l.color.clone().set(255, 110, 110, 255);
        const op = fx.getComponent(UIOpacity) || fx.addComponent(UIOpacity);
        op.opacity = 255;
        const to = v3(p.x, p.y - this.floatStartOffset - this.floatDistance, p.z);
        tween(fx).to(this.floatDuration, { position: to }, { easing: 'quadOut' }).start();
        tween(op)
            .delay(this.floatDuration * 0.5)
            .to(this.floatDuration * 0.5, { opacity: 0 })
            .call(() => fx.destroy())
            .start();
    }
}
