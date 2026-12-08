# Ply Preview

Xem thử playable trong khung điện thoại giả lập, kiểu Luna preview. Dành cho cả dev và UA:
- mở thư mục tổng chứa các bản, bấm bản nào thì bản đó chạy trong màn hình điện thoại, kèm bảng kiểm tra và nhật ký sự kiện;
- mở trên điện thoại thật qua mã QR, giống QR preview của Cocos;
- chạy thử scene đang mở trong Cocos với SDK giả, chưa cần build;
- chỉnh biến của game ngay trên preview (tab **Biến**, giống bảng biến của Luna), không cần sửa scene.

Không cần `npm install`.

## Cách mở

### Trong Cocos Creator (mọi dự án copy từ base)

1. Extension nằm sẵn trong `extensions/ply-preview`. Lần đầu bật trong **Extension Manager → Project** nếu đang tắt. Dự án cũ thì copy nguyên thư mục này vào `extensions/` rồi bật.
2. Nút **Ply Preview** trên thanh công cụ trên cùng của Creator (ở giữa, ngay cạnh cụm nút preview ▶): bấm là mở Ply Preview trên trình duyệt, chạy luôn scene đang mở. Nút dùng điểm mở rộng `contributions.toolbar` của Creator (không có trong tài liệu chính thức, đã thấy ở 3.8.6 và 3.8.8); bản Creator nào không hỗ trợ thì không có nút, dùng menu bên dưới.
3. Menu **Tools → Ply Preview** mở panel. Panel có:
   - **Mở Ply Preview**: mở trình duyệt máy tính ở `http://127.0.0.1:7456/ply-preview/`. Mở ra là **chạy luôn scene đang mở** trong khung điện thoại (PlayableSDK giả, bấm CTA hiện thông báo thay vì mở store). Mục đích chính là test trước khi build.
   - **Chạy lại scene**: gọi lệnh "Refresh devices" của Cocos. Mọi máy đang xem preview, kể cả điện thoại, tải lại cùng lúc. Lưu scene thì preview cũng tự tải lại (cài đặt Auto Refresh của Cocos).
   - **Đổi thư mục / Quét lại**: thư mục tổng (các bản đã build) mặc định là `build/playable` của dự án. Thư mục đã chọn được nhớ ở `local/ply-preview.json` (đã gitignore).
   - **QR**: một mã mở Ply Preview trên điện thoại cùng Wi-Fi. Điện thoại chạy luôn scene đang mở; bấm ‹ ở góc trái trên để về danh sách chọn bản đã build (hoặc chỉnh biến).

**Gửi cho máy khác cùng mạng:**
- Panel mở trình duyệt bằng link IP LAN của máy (ví dụ `http://192.168.x.x:7456/ply-preview/`), nên copy thanh địa chỉ gửi đi là máy khác mở được.
- Hộp QR chỉ có một mã và một nút **Copy link** (link kèm `#<id>`: máy tính khác mở là vào đúng bản đang xem; điện thoại thì hiện danh sách để chạm chọn).
- Đừng gửi link `127.0.0.1`: link đó chỉ mở được trên chính máy đang chạy Cocos.
- Mở bằng IP LAN trên chính máy này vẫn dùng đủ chức năng như `127.0.0.1` (kể cả Đổi thư mục).
- Máy khác không vào được thì cho phép Cocos Creator qua Windows Firewall ở mạng Private.

Ply Preview chạy **trên chính server preview của Cocos** (cùng cổng 7456, dưới đường dẫn `/ply-preview/`), qua `contributions.server` của extension. Điện thoại vào được giống như khi quét QR preview của Cocos, không cần chạy thêm lệnh nào. Nếu một bản Creator không nhận route này, extension tự mở server riêng ở cổng 7720 trở lên, và panel ghi rõ điều đó.

### Không có Cocos (UA, máy chỉ có file build)

- **Windows:** bấm đúp `ply-preview.cmd`, hoặc kéo thả thư mục tổng vào file này. Lệnh này mở cho mạng LAN (có QR), và lần đầu Windows có thể hỏi cho phép Node qua tường lửa.
- **Terminal:**

```bash
node extensions/ply-preview/cli.js "đường/dẫn/thư/mục/tổng" --lan --open
```

