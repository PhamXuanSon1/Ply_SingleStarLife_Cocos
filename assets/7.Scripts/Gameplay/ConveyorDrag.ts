import { _decorator, Camera, Component, EventTouch, Node, UIOpacity, UITransform, v3, Vec3 } from 'cc';
import { pc } from '../Manager/PointerController';
import { ConveyorBelt } from './ConveyorBelt';
import { ConveyorCard } from './ConveyorCard';
import { ConveyorItem } from './ConveyorItem';
import { MoneyBurstFx } from './MoneyBurstFx';
const { ccclass, property, menu } = _decorator;

interface Flight { card: ConveyorCard; from: Vec3; to: Node | null; t: number; time: number; scale0: number; scale: number; done: (() => void) | null; }

/**
 * Chọn thẻ của băng chuyền bằng cách kéo thả hoặc chạm, và là nơi duy nhất nhận chạm gameplay (gán pc.bindingStart / Move / End):
 * chạm trúng thẻ rồi nhấc tay ngay → chọn thẻ đó (như thả vào nhân vật); chạm trúng thẻ rồi rê → kéo thẻ; chạm chỗ khác → chuyển cho MoneyBurstFx (giữ để rap, phụt tiền).
 * Thả phía trên Drop Line → onDropped quyết định; thả thấp hơn → thẻ tự về ô của nó trên băng.
 */
@ccclass('ConveyorDrag')
@menu('Gameplay/ConveyorDrag')
export class ConveyorDrag extends Component {
    @property({ type: Camera, tooltip: 'UICam' })
    camera: Camera | null = null;

    @property({ type: ConveyorBelt, tooltip: 'Băng chuyền' })
    belt: ConveyorBelt | null = null;

    @property({ type: MoneyBurstFx, tooltip: 'Nhận những chạm không trúng thẻ' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: Node, tooltip: 'Cha của thẻ trong lúc kéo (vẽ trên mọi thứ của HUD)' })
    dragLayer: Node | null = null;

    @property({ tooltip: 'Thả thẻ cao hơn tâm băng chuyền chừng này (đơn vị UI) là tính thả vào nhân vật' })
    dropLine = 230;

    @property({ tooltip: 'Vùng bắt chạm rộng hơn thẻ mỗi bên (đơn vị UI)' })
    grabPadding = 22;

    @property({ tooltip: 'Ngón tay rê xa hơn chừng này (đơn vị UI) mới tính là kéo, ít hơn là chạm để chọn' })
    tapMove = 24;

    @property({ tooltip: 'Thẻ phóng to khi đang kéo' })
    liftScale = 1.15;

    @property({ tooltip: 'Thẻ nằm cao hơn ngón tay bao nhiêu để không bị che (đơn vị UI)' })
    liftOffset = 60;

    @property({ min: 0.01, tooltip: 'Thời gian thẻ bay về băng chuyền (giây)' })
    returnTime = 0.25;

    @property({ min: 0.01, tooltip: 'Thời gian thẻ bay vào chỗ được nâng cấp (giây)' })
    flyTime = 0.22;

    @property({ type: UIOpacity, tooltip: 'Quầng sáng sau nhân vật, hiện khi đang kéo thẻ để chỉ chỗ thả' })
    dropGlow: UIOpacity | null = null;

    /** Thẻ này có lấy được không (UpgradeFlow gán). */
    canGrab: ((card: ConveyorCard) => boolean) | null = null;
    /** Thả thẻ vào vùng nâng cấp hoặc chạm chọn thẻ (UpgradeFlow gán): gọi flyTo() hoặc returnCard(). */
    onDropped: ((card: ConveyorCard) => void) | null = null;
    onGrabbed: (() => void) | null = null;
    /** Chạm vào thẻ không kéo được (chưa đủ tiền). */
    onDenied: (() => void) | null = null;
    /** Khoá kéo thẻ (màn cuối). */
    locked = false;

    private _card: ConveyorCard | null = null;
    /** Món trên thẻ lúc chạm vào. */
    private _item: ConveyorItem | null = null;
    private _touch = -1;
    /** Đã rê đủ xa, thẻ đang theo ngón tay. */
    private _lifted = false;
    private _press = new Vec3();
    private _finger = new Vec3();
    private _flights: Flight[] = [];
    private _tmp = new Vec3();
    private _tmp2 = new Vec3();

    get dragging(): boolean { return !!this._card; }

    start(): void {
        pc.bindingStart = (e?: EventTouch) => this._onStart(e);
        pc.bindingMove = (e?: EventTouch) => this._onMove(e);
        pc.bindingEnd = (e?: EventTouch) => this._onEnd(e);
    }

    /** Thẻ bay về ô của nó trên băng chuyền (chạm chọn thì thẻ vẫn đang ở trên băng). */
    returnCard(card: ConveyorCard): void {
        if (this.belt!.isAway(card)) this._fly(card, null, this.returnTime, 1, null);
    }

    /** Thẻ rời băng, thu nhỏ bay vào `to` rồi gọi done; ô của nó nhận ngay món khác. to null = biến mất tại chỗ. */
    flyTo(card: ConveyorCard, to: Node | null, done: () => void): void {
        if (!this.belt!.isAway(card)) this._lift(card);
        this.belt!.release(card);
        this._fly(card, to || card.node, this.flyTime, 0.35, done);
    }

