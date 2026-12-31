import { _decorator, Component, Node, Tween, tween, UIOpacity, Vec3 } from 'cc';
import { FxType, Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { ChoiceCard } from './ChoiceCard';
import { ChoiceHand } from './ChoiceHand';
const { ccclass, property, menu } = _decorator;

/**
 * Popup chọn 1 trong 2 thẻ: nền tối, tiêu đề, 2 thẻ, tay hướng dẫn.
 * Tay nhấp lần lượt các thẻ trong Hand Cards (chỉ 1 thẻ thì chỉ vào thẻ đó).
 * Thẻ chỉ nhận bấm sau Tap Guard, để người đang chạm liên tục không chọn nhầm.
 * Gắn lên node luôn bật; Content (nền tối, tiêu đề, thẻ, tay) là node con để tắt sẵn.
 */
@ccclass('ChoicePopup')
@menu('Gameplay/ChoicePopup')
export class ChoicePopup extends Component {
    @property({ type: Node, tooltip: 'Node chứa mọi thứ của popup, để tắt sẵn' })
    content: Node | null = null;

    @property({ type: UIOpacity, tooltip: 'Lớp nền tối' })
    dim: UIOpacity | null = null;

    @property({ min: 0, max: 255, tooltip: 'Độ tối của nền' })
    dimOpacity = 175;

    @property({ type: UIOpacity, tooltip: 'Tiêu đề. Để trống = không có' })
    title: UIOpacity | null = null;

    @property({ type: [ChoiceCard], tooltip: 'Thẻ trái, thẻ phải' })
    cards: ChoiceCard[] = [];

    @property({ type: ChoiceHand, tooltip: 'Tay hướng dẫn' })
    hand: ChoiceHand | null = null;

    @property({ type: [ChoiceCard], tooltip: 'Các thẻ tay chỉ vào, lần lượt' })
    handCards: ChoiceCard[] = [];

    @property({ min: 0, tooltip: 'Popup hiện xong bao lâu thì tay hiện (giây)' })
    handDelay = 0;

    @property({ min: 0.05, tooltip: 'Thời gian hiện ra (giây)' })
    inTime = 0.35;

    @property({ min: 0, tooltip: 'Popup bắt đầu hiện bao lâu thì thẻ mới nhận bấm (giây)' })
    tapGuard = 0.4;

    @property({ min: 0.05, tooltip: 'Thời gian đóng (giây)' })
    outTime = 0.22;

    /** Bấm một thẻ: 0 = trái, 1 = phải. */
    onPick: ((index: number) => void) | null = null;

    private _titleScale = new Vec3(1, 1, 1);

    onLoad(): void {
        if (this.title) this._titleScale.set(this.title.node.scale);
        this.cards.forEach((c, i) => c.onClick = () => this._pick(i));
        if (this.content) this.content.active = false;
    }

    open(): void {
        if (!this.content) return;
        this.content.active = true;
        this._fade(this.dim, 0, this.dimOpacity, this.inTime * 0.6);
        if (this.title) {
            const n = this.title.node, b = this._titleScale;
            this._fade(this.title, 0, 255, this.inTime * 0.4);
            n.setScale(b.x * 0.5, b.y * 0.5, b.z);
            tween(n).to(this.inTime, { scale: b }, { easing: 'backOut' }).start();
        }
        this.cards.forEach((c, i) => c.show(this.inTime, i * 0.08));
        this.scheduleOnce(this._unlock, this.tapGuard);
        this.hand?.play(this.handCards.map(c => c.node), this.inTime + this.handDelay);
        Ply_SoundManager.Ins?.playFxOneShot(FxType.PopupOpen);
    }

    /** Thẻ được chọn phóng lên rồi tan, thẻ kia thu lại. onPick chạy ngay trong handler bấm. */
    private _pick(picked: number): void {
        this.hand?.stop();
        this.cards.forEach((c, i) => c.hide(i === picked, this.outTime));
        this._fade(this.dim, this.dimOpacity, 0, this.outTime);
        this._fade(this.title, 255, 0, this.outTime * 0.6);
        this.scheduleOnce(this._hide, this.outTime + 0.05);
        this.onPick?.(picked);
    }

    private _unlock(): void {
        this.cards.forEach(c => c.interactable = true);
    }

    private _hide(): void {
        if (this.content) this.content.active = false;
    }

    private _fade(op: UIOpacity | null, from: number, to: number, time: number): void {
        if (!op) return;
        Tween.stopAllByTarget(op);
        op.opacity = from;
        tween(op).to(time, { opacity: to }).start();
    }
}
