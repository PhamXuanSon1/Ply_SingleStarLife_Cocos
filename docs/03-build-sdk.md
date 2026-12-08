# 03 · Build, PlayableSDK và tối ưu dung lượng

## 1. Tổng quan

```
Cocos Build (Web Mobile)
  └─ hook onAfterBuild của extensions/playable-ads-builder
       ├─ gom toàn bộ file web-mobile (ảnh → WebP qua sharp, audio → MP3 qua ffmpeg)
       ├─ với từng network đã chọn: zip(file game + BingoEngine.js + PlayableSDK.js của network đó)
       │     └─ mã hoá base122 (network dùng 1 file HTML) hoặc base64 (network dùng zip)
       ├─ vá index.html: inline CSS/import-map/JSZip, thay System.import bằng launcher.js
       └─ ghi <Channel>_<Name>.html hoặc <Channel>_<Name>.zip (+ Video_<Name>.html)
```

Game chỉ cần gọi 2 hàm: `PlayableSDK.download()` (CTA) và `PlayableSDK.game_end()`. Các hook tuỳ chọn là `onPause`, `onResume`, `onMute`, `onUnmute`.

## 2. Cách build (Build panel)

1. **Chuẩn bị (một lần mỗi máy)**: chạy `npm install` trong `extensions/playable-ads-builder`. Lệnh này cần mạng (ffmpeg-static tải binary). `node_modules` bị gitignore và binary khác nhau giữa Windows/macOS. Nếu thiếu `html-minifier`, `adm-zip` hoặc `fs-extra` thì hook không load được. Sửa `source/` xong thì `npm run build` rồi Reload extension.
2. Build → Platform **Web Mobile**:
   - **Name**: tên game, dùng cho tên file. Để trống thì builder bỏ qua.
   - **MD5 Cache: OFF** (bắt buộc). Builder vá HTML bằng chuỗi cố định; từ 2026-10-28 nó kiểm tra từng chuỗi và **dừng build với lỗi rõ** khi MD5 Cache bật hoặc chuỗi không khớp (trước đó im lặng sinh file hỏng).
   - **Polyfills → Async Functions: ON** (mặc định). Gói game được chèn vào vị trí thẻ `<script src="src/polyfills.bundle.js">`; tắt hết các mục Polyfills thì Cocos không sinh thẻ này và builder báo lỗi.
   - **Enable Splash: ON**. Splash của base đã tối giản (không logo, nền màu, 500 ms; docs/04 §8).
   - Debug OFF, Source Maps OFF, Main Bundle Compression = Merge All JSON, Native Code Bundle = Wasm, Mangle Engine Internal Properties ON (sau khi bật thì chơi thử toàn bộ game).
   - Không dùng vConsole và không tạo `build-templates/web-mobile/index.ejs` custom.
3. Phần **playable-ads-builder**. `panel.ts` vẽ các field link store, nén ảnh/audio và chip network; riêng Output Path do Cocos tự vẽ từ options trong `builder.ts`:
   - **iOS Store Link / Android Store Link**: bắt buộc với các kênh mở store bằng chính link này (AppLovin, Unity, MRAID, Chartboost, InMobi) và Video. Trước khi đóng gói, `checkStoreLinks` (`source/channels.ts`) kiểm tra:
     - thiếu cả hai link mà có một trong các kênh trên: `console.error` đỏ trong Console, **vẫn đóng gói** (file ra chạy được nhưng CTA không mở store), nên phải đọc Console trước khi gửi;
     - thiếu một link: chỉ `console.warn`, máy của hệ thiếu link được đưa sang store còn lại;
     - chỉ chọn kênh mở store qua API của mạng mà thiếu cả hai link: chỉ cảnh báo, vì link ở các kênh này chỉ là phương án dự phòng.
   - **Image Compression**: `none` / `lossless` / `lossy` (mặc định lossy). **Quality** (mặc định 80) chỉ áp dụng khi chọn lossy.
   - **Compress Audio** (mặc định bật). **Audio Bitrate** 8–320 kbps (mặc định 64).
   - **Ad Channels**: bấm chip để chọn. Có 24 chip: 23 network + `Video`.
   - **Output Path**: để trống thì xuất ra `<build dest>/../playable/<Name>`, tức `build/playable/<Name>/` khi Build Path là `build/` mặc định (đã gitignore cùng `build/`). Điền đường dẫn tương đối thì tính theo thư mục project (giống Size Inspector).
