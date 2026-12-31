import { _decorator, Component } from 'cc';
import { pc } from '../Manager/PointerController';
import { ConveyorDrag } from './ConveyorDrag';
const { ccclass, property, menu } = _decorator;

/**
 * Giới hạn thời gian chơi. Hết Playtime Limit mà chưa tới màn cuối thì mọi chạm đều mở store (hình ảnh vẫn chạy tiếp).
 * SupercarFinale cũng gọi storeMode() khi tới màn cuối, nên chỉ có một chỗ chuyển sang chế độ này.
 */
@ccclass('GameManager')
@menu('Gameplay/GameManager')
export class GameManager extends Component {
    @property({ min: 0, tooltip: 'Số giây được chơi. Hết giờ mà chưa xong thì chạm đâu cũng ra store. 0 = không giới hạn' })
    playtimeLimit = 30;

    @property({ tooltip: 'Bật: đếm từ lần chạm đầu tiên. Tắt: đếm từ lúc game hiện' })
    countFromFirstTouch = true;

    @property({ type: ConveyorDrag, tooltip: 'Khoá kéo thẻ khi chuyển sang chế độ ra store' })
    drag: ConveyorDrag | null = null;

    private _time = 0;
    private _store = false;

    /** Số giây đã chơi. */
    get playtime(): number { return this._time; }
    /** Mọi chạm đang mở store. */
    get isStoreMode(): boolean { return this._store; }

    update(dt: number): void {
        if (this._store || !pc || (this.countFromFirstTouch && pc.first)) return;
        this._time += dt;
        if (this.playtimeLimit > 0 && this._time >= this.playtimeLimit) this.storeMode();
    }

    /** Từ giờ tới hết phiên: không còn chơi được, chạm bất kỳ đâu → ui.openStore. */
    storeMode(): void {
        if (this._store) return;
        this._store = true;
        if (this.drag) {
            this.drag.locked = true;
            this.drag.cancel(); // đang cầm thẻ thì trả về băng, không tính là mua
        }
        pc.unBindingEvent();
        pc.bindingEnd(); // đang giữ chạm thì TOUCH_END không còn tới
        pc.onStore();
    }
}
