# Giai đoạn 2/3: DỰNG game trên project mới

Project game `{{OUT}}` là bản copy của base, đã có `PORT_NOTES.md`, `.factory/spec.md` và asset đã tách trong `.factory/extracted/` từ giai đoạn phân tích. Nhiệm vụ: dựng lại **đúng level trong spec** thành playable chạy được, giống game gốc về gameplay, luật chơi, màu sắc, âm thanh, timing.

## Việc phải làm

1. Đọc 3 skill `pf-*` (phần chung), `CLAUDE.md`, `docs/00-new-project.md` (toàn bộ, nhất là §4.7 quy ước code), `docs/01-scene-ui.md`, `docs/02-scripts-api.md`, `docs/06-port-from-unity.md` §5–§7, rồi `.factory/spec.md` và `PORT_NOTES.md`.
2. Định danh theo docs/00 §2: `package.json` name = `{{NAME}}`, uuid mới; Name trong `settings/v2/packages/playable-ads-builder.json` nếu có trường đó (không điền store link: người dùng tự điền). UI theo skill `pf-base-ui`: không port UI nào của game gốc, giữ endcard/logo/Install của base; chỉ thay nội dung ảnh `Logo.png` bằng `.factory/extracted/logo.png` nếu có.
3. Đưa asset từ `.factory/extracted/` (và asset của playable HTML mẫu trong `.factory/html/` khi spec chọn, vì đã tối ưu cho web) vào đúng thư mục `assets/` (Sprites/Gameplay, 4.Sounds/Use (.mp3), 8.Models/…, 2.Fonts), kèm `.meta` hợp lệ (dùng lệnh `u2c.py` convert/sprites/anim khi có; tên file chỉ `A-Z a-z 0-9 _ - .`).
4. Âm thanh theo docs/00 §3: AudioSource con của `Manager/SoundManager` đúng thứ tự `SoundType`; sửa enum `SoundType` nếu cần (đây là chỗ base cho phép sửa), volume/pitch/loop như spec.
4b. **Level data** (skill `pf-level-data`): viết `tools/level-convert/convert.(py|js)` đổi mọi level trong `.factory/extracted/levels/raw/` (hoặc nguồn gốc) → `assets/9.Levels/level_<NNN>.json` (kèm `.meta` của JsonAsset, uuid mới; thư mục `assets/9.Levels` cần `.meta` thư mục), cùng `tools/level-convert/README.md`. Chạy lại được.
5. Gameplay: script trong `assets/7.Scripts/Gameplay/`, mỗi file một Component, tham số qua `@property`, gắn đúng node (`World/Game`, prefab trong `5.Prefabs/Gameplay`, UI dưới `UI/Bindable/...`). Chạm qua `pc.binding*`. Component điều khiển màn có `@property(JsonAsset) level`, dựng màn từ JSON (không hard-code bố cục). Kết thúc gọi `ui.onWin()` / `ui.onLose()` (endcard của base). Không HUD/popup của game gốc. Tay hướng dẫn nếu video có.
6. Scene `assets/6.Scenes/PlayScene.scene`: thêm node, camera, ánh sáng, màu nền theo spec và docs/06 §5.2–§5.6. Màu phải khớp số đo trong spec.
7. Kiểm tra liên tục, sửa tới khi sạch:
   - `python -B -P tools/unity-port/u2c.py validate assets` (exit 0)
   - `python -B -P tools/unity-port/u2c.py check-scripts .` (exit 0)
   - `node .factory/tools/cocos-build.js` (build ok; lần đầu chậm vì import asset)
   - `python -B -P tools/unity-port/u2c.py check-ts .` (exit 0)
7b. **Level Editor**: copy `.factory/templates/level-editor/` → `extensions/level-editor/`, viết `adapter.js` cho schema level của game (palette màu khớp màu thật trong game, loại object), chạy `node extensions/level-editor/selftest.js` tới khi exit 0. Không sửa `core.js`, `main.js`, `panel/`.
8. **Chơi thử** bằng `node .factory/tools/playtest.js` với kịch bản tái hiện đúng thao tác trong video (toạ độ chuẩn hoá 0–1 theo khung hình). Chụp ảnh ở các mốc giống video và **so trực tiếp** với frame gốc cùng thời điểm (bố cục, màu, kích thước, phản hồi). Chơi cả đường thắng và đường thua (nếu game có thua). Không có lỗi console. Lệch thì sửa và chơi lại.
9. Cập nhật `PORT_NOTES.md`: cột Cocos của bảng ánh xạ logic, mọi chỗ khác gốc, giả định. Viết `.factory/build-report.md`: đã làm gì, mục checklist nào đã tự kiểm và kết quả (L/V/A/T), ảnh playtest so với frame nào, còn gì chưa khớp.
10. Logic gameplay thừa (thử nghiệm, debug) thì xoá; `console.log` bọc `if (DEBUG || PREVIEW)`.

In `PF_PROGRESS` sau mỗi bước. Đừng dừng khi còn mục checklist chưa đạt mà sửa được.
