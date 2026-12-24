import { _decorator, Component, Node } from 'cc';
import { FrenzyGame, RunPhase } from './FrenzyGame';
import { TapMeter } from './TapMeter';
const { ccclass, property, menu } = _decorator;

/**
 * Hướng dẫn chạm: trước lần chạm đầu hiện Tap Nodes (chữ TAP FAST!, tay) + Intro Nodes (chữ mục tiêu, kéo theo lớp tối).
 * Chạm rồi thì ẩn hết; đang chơi mà chạm chậm quá Slow Delay giây thì hiện lại riêng Tap Nodes.
 */
@ccclass('TapCoach')
@menu('Gameplay/TapCoach')
export class TapCoach extends Component {
    @property({ type: FrenzyGame, tooltip: 'Trạng thái màn chơi' })
    game: FrenzyGame | null = null;

    @property({ type: TapMeter, tooltip: 'Tốc độ chạm' })
    meter: TapMeter | null = null;

    @property({ type: [Node], tooltip: 'Hiện khi cần nhắc chạm (chữ TAP FAST!, tay)' })
    tapNodes: Node[] = [];

    @property({ type: [Node], tooltip: 'Chỉ hiện trước lần chạm đầu (chữ mục tiêu)' })
    introNodes: Node[] = [];

    @property({ min: 0, tooltip: 'Dưới bao nhiêu lần chạm / giây thì nhắc' })
    slowBelow = 3.5;

    @property({ min: 0, tooltip: 'Chạm chậm liên tục bao lâu thì nhắc (giây)' })
    slowDelay = 1.3;

    private _slow = 0;

    protected update(dt: number): void {
        const phase = this.game ? this.game.phase : RunPhase.Intro;
        const intro = phase === RunPhase.Intro;
        const slow = phase === RunPhase.Tapping && !!this.meter && this.meter.rate < this.slowBelow;
        this._slow = slow ? this._slow + dt : 0;
        this._show(this.introNodes, intro);
        this._show(this.tapNodes, intro || this._slow >= this.slowDelay);
    }

    private _show(nodes: Node[], on: boolean): void {
        nodes.forEach(n => n && n.active !== on && (n.active = on));
    }
}
