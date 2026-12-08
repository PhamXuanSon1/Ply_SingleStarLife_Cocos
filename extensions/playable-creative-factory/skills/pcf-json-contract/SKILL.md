---
name: pcf-json-contract
description: Hợp đồng JSON của Playable Creative Factory - runtime Creative (CreativeLoader, creative.level/applyParams/feature/color/skin), schema creative pcf-creative/1 và contract pcf-contract/1, cách data hoá gameplay của một game đã export để mọi level/vật thể/màu/số liệu đổi được bằng JSON trên cùng một scene. Đọc khi data hoá, tạo hoặc duyệt creative.
---

# Hợp đồng JSON: một scene, creative là JSON

<!-- PCF:FIXED-START (tool kiểm tra: khối này không được sửa) -->
## Luật cố định (người dùng yêu cầu)

1. **Một scene, một bộ code cho mọi creative.** Creative khác nhau chỉ ở file `creatives/levels/<id>.json`. Không tạo scene mới, không nhân bản prefab/script theo từng creative, không setup tay trên scene cho từng level.
2. **Đổi vật thể A thành B không đổi luật**: dùng skin slot (`skin.<slot>.prefab|mesh|material|sprite|tint|scale`) hoặc param asset (`"@prefab:B"`). Luật chơi cốt lõi (`contract.coreRules`) giữ nguyên.
3. **Logic mới chỉ sau cờ feature**: `creative.feature('<key>')`, khai báo trong `contract.features`, mặc định tắt = hành vi cũ. Creative cũ (baseline, bản đã duyệt) phải chạy y như trước.
4. **Creative gốc (baseline, thường `c0000`) tái hiện đúng game** trước khi data hoá. Mọi creative khác so với nó.
5. **Tool sở hữu**: runtime `assets/7.Scripts/Creative/` (không sửa), `assets/9.Levels/creatives/active.json` (nút Áp dụng ghi), `creatives/board.json` (trạng thái duyệt). AI không ghi các file này.
6. **Asset của creative phải nằm trong kho** `assets/9.Levels/creatives/CreativeAssets.prefab` và `contract.assets`; tên asset = tên file không đuôi. Kho càng lớn bản build càng nặng: chỉ đăng ký asset creative thật sự dùng.
7. Creative phải qua `node .pcf/tools/pcf.js validate <id>` (hợp đồng + `creatives/validate.js`) trước khi coi là xong.
<!-- PCF:FIXED-END -->

## Runtime (`assets/7.Scripts/Creative/`)

```ts
import { creative } from '../Creative/Creative';
creative.level(this.level.json)           // level của creative, không có thì fallback
creative.applyParams(this)                // ghi đè @property bằng params[<tên class>] (số, bool, chuỗi, Color '#hex', Vec3 [x,y,z], asset "@loại:tên")
creative.param('LevelController', 'timeLimit', 30)
creative.feature('timer')                 // cờ (bool hoặc object cấu hình), mặc định false
creative.color('red', this.redColor)      // palette[key], hoặc '#hex' viết thẳng
creative.text('goal', 'Clear all!')
creative.prefabFor('bus', this.busPrefab) // skin.bus.prefab nếu có
creative.applySkin('bus', node)           // hidden, mesh, material, sprite, tint, scale lên node + con
creative.id / creative.data
```

- `CreativeLoader` (node `Creative`, executionOrder -1000) nạp `active.json` trong onLoad, trước onLoad mặc định của mọi component trong scene. Đọc creative trong `start()` là chắc chắn nhất.
- `window.__PCF_CREATIVE__` (tool chụp thumbnail, `playtest.js --creative`, Build hàng loạt của Creative Board) thay cho `active.json` ở mọi bản, kể cả release (runtime v2); `window.__pcf.id` (chỉ preview / debug) cho biết creative nào đang chạy. Vì vậy gameplay chỉ được đọc creative qua `creative.*`, không đọc thẳng `active.json` hay JsonAsset của level: bản build hàng loạt chỉ đổi biến này.
- Gắn vào scene: `node .pcf/tools/pcf.js attach-loader` (một lần). Type id CreativeLoader `b94f2ZIUfhAvJf1cn5bSxh8`, `active.json` uuid `8909d642-31b6-41c5-8503-55c9c2af1d01`, `CreativeAssets.prefab` uuid `5ee129c8-11bc-4cf6-ab4b-a00b02c04ee2`, CreativeAssets type id `aa37cYg+0pJgYju1ujzBxW2`.
- Thêm asset vào kho: sửa mảng tương ứng (`prefabs`, `sprites`, `materials`, `meshes`, `textures`, `audios`, `jsons`) của object CreativeAssets trong `CreativeAssets.prefab`, phần tử dạng `{"__uuid__": "<uuid>", "__expectedType__": "cc.Prefab"}` (mesh trong fbx/glb: `"<uuid>@<subId>"`, `cc.Mesh`; sprite: `"<uuid>@f9941"`, `cc.SpriteFrame`). Chạy `validate assets`.

