# litex-soc-mini: báo cáo số liệu

Nguồn số liệu cho session slide. Mọi số dưới đây lấy từ lần chạy thật trên cluster (máy Bazzite, 20 CPU), trừ chỗ ghi
khác. Chi tiết từng lần chạy, kể cả lần hỏng, nằm trong `README.md` (mục Trạng thái).

- Baseline: `baseline-20261204-201152` (04/12/2026 20:11)
- Agent: `agent-20261204-225539` (04/12/2026 22:55, `--rounds 2`)
- Sau rà soát chuẩn thiết kế: baseline `baseline-20261205-221405`, agent `agent-20261205-225807` (mục 9)
- Chuẩn bị board: baseline `baseline-20261206-113426` (mục 10)
- Sau khi bỏ Chipyard (Verilator 5.020): baseline `baseline-20261208-204854` (mục 11)
- Board Arty A7-100T thật: `board-20261209-131004`, chạy lại `board-20261209-135137` (mục 12)
- Agent trên baseline 08/12: `agent-20261209-191904` (09/12/2026 19:19, `--rounds 2`, mục 13)

## 1. Mục tiêu và phạm vi

Đưa một SoC sinh bằng LiteX chạy qua đủ 4 bước gen → Sim → FPGA → ASIC trên CHIA, có gate sign-off ở từng bước, rồi cho
agent (Claude) tối ưu từng bước. CHIA đo lại mọi đề xuất trên công cụ thật và quyết định nhận hay loại.

Báo cáo chỉ nói về `litex-soc-mini`. Bản lớn `projects/litex-soc/` (BIOS LiteX, ROM 128 KiB) mới qua gen, Sim và FPGA;
GLS FPGA của bản đó ước lượng 10 giờ (BIOS chạy 30,9 triệu chu kỳ), ASIC chưa chạy.

## 2. Kiến trúc SoC

| Thành phần | Giá trị |
|---|---|
| CPU | VexRiscv `minimal` (RV32I, không cache, không MUL/DIV) |
| Boot ROM | 1 KiB ở `0x0`, code 140 byte (`flow/kit/soc/boot/boot.S`) |
| SPI flash | ngoài chip, LiteSPI 1x memory-mapped ở `0x01000000`, lệnh FAST READ `0x0B`, chứa ảnh firmware |
| SRAM | 4 KiB ở `0x10000000`: firmware, `.bss`, stack |
| Ngoại vi | ctrl, UART 1 Mbaud, timer0; bus Wishbone 32 bit, CSR ở `0xf0000000` |
| Clock | 100 MHz (10 ns) cho cả Sim, FPGA, ASIC |
| SRAM ở ASIC | 2 macro efabless `sky130_sram_2kbyte_1rw1r_32x512_8` (683,1 × 416,5 µm mỗi macro), ghép theo bank |

Luồng boot: boot ROM đọc ảnh ở đầu flash (word 0 là magic `CHIA`, word 1 là số byte), chép firmware vào SRAM rồi nhảy
tới. Sai magic hoặc ảnh lớn hơn SRAM thì in `BOOT FAIL`. Firmware in `cpu test: ok`, `sram test: ok`, `timer test: ok`
rồi `CHIA FW DONE` qua UART.

Sim và FPGA dùng SRAM hành vi; chỉ nhánh ASIC thay bằng macro. Firmware nằm ngoài chip, nên đổi firmware không đổi phần
cứng ASIC.

## 3. Flow, gate và luật nhận/loại

| Bước | Khối CHIA | Công cụ | Gate |
|---|---|---|---|
| gen | litex | LiteX 2026.08, GCC RISC-V 10.2 | SoC + firmware + boot ROM build được, firmware vừa SRAM |
| Sim | chipyard (build), verilator (chạy) | Verilator 5.022 | lint không lỗi; testbench UART + model SPI flash: đủ 3 dòng kiểm, `CHIA FW DONE`, không `FAIL`, trong 500 000 chu kỳ |
| FPGA | vivado | Vivado 2025.1, `xc7a100tcsg324-1`, out-of-context | timing (WNS, WHS ≥ 0), methodology không có lỗi critical, công suất SAIF từ testbench Sim, GLS trên netlist sau route |
| ASIC | asic (GLS ở chipyard) | ORFS (Yosys + OpenROAD) sky130hd, KLayout | router DRC 0, antenna 0, DRC precheck efabless sạch, LVS khớp, STA tt và tt + OCV ±10 % không âm, GLS trên `6_final.v` |

Sau `finish`, DRC, LVS, STA và GLS ASIC chạy song song. ORFS dùng 1/5 số CPU container thấy.

Agent ở mỗi bước, mỗi vòng: Claude đọc báo cáo của bản tốt nhất và lịch sử các vòng trước, sửa file được phép, CHIA đo
lại qua đủ gate rồi nhận hoặc loại.

| Bước | Agent được sửa | Nhận khi |
|---|---|---|
| Sim | `soc/fw/main.c` (giữ nguyên `cpu_test`, `sram_test`, `timer_test`) | qua gate và line hoặc branch coverage tăng, không cái nào giảm |
| FPGA | `fpga/build.tcl`, `soc/knobs.json` (biến thể CPU) | qua gate và tốt hơn theo luật dưới (WNS, P động SAIF, LUT+FF được kém ≤ 3 %) |
| ASIC | `asic/config.mk`, `soc/knobs.json` | qua gate và tốt hơn theo luật dưới (diện tích cell, diện tích die, công suất; kém dưới 1 % không tính) |

Luật nhận cho FPGA/ASIC:

