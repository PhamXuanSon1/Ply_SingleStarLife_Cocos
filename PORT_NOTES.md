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

- Bắt đầu: garage cũ, Rabbit áo rách (`Chap1` skin `clothes/1 hat/1 jewelry/0 mic/1`), máy hát rỉ (`speaker_1`). Sân trống: xe máy và hồ bơi chỉ có sau khi mua (`Bike`, `Backyard` có `startLevel` 0).
  Ẩn logo (UI tên), thanh menu dưới (`BotBG` đã xoá), nút Install dọc (bị 4 nút che), chữ "Tap to play".
- Nhãn `Lv.N <danh hiệu>` (`LevelTag`, RichText): số level giả theo `levels` (scene: `1 / 3 / 6 / 10 / 15 / 25 / 40 / 60`), danh hiệu Poor Rabbit → Street Rapper → Block Star → Club Rapper → Rising Star → Hit Maker → Icon → Superstar.
  RichText của nhãn phải tắt `handleTouchEvent`, nếu bật nó nuốt chạm ngay trên nhãn (chạm không ra store).
  `Lv.N` vàng, danh hiệu trắng, viền đen. `followHead` bật: bám vị trí bone `head` (không xoay theo), thêm `horizontalOnly` thì chỉ bám ngang, giữ độ cao trong scene;
  tắt: đứng yên ở vị trí trong scene (scene hiện tắt).
- **Băng chuyền** (`HUD/BotHud/BotTab/Conveyor`, nhánh Ply7): `ConveyorBelt` chạy phải → trái liên tục, 5 ô thẻ (prefab `5.Prefabs/Gameplay/ConveyorCard`)
  quay vòng; `UpgradeFlow` chia món: xen kẽ, tối đa `maxGoods` = 3 đồ xịn, còn lại là đồ cũ / rác. Không món nào có 2 thẻ cùng lúc, không có ô trống
  (thẻ vừa lấy thì ô đó nhận ngay món khác). Món đang dùng và đồ xịn đã mua thì không ra nữa. Đủ tiền mà món mua được đang khuất thì món đó được đưa vào giữa.
  Màn rộng (tablet, ngang) có 2 hộp máy `CapLeft/CapRight` che chỗ thẻ vào / ra. Ảnh băng, thẻ rác, thẻ vàng, tia sáng tự vẽ: `3.Sprites/Gameplay/UI/Conveyor`.
- Chạm chỉ vào qua `ConveyorDrag` (gán `pc.binding*`): trúng thẻ thì lấy thẻ, còn lại chuyển cho `MoneyBurstFx` (giữ để rap, phụt tiền).
  Lấy thẻ bằng 2 cách như nhau: chạm rồi nhấc tay (rê dưới `tapMove`), hoặc kéo thả cao hơn `dropLine`; thả thấp hơn thì thẻ về băng.
- Kiếm tiền như bản gốc: giữ 1500$/s, mỗi lần chạm +300$, không chạm 120$/s, nhân hệ số `[1, 3, 5.5, 9, 13, 17, 22]` theo số đồ xịn đã lấy (`Economy`, `UpgradeFlow`).
  Chưa lấy được thì cả thẻ lẫn hình trắng đen (`Sprite.grayscale`), không có ổ khoá; đủ tiền thì có màu. Đồ cũ / rác giá $1.
- **Giới hạn thời gian** (`Manager/GameManager`, `playtimeLimit` = 30 s, 0 = tắt): đếm từ lần chạm đầu; hết giờ mà chưa tới màn cuối thì mọi chạm mở store.
  Thay cho `StoreRedirect.timeLimit` cũ (Ply1–3: 45 s; Ply4, Ply6: 0 = tắt).
- Hướng dẫn (`ConveyorHint`, mỗi lúc một cái):
  - "HOLD TO RAP" (`Scene/HoldHint`): hiện ngay lúc vào game, nền tối; sau đó nhắc lại khi chưa đủ tiền mà 2 s không giữ chạm.
  - "DRAG TO UPGRADE!": vừa đủ $5K thì khoá giữ chạm, băng chạy chậm, tay cầm bản sao mờ của áo khoác đỏ kéo từ băng lên người; chỉ lấy được áo đỏ (kéo hoặc chạm).
  - Các món sau: đủ tiền mà 1.2 s chưa kéo thì tay kéo hiện (không chữ, không tối nền).
