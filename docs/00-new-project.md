# 00 · Quy trình tạo playable mới từ base

File chuẩn để bắt đầu một game mới: **làm lần lượt từ trên xuống là chạy được**, không cần đọc lại code base.
- Game port từ Unity (file APK/XAPK/AAB, bản rip AssetRipper hoặc project bên sản xuất giao): làm thêm theo [docs/06](06-port-from-unity.md), bắt đầu từ §1 (nhận dạng đầu vào).
- Tra API chi tiết: [docs/02](02-scripts-api.md). Tra build: [docs/03](03-build-sdk.md).

Mọi đường dẫn trong file này là **đường dẫn tương đối trong project**.

---

## 1. Copy base và mở project

1. Clone repo base (hoặc copy thư mục). Copy tay thì **xoá** `library/`, `temp/`, `profiles/`, `build/`, `local/`.
2. Mở bằng **Cocos Creator 3.8.8**, chờ import xong.
3. Các thư mục khung còn rỗng (`4.Sounds/Use`, `5.Prefabs/Gameplay`, `7.Scripts/Gameplay`, `3.Sprites/Gameplay/Level`, `8.Models/Meshs/Main`) có file `.gitkeep` nên clone về vẫn đủ. Nếu vẫn thiếu thư mục nào (copy tay bỏ sót file ẩn) thì tạo lại trong Assets panel.
4. Cài thư viện cho extension build (cần mạng):
   ```bash
   cd extensions/playable-ads-builder && npm install
   ```
   Cần tab Âm thanh của size inspector (nén / cắt mp3) thì cài thêm:
   ```bash
   cd extensions/playable-size-inspector && npm install
   ```
   Sau đó vào Extension Manager → Reload (hoặc mở lại Cocos).

## 2. Đổi định danh và hình ảnh

