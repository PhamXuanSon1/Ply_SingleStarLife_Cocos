import { _decorator, Component, JsonAsset, Prefab } from 'cc';
import { creative, CreativeData } from './Creative';
import { CreativeAssets } from './CreativeAssets';
const { ccclass, property, executionOrder } = _decorator;

/**
 * Nạp creative đang dùng vào singleton `creative` trước mọi gameplay.
 * Gắn trên node `Creative` (đặt TRÊN node World trong Hierarchy), một lần cho cả project:
 *   source = assets/9.Levels/creatives/active.json, assets = assets/9.Levels/creatives/CreativeAssets.prefab.
 * Trang có `window.__PCF_CREATIVE__` thì dùng nó (tool chụp thumbnail, playtest --creative, và bản release của
 * Build hàng loạt: Creative Board chèn JSON của từng creative vào HTML đã đóng gói, không build lại).
 */
@ccclass('CreativeLoader')
@executionOrder(-1000)
export class CreativeLoader extends Component {
    @property({ type: JsonAsset, tooltip: 'Creative đang dùng (Creative Board → Áp dụng ghi vào file này)' })
    source: JsonAsset = null!;

    @property({ type: Prefab, tooltip: 'Prefab có component CreativeAssets: kho asset creative gọi bằng tên' })
    assets: Prefab = null!;

    onLoad() {
        let data: CreativeData = (this.source && (this.source.json as CreativeData)) || {};
        // Mọi bản (preview, debug, release): trang có window.__PCF_CREATIVE__ thì dùng nó thay active.json.
        // Build hàng loạt của Creative Board build MỘT lần rồi chèn <script id="pcf-creative"> vào HTML của từng bản.
        const injected = (globalThis as any).__PCF_CREATIVE__;
        if (injected && typeof injected === 'object') data = injected;
        const lib = this.assets && this.assets.data ? this.assets.data.getComponent(CreativeAssets) : null;
        creative.init(data, lib);
    }
}
