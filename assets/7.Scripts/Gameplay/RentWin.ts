import { _decorator, Component, Node } from 'cc';
import { FxType, Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { ui } from '../Manager/UI';
import { CharacterManager } from './CharacterManager';
import { Economy } from './Economy';
import { HomeMakeover } from './HomeMakeover';
import { Landlord } from './Landlord';
import { MoneyBurstFx } from './MoneyBurstFx';
const { ccclass, property, menu } = _decorator;

/**
 * Đủ tiền nhà: tiền bay thẳng vào chủ nhà → cười tươi → cúi chào, rời đi → garage thành biệt thự
 * → ui.onWin() hiện mục tiêu mới (UI.win: BUY THE SUPER CAR), từ đó chạm đâu cũng ra store.
 */
@ccclass('RentWin')
@menu('Gameplay/RentWin')
export class RentWin extends Component {
    @property({ type: MoneyBurstFx, tooltip: 'Tiền bay' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: Economy, tooltip: 'Tiền bị trừ hết khi trả' })
    economy: Economy | null = null;

    @property({ type: Landlord, tooltip: 'Chủ nhà' })
    landlord: Landlord | null = null;

    @property({ type: CharacterManager, tooltip: 'Rabbit tự rap ăn mừng sau khi biến hình' })
    character: CharacterManager | null = null;

    @property({ type: Node, tooltip: 'Tiền bay ra từ đây (thanh mục tiêu)' })
    payFrom: Node | null = null;

    @property({ type: Node, tooltip: 'Tiền bay tới đây (ngực chủ nhà)' })
    payTo: Node | null = null;

    @property({ tooltip: 'Số tờ tiền bay sang' })
    bills = 36;

    @property({ min: 0, tooltip: 'Tiền tuôn ra trong bao lâu (giây)' })
    payTime = 0.7;

    @property({ min: 0, tooltip: 'Cười bao lâu (tính từ tờ đầu tiên tới nơi) thì cúi chào (giây)' })
    happyTime = 1;

    @property({ type: [Node], tooltip: 'Tắt khi chủ nhà cúi chào (đồng hồ, thanh mục tiêu)' })
    hides: Node[] = [];

    @property({ type: HomeMakeover, tooltip: 'Biến hình, chạy lúc chủ nhà quay lưng đi' })
    makeover: HomeMakeover | null = null;

    @property({ min: 0, tooltip: 'Biến hình xong bao lâu thì hiện mục tiêu mới (giây)' })
    goalDelay = 1.5;

    private _received = false;

    play(): void {
        Ply_SoundManager.Ins?.playFxOneShot(FxType.CoinAppear);
        this.economy?.spend(this.economy.cash);
        if (this.payFrom && this.payTo) this.moneyFx?.stream(this.payFrom, this.payTo, this.bills, this.payTime, this._onArrive);
    }

    private _onArrive = (): void => {
        if (this._received) return;
        this._received = true;
        Ply_SoundManager.Ins?.playFxOneShot(FxType.PayCard);
        this.landlord?.receive();
        this.scheduleOnce(() => {
            this.hides.forEach(n => n && (n.active = false));
            this.landlord?.leave(this._onLeave);
        }, this.happyTime);
    };

    private _onLeave = (): void => {
        this.makeover?.play();
        if (this.character) this.character.autoSing = true;
        this.scheduleOnce(() => ui.onWin(), this.goalDelay);
    };
}
