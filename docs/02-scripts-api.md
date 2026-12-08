# 02 · API script (`assets/7.Scripts`)

Cột **Mức** phân loại script:
- **lõi**: mọi playable đều cần;
- **tuỳ chọn**: helper dùng lại được;
- **cũ**: đồ của game trước, chỉ giữ để tham khảo;
- **chết**: không ai dùng.

| File | Mức | Gắn ở đâu |
|---|---|---|
| Manager/UI.ts | lõi | Scene: `UI` |
| Manager/SoundManager.ts | lõi | Scene: `Manager/SoundManager` |
| Manager/PointerController.ts | lõi | Scene: `Manager/PointerController` |
| Tool/GameController.ts | lõi | Scene: `OpenStore` |
| Tool/PlayableSDK.d.ts | lõi | khai báo kiểu, không sinh code |
| Pool/PoolManager.ts, PoolControl.ts, PoolMember.ts | lõi | PoolControl ở `Manager/PoolControll`, PoolManager ở node con `Manager/PoolControll/PoolManager`. PoolMember gắn vào prefab của game (hiện chưa gắn ở đâu). |
| Misc/Ulis.ts | lõi (helper) | import trực tiếp |
| Tool/AppLovinAnalytics.ts | tuỳ chọn | không gắn; chạy nhờ side-effect khi load module |
| Tool/BuildVideoHelper.ts | tuỳ chọn | chưa gắn vào đâu |
| Manager/Clock.ts | tuỳ chọn | Clock.prefab |
| Manager/InputManager.ts, Joystick.ts | tuỳ chọn | chưa gắn |
| Misc/AStar.ts | tuỳ chọn | không ai import |
| Misc/SplineLineRenderer.ts | tuỳ chọn | SplineLineRenderer.prefab |

Script của game cũ (`Misc/IQ.ts`, `Misc/Mats.ts`, `Misc/Tool.ts`, `Sand/SandSimulation.ts`, `Gameplay/Data.ts`) và script chết (`Manager/MainCamera.ts`, `Manager/AssetsManagerCustom.ts`, `Tool/h5-helper.ts`) đã xoá ngày 2026-10-28. Thư mục `Gameplay/` để trống cho script gameplay.

---

## Manager/UI.ts (lõi)

`export var ui: UI`, `export enum BindUIType { Left, Right, Top, Bottom }`, `export class BindingUI { binds: Node[]; type: BindUIType }`.

| Method | Mô tả |
|---|---|
| `openStore(...args)` | CTA: `sm.stopAll()` (tắt hết âm thanh cho tới hết phiên) rồi `gc.redirectToStore()`. Gắn vào clickEvent của Button. |
| `onWin()` | bật `win`, `gc.gameEnd()`, `bindingToStore()`, phát `SoundType.Win`, ẩn `endOffs`, rồi gửi AppLovin `CHALLENGE_SOLVED` + `ENDCARD_SHOWN`. Bỏ qua nếu đã win hoặc lose. |
| `onLose()` | như `onWin` nhưng bật `fail`, gửi `CHALLENGE_FAILED` + `ENDCARD_SHOWN`, phát `SoundType.Lose`. Bỏ qua nếu đã win hoặc lose. |
| `bindingToStore()` | `pc.unBindingEvent()` rồi `pc.onStore()`: từ đó mọi TOUCH_START ngoài nút đều mở store. Nút có `cc.Button` nuốt touch nên mở store qua click (nhả tay trong nút) hoặc TOUCH_CANCEL (kéo ra ngoài mới thả), được gắn ở đây cho các nút trong `win`/`fail` |
| `openStore()` | `sm.stopAll()` rồi `gc.redirectToStore()`. Chặn gọi lặp trong 500 ms |
| `firstMove()` | chạy 1 lần: bật `fisrtOn[]`, tắt `firstOff[]`, gửi AppLovin `CHALLENGE_STARTED` |
| `getEdge(type)` | toạ độ world của mép |
| `resize(scale)` / `bind()` | layout (docs/01 §4) |

