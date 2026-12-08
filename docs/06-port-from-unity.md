# 06 · Port game Unity sang playable Cocos

Quy trình chuẩn khi game mới là bản port từ Unity. Người dùng chỉ gửi **một đường dẫn**: file APK/XAPK/AAB, thư mục bản xuất AssetRipper, hoặc project Unity bên sản xuất giao.

Thứ tự làm việc:
1. Tự nhận dạng loại nguồn (§1).
2. Làm đúng nhánh (§2–§4).
3. Màu sắc/ánh sáng (§5).
4. Logic (§6).
5. Asset (§7).

Các bước lặp lại đã thành lệnh của bộ tool [`tools/unity-port`](../tools/unity-port/README.md): `python -B -P tools/unity-port/u2c.py <lệnh>` và hai script `detect-input.sh`, `merge-splits.sh`. Chạy từ gốc dự án Cocos (bản copy của base có sẵn `tools/unity-port`). Bảng lệnh ở [Phụ lục §11](#11-phụ-lục-bộ-tool-toolsunity-port), cài đặt và tuỳ chọn ở README của tool.

Mọi lệnh **chỉ đọc** nguồn, chạy được bằng Git Bash, macOS và Linux, không phụ thuộc máy. `<P>` là đường dẫn người dùng gửi. Đường dẫn hay có dấu cách (`Telegram Desktop`, `New folder`…), nên luôn đặt trong nháy kép và không lặp kiểu `for x in $(find …)`.

---

## 0. Nguyên tắc

1. **Số lấy từ dữ liệu, hành vi lấy từ video, tên lấy từ script.**
   - Giá trị (thời gian, ngưỡng, màu, vị trí…) đọc từ YAML của scene/prefab/asset, từ cấu hình phát hành, hoặc từ APK. **Không** lấy giá trị mặc định trong code C#.
   - Hành vi lấy từ video gameplay của game gốc.
2. **Có cả APK lẫn bản export thì tin APK** về hình ảnh (shader, vật liệu, đèn): đó là thứ người chơi thấy, bản export có thể cũ hơn.
3. **Không chỉnh màu theo cảm giác.** Chụp cùng một vật trên game gốc và trên Cocos, đo pixel (§5.8).
4. **Không tự bỏ logic.** Mọi chỗ khác game gốc (bỏ bước, đổi ngưỡng, đổi hiệu ứng) phải ghi vào `PORT_NOTES.md` của dự án (§8) và được người dùng đồng ý. Các port trước bị sót logic chính vì bỏ âm thầm.
5. **Xin đủ bằng chứng ngay từ đầu.** Thiếu APK (để lấy shader/chuỗi) hoặc video gameplay thì hỏi người dùng ngay, đừng đợi tới giữa chừng.
6. **Giữ file nguồn.**
   - APK gốc để **cạnh** thư mục export, không để bên trong: export lại sẽ xoá sạch thư mục đích.
   - Ghi đường dẫn, phiên bản nguồn và tên log AssetRipper vào `PORT_NOTES.md`.

---

## 1. Nhận dạng đầu vào

```bash
P="<đường dẫn người dùng gửi>"
sh tools/unity-port/detect-input.sh "$P"
```

Script chỉ đọc. Nó nhận `.apk .xapk .apks .apkm .aab .obb .zip`, APK đã giải nén hoặc đã gộp, bản export AssetRipper (có hoặc không có lớp vỏ `ExportedProject/`) và project Unity.
- In các dấu hiệu theo bảng dưới, cùng engine/backend (IL2CPP/Mono), metadata (bình thường hay mã hoá), phiên bản Unity, base của bộ split, OBB/AAB, Addressables.
- Dòng `=>` cuối cùng chỉ mục cần làm tiếp (§2/§3/§4).
- Exit 1: không nhận dạng được. Khi đó đọc bảng dưới và kiểm tra tay.

| Thấy gì | Là gì | Làm theo |
|---|---|---|
| `AndroidManifest.xml` + `lib/<abi>/libunity.so` + `libil2cpp.so` + `assets/bin/Data/` + `Managed/Metadata/global-metadata.dat` | APK Unity **IL2CPP** đủ file | §2 |
| `AndroidManifest.xml` + `libunity.so` + `assets/bin/Data/Managed/Assembly-CSharp.dll`, không có `libil2cpp.so` | APK Unity **Mono**: lấy được code C# đầy đủ | §2 |
| Có `assets/bin/Data/` (+ `global-metadata.dat` hoặc `Managed/*.dll`) nhưng **không có `lib/<abi>/libunity.so`**; manifest có `requiredSplitTypes` | **Base APK của bộ split**: **thiếu file APK** | Xin đủ bộ (§2.4) |
| Chỉ có `AndroidManifest.xml` + `lib/<abi>/*.so`, không có `assets/` | APK split theo ABI (`config.<abi>.apk`) | Xin base APK và đủ bộ (§2.4) |
| Đủ `libunity.so` + `assets/bin/Data/` nhưng dữ liệu chỉ có scene đầu (lệnh dưới) | Dữ liệu ở OBB hoặc asset pack | Xin `.obb` / asset pack (§2.4) |
| Không có `AndroidManifest.xml`, chỉ có `assets/bin/Data/…` (thường kèm `unity_obb_guid`) | `.obb` | Load cùng APK (§2.4) |
| Có các file `*.apk` ở gốc archive (+ `manifest.json` / `info.json`) | `.xapk` / `.apks` / `.apkm` | §2.4 |
| Có `Android/obb/<pkg>/*.obb` bên trong `.xapk` | APK + OBB | AssetRipper **bỏ qua** OBB này, phải lấy ra riêng (§2.4) |
| `toc.pb` + `splits/*.apk` | `.apks` của bundletool | §2.4 |
| `BundleConfig.pb` + `<module>/manifest/AndroidManifest.xml` | `.aab` | §2.4 |
| `libcocos.so` + `assets/main.js`, hoặc `assets/index.html` + `cocos2d-js*.js` | **Không phải Unity** (game Cocos) | Không dùng AssetRipper; ảnh/âm thanh nằm trong `assets/assets/<bundle>/native/` |
| `libgodot_android.so`, `libUE4.so`/`libUnreal.so`, `libflutter.so` | Engine khác | Chỉ tái dùng được ảnh/âm thanh rời |
| Thư mục có `ExportedProject/` + `AuxiliaryFiles/` | **Bản export AssetRipper** | §3 (`E=<P>`) |
| Thư mục có `Assets/` + `ProjectSettings/`, đếm được **≥ 3/5** thư mục tên class | **Bản rip AssetRipper không có lớp vỏ** (gửi thẳng `ExportedProject/`, hoặc bản rip đã mở/sửa bằng Unity). **Không phải** project gốc: script chỉ là vỏ hoặc đã bị xoá. | §3; thay `$E/ExportedProject` bằng chính thư mục này |
| Thư mục có `Assets/` + `ProjectSettings/ProjectVersion.txt`, đếm được 0 thư mục tên class | **Project Unity** bên sản xuất giao | §4 |
| Thư mục có `assets/bin/Data/` + `lib/` | APK đã giải nén | AssetRipper → Open Folder (§2) |

### 1.1 Thông tin cần ghi ngay vào `PORT_NOTES.md`

`detect-input.sh` đã in sẵn các mục dưới: version, magic metadata, `requiredSplitTypes`, `PlayAssetDeliveryInitialization`, bundle từ xa, số scene của bản không nén. Các lệnh tay dưới đây chỉ để kiểm tra lại.

Các lệnh dưới đọc **một APK**.
- `.xapk` / `.apks` / `.apkm`: lấy APK base ra thư mục tạm trước (không sửa file gốc).
- `.aab`: thêm tiền tố `base/` vào mọi đường dẫn.

```bash
# Lấy APK base từ bộ split (APK có assets/bin/Data/)
T="$(mktemp -d)"; unzip -qo "$P" -d "$T"
find "$T" -name '*.apk' -print0 | while IFS= read -r -d '' a; do
  echo "$a  data=$(unzip -Z1 "$a" | grep -c '^assets/bin/Data/')  so=$(unzip -Z1 "$a" | grep -c '^lib/.*\.so$')"; done
# rồi đặt P="<APK có data>" và chạy tiếp:

# Phiên bản Unity (bản nén LZ4 → data.unity3d; bản không nén → globalgamemanagers)
unzip -p "$P" assets/bin/Data/data.unity3d       | head -c 64  | tr -c '[:print:]' ' '
unzip -p "$P" assets/bin/Data/globalgamemanagers | head -c 160 | tr -c '[:print:]' ' '
# Metadata IL2CPP: 4 byte đầu phải là "af 1b b1 fa"; byte thứ 5 = version (1f = 31; 27 = 39 với Unity 6000.3)
unzip -p "$P" assets/bin/Data/Managed/Metadata/global-metadata.dat | head -c 8 | od -An -tx1
# Bản split? Play Asset Delivery?
unzip -p "$P" AndroidManifest.xml | tr -d '\000' | grep -aoE 'requiredSplitTypes|com\.android\.vending\.splits\.required' | sort -u
unzip -p "$P" assets/aa/settings.json 2>/dev/null | grep -oE 'PlayAssetDeliveryInitialization' | sort -u
# Addressables: bundle trong APK (RuntimePath) và bundle tải từ xa (https)
unzip -Z1 "$P" | grep '^assets/aa/' | grep '^assets/aa/catalog\.' | while IFS= read -r c; do unzip -p "$P" "$c"; done \
  | grep -aoE '(https?://|\{[^}]*RuntimePath\})[^"]*\.bundle' | sed -E 's#^(https?://[^/]+|\{[^}]*\}).*#\1#' | sort | uniq -c
# Bản không nén: số scene có trong file (bản LZ4 thì so sau khi rip, §2.3)
unzip -Z1 "$P" | grep -cE '^assets/bin/Data/level[0-9]+(\.split0)?$'
```

Đọc kết quả:
- **Metadata** không bắt đầu bằng `af 1b b1 fa`: metadata bị mã hoá. Không khôi phục được script; chỉ còn dữ liệu + video. Đừng cố giải mã.
- **Manifest có `requiredSplitTypes` / `com.android.vending.splits.required`**: đây là base của bộ split, đứng một mình không đủ. Phải xin đủ bộ (§2.4), kể cả khi trong zip vẫn thấy `assets/bin/Data/`.
- **`PlayAssetDeliveryInitialization`**: Addressables đi qua Play Asset Delivery.
  - APK build thẳng vẫn chứa bundle trong `assets/aa/Android/`.
  - Bản tải từ store thì bundle nằm trong APK asset pack, nên cần đủ bộ.
- **Addressables**:
  - Chỉ có dòng `{…RuntimePath}`: bản APK này đủ nội dung. URL `https://…catalog_*.hash` trong `settings.json` chỉ là catalog cập nhật từ xa; ghi vào `PORT_NOTES.md` rằng bản cập nhật sau có thể khác.
  - Có dòng `https://<host>`: các bundle đó tải từ CDN, **không có trong APK**. Chỉ port phần có trong APK, phần còn lại dựng theo video.
  - Có `assets/aa/settings.json` mà không có file `.bundle` nào trong `assets/aa/Android/`: thiếu nội dung, xin đủ bộ.

---

## 2. Đầu vào là APK (rip bằng AssetRipper)

**Đọc nhanh không cần AssetRipper**: `python -B -P tools/unity-port/u2c.py apk-inventory "$P"`.
- In phiên bản Unity, scene (tên theo BuildSettings, kèm GameObject gốc), mesh, material kèm tên shader, shader, audio, script.
- Tự ghép `*.splitN`, mở `.apk`/`.obb` lồng trong `.xapk`/`.apks`, đọc `.aab` và bundle `assets/aa`.
- Báo "không có object Unity nào" nghĩa là đầu vào thiếu phần (§2.4).
- Lấy thẳng từ APK: mesh và màu material (`apk-export`), âm thanh (`apk-audio`), GLSL (`glsl`, §5.7). Vẫn rip bằng AssetRipper (§2.2–2.3) khi cần YAML, script hoặc cả project.

### 2.1 Phiên bản AssetRipper
- Phiên bản nằm ở dòng `System : AssetRipper Version: …` trong vài dòng đầu của log (`AssetRipper_<yyyyMMdd_HHmmss>.log`, cạnh file chạy). `compile_time.txt` chỉ có ngày build, không có số phiên bản.
- Cần **bản 2.x**: đọc được build không nén (`*.splitN`) và Unity 6000.x.
- `AssetRipper.GUI.Premium` là bản Premium: có Script Content Level 3, Static Mesh Separation, Shader Decompile. `AssetRipper.GUI.Free` là bản miễn phí. Trên Windows có đuôi `.exe`.

### 2.2 Cài đặt (phải chỉnh **trước khi** load file)
Chạy AssetRipper, nó mở giao diện web trong trình duyệt. Vào View → Settings, chỉnh rồi Save. Đã load file rồi thì File → Reset, chỉnh, rồi load lại.

| Setting | Dùng | Lý do |
|---|---|---|
| Script Content Level | **Level 2** | Mono: đủ thân hàm. IL2CPP: chỉ có tên hàm. Có Premium thì export thêm một bản Level 3 ra thư mục khác để tham khảo: khôi phục khoảng 10–20% hàm trên x86, **thấp hơn trên ARM** (APK Android là ARM). |
| Script Export Format | **Hybrid** | Game code ra `.cs`, plugin ra `.dll` |
| Image Export Format | **Png** | |
| Sprite Export Format | **Yaml** | Giữ `m_Rect`, `m_Pivot`, `m_Border` (9-slice) |
| Audio Export Format | **Default** | Thường ra `.ogg`, đổi sang `.mp3` sau (§7) |
| Shader Export Format | **Dummy** | Giữ khối `Properties`. Code shader thật lấy theo §5.7. |
| Text Export Format | **Parse** | Level JSON, Spine `.json` + `.atlas` |
| Lightmap Texture Export Format | **Image** (hoặc Exr) khi game có lightmap (§5.1) | Mặc định Yaml là định dạng nội bộ Unity, Cocos không dùng được |
| Bundled Assets Export Mode | **DirectExport** | `GroupByBundleName` khi cần biết asset thuộc bundle nào |
| Enable Static Mesh Separation | **bật** (Premium) | Tách lại mesh bị static-batch |
| Save Settings to Disk | **bật** | Lần sau khỏi chỉnh lại |

### 2.3 Load và export
1. File → **Open File**: chọn `.apk`, `.xapk`, `.apks`, `.obb`. Có OBB thì chọn **cả APK và OBB cùng lúc**. File → **Open Folder**: thư mục đã giải nén hoặc đã gộp split.
2. Chờ log `Processing : Finished processing assets`, rồi kiểm tra trong log:
   - `Android game structure has been found at '…'`. Không có dòng này: đầu vào sai hoặc thiếu.
   - `Files use the 'IL2Cpp' scripting backend` hoặc `'Mono'`. Nếu là **`'Unknown'`: thiếu `libil2cpp.so`/DLL**, mọi component mất script. Quay lại §2.4.
   - `found Unity version: …` và `Using actual IL2CPP Metadata version …`.
   - Có load OBB/asset pack thì phải có thêm `Android obb game structure has been found at '…'`. Không có dòng này: OBB chưa được ghép.
3. Export → **Export All Files** → chọn thư mục đích **mới, rỗng**, tick **Create Subfolder** → Export Unity Project.
   - Thư mục đích không rỗng sẽ bị **xoá sạch**. Không đặt tên `Desktop`, `Documents`, `Downloads`.
   - Export xong khi log có `Export : Finished post-export`. Đọc các dòng `Export [Warning]`.
4. **Chép log ra cạnh thư mục export** và ghi tên log vào `PORT_NOTES.md`.
   - Log đặt tên theo giờ máy, còn thư mục `AssetRipper_export_…` đặt theo giờ UTC, nên tên hai bên không khớp.
   - Tìm đúng log: `grep -l 'Attempting to export assets to .*<tên thư mục export>' "<thư mục AssetRipper>"/AssetRipper_*.log`.
5. Bản LZ4: so số scene trong `ProjectSettings/EditorBuildSettings.asset` với số file `.unity` được export. Thiếu scene nghĩa là thiếu OBB hoặc asset pack.
6. Mesh trong bản export là YAML `.asset`, Cocos không import được. Chuyển bằng `u2c.py mesh-glb` (mesh tĩnh) hoặc `u2c.py rig-glb` (có xương), xem §7.
7. Chạy tự động không click (bản ≥ 1.3.8):
   - mở với `--headless --port <n>`, rồi `POST /LoadFile` (field `Path`) và `POST /Export/UnityProject` (`Path`, `CreateSubfolder=true`);
   - headless **xoá thư mục đích mà không hỏi**.

### 2.4 APK tách nhiều phần (split), OBB, AAB

| Đầu vào | AssetRipper xử lý | Cần làm |
|---|---|---|
| `.apk`, `.obb`, `.zip` | Load thẳng | |
| `.xapk`, `.apks` dạng phẳng | Gộp **các `.apk` ở gốc** archive | Load thẳng. **OBB trong `.xapk` (`Android/obb/…`) bị bỏ qua**: giải nén lấy `.obb` ra rồi chọn cả hai. |
| `.apks` của bundletool (`toc.pb`, `splits/`, `asset-slices/`) | Không thấy gì vì APK nằm trong thư mục con | Gộp tay, rồi Open Folder |
| `.apkm` | Không nhận | Gộp tay. Nếu 4 byte đầu là `50 4b 03 04` thì thử đổi đuôi thành `.apks`. |
| Chọn nhiều `.apk` split cùng lúc | Không tự gộp, ra backend `Unknown` | Gộp tay |
| Chỉ có `base.apk` | Backend `Unknown` | **Thiếu file APK**. Xin `config.arm64_v8a.apk` (hoặc `split_config.arm64_v8a.apk`) và **mọi** APK asset pack Unity trong bộ (thiếu pack nào mất phần dữ liệu đó): `UnityDataAssetPack` (các scene sau scene đầu), `UnityTextureCompressionsAssetPack` (asset chung + scene đầu khi bật texture compression targeting), `UnityStreamingAssetPack` (StreamingAssets) |
| `.aab` | Không nhận | Gộp `base/lib` và `assets/` của **mọi** module rồi Open Folder. Chỉ mở `base/` thì chỉ có scene đầu. |
| Hai APK, hoặc hai OBB / hai thư mục asset pack | Lỗi `2 Android game stuctures has been found` / `2 Android obb game stuctures has been found` | Chỉ một APK (đã gộp) + tối đa một OBB. Nhiều asset pack thì gộp vào một thư mục. |

Gộp (thư mục ra phải mới hoặc rỗng):
```bash
sh tools/unity-port/merge-splits.sh "<thư mục mới>" "<file .aab | .xapk | .apks | .apkm>" ["<các .apk / .obb khác>" ...]
```
- Kết quả nằm ở `<thư mục mới>/merged`:
  - `.aab`: gộp `base/lib` và `assets/` của mọi module;
  - `.apks` của bundletool: lấy `splits/` và `asset-slices/`;
  - OBB trong `.xapk` cũng được gộp.
- Lệnh tự kiểm tra `assets/bin/Data/`, `libil2cpp.so` (hoặc DLL Mono) và `global-metadata.dat`, thiếu thì exit 1.
- Sau đó AssetRipper → Open Folder `<thư mục mới>/merged`. Kiểm tra lại bằng `detect-input.sh "<thư mục mới>/merged"`.

Các lệnh `apk-*` và `glsl` của bộ tool đọc thẳng `.xapk`, `.apks`, `.aab`, OBB và thư mục bộ split, không cần gộp. Nếu tự viết script UnityPy: `UnityPy.load(<file.apk>)` **không** ghép `*.splitN` nằm trong zip. Nó nạp các phần đó thành file rỗng mà không báo lỗi, nên APK không nén mất scene và sharedassets. Đi qua `unity2cocos.apk.loader` để tránh lỗi này.

**StreamingAssets không được export** trên Android (json, mp4, `.bank`…). Phải tự liệt kê:
```bash
unzip -Z1 "$P" | grep '^assets/' | grep -vE '^assets/(bin|aa)/'
```
- Không dùng wildcard kiểu `'assets/*'` trong lệnh unzip: unzip 6.00 không đi vào thư mục con. Liệt kê hết rồi lọc bằng `grep`.
- Kết quả lẫn file của SDK quảng cáo (`mraid.js`, `audience_network…`): chỉ giữ file của game.
- Bản APK + OBB hoặc AAB: StreamingAssets nằm trong `.obb` hoặc `UnityStreamingAssetPack`. Chạy cùng lệnh trên các file đó.

---

## 3. Đầu vào là bản export AssetRipper

`E` là thư mục export. Nếu người dùng gửi thẳng `ExportedProject/` (bản rip không có lớp vỏ, §1), thay `$E/ExportedProject` bằng chính thư mục đó.

### 3.1 Cấu trúc và nguồn gốc
```
<export>/
├─ ExportedProject/
│  ├─ Assets/
│  │  ├─ <đường dẫn gốc nếu biết>     scene .unity, Resources/…, thư mục gốc của game
│  │  ├─ Scripts/Assembly-CSharp/     class C# (IL2CPP: chỉ có tên, không có thân hàm)
│  │  ├─ Plugins/*.dll                thư viện (DOTween, UI, TMP, URP, Spine…)
│  │  ├─ GameObject/*.prefab   MonoBehaviour/*.asset (ScriptableObject: level, config, URP asset, volume profile)
│  │  ├─ Material/*.mat   Shader/*.shader (dummy)   Mesh/*.asset (YAML)
│  │  ├─ Texture2D/*.png  Sprite/*.asset   AudioClip/*.ogg   Font/*.ttf
│  │  └─ AnimationClip/*.anim   AnimatorController/*.controller   TextAsset/*
│  └─ ProjectSettings/
└─ AuxiliaryFiles/ (GameAssemblies/*.dll, path_id_map.json)
```

```bash
E="<export>"
cat "$E/ExportedProject/ProjectSettings/ProjectVersion.txt"
[ -d "$E/ExportedProject/Library" ] && echo "ĐÃ MỞ BẰNG UNITY: version và YAML có thể đã bị sửa"
grep -nE '^\s+(productName|companyName):' "$E/ExportedProject/ProjectSettings/ProjectSettings.asset"   # tên game
# Log AssetRipper: cạnh file chạy AssetRipper (thường là thư mục cha của export); không thấy thì hỏi người dùng
L=$(grep -l "Attempting to export assets to .*$(basename "$E")" "$(dirname "$E")"/AssetRipper_*.log 2>/dev/null | tail -1)
[ -n "$L" ] && grep -aE 'AssetRipper Version|ScriptContentLevel|ShaderExportMode|Attempting to read files from|Android game structure has been found|scripting backend|Exporting to Unity version' "$L"
```
- **Phiên bản Unity thật**: dòng `Exporting to Unity version` trong log.
  - Không có log: nếu `ProjectVersion.txt` **chỉ có** dòng `m_EditorVersion` (không có `m_EditorVersionWithRevision`) và không có `Library/`, đó là bản AssetRipper ghi, tin được.
  - Có `m_EditorVersionWithRevision` hoặc `Library/`: bản export **đã được mở bằng Unity**. Version đã bị ghi đè, và YAML có thể đã mất dữ liệu (ví dụ field của URP camera/light data). Hãy xin hoặc giữ một bản export nguyên gốc để đọc.
- Bản export **không có** `global-metadata.dat`, `libil2cpp.so`, `data.unity3d` hay code shader thật:
  - Dòng log `Attempting to read files from <file>` chỉ ra APK gốc. Ghi vào `PORT_NOTES.md` và dùng file này cho §5.7 và §6.1 #10.
  - Dòng `Android game structure has been found at '<temp>'` là bản giải nén tạm cạnh file chạy AssetRipper. Thư mục còn thì dùng như APK đã giải nén.
  - Không có cả hai: **hỏi người dùng gửi APK ngay**, xin luôn video gameplay (§6.1 #11).

### 3.2 IL2CPP hay Mono
```bash
grep -aq '__Il2Cpp' "$E/AuxiliaryFiles/GameAssemblies/__Generated.dll" 2>/dev/null && echo IL2CPP
grep -rhoE '\bif \(' "$E/ExportedProject/Assets/Scripts/Assembly-CSharp" --include=*.cs | wc -l   # ≈ 0 → chỉ là vỏ rỗng
```
- **Mono**: `.cs` có code thật, đọc và port thẳng. Cần chất lượng tốt hơn thì mở `Assembly-CSharp.dll` bằng ILSpy.
- **IL2CPP** (mọi APK store từng gặp): thân hàm rỗng, **mất cả giá trị khởi tạo field**.
  - **Còn giữ được**: tên class/field/method, **enum và giá trị**, `const`, attribute, và **giá trị mặc định của tham số hàm**. Ví dụ `MoveAlongArc(Vector3 target, float duration = 0.5f, float arcHeight = 3f, …)`: dùng các giá trị này khi nơi gọi không truyền đối số, rồi đối chiếu video.
  - Giá trị `return` trong vỏ (`return null;`, `return default;`, `return CubeColor.Null;`) là **giả**, không phải logic.
  - Logic dựng lại theo §6.1.
  - Tool khôi phục thêm, chỉ dùng khi thật cần:
    - **Cpp2IL**: nhận thẳng `.apk`; `--output-as diffable-cs` hoặc `isil`.
    - **Il2CppDumper**: chỉ đọc metadata ≤ 31, nên Unity 6000.3 (v39) **không chạy**.
  - Không có `Assets/Scripts/` (bản rip đã bị xoá script): guid script không tra được. Tên class suy từ tên field/GameObject.

### 3.3 Tìm scene gameplay
```bash
grep -E '^\s+(- enabled|path):' "$E/ExportedProject/ProjectSettings/EditorBuildSettings.asset"   # thứ tự scene
find "$E/ExportedProject/Assets" -name '*.unity' -print0 | while IFS= read -r -d '' s; do
  echo "$s GO=$(grep -c '^GameObject:' "$s") cam=$(grep -c '^Camera:' "$s") light=$(grep -c '^Light:' "$s") MR=$(grep -c '^MeshRenderer:' "$s") SR=$(grep -c '^SpriteRenderer:' "$s") SMR=$(grep -c '^SkinnedMeshRenderer:' "$s")"; done
find "$E/ExportedProject/Assets" -name '*.prefab' -exec grep -l '^Camera:' {} +         # prefab có camera (GameObject/ lẫn Resources/)
find "$E/ExportedProject/Assets" -name '*.prefab' -exec grep -l '^MeshRenderer:' {} +   # prefab có hình 3D
```
- Scene gameplay là scene có MeshRenderer/SpriteRenderer và các manager (`GameplayManager`, `LevelManager`, `BoardController`…).
- **Gameplay có thể nằm trong prefab** do spawner sinh ra; khi đó scene chỉ có vài object và không có camera. Lần theo các field tham chiếu prefab của spawner.
- Lighting tính theo scene đang active lúc chơi.

### 3.4 Tra cứu trong YAML
- **Script của một component**: `m_Script: {fileID: 11500000, guid: G}` là script game. Tìm bằng `grep -rl "guid: G" --include=*.cs.meta "$E/ExportedProject/Assets/Scripts"`.
- `fileID` khác 11500000 + guid của `Plugins/X.dll.meta`: class trong DLL (UI, TextMeshPro, URP, DOTween, Spine…).
- **Asset bất kỳ** (vật liệu, shader, URP asset, profile…): `grep -rl --include=*.meta "guid: <G>" "$E/ExportedProject/Assets"` rồi bỏ đuôi `.meta`.
- **Shader built-in Unity** (guid `0000000000000000f000000000000000` hoặc `…e000…`) **không có file** trong `Shader/`:
  - fileID 10770 = `UI/Default`, 10753/10754 = Sprites/Default, 10750/10751/10752/10755 = Unlit Transparent / Cutout / Texture / Color;
  - 200/202/203 = Legacy Particles, 210/211 = Particles Standard Surface/Unlit, 10720/10721 = Mobile Particles;
  - 45/46 = Standard (Specular)/Standard, 103/106 = Skybox Cubemap/Procedural; vật liệu 10304 = Default-Skybox.
- `rid: <số>` là `[SerializeReference]`; giá trị nằm ở khối `references: RefIds:` cuối file.
- Bản export không có `PrefabInstance`: prefab lồng nhau đã được trải phẳng vào YAML.
- **Liệt kê mọi component theo object, kèm field**: `python -B -P tools/unity-port/u2c.py components <scene|prefab> [Class ...]` (§11).
- **Transform world của một object**: `python -B -P tools/unity-port/u2c.py world <scene|prefab> "<GameObject>"` (§11).

---

## 4. Đầu vào là project Unity bên sản xuất giao

Có code C# đầy đủ, shader thật và FBX gốc: đây là trường hợp tốt nhất. Bên sản xuất giao hai loại project.

### 4.1 Project playable (Luna / Playworks)

Nhận ra bằng: có `luna.json`, `Assets/SVC_Luna.asset`, và gói `uk.lunalabs.luna` hoặc `com.unity.playworks.upp` trong `Packages/manifest.json`.

| Cần | Đọc ở đâu |
|---|---|
| Scene của quảng cáo | `luna.json` → `unity.scenes[0]` (và `creativeName`). `scenes` rỗng thì **hỏi người dùng**. |
| **Thông số thật lúc phát hành** | `LunaTemp/stage4/develop/js/playground.json` → `fields.<Class>.<field>.defaultValue` (ví dụ `levelTime`, `playableMode`, `isMusicMute`). Thắng giá trị trong code. |
| Danh sách asset thật của quảng cáo | `LunaTemp/project-config.json`. Thứ không có trong đây thì không cần port. |
| **Bản quảng cáo gốc chạy được** (mẫu chuẩn để đo màu) | `LunaTemp/stage4/develop/index.html`. Chạy `npx http-server "<P>/LunaTemp/stage4/develop" -p 8090` rồi mở `http://localhost:8090`. |
| Module bị Luna bỏ | `luna.json` → `unity.unusedModules` (ví dụ không có particle-system) |
| Thiết lập bản phát hành | `luna.json`: `enableRealtimeShadows` (thường `false`: quảng cáo **không có bóng realtime**), `disableAntiAliasing`, texture tối đa 512 px |
| CTA / kết thúc | `grep -rnE 'Luna\.Unity\.\|LunaPlaygroundField' "<P>/Assets" --include=*.cs` |

- **Kiểm tra bản develop có cũ không**: so `playground.json` → `title` với `luna.json` → `creativeName`, và so ngày sửa file. Lệch thì bản develop là creative khác hoặc bản cũ.
- Mỗi creative thường là một scene (`…_Ply_<n>.unity`). Nhiều scene gần giống nhau thì **so sánh từng scene** (màu, chữ, font, âm thanh, ảnh nền, thông số) trước khi gộp thành một scene Cocos + JSON. Mọi khác biệt phải thành field cấu hình, sinh tự động bằng parse YAML chứ không gõ tay.

### 4.2 Project game đầy đủ

Nhận ra bằng: có SDK quảng cáo/analytics (MaxSdk, Firebase…) và Addressables, không có `luna.json`. Lấy scene gameplay theo `EditorBuildSettings`. Phạm vi playable phải do người dùng hoặc storyboard xác định.

### 4.3 Đọc nhanh mọi project

```bash
python -B -P tools/unity-port/u2c.py project-scan "$P" [<scene>]
grep -E 'defaultEaseType|defaultEaseOvershoot' "$P/Assets/Resources/DOTweenSettings.asset" 2>/dev/null
ls "$P/Assets"
```

- `project-scan` in version, color space, mức quality và pipeline theo §5.1, URP asset/renderer, packages, scene trong build, Luna.
- Có `<scene>` (đường dẫn hoặc tên; mặc định là scene đầu trong `luna.json`) thì in thêm RenderSettings, đèn, camera, closure tham chiếu, guid bị thiếu và override.
- Lệnh dùng được cho cả bản export AssetRipper (§3).

- **Code gameplay nằm ở đâu**:
  - thường trong `Assets/_GamePlay_/Scripts`, `Assets/_Game/…`, hoặc thư mục mang tên game;
  - thư mục **mang tên người làm** (dev/VFX) cũng chứa logic thật, đừng bỏ qua;
  - bỏ qua `Plugins/`, `Editor/`, demo của asset store, `TextMesh Pro`.
- **Lấy đúng script quảng cáo dùng**: đi theo guid từ scene quảng cáo bằng `project-scan "$P" <scene> --deps` (closure theo guid) và `components <scene>` (§11). `Resources.Load` không lộ qua guid, nên grep riêng.
- **Thứ tự ưu tiên giá trị**: playground.json (bản phát hành) > override trong scene > YAML của prefab > giá trị khởi tạo trong C#. **Giá trị mặc định trong C# thường không phải giá trị đã phát hành.**
  - Override nằm trong `PrefabInstance` → `m_Modifications` (`propertyPath` + `value`).
  - Field mảng/lồng nhau được đặt trong nháy: `propertyPath: 'musicGame.Array.data[0]'`. Grep bằng `grep -nE "propertyPath: '?<tên field>"`. Một port từng lấy sai BGM vì grep thiếu nháy.
- **Màu/ánh sáng khác nhau ngay trong một họ game** (bản playable Linear, bản game đầy đủ Gamma, hoặc ngược lại). Luôn đọc riêng từng project.
- Thư mục tên tiếng Việt làm Python trên Windows lỗi mã hoá. Lệnh của bộ tool đã tự xử lý; script tự viết thì đặt `PYTHONIOENCODING=utf-8`.
- Grep guid trên cả cây `Assets/` rất chậm với project lớn. Bộ tool lập chỉ mục guid một lần cho mỗi lệnh (Assets, Packages, Library/PackageCache). Lần đầu với project lớn mất vài chục giây, nên chạy một lệnh trên cả thư mục thay vì từng file.
- Bản giao có thể thiếu: thư mục rỗng, guid không tìm thấy, thiếu `ProjectSettings`. Ghi lại và hỏi người dùng.

---

## 5. Màu sắc và ánh sáng

Mục tiêu: **màu trên Cocos trùng với game gốc khi đo pixel.**

Nguyên lý cần nhớ (Cocos 3.8.8):
- Cocos xuất màu bằng `sqrt` (gamma 2.0, **không phải 2.2**).
- **Màu đèn và màu ambient** được đưa lên GPU như giá trị linear, không giải mã. Vì vậy phải **bình phương** khi chép từ Unity.
- Màu vật liệu (`mainColor`) và texture thì Cocos tự giải mã, nên **chép thẳng**.

### 5.1 Đọc cấu hình gốc

`project-scan <P> <scene>` (§4.3) in sẵn hầu hết các mục trong bảng: color space, mức quality, pipeline, renderer, RenderSettings, đèn (màu đã bình phương theo §5.6) và camera. Vật liệu: `mat-info <.mat | thư mục> [lọc tên]`. Lệnh này in shader, keyword, mọi màu (0–1 và ×255), texture kèm tiling/offset, và đánh dấu màu/texture chính theo quy tắc bên dưới. Bảng dưới là nguồn gốc của các số đó, dùng khi cần kiểm tra lại.

| Cần biết | Đọc ở đâu |
|---|---|
| Color space | `ProjectSettings.asset` `m_ActiveColorSpace` (0 Gamma, 1 Linear) |
| Render pipeline | `QualitySettings`, chọn mức quality như sau:<br>- **Bản export (build)**: `m_CurrentQuality`, vì build chỉ giữ các mức của Android.<br>- **Project Unity**: mức `m_PerPlatformDefaultQuality` → `Android` (đếm từ 0), **không** dùng `m_CurrentQuality` (đó chỉ là mức đang chọn trong editor).<br>Mức đó → `customRenderPipeline`; nếu `{fileID: 0}` thì dùng `GraphicsSettings.m_CustomRenderPipeline` (cũng `{fileID: 0}` = Built-in). Mức quality thắng GraphicsSettings. Shadow distance/cascade/render scale/HDR/MSAA đọc từ asset của đúng mức này. |
| Renderer | URP asset `m_RendererDataList[m_DefaultRendererIndex]` (camera có `m_RendererIndex` ≠ −1 thì theo chỉ số đó) → file renderer. Đọc `m_RenderingMode` (0 Forward, 1 Deferred, 2 Forward+ → keyword `_FORWARD_PLUS`) và `m_RendererFeatures`. Mỗi feature (Render Objects, outline, SSAO, Full Screen Pass) đều đổi hình ảnh và phải port. |
| HDR / hậu kỳ | URP asset `m_SupportsHDR`. Với mỗi camera, đọc `m_RenderPostProcessing` trong `UniversalAdditionalCameraData` (MonoBehaviour cùng GameObject với `Camera:`).<br>- **Mọi camera = 0**: không có hậu kỳ/tonemap, bỏ qua mọi Volume và profile.<br>- **Có camera = 1**: hậu kỳ đến từ `Volume` trong scene (`m_IsGlobal`, `sharedProfile`), **và** từ profile mặc định không cần Volume (Unity 6/URP 17): `m_VolumeProfile` của URP asset và của `UniversalRenderPipelineGlobalSettings.asset`. Component chỉ có hiệu lực khi `active: 1` và field có `m_OverrideState: 1` (ví dụ `Tonemapping.mode`: 1 Neutral, 2 ACES). |
| Ambient | Scene: `grep -n -A30 '^RenderSettings:'` (khối này có thể nằm giữa file). `m_AmbientMode`: 0 Skybox, 1 Trilight, 3 Flat. Màu `m_AmbientSkyColor/EquatorColor/GroundColor`, `m_AmbientIntensity`, `m_SkyboxMaterial`, `m_DefaultReflectionMode`, fog `m_Fog*`. |
| Đèn | Khối `Light:` (`m_Type` 1 = Directional, `m_Color`, `m_Intensity`, `m_Shadows.m_Type` 0/1/2, `m_Strength`, `m_Lightmapping`, `m_UseColorTemperature`). Hướng lấy từ `m_LocalRotation` **world** (`u2c.py world`, §11). `GraphicsSettings.m_LightsUseLinearIntensity`. |
| Camera | Khối `Camera:` (`m_ClearFlags`, `m_BackGroundColor`, `orthographic`, `orthographic size`, `field of view`, `near/far clip plane`) + transform **world** (`u2c.py world`, §11). **Script fit camera** (CameraController…) có thể đổi camera lúc chạy: đó là logic cần port. |
| Vật liệu | `.mat`: `m_Shader` (guid → `Shader/*.shader`, dòng `Shader "…"`; shader built-in xem §3.4), keyword, `m_SavedProperties`. Chi tiết bên dưới. |
| Lightmap | Có lightmap khi `LightmapSettings.m_LightingDataAsset` trỏ tới asset thật (không phải `{fileID: 20201, guid: 0000000000000000f000000000000000}`) **và** có texture `Lightmap-*`. Có lightmap thì export lightmap dạng Image (§2.2), rồi hỏi người dùng nên nướng vào texture hay bake lại trong Cocos. |

**Vật liệu: property và keyword nào đang thật sự chạy**
- Chỉ đọc property có trong khối `Properties` của shader. `_Color` trên vật liệu URP/TCP2 thường là giá trị cũ còn sót; màu thật là `_BaseColor`/`_BaseMap`.
- **Keyword quyết định tính năng**:
  - đọc `m_ValidKeywords` (bản cũ: `m_ShaderKeywords`), không đọc toggle Float (`_UseRim`…);
  - `m_InvalidKeywords` là keyword shader không có, bỏ qua;
  - keyword con thiếu keyword cha thì không có tác dụng (ví dụ `TCP2_RIM_LIGHTING_LIGHTMASK` khi thiếu `TCP2_RIM_LIGHTING`);
  - màu emission chỉ có tác dụng khi có `_EMISSION`.
  - Chắc nhất là lấy GLSL đúng biến thể (§5.7): uniform `Xhlslcc_UnusedX<tên>` là property chết, đừng port.
- **Vật liệu lúc chạy có thể khác vật liệu gắn trên prefab.** Code hay đổi vật liệu theo màu/trạng thái bằng `Resources.Load`. Với IL2CPP:
  1. tìm chuỗi đường dẫn trong `global-metadata.dat` (§6.1 #10), ví dụ `Mat_Base/{0}`;
  2. tìm thư mục tương ứng trong `Resources/` **không phân biệt hoa thường** (AssetRipper xuất tên thư mục Resources ở dạng chữ thường): `find "$E/ExportedProject/Assets/Resources" -maxdepth 1 -iname 'mat_base'`;
  3. so màu/keyword của hai bộ vật liệu, dùng bộ trong `Resources` và xác nhận lại bằng video.
- **Bỏ qua `m_LocalEulerAnglesHint`**: đó chỉ là gợi ý của Inspector, có thể không khớp `m_LocalRotation`.

### 5.2 Thiết lập scene Cocos (bắt buộc cho mọi port)

- **HDR tắt**: base đã tắt sẵn (Scene → Skybox → bỏ tick **Use HDR**; Scene → Post Settings → Tone Mapping Type = LINEAR, mục này chỉ có tác dụng khi HDR bật). Scene khác, hoặc dự án tạo từ bản base cũ, thì kiểm tra `"_useHDR": false` trong `cc.SkyboxInfo` của file `.scene`.
  - Khi HDR bật (base cũ), ACES tone-map mọi effect xuất màu qua surface shader hoặc `legacy/output-standard`: trắng 255 hiện 229, xám 128 hiện 157.
  - Các effect bị ảnh hưởng: builtin-unlit, builtin-standard, skybox, toon, terrain, và effect `builtin-standard-outline` của base (cùng `Map`, `Xray` ở dự án tạo từ base cũ).
  - Sprite/UI, particle và builtin-camera-texture không bị ảnh hưởng. Đó là lý do UI khớp màu còn 3D thì không.
- **Hậu kỳ gốc đang bật thật** (§5.1): không được bỏ qua. Tái tạo từng effect (Tonemapping Neutral/ACES, ColorAdjustments, Bloom, Vignette…) bằng post-process của Cocos hoặc effect riêng, giữ module Post Process, rồi đo pixel. ACES của Cocos là đường cong xấp xỉ, khác Unity: đừng bật HDR + ACES của Cocos thay thế mà không đo.
- Khi HDR tắt, các giá trị **LDR** có hiệu lực. Base đặt chúng tương đương HDR cũ (đèn 2.6042 = 100000 lux, ambient trắng 2.0833 = 80000 lux, ground 0.2), không phải giá trị của game gốc: **phải ghi đè** theo §5.6.
- Ô `Illuminance` của DirectionalLight trong Inspector là kiểu số nguyên (bước 10), nên giá trị lẻ (1.69, 3.02) có thể bị làm tròn. Đặt bằng script hoặc sửa file `.scene`, rồi kiểm tra `_illuminanceLDR` trong `.scene`.
- **Chỉ một DirectionalLight bật.** Có nhiều đèn bật thì đèn gắn sau cùng thắng. Xoá hoặc tắt đèn của base khi đã thêm đèn quy đổi.
- Fog tắt, trừ khi game gốc có fog.
- **Kiểm bằng tool**: `python -B -P tools/unity-port/u2c.py cocos-scene assets/6.Scenes/<scene>.scene`.
  - In HDR, ambient LDR/HDR, đèn, bóng, fog, skybox, camera.
  - Cảnh báo theo §5.2/§5.3/§5.6: HDR bật, hai DirectionalLight cùng bật, WCam của base còn bật, camera xoá mất hình camera trước, bóng thiếu bước, fog Exp/Exp2 sai `fogStart`/`fogAtten`. Ghi chú khi còn giá trị LDR mặc định của base.
  - Thêm `--strict` thì exit 1 khi còn cảnh báo.

### 5.3 Camera

| Unity | Cocos |
|---|---|
| `orthographic: 1` / `0` | Projection ORTHO / PERSPECTIVE |
| `orthographic size` | `orthoHeight` (giống hệt; nhân 100 nếu world bọc scale 0.01) |
| `field of view` (dọc) | `fov`, Fov Axis = VERTICAL |
| `near/far clip plane` | `near/far` (perspective cần near > 0; camera base đang near 0) |
| `m_BackGroundColor` × 255 | Clear Color (chép thẳng, không đổi gamma) |
| `m_ClearFlags` 2 SolidColor, hoặc 1 Skybox mà `m_SkyboxMaterial` là `{fileID: 0}` | SOLID_COLOR (7) |
| `m_ClearFlags` 1 Skybox **có** skybox material (vd `fileID: 10304` = Default-Skybox procedural) | SKYBOX (14) + bật Skybox của scene với envmap tương đương, hoặc dựng nền (gradient/ảnh) đúng màu. Nền chiếm diện tích lớn nên phải đo pixel. |
| `m_ClearFlags` 3 Depth only | DEPTH_ONLY (6) |
| `m_ClearFlags` 4 Nothing | DONT_CLEAR (0) |
| `m_Depth` | `priority` theo **thứ tự** giữa các camera, không chép số (Cocos nhận 0–65535; Unity hay để −1). Camera 3D phải có priority **nhỏ hơn 2** (camera UI của base, clear DEPTH_ONLY), nếu không nó vẽ sau và xoá mất UI. |

### 5.4 Toạ độ và góc xoay

Unity là hệ tay trái, Cocos là hệ tay phải, nên phải **lật một trục**. Chọn **một** quy ước cho cả dự án, ghi vào `PORT_NOTES.md`, áp dụng giống nhau cho node, camera, đèn và mesh.
- Bộ tool (`world`, `mesh-glb`, `rig-glb`, `anim`, `apk-export`) **chỉ hỗ trợ lật X**; `--mirror z` báo "chưa hỗ trợ". Dùng tool thì chọn lật X.
- `u2c.py world <scene|prefab> "<GameObject>"` in sẵn giá trị Cocos theo quy ước lật X. Camera/Light có kèm node con xoay (0, 180, 0).

| Quy ước | Vị trí | Quaternion `m_LocalRotation` (x,y,z,w) | Lưu ý |
|---|---|---|---|
| **Lật Z** | (x, y, −z) | (−x, −y, z, w) | Camera và đèn không cần xoay thêm. Node **trực tiếp chứa mesh FBX** (Unity lật X khi import FBX, Cocos thì không): dùng (−z, w, −x, y), tức quay thêm 180° quanh Y. |
| **Lật X** | (−x, y, z) | (x, −y, −z, w) | Camera và đèn phải xoay thêm 180° quanh Y (đặt component lên node con xoay `(0,180,0)`). `mesh-glb`/`rig-glb` dùng quy ước này: lật X, đảo winding, `v → 1 − v`. |

- **Không chép thẳng góc Euler.** Unity `Quaternion.Euler(x,y,z)` = qY·qX·qZ: quay quanh Z, rồi X, rồi Y theo trục thế giới. Cocos `Quat.fromEuler(x,y,z)` = qY·qZ·qX: quay quanh X, rồi Z, rồi Y (tài liệu Cocos gọi là thứ tự YZX). Hai cách cho kết quả khác nhau khi cả X và Z khác 0. Luôn quy đổi qua quaternion.
- **Lối tắt Euler**, chỉ đúng khi X hoặc Z của Unity bằng 0: lật Z → (−x, −y, z); lật X → (x, −y, −z).
- **Animation**: `u2c.py anim` áp cùng quy ước lật X cho position/rotation của clip.
  - Euler chỉ giữ dạng góc khi lối tắt trên đúng (X hoặc Z luôn bằng 0); còn lại bake qua quaternion.
  - Node UI (RectTransform) không lật. Clip UI của bản export AssetRipper thì thêm `--ui` (export không ghi node nào là UI).
- **Port code** (a', b', v', t', p' là vector đã quy đổi; `lookAt` của Cocos quay −Z về phía mục tiêu):

| Unity | Lật X | Lật Z |
|---|---|---|
| Vector3 vị trí/hướng (x,y,z) | (−x, y, z) | (x, y, −z) |
| `transform.forward` | `-node.forward` | `node.forward` |
| `transform.right` | `-node.right` | `node.right` |
| `transform.up` | `node.up` | `node.up` |
| `Vector3.Cross(a, b)` | `−Vec3.cross(a', b')` | `−Vec3.cross(a', b')` |
| Quay θ quanh trục v (`Rotate`, `AngleAxis`) | quay **−θ** quanh v' | quay **−θ** quanh v' |
| `transform.LookAt(t)` | `node.lookAt(2·p' − t')` | `node.lookAt(t')` |

### 5.5 Unlit và 2D (sprite, UI, Unlit/Texture, Unlit/Color)

- Màu Unity (`m_Color`, `_Color`, Image color) là số 0–1 ở dạng hiển thị: **nhân 255, chép thẳng**.
- `Color32` lưu dạng số nguyên: r | g<<8 | b<<16 | a<<24. List số nguyên lưu dạng hex little-endian.
- Unlit/Texture → `builtin-unlit` + `USE_TEXTURE`, `mainColor` trắng. Unlit/Color → `mainColor = _Color × 255`. URP Unlit dùng `_BaseColor`/`_BaseMap`.
- Khi HDR đã tắt và fog tắt, builtin-unlit cho ra đúng `mainColor × texture`.
- **Chế độ vẽ và UV** (áp cho cả unlit lẫn PBR):
  - Transparent: URP `_Surface: 1`, hoặc `_SrcBlend 5` + `_DstBlend 10`. Dùng technique `transparent`. `_DstBlend 1` (cộng) → `add`. Tin số blend, không tin tên vật liệu (`Glow ADD.mat` có thể là alpha blend).
  - Cutout (`_ALPHATEST_ON`, `_Cutoff`): bật `USE_ALPHA_TEST`, `alphaThreshold = _Cutoff`.
  - `m_TexEnvs` của `_MainTex`/`_BaseMap`: `m_Scale` → `tilingOffset.xy`, `m_Offset` → `tilingOffset.zw`. Offset V khác 0 thì kiểm tra bằng texture không đối xứng (quy ước lật V).
- **Lệch không sửa được bằng cách chép số** (project Unity **Linear**):
  - **Overlay đen** alpha `a`: dùng Cocos alpha ≈ `1 − (1 − a)^(1/2.2)` (a = 0.5 → 0.27), rồi đo lại. Lý do: Unity trộn màu trong linear, Cocos trộn trên giá trị đã mã hoá.
  - **Tint khác trắng nhân texture**: lệch tới ~7/255 ở vùng tối. Cần ≤ 2/255 thì nướng tint vào texture.
- Alpha của Cocos nhân dồn xuống node con, Unity thì không. Sprite bán trong suốt có con thì tách phần nền ra node con riêng.

### 5.6 Có ánh sáng (Standard / URP Lit / Lambert)

Áp cho `builtin-standard`, metallic 0, bỏ qua specular.

- **Màu đèn**: **bình phương từng kênh** rồi chuẩn hoá kênh lớn nhất về 255, độ sáng đưa vào `illuminance`.
  - Ví dụ `m_Color` (1, 0.957, 0.839) → (255, 234, 180).
  - Chép thẳng thì màu ấm/lạnh bị nhạt đi.
  - Có `m_UseColorTemperature: 1`: đổi nhiệt độ màu ra RGB, nhân vào `m_Color` rồi mới bình phương, và tắt `Use Color Temperature` của Cocos.
- **Cường độ**: `builtin-standard` **chia ánh sáng trực tiếp cho π** (ambient thì không). Điểm xuất phát, với đèn trắng:
  - URP Lit / Standard, project Linear: `illuminance ≈ π × 0.96 × I` (≈ 3.0 với I = 1);
  - Standard, project Gamma: `≈ π × (0.78 × I)²`;
  - Legacy Diffuse / Lambert, project Gamma: `≈ π × I²`;
  - effect tự viết không chia π: `≈ I`.
  - Để nguyên 1.69 với đèn I = 1 thì mặt trắng chỉ ra khoảng 187/255 thay vì ~250/255.
  - Project Built-in, Linear, `m_LightsUseLinearIntensity: 0`: Unity nhân cường độ trong gamma, nên đèn mạnh hơn con số.
  - Đèn `m_Lightmapping: 2` (Baked) không chiếu sáng gì lúc chạy nếu không có lightmap: đừng port thành đèn realtime.
- **Ambient**: đặt `skyIllum` (LDR) = 1. Màu ambient cũng **bình phương**, với hệ số k: Lambert/Legacy Diffuse 1; URP Lit / Standard (Linear) 0.96; Standard (Gamma) 0.61.
  - Flat (3): `skyColor = groundAlbedo = k × m_AmbientSkyColor²` (từng kênh, rồi × 255).
  - Trilight (1): sky = k × Sky², ground = k × Ground². Cocos không có equator: mặt đứng nhận trung bình sky/ground, nên dời cả hai để trung bình bằng k × Equator², rồi đo mặt đứng.
  - Skybox (0): đo trên ảnh gốc rồi fit như dưới. `m_BakedAmbientProbeInLinear` trong `LightingData.asset` chỉ để tham khảo (có thể đã cũ).
  - `m_AmbientIntensity` nhiều khả năng chỉ được Unity dùng ở chế độ Skybox. Với Flat/Trilight đừng nhân vào trước khi đo xác nhận.
  - Chép thẳng (không bình phương) làm vùng chỉ có ambient sáng hơn hẳn. Ví dụ ambient 0.4: Unity ~100/255, Cocos chép thẳng 161, bình phương 102.
- **Fit chính xác** (từng kênh màu; D = pixel Unity / albedo, thang 0–1; đo trên mặt phẳng):
  - D_up: mặt quay lên **không nhận đèn trực tiếp** (trong bóng khi `m_Strength` = 1, hoặc tắt đèn trong Unity rồi đo). `skyColor = D_up²`.
  - D_down: mặt quay xuống. `groundAlbedo = D_down²`.
  - D_L: mặt vuông góc với hướng đèn, có ambient của chính nó `D_L0² = mix(D_up², D_down², 0.5 − 0.5·n.y)`. Khi đó `lightColor × illuminance / π = D_L² − D_L0²`.
  - Suy ra `illuminance = π × max_kênh(D_L² − D_L0²)` và `lightColor = (D_L² − D_L0²) / max_kênh × 255`.
  - Đèn chiếu từ trên thì mặt sàn được chiếu sáng **không** dùng làm D_up được.
  - Các công thức của mục này có sẵn trong `unity2cocos/core/color.py` (`light_color`, `illuminance_start`, `flat_ambient`, `trilight_ambient`, `fit_from_measure`). Script tự viết thì gọi các hàm này thay vì gõ lại công thức.
- **Project Unity Gamma**: sau khi fit, mặt quay lên/xuống và mặt hướng đèn khớp, nhưng mặt nghiêng giữa hai điểm vẫn lệch tới 12–34/255. Lý do: Unity sáng tuyến tính theo NdotL, còn Cocos ra `sqrt(D0² + (D1² − D0²)·NdotL)`. Cần ≤ 4/255 thì viết effect tính ánh sáng trong gamma (cần đã tắt HDR).
- **Vật liệu PBR** (`builtin-standard`):
  - `mainColor = _BaseColor/_Color × 255` (chép thẳng);
  - `metallic = _Metallic`;
  - `roughness = 1 − _Smoothness` (Standard: `_Glossiness`).
  - **Luôn ghi rõ `metallic` và `roughness` trong mọi `.mtl`**: vật liệu tạo trong editor Cocos lưu sẵn metallic 0.6 / roughness 0.8 (Unity mặc định 0 / 0.5). Port trước để nguyên nên vật bị xỉn.
  - `emissive = _EmissionColor` **chỉ khi** có keyword `_EMISSION`. Giá trị > 1 (HDR) đưa phần vượt vào `emissiveScale`.
  - Texture:
    - `_BaseMap`/`_MainTex` → `mainTexture` (`USE_ALBEDO_MAP`);
    - `_BumpMap` → `normalMap` (`USE_NORMAL_MAP`), `_BumpScale` → `normalStrength`;
    - `_OcclusionMap` → `occlusionMap` (`USE_OCCLUSION_MAP`). Unity đọc kênh G, Cocos đọc kênh R: map xám dùng thẳng, map màu thì tách kênh. `occlusion` = `_OcclusionStrength`; không có map thì vô tác dụng.
  - `_MetallicGlossMap` (R = metallic, A = smoothness) **không dùng thẳng được**. `pbrMap` của Cocos là R occlusion, G roughness, B metallic, A specular. Tạo lại texture: G = 1 − A × `_GlossMapScale` (URP: × `_Smoothness`), B = R. Sau đó đặt `roughness = metallic = 1`.
  - **Vật metallic cao**: Unity lấy phản xạ từ skybox (kể cả Default-Skybox). Base Cocos để Environment Lighting = HEMISPHERE_DIFFUSE, không có phản xạ, nên vật `metallic` ≈ 1 gần như đen. Gán envmap và chọn AUTOGEN_HEMISPHERE_DIFFUSE_WITH_REFLECTION hoặc DIFFUSEMAP_WITH_REFLECTION, rồi đo.
- **Bóng đổ**:
  - **Bản gốc có bóng khi**: đèn `m_Shadows.m_Type` 1/2, **và** URP asset của đúng mức quality có `m_MainLightShadowsSupported: 1`, **và** camera `m_RenderShadows: 1`. Soft chỉ khi URP asset có `m_SoftShadowsSupported: 1`, không thì là hard. Playable Luna thường phát hành với `enableRealtimeShadows: false`: so với bản quảng cáo gốc, không so với Unity editor.
  - **Phía Cocos**, đủ các bước sau mới thấy bóng:
    - Scene → Shadows: Enabled, Type = ShadowMap, Shadow Map Size theo URP `m_MainLightShadowmapResolution` (Built-in: QualitySettings `shadowResolution`). Base đang để 512.
    - DirectionalLight: Shadow Enabled; hard → PCF HARD, soft → SOFT; `m_Strength` → Shadow Saturation; Shadow Distance lấy từ URP `m_ShadowDistance` (Built-in: QualitySettings `shadowDistance`).
    - Đèn của base đang bật **Fixed Area** (near 0, far 20, ortho 7). Ở chế độ này Shadow Distance bị bỏ qua và bị ẩn. Tắt Fixed Area nếu dùng lại đèn này.
    - **MeshRenderer**: Cocos mặc định Shadow Casting = OFF (Unity mặc định On). Đặt theo `m_CastShadows` của renderer Unity; Receive theo `m_ReceiveShadows` và keyword `_RECEIVE_SHADOWS_OFF`.
    - `builtin-unlit` không nhận shadow map (chỉ có planar shadow). Sàn unlit muốn có bóng thì dùng Shadows type Planar hoặc effect có nhận bóng.
  - **Game gốc có bóng thì bản port phải có bóng.**
- **Fog**: `m_FogMode` 1/2/3 → Linear/Exp/Exp2. Exp/Exp2 đặt `fogStart 0`, **`fogAtten 4`**, density = `m_FogDensity`. Màu fog × 255.

### 5.7 Shader custom (toon, TCP2, shader riêng của game)

- `builtin-standard` (PBR) **không giả được** shader stylized; thử PBR rồi chỉnh đèn chỉ tốn thời gian.
- **Lấy code shader thật**, theo thứ tự ưu tiên:
  1. **Project Unity**: đọc thẳng file `.shader` / `.shadergraph` / `.tcp2shader`. Shader Graph là JSON; đọc tên property (`m_DefaultReferenceName`) và các node.
  2. **APK**: lấy GLSL đúng biến thể bằng `u2c.py glsl <apk> "<tên shader>" <out> --material <tên material> [KEYWORD toàn cục ...]` (§11). Bản export Dummy chỉ có `frag` trả màu trắng nên không dùng được.
     - Tên shader: dòng `Shader "…"` của file `Shader/*.shader` mà `.mat` trỏ tới, hoặc tra bằng `glsl <apk> --list [lọc]`.
     - `--state` in Blend/ZWrite/ZTest/Cull từng pass.
     - Keyword: `m_ValidKeywords` của `.mat` cộng keyword toàn cục pipeline bật lúc chạy:
       - URP: `_MAIN_LIGHT_SHADOWS` (đèn chính có bóng), `_FORWARD_PLUS` (renderer `m_RenderingMode: 2`), `_LIGHT_LAYERS`…;
       - Built-in: `DIRECTIONAL`, `SHADOWS_SCREEN`, `LIGHTPROBE_SH`.
     - Lệnh ghi bộ keyword đã chọn ở dòng đầu mỗi file pass. `missing` khác rỗng thì sửa danh sách rồi chạy lại. Keyword không biến thể nào của pass dùng được liệt kê riêng (`không có trong pass`), bỏ qua được.
     - Shader Built-in có code GLES khác nhau theo graphics tier: mặc định lấy tier cao nhất, `--tier` để chọn tier khác.
     - Uniform tên `Xhlslcc_UnusedX<tên>` là property **không dùng** trong biến thể đó.
  3. Shader không có GLES3 (chỉ Vulkan): AssetRipper Premium, Shader Export Format = **Decompile**, export ra thư mục khác (experimental, chỉ để tham khảo).
  4. Không lấy được: dựng lại từ `Properties` + keyword + ảnh chụp gốc, ghi vào mục "Giả định" của `PORT_NOTES.md`.
- Port sang `.effect`:
  - giữ đủ ramp, outline (pass `Cull Front`), emissive, rim; giá trị mặc định lấy từ `.mat`;
  - **không dùng ACES**;
  - có instancing thì `#include <legacy/decode-base>`.
- **Kiểm tra cách xuất màu bằng đo pixel**: có game gốc hiển thị giá trị linear không mã hoá sRGB, khi đó effect phải xuất thẳng (không `LinearToSRGB`) mới khớp. Đừng tin công thức sách; hãy đo.

### 5.8 Đo pixel để xác nhận

1. **Lấy ảnh gốc**:
   - project playable Luna: **bản quảng cáo gốc** `LunaTemp/stage4/develop` (§4.1);
   - project Unity khác: Game view ở độ phân giải cố định (vd 1080×1920);
   - APK: ảnh chụp điện thoại/giả lập.
2. **Chụp Cocos** bằng **Preview trên trình duyệt** cùng tỉ lệ màn hình. Không dùng Scene view của editor (nó dùng pipeline khác).
3. **Đo cùng 6–10 điểm**: nền (clear color), một sprite/UI, mặt sàn quay lên, mặt hướng đèn, mặt khuất, bóng trên sàn, vật chính của gameplay, vật kim loại (nếu có).
4. **Ngưỡng đạt**: lệch ≤ 2/255 với unlit/UI/nền, ≤ 4/255 với vật có ánh sáng. Ghi bảng đo vào `PORT_NOTES.md`.
5. **Đo lại 2–3 điểm trên file HTML đã build**: builder nén ảnh WebP lossy (mặc định Quality 80, docs/03 §2), nên màu texture có thể lệch thêm. Lệch quá ngưỡng thì tăng Quality hoặc chọn lossless.

---

## 6. Logic: không được sót

### 6.1 Thu đủ bằng chứng trước khi viết code

| # | Bằng chứng | Ở đâu | Lấy ra gì |
|---|---|---|---|
| 1 | Class/field/method/enum/const, giá trị mặc định của tham số | `Scripts/**/*.cs` | Kiến trúc, state machine, hằng số, tên hook |
| 2 | Mọi component trên object gameplay, **kèm mọi field đã serialize và override** | scene, prefab, prefab được spawn (`u2c.py components <file> [Class ...]`, §11) | Thời gian, ngưỡng, số lượng, vị trí, tham chiếu |
| 3 | ScriptableObject | `MonoBehaviour/*.asset`, `Resources/**` | Level data, config độ khó, bảng màu |
| 4 | Text/level data | `TextAsset/*` | Level JSON, localization |
| 5 | Animation | `AnimationClip/*.anim`, `AnimatorController/*.controller` | Curve thời gian; state, parameter, transition; `m_Events` → hàm được gọi theo frame. Chuyển bằng `u2c.py anim` / `animgraph` (§7); đọc mọi mục `bỏ:` trong tổng kết của lệnh |
| 6 | Tween DOTween Pro (`DOTweenAnimation`) | `u2c.py components <scene/prefab> DOTweenAnimation` | `animationType`, `easeType`, `duration`, `delay`, `loops`, `loopType`, `endValue*`, kèm đường dẫn object |
| 7 | Âm thanh | `AudioClip/*`, field AudioClip trên component | Sự kiện nào phát âm nào; BGM; volume, pitch |
| 8 | Physics/layer | `ProjectSettings/TagManager.asset`, `DynamicsManager.asset` | Layer, tag, sorting layer, gravity, collision matrix |
| 9 | Object tắt / scale 0 | scene, prefab | Trạng thái do code bật lúc chạy, đều là logic. Ngoại lệ: gốc Canvas Screen Space có `m_LocalScale: {0,0,0}` là bình thường. |
| 10 | Chuỗi trong code | `global-metadata.dat`, **chỉ có trong APK** (bản export không có). Git Bash không có `strings`, các chuỗi nằm liền nhau, nên grep theo ngữ cảnh: `unzip -p "<apk>" assets/bin/Data/Managed/Metadata/global-metadata.dat \| grep -aoE '[[:print:]]{0,40}<từ khoá>[[:print:]]{0,40}'` | Key, tên param animator, đường dẫn `Resources.Load` |
| 11 | UnityEvent (`m_PersistentCalls.m_Calls[]`: `m_Target`, `m_MethodName`, `m_Arguments`), Button `m_OnClick` | scene, prefab | Logic gắn trong inspector, không có trong code (có scene tới 25 lời gọi) |
| 12 | Nhánh `#if !UNITY_EDITOR` / `#if UNITY_EDITOR` | `.cs` | Quảng cáo chạy nhánh **không phải editor** |
| 13 | `executionOrder` trong `.cs.meta`; `StartCoroutine` / `Invoke` / `InvokeRepeating` / `Time.timeScale` | `.cs`, `.cs.meta` | Thứ tự chạy, timing |
| 14 | Callback input dễ sót: `OnMouseDown/Up/Drag`, `IPointer*Handler`, `Physics.Raycast`, `CompareTag`, `LayerMask` | `.cs` | Đích chạm, lọc layer/tag |
| 15 | Nhánh theo màn hình: `Screen.width/height`, CanvasScaler `m_ReferenceResolution` / `m_MatchWidthOrHeight` | `.cs`, scene | Layout dọc/ngang khác nhau |
| 16 | `AnimationCurve` (`m_Curve` có slope), `Random.Range`, `PlayerPrefs` (có thể chặn tutorial), `m_SortingLayerID` / `m_SortingOrder` | `.cs`, YAML | Đường cong timing, thứ tự vẽ (có thể cần thêm camera) |
| 17 | **Video gameplay game gốc** (bật tiếng) | quay màn hình | Tutorial 30 giây đầu, 1 lần thắng + 1 lần thua, mọi thao tác/booster, chuyển cảnh, endcard, timing (tách frame bằng ffmpeg). **Bắt buộc** khi là IL2CPP. |
| 18 | Creative/storyboard của playable (nếu có) | người dùng gửi | Phạm vi cần port |

### 6.2 Bảng ánh xạ Unity → Cocos

Mỗi class gameplay, **từng method** (`Start`, `Update`, `OnMouseDown`, coroutine, callback…), mỗi UnityEvent và animation event phải có một dòng trong `PORT_NOTES.md`:

| Unity | Cocos | Trạng thái |
|---|---|---|
| `Class.Method()` | `file.ts method()` | ĐÃ PORT / ĐỔI (lý do) / **BỎ (lý do, người dùng đồng ý ngày …)** |

### 6.3 Quy tắc port

- **Chép nguyên số**: thời gian, delay, ngưỡng, ease. Không "tinh chỉnh lại cho hợp". Chuyển đổi:
  - `WaitForSeconds` → `scheduleOnce`;
  - `WaitFrames(n)` ≈ n/60 s;
  - `AnimationCurve` → lấy mẫu (Hermite theo slope) vào `onUpdate` của tween.
- **Giá trị 0 có nghĩa**: đừng viết `if (x > 0) dùng x` cho config như delay/intro (một port từng bị kẹt 2 giây chờ vì lỗi này).
- **DOTween → tween Cocos**:
  - **Ease mặc định của DOTween là OutQuad** (`DOTweenSettings.asset` → `defaultEaseType: 6`), còn tween Cocos mặc định là linear. Lệnh DOTween **không có** `SetEase` thì bên Cocos phải ghi `{ easing: 'quadOut' }`.
  - `Ease.InX/OutX/InOutX` → `'xIn'/'xOut'/'xInOut'` (x = quad, cubic, quart, quint, sine, expo, circ, back, elastic, bounce); `Linear` → `'linear'`. `Flash` phải tự viết.
  - Ease lưu trong YAML là số (`easeType`): 1 Linear, 2–4 Sine, 5–7 Quad, 8–10 Cubic, 11–13 Quart, 14–16 Quint, 17–19 Expo, 20–22 Circ, 23–25 Elastic, 26–28 Back, 29–31 Bounce (mỗi nhóm theo thứ tự In, Out, InOut). 37 = AnimationCurve riêng.
  - **Đừng dùng `cEasing` của base để giả DOTween** với tham số mặc định:
    - `backOut` vượt 2 (DOTween 1.70158);
    - `bounce*` xong ở nửa thời gian;
    - `elastic` chu kỳ khác.
    - Dùng chuỗi easing của Cocos, hoặc truyền tham số rõ ràng.
  - Sequence: `Append` → `.then()`; `Join` → song song với bước trước; `Insert(t)` → delay + song song; `AppendInterval` → `.delay()`; `OnComplete` → `.call()`.
  - `DOMove` là toạ độ world (`worldPosition`), `DOLocalMove` là `position`. `SetLoops(-1, Yoyo)` → lặp đi-về. `SetSpeedBased` → thời gian = quãng đường / tốc độ. `SetUpdate(true)` → bỏ qua `timeScale`.
  - `DOPunch*` / `DOShake*` (mặc định vibrato 10) và `DOPath` phải tự viết. `DOJump` → `Ulis.lerpParabola`.
- **Đích chạm**:
  - `OnMouseDown` / collider nghĩa là phải chạm trúng object đó (dùng `pc.bindingHit`). Đừng thay bằng chạm ở đâu cũng được.
  - Thả tay giữa chừng mà game gốc cho object quay về chỗ cũ thì phải port.
- **Nhiều thứ cùng lúc**: group/modifier trong Unity thường nghĩa là nhiều object cùng hiện, cùng chọn được (ví dụ 4 dụng cụ trên màn, chọn sai có phản hồi). Đừng rút thành từng cái một.
- **Âm thanh và haptic**:
  - grep mọi `AudioClip`/`PlayOneShot`/`Haptic` và map đủ, kể cả âm vào/ra, âm sai, âm xong bước;
  - chép cả **volume** (`AudioSource.m_Volume`, tham số của `PlayOneShot`, volume trên component của game) và **pitch** (kể cả pitch ngẫu nhiên, ví dụ 0.8–1.2);
  - xem cấu hình phát hành: có quảng cáo **tắt nhạc nền** (`isMusicMute: 1` trong playground.json), khi đó bản port không được tự bật BGM.
- **Hiệu ứng phụ**: VFX, rung, biến dạng, emoji phản hồi… đều là một phần trải nghiệm.
- **Camera fit / aspect scaler** của game gốc là logic, phải port.
- **Physics**: gravity Unity mặc định −9.81 (`DynamicsManager.asset`), base Cocos đang −20. Chép giá trị gốc nếu gameplay dùng vật lý.
- **Spine**: kiểm tra phiên bản dữ liệu (`"spine": "4.x"` trong JSON). Base để Spine 3.8. Dữ liệu 4.2 thì chọn tuỳ chọn spine-4.2 trong Feature Cropping; 4.0/4.1 thì export lại.
- **Luna API** (project playable Unity):
  - `Luna.Unity.LifeCycle.GameEnded()` → `gc.gameEnd()`;
  - `Luna.Unity.Playable.InstallFullGame()` → `ui.openStore()`;
  - `[LunaPlaygroundField]` → field cấu hình (JSON).
- **Endcard và CTA**: base mặc định chạm bất kỳ đâu sau endcard là mở store. Nếu game gốc chỉ có một nút CTA thì quyết định rõ và ghi vào `PORT_NOTES.md`.

### 6.4 Những chỗ các port trước từng sót (kiểm tra lại mỗi lần)

- Phase tương tác bị thay bằng animation tự chạy (ví dụ vuốt trải thảm → tween rơi xuống).
- Chuỗi nhiệm vụ dài bị rút gọn (14 bước → 4 bước). Mất cả cơ chế cộng màu nguyên liệu và kết thúc theo điểm.
- Chạm liên tục có thanh máu/tiến độ → một lần chạm tự động.
- Chọn công cụ (nhiều công cụ cùng lúc, chọn sai có phản hồi) → từng công cụ một.
- Object quay về chỗ cũ khi thả tay; âm vào/ra/khô; rung; pitch ngẫu nhiên.
- Ngưỡng hoàn thành bị "chỉnh lại" thay vì chép.
- Cấu hình riêng từng scene creative (màu khay, chữ endcard, ảnh nền, BGM, âm thua) bị lấy chung từ một scene.
- Font bị đổi; thêm viền/đậm mà gốc không có; mất drop shadow của gốc.
- Bóng đổ, outline toon, emissive bị mất; đèn ấm thành trắng; hướng đèn bị lật trái phải; FOV và màu nền sai; vật liệu PBR để mặc định.

---

## 7. Asset

| Loại | Từ nguồn | Đưa vào Cocos |
|---|---|---|
| Texture | `Texture2D/*.png` (+ `.meta` TextureImporter: wrap, filter, mipmap, border; `spritePixelsToUnits` thường 100) | Chép thẳng; chỉnh wrap/filter/mipmap giống gốc |
| Sprite | `Sprite/*.asset` (`m_Rect` gốc toạ độ **dưới-trái**, `m_Pivot`, `m_Border`) + texture | `u2c.py sprites <Sprite/*.asset \| texture \| thư mục> --out <dự án>/assets/3.Sprites/... [--names ...]`: cắt theo `m_Rect`; sprite trong atlas cắt theo `textureRect` (có xoay, trim, `downscaleMultiplier`); ghi border 9-slice và pivot vào `.meta`. |
| Mesh | Export: `Mesh/*.asset` (YAML, không có FBX). Project Unity: `.fbx` gốc. APK: mesh trong bundle. | YAML → `.glb` **theo cùng quy ước lật trục** của §5.4:<br>- đổi dấu trục đó cho vị trí, normal và tangent;<br>- **đảo thứ tự 3 đỉnh mỗi tam giác** (không thì mặt bị cull);<br>- đổi `v → 1 − v` (glTF đặt gốc UV ở trên-trái).<br>**Lệnh**: `u2c.py mesh-glb <Mesh/*.asset> --out <x.glb>` làm đủ các bước trên với lật X (đọc cả `m_CompressedMesh`; mỗi submesh một primitive đúng thứ tự material; `--tangents` khi shader dùng normal map). Model có xương: `u2c.py rig-glb <prefab\|scene> "<GameObject gốc>" --out <x.glb>`, clip chuyển bằng `anim`. Từ APK: `u2c.py apk-export <apk> <out> --root <GameObject>`.<br>Kiểm tra bằng một mesh không đối xứng có texture. Project Unity có FBX gốc thì dùng thẳng FBX. |
| Âm thanh | `AudioClip/*.ogg` / `.wav` | **Đổi sang `.mp3`** (`ffmpeg -i a.ogg -b:a 128k a.mp3`) rồi đưa vào `assets/4.Sounds/Use/`. Từ APK: `u2c.py apk-audio <apk> <out> --format mp3`. |
| Animation | `AnimationClip/*.anim`, `AnimatorController/*.controller` | `u2c.py anim <thư mục AnimationClip> --out <dự án>/assets/1.Animations/Gameplay`, rồi `u2c.py animgraph <file.controller> --out <cùng thư mục>`. uuid ổn định nên graph nối clip ngay; event giữ tên hàm. Gắn `cc.Animation` (clip) hoặc `cc.animation.AnimationController` (graph); `Animator.SetX` → `controller.setValue`. Thuộc tính material, blendShape, humanoid thì làm tay theo tổng kết của lệnh. Hoặc dựng lại bằng tween. |
| Spine | `TextAsset/X.json` (hoặc `.skel.bytes`) + `X.atlas.txt` (đổi đuôi `.atlas`/`.skel`) + PNG | Bật module Spine đúng phiên bản (§6.3) |
| Font | `Font/*.ttf/otf` | Dùng **đúng font gốc**. TMP SDF không import được, dùng file ttf. |
| Particle | khối ParticleSystem trong YAML | Dựng lại bằng ParticleSystem Cocos theo thông số. `u2c.py particle-info <scene\|prefab>` in tóm tắt từng hệ (chưa chuyển đổi tự động). |
| Level/config | ScriptableObject YAML, TextAsset | Chuyển sang JSON bằng script, không gõ tay. Enum lưu dạng số: map theo khai báo enum trong C#. |

Asset dùng lúc chạy phải được scene tham chiếu: base không có `resources` (xem [docs/00 §4.2](00-new-project.md)).

---

## 8. `PORT_NOTES.md` cho mỗi dự án

Tạo ở gốc project game:

```markdown
# Port notes: <tên game>
## Nguồn
- Đường dẫn đã nhận: …   Loại: APK / export AssetRipper / project Unity
- APK gốc: …   Log AssetRipper: …   Video gốc: …
- Unity …   Backend IL2CPP/Mono   Color space Gamma/Linear   Pipeline Built-in/URP (asset …, mức quality …)   HDR/hậu kỳ: …
- Scene / creative gốc: …   Quy ước trục: lật Z / lật X
## Màu sắc & ánh sáng
| Thành phần | Unity | Cocos | Đo lệch |
## Ánh xạ logic
| Unity | Cocos | Trạng thái |
## Khác game gốc (có chủ ý, đã được đồng ý)
## Giả định chưa có bằng chứng
## Câu hỏi còn mở
```

---

## 9. Làm việc với Cocos Editor đang mở

- **Trước khi focus editor**, kiểm tra file đã sinh (chạy từ gốc dự án):
  - `python -B -P tools/unity-port/u2c.py validate assets`: `__id__`, cây node, uuid + sub-asset + loại importer, `__type__` script. Asset nội bộ Creator tự tìm (`temp/tsconfig.cocos.json`, biến `COCOS_CREATOR`, Cocos Dashboard), hoặc truyền `--creator <thư mục cài>`.
  - `python -B -P tools/unity-port/u2c.py check-scripts .`: mỗi file một Component, tên `@ccclass` trùng, vòng import. Vòng chỉ dùng trong method là cảnh báo; dùng lúc nạp module (`extends`, `@property`) là lỗi.
  - `python -B -P tools/unity-port/u2c.py check-ts .`: type-check bằng tsc với `temp/declarations`. Chưa có thư mục này thì mở project trong Creator một lần.
  - Sửa nhanh một giá trị trong scene/prefab đang đóng: `u2c.py scene-set` (README của tool).
- **Extension `unity-port`** (tuỳ chọn): chép hoặc symlink `tools/unity-port/extension` thành `<dự án>/extensions/unity-port`, rồi bật trong Extension Manager. Menu **Unity Port** chạy các lệnh kiểm tra trên scene đang mở và in ra Console. Chạy lệnh convert/apk trong terminal xong thì bấm **Unity Port → Làm mới asset-db**, không cần focus lại editor hay Reimport.
- Editor chỉ nhận file sửa từ bên ngoài khi **cửa sổ editor được focus lại**. Đừng tự chiếm focus; nhờ người dùng bấm vào editor, hoặc chuột phải asset → **Reimport Asset**.
- Kiểm tra đã import chưa: `.meta` có `"imported": true`. Lỗi biên dịch effect nằm trong `temp/logs/project.log`.
- Scene sửa trên đĩa:
  - scene đang mở chưa có thay đổi trong editor: editor tự nạp lại;
  - đang có thay đổi chưa lưu: người dùng phải mở lại scene mà không lưu.
- Preview: `http://localhost:7456/` chạy scene trong bộ nhớ editor; thêm `?scene=<uuid>` để chạy file scene đã lưu.

---

## 10. Checklist port

- [ ] Đã nhận dạng nguồn (§1) và ghi vào `PORT_NOTES.md`: loại, Unity version, backend, color space, pipeline + mức quality, HDR/hậu kỳ
- [ ] Đã có APK gốc và video gameplay (hoặc đã hỏi người dùng)
- [ ] APK: log AssetRipper có `Android game structure`, backend **không** phải `Unknown`; đã xử lý split/OBB/asset pack; số scene khớp; đã liệt kê StreamingAssets; log đã chép cạnh export
- [ ] Đúng scene/creative gốc; đã đọc override (cả dạng có nháy); đã so các scene creative với nhau
- [ ] Scene Cocos: HDR tắt (hoặc đã tái tạo hậu kỳ gốc), giá trị LDR đã ghi đè, chỉ một DirectionalLight, camera quy đổi đúng (§5.3), priority camera 3D < 2
- [ ] Một quy ước trục cho node/camera/đèn/mesh (§5.4); đã dùng transform world khi đặt ra gốc
- [ ] Màu đèn và ambient đã **bình phương**; illuminance theo §5.6, đã fit/đo
- [ ] Vật liệu: dùng property/keyword đang sống; PBR ghi rõ metallic/roughness; vật liệu lúc chạy (Resources) đã đối chiếu; shader stylized đã port từ code thật
- [ ] Có bóng đổ nếu gốc có (đủ các bước §5.6, kể cả Cast Shadows trên renderer); fog nếu gốc có; envmap cho vật kim loại
- [ ] Đo pixel đạt ngưỡng (§5.8) trên Preview và trên HTML đã build, có bảng đo
- [ ] Bảng ánh xạ logic đủ mọi method, UnityEvent, animation event; mọi chỗ **BỎ/ĐỔI** đã được người dùng đồng ý
- [ ] Số liệu chép nguyên từ YAML/playground; ease (OutQuad mặc định), duration khớp; đích chạm khớp; âm thanh/volume/pitch/haptic đủ
- [ ] Đã đối chiếu video gốc từ đầu tới endcard
- [ ] Font gốc, âm `.mp3`, texture/sprite/mesh đúng
- [ ] Clip/graph chuyển bằng `anim`/`animgraph`: mọi mục `bỏ:` trong tổng kết đã xử lý hoặc đã ghi vào `PORT_NOTES.md` kèm lý do
- [ ] `validate assets`, `check-scripts .`, `check-ts .` exit 0; `cocos-scene` không còn cảnh báo, hoặc cảnh báo giữ lại đã ghi lý do vào `PORT_NOTES.md`
- [ ] Làm tiếp checklist của [docs/00 §8](00-new-project.md)

---

## 11. Phụ lục: bộ tool `tools/unity-port`

Bộ tool nằm trong base, nên có sẵn trong mọi dự án copy từ base. Chạy từ gốc dự án:

```bash
python -B -P tools/unity-port/u2c.py --help           # bảng lệnh
python -B -P tools/unity-port/u2c.py <lệnh> --help    # tham số của một lệnh
```

- **Cài đặt**: lõi chỉ dùng thư viện chuẩn Python 3.11+. Lệnh `apk-*`, `glsl`, `sprites` cần UnityPy, lz4, Pillow: tạo venv bằng `setup-venv.ps1` (Windows) hoặc `setup-venv.sh`; `u2c.py` tự dùng `.venv` nếu có. Thiếu gói thì lệnh thoát với exit 3 kèm hướng dẫn cài.
- **Quy ước**: mọi lệnh chỉ đọc nguồn Unity. Đầu vào sai: exit 2, in `Lỗi: ...`. Không ra kết quả nào: exit khác 0. Mục bị bỏ qua được đếm và in ở cuối lệnh, không bỏ im lặng.
- Chi tiết, tuỳ chọn và giới hạn của từng lệnh: [tools/unity-port/README.md](../tools/unity-port/README.md).

| Việc | Lệnh | Mục |
|---|---|---|
| Nhận dạng đầu vào | `sh tools/unity-port/detect-input.sh "<P>"` | §1 |
| Gộp bộ split / AAB / XAPK | `sh tools/unity-port/merge-splits.sh "<thư mục mới>" "<file>" [...]` | §2.4 |
| Xem nhanh APK | `apk-inventory <apk\|xapk\|aab\|thư mục>` | §2 |
| Mesh, màu material, cây từ APK | `apk-export <apk> <out> [--root <GameObject>] [--tree] [--meshes] [--textures] [--materials]` | §7 |
| Âm thanh từ APK | `apk-audio <apk> <out> [--name ...] [--format mp3]` | §7 |
| GLSL đúng biến thể | `glsl <apk> --list [lọc]`; `glsl <apk> "<shader>" <out> [KEYWORD ...] [--material <tên>]`; `--state`, `--variants` | §5.7 |
| Cấu hình project/export | `project-scan <project\|export> [scene] [--deps]` | §4.3, §5.1 |
| Transform world | `world <scene\|prefab> "<tên hoặc Cha/Con>"` | §5.4 |
| Component kèm field | `components <scene\|prefab\|asset> [Class ...] [--tree] [--colors] [--object <tên>] [--fields]` | §3.4, §6.1 |
| Vật liệu | `mat-info <.mat\|thư mục\|gốc> [lọc tên]` | §5.1 |
| Particle | `particle-info <scene\|prefab> [--object <tên>]` | §7 |
| Chuỗi trong file nhị phân | `strings <file> <mẫu>... [--utf16\|--both] [-i] [--entry <mục trong APK>]` | §6.1 #10 |
| Mesh YAML → glb | `mesh-glb <mesh.asset\|thư mục>... --out <x.glb\|thư mục>` | §7 |
| Model có xương → glb | `rig-glb <scene\|prefab> "<GameObject gốc>" --out <x.glb>` | §7 |
| Sprite → PNG + 9-slice | `sprites <texture\|Sprite .asset\|thư mục> --out <thư mục> [--names ...]` | §7 |
| Clip `.anim` | `anim <clip\|thư mục>... --out <file\|thư mục> [--ui]` | §5.4, §7 |
| Animator `.controller` | `animgraph <file.controller> --out <file\|thư mục> [--clips <thư mục>]` | §7 |
| Sửa nhanh scene/prefab Cocos | `scene-set --scene <file> "<đường dẫn node>" node pos=... euler=... active=...` | §9 |
| Kiểm scene/prefab Cocos | `validate <scene\|prefab\|thư mục>...` | §9 |
| Kiểm script TS | `check-scripts <dự án>`; `check-ts <dự án>` | §9 |
| Màu, ánh sáng, camera của scene Cocos | `cocos-scene <scene>... [--strict]` | §5.2 |

Lệnh Python viết tắt: `<lệnh>` nghĩa là `python -B -P tools/unity-port/u2c.py <lệnh>`.

Ghi chú khi dùng:
- **Transform**: cách đơn giản nhất là dựng lại đúng cây cha–con trong Cocos rồi quy đổi **từng** transform local (§5.4). Chỉ cần world (`world`) khi đặt object ra gốc (camera, đèn). Công thức: lặp tới gốc với P là node cha: `pos = P.pos + P.rot·(P.scale ⊙ local.pos)`, `rot = P.rot × local.rot`, `scale = P.scale ⊙ local.scale`. Chỉ đúng với Transform 3D; RectTransform của UI phải tính theo anchor.
- **PrefabInstance** (project Unity) được mở và áp override trước khi in. Object stripped hay prefab lồng không làm lệnh dừng. Instance có nguồn là FBX thành node giữ chỗ, chỉ có TRS override.
- **Giá trị in ra là của Unity**, chưa đổi trục, trừ các dòng ghi rõ `Cocos`. Euler luôn suy từ quaternion, không dùng `m_LocalEulerAnglesHint`.
- **APK không nén** (`*.splitN`): đi qua lệnh của tool, không gọi `UnityPy.load(<apk>)` trực tiếp (§2.4).
- Lần đầu chạy trên project Unity lớn, lệnh mất vài chục giây để lập chỉ mục guid. Chạy trên cả thư mục trong một lệnh thay vì từng file.