4. Bấm Build. Console in log `[playable-ads-builder]` cùng dung lượng từng file (MB).
   - Trước khi Cocos build, hook `onBeforeBuild` **xoá thư mục `build/<outputName>`** (web-mobile). Lý do: Cocos không dọn file cũ trong thư mục này, asset của lần build trước (anim, font, ảnh đã đổi tên) còn nằm lại và bị gói vào HTML/zip. Đừng để file tay trong thư mục này.
   - Base không dùng auto-atlas: Creator 3.8.8 gói cả atlas lẫn ảnh gốc của sprite được scene tham chiếu trực tiếp (docs/04 §6). Build xong, nếu `assets/main/native/` có cả ảnh atlas (tên 9 ký tự) lẫn PNG uuid đầy đủ của cùng sprite là đang dính lỗi này.
   - Builder **không** kiểm tra giới hạn dung lượng.
   - Nếu nén ảnh (sharp) hoặc nén audio (ffmpeg) lỗi, builder chỉ `console.warn` và giữ file gốc; build vẫn báo thành công. Phải đọc Console mới biết.
   - Nếu bước đóng gói lỗi hẳn (`throwError = true`) thì cả bản build Cocos báo thất bại.

Cấu hình (trừ Output Path) lưu qua `Editor.Profile.setProject` vào `settings/v2/packages/playable-ads-builder.json`. File này đã commit ở f279908: nó bật sẵn AppLovin, Facebook, Google, IronSource, Mintegral, Moloco, TikTok, Unity, Video và chưa có store link. Mỗi dự án nên commit file này. Bộ network trên cũng là bộ team hay dùng ở các dự án khác.

**Âm thanh**: builder đổi đuôi file audio không phải mp3 (.wav, .ogg…) thành `.mp3` trong zip, trong khi Cocos vẫn yêu cầu đuôi gốc. Vì vậy nhiều khả năng file sẽ không được tìm thấy. **Hãy dùng `.mp3` cho mọi audio trong `assets/`.**

## 3. File xuất ra

| Dạng | Network | Nội dung |
|---|---|---|
| 1 file HTML (base122) | AppLovin, Unity, MRAID, Chartboost, InMobi, IronSource, Moloco, Snapchat, PureHTML, Video | `<Channel>_<Name>.html` |
| Zip + `zip.js` riêng | Facebook, Google, Mintegral | `index.html`, `zip.js` |
| Zip + `config.json` | TikTok, OceanEngine, Pangle | `{"playable_orientation":0,"playable_languages":[…]}` |
| Zip + `config.json` | Kuaishou, Kwai | `{name:'playable', version:'0.0.1', config:{playable_orientation:0}}` |
| Zip + `config.json` | Tencent | `{"name":"Playable","version":"0.0.1","config":{"play_direction":0}}` |
| Zip + `config.json` | BIGO | `{ "orientation": 0 }` |
| Zip chỉ có `index.html` | Vungle, Liftoff, MyTarget | |
| Zip Luna | UnityPlayworks | `source.html`, `luna.json`, `playground.json` (không có index.html) |

Mặc định mọi file trên nằm trong `build/playable/<Name>/`. Size Inspector đọc cùng thư mục này.

Tên file Mintegral được lọc ký tự đặc biệt (chỉ giữ `[a-zA-Z0-9_]`). Hướng màn hình và ngôn ngữ trong `config.json` / `luna.json` bị hard-code trong `packager.ts`.