Inspector: `uiCamera`, `wCamera`, `fail`, `win`, `endOffs`, `fisrtOn`, `firstOff`, `adaptUIs`, `portraitNodes`, `landscapeNodes`, `gameplays`, `widthNodes`, `bindings`, `topNode`, `bottomNode`, `leftNode`, `rightNode`. Ý nghĩa từng property ở docs/01 §3.

UI **không** có logic tay hướng dẫn: mỗi game tự viết.

Lưu ý:
- 1080 và 2350 bị hard-code; đổi design resolution thì phải sửa cả ở đây.
- `UI` và `PointerController` import vòng lẫn nhau. Vẫn chạy được vì cả hai dùng live binding `export var` và chỉ đọc lúc runtime.

## Manager/SoundManager.ts (lõi)

`export enum SoundType { BGM=0, Spawn=1, Full=2, Touch=3, Match=4, Pixel=5, Lose=6, Win=7, Block=8, Click=9 }`, `export var sm`, `export default class SoundManager` (ccclass không đặt tên).

**Cách setup**: mỗi âm thanh là một node con có `AudioSource` dưới `Manager/SoundManager`, xếp đúng thứ tự enum (thứ tự `getComponentsInChildren` duyệt sâu). Chỉ số của con chính là giá trị `SoundType`. Hiện scene chưa có node con nào nên mọi lời gọi play đều không phát gì. Các mục chung là `BGM`, `Win`, `Lose`, `Click`; `Spawn`, `Full`, `Touch`, `Match`, `Pixel`, `Block` là của game cũ, nên đổi theo từng game.

| Method | Mô tả |
|---|---|
| `playSound(type, loop=false, call?)` | phát (restart nếu đang phát), gọi `call` sau `clip.duration`. Trả `AudioSource` hoặc `null` (không có nguồn / đã `stopAll`). |
| `playSoundDup(type, loop=false, call?)` | phát một bản clone từ pool để cùng SFX chồng lên nhau. Bản không lặp tự trả về pool khi phát xong; bản lặp phải gọi `despawn`. Hết pool thì tạo thêm. Đừng giữ handle của bản không lặp sau khi nó phát xong, vì clone đó có thể đã được dùng cho lần phát khác. |
| `despawn(audio, type?)` | dừng và trả clone về pool |
| `playSounds(types[], loop, step, call)` | phát chuỗi; âm sau bắt đầu sau `(duration+step)*0.5` s. `call` chạy khi âm **cuối bắt đầu**, không phải khi chuỗi kết thúc. |
| `playBgMusic()` | 1 lần: sau 100 ms phát BGM, hết lượt đầu thì phát lặp. Được gọi ở lần chạm đầu. |
| `stopSound(type)`, `isPlaying(type)` | |
| `stopAll()` | dừng tất cả và đặt `fail = true` **vĩnh viễn** (mọi lần play sau đều bị bỏ qua). `UI.openStore` gọi hàm này: ra store là tắt hết âm thanh cho tới hết phiên (chủ ý). |
| `muteAll()` / `unMuteAll()` | đặt volume 0 / khôi phục volume gốc (vẫn chạy, không pause). `unMuteAll` vẫn giữ `bgmOff` / `sfxOff`. |
| `toggleBgm()` / `toggleSfx()`, `bgmOff` / `sfxOff` | tắt riêng nhạc nền / hiệu ứng (BuildVideoHelper dùng). Đổi trực tiếp `bgmOff`/`sfxOff` thì gọi `applyVolume()`. `unMuteAll()` cũng áp lại hai cờ này nhưng đồng thời bỏ trạng thái mute. |
| `static ins` | trả về `sm` |

