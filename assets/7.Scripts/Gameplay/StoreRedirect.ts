import { _decorator, Component, Node } from 'cc';
import { pc } from '../Manager/PointerController';
import { ui } from '../Manager/UI';
import { UpgradeShop } from './UpgradeShop';
const { ccclass, property, menu } = _decorator;

/**
 * Chuyển sang chế độ "chạm đâu cũng ra store" (không hiện endcard) khi:
 * - đã nâng đủ (UpgradeShop.done) được After Done Delay giây mà người chơi chưa bấm nút nào (bấm nút đã ra store sẵn);
 * - hoặc đã qua Time Limit giây kể từ lần chạm đầu tiên.
 * Từ đó không còn bấm được gì, kể cả nút nâng cấp: mọi chạm chỉ mở store.
 * Nút nâng cấp bị tắt cc.Button, và nghe TOUCH_START trên từng nút (node nút vẫn chặn chạm toàn cục).
 */
@ccclass('StoreRedirect')
@menu('Gameplay/StoreRedirect')
export class StoreRedirect extends Component {
    @property({ type: UpgradeShop, tooltip: 'Cửa hàng nâng cấp' })
    shop: UpgradeShop | null = null;

    @property({ tooltip: 'Số giây sau khi nâng đủ, sau đó chạm đâu cũng ra store. Âm = tắt' })
    afterDoneDelay = 8;

    @property({ tooltip: 'Số giây kể từ lần chạm đầu tiên, sau đó chạm đâu cũng ra store. 0 = tắt' })
    timeLimit = 0;

    @property({ type: [Node], tooltip: 'Đồng hồ Time Limit dừng trong lúc một trong các node này bật (ví dụ UpgradeTutorial/Showing)' })
    pauseWhile: Node[] = [];

    private _elapsed = 0;
    private _doneTime = 0;
    private _armed = false;
    private _buttonNodes: Node[] = [];

    update(dt: number): void {
        if (this._armed || !pc || pc.first) return;
        if (!this.pauseWhile.some(n => n && n.activeInHierarchy)) this._elapsed += dt;
        if (this.shop?.done) this._doneTime += dt;
        const afterDone = this.afterDoneDelay >= 0 && !!this.shop?.done && this._doneTime >= this.afterDoneDelay;
        if ((this.timeLimit > 0 && this._elapsed >= this.timeLimit) || afterDone) this._arm();
    }

    onDestroy(): void {
        this._buttonNodes.forEach(n => n.isValid && n.off(Node.EventType.TOUCH_START, this._onButtonTouch, this));
    }

    private _arm(): void {
        this._armed = true;
        // Giống ui.bindingToStore nhưng không hiện endcard: tắt input gameplay, chạm nền → ui.openStore
        pc.unBindingEvent();
        pc.bindingEnd();   // đang giữ chạm lúc hết giờ: TOUCH_END không còn tới nên tự kết thúc (dừng bắn tiền)
        pc.onStore();
        // Tắt cc.Button: không còn CLICK (không hiệu ứng / âm nút); node vẫn nghe TOUCH_START → store
        const buttons = (this.shop?.buttons || []).filter(b => b?.button).map(b => b.button!);
        buttons.forEach(b => b.enabled = false);
        this._buttonNodes = buttons.map(b => b.node);
        this._buttonNodes.forEach(n => n.on(Node.EventType.TOUCH_START, this._onButtonTouch, this));
    }

    private _onButtonTouch(): void {
        ui.openStore();
    }
}
