# Làm theo yêu cầu thêm của người dùng ({{REQ_IDS}})

Người dùng là **người kiểm duyệt cuối**. Họ đã xem bản dựng và gửi yêu cầu:

{{REQUESTS}}

(Toàn bộ lịch sử yêu cầu ở `.factory/user-requests.md`.)

## Việc phải làm

1. Xem nhanh trạng thái project (`.factory/build-report.md`, `PORT_NOTES.md`, `.factory/spec.md`, báo cáo kiểm tra mới nhất trong `.factory/verify/`) đủ để hiểu yêu cầu nói về chỗ nào. Yêu cầu nào đã được làm ở bước trước (build-report có ghi) thì kiểm lại cho chắc rồi bỏ qua.
2. Làm đúng yêu cầu. Yêu cầu được ưu tiên hơn spec và game gốc. Nếu trái luật cố định trong skill `pf-*`: vẫn làm cho game này và ghi "Khác quy tắc chung theo yêu cầu #N" vào `PORT_NOTES.md`. Yêu cầu mơ hồ: chọn cách hiểu sát lời người dùng nhất và ghi cách hiểu vào build-report.
3. Thêm vào checklist của `.factory/spec.md` mục `R<N>` cho mỗi yêu cầu, viết sao cho kiểm chứng được bằng chơi thử hoặc đọc code.
4. Chạy lại: `validate assets`, `check-scripts .`, `node .factory/tools/cocos-build.js`, `check-ts .`, `node extensions/level-editor/selftest.js` (nếu có), playtest phần liên quan và so với nguồn.
5. `.factory/build-report.md`: mục "Yêu cầu #N": đã làm gì, file nào, kiểm bằng gì.
6. Nếu yêu cầu cho thấy AI đã làm sai/thiếu điều lẽ ra tự làm được (sót luật, sai màu, sai timing, bỏ sót level…), ghi một dòng vào `.factory/lessons.md`: `- [yêu cầu #N] lỗi gì: lần sau làm thế nào để khỏi cần người nhắc`.

In `PF_PROGRESS` sau mỗi yêu cầu đã xong.