Tự `muteAll` khi: `Game.EVENT_HIDE`, `visibilitychange` với `document.hidden`, document `pause`, window event `audioChanged` có `detail.mute`, `window.volume < 10`. `window.volume` được kiểm tra mỗi 1 s, chỉ khi shell cũ có biến này; builder hiện tại không cung cấp `audioChanged` lẫn `window.volume`. Tự `unMuteAll` ở các sự kiện ngược lại. Mute/unmute là tuyệt đối (lần gọi sau đè lần trước). Sau `stopAll()`, `unMuteAll` chỉ khôi phục volume chứ không phát lại. Không đăng ký `PlayableSDK.onMute/onUnmute/onPause/onResume` (chủ ý, giữ logic cũ).

`start()` tạo sẵn 10 clone ẩn cho mỗi AudioSource (`DontSave | HideInHierarchy`, `playOnAwake` tắt).

## Manager/PointerController.ts (lõi)

`export var pc`. Dùng `input` toàn cục (không gắn theo node).

| Method | Mô tả |
|---|---|
| `bindingEvent()` / `unBindingEvent()` | on/off TOUCH_START, TOUCH_MOVE, TOUCH_END, TOUCH_CANCEL, MOUSE_WHEEL. `start()` tự gọi `bindingEvent()`. |
| `onStore()` | `input.on(TOUCH_START, ui.openStore, ui)` |
| `firstMove()` | 1 lần: `sm.playBgMusic()` + `ui.firstMove()` |
| `onTouchStart(e)` | firstMove, gọi `bindingStart(e)`, lưu tối đa 2 điểm chạm (`s1`, `s2`). Khi chỉ có 1 ngón thì raycast `closestRayCastDetect(e.getLocation(), ui.wCamera)`, trúng thì gọi `bindingHit(slot, hitPoint, e)`. |
| `onTouchMove(e)` / `onTouchEnd(e)` | gọi `bindingMove(e)` / `bindingEnd(e)`. TOUCH_CANCEL đi vào `onTouchEnd`. |
| `closestRayCastDetect(screenPos, camera = ui.uiCamera)` | `PhysicsSystem.raycastClosest` → `{ slot: Node, hitPoint: Vec3 } \| null`. `hitPoint` đã được clone. |
| `rayCastDetect(screenPos, layer = Layers.Enum.DEFAULT, camera)` | hit đầu tiên có node thuộc `layer` (bitmask) → `{ slot, hitPoint } \| null` |

**Hook cho gameplay** (gán đè bằng hàm của game):

```ts
pc.bindingHit = (slot, hitPoint, e) => { /* chạm trúng collider */ };
pc.bindingStart = (e) => { /* ... */ };
pc.bindingMove = (e) => { /* ... */ };
pc.bindingEnd = (e) => { /* ... */ };
```

Các hook chỉ chạy khi gameplay đang nhận input: sau `onWin`/`onLose`, `unBindingEvent()` gỡ chúng.

## Tool/GameController.ts (lõi)

`export var gc`, `export class GameController`.
- `gameEnd()`: gửi `PlayableSDK.game_end()` **đúng 1 lần**. `ui.onWin()`/`onLose()` tự gọi hàm này; game không cần gọi thêm.
- `redirectToStore()`:
  1. khi PREVIEW thì `alert("CTA Button Clicked")`;
  2. `PlayableSDK.download()`;
  3. `gameEnd()`;
  4. gửi AppLovin `CTA_CLICKED` (sau cùng, để lỗi analytics không chặn việc mở store).
- Khi không có `PlayableSDK` (preview, web-mobile thô): `gameEnd()` bỏ qua im lặng (vẫn đánh dấu đã gửi); `redirectToStore()` bỏ qua `download()` và `console.warn`. Lỗi ném ra từ SDK được `console.warn`, không bị nuốt im lặng.

## Tool/PlayableSDK.d.ts (lõi)

Khai báo global, không import/export:
- `declare enum CHANNEL` gồm 23 tên network. **Không có object runtime**, nên so sánh bằng chuỗi.
- `declare const PlayableSDK`:
  - `channel`: tên network;
  - `download()`: CTA;
  - `game_end()`;
  - `onMute(cb)`, `onUnmute(cb)`, `onPause(cb)`, `onResume(cb)`.

