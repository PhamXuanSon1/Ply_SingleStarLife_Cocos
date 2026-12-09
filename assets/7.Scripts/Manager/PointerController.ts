import { _decorator, Camera, Component, EventMouse, EventTouch, geometry, Input, input, Layers, Node, PhysicsSystem, Vec2, Vec3 } from 'cc';
import { ui } from './UI';
import { Ply_SoundManager } from './Ply_SoundManager';
const { ccclass, property } = _decorator;

export var pc: PointerController = null!;

@ccclass('PointerController')
export class PointerController extends Component {

    raycast: geometry.Ray = new geometry.Ray();
    pos: Vec3 = null;

    onLoad() {
        pc = this;
    }

    bindingEvent() {
        input.on(Input.EventType.TOUCH_START, this.onTouchStart, this);
        input.on(Input.EventType.TOUCH_MOVE, this.onTouchMove, this);
        input.on(Input.EventType.TOUCH_END, this.onTouchEnd, this);
        input.on(Input.EventType.TOUCH_CANCEL, this.onTouchEnd, this);
        input.on(Input.EventType.MOUSE_WHEEL, this.onMouseWheel, this);
    }

    unBindingEvent() {
        input.off(Input.EventType.TOUCH_START, this.onTouchStart, this);
        input.off(Input.EventType.TOUCH_MOVE, this.onTouchMove, this);
        input.off(Input.EventType.TOUCH_END, this.onTouchEnd, this);
        input.off(Input.EventType.TOUCH_CANCEL, this.onTouchEnd, this);
        input.off(Input.EventType.MOUSE_WHEEL, this.onMouseWheel, this);
    }

    onMouseWheel(event: EventMouse) {
        let y = event.getScrollY();
    }


    // Hook cho gameplay: gán đè bằng hàm của game (ví dụ Zoom.binding trong Ulis.ts).
    bindingStart(event?: EventTouch) {}
    bindingMove(event?: EventTouch) {}
    bindingEnd(event?: EventTouch) {}
    // Raycast lúc chạm (qua ui.wCamera) trúng collider: slot là node của collider.
    bindingHit(slot: Node, hitPoint: Vec3, event?: EventTouch) {}
    
    onStore() {
        input.on(Input.EventType.TOUCH_START, ui.openStore, ui);
    }

    current: Node = null!;
    location: Vec2 = null!;

    s1: Vec2 = null!;
    s2: Vec2 = null!;

    
    first: boolean = true;
    firstMove() {
        if(this.first) {
            this.first = false;
            console.log("First");
            Ply_SoundManager.Ins?.playMusic();
            ui.firstMove();
            // if(!room.tool.node.active) room.stopRotate();
        }
    }

    onTouchStart(event: EventTouch) {
        this.firstMove();
        this.bindingStart(event);
        this.location = event.getLocation();
        if(this.s1 == null) {
            this.s1 = this.location.clone();
        } else if(this.s2 == null) {
            this.s2 = this.location.clone();
        }
        if(this.s1 && this.s2) {
            return;
        }
        let result = this.closestRayCastDetect(this.location, ui.wCamera);
        if(result) {
            this.bindingHit(result.slot, result.hitPoint, event);
        }
    }

    onTouchMove(event: EventTouch) {
        this.location = event.getLocation();
        this.bindingMove(event);
    }

    onTouchEnd(event: EventTouch) {
        this.current = null;
        if(this.s1 && this.s2) {
            this.s2 = null;
        } else if (this.s1) {
            this.s1 = null;
        }
        this.bindingEnd(event);
    }

    closestRayCastDetect(pos: Vec2, camera: Camera = ui.uiCamera) {
        camera.screenPointToRay(pos.x, pos.y, this.raycast);
        if(PhysicsSystem.instance.raycastClosest(this.raycast)) {
            let result = PhysicsSystem.instance.raycastClosestResult;
            let slot = result.collider.node;
            // hitPoint của PhysicsSystem bị dùng lại ở lần raycast sau nên phải clone.
            let hitPoint = result.hitPoint.clone();
            return {
                slot: slot,
                hitPoint: hitPoint
            }
        }
        return null;
    }

    // Hit đầu tiên có node thuộc `layer` (bitmask, ví dụ Layers.Enum.DEFAULT).
    rayCastDetect(pos: Vec2, layer: number = Layers.Enum.DEFAULT, camera: Camera = ui.uiCamera) {
        camera.screenPointToRay(pos.x, pos.y, this.raycast);
        if(PhysicsSystem.instance.raycast(this.raycast)) {
            let result = PhysicsSystem.instance.raycastResults;
            for(let i = 0; i < result.length; i++) {
                let slot = result[i].collider.node;
                let hitPoint = result[i].hitPoint.clone();
                if((slot.layer & layer) !== 0) {
                    return {
                        slot: slot,
                        hitPoint: hitPoint
                    }
                }
            }
        }
        return null;
    }

    start() {
        this.bindingEvent();
    }

    

    update(deltaTime: number) {
    }
}


