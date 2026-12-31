import { _decorator, Camera, Component, Director, director, Node, RenderTexture, Size, Sprite, SpriteFrame, tween, UIOpacity, UITransform, view } from 'cc';
const { ccclass, property, menu, requireComponent } = _decorator;

/**
 * Màn hình đứng lại và chuyển sang xám: chụp hình đang vẽ của Camera vào texture, phủ lên bằng Sprite xám rồi hiện dần.
 * Gắn lên Sprite phủ màn hình, đặt sau mọi thứ cần xám và trước những gì phải giữ màu (chữ YOU LOSE).
 */
@ccclass('GrayFreeze')
@menu('Gameplay/GrayFreeze')
@requireComponent([Sprite, UIOpacity])
export class GrayFreeze extends Component {
    @property({ type: Camera, tooltip: 'Camera cần chụp (UICam)' })
    camera: Camera | null = null;

    @property({ min: 0, tooltip: 'Thời gian chuyển sang xám (giây)' })
    fadeTime = 0.35;

    @property({ min: 0.1, max: 1, tooltip: 'Độ nét ảnh chụp so với màn hình' })
    resolution = 0.75;

    private _texture: RenderTexture | null = null;
    private _copy: Node | null = null;

    onLoad(): void {
        this.getComponent(Sprite)!.enabled = false;
    }

    play(): void {
        const src = this.camera;
        if (!src || this._texture) return;
        const win = view.getViewportRect(), size = new Size(Math.round(win.width * this.resolution), Math.round(win.height * this.resolution));
        const rt = this._texture = new RenderTexture();
        rt.reset({ width: Math.max(1, size.width), height: Math.max(1, size.height) });
        // Camera thứ hai giống hệt, chỉ vẽ 1 khung hình vào texture; camera chính không bị gián đoạn
        const n = this._copy = new Node('GrayCam');
        n.setParent(src.node.parent);
        n.setPosition(src.node.position);
        n.setRotation(src.node.rotation);
        const cam = n.addComponent(Camera);
        cam.projection = src.projection;
        cam.orthoHeight = src.orthoHeight;
        cam.near = src.near;
        cam.far = src.far;
        cam.visibility = src.visibility;
        cam.clearFlags = Camera.ClearFlag.SOLID_COLOR;
        cam.clearColor = src.clearColor;
        cam.priority = src.priority - 1;
        cam.targetTexture = rt;
        director.once(Director.EVENT_AFTER_DRAW, this._show, this);
    }

    private _show(): void {
        this._copy?.destroy();
        this._copy = null;
        const sprite = this.getComponent(Sprite)!, op = this.getComponent(UIOpacity)!, uit = this.getComponent(UITransform)!;
        const frame = new SpriteFrame();
        frame.texture = this._texture!;
        frame.packable = false;
        sprite.sizeMode = Sprite.SizeMode.CUSTOM;
        sprite.spriteFrame = frame;
        sprite.grayscale = true;
        const h = this.camera!.orthoHeight * 2, s = this.node.worldScale;
        uit.setContentSize(h * this._texture!.width / this._texture!.height / s.x, h / s.y);
        op.opacity = 0;
        sprite.enabled = true;
        tween(op).to(this.fadeTime, { opacity: 255 }).start();
    }

    onDestroy(): void {
        director.off(Director.EVENT_AFTER_DRAW, this._show, this);
        this._texture?.destroy();
    }
}