| Tham số | Ý nghĩa |
|---|---|
| `thư mục` | Thư mục tổng. Mặc định: `./build/playable`, rồi `build/playable` của dự án chứa extension, rồi thư mục hiện tại |
| `--port` | Cổng HTTP, mặc định 7700. Cổng bận thì tự thử cổng kế tiếp |
| `--lan` | Cho điện thoại / máy khác cùng mạng truy cập (QR trong giao diện) |
| `--open` | Tự mở trình duyệt |

Cần Node.js 18 trở lên. Chạy độc lập thì không có mục "Preview scene" (mục này cần editor).

## Thư mục tổng

**Đổi thư mục** (cột trái) mở hộp chọn:
- mỗi thư mục con ghi số bản build bên trong (đếm nhanh tới 3 cấp). Thư mục có bản lên đầu, thư mục hệ thống (`library`, `temp`, `assets`…) xuống cuối;
- bấm tên để mở thư mục, bấm **Chọn** ở cuối dòng để chọn luôn;
- đường dẫn phía trên bấm được từng đoạn;
- gợi ý nhanh: `build/playable` của project, `build`, thư mục project và 5 thư mục chọn gần đây;
- trong Cocos có nút **Hộp thoại Windows…** mở hộp chọn thư mục của hệ điều hành. Hộp thoại có thể nằm sau cửa sổ trình duyệt.

Tool quét tối đa 6 cấp thư mục con và nhận 3 dạng:

| Dạng | Nhận khi |
|---|---|
| HTML đơn | `*.html` có dấu hiệu playable (`window.__zip`, `__adapter_zip__`, `PlayableSDK`, `System.import`, `GameCanvas`, `<canvas`) |
| Zip | `*.zip` có `index.html`, hoặc có một file `.html` ở gốc (ví dụ zip Mintegral chỉ chứa `<Name>.html`) |
| Thư mục | Có `index.html`, và tên thư mục có tên kênh hoặc `index.html` là trang game. Dung lượng tính theo ước lượng khi nén zip, vì network nhận thư mục dạng zip |

Bỏ qua: `node_modules`, `.git`, `library`, `temp`, `local`, `profiles`, `web-mobile`, `web-desktop`, `settings`, `assets`, `extensions`. Zip không có trang HTML thì hiện trong mục cảnh báo.

**Kênh** lấy từ tên file hoặc thư mục, không phân biệt hoa thường. Ưu tiên phần đầu hoặc cuối tên: `AppLovin_X.html`, `X_AppLovin.html`, `X_Tiktok/`. Phần tên còn lại là **tên version**. Các file cùng thư mục và cùng version được gom thành một bản, mỗi kênh là một chip. Output của `playable-ads-builder` (`build/playable/<Name>/<Channel>_<Name>.html|zip`) đã đúng quy ước này.

Kênh nhận được: AppLovin, Unity, Google, Facebook, IronSource, Mintegral, Moloco, TikTok, Liftoff, Vungle, MRAID, Chartboost, InMobi, Snapchat, PureHTML, Video, OceanEngine, Pangle, Kuaishou, Kwai, Tencent, BIGO, MyTarget, UnityPlayworks.

**Tự cập nhật khi build xong.** Tool theo dõi thư mục tổng. Có file mới, file đổi hoặc bị xoá thì khoảng 2 đến 4 giây sau danh sách tự cập nhật, không cần bấm Quét lại. Nếu bản đang mở vừa được build lại, nó tự chạy lại.
- Builder ghi nhiều file liên tiếp, nên tool đợi thư mục yên 1,5 giây rồi mới quét.
- File `ply-preview-review.json` do tool tự ghi nên không tính là thay đổi.
- Nơi không theo dõi được (Linux với Node cũ, ổ mạng lỗi), tool quét lại 5 giây một lần, và chỉ quét khi đang có trang Ply Preview mở.

File không có tên kênh (ví dụ `single-file-3x.html` của adapter ppgee) được giả lập như AppLovin. Đổi kênh bằng ô **Giả lập kênh** cạnh tên bản; lựa chọn được nhớ theo từng file. File loại này thiếu lớp vỏ network, nên shim đặt sẵn `redirectStore`, `setStoreUrl` và `onGameEnd` để vẫn bắt được CTA và game end.