1. Pareto: có chỉ số tốt hơn, không chỉ số nào kém hơn.
2. Đổi chác (từ 04/12/2026, `agent.tradeoff`): có chỉ số kém vẫn nhận nếu mỗi chỉ số kém không quá 5 % và chỉ số lợi
   nhất lợi ít nhất 5 lần tổng phần kém. WNS tính theo % chu kỳ clock.
3. FPGA: vòng có checksum route của Vivado trùng bản tốt nhất bị loại (đổi directive mà Vivado ra đúng thiết kế cũ).

Ví dụ thật từ lần chạy agent:

| Vòng | Lợi | Hại | Kết quả |
|---|---|---|---|
| fpga-r1 | P động 4,7 % | WNS 0,9 % chu kỳ | nhận (4,7 ≥ 5 × 0,9) |
| fpga-r2 | P động 1,4 % | WNS 2,5 % chu kỳ | loại |
| asic-r1 | die 20,0 % | công suất 2,0 % | nhận (lần chạy trước, luật Pareto, vòng này bị loại) |

Khi bản tốt nhất có firmware khác baseline, FPGA mở đầu bằng vòng tham chiếu `fpga-r0`: đo lại bản tốt nhất, không có
agent, làm mốc cho các vòng sau (công suất SAIF chạy theo firmware).

## 4. Baseline `baseline-20261204-201152`

`KẾT QUẢ: OK`, 51,5 phút, 15 task.

**Sim**

| Chỉ số | Giá trị |
|---|---|
| Kết quả | PASS, 168 365 chu kỳ |
| Firmware / ảnh flash / boot ROM | 1 256 / 1 264 / 140 byte |
| Line coverage (toàn SoC) | 663/962 |
| Branch coverage | 593/836 |
| Lint | không lỗi (389 cảnh báo, chủ yếu của Verilog sinh tự động) |

**FPGA** (out-of-context, 100 MHz)

| Chỉ số | Giá trị |
|---|---|
| LUT / FF / BUFG | 1 638 / 1 427 / 0 |
| WNS / WHS | 1,075 / 0,038 ns (Fmax ước lượng 112 MHz) |
| Methodology critical | 0 |
| P động SAIF / tổng | 18,75 / 102,79 mW (20 000 chu kỳ, 69 % net khớp SAIF) |
| P động vector-less | 25 mW |
| GLS | PASS |

**ASIC** (sky130hd)

| Chỉ số | Giá trị |
|---|---|
| Diện tích cell | 746 466 µm², trong đó 2 macro 569 077 µm², cell chuẩn khoảng 177 400 µm² |
| Die | 1 776 280 µm² (khoảng 1 333 µm mỗi cạnh), util 42,27 % |
| Cell logic / flop / buffer clock | 13 411 / 2 837 / 592 |
| Setup WS / hold WS (tt) | 1,858 / 0,339 ns |
| STA tt + OCV ±10 % | setup 0,916, hold 0,202 ns |
| Công suất | 38,0 mW (vector-less của OpenROAD) |
| Router DRC / antenna | 0 / 0 |
| DRC precheck efabless | sạch (0 vi phạm, 0 trong macro) |
| LVS | khớp (macro là hộp đen) |
| GLS | PASS, cùng 168 365 chu kỳ |

**Thời gian theo khối**

| Khối | Việc | Thời gian |
|---|---|---|
| litex | gen | 1,7 s |
| chipyard + verilator | lint + build, chạy | 6,2 s + 0,1 s |
| vivado | synth, place, route, SAIF, GLS | 75 s |
| asic | synth, floorplan, place, CTS | 17 + 11 + 27 + 29 s |
| asic | route | 1 028 s (17,1 phút) |
| asic | finish (GDS) | 25 s |
| asic | DRC ‖ LVS ‖ STA ‖ GLS (song song) | 260 s ‖ 1 784 s (29,7 phút) ‖ 3 s ‖ 39 s |

LVS (KLayout, 1 luồng) là bước dài nhất, dài hơn route.

## 5. Agent `agent-20261204-225539` (`--rounds 2`)

`KẾT QUẢ: OK`, 164,6 phút, 48 task, tối đa 5 task cùng lúc. Model Claude: opus.

**Sim**

| Vòng | Agent sửa | Line | Branch | Chu kỳ | Firmware | Kết quả |
|---|---|---|---|---|---|---|
| baseline | | 663 | 593 | 168 365 | 1 256 B | |
| sim-r1 | thêm kiểm `csr`, `flash`, `alu`, `subword`, `trap` (ECALL, truy cập lệch, ngắt timer/UART) | 685 | 710 | 325 791 | 3 472 B | nhận |
| sim-r2 | CSR chỉ đọc, ngắt phần mềm MSIP, ngắt giữa lúc đọc flash, chia clock SPI 1–3 | 687 | 723 | 330 361 | 3 592 B | nhận |

Tổng: line 663 → 687 (+3,6 %), branch 593 → 723 (+21,9 %) trên 836. Agent tự ghi phần còn lại phần lớn không chạm được
từ firmware (giải mã chuỗi debug, tín hiệu nối hằng, UART nhận vì testbench giữ `rx` mức cao).

**FPGA**

| Vòng | Agent sửa | LUT | FF | WNS (ns) | P động SAIF (mW) | Kết quả |
|---|---|---|---|---|---|---|
| fpga-r0 | (đo lại với firmware mới) | 1 638 | 1 427 | 1,075 | 18,384 | tham chiếu |
| fpga-r1 | `power_opt_design`, `phys_opt_design -directive AggressiveExplore`, `route_design -directive Explore` | 1 669 | 1 427 | 0,983 | 17,529 | nhận (đổi chác) |
| fpga-r2 | thêm `opt_design -directive ExploreWithRemap`, `place_design -directive ExtraTimingOpt`, `phys_opt_design` sau route | 1 681 | 1 427 | 0,735 | 17,279 | loại |

