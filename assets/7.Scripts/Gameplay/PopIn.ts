import { _decorator, Component, Tween, tween, UIOpacity, v3, Vec3 } from 'cc';
const { ccclass, property, menu } = _decorator;

/** Node bật lên thì phóng từ nhỏ ra đúng cỡ (backOut) và mờ dần vào; Pulse > 1 thì sau đó đập nhịp liên tục. */
@ccclass('PopIn')
@menu('Gameplay/PopIn')
export class PopIn extends Component {
    @property({ min: 0, tooltip: 'Chờ trước khi hiện (giây)' })
    delay = 0;

    @property({ min: 0.01, tooltip: 'Thời gian phóng ra (giây)' })
    time = 0.35;

    @property({ tooltip: 'Cỡ lúc bắt đầu (tỉ lệ so với cỡ trong scene). 1 = chỉ mờ vào' })
    from = 0.3;

    @property({ tooltip: 'Độ phóng mỗi nhịp đập sau khi hiện. 1 = đứng yên' })
    pulse = 1;

    @property({ min: 0.1, tooltip: 'Thời gian một nhịp đập (giây)' })
    pulseTime = 0.7;

    private _base: Vec3 | null = null;

    protected onEnable(): void {
        const n = this.node;
        if (!this._base) this._base = n.scale.clone();
        const b = this._base;
        const op = this.getComponent(UIOpacity) || this.addComponent(UIOpacity)!;
        Tween.stopAllByTarget(n);
        Tween.stopAllByTarget(op);
        op.opacity = 0;
        tween(op).delay(this.delay).to(Math.min(0.15, this.time), { opacity: 255 }).start();
        if (this.from === 1 && this.pulse === 1) return;
        n.setScale(b.x * this.from, b.y * this.from, b.z);
        tween(n).delay(this.delay).to(this.time, { scale: b }, { easing: 'backOut' }).call(() => this._pulse()).start();
    }

    protected onDisable(): void {
        Tween.stopAllByTarget(this.node);
        if (this._base) this.node.setScale(this._base);
    }

    private _pulse(): void {
        if (this.pulse === 1) return;
        const b = this._base!;
        const half = this.pulseTime / 2;
        tween(this.node)
            .to(half, { scale: v3(b.x * this.pulse, b.y * this.pulse, b.z) }, { easing: 'sineInOut' })
            .to(half, { scale: b }, { easing: 'sineInOut' })
            .union().repeatForever().start();
    }
}
