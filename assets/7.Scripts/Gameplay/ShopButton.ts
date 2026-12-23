import { _decorator, Button, Component, Label, Node, Sprite, SpriteFrame, Tween, tween, UIOpacity, v3, Vec3 } from 'cc';
import { formatShort } from './Economy';
import { UpgradeLevel } from './UpgradeLevel';
const { ccclass, property, menu } = _decorator;

/** Một lần nâng của nút: giá, icon hiện trên nút trước khi mua, và những gì lên level khi mua. */
@ccclass('ShopTier')
export class ShopTier {
    @property({ tooltip: 'Giá' })
    price = 0;

    @property({ type: SpriteFrame, tooltip: 'Icon món sẽ mua' })
    icon: SpriteFrame | null = null;

    @property({ type: [UpgradeLevel], tooltip: 'Nâng 1 level mỗi thứ trong danh sách khi mua' })
    targets: UpgradeLevel[] = [];
}

/**
 * Một nút nâng cấp ở đáy màn hình. Mỗi lần mua áp tier hiện tại rồi nút đổi sang món kế tiếp, giá cao hơn.
 * Hết tier thì nút hiện món "teaser" (Teaser Price / Teaser Icon): bấm vào là mở store (UpgradeShop xử lý).
 * Đủ tiền: nền xanh + hào quang; chưa đủ: nền xám + ổ khoá. UpgradeShop đặt trạng thái đủ tiền mỗi frame.
 */
@ccclass('ShopButton')
@menu('Gameplay/ShopButton')
export class ShopButton extends Component {
    @property({ type: [ShopTier], tooltip: 'Các lần nâng, theo thứ tự' })
    tiers: ShopTier[] = [];

    @property({ tooltip: 'Giá món teaser hiện sau tier cuối (bấm = store)' })
    teaserPrice = 0;

    @property({ type: SpriteFrame, tooltip: 'Icon món teaser' })
    teaserIcon: SpriteFrame | null = null;

    @property({ type: Sprite, tooltip: 'Nền nút' })
    background: Sprite | null = null;

    @property({ type: SpriteFrame, tooltip: 'Nền khi đủ tiền (btn_green)' })
    readyFrame: SpriteFrame | null = null;

    @property({ type: SpriteFrame, tooltip: 'Nền khi chưa đủ tiền (btn_gray)' })
    lockedFrame: SpriteFrame | null = null;

    @property({ type: Sprite, tooltip: 'Icon món' })
    icon: Sprite | null = null;

    @property({ type: Label, tooltip: 'Chữ giá' })
    priceLabel: Label | null = null;

    @property({ tooltip: 'Chữ đứng trước giá' })
    pricePrefix = '$';

    @property({ type: Node, tooltip: 'Ổ khoá, hiện khi chưa đủ tiền' })
    lockNode: Node | null = null;

    @property({ type: Node, tooltip: 'Hào quang sau nút, hiện khi đủ tiền' })
    glowNode: Node | null = null;

    @property({ tooltip: 'Tốc độ xoay hào quang (độ/giây)' })
    glowSpin = 40;

    private _tier = 0;
    private _ready: boolean | null = null;
    private _iconScale = new Vec3(1, 1, 1);
    private _baseScale = new Vec3(1, 1, 1);
    private _button: Button | null = null;

    /** Số tier đã mua. */
    get tier(): number { return this._tier; }
    /** Đã mua hết tier, đang hiện món teaser. */
    get isTeaser(): boolean { return this._tier >= this.tiers.length; }
    get price(): number { return this.isTeaser ? this.teaserPrice : this.tiers[this._tier].price; }
    get ready(): boolean { return !!this._ready; }
    get button(): Button | null { return this._button; }

    onLoad(): void {
        this._button = this.getComponent(Button);
        this._baseScale.set(this.node.scale);
        if (this.icon) this._iconScale.set(this.icon.node.scale);
        this._showTier();
        this.setReady(false);
    }

    update(dt: number): void {
        const g = this.glowNode;
        if (g && g.active) g.angle += this.glowSpin * dt;
    }

    setReady(ready: boolean): void {
        if (ready === this._ready) return;
        this._ready = ready;
        const f = ready ? this.readyFrame : this.lockedFrame;
        if (this.background && f) this.background.spriteFrame = f;
        if (this.lockNode) this.lockNode.active = !ready;
        if (this.glowNode) {
            this.glowNode.active = ready;
            const op = this.glowNode.getComponent(UIOpacity) || this.glowNode.addComponent(UIOpacity);
            Tween.stopAllByTarget(op);
            if (ready) {
                op.opacity = 0;
                tween(op).to(0.25, { opacity: 255 }).start();
            }
        }
        if (ready) this._bounce(1.08);
    }

    /** Mua tier hiện tại: nâng các target, nút đổi sang món kế tiếp. */
    apply(): boolean {
        if (this.isTeaser) return false;
        this.tiers[this._tier].targets.forEach(t => t && t.levelUp());
        this._tier++;
        this._showTier();
        this._ready = null;
        this._bounce(1.15);
        const ic = this.icon?.node;
        if (ic) {
            Tween.stopAllByTarget(ic);
            ic.setScale(0, 0, 1);
            tween(ic).to(0.35, { scale: this._iconScale }, { easing: 'backOut' }).start();
        }
        return true;
    }

    /** Lắc khi bấm mà chưa đủ tiền. */
    shake(): void {
        const n = this.node;
        Tween.stopAllByTarget(n);
        n.setScale(this._baseScale);
        n.angle = 0;
        tween(n).to(0.05, { angle: 8 }).to(0.08, { angle: -8 }).to(0.08, { angle: 5 }).to(0.05, { angle: 0 }).start();
    }

    private _bounce(k: number): void {
        const n = this.node;
        const b = this._baseScale;
        Tween.stopAllByTarget(n);
        n.angle = 0;
        n.setScale(b);
        tween(n)
            .to(0.1, { scale: v3(b.x * k, b.y * k, b.z) }, { easing: 'quadOut' })
            .to(0.2, { scale: b }, { easing: 'backOut' })
            .start();
    }

    private _showTier(): void {
        const frame = this.isTeaser ? this.teaserIcon : this.tiers[this._tier].icon;
        if (this.icon && frame) this.icon.spriteFrame = frame;
        if (this.priceLabel) this.priceLabel.string = this.pricePrefix + formatShort(this.price);
    }
}