fpga-r0 có phần cứng y như baseline (LUT, FF, WNS trùng), chỉ P động đổi 18,753 → 18,384 mW vì firmware mới chạy khác.
Phần do agent: P động −4,7 % (18,384 → 17,529), WNS −0,092 ns. Trang status ghi −6,5 % vì so thẳng với baseline, gồm
cả phần do firmware.

**ASIC**

| Vòng | Agent sửa | Cell (µm²) | Die (µm²) | Util | Buffer clock | Setup tt / OCV (ns) | Hold OCV (ns) | P (mW) | Kết quả |
|---|---|---|---|---|---|---|---|---|---|
| asic-r0 | (đo lại) | 746 466 | 1 776 280 | 42,3 % | 592 | 1,858 / 0,916 | 0,202 | 38,04 | tham chiếu |
| asic-r1 | `CORE_UTILIZATION` 40 → 50 | 740 334 | 1 421 530 | 52,5 % | 638 | 1,260 / 0,283 | 0,139 | 38,79 | nhận (đổi chác) |
| asic-r2 | `CORE_UTILIZATION` 50 → 62, `PLACE_DENSITY` 0,5 → 0,55 | 735 575 | 1 146 830 | 64,6 % | 654 | 1,717 / 0,884 | 0,146 | 39,03 | nhận |

So với baseline: die −35,4 % (1,78 → 1,15 mm²), cell −1,5 %, công suất +2,6 %. Mọi vòng qua đủ gate: DRC precheck
sạch, LVS khớp, antenna 0, GLS PASS. asic-r2 tăng công suất 0,6 %, dưới ngưỡng 1 % nên không tính là kém.

**Tính tất định:** fpga-r0 và asic-r0 đo lại đúng phần cứng của baseline trong một job khác và ra trùng từng số (LUT,
FF, WNS, WHS; diện tích, die, cell, timing, công suất). Riêng công suất SAIF FPGA đổi theo firmware, đúng như mong đợi.

**Thời gian**

| Việc | Thời gian |
|---|---|
| Claude, mỗi vòng | Sim 402 s và 263 s; FPGA 37 s và 28 s; ASIC 36 s và 44 s |
| Đo một vòng Sim (gen + build + chạy) | khoảng 8 s |
| Đo một vòng FPGA | 75–81 s |
| Đo một vòng ASIC | khoảng 50 phút (route 17–19 phút, LVS 25–29 phút) |

asic-r0 (53 phút) đáng lẽ không phải chạy: hàm băm phần cứng tính cả dòng `// Date :` LiteX ghi vào Verilog mỗi lần gen,
nên coi phần cứng là khác. Đã sửa sau lần chạy (ASIC không đo lại khi chỉ đổi firmware), chưa chạy lại; lần chạy sau dự
kiến khoảng 110 phút.

## 6. Hành trình tối ưu

Cùng SoC, cùng gate; mỗi mốc là một baseline chạy thật.

| Mốc | Cấu hình | Route | Cả flow | Kết quả ASIC |
|---|---|---|---|---|
| 02/12 `baseline-20261202-073204` | firmware trong ROM 8 KiB (thành logic), SRAM 1 KiB bằng flop, `PLACE_DENSITY` 0,65 | 4,05 giờ | 271 phút | 29 580 cell, die 1,16 mm², 99,6 mW, OCV setup 0,96 ns |
| 02/12 sweep `PLACE_DENSITY` | 0,3 / 0,4 / 0,5 | khoảng 1,8 giờ | | 0,3 và 0,4 ra trùng nhau (OpenROAD tự nâng lên 0,42) |
| 03/12 `baseline-20261203-134352` | như trên, density 0,5 | 1,79 giờ | 136 phút | 30 010 cell, 101,9 mW, OCV setup 0,34 ns |
| 03/12 thử macro OpenRAM `64x256_8` | | | | 263 230 vi phạm DRC trên macro một mình (bitcell dùng luật SRAM), bỏ hướng này |
| 04/12 `baseline-20261204-164703` | ROM 8 KiB logic, SRAM 1 KiB = macro efabless | 2,4 giờ | | setup WS −0,018 ns (đường dBus → ROM logic), dừng ở gate |
| 04/12 `baseline-20261204-201152` | boot từ SPI flash, ROM 1 KiB, SRAM 4 KiB = 2 macro efabless | 17,1 phút | 51,5 phút | 13 411 cell logic, 38,0 mW, OCV setup 0,916 ns, đủ gate |
| 04/12 agent `--rounds 2` | + firmware và cấu hình agent nhận | 17–19 phút | | die 1,15 mm², 39,0 mW |

Điều rút ra:

- Firmware trong ROM làm ROM thành một khối logic tổ hợp lớn: firmware càng đầy, route càng lâu (lần agent 03/12 thêm
  firmware làm route asic-r0 quá 6 giờ). Chuyển firmware ra SPI flash làm thời gian ASIC không còn phụ thuộc firmware.
- SRAM bằng flop chiếm phần lớn cell; macro efabless đã có DRC sạch theo deck precheck. Đổi lại die lớn hơn (2 macro chiếm
  gần 0,57 mm²) và agent phải thu die lại.

## 7. Giới hạn

- DRC và LVS bỏ qua phần bên trong macro SRAM (quyết định của người dùng 03/12/2026): DRC loại vi phạm trong khung macro,
  LVS coi macro là hộp đen, chỉ kiểm dây nối vào chân. Macro là bản efabless đã qua precheck.
