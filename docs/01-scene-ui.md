# 01 · Scene, camera và UI responsive

Phân tích dựa trên `assets/6.Scenes/PlayScene.scene` sau các commit f279908, 8826cb1 (tắt HDR) và 9fe2785 (dọn base, nút endcard) (scene uuid `a22a725c-7587-43dd-a685-9c853d0a2d86`). Lịch sử thay đổi scene ở §8.

## 1. Camera, layer, ánh sáng

| Thành phần | Giá trị |
|---|---|
| `World/WCam` | ORTHO, orthoHeight **10**, vị trí (0,0,100), priority 1, near 0 / far 500, clear SOLID_COLOR **đen** (0,0,0), visibility = DEFAULT |
| `UI/UICam` | ORTHO, orthoHeight **2**, local (0,0,0) tức world (0,12,50), priority 2, near 0 / far 200, clear DEPTH_ONLY, visibility = UI_2D |
| Layer DEFAULT | `1073741824` (1<<30): world và các manager |
| Layer UI_2D | `33554432` (1<<25): mọi node dưới `UI` |
| Layer custom | không có (`project.json → layer: []`) |
| Directional Light | chiếu gần thẳng theo trục −Z (đèn phẳng phía trước), illuminance 100000 lux (HDR) / 2.6042 (LDR, đang dùng). Scene tắt HDR, tone mapping LINEAR; ambient trắng 2.0833 (LDR), ground 0.2. Shadow tắt ở cấp scene, fog tắt. Skybox tắt (bản 5d664ad còn bật, có envmap). |

Design resolution 1080×2350 với `fitHeight`: chiều cao nhìn thấy luôn là 2350, chiều rộng thay đổi theo tỉ lệ màn hình.

## 2. Cây node đầy đủ

`[n]` là chỉ số object trong file JSON của scene. `*Tên` là script custom. `s0.01` là scale.

```
PlayScene (cc.Scene)
├─ OpenStore {*GameController}                          → gc, CTA
├─ Directional Light {cc.DirectionalLight}
├─ Manager
│  ├─ SoundManager {*SoundManager}                       → CHƯA có AudioSource con
│  ├─ PoolControll {*PoolControl root=Root, poolAmounts=[]}
│  │  ├─ Root (inactive)                                 → cha của object trong pool
│  │  └─ PoolManager {*PoolManager poolControll=PoolControll}
│  └─ PointerController {*PointerController}
├─ World
│  └─ WCam (0,0,100) {cc.Camera}
└─ UI (0,12,50) layer UI_2D {cc.UITransform 0x0, cc.RenderRoot2D, *UI}
   ├─ UICam {cc.Camera}
   ├─ Bindable
   │  ├─ Text s0.01                                      [bind Bottom]
   │  │  └─ Text [25] (0,56.4) {Animation Scale.anim}
   │  │     └─ TUV-PoetsenOne-001 s0.206 {Label "Tap to play", font DVN-Fredoka-Bold}
   │  ├─ LeftLandscape s0.01                             [bind Left]
   │  │  └─ First [32] → Logo [33] (landscapeNodes) → Logo {Sprite Logo.png}
   │  ├─ RightLandscape s0.01                            [bind Right]
   │  │  └─ OffBtn [38] → Button [39] {Animation Scale.anim}
   │  │     └─ First [40] → Render [41] (landscapeNodes)
   │  │        ├─ Sprite {Sprite btn_green_SMALL, Button → UI.openStore}
   │  │        └─ Label "Install"
   │  ├─ Bottom s0.01                                    [bind Bottom]
   │  │  ├─ Left [52]                                    [bind Left]
   │  │  │  └─ First [53] → Logo [54] (portraitNodes) → Logo {Sprite Logo.png}
   │  │  └─ Right [58]                                   [bind Right]
   │  │     └─ RightTop → OffBtn [60] → Button [61] {Animation Scale.anim}
   │  │        └─ First [62] → Render [63] (portraitNodes)
   │  │           ├─ Sprite {Sprite btn_green_SMALL, Button → UI.openStore}
   │  │           └─ Label "Install"
   │  └─ Top s0.01                                       [bind Top], TRỐNG, dành cho HUD trên
   ├─ Binded                                             marker mép màn hình, đều inactive
   │  └─ Top / Bottom / Left / Right
   └─ Endcard
      ├─ Lose [80] (inactive) s0.01 {Animation Lose.anim playOnLoad}
      │  ├─ Bg {Sprite default_sprite_splash 1000x1000, màu (0,0,0,0)}      lớp phủ tối
      │  └─ Sprite [84] {Sprite không có frame}                             nhóm fade
      │     ├─ Text-001 {Label "Level Failed!"}
      │     ├─ Sprite-001 {Sprite Logo.png}
      │     └─ Button [91] {Animation Scale.anim} → First → Render
      │        ├─ Sprite {Bttn_green.png, Button → UI.openStore}
      │        └─ Label "TRY AGAIN"
      └─ Win [106] (inactive) s0.01 {Animation Win.anim playOnLoad}
         ├─ Bg {default_sprite_splash 1000x1000}
         └─ Sprite [110] {nhóm fade}
            ├─ Text-001 {Label "Level Win!", font LexendDeca-ExtraBold}
            └─ Button [114] {Animation Scale.anim} → First → Render
               ├─ Sprite {Bttn_green.png, Button → UI.openStore}
               └─ Label "DOWNLOAD"
```

