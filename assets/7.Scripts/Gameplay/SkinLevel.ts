import { _decorator, CCString } from 'cc';
import { SpineCharacter } from './SpineCharacter';
import { SpineFlash } from './SpineFlash';
import { UpgradeLevel } from './UpgradeLevel';
const { ccclass, property, menu } = _decorator;

/**
 * Level của một nhóm skin Spine (mic, clothes, hat, jewelry…): mỗi skin trong danh sách là một level.
 * - Values có giá trị: chỉ chơi đúng các skin đó theo thứ tự, skin đầu là skin lúc bắt đầu (ví dụ 0, 1, 3).
 * - Values trống: chơi mọi skin của nhóm theo thứ tự trong Spine, bắt đầu từ skin đang chọn trên SpineCharacter.
 * Skin không có trong Spine bị bỏ qua.
 */
@ccclass('SkinLevel')
@menu('Gameplay/SkinLevel')
export class SkinLevel extends UpgradeLevel {
    @property({ type: SpineCharacter, tooltip: 'SpineCharacter của nhân vật' })
    character: SpineCharacter | null = null;

    @property({ tooltip: 'Nhóm skin trong Spine (thư mục): mic, clothes, hat, jewelry…' })
    category = '';

    @property({ type: [CCString], tooltip: 'Các skin được chơi theo thứ tự, skin đầu = lúc bắt đầu (ví dụ 0, 1, 3). Trống = mọi skin trong Spine, bắt đầu từ skin đang chọn trên SpineCharacter' })
    values: string[] = [];

    @property({ type: SpineFlash, tooltip: 'Nháy trắng nhân vật khi đổi skin. Để trống = đổi ngay' })
    flash: SpineFlash | null = null;

    private _options: string[] | null = null;
    private _level = 0;

    get level(): number { this._init(); return this._level; }
    get maxLevel(): number { this._init(); return this._options!.length; }

    /** Giá trị skin của level hiện tại ('' nếu chưa có). */
    get value(): string { this._init(); return this._level > 0 ? this._options![this._level - 1] : ''; }

    levelUp(): boolean {
        return this._goTo(this.level + 1);
    }

    levelUpMax(): boolean {
        return this._goTo(this.maxLevel);
    }

    /** Đổi thẳng sang level `target` (1 lần flash). */
    private _goTo(target: number): boolean {
        if (target <= this.level || target > this.maxLevel) return false;
        this._level = target;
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
        const all = c ? c.getPartOptions(this.category) : [];
        const picked = this.values.filter(v => all.indexOf(v) >= 0);
        this._options = picked.length ? picked : all;
        if (c && picked.length) c.setPart(this.category, picked[0]);
        const cur = c ? c.getPart(this.category) : null;
        this._level = cur !== null ? this._options.indexOf(cur) + 1 : 0;
    }
}
