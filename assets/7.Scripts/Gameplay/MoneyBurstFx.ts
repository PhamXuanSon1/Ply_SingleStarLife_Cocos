import { _decorator, Camera, Component, EventTouch, Node, Sprite, SpriteFrame, UIOpacity, UITransform, v3, Vec3 } from 'cc';
import { pc } from '../Manager/PointerController';
const { ccclass, property, menu } = _decorator;

/** Một tờ tiền đang bay. */
interface Bill {
    node: Node;
    opacity: UIOpacity;
    vx: number;
    vy: number;
    age: number;
    life: number;
    spin: number;
}

/**
 * Giữ chạm màn hình → tiền giấy phụt lên tại điểm chạm, toả hình nón rồi rơi chậm (port CashFx của Star Life).
 * Thông số mặc định lấy từ ParticleSystem "Idle_Click/CashFx" của game gốc, đơn vị Unity (world unit, giây).
 * Đặt node này dưới UI/Canvas3D/Scene, sau Gameplay để tiền vẽ đè lên nhân vật.
 */
@ccclass('MoneyBurstFx')
@menu('Gameplay/MoneyBurstFx')
export class MoneyBurstFx extends Component {
    @property({ type: Camera, tooltip: 'Camera vẽ node này (UICam). Dùng để đổi điểm chạm sang toạ độ và quy đổi đơn vị Unity' })
    camera: Camera | null = null;

    @property({ type: UITransform, tooltip: 'Vùng nhận chạm (HUD = phần nền rõ). Chạm ngoài vùng này (vùng mờ hai bên) không phụt tiền. Để trống = cả màn hình' })
    touchArea: UITransform | null = null;

    @property({ type: [SpriteFrame], tooltip: 'Các frame tờ tiền, mỗi tờ chọn ngẫu nhiên 1 frame (texture sheet 2x2 của game gốc)' })
    frames: SpriteFrame[] = [];

    @property({ tooltip: 'Orthographic size camera của game gốc (Unity). 1 unit Unity = camera.orthoHeight / giá trị này' })
    unityOrthoSize = 9.5;

    @property({ tooltip: 'Số tờ mỗi giây khi đang giữ chạm (emission rate)' })
    rate = 32;

    @property({ tooltip: 'Số tờ phụt ngay lúc vừa chạm (game gốc: 0)' })
    burstOnTouch = 0;

    @property({ tooltip: 'Thời gian sống ngắn nhất (s)' })
    lifeMin = 1;

    @property({ tooltip: 'Thời gian sống dài nhất (s)' })
    lifeMax = 1.2;

    @property({ tooltip: 'Tốc độ phụt nhỏ nhất (unit Unity/s)' })
    speedMin = 13;

    @property({ tooltip: 'Tốc độ phụt lớn nhất (unit Unity/s)' })
    speedMax = 17;

    @property({ tooltip: 'Nửa góc nón phụt lên (độ)' })
    coneAngle = 33;

    @property({ tooltip: 'Kích thước tờ tiền = cả ô frame (unit Unity)' })
    size = 1.05;

    @property({ tooltip: 'Trọng lực (unit Unity/s²) = gravity modifier 0.9 × 9.81' })
    gravity = 8.83;

    @property({ tooltip: 'Limit Velocity dampen của game gốc (giảm tốc mỗi frame, quy về 60 fps)' })
    dampen = 0.07;

    @property({ tooltip: 'Tốc độ xoay lớn nhất (độ/s), mỗi tờ lấy ngẫu nhiên trong [-giá trị, giá trị]' })
    spinMax = 480;

    @property({ tooltip: 'Từ phần trăm tuổi này tờ tiền bắt đầu mờ dần (0–1)' })
    fadeStart = 0.88;

    @property({ tooltip: 'Từ phần trăm tuổi này tờ tiền bắt đầu thu nhỏ về 0 (0–1)' })
    shrinkStart = 0.91;

    private _holding = false;
    /** Chạm bắt đầu trong touchArea và chưa thả tay. */
    private _pressed = false;
    private _emitPos = new Vec3();
    private _acc = 0;
    private _live: Bill[] = [];
    private _free: Bill[] = [];
    private _tmp = new Vec3();

    /** Gọi mỗi lần chạm xuống trong touchArea (Economy cộng tiền mỗi lần chạm). */
    onPress: (() => void) | null = null;

    /** Đang giữ chạm (đang phụt tiền). */
    get isHolding(): boolean {
        return this._holding;
    }

    /** Nhân số tờ mỗi giây (FrenzyMode đặt). */
    rateScale = 1;

    /** Nhân tốc độ phụt (FrenzyMode đặt): tiền bay cao và toả rộng hơn, không dồn trước mặt nhân vật. */
    speedScale = 1;

    private _locked = false;
    /** Khoá chạm màn hình (ví dụ lúc hướng dẫn bấm nút): không phụt tiền, đang giữ thì dừng ngay. Tờ đang bay vẫn bay tiếp. */
    get inputLocked(): boolean { return this._locked; }
    set inputLocked(v: boolean) {
        this._locked = v;
        if (v) this.onTouchEnd();
    }

    protected start(): void {
        pc.bindingStart = (e?: EventTouch) => this.onTouchStart(e);
        pc.bindingMove = (e?: EventTouch) => this.onTouchMove(e);
        pc.bindingEnd = () => this.onTouchEnd();
    }

