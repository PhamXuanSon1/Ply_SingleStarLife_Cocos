---
name: pcf-variation-design
description: Cách hiểu yêu cầu và thiết kế creative cho playable ads trên Playable Creative Factory - level mới, độ khó, đổi vật thể/skin, đổi màu/theme, lấy cảm hứng từ video/HTML tham khảo, kết hợp hai thể loại, level người dùng tự định nghĩa; tiêu chí người duyệt dùng để chấm. Đọc khi tạo, sửa hoặc duyệt creative.
---

# Thiết kế creative cho playable

<!-- PCF:FIXED-START (tool kiểm tra: khối này không được sửa) -->
## Tiêu chí đạt (người duyệt chấm theo đây)

1. **Khớp yêu cầu** của người dùng (đúng số lượng, đúng hướng); yêu cầu bổ sung trong lúc chạy ưu tiên cao nhất.
2. **Giữ luật cốt lõi** (`contract.coreRules`); scope `data` không đổi code.
3. **Chơi được**: level giải được, không thắng ngay, không kẹt cứng; thắng/thua vẫn qua `ui.onWin()` / `ui.onLose()`.
4. **Dễ nhìn trên điện thoại dọc** (1080×2350): vật thể rõ, không chồng lấn, không ra ngoài khung, màu phân biệt được (kể cả người mù màu đỏ-xanh lá: đừng chỉ dựa vào đỏ/xanh lá), không màn trống.
5. **Khác biệt thật**: mỗi creative khác nền và khác nhau trong cùng job (bố cục, vật thể hoặc theme), không chỉ đổi một con số.
6. Playable ngắn (thường 15–40 giây tới endcard): level không quá dài, thắng được trong vài chục lần chạm.
<!-- PCF:FIXED-END -->

## Hiểu yêu cầu

| Người dùng nói | Hiểu thành |
|---|---|
| "level mới", "map khác", "thêm level" | đổi `level` (bố cục, số lượng, màu theo id), giữ params/skin |
| "khó hơn / dễ hơn", "khó dần" | số vật thể, số màu, độ chật, thứ tự bất lợi, thời gian/lượt (nếu params có); dàn đều từ dễ tới khó |
| "biến A thành B", "đổi nhân vật / xe / con vật" | skin slot (`prefab` nếu có asset cùng cấu trúc; không thì `mesh`/`material`/`sprite`/`tint`) |
| "màu", "theme", "mùa đông", "neon" | `palette` + `skin.*.tint` + nền (slot `bg` nếu có) |
| "giống video / HTML này" | lấy bố cục, nhịp, số lượng, màu, vật thể từ nguồn chính trong `sources.md`; ghi đã lấy gì vào `notes` |
| "kết hợp với <thể loại>" | scope logic: cơ chế mới sau cờ feature + level tận dụng cơ chế đó; scope data: chỉ mượn hình thức (theme/vật thể/bố cục) và ghi "Cần scope logic" |
| "sửa logic", "thêm luật" | scope logic, cờ feature, mặc định tắt |
| dán JSON / mô tả bố cục cụ thể | làm đúng như mô tả, chỉ chuẩn hoá theo schema; chỗ mô tả thiếu thì chọn hợp lý và ghi vào `notes` |

Yêu cầu mơ hồ với N creative: chia thành N hướng khác nhau (ví dụ 2 dễ + 2 vừa + 2 khó, hoặc mỗi creative một theme), ghi kế hoạch vào `plan.md`.

## Mẹo thiết kế level playable

- Mở đầu dễ thấy nước đi đầu tiên (tay hướng dẫn trỏ vào đó nếu game có).
- Có "khoảnh khắc thoả mãn" (combo, dọn sạch, vật thể lớn) trước khi thắng.
- Độ khó qua: thêm 1 màu/loại, tăng số vật thể 15–30%, giảm chỗ trống, đặt vật thể chặn; đừng tăng mọi thứ cùng lúc.
- Kiểm giải được bằng `creatives/validate.js` (nếu có) và chơi thử đường thắng với level khó nhất.
- Tên creative: ngắn, nói khác biệt ("Tàu hoả · 4 màu · khó"), không đặt "Level 2".

## Kinh nghiệm (AI cập nhật sau mỗi job)

- Yêu cầu "dễ / tương đương khác bố cục / khó" = 3 creative độ khó tăng dần: dễ = bớt xe+cabin, bớt cột, thêm slot; tương đương = giữ số lượng, đổi cách xếp rõ rệt (cụm sát mép chừa lối giữa); khó = thêm xe/cabin, bớt slot [Bustopia, 2026-11-25]
- Bố cục "khác rõ rệt" phải khác ở ảnh chụp, không chỉ khác số: xếp chồng nhiều tầng bị bỏ vì khó đọc, dùng cụm 2×2 hai bên [Bustopia, 2026-11-25]
- Level khó nên còn ít nhất vài chục đường thắng theo solver (c0003 ~138), người chơi bất cẩn thua là chủ ý nhưng không để chỉ 1-2 đường [Bustopia, 2026-11-25]
