# Playable Factory

Extension Cocos Creator 3.8 (menu **Tools → Playable Factory**). Đưa vào video gameplay, APK, project Unity và/hoặc một playable HTML làm mẫu, chọn model và effort của Claude, bấm **Export Logic Game**. Tool điều khiển Claude Code dựng lại **1 level** của game gốc (gameplay, luật chơi, màu sắc, âm thanh, timing) thành một **project playable mới** copy từ base. Sau đó một phiên AI độc lập chấm xem bản dựng đã khớp 100% logic chưa, và AI sửa lại tới khi đạt hoặc hết số vòng.

**Không ghi gì vào project base đang mở.** Mọi thứ được làm trên bản copy ở thư mục bạn chọn (mặc định `<thư mục cha của base>/<Tên game>`). Ngoại lệ duy nhất: thư viện skill của chính tool (`extensions/playable-factory/skills/`) được tool cập nhật sau mỗi lần export (xem mục Skill).

Quy tắc dựng (áp cho mọi game, nằm trong skill nên AI luôn đọc):
- **Bỏ hết UI của game gốc** (HUD, menu, popup, nút…). Thắng/thua dùng **endcard Win/Lose của base** (`ui.onWin()` / `ui.onLose()`), giữ **logo và nút Install của base**; chỉ thay ảnh logo bằng logo game gốc nếu có.
- **Mang dữ liệu level** của game gốc sang `assets/9.Levels/level_<NNN>.json` (mọi level tìm được, giữ schema gốc), kèm script chuyển đổi `tools/level-convert/`. Gameplay đọc level qua `@property(JsonAsset)`.
- **Viết Level Editor** cho game: extension `extensions/level-editor/` (menu **Tools → Level Editor**) để xem và sửa map. Panel dùng chung từ template, AI chỉ viết `adapter.js` cho định dạng level của game.

## Cần có

| | Bắt buộc | Ghi chú |
|---|---|---|
| Claude Code CLI (`claude`) đã đăng nhập | có | chạy `claude` một lần trong terminal để đăng nhập |
| git | có | project mới có git riêng, mỗi giai đoạn một commit |
| ffmpeg | nên có | tách frame / contact sheet / audio từ video (`winget install Gyan.FFmpeg`) |
| Node ≥ 22, Edge hoặc Chrome | nên có | AI chơi thử bản build (playtest headless) |
| Python ≥ 3.11 | nên có | `tools/unity-port` (soi Unity, đọc APK) |
| Git Bash (`sh`) | nên có | `detect-input.sh` |

Mục **Môi trường** cuối panel báo cái nào có / thiếu. Tool tự thêm thư mục của Python, ffmpeg, node, git vào PATH của phiên Claude (PATH của editor hay bị cũ).

## Dùng

1. **Đầu vào** (ít nhất một; dán đường dẫn, kéo thả file vào ô, hoặc bấm Chọn):
   - Video gameplay (`.mp4/.mov/.webm`…).
   - APK / XAPK / AAB.
   - Project Unity: **dán đường dẫn thư mục** (project Unity hoặc bản export AssetRipper). Claude tự nhận dạng loại nguồn. Dấu nháy khi "Copy as path" được tự bỏ.
   - Playable HTML mẫu: 1 file `.html` hoặc `.zip` của một playable (của game này hoặc playable cũ của team).
   - Bấm **Đánh giá đầu vào** để xem nguồn nào nhanh, hiệu quả nhất cho từng phần (không gọi AI, không tốn hạn mức). Chưa có đầu vào thì nút hiện bảng xếp hạng chung.
2. **Project mới**: tên game và thư mục (trống hoặc chưa tồn tại).
3. **AI**: model (Opus 5.5, Fable 5.2, Sonnet 5.5, Haiku 5.5 hoặc tự nhập), effort (`low` → `max`), số vòng kiểm tra tối đa. Tool dùng đăng nhập gói Claude Code của bạn (Pro/Max/Ultra); không có ô ngân sách và không đặt API key trong phiên con, nên không bị tính tiền theo API.
4. **Yêu cầu thêm** (tuỳ chọn): gõ yêu cầu rồi bấm **Gửi** (xem mục Yêu cầu thêm).
5. Bấm **Export Logic Game**. Thanh % và log hiện tiến độ; đóng panel thì job vẫn chạy (mở lại là thấy).
6. Xong: **Xem báo cáo** (`.factory/REPORT.md`), **Mở project trong Cocos**.

