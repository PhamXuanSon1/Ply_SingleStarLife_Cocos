import { _decorator, Animation, Button, Camera, Component, Enum, Label, misc, Node, UITransform, v3, Vec3, view} from 'cc';
import { pc, PointerController } from './PointerController';
import { FxType, Ply_SoundManager } from './Ply_SoundManager';
import { gc } from '../Tool/GameController';
import { AppLovinAnalytics } from '../Tool/AppLovinAnalytics';
const { ccclass, property } = _decorator;

export enum BindUIType {
    Left,
    Right,
    Top,
    Bottom
}

export var ui: UI;

@ccclass("BindingUI")
export class BindingUI {
    @property([Node])
    binds: Node[] = [];
    @property({type: Enum(BindUIType)})
    type: BindUIType = BindUIType.Left;
}

@ccclass('UI')
export class UI extends Component {

    @property(Camera)
    uiCamera: Camera = null!;
    @property(Camera)
    wCamera: Camera = null!;

    @property(Node)
    fail: Node = null!;
    @property(Node)
    win: Node = null!;

    @property([Node])
    endOffs: Node[] = [];
    @property([Node])
    fisrtOn: Node[] = [];
    @property([Node])
    firstOff: Node[] = [];
    @property([Node])
    adaptUIs: Node[] = [];
    @property([Node])
    portraitNodes: Node[] = [];
    @property([Node])
    landscapeNodes: Node[] = [];
    @property([Node])
    gameplays: Node[] = []
    @property([Node])
    widthNodes: Node[] = []
      
    @property([BindingUI])
    bindings: BindingUI[] = [];

    scale: number = 0
    width: number = 0;
    height: number = 0;

    onLoad() {
        ui = this;
    }

    bindingToStore() {
        pc.unBindingEvent();
        pc.onStore();
        // Nút trên endcard có cc.Button nên nuốt touch, handler toàn cục không chạy. Click chỉ bắn khi nhả tay
        // trong nút; đè nút rồi kéo ra ngoài mới thả thì thành TOUCH_CANCEL: cũng mở store để "chạm đâu cũng ra store".
        [this.win, this.fail].forEach(endcard => endcard?.getComponentsInChildren(Button).forEach(button => {
            button.node.on(Node.EventType.TOUCH_CANCEL, this.openStore, this);
        }));
    }

    private lastStoreTime = 0;
    /** CTA: tắt âm thanh rồi mở store. Chặn gọi lặp trong 500 ms (hai ngón chạm cùng lúc, nút + nền). */
    openStore(...args: any) {
        const now = Date.now();
        if (now - this.lastStoreTime < 500) return;
        this.lastStoreTime = now;
        Ply_SoundManager.Ins?.stopAll();
        console.log('openStore');
        gc.redirectToStore();
    }

    
    first: boolean = true;
    firstMove() {
        if(this.first) {
            this.first = false;
            this.fisrtOn.forEach(node => node.active = true);
            this.firstOff.forEach(node => node.active = false);
            AppLovinAnalytics.challengeStarted();
        }
    }

    onLose() {
        if(this.win.active || this.fail.active) return;
        this.fail.active = true;
        gc.gameEnd();
        this.bindingToStore();     
        Ply_SoundManager.Ins?.playFx(FxType.Lose);   
        this.endOffs.forEach(button => {
            button.active = false;
        });
        AppLovinAnalytics.challengeFailed();
        AppLovinAnalytics.endcardShown();
    }

    onWin() {
        if(this.win.active || this.fail.active) return;
        this.win.active = true;
        gc.gameEnd();
        this.bindingToStore();     
        Ply_SoundManager.Ins?.playFx(FxType.Win);
        this.endOffs.forEach(button => {
            button.active = false;
        });
        AppLovinAnalytics.challengeSolved();
        AppLovinAnalytics.endcardShown();
    }

    @property(BindingUI)
    topNode: BindingUI = null!;
    @property(BindingUI)
    bottomNode: BindingUI = null!;
    @property(BindingUI)
    leftNode: BindingUI = null!;
    @property(BindingUI)
    rightNode: BindingUI = null!;

