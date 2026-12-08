---
name: pcf-genre-sort-queue
description: Thể loại xếp hàng/sort khách lên xe theo màu (bus jam, cabin cột chạm lấy khách). Biến thể nên tạo, tham số tạo độ khó, bẫy level không giải được.
---

# Thể loại: sort khách vào xe theo màu

- Biến thể nên tạo: dễ (ít xe, 2 cột cabin, nhiều slot), tương đương bố cục khác (cụm xe 2×2 hai mép), khó (nhiều xe/cabin, ít slot) [Bustopia, 2026-11-25]
- Tham số độ khó: số slot chờ (ít = khó nhất), số xe/cabin, số cột (1..3), số màu [Bustopia, 2026-11-25]
- Bẫy: tổng khách mỗi màu phải bằng tổng ghế màu đó; slot quá ít làm level không thắng được; kiểm bằng solver trừu tượng trước khi playtest [Bustopia, 2026-11-25]
- Cột cabin tự căn giữa khi một cột hết: toạ độ chạm trong playtest đổi theo, chụp lại ảnh trước khi chạm [Bustopia, 2026-11-25]
- Số màu bị khoá bởi palette/enum trong code: không "thêm màu" được nếu không scope logic [Bustopia, 2026-11-25]
