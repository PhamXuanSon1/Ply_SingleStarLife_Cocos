#!/bin/sh
# merge-splits.sh "<thư mục ra>" "<đầu vào>"...: gộp bộ APK tách phần thành MỘT thư mục cho AssetRipper
# (File > Open Folder), theo docs/06 §2.4.
#
# Đầu vào: .apk .obb (giải nén thẳng vào thư mục gộp), .xapk .apks .apkm .zip (lấy các .apk / .obb bên trong;
# .apks của bundletool: splits/ và asset-slices/, bỏ standalones/), .aab (base/lib + assets/ của MỌI module),
# hoặc thư mục chứa các file .apk / .obb đã giải nén ra.
# Chỉ giải nén; không chạy gì từ đầu vào. <thư mục ra> phải mới hoặc rỗng. Không sửa file đầu vào.
# Viết bằng sh POSIX: chạy được trong Git Bash, macOS, Linux.
#
# Exit: 0 đã gộp và có assets/bin/Data; 1 gộp xong nhưng thiếu dữ liệu / có đầu vào lỗi; 2 sai tham số.

set -u

usage() {
  cat <<'EOF'
Dùng: sh tools/unity-port/merge-splits.sh "<thư mục ra mới>" "<đầu vào>" ["<đầu vào>" ...]

Gộp .apk/.xapk/.apks/.apkm/.zip/.aab/.obb (hoặc thư mục chứa các .apk) thành <thư mục ra>/merged,
rồi kiểm tra assets/bin/Data, lib/<abi>/libil2cpp.so (hoặc Managed/*.dll của Mono), global-metadata.dat.
AssetRipper: File > Open Folder > <thư mục ra>/merged   (docs/06 §2.4)
Kiểm tra lại:  sh tools/unity-port/detect-input.sh "<thư mục ra>/merged"
EOF
}

case "${1:-}" in
  -h|--help) usage; exit 0 ;;
esac
if [ $# -lt 2 ]; then
  usage >&2
  exit 2
fi
command -v unzip >/dev/null 2>&1 || { echo "Lỗi: cần lệnh unzip" >&2; exit 2; }
OUT=${1%/}
shift
for IN in "$@"; do
  [ -e "$IN" ] || { echo "Lỗi: không tìm thấy đầu vào: $IN" >&2; exit 2; }
done
if [ -e "$OUT" ]; then
  if [ ! -d "$OUT" ] || [ -n "$(ls -A "$OUT" 2>/dev/null)" ]; then
    echo "Lỗi: thư mục ra phải mới hoặc rỗng: $OUT" >&2
    exit 2
  fi
fi
M="$OUT/merged"
RAW="$OUT/_raw"
mkdir -p "$M" "$RAW" || { echo "Lỗi: không tạo được $M" >&2; exit 2; }
ERR="$RAW/.errors"
: > "$ERR"

fail() { echo "  ! $1" >&2; echo "$1" >> "$ERR"; }

# put <file apk/obb>: giải nén vào thư mục gộp
put() {
  echo "  + $1"
  unzip -o -q "$1" -d "$M" || fail "giải nén lỗi: $1"
}

# put_all <thư mục>: mọi .apk (bundletool: splits/ + asset-slices/, bỏ standalones/) rồi mọi .obb
put_all() {
  pa_d=$1
  pa_list="$RAW/.list.$$"
  if [ -f "$pa_d/toc.pb" ] || [ -d "$pa_d/splits" ]; then
    find "$pa_d" -type f -name '*.apk' \( -path '*/splits/*' -o -path '*/asset-slices/*' \) > "$pa_list"
    pa_st=$(find "$pa_d" -type f -name '*.apk' -path '*/standalones/*' | wc -l | tr -d ' ')
    [ "$pa_st" -gt 0 ] && echo "  (bỏ qua $pa_st APK trong standalones/)"
  else
    find "$pa_d" -type f -name '*.apk' ! -path '*/standalones/*' > "$pa_list"
  fi
  find "$pa_d" -type f -name '*.obb' >> "$pa_list"
  if [ ! -s "$pa_list" ]; then
    if [ -d "$pa_d/assets" ] || [ -d "$pa_d/lib" ]; then
      echo "  + $pa_d (thư mục APK đã giải nén)"
      cp -R "$pa_d/." "$M/" || fail "chép lỗi: $pa_d"
    else
      fail "không có .apk / .obb nào trong: $pa_d"
    fi
  fi
  while IFS= read -r pa_f; do
    [ -n "$pa_f" ] && put "$pa_f"
  done < "$pa_list"
  rm -f "$pa_list"
}

n=0
for IN in "$@"; do
  n=$((n + 1))
  D="$RAW/$n"
  if [ -d "$IN" ]; then
    echo "thư mục: $IN"
    put_all "$IN"
    continue
  fi
  ext=$(printf '%s' "${IN##*.}" | tr 'A-Z' 'a-z')
  echo "$ext: $IN"
  case "$ext" in
    apk|obb)
      put "$IN" ;;
    xapk|apks|apkm|zip)
      mkdir -p "$D"
      if unzip -o -q "$IN" -d "$D"; then
        put_all "$D"
      else
        fail "giải nén lỗi (APKM mã hoá? file hỏng?): $IN"
      fi ;;
    aab)
      mkdir -p "$D"
      if ! unzip -o -q "$IN" -d "$D"; then
        fail "giải nén lỗi: $IN"
        continue
      fi
      if [ -d "$D/base/lib" ]; then
        echo "  + module base: lib/"
        cp -R "$D/base/lib" "$M/" || fail "chép lỗi: base/lib"
      else
        fail "AAB không có base/lib"
      fi
      for mod in "$D"/*/; do
        [ -d "${mod}assets" ] || continue
        echo "  + module $(basename "$mod"): assets/"
        mkdir -p "$M/assets"
        cp -R "${mod}assets/." "$M/assets/" || fail "chép lỗi: ${mod}assets"
      done
      # Texture compression targeting: thư mục '<tên>#tcf_<định dạng>'. Giữ bản ASTC, bỏ hậu tố như Play làm
      # trên máy (§2.4: UnityTextureCompressionsAssetPack).
      if [ -d "$M/assets" ]; then
        find "$M/assets" -depth -type d -name '*#tcf_astc' > "$RAW/.tcf"
        while IFS= read -r t; do
          [ -n "$t" ] || continue
          mkdir -p "${t%#tcf_astc}"
          cp -R "$t/." "${t%#tcf_astc}/" || fail "chép lỗi: $t"
        done < "$RAW/.tcf"
        find "$M/assets" -depth -type d -name '*#tcf_*' -exec rm -rf {} + 2>/dev/null
        rm -f "$RAW/.tcf"
      fi ;;
    *)
      fail "không nhận dạng được loại file (cần .apk .xapk .apks .apkm .zip .aab .obb): $IN" ;;
  esac
done

echo "kết quả: $M"
status=0
if [ -d "$M/assets/bin/Data" ]; then
  echo "  OK   assets/bin/Data"
else
  echo "  THIẾU assets/bin/Data (dữ liệu game)"
  status=1
fi
if ls "$M"/lib/*/libunity.so >/dev/null 2>&1; then
  echo "  OK   lib/<abi>/libunity.so ($(ls "$M/lib" | tr '\n' ' '))"
else
  echo "  THIẾU lib/<abi>/libunity.so (config.<abi>.apk)"
fi
if ls "$M"/lib/*/libil2cpp.so >/dev/null 2>&1; then
  echo "  OK   lib/<abi>/libil2cpp.so (IL2CPP)"
  if [ -f "$M/assets/bin/Data/Managed/Metadata/global-metadata.dat" ]; then
    echo "  OK   global-metadata.dat"
  else
    echo "  THIẾU global-metadata.dat (base APK)"
    status=1
  fi
elif ls "$M"/assets/bin/Data/Managed/*.dll >/dev/null 2>&1; then
  echo "  OK   Managed/*.dll (Mono)"
else
  echo "  THIẾU phần code: không có libil2cpp.so và không có Managed/*.dll -> AssetRipper ra backend Unknown"
  status=1
fi
lv=$(find "$M/assets/bin/Data" -maxdepth 1 -type f -name 'level[0-9]*' ! -name '*.split[1-9]*' 2>/dev/null | wc -l | tr -d ' ')
[ "$lv" -gt 0 ] && echo "  scene không nén (level*): $lv"
if [ -s "$ERR" ]; then
  echo "Lỗi ($(wc -l < "$ERR" | tr -d ' ')):"
  sed 's/^/  /' "$ERR"
  status=1
fi
echo "AssetRipper: File > Open Folder > $M"
echo "Kiểm tra lại: sh tools/unity-port/detect-input.sh \"$M\""
exit $status
