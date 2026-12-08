# Playable Ads Base: Cocos Creator 3.8.8

Đây là template dùng chung cho mọi dự án playable ads (quảng cáo HTML5 chạy trên AppLovin, Unity, Mintegral, Google, Facebook, IronSource, TikTok…). Mỗi game mới được tạo bằng cách copy base này rồi thêm gameplay.

File này là **bản đồ cấu trúc**: đọc nó trước khi làm bất cứ việc gì trong repo. Chi tiết nằm trong `docs/`.

> **Người dùng gửi một đường dẫn hoặc file** (APK/XAPK, thư mục export AssetRipper, project Unity) để làm game mới: làm theo [docs/06-port-from-unity.md](docs/06-port-from-unity.md).
> - Tự nhận dạng loại nguồn từ nội dung (§1), không hỏi lại.
> - Màu sắc/ánh sáng phải khớp game gốc khi đo pixel (§5).
> - Logic không được sót (§6).
> - Bước lặp lại (nhận dạng, soi YAML, đọc APK, chuyển mesh/anim, kiểm tra scene) dùng lệnh của `tools/unity-port` (docs/06 §11), không viết lại script.
> - Đồng thời làm theo [docs/00-new-project.md](docs/00-new-project.md) cho phần dựng game trên base.

| Tài liệu | Nội dung |
|---|---|
| [docs/00-new-project.md](docs/00-new-project.md) | **Quy trình chuẩn tạo game mới từ base**: làm lần lượt từ trên xuống là chạy được (đổi định danh, âm thanh, gameplay, layout, module, build, checklist) |
| [docs/06-port-from-unity.md](docs/06-port-from-unity.md) | **Port game Unity**: nhận dạng đầu vào (APK/XAPK/AAB, export AssetRipper, project Unity), rip bằng AssetRipper, quy đổi màu/ánh sáng/camera/trục, checklist logic, mẫu `PORT_NOTES.md` |
| [docs/01-scene-ui.md](docs/01-scene-ui.md) | Cây node PlayScene, camera/layer, hệ thống UI responsive, endcard, animation, bảng UUID script |
| [docs/02-scripts-api.md](docs/02-scripts-api.md) | API từng script trong `assets/7.Scripts` (public method, inspector property, cách dùng) |
| [docs/03-build-sdk.md](docs/03-build-sdk.md) | PlayableSDK, quy trình build bằng playable-ads-builder, hành vi từng network, tối ưu dung lượng |
| [docs/04-assets-config.md](docs/04-assets-config.md) | Kho asset (font, sprite, prefab, shader, material, atlas) và cấu hình project/engine |
| [docs/05-known-issues.md](docs/05-known-issues.md) | Danh sách bug và đồ cũ cần dọn, xếp theo mức ưu tiên |

---

## 1. Thông tin nhanh

| Mục | Giá trị |
|---|---|
| Engine | Cocos Creator **3.8.8** (`package.json → creator.version`). Trường `version: "3.6.0"` không phải version engine. |
| Ngôn ngữ | TypeScript, `strict: false` (`tsconfig.json`) |
| Scene | Chỉ có `assets/6.Scenes/PlayScene.scene` |
| Design resolution | **1080×2350** dọc, `fitHeight: true`, `fitWidth: false`. Hai số này bị hard-code trong `UI.ts`. |
| Render | `custom-pipeline` + module post-process. Scene đã **tắt HDR** (không tone-map): material 3D ra đúng màu. Đèn/ambient LDR đặt tương đương HDR cũ; game port ghi đè theo docs/06 §5.2. |
| Physics | `physics-ammo` (Bullet), gravity y = −20, không có collision group custom (DEFAULT va chạm DEFAULT) |
| Build | Web Mobile + extension `playable-ads-builder` → mỗi network 1 file HTML hoặc zip |
| Bundle | Không có `assets/resources`, không có asset bundle. **Asset (ảnh, âm, prefab, material) không được scene/prefab tham chiếu sẽ không vào build**, và `resources.load` sẽ không hoạt động. **Riêng script thì ngược lại: mọi `.ts` trong `assets/` đều được đóng gói**, dù không ai import hay gắn lên node. |

---

## 2. Cây thư mục

