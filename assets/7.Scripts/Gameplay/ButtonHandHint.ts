import { _decorator, Component, Node, Sprite, SpriteFrame, Vec3 } from 'cc';
import { ButtonManager } from './ButtonManager';
const { ccclass, property, menu } = _decorator;

/**
 * Tay hướng dẫn bấm nút nâng cấp: khi có nút đủ tiền (ButtonManager.readyButton) thì tay hiện trên nút đó và nhấp liên tục.
 * Bấm xong (nút xám) hoặc chưa nút nào đủ tiền thì tay ẩn. Nhiều nút cùng đủ thì chỉ nút bên trái nhất.
 * Gắn lên node cha (BtnHandHint) dưới HUD, `hand` là node con có Sprite tay (pivot ở đầu ngón tay).
 */
@ccclass('ButtonHandHint')
@menu('Gameplay/ButtonHandHint')
export class ButtonHandHint extends Component {
    @property({ type: ButtonManager, tooltip: 'Nguồn nút đủ tiền' })
    buttons: ButtonManager | null = null;

    @property({ type: Node, tooltip: 'Node tay (Sprite, pivot ở đầu ngón tay)' })
    hand: Node | null = null;

    @property({ type: SpriteFrame, tooltip: 'Ảnh tay lúc nhấc lên (hand_1). Để trống = giữ ảnh đang gắn' })
    normalFrame: SpriteFrame | null = null;

    @property({ type: SpriteFrame, tooltip: 'Ảnh tay lúc ấn xuống, ngón gập (hand_2). Để trống = không đổi ảnh' })
    pressFrame: SpriteFrame | null = null;

    @property({ tooltip: 'Lệch đầu ngón tay so với tâm nút (đơn vị local của node này)' })
    offset = new Vec3(10, -10, 0);

    @property({ tooltip: 'Tay dịch đi bao xa (và theo hướng nào) lúc nhấc lên khỏi nút, so với lúc ấn' })
    liftOffset = new Vec3(22, -26, 0);

    @property({ min: 0.2, tooltip: 'Một nhịp nhấp (giây)' })
    period = 0.9;

    @property({ tooltip: 'Tay co lại khi ấn xuống (tỉ lệ scale)' })
    pressScale = 0.88;

    @property({ min: 0, tooltip: 'Nút phải đủ tiền liên tục bao lâu thì tay mới hiện (giây), tránh nháy khi vừa chạm ngưỡng' })
    showDelay = 0.2;

    private _baseScale = new Vec3(1, 1, 1);
    private _target: Node | null = null;
    private _readyTime = 0;
    private _t = 0;
    private _pos = new Vec3();
    private _sprite: Sprite | null = null;

    onLoad(): void {
        if (this.hand) {
            this._baseScale.set(this.hand.scale);
            this._sprite = this.hand.getComponent(Sprite);
            this.hand.active = false;
        }
    }

    update(dt: number): void {
        const hand = this.hand;
        if (!hand) return;
        const target = this.buttons?.readyButton?.node || null;
        if (target !== this._target) {
            this._target = target;
            this._readyTime = 0;
            this._t = 0;
        }
        this._readyTime += dt;
        const show = !!target && this._readyTime >= this.showDelay;
        if (hand.active !== show) hand.active = show;
        if (!show) return;

        // Nhịp: nhấc lên (0 → 0.6) rồi ấn xuống nhanh (0.6 → 0.75), giữ (0.75 → 1)
        this._t = (this._t + dt / this.period) % 1;
        const t = this._t;
        let down: number;
        if (t < 0.6) down = 1 - Math.sin((t / 0.6) * Math.PI * 0.5);
        else if (t < 0.75) down = (t - 0.6) / 0.15;
        else down = 1;
        const s = 1 - (1 - this.pressScale) * down;

        this.node.inverseTransformPoint(this._pos, target!.worldPosition);
        const up = 1 - down;
        hand.setPosition(this._pos.x + this.offset.x + this.liftOffset.x * up, this._pos.y + this.offset.y + this.liftOffset.y * up, 0);
        hand.setScale(this._baseScale.x * s, this._baseScale.y * s, this._baseScale.z);
        // Đổi ảnh ngón gập lúc tay chạm nút
        const frame = down >= 0.9 ? this.pressFrame : this.normalFrame;
        if (this._sprite && frame && this._sprite.spriteFrame !== frame) this._sprite.spriteFrame = frame;
    }
}
