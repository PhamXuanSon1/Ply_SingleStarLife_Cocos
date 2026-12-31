import { _decorator, Camera, Component, Node, Sprite, SpriteFrame, UITransform, Vec3 } from 'cc';
const { ccclass, property, menu } = _decorator;

/** Một tờ tiền đang rơi. x = vị trí ngang từ -1 (mép trái) tới 1 (mép phải). */
interface Bill {
    node: Node;
    x: number;
    y: number;
    speed: number;
    scale: number;
    phase: number;
    turn: number;
}

/**
 * Mưa tiền: khi node bật, tiền rơi từ trên xuống khắp màn hình, lắc ngang và lật như tờ giấy, rơi hết thì quay lại trên cùng.
 * Đặt thứ tự node để chọn vẽ trước / sau cái gì (FrenzyMode: nằm trong DiscoBack, sau đèn và quả cầu). Tắt node là dừng.
 */
@ccclass('MoneyRain')
@menu('Gameplay/MoneyRain')
export class MoneyRain extends Component {
    @property({ type: Camera, tooltip: 'Camera vẽ node này (UICam), để biết mép màn hình' })
    camera: Camera | null = null;

    @property({ type: [SpriteFrame], tooltip: 'Các hình tờ tiền, chọn ngẫu nhiên' })
    frames: SpriteFrame[] = [];

    @property({ min: 1, tooltip: 'Số tờ' })
    count = 70;

    @property({ tooltip: 'Kích thước tờ tiền = cả ô frame (đơn vị UI)' })
    size = 150;

    @property({ range: [0, 0.9, 0.05], tooltip: 'Tờ nhỏ nhất nhỏ hơn bao nhiêu phần. Tờ nhỏ rơi chậm hơn (ở xa)' })
    depth = 0.45;

    @property({ tooltip: 'Tốc độ rơi của tờ to nhất (đơn vị UI/giây)' })
    speed = 1150;

    @property({ tooltip: 'Biên độ lắc ngang (đơn vị UI)' })
    sway = 45;

    @property({ tooltip: 'Bề ngang tối đa của vùng rơi (màn hình ngang không rải quá thưa)' })
    maxWidth = 2000;

    private _bills: Bill[] = [];
    private _time = 0;
    private _center = new Vec3();

    onEnable(): void {
        if (!this.frames.length) return;
        while (this._bills.length < this.count) this._bills.push(this._create());
        this._time = 0;
        // Xếp sẵn phía trên màn hình, cách đều nhau: rơi vào dần, không ập xuống một lúc
        this._bills.forEach((b, i) => {
            this._randomize(b);
            b.y = 1 + 2 * i / this._bills.length;
        });
        this.update(0);
    }

    update(dt: number): void {
        const cam = this.camera;
        if (!cam) return;
        this._time += dt;
        const scale = this.node.worldScale;
        const halfH = cam.orthoHeight / scale.y + this.size;
        const halfW = Math.min(this.maxWidth / 2, cam.orthoHeight * cam.camera.aspect / scale.x);
        this.node.inverseTransformPoint(this._center, cam.node.worldPosition);
        for (const b of this._bills) {
            b.y -= b.speed * dt / halfH;
            if (b.y < -1) {
                this._randomize(b);
                b.y += 2;
            }
            const t = this._time * b.turn + b.phase;
            b.node.setPosition(this._center.x + b.x * halfW + Math.sin(t) * this.sway, this._center.y + b.y * halfH, 0);
            b.node.angle = b.phase * 57 + Math.sin(t * 0.7) * 50;
            b.node.setScale(b.scale, b.scale * (0.3 + 0.7 * Math.abs(Math.cos(t))), 1);
        }
    }

    private _randomize(b: Bill): void {
        const k = 1 - this.depth * Math.random();
        b.x = Math.random() * 2 - 1;
        b.speed = this.speed * k;
        b.scale = this.size * k / this.frames[0].originalSize.width;
        b.phase = Math.random() * Math.PI * 2;
        b.turn = 2.5 + Math.random() * 2.5;
    }

    private _create(): Bill {
        const node = new Node('Bill');
        node.layer = this.node.layer;
        node.addComponent(UITransform);
        const sprite = node.addComponent(Sprite);
        sprite.sizeMode = Sprite.SizeMode.RAW;
        sprite.trim = false;
        sprite.spriteFrame = this.frames[Math.floor(Math.random() * this.frames.length)];
        node.setParent(this.node);
        return { node, x: 0, y: 0, speed: 0, scale: 1, phase: 0, turn: 1 };
    }
}
