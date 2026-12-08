# 04 · Asset và cấu hình project

## 1. Font (`assets/2.Fonts`)

| Font | Dung lượng | Dùng ở |
|---|---|---|
| DVN-Fredoka-Bold | 95 KB | mọi Label trong scene trừ tiêu đề endcard Win. **Giữ.** |
| LexendDeca-ExtraBold | 79 KB | tiêu đề endcard Win |
| Anton | 42 KB | Clock.prefab |

6 font không dùng của game cũ (trong đó có `AntipastoPro_trial`, giấy phép dùng thử) đã xoá ngày 2026-10-28.

Font không được tham chiếu sẽ không vào build. Node tên `TUV-PoetsenOne-001` trong scene thực ra dùng Fredoka.

## 2. Sprite (`assets/3.Sprites`)

- **Base/** (dùng chung):
  - `Bttn_green.png` (9-slice, nút endcard);
  - `hand.png`, `hand_pointing_2.png` (tay hướng dẫn, chưa dùng);
  - `tile003.png` (texture particle);
  - `Particle.prefab`.
- **Gameplay/Misc/** (thay theo game):
  - đang dùng: `Logo.png` 407×171, `btn_green_SMALL.png` (9-slice, nút Install);
  - `booster_bar.png` (9-slice, banner đáy cũ): node `Bottom/Bg` đã bỏ ngày 2026-11-09, không node nào dùng nên không vào build; giữ để game cần banner lấy dùng;
  - `BG.png`: chỉ `Bg.mtl` tham chiếu, mà `Bg.mtl` không được dùng ở đâu, nên cả hai không vào build;
  - chưa dùng: `Icon.png`, `Hand_Drag.png`, `default_sprite_splash.png` (scene dùng bản internal của engine).
  - `Logo.png` hiện vẫn là logo "Bus Escape" của game cũ: thay theo từng game.
- **Gameplay/Level/**: trống.

## 3. Prefab

| Prefab | Script | Ghi chú |
|---|---|---|
| `5.Prefabs/Misc/Clock.prefab` | Manager/Clock (time = 90) | base **không có ảnh đồng hồ**: ba sprite `Asset 3` (nền), `Clock-001` (mặt), `Needle/Clock_Needle` (kim) để trống, game dùng Clock thì tự gán. Không có RenderRoot2D, nên phải đặt dưới `UI` với cha scale 0.01. |
| `5.Prefabs/Misc/SplineLineRenderer.prefab` | Misc/SplineLineRenderer | MeshRenderer dùng `Misc/Line.mtl` (builtin-unlit, xám 128 để thấy được trên nền của WCam). Muốn dây có texture thì gán material khác có uniform `tilingOffset` (builtin-unlit, builtin-standard…). 5 điểm tạo thành khung chữ nhật 8×10. |
| `3.Sprites/Base/Particle.prefab` | 3 × ParticleSystem2D | pháo hoa/confetti, layer UI_2D. Muốn dùng: đặt dưới `UI` (cha scale 0.01), bật node rồi gọi `resetSystem()`. Ba emitter đều ở chế độ RELATIVE và dùng **hệ đơn vị của UI** (màn hình cao 400 đơn vị, 1 px thiết kế ≈ 0,17 đơn vị); vị trí, tốc độ, trọng lực và kích thước hạt đã quy đổi theo đó (đổi ngày 2026-10-28, trước đó prefab dùng đơn vị px và chế độ FREE nên không hiện đúng dưới UI). |

Hiện không prefab nào được scene tham chiếu.

## 4. Shader (`assets/8.Models/Shaders`)

**2D** (dựa trên sprite):
- `builtin-sprite.effect`: sprite có hue, brightness, contrast, saturation, gray. `alpha` là **ngưỡng cắt** (mặc định 1.0). `2D.mtl` dùng shader này.
- `Gradient.effect`: trộn gradient 2 màu theo chiều ngang/dọc.
- `Outline.effect`: viền ngoài/trong cho sprite.
- `SpriteFolder.effect`: hiệu ứng gấp/lật góc sprite.

**Mesh**:
- `builtin-standard-outline.effect`: PBR, chỉnh màu, X-ray cutaway, pass viền kiểu inverted hull (pass 6). Hiện không material nào dùng (bộ material màu cũ đã xoá); giữ để game tạo material PBR có viền.
- `builtin-camera-texture.effect`: unlit có texture. `Bg.mtl` dùng.
- `RendererOutline.effect`: unlit có viền cho mesh.

`Masked.effect`, `Xray.effect`, `Map.effect` (đồ cũ) đã xoá ngày 2026-10-28.

## 5. Material (`assets/8.Models/Materials`)

- **Misc/2D.mtl**: builtin-sprite, `alpha` = 0.01, depthTest + depthWrite bật, để sprite 2D có chiều sâu và sắp đúng với mesh 3D. Dùng cho sprite đặt trong `World` (layer DEFAULT, WCam vẽ). UI do UICam vẽ riêng nên dùng material mặc định: scene không còn node UI nào dùng `2D.mtl` (3 sprite endcard Win bỏ ngày 2026-10-28; 2 Label endcard Win, logo và nút Install bản ngang bỏ sau đó cùng ngày).
- **Misc/Bg.mtl**: nền tile `BG.png`. Hiện chưa node nào dùng; muốn có nền tile thì tự gán vào một plane.
- **Misc/Line.mtl**: builtin-unlit của engine, `mainColor` xám (128,128,128), không texture. SplineLineRenderer.prefab dùng. Nền WCam hiện đen, nên tránh đen/trắng thuần để dây không lẫn vào nền khi đổi màu nền.

5 bộ material màu cũ (Bee, BeeCut, BeeStripes, Box, Pixel), `AllTex.mtl` và `Frame.mtl` đã xoá ngày 2026-10-28. `8.Models/Textures/Txt_All.png` (256×256, texture màu của các bộ đó) vẫn giữ nhưng hiện chưa material nào dùng.

## 6. Auto-atlas: không dùng

Base **không có** `auto-atlas.pac` nào (4 file cũ xoá ngày 2026-11-09). Lý do: với Creator 3.8.8, sprite được gộp vào atlas mà vẫn được scene tham chiếu trực tiếp thì bản build chứa **cả atlas lẫn ảnh gốc** (`removeImageInBundle` không gỡ được ảnh gốc), nên dung lượng tăng chứ không giảm; đã đo trên base: 3 ảnh UI vừa nằm trong 2 atlas (33 KB) vừa có bản PNG rời (144 KB). Builder đã nén mọi ảnh sang WebP lúc đóng gói, nên bỏ atlas không làm bản build nặng hơn; UI chỉ vài sprite nên số draw call không đáng kể.

Game nhiều sprite 2D muốn gộp atlas thì dùng atlas đóng gói sẵn (TexturePacker → `.plist` + ảnh, import thành SpriteAtlas) thay vì auto-atlas, hoặc tạo lại `auto-atlas.pac` rồi kiểm tra trong `build/web-mobile/assets/main/native/` không còn PNG rời của các sprite đã gộp. Sprite kéo từ atlas vào `cc.Sprite` làm field `_atlas` trỏ tới file `.pac`; xoá `.pac` thì phải đặt `_atlas` về null trong scene/prefab.

## 7. Giữ hay bỏ

**Giữ (khung base):**
- khung PlayScene;
- các script lõi;
- `Scale.anim`, `Win.anim`, `Lose.anim`;
- `3.Sprites/Base` (kể cả `Particle.prefab`);
- `2D.mtl` + `builtin-sprite.effect`;
- `builtin-standard-outline.effect`, `builtin-camera-texture.effect` + `Bg.mtl`;
- `Outline`, `Gradient`, `SpriteFolder`;
- `SplineLineRenderer.prefab` + `Line.mtl`, `Clock.prefab` (+ font Anton);
- font DVN-Fredoka-Bold, LexendDeca-ExtraBold.

**Có trong base nhưng chưa dùng** (giữ, game tự chọn): `RendererOutline.effect`, `Txt_All.png`, `Bg.mtl` + `BG.png` (phải tự gán khi cần nền tile), `Icon.png`, `Hand_Drag.png`, `default_sprite_splash.png`.

**Đồ cũ đã xoá ngày 2026-10-28** (WoodEscape / Bee / Screw / Sand / IQ / Pixel Bus / Bus Escape, docs/05 P2-3 … P2-7):
- `3.Sprites/Gameplay/WoodEscape`, IQ.prefab + `Misc/IQ.ts`, `Texuture Wood.png`;
- các bộ material Bee, BeeCut, BeeStripes, Box, Pixel + Materials.prefab + Mats.ts + `Misc/Tool.ts` + `Gameplay/Data.ts` (enum `ColorType`);
- SandSimulation.prefab + `7.Scripts/Sand/`;
- Masked.effect, Map.effect, Xray.effect, Frame.mtl, AllTex.mtl;
- `x2.png`, `BG_gameplay_2.png`;
- 6 font không dùng;
- script chết: `Tool/h5-helper.ts`, `Manager/MainCamera.ts`, `Manager/AssetsManagerCustom.ts`;
- `settings/Logo.png` (Bus Escape), `settings/logo-diy.png`, `settings/pixel_ant_flow_logo.png`, meta mồ côi `3.Sprites/VFX.meta`;
- collision group Block/Screw;
- `gameLoad` (`gameName " Pixel Bus Sort "`), `window.totalTime`, `openFullscreen()` trong GameController.

Còn sót của game cũ: logo trong game `3.Sprites/Gameplay/Misc/Logo.png` (Bus Escape), icon `3.Sprites/Gameplay/Misc/Icon.png` (Pixel Ant Flow, không node nào dùng), các mục ngoài `Default` của `PoolType` và các mục `Spawn/Full/Touch/Match/Pixel/Block` của `SoundType` (docs/02): thay theo từng game.

**Thư mục giữ làm khung**:
- rỗng hẳn: `4.Sounds/Use`, `5.Prefabs/Gameplay`, `3.Sprites/Gameplay/Level`, `8.Models/Meshs/Main`, `7.Scripts/Gameplay`, `1.Animations/Gameplay`, `0.Spines`. Mỗi thư mục có một file `.gitkeep` để git giữ thư mục (asset-db bỏ qua file bắt đầu bằng dấu chấm).

---

## 8. Cấu hình project (`settings/v2/packages/`)

### project.json
- Design resolution 1080×2350, fitHeight.
- `renderPipeline` trỏ tới `builtin-forward.rpp` (legacy). Engine dùng custom-pipeline nên nhiều khả năng trường này bị bỏ qua.
- Physics:
  - không có collision group custom (đã xoá `Block`/`Screw` của game cũ ngày 2026-10-28);
  - gravity y = −20, `allowSleep: false`;
  - collisionMatrix `{"0": 1}`: DEFAULT va chạm DEFAULT, giống project mới của Cocos. Thêm group thì sửa ở Project Settings → Physics. Raycast trong PointerController không truyền mask nên không phụ thuộc bảng này.
- Không có layer custom.

### engine.json: module (ảnh hưởng trực tiếp tới dung lượng)

**Bật (23)**: 2d, 3d, animation, audio, base, custom-pipeline, custom-pipeline-post-process, gfx-webgl, gfx-webgl2, graphics, intersection-2d, light-probe, mask, particle, particle-2d, physics-ammo, primitive, profiler, skeletal-animation, tiled-map, tween, ui, webview.

**Bật nhưng chưa thấy dùng** (nên tắt nếu game không cần):
- webview, tiled-map, profiler, intersection-2d, light-probe;
- particle (3D: base chỉ dùng ParticleSystem2D);
- skeletal-animation;
- custom-pipeline-post-process (scene đã tắt HDR; chỉ cần khi tái tạo hậu kỳ, xem docs/06 §5.2);
- mask và graphics (tuỳ game).

**Đang dùng**:
- physics-ammo: raycast, MeshCollider tuỳ chọn (scene base không còn collider nào; collider do game thêm). Đây là module **nặng nhất**, nhưng **phải giữ đúng một module physics 3D**: `PointerController.closestRayCastDetect` gọi `PhysicsSystem.instance.raycastClosest` ở mỗi lần chạm, tắt hết physics thì mọi chạm ném lỗi. Game chỉ dùng Box/Sphere/Capsule collider thì đổi sang `physics-builtin` (nhẹ hơn nhiều); bản builtin của 3.8.8 **không có** MeshCollider (dùng cho `SplineLineRenderer.generateColider`). Muốn bỏ physics thì phải viết lại `closestRayCastDetect`/`rayCastDetect` bằng `geometry.intersect` trước.
- particle-2d: chỉ cần khi đưa Particle.prefab vào scene. Hiện scene chưa tham chiếu prefab nào, nên build hiện tại chưa dùng module này.
- primitive (SplineLineRenderer).

**Tắt**: spine, dragon-bones, physics-2d, video, terrain, rich-text, meshopt…
- Dùng Spine thì phải bật module spine.
- Dùng model có Mesh Encode thì phải bật meshopt, nếu không sẽ gặp lỗi 16352.

Khác: `noDeprecatedFeatures: true`, macro `ENABLE_MULTI_TOUCH: true`.

### builder.json
- Splash: thời gian 500 ms, **logo tắt** (`logo.type: "none"`), nền màu #FFDF9B. Dự án cần logo thì chọn ở Project Settings → Splash Setting (ảnh đặt trong `settings/`). Giữ tuỳ chọn **Enable Splash** trong Build panel bật: theo thông báo của chính builder, tắt nó khi chưa khai báo "remove splash" trong Project → Build sẽ quay về splash mặc định của Cocos (chưa kiểm chứng bằng build thật).
- Preset nén texture: `PNG80`.
- Tuỳ chọn build web-mobile (md5, debug, source map, polyfills…) **không** được lưu trong repo: mỗi máy phải tự cấu hình trong Build panel. Builder dừng và báo lỗi khi MD5 Cache bật hoặc khi `index.html` thiếu thẻ `polyfills.bundle.js` (Polyfills → Async Functions bị tắt).

### playable-ads-builder.json
- Panel của builder tạo file này qua `Editor.Profile.setProject`. Nó lưu chip network, link store và cài đặt nén; riêng Output Path lưu trong profiles.
- File đã commit ở f279908: bật sẵn AppLovin, Facebook, Google, IronSource, Mintegral, Moloco, TikTok, Unity, Video và chưa có store link.

### Khác
- `information.json`: form tuỳ chỉnh/xoá splash của Cocos, chưa áp dụng.
- `cocos-service.json`: placeholder, không bật service nào.
- `program.json`, `device.json`: chỉ có version.

## 9. File cấu hình khác

- `package.json`: `name: "Playable"`, `uuid: d148d39c-…`. **Đổi cả hai cho từng dự án mới.**
- `tsconfig.json`:
  - extends `temp/tsconfig.cocos.json`;
  - `strict: false`, `lib: [es2017, DOM]`;
  - `ignoreDeprecations: "6.0"`: cần cho IDE dùng TypeScript 6 (VS Code, Cursor hiện đi kèm TS 6.x), vì `temp/tsconfig.cocos.json` có `moduleResolution: "node"` mà TS 6 coi là deprecated. **Giữ nguyên.** IDE dùng TS 5 sẽ báo giá trị này không hợp lệ; cả hai trường hợp đều không ảnh hưởng build Cocos. `u2c.py check-ts` tự đặt giá trị theo bản tsc nó dùng.
- `.gitignore`: `library/ temp/ local/ build/ profiles/ native node_modules/ .vscode/ .idea/`. Output mặc định của builder (`build/playable/<Name>/`) nằm trong `build/` nên đã được bỏ qua.
- `.gitattributes`: `* text=auto`.
- `.creator/default-meta.json`: ảnh import mặc định là `sprite-frame`.
- `.creator/asset-template/`: chỉ có một link tài liệu, chưa có template script custom.
- `profiles/` (gitignore): cấu hình editor riêng của từng máy (build task, output path, trạng thái scene). Clone mới sẽ không có; đừng dựa vào nội dung trong đó.
