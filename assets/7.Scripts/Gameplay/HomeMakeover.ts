import { _decorator, AudioClip, CCInteger, Component } from 'cc';
import { Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { LevelTag } from './LevelTag';
import { ScreenFlash } from './ScreenFlash';
import { UpgradeLevel } from './UpgradeLevel';
const { ccclass, property, menu } = _decorator;

/** Một thứ được đổi, và đổi sang level nào. */
@ccclass('LevelTarget')
export class LevelTarget {
    @property({ type: UpgradeLevel, tooltip: 'Thứ sẽ đổi (LookLevel, PropertyLevel)' })
    target: UpgradeLevel | null = null;

    @property({ type: CCInteger, tooltip: 'Đổi sang level này. LookLevel: 0 = lúc đầu. PropertyLevel: 1 = ảnh con đầu tiên' })
    level = 1;
}

/** Biến hình cả khung cảnh trong một lần nháy trắng: nhà, nền, hồ bơi, xe máy, loa, bộ đồ, mic. */
@ccclass('HomeMakeover')
@menu('Gameplay/HomeMakeover')
export class HomeMakeover extends Component {
    @property({ type: [LevelTarget], tooltip: 'Những thứ đổi cùng lúc' })
    levels: LevelTarget[] = [];

    @property({ type: LevelTag, tooltip: 'Nhãn level trên đầu nhân vật' })
    levelTag: LevelTag | null = null;

    @property({ type: CCInteger, tooltip: 'Phần tử của LevelTag.levels / titles sau khi biến hình' })
    tagLevel = 1;

    @property({ type: ScreenFlash, tooltip: 'Nháy trắng cả màn hình, đổi cảnh ở đỉnh nháy' })
    flash: ScreenFlash | null = null;

    @property({ min: 0, max: 255, tooltip: 'Độ trắng của nháy' })
    flashPeak = 230;

    @property({ type: AudioClip, tooltip: 'Tiếng biến hình' })
    clip: AudioClip | null = null;

    play(): void {
        Ply_SoundManager.Ins?.playClip(this.clip);
        if (this.flash) this.flash.play(this.flashPeak, this._apply);
        else this._apply();
    }

    private _apply = (): void => {
        this.levels.forEach(l => l?.target?.setLevel(l.level));
        this.levelTag?.setLevel(this.tagLevel);
    };
}
