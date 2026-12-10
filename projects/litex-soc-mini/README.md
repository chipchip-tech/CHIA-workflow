# litex-soc-mini: SoC LiteX nhỏ, boot từ thẻ SD, đủ 4 bước

Bản thu nhỏ của `projects/litex-soc/` để chạy được đủ gen → Sim → FPGA → ASIC (GLS và ORFS trong thời gian hợp lý), và
làm nền cho agent SoC (agent sửa firmware ở bước Sim, cấu hình SoC ở FPGA/ASIC; xem mục Agent).

## Cấu hình

| Thành phần | Giá trị |
|---|---|
| CPU | VexRiscv `minimal` (RV32I, không cache, không MUL/DIV) |
| ROM | 1 KiB ở `0x0`, chỉ chứa boot ROM (`flow/kit/soc/boot/boot_sd.S`, 836 byte) |
| Thẻ microSD | ngoài chip, chế độ SPI qua SPIMaster của LiteX (`add_spi_sdcard`, CSR); SCK 400 kHz lúc khởi động thẻ, 12,5 MHz lúc đọc; ảnh firmware dạng thô từ sector 64 |
| SRAM | 4 KiB ở `0x10000000`: firmware (code + dữ liệu), `.bss`, stack |
| Bus | Wishbone 32 bit (mặc định LiteX), CSR ở `0xf0000000` |
| Ngoại vi | ctrl, UART 1 Mbaud, timer0, SPI thẻ SD; không identifier, không DRAM |
| Cổng | `clk`, `rst`, `serial_tx`, `serial_rx`, `spisdcard_cs_n`, `spisdcard_clk`, `spisdcard_mosi`, `spisdcard_miso`; clock 10 ns cho cả Sim, FPGA, ASIC |

Boot (`soc.boot: sdcard`, từ 09/12/2026, người dùng chốt bỏ SPI flash khỏi SoC): boot ROM khởi động thẻ theo chuẩn SD
chế độ SPI (CMD0, CMD8, ACMD41, CMD58, CMD16), đọc ảnh bằng CMD17 từ sector 64 (cùng định dạng ảnh flash dưới đây) vào
SRAM rồi nhảy tới; lỗi in `BOOT FAIL <bước>` (mã ở `flow/README.md`). Lý do đổi: đổi firmware trên board chỉ cần ghi
lại thẻ (`scripts/sdcard_write.sh`) và bấm RESET, không build lại bitstream hay `.mcs`. Flash của board chỉ còn giữ
bitstream. Testbench có model thẻ SD (`rtl/litex_soc_sdcard.init`). Đoạn dưới là cách boot cũ từ SPI flash (04/12 đến
09/12/2026; số đo của cách này còn trong lịch sử git của REPORT.md).

Boot (`soc.boot: spiflash`, từ 04/12/2026): boot ROM đọc ảnh ở offset 0 của flash (word 0 magic `CHIA`, word 1 số
byte, rồi `fw.bin`), chép vào đầu SRAM rồi nhảy tới đó; sai magic hoặc ảnh lớn hơn SRAM thì in `BOOT FAIL` và đứng.
Firmware link vào SRAM (`linker_sram.ld`). Testbench do flow sinh có model SPI flash (chế độ 0, lệnh `0x03`/`0x0B`)
đọc `rtl/litex_soc_flash.init`. Firmware nằm ngoài chip nên đổi firmware không đổi phần cứng: ASIC không phải đo
lại; FPGA đo lại (75 s) vì công suất SAIF và GLS chạy firmware. Trước 04/12/2026 firmware nằm trong ROM 8 KiB, ROM tổng hợp thành logic và là đường critical của ASIC.

Firmware: `flow/kit/soc/fw/` (`main.c`, `Makefile`, `linker.ld`, `linker_sram.ld`; project tự đặt `soc/fw/` thì dùng
bản đó). `main.c` tự định nghĩa `litex_startup_init` và `isr` (bản của libbase kéo theo `printf` và driver UART dùng
ngắt, khoảng 2,5 KiB): firmware còn 1 288 byte, `.bss` 256 byte. In
`cpu test: ok` (xorshift32 1000 bước), `sram test: ok` (ghi/đọc word và byte), `timer test: ok` (đếm lùi, cờ zero),
rồi `CHIA FW DONE`. Gate Sim: đủ 3 dòng kiểm + `RESULT: PASS`, không có `test: FAIL`, trong `max_cycles` 500 000.

## Pha

| Bước | Khối | Việc |
|---|---|---|
| gen | litex | LiteX dựng SoC, biên dịch thư viện phần mềm (không BIOS), make firmware → ảnh flash `rtl/litex_soc_flash.init`, make boot ROM → ROM, Verilog + `.init` vào `rtl/` |
| sim | chipyard → verilator | lint, Verilator, testbench UART tới `CHIA FW DONE`; coverage line/branch toàn SoC |
| fpga | vivado | out-of-context `xc7a100tcsg324-1`, 100 MHz, SAIF + GLS bằng testbench UART trên netlist |
| asic | asic (GLS ở chipyard) | ORFS sky130hd, boot ROM thành logic, SRAM là 2 macro OpenRAM (mục dưới), utilization 40 %, density 0,5, mỗi bước make tối đa 8 giờ; DRC (deck precheck) ‖ LVS (macro hộp đen) ‖ STA ‖ GLS |

## Macro SRAM ở ASIC

Từ 03/12/2026 (DRC deck precheck là mặc định của SoC LiteX). Từ 04/12/2026 `asic.sram_macro:
sky130_sram_2kbyte_1rw1r_32x512_8`: SRAM 4 KiB ghép từ 2 macro 2 KiB (trước đó 1 macro `sky130_sram_1kbyte_1rw1r_32x256_8`
cho SRAM 1 KiB). Thư viện efabless chỉ có macro 32 bit cỡ 1 KiB (479,8 × 397,5 µm) và 2 KiB (683,1 × 416,5 µm); 2 macro
2 KiB nhỏ hơn 4 macro 1 KiB. Chỉ nhánh ASIC đổi;
Sim và FPGA giữ SRAM hành vi. Cơ chế chung nằm ở `flow/macro.py` (mục SoC của `flow/README.md`):

- gen tách khối SRAM của LiteX ra `rtl/litex_soc_sram.v`; ASIC thay file này bằng wrapper `asic/litex_soc_sram_macro.v`
  gọi 2 macro theo bank (bit địa chỉ cao chọn bank, chỉ bank được chọn bật `csb0`, chọn bank chốt một chu kỳ để lấy
  dữ liệu đọc; cổng 1 tắt). Halo 20 µm.
- DRC: deck precheck `sky130A_mr.drc` của efabless (FEOL + BEOL), bỏ vi phạm nằm trong macro (đếm riêng), sửa lỗi m3.6
  ở chân `rst` bằng cách chép hình pin top sang lớp vẽ trước khi kiểm.
- LVS: macro là hộp đen (chỉ kiểm dây nối vào chân). GLS ASIC dùng model Verilog của macro.

Thư viện trên máy driver (đã có từ bước kiểm macro):

