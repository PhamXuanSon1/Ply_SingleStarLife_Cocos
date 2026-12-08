# 05 · Vấn đề đã biết và việc cần dọn

Danh sách từ đợt rà soát toàn bộ base ngày 2026-10-27. Sửa xong mục nào thì đánh dấu `[x]` và ghi commit. Mục đã quyết định giữ nguyên hành vi cũng đánh `[x]`, ghi *Không sửa (chủ ý)* kèm ngày quyết định. Số dòng có thể lệch sau khi sửa code.

Mức độ:
- **P0**: ảnh hưởng quảng cáo hoặc bị network từ chối.
- **P1**: bug sẽ gặp khi dùng tính năng có sẵn.
- **P2**: dung lượng, dọn dẹp, tài liệu.

## P0: Tích hợp network

- [x] **P0-1 · `game_end()` gọi sai thời điểm.** *Đã sửa 2026-10-27*: thêm `GameController.gameEnd()` (chỉ gửi 1 lần), được gọi trong `onWin`/`onLose`. `redirectToStore` cũng gọi qua hàm này nên không gửi trùng. Bấm Install giữa game vẫn gửi `game_end` (giữ hành vi cũ). Mô tả lỗi ban đầu: `UI.onWin`/`onLose` (`Manager/UI.ts`) không gọi `PlayableSDK.game_end()`. Hàm này chỉ chạy trong `GameController.redirectToStore()`, tức mỗi lần bấm CTA. Hệ quả:
  - bị gọi nhiều lần;
  - nếu người chơi bấm nút Install **giữa game**, nó được gửi trước khi game thực sự kết thúc.

  Mintegral, Vungle, Liftoff, BIGO, Kuaishou/Kwai và UnityPlayworks cần nó đúng một lần, đúng lúc kết thúc game.
- [x] **P0-2 · Không xử lý mute/pause từ network.** *Không sửa (chủ ý), quyết định 2026-10-27: giữ logic âm thanh cũ, không đăng ký `PlayableSDK.onMute/onUnmute/onPause/onResume`.* Âm thanh chỉ tự mute theo ẩn/hiện trang. Rủi ro còn lại: container quảng cáo mute hoặc che quảng cáo mà trang không bị ẩn thì game vẫn phát tiếng. Mô tả: Game không đăng ký `PlayableSDK.onMute/onUnmute/onPause/onResume`, nên tín hiệu từ mraid (AppLovin, Unity…), dapi (IronSource), Vungle và Luna bị bỏ qua. SoundManager lại dựa vào `window.volume` và sự kiện `audioChanged` của shell cũ, mà builder hiện tại không cung cấp cái nào.
- [x] **P0-3 · CTA tắt âm vĩnh viễn.** *Không sửa (chủ ý), quyết định 2026-10-27: ra store là tắt hết âm thanh cho tới hết phiên.* Mô tả: `UI.openStore` gọi `sm.stopAll()`, hàm này đặt `sm.fail = true`. Bấm CTA giữa game xong quay lại thì mất âm cho tới hết phiên.
- [x] **P0-4 · `<base href="https://localhost/">`** từng được chèn cho AppLovin, Unity, IronSource, Moloco. AppLovin từng từ chối vì lý do này. *Đã sửa 2026-10-27*: lấy bản sửa từ một bản builder mới hơn của team, đưa vào `source/playable-build.ts` và `dist/playable-build.js`. Video cũng không còn base href vì nó build qua đường của Unity.
- [x] **P0-5 · Splash là logo game cũ.** *Đã sửa 2026-10-28*: tắt logo splash (`logo.type: "none"` trong `settings/v2/packages/builder.json`), giữ nền màu #FFDF9B 500 ms; đã xoá `settings/Logo.png`. Mỗi dự án tự đặt logo nếu cần (docs/00 §2). Logo trong game (`3.Sprites/Gameplay/Misc/Logo.png`) vẫn là ảnh Bus Escape, thay theo từng game. Mô tả: `settings/Logo.png` = "Bus Escape – Traffic Jam", hiện 500 ms trong mọi bản build.
- [x] **P0-6 · Store link trống.** *Đã sửa 2026-10-28*: builder kiểm tra link trước khi đóng gói (`checkStoreLinks` trong `source/channels.ts`). Thiếu cả hai link mà có AppLovin, Unity, MRAID, Chartboost, InMobi hoặc Video thì `console.error` (từ 2026-11-09 không dừng build nữa, theo yêu cầu); thiếu một link thì cảnh báo. Mô tả: Khi chưa điền link trong Build panel, các kênh này gọi `window.open("")`.
- [x] **P0-7 · Thư mục output của builder chưa gitignore.** *Đã sửa 2026-10-28*: output mặc định chuyển sang `build/playable/<Name>/` (nằm trong `build/`, đã gitignore); Size Inspector đọc theo đường mới. Mô tả: Mặc định cũ là `<project>/<Name>/`, nên dễ commit nhầm file HTML/zip nặng vài MB.

