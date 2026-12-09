import { _decorator, Component, Node, Sprite, SpriteFrame, UITransform, view } from 'cc';
const { ccclass, property } = _decorator;

/**
 * Lấp hai bên màn hình ngang bằng bản mờ của nền đang bật, khi màn rộng hơn nền rõ.
 * Gắn lên node BgBlur (con đầu tiên của Scene, vẽ sau Gameplay). Node này phải có Sprite.
 */
@ccclass('BgBlurFill')
export class BgBlurFill extends Component {
    @property({ type: [Sprite], tooltip: 'Các sprite nền rõ (bg1_x), chỉ một cái bật' })
    sharpBgs: Sprite[] = [];

    @property({ type: [SpriteFrame], tooltip: 'Ảnh mờ, cùng thứ tự với sharpBgs' })
    blurFrames: SpriteFrame[] = [];

    @property({ type: Node, tooltip: 'Cha của 2 dải tối ở mép nền rõ (con: Left, Right)' })
    shade: Node = null!;

    @property({ type: Node, tooltip: 'Dải tối mép trái' })
    shadeLeft: Node = null!;

    @property({ type: Node, tooltip: 'Dải tối mép phải' })
    shadeRight: Node = null!;

    @property({ tooltip: 'Chiều cao nhìn thấy của UICam (2 × orthoHeight)' })
    visibleHeight = 2350;

    @property({ tooltip: 'Phóng thêm để không lộ mép' })
    margin = 0.05;

    private sprite: Sprite = null!;
    private uit: UITransform = null!;
    private lastW = -1;
    private lastH = -1;
    private lastIdx = -2;

    onLoad() {
        this.sprite = this.getComponent(Sprite)!;
        this.uit = this.getComponent(UITransform)!;
    }

    update() {
        const size = view.getVisibleSize();
        const idx = this.sharpBgs.findIndex(s => s && s.node.activeInHierarchy);
        if (size.width === this.lastW && size.height === this.lastH && idx === this.lastIdx) return;
        this.lastW = size.width;
        this.lastH = size.height;
        this.lastIdx = idx;
        this.refresh(size.width / size.height, idx);
    }

    private refresh(aspect: number, idx: number) {
        const visW = this.visibleHeight * aspect;
        const bg = idx >= 0 ? this.sharpBgs[idx] : null;
        const bgUit = bg ? bg.getComponent(UITransform) : null;
        const bgW = bgUit ? bgUit.width * Math.abs(bg!.node.worldScale.x / this.node.worldScale.x) : 0;
        const show = !!bg && visW > bgW;

        this.sprite.enabled = show;
        if (this.shade) this.shade.active = show;
        if (!show) return;

        if (this.blurFrames[idx]) this.sprite.spriteFrame = this.blurFrames[idx];
        const bgH = bgUit!.height * Math.abs(bg!.node.worldScale.y / this.node.worldScale.y);
        const k = Math.max(visW / bgUit!.width, this.visibleHeight / bgUit!.height) * (1 + this.margin);
        this.uit.setContentSize(bgUit!.width * k, bgUit!.height * k);

        const half = bgW / 2;
        if (this.shadeLeft) this.placeShade(this.shadeLeft, -half, bgH);
        if (this.shadeRight) this.placeShade(this.shadeRight, half, bgH);
    }

    /** Dải tối nằm ngoài mép nền rõ, đè lên phần mờ. */
    private placeShade(n: Node, x: number, h: number) {
        const p = n.position;
        n.setPosition(x, p.y, p.z);
        const u = n.getComponent(UITransform);
        if (u) u.height = h;
    }
}
