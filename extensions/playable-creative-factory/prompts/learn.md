# Giai đoạn cuối: RÚT KINH NGHIỆM, cập nhật skill

Job `{{JOB}}` của game `{{GAME}}` vừa xong (kết quả: **{{RESULT}}**). Nhiệm vụ: cập nhật các skill `pcf-*` (bản làm việc ở `{{JOBDIR}}/learn/skills/`) để **lần sau** tạo creative đúng ý hơn, ít vòng sửa hơn, tốn ít token hơn. Tool sẽ chép các skill này về thư viện dùng chung sau khi bạn xong.

**Chỉ được ghi vào `{{JOBDIR}}/learn/`.** Không sửa project game.

## Số liệu

{{STATS}}

## Đọc (lướt, đừng đọc lại toàn bộ log)

1. `{{JOBDIR}}/prompt.md` và `{{JOBDIR}}/requests.md` (nếu có): yêu cầu của người dùng. Yêu cầu bổ sung giữa chừng cho thấy AI đã hiểu sai / thiếu gì.
2. `{{JOBDIR}}/review/round-*/report.md` + `result.json`: issue người duyệt bắt được, nhất là issue lặp lại qua nhiều creative / nhiều vòng.
3. `{{JOBDIR}}/lessons.md`, `generate-report.md`, `onboard-report.md` (nếu có data hoá), `plan.md`.
4. `creatives/board.json`: creative nào người dùng đã **duyệt / loại** trước đây (và `note`): tín hiệu mạnh nhất về gu của người dùng. So với nhận xét của AI duyệt.
5. Khi cần biết chỗ tốn thời gian: `grep` trong `{{JOBDIR}}/logs/*.jsonl`, không đọc nguyên file.
6. Skill hiện tại: `{{JOBDIR}}/learn/skills/pcf-*/SKILL.md`, `pcf-creative-playbook/history.md`.

## Cập nhật skill

- Mỗi kinh nghiệm: **một dòng hành động được** ("Khi X thì làm Y vì Z"), kèm `[{{GAME}}, {{DATE}}]`. Không kể chuyện, không lặp điều CLAUDE.md / skill khác đã nói.
- Ưu tiên: (1) cách hiểu yêu cầu người dùng hay bị sai và cách hiểu đúng; (2) lỗi creative hay gặp (không giải được, khó nhìn, trùng lặp, lệch yêu cầu) và cách phát hiện sớm; (3) bước tốn thời gian/token và cách rút ngắn; (4) mẹo data hoá cho từng kiểu gameplay.
- Chung → `pcf-creative-playbook`. Hợp đồng / runtime / data hoá → `pcf-json-contract` mục Kinh nghiệm. Thiết kế creative, gu người dùng → `pcf-variation-design` mục Kinh nghiệm.
- Riêng một **thể loại** (sort, match-3, merge, parking, runner…) → `pcf-genre-<thể-loại>/SKILL.md` (tạo mới nếu chưa có, frontmatter `name` + `description`; nội dung: nên tạo biến thể nào, tham số nào tạo độ khó, bẫy khiến level không giải được). Thêm một dòng trỏ tới nó trong mục "Theo thể loại" của playbook.
- **Gộp, không chỉ thêm**: trùng thì gộp, sai thì sửa hoặc xoá, dài thì rút gọn. Mỗi `SKILL.md` tối đa **{{MAX_LINES}} dòng**.
- **Không sửa** khối giữa `<!-- PCF:FIXED-START` và `<!-- PCF:FIXED-END -->` (tool từ chối). Không sửa `history.md`. Không ghi đường dẫn máy cá nhân hay tên asset riêng của game này vào skill chung (trừ skill thể loại khi là ví dụ).
- Không có gì đáng học thì không sửa.

## Kết quả

Viết `{{JOBDIR}}/learn/summary.md`: thay đổi theo từng skill (một dòng mỗi mục) và 3 việc nên làm khác ở lần sau. In `PCF_PROGRESS` sau mỗi skill đã cập nhật.