Bấm **Dừng** rồi Export lại với cùng thư mục là chạy tiếp từ giai đoạn đang dở. Chưa đạt 100% thì tăng "Vòng kiểm tra tối đa" rồi Export lại để AI sửa tiếp.

## Pipeline

| % | Giai đoạn | Việc |
|---|---|---|
| 0–4 | Chuẩn bị | copy base (bỏ `library/temp/build/profiles/.git` và chính extension này), `git init`, chép `tools/` vào `.factory/tools` |
| 4–7 | Video | ffmpeg: frame 0.5–4 fps (≤ 240 ảnh), contact sheet 1 frame/giây có nhãn giờ, audio + mốc có tiếng |
| 7–9 | Playable HTML | chép mã nguồn, tách asset base64, giải nén zip nhúng (cả định dạng base122 của playable-ads-builder), đoán engine/version, SDK network |
| 9–11 | Nhận dạng + đánh giá | `tools/unity-port/detect-input.sh` cho APK và thư mục Unity; chấm các đầu vào → `.factory/sources.md` (đưa vào mọi prompt) |
| 11–33 | AI phân tích | đọc docs/06, soi nguồn, viết `PORT_NOTES.md` + `.factory/spec.md` (đặc tả level + checklist L/V/A/T), tách asset vào `.factory/extracted` |
| 33–70 | AI dựng | theo docs/00 + CLAUDE.md: asset, âm thanh, script gameplay, scene; tự build (Cocos CLI headless) + playtest so với frame gốc |
| 70–94 | AI kiểm tra & sửa | phiên **mới, độc lập**, bị cấm sửa `assets/` và `settings/`: đối chiếu nguồn gốc, đọc code, build, playtest, chấm từng mục → JSON (logic/hình/âm/timing %, issue). Chưa đạt → phiên dựng sửa theo issue → chấm lại. Hết vòng thì chấm lần cuối. |
| 94–98 | AI rút kinh nghiệm | effort tối đa `medium`: đọc issue, báo cáo, số liệu thời gian/token → sửa bản copy skill; tool kiểm tra rồi chép về thư viện |
| 98–100 | Tổng kết | ghi một dòng vào `history.md`, `.factory/REPORT.md` (kèm bảng thời gian/token), commit |

**Đạt** = người kiểm báo `passed`, logic 100% và không còn issue blocker/major.

Checklist của spec gồm `D` (dữ liệu level, Level Editor), `U` (UI theo base), `L` (logic), `V` (hình), `A` (âm), `T` (timing). **Đạt** cần thêm mọi mục D và U đạt.

Tiến độ trong mỗi giai đoạn AI lấy từ dòng `PF_PROGRESS: <0-100> | <việc>` mà prompt yêu cầu AI in ra, cộng thêm phần nhích theo số lần gọi tool.

## Đánh giá đầu vào: nguồn nào tốt cho phần nào

Tool soi nhanh từng đầu vào (không gọi AI): APK là Unity IL2CPP hay Mono hay Cocos, project Unity có script thật hay chỉ khung (IL2CPP qua AssetRipper), có file level/âm thanh không, HTML là engine gì, đã minify chưa, có asset nhúng không, video dài bao lâu, độ phân giải, có tiếng không. Mỗi nguồn được chấm 0–3 sao cho 6 mặt (logic, dữ liệu level, asset, màu, âm thanh, timing) cộng tốc độ khai thác, rồi xếp thứ tự nguồn cho từng mặt. AI đọc nguồn đứng đầu trước, nguồn sau chỉ để đối chiếu: đỡ token nhất.

Xếp hạng chung (khi chưa biết gì về đầu vào):

