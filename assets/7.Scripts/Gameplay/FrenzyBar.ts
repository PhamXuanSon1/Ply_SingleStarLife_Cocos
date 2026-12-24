import { _decorator, Component, Label, Node, Sprite, SpriteFrame, Tween, tween, UITransform, v3, Vec3 } from 'cc';
const { ccclass, property, menu } = _decorator;

/** Thanh Frenzy: FrenzyGame đặt value (0..1) và burning mỗi frame; thanh chạy mượt tới value, icon nảy khi bump(). */
@ccclass('FrenzyBar')
@menu('Gameplay/FrenzyBar')
export class FrenzyBar extends Component {
    @property({ type: UITransform, tooltip: 'Phần đầy (Sprite sliced, anchor trái), đổi chiều rộng' })
    fill: UITransform | null = null;

    @property({ tooltip: 'Chiều rộng khi đầy' })
    fullWidth = 700;

    @property({ tooltip: 'Chiều rộng nhỏ nhất còn vẽ được 2 đầu bo tròn. Ít hơn thì ẩn' })
    minWidth = 74;

    @property({ type: SpriteFrame, tooltip: 'Hình phần đầy khi đang Frenzy. Để trống = giữ nguyên' })
    burningFrame: SpriteFrame | null = null;

    @property({ type: Node, tooltip: 'Icon ở đầu thanh, nảy mỗi lần chạm' })
    icon: Node | null = null;

    @property({ type: Label, tooltip: 'Chữ trên thanh' })
    label: Label | null = null;

    @property({ tooltip: 'Chữ lúc đang tích' })
    chargingText = 'FRENZY';

    @property({ tooltip: 'Chữ lúc đang Frenzy' })
    burningText = 'FRENZY!!!';

    @property({ min: 0, tooltip: 'Độ trễ thanh đuổi theo giá trị thật (giây)' })
    smoothTime = 0.08;

    value = 0;

    private _shown = 0;
    private _burning = false;
    private _iconBase = new Vec3(1, 1, 1);
    private _normalFrame: SpriteFrame | null = null;

    protected onLoad(): void {
        if (this.icon) this._iconBase.set(this.icon.scale);
        this._normalFrame = this.fill?.getComponent(Sprite)?.spriteFrame || null;
        if (this.label) this.label.string = this.chargingText;
        this._draw();
    }

    set burning(on: boolean) {
        if (on === this._burning) return;
        this._burning = on;
        if (this.label) this.label.string = on ? this.burningText : this.chargingText;
        const sp = this.fill?.getComponent(Sprite);
        const frame = on ? this.burningFrame : this._normalFrame;
        if (sp && frame) sp.spriteFrame = frame;
    }

    /** Icon nảy, chạm càng nhanh nảy càng mạnh. */
    bump(speed: number): void {
        const n = this.icon;
        if (!n) return;
        const b = this._iconBase;
        const k = 1.12 + 0.2 * speed;
        Tween.stopAllByTarget(n);
        n.setScale(b.x * k, b.y * k, b.z);
        tween(n).to(0.18, { scale: v3(b.x, b.y, b.z) }, { easing: 'quadOut' }).start();
    }

    protected update(dt: number): void {
        const k = this.smoothTime > 0 ? 1 - Math.exp(-dt / this.smoothTime) : 1;
        this._shown += (this.value - this._shown) * k;
        this._draw();
    }

    private _draw(): void {
        if (!this.fill) return;
        const show = this._shown > 0.005;
        this.fill.node.active = show;
        if (show) this.fill.width = this.minWidth + (this.fullWidth - this.minWidth) * Math.min(1, this._shown);
    }
}
