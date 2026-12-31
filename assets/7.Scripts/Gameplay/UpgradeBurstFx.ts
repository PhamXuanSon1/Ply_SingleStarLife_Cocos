import { _decorator, CCInteger, Color, Component, Node, Sprite, SpriteFrame, Tween, tween, UIOpacity, UITransform, v3, Vec3 } from 'cc';
const { ccclass, property, menu } = _decorator;

/** Loé sáng khi nâng cấp: quầng sáng nháy, vòng sáng loang ra, sao bắn toả tròn. Đặt node sau Gameplay để vẽ đè lên đồ vật. */
@ccclass('UpgradeBurstFx')
@menu('Gameplay/UpgradeBurstFx')
export class UpgradeBurstFx extends Component {
    @property({ type: SpriteFrame, tooltip: 'Quầng sáng (glow)' })
    glowFrame: SpriteFrame | null = null;

    @property({ type: SpriteFrame, tooltip: 'Vòng sáng (Ring2_1)' })
    ringFrame: SpriteFrame | null = null;

    @property({ type: SpriteFrame, tooltip: 'Ngôi sao (star4)' })
    starFrame: SpriteFrame | null = null;

    @property({ type: CCInteger, tooltip: 'Số ngôi sao' })
    starCount = 12;

    @property({ tooltip: 'Bán kính vòng sáng lúc lớn nhất, cũng là tầm bắn của sao (đơn vị UI)' })
    radius = 420;

    @property({ tooltip: 'Cỡ ngôi sao (đơn vị UI)' })
    starSize = 90;

    @property({ min: 0.1, tooltip: 'Thời gian (giây)' })
    duration = 0.75;

    @property({ tooltip: 'Màu quầng sáng và vòng sáng' })
    color = new Color(255, 225, 90, 255);

    private _free: Node[] = [];

    play(world: Readonly<Vec3>): void {
        const c = this.getComponent(UITransform)!.convertToNodeSpaceAR(v3(world.x, world.y, world.z));
        const d = this.duration, r = this.radius;
        this._spawn(this.glowFrame, this.color, c, r * 2.4, 0.5, 1.1, c, d * 0.8);
        this._spawn(this.ringFrame, this.color, c, r * 2, 0.15, 1, c, d);
        for (let i = 0; i < this.starCount; i++) {
            const a = (i + Math.random() * 0.6) / this.starCount * Math.PI * 2;
            const far = r * (0.65 + Math.random() * 0.5);
            const to = v3(c.x + Math.cos(a) * far, c.y + Math.sin(a) * far, 0);
            this._spawn(this.starFrame, i % 2 ? Color.WHITE : this.color, c, this.starSize * (0.7 + Math.random() * 0.7), 1.2, 0.3, to, d * (0.8 + Math.random() * 0.5));
        }
    }

    private _spawn(frame: SpriteFrame | null, color: Readonly<Color>, from: Vec3, size: number, s0: number, s1: number, to: Vec3, time: number): void {
        if (!frame) return;
        const n = this._free.pop() || this._create();
        const sp = n.getComponent(Sprite)!;
        sp.spriteFrame = frame;
        sp.color = color as Color;
        n.getComponent(UITransform)!.setContentSize(size, size);
        n.setPosition(from);
        n.setScale(s0, s0, 1);
        n.active = true;
        const op = n.getComponent(UIOpacity)!;
        op.opacity = 255;
        Tween.stopAllByTarget(n);
        Tween.stopAllByTarget(op);
        tween(n).to(time, { position: to, scale: v3(s1, s1, 1) }, { easing: 'quadOut' }).start();
        tween(op).delay(time * 0.35).to(time * 0.65, { opacity: 0 }).call(() => { n.active = false; this._free.push(n); }).start();
    }

    private _create(): Node {
        const n = new Node('Fx');
        n.layer = this.node.layer;
        n.addComponent(UITransform);
        n.addComponent(Sprite).sizeMode = Sprite.SizeMode.CUSTOM;
        n.addComponent(UIOpacity);
        n.setParent(this.node);
        return n;
    }
}