- Công suất ASIC là ước lượng vector-less của OpenROAD, không dùng hoạt động thật như SAIF bên FPGA.
- STA chỉ có thư viện tt; corner thứ hai là tt + OCV ±10 %, không phải ss/ff thật.
- Từ 05/12/2026 có `.lib` ss/ff thật. Baseline `baseline-20261205-210651`: ss_100C_1v60 setup −4,25 ns ở 100 MHz
  (đường dài nhất 14,25 ns, tương đương khoảng 70 MHz), hold đạt mọi corner. Người dùng chốt ss chỉ báo cáo setup:
  100 MHz là tần số ở tt (gate tt + OCV ±10 %), không phải tần số đảm bảo cho chip chậm nhất như chuẩn sign-off.
  Macro SRAM chỉ có `.lib` TT, nên số ss còn lạc quan nếu đường critical đi qua SRAM.
- FPGA của baseline/agent chạy out-of-context (không chân I/O). Bản lên board (lệnh `board`, vỏ riêng) đã chạy trên
  Arty A7-100T thật 09/12/2026 (mục 12), nhưng agent chưa tối ưu bản board.
- Đối chiếu flop: FPGA 1 427 FF, ASIC 2 837 flop. Register file 32 × 32 của VexRiscv nằm trong LUTRAM trên FPGA nhưng
  thành khoảng 1 000 flop trên ASIC; khoảng 400 còn lại chưa đối chiếu từng cell.
- Mỗi cấu hình mới chạy một lần, trừ phần cứng baseline được đo lại trong job agent (trùng từng số).
- Firmware sau agent dùng 3 592 byte, gần đầy SRAM 4 KiB (còn chỗ cho `.bss` và stack).
- STA đã đọc SPEF sau route (`parasitics=spef` ở mọi corner, baseline và agent).
- GLS ASIC chạy Verilator: zero-delay, 2 trạng thái, giá trị đầu 0. Chưa có LEC giữa RTL và netlist.
- Sim mới có một kịch bản firmware; UART RX chưa được kích thích (testbench giữ `rx = 1`); chưa thử reset giữa chừng.
- Reset qua 1 flop (CRG mặc định của LiteX), dựa vào giá trị khởi tạo `int_rst = 1` mà ASIC không có.
- SDC: mọi chân I/O dùng chung độ trễ 20 % chu kỳ, kể cả `rst` và UART (tín hiệu bất đồng bộ).
- Công suất SAIF của FPGA chạy chính firmware agent sửa, nên số công suất giữa các vòng gồm cả phần do firmware.
- Chưa có padframe (GDS là hard macro, chưa phải chip), chưa phân tích IR drop, chưa có DFT, chưa kiểm mật độ kim loại.

Sửa trong code 05/12/2026, đã chạy lại trên cluster cùng ngày (số liệu ở mục 9; mục 4–6 là trước khi sửa): bộ
đồng bộ reset 2 flop; test UART RX và reset giữa chừng; SAIF chạy tải cố định `soc/power_fw`; SDC false path cho `rst`,
`serial_rx`, `serial_tx`; STA corner ss/ff (cần `scripts/setup-sky130-corners.sh` trên máy); GLS 5 kiểu giá trị đầu
(toàn 0, toàn 1, 3 seed ngẫu nhiên); check mật độ kim loại của efabless. Chi tiết trong `README.md`, mục Trạng thái.

## 8. Việc tiếp theo

- ~~Chạy SoC trên board Arty A7-100T~~: xong 09/12/2026 (mục 12).
- ~~Cài `.lib` ss/ff, chạy lại baseline rồi agent~~: xong 05/12/2026 (mục 9). Còn: chạy lại agent trên baseline mới
  (từ 06/12) để có số thời gian sạch sau khi sửa hàm băm phần cứng.
- Sau đó: công suất ASIC từ VCD của GLS thay vector-less, IR drop (PSM của OpenROAD), đối chiếu 400 flop, thử LEC bằng
  `eqy`. Việc lớn, làm khi có mục tiêu: padframe/Caravel, DFT.

## 9. Chạy lại sau rà soát chuẩn thiết kế (05/12/2026)

Cấu hình phần cứng giữ nguyên mục 2. Thay đổi so với mục 4–5: reset qua bộ đồng bộ 2 flop, testbench có UART RX và reset
giữa chừng, SAIF FPGA chạy tải cố định `soc/power_fw`, STA thêm `.lib` ss/ff thật, GLS ASIC 5 kiểu giá trị đầu, DRC thêm
check mật độ kim loại. Luật STA (người dùng chốt): gate setup ở tt, tt + OCV ±10 % và ff; ss_100C_1v60 chỉ báo cáo setup;
hold là gate ở mọi corner.

### Baseline `baseline-20261205-221405`: `KẾT QUẢ: OK`, 43,3 phút

| Bước | Số liệu |
|---|---|
| Gen | firmware 1 432 byte, boot ROM 140 byte |
| Sim | PASS 6/6 (có reset giữa chừng ở chu kỳ khoảng 145 000 và UART RX), 264 180 chu kỳ, line 665/961, branch 621/838 |
| FPGA | 100 MHz, WNS 0,79 ns, WHS 0,038 ns, LUT 1 638, FF 1 428, P động SAIF 18,154 mW, GLS PASS |
| ASIC | cell 738 605 µm², die 1 757 400 µm², 12 973 cell, 36,16 mW, route 8,4 phút, DRC precheck + mật độ sạch, LVS khớp (29 phút), GLS PASS cả 5 kiểu |

STA sau route (SPEF), ns:

