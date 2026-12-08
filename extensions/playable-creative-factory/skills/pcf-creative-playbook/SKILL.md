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
- **Không để lại trình duyệt headless** (mỗi lần chạy sót là hàng chục tiến trình Edge, máy người dùng lag): chỉ mở trình duyệt qua `playtest.js` / `pcf.js shot`, không tự chạy `msedge` / `chrome` / `start`. Một lần một playtest, không chạy song song. Kịch bản ngắn: tổng `wait` dưới 60 s, `--boot` tối đa 60000; không bọc bằng `timeout` ngắn hơn thời gian kịch bản (bị giết giữa chừng thì trình duyệt không được đóng). Lệnh playtest/shot bị ngắt, treo hoặc lỗi thì chạy `node .pcf/tools/pcf.js reap` trước khi chạy lại; xong mỗi creative cũng chạy `reap` một lần (`reap` cũng dọn tiến trình Cocos build thừa). **Không tự chạy `CocosCreator.exe`**: mỗi lần build CLI tạo cửa sổ khởi động Cocos và để lại mục thừa trong Alt+Tab của người dùng. Chỉ build qua `node .pcf/tools/cocos-build.js`, gom mọi sửa đổi rồi build **một lần**; editor đang mở project thì không build mà dùng preview của editor (`pcf.js refresh` rồi `pcf.js shot`).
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

## Sự cố trên máy người dùng: mục cửa sổ "ma" trong Alt+Tab

Dấu hiệu: Alt+Tab có hàng chục mục "Cocos Creator | <tên game>" / Edge, thumbnail trống, bấm tắt không được. Nguyên nhân thường gặp: tiến trình Edge headless / Cocos build bị bỏ lại làm CPU 100%, Explorer bỏ lỡ thông báo xoá cửa sổ nên giữ mục cũ (cửa sổ đã mất, mục còn). Xử lý theo thứ tự:
1. `node .pcf/tools/pcf.js reap` (dọn tiến trình thừa, an toàn, không đụng editor và Edge/Chrome thường của người dùng).
2. `powershell -NoProfile -ExecutionPolicy Bypass -File .pcf/tools/windows.ps1` liệt kê cửa sổ thật. Mục trong Alt+Tab mà không có ở đây (hoặc tiêu đề khác hẳn, ví dụ "Cocos Creator - <game>" so với "PlayScene.scene - <game> - Cocos Creator 3.8.8") là mục ma, đóng từng cái không được.
3. Chỉ khi đã loại trừ tiến trình thừa: **hỏi người dùng** rồi mới chạy `Stop-Process -Name explorer -Force` (taskbar nháy vài giây, cửa sổ File Explorer đang mở đóng; Windows tự mở lại Explorer, không thì chạy `explorer.exe`; editor Cocos và app khác không bị ảnh hưởng). Không tự chạy khi chưa được đồng ý; lệnh bị hệ thống chặn thì đưa lệnh cho người dùng tự chạy. Sau đó nhờ họ Alt+Tab kiểm tra: AI không nhìn được danh sách Alt+Tab.

## Theo thể loại game

- Sort/xếp hàng khách-xe-cabin (bus jam): `pcf-genre-sort-queue`.

## Kinh nghiệm theo job

- Khi level cần solver: viết solver trừu tượng (sim.js) ngay từ creative khó nhất, rồi chỉ playtest đường thắng nó đưa ra; tránh thử-sai bằng playtest (47 lượt generate) [Bustopia, 2026-11-25]
- Khi playtest có tutorial chặn chạm: đọc ghi chú tutorial trong lessons.md/onboard-report trước (hold xe, nút 2x), nếu không bước chạm sẽ bị nuốt [Bustopia, 2026-11-25]
- Khi viết script trích dữ liệu trên Windows: dùng Write tạo file .py/.js, không heredoc (mất `\`), /tmp của bash khác Windows [Bustopia, 2026-11-25]
- Khi yêu cầu "thêm màu/tính năng" nhưng palette/enum chỉ có sẵn N giá trị: đừng cố, làm khó bằng cách khác (thêm xe/cabin, bớt slot) và ghi rõ "cần scope logic" trong báo cáo [Bustopia, 2026-11-25]
- Khi creative bị người duyệt chấm pass vòng 1 (3/3): kiểm validate + shot + 1 playtest là đủ, không cần thêm vòng [Bustopia, 2026-11-25]
