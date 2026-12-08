import { CCObject, Component, Node, Prefab, Quat, Vec3, _decorator, instantiate, v3 } from "cc";
import { PoolMember, PoolType } from "./PoolMember";
import PoolControl, { PoolAmount } from "./PoolControl";

const { ccclass, property, executeInEditMode } = _decorator;

/** Một pool cho một prefab. Gốc prefab không có PoolMember thì clone được gắn thêm lúc tạo. */
export class Pool {
  list: PoolMember[] = [];
  prefab: Prefab = null;
  root: Node = null;
  constructor(root: Node, prefab: Prefab, amount: number) {
    this.prefab = prefab;
    this.root = root;
    for (let i = 0; i < amount; i++) {
      let clone = this.create();
      clone.node.active = false;
      this.list.push(clone);
    }
  }

  private create(): PoolMember {
    let node = instantiate(this.prefab);
    let clone = node.getComponent(PoolMember) ?? node.addComponent(PoolMember);
    clone.pool = this;
    node._objFlags = CCObject.Flags.DontSave | CCObject.Flags.HideInHierarchy;
    node.parent = this.root;
    return clone;
  }

  spawn(position: Vec3, rotation: Quat): PoolMember {
    let clone = this.list.length == 0 ? this.create() : this.list.pop();
    clone.node.position = position;
    clone.node.rotation = rotation;
    clone.node.active = true;
    return clone;
  }

  despawn(clone: PoolMember) {
    if (this.list.indexOf(clone) >= 0) return;
    clone.node.parent = this.root;
    clone.node.active = false;
    clone.node.scale = v3(1, 1, 1);
    clone.node.position = v3(0, 0, 0);
    this.list.push(clone);
  }
}

export var pm: PoolManager = null;

const IDENTITY = new Quat();

/**
 * Hai cách dùng, trộn được:
 * - theo Prefab: `pm.spawn(prefab, pos)`; không cần đăng ký, pool tạo lần đầu dùng (preload trước bằng `pm.preload(prefab, n)`).
 * - theo PoolType (cũ): prefab có PoolMember với `type`, đăng ký trong `PoolControll.poolAmounts`, rồi `pm.spawn(PoolType.X)`.
 * Object spawn ra là con của `PoolControll/Root` (đang tắt): phải setParent sang node dưới World mới hiện.
 */
@ccclass
@executeInEditMode(true)
export class PoolManager extends Component{

  @property(PoolControl)
  poolControll: PoolControl = null;

  link: Map<PoolType, Pool> = new Map<PoolType, Pool>();
  prefabPools: Map<Prefab, Pool> = new Map<Prefab, Pool>();

  preLoad(poolAmounts: PoolAmount[]) {
    for (let i = 0; i < poolAmounts.length; i++) {
      let poolAmount = poolAmounts[i];
      let member = poolAmount.prefab?.data?.getComponent(PoolMember);
      if (!member) {
        console.error(`PoolControl.poolAmounts[${i}]: prefab thiếu hoặc gốc prefab không có PoolMember`);
        continue;
      }
      let type = member.type;
      if (this.link.has(type)) {
        console.error(`PoolControl.poolAmounts[${i}]: PoolType ${PoolType[type]} đã được đăng ký, bỏ qua`);
        continue;
      }
      let pool = new Pool(poolAmount.root, poolAmount.prefab, poolAmount.amount);
      this.link.set(type, pool);
      this.prefabPools.set(poolAmount.prefab, pool);
    }
  }

  /** Tạo sẵn `amount` bản của prefab (gọi lúc load để không khựng khi spawn lần đầu). */
  preload(prefab: Prefab, amount: number) {
    let pool = this.poolOf(prefab);
    while (pool.list.length < amount) {
      let clone = pool.spawn(v3(), IDENTITY);
      pool.despawn(clone);
    }
  }

  private poolOf(prefab: Prefab): Pool {
    let pool = this.prefabPools.get(prefab);
    if (!pool) {
      pool = new Pool(this.poolControll.root, prefab, 0);
      this.prefabPools.set(prefab, pool);
    }
    return pool;
  }

  private getPool(key: PoolType | Prefab): Pool {
    if (key instanceof Prefab) return this.poolOf(key);
    let pool = this.link.get(key);
    if (!pool) console.error(`PoolType ${PoolType[key]} chưa được đăng ký trong PoolControl.poolAmounts`);
    return pool;
  }

  spawn(key: PoolType | Prefab, position: Vec3 = v3(), rotation: Quat = IDENTITY): PoolMember {
    if (!key && key !== PoolType.Default) {
      console.error('pm.spawn: prefab chưa được gán');
      return null;
    }
    return this.getPool(key)?.spawn(position, rotation) ?? null;
  }

  // T phải là component kế thừa PoolMember (hàm chỉ ép kiểu, không gọi getComponent).
  spawnType<T extends PoolMember>(key: PoolType | Prefab, position: Vec3 = v3(), rotation: Quat = IDENTITY): T {
    return this.spawn(key, position, rotation) as T;
  }

  /** Nhận PoolMember hoặc node của nó. Node không phải từ pool: báo lỗi, không destroy. */
  despawn(clone: PoolMember | Node) {
    if (!clone) return;
    let member = clone instanceof Node ? clone.getComponent(PoolMember) : clone;
    if (!member) {
      console.error(`pm.despawn: node "${(clone as Node).name}" không có PoolMember (không phải object từ pool)`);
      return;
    }
    (member.pool ?? this.getPool(member.type))?.despawn(member);
  }

  onLoad() {
    pm = this;
    this.preLoad(this.poolControll.poolAmounts);
  }
}
