# Máy head của người quản lý (Bazzite)

Cấu hình riêng của máy chạy repo này hằng ngày. Người khác làm theo [install.md](install.md) thì không cần file này;
máy khác cách làm có thể khác (ví dụ vẫn dựng Chipyard, không dùng ổ ngoài).

## Máy

- OS `ghcr.io/ublue-os/bazzite-dx-nvidia:stable`. User `dingus`, home `/var/home/dingus` (`/home` là symlink: mount phải
  dùng `realpath`). IP LAN đổi theo mạng; `THIS_MACHINE` tự dò.
- 20 CPU, 23 GB RAM (dưới 32 GB khuyến nghị nhưng đủ), 1 GPU NVIDIA. Ổ trong NVMe 475 GB, còn khoảng 196 GB trống ở
  `/var/home` (08/12/2026).
- Đã xong [install.md](install.md) bước 1–11: docker không sudo, sshd, SSH không mật khẩu, linger, Miniforge
  `~/miniforge3`, `chia_env` (Python 3.10.19, Ray 2.54.0, `chialoops` 2.0.1, `PYTHONNOUSERSITE=1`). Lệnh `chia`,
  `chia-up-blocks.py`, `flow/run.py` phải chạy trong `chia_env` (env `base` không có `chia`).
- `~/CHIA-workflow` là bản `git clone`, cập nhật bằng `git pull`. Người dùng **không `git push` được** (GitHub đăng nhập
  bằng Google): muốn đưa file từ máy lên repo thì dùng GitHub web, `gh auth login`, hoặc dán nội dung cho Claude.
- Lưu trữ cũ ở `~/archive/` (nếu còn): fork RISCVTutorial (Chipyard 1.10.0, bundle + patch của `minsoc-fmax`, checkpoint
  Vivado), ORFS `minsoc_*`, repo cũ. Chưa có máy remote nào.

## Không dùng Chipyard (từ 08/12/2026)

`~/.bashrc` có `export CHIA_NO_CHIPYARD=1`, nên `chia-up-blocks.py` luôn chạy chế độ `--no-chipyard`
([cluster-blocks.md](cluster-blocks.md) mục 7): khối `sim` chạy image `chia-litex` (Verilator 5.020), không mount hay
`source` gì của Chipyard. Chipyard (`~/tools/chipyard`, 27 GB) và cache JVM (`~/chia_cache/jvm`, cả thư mục `~/chia_cache`) đã xoá; chế độ này không tạo lại chúng. Muốn dùng lại
Chipyard (flow `fpga/` của Chipyard, các nhánh `project/*` cũ) thì dựng lại theo [install.md](install.md) bước 6 và bỏ
biến này.

## `~/tools` trên ổ USB

`~/tools` nằm trên ổ USB 128 GB (USB 3, 5 Gbps, driver `uas`), format ext4 nhãn `PORTABLE`, UUID
`5208823d-ca34-4b0d-9ae0-df8959d39699`. Hai dòng cuối `/etc/fstab`:

```
UUID=5208823d-ca34-4b0d-9ae0-df8959d39699 /var/mnt/portable ext4 defaults,nofail,noatime,x-systemd.device-timeout=5s 0 2
/var/mnt/portable/tools /var/home/dingus/tools none bind,nofail,x-systemd.requires-mounts-for=/var/mnt/portable 0 0
```

Ổ mount vào `/var/mnt/portable`, thư mục `tools` trên ổ bind vào đúng `/var/home/dingus/tools`. Đường dẫn không đổi so
với lúc cài, nên `settings64.sh` của Vivado và venv của LiteX (ghi cứng đường dẫn tuyệt đối) vẫn chạy, config không sửa gì.
Không dùng symlink vì lý do đó.

| Thư mục | Cỡ | Khối dùng |
|---|---|---|
| `Xilinx/2025.1/` | 59 GB | vivado (mount chỉ đọc) |
| `OpenROAD-flow-scripts/` | 1,9 GB | asic |
| `litex/` (tag 2026.08) | 0,9 GB | litex, vivado (chỉ đọc) |
| `ciel/` | 0,8 GB | PDK cho `setup-sky130-corners.sh` |
| `sram_lib/` | 25 MB | thư viện macro SRAM (`asic.macro_lib`, đọc trên head) |

Chép bằng `sudo rsync -aHAX` (giữ chủ sở hữu, quyền, nhãn SELinux): 65 GB trong 11 phút 37 giây (khoảng 93 MB/s). Ổ còn
khoảng 50 GB trống. Flow ghi file lớn vào `~/chia_demo` trên ổ trong; ORFS ghi vào `WORK_HOME` trong thư mục chạy; ổ USB
gần như chỉ bị đọc.

Lưu ý khi dùng:

- Máy chỉ tự mount lúc boot (`nofail`: không cắm ổ thì vẫn boot, chờ thêm 5 giây). Cắm ổ sau khi boot thì mount tay:

  ```bash
  sudo mount /var/mnt/portable && sudo mount /var/home/dingus/tools && ls ~/tools
  ```