| Việc | Ở đâu |
|---|---|
| Đổi `name` và sinh `uuid` mới (`node -e "console.log(require('crypto').randomUUID())"`) | `package.json` |
| Logo splash, màu nền, thời gian (base đang **tắt logo**, chỉ hiện nền màu #FFDF9B 500 ms; cần logo thì chọn ảnh, đặt trong `settings/`) | Project Settings → Splash |
| Logo (đang là "Bus Escape" của game cũ), nút Install | `assets/3.Sprites/Gameplay/Misc/`: `Logo.png`, `btn_green_SMALL.png`. Base không còn banner đáy; game cần banner thì thêm Sprite dưới `UI/Bindable/Bottom` và đưa vào `UI.widthNodes` (`booster_bar.png` 9-slice vẫn còn trong thư mục, chưa node nào dùng) |
| Nút TRY AGAIN / DOWNLOAD trên endcard | `assets/3.Sprites/Base/Bttn_green.png` |
| Chữ trong scene | "Tap to play", "Install"; endcard Lose: "Level Failed!", "TRY AGAIN"; endcard Win: "Level Win!", "DOWNLOAD" |

**Thay ảnh**: chép đè PNG mới lên file cũ, **giữ nguyên tên và file `.meta`**. UUID không đổi nên scene tự nhận ảnh mới. Lưu ý:
- `.meta` giữ **border 9-slice** của ảnh cũ (`booster_bar`, `btn_green_SMALL`, `Bttn_green`). Ảnh mới khác kích thước thì mở Sprite Editor chỉnh lại border. Border chỉ có tác dụng khi Sprite Type là SLICED; nút TRY AGAIN / DOWNLOAD trên endcard đang là SIMPLE + CUSTOM 800×304 (ảnh 642×304, đã bị kéo ngang) nên border của `Bttn_green` không dùng tới ở đó.
- Sprite để Size Mode **CUSTOM** (nút Install, logo trên endcard Lose, nút TRY AGAIN / DOWNLOAD) giữ kích thước cũ: ảnh khác tỉ lệ sẽ bị méo, phải chỉnh lại Content Size.
- Sprite `Logo` ở `UI/Bindable` dùng Size Mode **RAW**: logo mới khác 407×171 px thì chỉnh scale node `Logo` (0.158 bản dọc, 0.46 bản ngang).

## 3. Âm thanh

### 3.1 Quy tắc

- SoundManager tìm âm **theo vị trí node con**, không theo tên. Node con thứ *i* dưới `Manager/SoundManager` là `SoundType` có giá trị *i*.
- **Số node con = số mục enum, cùng thứ tự.** Lệch một node thì mọi âm phía sau phát sai, và không báo lỗi.
- **Tên node đặt trùng tên mục enum** (`BGM`, `Click`…), để nhìn Hierarchy là so được với enum.
- Node âm là **con trực tiếp** của `SoundManager`, **luôn active**, mỗi node đúng một `AudioSource`, không lồng node.
  - Node bị tắt vẫn chiếm một vị trí nhưng không bao giờ phát.
- **Không gắn `AudioSource` lên chính node `SoundManager`**: nó sẽ chiếm vị trí 0 và đẩy lệch mọi âm.
- Code base chỉ gọi `BGM`, `Win`, `Lose`. Mọi mục khác, kể cả `Click`, xoá được.

### 3.2 Các bước

1. Đưa file vào `assets/4.Sounds/Use/`. **Chỉ dùng `.mp3`**: builder đổi đuôi định dạng khác thành `.mp3` khi đóng gói, nên Cocos có thể không tìm thấy file.
2. **Viết lại enum** trong `assets/7.Scripts/Manager/SoundManager.ts`, chỉ gồm những âm game có. Đừng giữ enum cũ rồi chỉ tạo vài node.
   ```ts
   export enum SoundType{
       BGM,     // bắt buộc: nhạc nền, tự phát ở lần chạm đầu
       Lose,    // bắt buộc: UI.onLose()
       Win,     // bắt buộc: UI.onWin()
       Click,   // âm riêng của game: thêm / bớt tuỳ ý
   }
   ```
3. Trong `PlayScene`, dưới `Manager/SoundManager`, tạo **mỗi mục enum một node con**, đúng thứ tự. Mỗi node:
   - tên = tên mục enum;
   - thêm component **AudioSource**, gán `Clip`, chỉnh `Volume`;
   - **tắt `Play On Awake`** và **tắt `Loop`** (code tự đặt loop khi phát).
4. Gọi trong code:
   ```ts
   import { sm, SoundType } from '../Manager/SoundManager';

   sm.playSound(SoundType.Win);           // phát một lần (gọi lại thì phát lại từ đầu)
   sm.playSoundDup(SoundType.Click);      // hiệu ứng cần phát chồng; tự dọn khi phát xong

   const loop = sm.playSoundDup(SoundType.Click, true);  // phát chồng dạng lặp: giữ biến để dừng
   sm.despawn(loop, SoundType.Click);                    // luôn truyền type
   ```
   - **Đừng phát âm trong `start()`**: SoundManager nạp AudioSource trong `start()` của nó, và trình duyệt chặn âm trước lần chạm đầu. Phát từ hook chạm trở đi.
   - `sm.stopSound(SoundType.BGM)` chỉ dừng lượt đang phát. Nếu đang ở lượt BGM đầu tiên thì hết lượt đó BGM sẽ tự phát lại (lặp). Muốn tắt hẳn nhạc nền thì dùng `sm.toggleBgm()`.
5. Kiểm tra bằng Preview:
   - chạm lần đầu nghe BGM;
   - Console không có lỗi đỏ;
   - debug thì in tên âm bằng `console.log(SoundType[type])`.

### 3.3 Hành vi cố định (không cần làm gì)

- Ẩn trang hoặc khoá máy thì tự tắt tiếng; hiện lại thì tự bật.
- **Bấm CTA (ra store) thì `sm.stopAll()` tắt hết âm thanh tới hết phiên** (chủ ý).
- Game không nghe tín hiệu mute/pause của network.

## 4. Gameplay

### 4.1 Ví dụ tối thiểu: chạm cube 3 lần thì thắng

Làm đúng các bước sau là có một playable chạy được, sau đó thay bằng gameplay thật.

1. **Âm thanh**: làm §3 với enum `{ BGM, Lose, Win, Click }` và 4 node con đúng thứ tự đó.
2. **Cube**:
   - Hierarchy: chuột phải `World` → Create → 3D Object → Cube.
   - Position (0, 0, 0), Rotation (30, 45, 0), Scale (3, 3, 3), layer `DEFAULT`.
3. **Collider**: chọn Cube → Add Component → `BoxCollider` (Size mặc định 1×1×1 khớp Cube). **Không thêm RigidBody.**
4. **Script**: tạo `assets/7.Scripts/Gameplay/Gameplay.ts`:
   ```ts
   import { _decorator, Component, EventTouch, Node, Vec3 } from 'cc';
   import { pc } from '../Manager/PointerController';
   import { ui } from '../Manager/UI';
   import { sm, SoundType } from '../Manager/SoundManager';
   const { ccclass, property } = _decorator;

   @ccclass('Gameplay')
   export class Gameplay extends Component {
       @property(Node) cube: Node = null!;
       private taps = 0;

       start() {
           pc.bindingHit = (slot: Node, hitPoint: Vec3, e?: EventTouch) => {
               if (slot !== this.cube) return;   // slot = node gắn collider
               sm.playSoundDup(SoundType.Click);
               if (++this.taps >= 3) ui.onWin();
           };
       }
   }
   ```
5. **Gắn script**:
   - Quay lại cửa sổ Cocos, chờ compile xong (Cocos sinh `Gameplay.ts.meta`).
   - Chọn `World` → Add Component → `Gameplay`, kéo `Cube` vào ô `cube`.
   - **Ctrl+S lưu scene.** Commit cả `.ts` lẫn `.meta`.
6. **Preview**:
   - chạm cube lần 1: có BGM + Click, chữ "Tap to play" ẩn;
   - lần 3: endcard Win + âm Win;
   - chạm tiếp: hiện `alert("CTA Button Clicked")` và warning "Không có PlayableSDK". Đây là bình thường: store chỉ mở trong bản build.

Ví dụ trên gộp mọi thứ vào một `Gameplay.ts` cho ngắn. Gameplay thật phải theo quy ước ở §4.7.

### 4.2 Đặt node ở đâu

| Loại | Đặt dưới | Layer | Ghi chú |
|---|---|---|---|
| Object 3D | `World` | `DEFAULT` | xem §4.3 |
| UI 2D | con của `UI/Bindable/<Top\|Bottom\|…>` | `UI_2D` | xem §5 |
| Prefab gameplay | `assets/5.Prefabs/Gameplay/` | | |
| Script gameplay | `assets/7.Scripts/Gameplay/` | | |
| Nhóm object cần to/nhỏ theo màn hình | **một node bọc scale 1** (ví dụ `World/Game`) thêm vào `gameplays` của component `UI`; đặt object bên trong | | `resize()` **ghi đè** scale của node này: dọc = clamp(rộng màn / 1080, 1, 2), ngang = 2. Thiết kế ở scale 1 trong khoảng rộng ≈ 9, cao ≤ 8 đơn vị để bản ngang ×2 không tràn. |

**Asset động**: project không có `assets/resources` hay asset bundle, nên `resources.load` không chạy. Mọi prefab, AudioClip, sprite đổi động hay material dùng lúc chạy phải được scene tham chiếu, qua `@property` hoặc `PoolControl.poolAmounts`. Asset không được tham chiếu sẽ không vào build (script thì vẫn vào, xem §4.7 mục 10).

### 4.3 Camera và chạm

- `WCam` ortho ở (0, 0, 100), không xoay, nhìn theo trục −Z về gốc.
  - orthoHeight 10, nên thấy y từ −10 đến 10, x khoảng ±10·W/H (≈ ±4.6 ở màn 1080×2350).
  - near 0 / far 500, nên z của object phải nằm trong (−400, 100).
  - Nền đen (clear color của `WCam`); đổi trong Inspector của `World/WCam` nếu game cần màu khác.
  - Camera nhìn thẳng: muốn thấy khối 3D thì xoay object.
  - Khoảng 10% đáy màn (y < −8) bị logo và nút Install che.
- **Object muốn chạm được phải có collider** trên node đang active. Model FBX thì chỉnh `Size`/`Center` của collider cho khớp.
- `slot` trong `bindingHit` là **node gắn collider**, không phải node cha.
- **Không cần RigidBody**. Thêm RigidBody Dynamic thì object rơi (gravity y = −20).
- Raycast không lọc layer: mọi collider đang active đều có thể bị trúng.
- Gán hook trong **`start()`**, không gán trong `onLoad`. `pc`, `ui`, `sm`, `pm` chỉ có giá trị sau `onLoad` của chúng.
- Gán hook bằng **arrow function** như mẫu. Dùng method thì phải `pc.bindingHit = this.onHit.bind(this)`, vì PointerController gọi `this.bindingHit(...)`. Mỗi hook chỉ giữ một hàm; gán lại sẽ đè hàm trước (kể cả hook mà `Zoom.binding()` đã gán).
- UI chỉ có Sprite/Label (chữ "Tap to play", logo, endcard) **không chặn chạm**. Node có `cc.Button` hoặc `node.on(TOUCH_*)` (ví dụ nút Install, nút trên endcard) **nuốt chạm**: `pc` không nhận được, không raycast. Nếu đó là lần chạm đầu thì cũng không bật BGM. Nút 2D của game muốn coi như lần chạm đầu thì tự gọi `pc.firstMove()` trong handler.

### 4.4 Kết thúc màn

Gọi `ui.onWin()` hoặc `ui.onLose()` **một lần** (gọi thêm cũng bị bỏ qua). Base tự làm phần còn lại:
- hiện endcard;
- gửi `PlayableSDK.game_end()` (một lần);
- gửi sự kiện AppLovin;
- phát âm `Win` / `Lose`;
- từ đó **chạm bất kỳ đâu là mở store**.

### 4.5 Pool (spawn nhiều object giống nhau)

1. Kéo prefab vào một `@property(Prefab)` của component cần spawn. Không cần đăng ký gì thêm; gốc prefab không có `PoolMember` thì pool tự gắn.
2. Trong code. **Object spawn ra vẫn là con của `Manager/PoolControll/Root`, mà `Root` đang tắt (inactive)**, nên phải gắn sang node dưới `World` thì mới hiện và component mới chạy:
   ```ts
   import { Prefab, v3 } from 'cc';
   import { pm } from '../Pool/PoolManager';

   @property(Prefab) coin: Prefab = null!;

   start() { pm.preload(this.coin, 20); }   // tuỳ chọn: tạo sẵn để lần spawn đầu không khựng

   const m = pm.spawn(this.coin);           // null nếu prefab chưa gán
   m.node.setParent(this.board);            // board: node dưới World
   m.node.setPosition(v3(0, 0, 0));         // vị trí local theo board
   pm.despawn(m);                           // hoặc pm.despawn(m.node); tự đưa về Root (tắt), không destroy
   ```
3. Reset trạng thái object trong `onEnable` / `onDisable`.
4. Cách cũ theo enum `PoolType` + `PoolControll.poolAmounts` vẫn chạy (docs/02 mục Pool), dùng khi muốn khai báo số lượng tạo sẵn ngay trong scene.

### 4.6 Tay hướng dẫn

Base không có logic tay: mỗi game tự viết.
- Sprite có sẵn: `3.Sprites/Base/hand.png`, `hand_pointing_2.png`, `3.Sprites/Gameplay/Misc/Hand_Drag.png`.
- Tay chỉ vào object 3D:
  - tạo node có `RenderRoot2D` dưới `World`;
  - **layer `DEFAULT` cho node đó và mọi con** (WCam chỉ vẽ DEFAULT);
  - sprite tay scale khoảng 0.01 (ảnh 200 px ≈ 2 đơn vị world);
  - không đặt dưới `UI`.

### 4.7 Quy ước viết code gameplay

Mục tiêu: người sau mở Hierarchy là hiểu game gồm gì và chỉnh được số liệu mà không đọc code.

1. **Mỗi component một việc.** Tách theo trách nhiệm: `LevelController` (luồng màn: bắt đầu, đếm tiến độ, gọi `ui.onWin()`), `Spawner`, `Tile`/`Piece` (hành vi của từng object), `HandTutorial`, `ScoreHud`… Một file `.ts` chỉ chứa một `@ccclass` Component; class dữ liệu phụ (`@ccclass('X')` không phải Component) được phép ở cùng file nếu chỉ component đó dùng. `python -B -P tools/unity-port/u2c.py check-scripts .` báo lỗi khi một file có hai Component.
2. **Tham số là `@property`.** Mọi giá trị người thiết kế muốn chỉnh (thời gian, số lần chạm, tốc độ, ngưỡng thắng, màu) và mọi tham chiếu (node, prefab, sprite, material, `JsonAsset` level) đều là `@property` có giá trị mặc định hợp lý. Không hard-code số trong hàm, không `this.node.getChildByName('...')`/`find()` để dò node, không `resources.load` (base không có `resources`, §4.2).
3. **Component nằm đúng chỗ trên Hierarchy.**
   - Điều khiển màn chơi: một node `World/Game` (scale 1, thêm vào `gameplays` của `UI` nếu cần co giãn theo màn hình).
   - Hành vi của object: gắn lên chính prefab của object đó (`5.Prefabs/Gameplay/*.prefab`), prefab tự đủ: có `PoolMember` nếu spawn nhiều.
   - UI của gameplay (điểm, thanh tiến độ, tay hướng dẫn): dưới `UI/Bindable/<Top|Bottom|…>`, layer `UI_2D`, có component riêng.
   - Component cần component khác thì nhận qua `@property` (kéo trên Inspector) hoặc singleton có sẵn (`ui`, `sm`, `pc`, `gc`, `pm`). Không `getComponentInChildren` lên cây để tìm nhau.
4. **Không sửa script lõi của base** (`Manager/UI`, `SoundManager`, `PointerController`, `Tool/GameController`, `Pool/*`) để thêm logic game. Game nối vào qua hook (`pc.bindingHit/Move/End`, `zoom.onChanged`) và gọi API (`ui.onWin()`, `sm.playSound()`, `pm.spawn()`). Sửa lõi chỉ khi là lỗi của base, và sửa cả ở base để game sau được hưởng.
5. **Dữ liệu màn chơi** (bố cục level, bảng cấu hình) để trong file JSON ở `assets/5.Prefabs/Gameplay/` hoặc `7.Scripts/Gameplay/`, tham chiếu qua `@property(JsonAsset)`. Không gõ cứng mảng level trong code.
6. **Chạm chỉ đi qua `PointerController`.** Gameplay nhận chạm bằng hook `pc.bindingStart/Hit/Move/End` hoặc `cc.Button`, không tự `input.on(...)`. Nhiều nơi cùng nghe `input` thì ai cũng nhận mọi touch và phải tự lọc theo id ngón, trạng thái game; nút gameplay cũng phải tính là "chạm đầu" (gọi `ui.firstMove()` khi không đi qua `pc`). `ui.openStore()` gọi **đồng bộ trong handler chạm**: gọi sau `await`, `setTimeout` hay `tween.call` thì trình duyệt coi là không có tương tác người dùng và chặn mở store.
7. **Không bọc lại singleton của base.** Dùng thẳng `ui`, `sm`, `pc`, `gc`, `pm`; không tạo `World.ins`, `AdsManager.ins`, `UIManager.ins` bọc lại, không dùng `__preload` (API nội bộ engine). Các game bọc lại đều không dùng được hook của base và sinh ra hai bản `Ulis.ts`.
8. **Thời gian và debug.** Trong Component dùng `scheduleOnce` / `tween().delay()`; không `setTimeout`/`setInterval` (chạy tiếp trên node đã huỷ, không dừng khi tab ẩn). `console.log`, cheat UI, cờ đọc từ `location.search` (`?autoplay`, `?lang`) phải bọc `if (DEBUG || PREVIEW)` từ `cc/env` hoặc gỡ trước build; network có thể soi query param.
9. **Kích thước và layer.** Component quá ~400 dòng thì tách: logic/state ra class TS thuần (test được không cần scene), Component chỉ giữ tham chiếu và tween. Layer khai báo trong Project Settings và dùng `Layers.Enum.<Tên>`; không gõ số (`node.layer = 2`), không tạo layer chỉ để nhóm node, xoá layer thừa khi copy project.
10. **Logic gameplay thừa thì xoá.** Áp cho phần game thêm vào khi làm từng dự án: script không ai import hay gắn lên node, hàm và `@property` không ai gọi/gán, node trong scene không còn dùng, mục enum game tự thêm rồi bỏ, asset không được tham chiếu, khối code đã comment. Xoá ngay khi không dùng nữa; cần lại thì lấy từ lịch sử git. Lý do: mỗi thứ thừa là một chỗ người sau phải đọc, phải đoán "có ai dùng không", và phải giữ tương thích khi sửa. Riêng script còn vào cả bundle: mọi `.ts` trong `assets/` đều được đóng gói dù không ai dùng (các game cũ mang theo 1–3 nghìn dòng script chết). Ảnh/âm/prefab thì ngược lại: không tham chiếu là không vào build, nhưng vẫn làm nặng repo và chậm import.
    **Ngoại lệ: đồ chờ sẵn của base.** `Manager/Joystick`, `Manager/InputManager`, `Misc/AStar`, `Tool/BuildVideoHelper`, prefab `Clock`/`SplineLineRenderer` và các mục có sẵn của `PoolType`/`SoundType` là tiện ích để game lấy dùng ngay, giữ nguyên trong base dù chưa node nào dùng. Khi làm game: dùng thì giữ, không dùng thì xoá **ở game đó** (xem docs/04 §7 và CLAUDE.md §7 mục cuối) để bundle gọn.
11. **Repo sạch.** Output Path của builder để trong `build/` (mặc định); không commit zip/html đã build, thư mục backup, scene bản cũ (`PlayScene_V5`, `Ver_xxx`): mỗi dự án một scene build, bản creative khác để ở branch/tag hoặc JSON level. Không commit `.wav/.ogg` (đổi mp3 trước khi import). Tên file asset chỉ dùng `A-Z a-z 0-9 _ - .`. Tool trong `tools/` nhận đường dẫn qua tham số, không có default trỏ tới máy cá nhân.
12. **Builder và script lõi chỉ sửa ở base.** Sửa `extensions/playable-ads-builder` hay `Manager/`, `Tool/`, `Pool/` thì commit vào base trước rồi copy sang game; không giữ bản vá riêng chưa commit (cùng một fix từng được làm lại ở 5 dự án). Store link chỉ nhập ở Build panel; kiểm tra link iOS ≠ Android (hai dự án từng để link iOS = Google Play). Hành vi khác nhau theo network (ẩn nút trên Google, chạm nền) viết một lần trong `UI`/`GameController` của base, so sánh chuỗi `PlayableSDK.channel === "Google"`.

Ví dụ cấu trúc cho game "xếp 3 vật":
```
World/Game                 LevelController (@property spawner, @property winCount = 3, @property level: JsonAsset)
World/Game/Spawner         Spawner (@property prefab, @property count, @property spacing)
5.Prefabs/Gameplay/Item    Item (PoolMember; @property idleScale, @property pickSound: SoundType)
UI/Bindable/Top/Progress   ProgressBar (@property fill: Sprite)
UI/Bindable/Hand           HandTutorial (@property target: Node, @property delay)
```

## 5. UI và layout

- **Không dùng Canvas/Widget.** Các container `UI/Bindable/Top`, `Bottom`, `Text`… **đã có** scale 0.01.
  - Node con đặt scale khoảng 0.17 thì 1 px ảnh ≈ 1 px thiết kế 1080×2350 (logo đang 0.158). **Đừng** đặt thêm 0.01.
  - Container chỉ dính mép theo 1 trục (`Top`: y = mép trên), nên con của `Top` cần y âm.
  - Chỉ khi tạo container mới ngay dưới `Bindable` mới đặt scale 0.01 và thêm nó vào `UI.bindings`.
- HUD trên (level, đồng hồ, thanh tiến độ) đặt dưới `UI/Bindable/Top`.
- Nút Install có bản dọc và ngang: **giữ nguyên 4 tầng** `OffBtn → Button → First → Render`. Logo có chuỗi riêng `First → Logo → Logo`. Chỉ thay ảnh/chữ ở node lá.
- Muốn logo/CTA chỉ hiện sau lần chạm đầu: **tắt** 4 node `First` dưới `UI/Bindable` (đúng 4 node trong `UI.fisrtOn`; base bật lại khi chạm). **Đừng** tắt `First` trong `Endcard`: chúng không có trong danh sách nên sẽ tắt luôn.
- **Không xoá node đang nằm trong các danh sách của component `UI`** (`firstOff`, `fisrtOn`, `endOffs`, `portraitNodes`, `landscapeNodes`, `adaptUIs`, `widthNodes`, `bindings`, `win`, `fail`). `UI.ts` không kiểm tra null nên sẽ báo lỗi.
  - Muốn bỏ thì xoá phần tử khỏi danh sách trong Inspector trước, rồi mới xoá node.
  - Tắt node trong `portraitNodes`/`landscapeNodes` cũng vô ích: `resize()` sẽ bật lại.
- Test cả màn dọc (9:16 …) và màn ngang (16:9). Màn 4:3 vẫn dùng layout dọc.

## 6. Cấu hình engine và physics

- **Màu sắc**: scene base đã **tắt HDR** (Scene → Skybox → Use HDR bỏ tick; Post Settings → Tone Mapping Type = LINEAR), nên material 3D (builtin-unlit/standard) ra đúng màu, trắng 255 vẫn là 255. Đèn và ambient dùng giá trị LDR tương đương bản HDR cũ (đèn 2.6042 = 100000 lux, ambient trắng 2.0833 = 80000 lux, ground 0.2). Không còn ACES nén vùng sáng nên vật có ánh sáng có thể bị cháy sáng: chỉnh đèn/ambient theo game. Game port từ Unity ghi đè theo [docs/06 §5.2](06-port-from-unity.md). Chỉ bật lại HDR khi cần hậu kỳ. Sprite/UI 2D không bị ảnh hưởng.

- **Physics** (`Project Settings → Physics`):
  - base không có collision group custom; Collision Matrix chỉ có ô DEFAULT × DEFAULT (va chạm). Game cần tách nhóm thì thêm group và tick các cặp cần;
  - Raycast của `PointerController` không bị matrix ảnh hưởng.
- **Module** (`Project Settings → Feature Cropping`), tắt module không dùng để giảm dung lượng:
  - thường không cần: WebView, Tiled Map, Profiler, Intersection 2D, Light Probe, Particle (3D), Skeletal Animation, Post Process;
  - tuỳ game: Mask, Graphics.
- **Phải giữ một module physics 3D**, vì `PointerController` raycast ở mỗi lần chạm. Muốn nhẹ hơn thì đổi `physics-ammo` sang `physics-builtin`:
  - đủ cho raycast vào Box/Sphere/CapsuleCollider;
  - **không** có MeshCollider;
  - RigidBody không có trọng lực/lực.
- Dùng Spine thì bật module Spine. Model có Mesh Compress → Encode thì bật meshopt (size inspector tự bật khi Apply).

## 7. Build

1. Build → **Web Mobile**:
   - **Name** = tên game (bắt buộc);
   - **MD5 Cache: OFF** (bắt buộc), Debug OFF, Source Maps OFF, Main Bundle Compression = Merge All JSON, Native Code Bundle = Wasm;
   - **Polyfills → Async Functions: ON** (mặc định): builder chèn gói game vào đúng chỗ thẻ `polyfills.bundle.js`, tắt hết Polyfills thì không có thẻ này. **Enable Splash: ON** (splash của base đã là nền màu 500 ms, không logo);
   - **không bật vConsole, không tạo `build-templates/web-mobile/index.ejs`**: builder vá `index.html` bằng chuỗi cố định. Từ 2026-10-28 builder dừng và báo lỗi khi MD5 Cache bật hoặc chuỗi cần vá không có, thay vì im lặng ra file hỏng.
2. Phần playable-ads-builder:
   - **iOS Store Link + Android Store Link** (cần ít nhất một; thiếu cả hai mà có AppLovin, Unity, MRAID, Chartboost, InMobi hoặc Video thì Console báo lỗi đỏ nhưng vẫn đóng gói, thiếu một link thì chỉ cảnh báo và máy thiếu link được đưa sang store còn lại);
   - chọn network (mặc định đã bật AppLovin, Facebook, Google, IronSource, Mintegral, Moloco, TikTok, Unity, Video).
3. File xuất ra nằm ở `build/playable/<Name>/`, đã được gitignore cùng `build/`. Nếu điền Output Path ra ngoài `build/` thì tự thêm thư mục đó vào `.gitignore`.
4. **Tools → Playable Size Inspector**: so dung lượng từng file với giới hạn của network (tool không tự cảnh báo).
5. Commit `settings/v2/packages/playable-ads-builder.json` (store link + network của game này).

## 8. Checklist trước khi gửi

- [ ] `package.json`: tên và uuid mới
- [ ] Splash, logo, nút (cả nút endcard), chữ trên endcard là của game mới
- [ ] Enum `SoundType` khớp số lượng, thứ tự và tên node con dưới `SoundManager`; node âm đều active; file âm là `.mp3`
- [ ] Không xoá node nào đang nằm trong danh sách của component `UI`
- [ ] Gameplay chia thành component theo trách nhiệm (§4.7); tham số và tham chiếu đều là `@property` chỉnh trên Inspector; không sửa script lõi của base; `check-scripts .` exit 0
- [ ] Không còn `input.on` ngoài PointerController, không `setTimeout`, không `console.log`/cheat ngoài `DEBUG`; không file `.wav/.ogg`; không zip/html build hay scene bản cũ trong repo
- [ ] Đã xoá logic gameplay thừa: script/hàm/`@property`/node/mục enum/asset không còn dùng, code đã comment; đồ chờ sẵn của base không dùng tới cũng xoá ở game này (§4.7 mục 10)
- [ ] Preview: chạm đầu có BGM; thắng/thua hiện đúng endcard; chạm sau endcard hiện alert CTA; Console không lỗi đỏ
- [ ] Test màn dọc và màn ngang
- [ ] Game dùng vật lý: đã thêm collision group và sửa Collision Matrix (base không có group nào); đã tắt module engine không dùng (vẫn giữ một module physics 3D)
- [ ] Build: Name, MD5 OFF, Polyfills Async Functions ON, đủ 2 store link, đúng network
- [ ] Dung lượng từng file dưới giới hạn của network
- [ ] Thư mục output nằm trong `.gitignore`
- [ ] Game port từ Unity: đã qua checklist màu sắc / ánh sáng / logic của [docs/06](06-port-from-unity.md)
