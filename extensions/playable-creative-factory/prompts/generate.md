# Giai đoạn: TẠO {{COUNT}} CREATIVE

## Yêu cầu của người dùng

```
{{USER_PROMPT}}
```

- Số creative: **{{COUNT}}**, dùng đúng các id: {{IDS}} → `creatives/levels/<id>.json`.
- Dựa trên: {{BASE_ON}}.
- Phạm vi: {{SCOPE_RULES}}

## Đầu vào tham khảo

{{INPUTS}}

{{SOURCE_PLAN}}

## Việc phải làm

1. Đọc `creatives/contract.json` (luật cốt lõi, params, skin slot, feature, palette, asset), creative làm nền, `creatives/validate.js` (nếu có), skill `pcf-variation-design`. Chỉ đọc code gameplay khi cần hiểu ý nghĩa một trường.
2. **Hiểu yêu cầu**: tách thành các thay đổi cụ thể (level, params, skin, palette, text, feature). Yêu cầu mơ hồ: chọn cách hiểu sát lời người dùng nhất và **đa dạng hoá** giữa các creative (mỗi creative một hướng khác nhau rõ ràng, không chỉ đổi một con số). Có đầu vào tham khảo: lấy bố cục / màu / nhịp / vật thể từ đó (đọc nguồn chính trong bảng đánh giá trước, đừng đọc hết).
3. **Kế hoạch ngắn** vào `{{JOBDIR}}/plan.md`: mỗi id một dòng: tên, ý tưởng, khác nền ở đâu, độ khó dự kiến.
4. **Asset mới** (nếu yêu cầu cần vật thể / hình mà kho chưa có): ưu tiên asset có sẵn trong project; cần thêm thì tạo / chép asset vào `assets/` (tên file `A-Z a-z 0-9 _ - .`, có `.meta` uuid mới), đăng ký vào `CreativeAssets.prefab` và `contract.assets`. Asset lấy từ đầu vào tham khảo: chỉ asset nhỏ, cần thiết; ghi nguồn trong `notes`.
5. **Scope logic** (chỉ khi được phép): thêm hành vi mới trong script gameplay sau `creative.feature('<key>')`, khai báo `contract.features.<key>` (+ params mới trong `contract.params`), mặc định tắt. Creative cũ không đổi hành vi. Chạy `check-scripts .` và (khi build được) `check-ts .`.
6. **Viết từng creative** `creatives/levels/<id>.json`: `$schema` `pcf-creative/1`, `id`, `name` (ngắn, nói rõ khác gì, tiếng Việt), `base`, `tags` (vd. `level`, `skin`, `theme`, `hard`, `mix`), `level` (đầy đủ theo schema của game, không chỉ phần khác), `params` / `skin` / `palette` / `features` / `text` chỉ phần khác nền, `notes` (1–3 câu: ý tưởng, nguồn tham khảo, điều người duyệt nên để ý).
7. **Kiểm từng creative**:
   - `node .pcf/tools/pcf.js validate <id>…` sạch lỗi.
   - `node .pcf/tools/pcf.js shot <id>…` rồi **xem ảnh**: đúng ý tưởng, dễ nhìn trên điện thoại, vật thể không chồng lấn / ra ngoài khung, màu phân biệt được.
   - Level đổi bố cục: chơi thử đường thắng bằng `playtest.js --creative … --steps` (ít nhất với creative khó nhất và một creative bất kỳ) để chắc **giải được** và thắng / thua đúng.
8. **Báo cáo** `{{JOBDIR}}/generate-report.md`: mỗi creative một mục (đã làm gì, kiểm bằng gì, rủi ro), asset đã thêm, thay đổi code (scope logic), mục "Cần scope logic" nếu có phần yêu cầu không làm được bằng dữ liệu.

In `PCF_PROGRESS` sau mỗi creative đã xong (đã validate + xem ảnh).