## P1: Bug trong script và scene

**UI / input**
- [x] **P1-1 · `UI.hand` = null** khiến `handTap`/`offHand` throw. *Đã xử lý 2026-10-27*: bỏ toàn bộ logic tay khỏi `UI.ts` (mỗi game có logic tay riêng). `Zoom` gọi hook `onChanged()` thay cho `ui.keepTap()`.
- [x] **P1-2 · `TOUCH_CANCEL` không được xử lý.** *Đã sửa 2026-10-27*. Biểu thức `Input.EventType.TOUCH_END || Input.EventType.TOUCH_CANCEL` luôn ra `TOUCH_END` (`PointerController.ts`). Kết quả là `s1`/`s2` có thể kẹt giá trị.
- [x] **P1-3 · Hook `pc.bindingStart/Move/End` không bao giờ được gọi**, nên `Zoom` trong `Ulis.ts` không hoạt động. *Đã sửa 2026-10-27*: các hook nhận event; thêm `bindingHit`. `Zoom` được viết lại (pinch bằng `getAllTouches`, pan theo world qua `camera`).
- [x] **P1-4 · `onLose()` không chặn gọi lặp** (*Đã sửa 2026-10-27*: bật lại dòng chặn) (dòng chặn bị comment):
  - gọi lại sẽ phát lại âm Lose;
  - nếu gọi sau `onWin` thì endcard Lose hiện đè lên Win.

  Handler store không bị gắn trùng, vì `input.on` bỏ qua cặp callback + target đã đăng ký.
- [x] **P1-5 · Endcard Win ghi "Level Failed!"**; `_name` bên trong `Win.anim` là `"Lose"`. *Đã sửa 2026-10-28*: tiêu đề Win là "Level Win!", `_name` của `Win.anim` là `"Win"`.
- [x] **P1-6 · Kiểm tra legacy `window.redirectStore` / clickTag** trong `UI.onLoad` luôn throw (bị catch nuốt). Code thừa. *Đã sửa 2026-10-28*: xoá khối kiểm tra và property `offButtons` (chỉ khối này dùng), bỏ luôn giá trị đã serialize trong scene.
- [x] **P1-7 · `fisrtOn` không có tác dụng** vì các node đích đã active sẵn trong scene. *Không sửa (chủ ý), quyết định 2026-10-28*: đây là hook; muốn logo/CTA chỉ hiện sau lần chạm đầu thì tắt 4 node `First` (docs/00 §5).
- [x] **P1-8 · BoxCollider thừa** trên nút DOWNLOAD của endcard Win (node `UI/Endcard/Win/Sprite/Button/First/Render`, layer UI_2D). *Đã sửa 2026-10-28*: đã xoá; scene không còn collider nào.

**SoundManager**
- [x] **P1-9 · Pool âm thanh có kích thước theo số mục enum `SoundType`, nhưng lại được truy cập theo index node con.** Nếu số AudioSource con nhiều hơn số mục enum thì `start()` lỗi. *Đã sửa 2026-10-27*: pool giờ tạo theo số AudioSource con.
- [x] **P1-10 · `playSoundDup` lấy phần tử `[1]` nhưng `shift()` lại bỏ phần tử `[0]`.** `despawn` không ai gọi, nên `currents` phình mãi. *Đã sửa 2026-10-27*: bản không lặp tự trả về pool khi phát xong (mỗi lần phát có mã riêng để timer cũ không dừng lần phát mới).
- [x] **P1-11 · `checkAudio()` chạy trước khi pool được tạo.** Khi có `window.volume` và có AudioSource thì throw. *Đã sửa 2026-10-27*: `start()` tạo pool trước rồi mới nghe sự kiện.
- [x] **P1-12 · `playSound` / `playSoundDup` trả về `undefined`** sau `stopAll`. Giờ trả `null`, kiểu `AudioSource | null`.

**Pool**
- [x] **P1-13 · `PoolControl` import `PoolManager` mà không dùng**, tạo import vòng.
- [x] **P1-14 · `PoolManager.preLoad` instantiate thêm một bản clone** chỉ để đọc `type` và không bao giờ huỷ (rò rỉ). Giờ đọc từ `prefab.data`.
- [x] **P1-15 · Không có guard** khi spawn type chưa đăng ký hoặc despawn hai lần. Giờ `console.error` + trả `null`; despawn lặp bị bỏ qua; `spawnType<T extends PoolMember>`.