    getEdge(type: BindUIType) {
        switch(type) {
            case BindUIType.Top:
                return this.topNode.binds[0].getWorldPosition().y;
            case BindUIType.Bottom:
                return this.bottomNode.binds[0].getWorldPosition().y;
            case BindUIType.Left:
                return this.leftNode.binds[0].getWorldPosition().x;
            case BindUIType.Right:
                return this.rightNode.binds[0].getWorldPosition().x;
        }
    }

    // Vị trí gốc của 4 marker mép (lưu một lần), để mỗi lần resize tính lại từ gốc
    // thay vì cộng dồn pos của UICam vào vị trí hiện tại (trôi dần khi UICam không ở (0,0,0)).
    private markerBase: Map<Node, Vec3> = new Map();
    private markerOrigin(node: Node): Vec3 {
        let base = this.markerBase.get(node);
        if (!base) {
            base = node.position.clone();
            this.markerBase.set(node, base);
        }
        return base;
    }

    bind() {
        const pos = this.uiCamera.node.position;
        const top = this.topNode.binds[0], bottom = this.bottomNode.binds[0];
        const left = this.leftNode.binds[0], right = this.rightNode.binds[0];
        top.position = v3(this.markerOrigin(top).x + pos.x, this.height + pos.y, this.markerOrigin(top).z);
        bottom.position = v3(this.markerOrigin(bottom).x + pos.x, -this.height + pos.y, this.markerOrigin(bottom).z);
        left.position = v3(-this.width + pos.x, this.markerOrigin(left).y + pos.y, this.markerOrigin(left).z);
        right.position = v3(this.width + pos.x, this.markerOrigin(right).y + pos.y, this.markerOrigin(right).z);


        this.bindings.forEach(bind => {
            bind.binds.forEach(item => {
                item.position = item.position.clone();
                let pos = item.getWorldPosition();
                switch(bind.type) {
                    case BindUIType.Top:
                        pos.y = this.getEdge(bind.type);
                        break;
                    case BindUIType.Bottom:
                        pos.y = this.getEdge(bind.type);
                        break;
                    case BindUIType.Left:
                        pos.x = this.getEdge(bind.type);
                        break;
                    case BindUIType.Right:
                        pos.x = this.getEdge(bind.type);
                        break;
                }
                let lpos = item.parent.inverseTransformPoint(v3(), pos);
                item.position = lpos;
            })            
        })   
    }

    
    resize(scale: number = this.scale) {
        this.scale = scale;
        this.height = this.uiCamera.orthoHeight;
        this.width = 1080/2350 * this.height * scale;  
        let max = 2;
        if(this.width / this.height < 1.5) {
            scale = misc.clampf(scale, 1, max);
            this.gameplays.forEach((item) => {
                item.scale = v3(1, 1, 1).multiplyScalar(1*scale);          
            })  
            this.portraitNodes.forEach((item) => {
                item.active = true;
            });
            this.landscapeNodes.forEach((item) => {
                item.active = false;
            });
            this.adaptUIs.forEach((item) => {
                item.scale = v3(1, 1, 1);
            });
        } else {
            this.gameplays.forEach((item) => {
                item.scale = v3(1, 1, 1).multiplyScalar(max);          
            })  
            this.portraitNodes.forEach((item) => {
                item.active = false;
            });
            this.landscapeNodes.forEach((item) => {
                item.active = true;
            });
            this.adaptUIs.forEach((item) => {
                item.scale = v3(1, 1, 1).multiplyScalar(2);
            });

        }
        this.widthNodes.forEach((item) => {
            let x = item.getWorldScale().x;
            let uit = item.getComponent(UITransform)!;
            uit.width = this.width / x * 2;
        })
        this.bind();  
        
    }

    update(dt: number) {  
        let size = view.getVisibleSize();
        let scale = size.width/1080;
        if(scale != this.scale) {
            this.resize(scale);
        }
    }
}