// Learn TypeScript:
//  - https://docs.cocos.com/creator/2.4/manual/en/scripting/typescript.html
// Learn Attribute:
//  - https://docs.cocos.com/creator/2.4/manual/en/scripting/reference/attributes.html
// Learn life-cycle callbacks:
//  - https://docs.cocos.com/creator/2.4/manual/en/scripting/life-cycle-callbacks.html

import { Camera, EventTouch, Node, Rect, Sprite, SpriteFrame, TweenEasing, UITransform, Vec2, Vec3, _decorator, misc, rect, v2, v3 } from 'cc';
import { pc } from '../Manager/PointerController';
const {ccclass, property} = _decorator;

@ccclass
export default class Ulis {

    static v2tov3(v2: Vec2): Vec3 {
        return v3(v2.x, v2.y, 0);
    }

    static v3tov2(v3: Vec3): Vec2 {
        return v2(v3.x, v3.y);
    }

    static sign(x: number): number {
        return x > 0 ? 1 : x < 0 ? -1 : 0;
    }

    static positiveAngle(angle: number) {
        angle = angle % 360;
        return angle < 0 ? angle + 360 : angle;
    }

    static allNode(node: Node, callback: Function = () => {}) {
        callback(node);
        node.children.forEach((child) => {
            this.allNode(child, callback);
        });

    }

    static eulerAngleOfAPoint(point: Vec3): Vec3 {
        let y = Math.atan2(point.x, point.z);
        let x = -Math.atan2(point.y , Math.sqrt(point.x * point.x + point.z * point.z));
        let z = Math.atan2(point.y, point.x);
        z = 0
        // WorldControll.ins.ui.log(x*180/Math.PI + "")
        return v3(x, y, z).multiplyScalar(180/Math.PI);
    }

    static lastChildOf(node: Node, index: number = 99, last = 0):{end: Node, last: number} {
        if(index == 0) {
            return {end: node, last: last}
        } else {
            if(node.children.length == 0) return {end: node, last: last}
            last +=1
            return this.lastChildOf(node.children[0], index - 1, last)
        }
    }

    static getPlatform() {
        var userAgent = navigator.userAgent || navigator.vendor;
        if (/android|Android/i.test(userAgent)) {
          return "android";
        }
        // iOS detection from: http://stackoverflow.com/a/9039885/177710
        if (/iPad|iPhone|iPod|Macintosh/.test(userAgent)) {
          return "ios";
        }
        return "android";
    }
    
    static globalPosition(node: Node): Vec3 {
        var name = node.name
        var pos = v3(node.position.x, node.position.y, node.position.z)
        const parenrNames = []
        while(node.parent != null) {
            
            // parenrNames.push({name: node.parent.name, pos: pos})
            if(node.parent.name == "PlayScene") break;            
            pos = pos.add(node.parent.position)
            node = node.parent
        }
        // parenrNames.push({name: node.parent.name, pos: pos})        
        // console.log(name, parenrNames);
        
        return pos;
    }

    static localPosition(node: Node, pos: Vec3 ): Vec3 {
        while(node.parent != null) {
            if(node.parent.name == "PlayScene") break;            
            pos = pos.subtract(node.parent.position)
            node = node.parent
        }
        return pos;
    }

    static localPosition2(node: Node, des: Node ): Vec3 {
        var pos = this.globalPosition(des)
        while(node.parent != null) {
            if(node.parent.name == "PlayScene") break;            
            pos = pos.subtract(node.parent.position)
            node = node.parent
        }
        return pos;
    }

    static iRand(min: number, max: number) {
        return Math.floor(Math.random() * (max - min + 0.9)) + min;
    }

    static addToParent(node: Node, parent: Node) {
        let des = node.getWorldPosition();
        let rot = node.getWorldRotation();
        let scale = node.getWorldScale();
        node.parent = parent;
        node.setWorldPosition(des);
        node.setWorldRotation(rot);
        node.setWorldScale(scale);
    }

    static shuffleArray<T>(array: T[], indices: number[] = []): T[] {
        // Lấy độ dài của mảng
        const n = array.length;
        // Thực hiện xáo trộn theo thuật toán Fisher-Yates
        for (let i = n - 1; i > 0; i--) {
            // Chọn một chỉ số ngẫu nhiên từ 0 đến i
            let j = 0;
            if(indices.length == 0) {
                j = Math.floor(Math.random() * (i + 1));
            } else {
                j = indices.shift() || 0;
            }
            // Hoán đổi phần tử tại vị trí i với phần tử tại vị trí j
            [array[i], array[j]] = [array[j], array[i]];
        }
        // console.log(JSON.stringify(ind));
        
        return array;
    }
    static lerpParabola(A: Vec3, B: Vec3, t: number, height: number, peak: number): Vec3 {
        const linear = new Vec3();
        Vec3.lerp(linear, A, B, t);

        // Parabola: 0 tại t=0, t=1; đạt max tại peak
        let curve = (t * (1 - t)) / (peak * (1 - peak));

        // tránh vượt quá do sai số
        // curve = Math.max(0, Math.min(1, curve));

        const offset = new Vec3(0, curve * height, 0);

        return linear.add(offset);
    }
    
