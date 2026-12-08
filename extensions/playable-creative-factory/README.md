# Playable Creative Factory

Extension Cocos Creator 3.8 (menu **Tools → Playable Creative Factory** và **Tools → Creative Board**). Làm việc trên **một project game đã có gameplay** (thường do Playable Factory export, hoặc bất kỳ project nào dựng trên base này). Bạn viết yêu cầu bằng lời (kèm video / APK / project Unity / playable HTML hoặc zip làm tham khảo nếu muốn), chọn model và effort; AI tạo hàng loạt **creative**: level mới, đổi vật thể, đổi màu / theme, chỉnh số liệu, hoặc kết hợp cơ chế của thể loại khác. Creative Board hiện tất cả creative với thumbnail để bạn **Duyệt / Loại**.

**Một scene, creative là JSON.** Mọi creative chạy trên cùng scene và cùng code. Khác nhau chỉ ở file `creatives/levels/<id>.json`: level, tham số, skin (vật thể A → B), bảng màu, chữ, cờ tính năng. Không setup tay trên scene cho từng level.

## Cần có

| | Bắt buộc | Ghi chú |
|---|---|---|
| Claude Code CLI (`claude`) đã đăng nhập | có | chạy `claude` một lần trong terminal để đăng nhập |
| git | có | tool commit thay đổi của AI (khi repo sạch lúc bắt đầu job) |
| Node ≥ 22 + Edge hoặc Chrome | có | chụp thumbnail, AI chơi thử |
| ffmpeg | khi có video | `winget install Gyan.FFmpeg` |
| Python ≥ 3.11 | khi có APK / Unity | `tools/unity-port` của project |

Mục **Môi trường** cuối panel báo cái nào có / thiếu. Extension tự đủ, chép thư mục `extensions/playable-creative-factory` sang project khác là dùng được (project dựng trên base này).

## Dùng

1. Mở project game trong Cocos (hoặc chọn thư mục project khác ở ô **Project game**).
2. **Yêu cầu**: viết điều bạn muốn, hoặc bấm chip gợi ý (Level mới khó dần, Đổi vật thể A → B, Đổi màu / theme, Theo video / HTML, Kết hợp 2 thể loại, Level tự định nghĩa, Sửa logic nhỏ) rồi sửa lại. Chọn **Số creative**, **Dựa trên** (mặc định baseline) và **Phạm vi**:
   - **Chỉ dữ liệu JSON** (mặc định): AI không được sửa file `.ts` (tool chặn). Nhanh, an toàn, luật cốt lõi giữ nguyên.
   - **Cho phép mở rộng logic**: AI được thêm code, nhưng mọi luật mới nằm sau **cờ feature** trong JSON, mặc định tắt. Creative cũ chạy y như trước (người duyệt AI kiểm hồi quy bằng ảnh chụp lại).
3. **Đầu vào tham khảo** (tuỳ chọn): video, playable HTML / zip, APK, project Unity. **Đánh giá đầu vào** cho biết nguồn nào hữu ích cho phần nào.
4. **AI**: model (Opus 5.5, Fable 5.2, Sonnet 5.5, Haiku 5.5, hoặc tự nhập), effort (`low` → `max`), số vòng duyệt.
5. Bấm **Tạo N creative**. Đóng panel thì job vẫn chạy. Đang chạy có thể **Gửi bổ sung** cho AI. **Dừng** rồi **Chạy tiếp job** là làm tiếp giai đoạn dở.
6. Xong: mở **Creative Board** để duyệt.

### Lần đầu với một game: data hoá

Game chưa có `creatives/contract.json` thì job đầu tiên tự thêm bước **data hoá**: AI gắn `CreativeLoader` vào scene (`pcf.js attach-loader`), nối gameplay vào runtime (`creative.level()`, `applyParams`, skin slot, palette), viết **hợp đồng** `creatives/contract.json` (những gì creative được đổi + luật cốt lõi) và creative gốc `c0000` tái hiện đúng game hiện tại. Đặt **Số creative = 0** để chỉ data hoá. Tích **Data hoá lại** để AI viết lại hợp đồng.

## Creative Board

