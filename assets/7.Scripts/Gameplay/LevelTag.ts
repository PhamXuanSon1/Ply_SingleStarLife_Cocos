import { _decorator, CCInteger, CCString, Color, Component, Node, RichText, sp, Tween, tween, UITransform, v3, Vec3 } from 'cc';
const { ccclass, property, menu } = _decorator;

/**
 * Nhãn trên đầu nhân vật: "Lv.1 Poor Rabbit" kèm tam giác chỉ xuống nhấp nhô.
 * Chữ "Lv.N" màu Level Color, danh hiệu màu Name Color, cả hai viền Outline Color (RichText).
 * UpgradeShop gọi setLevel() sau mỗi lần nâng cấp: số level lấy theo Levels (số giả, không cộng dồn),
 * danh hiệu đổi theo Titles, nhãn nảy lên.
 * Bật Follow Head thì nhãn đi theo vị trí bone đầu (Bone Name) mỗi frame, chỉ theo vị trí, không xoay theo bone.
 * Bật thêm Horizontal Only thì chỉ bám theo chiều ngang của đầu, độ cao giữ như vị trí đặt trong scene.
 * Tắt Follow Head thì nhãn đứng yên ở vị trí đặt trong scene.
 */
@ccclass('LevelTag')
@menu('Gameplay/LevelTag')
export class LevelTag extends Component {
    @property({ type: RichText, tooltip: 'Chữ "Lv.N <danh hiệu>" (RichText, màu và viền do script tạo)' })
    text: RichText | null = null;

    @property({ type: UITransform, tooltip: 'Nền nhãn (Sprite sliced), rộng theo chữ' })
    pill: UITransform | null = null;

    @property({ tooltip: 'Nền rộng hơn chữ bao nhiêu (tổng hai bên, đơn vị UI)' })
    padding = 64;

    @property({ type: Node, tooltip: 'Tam giác chỉ xuống, nhấp nhô lên xuống' })
    arrow: Node | null = null;

    @property({ tooltip: 'Nhãn bám theo đầu nhân vật. Tắt = đứng yên ở vị trí đặt trong scene' })
    get followHead(): boolean { return this._followHead; }
    set followHead(v: boolean) {
        this._followHead = v;
        if (!v && this._homeSaved) this.node.setPosition(this._home);
    }
    @property
    private _followHead = true;

    @property({ tooltip: 'Chỉ bám đầu theo chiều ngang (trái/phải); độ cao giữ như vị trí đặt trong scene', visible(this: LevelTag) { return this._followHead; } })
    horizontalOnly = false;

    @property({ type: sp.Skeleton, tooltip: 'Spine nhân vật để bám theo đầu', visible(this: LevelTag) { return this._followHead; } })
    skeleton: sp.Skeleton | null = null;

    @property({ tooltip: 'Bone đầu nhân vật', visible(this: LevelTag) { return this._followHead; } })
    boneName = 'head';

    @property({ tooltip: 'Lệch so với bone đầu (đơn vị local của node cha nhãn)', visible(this: LevelTag) { return this._followHead; } })
    followOffset = new Vec3(0, 140, 0);

    @property({ type: [CCInteger], tooltip: 'Số level hiện theo số lần nâng cấp (phần tử 0 = lúc đầu). Thiếu thì dùng phần tử cuối' })
    levels: number[] = [1, 15, 60];

    @property({ type: [CCString], tooltip: 'Danh hiệu theo số lần nâng cấp (phần tử 0 = lúc đầu). Thiếu thì dùng phần tử cuối' })
    titles: string[] = ['Poor Rabbit'];

    @property({ tooltip: 'Màu chữ "Lv.N"' })
    levelColor = new Color(255, 214, 0, 255);

    @property({ tooltip: 'Màu danh hiệu' })
    nameColor = new Color(255, 255, 255, 255);

    @property({ tooltip: 'Màu viền chữ' })
    outlineColor = new Color(0, 0, 0, 255);

    @property({ tooltip: 'Độ dày viền chữ (đơn vị UI)' })
    outlineWidth = 4;

    @property({ tooltip: 'Biên độ nhấp nhô của tam giác (đơn vị UI)' })
    arrowBob = 8;

    @property({ tooltip: 'Số nhịp nhấp nhô mỗi giây' })
    arrowSpeed = 1.5;

    private _base = new Vec3(1, 1, 1);
    private _home = new Vec3();
    private _homeSaved = false;
    private _arrowPos = new Vec3();
    private _t = 0;
    private _p = new Vec3();

    onLoad(): void {
        this._base.set(this.node.scale);
        this._home.set(this.node.position);
        this._homeSaved = true;
        if (this.arrow) this._arrowPos.set(this.arrow.position);
        this._render(0);
    }

    lateUpdate(): void {
        if (!this._followHead) return;
        const sk = this.skeleton;
        const parent = this.node.parent?.getComponent(UITransform);
        const skTf = sk?.getComponent(UITransform);
        const bone = sk && sk.skeletonData ? sk.findBone(this.boneName) : null;
        if (!bone || !parent || !skTf) return;
        // Chỉ lấy vị trí bone (worldX/Y trong không gian skeleton), bỏ qua góc xoay
        this._p.set(bone.worldX, bone.worldY, 0);
        skTf.convertToWorldSpaceAR(this._p, this._p);
        parent.convertToNodeSpaceAR(this._p, this._p);
        const y = this.horizontalOnly ? this._home.y : this._p.y + this.followOffset.y;
        this.node.setPosition(this._p.x + this.followOffset.x, y, this.node.position.z);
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
        if (!this.text) return;
        const pick = <T>(list: T[], fallback: T): T => list.length ? list[Math.min(upgrades, list.length - 1)] : fallback;
        const level = pick(this.levels, upgrades + 1);
        const title = pick(this.titles, '');
        const hex = (c: Color) => '#' + c.toHEX('#rrggbb');
        let s = `<color=${hex(this.levelColor)}>Lv.${level}</color>`;
        if (title) s += ` <color=${hex(this.nameColor)}>${title}</color>`;
        this.text.string = this.outlineWidth > 0 ? `<outline color=${hex(this.outlineColor)} width=${this.outlineWidth}>${s}</outline>` : s;
        if (this.pill) {
            const w = this.text.node.getComponent(UITransform)!.width * Math.abs(this.text.node.scale.x);
            this.pill.width = w + this.padding;
        }
    }
}
