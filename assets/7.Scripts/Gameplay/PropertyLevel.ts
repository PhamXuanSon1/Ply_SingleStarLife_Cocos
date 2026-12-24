import { _decorator, Material, Node, Sprite, UIOpacity, UIRenderer, UITransform, Vec3 } from 'cc';
import { UpgradeLevel } from './UpgradeLevel';
const { ccclass, property, menu } = _decorator;

/** Keyframe animation "Apear" của game gốc (FurnitureItemView): [giây, scaleX, scaleY, alpha]. */
const KEYS: [number, number, number, number][] = [
    [0, 1, 1, 1],
    [0.2833, 1.15, 0.85, 1],
    [0.5667, 0.8, 1.4, 0],
    [0.7667, 0.8, 1.4, 0],
    [1.0667, 1.05, 0.95, 1],
    [1.25, 1, 1, 1],
];
const T_FADE_WHITE = 0.2833;   // StartFade
const T_CHANGE = 0.6667;       // ChangeSprite
const T_FADE_COLOR = 0.7667;   // EndFade
const DURATION = 1.25;

/**
 * Level của một property trong Gameplay (House, Bike, Speaker, GirlFriend…): mỗi node con có Sprite hoặc Spine là một level.
 * Level 0 = tắt hết (chưa mở), level 1 = ảnh con đầu tiên, level tối đa = số ảnh con.
 * Lên level chạy FX đổi ảnh của game gốc: co dãn, nháy trắng, mờ đi, đổi ảnh, hiện lại (1.25s, neo mép dưới ảnh).
 */
@ccclass('PropertyLevel')
@menu('Gameplay/PropertyLevel')
export class PropertyLevel extends UpgradeLevel {
    @property({ tooltip: 'Level lúc bắt đầu. 0 = ẩn, mở ở lần nâng đầu tiên' })
    startLevel = 1;

    @property({ tooltip: 'Chạy FX đổi ảnh khi lên level' })
    playFx = true;

    @property({ min: 0.1, tooltip: 'Tốc độ FX đổi ảnh (1 = 1.25 giây như game gốc)' })
    fxSpeed = 1;

    @property({ tooltip: 'Bật ảnh mới đè lên ảnh cũ (ảnh sau phải nằm dưới trong Hierarchy), 1 frame sau mới tắt ảnh cũ. Không chạy FX. Dùng cho nền Bg' })
    overlayNext = false;

    @property({ type: Material, tooltip: 'SpriteFlash.mtl (uniform brightness) để nháy trắng. Để trống = không nháy' })
    flashMaterial: Material | null = null;

    @property({ tooltip: 'Thời gian chuyển sang trắng (giây), gốc 0.12' })
    fadeToWhite = 0.12;

    @property({ tooltip: 'Thời gian trắng về màu (giây), gốc 0.18' })
    fadeToColor = 0.18;

    private _level = 0;
    private _fxTime = -1;
    private _from: Node | null = null;
    private _to: Node | null = null;
    private _changed = false;
    private _base = new Map<Node, Vec3>();
    private _baseScale = new Map<Node, Vec3>();

    get level(): number { return this._level; }
    get maxLevel(): number { return this._images().length; }

    onLoad(): void {
        this._images().forEach(n => {
            this._base.set(n, n.position.clone());
            this._baseScale.set(n, n.scale.clone());
        });
        this._level = this._clamp(this.startLevel);
        this._show(this._level);
    }

    levelUp(): boolean {
        return this._goTo(this._level + 1);
    }

    levelUpMax(): boolean {
        return this._goTo(this.maxLevel);
    }

    /** Đổi thẳng từ ảnh hiện tại sang ảnh của level `target` (1 lần FX). */
    private _goTo(target: number): boolean {
        if (target <= this._level || target > this.maxLevel) return false;
        const images = this._images();
        if (this._fxTime >= 0) this._finishFx();
        const from = this._level > 0 ? images[this._level - 1] : null;
        this._level = target;
        const to = images[this._level - 1];
        if (this.overlayNext && from) {
            to.active = true;
            this.unschedule(this._hideOld);
            this.scheduleOnce(this._hideOld, 0); // frame sau
            return true;
        }
        if (!this.playFx) { this._show(this._level); return true; }
        this._from = from;
        this._to = to;
        this._changed = false;
        this._fxTime = 0;
        if (from) this._prepare(from);
        this._apply(0);
        return true;
    }

