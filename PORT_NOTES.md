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

- Luồng: cảnh mở đầu → popup CRY / GET RICH → HOLD TO RAP + nâng cấp + frenzy → mua biệt thự → popup PICK YOUR NEW GIRLFRIEND! → cô được chọn đứng cạnh Rabbit → chạm đâu cũng ra store.
- Cảnh mở đầu (`IntroStory`): garage cũ, bạn gái cũ (`Story/Ex`, Spine `Girlfriend/2_Ex`) đẩy Rabbit ngã, bong bóng "YOU'RE TOO BROKE!", rồi bỏ đi. Hai dáng đẩy / ngã không có animation sẵn:
  `SpineActor` cộng độ lệch bone / IK target (chỉnh trên Inspector) lên animation đang chạy. Lúc này tiền và chạm bị khoá.
  Sau đó popup `HUD/IntroPopup` (`ChoicePopup`, tay chỉ GET RICH). Chọn CRY thì Rabbit khóc một chút rồi vào cùng gameplay.
  Bấm thẻ bị `cc.Button` nuốt chạm nên `IntroStory` tự gọi `pc.firstMove()` (bật nhạc, `CHALLENGE_STARTED`).
- Gameplay bắt đầu với: garage cũ, Rabbit áo rách (`Chap1` skin `clothes/1 hat/1 jewelry/0 mic/1`), máy hát rỉ (`speaker_1`), xe máy rỉ (`bike1_0`), lò nướng (`backyard_1`).
  Ẩn logo (UI tên), thanh menu dưới (`BotBG` đã xoá), nút Install dọc (bị 4 nút che), chữ "Tap to play".
- Nhãn `Lv.N <danh hiệu>` (`LevelTag`, RichText): số level giả theo `levels` (scene: `1 / 5 / 15 / 60`), danh hiệu Poor Rabbit → Street Rapper → Rising Star → Superstar.
  `Lv.N` vàng, danh hiệu trắng, viền đen. `followHead` bật: bám vị trí bone `head` (không xoay theo), thêm `horizontalOnly` thì chỉ bám ngang, giữ độ cao trong scene;
  tắt: đứng yên ở vị trí trong scene (scene hiện tắt).
- Tut "HOLD TO RAP" + tay giữ trên nhân vật (`HoldTutorial`). Giữ: 2500$/s, mỗi lần chạm +450$, không chạm 120$/s; tiền bay 38.4 tờ/s khi giữ; nhân hệ số `[1, 2, 4, 6]` theo số lần đã nâng (`Economy`, `UpgradeShop`).
  Đo trong preview: $5K sau ~1.9 s giữ, $20K sau ~3.8 s nữa, $50K dưới 3 s nữa (đang frenzy).
- Frenzy (`FrenzyMode`): cộng dồn đủ 6 s giữ (mỗi lần chạm tính ít nhất 0.25 s, nên chạm ~25 lần cũng vào) → quả cầu disco thả xuống, đèn club quét
  (`DiscoBack`: tia sáng `WaveMotion` + `SpriteAdd.mtl` lấy từ Ply4B), tiền ×2, tiền giấy nhiều và bay cao hơn trong 6 s. Hết thì cộng dồn lại từ đầu.
  Thanh FRENZY và chữ X2 INCOME (`UI/x2_income.png`, cạnh số tiền) nằm trong `HUD/TopHud` để không bị tiền che và không đè nhau khi đổi tỉ lệ màn hình.
  Từ lần frenzy thứ 2 (`rainFrom`) có mưa tiền khắp màn hình (`DiscoBack/MoneyRain`): vẽ sau đèn và quả cầu, trước nền tối. Mua biệt thự gọi `FrenzyMode.trigger()`
  để luôn có lần 2: chỉ dựa vào giữ đủ 6 s thì popup bạn gái hiện trước khi người chơi kịp vào frenzy lần nữa.
