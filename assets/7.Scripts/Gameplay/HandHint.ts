import { _decorator, Component, Node, Vec3 } from 'cc';
const { ccclass, property, menu } = _decorator;

/**
 * Tay hướng dẫn intro: kéo qua lại giữa hai node Point A ↔ Point B, lặp liên tục.
 * Gắn lên node tay (có Sprite). Kéo hai node điểm trên Scene để chỉnh đường đi của tay.
 * Bám vị trí world của hai điểm mỗi frame nên vẫn đúng khi layout đổi theo màn hình.
 * Tắt node (ui.firstOff) ở lần chạm đầu tiên thì tay dừng theo.
 */
@ccclass('HandHint')
@menu('Gameplay/HandHint')
export class HandHint extends Component {
    @property({ type: Node, tooltip: 'Điểm đầu của đường kéo (đầu ngón tay đặt ở đây)' })
    pointA: Node | null = null;

    @property({ type: Node, tooltip: 'Điểm cuối của đường kéo' })
    pointB: Node | null = null;

    @property({ tooltip: 'Thời gian kéo từ điểm này sang điểm kia (s)' })
    dragTime = 0.6;

    private _t = 0;
    private _pos = new Vec3();

    onEnable(): void {
        this._t = 0;
        this._place();
    }

    update(dt: number): void {
        this._t += dt;
        this._place();
    }

    private _place(): void {
        if (!this.pointA || !this.pointB) return;
        const period = Math.max(0.01, this.dragTime) * 2;
        // 0 → 1 → 0 mỗi chu kỳ, ease sineInOut
        const k = 0.5 - 0.5 * Math.cos((this._t / period) * Math.PI * 2);
        Vec3.lerp(this._pos, this.pointA.worldPosition, this.pointB.worldPosition, k);
        this.node.setWorldPosition(this._pos);
    }
}
