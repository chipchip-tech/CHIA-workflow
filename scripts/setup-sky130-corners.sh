#!/usr/bin/env bash
# Thêm .lib corner ss và ff của sky130_fd_sc_hd vào platform sky130hd của ORFS trên host, để bước asic_sta của flow/
# chạy STA sign-off ở corner thật (flow tự nhận mọi .lib khớp asic.corner_glob trong platforms/sky130hd/lib).
#
# ORFS chỉ kèm .lib tt (sky130_fd_sc_hd__tt_025C_1v80.lib). Repo SkyWater chỉ có .lib.json, file .lib đầy đủ do open_pdks
# build; cách chuẩn để lấy là ciel (trước gọi là volare, của FOSSi Foundation): tải bản PDK sky130 đã build sẵn, chỉ thư
# viện sky130_fd_sc_hd.
#   1. venv <CIEL_DIR>/.venv + pip install ciel;
#   2. ciel fetch sky130 <VERSION> -l sky130_fd_sc_hd vào <CIEL_DIR> (VERSION mặc định: bản mới nhất của ls-remote);
#   3. chép 2 corner sign-off chuẩn (như OpenLane): ss_100C_1v60 (setup) và ff_n40C_1v95 (hold) vào
#      <ORFS>/flow/platforms/sky130hd/lib/, ghi nguồn vào CORNERS_SOURCE.txt cạnh đó.
# Flow kiểm cả setup và hold ở mọi corner. Macro SRAM efabless chỉ có .lib TT: ở corner ss/ff macro vẫn dùng TT.
#
# Cách dùng:
#   scripts/setup-sky130-corners.sh [--version <hash open_pdks>] [--orfs ~/tools/OpenROAD-flow-scripts] [--ciel ~/tools/ciel]
# Cần mạng tới pypi.org, fossi-foundation.github.io và github.com (release asset). Gỡ: xoá 2 file .lib vừa chép.
set -euo pipefail

ORFS="$HOME/tools/OpenROAD-flow-scripts" CIEL_DIR="$HOME/tools/ciel" VERSION=""
CORNERS=(ss_100C_1v60 ff_n40C_1v95)
while [ $# -gt 0 ]; do
    case "$1" in
        --version) VERSION="$2"; shift 2 ;;
        --orfs) ORFS="$2"; shift 2 ;;
        --ciel) CIEL_DIR="$2"; shift 2 ;;
        -h|--help) sed -n '2,19p' "$0"; exit 0 ;;
        *) echo "tham số lạ: $1" >&2; exit 2 ;;
    esac
done
ORFS="$(realpath -m "$ORFS")" CIEL_DIR="$(realpath -m "$CIEL_DIR")"
LIBDIR="$ORFS/flow/platforms/sky130hd/lib"
[ -f "$LIBDIR/sky130_fd_sc_hd__tt_025C_1v80.lib" ] || { echo "LỖI: không thấy $LIBDIR/sky130_fd_sc_hd__tt_025C_1v80.lib" >&2; exit 1; }

mkdir -p "$CIEL_DIR"
if [ ! -x "$CIEL_DIR/.venv/bin/ciel" ]; then
    echo "== venv + ciel vào $CIEL_DIR/.venv"
    python3 -m venv "$CIEL_DIR/.venv"
    "$CIEL_DIR/.venv/bin/python" -m pip install -q --upgrade pip
    "$CIEL_DIR/.venv/bin/python" -m pip install -q ciel
fi
CIEL="$CIEL_DIR/.venv/bin/ciel"
echo "== $("$CIEL" --version | head -1)"

if [ -z "$VERSION" ]; then
    echo "== Các bản sky130 trên máy chủ ciel (5 dòng đầu):"
    "$CIEL" ls-remote --pdk-family sky130 --pdk-root "$CIEL_DIR" | head -5
    VERSION="$("$CIEL" ls-remote --pdk-family sky130 --pdk-root "$CIEL_DIR" | head -1 | awk '{print $1}')"
fi
[ -n "$VERSION" ] || { echo "LỖI: không lấy được VERSION từ ciel ls-remote" >&2; exit 1; }
echo "== ciel fetch sky130 $VERSION (chỉ sky130_fd_sc_hd)"
"$CIEL" fetch --pdk-family sky130 --pdk-root "$CIEL_DIR" -l sky130_fd_sc_hd "$VERSION"

SRC="$(find "$CIEL_DIR" -path "*$VERSION*/sky130A/libs.ref/sky130_fd_sc_hd/lib" -type d | head -1)"
[ -n "$SRC" ] || { echo "LỖI: không thấy thư mục sky130A/libs.ref/sky130_fd_sc_hd/lib của bản $VERSION trong $CIEL_DIR" >&2; exit 1; }
{
    echo "# .lib corner chép bởi scripts/setup-sky130-corners.sh, $(date -u +%Y-%m-%dT%H:%MZ)"
    echo "# ciel $("$CIEL" --version | head -1 | awk '{print $2}'), open_pdks $VERSION, nguồn $SRC"
} > "$LIBDIR/CORNERS_SOURCE.txt"
for c in "${CORNERS[@]}"; do
    f="sky130_fd_sc_hd__${c}.lib"
    [ -f "$SRC/$f" ] || { echo "LỖI: bản $VERSION không có $SRC/$f" >&2; exit 1; }
    grep -q "library *( *\"\?sky130_fd_sc_hd__${c}\"\? *)" "$SRC/$f" || { echo "LỖI: $f không bắt đầu bằng library(sky130_fd_sc_hd__${c})" >&2; exit 1; }
    cp "$SRC/$f" "$LIBDIR/$f"
    echo "$f  $(sha256sum "$LIBDIR/$f" | cut -c1-16)  $(du -h "$LIBDIR/$f" | cut -f1)" | tee -a "$LIBDIR/CORNERS_SOURCE.txt"
done
echo "== Xong. Corner STA flow sẽ chạy: tt, tt_ocv10, ${CORNERS[*]}"
echo "CORNERS_OK"
