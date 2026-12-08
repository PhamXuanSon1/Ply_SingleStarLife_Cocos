import { _decorator, AudioClip, Component, JsonAsset, Material, Mesh, Prefab, SpriteFrame, Texture2D } from 'cc';
import { CreativeAssetLookup } from './Creative';
const { ccclass, property } = _decorator;

/**
 * Kho asset đặt tên của Creative Factory (gắn trên `assets/9.Levels/creatives/CreativeAssets.prefab`).
 * Creative JSON chỉ gọi asset bằng tên (tên file, không đuôi). Asset không có trong kho (và không được scene
 * tham chiếu) thì không vào build. Kho càng nhiều asset thì bản build càng nặng: chỉ để asset creative thật sự dùng.
 */
@ccclass('CreativeAssets')
export class CreativeAssets extends Component implements CreativeAssetLookup {
    @property([Prefab]) prefabs: Prefab[] = [];
    @property([SpriteFrame]) sprites: SpriteFrame[] = [];
    @property([Material]) materials: Material[] = [];
    @property([Mesh]) meshes: Mesh[] = [];
    @property([Texture2D]) textures: Texture2D[] = [];
    @property([AudioClip]) audios: AudioClip[] = [];
    @property([JsonAsset]) jsons: JsonAsset[] = [];

    find(kind: string, name: string): any {
        const lists: Record<string, any[]> = {
            prefab: this.prefabs, sprite: this.sprites, material: this.materials, mesh: this.meshes,
            texture: this.textures, audio: this.audios, json: this.jsons,
        };
        const pick = (list: any[]) => (list || []).find((a) => a && (a.name === name || String(a.name).replace(/\.[^.]+$/, '') === name));
        if (kind !== 'any') return lists[kind] ? pick(lists[kind]) || null : null;
        for (const k of Object.keys(lists)) { const a = pick(lists[k]); if (a) return a; }
        return null;
    }
}