    /**
     * @en Test rect and rect
     * @zh 测试矩形与矩形是否相交
     */
    static rectRect (a: Rect, b: Rect, delta: number = 0): boolean {
        // jshint camelcase:false

        const a_min_x = a.x;
        const a_min_y = a.y;
        const a_max_x = a.x + a.width;
        const a_max_y = a.y + a.height;

        const b_min_x = b.x;
        const b_min_y = b.y;
        const b_max_x = b.x + b.width;
        const b_max_y = b.y + b.height;

        return (a_min_x < b_max_x - delta
            && a_max_x - delta > b_min_x
            && a_min_y < b_max_y - delta
            && a_max_y - delta > b_min_y) ||
            (b_min_x < a_max_x - delta
            && b_max_x - delta > a_min_x
            && b_min_y < a_max_y - delta
            && b_max_y - delta > a_min_y);
    }

    static getBox(b: Node) {
        let ut1 = b.getComponent(UITransform);
        let scale1 = b.getWorldScale();
        let w1 = ut1.width * scale1.x;
        let h1 = ut1.height * scale1.y;
        let wpos1 = b.getWorldPosition();
        let box = rect(wpos1.x - w1/2, wpos1.y - h1/2, w1, h1);
        return box;
    }

    static simplifyPath(path: Vec2[]): Vec2[] {

        if (path.length <= 2)
            return path;


        const result: Vec2[] = [];

        result.push(path[0]);


        for (let i = 1; i < path.length - 1; i++) {

            const prev = path[i - 1];
            const curr = path[i];
            const next = path[i + 1];


            const v1 = new Vec2(
                curr.x - prev.x,
                curr.y - prev.y
            );

            const v2 = new Vec2(
                next.x - curr.x,
                next.y - curr.y
            );


            // cross 2D
            const cross = v1.x * v2.y - v1.y * v2.x;


            // cùng hướng => bỏ điểm giữa
            if (Math.abs(cross) < 0.0001) {
                continue;
            }


            result.push(curr);
        }


        result.push(path[path.length - 1]);

        return result;
    }
    static simplifyPathWRange(path: Vec3[], minDistance: number): Vec3[] {

    if (path.length <= 2)
        return [...path];

    const result: Vec3[] = [];
    result.push(path[0]);

    let i = 1;

    while (i < path.length - 1) {

        const prev = result[result.length - 1];
        const curr = path[i];

        if (Vec3.distance(prev, curr) < minDistance) {
            // Bỏ điểm hiện tại
            i++;
            continue;
        }

        result.push(curr);
        i++;
    }

    // luôn giữ điểm cuối
    result.push(path[path.length - 1]);

    return result;
    }

    static getWpos(lpos: Vec3, node: Node): Vec3 {
        let matrix = node.parent.getWorldMatrix();
        return Vec3.transformMat4(v3(), lpos, matrix);
    }
}