```
3DProjectTemplate/
├─ assets/
│  ├─ 0.Spines/                     trống. Module spine đang TẮT.
│  ├─ 1.Animations/Base/            Scale.anim (nhịp scale loop), Win.anim, Lose.anim (endcard)
│  ├─ 1.Animations/Gameplay/        trống, dành cho animation của game
│  ├─ 2.Fonts/                      3 TTF. Scene dùng: DVN-Fredoka-Bold (bắt buộc), LexendDeca-ExtraBold. Anton chỉ Clock.prefab dùng.
│  ├─ 3.Sprites/Base/               nút xanh, hình tay hướng dẫn, Particle.prefab (confetti). Dùng chung.
│  ├─ 3.Sprites/Gameplay/Misc/      Logo (⚠ đang là "Bus Escape"), nút Install, banner đáy (không node nào dùng), icon. THAY theo từng game.
│  ├─ 3.Sprites/Gameplay/Level/     trống
│  ├─ 4.Sounds/Use/                 TRỐNG. Project hiện không có file âm thanh nào.
│  ├─ 5.Prefabs/Misc/               Clock (chưa có ảnh), SplineLineRenderer (không scene nào dùng)
│  ├─ 5.Prefabs/Gameplay/           trống, dành cho prefab gameplay
│  ├─ 6.Scenes/PlayScene.scene
│  ├─ 7.Scripts/
│  │  ├─ Manager/   UI, SoundManager, PointerController (lõi) + Clock, InputManager, Joystick
│  │  ├─ Tool/      GameController (CTA), PlayableSDK.d.ts, AppLovinAnalytics, BuildVideoHelper
│  │  ├─ Pool/      PoolManager, PoolControl, PoolMember
│  │  ├─ Misc/      Ulis (helper chung), AStar, SplineLineRenderer
│  │  └─ Gameplay/  trống, dành cho script gameplay
│  └─ 8.Models/
│     ├─ Materials/  Misc/: 2D.mtl (sprite có chiều sâu trong World), Bg.mtl (nền tile), Line.mtl (SplineLineRenderer)
│     ├─ Shaders/    7 file .effect (sprite chỉnh màu, outline, gradient, gấp góc, PBR + outline, unlit texture/viền)
│     ├─ Textures/   Txt_All.png (texture màu cho material 3D, hiện chưa material nào dùng)
│     └─ Meshs/Main/ trống
├─ extensions/
│  ├─ funplay-cocos-mcp-plugin/     MCP server trong editor: AI chạy JS trong editor / scene, chụp preview… (xem §9)
│  ├─ playable-ads-builder/         build hook: web-mobile → HTML/zip cho từng network
│  ├─ playable-size-inspector/      menu Tools → Playable Size Inspector: đo và tối ưu dung lượng
│  └─ ply-preview/                  menu Tools → Ply Preview: xem thử các bản playable trong khung điện thoại giả lập
│                                   (kiểu Luna preview), chạy trên server preview Cocos (7456/ply-preview/) + QR cho
│                                   điện thoại; giả lập SDK network, bắt CTA, kiểm dung lượng/store link, duyệt bản;
│                                   preview scene đang mở với PlayableSDK giả. Chạy độc lập: cli.js. Xem README trong đó
│  ├─ playable-factory/             Tools → Playable Factory: video/APK/Unity/HTML → project game mới (AI port 1 level)
│  └─ playable-creative-factory/    Tools → Playable Creative Factory + Creative Board: trên project game đã export, AI tạo
│                                   hàng loạt creative (level / skin / màu / tham số / cờ feature) dạng JSON chạy trên cùng
│                                   1 scene (runtime CreativeLoader cài vào assets/7.Scripts/Creative), thumbnail, duyệt /
│                                   loại, phân trang; Build hàng loạt (build 1 lần → chèn JSON từng creative đã duyệt vào
│                                   HTML/zip, ra build/creatives/<Name>/<Mạng>/); skill pcf-*. Xem README trong đó
├─ tools/unity-port/                bộ tool port Unity → Cocos: u2c.py (soi nguồn, APK, mesh/anim, kiểm tra scene/script),
│                                   detect-input.sh, merge-splits.sh, extension Creator. Xem README trong đó và docs/06 §11
├─ tools/mcp.js                     gọi MCP của editor từ terminal (§9)
├─ settings/v2/packages/            cấu hình project, có commit (project.json, engine.json, builder.json…)
├─ docs/                            tài liệu chi tiết
├─ README.md                        ghi chú hậu xử lý bản Unity (một phần đã lỗi thời, xem docs/03 §8)
└─ library/ temp/ profiles/ build/  Cocos tự sinh, đã gitignore
```

