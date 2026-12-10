import { _decorator, Color, Component, Node, Sprite, UIOpacity, UIRenderer } from 'cc';
import { ButtonGrayFill } from './ButtonGrayFill';
const { ccclass, property, menu } = _decorator;

/**
 * Làm tối nền khi đang hiện hướng dẫn, để chữ và tay hướng dẫn nổi lên, không bị chìm vào chi tiết phía sau.
 * Gắn lên node phủ tối (Sprite đen, có UIOpacity). Đặt node này trong Hierarchy NGAY DƯỚI những gì cần giữ sáng
 * (chữ, tay, nút được chỉ): cái gì vẽ trước nó thì bị tối, vẽ sau thì giữ sáng.
 * Hiện khi bất kỳ node trong Triggers đang bật (activeInHierarchy); tắt hết thì mờ dần rồi tắt phần vẽ.
 * Texts: chữ đi kèm hướng dẫn, mờ vào / ra cùng lớp tối (opacity 0 → 255).
 * Highlight Buttons: nút nằm trên lớp tối; nút còn xám (chưa đủ tiền / đã dùng) bị tô tối bằng màu,
 * chỉ nút màu đầy (bấm được) giữ sáng.
 */
@ccclass('TutorialDim')
@menu('Gameplay/TutorialDim')
export class TutorialDim extends Component {
    @property({ type: [Node], tooltip: 'Hướng dẫn đang hiện khi một trong các node này bật (ví dụ IntroText, BtnHandHint/Hand)' })
    triggers: Node[] = [];

    @property({ type: [UIOpacity], tooltip: 'Chữ đi kèm (ví dụ TAP TO UPGRADE): mờ vào / ra cùng lớp tối' })
    texts: UIOpacity[] = [];

    @property({ type: [ButtonGrayFill], tooltip: 'Nút nằm trên lớp tối: nút còn xám bị tô tối như nền, chỉ nút màu đầy giữ sáng' })
    highlightButtons: ButtonGrayFill[] = [];

    @property({ min: 0, max: 255, tooltip: 'Độ tối khi hiện (0..255)' })
    dimOpacity = 150;

    @property({ min: 0, tooltip: 'Thời gian mờ vào / ra (giây)' })
    fadeTime = 0.25;

    @property({ tooltip: 'Chỉ hiện 1 lần: hiện xong rồi tắt thì không hiện lại nữa (tay hướng dẫn vẫn chạy riêng)' })
    once = false;

    /** Đã hiện và tắt xong (chế độ once). */
    private _done = false;
    private _shown = false;

    private _op: UIOpacity | null = null;
    private _k = 0;
    /** Màu gốc của các renderer đang bị tô tối. */
    private _tinted = new Map<UIRenderer, Color>();
    private _tmp = new Color();

    onLoad(): void {
        this._op = this.getComponent(UIOpacity) || this.addComponent(UIOpacity);
        this._apply();
    }

    onDisable(): void {
        this._restoreAll();
    }

    update(dt: number): void {
        const on = !this._done && this.triggers.some(n => n && n.activeInHierarchy);
        if (on) this._shown = true;
        else if (this.once && this._shown) this._done = true;
        const target = on ? 1 : 0;
        if (this._k !== target) {
            const step = this.fadeTime > 0 ? dt / this.fadeTime : 1;
            this._k = on ? Math.min(1, this._k + step) : Math.max(0, this._k - step);
            this._apply();
        }
        this._tintButtons();
    }

    private _apply(): void {
        const k = this._k;
        if (this._op) this._op.opacity = Math.round(this.dimOpacity * k);
        this.texts.forEach(t => {
            if (!t) return;
            t.opacity = Math.round(255 * k);
            t.node.active = k > 0;
        });
        const r = this.getComponent(Sprite);
        if (r) r.enabled = k > 0;
    }

    /** Phủ đen độ mờ a lên hình đặc = nhân màu với (1 - a). Tô tối nút xám, trả màu nút sáng. */
    private _tintButtons(): void {
        if (this._k <= 0) {
            if (this._tinted.size) this._restoreAll();
            return;
        }
        const f = 1 - (this.dimOpacity / 255) * this._k;
        for (const b of this.highlightButtons) {
            if (!b) continue;
            const dark = b.progress < 1;
            // Lấy lại mỗi frame: ButtonGrayFill tạo thêm bản xám lúc chạy
            for (const r of b.node.getComponentsInChildren(UIRenderer)) {
                let base = this._tinted.get(r);
                if (!dark) {
                    if (base) { r.color = base; this._tinted.delete(r); }
                    continue;
                }
                if (!base) { base = r.color.clone(); this._tinted.set(r, base); }
                this._tmp.set(base.r * f, base.g * f, base.b * f, base.a);
                r.color = this._tmp;
            }
        }
    }

    private _restoreAll(): void {
        this._tinted.forEach((c, r) => { if (r.isValid) r.color = c; });
        this._tinted.clear();
    }
}
