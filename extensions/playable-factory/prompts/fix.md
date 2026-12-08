# Sửa theo kết quả kiểm tra (vòng {{ROUND}}/{{MAX_ROUNDS}})

Người kiểm tra độc lập chấm bản dựng hiện tại:

- Logic: **{{LOGIC}}%** · Hình ảnh: {{VISUAL}}% · Âm thanh: {{AUDIO}}% · Timing: {{TIMING}}%
- Tóm tắt: {{SUMMARY}}
- Báo cáo đầy đủ: `.factory/verify/round-{{ROUND}}/report.md`

Danh sách issue (JSON):

```json
{{ISSUES}}
```

## Việc phải làm

1. Đọc báo cáo đầy đủ. Với mỗi issue, tự kiểm lại bằng chứng (video, nguồn APK/Unity, code). Issue đúng thì sửa tận gốc; issue sai (người kiểm hiểu nhầm) thì ghi lý do kèm bằng chứng vào `.factory/build-report.md` mục "Phản hồi kiểm tra vòng {{ROUND}}".
2. Sửa theo thứ tự blocker → major → minor. Luật bị sót thì bổ sung cả vào `.factory/spec.md` (checklist) và `PORT_NOTES.md`.
3. Giữ đúng quy ước của `CLAUDE.md` và các skill `pf-*` (không sửa script lõi, `@property`, mỗi file một Component, …).
4. Chạy lại đủ: `validate assets`, `check-scripts .`, `node .factory/tools/cocos-build.js`, `check-ts .`, `node extensions/level-editor/selftest.js`, và playtest các luồng liên quan tới issue đã sửa (so lại với frame gốc).
5. Cập nhật `.factory/build-report.md` và `PORT_NOTES.md`. Issue nào do thiếu kinh nghiệm (lần sau tránh được) thì ghi một dòng vào `.factory/lessons.md`.

In `PF_PROGRESS` sau mỗi nhóm issue đã sửa.
