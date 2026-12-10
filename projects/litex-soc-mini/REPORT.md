# litex-soc-mini: báo cáo số liệu

Nguồn số liệu cho session slide. Mọi số dưới đây lấy từ lần chạy thật trên cluster (máy Bazzite, 20 CPU) và board Arty
A7-100T thật, trừ chỗ ghi khác. Chi tiết từng lần chạy, kể cả lần hỏng, nằm trong `README.md` (mục Trạng thái).

- Baseline: `baseline-20261210-094859` (10/12/2026 09:48)
- Board: `board-20261210-135727` (10/12/2026 13:57), chạy trên Arty A7-100T thật cùng ngày
- Agent: `agent-20261210-170434` (10/12/2026 17:04, `--rounds 2`)

Báo cáo bản trước (05/12–09/12/2026) đo SoC khác và đã thay bằng bản này; còn trong lịch sử git.

## 1. Mục tiêu và phạm vi

Đưa một SoC sinh bằng LiteX chạy qua đủ 4 bước gen → Sim → FPGA → ASIC trên CHIA, có gate sign-off ở từng bước, chạy
được trên board FPGA thật, rồi cho agent (Claude) tối ưu từng bước. CHIA đo lại mọi đề xuất trên công cụ thật và quyết
định nhận hay loại.

Báo cáo chỉ nói về `litex-soc-mini`. Bản lớn `projects/litex-soc/` (BIOS LiteX, ROM 128 KiB) mới qua gen, Sim và FPGA;
GLS FPGA của bản đó ước lượng 10 giờ (BIOS chạy 30,9 triệu chu kỳ), ASIC chưa chạy.

## 2. Kiến trúc SoC

| Thành phần | Giá trị |
|---|---|
| CPU | VexRiscv `minimal` (RV32I, không cache, không MUL/DIV) |
| Clock / reset | 100 MHz (10 ns) cho cả Sim, FPGA, ASIC; reset qua bộ đồng bộ 2 flop |
| Bus | Wishbone 32 bit, CSR ở `0xf0000000` |
| Boot ROM | 1 KiB ở `0x0`, code 848 byte (`flow/kit/soc/boot/boot_sd.S`, assembly, không stack) |
| SRAM | 4 KiB ở `0x10000000`: firmware, `.bss`, stack |
| Thẻ microSD | ngoài chip, chế độ SPI qua SPIMaster 8 bit của LiteX; ảnh firmware ghi thô từ sector 64 |
| Ngoại vi | ctrl, UART 1 Mbaud, timer0, SPI thẻ SD |
| Cổng | `clk`, `rst`, `serial_tx`, `serial_rx`, `spisdcard_cs_n`, `spisdcard_clk`, `spisdcard_mosi`, `spisdcard_miso` |
| SRAM ở ASIC | 2 macro efabless `sky130_sram_2kbyte_1rw1r_32x512_8` (683,1 × 416,5 µm mỗi macro), ghép theo bank |

**Trình tự boot** (theo SD Physical Layer Spec, chế độ SPI):

1. Reset: CPU chạy boot ROM ở `0x0`.
2. Khởi động thẻ ở 400 kHz: 80 xung SCK với CS cao, CMD0 (về idle), CMD8 (thẻ SD v2), lặp CMD55 + ACMD41 tới khi thẻ
   sẵn sàng, CMD58 (bit CCS: SDHC đánh địa chỉ theo sector, SDSC theo byte), CMD16 (khối 512 byte).
3. Tăng SCK lên 12,5 MHz, đọc từng sector bằng CMD17 từ sector 64.
4. Kiểm header ảnh: word 0 là magic `CHIA`, word 1 là số byte firmware (không lớn hơn SRAM); chép phần sau vào SRAM.
5. Nhảy tới `0x10000000`. Firmware in `cpu test: ok`, `sram test: ok`, `timer test: ok`, gửi `RX?` và chờ trả lời
   `CHIA` (`uart_rx test: ok`), rồi `CHIA FW DONE`.

