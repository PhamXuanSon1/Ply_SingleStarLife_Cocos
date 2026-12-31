import { _decorator, Component, instantiate, Node, UIOpacity } from 'cc';
import { ConveyorBelt } from './ConveyorBelt';
import { ConveyorCard } from './ConveyorCard';
import { ConveyorDrag } from './ConveyorDrag';
import { HandHint } from './HandHint';
import { MoneyBurstFx } from './MoneyBurstFx';
import { UpgradeFlow } from './UpgradeFlow';
const { ccclass, property, menu } = _decorator;

/**
 * Hai hướng dẫn, mỗi lúc chỉ hiện một:
 * - HOLD TO RAP (node Hold Hint: chữ + tay trên nhân vật): chưa đủ tiền mua gì và người chơi không giữ chạm. Lần đầu hiện ngay, nền tối.
 * - Kéo thẻ: đủ tiền mua một món thì tay ấn vào thẻ đó trên băng, cầm bản sao mờ kéo lên nhân vật, lặp lại.
 *   Món đầu tiên bật thêm node Showing (chữ DRAG TO UPGRADE! + nền tối của TutorialDim theo node này).
 */
@ccclass('ConveyorHint')
@menu('Gameplay/ConveyorHint')
export class ConveyorHint extends Component {
    @property({ type: UpgradeFlow, tooltip: 'Luồng nâng cấp' })
    flow: UpgradeFlow | null = null;

    @property({ type: ConveyorBelt, tooltip: 'Băng chuyền' })
    belt: ConveyorBelt | null = null;

    @property({ type: ConveyorDrag, tooltip: 'Kéo thả thẻ' })
    drag: ConveyorDrag | null = null;

    @property({ type: MoneyBurstFx, tooltip: 'Trạng thái giữ chạm' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: Node, tooltip: 'Hướng dẫn giữ để rap (chữ + tay). Để tắt sẵn' })
    holdHint: Node | null = null;

    @property({ type: Node, tooltip: 'Bật cùng Hold Hint ở lần đầu, tới khi người chơi giữ chạm (trigger của TutorialDim)' })
    holdShowing: Node | null = null;

    @property({ min: 0, tooltip: 'Không giữ chạm bao lâu thì nhắc lại HOLD TO RAP (giây)' })
    holdDelay = 2;

    @property({ type: HandHint, tooltip: 'Tay kéo thẻ (Point A do script này đặt theo thẻ, Point B = chỗ thả trên nhân vật). Node tay để tắt sẵn' })
    hand: HandHint | null = null;

    @property({ type: Node, tooltip: 'Bật khi đủ tiền mua món đầu tiên, tới khi mua xong (trigger của TutorialDim)' })
    showing: Node | null = null;

    @property({ min: 0, tooltip: 'Đủ tiền mua món đầu tiên bao lâu thì tay kéo hiện (giây)' })
    firstDragDelay = 0.2;

    @property({ min: 0, tooltip: 'Các món sau: đủ tiền mà chưa kéo bao lâu thì tay kéo hiện (giây)' })
    dragDelay = 1.2;

    @property({ tooltip: 'Chỉ chọn thẻ có vị trí ngang từ đây (thẻ còn đủ lâu trên màn hình cho hết một nhịp tay)' })
    minX = -250;

    @property({ tooltip: 'Chỉ chọn thẻ có vị trí ngang tới đây (thẻ đã vào hẳn màn hình)' })
    maxX = 420;

    @property({ range: [0, 255, 1], tooltip: 'Độ đậm của thẻ mẫu tay đang cầm' })
    ghostOpacity = 210;

    private _ghost: ConveyorCard | null = null;
    private _target: ConveyorCard | null = null;
    /** Người chơi đã giữ chạm lần nào chưa. */
    private _held = false;
    private _holdIdle = 0;
    private _dragIdle = 0;

    onLoad(): void {
        this._set(this.showing, false);
        this._set(this.holdHint, false);
        this._set(this.holdShowing, false);
        if (this.hand) {
            this.hand.node.active = false;
            this.hand.onLoop = () => this._retarget();
        }
    }

    start(): void {
        const prefab = this.belt?.cardPrefab;
        const hand = this.hand;
        if (!prefab || !hand) return;
        const n = instantiate(prefab);
        n.setParent(hand.node.parent);
        n.setSiblingIndex(hand.node.getSiblingIndex());
        n.addComponent(UIOpacity).opacity = this.ghostOpacity;
        n.active = false;
        this._ghost = n.getComponent(ConveyorCard);
        hand.carried = n;
    }

    update(dt: number): void {
        const flow = this.flow;
        if (!flow || !this.drag || !this.hand) return;
        const holding = !!this.moneyFx?.isHolding;
        if (holding) this._held = true;
        const canBuy = !flow.finished && flow.canBuy;
        const dragging = this.drag.dragging;

        this._holdIdle = holding || dragging || canBuy ? 0 : this._holdIdle + dt;
        const hold = !flow.finished && !canBuy && !holding && !dragging && (!this._held || this._holdIdle >= this.holdDelay);
        this._set(this.holdHint, hold);
        this._set(this.holdShowing, hold && !this._held);

        this._set(this.showing, flow.inTutorial && canBuy);
        // Đang giữ chạm vẫn hiện tay kéo: người chơi mải giữ thì mới biết đã đủ tiền mua
        this._dragIdle = canBuy && !dragging ? this._dragIdle + dt : 0;
        const want = canBuy && !dragging && this._dragIdle >= (flow.inTutorial ? this.firstDragDelay : this.dragDelay);
        const lost = !!this._target && (!this._target.item || this._target.isJunk || this.belt!.isAway(this._target) || !flow.isUsable(this._target));
        if (!want || lost) this._hide();
        else if (!this._target) this._retarget();
    }

    onDisable(): void {
        this._hide();
    }

    /** Chọn thẻ cho nhịp kéo tới: đồ xịn đủ tiền, gần giữa màn hình nhất. */
    private _retarget(): void {
        const belt = this.belt!;
        const list = belt.cards.filter(c => c.item && !c.isJunk && !belt.isAway(c) && this.flow!.isUsable(c)
            && belt.xOf(c) >= this.minX && belt.xOf(c) <= this.maxX);
        if (!list.length) { this._hide(); return; }
        const card = list.reduce((a, b) => Math.abs(belt.xOf(b)) < Math.abs(belt.xOf(a)) ? b : a);
        this._target = card;
        this._ghost?.setItem(card.item, false);
        if (this._ghost) this._ghost.node.active = false; // HandHint bật khi tay ấn xuống
        this.hand!.pointA = card.node;
        this.hand!.node.active = true;
    }

    private _hide(): void {
        this._target = null;
        if (this.hand) this._set(this.hand.node, false);
    }

    private _set(n: Node | null, on: boolean): void {
        if (n && n.active !== on) n.active = on;
    }
}