| Corner | Setup | Hold | Vai trò |
|---|---|---|---|
| tt | 1,890 | 0,257 | gate |
| tt + OCV ±10 % | 1,320 | 0,069 | gate |
| ff_n40C_1v95 | 2,946 | 0,158 | gate |
| ss_100C_1v60 | −4,250 | 0,040 | hold là gate, setup chỉ báo cáo |

Đường dài nhất 8,1 ns ở tt thành 14,25 ns ở ss (chậm 1,76 lần): SoC chạy 100 MHz ở tt, khoảng 70 MHz ở ss. Lần chạy
21:06 cùng ngày (luật cũ, ss chặn gate) ra đúng các số này và dừng ở `asic_sta_ss_100C_1v60`.

### Agent `agent-20261205-225807` (`--rounds 2`): `KẾT QUẢ: OK`, 136,4 phút

| Bước | Vòng | Kết quả |
|---|---|---|
| Sim | r1 nhận | 6 phép kiểm mới (CSR, load/store nửa từ và byte, exception, ngắt UART + timer, timer tuần hoàn, đọc SPI flash memory-mapped); line 665 → 685, branch 621 → 733 (+18 %); firmware 3 480 byte |
| Sim | r2 loại | phép kiểm `misc` mới của agent in `FAIL` |
| FPGA | r1, r2 nhận | WNS 0,79 → 1,221 ns, P động −4,3 % (18,154 → 17,375 mW), LUT +1,9 %, FF giữ nguyên |
| ASIC | r1, r2 nhận | die −39,3 % (1 757 400 → 1 066 000 µm²), cell −1,0 %, công suất +1,9 % (r2 nhận theo luật đổi chác: die −16,6 % đổi công suất +1,4 %) |

STA bản ASIC tốt nhất (asic-r2): tt 1,617 / 0,289, tt + OCV 1,076 / 0,124, ff 2,754 / 0,170, ss −5,175 / 0,371 (setup /
hold, ns). Setup ss kém đi 0,93 ns so với baseline vì agent không bị chấm theo ss.

Ghi chú:
- Số FPGA giữa các vòng giờ chỉ do phần cứng: SAIF chạy cùng một tải cố định ở mọi vòng.
- fpga-r0 và asic-r0 bị đo lại vô ích (khoảng 46 phút, trùng từng số baseline) vì lỗi băm RTL bỏ sót một dòng giờ gen
  của LiteX; đã sửa sau lần chạy này. Không tính phần đó, agent mất khoảng 90 phút.

## 10. Baseline chuẩn bị board (06/12/2026)

`baseline-20261206-113426`, **`KẾT QUẢ: OK`**, 44,8 phút, 15 task CHIA. Khác lần 05/12: boot ROM đọc bỏ một word
(AR 52626), ảnh firmware ở 4 MiB trong flash, SCK 25 → 12,5 MHz, STA chỉ tt và tt + OCV ±10 % (người dùng chốt; ss/ff
bật lại bằng `asic.sta_lib_corners`). Agent chưa chạy lại trên baseline này.

| | 05/12 (`baseline-20261205-221405`) | 06/12 (`baseline-20261206-113426`) |
|---|---|---|
| Sim | PASS, 264 180 chu kỳ | PASS, 357 846 chu kỳ (chép ảnh chậm gấp đôi) |
| Coverage line / branch | 665/961 · 621/838 | 665/961 · 622/838 |
| FPGA OOC 100 MHz: WNS / WHS | 0,79 / – ns | 0,874 / 0,083 ns |
| LUT / FF | 1 638 / 1 428 | 1 638 / 1 428 |
| P động SAIF (tải cố định) | 18,154 mW | 16,486 mW (SCK chậm, ít hoạt động mỗi chu kỳ) |
| ASIC cell / die | 738 605 / 1 757 400 µm² | 738 586 / 1 756 130 µm² |
| Công suất ASIC | 36,16 mW | 36,262 mW |
| STA tt setup / hold | 1,89 / 0,257 ns | 1,952 / 0,245 ns |
| STA tt + OCV setup / hold | 1,32 / 0,069 ns | 1,171 / 0,056 ns |
| STA ss, ff | ss setup −4,25 ns (chỉ báo cáo), ff đạt | không chạy |
| Route / LVS | 8,4 / 29 phút | 9,1 / 29,5 phút |

DRC precheck sạch, LVS hộp đen khớp, antenna 0, GLS FPGA và ASIC PASS. LVS vẫn là bước dài nhất (66 % thời gian).

## 11. Baseline sau khi bỏ Chipyard (08/12/2026)

`baseline-20261208-204854`, **`KẾT QUẢ: OK`**, khoảng 1 giờ 2 phút (LVS 39 phút là bước dài nhất). Máy head bỏ Chipyard:
khối `sim` (lint, build testbench, GLS ASIC) chạy Verilator 5.020 của image `chia-litex` thay cho Verilator 5.022 của
Chipyard; `~/tools` (Vivado, ORFS, LiteX) chuyển sang ổ USB. Code project và flow không đổi so với mục 10.

| | 06/12 (Verilator 5.022) | 08/12 (Verilator 5.020) |
|---|---|---|
| Sim | PASS, 357 846 chu kỳ, 98 ký tự UART, 389 cảnh báo lint | giống hệt |
| Coverage line / branch | 665/961 · 622/838 | **853/961 · 664/838** |
| FPGA: LUT / FF, WNS, P động SAIF | 1 638 / 1 428, 0,874 ns, 16,486 mW | giống hệt |
| ASIC cell, STA tt / tt + OCV setup | 738 586 µm², 1,952 / 1,171 ns | giống hệt |
| DRC, LVS, GLS FPGA và ASIC | sạch, khớp, PASS | giống hệt |

