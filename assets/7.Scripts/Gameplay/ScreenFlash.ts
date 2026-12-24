import { _decorator, Component, Sprite, Tween, tween, UIOpacity } from 'cc';
const { ccclass, property, menu, requireComponent } = _decorator;

/** Nháy trắng cả màn hình 1 lần. onPeak chạy ở đỉnh nháy (đổi cảnh lúc đang trắng). Gắn lên Sprite trắng phủ màn hình. */
@ccclass('ScreenFlash')
@menu('Gameplay/ScreenFlash')
@requireComponent([Sprite, UIOpacity])
export class ScreenFlash extends Component {
    @property({ min: 0.01, tooltip: 'Thời gian lên trắng (giây)' })
    inTime = 0.12;

    @property({ min: 0.01, tooltip: 'Thời gian về trong suốt (giây)' })
    outTime = 0.45;

    onLoad(): void {
        this.getComponent(Sprite)!.enabled = false;
    }

    play(peak: number, onPeak: () => void): void {
        const sprite = this.getComponent(Sprite)!, op = this.getComponent(UIOpacity)!;
        Tween.stopAllByTarget(op);
        sprite.enabled = true;
        op.opacity = 0;
        tween(op)
            .to(this.inTime, { opacity: peak })
            .call(onPeak)
            .to(this.outTime, { opacity: 0 }, { easing: 'quadOut' })
            .call(() => sprite.enabled = false)
            .start();
    }
}