```
~/tools/sram_lib/
  decks/sky130A_mr.drc                    # efabless/mpw_precheck
  sky130_sram_1kbyte_1rw1r_32x256_8/      # efabless/sky130_sram_macros (cấu hình trước 04/12/2026)
    sky130_sram_1kbyte_1rw1r_32x256_8.gds .lef .v _TT_1p8V_25C.lib
  sky130_sram_2kbyte_1rw1r_32x512_8/      # efabless/sky130_sram_macros (từ 04/12/2026)
    sky130_sram_2kbyte_1rw1r_32x512_8.gds .lef .v _TT_1p8V_25C.lib
```

## Lệnh

```bash
python scripts/chia-up-blocks.py --fpga --asic --litex
```

Từ 06/12/2026 STA chỉ chạy tt và tt + OCV (`asic.sta_lib_corners` mặc định `false`). Khi cần lại corner ss/ff: đặt
`sta_lib_corners: true` trong `asic` của `project.yaml` và chạy một lần (thêm 2 `.lib` vào ORFS trên host):

```bash
scripts/setup-sky130-corners.sh
```

```bash
python flow/run.py projects/litex-soc-mini baseline
```

```bash
python flow/run.py projects/litex-soc-mini agent --rounds 1
```

Đưa lên board Arty A7-100T (bitstream + `.mcs` chỉ có bitstream, `sdcard.bin` cho thẻ; nạp, ghi thẻ và nghe UART
trên máy cắm board). Module Pmod MicroSD cắm cổng JD (hàng trên, JD1–JD6). Từ 10/12/2026 (người dùng chốt) nạp qua JTAG,
mất khi tắt nguồn: bật lại thì FPGA nạp thứ đang có trong flash (không xoá flash). Muốn board tự chạy bản này khi bật
nguồn thì thay bằng `program_flash.tcl -tclargs out/fpga_top.mcs`. Hai cách chạy cùng một bitstream nên kết quả như
nhau.

```bash
python flow/run.py projects/litex-soc-mini board
```

```bash
vivado -mode batch -nojournal -source program_jtag.tcl -tclargs out/fpga_top.bit
```

```bash
scripts/sdcard_write.sh <run_dir>/board/sdcard.bin /dev/sdX 64
```

```bash
python scripts/board_uart.py projects/litex-soc-mini --port /dev/ttyUSB1
```

## Agent

Khai báo trong `project.yaml` (`agent`):

- `fw_keep: [cpu_test, sram_test, timer_test, uart_rx_test]`: Sim chỉ được thêm phép kiểm vào firmware, bốn hàm này giữ nguyên và
  `report(...)` của chúng phải chạy trước `CHIA FW DONE`. Judge: line/branch coverage toàn SoC.
- `soc_knobs: {cpu_variant: [minimal, lite, standard]}`: FPGA/ASIC được đổi biến thể VexRiscv qua `soc/knobs.json`,
  ngoài `build.tcl`/`config.mk`. Đổi knob thì gen lại và qua gate Sim trước khi đo.
- Firmware nằm trên thẻ SD (trước 09/12/2026: SPI flash), ngoài chip: Sim nhận firmware mới không làm ASIC phải đo lại. Từ 05/12/2026 SAIF của
  FPGA chạy tải cố định `soc/power_fw` (bản chép firmware lúc baseline) nên FPGA cũng không đo lại; baseline trước ngày
  này không có tải đó thì FPGA mở bằng `fpga-r0` (75 s). Giới hạn của agent Sim: firmware + `.bss` + stack vừa SRAM 4 KiB.

Thời gian (đo 04/12/2026): mỗi vòng Sim khoảng 8 s đo + Claude 4–7 phút, mỗi vòng FPGA khoảng 80 s, mỗi vòng ASIC khoảng
50 phút (route 17–19 phút, LVS 25–29 phút). `--rounds 2` khoảng 110 phút.

Báo cáo số liệu cho slide: `REPORT.md`.

## Việc tiếp theo

- Thẻ microSD dùng cho board: định dạng thường (FAT/exFAT, phân vùng đầu từ sector 2048). Thẻ từng ghi ảnh boot thô cho
  board nhúng có thể có phân vùng đầu bắt đầu ở sector 34: `sdcard_write.sh` từ chối vì chồng lên sector 64..66. Sửa
  (xoá sạch thẻ): `sudo wipefs -a /dev/sdX`, `echo 'start=2048, type=c' | sudo sfdisk /dev/sdX`,
  `sudo mkfs.vfat -F 32 /dev/sdX1`, rồi ghi lại.

- **Board Arty A7-100T: xong, chạy thật trên board 09/12/2026** (xem Trạng thái). Board: Arty A7 `PB200-319` Rev E,
  Artix-7 100T CSG324, flash IC3 `S25FL128SAG` (JEDEC ID 01 20 18; part mặc định của `program_flash.tcl` đúng), jumper
  MODE (JP1) cắm. Máy cắm board cần: udev rule của Vivado (`install_drivers`), nhóm `dialout`, `pyserial` trong
  `chia_env`, Vivado chạy trên host (`docs/head-bazzite.md`).

## Trạng thái

- 10/12/2026 17:04, **agent `--rounds 2` với boot thẻ SD chạy thật** (`agent-20261210-170434`, `KẾT QUẢ: OK`, 124,2
  phút), lần đầu có gate `agent.fw_cycles_ratio` (giới hạn 2 049 873 chu kỳ). sim-r1 loại (`exc test: FAIL` do MSIP nối
  cứng 0, và 2 331 240 chu kỳ vượt giới hạn), sim-r2 nhận (line 801 → 828, branch 657 → 746, 1 853 944 chu kỳ, firmware
  2 448 byte). fpga-r1 nhận (WNS 0,652 → 0,725 ns, P động SAIF −0,7 %, LUT +2,3 %), fpga-r2 loại theo luật đổi chác (WNS
  −0,8 % chu kỳ); mỗi vòng FPGA khoảng 16 phút, GLS PASS. asic-r1/r2 nhận (`CORE_UTILIZATION` 40 → 55 → 65,
  `CTS_BUF_LIST` buffer nhỏ): die −38,4 %, cell −1,5 %, công suất +3,0 %, STA tt + OCV setup 0,183 ns. `REPORT.md` mục 4–6.
- 10/12/2026 09:48, **baseline boot thẻ SD chạy thật** (`baseline-20261210-094859`, `KẾT QUẢ: OK`, 55,3 phút): firmware
  1 432 byte, ảnh 1 440 byte, boot ROM 848 byte; Sim PASS 1 366 582 chu kỳ (line 801/906, branch 657/804); FPGA LUT
  1 527, FF 1 377, WNS 0,652 / WHS 0,094 ns, P động SAIF 21,222 mW, GLS PASS (cả bước FPGA 84,6 s); ASIC cell 738 971
  µm², die 1 759 540 µm², util 42,23 %, setup tt 1,38 / tt + OCV 0,806 ns, P 37,269 mW, DRC/LVS/GLS đạt; LVS 30,4 phút.
