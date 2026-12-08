#!/bin/sh
# detect-input.sh "<file hoặc thư mục>": nhận dạng đầu vào khi port game Unity sang Cocos (docs/06 §1).
#
# Nhận: .apk .xapk .apks .apkm .aab .obb .zip, thư mục APK đã giải nén / đã gộp, bản export AssetRipper
# (có hoặc không có lớp vỏ ExportedProject/), project Unity.
# Chỉ đọc: liệt kê zip (unzip -Z1), đọc từng mục (unzip -p); APK lồng trong container được chép ra thư mục
# tạm (tự xoá). Không chạy gì từ đầu vào. Viết bằng sh POSIX: chạy được trong Git Bash, macOS, Linux.
#
# Exit: 0 đã nhận dạng; 1 không nhận dạng được; 2 sai tham số / không có đường dẫn.

set -u

usage() {
  cat <<'EOF'
Dùng: sh tools/unity-port/detect-input.sh "<file hoặc thư mục>"

Nhận dạng đầu vào port Unity -> Cocos theo docs/06 §1 và chỉ ra bước tiếp theo:
  - APK/XAPK/APKS/APKM/AAB/OBB: engine, backend IL2CPP/Mono, metadata có mã hoá không, bộ split có
    thiếu phần nào (libil2cpp.so, assets/bin/Data, asset pack), Addressables (bundle từ xa, PAD), phiên bản Unity.
  - Thư mục: export AssetRipper (có/không lớp vỏ), project Unity (Luna?), APK đã giải nén.
Đặt đường dẫn trong nháy kép khi có dấu cách.
EOF
}

case "${1:-}" in
  -h|--help) usage; exit 0 ;;
  "") usage >&2; exit 2 ;;
esac
if [ $# -gt 1 ]; then
  echo "Lỗi: chỉ nhận một đường dẫn (có dấu cách thì đặt trong nháy kép)" >&2
  exit 2
fi
IN=$1
if [ ! -e "$IN" ]; then
  echo "Lỗi: không tìm thấy: $IN" >&2
  exit 2
fi

TMP=$(mktemp -d 2>/dev/null || mktemp -d -t u2cdetect) || { echo "Lỗi: không tạo được thư mục tạm" >&2; exit 2; }
trap 'rm -rf "$TMP"' EXIT
trap 'exit 130' INT TERM
FLAGS="$TMP/flags"
: > "$FLAGS"
VER_RE='(20[0-9]{2}\.[0-9]+\.[0-9]+[abfpx][0-9]+|6000\.[0-9]+\.[0-9]+[abfpx][0-9]+|[345]\.[0-9]+\.[0-9]+[abfpx][0-9]+)'
CLASS_DIRS='GameObject MonoBehaviour Texture2D Mesh AnimationClip'

flag() { echo "$1" >> "$FLAGS"; }
# isflag dùng bản nạp sẵn (load_flags) để khỏi gọi grep mỗi lần (fork chậm trên Git Bash)
FL=""
load_flags() { FL=" $(sort -u "$FLAGS" | tr '\n' ' ') "; }
isflag() { case "$FL" in *" $1 "*) return 0 ;; esac; return 1; }
has() { grep -qE "$1" "$2"; }
count() { grep -cE "$1" "$2"; }
strs() { tr -d '\000' | grep -aoE '[[:print:]]{4,}'; }

# zglob <tên mục>: tên mục zip với ký tự wildcard của unzip ([ ] * ? \) đã escape, để unzip khớp đúng chữ
# (APK lồng tên "Game [v2].apk" không bị đọc thành rỗng)
zglob() { printf '%s' "$1" | sed 's/[][*?\\]/\\&/g'; }

# readent <zip hoặc thư mục> <mục>: in nội dung một mục ra stdout
readent() {
  if [ -d "$1" ]; then
    cat "$1/$2" 2>/dev/null
  else
    unzip -p "$1" "$(zglob "$2")" 2>/dev/null
  fi
}

# has_child <thư mục> <tên>: có thư mục con tên ĐÚNG <tên> (phân biệt hoa thường cả trên Windows/macOS, như
# core.guid_index._has_child): assets/ library/ của dự án Cocos không được nhận là Assets/ Library/ của Unity
has_child() { [ -d "$1/$2" ] && ls -1A "$1" 2>/dev/null | grep -qxF "$2"; }

# INPUT_KIND: "file" (APK/zip) hoặc "folder" (thư mục đã giải nén / đã gộp): chọn lệnh AssetRipper trong kết luận
INPUT_KIND=file

need_unzip() {
  command -v unzip >/dev/null 2>&1 || { echo "Lỗi: cần lệnh unzip (Git Bash, macOS và Linux đều có sẵn)" >&2; exit 2; }
}

