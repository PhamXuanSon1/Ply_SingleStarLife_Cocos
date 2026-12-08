---
name: pcf-creative-playbook
description: Sổ tay của Playable Creative Factory khi tạo creative (level/skin/màu/biến thể) bằng JSON trên project game đã export - thứ tự làm nhanh, lệnh hay dùng, lỗi hay gặp, mẹo tiết kiệm token, kinh nghiệm theo thể loại. Đọc ở đầu mọi giai đoạn data hoá, tạo, sửa, duyệt creative.
---

# Sổ tay Creative Factory

AI cập nhật sổ tay này sau mỗi job (giai đoạn "Rút kinh nghiệm"). Bảng thống kê các job ở `history.md` cùng thư mục (tool tự ghi).

<!-- PCF:FIXED-START (tool kiểm tra: khối này không được sửa) -->
## Nguyên tắc cố định

- Thứ tự ưu tiên: **chơi được + giữ luật cốt lõi** → khớp yêu cầu → dễ nhìn → khác biệt / hấp dẫn.
- Creative chỉ là JSON trên một scene (skill `pcf-json-contract`). Không sửa script lõi của base, không sửa runtime Creative, không ghi `active.json` / `board.json`.
- Tiết kiệm token: đọc `contract.json` thay vì đọc lại code gameplay; xem thumbnail / `pcf.js shot` thay vì playtest dài khi chỉ cần kiểm hình; `grep` trước `Read`; không in level JSON dài ra log.
- Mỗi thông tin một chỗ: luật và tham số ở `contract.json`, ý tưởng từng creative ở `plan.md` + `notes`, kết quả kiểm ở báo cáo của job.
<!-- PCF:FIXED-END -->

## Thứ tự làm nhanh

1. Data hoá (một lần): điểm vào level → `creative.level` → `applyParams` → skin slot → palette → `attach-loader` → contract + `c0000` → validate → `shot c0000`.
2. Tạo creative: contract → `plan.md` → viết JSON lần lượt → `validate` từng cái → `shot` cả loạt một lần → xem ảnh → playtest level khó nhất.
3. Editor đang mở project: sau khi sửa asset / script chạy `pcf.js refresh` trước khi shot / playtest. Editor không mở: `cocos-build.js` một lần sau khi sửa code (JSON creative không cần build lại: tool tiêm vào trang).

## Lệnh hay dùng

- `node .pcf/tools/pcf.js validate <id>…` · `contract` · `list` · `url` · `refresh` · `shot <id>…` · `attach-loader`
- `node .pcf/tools/playtest.js --url <URL> --creative creatives/levels/<id>.json --stub-sdk --steps '[{"wait":1500},{"tap":[0.5,0.6]},{"wait":800},{"shot":"sau"}]'`
- `python -B -P tools/unity-port/u2c.py validate assets` · `check-scripts .` · `check-ts .`

## Lỗi hay gặp

- Creative chụp ra giống hệt baseline: gameplay chưa đọc qua `creative.*` (thiếu `applyParams` / đọc level trước khi CreativeLoader chạy), hoặc tên section params sai tên class.
- `window.__pcf.id` khác id creative: scene chưa có CreativeLoader, hoặc chạy bản build release.
- Asset trong skin không hiện: chưa đăng ký vào `CreativeAssets.prefab` hoặc tên khác tên file.
- Prefab thay thế thiếu collider / script hành vi → chạm không ăn. Dùng prefab cùng cấu trúc, hoặc đổi mesh/sprite.

## Theo thể loại game

- (chưa có: thêm skill `pcf-genre-<thể-loại>` và một dòng trỏ tới nó ở đây)

## Kinh nghiệm theo job

- (chưa có: mỗi dòng một kinh nghiệm hành động được, kèm `[game, ngày]`)