- 4 nút = 4 instance của prefab `5.Prefabs/Gameplay/UpgradeButton` (`ShopButton`), mỗi lần mua nút đổi sang món kế, giá cao hơn.
  Mỗi nút một nền màu (Outfit `btn_purple`, Mic `btn_green`, Map `btn_yellow`, Car `btn_blue`); chưa đủ tiền thì nền + hình xám bằng
  `Sprite.grayscale` (không cần ảnh xám). Hình món tự co vừa `IconBox` (giữ tỉ lệ), chỉnh từng tier bằng `iconScale`/`iconOffset`;
  xem trong editor bằng `previewTier` / `previewLocked`. Hình dùng sprite vật đã có trong scene (biệt thự, loa, hồ bơi, xe) để khỏi
  thêm icon vào build; chỉ bộ đồ và 2 món teaser không có vật trong scene nên vẫn dùng icon `Icons/Product`.
  Instance chỉnh qua Inspector (override); tham chiếu từ scene vào nút (UpgradeShop.buttons, TutorialDim) phải gán bằng editor.

  | Nút | Lần 1 | Lần 2 | Món teaser (bấm = store) |
  |---|---|---|---|
  | Outfit | $5K: cao bồi áo đỏ (Spine `Chap2` `clothes/5 hat/6 jewelry/6`, ẩn `glasses`; icon `icon_30105`) | $60K: áo da đen (`Chap3` `clothes/7 hat/7 jewelry/7`, ẩn slot `glasses` cho giống ảnh game) | $150K `icon_30109` (bộ hồng, chỉ icon) |
  | Mic/loa | $20K: máy hát vàng + mic vàng | $80K: loa party `20309` | $200K `icon_20208` |
  | Map | $50K: biệt thự `10108`, nền `10308`, hồ bơi `10408`, bạn gái 1 cổ vũ | $120K: `10109`/`10309`/`10409` | $300K `icon_10409` |
  | Supercar | $100K: `10209` | – | $250K `icon_10208` |

  Giá lần 2 cao hơn lần 1 của nút sau để người chơi nâng nhiều loại.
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
  Ply6: `2_Covered` = art refine của cô 2 (thay bản tự vẽ che cổ áo), `2_Ex` = art refine tô lại như trước (tóc vàng, đồ đen, trang sức vàng); cả hai mix 0.
- Mua biệt thự (nút Map, `UpgradeShop.finalIndex` = 2) là hết phần nâng cấp, dù trước đó mua gì: `finalMaxTargets` lên level tối đa (áo da đen, mic đứng vàng, loa vàng, siêu xe).
  Vì vậy các món tier 2 và teaser ở bảng trên hiện trên nút nhưng gần như không mua tới. Bấm teaser vẫn → store.
- Cảnh cuối (`GirlfriendFinale`): vào frenzy lần nữa, rap ít nhất 5 s và chờ hết frenzy (6 s) → popup `HUD/GirlPopup` → cô được chọn hiện ra (`Gameplay/NewGirls`), tim bay, nút PLAY NOW, `gc.gameEnd()`;
  0.8 s sau `StoreRedirect.arm()`: chạm đâu cũng ra store. `timeLimit` = 0 (tắt).
- Hai cô trên thẻ: cô khăn xanh (`1_Covered`) và cô tóc nâu đồ đỏ đô (`2_Covered`: art refine của cô 2, áo buộc dây kín cổ, tắt nảy ngực). Bạn gái cũ `2_Ex` cũng vẽ lại từ cô 2 (tóc vàng, đồ đen, trang sức vàng).
  Không dùng cô 3 vì trông quá trẻ so với kiểu thẻ này.
  `SpineEmote` giữ biểu cảm ở track 1 đè lên idle. Cô 2 **không dùng được `emote/smile`**: animation này tắt mắt, miệng mà không thay ảnh mặt nên mặt trống; dùng `emote/happy`.
  Đặt animation cho `sp.Skeleton` bằng script editor phải gán `defaultAnimation`; gán `animation` không lưu vào scene.

## Việc còn mở

- Dung lượng: ảnh scene dùng còn ~3.3 MB PNG (~1.7 MB sau khi builder đổi sang WebP). Đã thu nhỏ theo mật độ hiển thị (nền 720×1176, nhân vật ×0.65, bạn gái / đồ vật ×0.5–0.7)
  và lưu PNG palette **không dither** (dither làm WebP nặng hơn). Sprite dùng ảnh đã thu nhỏ để `sizeMode = CUSTOM` nên kích thước trên màn hình không đổi;
  đặt lại TRIMMED / RAW thì hình sẽ nhỏ đi. Atlas Spine: chỉ thu nhỏ `.png`, giữ nguyên `.atlas` (UV tính theo `size:` trong atlas). Ảnh gốc lấy lại từ git (trừ ảnh mới của Ply6: `UI/Choice`, `2_Covered`, `2_Ex`).
  Biệt thự lần 2 (`10109/10309/10409`) không còn mua tới nhưng scene vẫn tham chiếu nên vẫn vào build. Kiểm tra bằng Playable Size Inspector trước khi build cho mạng giới hạn 5 MB.