`Video_<Name>.html` là bản Unity có chèn thêm `window.checkVideo=function(){}`. Lưu ý: trong bản Video, `PlayableSDK.channel` vẫn là `"Unity"`.

## 4. Runtime trong quảng cáo

1. `window.load` → `__launcher.initialize()` giải nén zip vào `window.__res` (một Map trong bộ nhớ).
2. Chạy lần lượt `src/polyfills.bundle.js`, `src/system.bundle.js`, `BingoEngine.js`, `PlayableSDK.js` (`PlayableSDK.js` tạo ra `window.PlayableSDK`).
3. `BingoEngine.init()` hook các đường tải tài nguyên để phục vụ từ `__res`:
   - `script.src`;
   - `XMLHttpRequest`;
   - `fetch` (chỉ .wasm/.bin);
   - downloader ảnh, font, video của Cocos.
4. `PlayableSDK.game_start()`: khởi tạo riêng theo network, rồi `System.import('./index.js')` (Cocos boot), rồi `game_ready()`.
   - Nhóm MRAID: chờ mraid `ready` và quảng cáo hiển thị (viewable) mới boot. Không có mraid thì boot ngay.
   - IronSource: chờ dapi ready + viewable (chạy ngay nếu mở bằng `file:`).
   - Tencent: tạo `window._gdtUnSdk`.
5. Ảnh đã nén WebP vẫn giữ tên `.png`/`.jpg`. BingoEngine đoán định dạng từ đầu chuỗi base64.

## 5. Hành vi từng network

| Network | Dạng | `<base href>` | `download()` | `game_end()` | Pause/Mute gửi về game |
|---|---|---|---|---|---|
| AppLovin, Unity | HTML | không | `mraid.open(url theo OS)`, fallback `window.open` | chỉ log | mraid `viewableChange` → pause/resume; `audioVolumeChange` → mute/unmute |
| MRAID, Chartboost | HTML | có | như AppLovin | chỉ log | như AppLovin |
| InMobi | HTML | có | `FbPlayableAd.onCTAClick()` (nếu có) **rồi** `mraid.open` (có thể mở 2 lần) | chỉ log | như MRAID |
| IronSource | HTML | không | `dapi.openStoreUrl()` | chỉ log | dapi `viewableChange` / `audioVolumeChange` |
| Moloco | HTML | không | `FbPlayableAd.onCTAClick()` | chỉ log | không |
| Snapchat | HTML | có | `snapchatCta()` | chỉ log | không |
| PureHTML | HTML | có | **chỉ log, CTA không làm gì** | chỉ log | không |
| Facebook | zip + zip.js | không | `FbPlayableAd.onCTAClick()` | chỉ log | không |
| Google | zip + zip.js | không | `ExitApi.exit()` | chỉ log | không |
| Mintegral | zip + zip.js | không | `window.install()` | `window.gameEnd()` | không |
| TikTok, OceanEngine, Pangle | zip | không | `window.openAppStore()` | chỉ log | không |
| Kuaishou, Kwai | zip | có | `playableSDK.openAppStore()` | `sendEvent(AD_TRY_PLAY_GAME_END)` | không |
| Tencent | zip | có | `_gdtUnSdk.playAble.onClick()` | chỉ log | không |
| BIGO | zip | có | `BGY_MRAID.open()` | `BGY_MRAID.gameEnd()` | không |
| Vungle, Liftoff | zip | có | `parent.postMessage("download","*")` | `postMessage("complete")` | window `ad-event-pause` / `ad-event-resume` |
| MyTarget | zip | có | `MTRG.onCTAClick()` → `FbPlayableAd` → `window.open` | chỉ log | không |
| UnityPlayworks | zip Luna | có | `platformCTACall()` / `Luna…InstallFullGame()` | `platformGameEnded()` (1 lần) | window `luna:*` |

