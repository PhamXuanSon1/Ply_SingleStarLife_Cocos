import { _decorator, Component, Material, sp } from 'cc';
const { ccclass, property, menu, requireComponent } = _decorator;

/**
 * Nháy trắng nhân vật Spine hai lần khi đổi skin, theo thông số của game gốc (IdolSpineCharacterView):
 * lên trắng 0.25s, về 0.25s, nghỉ 0.08s, lên trắng 0.25s, về 0.35s. Skin đổi ở đỉnh lần nháy đầu.
 * Dùng material SpineFlash.mtl (uniform flashAmount), gắn cùng node với sp.Skeleton.
 */
@ccclass('SpineFlash')
@menu('Gameplay/SpineFlash')
@requireComponent(sp.Skeleton)
export class SpineFlash extends Component {
    @property({ type: Material, tooltip: 'SpineFlash.mtl' })
    flashMaterial: Material | null = null;

    @property({ range: [0, 1, 0.01], slide: true, tooltip: 'Độ trắng ở đỉnh nháy (1 = trắng hẳn)' })
    peak = 0.85;

    @property({ min: 0.1, tooltip: 'Tốc độ cả hiệu ứng so với game gốc (1 = như gốc, 1.2 = nhanh hơn 20 %)' })
    fxSpeed = 1.2;

    @property({ tooltip: 'Lần 1: lên trắng (giây)' })
    flashIn1 = 0.25;
    @property({ tooltip: 'Lần 1: về màu (giây)' })
    flashOut1 = 0.25;
    @property({ tooltip: 'Nghỉ giữa hai lần (giây)' })
    pause = 0.08;
    @property({ tooltip: 'Lần 2: lên trắng (giây)' })
    flashIn2 = 0.25;
    @property({ tooltip: 'Lần 2: về màu (giây)' })
    flashOut2 = 0.35;

    private _spine: sp.Skeleton | null = null;
    private _t = -1;
    private _peaked = false;
    private _onPeak: (() => void)[] = [];

    onLoad(): void {
        this._spine = this.getComponent(sp.Skeleton);
        if (this._spine && this.flashMaterial) this._spine.customMaterial = this.flashMaterial;
    }

    /** Nháy; onPeak chạy ở đỉnh lần nháy đầu (đổi skin lúc đang trắng). Đang nháy mà đã qua đỉnh thì chạy ngay. */
    play(onPeak?: () => void): void {
        if (this._t < 0) {
            this._t = 0;
            this._peaked = false;
        }
        if (!onPeak) return;
        if (this._peaked || !this.flashMaterial) onPeak();
        else this._onPeak.push(onPeak);
    }

    update(dt: number): void {
        if (this._t < 0) return;
        this._t += dt * this.fxSpeed;
        const t = this._t;
        const a1 = this.flashIn1, b1 = a1 + this.flashOut1, p = b1 + this.pause, a2 = p + this.flashIn2, b2 = a2 + this.flashOut2;
        let k: number;
        if (t < a1) k = t / a1;
        else if (t < b1) k = 1 - (t - a1) / this.flashOut1;
        else if (t < p) k = 0;
        else if (t < a2) k = (t - p) / this.flashIn2;
        else if (t < b2) k = 1 - (t - a2) / this.flashOut2;
        else { k = 0; this._t = -1; }
        if (!this._peaked && t >= a1) {
            this._peaked = true;
            const list = this._onPeak;
            this._onPeak = [];
            list.forEach(f => f());
        }
        this._setAmount(k * this.peak);
    }

    private _setAmount(v: number): void {
        // sp.Skeleton tạo material instance riêng cho từng blend mode trong _materialCache (API nội bộ)
        const cache = (this._spine as any)?._materialCache as Record<string, Material> | undefined;
        if (!cache) return;
        for (const k in cache) cache[k]?.setProperty('flashAmount', v);
    }
}
