import { _decorator, Component } from 'cc';
const { ccclass } = _decorator;

/**
 * Lớp gốc cho mọi thứ nâng level được bằng nút (ảnh property, skin Spine).
 * ButtonManager chỉ cần remaining và levelUp(); lớp con lo phần hiển thị.
 */
@ccclass('UpgradeLevel')
export class UpgradeLevel extends Component {
    /** Level hiện tại (0 = chưa có / chưa mở). */
    get level(): number { return 0; }

    /** Level tối đa. */
    get maxLevel(): number { return 0; }

    /** Số level còn nâng được. */
    get remaining(): number { return Math.max(0, this.maxLevel - this.level); }

    /** Nâng 1 level. Đã tối đa thì trả về false. */
    levelUp(): boolean { return false; }

    /** Nâng thẳng lên level tối đa (lớp con nên override để chỉ chạy 1 FX). Đã tối đa thì trả về false. */
    levelUpMax(): boolean {
        let ok = false;
        while (this.remaining > 0 && this.levelUp()) ok = true;
        return ok;
    }
}
