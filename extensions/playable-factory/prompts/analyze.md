# Giai đoạn 1/3: PHÂN TÍCH game gốc

Mục tiêu: thu **đủ bằng chứng** về game gốc để giai đoạn sau dựng lại 1 level giống 100% về logic, luật chơi, màu sắc, âm thanh, timing. Giai đoạn này **chưa viết code gameplay, chưa sửa scene**.

Đầu vào có: {{INPUT_SUMMARY}}

## Việc phải làm

1. Đọc 3 skill `pf-*` (phần chung), `CLAUDE.md`, `docs/06-port-from-unity.md` (§0, §1, §5, §6, §8), `docs/00-new-project.md`, `tools/unity-port/README.md`.
1b. Đọc mục "Ưu tiên nguồn" (phần chung) và đi theo thứ tự đó cho từng mặt.
1c. **Playable HTML mẫu** (nếu có): đọc `.factory/html/index.md`. Chạy bằng playtest (`--dir .factory/html/src --stub-sdk`, chụp/`record` các mốc) để có frame như video, đo màu bằng bước `pixel`, đo timing. Asset đã tách ở `.factory/html/assets`, `html/zip-N`: ghi cái nào dùng lại được (đã tối ưu web) vào spec. Bản Cocos: đọc JSON trong `import` lấy vị trí, màu, kích thước, thông số component; tìm dữ liệu level trong JSON. JS minify: `grep -o '.\{0,200\}từ_khoá.\{0,200\}'` thay vì đọc cả file. Playable có thể đơn giản hoá so với game thật: ghi chỗ khác nhau, và theo nguồn ưu tiên.
2. **Video** (nếu có): xem hết contact sheet trong `.factory/video/sheets/` theo thứ tự, rồi xem frame chi tiết ở các đoạn có thao tác/chuyển cảnh. Ghi lại dòng thời gian: mỗi thao tác của người chơi (chạm ở đâu, kéo từ đâu tới đâu), phản hồi của game, hiệu ứng, tutorial/tay hướng dẫn, thắng/thua, endcard, text trên màn hình. Cần mịn hơn thì tách thêm frame bằng ffmpeg vào `.factory/video/zoom/`. Dùng `audio-onsets.json` để biết thời điểm có âm thanh và khớp với sự kiện trên hình.
3. **APK** (nếu có): đọc `.factory/detect/apk.txt`, làm theo docs/06 §1–§2. Dùng lệnh `u2c.py apk-inventory / apk-export / apk-audio / strings / glsl` (cài venv bằng `tools/unity-port/setup-venv.ps1` nếu thiếu UnityPy). Xuất asset ra `.factory/extracted/apk/` (mesh glb, texture png, audio, cây GameObject, màu material).
4. **Project Unity / export AssetRipper** (nếu có): đọc `.factory/detect/unity.txt`, làm theo docs/06 §3–§4: `project-scan`, tìm scene gameplay, `components`, `mat-info`, `world`, `particle-info`, đọc script C#, ScriptableObject, TextAsset level, AnimationClip/Controller, UnityEvent. Đi đủ 18 mục của bảng §6.1.
5. **Dữ liệu level** (skill `pf-level-data`): tìm nơi game gốc lưu level (ScriptableObject, TextAsset, prefab level, mảng trong manager), đọc class C# để hiểu từng trường. Xuất **mọi level tìm được** ra `.factory/extracted/levels/raw/` (giữ nguyên dạng gốc) và ghi vào spec: nguồn, schema (bảng trường → ý nghĩa → kiểu), số level, cách đổi toạ độ/id sang Cocos. Chọn **level sẽ dựng** (quy tắc 5 ở phần chung) và lấy toàn bộ dữ liệu của level đó (bố cục, số lượng, màu từng object, thứ tự spawn, độ khó).
5b. **UI của game gốc** (skill `pf-base-ui`): liệt kê các UI sẽ bỏ (HUD, menu, popup, nút) để giai đoạn dựng không port. Chỉ ghi chú, không lấy asset UI. Lấy logo/icon game (nếu có) vào `.factory/extracted/logo.png` để thay ảnh logo của base.
6. Màu sắc: lấy màu từ material/texture/RenderSettings của nguồn; đo màu pixel trên frame video cho nền và các object gameplay (ghi hex). Không cần đo màu UI của game gốc. Ghi cấu hình ánh sáng/camera theo §5.
7. Âm thanh: liệt kê mọi clip, sự kiện nào phát clip nào, volume, pitch, loop, BGM có/không. Xuất clip ra `.mp3` vào `.factory/extracted/audio/` (APK: `apk-audio`; Unity: copy rồi chuyển bằng ffmpeg). Không có nguồn âm thanh nào thì có thể cắt từ `video/audio.mp3` đúng đoạn theo onset, ghi rõ trong spec.
8. Asset hình: sprite, texture, mesh, font cần cho gameplay của level (không lấy asset UI của game gốc) → `.factory/extracted/` (chưa đưa vào `assets/`). Không có nguồn ngoài video thì ghi rõ asset nào phải vẽ/dựng lại và mô tả kích thước, màu.