Quy ước thư mục: tiền tố số sắp theo loại asset. Trong mỗi loại, `Base/` là đồ dùng chung của template, `Gameplay/` là đồ riêng của từng game.

---

## 3. Kiến trúc runtime

### 3.1 Scene graph

```
PlayScene
├─ OpenStore                 GameController       → gc  (gọi PlayableSDK)
├─ Directional Light
├─ Manager
│  ├─ SoundManager           SoundManager         → sm  (AudioSource con, theo thứ tự SoundType)
│  ├─ PoolControll           PoolControl (root = Root, poolAmounts = [])
│  │  ├─ Root                cha của các object trong pool (inactive)
│  │  └─ PoolManager         PoolManager          → pm
│  └─ PointerController      PointerController    → pc  (touch toàn cục + raycast)
├─ World                     layer DEFAULT. Đặt gameplay 3D ở đây.
│  └─ WCam                   camera ortho, orthoHeight 10, z = 100, nền đen
└─ UI                        layer UI_2D, RenderRoot2D (KHÔNG phải Canvas), script UI → ui
   ├─ UICam                  camera ortho, orthoHeight 2, chỉ render UI_2D
   ├─ Bindable               các nhóm UI dính mép: Top, Bottom (Left = logo, Right = CTA),
   │                         LeftLandscape (logo), RightLandscape (CTA), Text ("Tap to play")
   ├─ Binded                 4 marker mép màn hình (ẩn, do code đặt vị trí)
   └─ Endcard                Win / Lose (inactive, mỗi cái có Animation playOnLoad)
```

### 3.2 Singleton

Các manager dùng `export var` gán trong `onLoad`. Riêng SoundManager có thêm getter `SoundManager.ins` (trả về `sm`) cho BuildVideoHelper:

| Biến | Import | Vai trò |
|---|---|---|
| `ui` | `import { ui } from '../Manager/UI'` | layout responsive, endcard, CTA |
| `sm` | `import { sm, SoundType } from '../Manager/SoundManager'` | âm thanh |
| `pc` | `import { pc } from '../Manager/PointerController'` | input touch, raycast |
| `gc` | `import { gc } from '../Tool/GameController'` | gọi `PlayableSDK.download()` / `game_end()` |
| `pm` | `import { pm } from '../Pool/PoolManager'` | spawn/despawn object pool |

### 3.3 Luồng chạy

1. **Khởi động**: launcher của builder giải nén zip trong bộ nhớ → chạy `PlayableSDK.js` của network → `PlayableSDK.game_start()` → Cocos boot → các `onLoad` gán singleton.
2. **Chạm đầu tiên**: `pc.onTouchStart` → `firstMove()` → `sm.playBgMusic()` + `ui.firstMove()` (ẩn chữ "Tap to play", bật các node `fisrtOn`, gửi AppLovin `CHALLENGE_STARTED`).
3. **Gameplay**: game tự viết. Mỗi TOUCH_START, `pc` gọi `pc.bindingStart(e)`; khi chưa có ngón thứ hai thì raycast qua `ui.wCamera`, trúng collider thì gọi `pc.bindingHit(slot, hitPoint, e)`. Kéo/thả dùng `pc.bindingMove(e)` / `pc.bindingEnd(e)` (TOUCH_CANCEL cũng vào `bindingEnd`).
4. **Kết thúc**: game gọi `ui.onWin()` hoặc `ui.onLose()` → hiện endcard, gửi `PlayableSDK.game_end()` qua `gc.gameEnd()` (chỉ 1 lần), phát âm Win/Lose, ẩn nút CTA góc. Từ đó **chạm bất kỳ chỗ nào cũng mở store**.
5. **CTA**: nút Install hoặc nút TRY AGAIN / DOWNLOAD trên endcard (Button clickEvent → `UI.openStore`), hoặc chạm bất kỳ chỗ nào sau khi hiện endcard → `sm.stopAll()` (**tắt hết âm thanh cho tới hết phiên**, chủ ý) → `gc.redirectToStore()`: `PlayableSDK.download()` (chỉ khi có `PlayableSDK`), `gc.gameEnd()` (bỏ qua nếu đã gửi), rồi gửi AppLovin `CTA_CLICKED`.

