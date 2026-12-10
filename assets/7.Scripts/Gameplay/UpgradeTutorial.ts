import { _decorator, Component, Label, Node } from 'cc';
import { ButtonManager, UpgradeButton } from './ButtonManager';
import { MoneyBurstFx } from './MoneyBurstFx';
const { ccclass, property, menu } = _decorator;

/**
 * Hướng dẫn bấm nút mỗi khi một nút vừa mở (ButtonManager.readyEntry): bật node Showing, ghi Hint của nút vào Label,
 * khoá chạm màn hình (MoneyBurstFx không phụt tiền), chỉ nút nhận chạm. Bấm nút đó thì tắt, mở khoá.
 * Node Showing là tín hiệu cho phần khác: TutorialDim (lớp tối + chữ) hiện theo, StoreRedirect dừng đồng hồ theo.
 */
@ccclass('UpgradeTutorial')
@menu('Gameplay/UpgradeTutorial')
export class UpgradeTutorial extends Component {
    @property({ type: ButtonManager, tooltip: 'Nguồn nút vừa mở (readyEntry)' })
    buttonManager: ButtonManager | null = null;

    @property({ type: MoneyBurstFx, tooltip: 'Khoá chạm màn hình trong lúc hướng dẫn' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: Node, tooltip: 'Node bật trong lúc hướng dẫn (trigger cho TutorialDim, pause cho StoreRedirect). Để tắt sẵn' })
    showing: Node | null = null;

    @property({ type: Label, tooltip: 'Label hiện Hint của nút đang mở (ví dụ "Get a Girlfriend"). Hint trống thì giữ chữ sẵn có' })
    label: Label | null = null;

    @property({ min: 0, tooltip: 'Nút phải mở liên tục bao lâu thì mới vào hướng dẫn (giây), khớp Show Delay của ButtonHandHint' })
    showDelay = 0.2;

    private _target: UpgradeButton | null = null;
    private _readyTime = 0;

    onLoad(): void {
        if (this.showing) this.showing.active = false;
    }

    update(dt: number): void {
        const bm = this.buttonManager;
        if (!bm) return;
        const ready = bm.readyEntry;
        if (!this._target) {
            this._readyTime = ready ? this._readyTime + dt : 0;
            if (ready && this._readyTime >= this.showDelay) this._start(ready);
        } else if (this._target.used || ready !== this._target) {
            this._end();
        }
    }

    onDisable(): void {
        if (this._target) this._end();
    }

    private _start(b: UpgradeButton): void {
        this._target = b;
        if (this.label && b.hint) this.label.string = b.hint;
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
