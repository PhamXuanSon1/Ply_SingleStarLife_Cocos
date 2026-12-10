import { _decorator, Component, Node } from 'cc';
import { pc } from '../Manager/PointerController';
import { ui } from '../Manager/UI';
import { ButtonManager } from './ButtonManager';
const { ccclass, property, menu } = _decorator;

/**
 * Chuyển sang chế độ "chạm đâu cũng ra store" (không hiện endcard) khi:
 * - đã nâng xong nút cuối: lần chạm tiếp theo mở store (lần chạm nâng nút cuối thì không);
 * - hoặc đã qua Time Limit giây kể từ lần chạm đầu tiên.
 * Từ đó không còn bấm được gì, kể cả nút nâng cấp: mọi chạm chỉ mở store.
 * Nút nâng cấp bị tắt cc.Button, và nghe TOUCH_START trên từng nút (node nút vẫn chặn chạm toàn cục).
 */
@ccclass('StoreRedirect')
@menu('Gameplay/StoreRedirect')
export class StoreRedirect extends Component {
    @property({ type: ButtonManager, tooltip: 'Nút nâng cấp: nâng xong hết thì chạm tiếp theo ra store' })
    buttonManager: ButtonManager | null = null;

    @property({ tooltip: 'Bật: nâng xong nút cuối thì chạm tiếp theo ra store' })
    afterLastButton = true;

    @property({ tooltip: 'Số giây kể từ lần chạm đầu tiên, sau đó chạm đâu cũng ra store. 0 = tắt' })
    timeLimit = 30;

    @property({ type: [Node], tooltip: 'Đồng hồ Time Limit dừng trong lúc một trong các node này bật (ví dụ UpgradeTutorial/Showing)' })
    pauseWhile: Node[] = [];

    private _elapsed = 0;
    private _armed = false;
    private _buttonNodes: Node[] = [];

    update(dt: number): void {
        if (this._armed || !pc || pc.first) return;
        if (!this.pauseWhile.some(n => n && n.activeInHierarchy)) this._elapsed += dt;
        if ((this.timeLimit > 0 && this._elapsed >= this.timeLimit) || (this.afterLastButton && this._allButtonsDone())) {
            this._arm();
        }
    }

    onDestroy(): void {
        this._buttonNodes.forEach(n => n.isValid && n.off(Node.EventType.TOUCH_START, this._onButtonTouch, this));
    }

    /** Mọi nút đã bấm (oneShot) hoặc hết level. */
    private _allButtonsDone(): boolean {
        const list = this.buttonManager?.buttons.filter(b => b?.button) || [];
        return list.length > 0 && list.every(b => b.used || b.badge <= 0);
    }

    private _arm(): void {
        this._armed = true;
        // Giống ui.bindingToStore nhưng không hiện endcard: tắt input gameplay, chạm nền → ui.openStore
        pc.unBindingEvent();
        pc.bindingEnd();   // đang giữ chạm lúc hết giờ: TOUCH_END không còn tới nên tự kết thúc (dừng bắn tiền)
        pc.onStore();
        // Tắt cc.Button: không còn CLICK (không nâng cấp, không hiệu ứng / âm nút); node vẫn nghe TOUCH_START → store
        const buttons = (this.buttonManager?.buttons || []).filter(b => b?.button).map(b => b.button);
        buttons.forEach(b => b.enabled = false);
        this._buttonNodes = buttons.map(b => b.node);
        this._buttonNodes.forEach(n => n.on(Node.EventType.TOUCH_START, this._onButtonTouch, this));
    }

    private _onButtonTouch(): void {
        ui.openStore();
    }
}
