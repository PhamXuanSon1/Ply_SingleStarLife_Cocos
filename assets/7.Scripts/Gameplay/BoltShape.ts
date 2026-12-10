import { _decorator, Color, Component, Graphics, UITransform } from 'cc';
const { ccclass, property, menu, requireComponent, executeInEditMode } = _decorator;

/**
 * Vẽ hình tia sét bằng Graphics, vừa khung UITransform của node (dùng khi chưa có sprite tia sét).
 * Có sprite thì xoá component này và Graphics, gắn Sprite lên cùng node.
 */
@ccclass('BoltShape')
@menu('Gameplay/BoltShape')
@requireComponent(Graphics)
@executeInEditMode
export class BoltShape extends Component {
    @property({ tooltip: 'Màu tia sét' })
    fillColor = new Color(255, 214, 0, 255);

    @property({ tooltip: 'Màu viền' })
    strokeColor = new Color(22, 34, 74, 255);

    @property({ min: 0, tooltip: 'Độ dày viền' })
    strokeWidth = 6;

    /** Các đỉnh tia sét, toạ độ chuẩn hoá trong khung [-0.5, 0.5]. */
    private static readonly PTS: [number, number][] = [
        [0.12, 0.5], [-0.38, -0.04], [-0.02, -0.04], [-0.14, -0.5], [0.38, 0.08], [0.02, 0.08],
    ];

    onEnable(): void {
        this.redraw();
    }

    onFocusInEditor(): void {
        this.redraw();
    }

    redraw(): void {
        const g = this.getComponent(Graphics);
        const tf = this.getComponent(UITransform);
        if (!g || !tf) return;
        const w = tf.width, h = tf.height;
        const ox = w * (0.5 - tf.anchorX), oy = h * (0.5 - tf.anchorY);
        g.clear();
        g.lineJoin = Graphics.LineJoin.ROUND;
        BoltShape.PTS.forEach(([x, y], i) => {
            const px = ox + x * w, py = oy + y * h;
            if (i === 0) g.moveTo(px, py);
            else g.lineTo(px, py);
        });
        g.close();
        g.fillColor = this.fillColor;
        g.fill();
        if (this.strokeWidth > 0) {
            g.lineWidth = this.strokeWidth;
            g.strokeColor = this.strokeColor;
            g.stroke();
        }
    }
}
