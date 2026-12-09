import { _decorator, Button, Component, Enum } from 'cc';
import { FxType, Ply_SoundManager } from '../Manager/Ply_SoundManager';
const { ccclass, property, menu, requireComponent } = _decorator;

/** Phát một FX khi bấm Button trên cùng node (game gốc: mọi nút phát SE_BUTTON_2). */
@ccclass('ButtonSound')
@menu('Gameplay/ButtonSound')
@requireComponent(Button)
export class ButtonSound extends Component {
    @property({ type: Enum(FxType), tooltip: 'FX phát khi bấm' })
    fx: FxType = FxType.ButtonClick;

    onEnable(): void {
        this.node.on(Button.EventType.CLICK, this._onClick, this);
    }

    onDisable(): void {
        this.node.off(Button.EventType.CLICK, this._onClick, this);
    }

    private _onClick(): void {
        Ply_SoundManager.Ins?.playFxOneShot(this.fx);
    }
}
