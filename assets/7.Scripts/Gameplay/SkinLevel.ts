import { _decorator } from 'cc';
import { SpineCharacter } from './SpineCharacter';
import { SpineFlash } from './SpineFlash';
import { UpgradeLevel } from './UpgradeLevel';
const { ccclass, property, menu } = _decorator;

/**
 * Level của một nhóm skin Spine (mic, clothes, hat, jewelry…): mỗi giá trị skin trong nhóm là một level,
 * theo thứ tự trong file Spine. Danh sách giá trị đọc từ Spine, không ghi cứng.
 * Ví dụ mic có 1, 2, 3 và bắt đầu ở 1 → level 1/3, còn 2 lần nâng.
 */
@ccclass('SkinLevel')
@menu('Gameplay/SkinLevel')
export class SkinLevel extends UpgradeLevel {
    @property({ type: SpineCharacter, tooltip: 'SpineCharacter của nhân vật' })
    character: SpineCharacter | null = null;

    @property({ tooltip: 'Nhóm skin trong Spine (thư mục): mic, clothes, hat, jewelry…' })
    category = '';

    @property({ tooltip: 'Giá trị skin lúc bắt đầu (ví dụ "0" cho jewelry). Để trống = giữ giá trị đang chọn trên SpineCharacter' })
    startValue = '';

    @property({ type: SpineFlash, tooltip: 'Nháy trắng nhân vật khi đổi skin. Để trống = đổi ngay' })
    flash: SpineFlash | null = null;

    private _options: string[] | null = null;
    private _level = 0;

    get level(): number { this._init(); return this._level; }
    get maxLevel(): number { this._init(); return this._options!.length; }

    /** Giá trị skin của level hiện tại ('' nếu chưa có). */
    get value(): string { this._init(); return this._level > 0 ? this._options![this._level - 1] : ''; }

    levelUp(): boolean {
        if (this.remaining <= 0) return false;
        this._level++;
        const value = this.value;
        const apply = () => this.character?.setPart(this.category, value);
        if (this.flash) this.flash.play(apply);
        else apply();
        return true;
    }

    start(): void {
        this._init();
    }

    /** Đọc danh sách giá trị từ Spine lần đầu cần (sau onLoad của SpineCharacter). */
    private _init(): void {
        if (this._options) return;
        const c = this.character;
        this._options = c ? c.getPartOptions(this.category) : [];
        if (c && this.startValue) c.setPart(this.category, this.startValue);
        const cur = c ? c.getPart(this.category) : null;
        this._level = cur !== null ? this._options.indexOf(cur) + 1 : 0;
    }
}