- Lưới thumbnail (ảnh chụp game thật với từng creative), cỡ ảnh S / M / L, **phân trang** 12 / 24 / 48 / 96 mỗi trang.
- Tab trạng thái có đếm số: Tất cả, Chờ duyệt, Đã duyệt, Bị loại, Lỗi, Đã ẩn (chỉ hiện khi có creative đã xoá khỏi board). Tìm theo id / tên / tag, lọc theo job, sắp theo mới nhất / cũ nhất / điểm AI / tên.
- Mỗi thẻ: trạng thái, điểm của người duyệt AI, nhãn "Gốc" / "Đang dùng", nút **Duyệt** (bản đã duyệt thì thành **↺ Bỏ duyệt**: về Chờ duyệt), **Loại**, **▶ Chơi thử**, **🗑 Xoá**.
- Chọn nhiều (ô vuông góc dưới ảnh, hoặc Ctrl/Shift + click): Duyệt / Loại / Về chờ duyệt / Chụp lại / Xoá hàng loạt.
- Bấm ảnh để mở **chi tiết**: ảnh lớn, đánh giá AI (khớp yêu cầu, giữ luật, chơi được, issue), lỗi kiểm JSON, thay đổi so với gốc (tham số, skin, feature, màu), ghi chú của AI, yêu cầu của job, JSON đầy đủ, ô ghi chú của người duyệt. Phím tắt: **A** duyệt / bỏ duyệt (bỏ duyệt thì ở lại creative đó), **R** loại, **Delete** xoá, **← / →** creative trước / sau (duyệt xong tự sang cái kế tiếp), **Esc** đóng.
- **Áp dụng vào scene**: chép creative vào `assets/9.Levels/creatives/active.json`; scene không đổi. Sau đó Build như thường (docs/03) để xuất playable của creative đó. Xuất nhiều creative cùng lúc thì dùng **Build hàng loạt** (dưới).
- **🗑 Xoá** (thẻ, khung chi tiết, thanh chọn nhiều) hỏi hai cách:
  - **Chỉ xoá khỏi board**: đánh dấu `hidden` trong `board.json`, JSON + thumbnail giữ nguyên trong `creatives/`. Creative ẩn không hiện ở các tab khác, không vào Build hàng loạt, không được chụp lại khi bấm Chụp tất cả. Xem và **↺ Hiện lại** ở tab **Đã ẩn**.
  - **Xoá hoàn toàn** (hỏi xác nhận lần hai): xoá hẳn `creatives/levels/<id>.json` và thumbnail, không qua `_trash`, không hoàn tác. `board.json` giữ dòng `{ deleted }` để id không bị cấp lại. Creative gốc (baseline của hợp đồng) không xoá hoàn toàn được; `active.json` đang áp dụng không bị đụng tới.
- **Tạo biến thể**: mở Creative Factory với "Dựa trên" = creative đang xem.
- **Chụp ảnh thiếu / Chụp lại tất cả**, **Dọn bản bị loại** (chuyển JSON + ảnh vào `creatives/_trash/<giờ>/`, khôi phục được).

Thumbnail chụp bằng Edge/Chrome headless: editor đang mở project thì dùng server preview của editor (không cần build); không thì build web-mobile bằng Cocos CLI. Tool tiêm JSON creative vào trang (`window.__PCF_CREATIVE__`), nên một bản chạy dùng cho mọi creative.

### Build hàng loạt

Cocos chỉ build được một playable mỗi lần. Build hàng loạt **build một lần** rồi nhân bản ra mọi creative: tool chèn `<script id="pcf-creative">window.__PCF_CREATIVE__={…}</script>` ngay sau `<head>` của từng file HTML (với file zip thì chèn vào các `.html` bên trong zip, các file khác giữ nguyên). CreativeLoader (runtime v2) đọc biến này ở mọi bản, kể cả release. 50 creative × 9 mạng mất vài giây.

1. **Build panel → Web Mobile** như thường: Name, store link iOS / Android, chọn các mạng (chip), MD5 Cache tắt → **Build** (một lần, creative nào đang ở `active.json` cũng được).
2. Creative Board → **📦 Build hàng loạt** (mọi creative **Đã duyệt**), hoặc chọn nhiều rồi bấm **📦 Build bản đã chọn**.
3. Hộp thoại hiện bản build gốc (mới nhất trong `build/playable/`, đổi được), các mạng tìm thấy (bỏ tích mạng không cần), kết quả kiểm tra, thư mục kết quả → bấm **Build N creative × K mạng**.

Kết quả, mỗi mạng một thư mục:

```
build/creatives/<Name>/
  AppLovin/AppLovin_<Name>_c0003.html …
  Facebook/Facebook_<Name>_c0003.zip …
  …
  pcf-batch.json           bản gốc, giờ build, danh sách creative, file + dung lượng từng mạng, file lỗi
```