Âm thanh tự mute (volume 0) khi trang bị ẩn (`Game.EVENT_HIDE`, `visibilitychange`, document `pause`) và bật lại volume khi trang hiện. Sau khi bấm CTA (`sm.stopAll()`), trang hiện lại cũng không có tiếng. Game **không** đăng ký `PlayableSDK.onMute/onUnmute/onPause/onResume` (chủ ý, giữ logic cũ).

### 3.4 UI responsive (đọc kỹ trước khi sửa UI)

- **Không dùng `cc.Canvas` hay `cc.Widget`.** UI là node nằm trong không gian 3D, có `RenderRoot2D`, được camera ortho `UICam` (orthoHeight 2) chụp lại. Các container UI có scale 0.01, tức 100 đơn vị UI bằng 1 đơn vị world.
- `UI.update()` đọc `view.getVisibleSize()` mỗi frame; khi kích thước đổi thì gọi `resize()`:
  - tỉ lệ W/H **< 1.5** → layout dọc: bật `portraitNodes`, `adaptUIs` scale 1, `gameplays` scale clamp(scale, 1, 2);
  - tỉ lệ W/H **≥ 1.5** → layout ngang: bật `landscapeNodes`, `adaptUIs` ×2, `gameplays` ×2.
- `bind()` đặt 4 marker `Binded/*` ra mép camera, rồi kéo mọi node trong `UI.bindings` dính vào mép Top/Bottom/Left/Right của nó.
- **Thêm UI mới**: đặt dưới `UI/Bindable/<Top|Bottom|…>`, layer **UI_2D**, container scale 0.01. Cần neo vào mép mới thì thêm một entry vào `UI.bindings`.
- Nút CTA có 4 tầng `OffBtn → Button → First → Render`, mỗi tầng do một danh sách trong UI quản lý (xem docs/01 §4). Đừng gộp các tầng này.

---

## 4. API dùng nhiều

```ts
import { tween, v3 } from 'cc';
import { ui } from '../Manager/UI';
import { sm, SoundType } from '../Manager/SoundManager';
import { pc } from '../Manager/PointerController';
import { pm } from '../Pool/PoolManager';
import { PoolType } from '../Pool/PoolMember';
import Ulis, { cEasing } from '../Misc/Ulis';

// Kết thúc game: tự gửi PlayableSDK.game_end() 1 lần, không cần gọi thêm
ui.onWin();                 // hoặc ui.onLose()
ui.openStore();             // mở store ngay (CTA); đồng thời sm.stopAll(): tắt hết âm thanh tới hết phiên

// Âm thanh: node con của Manager/SoundManager phải xếp đúng thứ tự enum SoundType
sm.playSound(SoundType.Click);
sm.playSoundDup(SoundType.Match);   // phát chồng nhiều lần cùng một SFX
sm.stopSound(SoundType.BGM);

// Pool theo prefab (không cần đăng ký): @property(Prefab) coin; object sinh ra nằm dưới PoolControll/Root (tắt), phải setParent sang World
const m = pm.spawn(this.coin, v3(0, 0, 0));   // pm.preload(this.coin, 20) để tạo sẵn
pm.despawn(m);                                // hoặc pm.despawn(m.node); không destroy node của pool
// Cách cũ: pm.spawn(PoolType.X) với prefab đã đăng ký trong PoolControll.poolAmounts

// Helper
Ulis.lerpParabola(a, b, t, height, 0.5);          // quỹ đạo nhảy/ném
tween(node).to(0.3, { scale: v3(1.2, 1.2, 1.2) }, { easing: cEasing('backOut', 3) }).start();

// Input gameplay: gán đè hook của PointerController (chạm trúng collider 3D qua ui.wCamera)
pc.bindingHit = (slot, hitPoint, e) => { /* slot = node có collider */ };
pc.bindingMove = (e) => { /* kéo */ };
pc.closestRayCastDetect(screenPos, ui.wCamera);   // raycast tay: { slot, hitPoint } | null
```

Danh sách đầy đủ ở [docs/02-scripts-api.md](docs/02-scripts-api.md).

---

## 5. Quy ước bắt buộc

