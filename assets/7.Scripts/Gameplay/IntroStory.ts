import { _decorator, AudioClip, Component, Node, sp, Tween, tween, UIOpacity, v3, Vec3 } from 'cc';
import { pc } from '../Manager/PointerController';
import { Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { CharacterManager } from './CharacterManager';
import { ChoicePopup } from './ChoicePopup';
import { Economy } from './Economy';
import { HoldTutorial } from './HoldTutorial';
import { MoneyBurstFx } from './MoneyBurstFx';
import { SpineActor } from './SpineActor';
import { SpineCharacter } from './SpineCharacter';
const { ccclass, property, menu } = _decorator;

/**
 * Cảnh mở đầu, tự chạy: người yêu cũ đẩy Rabbit ngã, cười khẩy "YOU'RE TOO BROKE!", quay lưng bỏ đi, popup CRY / GET RICH hiện ngay.
 * Chọn thẻ nào cũng vào màn HOLD TO RAP; chọn CRY thì Rabbit ngồi khóc một lúc rồi mới đứng dậy.
 * Trong lúc này khoá chạm, dừng thu nhập, tắt CharacterManager và các node Gameplay Nodes.
 */
@ccclass('IntroStory')
@menu('Gameplay/IntroStory')
export class IntroStory extends Component {
    @property({ type: SpineCharacter, tooltip: 'Spine của Rabbit' })
    rabbit: SpineCharacter | null = null;

    @property({ type: SpineActor, tooltip: 'Dáng của Rabbit: "fall" (ngồi bệt)' })
    rabbitActor: SpineActor | null = null;

    @property({ type: CharacterManager, tooltip: 'Bật lại khi vào gameplay. Để tắt (enabled) sẵn trong scene' })
    rabbitManager: CharacterManager | null = null;

    @property({ type: sp.Skeleton, tooltip: 'Spine người yêu cũ (node con của Ex)' })
    ex: sp.Skeleton | null = null;

    @property({ type: SpineActor, tooltip: 'Dáng của người yêu cũ: "push", "stepA", "stepB"' })
    exActor: SpineActor | null = null;

    @property({ type: Node, tooltip: 'Bong bóng thoại' })
    bubble: Node | null = null;

    @property({ type: UIOpacity, tooltip: 'Bụi lúc Rabbit chạm đất, để tắt sẵn' })
    dust: UIOpacity | null = null;

    @property({ type: [UIOpacity], tooltip: 'Giọt nước mắt khi chọn CRY, để tắt sẵn' })
    tears: UIOpacity[] = [];

    @property({ type: ChoicePopup, tooltip: 'Popup CRY / GET RICH' })
    popup: ChoicePopup | null = null;

    @property({ type: Economy })
    economy: Economy | null = null;

    @property({ type: MoneyBurstFx })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: HoldTutorial, tooltip: 'Hướng dẫn HOLD TO RAP, chạy khi vào gameplay' })
    tutorial: HoldTutorial | null = null;

    @property({ type: [Node], tooltip: 'Node của gameplay (loa, dây mic, nhãn level, nút nâng cấp, thanh frenzy): tắt trong cảnh mở đầu' })
    gameplayNodes: Node[] = [];

    @property({ type: AudioClip, tooltip: 'Tiếng ngã' })
    fallClip: AudioClip | null = null;

    @property({ tooltip: 'Rabbit trượt đi bao xa khi ngã' })
    fallSlide = new Vec3(-120, 0, 0);

    @property({ tooltip: 'Người yêu cũ đi ra khỏi màn bao xa' })
    exitMove = 950;

    @property({ min: 0, tooltip: 'Bong bóng thoại hiện bao lâu (giây)' })
    bubbleTime = 1.5;

    @property({ min: 0, tooltip: 'Quay lưng đi được bao lâu thì popup hiện (giây)' })
    popupDelay = 0.7;

    @property({ min: 0, tooltip: 'Khóc bao lâu khi chọn CRY (giây)' })
    cryTime = 1.3;

    private _home = new Vec3();
    private _step = false;

    start(): void {
        if (this.economy) this.economy.paused = true;
        if (this.moneyFx) this.moneyFx.inputLocked = true;
        this.gameplayNodes.forEach(n => n && (n.active = false));
        if (this.bubble) this.bubble.active = false;
        if (this.popup) this.popup.onPick = this._onPick;
        if (this.rabbit) this._home.set(this.rabbit.node.position);
        this.rabbit?.play('pose/surprise');
        this._exPlay('idle', 'emote/angry');
        this._play();
    }

    private _play(): void {
        const exNode = this.ex!.node;
        const x = exNode.position.x, y = exNode.position.y;
        tween(this.node)
            .delay(0.55)
            // Lấy đà rồi đẩy
            .call(() => {
                this.exActor?.to('push', -0.35, 0.18);
                tween(exNode).to(0.18, { position: v3(x + 25, y) }).to(0.1, { position: v3(x - 70, y) }, { easing: 'quadIn' })
                    .delay(0.25).to(0.35, { position: v3(x, y) }, { easing: 'quadOut' }).start();
            })
            .delay(0.18)
            .call(() => this.exActor?.to('push', 1, 0.1))
            .delay(0.09)
            .call(() => this._fall())
            .delay(0.45)
            .call(() => {
                this.exActor?.to('push', 0, 0.3);
                this._exPlay('idle-2', 'emote/happy');
                this._showBubble();
            })
            .delay(this.bubbleTime)
            .call(() => this._leave())
            .delay(this.popupDelay)
            .call(() => this.popup?.open())
            .start();
    }

    private _fall(): void {
        const n = this.rabbit!.node, h = this._home, s = this.fallSlide;
        this.rabbitActor?.to('fall', 1.12, 0.26);
        tween(n)
            .to(0.26, { position: v3(h.x + s.x, h.y + s.y) }, { easing: 'quadIn' })
            .call(() => {
                this.rabbitActor?.to('fall', 1, 0.18);
                this.rabbit?.play('pose/sad');
                this._sound(this.fallClip);
                this._puff();
            })
            .start();
    }

    private _puff(): void {
        const d = this.dust;
        if (!d) return;
        d.node.active = true;
        d.opacity = 200;
        d.node.setScale(0.5, 0.5, 1);
        tween(d.node).to(0.5, { scale: v3(1.3, 1.1, 1) }, { easing: 'quadOut' }).start();
        tween(d).to(0.5, { opacity: 0 }).call(() => d.node.active = false).start();
    }

    private _showBubble(): void {
        const b = this.bubble;
        if (!b) return;
        const s = b.scale.clone();
        b.setScale(0, 0, 1);
        b.active = true;
        tween(b).to(0.25, { scale: s }, { easing: 'backOut' }).start();
    }

    /** Quay lưng (lật ngang) rồi bước ra khỏi màn. */
    private _leave(): void {
        if (this.bubble) this.bubble.active = false;
        const n = this.ex!.node, s = n.scale, p = n.position;
        n.setScale(-s.x, s.y, s.z);
        this._exPlay('idle', 'emote/happy');
        this.schedule(this._walk, 0.2);
        this._walk();
        tween(n).to(1.5, { position: v3(p.x + this.exitMove, p.y) }).call(() => {
            this.unschedule(this._walk);
            n.parent!.active = false;
        }).start();
    }

    private _walk = (): void => {
        this._step = !this._step;
        this.exActor?.to('stepA', this._step ? 1 : 0, 0.19);
        this.exActor?.to('stepB', this._step ? 0 : 1, 0.19);
    };

    /** Chạy ngay trong handler bấm thẻ: lần chạm đầu của người chơi, bật nhạc được. Thẻ là cc.Button nên pc không tự nhận chạm này. */
    private _onPick = (index: number): void => {
        pc.firstMove();
        if (index === 0) this._cry();
        else this._standUp();
    };

    private _cry(): void {
        const n = this.rabbit!.node;
        tween(n).by(0.07, { position: v3(0, 10) }).by(0.07, { position: v3(0, -10) }).union()
            .repeat(Math.round(this.cryTime / 0.14)).start();
        this.tears.forEach((t, i) => {
            if (!t) return;
            const p = t.node.position.clone();
            t.node.active = true;
            tween(t.node).delay(i * 0.12)
                .call(() => { t.opacity = 255; t.node.setPosition(p); })
                .to(0.42, { position: v3(p.x + (i % 2 ? 70 : -70), p.y - 190) }, { easing: 'quadIn' })
                .call(() => t.opacity = 0).union().repeat(3).start();
        });
        this.scheduleOnce(this._standUp, this.cryTime);
    }

    private _standUp = (): void => {
        const n = this.rabbit!.node;
        Tween.stopAllByTarget(n);
        this.tears.forEach(t => {
            if (!t) return;
            Tween.stopAllByTarget(t.node);
            t.node.active = false;
        });
        this.rabbit?.play('pose/excited');
        this.rabbitActor?.to('fall', 0, 0.35);
        tween(n).to(0.35, { position: this._home }, { easing: 'quadOut' }).call(() => this._enterGameplay()).start();
    };

    private _enterGameplay(): void {
        if (this.rabbitActor) this.rabbitActor.enabled = false;
        if (this.rabbitManager) this.rabbitManager.enabled = true;
        this.gameplayNodes.forEach(n => n && (n.active = true));
        if (this.economy) this.economy.paused = false;
        if (this.moneyFx) this.moneyFx.inputLocked = false;
        this.tutorial?.begin();
    }

    /** Thân ở track 0, mặt (emote) ở track 1. */
    private _exPlay(body: string, face: string): void {
        this.ex?.setAnimation(0, body, true);
        this.ex?.setAnimation(1, face, true);
    }

    /** Trước lần chạm đầu trình duyệt chưa cho phát; Cocos sẽ dồn tiếng lại tới lúc chạm, nên bỏ qua. */
    private _sound(clip: AudioClip | null): void {
        if (pc && !pc.first) Ply_SoundManager.Ins?.playClip(clip);
    }
}
