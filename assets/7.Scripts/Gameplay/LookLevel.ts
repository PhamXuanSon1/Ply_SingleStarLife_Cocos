import { _decorator, Enum } from 'cc';
import { CharacterLook } from './CharacterLook';
import { UpgradeLevel } from './UpgradeLevel';
const { ccclass, property, menu } = _decorator;

export enum LookTrack { Outfit, Mic }
Enum(LookTrack);

/** Nối một đường ngoại hình của CharacterLook (bộ đồ hoặc mic) vào nút nâng cấp như một UpgradeLevel. */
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

    get maxLevel(): number {
        if (!this.look) return 0;
        return this.track === LookTrack.Outfit ? this.look.outfits.length - 1 : this.look.micLevels - 1;
    }

    levelUp(): boolean {
        if (!this.look || this.remaining <= 0) return false;
        const next = this.level + 1;
        return this.track === LookTrack.Outfit ? this.look.setOutfit(next) : this.look.setMic(next);
    }
}