Component built-in đang dùng: 20 UITransform, 11 Sprite, 7 Label, 7 Animation, 2 Camera, 4 Button, 1 DirectionalLight, 1 RenderRoot2D. Scene không có collider nào.

Nút TRY AGAIN / DOWNLOAD trên endcard có `cc.Button` (cấu hình giống nút Install, transition NONE) → `UI.openStore`. Sau `onWin`/`onLose`, chạm ra ngoài nút cũng mở store nhờ `pc.onStore()`. Chạm vào nút thì `cc.Button` nuốt TOUCH_START nên handler toàn cục không chạy: mỗi lần bấm chỉ gọi `openStore` một lần (lúc nhả tay trong nút). Đè nút rồi kéo ra ngoài mới thả thì nút phát TOUCH_CANCEL; `UI.bindingToStore()` gắn `openStore` vào sự kiện này nên vẫn mở store. `openStore` chặn gọi lặp trong 500 ms (hai ngón chạm cùng lúc chỉ mở store một lần).

Handler toàn cục chạy ở TOUCH_START, tức trong sự kiện `touchstart` của trình duyệt, vốn không được tính là tương tác người dùng. Các SDK mạng (mraid, dapi, FbPlayableAd…) không cần điều đó; chỉ nhánh dự phòng `window.open` trong một số kênh có thể bị chặn popup khi chạy trong trình duyệt thường. Nút có `cc.Button` không bị vì click bắn ở TOUCH_END.

## 3. Thuộc tính đang gán trên component `UI`

