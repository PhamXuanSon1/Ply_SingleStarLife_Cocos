# Sửa creative theo người duyệt (vòng {{ROUND}}/{{MAX_ROUNDS}})

Người duyệt độc lập (hoặc tool) chưa cho đạt các creative sau. Sửa từng cái cho tới khi đạt; giữ nguyên id và tên file.

{{FAILING}}

## Cách sửa

1. Lỗi JSON: sửa cho `node .pcf/tools/pcf.js validate <id>` sạch.
2. Lỗi khi chạy / chụp (game không lên, creative không được áp dụng): đọc lỗi, kiểm runtime / asset trong `CreativeAssets.prefab`, chạy lại `pcf.js shot <id>`.
3. Issue của người duyệt: làm theo `fix_hint` nếu hợp lý; không đồng ý thì sửa theo cách khác đạt cùng mục tiêu và ghi lý do vào báo cáo. Không "lách" người duyệt bằng cách sửa `notes`.
4. Đừng làm hỏng creative đã đạt và creative cũ (scope logic: cờ feature mặc định tắt).
5. Kiểm lại: validate, shot + xem ảnh, playtest đường thắng với level đổi bố cục.
6. Cập nhật `{{JOBDIR}}/generate-report.md` mục "Sửa vòng {{ROUND}}". Lỗi do mình lẽ ra tự tránh được: thêm một dòng vào `{{JOBDIR}}/lessons.md`.

In `PCF_PROGRESS` sau mỗi creative đã sửa.
