import { _decorator, Button, CCFloat, Component } from 'cc';
import { FxType, Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { ui } from '../Manager/UI';
import { Economy } from './Economy';
import { LevelTag } from './LevelTag';
import { ShopButton } from './ShopButton';
const { ccclass, property, menu } = _decorator;

/**
 * Cửa hàng nâng cấp: 4 nút ở đáy. Bấm nút đủ tiền thì trừ tiền, áp nâng cấp, nút đổi sang món kế tiếp.
 * Được nâng Max Upgrades lần; sau đó bấm nút bất kỳ là mở store. Bấm nút đang hiện món teaser (đã mua hết tier) cũng mở store.
 * Mỗi lần nâng: hệ số thu nhập của Economy tăng theo Income Multipliers, nhãn LevelTag lên level.
 */
@ccclass('UpgradeShop')
@menu('Gameplay/UpgradeShop')
export class UpgradeShop extends Component {
    @property({ type: Economy, tooltip: 'Tiền' })
    economy: Economy | null = null;

    @property({ type: [ShopButton], tooltip: 'Các nút, trái sang phải' })
    buttons: ShopButton[] = [];

    @property({ tooltip: 'Số lần được nâng cấp, lần bấm sau đó mở store' })
    maxUpgrades = 3;

    @property({ type: [CCFloat], tooltip: 'Hệ số thu nhập theo số lần đã nâng (phần tử 0 = lúc đầu). Thiếu thì dùng phần tử cuối' })
    incomeMultipliers: number[] = [1, 2.5, 6, 10];

    @property({ type: LevelTag, tooltip: 'Nhãn level trên đầu nhân vật' })
    levelTag: LevelTag | null = null;

    private _upgrades = 0;

    /** Số lần đã nâng cấp. */
    get upgrades(): number { return this._upgrades; }
    /** Đã nâng đủ: bấm nút nào cũng ra store. */
    get done(): boolean { return this._upgrades >= this.maxUpgrades; }

    /** Nút đủ tiền bên trái nhất (cho tay hướng dẫn). Chưa nâng đủ thì bỏ qua nút teaser. */
    get readyButton(): ShopButton | null {
        return this.buttons.find(b => b && b.ready && (this.done || !b.isTeaser)) || null;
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
        if (this.done || b.isTeaser) {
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
    }

    private _applyMultiplier(): void {
        const m = this.incomeMultipliers;
        if (this.economy && m.length) this.economy.incomeMultiplier = m[Math.min(this._upgrades, m.length - 1)];
    }
}
