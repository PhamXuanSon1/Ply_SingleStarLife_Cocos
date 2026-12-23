import { _decorator, Component, sp } from 'cc';
import { CharacterManager } from './CharacterManager';
const { ccclass, property, menu } = _decorator;

/**
 * Bạn gái nhảy theo nhân vật: nhân vật đang hát (CharacterManager.isSinging) thì chơi Sing Anim, không hát thì Idle Anim.
 * Chỉ đổi animation khi trạng thái đổi, hoặc khi một bạn gái vừa hiện ra / vừa đổi skeleton thì đặt ngay đúng trạng thái.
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

    @property({ tooltip: 'Thời gian chuyển mượt giữa hai animation (giây)' })
    mix = 0.2;

    update(): void {
        const anim = this.character?.isSinging ? this.singAnim : this.idleAnim;
        for (const sk of this.skeletons) {
            if (!sk || !sk.node.activeInHierarchy || !sk.skeletonData) continue;
            // So với animation đang chạy (không cache): GirlfriendStyle đổi skeleton thì animation bị xoá, sẽ đặt lại
            const cur = sk.getCurrent(0);
            if (cur && cur.animation.name === anim) continue;
            if (this.mix > 0) {
                sk.setMix(this.singAnim, this.idleAnim, this.mix);
                sk.setMix(this.idleAnim, this.singAnim, this.mix);
            }
            sk.setAnimation(0, anim, true);
        }
    }
}