## Giao diện

- **Cột trái:**
  - danh sách bản, tìm kiếm (theo tên, kênh, viết tắt), sắp xếp, lọc trạng thái duyệt;
  - mỗi bản ghi trạng thái duyệt bằng chữ, mỗi kênh một ô kèm dung lượng;
  - ô đỏ (ghi "vượt") là vượt giới hạn, ô vàng (ghi "sát") là trên 90% giới hạn;
  - trong Cocos, đầu danh sách có mục **Preview scene đang mở**.
- **Giữa:**
  - **Điện thoại / Desktop**:
    - *Điện thoại*: game chạy trong khung máy giả lập. Chuột thành cảm ứng, đổi user agent và DPR theo máy.
    - *Desktop*: bỏ khung, game chiếm hết vùng chơi và co giãn theo cửa sổ. Không giả lập, chuột như trình duyệt máy tính.
  - Ở chế độ Điện thoại có thêm:
    - máy giả lập, Xoay, Tai thỏ;
    - độ nét: mặc định "DPR theo máy", lấy ratio của thiết bị;
    - thu phóng.
  - Nút Chơi lại, Tắt tiếng, Ẩn app, Tab mới, QR.
  - **Máy giả lập**, gom theo nhóm:
    - *Điện thoại đã kết nối*: máy thật vừa mở Ply Preview qua QR tự gửi kích thước màn hình, DPR, số điểm chạm và safe-area về tool;
    - *Mẫu của Ply Preview* (72 mẫu, chia nhóm: iPhone, iPad, Samsung, Google Pixel, Xiaomi · OPPO · vivo · khác,
      màn gập · tablet Android, và nhóm *Theo tỉ lệ màn hình* từ 1:1, 4:3 tới 22:9). Máy cùng thông số màn hình gộp một dòng.
      Số liệu Android là giá trị mặc định của máy; thêm / sửa mẫu ở mảng `DEVICES` đầu `public/app.js`.
  - **Chụp** (thanh dưới): lưu ảnh PNG của game, đúng độ phân giải canvas. Tên file gồm tên bản, kênh, máy và giờ.
    - Với Cocos, ảnh được chụp ngay sau khi vẽ xong một khung, nên vẫn có hình dù WebGL không giữ buffer.
    - Engine khác có thể ra ảnh đen; khi đó nhật ký sẽ báo.
  - **Với game Cocos**, thanh dưới có thêm nút giống toolbar preview của editor:
    - **FPS** (bảng thống kê);
    - **Tạm dừng / Chạy tiếp**;
    - **Bước** (chạy 1 frame khi đang dừng);
    - frame rate 60/30.
  - `alert` / `confirm` / `prompt` của game (ví dụ `GameController` gọi `alert` khi preview) được ghi vào nhật ký thay vì hiện hộp thoại chặn khung.
- **Cột phải**, hai tab (tab đang chọn được nhớ cho lần mở sau). Kéo mép trái của cột để đổi độ rộng (300 đến 1000 px, tool nhớ lại; bấm đúp vào mép để về mặc định), giống cột trái:
  - **Kiểm tra** (mở sẵn):
    - dòng kết luận ĐẠT / CẦN XEM / LỖI / ĐANG CHỜ (mức xấu nhất máy chấm được);
    - danh sách kiểm tra: mục có vấn đề ở trên kèm "Cần làm", các mục đạt gom một dòng (bấm "xem" để mở);
    - **Duyệt bản**: nút Đạt / Cần sửa / Loại và ghi chú;
    - **Nhật ký** (lọc, Copy): cao ít nhất nửa màn hình và chiếm hết phần còn lại của cột. Nút **Mở rộng** cho Nhật ký chiếm cả cột (ẩn Kiểm tra, Duyệt bản, Thông tin), bấm lại để thu nhỏ;
    - **Thông tin**: mặc định thu gọn thành một dòng (kênh · dạng · engine · màn hình), bấm để mở. Bên trong có phần "Cocos thấy":
      - `cc.sys`: OS, mobile, trình duyệt, ngôn ngữ;
      - `cc.view`: visible / design / frame size, scale;
      - DPR mà Cocos dùng (`cc.screen`; Cocos 3.8 giới hạn ở 2);
      - safe area, GPU, WebGL.

      Điện thoại mở qua QR cũng gửi phần này về, và nhật ký trên máy tính ghi lại.
  - **Biến** (chỉ với Preview scene): bảng chỉnh biến, xem mục dưới. Tab có số biến và một chấm báo khi có biến khác giá trị trong scene.