Script SDK mà builder chèn vào `<head>`:
- Unity, MRAID: `mraid.js`.
- Google: `exitapi.js` + meta `ad.orientation`.
- TikTok, Pangle, OceanEngine: `playable-sdk.js` (ibytedtos).
- Kuaishou, Kwai: `playable-sdk.js` (yximgs).
- Tencent: `unsdk.js`.
- BIGO: `bgy-mraid-sdk.js`.
- IronSource: script khởi tạo dapi viết inline.
- UnityPlayworks: Luna js-sdk v0.0.10.

Builder cũng chèn hàm `bingoPlayableApiDemo()` vào `<head>` cho mọi network trừ PureHTML. Không có code nào gọi hàm này; nhiều khả năng nó chỉ để công cụ kiểm duyệt của network tìm thấy chuỗi API CTA ở dạng chữ thường.

## 6. Những gì game phải làm

| Bắt buộc | Hiện trạng trong base |
|---|---|
| `PlayableSDK.download()` mỗi lần bấm CTA | ✅ `GameController.redirectToStore()` |
| `PlayableSDK.game_end()` **khi game kết thúc / hiện endcard** (Mintegral, Vungle, Liftoff, BIGO, Kuaishou/Kwai và UnityPlayworks có xử lý) | ✅ `gc.gameEnd()` được gọi trong `ui.onWin()`/`onLose()`, chỉ gửi 1 lần. Nếu người chơi bấm Install giữa game thì nó được gửi ngay lúc đó. |
| Tôn trọng mute/pause của network (`onMute`, `onUnmute`, `onPause`, `onResume`) | Không đăng ký (chủ ý, giữ logic cũ, xem docs/05 P0-2). SoundManager tự mute khi trang bị ẩn và bật lại khi trang hiện. Bấm CTA thì `sm.stopAll()` tắt hết âm thanh tới hết phiên. |
| Guard khi `PlayableSDK` không tồn tại (preview, web-mobile thô) | ✅ kiểm tra `typeof PlayableSDK`, lỗi từ SDK được `console.warn` |

Không gọi `game_start()` / `game_ready()`: launcher tự gọi.

## 7. Giới hạn dung lượng và tối ưu

Builder và size-inspector **không** chứa bảng giới hạn dung lượng (Ply Preview có bảng riêng, xem cuối mục này). Các con số thường gặp dưới đây là kiến thức bên ngoài code, cần kiểm tra lại tài liệu từng network:
- AppLovin, Unity, IronSource, Moloco: khoảng 5 MB (1 file HTML).
- Facebook: 2 MB nếu 1 file HTML, 5 MB nếu zip.
- Google, Mintegral, TikTok/Pangle, Vungle: khoảng 5 MB zip.

**Playable Size Inspector** (`extensions/playable-size-inspector`, v0.4.0, giao diện tiếng Việt). Mở bằng menu **Tools → Playable Size Inspector**. Lần đầu mở project, tool tự bật sau 4 s.
- **1 Tổng quan**:
  - dung lượng build;
  - xu hướng 30 build gần nhất;
  - kích thước thật của file xuất cho từng network;
  - danh sách "Việc nên làm" xếp theo số byte tiết kiệm được sau zip.
- **2 Tìm chỗ nặng**: xem byte nằm ở đâu, trong build web-mobile hoặc trong HTML cuối (đọc file xuất thật, chưa có thì mô phỏng builder).
- **3 Tối ưu**:
  - **Ảnh**: bật Texture Compress preset (ví dụ `PNG80`).
  - **Âm thanh**: nén MP3, giữ nguyên uuid, có cắt và fade.
  - **Model 3D**: Mesh Compress / Simplify.
  - **Module engine**: tắt module không dùng (Feature Cropping).
