import { _decorator, Component, Node } from 'cc';
import { ShopButton } from './ShopButton';
import { UpgradeShop } from './UpgradeShop';
import { MoneyBurstFx } from './MoneyBurstFx';
const { ccclass, property, menu } = _decorator;

/**
 * Hướng dẫn lần nâng cấp đầu: khi nút đầu tiên đủ tiền (UpgradeShop.readyButton, chưa nâng lần nào) thì bật node Showing,
 * khoá chạm màn hình (MoneyBurstFx không phụt tiền), chỉ nút nhận chạm. Nâng xong thì tắt, mở khoá, không hiện lại.
 * Node Showing là tín hiệu cho phần khác: TutorialDim (lớp tối + chữ) hiện theo, StoreRedirect dừng đồng hồ theo.
 */
@ccclass('UpgradeTutorial')
@menu('Gameplay/UpgradeTutorial')
export class UpgradeTutorial extends Component {
    @property({ type: UpgradeShop, tooltip: 'Cửa hàng nâng cấp' })
    shop: UpgradeShop | null = null;

    @property({ type: MoneyBurstFx, tooltip: 'Khoá chạm màn hình trong lúc hướng dẫn' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: Node, tooltip: 'Node bật trong lúc hướng dẫn (trigger cho TutorialDim, pause cho StoreRedirect). Để tắt sẵn' })
    showing: Node | null = null;

    @property({ min: 0, tooltip: 'Nút phải mở liên tục bao lâu thì mới vào hướng dẫn (giây), khớp Show Delay của ButtonHandHint' })
    showDelay = 0.2;

    private _target: ShopButton | null = null;
    private _readyTime = 0;

    onLoad(): void {
        if (this.showing) this.showing.active = false;
    }

    update(dt: number): void {
        const shop = this.shop;
        if (!shop) return;
        if (!this._target) {
            const ready = shop.upgrades === 0 ? shop.readyButton : null;
            this._readyTime = ready ? this._readyTime + dt : 0;
            if (ready && this._readyTime >= this.showDelay) this._start(ready);
        } else if (shop.upgrades > 0 || !this._target.ready) {
            this._end();
        }
    }

    onDisable(): void {
        if (this._target) this._end();
    }

    private _start(b: ShopButton): void {
        this._target = b;
        if (this.moneyFx) this.moneyFx.inputLocked = true;
        if (this.showing) this.showing.active = true;
    }

    private _end(): void {
        this._target = null;
        this._readyTime = 0;
        if (this.moneyFx) this.moneyFx.inputLocked = false;
        if (this.showing) this.showing.active = false;
    }
}
