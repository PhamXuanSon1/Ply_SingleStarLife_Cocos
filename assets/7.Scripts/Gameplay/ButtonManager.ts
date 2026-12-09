import { _decorator, Button, Component, Label } from 'cc';
import { FxType, Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { ButtonGrayFill } from './ButtonGrayFill';
import { Economy } from './Economy';
import { UpgradeLevel } from './UpgradeLevel';
const { ccclass, property, menu } = _decorator;

/** Một nút nâng cấp: giá và các mục nó nâng level (ảnh PropertyLevel, skin SkinLevel, skill SkillLevel). */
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

    @property({ type: [UpgradeLevel], tooltip: 'Các mục nút này nâng (PropertyLevel / SkinLevel / SkillLevel). Mỗi lần bấm, mọi mục chưa tối đa lên 1 level' })
    properties: UpgradeLevel[] = [];

    /** Badge = số level còn lại lớn nhất trong các property. */
    get badge(): number {
        let max = 0;
        for (const p of this.properties) if (p) max = Math.max(max, p.remaining);
        return max;
    }
}

/**
 * Nút nâng cấp dưới thanh tab, theo game gốc: mỗi nút có nhiều mục (ảnh property, skin Spine, skill), mỗi mục có level riêng.
 * - Badge = số level còn lại lớn nhất trong các property của nút. Hết (0) thì ẩn badge, bấm không làm gì.
 * - Bấm khi đủ tiền: trừ giá, mọi property chưa tối đa lên 1 level (đổi sang ảnh kế tiếp), badge giảm 1.
 */
@ccclass('ButtonManager')
@menu('Gameplay/ButtonManager')
export class ButtonManager extends Component {
    @property({ type: Economy, tooltip: 'Nguồn tiền' })
    economy: Economy | null = null;

    @property({ type: [UpgradeButton], tooltip: 'Danh sách nút nâng cấp' })
    buttons: UpgradeButton[] = [];

    start(): void {
        // start: các mục đã đặt level trong onLoad (SkinLevel tự đọc Spine khi được hỏi)
        this.buttons.forEach(b => this._refreshBadge(b));
    }

    onEnable(): void {
        this.buttons.forEach((b, i) => b?.button?.node.on(Button.EventType.CLICK, () => this.press(i), this));
    }

    onDisable(): void {
        this.buttons.forEach(b => b?.button?.node.targetOff(this));
    }

    update(): void {
        const cash = this.economy ? this.economy.cash : 0;
        for (const b of this.buttons) {
            if (!b?.fill) continue;
            b.fill.setProgress(b.badge <= 0 ? 1 : b.cost <= 0 ? 1 : Math.min(1, cash / b.cost));
        }
    }

    /** Bấm nút i: còn level và đủ tiền thì trừ tiền, nâng level. Trả về true nếu nâng được. */
    press(i: number): boolean {
        const b = this.buttons[i];
        if (!b || b.badge <= 0 || !this.economy) return false;
        if (!this.economy.trySpend(b.cost)) return false;
        for (const p of b.properties) p?.levelUp();
        this._refreshBadge(b);
        Ply_SoundManager.Ins?.playFxOneShot(FxType.PayCard);
        return true;
    }

    private _refreshBadge(b: UpgradeButton | null): void {
        const label = b?.badgeLabel;
        if (!label) return;
        const n = b.badge;
        label.string = String(n);
        if (label.node.parent) label.node.parent.active = n > 0;
    }
}