- 10/12/2026 13:57, **`board` với boot thẻ SD chạy thật** (`board-20261210-135727`, `KẾT QUẢ: OK`, Vivado 83 s): LUT
  1 507, FF 1 404, WNS 1,366 / WHS 0,024 ns, slack SPI thẻ SD ra 2,103 / vào 3,159 ns, bitstream 606 147 byte, `.mcs`
  chỉ bitstream, `board/sdcard.bin` 1 440 byte, GLS vỏ board (model thẻ SD) PASS 6/6.
- 10/12/2026, **board thật boot từ thẻ SD PASS** (`board-20261210-135727`): nạp `.mcs` (chỉ bitstream) vào flash từ host
  (ID 01 20 18, DONE HIGH), ghi `sdcard.bin` lên thẻ microSD 8 GB ở sector 64 (`sdcard_write.sh`, đọc lại khớp 1 440
  byte), Pmod MicroSD ở JD, bấm RESET: `board_uart.py` ra `cpu test: ok`, `sram test: ok`, `timer test: ok`,
  `uart_rx test: ok`, `CHIA FW DONE`, `[uart] PASS`. Thẻ ban đầu có phân vùng đầu ở sector 34, phải phân vùng lại
  (Việc tiếp theo).
- 10/12/2026 11:44, agent `agent-20261210-114412` (`KẾT QUẢ: OK`, 129,7 phút): sim-r1, sim-r2 nhận (line 801 → 828,
  branch 657 → 757; firmware thêm alu/subword/csr/trap/periph/spi/irq/buserr, `buserr` chờ bus timeout 1 triệu chu kỳ);
  fpga-r1, fpga-r2 loại vì GLS FPGA lại dừng ở 600 s dù `project.yaml` đã 1800: `fpga/sim_cfg.tcl` do flow sinh lúc
  baseline (600) và agent dùng lại cây baseline. Đã sửa: task FPGA ghi lại `sim_timeout` theo cfg hiện hành trước khi
  chạy xsim. asic-r1/r2 nhận (`CORE_UTILIZATION` 40 → 55 → 65: die −38,4 %, cell −1,5 %, công suất +5,0 % so với
  baseline, STA tt + OCV setup 0,487 ns). FPGA chưa có số agent; phải chạy lại agent.
- 10/12/2026 10:46, agent `agent-20261210-104641`: cả 2 vòng FPGA hỏng, GLS FPGA (xsim trên netlist) hết 600 s sau dòng
  `irq test: ok` của lần boot thứ hai mà testbench không in `RESULT: FAIL timeout` (max_cycles 4 triệu). Xem file của lần
  chạy: không treo, chỉ chậm. Firmware agent (sim-r2, thêm csr/spi/mcsr/swirq test) cần 3 370 483 chu kỳ (Sim RTL PASS),
  xsim trên netlist chạy khoảng 3 500 chu kỳ/s (lần SAIF 1 366 584 chu kỳ hết 391 s), nên cần khoảng 960 s. Nâng
  `sim.gls_timeout_s` lên 1800; agent không so khoá `*timeout_s` với baseline nên baseline giữ nguyên. Lưu ý: số giây
  của bước FPGA trên trang status (84,6 s ở baseline) chỉ là phần impl; thanh timeline (khoảng 14 phút) mới gồm SAIF +
  GLS. Có lúc tôi đọc nhầm số 84,6 s thành cả bước và kết luận là treo.

- 09/12/2026, **boot từ thẻ SD** (thử trong sandbox, chưa chạy trên cluster, chưa lên board): gen OK (boot ROM 836 byte,
  firmware kit 1 488 byte, ảnh 1 496 byte = 3 sector), Sim PASS 1 368 294 chu kỳ với thẻ SDHC và SDSC (SPI flash:
  365 830; chênh lệch chủ yếu do khởi động thẻ ở 400 kHz, 2 lần boot). Không thẻ, sai magic, ảnh quá lớn ra `BOOT
  FAIL 2/9/A`; khởi động ở 12,5 MHz bị model thẻ báo FAIL; `tb_board.v` + vỏ SD trên RTL (Verilator) PASS;
  `scripts/sdcard_write.sh` thử trên loop device. `max_cycles` 2 → 4 triệu. Phải chạy lại baseline, agent, board; số
  của REPORT.md trước 10/12/2026 là của cách boot SPI flash (REPORT.md giờ chỉ còn bản boot thẻ SD).

- 09/12/2026 19:19, agent `--rounds 2` trên baseline 08/12 (`agent-20261209-191904`): **`KẾT QUẢ: OK`**, 106,9 phút,
  36 task, **không có vòng r0** (bản sửa `hw_sha` chạy đúng). sim-r1 loại (treo 2 triệu chu kỳ ở phép kiểm ngắt MSIP,
  RTL nối `softwareInterrupt` cứng 0), sim-r2 nhận (line 853 → 874, branch 664 → 775). fpga-r1 loại (P động +1,4 %),
  fpga-r2 loại theo luật đổi chác (WNS 0,874 → 1,277 ns nhưng P động +1,1 %). asic-r1/r2 nhận (`CORE_UTILIZATION`
  40 → 55 → 65: die −38,4 %, cell −1,6 %, công suất +1,8 %, STA tt + OCV setup 0,905 ns). Số liệu: `REPORT.md` bản trước 10/12 (lịch sử git) mục 13.
- 09/12/2026 13:51, chạy lại `board` sau khi `build.tcl` của kit được dùng chung cho project RTL (`board-20261209-135137`):
  `KẾT QUẢ: OK`, 84 s, trùng từng số lần 13:10. Nạp flash lại (20 s) và `board_uart.py`: PASS, cùng các dòng UART như dưới.
- 09/12/2026 13:10, **board thật chạy PASS**. `board` (`board-20261209-131004`): `KẾT QUẢ: OK`, số trùng lần 06/12 (LUT
  1 626, FF 1 455, WNS 1,123 / WHS 0,024 ns, SPI slack 2,191 / 3,434 ns, bitstream 718 855 byte, GLS vỏ board PASS 6/6).
  Nạp từ host bằng `program_flash.tcl` (Vivado 2025.1, cáp Digilent `210319B7C678A`): flash đọc ID Mfg 01, type 20,
  capacity 18; xoá + ghi + verify 20 s, `boot_hw_device` DONE HIGH. `board_uart.py --port /dev/ttyUSB1` sau khi bấm RESET:
  `CHIA firmware`, `cpu test: ok`, `sram test: ok`, `timer test: ok`, `RX?` (script trả `CHIA`), `uart_rx test: ok`,
  `CHIA FW DONE`, `[uart] PASS`. Boot từ SPI flash (STARTUPE2, đọc bỏ một word, SCK 12,5 MHz) và UART 1 Mbaud chạy đúng
  trên phần cứng.