Hành vi mô phỏng không đổi (cùng số chu kỳ, cùng ký tự UART), nên chênh lệch coverage đến từ cách hai bản Verilator đếm
điểm coverage. Từ 08/12/2026 chỉ so coverage giữa các lần chạy cùng bản 5.020; số coverage ở mục 4–10 (5.022) không so
trực tiếp với số mới.

## 12. Chạy trên board Arty A7-100T thật (09/12/2026)

Board: Arty A7 Rev E (`PB200-319`), XC7A100T CSG324, flash Spansion S25FL128S (`S25FL128SAG`, JEDEC ID 01 20 18).

| Bước | Kết quả |
|---|---|
| `board` trên cluster (`board-20261209-131004`) | `KẾT QUẢ: OK`, khoảng 1,5 phút. LUT 1 626, FF 1 455, WNS 1,123 / WHS 0,024 ns ở 100 MHz, slack SPI ra 2,191 / vào 3,434 ns, bitstream nén 718 855 byte, `.mcs` có firmware 1 440 byte ở 0x400000, GLS vỏ board PASS. Trùng từng số lần 06/12 |
| Chạy lại sau khi sửa `build.tcl` của kit (`board-20261209-135137`) | `KẾT QUẢ: OK`, 84 s, trùng từng số; nạp flash lại và UART PASS |
| Nạp SPI flash từ máy cắm board (Vivado 2025.1, JTAG) | xoá + ghi + verify 20 s, FPGA tự cấu hình lại từ flash (DONE = 1) |
| UART 1 Mbaud sau nút RESET (`scripts/board_uart.py`) | `CHIA firmware`, `cpu test: ok`, `sram test: ok`, `timer test: ok`, `RX?` (máy trả `CHIA`), `uart_rx test: ok`, `CHIA FW DONE` → **PASS** |

Đã kiểm trên phần cứng thật: boot ROM chép firmware từ SPI flash qua `STARTUPE2` (có lần đọc bỏ theo AMD AR 52626),
SCK 12,5 MHz, firmware chạy trong SRAM, UART hai chiều 1 Mbaud, bộ đồng bộ reset 2 flop với nút RESET của board. Đây là
bản FPGA (SRAM dạng LUTRAM/flop); bản ASIC với macro SRAM mới qua mô phỏng gate-level.

## 13. Agent trên baseline 08/12 (09/12/2026)

`agent-20261209-191904`, `--rounds 2`, baseline `baseline-20261208-204854` (mục 11). **`KẾT QUẢ: OK`**, 106,9 phút,
36 task, tối đa 5 task cùng lúc. Model Claude: opus. STA chỉ tt và tt + OCV 10 %, như baseline.

**Không có vòng r0.** Lần này sim-r2 đổi firmware nhưng FPGA và ASIC không đo lại phần cứng của baseline: bản sửa
`hw_sha` (bỏ dòng ngày giờ LiteX, ASIC không tính ảnh flash) chạy đúng trên cluster. Lần 04/12 mất 164,6 phút vì asic-r0
đo lại 53 phút.

**Sim**

| Vòng | Agent sửa | Line | Branch | Chu kỳ | Firmware | Kết quả |
|---|---|---|---|---|---|---|
| baseline | | 853 | 664 | 357 846 | 1 440 B | |
| sim-r1 | thêm kiểm `csr`, `mem`, `reload`, `flash`, `exc`, `irq` (ngắt timer, UART TX, phần mềm MSIP) | 874 | 775 | 2 000 000 (hết giờ) | 3 256 B | loại |
| sim-r2 | giữ 5 phép kiểm đã qua, `irq` bỏ MSIP | 874 | 775 | 684 383 | 3 168 B | nhận |

Tổng: line 853 → 874 (+2,5 %), branch 664 → 775 (+16,7 %) trên 961 / 838. sim-r1 treo ở phép kiểm `irq`: chờ ngắt phần
mềm MSIP nhưng RTL nối `softwareInterrupt` cứng 0. Vòng sau agent đọc log, tự tìm ra nguyên nhân và bỏ phần MSIP. Các
phép kiểm bắt buộc (`cpu`, `sram`, `timer`, `uart_rx`) giữ nguyên từng byte.

**FPGA** (cả hai vòng bị loại, giữ baseline)

| Vòng | Agent sửa | LUT | FF | WNS / WHS (ns) | Fmax ước (MHz) | P động SAIF (mW) | Kết quả |
|---|---|---|---|---|---|---|---|
| baseline | | 1 638 | 1 428 | 0,874 / 0,083 | 109,6 | 16,486 | |
| fpga-r1 | `power_opt_design` chỉ BRAM, directive `Explore` / `ExtraTimingOpt` / `AggressiveExplore` | 1 639 | 1 460 | 0,863 / 0,038 | 109,4 | 16,714 (+1,4 %) | loại |
| fpga-r2 | bỏ power opt; `opt_design -directive ExploreWithRemap`, `Explore` cho place/route, thêm `phys_opt_design` | 1 633 | 1 428 | 1,277 / 0,083 | 114,6 | 16,671 (+1,1 %) | loại (đổi chác không đủ) |

fpga-r2 tăng WNS 0,403 ns (4,0 % chu kỳ) nhưng P động tăng 1,1 %. Luật đổi chác cần lợi ≥ 5 lần hại, ở đây chỉ khoảng
3,6 lần, nên loại. SAIF FPGA chạy tải cố định `soc/power_fw`, nên firmware mới của Sim không làm đổi công suất FPGA.

**ASIC**

