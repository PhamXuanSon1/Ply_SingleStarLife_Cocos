# Giai đoạn: DATA HOÁ gameplay (làm một lần cho mỗi game)

Game `{{GAME}}` đã chạy được nhưng level / vật thể / màu / số liệu đang nằm rải trong scene, prefab và code. Việc của bạn: làm cho **mọi thứ một creative có thể muốn đổi đều đi qua một file JSON**, trong khi game với creative gốc (baseline) **chạy y hệt hiện tại**. Không thêm tính năng, không đổi luật.

Đọc kỹ skill `pcf-json-contract` (hướng dẫn từng bước + ví dụ) trước khi bắt đầu.

## Việc phải làm

1. **Hiểu game** (đọc nhanh, đừng đọc hết): `CLAUDE.md`, `PORT_NOTES.md`, `.factory/spec.md` nếu có (luật, số liệu), danh sách script `assets/7.Scripts/Gameplay/`, component điều khiển màn (thường `LevelController` / `GameManager` trên `World/Game`), dữ liệu level hiện có (`assets/9.Levels/level_*.json` hoặc JSON gameplay đang đọc qua `@property(JsonAsset)`). Ghi tóm tắt luật cốt lõi.
2. **Gắn runtime vào scene**: tool đã chép `assets/7.Scripts/Creative/` và `assets/9.Levels/creatives/` (`active.json`, `CreativeAssets.prefab`). Chạy `node .pcf/tools/pcf.js attach-loader` (thêm `--scene <file>` nếu scene build không phải `PlayScene.scene`): lệnh gắn node `Creative` + `CreativeLoader` (source = `active.json`, assets = `CreativeAssets.prefab`), qua editor nếu editor đang mở project, không thì sửa file `.scene`. Không tự chèn tay. Rồi chạy `validate assets`.
3. **Nối gameplay vào `creative`** (thay đổi nhỏ nhất có thể, không viết lại game):
   - Level: chỗ đọc `this.level.json` → `creative.level(this.level.json)` (giữ `@property(JsonAsset)` làm fallback). Đọc trong `start()` (hoặc sau onLoad của CreativeLoader).
   - Tham số: mỗi component gameplay có `@property` số liệu / màu / prefab → thêm `creative.applyParams(this)` ở đầu `onLoad()` (hoặc `start()` nếu component đọc giá trị trong onLoad của chính nó thì đặt trước dòng đó). Không đổi tên property đã serialize.
   - Vật thể đổi được (skin slot): chỗ instantiate prefab của vật thể chính → `creative.prefabFor('<slot>', this.<prefab>)`; sau khi tạo node → `creative.applySkin('<slot>', node)`. Chọn slot cho các vật thể người làm creative hay muốn đổi (nhân vật, vật thể chính, chướng ngại, nền…), tối đa ~8.
   - Màu: bảng màu của game (màu theo id/loại) → đọc qua `creative.color('<key>', <màu cũ>)` để đổi theme được.
   - Chữ hiển thị trong gameplay (nếu có) → `creative.text('<key>', '<chữ cũ>')`.
4. **Viết `creatives/contract.json`** (schema `pcf-contract/1`, xem skill): `game`, `genre`, `coreRules` (3–10 luật cốt lõi viết ngắn, kiểm chứng được), `level` (mô tả schema level, `requiredKeys`, ràng buộc), `params` (mọi tham số đã nối, kèm type/min/max/default/doc), `skins` (slot, `accepts`, doc), `features` (rỗng ở lần data hoá), `palette` (khoá → màu mặc định), `texts`, `assets` (tên asset trong CreativeAssets.prefab), `baseline` (= `c0000`), `thumb` (tuỳ chọn: `wait` ms và `steps` chạm để qua màn hướng dẫn trước khi chụp, nếu cần để ảnh thấy rõ level).
5. **Kho asset**: thêm vào `CreativeAssets.prefab` các prefab / mesh / material / sprite của vật thể trong skin slot (cả bản mặc định), tên khớp `contract.assets`. Có sẵn asset thay thế hợp lý trong project (vật thể khác, sprite khác) thì đăng ký luôn để creative dùng được.
6. **Creative gốc** `creatives/levels/c0000.json`: tái hiện đúng game hiện tại (level đang dựng, params = giá trị hiện tại hoặc bỏ trống, không skin). `name`: "Gốc: <mô tả level>".
7. **Luật riêng** (nên có): `creatives/validate.js` kiểm những gì JSON có thể làm hỏng luật (level giải được / đủ cặp / số lượng chia hết / toạ độ trong khung…). Chạy được bằng node thuần, không require ngoài.
8. **Kiểm**:
   - `node .pcf/tools/pcf.js contract` và `node .pcf/tools/pcf.js validate c0000` sạch lỗi.
   - `python -B -P tools/unity-port/u2c.py validate assets`, `check-scripts .`.
   - Chạy game (xem phần Chạy và kiểm): `node .pcf/tools/pcf.js shot c0000`, xem ảnh: phải giống game trước khi data hoá. Thử một creative nháp (đổi 1 màu / 1 tham số) bằng `playtest.js --creative` để chắc JSON thật sự có tác dụng; xoá file nháp sau khi thử.
9. **Báo cáo** `{{JOBDIR}}/onboard-report.md`: đã nối những gì (file:dòng), danh sách params / skin slot / palette, luật cốt lõi, giới hạn (thứ chưa đổi được bằng JSON và vì sao), cách kiểm.

In `PCF_PROGRESS` sau mỗi bước.