| Hạng | Đầu vào | Mạnh ở | Yếu ở |
|---|---|---|---|
| 1 | Playable HTML của game (nhất là bản Cocos) | asset dùng lại ngay, màu/âm/timing đúng, đã gọn 1 level, nhanh nhất | có thể đơn giản hoá so với game thật |
| 2 | Project Unity / AssetRipper (Mono) | logic C# đầy đủ, dữ liệu level, số liệu chính xác | đọc lâu, asset phải chuyển đổi/nén |
| 3 | Video gameplay | timing, phản hồi, thứ tự sự kiện; luôn nên có để so | luật ẩn và số liệu phải đoán |
| 4 | APK | asset + âm thanh gốc, dữ liệu level | IL2CPP không có logic, xuất chậm |

Tốt nhất: **HTML hoặc Unity làm nguồn chính + video để đối chiếu**. Playable HTML mẫu chạy được bằng `playtest.js --dir .factory/html/src --stub-sdk` (giả lập mraid, dapi, FbPlayableAd, ExitApi, PlayableSDK) để AI chụp frame và đo timing như video.

## Yêu cầu thêm (người kiểm duyệt cuối)

Ô **Yêu cầu thêm** + nút **Gửi** hoạt động theo trạng thái:

| Lúc bấm Gửi | Tool làm gì |
|---|---|
| Chưa có project | báo bấm Export; yêu cầu được gửi kèm lần chạy (Export cũng gửi luôn nội dung đang có trong ô) |
| Đang chạy | ghi vào `.factory/user-requests.md`; AI đọc lại file này mỗi mốc tiến độ. Yêu cầu tới lúc AI không còn sửa (đang chấm, rút kinh nghiệm) được làm riêng ở cuối rồi chấm lại |
| Project đã dựng xong | hỏi xác nhận rồi chạy riêng: AI (tiếp phiên dựng) làm theo yêu cầu → build, playtest → người kiểm chấm lại → rút kinh nghiệm → báo cáo |
| Project chưa dựng xong | ghi lại; bấm Export để chạy tiếp, AI sẽ đọc |

- Yêu cầu được ưu tiên hơn spec và game gốc, kể cả trái luật cố định của skill (AI ghi "Khác quy tắc chung theo yêu cầu #N" vào PORT_NOTES). Không yêu cầu nào làm AI ghi ra ngoài project mới.
- Mỗi yêu cầu thành mục `R` trong checklist; người kiểm báo issue major nếu chưa làm đúng.
- Giai đoạn rút kinh nghiệm coi yêu cầu của bạn là bài học quan trọng nhất: lỗi bạn phải nhắc lần này được ghi vào skill để lần sau AI tự làm đúng.
- Danh sách yêu cầu và trạng thái hiện dưới ô, và trong `REPORT.md`. CLI: `--request "<yêu cầu>"`.

## Skill: rút kinh nghiệm qua mỗi lần export

Thư viện `skills/` (trong extension này) gồm:

| Skill | Nội dung |
|---|---|
| `pf-port-playbook` | thứ tự làm nhanh, lệnh hay dùng, lỗi hay gặp, mẹo tiết kiệm token, kinh nghiệm theo lần export; `history.md` = bảng thời gian/token/hạn mức của từng lần (tool ghi) |
| `pf-base-ui` | luật bỏ UI game gốc, dùng endcard/logo/Install của base |
| `pf-level-data` | lấy level JSON, script chuyển đổi, hợp đồng adapter của Level Editor |
| `pf-genre-*` | AI tự tạo khi gặp thể loại mới (sort, merge, match-3…) |