- **Mỗi `.ts` phải commit kèm `.meta`.** UUID trong `.meta` là thứ scene/prefab dùng để tham chiếu script.
- **Giữ nguyên tên property đã serialize, kể cả khi sai chính tả**: `fisrtOn` (UI), `poolControll` (PoolManager). Đổi tên property sẽ làm scene mất giá trị đã gán. Riêng tên node (ví dụ `PoolControll`) thì đổi được, vì scene tham chiếu node theo id; tuy vậy nên giữ cho khớp tài liệu.
- **PlayableSDK chỉ tồn tại trong bản build của playable-ads-builder.** Trong preview hoặc bản web-mobile thô, nó là `undefined`, nên mọi lời gọi phải có guard (try/catch hoặc `typeof PlayableSDK !== 'undefined'`).
- So sánh network bằng chuỗi: `PlayableSDK.channel === "AppLovin"`. **Không dùng `CHANNEL.AppLovin`**: `CHANNEL` chỉ là `declare enum`, lúc chạy không tồn tại và sẽ gây ReferenceError.
- Âm thanh: mỗi `AudioSource` là một node con của `Manager/SoundManager`, xếp **đúng thứ tự enum `SoundType`** (BGM, Spawn, Full, Touch, Match, Pixel, Lose, Win, Block, Click).
- Pool: `pm.spawn(prefab)` với prefab lấy từ `@property`, hoặc cách cũ `PoolMember.type` + đăng ký `{prefab, amount}` trong `PoolControll.poolAmounts`. Không `destroy` node lấy từ pool; dùng `pm.despawn`.
- UI mới phải ở layer `UI_2D` (33554432). Gameplay ở layer `DEFAULT` (1073741824). Project chưa có layer custom.
- Ảnh import mặc định là `sprite-frame` (`.creator/default-meta.json`). Ảnh kiểu này vẫn có sub-asset texture (`<uuid>@6c48a`) để gán cho material 3D (như `Bg.mtl` dùng `BG.png`), nên không bắt buộc đổi type.
- Sprite đặt trong `World` cần có chiều sâu với mesh 3D thì dùng `8.Models/Materials/Misc/2D.mtl`; UI (UICam) dùng material mặc định. Uniform `alpha` trong `builtin-sprite.effect` là **ngưỡng cắt alpha** (discard nếu a < alpha), không phải độ mờ.
- Animation endcard dùng đường dẫn theo tên node: endcard phải có con tên đúng `Bg`, `Sprite` và `Sprite/Button`.

**Viết code gameplay** (chi tiết và ví dụ ở docs/00 §4.7):
- **Mỗi component một việc.** Tách logic thành component nhỏ theo trách nhiệm (`LevelController`, `Spawner`, `Tile`, `HandTutorial`…), không dồn vào một file `Gameplay.ts` vài trăm dòng. Mỗi file `.ts` chỉ một `@ccclass` Component (`check-scripts` của `tools/unity-port` báo lỗi nếu vi phạm).
- **Tham số và tham chiếu đi qua `@property`**, chỉnh trên Inspector: số liệu (thời gian, số lượng, tốc độ, ngưỡng thắng), node, prefab, sprite, material, JSON level. Không hard-code trong code, không `find()` theo tên node, không `resources.load`.
- **Gắn component lên đúng node trên Hierarchy**: điều khiển màn lên `World/Game`, hành vi của object lên chính prefab object đó, UI gameplay dưới `UI/Bindable/...`. Component cần nhau thì nhận qua `@property` hoặc singleton có sẵn (`ui`, `sm`, `pc`, `gc`, `pm`), không tự dò cây node.
- **Không sửa script lõi của base** (`UI`, `SoundManager`, `PointerController`, `GameController`, `Pool/*`) để thêm logic game. Nối vào qua hook (`pc.bindingHit/Move/End`, `zoom.onChanged`) và API (`ui.onWin()`, `sm.playSound()`). Không bọc lại singleton bằng lớp riêng (`World.ins`, `AdsManager.ins`…), không dùng `__preload`.
- **Chạm chỉ đi qua `PointerController`** (hook `pc.binding*`) hoặc `cc.Button`; gameplay không tự `input.on`. `ui.openStore()` gọi ngay trong handler chạm, không sau `await`/`setTimeout`/`tween.call`.
- **Không `setTimeout`/`setInterval` trong gameplay**: dùng `scheduleOnce` hoặc `tween().delay()`. `console.log`, cheat, `?param` trên URL phải bọc `if (DEBUG || PREVIEW)` từ `cc/env` hoặc gỡ trước build.
- **Component quá ~400 dòng thì tách** (logic/state ra class TS thuần, Component chỉ giữ tham chiếu và tween). Layer dùng `Layers.Enum.<Tên>`, không gõ số.
- **Logic gameplay thừa thì xoá.** Áp cho phần game thêm vào khi làm từng dự án: script, hàm, `@property`, node, mục enum, asset, nhánh code đã comment của gameplay không còn dùng thì xoá ngay (git giữ lịch sử); script không dùng còn vào cả bundle (mọi `.ts` trong `assets/` đều được đóng gói, xem §1). **Không áp cho đồ chờ sẵn của base** (`Joystick`, `InputManager`, `AStar`, `BuildVideoHelper`, các mục có sẵn của `PoolType`/`SoundType`): đó là tiện ích để game lấy dùng, giữ nguyên trong base; game nào không dùng thì xoá ở game đó.
- **Repo sạch**: output build trong `build/`; một scene build, bản creative cũ để ở branch/tag hoặc JSON; không commit `.wav/.ogg`; tên file asset chỉ `A-Z a-z 0-9 _ - .`; tool trong `tools/` không có đường dẫn trỏ tới máy cá nhân.
- **Builder và script lõi chỉ sửa ở base** rồi copy sang game, không giữ bản vá riêng chưa commit. Store link chỉ nhập ở Build panel, kiểm tra link iOS ≠ Android. Hành vi khác nhau theo network (ẩn nút, chạm nền) viết một lần trong `UI`/`GameController` của base, so sánh chuỗi `PlayableSDK.channel`.