- **Trên điện thoại:**
  - chỉ còn danh sách, có chip lọc trạng thái duyệt;
  - mục **Biến của scene** (ngay dưới bộ lọc) chỉnh được biến `@plyVar`, ví dụ chọn level, rồi bấm **Chạy scene** để chơi với giá trị mới. Danh sách biến lấy từ lần chạy scene gần nhất (trên máy tính hoặc điện thoại), nên cần chạy scene ít nhất một lần sau khi thêm hoặc đổi biến;
  - mỗi kênh là một ô ghi tên đầy đủ; chạm vào để chơi toàn màn hình, nút ‹ ở góc trên trái để quay lại;
  - CTA, game end và lỗi hiện thành toast ở mép trên;
  - muốn ép kiểu giao diện thì thêm `?ui=phone` hoặc `?ui=desktop` vào URL danh sách.

**Dung lượng theo loại** (cuối mục Thông tin, chỉ với bản đã build): chia theo Engine, Ảnh, Âm thanh, Script, Dữ liệu, Font, HTML / CSS, kèm 6 file lớn nhất. Dùng để biết phải cắt gì khi bản vượt giới hạn.

| Dạng bản | Cách tính |
|---|---|
| HTML đơn của `playable-ads-builder` (`window.__zip`, base122 / base64) | giải mã gói zip nhúng, quy đổi theo dung lượng thật trong file; phần còn lại là vỏ HTML + launcher |
| Zip | dung lượng đã nén của từng file. HTML / JS lớn bên trong chứa gói `window.__zip` (bản Facebook, Google, TikTok…) thì phân tích tiếp |
| Thư mục | kích thước file chưa nén (network nhận bản nén zip, nhỏ hơn) |
| HTML đơn của builder khác | ước tính theo dữ liệu nhúng dạng `data:...;base64`; phần còn lại tính là script / HTML. Không tách được thì ghi rõ |

**Báo cáo** (nút cạnh Quét lại):
- mở ở tab mới một bảng mọi file trong thư mục tổng: bản, kênh, file, dung lượng / giới hạn, trạng thái dung lượng, duyệt, ghi chú, lúc duyệt, kết quả máy chấm và vấn đề;
- cột máy chấm chỉ có với bản đã mở trong phiên này;
- nút **Tải CSV** (UTF-8, mở được bằng Excel); trang in được.

Phím tắt (dùng được cả khi đang chạm trong game):
- `↑` `↓` đổi bản, `[` `]` đổi kênh;
- `F5` tải lại trang như mọi trang web: quét lại thư mục, chạy lại bản / scene đang mở từ đầu, và **biến ở tab Biến về giá
  trị của scene**. `R` chỉ chơi lại (giữ biến đang chỉnh);
- `R` chơi lại, `M` tắt tiếng, `H` ẩn app, `O` xoay, `D` đổi Điện thoại / Desktop, `S` chụp ảnh, `T` mở tab mới, `Q` mở hộp QR, `L` mở rộng / thu nhỏ Nhật ký;
- game Cocos: `Space` tạm dừng / chạy tiếp, `N` chạy từng frame khi đang tạm dừng (giữ phím để chạy liên tục), `F` bật / tắt bảng FPS;
- phím tắt không chạy khi đang gõ trong ô nhập, và chỉ có tác dụng khi nút tương ứng đang hiện. Phím của mỗi nút ghi nhỏ ngay trên nút (thuộc tính `data-key` trong `index.html`), tooltip cũng có.

## Tab Biến (PlyVars)

Chỉnh biến của game trên preview, giống Luna playground: đổi thời gian, số chạm ra store, bật tắt nhạc… rồi chơi lại ngay, kể cả trên điện thoại qua QR. Không sửa scene; bản build vẫn dùng giá trị lưu trong scene.

