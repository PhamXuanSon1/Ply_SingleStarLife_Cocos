import { _decorator, CCString, Component, sp, tween, Vec3 } from 'cc';
const { ccclass, property, menu } = _decorator;

/**
 * Chủ nhà đứng khoanh tay, nhịp chân. receive(): nhận tiền, cười tươi. leave(): cúi chào rồi quay lưng đi ra khỏi màn.
 * Gắn lên node đặt vị trí; Spine nằm ở node con, lật ngang bằng scale x.
 */
@ccclass('Landlord')
@menu('Gameplay/Landlord')
export class Landlord extends Component {
    @property({ type: sp.Skeleton, tooltip: 'Spine chủ nhà (node con), animation lúc đầu đặt sẵn trong scene' })
    spine: sp.Skeleton | null = null;

    @property({ type: CCString, tooltip: 'Animation khi nhận tiền' })
    happyAnim = 'happy';

    @property({ type: CCString, tooltip: 'Animation cúi chào' })
    bowAnim = 'bow';

    @property({ type: CCString, tooltip: 'Animation đi bộ' })
    walkAnim = 'walk';

    @property({ min: 0, tooltip: 'Thời gian cúi chào (giây)' })
    bowTime = 1.05;

    @property({ tooltip: 'Đi ra bao xa (đơn vị UI, dương = sang phải)' })
    exitMove = 900;

    @property({ min: 0.1, tooltip: 'Thời gian đi ra (giây)' })
    exitTime = 1.5;

    @property({ min: 0, tooltip: 'Chuyển mượt giữa hai animation (giây)' })
    mix = 0.15;

    start(): void {
        const state = this.spine?.getState();
        if (state) state.data.defaultMix = this.mix;
    }

    receive(): void {
        this.spine?.setAnimation(0, this.happyAnim, true);
    }

    /** onTurn chạy lúc bắt đầu quay lưng đi. */
    leave(onTurn: () => void): void {
        const s = this.spine;
        if (!s) return;
        s.setAnimation(0, this.bowAnim, false);
        this.scheduleOnce(() => {
            const n = s.node, p = this.node.position;
            n.setScale(-n.scale.x, n.scale.y, n.scale.z);
            s.setAnimation(0, this.walkAnim, true);
            tween(this.node).to(this.exitTime, { position: new Vec3(p.x + this.exitMove, p.y, p.z) }).call(() => this.node.active = false).start();
            onTurn();
        }, this.bowTime);
    }
}
