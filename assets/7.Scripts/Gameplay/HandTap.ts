import { _decorator, Color, Component, Graphics, Node, Sprite, SpriteFrame, UIOpacity, Vec3 } from 'cc';
const { ccclass, property, menu } = _decorator;

/**
 * Tay hướng dẫn chạm: nhấp Taps Per Point lần ở mỗi điểm trong Points rồi di chuyển sang điểm kế, lặp lại.
 * 1 điểm = nhấp liên tục tại chỗ (tut TAP FAST); 2 điểm = qua lại giữa 2 nút (popup bạn gái).
 * Gắn lên node tay (Sprite, pivot ở đầu ngón tay). Ripple: node có Graphics, đặt TRƯỚC node tay trong Hierarchy.
 */
@ccclass('HandTap')
@menu('Gameplay/HandTap')
export class HandTap extends Component {
    @property({ type: [Node], tooltip: 'Các điểm chạm, theo thứ tự' })
    points: Node[] = [];

    @property({ min: 1, step: 1, tooltip: 'Số lần nhấp ở mỗi điểm trước khi sang điểm kế' })
    tapsPerPoint = 2;

    @property({ min: 0.05, tooltip: 'Thời gian một lần nhấp (giây)' })
    tapTime = 0.45;

    @property({ min: 0, tooltip: 'Thời gian di chuyển sang điểm kế (giây)' })
    moveTime = 0.5;

    @property({ type: SpriteFrame, tooltip: 'Ảnh tay lúc nhấc lên (hand_1)' })
    normalFrame: SpriteFrame | null = null;

    @property({ type: SpriteFrame, tooltip: 'Ảnh tay lúc ấn xuống (hand_2)' })
    pressFrame: SpriteFrame | null = null;

    @property({ tooltip: 'Tay lệch bao xa lúc nhấc lên, so với điểm chạm (đơn vị local của cha)' })
    liftOffset = new Vec3(35, -45, 0);

    @property({ tooltip: 'Tay co lại khi ấn xuống (tỉ lệ scale)' })
    pressScale = 0.88;

    @property({ type: Node, tooltip: 'Node vòng sóng (Graphics), vẽ dưới tay. Để trống = không có' })
    ripple: Node | null = null;

    @property({ tooltip: 'Bán kính vòng sóng lúc lớn nhất' })
    rippleRadius = 110;

    @property({ tooltip: 'Độ dày nét vòng sóng' })
    rippleWidth = 10;

    @property({ tooltip: 'Màu vòng sóng' })
    rippleColor = new Color(255, 255, 255, 255);

    private _baseScale = new Vec3(1, 1, 1);
    private _sprite: Sprite | null = null;
    private _rippleOp: UIOpacity | null = null;
    private _t = 0;
    private _a = new Vec3();
    private _b = new Vec3();

    protected onLoad(): void {
        this._baseScale.set(this.node.scale);
        this._sprite = this.getComponent(Sprite);
        const g = this.ripple?.getComponent(Graphics);
        if (!this.ripple || !g) return;
        this._rippleOp = this.ripple.getComponent(UIOpacity) || this.ripple.addComponent(UIOpacity);
        g.lineWidth = this.rippleWidth;
        g.strokeColor = this.rippleColor;
        g.circle(0, 0, this.rippleRadius);
        g.stroke();
    }

    protected onEnable(): void {
        this._t = 0;
        if (this.ripple) this.ripple.active = true;
        this.update(0);
    }

    protected onDisable(): void {
        if (this.ripple) this.ripple.active = false;
    }

    protected update(dt: number): void {
        const n = this.points.length;
        if (!n) return;
        this._t += dt;
        const move = n > 1 ? this.moveTime : 0;
        const stay = this.tapTime * this.tapsPerPoint;
        const seg = stay + move;
        const t = this._t % (seg * n);
        const i = Math.floor(t / seg) % n;
        const local = t - i * seg;
        this._pointPos(this.points[i], this._a);

        let down = 0;
        let wave = -1;
        if (local < stay) {
            // Một nhịp: ấn xuống (0 → 0.35), giữ (→ 0.55), nhấc lên (→ 1)
            const k = (local % this.tapTime) / this.tapTime;
            down = k < 0.35 ? k / 0.35 : k < 0.55 ? 1 : 1 - (k - 0.55) / 0.45;
            if (k >= 0.35) wave = (k - 0.35) / 0.65;
        } else {
            this._pointPos(this.points[(i + 1) % n], this._b);
            const k = (local - stay) / move;
            Vec3.lerp(this._a, this._a, this._b, k * k * (3 - 2 * k));
        }
        const up = 1 - down;
        const s = 1 - (1 - this.pressScale) * down;
        this.node.setPosition(this._a.x + this.liftOffset.x * up, this._a.y + this.liftOffset.y * up, 0);
        this.node.setScale(this._baseScale.x * s, this._baseScale.y * s, this._baseScale.z);
        const frame = down >= 0.8 ? this.pressFrame : this.normalFrame;
        if (this._sprite && frame && this._sprite.spriteFrame !== frame) this._sprite.spriteFrame = frame;

        const r = this.ripple;
        if (!r || !this._rippleOp) return;
        this._rippleOp.opacity = wave < 0 ? 0 : Math.round(255 * (1 - wave));
        if (wave < 0) return;
        r.setPosition(this._a);
        const rs = 0.3 + 0.7 * wave;
        r.setScale(rs, rs, 1);
    }

    private _pointPos(p: Node, out: Vec3): void {
        this.node.parent!.inverseTransformPoint(out, p.worldPosition);
        out.z = 0;
    }
}