**Đánh dấu biến** bằng `@plyVar(title, order, section)` từ `assets/7.Scripts/Tool/PlyVars.ts` (có sẵn trong base; dự án cũ thì copy file này kèm `.meta`). Đặt **ngay trên** `@property`:

```ts
import { _decorator, CCInteger, Component, Enum } from 'cc';
import { plySection, plyVar } from '../Tool/PlyVars';
const { ccclass, property } = _decorator;

enum PlayMode { CompleteCount, Timer }
Enum(PlayMode);

@ccclass('LevelController')
@plySection('GameSetting', 1)            // section chung cho biến của class này (thứ tự 1)
export class LevelController extends Component {
    @plyVar('Playable Mode', 1)
    @property({ type: Enum(PlayMode) })
    mode = PlayMode.CompleteCount;

    @plyVar('Timer', 2)
    @property({ type: CCInteger, range: [10, 120, 5], slide: true })
    timer = 60;

    @plyVar('BGM', 1, 'SoundSetting')     // section riêng cho biến này
    @property
    bgm = true;
}
```

- Kiểu, enum, `range`/`slide`, `tooltip` lấy từ `@property`, không khai lại. Số nguyên phải là `CCInteger` (không thì là số thực). Bảng vẽ:

  | Kiểu `@property` | Ô chỉnh |
  |---|---|
  | `boolean` | công tắc (toggle) On / Off |
  | `Enum(X)` | danh sách chọn |
  | `CCInteger`, `CCFloat`, `number` | ô số; có `range` + `slide: true` thì thêm thanh trượt |
  | `string` | ô chữ (`multiline: true` thì nhiều dòng) |
  | `Color` | bảng màu (giữ alpha của giá trị gốc) |
  | `Vec2`, `Vec3`, `Vec4` | ô x, y, z, w |

  Kiểu khác (node, prefab, sprite, mảng…) hiện là "chưa chỉnh được".
- Section theo thứ tự: tham số thứ 3 của `@plyVar`, rồi `@plySection` của class, rồi `group` của `@property`, cuối cùng là tên class. Thứ tự section lấy từ `@plySection(name, order)` cùng tên.
- **Sửa xong khoảng 1 giây thì scene chạy lại** với giá trị mới. Giá trị được gán **trước `onLoad`** cho mọi instance của class: component có sẵn trong scene, và object sinh sau (pool, `instantiate`, `addComponent`). Code game đọc biến trong `onLoad` / `start` hoặc mỗi frame là nhận được.
- `@plyVar('Tint', 5, 'Look', { live: true })`: biến **live** đổi ngay trên instance đang chạy, không chạy lại scene. Chỉ dùng cho biến mà code đọc liên tục (mỗi frame). `{ hint: '...' }` thay cho tooltip.
- Giá trị đang chỉnh nằm trong bộ nhớ của server tool, nên mọi máy đang mở preview, kể cả điện thoại qua QR, chạy cùng giá trị. Giá trị chỉ sống trong phiên: mở lại tool, tải lại trang (F5) hoặc tắt Cocos mở lại thì mọi biến về giá trị trong scene (không lưu ra file). Ô đã đổi có chấm xanh và nút ↺ (về giá trị trong scene). **Reset tất cả** đưa mọi biến về giá trị trong scene; **Chạy lại** chạy lại scene ngay.
- **Khi build:** `PREVIEW` là `false`, decorator thành hàm rỗng và phần còn lại của PlyVars bị loại khỏi bundle. Game chạy đúng giá trị lưu trong scene. Đã kiểm bằng một bản build release web-mobile và file AppLovin đóng gói (2026-11-18):
  - module PlyVars chỉ còn khoảng 400 byte;
  - mỗi `@plyVar` còn một lời gọi hàm rỗng kèm tên biến (khoảng 12 byte cộng độ dài tên); order, section và options bị bỏ hẳn;
  - giá trị chèn vào `__PLY_CFG.vars` không có tác dụng;
  - thuộc tính `@property` giữ nguyên.
- **Nên viết có ngoặc:** `@plyVar()`, `@plyVar('Timer')`, `@plySection('GameSetting')`. Lỡ viết thiếu ngoặc thì field và class vẫn đúng, cả khi preview lẫn trong bản build:
  - `@plyVar` được coi như `@plyVar()`;
  - `@plySection` bị bỏ qua vì thiếu tên section; khi preview, console có cảnh báo.

  IDE vẫn báo lỗi kiểu ở chỗ viết thiếu ngoặc.