# scan_names <file danh sách mục> <tiền tố>: một lượt awk -> các biến M_* (số đếm / 0-1) và M_ABIS, M_VERFILE,
# M_CATALOG, M_MANIFEST_PATH. Một tiến trình thay cho vài chục lần grep (fork chậm trên Git Bash).
scan_names() {
  awk -v pre="$2" '
    BEGIN { n = length(pre) }
    {
      if (n && substr($0, 1, n) != pre) next
      p = substr($0, n + 1)
      if (p == "AndroidManifest.xml" || p == "manifest/AndroidManifest.xml") { manifest = 1; mpath = $0 }
      if (p ~ /^lib\/[^\/]+\/[^\/]+\.so$/) {
        so = 1; split(p, a, "/"); if (!(a[2] in abi)) { abi[a[2]] = 1; abis = abis a[2] " " }
        f = a[3]
        if (f == "libunity.so") libunity = 1
        if (f == "libil2cpp.so") libil2cpp = 1
        if (f ~ /^libmono/) libmono = 1
        if (f == "libcocos.so" || f ~ /^libcocos2d(js|cpp|lua)\.so$/) cocosnative = 1
        if (f == "libgodot_android.so") godot = 1
        if (f == "libUE4.so" || f == "libUnreal.so") unreal = 1
        if (f == "libflutter.so") flutter = 1
        if (f == "libdmengine.so") defold = 1
        if (f == "libyoyo.so") gamemaker = 1
      }
      if (p ~ /^assets\//) {
        assets = 1
        if (p !~ /^assets\/(bin|aa)\//) loose++
      }
      if (p ~ /^assets\/bin\/Data\//) {
        data = 1
        d = substr(p, 17)
        if (d == "Managed/Metadata/global-metadata.dat") meta = 1
        if (d ~ /^Managed\/[^\/]+\.dll$/) dlls = 1
        if (d == "data.unity3d") lz4 = 1
        if (d == "globalgamemanagers" || d == "globalgamemanagers.split0") loose_ser = 1
        if (d ~ /^[^\/]+\.split[0-9]+$/) splitn = 1
        if (d == "unity_obb_guid") obbguid = 1
        if (d ~ /^level[0-9]+(\.split0)?$/) levels++
        if (verfile == "" && (d == "data.unity3d" || d == "globalgamemanagers" || d == "globalgamemanagers.split0" || d == "mainData" || d == "level0" || d == "level0.split0")) verfile = p
      }
      if (p == "unity_obb_guid") obbguid = 1
      if (p ~ /^assets\/aa\//) {
        aa = 1
        if (p ~ /^assets\/aa\/(settings\.json|catalog\.(json|bin|hash))$/) addr = 1
        if (p == "assets/aa/settings.json") settings = 1
        if (catalog == "" && p ~ /^assets\/aa\/catalog\.(json|bin)$/) catalog = $0
        if (p ~ /\.bundle$/) bundles++
      }
      if (p ~ /^assets\/(main\.js|cocos2d-js[^\/]*\.js|src\/cocos-js\/cc\.js)$/ || p ~ /^assets\/.*\.jsc$/) cocosjs = 1
      if (p == "assets/index.html") webview = 1
      if (p ~ /^assets\/[^\/]+\.pck$/) godot = 1
      if (p == "res/xml/splits0.xml") splits0 = 1
    }
    END {
      printf "M_MANIFEST=%d M_SO=%d M_LIBUNITY=%d M_LIBIL2CPP=%d M_LIBMONO=%d M_ASSETS=%d M_LOOSE=%d ", manifest, so, libunity, libil2cpp, libmono, assets, loose
      printf "M_DATA=%d M_META=%d M_DLLS=%d M_LZ4=%d M_LOOSESER=%d M_SPLITN=%d M_OBBGUID=%d M_LEVELS=%d ", data, meta, dlls, lz4, loose_ser, splitn, obbguid, levels
      printf "M_AA=%d M_ADDR=%d M_SETTINGS=%d M_BUNDLES=%d M_COCOSNATIVE=%d M_COCOSJS=%d M_WEBVIEW=%d ", aa, addr, settings, bundles, cocosnative, cocosjs, webview
      printf "M_GODOT=%d M_UNREAL=%d M_FLUTTER=%d M_DEFOLD=%d M_GAMEMAKER=%d M_SPLITS0=%d\n", godot, unreal, flutter, defold, gamemaker, splits0
      print abis > "/dev/stderr"
      print verfile > "/dev/stderr"
      print catalog > "/dev/stderr"
      print mpath > "/dev/stderr"
    }' "$1"
}

# analyse_names <zip|thư mục> <file danh sách mục> <tiền tố>  (tiền tố "" = gốc APK, "base/" = module AAB)
analyse_names() {
  an_z=$1; an_n=$2; an_r=$3; an_v=""
  an_extra="$TMP/scan.$$.extra"
  eval "$(scan_names "$an_n" "$an_r" 2> "$an_extra")"
  { read -r M_ABIS; read -r M_VERFILE; read -r M_CATALOG; read -r M_MANIFEST_PATH; } < "$an_extra"
  rm -f "$an_extra"
  an_tag=""
  [ "$M_MANIFEST" -eq 1 ] && { an_tag="$an_tag manifest"; flag manifest; }
  [ "$M_LIBUNITY" -eq 1 ] && { an_tag="$an_tag libunity.so"; flag unity-native; }
  [ "$M_DATA" -eq 1 ] && { an_tag="$an_tag assets/bin/Data"; flag unity-data; }
  [ "$M_LIBIL2CPP" -eq 1 ] && { an_tag="$an_tag libil2cpp.so"; flag libil2cpp; }
  [ "$M_META" -eq 1 ] && { an_tag="$an_tag global-metadata"; flag global-metadata; }
  [ "$M_DLLS" -eq 1 ] && { an_tag="$an_tag Managed/*.dll"; flag mono-dlls; }
  [ "$M_LIBMONO" -eq 1 ] && { an_tag="$an_tag libmono"; flag libmono; }
  [ "$M_LZ4" -eq 1 ] && an_tag="$an_tag data.unity3d(LZ4)"
  [ "$M_LOOSESER" -eq 1 ] && an_tag="$an_tag không-nén"
  [ "$M_SPLITN" -eq 1 ] && an_tag="$an_tag .splitN"
  [ "$M_OBBGUID" -eq 1 ] && { an_tag="$an_tag unity_obb_guid"; flag obb-guid; }
  [ "$M_ADDR" -eq 1 ] && { an_tag="$an_tag addressables"; flag addressables; }
  [ "$M_COCOSNATIVE" -eq 1 ] && { an_tag="$an_tag cocos-native"; flag cocos; }
  [ "$M_COCOSJS" -eq 1 ] && { an_tag="$an_tag cocos-js"; flag cocos; }
  [ "$M_WEBVIEW" -eq 1 ] && { an_tag="$an_tag webview-html"; flag webview; }
  [ "$M_GODOT" -eq 1 ] && { an_tag="$an_tag godot"; flag engine-godot; }
  [ "$M_UNREAL" -eq 1 ] && { an_tag="$an_tag unreal"; flag engine-unreal; }
  [ "$M_FLUTTER" -eq 1 ] && { an_tag="$an_tag flutter"; flag engine-flutter; }
  [ "$M_DEFOLD" -eq 1 ] && { an_tag="$an_tag defold"; flag engine-defold; }
  [ "$M_GAMEMAKER" -eq 1 ] && { an_tag="$an_tag gamemaker"; flag engine-gamemaker; }
  echo "  dấu hiệu:${an_tag:- (không có)}"
  [ -n "$M_ABIS" ] && echo "  abi: $M_ABIS"
  if [ "$M_MANIFEST" -eq 1 ] && [ "$M_ASSETS" -eq 0 ] && [ "$M_SO" -eq 1 ]; then
    echo "  -> APK split theo ABI (chỉ có lib/<abi>/*.so, không có assets/)"
    flag abi-split
  fi
  if [ "$M_DATA" -eq 1 ] && [ "$M_MANIFEST" -eq 0 ] && [ "$M_SO" -eq 0 ]; then
    echo "  -> không có AndroidManifest.xml, chỉ có dữ liệu Unity: OBB / asset pack"
    flag obb
  fi
  # phiên bản Unity (bản LZ4: data.unity3d; không nén: globalgamemanagers / level0)
  if [ -n "$M_VERFILE" ]; then
    an_v=$(readent "$an_z" "${an_r}$M_VERFILE" | head -c 200 | strs | grep -oE "$VER_RE" | head -1)
    [ -n "$an_v" ] && echo "  Unity: $an_v"
  fi
  [ "$M_LEVELS" -gt 0 ] && echo "  scene không nén (level*): $M_LEVELS"
  [ "$M_LEVELS" -eq 1 ] && [ "$M_OBBGUID" -eq 0 ] && \
    echo "  -> chỉ có scene đầu (level0): game một scene, hoặc các scene sau nằm ở OBB / UnityDataAssetPack (§1, §2.4)"
  an_why=""
  [ "$M_SPLITN" -eq 1 ] && an_why="dữ liệu không nén chia *.splitN"
  case "$an_v" in 6000.*) an_why="${an_why:+$an_why, }Unity $an_v" ;; esac
  [ -n "$an_why" ] && echo "  -> $an_why: cần AssetRipper 2.x (§2.1)"
  # metadata IL2CPP: 4 byte đầu af 1b b1 fa, byte thứ 5 = version
  if [ "$M_META" -eq 1 ]; then
    an_h=$(readent "$an_z" "${an_r}assets/bin/Data/Managed/Metadata/global-metadata.dat" | head -c 8 | od -An -tx1 | tr -d ' \n')
    an_magic=$(printf '%s' "$an_h" | cut -c1-8)
    an_vb=$(printf '%s' "$an_h" | cut -c9-10)
    if [ "$an_magic" = "af1bb1fa" ] && [ -n "$an_vb" ]; then
      echo "  metadata IL2CPP: bình thường, version $(printf '%d' "0x$an_vb")"
    else
      echo "  metadata IL2CPP: 8 byte đầu '$an_h' khác af1bb1fa -> MÃ HOÁ / làm rối: không khôi phục được script (§1.1)"
      flag meta-encrypted
    fi
  fi
  # Addressables (§1.1)
  if [ "$M_SETTINGS" -eq 1 ]; then
    an_s=$(readent "$an_z" "${an_r}assets/aa/settings.json")
    an_av=$(printf '%s' "$an_s" | grep -oE '"m_AddressablesVersion" *: *"[^"]*"' | head -1)
    echo "  addressables: ${an_av:-version ?}"
    if printf '%s' "$an_s" | grep -q 'PlayAssetDeliveryInitialization'; then
      echo "  addressables: Play Asset Delivery: bản tải từ store để bundle trong APK asset pack (cần đủ bộ); APK build thẳng vẫn có bundle trong assets/aa/Android/"
      flag addr-pad
    fi
    printf '%s' "$an_s" | grep -qE '"m_InternalId" *: *"https?://' && \
      echo "  addressables: catalog cập nhật từ xa (https): bản sau có thể khác, ghi vào PORT_NOTES.md"
  fi
  if [ -n "$M_CATALOG" ]; then
    an_remote=$(readent "$an_z" "$M_CATALOG" | grep -aoE 'https?://[^"[:space:]]+\.bundle' | sed -E 's#^(https?://[^/]+).*#\1#' | sort | uniq -c | tr -s ' ')
    if [ -n "$an_remote" ]; then
      echo "  addressables: bundle TẢI TỪ XA (không có trong APK, dựng phần đó theo video):$an_remote"
      flag addr-remote
    fi
  fi
  if [ "$M_AA" -eq 1 ]; then
    echo "  addressables: $M_BUNDLES bundle trong file này"
    [ "$M_BUNDLES" -eq 0 ] && flag addr-nobundle
  fi
  # manifest nhị phân (chuỗi UTF-16): base của bộ split?
  if [ -n "$M_MANIFEST_PATH" ]; then
    an_m=$(readent "$an_z" "$M_MANIFEST_PATH" | strs)
    if printf '%s' "$an_m" | grep -qE 'requiredSplitTypes|com\.android\.vending\.splits\.required'; then
      echo "  manifest: BASE của bộ split (requiredSplitTypes): đứng một mình không đủ (§1.1, §2.4)"
      flag split-base
    fi
    printf '%s' "$an_m" | grep -qE 'UnityPlayer(Game)?Activity' && echo "  manifest: activity Unity"
  fi
  [ "$M_SPLITS0" -eq 1 ] && echo "  res/xml/splits0.xml: build từ App Bundle (split ngôn ngữ)"
  # chỉ có nghĩa với Unity (APK Cocos để mọi thứ trong assets/, không phải file rời)
  if [ "$M_LOOSE" -gt 0 ] && { [ "$M_DATA" -eq 1 ] || [ "$M_LIBUNITY" -eq 1 ]; } && [ "$M_COCOSJS" -eq 0 ] && [ "$M_COCOSNATIVE" -eq 0 ]; then
    echo "  file rời trong assets/ (StreamingAssets, SDK...): $M_LOOSE — AssetRipper không export, liệt kê riêng (§2.4)"
  fi
  return 0
}

