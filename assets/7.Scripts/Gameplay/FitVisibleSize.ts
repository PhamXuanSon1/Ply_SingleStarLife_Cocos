import { _decorator, Component, UITransform, view, Widget } from 'cc';
const { ccclass, executionOrder, menu, property, requireComponent } = _decorator;

/**
 * Cho node HUD phủ phần màn hình nằm trong nền rõ (không lấn sang vùng mờ hai bên),
 * và phóng to theo chiều rộng như CanvasScaler "match width" của Unity.
 * Rộng hiển thị W = min(rộng màn, maxWidth); scale = W / designWidth.
 * Con dùng Widget (top/bottom/left/right) sẽ bám đúng mép vùng này.
 * Chạy trước UI (executionOrder âm): UI.bind() đặt node neo theo world position, HUD phải đổi scale xong trước.
 */
@ccclass('FitVisibleSize')
@executionOrder(-10)
@menu('Gameplay/FitVisibleSize')
@requireComponent(UITransform)
export class FitVisibleSize extends Component {
    @property({ tooltip: 'Chiều rộng layout gốc (Unity reference 1080)' })
    designWidth = 1080;

    @property({ tooltip: 'Chiều rộng tối đa = chiều rộng nền rõ (bg1_x). 0 = không giới hạn' })
    maxWidth = 1440;

    private _w = 0;
    private _h = 0;

    protected update(): void {
        const size = view.getVisibleSize();
        if (size.width === this._w && size.height === this._h) return;
        this._w = size.width;
        this._h = size.height;

        const w = this.maxWidth > 0 ? Math.min(size.width, this.maxWidth) : size.width;
        const s = w / this.designWidth;
        this.node.setScale(s, s, 1);
        this.getComponent(UITransform)!.setContentSize(w / s, size.height / s);
        for (const wg of this.getComponentsInChildren(Widget)) wg.updateAlignment();
    }
}
