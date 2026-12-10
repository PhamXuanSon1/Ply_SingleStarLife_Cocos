import { _decorator, Component, Node } from 'cc';
import { ButtonManager } from './ButtonManager';
import { MoneyBurstFx } from './MoneyBurstFx';
const { ccclass, property, menu } = _decorator;

/**
 * Bước hướng dẫn "TAP TO UPGRADE" (1 lần): lần đầu có nút đủ tiền thì bật node Showing và khoá chạm màn hình
 * (MoneyBurstFx không phụt tiền), chỉ nút nhận chạm. Bấm một nút nâng cấp thì kết thúc, mở khoá.
 * Node Showing là tín hiệu cho phần khác: TutorialDim (lớp tối + chữ) hiện theo, StoreRedirect dừng đồng hồ theo.
 */
@ccclass('UpgradeTutorial')
@menu('Gameplay/UpgradeTutorial')
export class UpgradeTutorial extends Component {
    @property({ type: ButtonManager, tooltip: 'Nguồn nút đủ tiền (readyButton) và trạng thái đã bấm' })
    buttonManager: ButtonManager | null = null;

    @property({ type: MoneyBurstFx, tooltip: 'Khoá chạm màn hình trong lúc hướng dẫn' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: Node, tooltip: 'Node bật trong lúc hướng dẫn (trigger cho TutorialDim, pause cho StoreRedirect). Để tắt sẵn' })
    showing: Node | null = null;

    @property({ min: 0, tooltip: 'Nút phải đủ tiền liên tục bao lâu thì mới vào hướng dẫn (giây), khớp Show Delay của ButtonHandHint' })
    showDelay = 0.2;

    private _state: 'wait' | 'show' | 'done' = 'wait';
    private _readyTime = 0;
    private _usedAtStart = 0;

    onLoad(): void {
        if (this.showing) this.showing.active = false;
    }

    update(dt: number): void {
        const bm = this.buttonManager;
        if (!bm || this._state === 'done') return;
        if (this._state === 'wait') {
            this._readyTime = bm.readyButton ? this._readyTime + dt : 0;
            if (this._readyTime >= this.showDelay) this._start();
        } else if (this._usedCount() > this._usedAtStart || !bm.readyButton) {
            this._end();
        }
    }

    onDisable(): void {
        if (this._state === 'show') this._end();
    }

    private _usedCount(): number {
        return (this.buttonManager?.buttons || []).filter(b => b && b.used).length;
    }

    private _start(): void {
        this._state = 'show';
        this._usedAtStart = this._usedCount();
        if (this.moneyFx) this.moneyFx.inputLocked = true;
        if (this.showing) this.showing.active = true;
    }

    private _end(): void {
        this._state = 'done';
        if (this.moneyFx) this.moneyFx.inputLocked = false;
        if (this.showing) this.showing.active = false;
    }
}
