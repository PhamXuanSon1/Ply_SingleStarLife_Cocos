import { _decorator, Component, Node, Sprite, SpriteFrame, UITransform, view } from 'cc';
const { ccclass, property, menu } = _decorator;

interface Drop { node: Node; vy: number; sway: number; phase: number; spin: number; x: number; }

/** Mưa tiền khi thắng: tờ tiền rơi từ mép trên, đung đưa, ra khỏi mép dưới thì quay lại trên. Bật bằng play(). */
@ccclass('MoneyRain')
@menu('Gameplay/MoneyRain')
export class MoneyRain extends Component {
    @property({ type: [SpriteFrame], tooltip: 'Các hình tờ tiền' })
    frames: SpriteFrame[] = [];

    @property({ tooltip: 'Số tờ cùng lúc' })
    count = 36;

    @property({ tooltip: 'Tốc độ rơi chậm nhất (đơn vị UI/giây)' })
    speedMin = 700;

    @property({ tooltip: 'Tốc độ rơi nhanh nhất (đơn vị UI/giây)' })
    speedMax = 1300;

    @property({ tooltip: 'Cỡ tờ nhỏ nhất (tỉ lệ ảnh gốc)' })
    scaleMin = 0.4;

    @property({ tooltip: 'Cỡ tờ lớn nhất (tỉ lệ ảnh gốc)' })
    scaleMax = 0.8;

    private _drops: Drop[] = [];
    private _t = 0;

    play(): void {
        if (this._drops.length || !this.frames.length) return;
        const size = view.getVisibleSize();
        for (let i = 0; i < this.count; i++) {
            const node = new Node('Bill');
            node.layer = this.node.layer;
            node.addComponent(UITransform);
            const sprite = node.addComponent(Sprite);
            sprite.sizeMode = Sprite.SizeMode.RAW;
            sprite.trim = false;
            sprite.spriteFrame = this.frames[i % this.frames.length];
            node.setParent(this.node);
            const s = this.scaleMin + Math.random() * (this.scaleMax - this.scaleMin);
            node.setScale(s, s, 1);
            const d: Drop = { node, vy: 0, sway: 0, phase: 0, spin: 0, x: 0 };
            this._reset(d, size.width);
            node.setPosition(d.x, size.height / 2 + 100 + Math.random() * size.height, 0);
            this._drops.push(d);
        }
    }

    protected update(dt: number): void {
        if (!this._drops.length) return;
        this._t += dt;
        const size = view.getVisibleSize();
        for (const d of this._drops) {
            let y = d.node.position.y - d.vy * dt;
            if (y < -size.height / 2 - 150) {
                this._reset(d, size.width);
                y = size.height / 2 + 150;
            }
            d.node.setPosition(d.x + Math.sin(this._t * 2.5 + d.phase) * d.sway, y, 0);
            d.node.angle += d.spin * dt;
        }
    }

    private _reset(d: Drop, width: number): void {
        d.x = (Math.random() - 0.5) * width;
        d.vy = this.speedMin + Math.random() * (this.speedMax - this.speedMin);
        d.sway = 30 + Math.random() * 60;
        d.phase = Math.random() * Math.PI * 2;
        d.spin = (Math.random() * 2 - 1) * 240;
    }
}
