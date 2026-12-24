import { _decorator, Enum } from 'cc';
import { CharacterLook } from './CharacterLook';
import { UpgradeLevel } from './UpgradeLevel';
const { ccclass, property, menu } = _decorator;

export enum LookTrack { Outfit, Mic }
Enum(LookTrack);

/** Nối một đường ngoại hình của CharacterLook (bộ đồ hoặc mic) vào thẻ lựa chọn như một UpgradeLevel. Level 0 = lúc đầu. */
@ccclass('LookLevel')
@menu('Gameplay/LookLevel')
export class LookLevel extends UpgradeLevel {
    @property({ type: CharacterLook, tooltip: 'Ngoại hình nhân vật' })
    look: CharacterLook | null = null;

    @property({ type: LookTrack, tooltip: 'Đường nâng cấp' })
    track = LookTrack.Outfit;

    get level(): number {
        if (!this.look) return 0;
        return this.track === LookTrack.Outfit ? this.look.outfitLevel : this.look.micLevel;
    }

    setLevel(target: number): boolean {
        if (!this.look) return false;
        return this.track === LookTrack.Outfit ? this.look.setOutfit(target) : this.look.setMic(target);
    }
}
