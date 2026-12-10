#!/usr/bin/env bash
# sdcard_write.sh - ghi ảnh firmware (board/sdcard.bin của lệnh board, soc.boot: sdcard) lên thẻ microSD, dạng thô
# từ sector <sector> (soc.sd_sector, mặc định 64), để boot ROM của SoC đọc qua SPI.
#   scripts/sdcard_write.sh <sdcard.bin> <thiết bị, ví dụ /dev/sdb hoặc /dev/mmcblk0> [<sector>]
# Ghi vào vùng trống trước phân vùng đầu (thẻ định dạng sẵn có phân vùng đầu ở sector 2048 hoặc 8192), nên không đụng
# tới FAT/exFAT của thẻ. Script từ chối nếu: thiết bị không phải ổ rời (removable/USB/MMC), có phân vùng đang mount,
# hoặc ảnh chồng lên phân vùng đầu. Hỏi xác nhận trước khi ghi. Cần sudo cho dd.
set -euo pipefail
img=${1:?thiếu file ảnh (board/sdcard.bin)}
dev=${2:?thiếu thiết bị thẻ (ví dụ /dev/sdb)}
sector=${3:-64}
[ -f "$img" ] || { echo "LỖI: không có $img"; exit 1; }
[ -b "$dev" ] || { echo "LỖI: $dev không phải block device"; exit 1; }
name=$(basename "$dev")
[ -e "/sys/block/$name" ] || { echo "LỖI: $dev là phân vùng; đưa thiết bị cả thẻ (ví dụ /dev/sdb, không phải /dev/sdb1)"; exit 1; }
rm=$(cat "/sys/block/$name/removable")
tran=$(lsblk -dno TRAN "$dev" 2>/dev/null || true)
case "$name" in mmcblk*) tran=mmc ;; esac
# Chỉ nhận thiết bị báo removable (đầu đọc thẻ USB) hoặc khe MMC; ổ USB cố định (SSD/HDD gắn ngoài, removable=0) bị
# từ chối (10/12/2026: máy head có ổ SSD USB chứa ~/tools với TRAN=usb, RM=0).
if [ "$rm" != 1 ] && [ "$tran" != mmc ]; then
    echo "LỖI: $dev không phải thẻ nhớ / ổ rời (removable=$rm, transport=${tran:-?}): từ chối ghi để tránh ghi nhầm ổ"; exit 1
fi
if lsblk -no MOUNTPOINTS "$dev" 2>/dev/null | grep -q .; then
    echo "LỖI: $dev có phân vùng đang mount; umount trước:"; lsblk -o NAME,SIZE,MOUNTPOINTS "$dev"; exit 1
fi
bytes=$(stat -c %s "$img")
nsec=$(( (bytes + 511) / 512 ))
end=$(( sector + nsec ))
if [ "$sector" -lt 1 ]; then echo "LỖI: sector phải >= 1 (sector 0 là MBR)"; exit 1; fi
# Sector đầu của phân vùng đầu, đọc thẳng bảng phân vùng (MBR, hoặc GPT khi MBR là bảo vệ 0xEE). In "gpt <n>" hoặc
# "mbr <n>"; "none" nếu thẻ chưa có bảng phân vùng.
first=$(sudo dd if="$dev" bs=512 count=34 status=none | python3 -c '
import struct, sys
d = sys.stdin.buffer.read()
if d[510:512] != b"\x55\xaa": print("none"); sys.exit()
ent = [struct.unpack_from("<4xB3xII", d, 446 + 16 * i) for i in range(4)]
if any(t == 0xEE for t, _, _ in ent) and d[512:520] == b"EFI PART":
    lba, n, size = struct.unpack_from("<72xQIIL", d, 512)[:3]
    st = [struct.unpack_from("<32xQ", d, lba * 512 + i * size)[0] for i in range(min(n, (len(d) - lba * 512) // size))]
    st = [x for x in st if x]
    print("gpt", min(st) if st else 34)
else:
    st = [s for t, s, c in ent if t and c]
    print("mbr", min(st)) if st else print("none")')
kind=${first%% *}; first=${first#* }
[ "$kind" = none ] && first=""
if [ "$kind" = gpt ] && [ "$sector" -lt 34 ]; then
    echo "LỖI: thẻ dùng GPT, sector 1..33 là bảng GPT; chọn soc.sd_sector >= 34"; exit 1
fi
if [ -n "$first" ] && [ "$end" -gt "$first" ]; then
    echo "LỖI: ảnh sector $sector..$((end - 1)) chồng lên phân vùng đầu (bắt đầu sector $first)"; exit 1
fi
lsblk -o NAME,SIZE,MODEL,TRAN,RM "$dev"
echo "Ghi $img ($bytes byte, $nsec sector) vào $dev từ sector $sector (phân vùng đầu: ${first:-không có})."
read -r -p "Gõ YES để ghi: " ok
[ "$ok" = YES ] || { echo "Huỷ."; exit 1; }
sudo dd if="$img" of="$dev" bs=512 seek="$sector" conv=fsync,notrunc status=none
sudo dd if="$dev" bs=512 skip="$sector" count="$nsec" status=none | head -c "$bytes" | cmp - "$img" \
    && echo "OK: đã ghi và đọc lại khớp ($bytes byte). Rút thẻ, cắm vào Pmod MicroSD ở cổng JD, bấm RESET trên board." \
    || { echo "LỖI: đọc lại không khớp"; exit 1; }
