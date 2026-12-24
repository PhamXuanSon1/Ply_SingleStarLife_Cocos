import { _decorator, AudioClip, Component } from 'cc';
import { Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { LevelTag } from './LevelTag';
import { UpgradeLevel } from './UpgradeLevel';
const { ccclass, property, menu } = _decorator;

/** Thắng: nâng cùng lúc mọi thứ trong Targets (xe, nhà, nền, sân, quần áo, loa), mỗi thứ 1 level, và đổi nhãn level. */
@ccclass('UpgradeAll')
@menu('Gameplay/UpgradeAll')
export class UpgradeAll extends Component {
    @property({ type: [UpgradeLevel], tooltip: 'Những thứ được nâng khi thắng' })
    targets: UpgradeLevel[] = [];

    @property({ type: LevelTag, tooltip: 'Nhãn level trên đầu nhân vật' })
    levelTag: LevelTag | null = null;

    @property({ type: AudioClip, tooltip: 'Tiếng nâng cấp' })
    clip: AudioClip | null = null;

    play(): void {
        this.targets.forEach(t => t && t.levelUp());
        this.levelTag?.setLevel(1);
        Ply_SoundManager.Ins?.playClip(this.clip);
    }
}
