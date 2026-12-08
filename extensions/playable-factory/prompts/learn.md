# Giai đoạn cuối: RÚT KINH NGHIỆM, cập nhật skill

Lần export game `{{NAME}}` vừa xong (kết quả: **{{RESULT}}**). Nhiệm vụ: cập nhật các skill `pf-*` (bản làm việc ở `.factory/learn/skills/`) để **lần export sau** giống game hơn, nhanh hơn và tốn ít token hơn. Tool sẽ chép các skill này về thư viện skill dùng chung sau khi bạn xong.

**Chỉ được ghi vào `.factory/learn/`** (sửa skill trong `.factory/learn/skills/pf-*/`, tạo skill mới `.factory/learn/skills/pf-genre-*/`). Không sửa project game (assets, settings, scripts, PORT_NOTES…).

## Số liệu lần chạy này

{{STATS}}

## Đọc (theo thứ tự, đọc lướt, đừng đọc lại toàn bộ log)

0. `.factory/user-requests.md`: **yêu cầu của người kiểm duyệt cuối là bài học giá trị nhất**. Mỗi yêu cầu sửa lỗi cho thấy AI đã làm sai/thiếu điều gì: rút thành quy tắc để lần sau làm đúng ngay từ đầu (không cần người nhắc).
0b. `.factory/sources.md` + bảng số liệu: nguồn nào thực sự hữu ích cho mặt nào, nguồn nào đọc tốn công mà ít giá trị → ghi vào playbook để lần sau đọc đúng nguồn.
1. `.factory/lessons.md` (ghi chú các giai đoạn tự để lại, nếu có).
2. `.factory/verify/round-*/report.md`: issue người kiểm bắt được, nhất là issue lặp lại qua nhiều vòng và issue bên dựng cãi đúng.
3. `.factory/build-report.md`, `PORT_NOTES.md` (Khác game gốc, Giả định), `.factory/analysis-summary.md`.
4. Nếu cần biết chỗ tốn thời gian: `grep` trong `.factory/logs/*.jsonl` (ví dụ lệnh build lặp lại, lỗi lặp lại), không đọc nguyên file.
5. Các skill hiện tại: `.factory/learn/skills/pf-*/SKILL.md` và `.factory/learn/skills/pf-port-playbook/history.md` (lịch sử các lần chạy trước).

## Cập nhật skill

- Mỗi kinh nghiệm: **một dòng hành động được** ("Khi X thì làm Y vì Z"), kèm `[{{NAME}}, {{DATE}}]`. Không kể chuyện, không lặp điều `CLAUDE.md`/docs đã nói.
- Ưu tiên ghi: (1) luật/cơ chế hay bị sót và cách phát hiện sớm; (2) bước tốn nhiều thời gian/token và cách rút ngắn (lệnh cụ thể, file cần đọc, file không cần đọc); (3) lỗi build/scene/meta lặp lại và cách tránh; (4) cách tìm dữ liệu level, cách viết adapter Level Editor nhanh.
- Kinh nghiệm chung → `pf-port-playbook` (mục phù hợp). UI → `pf-base-ui` mục Kinh nghiệm. Level data / editor → `pf-level-data` mục Kinh nghiệm.
- Kinh nghiệm riêng một **thể loại** (match-3, sort, merge, runner, screw, parking…) → skill `pf-genre-<thể-loại>/SKILL.md` (tạo mới nếu chưa có, có frontmatter `name` và `description` nêu rõ thể loại; nội dung: cơ chế đặc trưng, schema level hay gặp, cách dựng nhanh, bẫy hay gặp). Ghi thêm một dòng trỏ tới nó trong mục "Theo thể loại" của playbook.
- **Gộp, không chỉ thêm**: kinh nghiệm trùng thì gộp; kinh nghiệm cũ bị lần này chứng minh sai thì sửa hoặc xoá; mục quá dài thì rút gọn. Mỗi `SKILL.md` tối đa **{{MAX_LINES}} dòng**: skill gọn thì lần sau đọc tốn ít token hơn.
- **Không sửa** các khối giữa `<!-- PF:FIXED-START` và `<!-- PF:FIXED-END -->` (tool từ chối file có khối này bị đổi). Không sửa `history.md` (tool tự ghi). Không ghi đường dẫn máy cá nhân, tên file asset riêng của game này vào skill chung.
- Không có gì đáng học thì không sửa.

## Kết quả

Viết `.factory/learn/summary.md`: danh sách thay đổi theo từng skill (thêm / sửa / xoá, một dòng mỗi mục) và 3 việc nên làm khác đi ở lần export sau. In `PF_PROGRESS` sau mỗi skill đã cập nhật.