## Kết quả bắt buộc

- `PORT_NOTES.md` ở gốc project game, theo mẫu docs/06 §8 (Nguồn, Màu sắc & ánh sáng, Ánh xạ logic (bảng mọi method/UnityEvent/animation event; cột Cocos để "chưa port"), Khác game gốc, Giả định chưa có bằng chứng, Câu hỏi còn mở).
- `.factory/spec.md`: bản đặc tả level, đủ để người khác dựng lại mà không cần xem nguồn:
  1. Tóm tắt game, level đã chọn và lý do.
  2. Bố cục màn: camera, kích thước, vị trí, góc, scale từng object (đổi sang toạ độ Cocos theo §5.4), dọc/ngang.
  3. Luật chơi đầy đủ: input (đích chạm, kéo, thả, thả giữa chừng), state machine, điều kiện thắng, điều kiện thua, giới hạn (thời gian, số lượt), mọi số liệu (chép nguyên từ dữ liệu, ghi nguồn từng số).
  4. Dòng thời gian từ video: bảng `giây | sự kiện | ghi chú`.
  5. Màu: bảng `thành phần | hex | nguồn (material / đo pixel frame f_XXXX)`.
  6. Âm thanh: bảng `sự kiện | file .mp3 trong .factory/extracted | volume | pitch | loop`.
  7. Hiệu ứng, tween (duration, ease, delay), particle, tay hướng dẫn. Kết thúc: lúc nào gọi `ui.onWin()` / `ui.onLose()` của base (endcard của game gốc không dựng). Danh sách UI game gốc sẽ bỏ.
  7b. Dữ liệu level: nguồn, schema, số level, level được dựng là file nào, quy tắc đổi toạ độ/id; thiết kế adapter Level Editor (giá trị ô → màu, loại object).
  8. Danh sách asset cần đưa vào `assets/` (đường dẫn nguồn trong `.factory/extracted` → đích).
  9. **Checklist kiểm tra**, mỗi mục kiểm chứng được bằng chơi thử hoặc đọc code, có mã:
     - `D1, …`: dữ liệu level và Level Editor (đủ level từ nguồn, gameplay đọc từ JSON, selftest đạt);
     - `U1, …`: UI theo base (không còn UI game gốc, thắng/thua gọi endcard base, logo + Install của base còn nguyên);
     - `L1, L2, …`: logic và luật chơi (mỗi luật, mỗi điều kiện thắng/thua, mỗi phản hồi khi chạm đúng/sai, mỗi số liệu quan trọng);
     - `V1, …`: hình ảnh và màu của gameplay (bố cục, màu nền, màu object, font, hiệu ứng);
     - `A1, …`: âm thanh (sự kiện → âm, BGM);
     - `T1, …`: timing (độ dài tween, delay, nhịp spawn) so với video.
     Viết đủ chi tiết: checklist này là chuẩn để giai đoạn kiểm tra chấm "giống 100%".
- `.factory/analysis-summary.md`: 10–20 dòng tóm tắt những gì đã tìm thấy và những gì còn thiếu bằng chứng.

In `PF_PROGRESS` sau mỗi bước ở trên. Kết thúc bằng một đoạn ngắn: level đã chọn, số mục checklist, rủi ro lớn nhất.