| Vòng | Agent sửa | Cell (µm²) | Die (µm²) | Util | Buffer clock | Setup tt / OCV (ns) | Hold OCV (ns) | P (mW) | Kết quả |
|---|---|---|---|---|---|---|---|---|---|
| baseline | | 738 586 | 1 756 130 | 42,3 % | 628 | 1,952 / 1,171 | 0,056 | 36,26 | |
| asic-r1 | `CORE_UTILIZATION` 40 → 55 | 731 325 | 1 277 850 | 57,6 % | 633 | 1,741 / 1,203 | 0,175 | 36,37 | nhận |
| asic-r2 | `CORE_UTILIZATION` 55 → 65 | 726 970 | 1 081 590 | 67,8 % | 639 | 1,461 / 0,905 | 0,173 | 36,92 | nhận (đổi chác) |

So với baseline: die −38,4 % (1,76 → 1,08 mm²), cell −1,6 %, số cell −0,7 % (12 458 → 12 365), công suất +1,8 %. asic-r1
tăng công suất 0,3 %, dưới ngưỡng 1 % nên tính là bằng. asic-r2 được nhận theo luật đổi chác: die −15,4 % so với công
suất +1,5 %. Mọi vòng qua đủ gate: DRC router và DRC precheck KLayout 0, antenna 0, LVS khớp, STA tt và tt + OCV đạt cả
setup lẫn hold, GLS ASIC PASS cả 6 kiểu giá trị đầu, chạy firmware mới của sim-r2.

**Thời gian**

| Việc | Thời gian |
|---|---|
| Claude, mỗi vòng | Sim 426 s và 71 s; FPGA 41 s và 56 s; ASIC 38 s và 27 s |
| Đo một vòng Sim (gen + build + chạy) | 8–11 s |
| Đo một vòng FPGA | 81–84 s |
| Đo một vòng ASIC | 44 phút (r1) và 49 phút (r2); route 12 và 17 phút, LVS 26 phút, DRC 3 phút, GLS 1,4 phút |

Ảnh cho slide: layout baseline ở `baseline-20261208-204854/asic/layout.png`, layout bản tốt nhất ở
`agent-20261209-191904/asic-r2/asic/layout.png`, trang tổng hợp `agent-20261209-191904/status.html` (đều trên máy head,
thư mục `~/chia_demo/litex-soc-mini/`).

## 14. Boot từ thẻ SD: baseline, board, agent (10/12/2026)

Từ 09/12/2026 SoC bỏ SPI flash, boot ROM đọc firmware từ thẻ microSD ở chế độ SPI (`soc.boot: sdcard`). Kiến trúc và
trình tự boot: README project mục Cấu hình. Các số dưới đây không so trực tiếp được với mục 1–13 (SoC khác: SPIMaster
thay LiteSPI, boot ROM khác, firmware boot qua thẻ).

**Trình tự boot.** Reset → boot ROM ở `0x0` (848 byte) → khởi động thẻ ở 400 kHz (80 xung, CMD0, CMD8, CMD55 + ACMD41,
CMD58, CMD16) → SCK 12,5 MHz, CMD17 đọc từng sector từ sector 64 → kiểm magic `CHIA` và kích thước → chép vào SRAM 4 KiB
→ nhảy tới `0x10000000`. Lỗi ở bước nào in `BOOT FAIL <mã>`. Đổi firmware trên board chỉ cần ghi lại thẻ và bấm RESET.

**Baseline** `baseline-20261210-094859`, **`KẾT QUẢ: OK`**, 55,3 phút.

| Bước | Số |
|---|---|
| Gen | firmware 1 432 byte, ảnh trên thẻ 1 440 byte (3 sector), boot ROM 848 byte |
| Sim | PASS sau 1 366 582 chu kỳ (flash: 357 846; phần lớn chênh lệch do khởi động thẻ ở 400 kHz, boot 2 lần); line 801/906, branch 657/804 |
| FPGA (ooc) | LUT 1 527, FF 1 377, WNS 0,652 / WHS 0,094 ns, P động SAIF 21,222 mW, GLS PASS |
| ASIC | cell 738 971 µm², die 1 759 540 µm², util 42,23 %, setup tt 1,38 / tt + OCV 0,806 ns, hold OCV 0,101 ns, P 37,269 mW; DRC, antenna 0, LVS khớp (30,4 phút), GLS PASS 6/6 |

**Board** `board-20261210-135727`, **`KẾT QUẢ: OK`**: LUT 1 507, FF 1 404, WNS 1,366 / WHS 0,024 ns, slack chân SPI thẻ ra
2,103 / vào 3,159 ns, bitstream 606 147 byte, `.mcs` chỉ có bitstream, GLS vỏ board (model thẻ SD) PASS. **Board thật
PASS**: Arty A7-100T Rev E + Pmod MicroSD ở cổng JD, thẻ microSD 8 GB ghi ảnh ở sector 64 bằng `scripts/sdcard_write.sh`;
bấm RESET, UART in đủ `cpu`, `sram`, `timer`, `uart_rx test: ok` và `CHIA FW DONE`.

**Agent** `agent-20261210-170434`, `--rounds 2`, **`KẾT QUẢ: OK`**, 124,2 phút, 36 task, tối đa 5 cùng lúc, Claude opus.
Lần đầu chạy với gate mới `agent.fw_cycles_ratio` (firmware ≤ 1,5 × chu kỳ baseline = 2 049 873). Hai lần chạy trước
cùng ngày bị loại cả 2 vòng FPGA vì GLS xsim quá giờ (firmware 3,37 triệu chu kỳ do phép kiểm chờ bus timeout); xem mục
Bài học dưới.

*Sim*

