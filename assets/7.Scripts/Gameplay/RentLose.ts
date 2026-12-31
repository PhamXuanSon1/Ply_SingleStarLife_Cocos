import { _decorator, Component, Node } from 'cc';
import { ui } from '../Manager/UI';
import { GrayFreeze } from './GrayFreeze';
const { ccclass, property, menu } = _decorator;

/** Hết giờ mà chưa đủ tiền: màn hình đứng lại, chuyển xám, chữ YOU LOSE đỏ; sau đó ui.onLose() hiện endcard (UI.fail), từ đó chạm đâu cũng ra store. */
@ccclass('RentLose')
@menu('Gameplay/RentLose')
export class RentLose extends Component {
    @property({ type: GrayFreeze, tooltip: 'Màn hình xám' })
    gray: GrayFreeze | null = null;

    @property({ type: Node, tooltip: 'Chữ YOU LOSE (có PopIn). Để tắt sẵn' })
    title: Node | null = null;

    @property({ min: 0, tooltip: 'Sau bao lâu thì hiện endcard (giây)' })
    endcardDelay = 1.7;

    play(): void {
        this.gray?.play();
        // Một khung hình sau, để chữ không lọt vào ảnh chụp
        this.scheduleOnce(() => this.title && (this.title.active = true), 0.05);
        this.scheduleOnce(() => {
            if (this.title) this.title.active = false;
            ui.onLose();
        }, this.endcardDelay);
    }
}