- Thư mục kết quả bị xoá và ghi lại mỗi lần build hàng loạt. Tool từ chối ghi vào thư mục đã có file khác (không có `pcf-batch.json`).
- JSON nhúng vào playable bỏ các khoá chỉ dùng cho tool (`source` có prompt, `notes`, `tags`, `base`, `created`, `thumb`, `$schema`).
- Kiểm tra trước khi build: runtime Creative ≥ v2 (project cũ: nút **⤒ Cập nhật runtime** chép CreativeLoader mới, rồi Build lại một lần), scene có CreativeLoader, bản gốc build sau lần sửa runtime, bundle `build/web-mobile` của lần build đó có code đọc `__PCF_CREATIVE__`, creative không lỗi JSON. Cảnh báo (vẫn build được): `assets/` có file sửa sau lần build, file trong thư mục gốc không cùng một lần build.
- Chơi thử các bản đã xuất: **Tools → Ply Preview**, đổi thư mục tổng sang `build/creatives/<Name>`.
- Mọi creative dùng chung một bản build, nên kho `CreativeAssets.prefab` chứa asset của mọi skin: dung lượng mỗi bản = bản gốc + vài KB JSON.

## Pipeline một job

| % | Giai đoạn | Việc |
|---|---|---|
| 0–3 | Chuẩn bị | kiểm project, git, chép tool vào `.pcf/tools`, skill `pcf-*` vào `.claude/skills`, runtime Creative (file còn thiếu), giữ chỗ id |
| 3–8 | Đầu vào tham khảo | tách video (frame, contact sheet, audio), playable HTML / zip, nhận dạng APK / Unity, chấm nguồn |
| 8–30 | Data hoá (lần đầu) | AI: CreativeLoader, nối gameplay, `contract.json`, `c0000`, `validate.js` |
| 30–62 | Tạo creative | AI: `plan.md`, asset mới nếu cần (+ kho `CreativeAssets.prefab`), JSON từng creative, validate, tự chụp xem, chơi thử level khó |
| 62–70 | Kiểm + chụp | tool: validate (hợp đồng + `creatives/validate.js`) trong tiến trình riêng, chụp thumbnail |
| 70–92 | Duyệt & sửa | AI độc lập (không được sửa project) chấm từng creative → AI tạo sửa → chụp lại → chấm lại, tối đa N vòng |
| 92–97 | Rút kinh nghiệm | AI sửa bản copy skill, tool kiểm (khối `PCF:FIXED`, độ dài, xung đột) rồi chép về `skills/` (sao lưu `.backup/`) |
| 97–100 | Báo cáo | ghi board (chờ duyệt / lỗi), `report.md`, `history.md`, commit |

Creative do AI tạo vào board ở trạng thái **Chờ duyệt** (kèm điểm AI) hoặc **Lỗi** (JSON sai hợp đồng, game không chạy với creative đó). Trạng thái bạn đã đặt không bị job sau ghi đè.

## File trong project game

```
creatives/
  contract.json            hợp đồng: params, skin slot, feature, palette, asset, luật cốt lõi, baseline
  validate.js              (tuỳ chọn) luật riêng của game cho level (giải được, đủ bộ…)
  levels/<id>.json         creative (schema pcf-creative/1)
  thumbs/<id>.jpg          thumbnail
  board.json               trạng thái duyệt, điểm, nhận xét AI, ghi chú người duyệt, hidden (đã xoá khỏi board), deleted (đã xoá hẳn)
  _trash/<giờ>/            bản bị loại đã dọn
assets/7.Scripts/Creative/ runtime: Creative.ts (singleton creative), CreativeLoader.ts, CreativeAssets.ts
assets/9.Levels/creatives/ active.json (creative đang chạy), CreativeAssets.prefab (kho asset gọi bằng tên)
.pcf/                      không vào git (thêm vào .git/info/exclude)
  tools/                   pcf.js, shoot.js, playtest.js, cocos-build.js (cho AI)
  jobs/<job>/              prompt.md, plan.md, generate-report.md, review/round-N/, logs/, report.md, state.json
  editor.json              cổng cầu nối editor (pcf.js refresh / attach-loader)
.claude/skills/pcf-*/      skill đã dùng cho job
build/creatives/<Name>/    kết quả Build hàng loạt: <Mạng>/<Mạng>_<Name>_<id>.html|zip + pcf-batch.json (trong build/, đã gitignore)
```

## Runtime cho người viết gameplay