Lúc chạy, object này còn có `google_url`, `apple_url`, `game_start()`, `game_ready()` và (trừ PureHTML, UnityPlayworks) `detectOS()`. Không gọi `game_start`/`game_ready` từ game: launcher tự gọi. Implement thực tế nằm ở `extensions/playable-ads-builder/playable-engine/channels/<Channel>.js` (xem docs/03).

## Tool/AppLovinAnalytics.ts (tuỳ chọn)

`export class AppLovinAnalytics`, chỉ có static method. `track(e)` gọi `window.ALPlayableAnalytics?.trackEvent(e)` (container AppLovin cung cấp object này; trên network khác chỉ log).

- Tự gửi: `LOADING` (lúc load module), `LOADED` (`EVENT_BEFORE_SCENE_LAUNCH`), `DISPLAYED` (`EVENT_AFTER_SCENE_LAUNCH`).
- Base đã nối sẵn:
  - `UI.firstMove` → `challengeStarted`;
  - `UI.onWin` → `challengeSolved` + `endcardShown`;
  - `UI.onLose` → `challengeFailed` + `endcardShown`;
  - `GameController.redirectToStore` → `ctaClicked` (mỗi lần bấm).
- Game tự gọi khi có tiến độ: `challenge25()`, `challenge50()`, `challenge75()`, `challengeRetry()`.
- Luôn gọi dạng `AppLovinAnalytics.x()`: các method dùng `this`, nên không truyền rời làm callback được.

## Tool/BuildVideoHelper.ts (tuỳ chọn, chưa gắn vào scene)

Chế độ quay video gameplay. Bật khi `sys.isNative` hoặc khi có `window.checkVideo`; builder chèn biến này vào `Video_<Name>.html`.
- Khi bật: ẩn các node trong `nodeDeactiveOnBuild`.
- Phím tắt:
  - 1: bật/tắt BGM;
  - 2: bật/tắt SFX;
  - 3: ẩn/hiện UI (`nodeToggleBySpace`, rỗng thì ẩn cả `ui.node`);
  - 4: đổi `IsFullGame`.
- Khi bật, nhạc nền bắt đầu ở trạng thái tắt (`sm.bgmOff = true`); phím 1 bật lại.
- API: `static ins`, `IsBuildVideo`, `IsFullGame`.
- ⚠ Chưa gắn vào scene: muốn dùng thì thêm component vào một node trong PlayScene. Game nên kiểm tra `BuildVideoHelper.ins?.IsBuildVideo` nếu không muốn chạm sau endcard mở store khi đang quay.

## Pool (lõi)

```ts
// PoolMember.ts
export enum PoolType { Default, Slot, Box, Bee, Park, Dome, Pixel, Jigsaw }  // ngoài Default đều là đồ cũ, thay theo game
export class PoolMember extends Component { type: PoolType }
// PoolControl.ts (default export): root: Node, poolAmounts: PoolAmount[] { prefab: Prefab, amount }
// PoolManager.ts: export var pm; export class Pool; export class PoolManager
pm.spawn(prefab | type, position = v3(), rotation = identity): PoolMember | null  // vị trí/góc là LOCAL so với pool root
pm.spawnType<T extends PoolMember>(prefab | type, pos?, rot?): T                   // chỉ ép kiểu, không getComponent
pm.preload(prefab, amount)                                                         // tạo sẵn n bản (gọi lúc load)
pm.despawn(member | node)                                                          // về root, inactive, scale 1, pos 0 (rotation KHÔNG reset)
```

**Theo Prefab** (khuyên dùng, từ 2026-11-09): `@property(Prefab) coin` rồi `pm.spawn(this.coin, pos)`. Không cần đăng ký, không cần sửa `PoolType`; pool tạo lần đầu dùng, gốc prefab không có `PoolMember` thì được gắn thêm. `pm.preload(prefab, n)` để tạo sẵn.

