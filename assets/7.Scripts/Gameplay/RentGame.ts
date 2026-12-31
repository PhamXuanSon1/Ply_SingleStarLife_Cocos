import { _decorator, Component, Node } from 'cc';
import { Economy } from './Economy';
import { IntroCutscene } from './IntroCutscene';
import { MoneyBurstFx } from './MoneyBurstFx';
import { RentLose } from './RentLose';
import { RentWin } from './RentWin';
import { RunClock } from './RunClock';
const { ccclass, property, menu } = _decorator;

export enum RentPhase { Intro, Ready, Playing, Result }

/**
 * Luật chơi: dẫn truyện → kiếm đủ Rent trong Time Limit giây → thắng (RentWin) hoặc hết giờ (RentLose).
 * Đồng hồ chạy từ lần chạm đầu tiên sau phần dẫn truyện, để người chơi kịp đọc hướng dẫn.
 */
@ccclass('RentGame')
@menu('Gameplay/RentGame')
export class RentGame extends Component {
    @property({ tooltip: 'Tiền nhà phải trả' })
    rent = 5000;

    @property({ min: 1, tooltip: 'Thời gian (giây)' })
    timeLimit = 10;

    @property({ type: IntroCutscene, tooltip: 'Phần dẫn truyện' })
    intro: IntroCutscene | null = null;

    @property({ type: Economy, tooltip: 'Tiền' })
    economy: Economy | null = null;

    @property({ type: MoneyBurstFx, tooltip: 'Trạng thái giữ chạm, khoá chạm' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: RunClock, tooltip: 'Đồng hồ đếm ngược ở đỉnh màn hình' })
    clock: RunClock | null = null;

    @property({ type: [Node], tooltip: 'Hiện khi vào gameplay (đồng hồ, thanh mục tiêu, nhãn level). Để tắt sẵn' })
    gameNodes: Node[] = [];

    @property({ type: [Node], tooltip: 'Hướng dẫn HOLD TO RAP! (chữ, tay): tắt khi chạm, hiện lại khi bỏ tay quá Idle Hint giây. Để tắt sẵn' })
    tutorial: Node[] = [];

    @property({ min: 0, tooltip: 'Bỏ tay bao lâu thì hiện lại hướng dẫn (giây)' })
    idleHint = 1.2;

    @property({ type: RentWin })
    win: RentWin | null = null;

    @property({ type: RentLose })
    lose: RentLose | null = null;

    private _phase = RentPhase.Intro;
    private _timeLeft = 0;
    private _idle = 0;

    get phase(): RentPhase { return this._phase; }

    start(): void {
        this._timeLeft = this.timeLimit;
        this.clock?.setTime(this._timeLeft);
        if (this.economy) {
            this.economy.goal = this.rent;
            this.economy.paused = true;
        }
        if (this.moneyFx) this.moneyFx.inputLocked = true;
        if (this.intro) this.intro.onDone = this._begin;
        else this._begin();
    }

    private _begin = (): void => {
        this._phase = RentPhase.Ready;
        this.gameNodes.forEach(n => n && (n.active = true));
        this._showTutorial(true);
        if (this.economy) this.economy.paused = false;
        if (this.moneyFx) this.moneyFx.inputLocked = false;
    };

    update(dt: number): void {
        if (this._phase !== RentPhase.Ready && this._phase !== RentPhase.Playing) return;
        const holding = !!this.moneyFx?.isHolding;
        if (this._phase === RentPhase.Ready) {
            if (!holding) return;
            this._phase = RentPhase.Playing;
        }
        this._idle = holding ? 0 : this._idle + dt;
        this._showTutorial(this._idle > this.idleHint);

        this._timeLeft -= dt;
        this.clock?.setTime(this._timeLeft);
        const e = this.economy;
        if (e?.full) this._finish(true);
        else if (this._timeLeft <= 0 && (!e || e.cash < e.goal)) this._finish(false);
    }

    private _finish(won: boolean): void {
        this._phase = RentPhase.Result;
        this._showTutorial(false);
        if (this.economy) this.economy.paused = true;
        if (this.moneyFx) this.moneyFx.inputLocked = true;
        if (won) this.win?.play();
        else this.lose?.play();
    }

    private _showTutorial(on: boolean): void {
        this.tutorial.forEach(n => n && n.active !== on && (n.active = on));
    }
}
