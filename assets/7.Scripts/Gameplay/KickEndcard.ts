import { _decorator, AudioClip, Component, Node, Vec3 } from 'cc';
import { Ply_SoundManager } from '../Manager/Ply_SoundManager';
const { ccclass, property, menu } = _decorator;

/** Endcard thua: Rabbit bị đá văng từ chỗ chủ nhà ra vị trí đặt trong scene, vừa bay vừa xoay, rồi lơ lửng nhẹ. Chạy mỗi lần node bật. */
@ccclass('KickEndcard')
@menu('Gameplay/KickEndcard')
export class KickEndcard extends Component {
    @property({ type: Node, tooltip: 'Rabbit, đặt sẵn ở vị trí và góc cuối cùng' })
    victim: Node | null = null;

    @property({ tooltip: 'Bắt đầu lệch bao xa so với vị trí cuối (chỗ bàn chân chủ nhà)' })
    from = new Vec3(-420, 260, 0);

    @property({ tooltip: 'Góc lệch lúc bắt đầu (độ)' })
    fromAngle = 40;

    @property({ min: 0.05, tooltip: 'Thời gian bay (giây)' })
    flyTime = 0.5;

    @property({ tooltip: 'Lơ lửng lên xuống bao nhiêu (đơn vị UI)' })
    bob = 14;

    @property({ min: 0.1, tooltip: 'Một nhịp lơ lửng (giây)' })
    bobTime = 1.6;

    @property({ type: AudioClip, tooltip: 'Tiếng đá' })
    clip: AudioClip | null = null;

    private _home = new Vec3();
    private _angle = 0;
    private _t = 0;

    onLoad(): void {
        if (!this.victim) return;
        this._home.set(this.victim.position);
        this._angle = this.victim.angle;
    }

    onEnable(): void {
        this._t = 0;
        this._place();
        Ply_SoundManager.Ins?.playClip(this.clip);
    }

    update(dt: number): void {
        this._t += dt;
        this._place();
    }

    private _place(): void {
        const n = this.victim;
        if (!n) return;
        const left = Math.pow(1 - Math.min(1, this._t / this.flyTime), 3);
        const h = this._home, w = Math.sin(this._t * Math.PI * 2 / this.bobTime) * this.bob * (1 - left);
        n.setPosition(h.x + this.from.x * left, h.y + this.from.y * left + w, h.z);
        n.angle = this._angle + this.fromAngle * left + w * 0.15;
    }
}