```ts
import { creative } from '../Creative/Creative';
start() {
    const lv = creative.level(this.level.json);            // level của creative (fallback: JsonAsset của scene)
    creative.applyParams(this);                            // @property ← params[<tên class>]
    if (creative.feature('timer')) this.startTimer(creative.param('LevelController', 'timeLimit', 30));
    const p = creative.prefabFor('bus', this.busPrefab);   // vật thể A → B
    const n = instantiate(p); creative.applySkin('bus', n);
    this.bg.color = creative.color('bg', this.bg.color);
}
```

Chi tiết: skill `skills/pcf-json-contract/SKILL.md`.

## Chạy ngoài editor

```
node extensions/playable-creative-factory/cli.js --project "F:/Git/MyGame" --prompt "6 level mới khó dần" --count 6 --model claude-sonnet-5-5 --effort medium
node extensions/playable-creative-factory/cli.js --project "F:/Git/MyGame" --list
node extensions/playable-creative-factory/cli.js --project "F:/Git/MyGame" --render missing
node extensions/playable-creative-factory/cli.js --project "F:/Git/MyGame" --hide c0003,c0005   # xoá khỏi board (--unhide để hiện lại)
node extensions/playable-creative-factory/cli.js --project "F:/Git/MyGame" --delete c0003       # xoá hẳn file
node extensions/playable-creative-factory/cli.js --project "F:/Git/MyGame" --batch-build --check
node extensions/playable-creative-factory/cli.js --project "F:/Git/MyGame" --batch-build [--from build/playable/<Name>] [--ids c0001,c0004] [--channels AppLovin,Unity] [--out build/creatives/x]
```

## Skill

| Skill | Nội dung |
|---|---|
| `pcf-creative-playbook` | thứ tự làm, lệnh, lỗi hay gặp, mẹo token; `history.md` = bảng thời gian/token mỗi job (tool ghi) |
| `pcf-json-contract` | runtime, schema creative / contract, cách data hoá gameplay |
| `pcf-variation-design` | hiểu yêu cầu, thiết kế level / skin / theme / kết hợp thể loại, tiêu chí duyệt |
| `pcf-genre-*` | AI tự tạo khi gặp thể loại mới |

Cách học giống Playable Factory: AI sửa bản copy, tool từ chối file sửa khối `<!-- PCF:FIXED-START … PCF:FIXED-END -->`, quá 260 dòng, thiếu frontmatter; bản cũ sao lưu ở `skills/.backup/`, xung đột để ở `skills/.pending/`. Nên commit `skills/` sau mỗi job để xem lại bằng git.

## Bảo vệ

- AI chỉ ghi trong project game. Đầu vào tham khảo và thư mục của các extension factory chỉ đọc.
- Tool chặn AI sửa script lõi của base (`UI`, `SoundManager`, `PointerController`, `GameController`, `Pool/*`), runtime Creative, `active.json`, `board.json`. Scope "Chỉ dữ liệu" chặn mọi file `.ts`. Người duyệt AI bị chặn ghi `assets/`, `settings/`, `creatives/`; lỡ sửa thì tool hoàn tác vào `git stash`.
- Repo có thay đổi chưa commit lúc bắt đầu job: tool không tự commit (bạn xem bằng `git diff`).
- Hạn mức: như Playable Factory, chỉ dùng gói Claude, dừng khi một cửa sổ hạn mức tới 90% hoặc tài khoản dùng extra usage.

## Giới hạn

- Editor đang mở project trong lúc job chạy: **đừng lưu scene** (AI có thể vừa sửa file scene / prefab; lưu sẽ ghi đè). Tool gọi editor nhập lại asset sau mỗi giai đoạn.
- Thumbnail qua preview của editor dùng scene đang mở: mở scene build (PlayScene) trước khi chạy.
- "Đạt" của người duyệt AI là đánh giá dựa trên ảnh, JSON và chơi thử có kịch bản, không thay được việc bạn chơi thử. Duyệt cuối cùng là của bạn.
- Kho `CreativeAssets.prefab` vào build cùng mọi asset trong đó: nhiều skin thì bản build nặng hơn. Trước khi xuất một creative, bỏ asset không dùng khỏi kho nếu cần giảm dung lượng (Tools → Playable Size Inspector). Build hàng loạt luôn mang cả kho (một bản build cho mọi creative): kho quá nặng so với giới hạn mạng thì xuất creative đó riêng bằng Áp dụng + Build.
- Scope "Chỉ dữ liệu" chỉ đổi được những gì hợp đồng cho phép. Yêu cầu cần luật mới thì AI ghi "Cần scope logic" trong báo cáo; chạy lại với "Cho phép mở rộng logic".
