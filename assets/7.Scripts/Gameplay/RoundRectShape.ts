import { _decorator, Color, Component, Graphics, UITransform } from 'cc';
const { ccclass, property, menu, requireComponent, executeInEditMode } = _decorator;

/**
 * Vẽ hình chữ nhật bo góc vừa khung UITransform của node (nền tối sau chữ hướng dẫn…), không cần ảnh.
 * Đổi kích thước node thì hình vẽ lại theo.
 */
@ccclass('RoundRectShape')
@menu('Gameplay/RoundRectShape')
@requireComponent(Graphics)
@executeInEditMode
export class RoundRectShape extends Component {
    @property({ tooltip: 'Màu nền (alpha = độ đục)' })
    color = new Color(0, 0, 0, 150);

    @property({ min: 0, tooltip: 'Bán kính bo góc' })
    radius = 60;

    private _w = -1;
    private _h = -1;

    onEnable(): void {
        this._draw();
    }

    update(): void {
        const tf = this.getComponent(UITransform);
        if (!tf) return;
        if (tf.width !== this._w || tf.height !== this._h || this.radius !== this._r || !this.color.equals(this._c)) this._draw();
    }

    private _r = -1;
    private _c = new Color();

    private _draw(): void {
        const g = this.getComponent(Graphics);
        const tf = this.getComponent(UITransform);
        if (!g || !tf) return;
        this._w = tf.width;
        this._h = tf.height;
        this._r = this.radius;
        this._c.set(this.color);
        const x = -tf.width * tf.anchorX, y = -tf.height * tf.anchorY;
        g.clear();
        g.fillColor = this.color;
        g.roundRect(x, y, tf.width, tf.height, Math.min(this.radius, tf.width / 2, tf.height / 2));
        g.fill();
    }
}