Giới hạn:
- Muốn bản build dùng giá trị mới thì phải sửa trong scene/prefab (nút xuất giá trị vào scene chưa có).
- Lớp con override `onLoad` mà không gọi `super.onLoad()`: chỉ instance có sẵn trong scene lúc chạy mới nhận giá trị; instance sinh sau (pool) thì không.
- Không chép biến ra biến cấp module hay `static` trước `onLoad`: giá trị gán sau sẽ không tới đó.

## Giả lập

Server chèn shim (`public/shim.js`) vào ngay sau `<head>` của playable, chạy trước mọi script khác. File gốc trên đĩa không bị sửa.

| Kênh | API giả lập | CTA ghi khi gọi |
|---|---|---|
| AppLovin, Unity, MRAID, Chartboost, InMobi, Video, IronSource | `mraid` (`loading` → `ready`, viewable, audioVolumeChange) | `mraid.open(url)` |
| AppLovin | `ALPlayableAnalytics.trackEvent` | (ghi vào nhật ký) |
| Google | `ExitApi` | `ExitApi.exit()` |
| Facebook, Moloco | `FbPlayableAd` | `FbPlayableAd.onCTAClick()` |
| Mintegral | `install`, `gameReady` (gọi lại `gameStart`), `gameEnd` | `install()` |
| TikTok, Pangle, OceanEngine | `openAppStore`, `playableSDK` | `openAppStore()`, `playableSDK.openAppStore()` |
| IronSource | `dapi` | `dapi.openStoreUrl()` |
| Liftoff, Vungle | (khung ngoài nhận `postMessage('download')`) | `postMessage(download)` |
| Preview scene | `PlayableSDK` giả | `PlayableSDK.download()` |
| Mọi kênh | `window.open` không mở tab thật | `window.open(url)` |

Thẻ script của SDK network (`mraid.js`, `exitapi.js`, `playable-sdk.js`…) được thay bằng bản giả lập, nhật ký ghi rõ những thẻ đã thay. Script ngoài khác giữ nguyên, nên sẽ bị báo là request ngoài.

- **Chế độ điện thoại** (mặc định):
  - đổi `navigator.userAgent` theo thiết bị. PlayableSDK chọn store link theo hệ điều hành, nên đổi giữa iPhone và Pixel là kiểm được cả hai link;
  - đặt `devicePixelRatio` (Cocos 3.8 tự giới hạn ở 2x) và `maxTouchPoints`;
  - chuột trái thành `TouchEvent`. Nếu game chặn `touchstart` thì mouse event "tương thích" bị bỏ, giống trình duyệt điện thoại. Chuột phải và con lăn không vào game.
- **Chế độ desktop:** không giả lập gì.
- **Ẩn app:** giả lập chuyển app: `document.hidden`, `visibilitychange`, mraid/dapi `viewableChange(false)`.
- **Tắt tiếng:** chặn ở gain tổng của mọi AudioContext và thẻ audio/video. Game không biết mình bị tắt tiếng.

## Bảng kiểm tra

| Dòng | Đạt khi |
|---|---|
| Dung lượng | Dưới giới hạn kênh. Mặc định 5.000.000 B; Facebook HTML đơn 2 MB và zip tối đa 100 file; Google tối đa 512 file. Trên 90% là cảnh báo |
| Khởi động | Vào scene Cocos trong 6 s. Chậm hơn 15 s là lỗi; sau 30 s chưa vào là kẹt |
| Lỗi JS | Không có exception hay `console.error` |
| Store link | Đọc từ `PlayableSDK.google_url/apple_url`. Với kênh mở store bằng link (AppLovin, Unity, MRAID, Chartboost, InMobi, Video), thiếu cả hai link là lỗi. Thiếu một link, hai link trùng nhau, hoặc link sai miền thì cảnh báo |
| Kênh | `PlayableSDK.channel` trong file khớp kênh trên tên file (Video ứng với Unity) |
| CTA | Lần mở store đầu tiên: không trước lần chạm nào (tự chuyển hướng), không ở chạm đầu, gọi đúng API của kênh, URL đúng hệ điều hành. Điền ô **Kịch bản: mở store ở chạm thứ N** thì so với N |
| game_end | Có gọi, và `PlayableSDK.game_end` chỉ gọi 1 lần |
| Request ngoài | Không tải tài nguyên nào từ domain ngoài (fetch, XHR, ảnh, script, CSS, audio, WebSocket, sendBeacon) |

