import { _decorator, Component } from 'cc';
const { ccclass } = _decorator;

/**
 * Lớp gốc cho mọi thứ một món trên băng chuyền thay được (ảnh property, bộ đồ, mic): mỗi level là một lựa chọn.
 * UpgradeFlow chỉ cần level và setLevel(); lớp con lo phần hiển thị.
 */
@ccclass('UpgradeLevel')
export class UpgradeLevel extends Component {
    /** Level hiện tại (0 = lúc đầu / chưa có). */
    get level(): number { return 0; }

    /** Đổi thẳng sang một level, cao hay thấp đều được. Đang ở level đó hoặc không có level đó thì trả về false. */
    setLevel(level: number): boolean { return false; }
}
