import { _decorator, Component, Node } from 'cc';
import { CashPopup } from './CashPopup';
import { Economy } from './Economy';
import { FrenzyBar } from './FrenzyBar';
import { FrenzyFx } from './FrenzyFx';
import { LoseSequence } from './LoseSequence';
import { MoneyBurstFx } from './MoneyBurstFx';
import { RunClock } from './RunClock';
import { TapMeter } from './TapMeter';
import { WinSequence } from './WinSequence';
const { ccclass, property, menu } = _decorator;

export enum RunPhase { Intro, Tapping, Frenzy, Result }

/**
 * Luật chơi: kiếm Goal tiền trong Time Limit giây, đồng hồ chạy từ lần chạm đầu.
 * - Mỗi lần chạm: cộng tiền (chạm càng nhanh càng nhiều) và nạp thanh Frenzy; không chạm thì thanh tụt dần.
 * - Thanh đầy → Frenzy State: nhân vật tự rap, thu nhập x Frenzy Multiplier, thanh tụt theo thời gian Frenzy.
 *   Đồng hồ chính vẫn chạy, nên Frenzy không dài hơn thời gian còn lại.
 * - Hết Frenzy mà đủ tiền → thắng. Chưa đủ thì chạm tiếp; hết giờ mà chưa đủ → thua.
 */
@ccclass('FrenzyGame')
@menu('Gameplay/FrenzyGame')
export class FrenzyGame extends Component {
    @property({ tooltip: 'Số tiền phải kiếm' })
    goal = 10000;

    @property({ min: 1, tooltip: 'Thời gian chơi (giây)' })
    timeLimit = 10;

    @property({ min: 0, max: 1, tooltip: 'Mỗi lần chạm nạp bao nhiêu phần thanh Frenzy (0.05 = 20 lần chạm)' })
    chargePerTap = 0.05;

    @property({ min: 0, tooltip: 'Thanh Frenzy tụt mỗi giây (phần của thanh)' })
    chargeDecay = 0.05;

    @property({ min: 0.5, tooltip: 'Thời gian Frenzy (giây)' })
    frenzyTime = 4;

    @property({ min: 1, tooltip: 'Hệ số thu nhập trong Frenzy' })
    frenzyMultiplier = 5;

    @property({ type: TapMeter, tooltip: 'Tốc độ chạm' })
    meter: TapMeter | null = null;

    @property({ type: Economy, tooltip: 'Tiền' })
    economy: Economy | null = null;

    @property({ type: MoneyBurstFx, tooltip: 'Vị trí chạm, khoá chạm khi hết màn' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: CashPopup, tooltip: 'Chữ +$ mỗi lần chạm' })
    cashPopup: CashPopup | null = null;

    @property({ type: FrenzyBar, tooltip: 'Thanh Frenzy' })
    bar: FrenzyBar | null = null;

    @property({ type: FrenzyFx, tooltip: 'Hiệu ứng Frenzy' })
    fx: FrenzyFx | null = null;

    @property({ type: RunClock, tooltip: 'Đồng hồ chính' })
    clock: RunClock | null = null;

    @property({ type: WinSequence, tooltip: 'Màn thắng' })
    win: WinSequence | null = null;

    @property({ type: LoseSequence, tooltip: 'Màn thua' })
    lose: LoseSequence | null = null;

    @property({ type: [Node], tooltip: 'HUD ẩn khi hết màn (thanh Frenzy, đồng hồ)' })
    runHud: Node[] = [];

    private _phase = RunPhase.Intro;
    private _timeLeft = 0;
    private _frenzyLeft = 0;
    private _frenzyLength = 1;
    private _charge = 0;

    get phase(): RunPhase { return this._phase; }

    protected start(): void {
        this._timeLeft = this.timeLimit;
        this.clock?.setTime(this._timeLeft);
        if (this.meter) this.meter.onTap = () => this._onTap();
    }

    private _onTap(): void {
        if (this._phase === RunPhase.Result || !this.economy || !this.meter) return;
        if (this._phase === RunPhase.Intro) this._phase = RunPhase.Tapping;
        const frenzy = this._phase === RunPhase.Frenzy;
        const speed = this.meter.speed;
        const amount = this.economy.earnTap();
        if (this.moneyFx) this.cashPopup?.show(amount, this.moneyFx.pressPosition, speed, frenzy);
        this.bar?.bump(speed);
        if (frenzy) return;
        this._charge = Math.min(1, this._charge + this.chargePerTap);
        if (this._charge >= 1) this._startFrenzy();
    }

    protected update(dt: number): void {
        if (this._phase !== RunPhase.Tapping && this._phase !== RunPhase.Frenzy) return;
        this._timeLeft -= dt;
        this.clock?.setTime(this._timeLeft);
        if (this._phase === RunPhase.Frenzy) {
            this._frenzyLeft -= dt;
            this.fx?.setTime(this._frenzyLeft);
            if (this.bar) this.bar.value = Math.max(0, this._frenzyLeft / this._frenzyLength);
            if (this._frenzyLeft > 0) return;
            this._endFrenzy();
        } else {
            this._charge = Math.max(0, this._charge - this.chargeDecay * dt);
            if (this.bar) this.bar.value = this._charge;
        }
        const missing = this.goal - (this.economy ? this.economy.cash : 0);
        if (missing <= 0) this._finish(true, 0);
        else if (this._timeLeft <= 0) this._finish(false, missing);
    }

    private _startFrenzy(): void {
        if (this._timeLeft <= 0) return;
        this._phase = RunPhase.Frenzy;
        this._frenzyLeft = this._frenzyLength = Math.min(this.frenzyTime, this._timeLeft);
        if (this.economy) this.economy.incomeMultiplier = this.frenzyMultiplier;
        if (this.meter) this.meter.autoRap = true;
        if (this.bar) this.bar.burning = true;
        this.fx?.begin(this.frenzyMultiplier);
        this.fx?.setTime(this._frenzyLeft);
    }

    private _endFrenzy(): void {
        this._phase = RunPhase.Tapping;
        this._charge = 0;
        if (this.economy) this.economy.incomeMultiplier = 1;
        if (this.meter) this.meter.autoRap = false;
        if (this.bar) this.bar.burning = false;
        this.fx?.end();
    }

    private _finish(won: boolean, missing: number): void {
        this._phase = RunPhase.Result;
        if (this.moneyFx) this.moneyFx.inputLocked = true;
        this.runHud.forEach(n => n && (n.active = false));
        if (won) this.win?.play();
        else this.lose?.play(missing);
    }
}