**Theo `PoolType`** (cách cũ, vẫn chạy):
1. Thêm giá trị vào `PoolType`.
2. Gắn `PoolMember` vào gốc prefab (hoặc cho component của bạn `extends PoolMember`), chọn `type`.
3. Thêm `{prefab, amount}` vào `PoolControll.poolAmounts`.
4. Lúc chạy: `pm.spawn(PoolType.X)`.

Lưu ý:
- Reset trạng thái object trong `onEnable`/`onDisable`.
- `spawn` với type chưa đăng ký hoặc prefab null: `console.error` và trả `null`.
- `despawn` hai lần cùng một object: lần sau bị bỏ qua. `despawn` node không phải từ pool: `console.error`, không destroy.
- `PoolMember.pool` (runtime, không serialize) nhớ pool đã sinh ra object, nên `despawn` luôn trả về đúng pool kể cả khi nhiều prefab dùng chung một `type`.
- Prefab thiếu PoolMember ở gốc, hoặc hai entry trùng `PoolType` trong `poolAmounts`: `console.error` và bỏ qua entry đó.
- `type` được đọc thẳng từ prefab (`prefab.data`), không tạo thêm bản clone.
- Pool được tạo cả trong editor (`@executeInEditMode`).
- Mọi object do pool tạo (lúc khởi tạo hay khi spawn phải tạo thêm) đều bị ẩn khỏi Hierarchy (`HideInHierarchy`), nên lúc debug sẽ không thấy chúng trong cây node.

## Misc/Ulis.ts (helper chung, tên đúng phải là Utils)

`export default class Ulis` (chỉ có static), `export const cEasing`, `export class Zoom`.

| Hàm | Mô tả |
|---|---|
| `v2tov3(v2)`, `v3tov2(v3)` | đổi kiểu vector |
| `sign(x)` | như `Math.sign` |
| `positiveAngle(deg)` | đưa góc về [0, 360) |
| `allNode(node, cb)` | duyệt cây, node cha trước rồi đến các con |
| `eulerAngleOfAPoint(p)` | góc Euler (độ) để trục **+Z** của node hướng về `p`. Ngược với `Node.forward` (−Z) và ngược với `lookAt`. |
| `lastChildOf(node, index=99)` | đi theo chuỗi con đầu tiên, trả `{ end, last }` |
| `getPlatform()` | `'ios'` hoặc `'android'` (Mac tính là ios; desktop tính là android) |
| `globalPosition(node)`, `localPosition(node, pos)`, `localPosition2(node, des)` | chỉ cộng translation, dừng ở node tên `PlayScene`. `localPosition` sửa luôn `pos` truyền vào. Nên dùng `worldPosition` / `getWpos` / `addToParent`. |
| `getWpos(lpos, node)` | toạ độ local của parent → world (dùng ma trận) |
| `addToParent(node, parent)` | đổi cha nhưng giữ nguyên transform world |
| `iRand(min, max)` | số nguyên ngẫu nhiên trong [min, max] |
| `shuffleArray(arr, indices?)` | Fisher-Yates tại chỗ; có `indices` thì xáo cố định (sẽ tiêu hao mảng `indices`) |
| `lerpParabola(A, B, t, height, peak)` | lerp kèm cung parabol (đỉnh luôn ở t = 0.5) |
| `rectRect(a, b, delta=0)`, `getBox(node)` | va chạm AABB của UI |
| `simplifyPath(Vec2[])` | bỏ điểm thẳng hàng (dùng cho kết quả AStar) |
| `simplifyPathWRange(Vec3[], minDist)` | bỏ điểm quá gần nhau |
| `cEasing(type, param=2)` | easing có tham số cho `tween`: `elastic*` (chu kỳ param/10), `back*` (độ vượt), `bounce*` (hệ số). ⚠ `bounceOut` với param 2 xong ở nửa thời gian; dùng param 1. |
| `Zoom` | pinch zoom / pan: `const z = new Zoom(); z.thingNode = node; z.camera = ui.wCamera; z.binding();` (gán đè các hook `pc.bindingStart/Move/End`). Pan đổi theo đơn vị world qua camera ortho; giới hạn bằng `maxMoveX/Y` (position local × scale, mặc định 10); scale trong `[minScale, maxScale]`. Hook `z.onChanged()` chạy sau mỗi lần zoom/pan. |