    /** Thả thẻ đang kéo về băng (màn cuối bắt đầu lúc còn đang kéo). */
    cancel(): void {
        const card = this._card;
        this._card = null;
        this._lifted = false;
        if (card) this.returnCard(card);
    }

    update(dt: number): void {
        if (this.dropGlow) {
            const o = this.dropGlow.opacity, to = this._lifted ? 255 : 0;
            if (o !== to) this.dropGlow.opacity = to > o ? Math.min(to, o + 1200 * dt) : Math.max(to, o - 1200 * dt);
        }
        for (let i = this._flights.length - 1; i >= 0; i--) {
            const f = this._flights[i];
            f.t = Math.min(1, f.t + dt / f.time);
            const k = 1 - (1 - f.t) * (1 - f.t);
            // Ô trên băng vẫn đang chạy nên lấy lại đích mỗi frame
            const to = f.to ? this._tmp.set(f.to.worldPosition) : this.belt!.slotWorldPos(f.card, this._tmp);
            f.card.node.setWorldPosition(Vec3.lerp(this._tmp2, f.from, to, k));
            const s = f.scale0 + (f.scale - f.scale0) * k;
            f.card.node.setScale(s, s, 1);
            if (f.t < 1) continue;
            this._flights.splice(i, 1);
            if (f.done) this.belt!.recycle(f.card);
            else this.belt!.attach(f.card);
            f.done?.();
        }
    }

    private _onStart(e?: EventTouch): void {
        if (!e || this._card) return; // chỉ nhận ngón đầu tiên
        const card = this.locked ? null : this._pick(e);
        if (!card) {
            this.moneyFx?.onTouchStart(e);
            return;
        }
        if (this.canGrab && !this.canGrab(card)) {
            card.shake();
            this.onDenied?.();
            return;
        }
        this._card = card;
        this._item = card.item;
        this._touch = e.getID();
        this._press.set(this._finger);
        card.bounce();
        this.onGrabbed?.();
    }

    private _onMove(e?: EventTouch): void {
        if (!this._card) this.moneyFx?.onTouchMove(e);
        else if (e && e.getID() === this._touch) this._follow(e);
    }

    private _onEnd(e?: EventTouch): void {
        const card = this._card;
        if (!card) {
            this.moneyFx?.onTouchEnd();
            return;
        }
        if (e && e.getID() !== this._touch) return;
        const lifted = this._lifted;
        this._card = null;
        this._lifted = false;
        if (!lifted) {
            // Giữ lâu tới mức thẻ đã ra khỏi mép băng và đổi món thì bỏ qua
            if (card.item === this._item) this.onDropped?.(card);
            return;
        }
        const y = this._beltPos(card.node.worldPosition).y;
        if (y >= this.dropLine && this.onDropped) this.onDropped(card);
        else this.returnCard(card);
    }

    private _follow(e: EventTouch): void {
        if (!this._card || !this._world(e, this._finger)) return;
        const unit = this.belt!.node.worldScale.y;
        if (!this._lifted) {
            if (Vec3.distance(this._finger, this._press) < this.tapMove * unit) return;
            this._lifted = true;
            this._lift(this._card);
        }
        const lift = this.liftOffset * unit;
        this._card.node.setWorldPosition(this._finger.x, this._finger.y + lift, this._card.node.worldPosition.z);
    }

    /** Nhấc thẻ khỏi băng, vẽ trên mọi thứ của HUD. */
    private _lift(card: ConveyorCard): void {
        this.belt!.detach(card);
        const p = card.node.worldPosition.clone();
        card.node.setParent(this.dragLayer || this.node);
        card.node.setWorldPosition(p);
        card.node.setScale(this.liftScale, this.liftScale, 1);
    }

    /** Thẻ gần ngón tay nhất trong các thẻ bị chạm trúng. */
    private _pick(e: EventTouch): ConveyorCard | null {
        if (!this.belt || !this._world(e, this._finger)) return null;
        const p = this._beltPos(this._finger);
        let best: ConveyorCard | null = null;
        let bestDx = Infinity;
        for (const c of this.belt.cards) {
            if (!c.item || this.belt.isAway(c)) continue;
            const tf = c.node.getComponent(UITransform)!;
            const dx = Math.abs(p.x - this.belt.xOf(c)), dy = Math.abs(p.y - this.belt.cardY);
            if (dx > tf.width / 2 + this.grabPadding || dy > tf.height / 2 + this.grabPadding || dx >= bestDx) continue;
            best = c;
            bestDx = dx;
        }
        return best;
    }

    private _fly(card: ConveyorCard, to: Node | null, time: number, scale: number, done: (() => void) | null): void {
        this._flights.push({ card, from: card.node.worldPosition.clone(), to, t: 0, time, scale0: card.node.scale.x, scale, done });
    }

    private _beltPos(world: Readonly<Vec3>): Vec3 {
        return this.belt!.node.getComponent(UITransform)!.convertToNodeSpaceAR(this._tmp.set(world), this._tmp2);
    }

    private _world(e: EventTouch, out: Vec3): boolean {
        if (!this.camera) return false;
        const l = e.getLocation();
        this.camera.screenToWorld(v3(l.x, l.y, 0), out);
        return true;
    }
}
