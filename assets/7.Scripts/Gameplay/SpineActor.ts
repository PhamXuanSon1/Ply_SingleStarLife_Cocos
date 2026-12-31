import { _decorator, Component, math, sp, Vec2 } from 'cc';
const { ccclass, property, menu, requireComponent } = _decorator;

/** Một bone bị kéo khỏi animation: cộng thêm Move và Angle nhân với độ mạnh của dáng. */
@ccclass('BoneOffset')
export class BoneOffset {
    @property({ tooltip: 'Tên bone trong Spine' })
    bone = '';

    @property({ tooltip: 'Dịch thêm (đơn vị local của bone cha)' })
    move = new Vec2(0, 0);

    @property({ tooltip: 'Xoay thêm (độ)' })
    angle = 0;
}

/** Một dáng: tập bone bị kéo, độ mạnh chạy từ 0 tới 1. */
@ccclass('BonePose')
export class BonePose {
    @property({ tooltip: 'Tên dáng, gọi bằng to("fall", 1, 0.3)' })
    name = '';

    @property({ type: [BoneOffset], tooltip: 'Các bone bị kéo' })
    bones: BoneOffset[] = [];

    weight = 0;
    from = 0;
    target = 0;
    time = 0;
    duration = 0;
}

/**
 * Diễn xuất cho Spine không có animation sẵn (xô ngã, vươn tay đẩy): animation vẫn chạy, rồi cộng dáng lên các bone / IK target.
 * Khi bật, component tự chạy animation của Spine (sp.Skeleton.paused = true) để chen dáng vào trước lúc tính world transform.
 * Tắt component thì trả Spine về cách chạy bình thường.
 */
@ccclass('SpineActor')
@menu('Gameplay/SpineActor')
@requireComponent(sp.Skeleton)
export class SpineActor extends Component {
    @property({ type: [BonePose], tooltip: 'Các dáng' })
    poses: BonePose[] = [];

    private _spine: sp.Skeleton | null = null;

    onLoad(): void {
        this._spine = this.getComponent(sp.Skeleton);
    }

    onEnable(): void {
        if (this._spine) this._spine.paused = true;
    }

    onDisable(): void {
        if (this._spine?.isValid) this._spine.paused = false;
    }

    /** Đưa dáng về độ mạnh `weight` (0 = theo animation, 1 = đủ dáng, >1 = quá đà) trong `duration` giây. */
    to(name: string, weight: number, duration: number): void {
        const p = this.poses.find(x => x.name === name);
        if (!p) return;
        p.from = p.weight;
        p.target = weight;
        p.time = 0;
        p.duration = duration;
    }

    update(dt: number): void {
        const spine = this._spine, skel = spine?._skeleton, state = spine?.getState();
        if (!spine || !skel || !state) return;
        state.update(dt);
        skel.setToSetupPose();   // bone / slot không có keyframe thì dáng, mặt của frame trước còn dính lại
        state.apply(skel);
        for (const p of this.poses) {
            p.time += dt;
            const k = p.duration > 0 ? Math.min(1, p.time / p.duration) : 1;
            p.weight = math.lerp(p.from, p.target, 1 - (1 - k) * (1 - k));
            if (p.weight === 0) continue;
            for (const o of p.bones) {
                const b = skel.findBone(o.bone);
                if (!b) continue;
                b.x += o.move.x * p.weight;
                b.y += o.move.y * p.weight;
                b.rotation += o.angle * p.weight;
            }
        }
        skel.updateWorldTransform();
    }
}