## Schema creative `pcf-creative/1`

```json
{
  "$schema": "pcf-creative/1",
  "id": "c0007",
  "name": "Tàu hoả thay xe buýt, 3 màu",
  "base": "c0000",
  "tags": ["skin", "easy"],
  "level": { "…": "đầy đủ theo schema level của game" },
  "params": { "LevelController": { "fastRate": 2.2 } },
  "skin": { "bus": { "prefab": "Train", "tint": "#ff7043", "scale": 1.1 } },
  "palette": { "red": "#e53935" },
  "features": { "timer": { "seconds": 30 } },
  "text": { "goal": "Đưa khách lên tàu!" },
  "notes": "Ý tưởng, nguồn tham khảo, điều người duyệt nên để ý"
}
```

`level` luôn đầy đủ (runtime không trộn với nền); `params` / `skin` / `palette` / `features` / `text` chỉ ghi phần khác nền. Tool tự thêm `source` (job, prompt) và `created`.

## Schema hợp đồng `pcf-contract/1` (`creatives/contract.json`)

```json
{
  "$schema": "pcf-contract/1",
  "game": "Bustopia", "genre": "bus sort / color match",
  "coreRules": ["Chạm cabin thì khách cùng màu lên xe cùng màu", "Hết chỗ chờ thì thua", "Hết khách thì thắng"],
  "level": { "doc": "cabins: mảng cột, mỗi cabin {color, count}; buses: thứ tự xe", "requiredKeys": ["cabins", "buses"], "constraints": ["số khách mỗi màu = số ghế xe màu đó"] },
  "params": { "LevelController": { "fastRate": { "type": "number", "min": 1, "max": 4, "default": 1.8, "doc": "tốc độ nút 2x" } } },
  "skins": { "bus": { "doc": "xe chở khách", "accepts": ["prefab", "tint", "scale"] } },
  "features": {},
  "palette": { "red": "#e74c3c" },
  "texts": {},
  "assets": { "prefab": ["Bus", "Train"], "sprite": [], "material": [], "mesh": [] },
  "baseline": "c0000",
  "thumb": { "wait": 1500, "steps": [] }
}
```

- `params.<Class>.<prop>.type`: `number` (min/max/integer), `boolean`, `string` (enum), `color`, `vec3`, `array`, `asset`. Tool từ chối param không khai báo.
- `thumb.steps`: chạm trước khi chụp (toạ độ 0..1 theo canvas), dùng khi màn đầu che level (tutorial). Đa số game để trống.
- `creatives/validate.js` (node thuần, không require ngoài): `module.exports = (creative, contract) => ['lỗi', …]`. Dùng cho luật level: giải được, đủ cặp/bộ, toạ độ trong khung, không trùng ô.

## Data hoá nhanh

1. Tìm điểm vào: component điều khiển màn và chỗ đọc level JSON (`grep -rn "JsonAsset\|\.json as" assets/7.Scripts/Gameplay`).
2. `creative.level(...)` ở chỗ đọc level; `creative.applyParams(this)` đầu onLoad/start của từng component có số liệu.
3. Chỗ `instantiate(this.xxxPrefab)` của vật thể chính → `creative.prefabFor('<slot>', this.xxxPrefab)` + `applySkin`.
4. Bảng màu → `creative.color(key, cũ)`.
5. `attach-loader`, viết contract + `c0000`, `validate`, `shot c0000` so với trước khi sửa.
6. Prefab thay thế phải có cùng cấu trúc component mà gameplay cần (collider, script hành vi, điểm neo). Không cùng cấu trúc thì dùng `mesh`/`material`/`sprite` của slot thay vì `prefab`.

## Kinh nghiệm (AI cập nhật sau mỗi job)

- Khi trích @property tự động để sinh contract: sinh theo từng component (131 param/14 component) rồi chỉ giữ số/màu/vec3/chuỗi; asset/node để ngoài [Bustopia, 2026-11-25]
- Khi data hoá level: để mọi luật ràng buộc (khách = ghế theo màu, 1..3 cột, 3..6 slot, hướng, chồng ô) vào creatives/validate.js, vì playtest không bắt được level không giải được [Bustopia, 2026-11-25]
- Khi kho palette/prefab chỉ có mặc định: contract chỉ cho đổi màu qua palette, skin chỉ đổi prefab; ghi rõ giới hạn trong onboard-report để creative không hứa quá [Bustopia, 2026-11-25]