---

## 6. Build và xuất bản (tóm tắt, chi tiết ở docs/03)

1. `npm install` trong `extensions/playable-ads-builder` (và `extensions/playable-size-inspector` nếu cần ffmpeg) sau khi clone. `node_modules` đã bị gitignore và chứa binary riêng cho từng hệ điều hành.
2. Build panel → **Web Mobile**:
   - **Name** = tên game (bắt buộc; để trống thì builder bỏ qua);
   - **MD5 Cache OFF** (bắt buộc: builder vá HTML bằng chuỗi cố định), Debug OFF, Source Maps OFF;
   - ở phần playable-ads-builder: điền **iOS và Android Store Link** (cần ít nhất một; thiếu cả hai mà có AppLovin, Unity, MRAID, Chartboost, InMobi hoặc Video thì Console báo lỗi đỏ nhưng vẫn đóng gói; thiếu một link thì cảnh báo và máy thiếu link được đưa sang store còn lại), nén ảnh (mặc định lossy 80), audio (64 kbps), chọn các network (chip), tuỳ chọn thêm Video.
3. Output mặc định: `build/playable/<Name>/`, gồm `<Channel>_<Name>.html` hoặc `.zip`. Thư mục nằm trong `build/` nên đã được gitignore. Builder xoá `build/web-mobile` trước mỗi lần build để không gói lại file của lần build trước. Base không dùng auto-atlas (docs/04 §6: Creator 3.8.8 gói cả atlas lẫn ảnh gốc).
4. Kiểm tra dung lượng: **Tools → Playable Size Inspector**. Tool không biết giới hạn dung lượng của từng network, phải tự so.
   Chơi thử từng file đã đóng gói trong khung điện thoại, trên máy tính hoặc điện thoại qua QR (giả lập API network, bắt CTA/game_end, so dung lượng với giới hạn kênh): menu **Tools → Ply Preview** (extension `ply-preview`). Máy không có Cocos (UA): `node extensions/ply-preview/cli.js <thư mục> --lan --open` hoặc bấm đúp `extensions/ply-preview/ply-preview.cmd`.
5. Cấu hình builder (trừ Output Path) lưu tại `settings/v2/packages/playable-ads-builder.json`. File này đã commit ở f279908: nó bật sẵn 9 chip (AppLovin, Facebook, Google, IronSource, Mintegral, Moloco, TikTok, Unity, Video) và chưa có store link. Kiểm tra lại các kênh rồi commit cho từng dự án.

---

## 7. Checklist khi tạo dự án mới từ base

> Làm theo **[docs/00-new-project.md](docs/00-new-project.md)** từng bước. Danh sách dưới đây chỉ là tóm tắt.

