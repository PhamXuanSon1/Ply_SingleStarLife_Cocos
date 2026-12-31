# PORT_NOTES: Singer Star Life (T27 / "Music Star Idle Simulator")

## Nguồn

| Nguồn | Ghi chú |
|---|---|
| `\\svmkt\marketingcollection\Videos\Singer Star Life\resources\T27.cheat.apk` | Bản mới nhất (có chapter 3). Unity 6000.3, IL2CPP, Addressables trong APK (`{RuntimePath}`), Spine 4.2 |
| `...\resources\asset\` (Anim, APK/Star life.cheat_v2.apk, Audio, PNG, PSD) | Nguồn rời. Zip `T27 - backup - Idle clicker-...zip` trùng byte với thư mục này (560/560 file), không có gì thêm |
| `...\resources\linh tinh\` | `T27.cheat_2.apk` = APK v2 ở trên; icons_game (4 icon promo, đã lấy), screenshots_final (ảnh marketing, không lấy) |
| `...\resources\asset_new\`, `SingerStarLife_T27_mod.apk` (thêm 23/12) | Đã so: ảnh không có bản nào nhỏ hơn bản đang dùng; mod APK cùng texture với bản cheat (chỉ thêm `libgadget.so`) |

Khi trùng hình (so ảnh thu nhỏ 16×16 sau khi cắt viền trong suốt, kể cả khác tên: `10101` = `house1_1`, `gift_9101` = `9101`…), giữ **bản độ phân giải thấp nhất**;
cùng độ phân giải thì giữ **file nhỏ nhất**. Nội dung thay vào file đang có (giữ tên + uuid). Mọi cặp đổi đã soát bằng mắt
(loại các cặp giống ở ảnh nhỏ nhưng khác hình: `Story/50001` ≠ `bg1_2`, `10305` ≠ `10306`, `city_progress_stroke` ≠ `progress_circle_stroke`).
Chapter 3 (nền `10307-10309` 1254×2048, biệt thự `10107-10109`, hồ bơi, xe, loa) chỉ có một độ phân giải trong mọi nguồn.

## Asset đã port

- `0.Spines/`: `Character/Chap1|Chap2|Chap3` (nhân vật chính, skin ghép `clothes/hat/jewelry/mic`), `Girlfriend/1-3`, `Date/1-3`, `DJ`, `Events/9000xx`, `Stage/*`. File `.skel` + `.atlas` + `.png` (importer spine-data, module `spine-4.2`).
  Material Unity dùng `_STRAIGHT_ALPHA_INPUT` → `sp.Skeleton.premultipliedAlpha = false`.
- `3.Sprites/Gameplay/`: `Chap1-3` (đồ vật theo chapter, ID `1xxyy` nhà/xe/nền/sân/tượng, `2xxyy` mic/media/loa), `Icons/{Product,Booster,Girlfriend,Records,Resource,Shop,Offer,Task,Promo}`, `Decor`, `Fx`, `Story`, `UI`, `Misc`.
  `Chap3/10308_blur.png`, `10309_blur.png` sinh từ nền gốc (thu nhỏ 180×294, blur 4, sáng 0.85) theo đúng cách của `bg1_1_blur`.
- `4.Sounds/`: `Music/Chap1-3/BGM_<chap>_<n>_{BEAT,VOCAL}.mp3`, `BGM/*_Loop.mp3`, `Sfx/*`.
- `1.Animations/Gameplay/UI/`: 19 clip UI (Unity muscle/curve → Cocos `.anim`).

Không port: logo thanh toán/SDK (Apple Pay, Google Pay, Coda, Stripe, Webshop, Google Play wordmark), UI mặc định của Unity
(button/toggle/slider/scrollbar/window, splash "Made with Unity"), font atlas SDF, texture atlas đóng gói (`sactx-*`),
ảnh từng mảnh Spine (đã có trong atlas), PSD, ảnh marketing.
AnimatorController không chuyển (không có YAML nguồn); clip phát bằng `cc.Animation`. Clip `PopUp_popup` mất 1 đường alpha của CanvasGroup (không giải được path).

## Gameplay của playable (Ply5: TAP FAST / Frenzy, khác game gốc)

- Bắt đầu: garage cũ, Rabbit áo rách (`Chap1` skin `clothes/1 hat/1 jewelry/0 mic/1`), máy hát rỉ (`speaker_1`), xe máy rỉ (`bike1_0`), lò nướng (`backyard_1`).
- Tut giữa màn hình: "TAP FAST!" + "EARN $10K IN 10s!" + tay nhấp (`TapCoach`, `HandTap`). Đang chơi mà chạm < 3.5 lần/s trong 1.3 s thì nhắc lại TAP FAST!.
- Pill mục tiêu trên HUD: `UI/icon_target.png` (hồng tâm + mũi tên, tự vẽ theo nét của game) + "$10K".
- `Manager/FrenzyGame` giữ luật chơi (chỉnh trong Inspector): đồng hồ 10 s chạy từ lần chạm đầu, mục tiêu $10K.
  - `TapMeter` đo số lần chạm / giây (2 = chậm, 8 = nhanh hết cỡ). `Economy`: $30 mỗi lần chạm, nhân tới x3 khi chạm nhanh.
  - Mỗi lần chạm nạp 5 % thanh Frenzy, thanh tụt 5 %/s. Đầy → Frenzy 4 s (không dài hơn thời gian còn lại): nhân vật tự rap ($400/s),
    mọi thu nhập x5, lửa viền màn hình (`FireBorder.effect`, vẽ trong shader), pop up INCOME x5 + đếm ngược (`FrenzyFx`).
  - Hết Frenzy đủ $10K → thắng; chưa đủ thì chạm tiếp, hết giờ → thua.
  - Đo trong preview: 5 lần/s → ~$15K (thắng); 3.6 lần/s → ~$7.6K (thua sát nút); 2.5 lần/s → không đầy thanh.
- Thắng (`WinSequence`, `UpgradeAll`): nâng cùng lúc xe máy đỏ `bike1_3`, biệt thự `10108` + nền `10308` + hồ bơi `10408`, loa `20309`,
  bộ cao bồi áo đỏ (`Chap2` `clothes/5 hat/6 jewelry/6 mic/6`, ẩn `glasses`); nhân vật ăn mừng (`idle-happy`), mưa tiền, "YOU'RE ON FIRE!";
  2.6 s sau `ui.onWin()` hiện popup "Your fan loves you!" (`icon_girlfriend`), 2 nút Become Lovers / I am Single!, tay chạy qua lại giữa 2 nút.
  `icon_heart_broken.png` cắt từ `icon_heart.png`.
- Thua (`LoseSequence`): nhân vật buồn, "SO CLOSE!" + số tiền thiếu; 1.8 s sau `ui.onLose()` hiện TRY AGAIN. Cảnh giữ nguyên.
- `UI.win` / `UI.fail` = `HUD/WinPopup` / `HUD/RetryPopup` (thay Endcard của base). Từ lúc popup hiện, chạm đâu cũng ra store, kể cả TRY AGAIN.
- Đã bỏ khỏi nhánh này: 4 nút nâng cấp và cửa hàng, các đời nâng cấp khác (xem Ply1–Ply4), mic đứng, bộ đồ `Chap3`.

### Ghi chú nhân vật / bạn gái

- Animation nhân vật bị gắn cờ vì lắc hông: cả 3 file `Character/Chap1|2|3/*.skel` đã sửa trực tiếp keyframe (mọi animation):
  `body` và `hip` không còn dịch ngang (giữ ở setup pose, nên chuyển animation cũng không trượt), `hip` không xoay,
  nhún lên xuống của `body`/`hip` còn 40 % quanh mức trung bình của từng animation. Tay, đầu, thân trên, chân giữ nguyên.
  Tay tự do (IK `handF`, target `bone4`) không còn hạ xuống đáy quần: keyframe `bone4` thấp hơn 120 đơn vị trên hông
  được đẩy lên (cổ tay luôn ngang bụng trở lên, đo trong preview: thấp nhất 84–120 trên hông, trước đó tới −3).
  Bộ vest hồng cao bồi (`Chap3` `clothes/9`) bị gắn cờ nudity. `jewelry/6` gồm chuỗi ngọc trai (region tên `jewelry/ring-3`), khuyên tai, đồng hồ.
- Bạn gái (`GirlfriendDance`): nhân vật đang rap thì `dance`, không rap thì `idle` (chuyển mượt 0.2 s). `emote/*` chỉ là tư thế mặt 0 s, không dùng.
  Ngực nảy do **physics constraint `chest`** của Spine 4.2 (không phải deform; các timeline không tên là translate bone và gió physics).
  Runtime wasm không cho chỉnh physics constraint, nên tắt bằng file `.skel` riêng có mix của constraint `chest` = 0 (tóc vẫn bay).
- `GirlfriendStyle` (trên `Girlfriend1`): `covered` chọn bản có áo che ngực, `chestBounce` bật/tắt nảy; đổi skeletonData giữ nguyên animation.
  4 file: `Girlfriend/1/girlfriend.skel` (gốc), `girlfriend_still.skel` (gốc, không nảy), `Girlfriend/1_Covered/girlfriend_covered.skel`
  và `girlfriend_covered_still.skel`. Bản covered dùng texture `girlfriend_covered.webp` (vẽ áo xanh lên region `body` của atlas gốc, hoa văn paisley lấy từ chính áo của cô,
  giữ chuỗi hạt, dây chuyền vàng nằm dưới áo). Mặc định: covered, không nảy. Hai file `_still` dùng chung atlas với bản cùng thư mục
  (`userData.atlasUuid` trong `.meta`). Vì `GirlfriendStyle` giữ tham chiếu cả 4 file nên cả 2 texture (~120 KB mỗi cái) đều vào build;
  chốt bản nào thì xoá tham chiếu `original*` hoặc `covered*` còn lại trước khi build để bớt dung lượng.
- **Bản refine cho UA** (`resources/refine_for_UA`, 29/12): thay animation + texture của cô 1, 2, 3 và DJ. Atlas giống hệt bản cũ, mesh chỉ đổi thứ tự tam giác;
  animation giữ nguyên, trừ cô 1 (`kiss`, `emote/angry` thêm key physics); `dance`/`idle` không đổi. Thay đổi chính: art phần thân kín hơn (cô 2 áo buộc dây kín cổ,
  cô 1 áo cao hơn, DJ / cô 3 ngực nhỏ hơn) và constraint `chest` có mix 0.2 (nảy nhẹ). Các file `_still` = bản mới với mix 0.
  Cô 1 bản covered: art mới, riêng region `body` dán lại thân áo che kín của mình (UV / mesh của `body` không đổi nên khớp).
  Texture thu nhỏ 0.6 (giữ `size:` trong atlas, resize premultiplied, loang màu viền vào vùng trong suốt) và lưu **WebP q80**: dòng đầu atlas đổi sang `.webp`,
  uuid giữ nguyên (đổi tên `.meta`). Builder chỉ nén `.png/.jpg`, file `.webp` vào build nguyên trạng: ~95–145 KB mỗi texture (trước 0.3–1.5 MB PNG).

## Việc còn mở

- Dung lượng: nền `10308` (1254×2048, ~1.9 MB trước khi nén) là file nặng nhất. Kiểm tra bằng Playable Size Inspector trước khi build cho mạng giới hạn 5 MB.