Lỗi ở bước nào thì boot ROM in `BOOT FAIL <mã>` rồi đứng: 2 không có thẻ, 3 CMD8, 4 ACMD41 hết lượt chờ, 5 CMD58, 6 CMD16,
7 đọc sector, 9 sai magic, A ảnh lớn hơn SRAM.

Firmware nằm ngoài chip: đổi firmware không đổi phần cứng, ASIC không phải đo lại, trên board chỉ cần ghi lại thẻ và bấm
RESET. Sector 64 nằm trong vùng trống trước phân vùng đầu (thẻ định dạng thường bắt đầu ở sector 2048), nên thẻ vẫn dùng
được như thẻ FAT. Sim và FPGA dùng SRAM hành vi; chỉ nhánh ASIC thay bằng macro.

## 3. Flow, gate và luật nhận/loại

| Bước | Khối CHIA | Công cụ | Gate |
|---|---|---|---|
| gen | litex | LiteX 2026.08, GCC RISC-V 10.2 | SoC + firmware + boot ROM build được, firmware vừa SRAM |
| Sim | sim (build), verilator (chạy) | Verilator 5.020 | lint không lỗi; testbench UART + model thẻ SD: đủ 4 dòng kiểm, `CHIA FW DONE`, không `FAIL` hay `BOOT FAIL`, trong 4 triệu chu kỳ |
| FPGA | vivado | Vivado 2025.1, `xc7a100tcsg324-1`, out-of-context | timing (WNS, WHS ≥ 0), methodology không có lỗi critical, công suất SAIF, GLS trên netlist sau route |
| ASIC | asic (GLS ở sim) | ORFS (Yosys + OpenROAD) sky130hd, KLayout | router DRC 0, antenna 0, DRC precheck efabless (cả mật độ kim loại) sạch, LVS khớp, STA tt và tt + OCV ±10 % không âm, GLS trên `6_final.v` với 5 kiểu giá trị đầu |
| board | vivado | Vivado 2025.1, Arty A7-100T | timing vỏ board (cả chân SPI thẻ), bitstream, GLS vỏ board với model thẻ SD |

Testbench mô phỏng thẻ đúng chuẩn: bỏ qua CMD0 nếu chưa đủ 74 xung hoặc CRC sai, CMD8 cần CRC `0x87`, ACMD41 bận 2 lần đầu,
SCK nhanh hơn 400 kHz trước khi thẻ sẵn sàng hoặc nhanh hơn 25 MHz sau đó là FAIL. Testbench reset SoC giữa chừng sau ký
tự UART thứ 8, nên firmware boot 2 lần. SAIF FPGA chạy tải cố định `soc/power_fw` (bản sao firmware baseline), nên công
suất FPGA giữa các vòng chỉ đổi theo phần cứng. Sau `finish`, DRC, LVS, STA và GLS ASIC chạy song song.

Agent ở mỗi bước, mỗi vòng: Claude đọc báo cáo của bản tốt nhất và lịch sử các vòng trước, sửa file được phép, CHIA đo
lại qua đủ gate rồi nhận hoặc loại.

| Bước | Agent được sửa | Nhận khi |
|---|---|---|
| Sim | `soc/fw/*.c|h` (giữ nguyên `cpu_test`, `sram_test`, `timer_test`, `uart_rx_test` và lời gọi `report` của chúng) | qua gate, firmware chạy không quá 1,5 × số chu kỳ baseline, line hoặc branch coverage tăng, không cái nào giảm |
| FPGA | `fpga/build.tcl`, `soc/knobs.json` (biến thể CPU) | qua gate và tốt hơn theo luật dưới (WNS, P động SAIF, LUT+FF được kém ≤ 3 %) |
| ASIC | `asic/config.mk`, `soc/knobs.json` | qua gate và tốt hơn theo luật dưới (diện tích cell, diện tích die, công suất; kém dưới 1 % không tính) |

Giới hạn chu kỳ của Sim (`agent.fw_cycles_ratio`) có vì GLS FPGA và ASIC chạy chính firmware agent viết: xsim trên
netlist chỉ khoảng 3 500 chu kỳ/s, firmware 3,37 triệu chu kỳ làm mỗi vòng FPGA mất khoảng 40 phút.