- [ ] `package.json`: đổi `name`, sinh `uuid` mới. Nếu copy thư mục thay vì clone thì xoá `library/ temp/ profiles/ build/`.
- [ ] Splash (`Project Settings → Splash` / `settings/v2/packages/builder.json`): base đang **tắt logo**, nền màu #FFDF9B 500 ms. Cần logo thì chọn ảnh (đặt trong `settings/`), chỉnh màu nền và thời gian.
- [ ] Thay logo (đang là Bus Escape), nút trong `3.Sprites/Gameplay/Misc/` và chữ trên endcard (Win: "Level Win!", Lose: "Level Failed!").
- [ ] Physics (`project.json`): base không có collision group custom; thêm group nếu game cần.
- [ ] Engine modules: tắt module không dùng (xem docs/04 §8, mục engine.json). Cân nhắc thay `physics-ammo` bằng `physics-builtin`.
- [ ] Thêm âm thanh vào `4.Sounds/Use` và tạo node `AudioSource` con của SoundManager theo thứ tự `SoundType`. Sửa enum nếu cần.
- [ ] Tay hướng dẫn: base không có logic tay, mỗi game tự viết (sprite tay có sẵn trong `3.Sprites/Base`). Nếu dùng `Zoom`, đặt lại tay trong hook `zoom.onChanged`.
- [ ] Gameplay đặt dưới `World` (3D) hoặc `UI/Bindable` (2D). Prefab đặt trong `5.Prefabs/Gameplay`.
- [ ] Gọi `ui.onWin()` / `ui.onLose()` khi kết thúc màn.
- [ ] Build panel: Name, store link, network.
- [ ] Xoá asset base không dùng tới nếu muốn gọn (không bắt buộc: asset không được tham chiếu không vào build). Xem docs/04 §7.

---

## 8. Trạng thái base hiện tại

- Đồ cũ của các game trước (WoodEscape, Bee, Screw, Sand, IQ, Pixel Bus Sort, Bus Escape) đã dọn ngày 2026-10-28. Còn sót, thay theo từng game: logo trong game `3.Sprites/Gameplay/Misc/Logo.png` (Bus Escape), `Icon.png` cùng thư mục (Pixel Ant Flow, không node nào dùng), các mục ngoài `Default` của `PoolType`, các mục `Spawn/Full/Touch/Match/Pixel/Block` của `SoundType`. Bảng "giữ / đã xoá" ở [docs/04 §7](docs/04-assets-config.md).
- Một số tính năng **có code nhưng cần setup trong editor**:
  - BuildVideoHelper: chưa gắn vào scene;
  - âm thanh: chưa có AudioSource nào. Danh sách đầy đủ ở [docs/05](docs/05-known-issues.md).

---

## 9. Editor MCP (extensions/funplay-cocos-mcp-plugin)

Funplay Cocos MCP 0.6.4 chạy trong editor (bật trong Extension Manager; lần đầu bật nó tự ghi `funplay-cocos-mcp.config.json`
ở gốc project với port). Nó cho Claude / Codex điều khiển editor đang mở thay vì chỉ sửa file: chạy JavaScript trong
editor (asset-db, scene, Editor.Message, Electron) hoặc trong scene (`cc`), mở / lưu scene, tạo node, chụp preview, chạy
diagnostics TypeScript. Không có nó, AI chỉ đọc / sửa file và phải nhờ người chạy thử.

- Gọi từ terminal: `node tools/mcp.js tools/list`, `node tools/mcp.js execute_javascript -js editor my_script.js`
  (`-jsx` = tắt safety check và truyền `args`). URL lấy từ `MCP_URL` hoặc `funplay-cocos-mcp.config.json`.
- Port đổi theo phiên và khi mở nhiều editor cùng lúc file config có thể cũ: tìm PID của CocosCreator đang mở project
  (`netstat -ano | findstr LISTENING`, PID của port preview 7456/7457…) rồi POST `tools/list` vào từng port loopback
  của PID đó; xác nhận bằng `return Editor.Project.path` trước khi sửa gì.
- Script hay dùng: lưu scene (`scene` `snapshot` + `save-scene`), refresh asset (`asset-db` `refresh-asset` db://…),
  chụp game: mở `http://localhost:<query-port>/` trong `BrowserWindow({ show: false, webPreferences: { offscreen: true } })`
  rồi `capturePage()` (xem `.claude/skills/foodpop-new-map/scripts/editor/game_shot.js` ở project CC_FoodPop_New).
- Không commit `funplay-cocos-mcp.config.json` nếu máy khác dùng project (nó chứa đường dẫn config của từng máy); hoặc
  commit và chấp nhận AI phải dò lại port.
