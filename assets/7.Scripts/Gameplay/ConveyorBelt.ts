import { _decorator, CCInteger, Component, instantiate, Node, Prefab, UITransform, Vec3 } from 'cc';
import { ConveyorCard } from './ConveyorCard';
import { ConveyorItem } from './ConveyorItem';
const { ccclass, property, menu } = _decorator;

/** Món cho thẻ vừa vào băng chuyền. item null = để trống ô đó. */
export interface ConveyorPick { item: ConveyorItem | null; junk: boolean; }

interface Slot { x: number; card: ConveyorCard; away: boolean; }

/**
 * Băng chuyền chạy phải → trái, lặp vô tận: mỗi ô giữ một thẻ, ô ra khỏi mép trái thì quay về mép phải
 * và xin món mới từ `provider` (UpgradeFlow). Mặt băng và con lăn chạy đúng theo tốc độ thẻ.
 * Thẻ đang bị kéo đi (detach) thì ô của nó vẫn chạy, trả về (attach) thì thẻ vào lại ô.
 * Thẻ được mua (release) thì rời hẳn băng, ô nhận ngay một thẻ khác với món mới nên băng không bao giờ có ô trống.
 */
@ccclass('ConveyorBelt')
@menu('Gameplay/ConveyorBelt')
export class ConveyorBelt extends Component {
    @property({ type: Prefab, tooltip: 'Prefab ConveyorCard' })
    cardPrefab: Prefab | null = null;

    @property({ type: Node, tooltip: 'Cha của các thẻ (vẽ trên mặt băng, dưới 2 hộp che hai đầu)' })
    cardParent: Node | null = null;

    @property({ type: CCInteger, tooltip: 'Số ô thẻ. Số ô × Spacing phải rộng hơn phần băng nhìn thấy + 1 thẻ' })
    slotCount = 5;

    @property({ tooltip: 'Khoảng cách 2 thẻ (đơn vị UI)' })
    spacing = 264;

    @property({ tooltip: 'Độ cao tâm thẻ so với node này (đơn vị UI)' })
    cardY = 46;

    @property({ tooltip: 'Tốc độ băng chuyền (đơn vị UI / giây)' })
    speed = 150;

    @property({ min: 0.01, tooltip: 'Thời gian đổi tốc độ (giây)' })
    accelTime = 0.3;

    @property({ type: Node, tooltip: 'Mặt băng (Sprite tiled), trượt theo thẻ' })
    tread: Node | null = null;

    @property({ tooltip: 'Bề rộng 1 ô ảnh mặt băng (đơn vị UI)' })
    treadTile = 120;

    @property({ type: [Node], tooltip: 'Các con lăn, xoay theo tốc độ' })
    rollers: Node[] = [];

    @property({ tooltip: 'Bán kính con lăn (đơn vị UI)' })
    rollerRadius = 30;

    /** Hỏi món mới cho thẻ `card` (đang giữ món cũ) ở vị trí ngang x. */
    provider: ((card: ConveyorCard, x: number) => ConveyorPick) | null = null;
    /** Nhân với speed (chậm lại lúc hướng dẫn, nhanh lên ở màn cuối). */
    speedScale = 1;

    private _slots: Slot[] = [];
    /** Thẻ đã rời băng, chờ dùng lại. */
    private _spare: ConveyorCard[] = [];
    private _v = 0;
    private _travel = 0;
    private _treadX = 0;
    private _brake: Slot | null = null;
    private _onStopped: (() => void) | null = null;

    get cards(): ConveyorCard[] { return this._slots.map(s => s.card); }

    onLoad(): void {
        if (this.tread) this._treadX = this.tread.position.x;
        const half = (this.slotCount - 1) * this.spacing / 2;
        for (let i = 0; i < this.slotCount && this.cardPrefab; i++) {
            this._slots.push({ x: i * this.spacing - half, card: this._newCard(), away: false });
        }
    }

    /** Xếp món cho mọi ô, từ giữa màn hình ra hai bên. */
    fill(): void {
        this._v = this.speed * this.speedScale;
        this._slots.slice().sort((a, b) => Math.abs(a.x) - Math.abs(b.x)).forEach(s => this._deal(s));
        this._place();
    }

