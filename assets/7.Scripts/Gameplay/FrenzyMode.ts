import { _decorator, AudioClip, Component, Node, Tween, tween, UIOpacity, UITransform, Vec3 } from 'cc';
import { Ply_SoundManager } from '../Manager/Ply_SoundManager';
import { Economy } from './Economy';
import { MoneyBurstFx } from './MoneyBurstFx';
const { ccclass, property, menu } = _decorator;

/**
 * Frenzy: cộng dồn thời gian giữ chạm, mỗi lần chạm tính ít nhất Tap Seconds giây. Đủ Hold Needed giây thì quả cầu disco
 * thả xuống, đèn club quét, tiền nhân Income Boost trong Duration giây; hết thì cộng dồn lại từ đầu.
 * Từ lần frenzy thứ Rain From trở đi có thêm mưa tiền khắp màn hình. trigger() vào frenzy ngay, không cần giữ đủ (mua biệt thự).
 * Thanh Bar đầy dần theo thời gian đã giữ, lúc frenzy thì vơi dần theo thời gian còn lại.
 */
@ccclass('FrenzyMode')
@menu('Gameplay/FrenzyMode')
export class FrenzyMode extends Component {
    @property({ type: MoneyBurstFx, tooltip: 'Nguồn chạm' })
    moneyFx: MoneyBurstFx | null = null;

    @property({ type: Economy, tooltip: 'Tiền' })
    economy: Economy | null = null;

    @property({ min: 0.1, tooltip: 'Tổng số giây giữ / chạm để vào frenzy' })
    holdNeeded = 6;

    @property({ min: 0, tooltip: 'Một lần chạm tính ít nhất bao nhiêu giây, để chạm liên tục cũng vào được frenzy' })
    tapSeconds = 0.25;

    @property({ min: 0.1, tooltip: 'Frenzy kéo dài bao lâu (giây)' })
    duration = 6;

    @property({ tooltip: 'Hệ số thu nhập khi frenzy' })
    incomeBoost = 2;

    @property({ tooltip: 'Hệ số số tờ tiền bay khi frenzy' })
    billBoost = 1.6;

    @property({ tooltip: 'Hệ số tốc độ phụt tiền khi frenzy: tiền bay cao, toả rộng, không che mặt Rabbit' })
    billSpeed = 2.4;

    @property({ type: [UIOpacity], tooltip: 'Các lớp hiệu ứng (nền tối + đèn, chữ X2 INCOME), mờ vào / ra. Để tắt sẵn' })
    layers: UIOpacity[] = [];

    @property({ type: Node, tooltip: 'Quả cầu disco, thả từ trên xuống vị trí đặt trong scene' })
    ball: Node | null = null;

    @property({ tooltip: 'Quả cầu thả xuống từ độ cao này' })
    dropHeight = 900;

    @property({ type: Node, tooltip: 'Chữ X2 INCOME cạnh số tiền, đập theo nhịp' })
    title: Node | null = null;

    @property({ type: Node, tooltip: 'Mưa tiền (MoneyRain), con của một trong các Layers. Để tắt sẵn' })
    rain: Node | null = null;

    @property({ min: 1, tooltip: 'Mưa tiền từ lần frenzy thứ mấy' })
    rainFrom = 2;

    @property({ type: Node, tooltip: 'Cả thanh frenzy' })
    bar: Node | null = null;

    @property({ type: UITransform, tooltip: 'Phần đầy của thanh (Sprite sliced, neo trái). Bề rộng trong scene = đầy' })
    barFill: UITransform | null = null;

    @property({ min: 0, tooltip: 'Bề rộng nhỏ nhất của phần đầy, để góc bo không méo' })
    barMinWidth = 24;

    @property({ type: AudioClip, tooltip: 'Tiếng lúc vào frenzy' })
    startClip: AudioClip | null = null;

    private _times = 0;
    private _held = 0;
    private _press = 0;
    private _left = 0;
    private _wasHolding = false;
    private _ballPos = new Vec3();
    private _titleScale = new Vec3(1, 1, 1);
    private _barWidth = 0;

    get active(): boolean { return this._left > 0; }

    onLoad(): void {
        if (this.ball) this._ballPos.set(this.ball.position);
        if (this.title) this._titleScale.set(this.title.scale);
        if (this.barFill) this._barWidth = this.barFill.width;
        this.layers.forEach(l => l && (l.node.active = false));
        this._drawBar();
    }

    update(dt: number): void {
        if (this.active) {
            this._left -= dt;
            if (this._left <= 0) this._end();
        } else {
            this._count(dt);
            if (this._held >= this.holdNeeded) this.trigger();
        }
        this._drawBar();
    }

    private _count(dt: number): void {
        const holding = !!this.moneyFx?.isHolding;
        if (holding) {
            if (!this._wasHolding) this._press = 0;
            this._press += dt;
            this._held += dt;
        } else if (this._wasHolding) {
            this._held += Math.max(0, this.tapSeconds - this._press);
        }
        this._wasHolding = holding;
    }

    /** Vào frenzy ngay (tính là một lần mới). Đang frenzy thì kéo dài lại đủ Duration. */
    trigger(): void {
        const running = this.active;
        this._times++;
        this._left = this.duration;
        this._held = 0;
        this._wasHolding = false;
        if (this.rain) this.rain.active = this._times >= this.rainFrom;
        Ply_SoundManager.Ins?.playClip(this.startClip);
        if (running) return;   // đèn, quả cầu, chữ đang hiện sẵn
        this._boost(this.incomeBoost, this.billBoost, this.billSpeed);
        this.layers.forEach(l => {
            if (!l) return;
            Tween.stopAllByTarget(l);
            l.node.active = true;
            l.opacity = 0;
            tween(l).to(0.3, { opacity: 255 }).start();
        });
        if (this.ball) {
            const p = this._ballPos;
            Tween.stopAllByTarget(this.ball);
            this.ball.setPosition(p.x, p.y + this.dropHeight, p.z);
            tween(this.ball).to(0.7, { position: p }, { easing: 'bounceOut' }).start();
        }
        if (this.title) {
            const b = this._titleScale;
            Tween.stopAllByTarget(this.title);
            this.title.setScale(0, 0, 1);
            const beat = tween<Node>()
                .to(0.2, { scale: new Vec3(b.x * 1.12, b.y * 1.12, 1) }, { easing: 'quadOut' })
                .to(0.25, { scale: b }, { easing: 'quadIn' });
            const t = this.title;
            tween(t).to(0.35, { scale: b }, { easing: 'backOut' }).call(() => tween(t).repeatForever(beat).start()).start();
        }
    }

    private _end(): void {
        this._left = 0;
        this._boost(1, 1, 1);
        this.layers.forEach(l => l && tween(l).to(0.4, { opacity: 0 }).call(() => l.node.active = false).start());
        if (this.ball) {
            const p = this._ballPos;
            tween(this.ball).to(0.4, { position: new Vec3(p.x, p.y + this.dropHeight, p.z) }, { easing: 'quadIn' }).start();
        }
        if (this.title) Tween.stopAllByTarget(this.title);
    }

    private _boost(income: number, bills: number, speed: number): void {
        if (this.economy) this.economy.boost = income;
        if (!this.moneyFx) return;
        this.moneyFx.rateScale = bills;
        this.moneyFx.speedScale = speed;
    }

    private _drawBar(): void {
        const f = this.barFill;
        if (!f) return;
        const k = this.active ? this._left / this.duration : this._held / this.holdNeeded;
        f.node.active = k > 0;
        f.width = Math.max(this.barMinWidth, this._barWidth * Math.min(1, k));
    }
}
