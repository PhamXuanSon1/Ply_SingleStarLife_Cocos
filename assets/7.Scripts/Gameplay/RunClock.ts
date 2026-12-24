import { _decorator, Color, Component, Label, Node, Tween, tween, v3, Vec3 } from 'cc';
const { ccclass, property, menu } = _decorator;

/** Đồng hồ đếm ngược "7.3s". FrenzyGame gọi setTime(). Còn dưới Warn At giây thì chữ đỏ và đập mỗi giây. */
@ccclass('RunClock')
@menu('Gameplay/RunClock')
export class RunClock extends Component {
    @property({ type: Label, tooltip: 'Chữ số giây' })
    label: Label | null = null;

    @property({ type: Node, tooltip: 'Node đập nhịp khi sắp hết giờ. Để trống = không đập' })
    pulseNode: Node | null = null;

    @property({ min: 0, tooltip: 'Còn bao nhiêu giây thì cảnh báo. 0 = tắt' })
    warnAt = 3;

    @property({ tooltip: 'Màu chữ khi cảnh báo' })
    warnColor = new Color(255, 80, 60, 255);

    private _text = '';
    private _second = -1;
    private _color: Color | null = null;
    private _base: Vec3 | null = null;

    setTime(seconds: number): void {
        const l = this.label;
        if (!l) return;
        if (!this._color) this._color = l.color.clone();
        const t = Math.max(0, seconds);
        const text = (Math.ceil(t * 10) / 10).toFixed(1) + 's';
        if (text !== this._text) {
            this._text = text;
            l.string = text;
        }
        const warn = t < this.warnAt;
        const sec = Math.ceil(t);
        if (sec === this._second) return;
        this._second = sec;
        l.color = warn ? this.warnColor : this._color;
        if (warn) this._pulse();
    }

    private _pulse(): void {
        const n = this.pulseNode;
        if (!n) return;
        if (!this._base) this._base = n.scale.clone();
        const b = this._base;
        Tween.stopAllByTarget(n);
        n.setScale(b.x * 1.25, b.y * 1.25, b.z);
        tween(n).to(0.35, { scale: v3(b.x, b.y, b.z) }, { easing: 'quadOut' }).start();
    }
}
