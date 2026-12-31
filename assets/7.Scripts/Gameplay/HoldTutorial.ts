import { _decorator, Component, Node } from 'cc';
import { MoneyBurstFx } from './MoneyBurstFx';
const { ccclass, property, menu } = _decorator;

/** Hướng dẫn "HOLD TO RAP": begin() thì bật các node (chữ, tay), người chơi giữ chạm lần đầu thì tắt, không hiện lại. */
@ccclass('HoldTutorial')
@menu('Gameplay/HoldTutorial')
export class HoldTutorial extends Component {
    @property({ type: MoneyBurstFx, tooltip: 'Nguồn trạng thái giữ chạm' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: [Node], tooltip: 'Chữ và tay hướng dẫn. Để tắt sẵn trong scene' })
    nodes: Node[] = [];

    private _showing = false;

    begin(): void {
        this._show(true);
    }

    update(): void {
        if (this._showing && this.moneyFx?.isHolding) this._show(false);
    }

    private _show(on: boolean): void {
        this._showing = on;
        this.nodes.forEach(n => n && (n.active = on));
    }
}
