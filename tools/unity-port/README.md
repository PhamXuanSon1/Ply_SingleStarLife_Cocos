# unity-port: bộ tool port game Unity sang Cocos Creator 3.8

Bộ tool đi kèm base playable. Nó gom các script đã dùng ở những lần port trước thành một CLI chung, đã sửa các lỗi đã biết. Quy trình port nằm ở [docs/06-port-from-unity.md](../../docs/06-port-from-unity.md); file này là tài liệu tra cứu lệnh.

- Chạy từ gốc dự án Cocos (bản copy của base có sẵn thư mục này):
  ```
  python -B -P tools/unity-port/u2c.py --help
  python -B -P tools/unity-port/u2c.py <lệnh> --help
  ```
- Mọi lệnh **chỉ đọc** nguồn Unity (project, export AssetRipper, APK). Đường dẫn do người dùng đưa vào; tool không gắn với máy hay thư mục cố định nào.
- Đợt 1 có: nhận dạng đầu vào, soi nguồn Unity, đọc APK, chuyển mesh/rig/sprite/animation, kiểm tra phía Cocos, extension Creator. **Chưa có** pipeline dựng scene tự động (xem [Đợt 2](#đợt-2-chưa-làm)).

## Mục lục

- [Cài đặt](#cài-đặt)
- [Quy ước chung](#quy-ước-chung)
- [Bảng lệnh](#bảng-lệnh)
- [Nhận dạng đầu vào](#nhận-dạng-đầu-vào-detect-inputsh-merge-splitssh)
- [Soi nguồn Unity](#soi-nguồn-unity-unity2cocosinspect)
- [APK / bundle](#apk--bundle-unity2cocosapk)
- [Mesh, rig, sprite](#mesh-rig-sprite-unity2cocosconvert)
- [Animation](#animation-anim-animgraph)
- [Kiểm tra phía Cocos](#kiểm-tra-phía-cocos-unity2cocoscheck)
- [Sửa nhanh scene/prefab: scene-set](#sửa-nhanh-sceneprefab-scene-set)
- [Extension Creator](#extension-creator-unity-port)
- [Thư viện lõi](#thư-viện-lõi-core-cocos)
- [Test](#test)
- [Đợt 2 (chưa làm)](#đợt-2-chưa-làm)

---

## Cài đặt

- **Python 3.11 trở lên** (cần cờ `-P`). Đã chạy thử với 3.12.
- Lõi và các lệnh soi/kiểm tra/chuyển đổi YAML chỉ dùng thư viện chuẩn, không cần cài gì.
- Lệnh `apk-*`, `glsl` cần UnityPy, lz4, Pillow. Lệnh `sprites` cần Pillow. Cài vào venv riêng `tools/unity-port/.venv`:
  - Windows: `powershell -ExecutionPolicy Bypass -File tools/unity-port/setup-venv.ps1`
  - macOS / Linux / Git Bash: `sh tools/unity-port/setup-venv.sh`
- Có `.venv` cạnh `u2c.py` thì `u2c.py` tự chạy lại bằng Python của venv. Đặt `U2C_NO_VENV=1` để bỏ qua.
- Gói ghim trong [`requirements.txt`](requirements.txt): UnityPy 1.25.4, lz4, Pillow, PyYAML. psd-tools là tuỳ chọn.
- `check-ts` cần node và gói typescript (base có sẵn trong `extensions/playable-ads-builder/node_modules` sau khi `npm install`).
- Hai script `.sh` cần `sh` và `unzip` (Git Bash, macOS, Linux đều có).

## Quy ước chung

| Exit | Nghĩa |
|---|---|
| 0 | Xong, có kết quả |
| 1 | Đầu vào hợp lệ nhưng không có kết quả (không có hit, không có ParticleSystem…), hoặc kết quả có lỗi (validate có lỗi, có mục không xuất được) |
| 2 | Đầu vào sai (đường dẫn, loại file, tên/bộ lọc không khớp gì, tham số): in `Lỗi: ...`, không có traceback |
| 3 | Thiếu gói Python: in tên gói và cách cài |

- Mục bị bỏ qua và cảnh báo được đếm, in ra stderr ở cuối lệnh. Không có gì bị bỏ im lặng.
- Không ra kết quả nào (0 object, 0 file) thì exit khác 0.
- Output UTF-8, đọc được tên tiếng Việt và CJK trên console Windows.
- Tool tự tìm gốc nguồn Unity từ bất kỳ đường dẫn nào bên trong (project Unity, `ExportedProject/`, thư mục export có vỏ) và gốc dự án Cocos từ đường dẫn ra.
- Lệnh ghi file vào `assets/` của dự án Cocos thì ghi kèm `.meta`. Meta đã có thì **gộp**: giữ uuid và mọi chỉnh sửa trong editor. uuid và id đều tất định, nên chạy lại ra đúng file cũ và không làm gãy tham chiếu.
- Quy ước trục: **chỉ lật X** (docs/06 §5.4). `--mirror z` báo "chưa hỗ trợ".
- Đóng scene/prefab trong editor trước khi chạy lệnh ghi vào nó.
- Tên GameObject bắt đầu bằng `-` (vd `---UI---`) truyền thẳng được; nếu lệnh vẫn hiểu nhầm là tuỳ chọn thì viết `--root=----GamePlay----` hoặc đặt sau `--`.
- Lần đầu chạy trên project Unity lớn, việc lập chỉ mục guid có thể mất vài phút (khoảng 270 s với 146 nghìn `.meta`). Quá 2 s thì lệnh in dòng tiến độ ra stderr. Chỉ mục chưa cache ra đĩa, nên chạy một lệnh trên cả thư mục thay vì từng file.

## Bảng lệnh

`<lệnh>` nghĩa là `python -B -P tools/unity-port/u2c.py <lệnh>`.

| Nhóm | Lệnh | Việc |
|---|---|---|
| Đầu vào | `sh detect-input.sh` | Nhận dạng APK/XAPK/AAB/OBB, export AssetRipper, project Unity (docs/06 §1) |
| | `sh merge-splits.sh` | Gộp bộ split/AAB/XAPK để mở bằng AssetRipper (§2.4) |
| Soi Unity | `project-scan` | Version, color space, quality/pipeline, URP, RenderSettings, đèn, camera, closure, Luna |
| | `world` | Transform world của một GameObject, kèm giá trị Cocos |
| | `components` | Component theo object, field đã áp override, `--tree`, `--colors` |
| | `mat-info` | Shader, keyword, màu, texture, tiling của `.mat` |
| | `particle-info` | Tóm tắt ParticleSystem |
| | `strings` | Tìm chuỗi ASCII/UTF-16 trong file nhị phân |
| APK | `apk-inventory` | Liệt kê nội dung APK/XAPK/AAB/thư mục |
| | `apk-export` | Cây GameObject, mesh (glb), texture (png), màu material |
| | `apk-audio` | AudioClip → wav/mp3/ogg |
| | `glsl` | GLSL đúng biến thể của shader |
| Chuyển đổi | `mesh-glb` | Mesh `.asset` YAML → `.glb` |
| | `rig-glb` | SkinnedMeshRenderer + xương → `.glb` có skin |
| | `sprites` | Sprite (kể cả trong atlas) → PNG + border 9-slice |
| | `anim` | `.anim` Unity → `.anim` Cocos |
| | `animgraph` | `.controller` → `.animgraph` |
| | `scene-set` | Sửa nhanh node/component trong `.scene`/`.prefab` |
| Kiểm Cocos | `validate` | `__id__`, cây node, uuid + sub-asset + importer, `__type__` script |
| | `check-scripts` | Một Component mỗi file, `@ccclass` trùng, vòng import |
| | `check-ts` | Type-check bằng tsc |
| | `cocos-scene` | HDR, ambient, đèn, bóng, fog, camera + cảnh báo theo §5 |
| | `test` | Chạy unit test của bộ tool |

---

## Nhận dạng đầu vào (`detect-input.sh`, `merge-splits.sh`)

```
sh tools/unity-port/detect-input.sh "<file hoặc thư mục>"
sh tools/unity-port/merge-splits.sh "<thư mục ra mới>" "<file .aab | .xapk | .apks | .apkm>" ["<.apk/.obb khác>" ...]
```

**`detect-input.sh`** nhận dạng đầu vào theo docs/06 §1.
- Nhận: `.apk .xapk .apks .apkm .aab .obb .zip`, APK đã giải nén hoặc đã gộp, export AssetRipper (có hoặc không có lớp vỏ `ExportedProject/`), project Unity (có Luna hay không).
- In ra:
  - engine và backend (IL2CPP / Mono);
  - metadata IL2CPP bình thường hay **mã hoá**, kèm version;
  - phiên bản Unity, kèm ghi chú cần AssetRipper 2.x khi là Unity 6000.x hoặc dữ liệu chia `*.splitN`;
  - base của bộ split (`requiredSplitTypes`), OBB, AAB và các module có `assets/bin/Data/`;
  - Addressables: Play Asset Delivery, catalog cập nhật từ xa, bundle tải từ CDN;
  - file rời trong `assets/` (StreamingAssets);
  - với thư mục export: log AssetRipper đúng export, script có phải vỏ rỗng không.
- Kết thúc bằng dòng `=>` chỉ bước tiếp theo (§2 / §3 / §4).
- Exit: 0 nhận dạng được, 1 không nhận dạng được, 2 sai tham số.
- Project Unity giao thiếu `ProjectSettings/` vẫn được nhận là project Unity, kèm ghi chú xin bản đủ. Kiểm `Assets/` phân biệt hoa thường, nên `assets/` của dự án Cocos không bị nhận nhầm.
- Thư mục APK đã giải nén hoặc đã gộp: kết luận là AssetRipper → Open Folder.
- Cảnh báo "chỉ có scene đầu (level0)" là heuristic: game một scene cũng cho kết quả này. Bản LZ4 không đếm được scene trước khi rip.

**`merge-splits.sh`** gộp bộ split thành `<thư mục ra>/merged` để mở bằng AssetRipper → **Open Folder**.
- `.aab`: lấy `base/lib` và `assets/` của **mọi** module. Bản `#tcf_astc` được giữ và bỏ hậu tố.
- `.apks` của bundletool: lấy `splits/` và `asset-slices/`, bỏ `standalones/`.
- `.xapk`: lấy cả OBB bên trong.
- Thư mục ra phải mới hoặc rỗng.
- Gộp xong lệnh kiểm tra `assets/bin/Data`, `libunity.so`, `libil2cpp.so` (hoặc DLL Mono) và `global-metadata.dat`. Thiếu một trong số đó thì exit 1.

Đường dẫn có dấu cách thì đặt trong nháy kép.

---

## Soi nguồn Unity (`unity2cocos/inspect`)

```
python -B -P tools/unity-port/u2c.py project-scan <project | export | đường dẫn bên trong> [scene] [--deps]
python -B -P tools/unity-port/u2c.py world <scene|prefab> "<tên hoặc Cha/Con>" [--mirror x]
python -B -P tools/unity-port/u2c.py components <scene|prefab|asset> [Class ...] [--tree] [--colors] [--object <tên>] [--fields] [--max-items N]
python -B -P tools/unity-port/u2c.py mat-info <file .mat | thư mục | gốc> [lọc tên]
python -B -P tools/unity-port/u2c.py particle-info <scene|prefab> [--object <tên>]
python -B -P tools/unity-port/u2c.py strings <file> <mẫu>... [--ascii|--utf16|--both] [-i] [--context N] [--max N] [--entry <mục trong zip>]
```

Guid được index trong `Assets/`, `Packages/` và `Library/PackageCache/`, nên script và shader trong package cũng tra được. Prefab instance được mở và áp override, nên object stripped hay prefab lồng không làm lệnh dừng.

| Lệnh | Việc |
|---|---|
| `project-scan` | **Phần project:** Unity version (export đã mở bằng Unity thì cảnh báo), color space, **mức quality thật sự dùng** (§5.1: export dùng `m_CurrentQuality`, project dùng `m_PerPlatformDefaultQuality.Android`), pipeline (mức quality thắng GraphicsSettings), URP asset (HDR, MSAA, bóng, renderScale, volume profile), renderer (`m_RenderingMode`, feature), packages, scene trong build, Luna (`luna.json`, `playground.json`), log AssetRipper. **Có `scene`** (đường dẫn hoặc tên file; mặc định là scene đầu trong `luna.json`): RenderSettings (ambient, fog, skybox, lightmap), đèn (kể cả `m_Shadows.m_Type`/`m_Strength`, màu đã bình phương theo §5.6, world pos/euler/forward), camera (URP camera data, renderer riêng theo `m_RendererIndex`), Volume, closure tham chiếu theo loại file, guid bị thiếu, shader của vật liệu, field override không phải transform, UnityEvent và animation event. Màu ambient HDR (bình phương > 1): in thêm giá trị float và cách tách thành màu ×255 nhân hệ số đưa vào skyIllum (§5.6). `--deps` in đủ danh sách closure. |
| `world` | Transform local + world của Unity: pos, quaternion, Euler suy từ quaternion, scale (cảnh báo lossyScale), `transform.forward`. Kèm giá trị Cocos theo quy ước lật X. Camera/Light: thêm node con (0, 180, 0), hoặc in quaternion đã gộp. Nhiều object khớp thì in hết; không thấy thì exit 2 kèm tên gần giống. |
| `components` | Mỗi dòng `đường dẫn \| kiểu \| class script`. Khi có `Class` (kiểu Unity, classID, hoặc chuỗi con của tên script) hoặc `--fields`: in field đã áp override, field bị override có đánh dấu `# (override)`. Reference có chú thích: asset, sprite con `[tên]`, object trong cây. `--tree`: cây + TRS local + mesh/material/sprite/chữ. `--colors`: xem bên dưới. `--object`: chỉ một cây con. |
| `mat-info` | Shader (built-in, `.shader` trong Assets/Packages/PackageCache, Shader Graph, guid URP đã biết), keyword (`m_InvalidKeywords` in riêng), mọi màu (0–1 và ×255), texture kèm tiling/offset, float/int. Dấu `*` đánh dấu màu/texture chính. Property shader không khai báo được ghi `(shader không khai báo)`. Unlit/Texture, Unlit/Transparent, Unlit/Transparent Cutout, Mobile/Particles không có màu chính (mainColor trắng); `_Color` còn sót trên chúng không được đánh dấu. Gợi ý: transparent (`_SrcBlend 5`/`_DstBlend 10`, `_Surface 1`, Standard `_Mode 2`), transparent premultiplied (`1`/`10`, `_Mode 3`, `_ALPHAPREMULTIPLY_ON`), cutout, additive, `_EmissionColor` thiếu `_EMISSION`. |
| `particle-info` | Tóm tắt từng ParticleSystem: main (simulation space ghi **đúng** Local/World/Custom), emission/burst, shape (kể cả rotation), các module đang bật, sub-emitter, trail, renderer (mode, material, mesh). Chỉ tóm tắt, không chuyển đổi. |
| `strings` | Tìm regex trong từng chuỗi in được (ASCII hoặc UTF-16LE), không bao giờ khớp qua byte không in được; `^`/`$` khớp đầu/cuối mỗi chuỗi. Chuỗi ASCII nằm sát chuỗi UTF-8 có dấu vẫn tìm được. In offset và cửa sổ ±N ký tự quanh hit, kể cả hit nằm giữa đoạn chuỗi dài (global-metadata). `--entry` đọc thẳng một mục trong APK. Không có hit: exit 1. |

**`components --colors`** đọc màu của SpriteRenderer, UI/TMP, script MonoBehaviour, Camera, Light, TextMesh, LineRenderer, TrailRenderer:
- in dạng 0–1, ×255 và hex; màu đèn kèm giá trị bình phương (§5.6);
- đọc Color32 `{rgba: N}` (ghi `(Color32)`), list màu (`field[i]`, tối đa 64 mỗi list, phần còn lại có đếm), struct lồng tới 6 cấp, Gradient (một dòng tóm tắt + từng key màu kèm thời điểm t);
- TMP bật `m_enableVertexGradient`: in 4 góc của `m_fontColorGradient`; màu chữ mỗi góc là `m_fontColor` × góc đó. Gradient lấy từ preset thì có cảnh báo.

**Lưu ý**
- Số liệu in ra là **của Unity**, chưa đổi trục. Riêng dòng `Cocos ...` của `world` đã đổi theo quy ước lật X.
- Euler luôn suy từ quaternion; `m_LocalEulerAnglesHint` không bao giờ được dùng.
- `world` chỉ đúng với Transform 3D. Chuỗi cha có RectTransform thì lệnh cảnh báo; UI phải tính theo anchor.
- Cha bị lật (scale âm trên một hoặc hai trục) mà con có xoay: TRS world in ra không đặt được node ra gốc. Lệnh cảnh báo kèm tên node bị lật; khi đó dựng lại đúng cây cha–con.
- Instance có nguồn là model (FBX) thành node giữ chỗ: TRS chỉ gồm override. Reference trỏ vào bên trong FBX in ra `-> &id (... không có trong cây)`.
- Script trong DLL in dạng `X.dll (fileID N)`. Script bị thiếu được đếm.
- Lần quét đầu một project lớn có thể mất từ vài giây tới khoảng một phút (đọc mọi `.meta`). `components --fields` trên scene lớn ra rất nhiều dòng; nên lọc theo Class hoặc `--object`.
- `strings` chỉ tìm ASCII và UTF-16LE. Chuỗi UTF-8 có dấu (tiếng Việt, CJK) trong global-metadata không tìm được bằng mẫu có ký tự đó.

---

## APK / bundle (`unity2cocos/apk`)

Đọc thẳng APK Unity bằng UnityPy, không cần AssetRipper. Dùng để xem nhanh bản build, lấy mesh, màu material, âm thanh, và GLSL đúng biến thể của shader custom (docs/06 §5.7). Cần UnityPy, lz4, Pillow. FMOD và bộ giải texture (ASTC/ETC) đi kèm UnityPy.

**Đầu vào** (chung cho 4 lệnh)

| Đầu vào | Cách đọc |
|---|---|
| `.apk`, `.obb`, `.zip` | Đọc mục dưới `assets/`: `assets/bin/Data` và bundle Addressables `assets/aa`. Bỏ dex, so, res. |
| `.xapk`, `.apks`, `.apkm` | Mở đệ quy mọi `.apk` lồng bên trong (base, config, asset pack) và OBB trong `Android/obb/`. |
| `.aab` | Đọc `<module>/assets/` của mọi module. |
| Thư mục | APK đã giải nén, thư mục `Data`, thư mục chứa bộ split `.apk` / `.obb`, hoặc thư mục bundle `aa/`. |
| Một file Unity | `data.unity3d`, `.bundle`, `globalgamemanagers`, `levelN`, `*.assets`, `*.splitN`. |

- File `*.splitN` (APK không nén) được **ghép lại** trước khi nạp. `UnityPy.load(apk)` không ghép split nằm trong zip: nó nạp các file đó thành file rỗng mà không báo lỗi, nên mất scene và sharedassets. Script UnityPy tự viết nên đi qua `unity2cocos.apk.loader`.
- Không có file Unity hoặc object nào thì exit 2, kèm các lý do ghi nhận lúc nạp (file split thiếu phần, file không nạp được do mã hoá/hỏng…) và gợi ý: base APK của bộ split, thiếu OBB hoặc asset pack (docs/06 §2.4).
- Đầu vào là một file Unity đơn (`data.unity3d`, `.bundle`…) thì các file `*.resource` / `*.resS` / `*.splitN` cùng thư mục cũng được nạp.
- Dòng `Nguồn:` cho biết số file theo loại, số file split đã ghép, các gói lồng đã mở và số file bị bỏ.
- Bundle LZHAM hoặc bundle mã hoá (UnityCN) chưa đọc được: file đó được đếm là "không nạp được".

### `apk-inventory`

```
python -B -P tools/unity-port/u2c.py apk-inventory <apk>
python -B -P tools/unity-port/u2c.py apk-inventory <apk> --type scene material shader --limit 0
python -B -P tools/unity-port/u2c.py apk-inventory <xapk> --json inventory.json
```

- In phiên bản Unity, số object theo loại, rồi từng mục:
  - **scene**: `levelN` mang tên theo BuildSettings, kèm số GameObject và GameObject gốc. Scene Addressables mang tên file bundle (tên thật nằm trong catalog, chưa đọc);
  - mesh (số đỉnh, submesh, skinned);
  - material kèm **tên shader** và keyword;
  - shader (nền GLES3/Vulkan, số pass, số material dùng; bản trùng tên trong bundle và resources đếm riêng, như `glsl --list`);
  - texture (lớn trước), sprite, audio (độ dài, định dạng), animation clip, animator controller;
  - class script của MonoBehaviour, kèm số lượng.
- `--type`: chỉ in các mục được chọn. `--limit N`: số dòng mỗi mục (mặc định 40, `0` = tất cả; scene luôn in đủ). `--json [FILE]`: xuất đủ dữ liệu; không có FILE thì stdout chỉ chứa JSON.

### `apk-export`

```
python -B -P tools/unity-port/u2c.py apk-export <apk> <out> --root Level_01 Player
python -B -P tools/unity-port/u2c.py apk-export <apk> <out> --meshes --materials
```

| Tuỳ chọn | Ra |
|---|---|
| `--tree` | `tree.txt` (tên, pos/rot/scale, mesh, material, component, script) và `tree.json` |
| `--meshes` | `meshes/*.glb` và `meshes.json` |
| `--textures` | `textures/*.png` và `textures.json` |
| `--materials` | `materials.json` |

- Không chọn tuỳ chọn nào thì xuất cả bốn.
- `--root <tên | Cha/Con>`: chỉ xuất cây con đó, kèm mesh, material, texture mà cây dùng: MeshRenderer/SkinnedMeshRenderer, SpriteRenderer (kể cả trang SpriteAtlas), ParticleSystemRenderer (material + mesh), Line/TrailRenderer, UI Image/RawImage. Renderer khác chỉ lấy material, có đếm. `--depth N` giới hạn độ sâu khi in cây.
- **TRS trong tree là local của Unity**, chưa đổi trục.
- glb đi qua `cocos.gltf` (lật X, đảo winding, lật V). Mỗi submesh một primitive mang tên material theo slot của renderer dùng mesh đó (mesh không renderer nào dùng thì tên `<mesh>_<i>`). Kênh số nguyên chuẩn hoá (UNorm8/SNorm8/UNorm16/SNorm16, vd màu đỉnh Color32) đổi về 0..1 hoặc −1..1. Mỗi file được kiểm lại bằng `validate_glb`.
- **Màu chính** trong `materials.json` chọn theo property shader khai báo: `[MainColor]` (lấy từ `m_Flags`), rồi `_BaseColor`, rồi `_Color`. Có `main_color_255` (×255 chép thẳng, §5.5), mọi màu, float, texture (tiling/offset), keyword. `colors_not_in_shader` liệt kê giá trị cũ còn sót mà shader không dùng.
- Mesh skinned (kể cả skin cứng không có trọng số) xuất tĩnh, blend shape và UV2–UV7 bị bỏ; tất cả được đếm. Mesh rỗng (0 đỉnh hoặc 0 submesh, vd mesh của prefab Spine) chỉ được đếm, không làm exit 1. Texture là ảnh GPU đã giải nén (ASTC/ETC), không phải PNG gốc.
- Mục lỗi (mesh hoặc texture không giải được) được đếm, in cuối lệnh, rồi exit 1.

### `apk-audio`

```
python -B -P tools/unity-port/u2c.py apk-audio <apk> <out>
python -B -P tools/unity-port/u2c.py apk-audio <apk> <out> --name bgm "sfx_*" --format mp3 --bitrate 128k
```

- Đọc bằng `AudioClip.samples`, kể cả resource nằm trong bundle. FSB5 giải ra wav bằng FMOD kèm UnityPy (Windows, macOS, Linux).
- `--name`: chuỗi con (không phân biệt hoa thường) hoặc glob.
- mp3/ogg cần ffmpeg. Thứ tự tìm: `--ffmpeg <đường dẫn>`, `PATH`, rồi `extensions/playable-size-inspector/node_modules/ffmpeg-static/` của dự án (có sau khi `npm install`). Không thấy thì báo lỗi trước khi nạp APK.
- Đưa vào Cocos dạng mp3, đặt ở `assets/4.Sounds/Use/`.

### `glsl`

```
python -B -P tools/unity-port/u2c.py glsl <apk> --list Toony
python -B -P tools/unity-port/u2c.py glsl <apk> "Universal Render Pipeline/Lit" <out> _MAIN_LIGHT_SHADOWS _FORWARD_PLUS
python -B -P tools/unity-port/u2c.py glsl <apk> "<shader>" <out> --material <tên material>
python -B -P tools/unity-port/u2c.py glsl <apk> "<shader>" --state --material <tên material>
python -B -P tools/unity-port/u2c.py glsl <apk> "<shader>" --variants _MAIN_LIGHT_SHADOWS
```

- **Tên shader phải đúng nguyên văn** như `--list` in ra. Bản trùng tên chọn bằng `--material` (dùng đúng bản material tham chiếu, cộng `m_ValidKeywords` của material) hoặc `--file`. Material dùng shader khác tên đã truyền: exit 2, kèm tên shader thật của material.
- Chỉ lấy chương trình **GLES**. Bỏ Vulkan và Metal.
- Mỗi pass ghi `sub<i>_p<j>_<pass>.glsl` gồm `#ifdef VERTEX` / `#ifdef FRAGMENT`. Dòng đầu ghi keyword đã chọn và:
  - `missing`: keyword có trong pass nhưng biến thể đã chọn không có. **Chỉ mục này** cần sửa danh sách keyword rồi chạy lại;
  - `không có trong pass`: keyword không biến thể nào của pass dùng, bỏ qua được;
  - `extra`: keyword biến thể luôn có.
  - Keyword toàn cục của pipeline: docs/06 §5.7.
- **Graphics tier**: shader Built-in có code GLES khác nhau theo tier. Mặc định lấy tier cao nhất có trong pass; `--tier 0|1|2` để chọn (0 = Tier1 máy yếu, 1 = Tier2, 2 = Tier3). Tier khác có mã khác thì header ghi `tier khác mã: M`, và `--all` ghi thêm vào `<pass>/tier<M>/`.
- `--all`: mọi biến thể GLES, mỗi pass một thư mục, kèm `index.txt`. `--variants`: tần suất keyword và các bộ keyword. `--state`: Blend, ZWrite, ZTest, Cull, ColorMask, Offset từng pass (giá trị theo property thì in giá trị của material).
- Unity dưới 2021.2 đọc keyword từ `m_NameIndices`/blob (chỉ kiểm bằng dữ liệu tổng hợp). Unity 5.3–5.4 chưa hỗ trợ.
- Shader chỉ có Vulkan: báo lỗi, dùng AssetRipper Premium Decompile (§5.7). Pass không giải được thì không ghi file rỗng: được đếm và exit 1.

---

## Mesh, rig, sprite (`unity2cocos/convert`)

Nguồn là project Unity hoặc export AssetRipper. File ra nằm trong `assets/` của dự án Cocos (tự tìm từ `--out`, hoặc `--project`) thì ghi kèm `.meta`.

### `mesh-glb`

```
python -B -P tools/unity-port/u2c.py mesh-glb <Mesh/A.asset> <Mesh/B.asset> --out <dự án>/assets/8.Models/Meshs/Main/X.glb
python -B -P tools/unity-port/u2c.py mesh-glb <thư mục Mesh> --out <thư mục ra>
```

- `--out x.glb`: gộp mọi mesh vào một file, mỗi mesh một node. `--out <thư mục>`: mỗi file mesh ra `<tên file>.glb`; trùng tên thì thêm `_2`, `_3`…
- Đọc `m_VertexData` của Unity 4.x đến 6 (stream, Float16, UNorm/SNorm), `m_CompressedMesh`, chỉ số 16/32 bit, submesh strip và quads (đổi ra tam giác). Lines/points không xuất nhưng giữ chỗ để thứ tự slot material không lệch.
- Đổi trục theo §5.4: lật X, đảo winding, `v → 1 − v`.
- Kênh mặc định: POSITION, NORMAL, TEXCOORD_0, COLOR_0 (cùng đầu vào ra cùng từng byte với tool cũ). `--tangents` thêm TANGENT, `--uv1` thêm TEXCOORD_1. UV2–UV7 và blend shape không xuất, có đếm.
- Mesh có skin ra ở tư thế bind, không có xương: dùng `rig-glb`.
- `--unity-version X.Y`: chỉ cần cho mesh rất cũ (5.x–2017) khi nguồn không có `ProjectVersion.txt`.
- `--out <thư mục>` mà không xuất được gì thì exit 1 và không để lại thư mục rỗng.

### `rig-glb`

```
python -B -P tools/unity-port/u2c.py rig-glb <file.prefab|file.unity> "<GameObject gốc>" --out <dự án>/assets/8.Models/Meshs/Main/XRig.glb
```

- `"<GameObject gốc>"` khớp theo đường dẫn đầy đủ trước (nên `Coin` ở gốc thắng con trùng tên `Coin/Coin`), rồi mới theo tên hoặc đuôi đường dẫn. Bắt đầu bằng `/` (`"/Coin"`) thì chỉ nhận đường dẫn đầy đủ.
- Lấy mọi SkinnedMeshRenderer dưới gốc, kể cả trong prefab lồng. Xương theo `m_Bones` / `m_RootBone`, thêm node trung gian giữa xương và gốc. Inverse bind matrix = S·`m_BindPose`·S.
- Bind pose khớp nhau thì mọi renderer dùng chung một skin, không thì mỗi renderer một skin.
- glb là không gian local của gốc: transform của chính gốc đặt trên node Cocos.
- Trọng số chuẩn hoá về tổng 1, tối đa 4 xương mỗi đỉnh (`m_VariableBoneCountWeights` chưa đọc).
- Báo lỗi khi gốc không có renderer, khi gốc là một xương, khi có xương nằm ngoài gốc. Không đọc mesh trong FBX (đưa thẳng FBX vào Cocos). Không chuyển clip: dùng `anim`.

### `sprites`

```
python -B -P tools/unity-port/u2c.py sprites <Texture2D/ui.png> --out <dự án>/assets/3.Sprites/Gameplay/Misc
python -B -P tools/unity-port/u2c.py sprites <Sprite/X.asset> [<Sprite/Y.asset> ...] --out <thư mục>
python -B -P tools/unity-port/u2c.py sprites <thư mục Assets> --out <thư mục> --names "Btn*" Logo
```

- Nguồn: ảnh texture hoặc `.meta` của nó (spriteSheet khi Multiple, cả ảnh khi Single), Sprite `.asset` của AssetRipper, SpriteAtlas / `.spriteatlas`, hoặc một thư mục (đệ quy).
- Rect tính từ góc dưới trái. Sprite trong atlas: cắt theo `textureRect`, xoay/lật theo packingRotation, che theo mesh khi đóng gói tight, dựng lại đủ khung `m_Rect`; `downscaleMultiplier` nhân vào rect và border.
- Alpha: ảnh palette/tRNS đổi sang RGBA; texture có alphaTexture riêng (tách alpha ETC1) lấy kênh R của nó làm alpha.
- Tên file ra: Sprite `.asset` theo tên file, spriteSheet theo tên sprite; dấu cách đổi thành `_`. Quét cả thư mục export sẽ ra rất nhiều ảnh, nên dùng `--names`.
- Ghi vào dự án Cocos: meta có border (left, bottom, right, top) như `spriteBorder` của Unity, cùng pivot và pixelsToUnit. Meta còn có `userData.u2cUnitySprite = "<guid>:<fileID>"` của sprite Unity, để `anim` nối đúng sprite khi đổi sprite theo keyframe. Chạy lại `sprites` thì khoá này được cập nhật.
- Thư mục ra chỉ được tạo khi có PNG được ghi. textureRect lẻ lệch ≤ 1 px so với `m_Rect` do làm tròn không bị báo là trim.
- Atlas xoay 90° và mask tight mới kiểm bằng dữ liệu tổng hợp.

---

## Animation (`anim`, `animgraph`)

Chuyển `AnimationClip` (`.anim` YAML) và `AnimatorController` (`.controller`) sang `.anim` / `.animgraph` của Cocos Creator 3.8.8, không cần mở editor.

- **uuid ổn định**: clip = `stable_uuid('u2c-anim', <guid clip>)`, graph = `stable_uuid('u2c-animgraph', <guid controller>)`. Chạy lại ra đúng từng byte; graph trỏ được clip trước cả khi editor import.
- **`.meta` luôn được ghi**: trong dự án Cocos qua AssetDB (meta có sẵn thì gộp, giữ uuid cũ); ngoài dự án thì ghi cạnh file để chép cả hai vào dự án mà uuid không đổi.
- Curve hay transition không chuyển được ghi `bỏ: ...` trong tổng kết; phần xấp xỉ ghi `ghi chú: ...`.

### `anim`

```
python -B -P tools/unity-port/u2c.py anim <Assets/AnimationClip> --out <dự án>/assets/1.Animations/Gameplay
python -B -P tools/unity-port/u2c.py anim <clip.anim> --out <out>/Ten.anim --project <dự án>
python -B -P tools/unity-port/u2c.py anim <thư mục clip UI của export AssetRipper> --out <out> --ui
```

| Unity | Cocos |
|---|---|
| `m_PositionCurves`, `m_LocalPosition.*` | `VectorTrack position`. Transform lật X; RectTransform giữ nguyên |
| `m_ScaleCurves`, `m_LocalScale.*` | `VectorTrack scale` |
| `m_RotationCurves`, `m_LocalRotation.*` | `QuatTrack rotation` (bake, xem Lưu ý) |
| `m_EulerCurves`, `localEulerAngles*` | `VectorTrack eulerAngles` khi tương đương chính xác, không thì `QuatTrack` |
| `m_AnchoredPosition.xy`, `m_SizeDelta.xy` | `position` x, y / `cc.UITransform.contentSize` (chỉ đúng khi anchor min = max) |
| GameObject `m_IsActive`; `m_Enabled` của renderer, collider, AudioSource, Image/Text, Button, Layout, Mask | `active` / `<component>.enabled` |
| SpriteRenderer, Image, RawImage `m_Color` | `cc.Sprite.color` (×255) |
| Text, TextMeshPro `m_Color` / `m_fontColor`, `m_fontSize` | `cc.Label.color` (×255), `cc.Label.fontSize` |
| Image `m_FillAmount`; CanvasGroup `m_Alpha`; AudioSource `m_Volume` | `cc.Sprite.fillRange`; `cc.UIOpacity.opacity` (×255); `cc.AudioSource.volume` |
| field float của script dự án | `RealTrack <tên class C#>.<field>` (port TS phải giữ đúng tên) |
| `m_PPtrCurves` `m_Sprite` | `cc.Sprite.spriteFrame`; uuid `@f9941` tra theo `userData.u2cUnitySprite` trong meta ảnh do `sprites` ghi, không có thì theo tên PNG (dấu cách → `_`, không phân biệt hoa thường; khớp chỉ theo tên thì có ghi chú). Chạy `sprites` trước `anim`. |
| `m_Events` | `_events`: `frame` tính bằng giây, `func` giữ tên hàm, `params` lấy string/float/int |
| `m_LoopTime`; clip legacy `m_WrapMode` | `wrapMode` Loop/Normal (legacy PingPong thành PingPong) |

| Tuỳ chọn | Ý nghĩa |
|---|---|
| `--out` | File `.anim` (khi chỉ có một đầu vào) hoặc thư mục. Clip trùng tên thì thêm hậu tố uuid. |
| `--project` | Dự án Cocos: ghi `.meta` và tra uuid sprite. Mặc định đi lên từ `--out`. |
| `--ui` | Coi mọi node là UI (không lật trục). Dùng cho clip UI của export AssetRipper. |
| `--rot-tol ĐỘ` | Sai số góc tối đa khi bake xoay. Mặc định 0.1°. |
| `--strict` | Exit 1 nếu có mục `bỏ:`. |
| `--dry-run` | Chỉ chuyển và in kết quả, không ghi gì. |

Đầu vào là file hoặc thư mục (đệ quy). Exit 1 khi không clip nào có track hoặc event.

### `animgraph`

```
python -B -P tools/unity-port/u2c.py animgraph <Player.controller> --out <dự án>/assets/1.Animations/Gameplay
python -B -P tools/unity-port/u2c.py animgraph <Player.controller> --out <out>/Player.animgraph --clips <thư mục .anim đã chuyển> --clips <thư mục model đã import>
```

- **Chuyển được**: parameter (Float/Int/Bool/Trigger); layer (layer đầu weight 1 như Unity; Additive); state (speed, speed parameter); blend tree 1D / 2D / Direct; sub-state machine; Entry; Any State; transition (If/IfNot/Greater/Less/Equals/NotEqual, exit time, duration giây hoặc tỉ lệ, offset, Exit).
- **Giữ đúng hành vi Unity**: transition Mute, hoặc không có điều kiện lẫn exit time: bỏ. Có transition Solo thì chỉ giữ Solo. Điều kiện dùng parameter không khai báo: bỏ cả transition.
- **Transition tới Exit** của state machine gốc: Unity quay về Entry, còn Exit của Cocos 3.8.8 không có transition ra nên layer sẽ kẹt. Tool đổi nó thành các transition tới đích của Entry (transition có điều kiện trước, rồi default), giữ duration, exit time, offset, kèm ghi chú. Không có đích nào thì bỏ (`bỏ:`). Sub-state machine tới Exit mà cha không có transition ra thì nối về đích Entry của cha (ghi chú).
- **Clip `.anim`**: trỏ uuid ổn định; `--clips` (hoặc `assets/` của dự án) để kiểm clip đã chuyển chưa; clip có `.meta` mang uuid khác thì nối theo tên file.
- **Clip trong model (`.fbx`…)**: lấy tên clip theo `.meta` Unity, rồi tìm sub-asset `gltf-animation` cùng tên trong `.meta` Cocos của model đã import. Cần `--clips` hoặc `--project`.
- **Vào tổng kết**: bỏ AvatarMask, synced layer, StateMachineBehaviour, motion time parameter, transition xuyên state machine, clip nhúng trong `.controller`; ghi chú mirror, cycle offset, interruption, IK.
- Vị trí state không ghi, editor tự xếp.

### Lưu ý

- **Xoay**: Euler **không** bao giờ lật từng kênh. Chỉ khi `m_RotationOrder` là ZXY và kênh X hoặc Z luôn bằng 0 thì Euler Cocos `(x, −y, −z)` mới tương đương; khi đó giữ nguyên key và tangent. Còn lại bake qua quaternion. Unity nội suy quaternion Hermite từng thành phần, `cc.QuatCurve` chỉ có SLERP: tool lấy mẫu theo công thức Unity tại mọi key rồi chia đôi đoạn tới khi lệch ≤ `--rot-tol` (kiểm 7 điểm mỗi đoạn, chừa 2%; đây là giới hạn đo thực nghiệm trên mọi clip thật có được, không phải chứng minh). Clip có ease sẽ có thêm key (có đếm); playable cần nhẹ thì tăng `--rot-tol`.
- **Key**: slope Hermite giữ làm tangent CUBIC; slope ±Infinity (bậc thang) thành CONSTANT; key weighted đổi sang độ dài tay cầm của Cocos; bool đổi trạng thái đúng lúc Unity đổi.
- **UI hay 3D**: node là UI khi curve ghi classID 224, hoặc khi node cha trong clip là UI. Export AssetRipper không có `m_EditorCurves`, nên clip chỉ có position/rotation trên node UI bị coi là 3D: tổng kết báo `không biết node là UI hay 3D`, khi đó chạy lại với `--ui`.
- **Phải làm tay**: thuộc tính material (`material._Color`…), blendShape, humanoid/muscle, ParticleSystem, sortingOrder, flipX/Y, anchor/pivot, clip nén (`m_CompressedRotationCurves`), path AssetRipper chưa giải (`path_0x…`).
- **Dùng trong scene**: clip gắn vào `cc.Animation`; graph gắn vào `cc.animation.AnimationController`; `Animator.SetTrigger/SetBool/SetFloat` → `controller.setValue(tên, giá trị)`. Event gọi hàm cùng tên trên mọi component của node có component animation.
- Clip trong FBX của project Unity đi theo FBX (import trong Cocos). `anim` chỉ đọc `.anim` YAML.
- Index guid Unity chỉ lập khi cần (curve của script, đổi sprite; `animgraph` thì luôn lập). Project lớn mất 30–40 giây lần đầu: chạy cả thư mục trong một lệnh.

---

## Kiểm tra phía Cocos (`unity2cocos/check`)

Bốn lệnh chỉ đọc, không ghi gì vào dự án. Chạy trước khi focus editor. Exit 0 sạch, 1 có lỗi, 2 đầu vào sai hoặc thiếu công cụ.

### `validate`

```
python -B -P tools/unity-port/u2c.py validate assets/6.Scenes/PlayScene.scene
python -B -P tools/unity-port/u2c.py validate assets -q
python -B -P tools/unity-port/u2c.py validate <file.prefab> --project <dự án> --creator <thư mục cài Creator>
```

- **Cấu trúc**: mọi phần tử có `__type__`; `__id__` là số nguyên nằm trong mảng; `_children`/`_components` là mảng các `{"__id__": int}`; cha/con và component khớp nhau (kể cả con trực tiếp của `cc.Scene`), không node nào nằm dưới hai cha; scene có đúng một `cc.Scene` và `_globals`.
  - Node tách rời (`_parent` null, không nằm trong `_children` nào) mà còn bị tham chiếu hoặc có component/con: lỗi. Node rỗng không ai trỏ tới: cảnh báo. Node Cocos cố ý ghi ngoài cây (con gắn thêm của nested prefab, `prefabRootNode`, node giữ chỗ của TargetOverride) không bị báo.
  - Object không ai trỏ tới, `_id` trùng, `fileId` trùng: cảnh báo.
  - File có dữ liệu lạ chỉ báo lỗi cho file đó; các file khác vẫn được kiểm.
- **Asset**: mọi `{"__uuid__", "__expectedType__"}` phải có trong `.meta` của dự án hoặc asset nội bộ Creator, kể cả sub-asset (`@f9941`, `@6c48a`, mesh trong fbx). Importer phải khớp kiểu mong đợi (ví dụ `cc.SpriteFrame` trỏ vào uuid ảnh gốc là lỗi, kèm gợi ý `@f9941`). `.meta` còn mà file đã mất: lỗi. uuid toàn số 0: lỗi.
- **Script**: `__type__` dạng class id phải khớp một `.ts.meta` (component `.js` được nhận theo uuid); class không phải Component phải có `@ccclass('Tên')`; `cc.X` phải là class engine đăng ký trong Creator. File `.ts` không phải UTF-8 được đếm, không làm dừng lệnh.
- **Asset nội bộ Creator** tìm theo thứ tự: `--creator` (thư mục bất kỳ của bản cài, kể cả `Editor.App.path`); biến `COCOS_CREATOR`; `temp/tsconfig.cocos.json` của dự án; vị trí mặc định của Cocos Dashboard cho `creator.version` trong `package.json`. Không thấy thì uuid ngoài dự án là "không kiểm được" (không phải lỗi).
- `--max N`: số dòng tối đa mỗi loại cho mỗi file (mặc định 30). `-q`: chỉ in file có vấn đề.
- Chưa kiểm `propertyOverrides` của nested prefab có trỏ đúng `fileId` trong prefab nguồn hay không.
- Base: `validate assets` exit 0 (SandSimulation.prefab, từng có 2 tham chiếu tới asset đã xoá, đã bị xoá ngày 2026-10-28).

### `check-scripts`

```
python -B -P tools/unity-port/u2c.py check-scripts .
python -B -P tools/unity-port/u2c.py check-scripts assets/7.Scripts --strict
```

- Hai Component `@ccclass` trong một file: lỗi (Cocos từ chối cả bundle script). Tên `@ccclass` trùng giữa hai file: lỗi. Tên file, tên class, tên `@ccclass` khác nhau: cảnh báo.
- **Vòng import** (chỉ tính import còn lại sau biên dịch, như Babel của Creator):
  - vòng chỉ dùng giá trị của nhau trong method (ví dụ UI ↔ PointerController của base): cảnh báo, exit 0; `--strict` thì thành lỗi;
  - vòng có chỗ dùng lúc nạp module (`extends X`, `@property(X)`, khởi tạo static, câu lệnh top-level): lỗi, kèm dòng dùng và thứ tự import làm hỏng. File của X nạp trước thì lúc đó X còn `undefined`.
- `.ts` thiếu `.meta`: cảnh báo. Hai `.meta` trùng uuid: lỗi. `.ts` không phải UTF-8 hoặc `.ts.meta` hỏng: lỗi, lệnh vẫn chạy hết các mục.
- Đọc TS bằng lexer riêng (đã đối chiếu với AST của TypeScript trên 229 file thật). Câu lệnh không đọc được được đếm.

### `check-ts`

```
python -B -P tools/unity-port/u2c.py check-ts .
python -B -P tools/unity-port/u2c.py check-ts <dự án> --node <node> --tsc <thư mục gói typescript> --show-config
```

- node: `--node`, không có thì lấy trong PATH. TypeScript: `--tsc`, rồi `<dự án>/node_modules/typescript`, rồi `<dự án>/extensions/*/node_modules/typescript`, rồi `tsc` trong PATH.
- Cần `temp/declarations` và `temp/tsconfig.cocos.json` (editor sinh khi mở dự án). Thiếu thì exit 2 với gợi ý mở project trong Creator một lần.
- tsconfig tạm nằm trong thư mục tạm của hệ thống, không ghi vào dự án: kế thừa `temp/tsconfig.cocos.json`, lấy `compilerOptions` của `tsconfig.json` (`baseUrl`, `paths`, `rootDirs`, `rootDir`, `declarationDir` tương đối được tính theo dự án), thêm lib `DOM.Iterable`. `--show-config` in tsconfig đó.
- Đường dẫn dự án có `[ ]` vẫn chạy được. `--tsc` không chạy được: exit 2.
- Lỗi in theo từng file, đường dẫn tương đối với dự án.

### `cocos-scene`

```
python -B -P tools/unity-port/u2c.py cocos-scene assets/6.Scenes/PlayScene.scene
python -B -P tools/unity-port/u2c.py cocos-scene . --strict
```

- **In ra**: HDR và tone mapping; ambient (LDR và HDR); đèn chính và đèn khác (màu, illuminance/luminance, nhiệt độ màu, hướng chiếu world, bóng); Shadows của scene, số renderer bật Cast Shadows; fog đủ field (kể cả atten); skybox; camera (projection, orthoHeight/fov, near/far, clear flags kèm màu, priority, visibility theo tên layer).
- **Cảnh báo**, mỗi cái dẫn mục docs/06:
  - §5.2: HDR bật; hai DirectionalLight cùng bật;
  - §5.3: WCam của base còn bật cạnh camera port; camera vẽ sau xoá hình camera trước; priority trùng; camera 3D không nhỏ hơn camera UI; perspective có near ≤ 0;
  - §5.6: Use Color Temperature còn bật; fog Exp/Exp2 khác start 0 / atten 4; bóng thiếu bước; Sphere/Spot thiếu luminance/range.
- **Ghi chú**: còn giá trị LDR mặc định của base.
- Scene thiếu `_useHDR` (hoặc thiếu SkyboxInfo/`_globals`): báo HDR **bật** theo mặc định engine, có cảnh báo §5.2. Thiếu `_toneMappingType`: báo ACES (mặc định engine). Cảnh báo HDR chỉ nhắc ACES (255 → 229, 128 → 157) khi tone mapping là ACES.
- Đèn/camera trong nested prefab đọc từ file prefab, áp override `_active`/`_enabled` một cấp; hướng chiếu world tính cả cha trong scene và `_lrot` override của instance. Nested prefab là model (fbx/glb) được đếm riêng, không mở: MeshRenderer bên trong không nằm trong số đếm Cast Shadows.
- Có cảnh báo vẫn exit 0; `--strict` thì exit 1. File hỏng (tham chiếu sai, vòng `_children`…) in `Lỗi: <file>: ...`, các file khác vẫn chạy, exit 2.

---

## Sửa nhanh scene/prefab: `scene-set`

Đóng scene/prefab trong editor trước khi chạy.

```
python -B -P tools/unity-port/u2c.py scene-set --scene assets/6.Scenes/PlayScene.scene "World/WCam" node pos=0,2,100 euler=-20,0,0 active=true
python -B -P tools/unity-port/u2c.py scene-set --scene assets/6.Scenes/PlayScene.scene "UI/Endcard/Win/Sprite/Text-001" Label _string="You Win!" _color=#ffd700
python -B -P tools/unity-port/u2c.py scene-set --prefab assets/5.Prefabs/Gameplay/Coin.prefab "Coin/Body" UITransform _contentSize=200,50
python -B -P tools/unity-port/u2c.py scene-set --scene assets/6.Scenes/PlayScene.scene --tree Endcard
```

- **Đường dẫn node**: scene tính từ dưới `cc.Scene`; prefab bắt đầu bằng tên node gốc. Node anh em trùng tên ghi `Ten[n]`, đếm từ 0.
- **Đích sửa**: `node` (`pos`, `scale`, `euler` theo Euler Cocos, `active`); hoặc component: `cc.Label`/`Label`, tên script (tra uuid trong `.ts.meta`), hoặc class id.
- Kiểm tra mọi phép gán trước khi ghi: một phép sai là exit 2 và không ghi gì. Thuộc tính chưa có trong file bị từ chối, trừ khi có `--allow-new`. `--dry-run` chỉ in thay đổi. Phần không sửa giữ đúng từng byte.
- Chưa sửa được `propertyOverrides` của nested prefab.

---

## Extension Creator `unity-port`

Menu **Unity Port** trong Cocos Creator 3.8: chạy các lệnh kiểm tra ngay trong editor, in kết quả ra Console, làm mới asset-db.

**Cài đặt** (base không cài sẵn extension này):
- Chép hoặc symlink `tools/unity-port/extension` thành `<dự án>/extensions/unity-port` (giữ tên thư mục `unity-port`).
  - Windows: `mklink /J <dự án>\extensions\unity-port <dự án>\tools\unity-port\extension`
  - macOS / Linux: `ln -s ../tools/unity-port/extension <dự án>/extensions/unity-port`
- Không cần `npm install`.
- Creator: **Extension → Extension Manager → Project**, làm mới rồi bật `unity-port`.

**Biến môi trường** (đọc lúc mở Creator; đổi xong phải mở lại Creator):

| Biến | Ý nghĩa | Mặc định |
|---|---|---|
| `U2C_TOOLS` | Thư mục chứa `u2c.py`, hoặc chính file. Tương đối tính từ dự án. | `<dự án>/tools/unity-port` |
| `U2C_PYTHON` | Lệnh Python (`py -3.12`) hoặc đường dẫn `python.exe` | Thử `python`, `python3`, `py -3.12`; lấy bản đầu tiên ≥ 3.11 |

Đặt biến mà sai thì extension báo lỗi luôn, không tự thử chỗ khác. Creator mở từ GUI (nhất là macOS) có thể không thấy PATH của shell: khi đó đặt `U2C_PYTHON` là đường dẫn tuyệt đối.

**Menu**

| Mục | Lệnh chạy |
|---|---|
| Kiểm tra scene đang mở (validate) | `validate <scene đang mở> --project <dự án> --creator <Editor.App.path>` |
| Kiểm tra mọi scene trong assets (validate) | `validate <mọi .scene> --project … --creator …` |
| Ánh sáng / camera (cocos-scene) | `cocos-scene <scene đang mở>` hoặc mọi scene |
| Kiểm tra script TS (check-scripts) | `check-scripts <dự án>` |
| Type-check TypeScript (check-ts) | `check-ts <dự án>` |
| Làm mới asset-db | `asset-db` → `refresh-asset db://assets` |
| Kiểm tra môi trường | In `u2c.py` và Python đã chọn, rồi chạy `u2c.py --help` |
| Dừng lệnh đang chạy | Dừng tiến trình, kể cả khi lệnh đang chuẩn bị (hỏi scene, dò Python) |

- Mỗi lúc chỉ chạy một lệnh. Console: dòng `Lỗi…`/Traceback/`error TS…` màu đỏ, `Cảnh báo…` màu vàng, dòng cuối là exit code.
- Scene đang mở lấy qua `scene` → `query-current-scene` rồi `asset-db` → `query-path`. Không dùng được (chưa lưu, nằm ngoài `assets/`, message hỏng…) thì chạy trên mọi scene, có cảnh báo. Scene có thay đổi chưa lưu: tool đọc file trên đĩa, nên lưu trước.
- Gọi từ extension/panel khác:
  ```js
  const r = await Editor.Message.request('unity-port', 'run', 'scene-set',
      ['--scene', 'assets/6.Scenes/PlayScene.scene', 'World/WCam', 'node', 'active=false']);
  // r = { code, refreshed }
  ```
  Lệnh ghi file (`apk-export`, `apk-audio`, `glsl`, `mesh-glb`, `rig-glb`, `anim`, `animgraph`, `sprites`, `scene-set`) tự làm mới `db://assets` khi xong. Tham số thứ tư `{ refresh: true | false }` để ép. Tiến trình phát qua broadcast `unity-port:log` `{ cmd, level, line }` và `unity-port:done` `{ cmd, code }`.
- **Giới hạn**: chưa có menu cho lệnh apk/convert (cần đường dẫn nguồn): chạy trong terminal rồi bấm **Làm mới asset-db**. Chưa có panel. Mới test bằng Editor giả, chưa thử trong Creator thật: lần cài đầu cần kiểm tra menu và màu Console.

---

## Thư viện lõi (`core/`, `cocos/`)

Hai package chỉ dùng thư viện chuẩn. Script tự viết khi port nên gọi các hàm này thay vì viết lại parser hay công thức. Ví dụ dưới chạy với thư mục `tools/unity-port` trong `sys.path`.

| Module | Việc |
|---|---|
| `core.cli` | Quy ước lệnh: `UserError` (exit 2), thiếu gói (exit 3), `Tally` đếm mục bỏ qua, stdout UTF-8. |
| `core.unity_yaml` | Đọc YAML text của Unity (.unity .prefab .asset .mat .controller .anim .meta). Helper: reference, số (kể cả `Infinity`), vector, quaternion, `matrix4`, propertyPath, UnityEvent, spriteBorder, `material_properties` / `material_keywords` (đọc được cả typetree UnityPy). |
| `core.guid_index` | Tự tìm gốc nguồn Unity; chỉ mục guid → đường dẫn (Assets, Packages, Library/PackageCache); tên class script; `shader_info`; tên sub-asset. |
| `core.unity_tree` | Cây GameObject: component, TRS local, active/layer/tag. Mở PrefabInstance (lồng, variant, định dạng cũ), áp override. `Tree.resolve` tra reference trong prefab lồng. |
| `core.rotmath` | Euler ↔ quaternion (Unity ZXY, Cocos YZX), quay vector, ghép TRS world. |
| `core.axes` | Đổi trục Unity → Cocos theo quy ước lật X (§5.4), node con xoay cho Camera/Light. |
| `core.color` | Công thức §5: ×255, Color32, bình phương màu đèn/ambient, illuminance xuất phát, Flat/Trilight, fit từ pixel đo, lux ↔ LDR. |
| `core.builtin_shaders` | Bảng shader/material/mesh built-in; đọc `.shader`; chọn property màu/texture chính (`[MainColor]` → `_BaseColor` → `_Color`); `flag_attributes` cho shader đã build. |
| `cocos.ids` | uuid ổn định, nén/giải nén uuid Cocos 3.8, sub-asset `@6c48a`/`@f9941`/`@b47c0`, fileId ổn định. |
| `cocos.jsonio` | Đọc/ghi JSON Cocos giữ nguyên định dạng (mở rồi lưu không đổi một byte). |
| `cocos.quat` | `Quat.fromEuler` / `toEuler` của engine. |
| `cocos.cc_scene` | Sửa `.scene`/`.prefab`: tìm node theo đường dẫn, thêm node/component, gỡ cây con, compact, `check_tree`, duyệt tham chiếu `__id__`/`__uuid__`. |
| `cocos.cocos_assets` | `AssetDB`: uuid asset, `write_*_meta` đúng `ver` Creator 3.8.8 (gộp với meta cũ), chỉ mục uuid kể cả sub-asset, `Doc` dựng scene/prefab mới, `material_json`. |
| `cocos.gltf` | Ghi `.glb` từ `MeshData` (hệ trục Unity → lật X, đảo winding, lật V), skin, `validate_glb`. |

```python
import sys; sys.path.insert(0, 'tools/unity-port')
from unity2cocos.core import axes, builtin_shaders, color, guid_index, unity_tree, unity_yaml

idx = guid_index.load(scene_path)              # tự tìm gốc từ đường dẫn scene
tree = unity_tree.load_tree(scene_path, idx)
for node, depth in tree.walk():
    pos, rot, scl = node.world()               # world của Unity
    cpos, crot, cscl = axes.trs(pos, rot, scl) # đổi sang Cocos (lật X)
tree.tally.report()

mat = unity_yaml.load(mat_path).of_class(21)[0].body
props = unity_yaml.material_properties(mat)
shader = idx.shader_info(unity_yaml.ref_guid(mat['m_Shader']), unity_yaml.ref_id(mat['m_Shader']))
main = builtin_shaders.main_color_property(shader.properties if shader else None)
if main in props['colors']:
    rgba255 = color.color_to255(props['colors'][main])   # §5.5: ×255 chép thẳng
```

---

## Test

```
python -B -P tools/unity-port/u2c.py test            # toàn bộ, khoảng 30 giây
python -B -P tools/unity-port/u2c.py test -k test_check -v
```

- Test chỉ dùng dữ liệu tổng hợp trong `unity2cocos/tests/fixtures/` hoặc sinh trong thư mục tạm. Không có asset game thật trong repo.
- Vài test đọc tại chỗ (chỉ đọc) scene và meta của base để so; không có base thì tự skip. Test cần `sh`, `unzip`, node hoặc tsc tự skip khi máy không có.
- Smoke test trên dữ liệu thật chạy khi đặt biến môi trường, không thì skip:

| Biến | Dùng cho |
|---|---|
| `U2C_SMOKE_APK=<apk>` | `test -k TestSmokeApk` |
| `U2C_SMOKE_MESH_DIR=<thư mục Mesh>` | `test -k test_convert_mesh` |
| `U2C_SMOKE_MESH_GLB="<a.asset>;<b.asset>=<glb cũ>\|..."` | so từng byte với glb cũ |
| `U2C_SMOKE_ANIM_DIR=<thư mục .anim>`, `U2C_SMOKE_CONTROLLER=<file.controller>` | `test -k test_convert_anim` |

---

## Đợt 2 (chưa làm)

**Pipeline dựng scene tự động** (bước lớn nhất, chủ yếu phục vụ project Unity Built-in dùng FBX):
- `port.json` trong dự án game (đường dẫn tương đối), thư mục làm việc đã gitignore.
- Ánh sáng theo §5 (công thức đã có trong `core.color`): ambient, sun, sky, fog (`fogAtten` 4 cho Exp/Exp2), clear flag; đọc `m_LightsUseLinearIntensity`; spot/point light (`_luminance*`, `_range`, `_spotAngle`); bóng (`m_CastShadows`, PCF/soft, saturation).
- Dựng scene từ cây Unity (mirror X, pivot FBX, collider, joint, UI/TMP, camera và đèn trên node con), ghép vào PlayScene và **tắt đèn và WCam của base**.
- `.mat` → `.mtl` (URP `_BaseColor`/`_BaseMap`/`_Smoothness`/`_Surface`, keyword `_EMISSION`, HDR → emissiveScale, Lambert mũ 2), particle (sub-emitter, trail, simulation space), prefab, báo cáo sinh từ dữ liệu, so sánh node Unity ↔ Cocos.
- Glue runtime (Animator, stub script, Tag) và extension có panel chạy từng stage, refresh theo thư mục ra.
- Golden test chạy lại converter vào thư mục tạm (dữ liệu thật để ở dự án game, gọi qua biến môi trường).

**Mở rộng các lệnh đợt 1**:
- `Tree.resolve` xử lý thêm reference do `m_Modifications` của file ngoài ghi đè, rồi cho inspect dùng chung.
- Tên class của script nằm trong DLL (cần hash MD4 namespace + class).
- Cache chỉ mục guid ra đĩa cho project lớn.
- `world` tính RectTransform theo anchor.
- `anim`: thuộc tính material, blendShape, tự nhận node UI từ scene/prefab, giải path `path_0x…` của AssetRipper bằng crc32 (`--hierarchy`).
- APK: tên scene Addressables từ catalog, rig từ APK, cắt sprite từ APK.
- Nhiệt độ màu đèn → RGB (`m_UseColorTemperature`).
- Xác minh các fileID built-in còn `verified=False`.
- `validate` kiểm `propertyOverrides` của nested prefab; `cocos-scene` mở nested prefab nhiều cấp.
- Thông báo lỗi tham số của argparse: nhóm soi nguồn đã tiếng Việt, các nhóm khác còn tiếng Anh.
- `rig-glb` in tổng kết các renderer bị bỏ trước khi báo lỗi (hiện lý do bị che khi lệnh dừng).
- `glsl` với Unity < 2021.2 và atlas sprite xoay 90° mới kiểm bằng dữ liệu tổng hợp; cần đối chiếu khi gặp dữ liệu thật.