| Property | Giá trị trong scene | Tác dụng |
|---|---|---|
| `uiCamera` / `wCamera` | UICam / WCam | |
| `win` / `fail` | Endcard/Win / Endcard/Lose | bật lên khi `onWin` / `onLose` |
| `endOffs` | Button#61, Button#39, First#32, First#53 | ẩn khi hiện endcard |
| `fisrtOn` (giữ nguyên lỗi chính tả) | First#62, #40, #32, #53 | bật khi chạm lần đầu. Các node này **đang active sẵn** nên mặc định không đổi gì (hook có chủ ý). Muốn "ẩn logo/CTA tới khi chạm" thì tắt chúng trong editor (docs/00 §5). |
| `firstOff` | Text#25 ("Tap to play") | tắt khi chạm lần đầu |
| `adaptUIs` | OffBtn#60, OffBtn#38 | scale 1 khi dọc, 2 khi ngang |
| `portraitNodes` | Render#63 (CTA phải dưới), Logo#54 (logo trái dưới) | chỉ bật khi dọc |
| `landscapeNodes` | Render#41 (CTA mép phải), Logo#33 (logo mép trái) | chỉ bật khi ngang |
| `gameplays` | `[]` | node gameplay được scale theo tỉ lệ màn hình |
| `widthNodes` | `[]` (banner đáy `Bottom/Bg` đã bỏ ngày 2026-11-09) | `UITransform.width` = chiều rộng màn hình; dùng cho sprite cần kéo full chiều ngang |
| `bindings` | Top → [Bindable/Top]; Left → [LeftLandscape, Bottom/Left]; Right → [RightLandscape, Bottom/Right]; Bottom → [Bindable/Bottom, Bindable/Text] | nhóm dính mép |
| `topNode`/`bottomNode`/`leftNode`/`rightNode` | Binded/Top, Bottom, Left, Right | marker mép, chỉ dùng `binds[0]` |

`BindUIType`: Left = 0, Right = 1, Top = 2, Bottom = 3.

## 4. Thuật toán layout (`UI.ts`)

1. `update()`: `scale = view.getVisibleSize().width / 1080`. Nếu scale đổi thì gọi `resize(scale)`.
2. `resize()`:
   - `height = uiCamera.orthoHeight` (= 2, nửa chiều cao, đơn vị world);
   - `width = 1080 / 2350 * height * scale` (nửa chiều rộng). Vì vậy `width / height` đúng bằng tỉ lệ W/H của màn hình.
   - Nếu `width / height < 1.5` → **dọc**: `gameplays` scale clamp(scale, 1, 2), bật `portraitNodes`, tắt `landscapeNodes`, `adaptUIs` scale 1.
   - Ngược lại → **ngang**: `gameplays` ×2, bật `landscapeNodes`, tắt `portraitNodes`, `adaptUIs` ×2.
   - Màn ngang 4:3 (1.33) vẫn rơi vào layout **dọc**; 16:10 (1.6) mới sang layout ngang. Nhớ test cả hai khi làm UI.
   - `widthNodes`: `UITransform.width = width / worldScale.x * 2`.
   - Gọi `bind()`.
3. `bind()`: đặt marker `Binded/Top` tại y = +h, `Bottom` tại y = −h, `Left` tại x = −w, `Right` tại x = +w (tính quanh vị trí UICam; trục còn lại của mỗi marker lấy từ vị trí gốc lưu ở lần gọi đầu, nên resize nhiều lần không trôi). Sau đó với mỗi nhóm trong `bindings`, ghi đè **một trục** của world position (y cho Top/Bottom, x cho Left/Right) bằng toạ độ marker. Trục còn lại giữ nguyên, nên các con vẫn giữ khoảng cách tính từ mép.

**Vì sao nút CTA có 4 tầng wrapper**: mỗi tầng chỉ có một "chủ" ghi vào nó, tránh các hệ thống ghi đè lẫn nhau.

| Tầng | Chủ |
|---|---|
| OffBtn | `adaptUIs` (scale) |
| Button | `Scale.anim` ghi scale tuyệt đối 1 → 1.05 → 1, nên tầng này phải giữ scale 1; đồng thời nằm trong `endOffs` |
| First | `fisrtOn` |
| Render | bật/tắt theo hướng màn hình (portrait/landscape) |

Logo theo cùng ý tưởng: container dính mép (bind) → First (fisrtOn/endOffs) → Logo (bật/tắt theo hướng) → sprite Logo.

