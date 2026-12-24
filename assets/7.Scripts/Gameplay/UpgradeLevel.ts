import { _decorator, Component } from 'cc';
const { ccclass } = _decorator;

/**
 * Lớp gốc cho mọi thứ đổi được theo thẻ lựa chọn (ảnh property, skin Spine).
 * UpgradeShop chỉ gọi setLevel(); lớp con lo phần hiển thị.
 */
@ccclass('UpgradeLevel')
export class UpgradeLevel extends Component {
    /** Level hiện tại. */
    get level(): number { return 0; }

    /** Đổi thẳng sang level `target`. Không đổi được (trùng, ngoài khoảng) thì trả về false. */
    setLevel(target: number): boolean { return false; }
}