export const cEasing = (type: TweenEasing, param: number = 2) => {
    switch(type) {
        case 'linear':
            return (k: number) => k;
        case 'smooth':
            return (k: number) => k * k * (3 - 2 * k);
        case 'fade':
            return (k: number) => k * k * k * (k * (k * 6 - 15) + 10);
        case 'constant':
            return (k: number) => k >= 1 ? 1 : 0;
        case 'quadIn':
            return (k: number) => Math.pow(k, 2);
        case 'quadOut':
            return (k: number) => 1 - Math.pow(1 - k, 2);
        case 'quadInOut':
            return (k: number) => k < 0.5 ? 2 * Math.pow(k, 2) : 1 - 2 * Math.pow(1 - k, 2);
        case 'quadOutIn':
            return (k: number) => k < 0.5 ? 1 - 2 * Math.pow(1 - 2 * k, 2) : 2 * Math.pow(2 * k - 1, 2);
        case 'cubicIn':
            return (k: number) => Math.pow(k, 3);
        case 'cubicOut':
            return (k: number) => 1 - Math.pow(1 - k, 3);
        case 'cubicInOut':
            return (k: number) => k < 0.5 ? 4 * Math.pow(k, 3) : 1 - 4 * Math.pow(1 - k, 3);
        case 'cubicOutIn':
            return (k: number) => k < 0.5 ? 1 - 4 * Math.pow(1 - 2 * k, 3) : 4 * Math.pow(2 * k - 1, 3);
        case 'quartIn':
            return (k: number) => Math.pow(k, 4);
        case 'quartOut':
            return (k: number) => 1 - Math.pow(1 - k, 4);
        case 'quartInOut':
            return (k: number) => k < 0.5 ? 8 * Math.pow(k, 4) : 1 - 8 * Math.pow(1 - k, 4);
        case 'quartOutIn':
            return (k: number) => k < 0.5 ? 1 - 8 * Math.pow(1 - 2 * k, 4) : 8 * Math.pow(2 * k - 1, 4);
        case 'quintIn':
            return (k: number) => Math.pow(k, 5);
        case 'quintOut':
            return (k: number) => 1 - Math.pow(1 - k, 5);
        case 'quintInOut':
            return (k: number) => k < 0.5 ? 16 * Math.pow(k, 5) : 1 - 16 * Math.pow(1 - k, 5);
        case 'quintOutIn':
            return (k: number) => k < 0.5 ? 1 - 16 * Math.pow(1 - 2 * k, 5) : 16 * Math.pow(2 * k - 1, 5);
        case 'sineIn':
            return (k: number) => 1 - Math.cos(k * Math.PI / 2);
        case 'sineOut':
            return (k: number) => Math.sin(k * Math.PI / 2);
        case 'sineInOut':
            return (k: number) => -(Math.cos(Math.PI * k) - 1) / 2;
        case 'sineOutIn':
            return (k: number) => k < 0.5 ? Math.sin(Math.PI * k) / 2 : 1 - Math.sin(Math.PI * (k - 0.5)) / 2;
        case 'expoIn':
            return (k: number) => k === 0 ? 0 : Math.pow(2, 10 * (k - 1));
        case 'expoOut':
            return (k: number) => k === 1 ? 1 : 1 - Math.pow(2, -10 * k);
        case 'expoInOut':
            return (k: number) => k === 0 ? 0 : k === 1 ? 1 : k < 0.5 ? Math.pow(2, 20 * k - 10) / 2 : (2 - Math.pow(2, -20 * k + 10)) / 2;
        case 'expoOutIn':
            return (k: number) => k < 0.5 ? (1 - Math.pow(2, -20 * k)) / 2 : (Math.pow(2, 20 * k - 10) + 1) / 2;
        case 'circIn':
            return (k: number) => 1 - Math.sqrt(1 - Math.pow(k, 2));
        case 'circOut':
            return (k: number) => Math.sqrt(1 - Math.pow(k - 1, 2));
        case 'circInOut':
            return (k: number) => k < 0.5 ? (1 - Math.sqrt(1 - 4 * Math.pow(k, 2))) / 2 : (Math.sqrt(1 - 4 * Math.pow(k - 1, 2)) + 1) / 2;
        case 'circOutIn':
            return (k: number) => k < 0.5 ? Math.sqrt(1 - Math.pow(2 * k - 1, 2)) / 2 : (2 - Math.sqrt(1 - Math.pow(2 * k - 1, 2))) / 2;
        case 'elasticIn':
            return (k: number) => {
                const p = param / 10; // period
                const a = 1; // amplitude
                return k === 0 ? 0 : k === 1 ? 1 : -a * Math.pow(2, 10 * (k - 1)) * Math.sin((k - 1 - p / 4) * (2 * Math.PI) / p);
            };
        case 'elasticOut':
            return (k: number) => {
                const p = param / 10;
                const a = 1;
                return k === 0 ? 0 : k === 1 ? 1 : a * Math.pow(2, -10 * k) * Math.sin((k - p / 4) * (2 * Math.PI) / p) + 1;
            };
        case 'elasticInOut':
            return (k: number) => {
                const p = param / 10;
                const a = 1;
                if (k === 0) return 0;
                if (k === 1) return 1;
                if (k < 0.5) return -0.5 * a * Math.pow(2, 20 * k - 10) * Math.sin((20 * k - 11.125) * (2 * Math.PI) / p);
                return 0.5 * a * Math.pow(2, -20 * k + 10) * Math.sin((20 * k - 11.125) * (2 * Math.PI) / p) + 1;
            };
        case 'elasticOutIn':
            return (k: number) => k < 0.5 ? cEasing('elasticOut')(2 * k) / 2 : cEasing('elasticIn')(2 * k - 1) / 2 + 0.5;
        case 'backIn':
            return (k: number) => k * k * ((param + 1) * k - param);
        case 'backOut':
            return (k: number) => {
                const s = param;
                return 1 + (k - 1) * (k - 1) * ((s + 1) * (k - 1) + s);
            };
        case 'backInOut':
            return (k: number) => {
                const s = param;
                if (k < 0.5) return 2 * k * k * ((s + 1) * 2 * k - s);
                return 1 + 2 * (k - 1) * (k - 1) * ((s + 1) * (k - 1) + s);
            };
        case 'backOutIn':
            return (k: number) => k < 0.5 ? cEasing('backOut')(2 * k) / 2 : cEasing('backIn')(2 * k - 1) / 2 + 0.5;
        case 'bounceIn':
            return (k: number) => {
                const bounceFactor = Math.max(0.00001, param);
                return 1 - cEasing('bounceOut', bounceFactor)(1 - k);
            };
        case 'bounceOut':
            return (k: number) => {
                if (k <= 0) return 0;
                if (k >= 1) return 1;

                const bounceFactor = Math.max(1, Math.round(param));
                let adjustedK = k * bounceFactor;
                if (adjustedK >= 1) return 1;

                if (adjustedK < 1 / 2.75) return 7.5625 * adjustedK * adjustedK;
                if (adjustedK < 2 / 2.75) return 7.5625 * (adjustedK -= 1.5 / 2.75) * adjustedK + 0.75;
                if (adjustedK < 2.5 / 2.75) return 7.5625 * (adjustedK -= 2.25 / 2.75) * adjustedK + 0.9375;
                return 7.5625 * (adjustedK -= 2.625 / 2.75) * adjustedK + 0.984375;
            };
        case 'bounceInOut':
            return (k: number) => k < 0.5 ? cEasing('bounceIn')(2 * k) / 2 : cEasing('bounceOut')(2 * k - 1) / 2 + 0.5;
        case 'bounceOutIn':
            return (k: number) => k < 0.5 ? cEasing('bounceOut')(2 * k) / 2 : cEasing('bounceIn')(2 * k - 1) / 2 + 0.5;
        default:
            return (k: number) => k;
    }
}


