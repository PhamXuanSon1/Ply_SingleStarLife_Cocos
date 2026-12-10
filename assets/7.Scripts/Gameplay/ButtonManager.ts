import { _decorator, Button, Component } from 'cc';
import { FxType, Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { pc } from '../Manager/PointerController';
import { ButtonGrayFill } from './ButtonGrayFill';
import { CharacterManager } from './CharacterManager';
import { UpgradeLevel } from './UpgradeLevel';
const { ccclass, property, menu } = _decorator;

/** Một nút nâng cấp: mở sau Unlock Time giây chơi, bấm 1 lần thì nâng các mục trong danh sách. */
@ccclass('UpgradeButton')
export class UpgradeButton {
    @property({ type: Button, tooltip: 'Nút bấm' })
    button: Button | null = null;

    @property({ type: ButtonGrayFill, tooltip: 'Tuỳ chọn: phần màu của nút chạy theo thời gian chờ mở (tối đa 100%), bấm xong thì xám hẳn' })
    fill: ButtonGrayFill | null = null;

    @property({ tooltip: 'Số giây chơi để nút mở (nút đầu: tính từ lần chạm đầu tiên; nút sau: tính từ lúc bấm nút trước)' })
    unlockTime = 5;

    @property({ tooltip: 'Bật: đồng hồ mở nút chỉ chạy trong lúc nhân vật đang hát (cần gán Character trên ButtonManager)' })
    singToUnlock = false;

    @property({ tooltip: 'Chữ hướng dẫn khi nút mở (ví dụ "Get a Girlfriend")' })
    hint = '';

    @property({ min: 0, tooltip: 'Mỗi mục lên bao nhiêu level khi bấm. 0 = lên thẳng level tối đa' })
    levels = 1;

    @property({ type: [UpgradeLevel], tooltip: 'Các mục nút này nâng (PropertyLevel / SkinLevel)' })
    properties: UpgradeLevel[] = [];

    /** Đã bấm: nút xám hẳn, bấm lại không nâng gì. */
    used = false;
}

/**
 * Nút nâng cấp dưới thanh tab, mở lần lượt theo thời gian chơi (trái → phải):
 * - Nút kế tiếp (nút đầu chưa bấm) tô màu dần trong Unlock Time giây, đủ thì bấm được. Đồng hồ chỉ chạy sau lần chạm đầu;
 *   nút bật Sing To Unlock thì đồng hồ chỉ chạy trong lúc nhân vật hát.
 * - Bấm: các mục trong danh sách lên Levels level (cách nhau Step Delay), nút xám hẳn, đồng hồ của nút sau bắt đầu.
 * - Nút chưa tới lượt giữ xám.
 */
@ccclass('ButtonManager')
@menu('Gameplay/ButtonManager')
export class ButtonManager extends Component {
    @property({ type: [UpgradeButton], tooltip: 'Danh sách nút, mở theo thứ tự' })
    buttons: UpgradeButton[] = [];

    @property({ type: CharacterManager, tooltip: 'Nhân vật (isSinging) cho các nút bật Sing To Unlock' })
    character: CharacterManager | null = null;

    @property({ tooltip: 'Khoảng cách giữa hai mục đổi liên tiếp khi bấm (giây). 0 = đổi cùng lúc' })
    stepDelay = 0.25;

    private _clock = 0;

    onEnable(): void {
        // Button chặn chạm toàn cục nên PointerController không thấy: tự báo lần chạm đầu (tắt hint intro, bật nhạc)
        this.buttons.forEach((b, i) => b?.button?.node.on(Button.EventType.CLICK, () => {
            pc?.firstMove();
            this.press(i);
        }, this));
    }

    onDisable(): void {
        this.buttons.forEach(b => b?.button?.node.targetOff(this));
    }

    update(dt: number): void {
        const next = this._next;
        const running = next && pc && !pc.first && (!next.singToUnlock || !!this.character?.isSinging);
        if (running) this._clock = Math.min(next.unlockTime, this._clock + dt);
        for (const b of this.buttons) {
            if (b?.fill) b.fill.setProgress(this._progress(b));
        }
    }

    /** Nút đang tới lượt (nút đầu tiên chưa bấm). */
    private get _next(): UpgradeButton | null {
        return this.buttons.find(b => b && !b.used) || null;
    }

    /** Nút bấm được ngay (đã mở, chưa bấm). Không có thì null. */
    get readyButton(): Button | null {
        const b = this.readyEntry;
        return b ? b.button : null;
    }

    /** Mục UpgradeButton bấm được ngay (đọc hint…). Không có thì null. */
    get readyEntry(): UpgradeButton | null {
        const b = this._next;
        if (!b?.button || !b.button.node.activeInHierarchy) return null;
        return this._progress(b) >= 1 ? b : null;
    }

    /** Tiến độ mở 0..1: nút đã bấm và nút chưa tới lượt = 0. */
    private _progress(b: UpgradeButton): number {
        if (b !== this._next) return 0;
        return b.unlockTime <= 0 ? 1 : Math.min(1, this._clock / b.unlockTime);
    }

    /** Bấm nút i: đã mở thì nâng level các mục. Trả về true nếu nâng được. */
    press(i: number): boolean {
        const b = this.buttons[i];
        if (!b || b !== this.readyEntry) return false;
        b.used = true;
        this._clock = 0;
        const targets = b.properties.filter(p => p && p.remaining > 0);
        targets.forEach((p, k) => {
            const step = () => {
                if (b.levels <= 0) p.levelUpMax();
                else for (let n = 0; n < b.levels; n++) p.levelUp();
            };
            if (k === 0 || this.stepDelay <= 0) step();
            else this.scheduleOnce(step, k * this.stepDelay);
        });
        Ply_SoundManager.Ins?.playFxOneShot(FxType.PayCard);
        return true;
    }
}