Luật nhận cho FPGA/ASIC:

1. Pareto: có chỉ số tốt hơn, không chỉ số nào kém hơn.
2. Đổi chác (`agent.tradeoff`): có chỉ số kém vẫn nhận nếu mỗi chỉ số kém không quá 5 % và chỉ số lợi nhất lợi ít nhất
   5 lần tổng phần kém. WNS tính theo % chu kỳ clock.
3. FPGA: vòng có checksum route của Vivado trùng bản tốt nhất bị loại (đổi directive mà Vivado ra đúng thiết kế cũ).

Ví dụ thật từ lần chạy agent (mục 6):

| Vòng | Lợi | Hại | Kết quả |
|---|---|---|---|
| fpga-r1 | WNS +0,7 % chu kỳ, P động 0,7 % | LUT+FF 1,2 % (dưới ngưỡng 3 %) | nhận (Pareto) |
| fpga-r2 | LUT+FF 1,7 %, P động 0,9 % | WNS 0,8 % chu kỳ | loại (1,7 < 5 × 0,8) |
| asic-r1 | die 27,2 % | công suất 4,3 % | nhận (27,2 ≥ 5 × 4,3) |

## 4. Baseline `baseline-20261210-094859`

`KẾT QUẢ: OK`, 55,3 phút.

**Sim**

| Chỉ số | Giá trị |
|---|---|
| Kết quả | PASS, 1 366 582 chu kỳ (2 lần boot; phần lớn là khởi động thẻ ở 400 kHz) |
| Firmware / ảnh trên thẻ / boot ROM | 1 432 / 1 440 (3 sector) / 848 byte |
| Line coverage (toàn SoC) | 801/906 |
| Branch coverage | 657/804 |

**FPGA** (out-of-context, 100 MHz)

| Chỉ số | Giá trị |
|---|---|
| LUT / FF / BUFG | 1 527 / 1 377 / 0 |
| WNS / WHS | 0,652 / 0,094 ns (Fmax ước lượng 107 MHz) |
| Methodology critical | 0 |
| P động SAIF / tổng | 21,222 / 105,267 mW |
| P động vector-less | 19 mW |
| GLS | PASS |

**ASIC** (sky130hd)

| Chỉ số | Giá trị |
|---|---|
| Diện tích cell | 738 971 µm², trong đó 2 macro 569 077 µm² |
| Die | 1 759 540 µm², util 42,23 % |
| Cell logic / flop / buffer clock | 12 181 / 2 787 / 563 |
| Setup WS / hold WS (tt) | 1,380 / 0,280 ns |
| STA tt + OCV ±10 % | setup 0,806, hold 0,101 ns |
| Công suất | 37,269 mW (vector-less của OpenROAD) |
| Router DRC / antenna | 0 / 0 |
| DRC precheck efabless | sạch |
| LVS | khớp (macro là hộp đen), 30,4 phút, bước dài nhất |
| GLS | PASS cả 5 kiểu giá trị đầu |

## 5. Board Arty A7-100T thật

Board: Arty A7 Rev E (`PB200-319`), XC7A100T CSG324. Thẻ microSD qua module Pmod MicroSD của Digilent ở cổng JD: JD1 CS#,
JD2 MOSI, JD3 MISO, JD4 SCK, kéo lên CS#/MOSI/MISO.

| Bước | Kết quả |
|---|---|
| `board` trên cluster (`board-20261210-135727`) | `KẾT QUẢ: OK`, Vivado 83 s. LUT 1 507, FF 1 404, WNS 1,366 / WHS 0,024 ns ở 100 MHz, slack chân SPI thẻ ra 2,103 / vào 3,159 ns, bitstream 606 147 byte, GLS vỏ board (model thẻ SD) PASS |
| Ghi thẻ (`scripts/sdcard_write.sh`, thẻ 8 GB, sector 64) | ghi 1 440 byte, đọc lại khớp |
| Nạp bitstream | từ máy cắm board, Vivado 2025.1. Cách nạp mặc định là JTAG (mất khi tắt nguồn); nạp vào flash cấu hình của board cho kết quả như nhau vì cùng bitstream |
| UART 1 Mbaud sau nút RESET (`scripts/board_uart.py`) | `CHIA firmware`, `cpu test: ok`, `sram test: ok`, `timer test: ok`, `RX?` (máy trả `CHIA`), `uart_rx test: ok`, `CHIA FW DONE` → **PASS** |

