# PORT_NOTES: Singer Star Life (T27 / "Music Star Idle Simulator")

## Nguồn

| Nguồn | Ghi chú |
|---|---|
| `\\svmkt\marketingcollection\Videos\Singer Star Life\resources\T27.cheat.apk` | Bản mới nhất (có chapter 3). Unity 6000.3, IL2CPP, Addressables trong APK (`{RuntimePath}`), Spine 4.2 |
| `...\resources\asset\` (Anim, APK/Star life.cheat_v2.apk, Audio, PNG, PSD) | Nguồn rời. Zip `T27 - backup - Idle clicker-...zip` trùng byte với thư mục này (560/560 file), không có gì thêm |
| `...\resources\linh tinh\` | `T27.cheat_2.apk` = APK v2 ở trên; icons_game (4 icon promo, đã lấy), screenshots_final (ảnh marketing, không lấy) |

Thứ tự ưu tiên khi trùng ảnh: Texture2D trong APK mới nhất > ảnh rời (chỉ khi APK là bản thu nhỏ của cùng hình) > APK cũ.
Ảnh trùng hình khác tên (ID trong APK vs tên rời: `10101` = `house1_1`, `gift_9101` = `9101`…) chỉ giữ một bản, ưu tiên bản scene đang dùng.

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
  Ẩn logo (UI tên), thanh menu dưới (`BotBG` đã xoá), nút Install dọc (bị 4 nút che), chữ "Tap to play".
- Nhãn `Lv.N <danh hiệu>` trên đầu (`LevelTag`): Poor Rabbit → Street Rapper → Rising Star → Superstar.
- Tut "HOLD TO RAP" + tay giữ trên nhân vật. Giữ: 1250$/s, mỗi lần chạm +250$, không chạm 100$/s; nhân hệ số `[1, 2.5, 6, 10]` theo số lần đã nâng (`Economy`, `UpgradeShop`).
  Đo trong preview: $5K sau ~4 s giữ, $20K sau ~6.5 s nữa, $50K sau ~7 s nữa.
- 4 nút (`ShopButton`), mỗi lần mua nút đổi sang món kế, giá cao hơn:

  | Nút | Lần 1 | Lần 2 | Món teaser (bấm = store) |
  |---|---|---|---|
  | Outfit | $5K: bộ Chap2 `clothes/4…` | $60K: `clothes/6…` | $150K `icon_30107` |
  | Mic/loa | $20K: máy hát vàng + mic vàng | $80K: loa party `20309` + mic `mic/6` | $200K `icon_20208` |
  | Map | $50K: biệt thự `10108`, nền `10308`, hồ bơi `10408`, bạn gái 1 cổ vũ | $120K: `10109`/`10309`/`10409` | $300K `icon_10409` |
  | Supercar | $100K: `10209` | – | $250K `icon_10208` |

  Giá lần 2 cao hơn lần 1 của nút sau để người chơi nâng nhiều loại.
- Được nâng 3 lần; lần bấm nút thứ 4 (nút nào cũng được) → store. Bấm món teaser → store.
  Dự phòng: nâng đủ 3 lần mà 8 s không bấm thì chạm đâu cũng ra store (`StoreRedirect.afterDoneDelay`). `timeLimit` = 0 (tắt).

## Việc còn mở

- Dung lượng: riêng ảnh/âm thanh scene tham chiếu trực tiếp ~11 MB + 3 atlas Spine ~4.9 MB (trước khi builder nén).
  Nền chapter 3 (`10308/10309`, 1254×2048) là file nặng nhất. Kiểm tra bằng Playable Size Inspector trước khi build cho mạng giới hạn 5 MB.
