import { _decorator, Component, Node } from 'cc';
import { ui } from '../Manager/UI';
import { CharacterManager } from './CharacterManager';
import { FrenzyFx } from './FrenzyFx';
import { MoneyRain } from './MoneyRain';
import { UpgradeAll } from './UpgradeAll';
const { ccclass, property, menu } = _decorator;

/**
 * Thắng: chớp sáng + nâng cấp mọi thứ, nhân vật ăn mừng, mưa tiền, chữ YOU'RE ON FIRE!;
 * sau Popup Delay giây thì ui.onWin() hiện popup bạn gái (UI.win): từ đó chạm đâu cũng ra store.
 */
@ccclass('WinSequence')
@menu('Gameplay/WinSequence')
export class WinSequence extends Component {
    @property({ type: UpgradeAll, tooltip: 'Nâng cấp mọi thứ cùng lúc' })
    upgrades: UpgradeAll | null = null;

    @property({ type: CharacterManager, tooltip: 'Nhân vật' })
    character: CharacterManager | null = null;

    @property({ type: FrenzyFx, tooltip: 'Dùng chớp sáng' })
    fx: FrenzyFx | null = null;

    @property({ type: MoneyRain, tooltip: 'Mưa tiền' })
    rain: MoneyRain | null = null;

    @property({ type: Node, tooltip: "Chữ YOU'RE ON FIRE! (có PopIn). Để tắt sẵn" })
    title: Node | null = null;

    @property({ min: 0, tooltip: 'Sau bao lâu thì hiện popup bạn gái (giây)' })
    popupDelay = 2.6;

    play(): void {
        this.fx?.playFlash();
        this.upgrades?.play();
        this.character?.celebrate();
        this.rain?.play();
        if (this.title) this.title.active = true;
        this.scheduleOnce(() => ui.onWin(), this.popupDelay);
    }
}
