import { _decorator, Component, Node, Sprite, UIOpacity } from 'cc';
const { ccclass, property, menu } = _decorator;

/**
 * Làm tối nền khi đang hiện hướng dẫn, để chữ và tay hướng dẫn nổi lên, không bị chìm vào chi tiết phía sau.
 * Gắn lên node phủ tối (Sprite đen, có UIOpacity). Đặt node này trong Hierarchy NGAY DƯỚI những gì cần giữ sáng
 * (chữ, tay): cái gì vẽ trước nó thì bị tối, vẽ sau thì giữ sáng.
 * Hiện khi bất kỳ node trong Triggers đang bật (activeInHierarchy); tắt hết thì mờ dần rồi tắt phần vẽ.
 * Texts: chữ đi kèm hướng dẫn, mờ vào / ra cùng lớp tối (opacity 0 → 255).
 */
@ccclass('TutorialDim')
@menu('Gameplay/TutorialDim')
export class TutorialDim extends Component {
    @property({ type: [Node], tooltip: 'Hướng dẫn đang hiện khi một trong các node này bật (ví dụ IntroText/Goal)' })
    triggers: Node[] = [];

    @property({ type: [UIOpacity], tooltip: 'Chữ đi kèm: mờ vào / ra cùng lớp tối' })
    texts: UIOpacity[] = [];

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

    onLoad(): void {
        this._op = this.getComponent(UIOpacity) || this.addComponent(UIOpacity);
        this._apply();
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
}
