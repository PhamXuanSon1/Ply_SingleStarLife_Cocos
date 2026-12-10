import { _decorator, Component, Graphics, instantiate, Label, Mask, Node, Sprite, UITransform } from 'cc';
const { ccclass, property, menu } = _decorator;

/**
 * Phủ một bản xám của nút lên phần trên, chừa phần màu ở dưới theo tiến độ (0..1, tối đa 100%).
 * Lúc chạy tự tạo node "GrayCover" (Mask chữ nhật neo mép trên) trong `content`, bên trong là bản sao xám của content.
 * Các node trong `keepColored` (ví dụ Badge) không bị sao chép nên vẫn giữ màu và nằm trên lớp xám.
 */
@ccclass('ButtonGrayFill')
@menu('Gameplay/ButtonGrayFill')
export class ButtonGrayFill extends Component {
    @property({ type: Node, tooltip: 'Node hình của nút (Content), gồm nền + icon' })
    content: Node | null = null;

    @property({ type: [Node], tooltip: 'Con của content giữ nguyên màu, nằm trên lớp xám (Badge)' })
    keepColored: Node[] = [];

    @property({ tooltip: 'Tiến độ ban đầu 0..1 (1 = màu toàn bộ)' })
    startProgress = 0;

    private _maskTf: UITransform | null = null;
    private _height = 0;
    private _progress = -1;

    /** Tiến độ đang hiển thị (0..1). */
    get progress(): number { return Math.max(0, this._progress); }

    onLoad(): void {
        this._build();
        this.setProgress(this.startProgress);
    }

    /** 0 = xám toàn bộ, 1 = màu toàn bộ. Giá trị ngoài khoảng được kẹp lại. */
    setProgress(p: number): void {
        p = Math.min(1, Math.max(0, p || 0));
        if (p === this._progress || !this._maskTf) return;
        this._progress = p;
        const h = this._height * (1 - p);
        this._maskTf.node.active = h > 0.5;
        this._maskTf.height = h;
    }

    private _build(): void {
        const src = this.content;
        const tf = src?.getComponent(UITransform);
        if (!src || !tf) return;
        const w = tf.width, h = tf.height;
        this._height = h;

        // Bản sao xám (sao chép trước khi thêm GrayCover vào content)
        const gray = instantiate(src);
        const keepNames = this.keepColored.filter(n => !!n).map(n => n.name);
        for (const c of gray.children.slice()) if (keepNames.indexOf(c.name) >= 0) c.destroy();
        this._stripToRender(gray);
        gray.getComponentsInChildren(Sprite).forEach(s => s.grayscale = true);

        // Mask neo mép trên của content
        const mask = new Node('GrayCover');
        mask.layer = src.layer;
        src.addChild(mask);
        const firstKeep = this.keepColored.find(n => n && n.parent === src);
        if (firstKeep) mask.setSiblingIndex(firstKeep.getSiblingIndex());
        const mtf = mask.addComponent(UITransform);
        mtf.setAnchorPoint(0.5, 1);
        mtf.setContentSize(w, h);
        const cx = w * (0.5 - tf.anchorX), top = h * (1 - tf.anchorY);
        mask.setPosition(cx, top, 0);
        mask.addComponent(Mask).type = Mask.Type.GRAPHICS_RECT;
        this._maskTf = mtf;

        gray.setParent(mask);
        gray.setPosition(-cx, -top, 0);
        gray.setScale(1, 1, 1);
        gray.setRotationFromEuler(0, 0, 0);
    }

    /** Chỉ giữ thành phần vẽ hình (UITransform, Sprite, Label) và Mask cắt hình (Mask + Graphics) trên bản sao. */
    private _stripToRender(root: Node): void {
        const walk = (n: Node) => {
            for (const c of n.components.slice()) {
                if (c instanceof UITransform || c instanceof Sprite || c instanceof Label || c instanceof Mask || c instanceof Graphics) continue;
                c.destroy();
            }
            n.children.forEach(walk);
        };
        walk(root);
    }
}
