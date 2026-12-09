import { _decorator, Component } from 'cc';
import { FxType, Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { CharacterManager } from './CharacterManager';
import { MoneyBurstFx } from './MoneyBurstFx';
const { ccclass, property, menu } = _decorator;

/**
 * Âm thanh khi giữ chạm: giữ → tiếng tiền lặp, thả → tiếng tiền tắt ngay.
 * Vocal đi theo animation của nhân vật: bật khi chuyển sang hát, tắt dần khi về idle
 * (nhân vật hát nốt hết vòng sau khi thả). Không gán character thì vocal theo chạm.
 * Ply_SoundManager lo phần fade.
 */
@ccclass('HoldSound')
@menu('Gameplay/HoldSound')
export class HoldSound extends Component {
    @property({ type: MoneyBurstFx, tooltip: 'Nguồn trạng thái giữ chạm' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: CharacterManager, tooltip: 'Vocal bật / tắt theo isSinging của nhân vật. Để trống = theo chạm' })
    character: CharacterManager | null = null;

    @property({ tooltip: 'Phát tiếng tiền lặp (CashLoop) trong lúc giữ' })
    playCashLoop = true;

    private _holding = false;
    private _vocal = false;

    update(): void {
        const sm = Ply_SoundManager.Ins;
        if (!sm) return;
        const holding = !!this.moneyFx?.isHolding;
        if (holding !== this._holding) {
            this._holding = holding;
            if (this.playCashLoop) {
                if (holding) sm.playLoopFx(FxType.CashLoop);
                else sm.stopFx(FxType.CashLoop);
            }
        }
        const vocal = this.character ? this.character.isSinging : holding;
        if (vocal !== this._vocal) {
            this._vocal = vocal;
            sm.setVocalActive(vocal);
        }
    }

    onDisable(): void {
        const sm = Ply_SoundManager.Ins;
        if (this._holding) sm?.stopFx(FxType.CashLoop);
        if (this._vocal) sm?.setVocalActive(false);
        this._holding = this._vocal = false;
    }
}
