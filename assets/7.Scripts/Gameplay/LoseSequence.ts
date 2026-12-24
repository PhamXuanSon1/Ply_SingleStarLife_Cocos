import { _decorator, Component, Label, Node } from 'cc';
import { ui } from '../Manager/UI';
import { CharacterManager } from './CharacterManager';
import { formatCash } from './Economy';
const { ccclass, property, menu } = _decorator;

/**
 * Thua: nhân vật thất vọng, chữ SO CLOSE! + số tiền còn thiếu; sau Retry Delay giây thì ui.onLose() hiện màn TRY AGAIN
 * (UI.fail): từ đó chạm đâu cũng ra store. Xe, nhà… giữ nguyên trạng thái cũ.
 */
@ccclass('LoseSequence')
@menu('Gameplay/LoseSequence')
export class LoseSequence extends Component {
    @property({ type: CharacterManager, tooltip: 'Nhân vật' })
    character: CharacterManager | null = null;

    @property({ type: Node, tooltip: 'Nhóm chữ SO CLOSE! + số tiền thiếu (có PopIn). Để tắt sẵn' })
    title: Node | null = null;

    @property({ type: Label, tooltip: 'Chữ số tiền còn thiếu' })
    missingLabel: Label | null = null;

    @property({ tooltip: 'Mẫu chữ, {0} = số tiền còn thiếu' })
    missingFormat = '${0} SHORT!';

    @property({ min: 0, tooltip: 'Sau bao lâu thì hiện màn TRY AGAIN (giây)' })
    retryDelay = 1.8;

    play(missing: number): void {
        this.character?.disappoint();
        if (this.missingLabel) this.missingLabel.string = this.missingFormat.replace('{0}', () => formatCash(Math.ceil(missing)));
        if (this.title) this.title.active = true;
        this.scheduleOnce(() => ui.onLose(), this.retryDelay);
    }
}
