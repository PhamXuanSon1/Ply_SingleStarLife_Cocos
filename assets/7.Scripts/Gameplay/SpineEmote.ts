import { _decorator, Component, sp } from 'cc';
const { ccclass, property, menu, requireComponent } = _decorator;

/** Giữ một biểu cảm (animation 1 khung như emote/smile) ở track 1, đè lên animation nền của Skeleton cùng node. */
@ccclass('SpineEmote')
@menu('Gameplay/SpineEmote')
@requireComponent(sp.Skeleton)
export class SpineEmote extends Component {
    @property({ tooltip: 'Tên animation biểu cảm' })
    emote = 'emote/smile';

    start(): void {
        this.getComponent(sp.Skeleton)!.setAnimation(1, this.emote, true);
    }
}
