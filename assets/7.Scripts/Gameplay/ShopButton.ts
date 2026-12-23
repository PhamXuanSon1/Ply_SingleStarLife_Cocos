import { _decorator, Button, CCInteger, Component, Label, Node, Sprite, SpriteFrame, Tween, tween, UIOpacity, UITransform, v3, Vec2, Vec3 } from 'cc';
import { EDITOR } from 'cc/env';
import { formatShort } from './Economy';
import { UpgradeLevel } from './UpgradeLevel';
const { ccclass, property, menu, executeInEditMode } = _decorator;

/**
 * Một lần nâng của nút: giá, hình món sẽ mua, và những gì lên level khi mua.
 * Hình tự co vừa khít Icon Box của nút (giữ tỉ lệ), rồi chỉnh thêm bằng Icon Scale / Icon Offset.
 * Dùng chính sprite của vật trong scene (biệt thự, loa, xe...) để không thêm ảnh icon vào build.
 */
@ccclass('ShopTier')
export class ShopTier {
    @property({ tooltip: 'Giá' })
    price = 0;

    @property({ type: SpriteFrame, tooltip: 'Hình món sẽ mua (nên dùng sprite vật đã có trong scene)' })
    icon: SpriteFrame | null = null;

    @property({ tooltip: 'Phóng to / thu nhỏ so với cỡ vừa khít Icon Box (1 = vừa khít)' })
    iconScale = 1;

    @property({ tooltip: 'Lệch hình so với tâm Icon Box (đơn vị UI)' })
    iconOffset = new Vec2(0, 0);

    @property({ type: [UpgradeLevel], tooltip: 'Nâng 1 level mỗi thứ trong danh sách khi mua (món teaser bỏ qua)' })
    targets: UpgradeLevel[] = [];
}

/**
 * Một nút nâng cấp ở đáy màn hình (prefab UpgradeButton). Mỗi lần mua áp tier hiện tại rồi nút đổi sang món kế tiếp, giá cao hơn.
 * Hết tier thì nút hiện món Teaser: bấm vào là mở store (UpgradeShop xử lý).
 * Đủ tiền: nền màu của nút + hình màu + hào quang. Chưa đủ: nền và hình chuyển xám (Sprite.grayscale, không cần ảnh xám) + ổ khoá.
 * UpgradeShop đặt trạng thái đủ tiền mỗi frame.
 *
 * Chỉnh hình trong editor: đặt Preview Tier (0..N-1 = tier, N = teaser) và Preview Locked, nút trong Scene đổi theo ngay;
 * chọn node IconBox để thấy khung hình được co vào.
 */
@ccclass('ShopButton')
@menu('Gameplay/ShopButton')
@executeInEditMode
export class ShopButton extends Component {
    @property({ type: [ShopTier], tooltip: 'Các lần nâng, theo thứ tự' })
    tiers: ShopTier[] = [];

    @property({ type: ShopTier, tooltip: 'Món teaser hiện sau tier cuối (bấm = store). Targets không dùng' })
    teaser: ShopTier = new ShopTier();

    @property({ type: Sprite, tooltip: 'Nền nút (frame màu riêng của nút; xám khi chưa đủ tiền)' })
    background: Sprite | null = null;

    @property({ type: UITransform, tooltip: 'Khung chứa hình: hình co vừa khít khung này, giữ tỉ lệ' })
    iconBox: UITransform | null = null;

    @property({ type: Sprite, tooltip: 'Hình món (con của Icon Box)' })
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

    @property({ type: CCInteger, tooltip: 'Chỉ trong editor: tier đang xem (0..N-1 = tier, N = teaser)' })
    previewTier = 0;

    @property({ tooltip: 'Chỉ trong editor: xem trạng thái chưa đủ tiền (xám)' })
    previewLocked = false;

    private _tier = 0;
    private _ready: boolean | null = null;
    private _fit = new Vec3(1, 1, 1);
    private _baseScale = new Vec3(1, 1, 1);
    private _button: Button | null = null;
    private _previewSig = '';

    /** Số tier đã mua. */
    get tier(): number { return this._tier; }
    /** Đã mua hết tier, đang hiện món teaser. */
    get isTeaser(): boolean { return this._tier >= this.tiers.length; }
    get price(): number { return this._tierData(this._tier).price; }
    get ready(): boolean { return !!this._ready; }
    get button(): Button | null { return this._button; }

    onLoad(): void {
        if (EDITOR) return;
        this._button = this.getComponent(Button);
        this._baseScale.set(this.node.scale);
        this._showTier();
        this.setReady(false);
    }

    update(dt: number): void {
        if (EDITOR) {
            this._preview();
            return;
        }
        const g = this.glowNode;
        if (g && g.active) g.angle += this.glowSpin * dt;
    }

    setReady(ready: boolean): void {
        if (ready === this._ready) return;
        this._ready = ready;
        this._setGray(!ready);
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
            tween(ic).to(0.35, { scale: this._fit }, { easing: 'backOut' }).start();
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

    private _tierData(i: number): ShopTier {
        return i < this.tiers.length ? this.tiers[i] : this.teaser;
    }

    private _setGray(gray: boolean): void {
        if (this.background) this.background.grayscale = gray;
        if (this.icon) this.icon.grayscale = gray;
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

    private _showTier(i = this._tier): void {
        const t = this._tierData(i);
        if (!t) return;
        this._fitIcon(t);
        if (this.priceLabel) this.priceLabel.string = this.pricePrefix + formatShort(t.price);
    }

    /** Co hình vừa khít Icon Box (giữ tỉ lệ, theo phần ảnh đã cắt viền trong) rồi nhân Icon Scale, dời Icon Offset. */
    private _fitIcon(t: ShopTier): void {
        const sp = this.icon;
        if (!sp) return;
        if (t.icon) sp.spriteFrame = t.icon;
        sp.sizeMode = Sprite.SizeMode.TRIMMED;
        const f = sp.spriteFrame;
        const box = this.iconBox;
        let s = t.iconScale;
        if (f && box && f.rect.width > 0 && f.rect.height > 0) {
            s *= Math.min(box.width / f.rect.width, box.height / f.rect.height);
        }
        this._fit.set(s, s, 1);
        sp.node.setScale(this._fit);
        sp.node.setPosition(t.iconOffset.x, t.iconOffset.y, 0);
    }

    private _preview(): void {
        const i = Math.max(0, Math.min(this.previewTier, this.tiers.length));
        const t = this._tierData(i);
        const box = this.iconBox;
        const sig = [i, this.previewLocked, t?.icon?.uuid, t?.iconScale, t?.iconOffset.x, t?.iconOffset.y, t?.price,
            box?.width, box?.height, this.pricePrefix].join('|');
        if (sig === this._previewSig) return;
        this._previewSig = sig;
        this._showTier(i);
        this._setGray(this.previewLocked);
        if (this.lockNode) this.lockNode.active = this.previewLocked;
    }
}
