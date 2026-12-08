---
name: pf-port-playbook
description: Sổ tay kinh nghiệm của Playable Factory khi port game (video/APK/Unity) sang playable Cocos: thứ tự làm nhanh nhất, lệnh hay dùng, lỗi hay gặp, mẹo tiết kiệm token, kinh nghiệm theo thể loại game. Đọc ở đầu mọi giai đoạn phân tích, dựng, sửa, kiểm tra.
---

# Sổ tay port game của Playable Factory

Sổ tay này được AI cập nhật sau mỗi lần export (giai đoạn "Rút kinh nghiệm"). Bảng thống kê các lần chạy ở `history.md` cùng thư mục (tool tự ghi).

<!-- PF:FIXED-START (tool kiểm tra: khối này không được sửa) -->
## Nguyên tắc cố định

- Mục tiêu theo thứ tự: **logic khớp 100%** → màu/hình → âm thanh → timing. Không đánh đổi logic để lấy hình.
- Tiết kiệm token: đọc bản tóm tắt trước bản gốc (contact sheet trước frame, `u2c.py` trước YAML thô, `grep`/`Glob` trước `Read`), đọc file lớn theo đoạn, không đọc lại file đã đọc trong cùng phiên trừ khi đã đổi, không in log build dài ra màn hình (lọc lỗi bằng `grep`).
- Mỗi thông tin chỉ ghi một chỗ: số liệu và luật ở `.factory/spec.md`, khác biệt và giả định ở `PORT_NOTES.md`.
- Xem thêm skill `pf-base-ui` (UI) và `pf-level-data` (level JSON, Level Editor).
- **Không để lại trình duyệt headless** (mỗi lần chạy sót là hàng chục tiến trình Edge, máy người dùng lag): chỉ mở trình duyệt qua `node .factory/tools/playtest.js`, không tự chạy `msedge` / `chrome` / `start`. Một lần một playtest, không chạy song song. Kịch bản ngắn: tổng `wait` dưới 60 s, `--boot` tối đa 60000; không bọc bằng `timeout` ngắn hơn thời gian kịch bản (bị giết giữa chừng thì trình duyệt không được đóng). Playtest bị ngắt, treo hoặc lỗi thì chạy `node .factory/tools/reap.js` trước khi chạy lại (nó cũng dọn tiến trình Cocos build thừa). **Không tự chạy `CocosCreator.exe`**: mỗi lần build CLI tạo cửa sổ khởi động Cocos và để lại mục thừa trong Alt+Tab của người dùng. Chỉ build qua `node .factory/tools/cocos-build.js` và gom mọi sửa đổi rồi build **một lần** (xem bảng "Lệnh hay dùng"), đừng build lại sau mỗi chỉnh nhỏ.
<!-- PF:FIXED-END -->

## Thứ tự làm nhanh

1. Phân tích: `.factory/detect/*.txt` → contact sheet video → dữ liệu level → script C# luật chơi → màu/âm. Chọn level ngay khi xem xong contact sheet.
2. Dựng: level JSON + script chuyển đổi → component gameplay đọc JSON → scene → âm thanh → Level Editor (adapter + selftest) → build → playtest.
3. Build lần đầu chậm (~1,5 phút, import asset); các lần sau nhanh hơn. Gom nhiều sửa đổi rồi mới build lại.

## Lệnh hay dùng

- `node .factory/tools/cocos-build.js` (exit 0 = OK) · `node .factory/tools/playtest.js --help`
- `python -B -P tools/unity-port/u2c.py validate assets` · `check-scripts .` · `check-ts .` (cần build một lần để có `temp/declarations`)
- `node extensions/level-editor/selftest.js`

## Lỗi hay gặp

- Sửa `.scene`/`.prefab` bằng tay: `__id__` lệch khi chèn node giữa mảng. Thêm node vào cuối mảng và cập nhật `_children`/`_parent`; chạy `validate assets` sau mỗi lần sửa.
- Asset mới thiếu `.meta` hoặc trùng uuid với asset khác: luôn sinh uuid mới.
- Playtest chụp quá sớm khi scene chưa load: dùng bước `waitFor` trước `shot`.

## Sự cố trên máy người dùng: mục cửa sổ "ma" trong Alt+Tab

Dấu hiệu: Alt+Tab có hàng chục mục "Cocos Creator | <tên game>" / Edge, thumbnail trống, bấm tắt không được. Nguyên nhân thường gặp: tiến trình Edge headless / Cocos build bị bỏ lại làm CPU 100%, Explorer bỏ lỡ thông báo xoá cửa sổ nên giữ mục cũ (cửa sổ đã mất, mục còn). Xử lý theo thứ tự:
1. `node .factory/tools/reap.js` (dọn tiến trình thừa, an toàn, không đụng editor và Edge/Chrome thường của người dùng).
2. `powershell -NoProfile -ExecutionPolicy Bypass -File .factory/tools/windows.ps1` liệt kê cửa sổ thật. Mục trong Alt+Tab mà không có ở đây (hoặc tiêu đề khác hẳn, ví dụ "Cocos Creator - <game>" so với "PlayScene.scene - <game> - Cocos Creator 3.8.8") là mục ma, đóng từng cái không được.
3. Chỉ khi đã loại trừ tiến trình thừa: **hỏi người dùng** rồi mới chạy `Stop-Process -Name explorer -Force` (taskbar nháy vài giây, cửa sổ File Explorer đang mở đóng; Windows tự mở lại Explorer, không thì chạy `explorer.exe`; editor Cocos và app khác không bị ảnh hưởng). Không tự chạy khi chưa được đồng ý; lệnh bị hệ thống chặn thì đưa lệnh cho người dùng tự chạy. Sau đó nhờ họ Alt+Tab kiểm tra: AI không nhìn được danh sách Alt+Tab.

## Theo thể loại game

- (chưa có: thêm mục `### <thể loại>` với cơ chế đặc trưng, cách dựng nhanh, bẫy hay gặp)

## Kinh nghiệm theo lần export

- (chưa có: mỗi dòng một kinh nghiệm hành động được, kèm `[tên game, ngày]`)