Cách chạy:
1. Đầu job: tool chép các skill vào `.claude/skills/` của project mới; mọi prompt bắt AI đọc chúng trước.
2. Trong lúc làm, AI ghi chỗ tốn thời gian và mẹo vào `.factory/lessons.md`.
3. Giai đoạn "Rút kinh nghiệm": AI đọc issue của người kiểm, báo cáo, bảng thời gian/token, rồi sửa **bản copy** ở `.factory/learn/skills/` (gộp, xoá kinh nghiệm sai, giữ mỗi SKILL.md ≤ 200 dòng để lần sau đọc ít token).
4. Tool chép về thư viện, có kiểm tra:
   - khối `<!-- PF:FIXED-START … PF:FIXED-END -->` (luật bạn yêu cầu) bị sửa → **từ chối** file đó;
   - file quá 260 dòng, không phải `.md`, skill mới thiếu frontmatter → từ chối;
   - bản cũ được sao lưu vào `skills/.backup/<thời điểm>_<game>/`;
   - thư viện đã bị lần export khác đổi trong lúc chạy → không ghi đè, bản mới để ở `skills/.pending/` cho bạn gộp tay.
5. Giai đoạn này lỗi (ví dụ chạm ngưỡng hạn mức) thì job vẫn hoàn tất, chỉ cảnh báo; Export lại với cùng thư mục để chạy lại riêng bước này.

Nên commit thư mục `skills/` sau mỗi lần export để xem lại thay đổi bằng git. Muốn bỏ một thay đổi thì lấy bản trong `.backup/` hoặc `git checkout`.

## Bảo vệ project base

- AI chạy trong thư mục project mới; base và thư mục Unity đầu vào nằm trong luật **cấm Edit/Write** của Claude Code (dạng `//f/Git/...`, đã thử trên Windows); file video/APK chỉ được đọc. `git push` bị cấm.
- Tool chụp danh sách file của base (kích thước + mtime, bỏ `library/temp/build/profiles/node_modules/.git`) lúc bắt đầu và so lại sau mỗi giai đoạn. Có thay đổi thì **dừng ngay** và liệt kê file. Nếu thay đổi là do bạn thao tác trong editor thì Export lại để chạy tiếp.
- Thư mục đích đã có dữ liệu khác thì tool từ chối chạy (không ghi đè, không xoá).
- Thay đổi lỡ tay của người kiểm trong project mới được hoàn tác bằng `git stash` (vẫn còn trong stash, không mất).

## File trong project mới

```
PORT_NOTES.md                 nguồn, ánh xạ logic, chỗ khác gốc, giả định, câu hỏi còn mở
assets/9.Levels/              level JSON của game gốc (mọi level tìm được)
tools/level-convert/          script đổi dữ liệu level gốc → JSON (chạy lại được)
extensions/level-editor/      Level Editor: Tools → Level Editor (xem README trong đó)
.claude/skills/pf-*/          skill đã dùng cho lần export này (không vào git của project)
.factory/                     (đã thêm vào .git/info/exclude)
  REPORT.md                   tổng kết, điểm từng vòng, id phiên Claude
  spec.md                     đặc tả level + checklist L/V/A/T
  build-report.md             báo cáo của AI dựng
  lessons.md                  ghi chú kinh nghiệm các giai đoạn để lại
  sources.md / sources.json   đánh giá đầu vào, thứ tự nguồn cho từng mặt
  user-requests.md            yêu cầu thêm của bạn (kể cả gửi lúc đang chạy)
  html/                       playable HTML mẫu: index.md, src/ (mã, có index.html), assets/, zip-N/
  learn/                      bản skill AI đã sửa + summary.md của giai đoạn rút kinh nghiệm
  templates/level-editor/     template Level Editor (AI copy sang extensions/level-editor)
  verify/round-N/             report.md + result.json của từng lần chấm
  video/ detect/ extracted/   dữ liệu đã tách
  logs/                       factory.log, <giai đoạn>.jsonl (luồng thô của Claude), cocos-build.log
  tools/cocos-build.js        build web-mobile bằng Cocos CLI
  tools/playtest.js           chơi thử bản build trong Edge/Chrome headless
  state.json                  trạng thái để chạy tiếp
```

Hỏi tiếp một phiên: `claude --resume <id>` trong thư mục project mới (id trong REPORT.md).

## Hạn mức gói