- Các món (`UpgradeFlow.goods` / `junk`): mỗi món là một lựa chọn, `effects` đưa từng thứ về đúng level (`UpgradeLevel.setLevel`), không theo thứ tự nâng cấp.
  Lấy đủ `goodsToFinish` = 7 đồ xịn thì vào màn cuối. Đồ cũ / rác thay món đang có, hiện "TRASH!", không đổi level; đồ xịn bị thay mất thì mua lại được.
  Đo trong preview: 17–23 s từ lần chạm đầu tới thẻ xe.

  | Nhóm | Đồ xịn | Đồ cũ / rác ($1) |
  |---|---|---|
  | Bộ đồ (`CharacterLook.outfits`, level = số thứ tự) | $5K áo đỏ (hướng dẫn), $15K, $45K, $50K, $60K, $70K áo da, $85K, $90K (`icon_30102`–`30109`) | áo rách `30101` |
  | Loa + mic | $20K loa party `20309`; $80K loa vàng `speaker_gold_boombox` + mic vàng | máy hát rỉ + mic rỉ |
  | Nhà + nền + hồ bơi | $40K biệt thự `10108` | garage cũ `house1_1` |
  | Xe | $10K xe máy đỏ `bike1_3` | xe rỉ `bike1_0` |
  | Sân (thay hồ bơi) | – | đống rác `backyard_0`, lò nướng rỉ `backyard_1`, mèo bìa `statue_1` |

- Màn cuối (`SupercarFinale`): đủ 7 món đồ xịn → băng chạy nhanh đưa thẻ siêu xe đỏ (glow vàng) ra giữa rồi dừng, mọi thứ tối đi, chỉ còn thẻ xe +
  "GET THE LAMBORGHINI!" + tay chạm. Từ lúc tối, chạm bất kỳ đâu cũng mở store; `gameEnd()` gửi lúc này. Không dùng endcard Win/Lose.
  Animation nhân vật bị gắn cờ vì lắc hông: cả 3 file `Character/Chap1|2|3/*.skel` đã sửa trực tiếp keyframe (mọi animation):
  `body` và `hip` không còn dịch ngang (giữ ở setup pose, nên chuyển animation cũng không trượt), `hip` không xoay,
  nhún lên xuống của `body`/`hip` còn 40 % quanh mức trung bình của từng animation. Tay, đầu, thân trên, chân giữ nguyên.
  Tay tự do (IK `handF`, target `bone4`) không còn hạ xuống đáy quần: keyframe `bone4` thấp hơn 120 đơn vị trên hông
  được đẩy lên (cổ tay luôn ngang bụng trở lên, đo trong preview: thấp nhất 84–120 trên hông, trước đó tới −3).
  Bộ vest hồng cao bồi (`Chap3` `clothes/9`) bị gắn cờ nudity nên chỉ còn là icon teaser. `jewelry/6` gồm chuỗi ngọc trai (region tên `jewelry/ring-3`), khuyên tai, đồng hồ.
  Mic theo bộ đồ (`CharacterLook`): áo rách cầm mic tay `mic/1` → `mic/3`; cao bồi `mic/5` (đen) → `mic/6` (vàng vuông); skeleton `Chap3` không có mic tay (`mic/7-9` rỗng) nên dùng mic đứng
  `20107` (đen) → `20109` (vàng), node `Gameplay/Character/StandMic_20107|20109` (sprite anchor đáy, vị trí (150,0), scale 0.75).
  Mỗi mic đứng có con `CableJack` (ngay dưới đầu mic). `Cable.jackPoints` = 2 node này: jack nào đang hiện thì dây nối jack → loa,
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

- Dung lượng: riêng ảnh/âm thanh scene tham chiếu trực tiếp ~11 MB + 3 atlas Spine ~4.9 MB (trước khi builder nén).
  Nền chapter 3 (`10308/10309`, 1254×2048) là file nặng nhất. Kiểm tra bằng Playable Size Inspector trước khi build cho mạng giới hạn 5 MB.
