import { _decorator, AudioClip, Button, Component, instantiate, Node, tween, UIOpacity, v3 } from 'cc';
import { Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { ui } from '../Manager/UI';
import { AppLovinAnalytics } from '../Tool/AppLovinAnalytics';
import { gc } from '../Tool/GameController';
import { CharacterManager } from './CharacterManager';
import { ChoicePopup } from './ChoicePopup';
import { Economy } from './Economy';
import { FrenzyMode } from './FrenzyMode';
import { MoneyBurstFx } from './MoneyBurstFx';
import { StoreRedirect } from './StoreRedirect';
import { UpgradeShop } from './UpgradeShop';
const { ccclass, property, menu } = _decorator;

/**
 * Cảnh cuối: mua biệt thự xong (UpgradeShop.onDone) thì cất nút nâng cấp, vào frenzy ngay (có mưa tiền), để người chơi rap thêm Popup Delay giây
 * và chờ hết frenzy, rồi hiện popup PICK YOUR NEW GIRLFRIEND!. Chọn 1 cô thì cô đó hiện ra đứng cạnh Rabbit,
 * Rabbit hát tiếp, nút PLAY NOW hiện, từ đó chạm đâu cũng ra store.
 */
@ccclass('GirlfriendFinale')
@menu('Gameplay/GirlfriendFinale')
export class GirlfriendFinale extends Component {
    @property({ type: UpgradeShop })
    shop: UpgradeShop | null = null;

    @property({ type: FrenzyMode })
    frenzy: FrenzyMode | null = null;

    @property({ type: Economy })
    economy: Economy | null = null;

    @property({ type: MoneyBurstFx })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: CharacterManager, tooltip: 'Rabbit, hát liên tục ở cảnh cuối' })
    character: CharacterManager | null = null;

    @property({ type: ChoicePopup, tooltip: 'Popup chọn bạn gái' })
    popup: ChoicePopup | null = null;

    @property({ type: StoreRedirect })
    redirect: StoreRedirect | null = null;

    @property({ type: [Node], tooltip: 'Bạn gái đứng cạnh Rabbit, cùng thứ tự với thẻ. Để tắt sẵn' })
    girls: Node[] = [];

    @property({ type: [Node], tooltip: 'Ẩn khi mua xong biệt thự (nút nâng cấp)' })
    hideOnDone: Node[] = [];

    @property({ type: [Node], tooltip: 'Ẩn khi popup hiện (thanh frenzy, nhãn level)' })
    hideOnPopup: Node[] = [];

    @property({ type: Button, tooltip: 'Nút PLAY NOW, để tắt sẵn' })
    cta: Button | null = null;

    @property({ type: UIOpacity, tooltip: 'Trái tim mẫu (để tắt sẵn), nhân bản ra khi bạn gái hiện' })
    heart: UIOpacity | null = null;

    @property({ tooltip: 'Số trái tim' })
    heartCount = 12;

    @property({ type: AudioClip, tooltip: 'Tiếng lúc bạn gái hiện' })
    girlClip: AudioClip | null = null;

    @property({ min: 0, tooltip: 'Mua biệt thự xong bao lâu thì popup hiện (giây). Đang frenzy thì chờ hết' })
    popupDelay = 5;

    @property({ min: 0, tooltip: 'Bạn gái hiện bao lâu thì chạm mới ra store (giây), để kịp thấy cô ấy' })
    storeDelay = 0.8;

    private _wait = -1;

    start(): void {
        if (this.shop) this.shop.onDone = () => {
            this._wait = this.popupDelay;
            this.frenzy?.trigger();
            this.hideOnDone.forEach(n => n && (n.active = false));
        };
        if (this.popup) this.popup.onPick = this._onPick;
        this.cta?.node.on(Button.EventType.CLICK, () => ui.openStore());
    }

    update(dt: number): void {
        if (this._wait < 0) return;
        this._wait = Math.max(0, this._wait - dt);
        if (this._wait > 0 || this.frenzy?.active) return;
        this._wait = -1;
        if (this.moneyFx) this.moneyFx.inputLocked = true;
        if (this.economy) this.economy.paused = true;
        if (this.frenzy) this.frenzy.enabled = false;
        this.hideOnPopup.forEach(n => n && (n.active = false));
        this.popup?.open();
    }

    private _onPick = (index: number): void => {
        if (this.character) this.character.autoSing = true;
        const girl = this.girls[index];
        if (girl) {
            const s = girl.scale.clone();
            girl.setScale(0, 0, 1);
            girl.active = true;
            tween(girl).delay(0.15).to(0.45, { scale: s }, { easing: 'backOut' }).start();
        }
        this._hearts();
        Ply_SoundManager.Ins?.playClip(this.girlClip);
        AppLovinAnalytics.challengeSolved();
        gc.gameEnd();
        this.scheduleOnce(() => {
            if (this.cta) this.cta.node.active = true;
            this.redirect?.arm();
        }, this.storeDelay);
    };

    private _hearts(): void {
        const h = this.heart;
        if (!h) return;
        for (let i = 0; i < this.heartCount; i++) {
            const n = instantiate(h.node);
            const p = h.node.position;
            n.setParent(h.node.parent);
            n.active = true;
            const op = n.getComponent(UIOpacity)!;
            const a = Math.PI * 2 * i / this.heartCount, r = 260 + Math.random() * 220;
            const s = h.node.scale.x * (0.6 + Math.random() * 0.7);
            n.setScale(0, 0, 1);
            tween(n).delay(0.2)
                .to(1.1, { position: v3(p.x + Math.cos(a) * r, p.y + Math.sin(a) * r + 160), scale: v3(s, s, 1) }, { easing: 'cubicOut' })
                .start();
            tween(op).delay(0.9).to(0.5, { opacity: 0 }).call(() => n.destroy()).start();
        }
    }
}
