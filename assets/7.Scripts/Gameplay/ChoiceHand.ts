import { _decorator, Component, math, Node, Sprite, SpriteFrame, Vec3 } from 'cc';
import { ChoiceCard } from './ChoiceCard';
const { ccclass, property, menu } = _decorator;

/**
 * Tay hướng dẫn của ChoicePopup: lướt tới thẻ, nhấp, lướt sang thẻ kia, nhấp, lặp lại.
 * Gắn lên node cha cùng cấp với các thẻ (vẽ sau thẻ), `hand` là node con có Sprite tay (pivot ở đầu ngón tay).
 */
@ccclass('ChoiceHand')
@menu('Gameplay/ChoiceHand')
export class ChoiceHand extends Component {
    @property({ type: Sprite, tooltip: 'Sprite tay (pivot ở đầu ngón tay)' })
    hand: Sprite | null = null;

    @property({ type: SpriteFrame, tooltip: 'Ảnh tay lúc nhấc lên (hand_1)' })
    normalFrame: SpriteFrame | null = null;

    @property({ type: SpriteFrame, tooltip: 'Ảnh tay lúc ấn xuống, ngón gập (hand_2)' })
    pressFrame: SpriteFrame | null = null;

    @property({ tooltip: 'Lệch đầu ngón tay so với tâm thẻ (đơn vị local của node này)' })
    offset = new Vec3(150, -225, 0);

    @property({ tooltip: 'Tay lệch thêm bao xa lúc nhấc lên, so với lúc ấn' })
    liftOffset = new Vec3(24, -30, 0);

    @property({ min: 0.05, tooltip: 'Thời gian lướt sang thẻ kia (giây)' })
    moveTime = 0.45;

    @property({ min: 0.05, tooltip: 'Thời gian ấn xuống, và nhấc lên (giây)' })
    pressTime = 0.14;

    @property({ min: 0, tooltip: 'Thời gian giữ lúc đang ấn (giây)' })
    holdTime = 0.25;

    @property({ tooltip: 'Tay co lại khi ấn xuống (tỉ lệ scale)' })
    pressScale = 0.88;

    private _targets: Node[] = [];
    private _delay = 0;
    private _t = 0;
    private _step = 0;
    private _tapped = false;
    private _baseScale = new Vec3(1, 1, 1);
    private _from = new Vec3();
    private _to = new Vec3();

    onLoad(): void {
        if (!this.hand) return;
        this._baseScale.set(this.hand.node.scale);
        if (!this._targets.length) this.hand.node.active = false;
    }

    play(targets: Node[], delay: number): void {
        this._targets = targets;
        this._delay = delay;
        this._t = 0;
        this._step = 0;
        this._tapped = false;
        if (this.hand) this.hand.node.active = false;
    }

    stop(): void {
        this._targets = [];
        if (this.hand) this.hand.node.active = false;
    }

    update(dt: number): void {
        const n = this.hand?.node;
        const count = this._targets.length;
        if (!n || !count) return;
        if (this._delay > 0) { this._delay -= dt; return; }

        this._t += dt;
        const t1 = this.moveTime, t2 = t1 + this.pressTime, t3 = t2 + this.holdTime, t4 = t3 + this.pressTime;
        if (this._t >= t4) {
            this._t -= t4;
            this._step++;
            this._tapped = false;
        }
        const t = this._t;
        const card = this._targets[this._step % count];
        // Lần đầu hiện ngay cạnh thẻ thứ nhất, không lướt từ thẻ kia sang
        const prev = this._step > 0 ? this._targets[(this._step - 1) % count] : card;
        this._point(prev, this._from);
        this._point(card, this._to);
        const move = 0.5 - 0.5 * Math.cos(Math.min(1, t / t1) * Math.PI);
        const down = t < t1 ? 0 : t < t2 ? (t - t1) / this.pressTime : t < t3 ? 1 : 1 - (t - t3) / this.pressTime;

        const up = 1 - down;
        n.setPosition(
            math.lerp(this._from.x, this._to.x, move) + this.liftOffset.x * up,
            math.lerp(this._from.y, this._to.y, move) + this.liftOffset.y * up, 0);
        const s = 1 - (1 - this.pressScale) * down;
        n.setScale(this._baseScale.x * s, this._baseScale.y * s, this._baseScale.z);
        const frame = down >= 0.9 ? this.pressFrame : this.normalFrame;
        if (frame && this.hand!.spriteFrame !== frame) this.hand!.spriteFrame = frame;
        if (!n.active) n.active = true;
        if (!this._tapped && t >= t2) {
            this._tapped = true;
            card.getComponent(ChoiceCard)?.hint();
        }
    }

    private _point(card: Node, out: Vec3): void {
        this.node.inverseTransformPoint(out, card.worldPosition);
        out.add(this.offset);
    }
}