    private _hideOld = (): void => this._show(this._level);

    update(dt: number): void {
        if (this._fxTime < 0) return;
        this._fxTime += dt * this.fxSpeed;
        if (this._fxTime >= DURATION) { this._finishFx(); return; }
        this._apply(this._fxTime);
    }

    private _apply(t: number): void {
        if (!this._changed && t >= T_CHANGE) {
            this._changed = true;
            if (this._from) this._reset(this._from, false);
            this._prepare(this._to!);
        }
        const node = this._changed ? this._to : this._from;
        if (!node) return;
        const [sx, sy, a] = this._sample(t);
        // Neo mép dưới ảnh: dịch y để đáy đứng yên khi co dãn
        const base = this._base.get(node)!;
        const bs = this._baseScale.get(node)!;
        const tf = node.getComponent(UITransform);
        const dy = tf ? tf.anchorY * tf.height * bs.y * (sy - 1) : 0;
        node.setScale(bs.x * sx, bs.y * sy, bs.z);
        node.setPosition(base.x, base.y + dy, base.z);
        node.getComponent(UIOpacity)!.opacity = Math.round(255 * a);
        // Nháy trắng: lên trắng từ StartFade, về màu từ EndFade
        let w = 0;
        if (t >= T_FADE_WHITE && t < T_FADE_COLOR) w = Math.min(1, (t - T_FADE_WHITE) / Math.max(0.001, this.fadeToWhite));
        else if (t >= T_FADE_COLOR) w = Math.max(0, 1 - (t - T_FADE_COLOR) / Math.max(0.001, this.fadeToColor));
        this._setFlash(node, w);
    }

    private _sample(t: number): [number, number, number] {
        for (let i = 1; i < KEYS.length; i++) {
            const [t1, x1, y1, a1] = KEYS[i];
            if (t <= t1) {
                const [t0, x0, y0, a0] = KEYS[i - 1];
                const k = (t - t0) / (t1 - t0);
                const e = k * k * (3 - 2 * k); // làm mượt như tangent của Unity
                return [x0 + (x1 - x0) * e, y0 + (y1 - y0) * e, a0 + (a1 - a0) * e];
            }
        }
        return [1, 1, 1];
    }

    private _prepare(node: Node): void {
        node.active = true;
        if (!node.getComponent(UIOpacity)) node.addComponent(UIOpacity);
        const sp = node.getComponent(Sprite);
        if (sp && this.flashMaterial) sp.customMaterial = this.flashMaterial;
    }

    private _setFlash(node: Node, amount: number): void {
        const sp = node.getComponent(Sprite);
        if (!sp || !this.flashMaterial) return;
        sp.getMaterialInstance(0)?.setProperty('brightness', amount);
    }

    private _reset(node: Node, active: boolean): void {
        const base = this._base.get(node);
        if (base) node.setPosition(base);
        const bs = this._baseScale.get(node);
        if (bs) node.setScale(bs);
        const op = node.getComponent(UIOpacity);
        if (op) op.opacity = 255;
        const sp = node.getComponent(Sprite);
        if (sp && this.flashMaterial) sp.customMaterial = null;
        node.active = active;
    }

    private _finishFx(): void {
        this._fxTime = -1;
        if (this._from) this._reset(this._from, false);
        if (this._to) this._reset(this._to, true);
        this._from = this._to = null;
        this._show(this._level);
    }

    private _show(level: number): void {
        this._images().forEach((n, i) => n.active = i === level - 1);
    }

    private _clamp(level: number): number {
        return Math.min(this._images().length, Math.max(0, Math.floor(level)));
    }

    private _images(): Node[] {
        return this.node.children.filter(c => !!c.getComponent(UIRenderer));
    }
}