**SDK / tool**
- [x] **P1-16 · BuildVideoHelper hỏng.** *Đã sửa 2026-10-27*: SoundManager có `ins`, `toggleBgm`, `toggleSfx`, `bgmOff`; `.meta` đã commit. Còn lại: gắn component vào scene khi cần quay video. Mô tả lỗi ban đầu:
  - Nó gọi API không tồn tại trên SoundManager (`ins`, `toggleBgm`, `toggleSfx`, `bgmOff`). Vì dùng `SoundManager.ins?.`, lỗi này **im lặng**: phím 1/2 không làm gì và console không báo gì.
  - Script chưa gắn vào scene.
  - File `.meta` chưa commit.
- [x] **P1-17 · Sự kiện AppLovinAnalytics chưa nối.** *Đã sửa 2026-10-27*: `firstMove` → CHALLENGE_STARTED, `onWin`/`onLose` → SOLVED/FAILED + ENDCARD_SHOWN, CTA → CTA_CLICKED. Các mốc 25/50/75 và RETRY do game tự gọi.
- [x] **P1-18 · `GameController.redirectToStore` dùng `catch` rỗng**, nuốt cả lỗi thật. Giờ kiểm tra `typeof PlayableSDK` và `console.warn` lỗi.
- [ ] **P1-19 · Audio không phải mp3 bị đổi tên thành `.mp3`** trong zip của builder (`build-engine.ts`). Cocos có thể không tìm thấy file vì vẫn yêu cầu đuôi cũ. *Chưa kiểm chứng* vì project chưa có audio.
- [x] **P1-20 · Font watermark** trong `GameController` dùng `FontFace(url(nativeUrl))`. Trong playable đã đóng gói, cách này có thể không tải được. *Hết đối tượng 2026-10-28*: code watermark (`window.gameLoad`) đã xoá cùng P2-5.

**Prefab / asset**
- [x] **P1-21 · `Data.colors` luôn rỗng.** Đã sửa 2026-10-27 (tạo từ `Colors` lúc load module). *Hết đối tượng 2026-10-28*: `Data.ts`, `Mats.ts`, `Tool.ts` đã xoá cùng P2-3.
- [x] **P1-22 · SplineLineRenderer.prefab chưa có material** trong khi `tilingMaterial = true`. Code đã bỏ qua bước tiling khi thiếu material (không còn throw). *Đã sửa 2026-10-28*: thêm `8.Models/Materials/Misc/Line.mtl` (builtin-unlit, trắng, có `tilingOffset`) và gán cho prefab.
- [x] **P1-23 · SandSimulation.prefab**: sprite `Ref` tham chiếu asset không tồn tại. *Đã xử lý 2026-10-28*: prefab và `Sand/` đã xoá cùng P2-3.
- [x] **P1-24 · Particle.prefab ở layer 8** nên không camera nào vẽ. *Đã sửa 2026-10-28*: 4 node chuyển sang UI_2D.
- [x] **P1-25 · Clock.prefab**: ba sprite chưa có ảnh. (`Clock.stop()` trước `count()` đã an toàn.) *Không sửa (chủ ý), quyết định 2026-10-28*: base không có art đồng hồ; game dùng Clock tự gán 3 ảnh (docs/04 §3).
- [x] **P1-26 · Joystick** dùng `getUILocation()` làm world position, không khớp với UI ortho của project. Giờ đổi qua `camera.screenToWorld`, `radius` theo đơn vị local, có TOUCH_CANCEL và `unBinding()`. Vẫn phải tự gọi `binding()`.
- [x] **P1-27 · AStar** không kiểm tra biên của điểm đầu/cuối. Giờ trả `[]` khi điểm ngoài lưới hoặc không nguyên. (`Ulis` vẫn import `PointerController` do `Zoom`.)

## P2: Dung lượng, dọn dẹp, tài liệu

**Dung lượng**
- [ ] **P2-1 · Tắt module engine không dùng**: webview, tiled-map, profiler, intersection-2d, light-probe, particle 3D, skeletal-animation, post-process. Cân nhắc thay physics-ammo (xem docs/04 §8).
- [ ] **P2-2 · Builder không cảnh báo khi file vượt giới hạn dung lượng** của từng network.
- [x] **P2-2b · Auto-atlas làm ảnh vào build hai lần.** *Đã xử lý 2026-11-09*: xoá 4 `auto-atlas.pac`, đặt `_atlas` của các `cc.Sprite` trong PlayScene về null; builder xoá `build/web-mobile` trước mỗi lần build. Mô tả: với Creator 3.8.8, sprite đã gộp vào atlas mà scene tham chiếu trực tiếp thì bản build có cả atlas lẫn PNG gốc (Logo, btn_green_SMALL, Bttn_green: 33 KB atlas + 144 KB PNG rời). `removeImageInBundle` không gỡ được. Game nào cần atlas thì dùng atlas đóng gói sẵn hoặc kiểm tra lại `native/` sau khi build (docs/04 §6).

