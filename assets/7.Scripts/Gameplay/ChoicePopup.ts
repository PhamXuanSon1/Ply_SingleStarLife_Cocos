import { _decorator, Component, Label, Node, Tween, tween, UIOpacity, Vec3 } from 'cc';
import { FxType, Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { ChoiceCard } from './ChoiceCard';
import { ChoiceHand } from './ChoiceHand';
import { UpgradeMilestone } from './UpgradeChoice';
const { ccclass, property, menu } = _decorator;

/**
 * Popup chọn 1 trong 2 thẻ: nền tối, tiêu đề, 2 thẻ, tay hướng dẫn nhấp lần lượt 2 thẻ.
 * Thẻ chỉ nhận bấm sau Tap Guard, để người đang chạm liên tục kiếm tiền không chọn nhầm.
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

    @property({ type: Label, tooltip: 'Tiêu đề' })
    title: Label | null = null;

    @property({ type: [ChoiceCard], tooltip: 'Thẻ trái, thẻ phải' })
    cards: ChoiceCard[] = [];

    @property({ type: ChoiceHand, tooltip: 'Tay hướng dẫn' })
    hand: ChoiceHand | null = null;

    @property({ min: 0.05, tooltip: 'Thời gian hiện ra (giây)' })
    inTime = 0.35;

    @property({ min: 0, tooltip: 'Popup bắt đầu hiện bao lâu thì thẻ mới nhận bấm (giây)' })
    tapGuard = 0.7;

    @property({ min: 0.05, tooltip: 'Thời gian đóng (giây)' })
    outTime = 0.22;

    /** Bấm một thẻ: 0 = trái, 1 = phải. */
    onPick: ((index: number) => void) | null = null;

    private _titleScale = new Vec3(1, 1, 1);

    onLoad(): void {
        if (this.title) this._titleScale.set(this.title.node.scale);
        this.cards.forEach((c, i) => c.onClick = () => this.onPick?.(i));
        if (this.content) this.content.active = false;
    }

    /** accentIndex: thẻ đã chọn ở mốc trước, chọn hình phụ của thẻ (UpgradeChoice.accents). */
    open(m: UpgradeMilestone, accentIndex: number): void {
        if (!this.content) return;
        this.unschedule(this._hide);
        this.content.active = true;
        this._fade(this.dim, 0, this.dimOpacity, this.inTime * 0.6);
        if (this.title) {
            this.title.string = m.title;
            const n = this.title.node, b = this._titleScale;
            this._fade(n.getComponent(UIOpacity), 0, 255, this.inTime * 0.4);
            Tween.stopAllByTarget(n);
            n.setScale(b.x * 0.5, b.y * 0.5, b.z);
            tween(n).to(this.inTime, { scale: b }, { easing: 'backOut' }).start();
        }
        this.cards.forEach((c, i) => c.show(i === 0 ? m.left : m.right, accentIndex, this.inTime, i * 0.08));
        this.scheduleOnce(this._unlock, this.tapGuard);
        this.hand?.play(this.cards.map(c => c.node), this.inTime + m.handDelay);
        Ply_SoundManager.Ins?.playFxOneShot(FxType.PopupOpen);
    }

    /** Đóng: thẻ được chọn phóng lên rồi tan, thẻ kia thu lại. */
    close(picked: number): void {
        this.unschedule(this._unlock);
        this.hand?.stop();
        this.cards.forEach((c, i) => c.hide(i === picked, this.outTime));
        this._fade(this.dim, this.dimOpacity, 0, this.outTime);
        if (this.title) this._fade(this.title.node.getComponent(UIOpacity), 255, 0, this.outTime * 0.6);
        this.scheduleOnce(this._hide, this.outTime + 0.05);
    }

    private _unlock(): void {
        this.cards.forEach(c => c.interactable = true);
    }

    private _hide(): void {
        if (this.content) this.content.active = false;
    }

    private _fade(op: UIOpacity | null | undefined, from: number, to: number, time: number): void {
        if (!op) return;
        Tween.stopAllByTarget(op);
        op.opacity = from;
        tween(op).to(time, { opacity: to }).start();
    }
}