    onTouchStart(e?: EventTouch): void {
        if (this._locked || !e || !this._inTouchArea(e) || !this._toLocal(e, this._emitPos)) return;
        this._pressed = true;
        this._holding = true;
        this._acc = 0;
        for (let i = 0; i < this.burstOnTouch; i++) this._emit();
        this.onPress?.();
    }

    /** Kéo ra ngoài touchArea thì ngừng phụt, kéo vào lại (chưa thả tay) thì phụt tiếp. */
    onTouchMove(e?: EventTouch): void {
        if (!this._pressed || !e) return;
        const inside = this._inTouchArea(e);
        if (inside && !this._holding) this._acc = 0;
        this._holding = inside;
        if (inside) this._toLocal(e, this._emitPos);
    }

    onTouchEnd(): void {
        this._pressed = false;
        this._holding = false;
    }

    protected update(dt: number): void {
        if (this._holding && this.rate > 0) {
            this._acc += dt * this.rate * this.rateScale;
            while (this._acc >= 1) {
                this._acc -= 1;
                this._emit();
            }
        }
        if (this._live.length === 0) return;

        const unit = this._unit();
        const damp = Math.pow(1 - this.dampen, dt * 60);
        const baseScale = this._baseScale(unit);
        for (let i = this._live.length - 1; i >= 0; i--) {
            const b = this._live[i];
            b.age += dt;
            const t = b.age / b.life;
            if (t >= 1) {
                b.node.active = false;
                this._live.splice(i, 1);
                this._free.push(b);
                continue;
            }
            b.vy -= this.gravity * dt;
            b.vx *= damp;
            b.vy *= damp;
            const p = b.node.position;
            b.node.setPosition(p.x + b.vx * unit * dt, p.y + b.vy * unit * dt, 0);
            b.node.angle += b.spin * dt;
            const s = t < this.shrinkStart ? 1 : (1 - t) / (1 - this.shrinkStart);
            b.node.setScale(baseScale * s, baseScale * s, 1);
            b.opacity.opacity = t < this.fadeStart ? 255 : 255 * (1 - t) / (1 - this.fadeStart);
        }
    }

    private _emit(): void {
        if (this.frames.length === 0) return;
        const b = this._free.pop() || this._create();
        const frame = this.frames[Math.floor(Math.random() * this.frames.length)];
        b.node.getComponent(Sprite)!.spriteFrame = frame;

        // Nón 3D hướng lên, chiếu xuống mặt phẳng màn hình (camera ortho nhìn theo trục z).
        const theta = Math.random() * this.coneAngle * Math.PI / 180;
        const phi = Math.random() * Math.PI * 2;
        const speed = (this.speedMin + Math.random() * (this.speedMax - this.speedMin)) * this.speedScale;
        b.vx = speed * Math.sin(theta) * Math.cos(phi);
        b.vy = speed * Math.cos(theta);
        b.age = 0;
        b.life = this.lifeMin + Math.random() * (this.lifeMax - this.lifeMin);
        b.spin = (Math.random() * 2 - 1) * this.spinMax;

        const s = this._baseScale(this._unit());
        b.node.setPosition(this._emitPos);
        b.node.angle = Math.random() * 360;
        b.node.setScale(s, s, 1);
        b.opacity.opacity = 255;
        b.node.active = true;
        b.node.setSiblingIndex(this.node.children.length - 1);
        this._live.push(b);
    }

    private _create(): Bill {
        const node = new Node('Bill');
        node.layer = this.node.layer;
        node.addComponent(UITransform);
        const sprite = node.addComponent(Sprite);
        sprite.sizeMode = Sprite.SizeMode.RAW;
        sprite.trim = false;
        const opacity = node.addComponent(UIOpacity);
        node.setParent(this.node);
        return { node, opacity, vx: 0, vy: 0, age: 0, life: 1, spin: 0 };
    }

    /** Số đơn vị Cocos ứng với 1 unit Unity. */
    private _unit(): number {
        const cam = this.camera;
        const h = cam ? cam.orthoHeight : 1175;
        return h / this.unityOrthoSize;
    }

    /** Scale để ô frame (kích thước gốc của SpriteFrame) bằng `size` unit Unity. */
    private _baseScale(unit: number): number {
        const f = this.frames[0];
        const w = f ? f.originalSize.width : 256;
        return this.size * unit / w;
    }

    /** Điểm chạm nằm trong touchArea (không gán touchArea = luôn đúng). */
    private _inTouchArea(e: EventTouch): boolean {
        const area = this.touchArea;
        const cam = this.camera;
        if (!area || !cam || !area.node.activeInHierarchy) return true;
        const loc = e.getLocation();
        cam.screenToWorld(v3(loc.x, loc.y, 0), this._tmp);
        const p = area.convertToNodeSpaceAR(this._tmp, this._tmp);
        const x0 = -area.width * area.anchorX;
        const y0 = -area.height * area.anchorY;
        return p.x >= x0 && p.x <= x0 + area.width && p.y >= y0 && p.y <= y0 + area.height;
    }

    /** Điểm chạm → toạ độ local của node này. */
    private _toLocal(e: EventTouch, out: Vec3): boolean {
        const cam = this.camera;
        if (!cam) return false;
        const loc = e.getLocation();
        cam.screenToWorld(v3(loc.x, loc.y, 0), this._tmp);
        this.node.getComponent(UITransform)!.convertToNodeSpaceAR(this._tmp, out);
        out.z = 0;
        return true;
    }
}