**Dọn đồ cũ**
- [x] **P2-3 · Xoá asset của game cũ** (docs/04 §7), trong đó có font dùng thử `AntipastoPro_trial.ttf`. *Đã sửa 2026-10-28*: xoá WoodEscape, IQ (prefab + script), `Texuture Wood.png`, 5 bộ material màu + Materials.prefab + Mats/Tool/Data.ts, Sand, Masked/Map/Xray.effect, Frame/AllTex.mtl, `x2.png`, `BG_gameplay_2.png`, 6 font không dùng, 3 logo trong `settings/`. Giữ `Txt_All.png` (hiện chưa material nào dùng).
- [x] **P2-4 · Đổi tên collision group `Block`/`Screw`** và dọn collisionMatrix. *Đã sửa 2026-10-28*: xoá hai group, `collisionMatrix = {"0": 1}` (DEFAULT va chạm DEFAULT, như project mới).
- [x] **P2-5 · `gameLoad.gameName = " Pixel Bus Sort "`**, `window.totalTime`, `openFullscreen()` trong GameController: đồ cũ. *Đã sửa 2026-10-28*: xoá cả ba (builder trong repo không đọc `window.gameLoad` / `window.totalTime`).
- [x] **P2-6 · Code chết**: `h5-helper.ts`, `MainCamera.ts`, `AssetsManagerCustom.ts` (còn dùng `new Component()`, sai cách), `Misc/Tool.ts`. (`SoundManager.playVoice` đã xoá.) *Đã sửa 2026-10-28*: xoá cả bốn file kèm `.meta`.
- [x] **P2-7 · Meta mồ côi `3.Sprites/VFX.meta`**; splash trỏ tới `settings/download.png` không tồn tại; `settings/logo-diy.png` là bản trùng. *Đã sửa 2026-10-28*: xoá `VFX.meta` và `logo-diy.png`, bỏ `background.image` trong `builder.json`.
- [x] **P2-8 · Material không đồng nhất**: `2D.mtl` chỗ dùng chỗ không. Màu trong bộ Box đặt sai. `resterizerState` viết sai trong Map/Xray.effect. *Đã sửa 2026-10-28*: bỏ `2D.mtl` khỏi 3 sprite endcard Win cho giống Lose (endcard do UICam vẽ riêng, không cần depth), rồi bỏ nốt khỏi 4 node UI còn sót (2 Label endcard Win, logo và nút Install bản ngang); `2D.mtl` dành cho sprite đặt trong `World`. Bộ Box, Map.effect, Xray.effect đã xoá cùng P2-3.

**Tooling / tài liệu**
- [ ] **P2-9 · README.md bước 1 đã lỗi thời** (thuộc playable-ads-adapter). Bước 2 (comment link store) nên tự động hoá trong builder.
- [ ] **P2-10 · `extensions/playable-ads-builder/readme.md` sai nhiều chỗ** (vị trí PlayableSDK.d.ts, số chip, quality áp cho lossless, fallback).
- [ ] **P2-11 · `playable-size-inspector/assets-menu.js` là code chết**, và nối lại cũng không chạy: nó require `readPresetsSync` không tồn tại và gửi message không được khai báo. Ví dụ CLI dùng preset `SingleHTML`, không tồn tại trong project.
- [ ] **P2-12 · Tuỳ chọn build web-mobile không được lưu trong repo**: mỗi máy phải tự cấu hình.
- [ ] **P2-13 · Builder lệch phiên bản** giữa các dự án (5 biến thể). Cần chọn base làm nguồn chuẩn.
- [x] **P2-14 · `tsconfig.json` `ignoreDeprecations: "6.0"`** chỉ hợp lệ với TypeScript 6. *Không sửa (chủ ý), quyết định 2026-10-28*: VS Code và Cursor hiện đi kèm TypeScript 6.x, mà `temp/tsconfig.cocos.json` dùng `moduleResolution: "node"` (TS 6 coi là deprecated). Bỏ dòng này thì IDE báo lỗi. `u2c.py check-ts` tự đặt giá trị theo bản tsc nó dùng.
- [ ] **P2-15 · Tên file/class lệch nhau**: `Ulis` (Utils), `getNeightbors`, `generateColider`, `poolControll`. Chỉ đổi những tên chưa được serialize.
- [x] **P2-16 · Thay đổi trong working copy chưa commit** (đã commit ở f279908): scene, anim meta, `BuildVideoHelper.ts.meta`, `settings/v2/packages/playable-ads-builder.json`. Nếu revert scene thì `UI.win` quay về null (xem docs/01 §8).
