import { _decorator, Button, CCFloat, CCInteger, Component } from 'cc';
import { FxType, Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { ui } from '../Manager/UI';
import { Economy } from './Economy';
import { LevelTag } from './LevelTag';
import { ShopButton } from './ShopButton';
import { UpgradeLevel } from './UpgradeLevel';
const { ccclass, property, menu } = _decorator;

/**
 * Cửa hàng nâng cấp: 4 nút ở đáy. Bấm nút đủ tiền thì trừ tiền, áp nâng cấp, nút đổi sang món kế tiếp.
 * Mua món đầu của nút Final Index (biệt thự) là xong phần nâng cấp: mọi thứ trong Final Max Targets lên level tối đa (đồ siêu sao, loa vàng...),
 * gọi onDone, nút không nhận bấm nữa (GirlfriendFinale lo phần sau).
 * Bấm nút đang hiện món teaser (đã mua hết tier) thì mở store.
 * Mỗi lần nâng: hệ số thu nhập của Economy tăng theo Income Multipliers, nhãn LevelTag lên level.
 */
@ccclass('UpgradeShop')
@menu('Gameplay/UpgradeShop')
export class UpgradeShop extends Component {
    @property({ type: Economy, tooltip: 'Tiền' })
    economy: Economy | null = null;

    @property({ type: [ShopButton], tooltip: 'Các nút, trái sang phải' })
    buttons: ShopButton[] = [];

    @property({ type: CCInteger, tooltip: 'Nút kết thúc phần nâng cấp (vị trí trong Buttons, 2 = Map): mua món đầu của nút này là xong. Đủ tiền thì tay chỉ nút này trước' })
    finalIndex = 2;

    @property({ type: [UpgradeLevel], tooltip: 'Lên thẳng level tối đa khi mua món của nút cuối (bộ đồ siêu sao, mic, loa vàng, siêu xe)' })
    finalMaxTargets: UpgradeLevel[] = [];

    @property({ type: [CCFloat], tooltip: 'Hệ số thu nhập theo số lần đã nâng (phần tử 0 = lúc đầu). Thiếu thì dùng phần tử cuối' })
    incomeMultipliers: number[] = [1, 2.5, 6, 10];

    @property({ type: LevelTag, tooltip: 'Nhãn level trên đầu nhân vật' })
    levelTag: LevelTag | null = null;

    /** Vừa mua món của nút cuối. */
    onDone: (() => void) | null = null;

    private _upgrades = 0;

    /** Số lần đã nâng cấp. */
    get upgrades(): number { return this._upgrades; }
    /** Đã mua món của nút cuối. */
    get done(): boolean { return (this.buttons[this.finalIndex]?.tier ?? 0) > 0; }

    /** Nút cho tay hướng dẫn: nút cuối nếu đủ tiền, không thì nút đủ tiền bên trái nhất. Bỏ qua nút teaser. */
    get readyButton(): ShopButton | null {
        if (this.done) return null;
        const last = this.buttons[this.finalIndex];
        if (last?.ready) return last;
        return this.buttons.find(b => b && b.ready && !b.isTeaser) || null;
    }

    onLoad(): void {
        this.buttons.forEach(b => b && b.node.on(Button.EventType.CLICK, () => this._onClick(b), this));
        this._applyMultiplier();
    }

    update(): void {
        const cash = this.economy ? this.economy.cash : 0;
        this.buttons.forEach(b => b && b.setReady(cash >= b.price));
    }

    private _onClick(b: ShopButton): void {
        if (this.done) return;
        if (b.isTeaser) {
            ui.openStore();
            return;
        }
        if (!this.economy || !this.economy.trySpend(b.price)) {
            b.shake();
            return;
        }
        b.apply();
        this._upgrades++;
        this._applyMultiplier();
        this.levelTag?.setLevel(this._upgrades);
        Ply_SoundManager.Ins?.playFxOneShot(FxType.PayCard);
        if (this.done) this._finish();
    }

    private _finish(): void {
        this.finalMaxTargets.forEach(t => t && t.levelUpMax());
        this.onDone?.();
    }

    private _applyMultiplier(): void {
        const m = this.incomeMultipliers;
        if (this.economy && m.length) this.economy.incomeMultiplier = m[Math.min(this._upgrades, m.length - 1)];
    }
}
