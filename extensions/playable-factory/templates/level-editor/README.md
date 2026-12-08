# Level Editor

Extension Cocos Creator 3.8 (menu **Tools → Level Editor**) để xem và sửa map level JSON của game trong `assets/9.Levels/`.

- Chọn level ở danh sách. **Tô ô**: chọn màu/giá trị rồi bấm, kéo chuột trái để tô; chuột phải để tẩy. **Object**: chọn loại, chuột trái vào chỗ trống để thêm, kéo object để di chuyển, chuột phải để xoá.
- **Đổi kích thước** lưới theo Cột/Hàng. **Hoàn tác** (Ctrl+Z), **Lưu** (Ctrl+S). **Nhân bản** tạo file `level_<NNN>.json` mới từ level đang mở; **Level mới** tạo level trống (cần `adapter.create`).
- Mục **JSON level** hiện JSON sẽ được lưu; sửa tay các trường không có trên lưới (số lượt, thời gian…) rồi bấm **Áp dụng JSON**.
- Dòng cảnh báo đỏ là kết quả `adapter.validate()`; vẫn lưu được.
- Không thấy menu: mở **Extension → Extension Manager → Project**, bật `level-editor`.

Đổi level đang chơi: chọn node điều khiển màn trong scene (thường `World/Game`), kéo file JSON vào property `level`.

## Cho dev / AI

| File | |
|---|---|
| `config.json` | `levelsDir`, mẫu tên file, adapter |
| `adapter.js` | **phần riêng của game**: JSON ↔ lưới, palette, loại object, validate, create |
| `core.js`, `main.js`, `panel/` | phần chung, không cần sửa |
| `selftest.js` | `node extensions/level-editor/selftest.js`: kiểm tra mọi level đọc được và chuyển lưới ↔ JSON không mất dữ liệu (exit 0 = đạt) |

Sửa `adapter.js` không cần reload extension: lần đọc sau dùng bản mới.