⚠ Import Ulis sẽ kéo theo `PointerController` (do `Zoom` dùng), và qua đó cả `UI`, nên không copy riêng file này sang project khác được.

## Misc/AStar.ts (tuỳ chọn)

```ts
const astar = new AStar(walkableCells);   // Vec2[] các ô ĐI ĐƯỢC (số nguyên ≥ 0); ô không có trong danh sách = chặn
const path = astar.find(v2(0,0), v2(5,3)); // Vec2[] gồm cả điểm đầu và cuối, [] nếu không tìm được đường
const corners = Ulis.simplifyPath(path);
// Bản chia nhỏ theo frame: astar.findStep(s, e); mỗi frame gọi astar.update(dt); xong khi astar.still === false → astar.path
```

Đi 4 hướng, heuristic Manhattan. Điểm đầu/cuối không phải số nguyên, nằm ngoài lưới hoặc là ô chặn thì trả `[]`. Muốn đổi vật cản thì tạo AStar mới.

## Misc/SplineLineRenderer.ts (tuỳ chọn)

Component chạy cả trong editor (`@executeInEditMode`, menu `Custom/SplineLineRenderer`). Dựng ống/dây (capsule) đi qua các con của `pointNodes` bằng spline Catmull-Rom.

Inspector:
- `pointNodes` (cần ít nhất 2 con);
- `radius` = 0.2, `radialSegments` = 8, `smoothStep` = 10;
- `tension` (0 = mượt, 1 = gấp khúc);
- `height` ≤ 1;
- `meshRenderer`;
- `generateColider` (tạo MeshCollider);
- `tilingMaterial`: cần material có uniform `tilingOffset`; chưa gán material thì bước tiling bị bỏ qua. Prefab dùng `Misc/Line.mtl` (builtin-unlit, trắng).

Mesh tự dựng lại khi điểm đổi (so theo position local). Hook `onUpdate()` chạy sau mỗi lần dựng lại, không chạy ở lần dựng đầu trong `start()`. Export kèm `generateSmoothPoints`, `rotateVector`, `generateHemisphereNodes`.

## Manager/Clock.ts (tuỳ chọn)

Inspector: `time` (giây), `label`, `needle`.
- `count()`: bắt đầu đếm ngược (không tự chạy).
- `onTimeUp()`: hook gọi khi hết giờ.
- `stop()`: dừng đếm (an toàn cả khi chưa `count()`).
- Dưới 20 s thì chữ chuyển đỏ.

## Manager/InputManager.ts, Joystick.ts (tuỳ chọn, chưa gắn)

- **InputManager**: `static instance`. Hook gán đè: `bindingStart/Move/End/Update`. Tự bind trong `start()`.
  - `instance.dir` (delta so với lần move trước) chỉ đọc được **bên trong** hook `bindingMove`; ngay sau đó nó bị đặt lại `null`.
  - `instance.startPos` là vị trí UI của event **gần nhất** (không phải điểm bắt đầu chạm), về `null` khi nhả tay.
- **Joystick**: joystick nổi, hiện tại chỗ chạm.
  - API: `static instance`, `dir` (đã chuẩn hoá), hook `bindingStart/Move/End()` và `bindingUpdate(dt)`.
  - Phải tự gọi `binding()`; `unBinding()` để gỡ (tự gỡ khi destroy).
  - Inspector: `dot` (núm), `active` (phần hiển thị), `camera` (để trống = `ui.uiCamera`), `radius` (đơn vị local của node joystick, mặc định 80).
  - Đặt node joystick dưới `UI` (layer UI_2D).
- Cả hai, cùng với PointerController, đều nghe `input` toàn cục, nên mọi touch tới tất cả, trừ touch bắt đầu trên node UI có listener touch (vd `cc.Button`): engine giao touch đó cho node và không phát cho `input`.
