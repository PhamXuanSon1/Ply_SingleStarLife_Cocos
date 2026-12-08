---
name: pf-level-data
description: Cách lấy dữ liệu level/map của game gốc (Unity/APK) sang JSON trong project Cocos, script chuyển đổi chạy lại được, và cài Level Editor (extension xem/sửa map) từ template. Đọc khi phân tích nguồn, dựng gameplay đọc level, hoặc chấm phần dữ liệu level.
---

# Dữ liệu level và Level Editor

<!-- PF:FIXED-START (tool kiểm tra: khối này không được sửa) -->
## Luật cố định (người dùng yêu cầu)

1. **Mang dữ liệu level của game gốc sang project**: mọi level tìm được trong nguồn (không chỉ level được dựng), mỗi level một file `assets/9.Levels/level_<NNN>.json` (NNN = số thứ tự trong game gốc, 3 chữ số). Level không được scene tham chiếu thì không vào build, nên mang hết không làm tăng dung lượng.
2. **Giữ schema gần nguồn nhất**: tên trường, giá trị, thứ tự như dữ liệu gốc (ScriptableObject / TextAsset / prefab level đã đổi sang JSON). Việc đổi toạ độ Unity → Cocos, đổi id màu → màu… làm trong code gameplay (ví dụ `LevelLoader`), không sửa tay số liệu trong JSON.
3. **Script chuyển đổi chạy lại được**: `tools/level-convert/convert.(py|js)` trong project game, đọc nguồn gốc (đường dẫn truyền bằng tham số, không hard-code đường máy) → ghi `assets/9.Levels/`. Ghi lệnh chạy và nguồn vào `tools/level-convert/README.md`. Không có dữ liệu level trong nguồn (chỉ có video) thì dựng `level_001.json` theo cùng định dạng mình thiết kế từ video và ghi rõ trong `PORT_NOTES.md`.
4. **Gameplay đọc level từ JSON**: component điều khiển màn có `@property(JsonAsset) level`, scene gán `level_<NNN>.json` của level được dựng. Không hard-code bố cục level trong code hay scene (object tĩnh trang trí thì được).
5. **Cài Level Editor**: copy `.factory/templates/level-editor/` → `extensions/level-editor/` của project game, rồi chỉ viết `adapter.js` (và sửa `config.json` nếu cần) theo đúng dữ liệu của game. Không viết lại panel. Chạy `node extensions/level-editor/selftest.js` phải exit 0 (mọi level đọc được, chuyển lưới ↔ JSON không mất dữ liệu, validate sạch).
6. Người kiểm báo issue (area `data`, mức major) khi: thiếu level đã có trong nguồn; JSON bị sửa khác nguồn mà không có lý do; gameplay hard-code level; selftest lỗi; editor không hiển thị được level đang dựng.
<!-- PF:FIXED-END -->

## Tìm dữ liệu level trong nguồn

- Unity / AssetRipper: `ScriptableObject` (`.asset` YAML có `m_Script` trỏ class `Level*Data`/`*Config`), `TextAsset` (`.json`/`.txt`/`.bytes` trong `Resources/`, `StreamingAssets/`), prefab mỗi level (`Level_01.prefab`), hoặc mảng trong một manager. Tìm nhanh: `grep -ril "level" --include=*.asset`, `u2c.py project-scan`, đọc class C# của dữ liệu để biết ý nghĩa trường.
- APK: `u2c.py apk-inventory` lọc `TextAsset` / `MonoBehaviour` có tên chứa level/stage/map; `apk-export` xuất ra `.factory/extracted/apk/`. MonoBehaviour cần typetree: thiếu thì đọc theo thứ tự trường của class C# (nếu có) hoặc ghi giả định.
- Dữ liệu nhị phân/mã hoá: thử base64, gzip, JSON trong string; không giải được thì ghi vào "Câu hỏi còn mở" và dựng level từ video.

## Hợp đồng adapter của Level Editor (`extensions/level-editor/adapter.js`)

```js
module.exports = {
    palette: [{ value: 0, color: '#1e1e1e', label: 'Trống' }, { value: 1, color: '#e74c3c', label: 'Đỏ' }],
    objectTypes: [{ type: 'car', color: '#f1c40f', label: 'Xe' }],   // tuỳ chọn
    snap: 1,                                   // bước đặt object (0 = tự do)
    toGrid(level) { return { cols, rows, cells /* rows×cols, hàng 0 ở trên */, objects /* [{type,x,y,props}] */, info: '' }; },
    fromGrid(grid, level) { return newLevel; }, // giữ nguyên các trường không có trên lưới
    validate(level) { return []; },             // tuỳ chọn: danh sách lỗi
    create(cols, rows) { return level; },       // tuỳ chọn: level trống
};
```

- `fromGrid(toGrid(L), L)` phải bằng `L` (selftest kiểm tra). Giá trị ô có thể là số, chuỗi; màu ô lấy theo `palette` (so sánh JSON).
- Map không theo lưới: để `cells` rỗng, dùng `objects` với toạ độ thực theo đơn vị của game, `cols`/`rows` là khung bao.

## Sẵn sàng cho Creative Factory

Project export sẽ được `extensions/playable-creative-factory` dùng để tạo creative bằng JSON (skill `pcf-json-contract` của nó). Dựng gameplay sao cho data hoá dễ: số liệu và prefab vật thể chính đi qua `@property` (không hard-code), đọc level trong `start()`, vật thể chính tạo từ `@property(Prefab)` bằng `instantiate`, bảng màu gom một chỗ.

## Kinh nghiệm (AI cập nhật sau mỗi lần export)

- (chưa có)
