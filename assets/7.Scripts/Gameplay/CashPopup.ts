import { _decorator, Color, Component, Font, Label, Node, Tween, tween, UIOpacity, UITransform, v3, Vec3 } from 'cc';
import { formatCash } from './Economy';
const { ccclass, property, menu } = _decorator;

/** Chữ "+$120" bật lên ở điểm chạm rồi bay lên, mờ dần. Chạm càng nhanh (speed) chữ càng to và ngả sang Fast Color. Dùng lại node. */
@ccclass('CashPopup')
@menu('Gameplay/CashPopup')
export class CashPopup extends Component {
    @property({ type: Font, tooltip: 'Font chữ' })
    font: Font | null = null;

    @property({ tooltip: 'Cỡ chữ' })
    fontSize = 72;

    @property({ tooltip: 'Màu khi chạm chậm' })
    slowColor = new Color(150, 255, 90, 255);

    @property({ tooltip: 'Màu khi chạm nhanh hết cỡ' })
    fastColor = new Color(255, 220, 40, 255);

    @property({ tooltip: 'Màu trong Frenzy' })
    frenzyColor = new Color(255, 130, 20, 255);

    @property({ tooltip: 'Phóng thêm khi chạm nhanh hết cỡ hoặc trong Frenzy' })
    fastScale = 1.5;

    @property({ tooltip: 'Quãng bay lên (đơn vị UI)' })
    rise = 260;

    @property({ min: 0.1, tooltip: 'Thời gian bay (giây)' })
    duration = 0.75;

    @property({ tooltip: 'Lệch ngang ngẫu nhiên mỗi bên (đơn vị UI)' })
    spreadX = 110;

    @property({ tooltip: 'Bắt đầu cao hơn điểm chạm bao nhiêu (đơn vị UI)' })
    startOffset = 90;

    private _free: Label[] = [];

    /** pos: toạ độ local của node này. */
    show(amount: number, pos: Readonly<Vec3>, speed: number, frenzy: boolean): void {
        const l = this._free.pop() || this._create();
        const n = l.node;
        l.string = '+$' + formatCash(amount);
        l.color = frenzy ? this.frenzyColor : Color.lerp(new Color(), this.slowColor, this.fastColor, speed);
        const s = 1 + (this.fastScale - 1) * (frenzy ? 1 : speed);
        const x = pos.x + (Math.random() * 2 - 1) * this.spreadX;
        const y = pos.y + this.startOffset;
        const op = n.getComponent(UIOpacity)!;
        n.active = true;
        n.setSiblingIndex(this.node.children.length - 1);
        n.setPosition(x, y, 0);
        n.setScale(s * 0.5, s * 0.5, 1);
        op.opacity = 255;
        tween(n).to(0.12, { scale: v3(s, s, 1) }, { easing: 'backOut' }).start();
        tween(n).to(this.duration, { position: v3(x, y + this.rise, 0) }, { easing: 'quadOut' }).start();
        tween(op).delay(this.duration * 0.55).to(this.duration * 0.45, { opacity: 0 }).call(() => {
            Tween.stopAllByTarget(n);
            n.active = false;
            this._free.push(l);
        }).start();
    }

    private _create(): Label {
        const n = new Node('Cash');
        n.layer = this.node.layer;
        n.addComponent(UITransform);
        n.addComponent(UIOpacity);
        const l = n.addComponent(Label);
        l.font = this.font;
        l.useSystemFont = !this.font;
        l.fontSize = this.fontSize;
        l.lineHeight = this.fontSize * 1.1;
        l.enableOutline = true;
        l.outlineColor = new Color(0, 0, 0, 255);
        l.outlineWidth = 6;
        n.setParent(this.node);
        return l;
    }
}