    /** Vị trí ngang của thẻ trên băng (0 = giữa màn hình). */
    xOf(card: ConveyorCard): number {
        const s = this._slot(card);
        return s ? s.x : 0;
    }

    /** Thẻ không nằm trên băng: đang bị kéo, đang bay về, hoặc đã rời hẳn băng. */
    isAway(card: ConveyorCard): boolean {
        const s = this._slot(card);
        return !s || s.away;
    }

    /** Vị trí world của ô chứa thẻ (chỗ thẻ phải bay về). */
    slotWorldPos(card: ConveyorCard, out: Vec3): Vec3 {
        const parent = (this.cardParent || this.node).getComponent(UITransform)!;
        out.set(this.xOf(card), this.cardY, 0);
        return parent.convertToWorldSpaceAR(out, out);
    }

    /** Nhấc thẻ khỏi băng: băng không đặt vị trí thẻ nữa. */
    detach(card: ConveyorCard): void {
        const s = this._slot(card);
        if (s) s.away = true;
    }

    /** Đặt thẻ lại vào ô của nó. */
    attach(card: ConveyorCard): void {
        const s = this._slot(card);
        if (!s) return;
        s.away = false;
        card.node.setParent(this.cardParent || this.node);
        card.node.setScale(1, 1, 1);
        this._place();
    }

    /** Thẻ rời hẳn băng (được mua): ô của nó nhận ngay thẻ khác với món mới, nảy ra. Dùng xong thẻ thì gọi recycle. */
    release(card: ConveyorCard): void {
        const s = this._slot(card);
        if (!s) return;
        s.card = this._spare.pop() || this._newCard();
        s.away = false;
        const p = this.provider?.(s.card, s.x);
        s.card.swapItem(p?.item || null, !!p?.junk);
        this._place();
    }

    /** Cất thẻ đã release để dùng lại. */
    recycle(card: ConveyorCard): void {
        card.setItem(null, false);
        card.node.setParent(this.cardParent || this.node);
        card.node.setScale(1, 1, 1);
        this._spare.push(card);
    }

    /** Hãm dần để thẻ này dừng đúng giữa màn hình, dừng xong thì gọi onStopped. */
    stopAt(card: ConveyorCard, onStopped: () => void): void {
        this._brake = this._slot(card);
        this._onStopped = onStopped;
    }

    update(dt: number): void {
        const target = this.speed * this.speedScale;
        this._v += (target - this._v) * Math.min(1, dt / this.accelTime);
        let dx = this._v * dt;
        const b = this._brake;
        if (b) {
            // Còn xa thì chạy hết tốc độ, gần tới giữa thì chậm dần theo quãng còn lại
            dx = Math.min(dx, Math.max(b.x * Math.min(1, dt * 5), 40 * dt));
            if (dx >= b.x) dx = Math.max(0, b.x);
        }
        this._advance(dx);
        if (b && b.x <= 0.01) {
            this._brake = null;
            this.speedScale = this._v = 0;
            const cb = this._onStopped;
            this._onStopped = null;
            cb?.();
        }
    }

    private _advance(dx: number): void {
        if (dx <= 0) return;
        const loop = this.slotCount * this.spacing;
        for (const s of this._slots) {
            s.x -= dx;
            if (s.x > -loop / 2) continue;
            s.x += loop;
            if (!s.away) this._deal(s);
        }
        this._place();
        this._travel = (this._travel + dx) % this.treadTile;
        if (this.tread) this.tread.setPosition(this._treadX - this._travel, this.tread.position.y, 0);
        const deg = dx / this.rollerRadius * 180 / Math.PI;
        for (const r of this.rollers) if (r) r.angle += deg;
    }

    private _newCard(): ConveyorCard {
        const n = instantiate(this.cardPrefab!);
        n.setParent(this.cardParent || this.node);
        const card = n.getComponent(ConveyorCard)!;
        card.setItem(null, false);
        return card;
    }

    private _deal(s: Slot): void {
        const p = this.provider?.(s.card, s.x);
        s.card.setItem(p?.item || null, !!p?.junk);
    }

    private _place(): void {
        for (const s of this._slots) if (!s.away) s.card.node.setPosition(s.x, this.cardY, 0);
    }

    private _slot(card: ConveyorCard): Slot | null {
        return this._slots.find(s => s.card === card) || null;
    }
}