- 06/12/2026 12:27, lệnh `board` lần đầu trên cluster (`board-20261206-122745`): **`KẾT QUẢ: OK`**, khoảng 3 phút.
  Vivado 2025.1 toàn chip với chân Arty: WNS 1,123 / WHS 0,024 ns (đường xấu nhất trong register file VexRiscv), LUT 1 626,
  FF 1 455 (+27 so với OOC: bộ đếm nhịp tim), methodology chỉ SYNTH-6 (Warning), 0 critical warning. SPI: CS → pad 5,809 ns
  (giới hạn 8, slack 2,191), pad MISO → flop 2,535 ns (giới hạn 6, slack 3,434). Bitstream nén 718 855 byte (0x0–0xAF77F),
  `write_cfgmem` nhận `fw.bin` ở 0x400000–0x40059F. GLS `tb_board.v` trên netlist sau route PASS (84 s). `check_timing`
  báo `partial_input_delay` (HIGH) ở `qspi_dq1`: chân này chỉ có ràng buộc max (pad → flop), không có min/hold. Hold ở đây do
  giao thức giữ (MISO lấy mẫu sau cạnh xuống SCK 4 chu kỳ sys); chưa thêm `set_min_delay` vì với cổng không clock Vivado tính cả
  trễ cây clock đích, dễ ra vi phạm hold giả. Chưa nạp board.
- 06/12/2026 11:34, baseline sau phần A của board (`baseline-20261206-113426`): **`KẾT QUẢ: OK`**, 44,8 phút. Sim PASS
  357 846 chu kỳ, FPGA WNS 0,874 ns, P động SAIF 16,486 mW, ASIC STA tt 1,952 / tt + OCV 1,171 ns, DRC/LVS sạch, GLS
  PASS. Bảng so với 05/12: `REPORT.md` bản trước 10/12 (lịch sử git) mục 10.
- 06/12/2026, chuẩn bị board (thử trong sandbox, **chưa chạy trên cluster**; ROM và bộ chia SCK đổi nên phải chạy lại
  baseline, số cũ không so trực tiếp): boot ROM đọc bỏ một word, ảnh firmware ở 4 MiB (`flash_offset`), SCK 25 → 12,5 MHz,
  `max_cycles` 1 → 2 triệu, `fail_patterns` thêm `BOOT FA`, chờ UART RX tối đa 4 triệu vòng (trước 5 000). Sim PASS 365 830
  chu kỳ (trước 268 578); vỏ board với `STARTUPE2` giả nuốt 3 cạnh SCK cũng PASS 365 830 chu kỳ, bỏ lần đọc bỏ thì FAIL.
- 05/12/2026 22:14, baseline với luật ss chỉ báo cáo (`baseline-20261205-221405`): **`KẾT QUẢ: OK`**, 43,3 phút, trùng
  từng số lần 21:06 (tất định). Trang status: ASIC "passed, not signed off" (ss setup −4,25 ns màu vàng).
- 05/12/2026 22:58, agent `--rounds 2` (`agent-20261205-225807`): **`KẾT QUẢ: OK`**, 136,4 phút.
  - sim-r1 nhận: firmware thêm 6 phép kiểm (`ctrl_csr`, `mem_hb`, `exc`, `irq`, `tmr_periodic`, `spiflash`), line
    665 → 685, branch 621 → 733, firmware 3 480 byte, 521 704 chu kỳ. sim-r2 loại: phép kiểm mới `misc` của agent in
    `FAIL 0x00000000` (fail pattern chặn đúng).
  - fpga-r1 nhận (`power_opt_design` + directive Explore), fpga-r2 nhận (`ExploreWithRemap`): WNS 0,79 → 1,221 ns, P động
    SAIF (tải cố định) 18,154 → 17,375 mW (−4,3 %), LUT 1 638 → 1 669 (+1,9 %), FF giữ 1 428. Từ nay số công suất chỉ
    phản ánh phần cứng.
  - asic-r1 nhận (`CORE_UTILIZATION` 40 → 55), asic-r2 nhận theo luật đổi chác (55 → 66): die 1 757 400 → 1 066 000 µm²
    (−39,3 %), cell −1,0 %, công suất +1,9 %. STA gate tt + OCV 1,32 → 1,076 ns, hold xấu nhất 0,124 ns; ss setup
    −4,25 → −5,175 ns (chỉ báo cáo, agent không bị chặn, đúng hệ quả đã nói trước khi chốt luật).
  - Lộ lỗi: fpga-r0 và asic-r0 vẫn đo lại (khoảng 46 phút) dù phần cứng không đổi, ra trùng từng số baseline. Nguyên
    nhân: LiteX ghi giờ gen ở 2 chỗ trong `litex_soc.v`, `hw_sha` mới bỏ dòng `// Date :`, còn sót
    `//  Auto-Generated by LiteX on`. Đã sửa (sandbox: gen 2 firmware khác nhau ra cùng hash, sửa 1 ký tự RTL thì khác).
- 05/12/2026 21:06, baseline đầu tiên sau rà soát (`baseline-20261205-210651`, 43,9 phút): gen (firmware 1 432 byte),
  Sim PASS 6/6 sau 264 180 chu kỳ (có reset giữa chừng và UART RX), FPGA OK (WNS 0,79 ns, LUT 1 638, FF 1 428, P động
  SAIF tải cố định 18,154 mW, GLS PASS), ASIC: route 8,4 phút, DRC precheck + mật độ sạch, LVS khớp (29,7 phút), GLS
  5 kiểu PASS, STA tt +1,89 / tt + OCV +1,32 / ff +2,95 ns, **ss_100C_1v60 setup −4,25 ns** (TNS −1 067 ns; đường dài
  nhất 8,1 ns ở tt thành 14,25 ns ở ss, chậm 1,76 lần), hold đạt cả 4 corner (ss +0,040 ns). `KẾT QUẢ: DỪNG ở
  asic_sta_ss_100C_1v60`. Người dùng chốt: gate setup là tt + OCV (và ff), ss chỉ báo cáo setup, hold ss vẫn là gate
  (`asic.sta_setup_report_only`, mặc định `ss_*`). Theo số này SoC chạy 100 MHz ở tt, khoảng 70 MHz ở ss. Phải chạy
  lại baseline với luật mới.
- 05/12/2026, rà soát theo chuẩn thiết kế, sửa trong code (thử trong sandbox, **chưa chạy trên cluster**, phải chạy lại
  baseline rồi agent):
  - Gen: CRG riêng, reset qua bộ đồng bộ 2 flop `chia_rst_sync.v` (thay CRG LiteX lấy mẫu `rst` qua 1 flop có init = 1).
  - Sim: test UART RX (`uart_rx_test`, testbench trả lời `RX?` bằng `CHIA`), reset giữa chừng sau ký tự UART thứ 8;
    `max_cycles` 500 000 → 1 000 000. Sandbox: firmware 1 488 byte, PASS sau 268 578 chu kỳ (trước 168 365); ca âm gửi
    sai byte ra `uart_rx test: FAIL 0x00000342`.
  - FPGA: SAIF chạy tải cố định `soc/power_fw`, GLS chạy firmware test (2 lần xsim).
  - ASIC: SDC false path `rst`, `serial_rx`, `serial_tx`; STA thêm corner ss/ff khi có `.lib`
    (`scripts/setup-sky130-corners.sh`); GLS 5 lần (toàn 0, toàn 1, 3 seed ngẫu nhiên); DRC thêm check mật độ kim loại
    của efabless. Sandbox: Yosys tổng hợp SoC ra cell sky130 tt (2 `dfstp` của bộ đồng bộ, 2 836 `dfxtp`, 2 macro), GLS
    PASS cả 5 kiểu giá trị đầu, mỗi lần khoảng 4 s; bỏ reset lúc khởi động thì lần toàn 0 treo (bắt được lỗi).
  - Đã kiểm từ kết quả cũ: STA của baseline và agent 04/12/2026 đều đọc SPEF (`parasitics=spef`).

