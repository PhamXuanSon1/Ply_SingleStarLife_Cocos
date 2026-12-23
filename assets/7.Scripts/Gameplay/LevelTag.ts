import { _decorator, CCString, Component, Label, Node, Tween, tween, UITransform, v3, Vec3 } from 'cc';
const { ccclass, property, menu } = _decorator;

/**
 * Nhãn trên đầu nhân vật: "Lv.1 Poor Rabbit" kèm tam giác chỉ xuống nhấp nhô.
 * UpgradeShop gọi setLevel() sau mỗi lần nâng cấp: số level tăng, danh hiệu đổi theo Titles, nhãn nảy lên.
 */
@ccclass('LevelTag')
@menu('Gameplay/LevelTag')
export class LevelTag extends Component {
    @property({ type: Label, tooltip: 'Chữ "Lv.N <danh hiệu>"' })
    label: Label | null = null;

    @property({ type: UITransform, tooltip: 'Nền nhãn (Sprite sliced), rộng theo chữ' })
    pill: UITransform | null = null;

    @property({ tooltip: 'Nền rộng hơn chữ bao nhiêu (tổng hai bên, đơn vị UI)' })
    padding = 64;

    @property({ type: Node, tooltip: 'Tam giác chỉ xuống, nhấp nhô lên xuống' })
    arrow: Node | null = null;

    @property({ type: [CCString], tooltip: 'Danh hiệu theo số lần nâng cấp (phần tử 0 = lúc đầu). Thiếu thì dùng phần tử cuối' })
    titles: string[] = ['Poor Rabbit'];

    @property({ tooltip: 'Level hiện lúc đầu' })
    startLevel = 1;

    @property({ tooltip: 'Biên độ nhấp nhô của tam giác (đơn vị UI)' })
    arrowBob = 8;

    @property({ tooltip: 'Số nhịp nhấp nhô mỗi giây' })
    arrowSpeed = 1.5;

    private _base = new Vec3(1, 1, 1);
    private _arrowPos = new Vec3();
    private _t = 0;

    onLoad(): void {
        this._base.set(this.node.scale);
        if (this.arrow) this._arrowPos.set(this.arrow.position);
        this._render(0);
    }

    update(dt: number): void {
        if (!this.arrow) return;
        this._t += dt;
        const y = Math.abs(Math.sin(this._t * Math.PI * this.arrowSpeed)) * this.arrowBob;
        this.arrow.setPosition(this._arrowPos.x, this._arrowPos.y + y, this._arrowPos.z);
    }

    /** upgrades = số lần đã nâng cấp. */
    setLevel(upgrades: number): void {
        this._render(upgrades);
        const n = this.node;
        const b = this._base;
        Tween.stopAllByTarget(n);
        n.setScale(b);
        tween(n)
            .to(0.12, { scale: v3(b.x * 1.3, b.y * 1.3, b.z) }, { easing: 'quadOut' })
            .to(0.3, { scale: b }, { easing: 'backOut' })
            .start();
    }

    private _render(upgrades: number): void {
        if (!this.label) return;
        const t = this.titles.length ? this.titles[Math.min(upgrades, this.titles.length - 1)] : '';
        this.label.string = `Lv.${this.startLevel + upgrades} ${t}`.trim();
        if (this.pill) {
            this.label.updateRenderData(true);
            const w = this.label.node.getComponent(UITransform)!.width * Math.abs(this.label.node.scale.x);
            this.pill.width = w + this.padding;
        }
    }
}
