import { _decorator, Color, Component, Graphics, Node, Sprite, SpriteFrame, UIOpacity, Vec3 } from 'cc';
const { ccclass, property, menu } = _decorator;

/**
 * Tay hướng dẫn kéo / chạm: tay ấn xuống ở Point A, vòng sóng loang ra 1 lần, giữ tay kéo sang Point B (trùng A = chỉ chạm),
 * tới nơi thì ẩn tay, chờ Hide Time rồi lặp lại từ đầu.
 * Gắn lên node tay (Sprite, pivot ở đầu ngón tay). Kéo hai node điểm trên Scene để chỉnh đường đi.
 * Ripple: node có Graphics, đặt TRƯỚC node tay trong Hierarchy (vẽ dưới tay); component tự vẽ vòng tròn.
 * Tắt node tay thì vòng sóng và vật đang cầm (carried) tắt theo. Point A / B lấy vị trí mỗi frame nên có thể là vật đang chạy.
 */
@ccclass('HandHint')
@menu('Gameplay/HandHint')
export class HandHint extends Component {
    @property({ type: Node, tooltip: 'Điểm chạm và giữ (vòng sóng ở đây)' })
    pointA: Node | null = null;

    @property({ type: Node, tooltip: 'Điểm kéo tới, tới nơi thì tay ẩn' })
    pointB: Node | null = null;

    @property({ type: SpriteFrame, tooltip: 'Ảnh tay lúc nhấc lên (hand_1). Để trống = giữ ảnh đang gắn' })
    normalFrame: SpriteFrame | null = null;

    @property({ type: SpriteFrame, tooltip: 'Ảnh tay lúc ấn xuống, ngón gập (hand_2). Để trống = không đổi ảnh' })
    pressFrame: SpriteFrame | null = null;

    @property({ type: Node, tooltip: 'Node vòng sóng (có Graphics), vẽ dưới tay. Để trống = không có vòng sóng' })
    ripple: Node | null = null;

    @property({ tooltip: 'Thời gian tay đưa vào và ấn xuống ở Point A (giây)' })
    pressTime = 0.25;

    @property({ tooltip: 'Thời gian vòng sóng loang ra (1 lần), tay giữ yên ở Point A (giây)' })
    waveTime = 0.5;

    @property({ tooltip: 'Thời gian kéo tay từ Point A sang Point B (giây)' })
    dragTime = 0.8;

    @property({ tooltip: 'Thời gian tay ẩn ở Point B trước khi lặp lại (giây)' })
    hideTime = 0.3;

    @property({ tooltip: 'Tay lệch bao xa lúc chưa ấn, so với điểm chạm (đơn vị local của cha)' })
    liftOffset = new Vec3(40, -50, 0);

    @property({ tooltip: 'Tay co lại khi ấn xuống (tỉ lệ scale)' })
    pressScale = 0.88;

    @property({ tooltip: 'Bán kính vòng sóng lúc lớn nhất (đơn vị local của ripple)' })
    rippleRadius = 110;

    @property({ tooltip: 'Màu vòng sóng' })
    rippleColor = new Color(255, 255, 255, 255);

    @property({ tooltip: 'Độ dày nét vòng sóng' })
    rippleWidth = 10;

    /** Vật tay cầm theo khi kéo (thẻ mẫu của ConveyorHint), cùng cha với node tay. */
    carried: Node | null = null;
    /** Gọi đầu mỗi nhịp lặp lại, trước khi tay hiện (đổi Point A ở đây). */
    onLoop: (() => void) | null = null;

    private _baseScale = new Vec3();
    private _t = 0;
    private _sprite: Sprite | null = null;
    private _rippleOp: UIOpacity | null = null;
    private _a = new Vec3();
    private _b = new Vec3();
    private _pos = new Vec3();

    onLoad(): void {
        this._baseScale.set(this.node.scale);
        this._sprite = this.getComponent(Sprite);
        if (this.ripple) {
            this._rippleOp = this.ripple.getComponent(UIOpacity) || this.ripple.addComponent(UIOpacity);
            this._drawRipple();
        }
    }

    onEnable(): void {
        this._t = 0;
        if (this.ripple) this.ripple.active = true;
        this._place();
    }

    onDisable(): void {
        if (this.ripple) this.ripple.active = false;
        if (this.carried?.isValid) this.carried.active = false;
    }

    update(dt: number): void {
        this._t += dt;
        const period = this._period();
        if (this._t >= period) {
            this._t %= period;
            this.onLoop?.();
            if (!this.node.active) return;
        }
        this._place();
    }

    private _period(): number {
        return Math.max(0.05, this.pressTime + this.waveTime + this.dragTime + this.hideTime);
    }

    private _place(): void {
        if (!this.pointA || !this.pointB || !this.node.parent) return;
        const parent = this.node.parent;
        parent.inverseTransformPoint(this._a, this.pointA.worldPosition);
        parent.inverseTransformPoint(this._b, this.pointB.worldPosition);

        const p1 = this.pressTime, p2 = p1 + this.waveTime, p3 = p2 + this.dragTime;
        const t = this._t;

        // Ẩn ở Point B
        const visible = t < p3;
        if (this._sprite) this._sprite.enabled = visible;
        if (this.carried) this.carried.active = t >= p1 && visible;
        if (!visible) {
            this._setRipple(-1);
            return;
        }

        let down: number;
        if (t < p1) {
            // Đưa vào và ấn xuống tại A
            const k = t / Math.max(0.01, p1);
            down = k * k * (3 - 2 * k);
            const up = 1 - down;
            this._pos.set(this._a.x + this.liftOffset.x * up, this._a.y + this.liftOffset.y * up, this._a.z);
        } else if (t < p2) {
            // Giữ yên tại A, vòng sóng loang 1 lần
            down = 1;
            this._pos.set(this._a);
        } else {
            // Giữ tay kéo A → B (sineInOut)
            down = 1;
            const k = (t - p2) / Math.max(0.01, this.dragTime);
            Vec3.lerp(this._pos, this._a, this._b, 0.5 - 0.5 * Math.cos(k * Math.PI));
        }
        this.node.setPosition(this._pos);
        if (this.carried) this.carried.setPosition(this._pos);
        const s = 1 - (1 - this.pressScale) * down;
        this.node.setScale(this._baseScale.x * s, this._baseScale.y * s, this._baseScale.z);
        const frame = down >= 0.9 ? this.pressFrame : this.normalFrame;
        if (this._sprite && frame && this._sprite.spriteFrame !== frame) this._sprite.spriteFrame = frame;

        this._setRipple(t >= p1 && t < p2 ? (t - p1) / Math.max(0.01, this.waveTime) : -1);
    }

    /** k = tiến độ vòng sóng (0..1), -1 = ẩn. Vòng to dần từ 0.3 lên 1 bán kính và mờ dần, đứng ở Point A. */
    private _setRipple(k: number): void {
        const r = this.ripple;
        if (!r) return;
        if (k < 0) {
            if (this._rippleOp) this._rippleOp.opacity = 0;
            return;
        }
        r.setPosition(this._a);
        const s = 0.3 + 0.7 * k;
        r.setScale(s, s, 1);
        if (this._rippleOp) this._rippleOp.opacity = Math.round(255 * (1 - k));
    }

    private _drawRipple(): void {
        const g = this.ripple?.getComponent(Graphics) || this.ripple?.addComponent(Graphics);
        if (!g) return;
        g.clear();
        g.lineWidth = this.rippleWidth;
        g.strokeColor = this.rippleColor;
        g.circle(0, 0, this.rippleRadius);
        g.stroke();
    }
}