**Đặt UI mới ở đâu:**
- HUD trên (level, đồng hồ, thanh tiến độ): dưới `Bindable/Top`.
- Đồ ở đáy màn (banner, HUD dưới): dưới `Bindable/Bottom`, `Bottom/Left` hoặc `Bottom/Right`; sprite cần kéo full chiều ngang thì thêm vào `UI.widthNodes`.
- Cần một nhóm neo mép mới: tạo node dưới `Bindable` với scale 0.01, thêm nó vào một entry của `bindings`.
- Mọi node UI phải ở layer UI_2D, nếu không UICam sẽ không vẽ.
- Prefab UI không có RenderRoot2D (ví dụ Clock.prefab) phải đặt dưới `UI` với cha có scale 0.01.

## 5. Endcard và animation

Gameplay gọi `ui.onWin()` hoặc `ui.onLose()`:
1. bật node Win/Lose → clip `playOnLoad` tự chạy;
2. `gc.gameEnd()`: gửi `PlayableSDK.game_end()`, chỉ 1 lần;
3. `bindingToStore()`: `pc.unBindingEvent()` gỡ input gameplay, `pc.onStore()` gắn `TOUCH_START → ui.openStore`, nên toàn màn hình thành CTA;
4. phát `SoundType.Win` / `SoundType.Lose`;
5. tắt `endOffs` (nút CTA góc và logo).

Cả `onWin` và `onLose` đều bỏ qua nếu một endcard đã hiện. Hai hàm cũng gửi sự kiện AppLovin (`CHALLENGE_SOLVED`/`CHALLENGE_FAILED` + `ENDCARD_SHOWN`).

| Clip | uuid | Thời lượng | Wrap | Track |
|---|---|---|---|---|
| `Scale.anim` | `7c80c110-…` | 1 s | Loop | scale gốc 1 → 1.05 → 1 (nhịp "thở"). Ghi scale tuyệt đối nên node phải có scale 1. |
| `Lose.anim` | `e84ebab0-…` | 0.5 s | Normal | `Bg` alpha 0 → 202; `Sprite/Button` y −365.1 → **−66**; `Sprite` alpha 0 → 255 (nhóm fade: alpha của UIRenderer lan xuống con) |
| `Win.anim` | `ffe374b8-…` | 0.5 s | Normal | giống Lose, nút dừng ở y **−138.1**. |

Scale.anim đang chạy trên: chữ "Tap to play", 2 nút Install, nút trên 2 endcard.

**Quy ước**: một endcard mới phải có con tên đúng `Bg` (Sprite), `Sprite` (Sprite dùng làm nhóm fade) và `Sprite/Button`, vì track animation tìm node theo đường dẫn tên.

## 6. Tay hướng dẫn (tutorial hand)

Base **không** có logic tay hướng dẫn: mỗi game tự viết. Một số lưu ý khi làm:
- **Sprite có sẵn**: `3.Sprites/Base/hand.png`, `hand_pointing_2.png`, `3.Sprites/Gameplay/Misc/Hand_Drag.png`.
- **Chỉ vào object gameplay** (do WCam vẽ): đặt tay trong **không gian world**, không phải dưới `UI`, vì UICam dùng hệ toạ độ khác. Base cũ từng dùng: `World/Scenes/UI` (layer DEFAULT, có RenderRoot2D, WCam vẽ) → `Hand` → node có `Scale.anim` → sprite tay (scale 0.01).
- **Dùng `Zoom`**: đặt lại vị trí tay trong hook `zoom.onChanged`.

## 7. Bảng UUID nén của script (để đọc JSON scene/prefab)

Trong scene JSON, script custom xuất hiện dưới dạng `"__type__"` là UUID nén 23 ký tự: 5 ký tự hex đầu giữ nguyên, phần còn lại mã hoá base64.

