import { _decorator, Button, Component, Node } from 'cc';
import { pc } from '../Manager/PointerController';
import { ui } from '../Manager/UI';
import { UpgradeShop } from './UpgradeShop';
const { ccclass, property, menu } = _decorator;

/**
 * Chuyển sang chế độ "chạm đâu cũng ra store" (không hiện endcard): GirlfriendFinale gọi arm() sau khi chọn bạn gái,
 * hoặc tự bật khi qua Time Limit giây kể từ lần chạm đầu tiên.
 * Từ đó không còn bấm được gì khác: các nút gameplay bị tắt cc.Button và nghe TOUCH_START (node nút vẫn chặn chạm toàn cục).
 */
@ccclass('StoreRedirect')
@menu('Gameplay/StoreRedirect')
export class StoreRedirect extends Component {
    @property({ type: UpgradeShop, tooltip: 'Cửa hàng nâng cấp (lấy các nút)' })
    shop: UpgradeShop | null = null;

    @property({ type: [Button], tooltip: 'Nút gameplay khác (thẻ của popup)' })
    extraButtons: Button[] = [];

    @property({ tooltip: 'Số giây kể từ lần chạm đầu tiên, sau đó chạm đâu cũng ra store. 0 = tắt' })
    timeLimit = 0;

    @property({ type: [Node], tooltip: 'Đồng hồ Time Limit dừng trong lúc một trong các node này bật (ví dụ UpgradeTutorial/Showing)' })
    pauseWhile: Node[] = [];

    private _elapsed = 0;
    private _armed = false;
    private _buttonNodes: Node[] = [];

    update(dt: number): void {
        if (this._armed || this.timeLimit <= 0 || !pc || pc.first) return;
        if (!this.pauseWhile.some(n => n && n.activeInHierarchy)) this._elapsed += dt;
        if (this._elapsed >= this.timeLimit) this.arm();
    }

    onDestroy(): void {
        this._buttonNodes.forEach(n => n.isValid && n.off(Node.EventType.TOUCH_START, this._onButtonTouch, this));
    }

    arm(): void {
        if (this._armed) return;
        this._armed = true;
        // Giống ui.bindingToStore nhưng không hiện endcard: tắt input gameplay, chạm nền → ui.openStore
        pc.unBindingEvent();
        pc.bindingEnd();   // đang giữ chạm lúc hết giờ: TOUCH_END không còn tới nên tự kết thúc (dừng bắn tiền)
        pc.onStore();
        // Tắt cc.Button: không còn CLICK (không hiệu ứng / âm nút); node vẫn nghe TOUCH_START → store
        const buttons = (this.shop?.buttons || []).map(b => b?.button).concat(this.extraButtons).filter(b => !!b) as Button[];
        buttons.forEach(b => b.enabled = false);
        this._buttonNodes = buttons.map(b => b.node);
        this._buttonNodes.forEach(n => n.on(Node.EventType.TOUCH_START, this._onButtonTouch, this));
    }

    private _onButtonTouch(): void {
        ui.openStore();
    }
}
