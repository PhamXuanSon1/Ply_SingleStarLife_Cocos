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

- Bắt đầu: garage cũ, Rabbit áo rách (`Chap1` skin `clothes/1 hat/1 jewelry/0 mic/1`), máy hát rỉ (`speaker_1`), xe máy rỉ (`bike1_0`), lò nướng (`backyard_1`).
  Ẩn logo (UI tên), nút Install dọc, chữ "Tap to play".
- Nhãn `Lv.N <danh hiệu>` (`LevelTag`, RichText): số level giả theo `levels` (scene: `1 / 5 / 15 / 60`), danh hiệu Poor Rabbit → Street Rapper → Rising Star → Superstar.
  `Lv.N` vàng, danh hiệu trắng, viền đen. `followHead` bật: bám vị trí bone `head` (không xoay theo), thêm `horizontalOnly` thì chỉ bám ngang, giữ độ cao trong scene;
  tắt: đứng yên ở vị trí trong scene (scene hiện tắt).
- Tut "HOLD TO RAP" + tay giữ trên nhân vật. Giữ: 1500$/s, mỗi lần chạm +300$, không chạm 120$/s; tiền bay 38.4 tờ/s khi giữ, 5 tờ mỗi lần chạm; nhân hệ số `[1, 2.5, 6, 10]` theo số lần đã nâng (`Economy`, `UpgradeShop`).
- Nâng cấp theo **mốc tiền** (thay 4 nút ở đáy): thanh tiền trên cùng (`CashGoalBar`, đích = `Economy.goal`) đầy thì khoá chạm, dừng thu nhập, hiện `ChoicePopup` 2 thẻ.
  Bấm thẻ: trừ tiền, popup đóng, biến hình ngay (nháy trắng nhân vật / loa; mốc nhà nháy trắng cả màn hình bằng `ScreenFlash`), thanh chạy tới mốc kế.
  Thẻ chỉ nhận bấm sau `ChoicePopup.tapGuard` (0.7 s) để người đang tap liên tục không chọn nhầm. Dữ liệu mốc nằm ở `UpgradeShop.milestones` (Inspector).

  | Mốc | Popup | Thẻ trái | Thẻ phải |
  |---|---|---|---|
  | $5K | CHOOSE YOUR OUTFIT | COWBOY: Spine `Chap2` `clothes/5 hat/6 jewelry/6`, ẩn `glasses` | ROCKSTAR: `Chap3` `clothes/7 hat/7 jewelry/7`, ẩn `glasses` |
  | $20K | CHOOSE YOUR MIC | NEON PARTY: loa `20309` + mic level 1 | ROYAL GOLD: `speaker_gold_boombox` + mic level 2 |
  | $50K | CHOOSE YOUR HOME | MANSION: `10109` / nền `10309` / hồ bơi `10408` | CLUB STAGE: nền `Story/50004`, tắt House, Backyard, Bike, bật `ClubFront` (`UpgradeChoice.shows`) |
  | $100K | CHOOSE YOUR SUPERCAR | RED FURY | GOLD BOLT |

  Mốc $100K (`toStore`): thẻ nào cũng mở store ngay, popup giữ nguyên, sau đó chạm đâu cũng ra store (`StoreRedirect.arm`). `StoreRedirect.timeLimit` = 0 (tắt).
  Tay hướng dẫn (`ChoiceHand`) nhấp lần lượt 2 thẻ: mốc 1 và 4 hiện ngay, mốc 2 và 3 sau 1.5 s chưa chọn (`handDelay`).
  Hình mic trên thẻ mốc 2 đổi theo bộ đồ đã chọn (`UpgradeChoice.accents`).
  Cảnh club theo video `Singerstarlife_v6_9x16_40s_241226.mp4` (bản 1080p của `MusicStarClubExample`), mọi chuyển động dùng `WaveMotion`, số đo từ video:
  - Đám đông: `Club/crowd_hands.png` (918×484, tách từ video, 148 KB) dùng cho cả 2 hàng. `CrowdFront` nhún `|sin|` 0.638 s cao 46; `CrowdBack` = cùng ảnh lật ngang, nhuộm tối, cao 34, trễ 0.177 s. Mỗi hàng 5 bản lật xen kẽ để phủ màn ngang.
  - Đèn: 4 tia (`bg_club/Beams`, sprite `Fx/Light_Ray_007`) quét ±19°, chu kỳ 2.9 / 2.6 / 2.2 / 1.95 s; `ClubFront/FloorGlow` (`Fx/glow`) trôi ngang 3.8 s. Material cộng sáng `SpriteAdd.mtl`. Độ sáng = alpha của Sprite.
  Art thẻ ở `UI/Choice/`: `card_choice_left` (xám), `card_choice_right` (cam, tia nắng) gán ở Sprite của `CardLeft|CardRight/Body`, và `cash_bar_fill` vẽ mới; `home_mansion` chụp từ chính cảnh biệt thự trong game (đổi cảnh thì chụp lại), `home_stage` cắt từ `Story/50004`; `car_yellow` đổi màu từ `Car_sportcar_red`;
  `outfit_rockstar` = `icon_30107` che phần ngực trần (icon gốc hở ngực, đừng dùng lại). `Story/50004_blur` làm như các ảnh `_blur` khác.
  Animation nhân vật bị gắn cờ vì lắc hông: cả 3 file `Character/Chap1|2|3/*.skel` đã sửa trực tiếp keyframe (mọi animation):
  `body` và `hip` không còn dịch ngang (giữ ở setup pose, nên chuyển animation cũng không trượt), `hip` không xoay,
  nhún lên xuống của `body`/`hip` còn 40 % quanh mức trung bình của từng animation. Tay, đầu, thân trên, chân giữ nguyên.
  Tay tự do (IK `handF`, target `bone4`) không còn hạ xuống đáy quần: keyframe `bone4` thấp hơn 120 đơn vị trên hông
  được đẩy lên (cổ tay luôn ngang bụng trở lên, đo trong preview: thấp nhất 84–120 trên hông, trước đó tới −3).
  Bộ vest hồng cao bồi (`Chap3` `clothes/9`) bị gắn cờ nudity nên không dùng. `jewelry/6` gồm chuỗi ngọc trai (region tên `jewelry/ring-3`), khuyên tai, đồng hồ.
  Mic theo bộ đồ (`CharacterLook`), level 0 / 1 / 2: áo rách `mic/1`; cao bồi `mic/5` (đen) / `mic/4` (vàng tròn) / `mic/6` (vàng vuông);
  skeleton `Chap3` không có mic tay (`mic/7-9` rỗng) nên dùng mic đứng `20107` (đen) / `20108` (thu âm) / `20109` (vàng), node `Gameplay/Character/StandMic_*`.
  Mỗi mic đứng có con `CableJack` (ngay dưới đầu mic). `Cable.jackPoints` = 3 node này: jack nào đang hiện thì dây nối jack → loa,
  không có jack nào hiện thì dây nối bone mic trên tay.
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
