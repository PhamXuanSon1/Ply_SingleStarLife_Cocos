import { _decorator, Color, Component, Label, Node, Sprite, Tween, tween, UITransform, v3, Vec3 } from 'cc';
import { ConveyorItem } from './ConveyorItem';
import { formatShort } from './Economy';
const { ccclass, property, menu } = _decorator;

/**
 * Một thẻ trên băng chuyền (prefab ConveyorCard). ConveyorBelt / ConveyorDrag đặt vị trí node gốc;
 * nảy, lắc, nhấp nhô chạy trên node Body để không đụng vào vị trí đó.
 * Đồ xịn đủ tiền: có màu, hào quang xoay + nhấp nhô. Đồ cũ / rác: có màu, đứng im, không hào quang. Chưa lấy được: cả thẻ lẫn hình thành trắng đen.
 */
@ccclass('ConveyorCard')
@menu('Gameplay/ConveyorCard')
export class ConveyorCard extends Component {
    @property({ type: Node, tooltip: 'Phần nhìn thấy của thẻ (nền + hình), con của node gốc' })
    body: Node | null = null;

    @property({ type: Sprite, tooltip: 'Nền thẻ' })
    background: Sprite | null = null;

    @property({ type: UITransform, tooltip: 'Khung chứa hình: hình co vừa khít khung này, giữ tỉ lệ' })
    iconBox: UITransform | null = null;

    @property({ type: Sprite, tooltip: 'Hình món (con của Icon Box)' })
    icon: Sprite | null = null;

    @property({ type: Sprite, tooltip: 'Hào quang sau thẻ, chỉ hiện với đồ xịn' })
    glow: Sprite | null = null;

    @property({ type: Label, tooltip: 'Chữ giá' })
    priceLabel: Label | null = null;

    @property({ tooltip: 'Chữ đứng trước giá' })
    pricePrefix = '$';

    @property({ tooltip: 'Tốc độ xoay hào quang (độ/giây)' })
    glowSpin = 40;

    @property({ tooltip: 'Biên độ nhấp nhô của đồ xịn (đơn vị UI)' })
    bobHeight = 7;

    @property({ tooltip: 'Số nhịp nhấp nhô mỗi giây' })
    bobSpeed = 1.1;

    @property({ range: [0, 1, 0.01], slide: true, tooltip: 'Độ sáng của thẻ trắng đen (chưa lấy được)' })
    lockedBrightness = 0.8;

    private _item: ConveyorItem | null = null;
    private _junk = false;
    private _locked = false;
    private _t = 0;
    private _tint = new Color();

    get item(): ConveyorItem | null { return this._item; }
    get isJunk(): boolean { return this._junk; }

    update(dt: number): void {
        if (!this._item || this._junk || this._locked) return;
        this._t += dt;
        if (this.glow) this.glow.node.angle += this.glowSpin * dt;
        if (this.body) this.body.setPosition(0, Math.abs(Math.sin(this._t * Math.PI * this.bobSpeed)) * this.bobHeight, 0);
    }

    /** Đổi món trên thẻ; null = thẻ trống (ẩn). */
    setItem(item: ConveyorItem | null, junk: boolean): void {
        this._item = item;
        this._junk = junk;
        this._locked = false; // món mới: UpgradeFlow khoá lại nếu chưa đủ tiền
        this.node.active = !!item;
        if (!item) return;
        if (this.background && item.frame) this.background.spriteFrame = item.frame;
        this._fitIcon(item);
        if (this.priceLabel) this.priceLabel.string = this.pricePrefix + formatShort(item.price);
        if (this.body) {
            Tween.stopAllByTarget(this.body);
            this.body.setPosition(0, 0, 0);
            this.body.setScale(1, 1, 1);
            this.body.angle = 0;
        }
        this._refresh();
    }

    /** Đổi món ngay trên băng chuyền: thẻ thu lại, đổi hình, nảy ra. */
    swapItem(item: ConveyorItem | null, junk: boolean): void {
        this.setItem(item, junk);
        if (!item || !this.body) return;
        this.body.setScale(0, 0, 1);
        tween(this.body).to(0.35, { scale: Vec3.ONE }, { easing: 'backOut' }).start();
    }

    /** Khoá: thẻ và hình trắng đen, không hào quang. Đồ xịn vừa mở khoá (đủ tiền) thì có màu lại và nảy lên. */
    setLocked(locked: boolean): void {
        if (locked === this._locked) return;
        this._locked = locked;
        this._refresh();
        if (locked) this.body?.setPosition(0, 0, 0);
        else if (this._item && !this._junk) this.bounce();
    }

    setGlow(color: Color, scale: number): void {
        if (!this.glow) return;
        this.glow.color = color;
        this.glow.node.setScale(scale, scale, 1);
    }

    bounce(): void {
        if (!this.body) return;
        Tween.stopAllByTarget(this.body);
        this.body.angle = 0;
        this.body.setScale(1, 1, 1);
        tween(this.body).to(0.08, { scale: v3(1.12, 1.12, 1) }).to(0.2, { scale: Vec3.ONE }, { easing: 'backOut' }).start();
    }

    /** Lắc: không dùng được món này. */
    shake(): void {
        if (!this.body) return;
        Tween.stopAllByTarget(this.body);
        this.body.setScale(1, 1, 1);
        this.body.angle = 0;
        tween(this.body).to(0.05, { angle: 9 }).to(0.08, { angle: -9 }).to(0.08, { angle: 6 }).to(0.08, { angle: -4 }).to(0.05, { angle: 0 }).start();
    }

    private _refresh(): void {
        const v = this._locked ? 255 * this.lockedBrightness : 255;
        this._tint.set(v, v, v, 255);
        for (const sp of [this.background, this.icon]) {
            if (!sp) continue;
            sp.color = this._tint;
            sp.grayscale = this._locked;
        }
        if (this.priceLabel) this.priceLabel.color = this._tint;
        if (this.glow) this.glow.node.active = !this._junk && !this._locked;
    }

    /** Co hình vừa khít Icon Box (giữ tỉ lệ, theo phần ảnh đã cắt viền trong). */
    private _fitIcon(item: ConveyorItem): void {
        const sp = this.icon;
        if (!sp || !item.icon) return;
        sp.spriteFrame = item.icon;
        sp.sizeMode = Sprite.SizeMode.TRIMMED;
        const r = item.icon.rect;
        const box = this.iconBox;
        let s = item.iconScale;
        if (box && r.width > 0 && r.height > 0) s *= Math.min(box.width / r.width, box.height / r.height);
        sp.node.setScale(s, s, 1);
        sp.node.setPosition(item.iconOffset.x, item.iconOffset.y, 0);
    }
}