| `__type__` | Script | Dùng ở |
|---|---|---|
| `14a54yg4SpJCpSKdU2xV1AD` | Tool/GameController.ts | Scene: OpenStore |
| `3b26efoaDdDF4aNvUCK8slO` | Manager/SoundManager.ts | Scene |
| `01ff5hBpgBGHZ1h7eo0jkSv` | Pool/PoolControl.ts | Scene |
| `73724iDUEBH0qW1LsAQjVX4` | Pool/PoolManager.ts | Scene |
| `9139eNzuOVLIqCXwAIlE1Xg` | Manager/PointerController.ts | Scene |
| `5e407VzMSRF0pBQPETQzwRw` | Manager/UI.ts | Scene (và `_componentId` của 4 ClickEvent: 2 nút Install, TRY AGAIN, DOWNLOAD) |
| `d33a0J0tBZASIIIJo6s/ynG` | Manager/Clock.ts | Clock.prefab |
| `9c778TrTKpBYoz92xBmzTgS` | Misc/SplineLineRenderer.ts | SplineLineRenderer.prefab |
| `9af7cuQ4ftO/YNfz4JJfyYl` | Manager/InputManager.ts | không dùng |
| `644a2w3lIRHiJCiywr1MyFK` | Manager/Joystick.ts | không dùng |
| `ab9dfBLlyZMX6wvrfMaKSf0` | Pool/PoolMember.ts | chưa prefab nào dùng |
| `e17b0B470hG6qvigKCddK8r` | Tool/BuildVideoHelper.ts | không dùng |

Class serializable không phải component (`BindingUI` trong UI.ts, `PoolAmount` trong PoolControl.ts) xuất hiện bằng tên ccclass thay vì UUID.

## 8. Lịch sử thay đổi scene

### Sau 9fe2785 (2026-10-28)
- Bỏ `2D.mtl` khỏi 4 node UI còn lại (2 Label endcard Win, `LeftLandscape/.../Logo`, nút Install bản ngang): UI không dùng material có depth.
- Xoá key `hand` còn sót trên component `UI` (property đã bỏ cùng P1-1).

### Commit 9fe2785 (dọn base)
- Endcard Win: chữ "Level Win!", `Win.anim` `_name` = "Win", bỏ BoxCollider thừa trên nút DOWNLOAD, 3 sprite bỏ `2D.mtl`.
- Nút TRY AGAIN / DOWNLOAD có `cc.Button` → `UI.openStore` (giống nút Install).
- Component `UI` bỏ key `offButtons`.
- Xoá asset game cũ, nên scene không còn tham chiếu WoodEscape/IQ/Sand.

### Commit 8826cb1
- `_useHDR` false, tone mapping LINEAR; đèn và ambient LDR đặt tương đương HDR cũ (docs/06 §5.2).

### Commit f279908 (so với 5d664ad)

- `PlayScene.scene`:
  - **Đã xoá**:
    - `World/WCam/Node`: node inactive chứa 4 cube demo;
    - `World/Scenes`: chứa `UI` có RenderRoot2D → node `Hand` (logic tay sau đó cũng đã bị bỏ khỏi `UI.ts`);
    - các cube debug dưới `UI/Binded/*`.
  - **Gán mới** trên component `UI`: `win` → `Endcard/Win` (ở 5d664ad là null). ⚠ Nếu revert scene về bản cũ thì `onWin()` sẽ lỗi.
  - **Skybox**: bản 5d664ad đang bật (có envmap), giờ đã tắt.
  - Cấu trúc cây UI, bindings và các node endcard giữ nguyên.
- `1.Animations/Base/*.anim.meta`: importer nâng `ver` 2.0.3 → 2.0.4, `.cconb` → `.bin` (Cocos tự làm khi reimport).
- `settings/v2/packages/engine.json`: chỉ đổi thứ tự 2 key `xr`/`sorting-2d` (đều false). Không ảnh hưởng gì.
- `7.Scripts/Tool/BuildVideoHelper.ts.meta`: được commit (trước đó chỉ có `.ts`).
- `settings/v2/packages/playable-ads-builder.json`: được commit. Panel builder tạo ra file này, đang bật sẵn 9 chip network và chưa có store link.