- 01/12/2026: thử gen + Sim trong sandbox (LiteX 2026.08, GCC RISC-V 13.2, Verilator 5.020, không qua Ray): firmware
  4 912 byte (ROM 2 048 từ, phần lớn là `isr` của libbase), RTL `litex_soc.v` + `VexRiscv_Min.v`; Sim PASS 4/4,
  `CHIA FW DONE` sau 121 111 chu kỳ, 69 ký tự UART, 10,7 s cả build.
- 01/12/2026 15:32, baseline trên cluster (`KẾT QUẢ: DỪNG ở asic_route`):
  - gen 2,2 s (GCC 10.2 của image: firmware 4 904 byte). Sim PASS 4/4, lint không lỗi (284 cảnh báo), coverage
    line 520/825, branch 517/738.
  - FPGA OOC 100 MHz 78 s: LUT 1 305, FF 1 190, WNS 0,617 / WHS 0,038 ns (Fmax ước lượng 106,6 MHz), P động SAIF
    23,97 mW (tổng 108,1 mW, net khớp 69 %), methodology critical 0, GLS PASS 4/4.
  - ASIC: synth 42 s, floorplan 40 s, place 58 s, CTS 18 s; route hết 3 600 s ở vòng detailed route thứ 3 (vi phạm
    37 045 → 33 693 → 12 903, phần lớn short và spacing trên met1). Giữ nguyên cấu hình, chỉ thêm
    `asic.stage_timeout_s` 28 800 (8 giờ mỗi bước make).
- 01/12/2026 19:40, chạy lại (`baseline-20261201-194035`, `KẾT QUẢ: DỪNG ở asic_finish`): gen, Sim, FPGA trùng từng số lần
  trước (tất định). ASIC: synth 40 s, floorplan 39 s, place 56 s, CTS 18 s, route 11 112 s (3,1 giờ, peak 4,4 GB),
  finish 48 s ra GDS. 29 580 cell (10 831 flop, 1 932 buffer clock), cell 528 078 µm², die 1 159 080 µm² (util 45,9 %),
  setup WS 1,937 / hold WS 0,341 ns, P 99,6 mW, DRC router 0 nhưng **antenna 16 net** nên gate hỏng; DRC KLayout, LVS,
  STA, GLS chưa chạy. So với ASCON (5 464 cell, route 10 phút): gấp 5,4 lần cell mà route lâu gấp 18 lần.
  Antenna: sau global route sửa về 0 (581 → … → 0, chèn 236 diode); sau detailed route vòng sửa giảm 261 → 99 → 55 → 32
  → 14 rồi hết số vòng mặc định, còn 16 net. Đã thêm `MAX_REPAIR_ANTENNAS_ITER_DRT = 12` vào `config_extra`; chưa chạy lại.
  Global route (5 s) không overflow: usage met1 46,0 %, met2 51,3 %, met3 17,2 %, met4 29,7 %, wirelength 2,86 m. Detailed
  route chậm vì mật độ chân pin cục bộ (khối flop SRAM + mux), không phải thiếu track toàn die.
- 02/12/2026 07:32, chạy lại với `MAX_REPAIR_ANTENNAS_ITER_DRT = 12` (`baseline-20261202-073204`, **`KẾT QUẢ: OK`**,
  15 task, 271 phút): gen, Sim, FPGA trùng từng số. ASIC: route 14 574 s (4,05 giờ, thêm khoảng 58 phút cho các vòng
  sửa antenna), router DRC 0, antenna 0; finish 48 s, cell 528 173 µm², die 1 159 080 µm² (util 45,9 %), 29 580 cell,
  setup WS 1,908 / hold WS 0,341 ns, P 99,6 mW. Sign-off chạy song song: DRC KLayout sạch (435 s), LVS khớp (1 324 s,
  KLayout một luồng), STA tt setup 1,908 ns, tt + OCV 10 % setup 0,96 / hold 0,121 ns, GLS ASIC PASS (91 s).
- 02/12/2026: chọn hướng 1 để route nhanh hơn: quét `PLACE_DENSITY` 0,5 và 0,4 (util giữ 40, đủ gate), so với baseline
  0,65. Lệnh: `python flow/run.py projects/litex-soc-mini sweep asic --values 0.5,0.4`.
- 02/12/2026, sweep `PLACE_DENSITY` chạy thật (0,3, 0,4, 0,5; mọi điểm qua đủ gate: antenna 0, DRC KLayout sạch, LVS khớp,
  GLS ASIC PASS):

  | PLACE_DENSITY | Route | ASIC tổng | Vòng DRT | Cell µm² | Cell | Setup WS | STA tt+OCV setup | P mW |
  |---|---|---|---|---|---|---|---|---|
  | 0,65 (baseline) | 4,05 h | 4,47 h | 105 | 528 173 | 29 580 | 1,908 | 0,960 | 99,6 |
  | 0,5 | 1,79 h | 2,22 h | 42 | 532 108 | 30 010 | 1,397 | 0,341 | 101,9 |
  | 0,4 | 1,87 h | 2,30 h | 46 | 530 862 | 29 850 | 1,425 | 0,417 | 101,6 |
  | 0,3 | 1,85 h | 2,27 h | 46 | 530 862 | 29 850 | 1,425 | 0,417 | 101,6 |

  Die giữ 1 159 080 µm² (do `CORE_UTILIZATION`). Route nhanh gấp 2,2 lần, đổi lại cell +0,5–0,7 %, công suất +2 %, slack
  setup tt + OCV còn 0,34–0,42 ns (baseline 0,96). Điểm 0,3 và 0,4 ra trùng từng số: log `3_3_place_gp` của điểm 0,3 xác nhận
  OpenROAD tự nâng: `GPL-0302 Target density 0.3000 is too low ... Automatically adjusting to uniform density 0.4200`
  (timing-driven nâng tiếp lên 0,436, inflation 0,453). 0,4 cũng dưới 0,42 nên hai điểm chạy cùng một density; giá trị
  dưới 0,42 vô nghĩa với cấu hình này. Judge agent hiện tại sẽ loại cả ba
  điểm (cell và công suất kém hơn); route time chưa phải tiêu chí. Người dùng chọn 0,5: `asic.place_density: 0.5` trong
  `project.yaml`; cần chạy lại baseline để có mốc mới (chưa chạy).
- 02/12/2026, đề xuất thay SRAM bằng macro OpenRAM `sky130ram` (chưa làm). Chỉ thay được SRAM: không có macro ROM, ROM
  giữ dạng logic. Bản 32 bit 1 KiB nằm trong danh sách `BROKEN` của Makefile ORFS, còn dùng được `64x256_8` (2 KiB,
  64 bit, 419 463 µm²). Macro dựng với `-n` (không characterize, không DRC/LVS): `.lib` là số ước lượng; model Verilog đọc
  ở cạnh xuống và gán `dout = x` ở cạnh lên. Bước 0: DRC KLayout trên GDS macro một mình bằng deck của ORFS.
