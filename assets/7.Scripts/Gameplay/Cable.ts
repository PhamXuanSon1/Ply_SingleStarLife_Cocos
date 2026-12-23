import { _decorator, Color, Component, Graphics, Node, sp, UITransform, v2, v3, Vec2, Vec3 } from 'cc';
const { ccclass, property, requireComponent, menu } = _decorator;

const _tmp = v3();

/**
 * Dây nối từ một bone Spine (mic) tới một điểm cố định (chân loa), vẽ bằng Graphics.
 * Tái tạo RopeGenerator (mode procedural) của game gốc: cubic bezier, rời điểm neo theo hướng
 * Anchor Offset, buông xuống từ đầu mic theo trọng lực, chùng thêm khi dây dài hơn khoảng cách
 * hai đầu, control point bám theo có độ trễ (damping).
 *
 * Có Jack Points: điểm đầu tiên đang hiện (vd. chân mic đứng) thay cho bone mic trên tay, dây nối từ đó tới loa.
 *
 * Node này đặt sau nhân vật trong Hierarchy để dây vẽ đè lên người.
 */
@ccclass('Cable')
@requireComponent(Graphics)
@menu('Gameplay/Cable')
export class Cable extends Component {
    @property({ type: sp.Skeleton, tooltip: 'Skeleton cầm mic' })
    skeleton: sp.Skeleton | null = null;

    @property({ tooltip: 'Tên bone đầu dây trong Spine' })
    micBoneName = 'mic';

    @property({ tooltip: 'Lệch thêm so với bone, theo toạ độ skeleton' })
    micLocalOffset: Vec2 = v2(0, 0);

    @property({ type: [Node], tooltip: 'Điểm cắm dây thay cho bone mic (vd. chân mic đứng). Node đầu tiên đang hiện được dùng; không có node nào hiện thì dùng bone mic' })
    jackPoints: Node[] = [];

    @property({ type: Node, tooltip: 'Điểm neo cố định ở loa (node rỗng)' })
    anchor: Node | null = null;

    @property({ tooltip: 'Hướng dây rời điểm neo (chỉ lấy hướng)' })
    anchorOffset: Vec2 = v2(-1, 0.2);

    @property({ tooltip: 'Độ dài dây (đơn vị node Cable). Dài hơn khoảng cách 2 đầu thì võng thêm' })
    ropeLength = 600;

    @property({ tooltip: 'Độ cong cơ bản, tỉ lệ theo khoảng cách 2 đầu' })
    bend = 0.35;

    @property({ min: 2, step: 1, tooltip: 'Số đoạn để vẽ đường cong' })
    segments = 40;

    @property({ tooltip: 'Độ dày nét' })
    width = 12;

    @property
    color: Color = new Color(0, 0, 0, 255);

    @property({ min: 0, tooltip: 'Thời gian trễ của dây khi đầu mic di chuyển (giây). 0 = bám ngay' })
    smoothTime = 0.12;

    private _g: Graphics | null = null;
    private _p0 = v3();
    private _p1 = v3();
    private _p2 = v3();
    private _p3 = v3();
    private _c1 = v3();
    private _c2 = v3();
    private _hasCtrl = false;

    protected onLoad(): void {
        this._g = this.getComponent(Graphics);
    }

    protected onEnable(): void {
        this._hasCtrl = false;
    }

    protected lateUpdate(dt: number): void {
        if (!this._readEnds()) {
            this._g.clear();
            return;
        }
        this._updateControls(dt);
        this._draw();
    }

    /** Đọc 2 đầu dây vào _p0 (neo) và _p3 (mic), theo toạ độ local của node này. */
    private _readEnds(): boolean {
        if (!this.anchor) return false;
        const self = this.node.getComponent(UITransform);
        const jack = this.jackPoints.find(n => n && n.activeInHierarchy);
        if (jack) {
            self.convertToNodeSpaceAR(jack.worldPosition, this._p3);
        } else {
            if (!this.skeleton) return false;
            // Tra mỗi frame: skeleton runtime bị tạo lại khi đổi skin/data, bone cũ sẽ mất hiệu lực.
            const bone = this.skeleton.findBone(this.micBoneName);
            if (!bone) return false;
            _tmp.set(bone.worldX + this.micLocalOffset.x, bone.worldY + this.micLocalOffset.y, 0);
            this.skeleton.node.getComponent(UITransform).convertToWorldSpaceAR(_tmp, _tmp);
            self.convertToNodeSpaceAR(_tmp, this._p3);
        }
        self.convertToNodeSpaceAR(this.anchor.worldPosition, this._p0);
        return true;
    }

    private _updateControls(dt: number): void {
        const p0 = this._p0, p3 = this._p3;
        const dist = Vec3.distance(p0, p3);
        const reach = dist * this.bend + Math.max(0, this.ropeLength - dist) * 0.5;

        // P1: rời neo theo hướng anchorOffset. P2: buông thẳng xuống dưới đầu mic.
        const dir = v2(this.anchorOffset).normalize();
        this._c1.set(p0.x + dir.x * reach, p0.y + dir.y * reach, 0);
        this._c2.set(p3.x, p3.y - reach, 0);

        if (!this._hasCtrl || this.smoothTime <= 0) {
            this._p1.set(this._c1);
            this._p2.set(this._c2);
            this._hasCtrl = true;
            return;
        }
        const k = 1 - Math.exp(-dt / this.smoothTime);
        Vec3.lerp(this._p1, this._p1, this._c1, k);
        Vec3.lerp(this._p2, this._p2, this._c2, k);
    }

    private _draw(): void {
        const g = this._g;
        const p0 = this._p0, p1 = this._p1, p2 = this._p2, p3 = this._p3;
        g.clear();
        g.lineWidth = this.width;
        g.strokeColor = this.color;
        g.lineCap = Graphics.LineCap.ROUND;
        g.lineJoin = Graphics.LineJoin.ROUND;
        g.moveTo(p0.x, p0.y);
        const n = Math.max(2, Math.floor(this.segments));
        for (let i = 1; i <= n; i++) {
            const t = i / n, u = 1 - t;
            const a = u * u * u, b = 3 * u * u * t, c = 3 * u * t * t, d = t * t * t;
            g.lineTo(
                a * p0.x + b * p1.x + c * p2.x + d * p3.x,
                a * p0.y + b * p1.y + c * p2.y + d * p3.y,
            );
        }
        g.stroke();
    }
}
