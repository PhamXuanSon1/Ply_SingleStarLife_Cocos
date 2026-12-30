import { _decorator, Component, Vec2, Vec3 } from 'cc';
const { ccclass, property, menu } = _decorator;

/**
 * Lắc node quanh vị trí / góc đặt trong scene: đèn quét (góc), đốm sáng trôi (vị trí), đám đông nhún (Bounce).
 * Chạy lại từ đầu mỗi lần node bật.
 */
@ccclass('WaveMotion')
@menu('Gameplay/WaveMotion')
export class WaveMotion extends Component {
    @property({ tooltip: 'Bật: nhún 0 → 1 → 0 theo nhịp (|sin|, chạm đáy thì nảy lên ngay). Tắt: lắc đều hai phía (sin)' })
    bounce = false;

    @property({ min: 0.05, tooltip: 'Thời gian một nhịp nhún / một vòng lắc (giây)' })
    period = 1;

    @property({ tooltip: 'Trễ nhịp (giây), để các node không lắc giống hệt nhau' })
    lag = 0;

    @property({ tooltip: 'Biên độ dịch chuyển' })
    move = new Vec2(0, 0);

    @property({ tooltip: 'Biên độ xoay (độ)' })
    angle = 0;

    @property({ tooltip: 'Lúc bật: trượt vào từ điểm lệch này' })
    enterFrom = new Vec2(0, 0);

    @property({ min: 0, tooltip: 'Thời gian trượt vào (giây). 0 = không trượt' })
    enterTime = 0;

    private _pos = new Vec3();
    private _angle = 0;
    private _time = 0;

    onLoad(): void {
        this._pos.set(this.node.position);
        this._angle = this.node.angle;
    }

    onEnable(): void {
        this._time = 0;
        this._apply();
    }

    update(dt: number): void {
        this._time += dt;
        this._apply();
    }

    private _apply(): void {
        const phase = Math.PI * (this._time - this.lag) / this.period;
        const w = this.bounce ? Math.abs(Math.sin(phase)) : Math.sin(phase * 2);
        const left = this._time < this.enterTime ? Math.pow(1 - this._time / this.enterTime, 3) : 0;
        this.node.setPosition(
            this._pos.x + this.move.x * w + this.enterFrom.x * left,
            this._pos.y + this.move.y * w + this.enterFrom.y * left,
            this._pos.z);
        if (this.angle !== 0) this.node.angle = this._angle + this.angle * w;
    }
}
