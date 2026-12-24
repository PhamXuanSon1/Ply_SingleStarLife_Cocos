import { _decorator, Button, Component, Node } from 'cc';
import { pc } from '../Manager/PointerController';
import { ui } from '../Manager/UI';
const { ccclass, property, menu } = _decorator;

/**
 * Chuyển sang chế độ "chạm đâu cũng ra store" (không hiện endcard): UpgradeShop gọi arm() khi chọn thẻ ở mốc cuối,
 * hoặc tự bật khi qua Time Limit giây kể từ lần chạm đầu tiên.
 * Các nút trong Buttons bị tắt cc.Button và nghe TOUCH_START (node nút vẫn chặn chạm toàn cục).
 */
@ccclass('StoreRedirect')
@menu('Gameplay/StoreRedirect')
export class StoreRedirect extends Component {
    @property({ type: [Button], tooltip: 'Các nút của gameplay (2 thẻ lựa chọn): sau khi bật thì chạm vào cũng ra store' })
    buttons: Button[] = [];

    @property({ tooltip: 'Số giây kể từ lần chạm đầu tiên, sau đó chạm đâu cũng ra store. 0 = tắt' })
    timeLimit = 0;

    private _elapsed = 0;
    private _armed = false;

    update(dt: number): void {
        if (this._armed || this.timeLimit <= 0 || !pc || pc.first) return;
        this._elapsed += dt;
        if (this._elapsed >= this.timeLimit) this.arm();
    }

    onDestroy(): void {
        if (this._armed) this.buttons.forEach(b => b?.isValid && b.node.off(Node.EventType.TOUCH_START, this._onButtonTouch, this));
    }

    arm(): void {
        if (this._armed) return;
        this._armed = true;
        // Giống ui.bindingToStore nhưng không hiện endcard: tắt input gameplay, chạm nền → ui.openStore
        pc.unBindingEvent();
        pc.bindingEnd();   // đang giữ chạm lúc hết giờ: TOUCH_END không còn tới nên tự kết thúc (dừng bắn tiền)
        pc.onStore();
        this.buttons.forEach(b => {
            if (!b) return;
            b.enabled = false;
            b.node.on(Node.EventType.TOUCH_START, this._onButtonTouch, this);
        });
    }

    private _onButtonTouch(): void {
        ui.openStore();
    }
}
