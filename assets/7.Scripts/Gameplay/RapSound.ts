import { _decorator, Component } from 'cc';
import { FxType, Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { CharacterManager } from './CharacterManager';
import { TapMeter } from './TapMeter';
const { ccclass, property, menu } = _decorator;

/**
 * Âm thanh khi rap: đang chạm liên tục / tự rap → tiếng tiền lặp, ngừng → tiếng tiền tắt ngay.
 * Vocal đi theo animation của nhân vật: bật khi chuyển sang hát, tắt dần khi về idle
 * (nhân vật hát nốt hết vòng sau khi ngừng chạm).
 * Ply_SoundManager lo phần fade.
 */
@ccclass('RapSound')
@menu('Gameplay/RapSound')
export class RapSound extends Component {
    @property({ type: TapMeter, tooltip: 'Nguồn trạng thái rap' })
    meter: TapMeter | null = null;

    @property({ type: CharacterManager, tooltip: 'Vocal bật / tắt theo isSinging của nhân vật' })
    character: CharacterManager | null = null;

    @property({ tooltip: 'Phát tiếng tiền lặp (CashLoop) trong lúc rap' })
    playCashLoop = true;

    private _rapping = false;
    private _vocal = false;

    update(): void {
        const sm = Ply_SoundManager.Ins;
        if (!sm) return;
        const rapping = !!this.meter?.isRapping;
        if (rapping !== this._rapping) {
            this._rapping = rapping;
            if (this.playCashLoop) {
                if (rapping) sm.playLoopFx(FxType.CashLoop);
                else sm.stopFx(FxType.CashLoop);
            }
        }
        const vocal = !!this.character?.isSinging;
        if (vocal !== this._vocal) {
            this._vocal = vocal;
            sm.setVocalActive(vocal);
        }
    }

    onDisable(): void {
        const sm = Ply_SoundManager.Ins;
        if (this._rapping) sm?.stopFx(FxType.CashLoop);
        if (this._vocal) sm?.setVocalActive(false);
        this._rapping = this._vocal = false;
    }
}
