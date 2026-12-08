---
name: pf-base-ui
description: Quy tắc UI khi port game sang playable trên base Cocos: bỏ toàn bộ UI của game gốc, chỉ dùng endcard Win/Lose, logo và nút Install có sẵn của base. Đọc trước khi dựng scene, viết gameplay hoặc chấm phần UI.
---

# UI của playable: chỉ dùng UI của base

<!-- PF:FIXED-START (tool kiểm tra: khối này không được sửa) -->
## Luật cố định (người dùng yêu cầu)

1. **Bỏ hết UI và logic UI của game gốc**: menu, HUD (coin, điểm, level, sao), nút pause/setting/shop/skip/hint/restart, popup thắng/thua của game gốc, màn chọn level, banner quảng cáo, thanh tiến độ, chữ hướng dẫn của game gốc. Không port script UI của game gốc (UIManager, PopupWin, HUDController…), không đưa sprite UI của game gốc vào `assets/`.
2. **Logic gameplay vẫn giữ đủ**: giới hạn lượt / thời gian / mục tiêu vẫn chạy trong code và quyết định thắng thua, chỉ không có HUD hiển thị. Ghi vào `PORT_NOTES.md` mục "Khác game gốc": "bỏ UI <tên> theo yêu cầu Playable Factory".
3. **Kết thúc màn dùng endcard của base**: thắng gọi `ui.onWin()`, thua gọi `ui.onLose()` (từ `import { ui } from '../Manager/UI'`). Không tạo endcard, popup hay nút CTA mới. Không sửa node, layout, animation của `UI/Endcard/Win`, `UI/Endcard/Lose`.
4. **Logo và nút Install của base giữ nguyên** (`UI/Bindable/...`, 4 tầng `OffBtn → Button → First → Render`, `portraitNodes` / `landscapeNodes`). Chỉ được thay **nội dung ảnh** `assets/3.Sprites/Gameplay/Misc/Logo.png` bằng logo/icon của game gốc (giữ uuid của `.meta`, cập nhật kích thước trong `.meta` cho khớp ảnh mới). Không có logo gốc thì giữ ảnh cũ và ghi vào `PORT_NOTES.md`.
5. **Tay hướng dẫn**: chỉ khi video có tay/chỉ dẫn; dùng sprite tay của `assets/3.Sprites/Base/`, node dưới `UI/Bindable/...` (layer UI_2D) hoặc trong `World`, logic trong component gameplay riêng (ví dụ `HandTutorial`).
6. Chữ "Tap to play", CTA toàn màn sau endcard, `ui.openStore()` là của base: giữ nguyên.
7. Người kiểm **không** tính việc thiếu UI của game gốc là issue. Người kiểm **phải** báo issue (mức major) khi: còn UI/HUD/popup của game gốc trong scene hoặc code; endcard tự tạo; thắng/thua không gọi `ui.onWin()` / `ui.onLose()`; nút Install/logo của base bị xoá, ẩn hoặc đổi cấu trúc.
<!-- PF:FIXED-END -->

## Kinh nghiệm (AI cập nhật sau mỗi lần export)

- Nút gameplay thật sự là một phần luật chơi (ví dụ nút "bắn" duy nhất của game) là gameplay, không phải UI: dựng như object gameplay, ghi lý do vào `PORT_NOTES.md`.
- Gọi `ui.onWin()` / `ui.onLose()` sau tween kết thúc của gameplay (dùng `scheduleOnce` hoặc `tween().call`), không gọi nhiều lần: base tự chặn lần gọi thứ hai nhưng âm thanh có thể bị phát đôi nếu game tự phát thêm.
