import { _decorator, Component, sp } from 'cc';
import { CharacterManager } from './CharacterManager';
const { ccclass, property, menu } = _decorator;

/**
 * Bạn gái nhảy theo nhân vật: nhân vật đang hát (CharacterManager.isSinging) thì chơi Sing Anim, không hát thì Idle Anim.
 * Chỉ đổi animation khi trạng thái đổi, hoặc khi một bạn gái vừa hiện ra (lên level) thì đặt ngay đúng trạng thái.
 */
@ccclass('GirlfriendDance')
@menu('Gameplay/GirlfriendDance')
export class GirlfriendDance extends Component {
    @property({ type: CharacterManager, tooltip: 'Nhân vật chính (đọc isSinging)' })
    character: CharacterManager | null = null;

    @property({ type: [sp.Skeleton], tooltip: 'Spine các bạn gái' })
    skeletons: sp.Skeleton[] = [];

    @property({ tooltip: 'Animation khi nhân vật hát' })
    singAnim = 'dance';

    @property({ tooltip: 'Animation khi nhân vật không hát' })
    idleAnim = 'idle';

    private _applied = new Map<sp.Skeleton, string>();

    update(): void {
        const anim = this.character?.isSinging ? this.singAnim : this.idleAnim;
        for (const sk of this.skeletons) {
            if (!sk || !sk.node.activeInHierarchy) {
                if (sk) this._applied.delete(sk);
                continue;
            }
            if (this._applied.get(sk) === anim) continue;
            this._applied.set(sk, anim);
            sk.setAnimation(0, anim, true);
        }
    }
}
