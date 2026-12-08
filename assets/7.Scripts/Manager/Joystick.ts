import { _decorator, Camera, Component, EventTouch, Input, input, Node, v3, Vec2 } from 'cc';
import { ui } from './UI';
const { ccclass, property } = _decorator;

// Joystick nổi: hiện ở chỗ chạm, báo hướng (đã chuẩn hoá) mỗi frame khi đang giữ.
// Đặt node này dưới UI (layer UI_2D); gọi binding() để bắt đầu nhận touch.
@ccclass('Joystick')
export class Joystick extends Component {

    static instance: Joystick = null;

    @property(Node)
    dot: Node = null;

    @property(Node)
    active: Node = null;

    // Camera dùng đổi toạ độ màn hình sang world. Để trống thì dùng ui.uiCamera.
    @property(Camera)
    camera: Camera = null;

    // Bán kính núm, tính theo đơn vị local của node joystick.
    @property
    radius: number = 80;

    sPos: Vec2 = null;

    dir: Vec2 = null;

    onLoad() {
        Joystick.instance = this;
    }

    bindingStart() {}
    bindingMove() {}
    bindingEnd() {}

    onTouchStart(event: EventTouch) {
        this.active.active = true;
        this.sPos = event.getLocation();
        let camera = this.camera ?? ui?.uiCamera;
        if(camera) {
            let wpos = camera.screenToWorld(v3(this.sPos.x, this.sPos.y, 0));
            wpos.z = this.node.worldPosition.z;
            this.node.worldPosition = wpos;
        }
        this.dot.position = v3();
        this.bindingStart();
    }

    onTouchMove(event: EventTouch) {
        if(!this.sPos) return;
        let pos = event.getLocation();
        let delta = pos.subtract(this.sPos);
        if(delta.lengthSqr() < 1e-6) return;
        this.dir = delta.normalize();
        this.dot.position = v3(this.dir.x * this.radius, this.dir.y * this.radius, 0);
        this.bindingMove();
    }

    onTouchEnd(event: EventTouch) {
        this.active.active = false;
        this.sPos = null;
        this.dir = null;
        this.dot.position = v3();
        this.bindingEnd();
    }

    binding() {
        input.on(Input.EventType.TOUCH_START, this.onTouchStart, this);
        input.on(Input.EventType.TOUCH_MOVE, this.onTouchMove, this);
        input.on(Input.EventType.TOUCH_END, this.onTouchEnd, this);
        input.on(Input.EventType.TOUCH_CANCEL, this.onTouchEnd, this);
    }

    unBinding() {
        input.off(Input.EventType.TOUCH_START, this.onTouchStart, this);
        input.off(Input.EventType.TOUCH_MOVE, this.onTouchMove, this);
        input.off(Input.EventType.TOUCH_END, this.onTouchEnd, this);
        input.off(Input.EventType.TOUCH_CANCEL, this.onTouchEnd, this);
    }

    start() {
    }

    onDestroy() {
        this.unBinding();
    }

    bindingUpdate(dt: number) {}

    update(deltaTime: number) {
        if(this.dir) {
            this.bindingUpdate(deltaTime);
        }
    }
}
