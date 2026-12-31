import { _decorator, Button, Component, Tween, tween, UIOpacity, Vec3 } from 'cc';
const { ccclass, property, menu, requireComponent } = _decorator;

/** Một thẻ của ChoicePopup. Hình và chữ đặt sẵn trong scene. Cả thẻ là một cc.Button (target = node con Body). */
@ccclass('ChoiceCard')
@menu('Gameplay/ChoiceCard')
@requireComponent([Button, UIOpacity])
export class ChoiceCard extends Component {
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

    show(time: number, delay: number): void {
        const n = this.node, op = this.getComponent(UIOpacity)!;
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