"Chạm" là mọi lần nhấn (chuột trái hoặc ngón tay) vào màn hình, không phải nước đi hợp lệ trong game.

## Duyệt bản

Chọn Đạt, Cần sửa hoặc Loại và ghi chú. Kết quả **tự lưu** vào `ply-preview-review.json` trong thư mục tổng, theo từng bản (thư mục + tên version, áp cho mọi kênh của bản đó). Gửi cả thư mục cho người khác thì họ thấy luôn trạng thái duyệt. Nếu file này bị hỏng (sửa tay sai), tool báo lỗi chứ không ghi đè.

## An toàn

- Đổi thư mục tổng và duyệt thư mục chỉ làm được từ chính máy chạy tool.
- Thao tác ghi chỉ nhận từ trang Ply Preview: POST phải là JSON, Origin phải trùng Host, và Host phải là localhost hoặc IP LAN của máy.
- Không phục vụ file ẩn (`.git`…) và `ply-preview-review.json`.
- Playable chạy cùng origin với giao diện để tool điều khiển được (tắt tiếng, ẩn app, đọc canvas). Chỉ mở build của chính team.

## Giới hạn

- Đây không phải validator chính thức của network. Trước khi gửi, vẫn kiểm 1 bản cho mỗi adapter trên tool preview của network.
- Chế độ điện thoại chỉ là giả lập. Hiệu năng là của máy tính, không phải điện thoại.
- Tool không tự chơi game. Muốn tới CTA thì người test tự chơi hoặc bấm nút Install.
- Store link chỉ đọc được với build từ `playable-ads-builder` (có `PlayableSDK`).

## Cấu trúc

```
extensions/ply-preview/
├─ package.json             extension Cocos: menu Tools → Ply Preview, panel, contributions.server, contributions.toolbar
├─ toolbar.js               nút Ply Preview trên thanh công cụ chính của Creator
├─ main.js                  message của extension, server dự phòng
├─ server-contribution.js   gắn /ply-preview vào server preview của Cocos
├─ panel/index.js           panel: link, QR, đổi thư mục
├─ cli.js                   chạy độc lập không cần Cocos
├─ ply-preview.cmd          launcher Windows cho cli.js
├─ core/handler.js          xử lý request: giao diện, API, phục vụ file playable, chèn shim, preview scene, QR
├─ core/scan.js             nhận dạng playable, tách kênh/version, giới hạn dung lượng theo kênh
├─ core/zip.js              đọc zip bằng zlib có sẵn (file trên đĩa hoặc zip trong bộ nhớ)
├─ core/sizes.js            chi tiết dung lượng theo loại (giải mã base122 / base64 của playable-ads-builder)
├─ core/instance.js         một instance cho cả editor, nhớ thư mục tổng (local/ply-preview.json)
└─ public/                  giao diện (index.html, app.js, style.css), shim.js, vendor/qrcode.js (qrcode 1.5.0, MIT)
```

API (tương đối với `/` khi chạy độc lập, hoặc `/ply-preview/` trong Cocos):
- `GET api/state[?rescan=1]`, `GET api/browse?path=`, `POST api/root {path}`, `POST api/review {key,status,note}`;
- `GET api/vars`, `POST api/vars {set:{"Class.field": giá trị | null}}` hoặc `{reset:true}`;
- `POST api/vars-schema {schema}` (shim gửi danh sách biến khi scene chạy; `GET api/vars` trả kèm `schema` cho điện thoại);
- `GET api/changes` (thời điểm danh sách đổi lần cuối, `watch` | `poll`), `GET api/sizes?id=` (dung lượng theo loại);
- `GET qr.svg?text=`;
- `GET play/<id>/[file]?os=ios|android&model=&dpr=&touch=1&ch=&back=1`;
- `GET game/?…` (chỉ trong Cocos).