- Bật cluster khi ổ chưa mount thì `~/tools` trống và `chia-up-blocks.py` báo lỗi ngay (thiếu `settings64.sh`,
  `LITEX_TAG`). Container đã chạy không tự thấy ổ cắm sau: `--down` rồi bật lại.
- Rút ổ: tắt cluster trước, rồi unmount. Rút khi đang chạy job thì job hỏng; rút khi chưa unmount có thể phải
  `sudo fsck.ext4` khi cắm lại.

  ```bash
  cd ~/CHIA-workflow && python scripts/chia-up-blocks.py --down
  ```

  ```bash
  sudo umount /var/home/dingus/tools && sudo umount /var/mnt/portable
  ```

## Board Arty A7-100T (từ 09/12/2026)

Board Arty A7 Rev E (`PB200-319`, Artix-7 100T CSG324, flash `S25FL128SAG`) cắm qua micro-USB (J10): FTDI `0403:6010`,
cáp Digilent serial `210319B7C678A`, `/dev/ttyUSB0` (JTAG) và `/dev/ttyUSB1` (UART). Đã làm một lần:

- udev rule của Vivado: `sudo ./install_drivers` trong `~/tools/Xilinx/2025.1/data/xicom/cable_drivers/lin64/install_script/install_drivers`
  (ghi `/etc/udev/rules.d/52-xilinx-{digilent-usb,ftdi-usb,pcusb}.rules`), `sudo udevadm control --reload-rules && sudo
  udevadm trigger`, rút cắm lại cáp.
- User đã ở nhóm `dialout`. `pip install pyserial` trong `chia_env` (cho `scripts/board_uart.py`).

Vivado chạy thẳng trên Bazzite (không cần container) để nạp: `source ~/tools/Xilinx/2025.1/Vivado/settings64.sh`, rồi
lệnh `nạp:` mà `flow/run.py <project> board` in ra. Build bitstream vẫn chạy trên cluster (`--fpga --litex`). Chạy thật
09/12/2026 với `litex-soc-mini`: nạp flash 20 s, UART PASS.

## Kiểm chứng 08/12/2026 (chạy thật, sau khi chuyển ổ và bỏ Chipyard)

- `chia-up-blocks.py --fpga --asic --litex`: 6 khối lên, khối `sim` chạy `chia-litex:latest`, header ghi
  `CHIPYARD_FORK=(không dùng, --no-chipyard)`.
- `blocks_smoke.py`: `[sim]` Verilator 5.020 trong `/usr/local/bin`, bỏ qua build; `vivado v2025.1` (từ ổ USB);
  `yosys 0.68`, `flow_writable: True`; `KẾT QUẢ: OK`.
- `flow/run.py projects/demo-alu/NoCG baseline --fpga-period 5.3` (`baseline-20261208-203912`): `KẾT QUẢ: OK`. Sim: lint
  sạch, PASS, 51/55 bin, line 15/16, toggle 62/62, branch 8/8 (trùng số bản Verilator 5.022 của Chipyard); binary build ở
  khối `sim` chạy được ở `chia-verilator-run`. FPGA 188,68 MHz: LUT 141, FF 139, WNS 0,588 ns, GLS PASS. ASIC: 3077,95 µm²
  (trùng baseline cũ), 356 cell, STA tt setup 6,815 ns, DRC 0, LVS khớp, GLS ASIC PASS.
- `demo-alu/CG` (`baseline-20261208-204445`): `KẾT QUẢ: OK`. Sim 51/57 bin, line 14/15, toggle 68/69, branch 8/10; FPGA
  latch LUT 142, WNS 0,0 ns, 2 critical TIMING-14 (đã biết, như trước); ASIC 2975,35 µm² (trùng baseline cũ), GLS PASS.
- `litex-soc-mini` (`baseline-20261208-204854`): `KẾT QUẢ: OK`, khoảng 1 giờ 2 phút (LVS 39 phút là bước dài nhất).
  FPGA (LUT 1 638, FF 1 428, WNS 0,874 ns, P động 16,486 mW) và ASIC (738 586 µm², STA tt 1,952 / tt + OCV 1,171 ns, DRC 0,
  LVS khớp, GLS PASS) trùng baseline 06/12 (`baseline-20261206-113426`, Verilator 5.022; thư mục đã xoá khi dọn `~/chia_demo` cùng ngày, số còn trong `projects/litex-soc-mini/REPORT.md`). **Coverage Sim khác:** line
  853/961, branch 664/838 so với 665/961, 622/838 lúc trước; code project và flow không đổi giữa hai lần, số chu kỳ (357 846),
  ký tự UART (98), 389 cảnh báo lint giống hệt nhau, nên khác biệt là do cách Verilator 5.020 và 5.022 (bản conda-forge của
  Chipyard) đếm coverage, không phải do hành vi mô phỏng. Từ 08/12/2026 chỉ so coverage với các lần chạy cùng bản 5.020.
