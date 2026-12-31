import { _decorator, CCString, Component, sp } from 'cc';
import { MoneyBurstFx } from './MoneyBurstFx';
import { SpineCharacter } from './SpineCharacter';
const { ccclass, property, menu } = _decorator;

/**
 * Đổi animation Spine của nhân vật theo chạm:
 * - giữ / kéo → hát; thả → hát nốt hết vòng hiện tại rồi mới về đứng im (giữ lại trước khi hết vòng thì hát tiếp);
 * - hết mỗi vòng animation thì chọn ngẫu nhiên một biến thể khác trong nhóm (idle-normal/happy/sad, sing-normal/happy/hot).
 * Trạng thái chạm lấy từ MoneyBurstFx.isHolding. HoldSound đọc isSinging để bật / tắt vocal đúng lúc đổi trạng thái.
 */
@ccclass('CharacterManager')
@menu('Gameplay/CharacterManager')
export class CharacterManager extends Component {
    @property({ type: SpineCharacter, tooltip: 'SpineCharacter của nhân vật (Character/main)' })
    character: SpineCharacter | null = null;

    @property({ type: MoneyBurstFx, tooltip: 'Nguồn trạng thái giữ chạm' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: [CCString], tooltip: 'Các animation đứng im, hết mỗi vòng đổi ngẫu nhiên' })
    idleAnims: string[] = ['idle/idle-normal', 'idle/idle-happy', 'idle/idle-sad'];

    @property({ type: [CCString], tooltip: 'Các animation hát, hết mỗi vòng đổi ngẫu nhiên' })
    singAnims: string[] = ['sing/sing-normal', 'sing/sing-happy', 'sing/sing-hot'];

    @property({ tooltip: 'Không chọn lại đúng animation vừa chạy (khi nhóm có từ 2 animation)' })
    avoidRepeat = true;

    @property({ tooltip: 'Thời gian chuyển mượt giữa hai animation bất kỳ (giây)' })
    mixDuration = 0.2;

    /** Hát liên tục không cần giữ chạm (RentWin bật sau khi biến hình). */
    autoSing = false;

    private _singing = false;
    /** Đã thả tay, chờ animation hát chạy hết vòng. */
    private _pendingIdle = false;
    private _current = '';

    /** Đang ở nhóm animation hát. */
    get isSinging(): boolean { return this._singing; }

    start(): void {
        const spine = this.character?.spine;
        if (spine) {
            const state = spine.getState();
            if (state) state.data.defaultMix = Math.max(0, this.mixDuration);
            spine.setCompleteListener(this._onComplete);
        }
        this._play(false);
    }

    onDestroy(): void {
        this.character?.spine?.setCompleteListener(null!);
    }

    update(): void {
        if (this.autoSing || this.moneyFx?.isHolding) {
            this._pendingIdle = false;
            if (!this._singing) this._play(true);
        } else if (this._singing) {
            this._pendingIdle = true;
        }
    }

    /** Hết một vòng animation trên track 0: hát xong mà đã thả thì về đứng im, còn lại đổi biến thể cùng nhóm. */
    private _onComplete = (entry: sp.spine.TrackEntry): void => {
        // Chỉ xét animation đang chạy chính (bỏ qua animation đang mix ra)
        // (TrackEntry của listener là object bọc mới, so theo tên thay vì so object)
        const cur = this.character?.spine?.getCurrent(0);
        if (entry.trackIndex !== 0 || !cur || cur.animation.name !== entry.animation.name) return;
        // SpineCharacter.start() có thể đã ghi đè animation đầu: lấy tên thật để tránh chọn lặp
        this._current = entry.animation.name;
        if (this._singing && this._pendingIdle) {
            this._pendingIdle = false;
            this._play(false);
        } else {
            this._play(this._singing);
        }
    };

    private _play(sing: boolean): void {
        this._singing = sing;
        const anim = this._pick(sing ? this.singAnims : this.idleAnims);
        if (!anim) return;
        this._current = anim;
        this.character?.play(anim, true);
    }

    private _pick(list: string[]): string {
        const pool = (list || []).filter(a => !!a);
        if (pool.length === 0) return '';
        const choices = this.avoidRepeat && pool.length > 1 ? pool.filter(a => a !== this._current) : pool;
        return choices[Math.floor(Math.random() * choices.length)];
    }
}