# analyse_zip <file zip> <nhãn>
analyse_zip() {
  az_z=$1
  az_n=$(mktemp "$TMP/names.XXXXXX")
  if ! unzip -Z1 "$az_z" > "$az_n" 2>/dev/null; then
    echo "$2: KHÔNG đọc được zip (APKM mã hoá? file tải hỏng?)"
    flag bad-zip
    return 0
  fi
  echo "$2: $(wc -l < "$az_n" | tr -d ' ') mục"
  # Container: *.apk ở gốc (hoặc splits/ asset-slices/ của bundletool) và không có AndroidManifest.xml ở gốc
  az_toc=0
  has '^toc\.pb$' "$az_n" && az_toc=1
  if ! has '^AndroidManifest\.xml$' "$az_n" && { has '^[^/]+\.apk$' "$az_n" || { [ $az_toc -eq 1 ] && has '^(splits|asset-slices|standalones)/.+\.apk$' "$az_n"; }; }; then
    flag container
    has '^manifest\.json$' "$az_n" && echo "  container: XAPK (manifest.json) $(readent "$az_z" manifest.json | grep -oE '"(package_name|version_name|version_code)" *: *"?[^",}]*' | tr -d '"' | tr '\n' ' ')"
    has '^info\.json$' "$az_n" && echo "  container: APKM (info.json): AssetRipper không nhận, gộp bằng merge-splits.sh"
    if [ $az_toc -eq 1 ]; then
      echo "  container: .apks của bundletool (toc.pb): APK nằm trong thư mục con, AssetRipper không thấy -> gộp (§2.4)"
      flag nested-apks
      az_st=$(count '^standalones/.+\.apk$' "$az_n")
      [ "$az_st" -gt 0 ] && echo "  bỏ qua $az_st APK trong standalones/ (bản cài đủ cho máy cũ)"
    fi
    if has '\.obb$' "$az_n"; then
      echo "  có OBB bên trong: $(grep -E '\.obb$' "$az_n" | tr '\n' ' ')"
      flag obb-inside
    fi
    az_list=$(mktemp "$TMP/list.XXXXXX")
    grep -E '^[^/]+\.apk$' "$az_n" > "$az_list"
    [ $az_toc -eq 1 ] && grep -E '^(splits|asset-slices)/.+\.apk$' "$az_n" >> "$az_list"
    grep -E '\.obb$' "$az_n" >> "$az_list"
    while IFS= read -r az_e; do
      [ -n "$az_e" ] || continue
      az_o=$(mktemp "$TMP/inner.XXXXXX")
      readent "$az_z" "$az_e" > "$az_o"
      ( analyse_zip "$az_o" "[$az_e]" ) | sed 's/^/  /'
      rm -f "$az_o"
    done < "$az_list"
    return 0
  fi
  if has '^BundleConfig\.pb$' "$az_n"; then
    flag aab
    az_mods=$(grep -E '^[^/]+/manifest/AndroidManifest\.xml$' "$az_n" | cut -d/ -f1 | tr '\n' ' ')
    echo "  container: AAB (Android App Bundle); module: $az_mods"
    echo "  module có assets/bin/Data/: $(grep -oE '^[^/]+/assets/bin/Data/' "$az_n" | cut -d/ -f1 | sort -u | tr '\n' ' ')"
    for az_m in $az_mods; do
      echo "  module $az_m:"
      ( analyse_names "$az_z" "$az_n" "$az_m/" ) | sed 's/^/  /'
    done
    return 0
  fi
  analyse_names "$az_z" "$az_n" ""
}

verdict_unity() {
  echo "  engine: UNITY"
  vu_be="KHÔNG RÕ (không có libil2cpp.so, global-metadata.dat hay Managed/*.dll)"
  if isflag libil2cpp || isflag global-metadata; then vu_be="IL2CPP"
  elif isflag mono-dlls || isflag libmono; then vu_be="Mono (có code C# đầy đủ trong Managed/*.dll)"; fi
  echo "  backend: $vu_be"
  vu_ok=1
  if ! isflag unity-data; then
    echo "  THIẾU: assets/bin/Data (dữ liệu game) -> cần base APK / UnityDataAssetPack / main.obb"; vu_ok=0
  fi
  if ! isflag unity-native && isflag unity-data; then
    echo "  THIẾU: lib/<abi>/libunity.so -> cần config.<abi>.apk của bộ split (hoặc đây là OBB / asset pack)"; vu_ok=0
  fi
  if isflag global-metadata && ! isflag libil2cpp; then
    echo "  THIẾU: lib/<abi>/libil2cpp.so -> cần config.arm64_v8a.apk (split_config...). Thiếu thì AssetRipper ra backend Unknown, mất script"; vu_ok=0
  fi
  if isflag libil2cpp && ! isflag global-metadata; then
    echo "  THIẾU: global-metadata.dat -> cần base APK"; vu_ok=0
  fi
  if isflag unity-data && ! isflag libil2cpp && ! isflag global-metadata && ! isflag mono-dlls && ! isflag libmono; then
    echo "  THIẾU phần code: đây chỉ là dữ liệu (OBB / asset pack) -> load cùng APK"; vu_ok=0
  fi
  if isflag split-base && ! isflag container && ! isflag aab && ! isflag unity-native; then
    echo "  CẢNH BÁO: base.apk của bộ split -> xin đủ XAPK/APKS/APKM hoặc mọi split_*.apk / config.*.apk"; vu_ok=0
  fi
  if isflag addr-nobundle; then
    echo "  THIẾU: có assets/aa nhưng không có .bundle nào -> nội dung Addressables ở asset pack khác, xin đủ bộ"; vu_ok=0
  fi
  isflag addr-remote && echo "  CHÚ Ý: một phần bundle tải từ CDN, không có trong file: chỉ port phần có, phần còn lại dựng theo video"
  isflag meta-encrypted && echo "  CHÚ Ý: metadata IL2CPP mã hoá: dữ liệu vẫn rip được, nhưng tên class/field/chuỗi không khôi phục; cần video gameplay (§6.1)"
  isflag obb-inside && echo "  CHÚ Ý: OBB trong container bị AssetRipper bỏ qua khi mở .xapk -> gộp bằng merge-splits.sh hoặc chọn APK + OBB cùng lúc (§2.4)"
  isflag nested-apks && echo "  CHÚ Ý: APK nằm trong thư mục con (bundletool) -> AssetRipper không thấy, phải gộp (§2.4)"
  if isflag aab; then
    echo "  CHÚ Ý: .aab không phải đầu vào AssetRipper. Gộp base/lib + assets/ của MỌI module (mở mỗi base/ chỉ có scene đầu):"
    echo "         sh tools/unity-port/merge-splits.sh \"<thư mục mới>\" \"<file .aab>\"  rồi Open Folder (§2.4)"
  elif isflag container; then
    echo "  bước tiếp: AssetRipper mở thẳng được .xapk/.apks phẳng (APK ở gốc). Trường hợp khác:"
    echo "         sh tools/unity-port/merge-splits.sh \"<thư mục mới>\" \"<file>\"  rồi Open Folder (§2.4)"
  fi
  if isflag obb && ! isflag manifest; then
    echo "  => OBB / asset pack (chỉ có dữ liệu): load CÙNG APK (AssetRipper chọn cả APK và OBB), hoặc gộp bằng merge-splits.sh (§2.3, §2.4)"
    return 0
  fi
  vu_enc=""
  isflag meta-encrypted && vu_enc=" (metadata MÃ HOÁ: chỉ dùng được dữ liệu + video)"
  if [ $vu_ok -eq 1 ]; then
    if isflag container || isflag aab; then
      echo "  => ĐỦ FILE khi gộp các phần trong bộ này$vu_enc -> §2"
    elif [ "$INPUT_KIND" = folder ]; then
      echo "  => APK Unity đủ file$vu_enc (thư mục đã giải nén / đã gộp) -> §2 (AssetRipper Open Folder)"
    else
      echo "  => APK Unity đủ file$vu_enc -> §2 (AssetRipper Open File)"
    fi
  else
    echo "  => THIẾU FILE: xin đủ bộ / gộp theo §2.4 trước khi rip"
  fi
}

# verdict_any: kết luận cho một APK / thư mục APK đã giải nén (sau load_flags). 0 = nhận dạng được.
verdict_any() {
  if isflag unity-data || isflag unity-native; then
    verdict_unity
    return 0
  fi
  if isflag cocos; then
    echo "  engine: COCOS (không phải Unity) -> không dùng AssetRipper; ảnh/âm thanh nằm trong assets/assets/<bundle>/native/"
    return 0
  fi
  for va_e in godot unreal flutter defold gamemaker; do
    if isflag "engine-$va_e"; then
      echo "  engine: $va_e (không phải Unity) -> chỉ tái dùng được ảnh/âm thanh rời"
      return 0
    fi
  done
  if isflag webview; then
    echo "  => APK webview (assets/index.html): game HTML, không phải Unity"
    return 0
  fi
  if isflag abi-split; then
    echo "  => APK split theo ABI (config.<abi>.apk): xin base APK và đủ bộ (§2.4)"
    return 0
  fi
  echo "  => KHÔNG nhận dạng được (không phải Unity/Cocos): $(sort -u "$FLAGS" | tr '\n' ' ')"
  return 1
}

# ---------------------------------------------------------------- thư mục
export_report() {
  # $1 = thư mục export (có ExportedProject/) hoặc chính ExportedProject/ (bản không vỏ); $2 = thư mục project
  er_e=$1; er_p=$2
  echo "  loại: BẢN EXPORT AssetRipper -> §3 (E=\"$er_e\")"
  if [ -f "$er_p/ProjectSettings/ProjectVersion.txt" ]; then
    echo "  $(grep -m1 'm_EditorVersion:' "$er_p/ProjectSettings/ProjectVersion.txt" | tr -d '\r')"
    if grep -q 'm_EditorVersionWithRevision' "$er_p/ProjectSettings/ProjectVersion.txt" || [ -d "$er_p/Library" ]; then
      echo "  CẢNH BÁO: export ĐÃ MỞ BẰNG UNITY (có m_EditorVersionWithRevision hoặc Library/): version và YAML có thể đã bị sửa (§3.1)"
    fi
  fi
  [ -f "$er_p/ProjectSettings/ProjectSettings.asset" ] && \
    grep -E '^ +(productName|companyName):' "$er_p/ProjectSettings/ProjectSettings.asset" | tr -d '\r' | sed 's/^ */  /'
  er_aux="$er_e/AuxiliaryFiles/GameAssemblies/__Generated.dll"
  if [ -f "$er_aux" ]; then
    if grep -aq '__Il2Cpp' "$er_aux"; then echo "  backend: IL2CPP (__Generated.dll có __Il2Cpp*)"; else echo "  backend: không thấy __Il2Cpp* (Mono?)"; fi
  fi
  er_s="$er_p/Assets/Scripts/Assembly-CSharp"
  if [ -d "$er_s" ]; then
    er_n=$(find "$er_s" -name '*.cs' -type f | wc -l | tr -d ' ')
    er_if=$(find "$er_s" -name '*.cs' -type f -exec cat {} + 2>/dev/null | grep -cE '\bif \(')
    er_stub=$(find "$er_s" -name '*.cs' -type f -exec cat {} + 2>/dev/null | grep -cE '^[[:space:]]*return (null|default|false|true|0|0f|0L);[[:space:]]*$')
    echo "  script: $er_n file .cs, $er_if lệnh 'if (', $er_stub 'return' giả"
    [ "$er_if" -eq 0 ] && [ "$er_n" -gt 0 ] && echo "  -> script chỉ là vỏ rỗng (IL2CPP): logic dựng lại theo §6.1"
  else
    echo "  không có Assets/Scripts/Assembly-CSharp (Script Export Format = Dll, backend Unknown, hoặc script đã bị xoá)"
  fi
  er_sc=$(find "$er_p/Assets" -name '*.unity' -type f 2>/dev/null | wc -l | tr -d ' ')
  er_bs=0
  [ -f "$er_p/ProjectSettings/EditorBuildSettings.asset" ] && er_bs=$(grep -cE '^ +path: ' "$er_p/ProjectSettings/EditorBuildSettings.asset")
  echo "  scene: $er_sc file .unity, $er_bs scene trong EditorBuildSettings"
  [ "$er_sc" -lt "$er_bs" ] && echo "  CẢNH BÁO: thiếu scene so với build settings -> có thể thiếu OBB / asset pack khi rip (§2.3)"
  er_found=0
  for er_dir in "$(dirname "$er_e")" "$er_e"; do
    for er_l in "$er_dir"/AssetRipper_*.log; do
      [ -f "$er_l" ] || continue
      grep 'Attempting to export assets to' "$er_l" | grep -qF "$(basename "$er_e")" || continue
      er_found=1
      echo "  log AssetRipper: $er_l"
      grep -aE 'AssetRipper Version|ScriptContentLevel|ShaderExportMode|Attempting to read files from|Android game structure has been found|scripting backend|Exporting to Unity version|found Unity version' "$er_l" \
        | tr -d '\r' | awk '!seen[$0]++' | cut -c1-200 | sed 's/^/    /'
      grep -q "'Unknown' scripting backend" "$er_l" && echo "  CẢNH BÁO: backend Unknown -> thiếu libil2cpp.so/DLL khi rip, mọi component mất script (§2.3, §2.4)"
    done
  done
  [ $er_found -eq 0 ] && echo "  không thấy log AssetRipper cạnh export: hỏi người dùng log và APK gốc (§3.1)"
  echo "  => §3. Quét tiếp: python -B -P tools/unity-port/u2c.py project-scan \"$er_p\""
}

project_report() {
  pr_p=$1
  if [ -f "$pr_p/ProjectSettings/ProjectVersion.txt" ]; then
    echo "  loại: PROJECT UNITY bên sản xuất giao -> §4"
    echo "  $(grep -m1 'm_EditorVersion:' "$pr_p/ProjectSettings/ProjectVersion.txt" | tr -d '\r')"
  else
    echo "  loại: PROJECT UNITY (thiếu ProjectSettings/: xin bản đủ) -> §4"
    echo "  CẢNH BÁO: không có ProjectSettings/: không biết version Unity, color space, quality, render pipeline, scene trong build (§4, §5.1). Xin bên giao gửi lại cả thư mục ProjectSettings/"
  fi
  pr_luna=0
  if [ -f "$pr_p/luna.json" ]; then
    pr_luna=1
    echo "  luna.json: $(tr -d '\r\n' < "$pr_p/luna.json" | grep -oE '"scenes" *: *\[[^]]*\]' | head -1 | tr -s ' \t' ' ')"
  fi
  [ -f "$pr_p/Assets/SVC_Luna.asset" ] && { pr_luna=1; echo "  Assets/SVC_Luna.asset: có"; }
  if [ -f "$pr_p/Packages/manifest.json" ]; then
    grep -qE 'uk\.lunalabs\.luna|com\.unity\.playworks\.upp' "$pr_p/Packages/manifest.json" && pr_luna=1
    pr_pk=$(grep -oE '"(com\.unity\.render-pipelines\.universal|com\.unity\.addressables|uk\.lunalabs\.luna|com\.unity\.playworks\.upp|com\.unity\.textmeshpro)" *: *"[^"]*"' "$pr_p/Packages/manifest.json" | tr -d '"' | tr '\n' ' ')
    [ -n "$pr_pk" ] && echo "  packages: $pr_pk"
  fi
  if [ $pr_luna -eq 1 ]; then
    echo "  -> project playable Luna / Playworks (§4.1): scene trong luna.json, thông số thật trong LunaTemp/stage4/develop/js/playground.json"
  else
    echo "  -> project game đầy đủ (§4.2): lấy scene gameplay theo EditorBuildSettings, phạm vi do người dùng xác định"
  fi
  has_child "$pr_p" Library || echo "  chưa mở bằng Unity (không có Library/): shader/script của package có thể không tra được"
  if [ -d "$pr_p/ProjectSettings" ]; then
    echo "  => §4. Quét tiếp: python -B -P tools/unity-port/u2c.py project-scan \"$pr_p\""
  else
    echo "  => PROJECT UNITY thiếu ProjectSettings/ -> §4: xin bản đủ. Tạm thời quét scene: python -B -P tools/unity-port/u2c.py project-scan \"$pr_p\" <scene.unity>"
  fi
}

if [ -d "$IN" ]; then
  P=${IN%/}
  [ -n "$P" ] || P=/
  echo "$P: thư mục"
  if [ -d "$P/ExportedProject/Assets" ]; then
    export_report "$P" "$P/ExportedProject"
    exit 0
  fi
  if [ -d "$P/Assets" ] && [ -d "$P/ProjectSettings" ]; then
    n=0
    for d in $CLASS_DIRS; do [ -d "$P/Assets/$d" ] && n=$((n + 1)); done
    echo "  thư mục tên class trong Assets/: $n/5"
    if [ $n -ge 3 ] || [ -d "$(dirname "$P")/AuxiliaryFiles" ]; then
      if [ -d "$(dirname "$P")/AuxiliaryFiles" ]; then
        export_report "$(dirname "$P")" "$P"
      else
        echo "  bản rip AssetRipper KHÔNG có lớp vỏ (không phải project gốc: script chỉ là vỏ hoặc đã bị xoá)"
        export_report "$P" "$P"
      fi
      exit 0
    fi
    if [ -f "$P/ProjectSettings/ProjectVersion.txt" ]; then
      project_report "$P"
      exit 0
    fi
  fi
  # Assets/ (đúng hoa thường) mà không có ProjectSettings/: project Unity giao thiếu, hoặc bản rip thiếu
  if has_child "$P" Assets && [ ! -d "$P/ProjectSettings" ]; then
    pu_sig=""
    [ -f "$P/Packages/manifest.json" ] && pu_sig="$pu_sig Packages/manifest.json"
    has_child "$P" Library && pu_sig="$pu_sig Library/"
    ls -1A "$P/Assets" 2>/dev/null | grep -q '\.meta$' && pu_sig="$pu_sig Assets/*.meta"
    [ -f "$P/Assets/SVC_Luna.asset" ] && pu_sig="$pu_sig Assets/SVC_Luna.asset"
    n=0
    for d in $CLASS_DIRS; do [ -d "$P/Assets/$d" ] && n=$((n + 1)); done
    if [ $n -ge 3 ]; then
      echo "  thư mục tên class trong Assets/: $n/5, KHÔNG có ProjectSettings/"
      echo "  bản rip AssetRipper thiếu ProjectSettings/ (không có lớp vỏ ExportedProject/)"
      export_report "$P" "$P"
      exit 0
    fi
    if [ -n "$pu_sig" ]; then
      echo "  dấu hiệu project Unity:$pu_sig; KHÔNG có ProjectSettings/"
      project_report "$P"
      exit 0
    fi
  fi
  if [ -d "$P/assets/bin/Data" ] || [ -d "$P/lib" ] || [ -f "$P/AndroidManifest.xml" ]; then
    echo "  APK đã giải nén / đã gộp"
    INPUT_KIND=folder
    N="$TMP/dir-names"
    (cd "$P" && find . -type f) | sed 's#^\./##' > "$N"
    analyse_names "$P" "$N" ""
    load_flags
    echo "VERDICT:"
    verdict_any
    st=$?
    [ $st -eq 0 ] && isflag unity-data && echo "  AssetRipper: File > Open Folder > $P"
    exit $st
  fi
  found=0
  find "$P" -maxdepth 3 -type d -name ExportedProject 2>/dev/null > "$TMP/exp"
  while IFS= read -r e; do
    [ -d "$e/Assets" ] || continue
    found=1
    echo "  có bản export AssetRipper: $(dirname "$e") (chạy lại script trên thư mục đó)"
  done < "$TMP/exp"
  find "$P" -maxdepth 3 -type f \( -iname '*.apk' -o -iname '*.xapk' -o -iname '*.apks' -o -iname '*.apkm' -o -iname '*.aab' -o -iname '*.obb' \) 2>/dev/null > "$TMP/inputs"
  while IFS= read -r f; do
    found=1
    echo "  file đầu vào (chạy lại script trên file này): $f"
  done < "$TMP/inputs"
  if [ $found -eq 0 ]; then
    echo "  => KHÔNG nhận dạng được: không có Assets/ + ProjectSettings/, ExportedProject/, assets/bin/Data, hay file APK"
    exit 1
  fi
  exit 0
fi

# ---------------------------------------------------------------- file
need_unzip
MAGIC=$(head -c 4 "$IN" | od -An -tx1 | tr -d ' \n')
case "$MAGIC" in
  504b0304|504b0506|504b0708) ;;
  556e6974)
    echo "$(basename "$IN"): file Unity thô ($(head -c 8 "$IN" | tr -c '[:print:]' ' ')): bundle / serialized file, không phải APK"
    echo "  => AssetRipper Open File được; hoặc u2c.py apk-inventory"
    exit 0 ;;
  af1bb1fa)
    v=$(head -c 5 "$IN" | od -An -tx1 | tr -d ' \n' | cut -c9-10)
    echo "$(basename "$IN"): global-metadata.dat IL2CPP, version $(printf '%d' "0x$v")"
    exit 0 ;;
  *)
    echo "$(basename "$IN"): không phải zip (4 byte đầu: $MAGIC)"
    echo "  => KHÔNG nhận dạng được"
    exit 1 ;;
esac

analyse_zip "$IN" "$(basename "$IN")"
load_flags
echo "VERDICT:"
if isflag bad-zip && ! isflag manifest && ! isflag unity-data; then
  echo "  => KHÔNG đọc được file (zip hỏng / APKM mã hoá)"
  exit 1
fi
verdict_any
exit $?
