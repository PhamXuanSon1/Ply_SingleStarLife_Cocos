import { _decorator, AudioClip, Component, Node, tween, UIOpacity, Vec3 } from 'cc';
import { pc } from '../Manager/PointerController';
import { Ply_SoundManager } from '../Manager/Ply_SoundManager';
const { ccclass, property, menu, executionOrder } = _decorator;

/** Một cảnh của phần dẫn truyện. */
@ccclass('CutsceneShot')
export class CutsceneShot {
    @property({ type: UIOpacity, tooltip: 'Node gốc của cảnh. Cảnh đầu bật sẵn, các cảnh sau tắt sẵn' })
    view: UIOpacity | null = null;

    @property({ type: Node, tooltip: 'Phần hình (nền + nhân vật), phóng to chậm khi cảnh đang hiện' })
    art: Node | null = null;

    @property({ type: AudioClip, tooltip: 'Tiếng lúc cảnh hiện (cảnh đầu: trình duyệt chưa cho phát trước lần chạm đầu)' })
    clip: AudioClip | null = null;
}

/**
 * Dẫn truyện: vài cảnh tĩnh có chuyển động nhẹ, chạm để sang cảnh tiếp, chạm ở cảnh cuối thì mờ đi và gọi onDone.
 * Trong lúc này giữ các hook chạm của PointerController (chạy start sau MoneyBurstFx), xong thì trả lại.
 */
@ccclass('IntroCutscene')
@executionOrder(10)
@menu('Gameplay/IntroCutscene')
export class IntroCutscene extends Component {
    @property({ type: [CutsceneShot], tooltip: 'Các cảnh theo thứ tự' })
    shots: CutsceneShot[] = [];

    @property({ type: UIOpacity, tooltip: 'Node gốc của cả phần dẫn truyện, mờ đi rồi tắt khi xong' })
    root: UIOpacity | null = null;

    @property({ min: 0, tooltip: 'Thời gian chuyển cảnh (giây)' })
    fadeTime = 0.25;

    @property({ tooltip: 'Độ phóng của phần hình sau Zoom Time' })
    zoom = 1.07;

    @property({ min: 0.1, tooltip: 'Thời gian phóng (giây)' })
    zoomTime = 5;

    @property({ min: 0, tooltip: 'Cảnh vừa hiện bao lâu thì mới nhận chạm (giây), để chạm đúp không bỏ qua một cảnh' })
    tapGuard = 0.4;

    /** Gọi khi chạm ở cảnh cuối. */
    onDone: (() => void) | null = null;

    private _index = 0;
    private _time = 0;
    private _done = false;
    private _start: typeof pc.bindingStart = null!;

    start(): void {
        this._start = pc.bindingStart;
        pc.bindingStart = () => this._next();
        this._zoom(this.shots[0]);
    }

    update(dt: number): void {
        this._time += dt;
    }

    private _next(): void {
        if (this._done || this._time < this.tapGuard) return;
        this._time = 0;
        const prev = this.shots[this._index]?.view;
        const shot = this.shots[++this._index];
        if (!shot) {
            this._finish();
            return;
        }
        const view = shot.view;
        if (view) {
            view.node.active = true;
            view.opacity = 0;
            tween(view).to(this.fadeTime, { opacity: 255 }).call(() => prev && (prev.node.active = false)).start();
        }
        Ply_SoundManager.Ins?.playClip(shot.clip);
        this._zoom(shot);
    }

    private _zoom(shot?: CutsceneShot): void {
        const n = shot?.art;
        if (n) tween(n).to(this.zoomTime, { scale: new Vec3(n.scale.x * this.zoom, n.scale.y * this.zoom, 1) }, { easing: 'quadOut' }).start();
    }

    private _finish(): void {
        this._done = true;
        pc.bindingStart = this._start;
        const root = this.root;
        if (root) tween(root).to(this.fadeTime, { opacity: 0 }).call(() => root.node.active = false).start();
        this.onDone?.();
    }
}
