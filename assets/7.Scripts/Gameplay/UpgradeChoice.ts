import { _decorator, CCInteger, Node, SpriteFrame, Vec2 } from 'cc';
import { UpgradeLevel } from './UpgradeLevel';
const { ccclass, property } = _decorator;

/** Một thứ đổi khi chọn thẻ, và đổi sang level nào. */
@ccclass('LevelTarget')
export class LevelTarget {
    @property({ type: UpgradeLevel, tooltip: 'Thứ sẽ đổi (LookLevel, PropertyLevel)' })
    target: UpgradeLevel | null = null;

    @property({ type: CCInteger, tooltip: 'Đổi sang level này. LookLevel: 0 = lúc đầu. PropertyLevel: 1 = ảnh con đầu tiên' })
    level = 1;
}

/** Nội dung một thẻ: tên, hình, và những gì đổi khi chọn thẻ đó. */
@ccclass('UpgradeChoice')
export class UpgradeChoice {
    @property({ tooltip: 'Tên trên thẻ' })
    label = '';

    @property({ type: SpriteFrame, tooltip: 'Hình chính, tự co vừa khít Icon Box của thẻ' })
    icon: SpriteFrame | null = null;

    @property({ tooltip: 'Phóng to / thu nhỏ hình so với cỡ vừa khít' })
    iconScale = 1;

    @property({ tooltip: 'Lệch hình so với tâm Icon Box (đơn vị UI)' })
    iconOffset = new Vec2(0, 0);

    @property({ type: [SpriteFrame], tooltip: 'Hình phụ (ví dụ mic cạnh loa) theo thẻ đã chọn ở mốc trước: phần tử 0 = thẻ trái, 1 = thẻ phải. Thiếu thì dùng phần tử cuối, trống = không có' })
    accents: SpriteFrame[] = [];

    @property({ type: [LevelTarget], tooltip: 'Những gì đổi khi chọn thẻ này' })
    levels: LevelTarget[] = [];

    @property({ type: [Node], tooltip: 'Node tắt đi khi chọn thẻ này (ví dụ nhà, xe khi lên sân khấu)' })
    hides: Node[] = [];

    @property({ type: [Node], tooltip: 'Node bật lên khi chọn thẻ này (ví dụ đám đông ở club)' })
    shows: Node[] = [];
}

/** Một mốc tiền: đủ Price thì hiện popup 2 thẻ. */
@ccclass('UpgradeMilestone')
export class UpgradeMilestone {
    @property({ tooltip: 'Tiêu đề popup' })
    title = '';

    @property({ tooltip: 'Số tiền phải đủ (đích của thanh tiền), chọn thẻ xong thì trừ' })
    price = 0;

    @property({ type: UpgradeChoice, tooltip: 'Thẻ trái' })
    left: UpgradeChoice = new UpgradeChoice();

    @property({ type: UpgradeChoice, tooltip: 'Thẻ phải' })
    right: UpgradeChoice = new UpgradeChoice();

    @property({ min: 0, max: 255, tooltip: 'Độ trắng của nháy cả màn hình lúc biến hình (0 = không nháy)' })
    screenFlash = 0;

    @property({ min: 0, tooltip: 'Popup hiện bao lâu mà chưa chọn thì tay hướng dẫn mới hiện (giây)' })
    handDelay = 1.5;

    @property({ tooltip: 'Chọn thẻ nào cũng mở store, từ đó chạm đâu cũng ra store (mốc cuối)' })
    toStore = false;
}