- Mọi thay đổi đều ghi vào **Lịch sử**, có thể **Hoàn tác** (lưu trong `temp/`, chỉ trên máy hiện tại).
- CLI:
  - `node extensions/playable-size-inspector/cli/selftest.js`: chỉ đọc, an toàn.
  - `node extensions/playable-size-inspector/cli/set-texture-compress.js assets/3.Sprites --preset PNG80`: ghi `.meta` trực tiếp, không vào Lịch sử. Preset duy nhất của project là `PNG80`; ví dụ `SingleHTML` trong README của tool không tồn tại ở đây.

**Ply Preview** (`extensions/ply-preview`). Mở bằng menu **Tools → Ply Preview**. Dùng để chơi thử từng file đã đóng gói trước khi gửi:
- chạy trong khung điện thoại giả lập; mở được trên điện thoại thật qua QR, vì tool chạy trên server preview của Cocos ở `/ply-preview/`;
- giả lập API của từng network (mraid, dapi, ExitApi, FbPlayableAd, install, openAppStore…) và ghi lại CTA ở chạm thứ mấy, `game_end`, lỗi JS, request ra ngoài;
- so dung lượng với giới hạn từng kênh (5.000.000 B mặc định; Facebook HTML đơn 2 MB, zip ≤ 100 file; Google ≤ 512 file);
- kiểm store link iOS/Android;
- ghi kết quả duyệt bản vào `ply-preview-review.json` trong thư mục tổng.

Mục "Preview scene đang mở" chạy scene hiện tại với PlayableSDK giả, chưa cần build. Máy không có Cocos dùng `node extensions/ply-preview/cli.js <thư mục> --lan --open`. Chi tiết trong README của extension.

Thứ tự tối ưu nên làm:
1. Build release với các tuỳ chọn ở §2.
2. Xem "Việc nên làm".
3. Tắt module engine không dùng. Cân nhắc đổi physics-ammo sang builtin.
4. Bật nén ảnh, thu nhỏ ảnh ≥ 100 KB. Không dùng auto-atlas (ảnh vào build hai lần, docs/04 §6).
5. Hạ chất lượng export của builder: WebP q75, audio 48 kbps.
6. Cắt nhạc dài thành vòng lặp khoảng 15 s.
7. Nén model.
8. Build lại và so sánh.

## 8. README.md (hậu xử lý bản Unity bằng tay)

`README.md` ở gốc mô tả 2 bước sửa tay file HTML của Unity:
1. **Thay đoạn bootstrap `__adapter_unzip` bằng `waitForRealVisible`.** Đoạn này thuộc output của extension khác, **playable-ads-adapter** (`window.__adapter_zip__`), không phải playable-ads-builder. Output của builder hiện tại không chứa `__adapter_unzip`, nên bước này **không áp dụng**. Builder đã tự chờ `mraid ready` + viewable cho Unity, nhưng **không** kiểm tra `document.visibilityState` hay `innerWidth/innerHeight > 0` như `waitForRealVisible`.
2. **Thêm link store dạng comment HTML vào `<head>`.** Việc này **chưa tự động**. Builder chạy html-minifier với `removeComments: true`, nên muốn tự động thì phải chèn comment **sau** bước minify trong `buildChannelHtml` (`playable-build.ts`).

## 9. Lệch phiên bản builder giữa các dự án

Mỗi dự án mang một bản copy riêng của `extensions/playable-ads-builder`, nên các bản này dễ lệch nhau theo thời gian. Coi **bản trong base là nguồn chuẩn**. Trước khi chép builder từ dự án khác sang (hoặc ngược lại), so sánh thư mục `source/` của hai bên rồi mới ghi đè.

Lịch sử hợp nhất:
1. Bỏ `<base href="https://localhost/">` cho AppLovin, IronSource, Unity, Moloco (AppLovin từng từ chối với lỗi "external requests"). **Đã đưa vào base ngày 2026-10-27.**
2. Giữ nguyên file mp3 gốc nếu nó đã nhỏ hơn bản nén lại: có trong một bản builder mới hơn của team, base chưa có.
3. Chip Video: có trong base, một số bản builder ở dự án khác chưa có.