Đã kiểm trên phần cứng thật: boot ROM khởi động thẻ thật theo chuẩn SD, đọc firmware qua SPI ở 12,5 MHz, firmware chạy
trong SRAM, UART hai chiều 1 Mbaud, bộ đồng bộ reset 2 flop với nút RESET. Đây là bản FPGA (SRAM dạng LUTRAM/flop); bản
ASIC với macro SRAM mới qua mô phỏng gate-level.

Đổi firmware trên board: ghi lại thẻ bằng `scripts/sdcard_write.sh` rồi bấm RESET, không build lại bitstream. Script
chỉ nhận thẻ hoặc ổ rời chưa mount và từ chối ảnh chồng lên phân vùng đầu. Thẻ từng ghi ảnh boot thô cho board nhúng có
thể có phân vùng đầu ở sector 34; phải phân vùng lại (`wipefs`, `sfdisk start=2048`, `mkfs.vfat`).

## 6. Agent `agent-20261210-170434` (`--rounds 2`)

`KẾT QUẢ: OK`, 124,2 phút, 36 task, tối đa 5 task cùng lúc. Model Claude: opus. Không có vòng đo lại tham chiếu (r0):
firmware mới không làm FPGA/ASIC đo lại phần cứng của baseline.

**Sim**

| Vòng | Agent sửa | Line | Branch | Chu kỳ | Firmware | Kết quả |
|---|---|---|---|---|---|---|
| baseline | | 801 | 657 | 1 366 582 | 1 432 B | |
| sim-r1 | thêm kiểm `csr`, `exc` (ecall, ngắt phần mềm, ngắt timer), `alu`, `periph`, `spi` | 828 | 749 | 2 331 240 | 2 672 B | loại |
| sim-r2 | bỏ ngắt phần mềm, gộp còn `csr` và `periph`, rút gọn để vừa 5 sector | 828 | 746 | 1 853 944 | 2 448 B | nhận |

Tổng: line 801 → 828 (+3,4 %), branch 657 → 746 (+13,5 %). sim-r1 hỏng 2 chỗ: `exc test: FAIL` (ngắt phần mềm MSIP
không bao giờ tới vì RTL nối cứng 0) và vượt giới hạn 2 049 873 chu kỳ. Vòng sau agent đọc log, tự tìm ra cả hai, còn tính
được mỗi sector 512 byte tốn khoảng 113 000 chu kỳ đọc thẻ (boot 2 lần), nên cắt firmware xuống 5 sector. Bốn phép kiểm
bắt buộc giữ nguyên.

**FPGA**

| Vòng | Agent sửa | LUT | FF | WNS / WHS (ns) | Fmax ước (MHz) | P động SAIF (mW) | Kết quả |
|---|---|---|---|---|---|---|---|
| baseline | | 1 527 | 1 377 | 0,652 / 0,094 | 107,0 | 21,222 | |
| fpga-r1 | `power_opt_design`, directive `Explore` cho opt/place/route, `phys_opt_design -directive AggressiveExplore` sau place và route | 1 562 | 1 377 | 0,725 / 0,038 | 107,8 | 21,066 (−0,7 %) | nhận |
| fpga-r2 | thêm `synth_design -directive PowerOptimized_high`, `opt_design -directive ExploreWithRemap` | 1 513 | 1 377 | 0,648 / 0,038 | 106,9 | 20,874 (−0,9 %) | loại (đổi chác không đủ) |

fpga-r1 tốt hơn cả WNS lẫn công suất, LUT +2,3 % (dưới ngưỡng 3 %). fpga-r2 giảm LUT+FF 1,7 % và công suất thêm 0,9 %
nhưng WNS mất 0,8 % chu kỳ; luật đổi chác cần lợi ≥ 5 lần hại nên loại.