| Vòng | Agent sửa | Line | Branch | Chu kỳ | Firmware | Kết quả |
|---|---|---|---|---|---|---|
| baseline | | 801 | 657 | 1 366 582 | 1 432 B | |
| sim-r1 | thêm kiểm `csr`, `exc` (ecall, ngắt phần mềm, ngắt timer), `alu`, `periph`, `spi` | 828 | 749 | 2 331 240 | 2 672 B | loại |
| sim-r2 | bỏ ngắt phần mềm, gộp còn `csr` và `periph`, rút gọn để vừa 5 sector | 828 | 746 | 1 853 944 | 2 448 B | nhận |

Tổng: line 801 → 828 (+3,4 %), branch 657 → 746 (+13,5 %). sim-r1 hỏng 2 chỗ: `exc test: FAIL` (ngắt phần mềm MSIP
không bao giờ tới vì RTL nối cứng 0, như lần 09/12) và vượt giới hạn chu kỳ. Vòng sau agent tự tìm ra cả hai, còn tính
được mỗi sector 512 byte tốn khoảng 113 000 chu kỳ đọc thẻ (boot 2 lần), nên cắt firmware xuống 5 sector.

*FPGA*

| Vòng | Agent sửa | LUT | FF | WNS / WHS (ns) | Fmax ước (MHz) | P động SAIF (mW) | Kết quả |
|---|---|---|---|---|---|---|---|
| baseline | | 1 527 | 1 377 | 0,652 / 0,094 | 107,0 | 21,222 | |
| fpga-r1 | `power_opt_design`, directive `Explore` cho opt/place/route, `phys_opt_design -directive AggressiveExplore` sau place và route | 1 562 | 1 377 | 0,725 / 0,038 | 107,8 | 21,066 (−0,7 %) | nhận |
| fpga-r2 | thêm `synth_design -directive PowerOptimized_high`, `opt_design -directive ExploreWithRemap` | 1 513 | 1 377 | 0,648 / 0,038 | 106,9 | 20,874 (−0,9 %) | loại (đổi chác không đủ) |

fpga-r1 tốt hơn cả WNS lẫn công suất, LUT +2,3 %. fpga-r2 giảm LUT+FF 1,7 % và công suất thêm 0,9 % nhưng WNS mất
0,8 % chu kỳ; luật đổi chác cần lợi ≥ 5 lần hại nên loại. Mỗi vòng FPGA đo khoảng 16 phút: impl 83–87 s, SAIF + GLS xsim
867–884 s.

*ASIC*

| Vòng | Agent sửa | Cell (µm²) | Die (µm²) | Util | Buffer clock | Setup tt / OCV (ns) | Hold OCV (ns) | P (mW) | Kết quả |
|---|---|---|---|---|---|---|---|---|---|
| baseline | | 738 971 | 1 759 540 | 42,2 % | 563 | 1,380 / 0,806 | 0,101 | 37,27 | |
| asic-r1 | `CORE_UTILIZATION` 40 → 55 | 732 878 | 1 280 330 | 57,7 % | 660 | 1,748 / 1,216 | 0,229 | 38,88 | nhận (đổi chác) |
| asic-r2 | `CORE_UTILIZATION` 55 → 65, `CTS_BUF_LIST` = `clkbuf_4 clkbuf_8` | 727 903 | 1 083 690 | 67,7 % | 953 | 1,232 / 0,183 | 0,052 | 38,40 | nhận |

So với baseline: die −38,4 % (1,76 → 1,08 mm²), cell −1,5 %, công suất +3,0 %. asic-r1 nhận theo luật đổi chác (die
−27,2 % so với công suất +4,3 %). asic-r2 tốt hơn r1 ở cả die và công suất: buffer clock nhỏ hơn làm số buffer tăng 563 →
953 nhưng công suất clock giảm. Đổi lại slack setup tt + OCV còn 0,183 ns (baseline 0,806). Mọi vòng qua đủ gate: DRC 0,
antenna 0, LVS khớp, STA tt và tt + OCV đạt, GLS ASIC PASS 6/6 với firmware sim-r2.

*Thời gian*

| Việc | Thời gian |
|---|---|
| Claude, mỗi vòng | Sim 276 s và 138 s; FPGA 26 s và 35 s; ASIC 37 s và 43 s |
| Đo một vòng Sim | 9 s |
| Đo một vòng FPGA | khoảng 16 phút (impl 83–87 s, SAIF + GLS 867–884 s) |
| Đo một vòng ASIC | 42 phút (r1) và 52 phút (r2); route 10 và 19 phút, LVS 26 phút, DRC 3 phút, GLS 2–3 phút |

**Bài học từ hai lần chạy hỏng trước đó (cùng ngày).**
1. `agent-20261210-104641` và `agent-20261210-114412`: firmware agent thêm phép kiểm `buserr` chờ bus timeout 1 triệu
   chu kỳ, tổng 3,37 triệu chu kỳ. GLS FPGA chạy xsim trên netlist khoảng 3 500 chu kỳ/s, nên quá giới hạn 600 s. Nâng
   `sim.gls_timeout_s` lên 1800 vẫn không ăn vì `fpga/sim_cfg.tcl` sinh lúc baseline giữ giá trị cũ; sửa để task FPGA
   ghi lại theo cfg hiện hành.
2. Lần chạy tiếp theo qua được nhưng mỗi vòng FPGA khoảng 40 phút; người dùng dừng giữa chừng. Thêm gate
   `agent.fw_cycles_ratio` và dặn agent trong prompt không chờ bus timeout. Lần này firmware 1,85 triệu chu kỳ, mỗi vòng
   FPGA khoảng 16 phút.

Ảnh cho slide (máy head, `~/chia_demo/litex-soc-mini/`): layout `baseline-20261210-094859/asic/layout.png` và
`agent-20261210-170434/asic-r2/asic/layout.png`, trang tổng hợp `agent-20261210-170434/status.html`.
