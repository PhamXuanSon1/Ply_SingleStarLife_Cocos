import { _decorator, CCFloat, Component } from 'cc';
import { FxType, Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { ui } from '../Manager/UI';
import { ChoicePopup } from './ChoicePopup';
import { Economy } from './Economy';
import { LevelTag } from './LevelTag';
import { MoneyBurstFx } from './MoneyBurstFx';
import { ScreenFlash } from './ScreenFlash';
import { StoreRedirect } from './StoreRedirect';
import { UpgradeChoice, UpgradeMilestone } from './UpgradeChoice';
const { ccclass, property, menu } = _decorator;

/**
 * Nâng cấp theo mốc tiền: thanh tiền đầy tới Price của mốc hiện tại thì khoá chạm, hiện popup 2 thẻ.
 * Chọn thẻ: trừ tiền, popup đóng, biến hình ngay theo thẻ, thu nhập tăng, thanh tiền chạy tới mốc kế.
 * Mốc có To Store: chọn thẻ nào cũng mở store, popup giữ nguyên và từ đó chạm đâu cũng ra store.
 */
@ccclass('UpgradeShop')
@menu('Gameplay/UpgradeShop')
export class UpgradeShop extends Component {
    @property({ type: Economy, tooltip: 'Tiền' })
    economy: Economy | null = null;

    @property({ type: ChoicePopup, tooltip: 'Popup 2 thẻ' })
    popup: ChoicePopup | null = null;

    @property({ type: MoneyBurstFx, tooltip: 'Khoá chạm màn hình trong lúc popup hiện' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: StoreRedirect, tooltip: 'Bật "chạm đâu cũng ra store" sau khi chọn ở mốc cuối' })
    redirect: StoreRedirect | null = null;

    @property({ type: ScreenFlash, tooltip: 'Nháy trắng cả màn hình lúc biến hình' })
    flash: ScreenFlash | null = null;

    @property({ type: LevelTag, tooltip: 'Nhãn level trên đầu nhân vật' })
    levelTag: LevelTag | null = null;

    @property({ type: [UpgradeMilestone], tooltip: 'Các mốc, theo thứ tự' })
    milestones: UpgradeMilestone[] = [];

    @property({ type: [CCFloat], tooltip: 'Hệ số thu nhập theo số lần đã nâng (phần tử 0 = lúc đầu). Thiếu thì dùng phần tử cuối' })
    incomeMultipliers: number[] = [1, 2.5, 6, 10];

    @property({ min: 0, tooltip: 'Thanh tiền đầy bao lâu thì popup hiện (giây)' })
    popupDelay = 0.35;

    private _index = 0;
    private _choosing = false;
    /** Thẻ đã chọn ở mốc trước (0 trái, 1 phải). */
    private _lastPick = 0;

    start(): void {
        if (this.popup) this.popup.onPick = this._onPick;
        this._nextGoal();
    }

    update(): void {
        if (this._choosing || !this.economy?.full) return;
        this._choosing = true;
        this.economy.paused = true;
        if (this.moneyFx) this.moneyFx.inputLocked = true;
        this.scheduleOnce(this._open, this.popupDelay);
    }

    private _open(): void {
        const m = this.milestones[this._index];
        this.popup?.open(m, this._lastPick);
    }

    /** Chạy ngay trong handler bấm thẻ, để openStore còn nằm trong thao tác chạm của người chơi. */
    private _onPick = (pick: number): void => {
        const m = this.milestones[this._index];
        if (m.toStore) {
            this.redirect?.arm();
            ui.openStore();
            return;
        }
        const choice = pick === 0 ? m.left : m.right;
        this.popup?.close(pick);
        this.economy?.spend(m.price);
        Ply_SoundManager.Ins?.playFxOneShot(FxType.PayCard);
        this._lastPick = pick;
        this._index++;
        this._nextGoal();
        if (this.flash && m.screenFlash > 0) this.flash.play(m.screenFlash, () => this._transform(choice));
        else this._transform(choice);

        this._choosing = false;
        if (this.economy) this.economy.paused = false;
        if (this.moneyFx) this.moneyFx.inputLocked = false;
    };

    private _transform(choice: UpgradeChoice): void {
        choice.hides.forEach(n => n && (n.active = false));
        choice.shows.forEach(n => n && (n.active = true));
        choice.levels.forEach(l => l?.target?.setLevel(l.level));
        this.levelTag?.setLevel(this._index);
    }

    private _nextGoal(): void {
        if (!this.economy) return;
        const m = this.incomeMultipliers;
        if (m.length) this.economy.incomeMultiplier = m[Math.min(this._index, m.length - 1)];
        this.economy.goal = this.milestones[this._index]?.price ?? 0;
    }
}
