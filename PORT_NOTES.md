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

## Gameplay của playable (theo kịch bản, khác game gốc)

Kịch bản Ply8 "trả tiền nhà" (31/12/2026), làm từ Ply4B. Luồng popup chọn thẻ / cảnh club của bản trước đã gỡ khỏi nhánh này (xem ở Ply4B).

1. **Dẫn truyện** (`IntroCutscene`, node `Scene/Cutscene`): 2 cảnh, chạm để sang cảnh kế. `Shot1` chủ nhà chỉ tay: "PAY $5K RENT OR GET OUT!"; `Shot2` Rabbit ôm đầu: "PLEASE WAIT, I CAN SING TO PAY YOU!". Chạm lần nữa vào gameplay.
2. **Gameplay** (`RentGame`): garage cũ, Rabbit áo rách (`Chap1` skin `clothes/1 hat/1 jewelry/0 mic/1`), máy hát rỉ, xe máy rỉ, lò nướng; chủ nhà đứng bên cạnh, tay gập trước ngực, tay kia cầm xấp tiền. `HUD/TopHud/RentHud` ở đỉnh màn hình: thanh mục tiêu `CashGoalBar` $5K, dưới là đồng hồ `RunClock` 10 s.
   - Tut "HOLD TO RAP!" + tay. Đồng hồ chạy từ lần chạm đầu sau dẫn truyện; bỏ tay 1.2 s (`idleHint`) thì tut hiện lại.
   - Giữ: 750$/s, mỗi lần chạm +120$, không chạm 0$ (`Economy`). Giữ liên tục mất khoảng 7 s, chạm liên tục (6–7 lần/s) khoảng 5–6 s, chạm 1 lần rồi thôi thì thua.
   - Tiền bay ra rồi tự hút vào thanh mục tiêu (`MoneyBurstFx.homeTarget`).
3. **Thắng** (`RentWin`): tiền từ thanh bay vào chủ nhà → cười (`happy`) → cúi chào → đi khỏi màn (`Landlord`) → `HomeMakeover`: nháy trắng, biệt thự `10109`, nền `10309`, hồ bơi, xe máy đỏ `bike1_3`, loa vàng, mic vàng, bộ cao bồi (`Chap2` `clothes/5 hat/6 jewelry/6`, ẩn `glasses`), nhãn `Lv.60 Superstar`; Rabbit tự rap tiếp (`CharacterManager.autoSing`).
   Sau đó `ui.onWin()` bật `HUD/TopHud/CarGoal` (= `UI.win`): thanh cùng kiểu và cùng vị trí với thanh $5K, chữ "BUY THE SUPER CAR!" nằm dưới thanh, chữ đích ở cuối thay bằng ảnh xe, giá trị $0 / $50K. Chạm đâu cũng ra store.
4. **Thua** (`RentLose`): hết 10 s chưa đủ tiền → `GrayFreeze` chụp UICam thành ảnh xám đứng yên + chữ YOU LOSE đỏ → 1.7 s sau `ui.onLose()` bật `UI/Canvas3D/KickEndcard` (= `UI.fail`): chủ nhà đá Rabbit, nút TRY AGAIN. Nút (và chạm đâu cũng vậy) ra store, không chơi lại.
   `KickEndcard` nằm ngoài `HUD` vì `HUD` phóng theo chiều rộng (`FitVisibleSize`), để trong đó thì nút rơi khỏi màn trên iPad / màn ngang.

- Nhãn `Lv.N <danh hiệu>` (`LevelTag`, RichText): `Lv.N` vàng, danh hiệu trắng, viền đen. `followHead` bật: bám vị trí bone `head`, thêm `horizontalOnly` thì chỉ bám ngang; tắt: đứng yên ở vị trí trong scene (scene hiện tắt).
- **Chủ nhà** `0.Spines/Landlord/landlord.{json,atlas,webp}` (webp 99 KB, json 22 KB): dựng từ NPC `Events/900003` của game. **Chai bia** trên tay thay bằng xấp tiền (slot `cash` gắn cứng vào bone `body`; một ảnh gồm lòng bàn tay vẽ mới ở sau, 4 tờ `Fx/money_0` nhỏ, ngón cái vẽ mới ôm mép trái, 4 ngón gốc ôm mép phải).
  Animation tự làm: `cross`, `point`, `happy`, `bow`, `walk`, `kick`. Tay cầm tiền là hình gốc liền với thân, không có bone riêng nên không cử động được; chỉ tay đeo đồng hồ cử động (IK `bone`).
- **Rabbit**: thêm 2 animation vào `Character/Chap1/main.skel`: `story/panic` (ôm đầu) và `story/kicked` (bị đá). Animation cũ giữ nguyên.
- Đồng hồ, icon bia, thanh mục tiêu lấy từ Ply5; bong bóng thoại từ Ply6 (`UI/Rent/speech_bubble`).
- Animation nhân vật bị gắn cờ vì lắc hông: cả 3 file `Character/Chap1|2|3/*.skel` đã sửa trực tiếp keyframe (mọi animation):
  `body` và `hip` không còn dịch ngang (giữ ở setup pose, nên chuyển animation cũng không trượt), `hip` không xoay,
  nhún lên xuống của `body`/`hip` còn 40 % quanh mức trung bình của từng animation. Tay, đầu, thân trên, chân giữ nguyên.
  Tay tự do (IK `handF`, target `bone4`) không còn hạ xuống đáy quần: keyframe `bone4` thấp hơn 120 đơn vị trên hông
  được đẩy lên (cổ tay luôn ngang bụng trở lên, đo trong preview: thấp nhất 84–120 trên hông, trước đó tới −3).
  Bộ vest hồng cao bồi (`Chap3` `clothes/9`) bị gắn cờ nudity nên không dùng. `jewelry/6` gồm chuỗi ngọc trai (region tên `jewelry/ring-3`), khuyên tai, đồng hồ.
  Mic theo bộ đồ (`CharacterLook`), level 0 / 1 / 2: áo rách `mic/1`; cao bồi `mic/5` (đen) / `mic/4` (vàng tròn) / `mic/6` (vàng vuông);
  dây (`Cable`) nối bone mic trên tay với loa. Skeleton `Chap3` không có mic tay (`mic/7-9` rỗng), nhánh này không dùng.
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

- Dung lượng: riêng ảnh/âm thanh scene tham chiếu trực tiếp cộng atlas Spine ~10.2 MB (trước khi builder nén).
  Nền chapter 3 (`10309`, 1254×2048) là một trong các file nặng nhất. Kiểm tra bằng Playable Size Inspector trước khi build cho mạng giới hạn 5 MB.
