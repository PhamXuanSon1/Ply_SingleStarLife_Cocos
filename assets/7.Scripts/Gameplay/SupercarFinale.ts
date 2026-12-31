import { _decorator, Color, Component, Node, tween, UIOpacity, v3, Vec3 } from 'cc';
import { AppLovinAnalytics } from '../Tool/AppLovinAnalytics';
import { gc } from '../Tool/GameController';
import { FxType, Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { ConveyorBelt, ConveyorPick } from './ConveyorBelt';
import { ConveyorCard } from './ConveyorCard';
import { ConveyorItem } from './ConveyorItem';
import { GameManager } from './GameManager';
import { MoneyBurstFx } from './MoneyBurstFx';
const { ccclass, property, menu } = _decorator;

/**
 * Màn cuối: băng chuyền chạy nhanh đưa thẻ siêu xe (glow vàng) ra giữa rồi dừng; mọi thứ tối đi, chỉ còn thẻ xe
 * (nổi lên Card Anchor, tia sáng xoay phía sau), chữ và tay chạm. Từ lúc tối đi, chạm bất kỳ đâu cũng mở store.
 */
@ccclass('SupercarFinale')
@menu('Gameplay/SupercarFinale')
export class SupercarFinale extends Component {
    @property({ type: ConveyorBelt, tooltip: 'Băng chuyền' })
    belt: ConveyorBelt | null = null;

    @property({ type: ConveyorItem, tooltip: 'Thẻ siêu xe (Effects không dùng)' })
    car: ConveyorItem = new ConveyorItem();

    @property({ tooltip: 'Tốc độ băng chuyền khi đưa xe ra (nhân với Speed)' })
    speedScale = 4;

    @property({ tooltip: 'Màu glow của thẻ xe trên băng chuyền' })
    glowColor = new Color(255, 205, 40, 255);

    @property({ tooltip: 'Độ lớn glow của thẻ xe trên băng chuyền' })
    glowScale = 1.5;

    @property({ type: Node, tooltip: 'Node gốc của màn cuối (lớp tối, tia sáng, chữ, tay). Để tắt sẵn' })
    layer: Node | null = null;

    @property({ type: UIOpacity, tooltip: 'Lớp tối phủ cả màn hình' })
    dim: UIOpacity | null = null;

    @property({ min: 0, max: 255, tooltip: 'Độ tối (0..255)' })
    dimOpacity = 215;

    @property({ min: 0.01, tooltip: 'Thời gian tối dần (giây)' })
    dimTime = 0.35;

    @property({ type: Node, tooltip: 'Chỗ thẻ xe nổi lên, cũng là cha của thẻ' })
    cardAnchor: Node | null = null;

    @property({ tooltip: 'Độ phóng thẻ xe khi nổi lên' })
    cardScale = 2.3;

    @property({ min: 0.01, tooltip: 'Thời gian thẻ nổi lên (giây)' })
    riseTime = 0.5;

    @property({ tooltip: 'Thẻ xe đập theo nhịp: độ phóng' })
    pulse = 1.05;

    @property({ type: Node, tooltip: 'Tia sáng xoay sau thẻ' })
    rays: Node | null = null;

    @property({ tooltip: 'Tốc độ xoay tia sáng (độ/giây)' })
    raySpin = 25;

    @property({ type: [Node], tooltip: 'Hiện (nảy ra) sau khi thẻ nổi lên: chữ' })
    pops: Node[] = [];

    @property({ type: Node, tooltip: 'Tay chạm, hiện sau cùng' })
    hand: Node | null = null;

    @property({ type: MoneyBurstFx, tooltip: 'Khoá giữ chạm khi vào màn cuối' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: GameManager, tooltip: 'Chuyển sang chế độ chạm đâu cũng ra store' })
    gameManager: GameManager | null = null;

    private _played = false;
    private _popScale: Vec3[] = [];

    onLoad(): void {
        this._popScale = this.pops.map(n => n ? n.scale.clone() : new Vec3(1, 1, 1));
        if (this.layer) this.layer.active = false;
    }

    update(dt: number): void {
        if (this.rays && this.rays.activeInHierarchy) this.rays.angle += this.raySpin * dt;
    }

    play(): void {
        const belt = this.belt;
        if (this._played || !belt) return;
        this._played = true;
        if (this.moneyFx) this.moneyFx.inputLocked = true;
        let sent = false;
        const rest = belt.provider;
        belt.speedScale = this.speedScale;
        belt.provider = (card, x): ConveyorPick => {
            if (sent && rest) return rest(card, x); // sau xe băng vẫn đầy đồ cũ
            sent = true;
            this.scheduleOnce(() => this._carOnBelt(), 0);
            return { item: this.car, junk: false };
        };
    }

    /** Thẻ xe vừa vào mép phải: glow vàng, hãm băng để xe dừng giữa. */
    private _carOnBelt(): void {
        const card = this.belt!.cards.find(c => c.item === this.car);
        if (!card) return;
        card.setLocked(false);
        card.setGlow(this.glowColor, this.glowScale);
        card.node.setSiblingIndex(card.node.parent!.children.length - 1);
        this.belt!.stopAt(card, () => this._reveal(card));
    }

    private _reveal(card: ConveyorCard): void {
        Ply_SoundManager.Ins?.playFxOneShot(FxType.PopupOpen);
        if (this.layer) this.layer.active = true;
        this.pops.forEach(n => n && n.setScale(0, 0, 1));
        if (this.hand) this.hand.active = false;
        if (this.dim) {
            this.dim.opacity = 0;
            tween(this.dim).to(this.dimTime, { opacity: this.dimOpacity }).start();
        }
        if (this.rays) {
            const s = this.rays.scale.clone();
            this.rays.setScale(0, 0, 1);
            tween(this.rays).delay(this.dimTime).to(0.4, { scale: s }, { easing: 'quadOut' }).start();
        }
        this.belt!.detach(card);
        const n = card.node;
        const p = n.worldPosition.clone();
        n.setParent(this.cardAnchor || this.node);
        n.setWorldPosition(p);
        const k = this.cardScale;
        tween(n)
            .delay(this.dimTime * 0.6)
            .to(this.riseTime, { position: new Vec3(), scale: v3(k, k, 1) }, { easing: 'backOut' })
            .call(() => this._shown(n))
            .start();
        this._armStore();
    }

    private _shown(card: Node): void {
        Ply_SoundManager.Ins?.playFxOneShot(FxType.CoinAppear);
        this.pops.forEach((n, i) => n && tween(n).delay(i * 0.12).to(0.35, { scale: this._popScale[i] }, { easing: 'backOut' }).start());
        const s = this.cardScale;
        tween(card).to(0.45, { scale: v3(s * this.pulse, s * this.pulse, 1) }, { easing: 'sineInOut' })
            .to(0.45, { scale: v3(s, s, 1) }, { easing: 'sineInOut' }).union().repeatForever().start();
        this.scheduleOnce(() => { if (this.hand) this.hand.active = true; }, 0.3);
    }

    /** Hết gameplay: báo network game đã xong, chạm bất kỳ đâu → ui.openStore (không có endcard riêng). */
    private _armStore(): void {
        this.gameManager?.storeMode();
        gc.gameEnd();
        AppLovinAnalytics.challengeSolved();
        AppLovinAnalytics.endcardShown();
    }
}
