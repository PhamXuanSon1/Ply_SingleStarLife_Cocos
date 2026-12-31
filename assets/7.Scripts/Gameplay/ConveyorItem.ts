import { _decorator, CCInteger, Node, SpriteFrame, Vec2 } from 'cc';
import { UpgradeLevel } from './UpgradeLevel';
const { ccclass, property } = _decorator;

/** Một thứ bị thay khi chọn món: đưa Target về đúng level này. */
@ccclass('ItemEffect')
export class ItemEffect {
    @property({ type: UpgradeLevel, tooltip: 'Bộ đồ, mic (LookLevel) hoặc loa, nhà, nền, sân, xe (PropertyLevel)' })
    target: UpgradeLevel | null = null;

    @property({ type: CCInteger, tooltip: 'Level của Target sau khi chọn món. PropertyLevel: 0 = trống, 1 = ảnh con đầu tiên. LookLevel: số thứ tự trong Outfits / level mic' })
    level = 0;
}

/** Một món trên băng chuyền: hình thẻ, giá và những gì được thay khi chọn. Đồ xịn và đồ cũ / rác đều là lựa chọn như nhau. */
@ccclass('ConveyorItem')
export class ConveyorItem {
    @property({ tooltip: 'Giá. Đủ tiền mới lấy được thẻ, lấy thì trừ tiền' })
    price = 0;

    @property({ type: SpriteFrame, tooltip: 'Hình món (nên dùng sprite vật đã có trong scene để không thêm ảnh vào build)' })
    icon: SpriteFrame | null = null;

    @property({ type: SpriteFrame, tooltip: 'Nền thẻ' })
    frame: SpriteFrame | null = null;

    @property({ tooltip: 'Phóng to / thu nhỏ so với cỡ vừa khít Icon Box của thẻ (1 = vừa khít)' })
    iconScale = 1;

    @property({ tooltip: 'Lệch hình so với tâm Icon Box (đơn vị UI)' })
    iconOffset = new Vec2(0, 0);

    @property({ type: [ItemEffect], tooltip: 'Những thứ được thay (bộ loa = loa + mic, nhà = nhà + nền + sân). Target đầu tiên = nhóm của món (đồ, âm thanh, nhà, xe, sân)' })
    effects: ItemEffect[] = [];

    @property({ type: Node, tooltip: 'Thẻ bay tới node này rồi mới thay (nhân vật, loa, nhà). Để trống = tại chỗ thả' })
    flyTo: Node | null = null;

    /** Nhóm của món. */
    get group(): UpgradeLevel | null { return this.effects[0]?.target || null; }

    /** Món đang được mặc / đặt trong scene. */
    get inUse(): boolean { return this.effects.length > 0 && this.effects.every(e => !e.target || e.target.level === e.level); }

    apply(): void { this.effects.forEach(e => e.target?.setLevel(e.level)); }
}