// Pinch zoom / pan một node: const z = new Zoom(); z.thingNode = node; z.camera = ui.wCamera; z.binding();
export class Zoom {
    
    
    binding() {
        if(!pc) return;
        pc.bindingStart = this.onTouchStart.bind(this);
        pc.bindingMove = this.onTouchMove.bind(this);
        pc.bindingEnd = this.onTouchEnd.bind(this);
    }
    // Node được zoom / pan.
    thingNode: Node = null
    // Camera ortho đang vẽ thingNode (ví dụ ui.wCamera), dùng đổi độ dời trên màn hình sang world khi pan.
    camera: Camera = null;
    minScale: number = 0.5;
    maxScale: number = 3;
    // Giới hạn pan theo position local của thingNode, nhân với scale hiện tại.
    maxMoveX: number = 10;
    maxMoveY: number = 10;
    private noCameraWarned: boolean = false;
    // Hook gọi sau mỗi lần zoom/pan (ví dụ để game đặt lại tay hướng dẫn).
    onChanged() {}
    onTouchStart(event: EventTouch) {}

    zoomBy(delta: number) {
        if(!this.thingNode) return;
        let scale = this.thingNode.scale.x;
        scale += delta;
        scale = misc.clampf(scale, this.minScale, this.maxScale);
        this.thingNode.scale = v3(scale, scale, scale);
        this.onChanged();
    }

    onTouchMove(event: EventTouch) {
        if(!event || !this.thingNode) return;
        // getTouches() chỉ chứa ngón vừa di chuyển; getAllTouches() chứa mọi ngón đang chạm.
        let all = event.getAllTouches();
        if(all.length >= 2) {
            // Handler chạy 1 lần cho mỗi ngón di chuyển trong cùng event: chỉ zoom ở lần đầu.
            if(event.touch !== event.getTouches()[0]) return;
            let cur = Vec2.distance(all[0].getUILocation(), all[1].getUILocation());
            let prev = Vec2.distance(all[0].getUIPreviousLocation(), all[1].getUIPreviousLocation());
            this.zoomBy((cur - prev)/2000);
            return;
        }
        this.pan(event);
    }

    private pan(event: EventTouch) {
        if(!this.camera) {
            if(!this.noCameraWarned) {
                this.noCameraWarned = true;
                console.warn('Zoom.camera chưa được gán: bỏ qua pan');
            }
            return;
        }
        let cur = event.getLocation();
        let prev = event.getPreviousLocation();
        let delta = this.camera.screenToWorld(v3(cur.x, cur.y, 0))
            .subtract(this.camera.screenToWorld(v3(prev.x, prev.y, 0)));
        this.thingNode.worldPosition = this.thingNode.getWorldPosition().add(delta);
        let tp = this.thingNode.position.clone();
        let maxX = this.thingNode.scale.x * this.maxMoveX;
        let maxY = this.thingNode.scale.y * this.maxMoveY;
        tp.x = misc.clampf(tp.x, -maxX, maxX);
        tp.y = misc.clampf(tp.y, -maxY, maxY);
        this.thingNode.position = tp;
        this.onChanged();
    }

    onTouchEnd(event: EventTouch) {}
}