**ASIC**

| Vòng | Agent sửa | Cell (µm²) | Die (µm²) | Util | Buffer clock | Setup tt / OCV (ns) | Hold OCV (ns) | P (mW) | Kết quả |
|---|---|---|---|---|---|---|---|---|---|
| baseline | | 738 971 | 1 759 540 | 42,2 % | 563 | 1,380 / 0,806 | 0,101 | 37,27 | |
| asic-r1 | `CORE_UTILIZATION` 40 → 55 | 732 878 | 1 280 330 | 57,7 % | 660 | 1,748 / 1,216 | 0,229 | 38,88 | nhận (đổi chác) |
| asic-r2 | `CORE_UTILIZATION` 55 → 65, `CTS_BUF_LIST` = `clkbuf_4 clkbuf_8` | 727 903 | 1 083 690 | 67,7 % | 953 | 1,232 / 0,183 | 0,052 | 38,40 | nhận |

So với baseline: die −38,4 % (1,76 → 1,08 mm²), cell −1,5 %, công suất +3,0 %. asic-r1 nhận theo luật đổi chác (die
−27,2 % so với công suất +4,3 %). asic-r2 tốt hơn r1 ở cả die và công suất: buffer clock nhỏ hơn làm số buffer tăng 563 →
953 nhưng công suất clock giảm. Đổi lại slack setup tt + OCV còn 0,183 ns (baseline 0,806). Mọi vòng qua đủ gate: DRC 0,
antenna 0, LVS khớp, STA tt và tt + OCV đạt, GLS ASIC PASS cả 5 kiểu giá trị đầu với firmware sim-r2.

**Thời gian**

| Việc | Thời gian |
|---|---|
| Claude, mỗi vòng | Sim 276 s và 138 s; FPGA 26 s và 35 s; ASIC 37 s và 43 s |
| Đo một vòng Sim (gen + build + chạy) | 9 s |
| Đo một vòng FPGA | khoảng 16 phút (impl 83–87 s, SAIF + GLS xsim 867–884 s) |
| Đo một vòng ASIC | 42 phút (r1) và 52 phút (r2); route 10 và 19 phút, LVS 26 phút, DRC 3 phút, GLS 2–3 phút |

## 7. Hành trình tối ưu

Cùng mục tiêu, cùng gate; mỗi mốc là một lần chạy thật.

| Mốc | Cấu hình | Cả flow | Kết quả ASIC |
|---|---|---|---|
| 02/12 `baseline-20261202-073204` | firmware trong ROM 8 KiB (thành logic), SRAM 1 KiB bằng flop, `PLACE_DENSITY` 0,65 | 271 phút (route 4,05 giờ) | 29 580 cell, die 1,16 mm², 99,6 mW, OCV setup 0,96 ns |
| 02/12 sweep `PLACE_DENSITY` | 0,3 / 0,4 / 0,5 | | route khoảng 1,8 giờ; 0,3 và 0,4 ra trùng nhau (OpenROAD tự nâng lên 0,42) |
| 03/12 `baseline-20261203-134352` | như trên, density 0,5 | 136 phút (route 1,79 giờ) | 30 010 cell, 101,9 mW, OCV setup 0,34 ns |
| 03/12 thử macro OpenRAM `64x256_8` | | | 263 230 vi phạm DRC trên macro một mình (bitcell dùng luật SRAM), bỏ hướng này |
| 04/12 `baseline-20261204-164703` | ROM 8 KiB logic, SRAM = macro efabless | (route 2,4 giờ) | setup WS −0,018 ns (đường dBus → ROM logic), dừng ở gate |
| 10/12 `baseline-20261210-094859` | firmware trên thẻ SD, boot ROM 1 KiB, SRAM 4 KiB = 2 macro efabless | 55,3 phút | 12 181 cell logic, 37,3 mW, OCV setup 0,806 ns, đủ gate |
| 10/12 agent `--rounds 2` | + firmware và cấu hình agent nhận | 124,2 phút | die 1,08 mm² (−38,4 %), 38,4 mW |

Điều rút ra:

- Firmware trong ROM làm ROM thành một khối logic tổ hợp lớn: firmware càng đầy, route càng lâu (lần agent 03/12 thêm
  firmware làm route quá 6 giờ) và đường dBus → ROM thành critical. Đưa firmware ra thẻ SD làm phần cứng ASIC không còn
  phụ thuộc firmware: route còn khoảng 10–19 phút.
- SRAM bằng flop chiếm phần lớn cell; macro efabless có DRC sạch theo deck precheck. Đổi lại die lớn hơn (2 macro chiếm
  gần 0,57 mm²) và agent phải thu die lại.
- Firmware ngoài chip đổi chi phí sang thời gian mô phỏng: khởi động thẻ ở 400 kHz và đọc từng sector làm Sim lên 1,37
  triệu chu kỳ, GLS FPGA trên netlist mất khoảng 7 phút mỗi lần. Vì vậy có giới hạn chu kỳ cho firmware agent.

## 8. Giới hạn

- STA chỉ chạy tt và tt + OCV ±10 % (người dùng chốt). Có `.lib` ss/ff thật (`asic.sta_lib_corners`) nhưng tắt: thử với
  một bản trước, corner ss_100C_1v60 hụt setup khoảng 4 ns ở 100 MHz (chip chậm nhất chạy khoảng 70 MHz). Bản ASIC tốt
  nhất của agent còn slack tt + OCV 0,183 ns, mỏng hơn baseline, nên nếu bật ss sẽ hụt nặng hơn.
- DRC và LVS bỏ qua phần bên trong macro SRAM (người dùng chốt): DRC loại vi phạm trong khung macro, LVS coi macro là hộp
  đen. Macro là bản efabless đã qua precheck, chỉ có `.lib` TT.
- Công suất ASIC là ước lượng vector-less của OpenROAD, không dùng hoạt động thật như SAIF bên FPGA.
- GLS ASIC chạy Verilator: zero-delay, không SDF. Chưa có LEC giữa RTL và netlist.
- Ảnh firmware trên thẻ không có checksum: boot ROM bỏ CRC dữ liệu của thẻ (chế độ SPI cho phép) và chỉ kiểm magic và
  kích thước. Ảnh hỏng mà magic đúng vẫn chạy.
- Không hỗ trợ thẻ SD v1 đời rất cũ (dưới 2 GB, trước 2006): rơi vào `BOOT FAIL 3`.
- Giới hạn chu kỳ firmware làm agent không viết được phép kiểm dài (ví dụ chờ bus timeout 1 triệu chu kỳ); phần RTL đó
  không được phủ.
- FPGA của baseline/agent chạy out-of-context (không chân I/O); agent chưa tối ưu bản board.
- Đối chiếu flop: FPGA 1 377 FF, ASIC 2 787 flop. Register file 32 × 32 của VexRiscv nằm trong LUTRAM trên FPGA nhưng
  thành khoảng 1 000 flop trên ASIC; phần còn lại chưa đối chiếu từng cell.
- Mỗi cấu hình mới chạy một lần.
- Chưa có pad ring (GDS là hard macro, chưa phải chip), clock lấy thẳng từ chân (không PLL), không watchdog, chưa phân
  tích IR drop, chưa có DFT.

## 9. Việc tiếp theo

- **Thử tối ưu thiết kế RTL trong mức cho phép.** Giữ nguyên: cổng và chân, bản đồ bộ nhớ, trình tự boot thẻ SD, bốn
  phép kiểm bắt buộc, mọi gate. Hướng có thể thử: cấu hình VexRiscv (biến thể, tuỳ chọn pipeline), tham số LiteX của
  ngoại vi (độ sâu FIFO UART, độ rộng timer, SPIMaster), bỏ phần không dùng. Đo bằng cùng flow baseline + agent, so với
  baseline mục 4. Chưa chốt phạm vi cụ thể.
- Sau đó, khi có mục tiêu: CRC hoặc chữ ký cho ảnh firmware, công suất ASIC từ VCD của GLS thay vector-less, GLS ASIC có
  SDF, LEC bằng `eqy`, padframe/Caravel, DFT.
