import { _decorator } from 'cc';
import { Economy } from './Economy';
import { UpgradeLevel } from './UpgradeLevel';
const { ccclass, property, menu } = _decorator;

/**
 * Skill của nhân vật (Vocal Tone, Dance…). Như game gốc (ProductConfig nhóm 4), skill không đổi hình:
 * mỗi level cộng thêm % tiền khi giữ chạm (tap) và % tiền tự tăng (idle) vào Economy.
 */
@ccclass('SkillLevel')
@menu('Gameplay/SkillLevel')
export class SkillLevel extends UpgradeLevel {
    @property({ type: Economy, tooltip: 'Nhận phần thưởng % tiền' })
    economy: Economy | null = null;

    @property({ tooltip: 'Tên hiển thị (Vocal Tone, Dance…)' })
    skillName = '';

    @property({ tooltip: 'Level lúc bắt đầu (gốc 1)' })
    startLevel = 1;

    @property({ tooltip: 'Level tối đa trong playable' })
    max = 4;

    @property({ tooltip: 'Thêm vào tiền khi giữ chạm mỗi level (0.03 = +3%, gốc growTapRate)' })
    tapBonus = 0.03;

    @property({ tooltip: 'Thêm vào tiền tự tăng mỗi level (0.03 = +3%, gốc growPassRate)' })
    idleBonus = 0.03;

    private _level = 0;

    get level(): number { return this._level; }
    get maxLevel(): number { return Math.max(0, this.max); }

    onLoad(): void {
        this._level = Math.min(this.maxLevel, Math.max(0, this.startLevel));
    }

    levelUp(): boolean {
        if (this.remaining <= 0) return false;
        this._level++;
        if (this.economy) {
            this.economy.tapBonus += this.tapBonus;
            this.economy.idleBonus += this.idleBonus;
        }
        return true;
    }
}