- 03/12/2026, bước 0 chạy thật (KLayout, `sky130hd.lydrc`, 34 s): GDS macro `64x256_8` một mình có **263 230 vi phạm**
  (m1.4 216 262, li.3 35 134, li.1 4 397, m3.2 2 871, m1.2 2 088, ct.2 780, via.2 779, via2.1a 520, m2.2 386, ct.4 11,
  li.5 2). Theo cell: khoảng 259 000 vi phạm nằm trong các mảng bitcell (`global_bitcell_array`, `bitcell_array*`,
  `replica_bitcell_array*`, `local_bitcell_array*`, `replica_column`). Bitcell OpenRAM dùng luật SRAM nới mà deck KLayout không có miễn trừ, và macro dựng với `-n` nên không ai ký
  DRC/LVS. Gate DRC không qua được nếu không đổi quy trình: dừng hướng macro OpenRAM, chờ người dùng quyết. DFFRAM có sẵn
  trong `designs/sky130hd` (chameleon `DFFRAM_4K` 1 090 × 1 389 µm, microwatt `RAM512` 1 584 × 987 µm) lớn hơn cả die
  hiện tại và không kèm CDL cho LVS.
- 03/12/2026: cân nhắc đổi PDK (nangate45, asap7 mất LVS và không sản xuất được; ihp-sg13g2 có SRAM thật của foundry
  nhưng vẫn 5 lớp route). Người dùng chốt **giữ sky130hd**, SRAM dạng flop, `PLACE_DENSITY` 0,5.
- 03/12/2026 13:43, baseline mới với density 0,5 (`baseline-20261203-134352`, **`KẾT QUẢ: OK`**, 15 task, 136 phút so với
  271 phút của baseline cũ): gen, Sim (121 103 chu kỳ), FPGA trùng số cũ. ASIC trùng từng số điểm 0,5 của sweep (tất
  định): route 6 427 s (1,79 giờ), router DRC 0, antenna 0, cell 532 108 µm², die 1 159 080 µm² (util 46,2 %), 30 010
  cell (10 831 flop, 2 030 buffer clock), setup WS 1,397 / hold WS 0,328 ns, P 101,9 mW. Sign-off: DRC KLayout sạch
  (431 s), LVS khớp (1 366 s), STA tt + OCV 10 % setup 0,341 / hold 0,131 ns, GLS ASIC PASS (88 s). Đây là mốc cho agent.
- 03/12/2026: agent cho SoC (`fw_keep`, `soc_knobs`) thử trong sandbox: gen + Sim thật, FPGA/ASIC/Claude giả, `KẾT QUẢ:
  OK` (chi tiết trong `flow/README.md`). Chưa chạy trên cluster.
- 03/12/2026, macro `sky130_sram_1kbyte_1rw1r_32x256_8` (repo `efabless/sky130_sram_macros`, 256 × 32 bit, đúng cỡ SRAM
  của SoC này, 479,8 × 397,5 µm), chạy thật trên máy, không ảnh hưởng job đang chạy:
  - DRC deck ORFS: 131 838 vi phạm (m1.4 120 966, li.1 8 524, li.3 2 082, ct.4 264, li.5 2), tất cả trong cell mảng
    bitcell. GDS có lớp `areaid.ce` (81/2) phủ đúng mảng. Năm luật này theo sách luật SkyWater chỉ áp dụng ngoài
    `areaid.ce`; deck ORFS không tách vùng nên báo nhầm.
  - DRC deck precheck của efabless (`sky130A_mr.drc` 2024.2.11_01.09, FEOL + BEOL + offgrid, `sram_exclude=false`):
    **0 vi phạm**, 35 s.
  - Cùng deck precheck trên GDS baseline `baseline-20261203-134352`: 1 vi phạm m3.6 ở chân `rst` (mép phải die): m3
    drawing chỉ là miếng đệm via 0,13 µm², hình pin 70/16 kéo ra mép mà không có drawing bên dưới. Deck ORFS không thấy vì
    gộp mọi datatype lớp 70 (`70/0-4,6-43,45-*`) trước khi tính diện tích. Deck ORFS còn đặt `FEOL = false`: gate DRC
    hiện chỉ kiểm kim loại và via. Sửa cùng ngày: project này đổi sang deck precheck và chép hình pin (mục Macro SRAM).
  - LVS macro bằng KLayout (deck `sky130.lylvs` của OpenRAM): không khớp. Thử trong sandbox (KLayout 0.28.16) gỡ được ba
    lỗi của cách chạy (netlist viết transistor dạng `X...`, deck trích trùng transistor trong `COREID`,
    `device_scaling(1000000)`), còn lỗi phân cấp (transistor bitcell trích ở cấp mảng, body nfet nối net `gnd` toàn cục).
    Log build của macro ghi Netgen `LVS matches` (Magic báo 10 lỗi DRC).
  - **Người dùng chốt: SoC có macro thì bỏ qua DRC/LVS bên trong macro, chỉ kiểm thiết kế của mình.** DRC loại phần bên
    trong macro, vẫn kiểm phần xung quanh và chỗ nối; LVS coi macro là hộp đen (chỉ kiểm dây nối vào chân). Đã áp dụng
    cho macro gắn tay (mục Macro SRAM); bước `mem` tự sinh macro bằng OpenRAM chưa làm.
- 03/12/2026 16:38, agent `--rounds 1` chạy thật trên cluster (`agent-20261203-163818`), **người dùng dừng giữa asic-r0**
  sau hơn 6 giờ (route vẫn đang giảm vi phạm nhưng còn vài giờ, sau đó còn asic-r1):
  - sim-r1 NHẬN: Claude (466 s) thêm `soc/fw/cov.c`, `cov.h`, gọi 8 phép kiểm mới sau 3 phép kiểm bắt buộc (giữ nguyên):
    ALU/nhánh, load/store byte/halfword trên SRAM và ROM, CSR, trap (`ecall`, truy cập lệch, `mret`), ngắt timer thật,
    timer chế độ lặp, mọi thanh ghi ctrl/UART. Line 520 → 558/825, branch 517 → 619/738. Firmware khoảng 7,5 KiB/8 KiB ROM.
    Gen + Sim mất 7 s.
  - fpga-r0 (tham chiếu, ROM mới): P động 25,2 mW (baseline 24,0). fpga-r1 NHẬN: `build.tcl` thêm `power_opt_design`
    chỉ cho BRAM và các directive Explore: WNS 0,617 → 1,07 ns, P động 25,2 → 23,3 mW, LUT 1 305 → 1 313. Không đổi knob.
  - asic-r0: synth 52 s, place 62 s, CTS 19 s, route trên 6 giờ (baseline 1,8 giờ). ROM là logic tổ hợp, firmware đầy
    hơn thì ROM to hơn và route lâu hơn: chi phí ASIC phụ thuộc kích thước firmware.
  - Sửa sau lần chạy: trang status ghi bước gen là "inside each round" (trước ghi "disabled"), bỏ "toggle None" khi
    toggle coverage tắt.