- Tool chỉ dùng hạn mức của gói Claude (Pro/Max/Ultra). Không đặt API key trong phiên con nên không tính tiền theo API.
- Claude báo tình trạng hạn mức qua sự kiện `rate_limit_event`. Tool dừng ngay (kill phiên con) khi:
  - tài khoản bắt đầu dùng **extra usage** (`isUsingOverage`), hoặc tài khoản bật extra usage (`overageStatus` khác `rejected`);
  - trạng thái hạn mức không còn `allowed`;
  - một cửa sổ hạn mức (ví dụ 5 giờ, 7 ngày) đã dùng từ **90%**.
- Trước mỗi lần gọi mới, tool kiểm tra số liệu mới nhất và không mở thêm lần gọi nếu đã tới ngưỡng. Job báo lỗi và giữ trạng thái; khi hạn mức reset, bấm Export lại với cùng thư mục để chạy tiếp.
- **Giới hạn:** sự kiện hạn mức chỉ đến trong lúc phiên đang chạy, nên một lần gọi đang dở có thể vượt ngưỡng 90% một chút trước khi tool dừng. Tool không đảm bảo tuyệt đối 0 đồng.
- Bạn nên tắt extra usage trong cài đặt tài khoản Claude (phần Usage). Tool không đổi được cài đặt này.

## Chạy ngoài editor

```
node extensions/playable-factory/cli.js --video "<mp4>" --apk "<apk>" --unity "<thư mục>" --html "<playable.html>" --name MyGame --out "F:/Git/MyGame" --model claude-opus-5-5 --effort high --rounds 3 --cocos "C:/ProgramData/cocos/editors/Creator/3.8.8/CocosCreator.exe"
```

`--stop-after detect` chỉ chạy phần không tốn AI (copy, tách video/HTML, nhận dạng, đánh giá). `--assess` chỉ in bảng đánh giá đầu vào. `--request "<yêu cầu>" --out <project đã dựng>` chạy riêng phần làm theo yêu cầu.

Hai tool cho AI dùng được cả bằng tay trong project mới:

```
node .factory/tools/cocos-build.js            # build/web-mobile (exit 0 = OK); lần đầu ~1,5 phút
node .factory/tools/playtest.js --help        # kịch bản tap/drag/hold/record/eval/pixel, ảnh + result.json
```

## Giới hạn

- "Giống 100%" là kết luận của AI kiểm tra dựa trên checklist và bằng chứng nó tìm được, không phải bảo đảm. Luôn đọc mục Giả định / Câu hỏi còn mở trong `PORT_NOTES.md` và chơi thử trước khi gửi.
- Docs/06 yêu cầu hỏi người dùng ở vài chỗ (thiếu bằng chứng, bỏ logic). Ở đây AI không hỏi mà ghi lại để người xem sau.
- AssetRipper (GUI) không được tự động hoá: với APK, AI dùng các lệnh `u2c.py apk-*`. Cần bản export AssetRipper đầy đủ thì tự export rồi dán thư mục vào ô Unity.
- Đánh giá đầu vào là heuristic theo cấu trúc file (không đọc hiểu code): coi là gợi ý thứ tự đọc, AI vẫn đối chiếu các nguồn.
- Playable HTML của network khác có thể dùng cách nén riêng chưa hỗ trợ; khi đó AI vẫn đọc mã nguồn trong `html/src` và chạy thử bằng playtest.
- Yêu cầu gửi lúc đang chạy chỉ được đọc ở mốc tiến độ kế tiếp (AI không bị ngắt giữa chừng).
- Level Editor vẽ map dạng lưới 2D (ô + object). Map 3D tự do vẫn sửa được qua toạ độ object và ô JSON, nhưng không có khung nhìn 3D.
- Skill chỉ tốt dần nếu kinh nghiệm AI rút ra là đúng. Thỉnh thoảng đọc lại `skills/` (hoặc diff git) và xoá mục sai.
- Một lần chạy với model lớn và effort cao có thể mất hàng giờ và tốn nhiều token. Thử trước với Sonnet / effort `medium` để xem pipeline.
- Không mở project mới trong Cocos khi job đang chạy: `cocos-build.js` cần project không bị editor khác khoá.
