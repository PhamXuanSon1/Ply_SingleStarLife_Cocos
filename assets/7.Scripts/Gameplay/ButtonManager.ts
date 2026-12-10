import { _decorator, Button, Component, Label } from 'cc';
import { FxType, Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { pc } from '../Manager/PointerController';
import { ButtonGrayFill } from './ButtonGrayFill';
import { Economy } from './Economy';
import { UpgradeLevel } from './UpgradeLevel';
const { ccclass, property, menu } = _decorator;

/** Một nút nâng cấp: giá và các mục nó nâng level (ảnh PropertyLevel, skin SkinLevel). */
@ccclass('UpgradeButton')
export class UpgradeButton {
    @property({ type: Button, tooltip: 'Nút bấm' })
    button: Button | null = null;

    @property({ type: Label, tooltip: 'Label số trên badge (Badge/Count). Badge ẩn khi không còn level để nâng' })
    badgeLabel: Label | null = null;

    @property({ type: ButtonGrayFill, tooltip: 'Tuỳ chọn: phần màu của nút = tiền / giá (tối đa 100%), hết level thì giữ màu bình thường. Để trống = không dùng' })
    fill: ButtonGrayFill | null = null;

    @property({ tooltip: 'Giá mỗi lần bấm' })
    cost = 10000;

    @property({ tooltip: 'Số fan cần có thì nút mới bấm được (không trừ fan). 0 = không cần' })
    requiredFans = 0;

    @property({ type: [UpgradeLevel], tooltip: 'Các mục nút này nâng (PropertyLevel / SkinLevel). Mỗi lần bấm, mọi mục chưa tối đa lên 1 level' })
    properties: UpgradeLevel[] = [];

    /** Đã bấm (chế độ oneShot): nút xám hẳn, bấm vẫn có phản hồi (hiệu ứng, âm thanh) nhưng không nâng gì. */
    used = false;

    /** Số level đã trả tiền nhưng chưa nâng (đang chờ delay), theo từng property. */
    queued = new Map<UpgradeLevel, number>();

    /** Level còn lại của một property sau khi trừ các level đang chờ. */
    left(p: UpgradeLevel): number {
        return p.remaining - (this.queued.get(p) || 0);
    }

    /** Badge = số level còn lại lớn nhất trong các property (đã trừ level đang chờ). */
    get badge(): number {
        let max = 0;
        for (const p of this.properties) if (p) max = Math.max(max, this.left(p));
        return max;
    }
}

/**
 * Nút nâng cấp dưới thanh tab, theo game gốc: mỗi nút có nhiều mục (ảnh property, skin Spine), mỗi mục có level riêng.
 * - Nút có Required Fans chỉ bấm được khi số fan đạt mức đó (fan không bị trừ).
 * - Badge = số level còn lại lớn nhất trong các property của nút. Hết (0) thì ẩn badge, bấm không làm gì.
 * - Bấm khi đủ tiền: trừ giá, badge giảm 1, các property chưa tối đa lần lượt lên 1 level theo thứ tự trong danh sách,
 *   mỗi cái cách nhau Step Delay.
 * - One Shot: mỗi nút chỉ bấm được 1 lần, mọi property lên thẳng level tối đa (1 FX), bấm xong nút xám hẳn; bấm lại vẫn nhận (hiệu ứng nút, âm thanh) nhưng không trừ tiền, không nâng.
 */
@ccclass('ButtonManager')
@menu('Gameplay/ButtonManager')
export class ButtonManager extends Component {
    @property({ type: Economy, tooltip: 'Nguồn tiền' })
    economy: Economy | null = null;

    @property({ type: [UpgradeButton], tooltip: 'Danh sách nút nâng cấp' })
    buttons: UpgradeButton[] = [];

    @property({ tooltip: 'Khoảng cách giữa hai property đổi liên tiếp khi bấm nâng cấp (giây). 0 = đổi cùng lúc' })
    stepDelay = 0.25;

    @property({ tooltip: 'Mỗi nút chỉ bấm được 1 lần: mọi property lên thẳng level tối đa, bấm xong nút xám hẳn (fill = 0), bấm lại không nâng gì' })
    oneShot = true;

    @property({ tooltip: 'Hiện badge số level còn lại trên nút. Tắt = luôn ẩn badge' })
    showBadge = false;

    start(): void {
        // start: các mục đã đặt level trong onLoad (SkinLevel tự đọc Spine khi được hỏi)
        this.buttons.forEach(b => this._refreshBadge(b));
    }

    onEnable(): void {
        // Button chặn chạm toàn cục nên PointerController không thấy: tự báo lần chạm đầu (tắt hint intro, bật nhạc)
        this.buttons.forEach((b, i) => b?.button?.node.on(Button.EventType.CLICK, () => {
            pc?.firstMove();
            this.press(i);
        }, this));
    }

    onDisable(): void {
        this.buttons.forEach(b => b?.button?.node.targetOff(this));
    }

    update(): void {
        for (const b of this.buttons) {
            if (!b?.fill) continue;
            b.fill.setProgress(b.used ? 0 : b.badge <= 0 ? 1 : this._progress(b));
        }
    }

    /** Nút đầu tiên trong danh sách (trái → phải) bấm được ngay: chưa dùng, còn level, đủ tiền và fan. Không có thì null. */
    get readyButton(): Button | null {
        for (const b of this.buttons) {
            if (!b?.button || !b.button.node.activeInHierarchy || b.used || b.badge <= 0) continue;
            if (this._progress(b) >= 1) return b.button;
        }
        return null;
    }

    /** Tiến độ mở nút 0..1: phần thấp hơn giữa tiền / giá và fan / fan cần. */
    private _progress(b: UpgradeButton): number {
        const cash = this.economy ? this.economy.cash : 0;
        const fan = this.economy ? this.economy.fan : 0;
        const byCash = b.cost <= 0 ? 1 : cash / b.cost;
        const byFan = b.requiredFans <= 0 ? 1 : fan / b.requiredFans;
        return Math.min(1, byCash, byFan);
    }

    /** Bấm nút i: còn level và đủ tiền thì trừ tiền, nâng level. Trả về true nếu nâng được. */
    press(i: number): boolean {
        const b = this.buttons[i];
        if (!b || b.used || b.badge <= 0 || !this.economy) return false;
        if (this.economy.fan < b.requiredFans) return false;
        if (b.cost > 0 && !this.economy.trySpend(b.cost)) return false;
        const targets = b.properties.filter(p => p && b.left(p) > 0);
        // One Shot: lên thẳng level tối đa; thường: lên 1 level
        const levels = (p: UpgradeLevel) => this.oneShot ? b.left(p) : 1;
        const counts = targets.map(levels);
        targets.forEach((p, k) => b.queued.set(p, (b.queued.get(p) || 0) + counts[k]));
        if (this.oneShot) {
            b.used = true;
        }
        this._refreshBadge(b);
        targets.forEach((p, k) => {
            const step = () => {
                b.queued.set(p, Math.max(0, (b.queued.get(p) || 0) - counts[k]));
                if (this.oneShot) p.levelUpMax();
                else p.levelUp();
                this._refreshBadge(b);
            };
            if (k === 0 || this.stepDelay <= 0) step();
            else this.scheduleOnce(step, k * this.stepDelay);
        });
        Ply_SoundManager.Ins?.playFxOneShot(FxType.PayCard);
        return true;
    }

    private _refreshBadge(b: UpgradeButton | null): void {
        const label = b?.badgeLabel;
        if (!label) return;
        const n = b.badge;
        label.string = String(n);
        if (label.node.parent) label.node.parent.active = this.showBadge && n > 0;
    }
}
