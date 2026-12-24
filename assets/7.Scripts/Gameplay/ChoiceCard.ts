import { _decorator, Button, Component, Label, Sprite, SpriteFrame, Tween, tween, UIOpacity, UITransform, Vec2, Vec3 } from 'cc';
import { UpgradeChoice } from './UpgradeChoice';
const { ccclass, property, menu, requireComponent } = _decorator;

/** Một thẻ của ChoicePopup: hình chính, hình phụ, tên. Cả thẻ là một cc.Button (target = node con Body). */
@ccclass('ChoiceCard')
@menu('Gameplay/ChoiceCard')
@requireComponent([Button, UIOpacity])
export class ChoiceCard extends Component {
    @property({ type: Sprite, tooltip: 'Hình chính (con của Icon Box)' })
    icon: Sprite | null = null;

    @property({ type: UITransform, tooltip: 'Khung hình chính: hình co vừa khít, giữ tỉ lệ' })
    iconBox: UITransform | null = null;

    @property({ type: Sprite, tooltip: 'Hình phụ (con của Accent Box)' })
    accent: Sprite | null = null;

    @property({ type: UITransform, tooltip: 'Khung hình phụ' })
    accentBox: UITransform | null = null;

    @property({ type: Label, tooltip: 'Tên thẻ' })
    label: Label | null = null;

    @property({ tooltip: 'Độ phóng khi được chọn' })
    pickScale = 1.18;

    @property({ tooltip: 'Độ phóng khi tay hướng dẫn nhấp vào thẻ' })
    hintScale = 1.05;

    onClick: (() => void) | null = null;

    /** Nhận bấm. ChoicePopup bật sau Tap Guard. */
    interactable = false;

    private _base = new Vec3(1, 1, 1);

    onLoad(): void {
        this._base.set(this.node.scale);
        this.node.on(Button.EventType.CLICK, this._onClick, this);
    }

    show(c: UpgradeChoice, accentIndex: number, time: number, delay: number): void {
        const n = this.node, op = this.getComponent(UIOpacity)!;
        fit(this.icon, this.iconBox, c.icon, c.iconScale, c.iconOffset);
        fit(this.accent, this.accentBox, c.accents[Math.min(accentIndex, c.accents.length - 1)] || null, 1, Vec2.ZERO);
        if (this.label) this.label.string = c.label;
        this.interactable = false;
        Tween.stopAllByTarget(n);
        Tween.stopAllByTarget(op);
        op.opacity = 255;
        n.setScale(0, 0, 1);
        tween(n).delay(delay).to(time, { scale: this._base }, { easing: 'backOut' }).start();
    }

    hide(picked: boolean, time: number): void {
        const n = this.node, op = this.getComponent(UIOpacity)!;
        const k = picked ? this.pickScale : 0.6;
        this.interactable = false;
        Tween.stopAllByTarget(n);
        tween(n).to(time, { scale: new Vec3(this._base.x * k, this._base.y * k, 1) }, { easing: 'quadOut' }).start();
        tween(op).delay(picked ? time * 0.4 : 0).to(time * 0.6, { opacity: 0 }).start();
    }

    /** Nhún theo nhịp nhấp của tay hướng dẫn. */
    hint(): void {
        if (!this.interactable) return;
        const b = this._base, k = this.hintScale;
        Tween.stopAllByTarget(this.node);
        tween(this.node)
            .to(0.12, { scale: new Vec3(b.x * k, b.y * k, 1) }, { easing: 'quadOut' })
            .to(0.22, { scale: b }, { easing: 'quadInOut' })
            .start();
    }

    private _onClick(): void {
        if (this.interactable) this.onClick?.();
    }
}

/** Co hình vừa khít khung (giữ tỉ lệ, theo phần ảnh đã cắt viền trong), rồi nhân scale, dời offset. Không có hình thì ẩn. */
function fit(sp: Sprite | null, box: UITransform | null, frame: SpriteFrame | null, scale: number, offset: Readonly<Vec2>): void {
    if (!sp || !box) return;
    sp.node.active = !!frame;
    if (!frame) return;
    sp.spriteFrame = frame;
    sp.sizeMode = Sprite.SizeMode.TRIMMED;
    const s = scale * Math.min(box.width / frame.rect.width, box.height / frame.rect.height);
    sp.node.setScale(s, s, 1);
    sp.node.setPosition(offset.x, offset.y, 0);
}
