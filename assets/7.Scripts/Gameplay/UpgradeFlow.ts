import { _decorator, CCFloat, CCInteger, Component, Label, Node, Tween, tween, UIOpacity, v3, Vec3 } from 'cc';
import { FxType, Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { ConveyorBelt, ConveyorPick } from './ConveyorBelt';
import { ConveyorCard } from './ConveyorCard';
import { ConveyorDrag } from './ConveyorDrag';
import { ConveyorItem } from './ConveyorItem';
import { Economy } from './Economy';
import { LevelTag } from './LevelTag';
import { MoneyBurstFx } from './MoneyBurstFx';
import { SupercarFinale } from './SupercarFinale';
import { UpgradeBurstFx } from './UpgradeBurstFx';
import { UpgradeLevel } from './UpgradeLevel';
const { ccclass, property, menu } = _decorator;

/**
 * Luồng chính: chia món cho băng chuyền và áp món được chọn (kéo thả hoặc chạm).
 * - Mỗi món là một lựa chọn tự do: chọn bộ đồ nào thì mặc bộ đó, chọn nhà nào thì ở nhà đó, đồ cũ / rác cũng lấy được và thay món đang có.
 * - Băng xen kẽ đồ xịn và đồ cũ / rác. Không món nào có 2 thẻ cùng lúc, món đang dùng và đồ xịn đã mua thì không ra nữa
 *   (đồ xịn bị đồ cũ thay mất thì ra lại).
 * - Kiếm tiền bằng cách giữ / chạm (Economy, MoneyBurstFx). Chưa đủ tiền thì thẻ trắng đen, đủ tiền thì có màu và lấy được.
 * - Lần đầu (hướng dẫn) đồ xịn chỉ lấy được món đầu của Goods (áo khoác đỏ); vừa đủ tiền thì khoá giữ chạm để người chơi kéo thẻ.
 * - Đồ xịn: level nhảy, thu nhập tăng, đủ Goods To Finish món thì chạy SupercarFinale. Đồ cũ / rác: hiện "TRASH!", level giữ nguyên.
 */
@ccclass('UpgradeFlow')
@menu('Gameplay/UpgradeFlow')
export class UpgradeFlow extends Component {
    @property({ type: ConveyorBelt, tooltip: 'Băng chuyền' })
    belt: ConveyorBelt | null = null;

    @property({ type: ConveyorDrag, tooltip: 'Kéo thả thẻ' })
    drag: ConveyorDrag | null = null;

    @property({ type: [ConveyorItem], tooltip: 'Đồ xịn. Món đầu tiên = món trong hướng dẫn (áo khoác đỏ), các món sau ra băng theo thứ tự này' })
    goods: ConveyorItem[] = [];

    @property({ type: CCInteger, min: 1, tooltip: 'Lấy đủ chừng này món đồ xịn thì vào màn cuối (siêu xe)' })
    goodsToFinish = 7;

    @property({ type: [ConveyorItem], tooltip: 'Đồ cũ / rác chạy xen giữa đồ xịn. Lấy được, thay món đang có' })
    junk: ConveyorItem[] = [];

    @property({ type: CCInteger, tooltip: 'Tối đa bao nhiêu thẻ đồ xịn trên băng cùng lúc, còn lại là đồ cũ / rác' })
    maxGoods = 3;

    @property({ tooltip: 'Thẻ còn chọn được khi vị trí ngang từ đây (mép trái, đơn vị UI)' })
    reachMinX = -480;

    @property({ tooltip: 'Thẻ còn chọn được khi vị trí ngang tới đây (mép phải, đơn vị UI)' })
    reachMaxX = 430;

    @property({ type: LevelTag, tooltip: 'Nhãn level trên đầu nhân vật' })
    levelTag: LevelTag | null = null;

    @property({ type: Economy, tooltip: 'Tiền' })
    economy: Economy | null = null;

    @property({ type: [CCFloat], tooltip: 'Hệ số thu nhập theo số đồ xịn đã lấy (phần tử 0 = lúc đầu). Thiếu thì dùng phần tử cuối' })
    incomeMultipliers: number[] = [1, 3, 8, 14, 20];

    @property({ type: UpgradeBurstFx, tooltip: 'Hiệu ứng loé sáng chỗ được nâng cấp' })
    burst: UpgradeBurstFx | null = null;

    @property({ type: MoneyBurstFx, tooltip: 'Khoá giữ chạm khi đủ tiền mua món đầu tiên (hướng dẫn kéo thẻ)' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: Label, tooltip: 'Chữ hiện khi lấy đồ cũ / rác (để tắt sẵn)' })
    trashText: Label | null = null;

    @property({ tooltip: 'Tốc độ băng chuyền trước khi mua món đầu tiên (nhân với Speed)' })
    tutorialSpeed = 0.6;

    @property({ tooltip: 'Tốc độ băng chuyền khi đang hướng dẫn kéo món đầu tiên (nhân với Speed)' })
    dragTutorialSpeed = 0.4;

    @property({ type: SupercarFinale, tooltip: 'Màn cuối' })
    finale: SupercarFinale | null = null;

    @property({ min: 0, tooltip: 'Chờ hiệu ứng nâng cấp cuối xong rồi mới vào màn cuối (giây)' })
    finaleDelay = 1.2;

    /** Đồ xịn đã mua, không ra băng nữa. */
    private _bought = new Set<ConveyorItem>();
    /** Món đã trả tiền, thẻ đang bay. */
    private _flying = new Set<ConveyorItem>();
    /** Lần mua đồ xịn gần nhất của mỗi nhóm. */
    private _groupBought = new Map<UpgradeLevel | null, number>();
    private _accepted = 0;
    private _applied = 0;
    private _dealt = 0;
    /** Lần chia gần nhất của mỗi món, để món lâu chưa ra được ra trước. */
    private _lastDealt = new Map<ConveyorItem, number>();

    /** Chưa mua món đầu tiên. */
    get inTutorial(): boolean { return this._accepted === 0; }
    /** Đã lấy đủ đồ xịn. */
    get finished(): boolean { return this._accepted >= this.goodsToFinish; }
    /** Có đồ xịn đang đưa ra mà đủ tiền mua. */
    get canBuy(): boolean { return this._offers().some(it => (!this.inTutorial || it === this._tutorialItem) && this._affords(it)); }

    start(): void {
        this._applyIncome();
        if (!this.belt || !this.drag) return;
        this.belt.provider = (card, x) => this._deal(card, x);
        this.belt.speedScale = this.tutorialSpeed;
        this.belt.fill();
        this.drag.canGrab = c => this.isUsable(c);
        this.drag.onDropped = c => this._drop(c);
        this.drag.onGrabbed = () => Ply_SoundManager.Ins?.playFxOneShot(FxType.ButtonClick);
        this.drag.onDenied = () => Ply_SoundManager.Ins?.playFxOneShot(FxType.PopupClose);
    }

    update(): void {
        this._refreshLocks();
        // Hướng dẫn: vừa đủ tiền mua món đầu tiên thì khoá giữ chạm, chỉ còn việc kéo thẻ
        if (this.inTutorial && this.canBuy && this.moneyFx && !this.moneyFx.inputLocked) {
            this.moneyFx.inputLocked = true;
            this._offerFirst();
        }
        this._keepInReach();
    }

    /** Thẻ lấy được: đủ tiền. Trước khi mua món đầu tiên thì đồ xịn chỉ lấy được món đó, đang hướng dẫn kéo thì đồ cũ cũng không. */
    isUsable(card: ConveyorCard): boolean {
        if (!card.item || !this._affords(card.item)) return false;
        return !this.inTutorial || card.item === this._tutorialItem || (card.isJunk && !this.canBuy);
    }

    /** Bắt đầu hướng dẫn kéo: băng chạy chậm lại, và chắc chắn có thẻ món đầu tiên ở giữa màn hình. */
    private _offerFirst(): void {
        const belt = this.belt;
        if (!belt) return;
        belt.speedScale = this.dragTutorialSpeed;
        const middle = (c: ConveyorCard) => Math.abs(belt.xOf(c) - belt.spacing / 2) <= belt.spacing * 1.4;
        if (!belt.cards.some(c => c.item === this._tutorialItem && middle(c))) this._bring(this._tutorialItem!);
    }

    /** Đủ tiền mua mà mọi món mua được đều đang khuất ngoài màn hình thì đưa một món vào giữa, để không phải chờ băng quay hết vòng. */
    private _keepInReach(): void {
        const belt = this.belt;
        if (!belt || this.inTutorial || this.finished || this.drag?.dragging) return;
        const items = this._offers().filter(it => this._affords(it));
        if (!items.length) return;
        const seen = (c: ConveyorCard) => belt.xOf(c) >= this.reachMinX && belt.xOf(c) <= this.reachMaxX;
        if (belt.cards.some(c => items.includes(c.item!) && seen(c))) return;
        const must = this._mustOffer();
        this._bring(items.includes(must) ? must : items.reduce((a, b) => b.price > a.price ? b : a));
    }

    /** Đưa món vào thẻ gần giữa màn hình nhất (ưu tiên thay đồ cũ). Thẻ khác đang giữ món đó thì đổi chỗ, để không có 2 thẻ giống nhau. */
    private _bring(item: ConveyorItem): void {
        const belt = this.belt!;
        const onBelt = belt.cards.filter(c => !belt.isAway(c));
        if (!onBelt.length) return;
        const off = (c: ConveyorCard) => Math.abs(belt.xOf(c) - belt.spacing / 2) + (c.isJunk ? 0 : belt.spacing);
        const card = onBelt.reduce((a, b) => off(b) < off(a) ? b : a);
        const old = card.item, junk = card.isJunk;
        belt.cards.find(c => c.item === item)?.swapItem(old, junk);
        card.swapItem(item, false);
        this._refreshLocks();
    }

    private _affords(item: ConveyorItem): boolean {
        return !!this.economy && this.economy.cash >= item.price;
    }

    private get _tutorialItem(): ConveyorItem | null { return this.goods[0] || null; }

    /** Đồ xịn đang được đưa ra. */
    private _offers(): ConveyorItem[] {
        return this.goods.filter(it => !this._bought.has(it) && !it.inUse);
    }

    /**
     * Món mới cho thẻ ở vị trí x, không trùng món nào đang có trên băng (kể cả thẻ đang bị kéo).
     * Đồ xịn khi còn chỗ (maxGoods) và không nằm sát đồ xịn khác, trừ khi trên băng đã đủ đồ cũ.
     */
    private _deal(card: ConveyorCard, x: number): ConveyorPick {
        const belt = this.belt!;
        const others = belt.cards.filter(c => c !== card && c.item);
        const goods = others.filter(c => !c.isJunk);
        const free = (list: ConveyorItem[]) => list.filter(it => !others.some(c => c.item === it));
        const offers = free(this._offers());
        const nextToGood = goods.some(c => Math.abs(belt.xOf(c) - x) < belt.spacing * 1.5);
        const enoughJunk = others.length - goods.length >= belt.slotCount - this.maxGoods;
        const trash = free(this.junk).filter(it => !it.inUse && !this._flying.has(it));
        const wantJunk = goods.length >= this.maxGoods || (nextToGood && !enoughJunk);
        const junk = !offers.length || (wantJunk && trash.length > 0);
        const item = junk ? this._oldest(trash) : this._nextGood(offers, goods);
        if (item) this._lastDealt.set(item, ++this._dealt);
        return { item, junk };
    }

    /** Món phải luôn có trên băng: món rẻ nhất của nhóm lâu chưa mua nhất, để đồ, xe, loa, nhà lần lượt được thay chứ không chỉ quần áo. */
    private _mustOffer(): ConveyorItem {
        if (this.inTutorial) return this._tutorialItem!;
        const at = (it: ConveyorItem) => this._groupBought.get(it.group) || 0;
        return this._offers().reduce((a, b) => at(b) < at(a) || (at(b) === at(a) && b.price < a.price) ? b : a);
    }

    /** Đồ xịn cho thẻ mới: món phải có trước, rồi tới món lâu chưa ra, mỗi nhóm tối đa 2 thẻ. */
    private _nextGood(free: ConveyorItem[], goods: ConveyorCard[]): ConveyorItem | null {
        const must = this._mustOffer();
        if (free.includes(must)) return must;
        const varied = free.filter(it => goods.filter(c => c.item!.group === it.group).length < 2);
        return this._oldest(varied.length ? varied : free);
    }

    /** Món lâu chưa ra nhất (bằng nhau thì theo thứ tự trong danh sách). */
    private _oldest(items: ConveyorItem[]): ConveyorItem | null {
        const at = (it: ConveyorItem) => this._lastDealt.get(it) || 0;
        return items.length ? items.reduce((a, b) => at(b) < at(a) ? b : a) : null;
    }

    private _drop(card: ConveyorCard): void {
        const item = card.item!, junk = card.isJunk;
        if (!this.economy?.trySpend(item.price)) {
            card.shake();
            this.drag!.returnCard(card);
            return;
        }
        this._flying.add(item);
        if (!junk) {
            if (this.inTutorial) this._endTutorial();
            this._bought.add(item);
            this._groupBought.set(item.group, ++this._accepted);
            if (this.finished) this.drag!.locked = true;
        }
        this.drag!.flyTo(card, item.flyTo, () => this._apply(item, junk));
    }

    private _apply(item: ConveyorItem, junk: boolean): void {
        this._flying.delete(item);
        const had = Array.from(this._bought).filter(it => it.inUse);
        item.apply();
        const sound = Ply_SoundManager.Ins;
        if (junk) {
            had.forEach(it => { if (!it.inUse) this._bought.delete(it); }); // bị đồ cũ thay mất: cho mua lại
            sound?.playFxOneShot(FxType.PopupClose);
            if (item.flyTo) this._showTrash(item.flyTo);
            return;
        }
        this._applied++;
        this._applyIncome();
        this.levelTag?.setLevel(this._applied);
        if (item.flyTo) this.burst?.play(item.flyTo.worldPosition);
        sound?.playFxOneShot(FxType.PayCard);
        sound?.playFxOneShot(FxType.CoinAppear);
        if (this._applied === this.goodsToFinish) this.scheduleOnce(() => this._startFinale(), this.finaleDelay);
    }

    private _startFinale(): void {
        this.drag?.cancel();
        this.finale?.play();
    }

    private _endTutorial(): void {
        if (this.belt) this.belt.speedScale = 1;
        if (this.moneyFx) this.moneyFx.inputLocked = false;
    }

    private _showTrash(at: Node): void {
        const n = this.trashText?.node;
        if (!n) return;
        const op = n.getComponent(UIOpacity) || n.addComponent(UIOpacity);
        Tween.stopAllByTarget(n);
        Tween.stopAllByTarget(op);
        n.active = true;
        n.setWorldPosition(at.worldPosition);
        n.setPosition(n.position.x, n.position.y, 0);
        n.setScale(0.4, 0.4, 1);
        op.opacity = 255;
        tween(n).to(0.2, { scale: Vec3.ONE }, { easing: 'backOut' }).by(0.6, { position: v3(0, 70, 0) }).start();
        tween(op).delay(0.55).to(0.25, { opacity: 0 }).call(() => { n.active = false; }).start();
    }

    /** Màn cuối tự lo thẻ siêu xe nên không đụng tới. */
    private _refreshLocks(): void {
        // Thẻ đang kéo hoặc đang bay thì giữ nguyên
        this.belt?.cards.forEach(c => { if (!this.belt!.isAway(c) && c.item !== this.finale?.car) c.setLocked(!!c.item && !this.isUsable(c)); });
    }

    private _applyIncome(): void {
        const m = this.incomeMultipliers;
        if (this.economy && m.length) this.economy.incomeMultiplier = m[Math.min(this._applied, m.length - 1)];
    }
}