- 03/12/2026, macro SRAM ở nhánh ASIC (mục Macro SRAM), thử trong sandbox, **chưa chạy trên cluster**:
  - gen tách SRAM, Sim PASS sau 121 111 chu kỳ như trước; RTL + wrapper + model macro (Verilator) cũng PASS, cùng số chu
    kỳ.
  - `config.mk`, wrapper, `tapcell.tcl`, `pdn.tcl`, CDL hộp đen sinh đúng; baseline giả (task ASIC giả) `KẾT QUẢ: OK`.
  - DRC precheck trên GDS tổng hợp: lỗi m3.6 kiểu chân `rst` biến mất sau khi chép hình pin; vi phạm trong khung macro
    bị lọc.
  - LVS hộp đen (KLayout 0.28.16, deck `sky130hd.lylvs`, GDS tổng hợp có macro + dây nối từng chân): đúng thì khớp,
    chập hai net vào chân macro thì không khớp. Chân macro ghép theo tên.
  - Chưa thử được (sandbox không có OpenROAD): synth với `.lib` macro, floorplan (macro placement, PDN nối
    `vccd1`/`vssd1`, tapcell cắt row), route quanh macro, `write_cdl` với CDL hộp đen, GLS netlist thật. Cần baseline mới.
- 04/12/2026, baseline với macro (`baseline-20261204-072513`) chạy thật: gen, Sim, FPGA PASS (WNS 1,011 ns, LUT 1 297).
  ASIC: die 919,25 × 919,25 µm (845 000 µm², bản SRAM flop 1 159 080). Macro đặt bởi macro placer, kiểm bằng
  `flow/kit/asic/macro_report.tcl` trên `3_place.odb`: góc dưới trái (cách mép core 40,8 µm trái, 40,3 µm dưới), hướng
  R180, LOCKED; chân cổng 0 (`din0`, `dout0`, `wmask0`, `clk0` ở cạnh trên, `addr0`, `csb0`, `web0` ở cạnh phải) quay
  về phía logic, chân cổng 1 (không dùng) quay ra mép die; `vccd1`/`vssd1` nối VDD/VSS, mỗi net 28 via met4–met5 trên
  vòng nguồn macro. 11/106 chân khớp lưới track (`MPL-0002`, do macro OpenRAM). Route chạy 1 luồng (lỗi `NUM_CORES`),
  vi phạm DRT 16 428 → 1 848 sau 7 vòng thì người dùng dừng để chạy lại nhiều luồng.
- 04/12/2026, baseline `baseline-20261204-164703` (8 luồng): gen, Sim, FPGA PASS. ASIC route 8 644 s (2,4 giờ, khoảng
  37 vòng route + sửa antenna), DRC router 0, antenna 0 (295 diode), hold +0,32 ns, cell 363 510 µm², 14 627 cell,
  30,2 mW. Dừng ở `asic_finish` vì setup WS −0,018 ns (1 đường). Đường: `VexRiscv.dBus_cmd_rData_address[7]` →
  `rom_dat0[19]` (cây giải mã ROM logic 8 KiB, không qua macro); slack +1,10 ns sau global route, tụt 1,1 ns sau
  detailed route vì dây thật + diode trên net do ô yếu kéo (finish còn 248 max_slew, 33 max_cap). Sửa: thêm
  `SETUP_SLACK_MARGIN = 2.0` (biến chuẩn ORFS, repair ở floorplan/cts/grt), chưa chạy lại.
- 04/12/2026, boot từ SPI flash (thử trong sandbox: LiteX 2026.08, GCC RISC-V 13.2, Verilator 5.020, Yosys 0.33, không
  qua Ray; **chưa chạy trên cluster**):
  - gen: boot ROM 140 byte, firmware 1 288 byte (bản trong ROM trước đây 4,9 KiB, phần lớn là `printf` do `isr` của
    libbase kéo vào), ảnh flash 1 296 byte, Verilog top 2 441 dòng.
  - Sim (SRAM hành vi): `RESULT: PASS` sau 169 709 chu kỳ (bản ROM 121 111; thêm phần chép firmware từ flash).
  - Ảnh flash sai magic: in `BOOT FAIL`, testbench báo `RESULT: FAIL timeout`.
  - Sim với wrapper 2 macro + model Verilog OpenRAM của `sky130_sram_2kbyte_1rw1r_32x512_8` thay SRAM hành vi: PASS
    cùng 169 709 chu kỳ (firmware ở bank 0, stack ở cuối bank 1).
  - Yosys đọc wrapper với `.lib` macro: 2 macro, 1 flop chọn bank, 32 mux.
  - Chưa thử: ORFS với 2 macro (đặt macro, PDN, route), DRC precheck/LVS hộp đen với 2 instance, GLS ASIC/FPGA với
    model flash, DRC của bản thân macro 2 KiB theo deck precheck (macro 1 KiB đã sạch 03/12/2026; theo quyết định của
    người dùng thì vi phạm trong macro không tính).
- 04/12/2026 19:57, baseline đầu tiên với boot SPI flash (`baseline-20261204-195702`) chạy thật: gen OK (firmware 1 256
  byte, ảnh flash 1 264, boot ROM 140), Sim PASS 168 365 chu kỳ (line 663/962, branch 593/836), FPGA place/route OK
  (WNS 1,075 ns, WHS 0,038, LUT 1 638, FF 1 427) nhưng SAIF và GLS hỏng: `xvlog` lỗi khi biên dịch testbench. Nguyên
  nhân (xác nhận qua `xvlog.log`: `VRFC 10-2938 'sck' is already implicitly declared`): testbench sinh nối `sck/cs_n/mosi/miso` vào `dut` trước khi khai báo; Verilator
  và iverilog chấp nhận, xvlog `-sv` thì không. Sửa: instance `dut` đặt sau mọi khai báo.
- 04/12/2026 20:04, chạy lại (`baseline-20261204-200405`): xvlog qua, SAIF ghi được (net khớp 69 %, P động 23,0 mW) nhưng
  GLS FPGA ra `BOOT FAIL`: xsim không mở được `litex_soc_flash.init` (chạy trong `fpga/xsim_pw/`, file nằm ở `rtl/`), model
  flash đọc toàn 0xff. SAIF lần này vì vậy đo lúc boot hỏng, không dùng làm số. Sửa: `power_saif_ooc.tcl` chép
  `rtl/*.init` vào `xsim_pw/` trước khi biên dịch (cùng cách GLS ASIC đã làm).
