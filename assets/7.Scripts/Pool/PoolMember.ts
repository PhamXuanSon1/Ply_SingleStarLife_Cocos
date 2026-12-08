import { _decorator, Component, Enum } from 'cc';

const { ccclass, property } = _decorator;

// Khoá pool kiểu cũ. Khi spawn theo Prefab (pm.spawn(prefab)) thì không cần thêm mục ở đây.
export enum PoolType {
    Default,
    Slot,
    Box,
    Bee,
    Park,
    Dome,
    Pixel,
    Jigsaw,
}

@ccclass
export class PoolMember extends Component{
    @property({type: Enum(PoolType)})
    type: PoolType = PoolType.Default;

    // Pool đã sinh ra object này (PoolManager gán lúc runtime, không serialize). pm.despawn dùng nó để trả về đúng pool.
    pool: { despawn(clone: PoolMember): void } | null = null;
}