- 04/12/2026 20:11, **`baseline-20261204-201152`: `KẾT QUẢ: OK`**, 51,5 phút (baseline 03/12 với ROM 8 KiB + SRAM flop:
  136 phút).
  - Sim PASS 168 365 chu kỳ (firmware 1 256 byte; sandbox 169 709 với bản 1 288 byte), line 663/962, branch 593/836.
  - FPGA OOC 100 MHz: LUT 1 638, FF 1 427, WNS 1,075 / WHS 0,038 ns, P động SAIF 18,75 mW (net khớp 69 %, độ tin cậy
    High), GLS PASS cùng số chu kỳ.
  - ASIC: 2 macro `sky130_sram_2kbyte_1rw1r_32x512_8`, 569 077 µm² (= 2 × 683,1 × 416,54, khớp kích thước macro).
    Diện tích cell 746 466 µm² gồm cả macro, nên cell chuẩn chỉ khoảng 177 400 µm²; die 1 776 280 µm² (khoảng
    1 333 µm mỗi cạnh), util 42,27 %, 13 411 cell logic, 2 837 flop, 119 943 filler. Route 17,1 phút, DRC precheck
    sạch (0 trong macro), LVS hộp đen khớp sau 29,7 phút (KLayout 1 luồng, bước dài nhất), setup WS 1,858 ns, hold
    0,339; STA tt + OCV 10 % setup 0,916, hold 0,202; P 38,0 mW (ước lượng của OpenROAD, không có hoạt động thật).
    GLS ASIC PASS cùng 168 365 chu kỳ.
  - Đối chiếu: FF FPGA 1 427 so với flop ASIC 2 837. Register file 32 × 32 của VexRiscv nằm trong 4 LUTRAM `RAM32M` trên
    FPGA nhưng thành 1 024 flop trên ASIC, giải thích được khoảng 1 000; khoảng 400 còn lại chưa đối chiếu từng cell.
  - Gần 3/4 die trống (chỉ filler) vì util 40 % tính cả macro và hai macro xếp dọc chiếm bề rộng. Thu die lại là việc
    của agent ASIC (`CORE_UTILIZATION`, vị trí macro), không chỉnh baseline.
  - Ảnh `asic/layout.png` lần này chỉ thấy macro và một mảng xanh: ở 1 600 px cho 1,33 mm, lớp FEOL của cell và filler
    phủ kín lõi. `render_gds.py` nay vẽ toàn chip chỉ với kim loại + via. Thử trong sandbox với layout giả dựng từ cell
    sky130hd thật; người dùng vẽ lại GDS của lần này bằng script mới (ảnh toàn chip ra được). Ảnh phóng to vùng cell
    từng thêm rồi bỏ theo yêu cầu người dùng.
- 04/12/2026 21:49, agent `--rounds 1` (`agent-20261204-214919`), `KẾT QUẢ: OK`, 57 phút, cả 3 vòng bị loại:
  - sim-r1: agent thêm `extra.c` (ISA, trap, ngắt, IO, đọc flash) nhưng không biên dịch được ở khối claude; firmware
    tràn SRAM 168 byte (`region sram overflowed`), gate hỏng ở gen. Lộ ra: `gate_fail_tail` (history.json cho vòng sau)
    chỉ giữ 1 500 ký tự cuối, toàn traceback Python, mất dòng lỗi của linker. Sửa: `fail_excerpt` đưa các dòng lỗi lên
    trước.
  - fpga-r1: `place/phys_opt/route -directive Explore` mà WNS, LUT, FF, công suất SAIF trùng baseline từng chữ số
    (cảnh báo 61 → 63). `vivado.log` xác nhận directive được áp, nhưng checksum sau place (`1599e0b30`) và sau route
    (`219893135`) trùng baseline, `timing.rpt` trùng từng dòng: Vivado ra đúng cùng thiết kế (slack đã dương 1 ns).
    Flow giờ đọc checksum route (`route_checksum`); vòng trùng checksum bản tốt nhất bị loại với lý do "không đổi gì",
    và prompt FPGA báo trước điều này.
  - asic-r1: `CORE_UTILIZATION` 40 → 50: die −20 % (1,78 → 1,42 mm²), cell −0,8 %, nhưng công suất +2 % (38,0 → 38,8 mW,
    clock buffer 592 → 638), setup WS 1,86 → 1,26 ns, tt + OCV 0,92 → 0,28 ns: loại vì công suất kém (luật Pareto).
    Người dùng chốt (04/12/2026): lợi lớn hơn nhiều so với hại thì nhận. Thêm `agent.tradeoff` (mặc định lợi ≥ 5 lần
    tổng hại, mỗi hại ≤ 5 %); với luật mới vòng này được nhận (thử `judge` trên số liệu của vòng, chưa chạy lại agent).
- 04/12/2026 22:55, agent `--rounds 2` (`agent-20261204-225539`), `KẾT QUẢ: OK`, 164,6 phút, 48 task:
  - sim-r1 NHẬN (thêm `csr`, `flash`, `alu`, `subword`, `trap`: ECALL, truy cập lệch, ngắt timer/UART; line 663 → 685,
    branch 593 → 710; firmware 3 472 byte); sim-r2 NHẬN (CSR chỉ đọc, MSIP, ngắt giữa lúc đọc flash, chia clock SPI
    1–3; line 687, branch 723; firmware 3 592 byte, gần đầy SRAM 4 KiB).
  - fpga-r0 đo lại: phần cứng như baseline, chỉ công suất SAIF đổi theo firmware mới (18,753 → 18,384 mW).
    fpga-r1 NHẬN theo luật đổi chác (`power_opt_design` + `phys_opt_design`: P động −4,7 % so với r0, WNS 1,075 →
    0,983 ns = 0,9 % chu kỳ, LUT +31). fpga-r2 LOẠI (`ExploreWithRemap` + `ExtraTimingOpt`: P −1,4 %, WNS −2,5 % chu kỳ,
    lợi chưa đủ 5 lần hại). Cột "Change" của trang status so với baseline nên ghi P động −6,5 %; phần do thiết kế là −4,7 %.
  - asic-r0 đo lại 53 phút mà ra đúng từng số baseline: lỗi. `hw_sha` băm cả dòng `// Date :` LiteX ghi vào đầu
    `litex_soc.v` mỗi lần gen, nên mọi vòng Sim (gen lại) đều thành "RTL khác". Sửa: bỏ dòng này khi băm; ASIC chỉ băm
    phần cứng, FPGA băm thêm ảnh flash (SAIF và GLS chạy firmware, đo lại chỉ mất 75 s).
  - asic-r1 NHẬN theo luật đổi chác (`CORE_UTILIZATION` 40 → 50: die −20 %, công suất +2 %). asic-r2 NHẬN
    (`CORE_UTILIZATION` 62, `PLACE_DENSITY` 0,55: die 1,42 → 1,15 mm², công suất +0,6 % dưới ngưỡng 1 % của ASIC).
    So với baseline: die −35,4 % (1,78 → 1,15 mm²), cell −1,5 %, công suất +2,6 %, setup WS 1,858 → 1,717 ns,
    tt + OCV 0,916 → 0,884 ns, hold OCV 0,202 → 0,146 ns; DRC, LVS, antenna, GLS sạch. Mỗi vòng ASIC khoảng 50 phút: LVS
    25–29 phút, route 17–19 phút.
  - Sửa hiển thị: compare.md ghi vòng r0 là REFERENCE (trước ghi REJECTED); câu đổi chác ghi "gain X % vs loss Y %"
    thay cho dấu +/−.

