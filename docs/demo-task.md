# Đề bài và demo: flow FPGA + ASIC với agent trong CHIA

Tài liệu chốt phạm vi trước khi thiết kế demo (20/11/2026). Chưa có gì trong file này được hiện thực hay
kiểm chứng; mọi con số thời gian là ước lượng.

Trên `setup`/`main` chỉ có `projects/demo-alu/`; các project khác nhắc tới ở đây nằm ở nhánh `demo`.

## Phần 1. Đề bài (task)

**Đề bài gốc:** Sử dụng framework CHIA để chạy một flow thiết kế vi mạch số mã nguồn mở cho cả FPGA và ASIC.
Mục tiêu: tận dụng LLM agent trong CHIA để thiết kế và tối ưu từng bước trong quá trình xây dựng SoC, đi từ FPGA
xuống ASIC bằng OpenROAD.

| Điểm | Đã chốt |
|---|---|
| Công cụ | FPGA: **Vivado** được phép. ASIC: **Yosys + OpenROAD (ORFS)**. |
| PDK | **sky130hd**. Có thể đổi sang **nangate45** nếu chạy nhanh hơn rõ rệt. |
| Thứ tự FPGA → ASIC | FPGA là **prototype kiểm chứng chức năng**. RTL đã chạy đúng trên FPGA mới đưa xuống ASIC. Không mang tối ưu của FPGA sang ASIC (xem [workflow-phases.md](workflow-phases.md)). |
| Đối tượng | **Một SoC**: CPU, bộ nhớ, bus, ngoại vi. **Chưa chốt lõi CPU** (Rocket hay lõi nhỏ như PicoRV32 đều được). Tiêu chí: đủ nhỏ để mọi bước chạy nhanh. |
| Agent | **Claude**, chạy trong khối `claude` của cluster. |
| Vai trò agent | Linh hoạt: tạo mới hoặc sửa RTL, testbench, phần mềm, constraint, config, script. |
| Phạm vi agent | Có thể ở **tất cả các bước**. Mỗi bước có agent cần gate (đúng/sai) và thước đo so với baseline. |
| Điểm cuối ASIC | **RTL → GDS**: synth, floorplan, place, CTS, route, kèm báo cáo timing, diện tích, công suất. |
| Điều phối | Mọi bước là node hoặc job của CHIA trên cluster theo khối ([cluster-blocks.md](cluster-blocks.md)). |

```
Spec ─► RTL SoC ─► Sim RTL + phần mềm ─► FPGA (Vivado): bitstream, chạy trên board
                                               │ chức năng đã kiểm chứng
                                               ▼
                        ASIC (Yosys + OpenROAD, sky130hd): synth → floorplan → place → CTS → route → GDS

   Ở mỗi bước: agent Claude tạo hoặc sửa → gate → đo → giữ hoặc loại            (CHIA điều phối)
```

## Phần 2. Demo

**Mục đích:** chứng minh đề bài ở phần 1 chạy được. Demo không phải đề bài.

**Hình thức:** **video** kèm slide PPT báo cáo.

**Yêu cầu chung:**
1. **Show rõ quy trình của framework:** cluster, node và job, agent hành động, gate, vòng phản hồi, timeline.
2. **Mọi bước tạo, sửa, kiểm tra đều nhanh** để quay được video. Bước nào cũng không cần phức tạp, chỉ cần chứng
   minh flow **đúng và đủ**.
3. **Nhánh ASIC ra GDS**, có hình layout.

Làm theo thứ tự: **Demo 1 (ALU) trước**. Demo 2 (SoC) chỉ làm nếu còn thời gian, dùng lại loop, node và khối của
Demo 1.

### Demo 1: mạch ALU, có và không có clock gating (làm trước)

Demo 1 gồm **hai demo riêng**, mỗi demo một thư mục, có file RTL, testbench, script và (sau này) constraint,
config, kết quả riêng. Hai demo không dùng chung file nào.

| Demo | Thư mục | RTL | Mô tả |
|---|---|---|---|
| **NoCG** | `projects/demo-alu/NoCG/` | `rtl/NoCG_alu.v` | Thanh ghi dùng clock enable thông thường (mux hồi tiếp) |
| **CG** | `projects/demo-alu/CG/` | `rtl/CG_alu.v` + `rtl/icg_sim.v` | Clock của thanh ghi vào/ra đi qua module `icg` |

**Đầu vào:** RTL **đưa sẵn** (không do agent viết), để baseline có đầu vào cố định. Cả hai là ALU 8 bit, 8 phép
tính (ADD, SUB, AND, OR, XOR, SHL, SHR, SLT): thanh ghi vào → ALU tổ hợp → thanh ghi ra, có `en`, cờ `zero`,
`carry`, `valid`, cùng giao diện cổng.

Demo CG có module `icg` là wrapper nhỏ, mỗi nơi một bản (bản sim: `icg_sim.v`):

  | Nơi chạy | Hiện thực ICG |
  |---|---|
  | Sim | Mô hình hành vi (latch + AND) |
  | FPGA | Baseline dùng **nguyên** `icg_sim.v` (Vivado ra latch + LUT trên đường clock, có cảnh báo gated clock). Đổi sang `BUFGCE` là việc của agent ở pha 2 |
  | ASIC | Cell `sky130_fd_sc_hd__dlclkp` của sky130hd |

**Flow:** CHIA chạy **nối tiếp** Sim → FPGA → ASIC. Bước sau chỉ chạy khi bước trước đạt gate.

```
<demo>/rtl/*.v                ─► 1. Sim (verilator) ── PASS ──► 2. FPGA (vivado) ── OK ──► 3. ASIC (ORFS sky130hd)
                                   testbench, chạy test          synth, P&R, .bit          synth → floorplan → place
                                                                                             → CTS → route → .gds
```

**Ba pha** (chạy riêng cho từng demo):

```
Pha 1: BASELINE (không có agent)
  *_alu.v ─► Sim ─► FPGA ─► ASIC      flow cơ bản, thiết lập mặc định; lưu mọi số liệu và báo cáo
                 │
                 ▼
Pha 2: AGENT (Claude trong CHIA)
  đọc báo cáo baseline từng bước ─► đánh giá ─► đề xuất thay đổi (RTL, constraint, config)
  ─► CHIA chạy lại ─► qua gate thì giữ, không thì loại
                 │
                 ▼
Pha 3: SO SÁNH
  bảng baseline / agent theo từng bước (Sim, FPGA, ASIC), mỗi demo một bảng
```

**Từng bước:**

| | Sim | FPGA | ASIC |
|---|---|---|---|
| Các bước | Verilator build (khối chipyard) → chạy test (khối verilator) | Vivado synth → P&R → bitstream, qua vỏ `fpga/fpga_top.v` | Yosys → floorplan → place → CTS → route → GDS |
| Gate (đúng) | Output khớp mô hình tham chiếu (`RESULT: PASS`) | Có `.bit`, WNS ≥ 0 | Có `.gds`, timing đạt, không lỗi |
| Sản phẩm (đủ) | Log `PASS` + waveform | `.bit` + báo cáo tài nguyên | `.gds` + ảnh layout + báo cáo diện tích |
| Thước đo | Đúng/sai; số cycle hoặc độ phủ test nếu có | LUT, FF, WNS/Fmax, công suất | Diện tích, số cell, WNS/Fmax, công suất |
| Khối cluster | `verilator` | `vivado` | `asic` |

**Vỏ FPGA** (`<demo>/fpga/fpga_top.v`): ALU có khoảng 30 cổng nên vỏ tự sinh kích thích (LFSR, rảnh 70 %) và tự kiểm tra
(MISR so với chữ ký tính bằng `golden_sig.py`), ra ngoài chỉ có `clk`, nút reset, 4 LED (nhịp, PASS, FAIL, đã xong khung
đầu). Đổi board chỉ sửa `arty_a7_100t.xdc`. Chưa có board thì dùng part `xc7a100tcsg324-1`, clock 100 MHz.

Agent Claude chạy ở khối `claude`. Ngoài đánh giá và tối ưu, agent có thể viết những thứ phụ của từng bước
(testbench, `.xdc` và top cho board, `config.mk` cho ORFS) và sửa khi một bước fail.

**Quy tắc so sánh công bằng:**
- Cùng file RTL gốc, cùng phiên bản công cụ, cùng board/part và PDK, cùng chu kỳ clock mục tiêu (hoặc ghi rõ nếu
  agent được phép đổi).
- Mọi thay đổi của agent phải qua lại gate Sim. Sai chức năng thì loại.
- Chạy baseline **hai lần** để đo nhiễu (P&R thường dao động khoảng 1–2 %). Chỉ tính là cải thiện khi vượt mức nhiễu.
- Mỗi demo (NoCG, CG) có baseline và phần agent riêng.
- "Không cải thiện" vẫn là kết quả hợp lệ và vẫn ghi vào slide. ALU nhỏ nên có thể ít chỗ để tối ưu.

**Slide:**
- Mở đầu: cluster CHIA và các khối.
- 3 slide chính: **Sim**, **FPGA**, **ASIC**. Cùng một bố cục: sơ đồ flow; agent đánh giá gì và đã đổi gì; sản phẩm
  cuối (`PASS`, `.bit`, ảnh GDS); bảng baseline / agent của từng demo; cuối cùng có thể đặt NoCG và CG cạnh nhau.
- Kết: bước tiếp theo (Demo 2).

**Rủi ro cần kiểm tra sớm:**
- CTS của OpenROAD có xử lý được cell ICG trên cây clock không. Nếu không, làm demo NoCG trước để chứng minh flow,
  demo CG xử lý sau.
- Loop "agent Claude ghi file rồi CHIA build/kiểm tra" chưa từng chạy: smoke test đầu tiên.
- Nếu chưa có board, nhánh FPGA dừng ở bitstream, vẫn đủ chứng minh flow.

### Demo 2: SoC (nếu còn thời gian)

Thay ALU bằng một SoC nhỏ, giữ nguyên loop, node và khối của Demo 1; chỉ đổi RTL, testbench và constraint.

- **Lõi đề xuất:** PicoRV32 (một file Verilog, rất nhỏ, từng dùng trên sky130 trong Caravel). Mini-SoC: PicoRV32,
  ROM chương trình 1–2 KB, RAM 256–512 B bằng flip-flop, UART, GPIO (LED, nút), timer.
- **Ứng dụng đề xuất:** Game of Life 16×16 real-time: UART in lưới mỗi nhịp timer, LED hiện số thế hệ.
- **Yêu cầu riêng:** SoC chạy real-time: sim RTL trước rồi nạp xuống FPGA, cùng phần mềm. Khác biệt giữa sim
  (chậm) và FPGA (thời gian thật) phải nhìn thấy được.
- **Nối từ Demo 1:** CPU rảnh giữa hai nhịp timer, nên clock gating CPU hoặc ngoại vi lúc chờ là ứng dụng tự nhiên
  (PicoRV32 không có WFI: thêm thanh ghi "sleep", timer đánh thức).

## Phần 3. Hệ quả và ràng buộc

### Board FPGA

Board sẽ mượn, **chưa chắc là Arty A7-100T**. Phần riêng của board phải tách gọn để đổi được: file top FPGA, file
`.xdc` (chân, clock), PLL/clock, part number. SoC, phần mềm và nhánh ASIC không phụ thuộc board.

- Shell Arty của Chipyard (đã ra bitstream, [cluster-blocks.md](cluster-blocks.md) mục 4) chỉ dùng được nếu board
  đúng là Arty A7-100T.
- Board Xilinx khác: Vivado vẫn dùng được, cần board file hoặc part tương ứng.
- Board **không phải Xilinx** (Lattice, Intel): Vivado không dùng được, nhánh FPGA phải đổi công cụ. Kiểm tra ngay
  khi biết board.
- FPGA nhỏ (ví dụ Artix-7 35T) có thể không chứa nổi SoC Rocket.

### Lõi CPU

| | Rocket (Chipyard) | Lõi nhỏ (ví dụ PicoRV32) |
|---|---|---|
| Đã có trên máy | RTL, sim, bitstream Arty, ORFS tới place | Chưa có gì |
| Tốc độ mỗi bước | Chậm: Vivado khoảng 11 phút, ORFS cả SoC hàng giờ, route chưa thử | Nhanh: ước lượng vài phút mỗi bước, chưa đo |
| Phụ thuộc board | Shell Chipyard gắn với Arty | Tự viết top, dễ đổi board |
| Ra GDS trên máy 23 GB RAM | Rủi ro cao | Khả thi |

Lõi nhỏ viết bằng Verilog (như PicoRV32) nằm ngoài Chipyard: không dùng được `ChiselBuildNode`, shell Arty,
`uart_tsi`. Phải tự dựng top SoC, testbench Verilator, top FPGA và config ORFS; các khối cluster (`verilator`,
`vivado`, `asic`, `claude`) vẫn dùng lại được, node CHIA viết riêng. Bộ nhớ trong ASIC cần chọn: RAM bằng flip-flop
(giữ rất nhỏ) hoặc macro/fakeram (`docs/fakeram-sky130.md` của nhánh `project/soc-fmax-sky130`).

### PDK

Với SoC nhỏ, ước lượng thời gian ORFS của sky130hd và nangate45 không chênh nhiều. sky130hd là PDK thật nên GDS có
giá trị hơn khi trình bày. Máy đã chạy cả hai (`nangate45/gcd` tới `VERIFY_OK`, sky130hd tới place). Chọn bằng cách
đo baseline trên cả hai.

### Agent Claude

Khối `claude` đã lên được trong cluster (`chia-up-blocks.py`), nhưng **chưa có loop nào cho Claude sửa file rồi CHIA
build/kiểm tra** trên Chipyard 1.15.0. Đây là mảnh cần smoke test đầu tiên.

## Còn mở

1. **Board cụ thể** (hãng, part). Có board mới chốt được nhánh FPGA.
2. **Lõi CPU cho Demo 2:** đề xuất PicoRV32, chốt khi bắt đầu Demo 2.
3. **RTL cho Demo 1:** đã duyệt. Bước Sim mỗi demo ở `projects/demo-alu/<NoCG|CG>/sim/` (`tb_<module>.v`, `run_sim.sh`).
   Baseline bước Sim qua CHIA (`baseline.py`) đã chạy thật 20/11/2026, cả hai demo `RESULT: PASS`. Bước FPGA **đã chạy
   thật 21/11/2026** (Vivado 2025.1 ở khối vivado, khoảng 64 s mỗi demo, cả hai `KẾT QUẢ: OK`):

   | Demo | LUT | FF | BUFG | WNS (ns) | WHS (ns) | Công suất tổng / động (W) | Cảnh báo |
   |---|---|---|---|---|---|---|---|
   | NoCG | 138 | 139 | 1 | 4,579 | 0,024 | 0,099 / 0,002 | 1 |
   | CG | 140 | 141 | 1 | 1,502 | 0,052 | 0,102 / 0,005 | 4 |

   Số liệu tính cả vỏ `fpga_top` (LFSR, MISR, bộ đếm). CG trên FPGA **kém hơn** NoCG: clock đi qua latch + LUT nên WNS
   giảm khoảng 3 ns và công suất động tăng. Đây là chỗ cho agent ở pha 2 (đổi sang `BUFGCE`).
   Bước ASIC **đã chạy thật 21/11/2026** (ORFS sky130hd ở khối asic, `asic/config.mk` gần mặc định, clock 10 ns; CG dùng
   `asic/icg_sky130.v` = `sky130_fd_sc_hd__dlclkp_1`). Cả ba bước qua gate, hai demo `KẾT QUẢ: OK`, khoảng 2,5 phút mỗi demo:

   | Demo | Diện tích (µm²) | Util | Cell | Flop | ICG | Buffer clock | Setup / hold WS (ns) | Công suất (mW) | DRC | Route (s) |
   |---|---|---|---|---|---|---|---|---|---|---|
   | NoCG | 3078 | 44,8 % | 356 | 31 | 0 | 9 | 6,815 / 0,493 | 0,368 | 0 | 35 |
   | CG | 2975 | 46,9 % | 306 | 31 | 2 | 18 | 6,957 / 0,406 | 0,324 | 0 | 113 |

   Trên ASIC, CG **tốt hơn** NoCG (ngược với FPGA): bỏ mux hồi tiếp nên ít hơn 50 cell, diện tích giảm 3 %, công suất giảm
   12 %, đổi lại buffer clock tăng gấp đôi. CTS của OpenROAD xử lý được cell ICG (rủi ro ở trên đã gỡ). Công suất là ước
   lượng của OpenSTA với hoạt động mặc định, không phải từ VCD. Thời gian route CG dài gấp 3 lần, chưa rõ lý do (cần chạy
   lại để xem có phải nhiễu).
   Baseline chạy lần hai (21/11/2026) ra **đúng từng số** ở cả ba bước, kể cả thời gian route (CG vẫn 113 s): công cụ
   tất định, nhiễu bằng 0, nên ngưỡng so sánh ở pha 2 chỉ bỏ qua sai khác làm tròn.
   **Pha 2** (`agent.py`, mỗi demo một bản). Mỗi bước tối đa `--rounds` vòng (mặc định
   2): Claude Code ở khối `claude` đọc báo cáo của bản tốt nhất, sửa file được phép ngay trong thư mục vòng, CHIA đo lại
   trên các khối như baseline. Phạm vi sửa: Sim chỉ `sim/tb_*.v` (thêm kiểm tra, nhận khi số lần kiểm tra tăng); FPGA chỉ
   `fpga/` (`build.tcl`, `sources.f`, file `.v` mới riêng cho FPGA; gate thêm `tb_fpga_top` trong xsim có UNISIM); ASIC
   chỉ `asic/config.mk`. `rtl/`, `.xdc`, `.sdc` cố định; sửa ngoài phạm vi bị hoàn lại. Nhận vòng khi không kém ở chỉ số
   nào và tốt hơn ở ít nhất một. Kết quả: `results/compare.md` (bảng baseline / agent cho slide). Đã thử trong sandbox với
   Claude, Vivado, ORFS giả (Verilator thật): nhận/loại đúng, sửa `rtl/` bị hoàn lại. `fpga/build.tcl` giờ đọc danh sách
   file từ `fpga/sources.f` (cùng tập file như trước). `projects/demo-alu/clean_runs.py` dọn các lần chạy cũ trong
   `WORK_DIR`.
   **Chạy thử thật NoCG `--rounds 1` (21/11/2026, `KẾT QUẢ: OK`):** Claude ở khối `claude`, Verilator/Vivado/xsim/ORFS
   thật, `build.tcl` đọc `sources.f` chạy được.
   - Sim NHẬN: thêm kiểm tra độ trễ đúng 2 cạnh, giá trị biên, dịch với `b[7:3]≠0`, reset giữa chừng; checked 6272 → 6888.
   - FPGA LOẠI: agent ánh xạ tay ALU lên LUT6_2 + CARRY4 (`fpga/NoCG_alu.v`) và thêm directive place/route; đo thật kém
     hơn (WNS 4,579 → 4,373, LUT+FF 277 → 309). Gate chặn đúng, bản baseline giữ nguyên.
   - ASIC NHẬN: `ABC_AREA=1`, `CORE_UTILIZATION` 40 → 55, `PLACE_DENSITY` 0,65 → 0,75: diện tích cell −1,2 %, die −27,5 %,
     công suất −2,2 %, setup WS 6,815 → 7,025 ns, DRC 0.
   - Lỗi lộ ra và đã sửa: (1) bước FPGA/ASIC lấy báo cáo từ thư mục vòng sim được nhận (không có báo cáo FPGA/ASIC), nên
     agent ASIC chỉ thấy `metrics.json`; giờ mỗi bước lấy báo cáo từ baseline hoặc vòng được nhận của chính bước đó;
     (2) câu gate Sim trong prompt ghi ngược ("accepted if checked does not increase"), agent tự nhận ra; đã sửa.

   **Chạy chính `--rounds 2`, cả hai demo (21/11/2026, `KẾT QUẢ: OK`, không có `CẢNH BÁO: context`):** NoCG
   `agent-20261121-141430`, CG `agent-20261121-143619`. Vòng được nhận ở cả hai: `sim-r1`, `sim-r2`, `asic-r1`, `asic-r2`.

   | | NoCG baseline → agent | CG baseline → agent |
   |---|---|---|
   | Sim: số lần kiểm tra (PASS) | 6272 → 542 046 | 6272 → 1 509 090 |
   | FPGA | cả 2 vòng LOẠI, giữ baseline | cả 2 vòng LOẠI, giữ baseline |
   | ASIC: diện tích cell (µm²) | 3077,95 → 3021,65 (−1,8 %) | 2975,35 → 2835,22 (−4,7 %) |
   | ASIC: diện tích die (µm²) | 7534,24 → 4641,70 (−38,4 %) | 6925,57 → 5504,90 (−20,5 %) |
   | ASIC: công suất (mW) | 0,368 → 0,361 (−1,8 %) | 0,324 → 0,302 (−6,8 %) |
   | ASIC: setup / hold WS (ns) | 6,815 → 7,034 / 0,493 → 0,481 | 6,957 → 7,042 / 0,406 → 0,404 |
   | ASIC: số cell, DRC | 356 → 468, 0 | 306 → 386, 0 |

   - Sim: vòng 1 thêm quét op × a × biên b, mẫu `en`, reset giữa chừng, độ trễ valid; vòng 2 vét cạn ADD/SUB/SLT 256×256 và
     đếm các kiểm tra giữ giá trị. CG thêm đếm cạnh `gclk_in`/`gclk_out` (không xung giả). VCD mặc định lên khoảng 90 MB.
   - ASIC: NoCG `ABC_AREA=1`, rồi nén `CORE_UTILIZATION` 40 → 55 → 65, `PLACE_DENSITY` 0,65 → 0,75 → 0,85. CG `ABC_AREA=1`, rồi
     `CORE_UTILIZATION` 40 → 50 và `DONT_BUFFER_PORTS=1`. Số cell tăng vì ABC theo diện tích dùng nhiều cell nhỏ hơn. NoCG r2
     được nhận dù công suất +0,4 % (trong ngưỡng 1 % của luật ASIC).
   - FPGA, 4 vòng LOẠI theo luật Pareto chặt (không chỉ số nào kém hơn; LUT+FF chỉ cho lệch 0,5 ô):
     - NoCG r1 (retiming + ánh xạ tay LUT6_2/CARRY4 + directive): WNS 4,579 → 4,94 nhưng P động 0,002 → 0,005, LUT+FF 277 → 302.
     - NoCG r2 (dùng chung bộ cộng ADD/SUB/SLT): LUT+FF 277 → 262 nhưng WNS 4,579 → 4,212.
     - CG r1 (`icg_fpga.v` là AND khi tổng hợp + `-gated_clock_conversion auto`): WNS 1,502 → 4,499, P động 0,005 → 0,002, nhưng
       LUT+FF 281 → 284 (+3 ô, +1,1 %). Vòng đáng nhận nhất về kỹ thuật nhưng bị luật chặn.
     - CG r2 (`CG_alu_fpga.v` dùng CE, không latch, retiming): WNS 1,502 → 4,436 nhưng LUT+FF 281 → 312.
   - Quyết định (21/11/2026): **giữ nguyên luật FPGA**; slide trình bày CG r1 như một đánh đổi bị luật chặn.

   **Trang trạng thái `status.html` (21/11/2026, chưa chạy thật):** `status_page.py` (giống hệt ở `NoCG/` và `CG/`).
   `baseline.py` và `agent.py` ghi `<run_dir>/status.html` sau mỗi sự kiện: ba ô Sim → FPGA → ASIC, task CHIA đang chạy
   trên khối nào, bảng baseline / tốt nhất, thẻ từng vòng (NHẬN/LOẠI, lý do, phần tóm tắt của agent), ảnh layout baseline
   và bản tốt nhất. Trang tự làm mới 3 giây khi chưa xong; mở bằng trình duyệt (`file://`), không cần server. Dựng lại từ
   lần chạy đã xong: `python status_page.py <run_dir>`. Đã thử trong sandbox với dữ liệu giả (render, chụp Chromium);
   chưa thử với job thật.
   Giao diện tối. Mở `file://` trên máy người dùng không được: `xdg-open` trong PATH là bản distrobox (`You must run
   distrobox-host-exec inside a container!`), và job chạy dưới Ray job server nên không tự mở trình duyệt được. Vì vậy
   có `projects/demo-alu/run_demo.py`: chọn run_id, phục vụ `<WORK_DIR>/demo-alu` ở `http://127.0.0.1:8765` (trang chờ tự
   làm mới khi job chưa ghi trang), mở trình duyệt (`/usr/bin/xdg-open`, `gio open`, Firefox Flatpak), rồi `chia job submit`.
   `run_demo.py show <run_dir>` xem lại lần chạy cũ. Đã thử trong sandbox (server, trang chờ, lệnh submit với `chia` giả);
   chưa thử trên máy người dùng.

   **Củng cố Demo 1 (từ 24/11/2026).** Kế hoạch đã chốt với người dùng, mục tiêu là kết quả đủ và đúng quy trình:
   (1) LVS cho ASIC; (2) Sim đo coverage, luật nhận đổi sang coverage; (3) FPGA: hai demo cùng một tần số, bản CG cho
   FPGA dùng BUFGCE/CE (file riêng trong `fpga/`), bảng Fmax, công suất từ SAIF chỉ tính phần ALU, quét tỉ lệ rảnh;
   (4) chạy lại baseline + agent. Hoãn: công suất ASIC từ VCD, MMCM trên board.
   **LVS, chạy thật 25/11/2026:** task `asic_lvs` sau `finish` chạy `make lvs` của ORFS (bản trên máy: KLayout 0.30.12,
   deck Ruby `sky130hd.lylvs`). Gate ASIC thêm "LVS khớp", ở cả baseline và agent. `baseline.py --stages asic`: NoCG và
   CG đều `lvs: match` (log `Congratulations! Netlists match.`), khoảng 2,4 s; mọi số khác trùng từng số với lần 21/11.
   Thử cố ý làm sai (25/11/2026, chạy thật): đổi chỗ dây CLK và D của flop `a_q[0]` trong `6_final_concat.cdl` thì LVS báo `ERROR : Netlists don't match`, nên gate chặn được
   lỗi thật (lần thử đầu không sửa được dòng nào vì CDL viết một instance trên nhiều dòng `+`). Chưa: chạy agent ASIC với
   gate LVS.
   **Coverage ở bước Sim (25/11/2026, chạy thật trên cluster bằng Verilator 5.022, trùng số với sandbox 5.020):** `sim/fcov_<DUT>.sv` (cố định, `bind`
   vào DUT) định nghĩa bin functional coverage theo đặc tả: kết quả 0/khác 0 từng phép, carry/borrow, mọi độ dịch và
   `b[7:3]≠0`, SLT có dấu, tràn có dấu, mẫu `en`, reset giữa chừng; CG thêm `en` đổi trong pha clk = 1. In
   `FCOV: hit= total=` và `FCOV_MISS:`. Verilator build có `--coverage`; `sim/sim_main.cpp` thay main của `--binary` (bản
   đó không ghi `coverage.dat`); line/toggle/branch chỉ tính file RTL của DUT. Verilator 5.020 không hỗ trợ `##` trong
   `cover property`, còn `cover property` trong `generate` bị gộp thành một điểm, nên bin viết bằng thanh ghi. Baseline:
   NoCG 51/55 bin (thiếu 4 bin reset), line 15/16, toggle 62/62, branch 8/8; CG 51/57 (thiếu 4 bin reset + 2 bin `en`
   trong pha clk = 1), line 14/15, toggle 68/69, branch 8/10. Đã thử bằng testbench sửa tạm: mọi bin NoCG đều gặp được.
   **Luật Sim mới:** PASS, không loại coverage nào của DUT giảm, số bin functional tăng (đủ mọi bin rồi thì line/toggle/
   branch phải tăng); `checked` chỉ để báo cáo; testbench tham chiếu `u_fcov` hoặc tắt coverage thì bị loại.
   **FPGA (25/11/2026, viết xong, chưa chạy Vivado thật):** clock tách ra `fpga/clock.xdc` (baseline ghi theo
   `--fpga-period`), `build.tcl` đọc thêm `synth_opts.tcl` (biến thể, generic). Biến thể FPGA (`baseline.py FPGA_VARIANTS`):
   NoCG `rtl`; CG `latch` (như cũ), `bufgce` (`icg_fpga_bufgce.v`), `ce` (`icg_fpga_ce.v` là AND khi tổng hợp +
   `-gated_clock_conversion auto`, latch khi mô phỏng). Công suất: `power_saif.tcl` (cố định) ghi netlist sau route, xsim
   chạy `tb_power.v` 20 000 chu kỳ ở đúng chu kỳ clock, ghi SAIF, `read_saif` rồi `report_power` đơn vị mW; số liệu: P động,
   P `u_alu`, độ tin cậy, tỉ lệ net khớp; vector-less giữ để đối chiếu. `fpga_top` có tham số `EN_THR` (tỉ lệ gửi phép/128,
   mặc định 38 như cũ, chữ ký cũ giữ nguyên). Gate: có `.bit`, đúng clock, đo được SAIF; baseline không đạt timing thì ghi
   lại và vẫn chạy tiếp; agent phải đạt WNS ≥ 0 và WHS ≥ 0, được nhận ngay nếu bản tốt nhất chưa đạt, còn lại Pareto với P
   động SAIF (ngưỡng 0,02 mW). `fpga_sweep.py fmax|power` cho bảng Fmax và bảng công suất theo tỉ lệ gửi phép.
   Hoãn: MMCM (clock > 100 MHz trên board thật cần MMCM; bảng Fmax và công suất là số của công cụ).
   **FPGA chạy thật 25/11/2026** (`baseline.py --stages fpga`, 100 MHz, gửi phép 38/128). Build trùng từng số với 21/11
   (NoCG LUT 138, FF 139, WNS 4,579). Hai lỗi SAIF đã gỡ: xelab thiếu `-debug typical` (`open_saif`: Simulator 45-10
   "compiled without trace information"); trước đó đoán nhầm là do `$finish`.

   | | LUT | FF | BUFG | WNS (ns) | Fmax ước lượng | P động SAIF | P u_alu SAIF | P động vector-less |
   |---|---|---|---|---|---|---|---|---|
   | NoCG | 138 | 139 | 1 | 4,579 | 184,5 MHz | 2,743 mW | 1,003 mW | 2,000 mW |
   | CG bufgce | 138 | 139 | 3 | 4,085 | 169,1 MHz | 4,063 mW | 1,876 mW | 6,000 mW |
   | CG ce | 145 | 139 | 1 | 4,499 | 181,8 MHz | 2,729 mW | 1,008 mW | 2,000 mW |

   Độ tin cậy `High`, net khớp SAIF 75–77 %. BUFGCE thêm 2 mạng clock toàn cục cho khoảng 30 flop nên tốn hơn; CE đưa mọi
   flop về clock liên tục nên gần như trùng NoCG (trên FPGA chỉ BUFGCE thật sự dừng clock). Chưa: biến thể latch có SAIF,
   quét Fmax, quét tỉ lệ gửi phép.
   **Quét Fmax, chạy thật 25/11/2026** (`fpga_sweep.py fmax`, độ phân giải 0,1 ns, mỗi lần build khoảng 63–70 s):

   | Cấu hình | Fmax | Chu kỳ đạt / trượt (ns) | LUT tại Fmax | BUFG | Ghi chú |
   |---|---|---|---|---|---|
   | NoCG | 227,3 MHz | 4,4 / 4,3 | 188 | 1 | |
   | CG latch | 128,2 MHz | 7,8 / 7,7 | 140 | 1 | trượt vì hold (WHS −0,059 … −0,333), setup còn dư |
   | CG bufgce | 196,1 MHz | 5,1 / 5,0 | 142 | 3 | |
   | CG ce | 232,6 MHz | 4,3 / 4,2 | 193 | 1 | ngang NoCG (chênh 5 MHz là nhiễu của heuristic Vivado) |

   Ở clock chặt Vivado nhân bản logic (LUT 138 → khoảng 190). Kết quả không đơn điệu theo chu kỳ (CG ce 4,3 ns đạt, NoCG
   4,3 ns trượt), nên Fmax có sai số cỡ 0,1–0,2 ns. Đề xuất clock chung cho bước FPGA: 5,3 ns (188,7 MHz), mức cao nhất mà
   NoCG, bufgce, ce cùng đạt (bufgce đã đạt đúng ở 5,3 ns, WNS 0,331); bản latch không đạt ở mức này.
   **Công suất SAIF theo tỉ lệ gửi phép, chạy thật 25/11/2026** (`fpga_sweep.py power --period 5.3`, 188,7 MHz, 20 000 chu
   kỳ, net khớp 74–77 %, độ tin cậy High). P động (mW), trong ngoặc là P `u_alu`:

   | Gửi phép | NoCG | CG latch | CG bufgce | CG ce |
   |---|---|---|---|---|
   | 10 % | 4,21 (1,09) | 6,19 (2,10) | 8,50 (3,25) | 4,03 (1,09) |
   | 30 % | 5,58 (1,99) | 6,60 (2,69) | 9,36 (4,27) | 5,19 (1,96) |
   | 70 % | 7,74 (3,77) | 9,17 (4,49) | 10,25 (5,19) | 7,79 (3,73) |
   | 100 % | 8,88 (4,52) | 10,42 (5,24) | 11,67 (6,05) | 8,42 (4,32) |

   Vector-less báo 4 mW (NoCG, ce) hoặc 9–13 mW (latch, bufgce) ở mọi tỉ lệ: không thấy hoạt động. SAIF tăng theo hoạt
   động. Trên FPGA không cách gating nào tốt hơn NoCG, kể cả rảnh 90 %: bufgce +2,8…+4,3 mW (2 mạng clock toàn cục cho
   khoảng 30 flop), latch +1…+2 mW, ce ngang NoCG (−7 %…+0,6 %, trong dao động P&R; cấu trúc sau chuyển đổi giống NoCG).
   Bản latch ở 5,3 ns có WNS 0,000 (time borrowing qua latch): đạt ở 10/30/70 %, trượt ở 100 % (−0,187 ns).
   Lỗi đã gỡ trước đó: `xelab -generic_top PERIOD_PS=5300` làm xsim đổi tên scope gốc thành `tb_power(PERIOD_PS=5300)`,
   `log_saif` không thấy `/tb_power/dut`, SAIF rỗng (`DURATION 0`), `read_saif` chỉ khớp 3/411 net (độ tin cậy Medium, số
   gần bằng vector-less) mà không báo lỗi. Giờ chu kỳ truyền bằng `xvlog -d`, SAIF rỗng thì dừng, khớp < 50 % thì gate FPGA
   không qua.
   **Luật FPGA đổi (người dùng chốt 25/11/2026, trước khi chạy lại agent):** WNS và P động SAIF không được kém; LUT+FF
   được kém tối đa 3 % (trước đó ±0,5 ô); vẫn phải tốt hơn ở ít nhất một. Lý do: ở 188,7 MHz, chuyển CG từ latch sang CE
   giảm P động 6,60 → 5,19 mW và tăng WNS 0 → 0,52 ns nhưng LUT+FF 283 → 287; Pareto chặt sẽ loại như CG r1 ngày 21/11.
   Clock FPGA của lần chạy lại: 5,3 ns cho cả hai demo (`--fpga-period 5.3`).
   **Baseline đủ ba bước với luật mới, chạy thật 25/11/2026** (`run_demo.py <demo> baseline --fpga-period 5.3`):
   NoCG `baseline-20261125-213938` và `-214405` (hai lần ra đúng từng số, kể cả P SAIF), CG `baseline-20261125-214709`.
   Sim như `--stages sim`; FPGA 188,7 MHz: NoCG WNS 0,588 ns, P động SAIF 5,575 mW; CG latch WNS 0,000 (time borrowing,
   tính là đạt), WHS 0,148, P động 6,602 mW, 4 cảnh báo; ASIC trùng 21/11, LVS khớp. `run_demo.py` chạy thật lần đầu: submit
   job, mở trình duyệt bằng `/usr/bin/xdg-open`, trang trạng thái phục vụ ở 127.0.0.1:8765.
   **Thành phần công suất SAIF** (`power_saif.rpt` mục 1.1, 5,3 ns, gửi phép 30 %): NoCG / CG bufgce: Clocks 2,627 / 6,268,
   Slice Logic 1,358 / 1,344 (Register 0,115 / 0,115), Signals 1,470 / 1,627 mW. 96 % phần tốn thêm của bufgce nằm ở mạng
   clock; cả 139 flop chỉ 0,115 mW, nên phần gating tiết kiệm được nhỏ hơn nhiều chi phí 2 mạng clock toàn cục.
   **Agent `--rounds 2` với luật mới, chạy thật 25/11/2026:** NoCG `agent-20261125-215351` (mốc `baseline-20261125-214405`),
   CG `agent-20261125-220808` (mốc `baseline-20261125-214709`), cả hai `KẾT QUẢ: OK`.
   - Sim (hợp lệ): NoCG r1 NHẬN, bin 51 → 55/55, `checked` 6272 → 6281; r2 agent không đổi gì (đã đủ bin). CG r1 NHẬN, bin
     51 → 57/57, branch 8 → 10, `checked` 6272 → 6287; r2 không đổi. Luật cũ (21/11) dẫn agent thêm 500 nghìn–1,5 triệu
     phép so sánh; luật coverage chỉ cần thêm khoảng 10–15 phép đúng chỗ (reset giữa chừng, `en` trong pha clk = 1).
   - ASIC (hợp lệ, mọi vòng qua gate có LVS): NoCG r1 NHẬN (cell 3077,95 → 3042,92 µm², die 7534,24 → 5459,73 µm² −27,5 %,
     P 0,3677 → 0,3624 mW), r2 LOẠI (cell −3 % nhưng P +5,8 %). CG r1 NHẬN (cell 2975,35 → 2930,31, die 6925,57 → 5017,60
     −27,5 %, P 0,3235 → 0,3029 mW), r2 NHẬN (cell → 2730,12, P → 0,2540 mW; tổng so baseline: cell −8,2 %, P −21,5 %).
   - FPGA: KHÔNG HỢP LỆ. Vòng đầu chép cây project (`fpga/clock.xdc` 10 ns, không có `synth_opts.tcl`) thay cho bản chuẩn
     bị như baseline (5,3 ns), nên vòng chạy ở 100 MHz mà so với baseline 188,7 MHz (CG fpga-r1 WNS 4,579, P 2,743 mW trùng
     đúng NoCG ở 10 ns). Gate clock chỉ so với `clock.xdc` của chính vòng nên không bắt được. Đã sửa (`agent.py` dựng
     `<run>/source` bằng `prepare_fpga` theo `params["fpga"]`, gate so chu kỳ với baseline); chạy lại riêng `--steps fpga`.
   **Chạy lại bước FPGA của agent (25/11/2026, hợp lệ):** NoCG `agent-20261125-222617`: r1 (`NoCG_alu_fpga.v`, `sources.f`)
   LOẠI (WNS 0,588 → 0,303, LUT+FF 280 → 265), r2 (`build.tcl`) LOẠI (không tốt hơn). CG `agent-20261125-223205`: r1
   (`build.tcl`, `sources.f`) NHẬN (WNS 0 → 0,462, P động 6,602 → 5,174 mW, LUT+FF 283 → 286, +1,1 % trong ngưỡng 3 %), r2
   (`CG_alu_fpga.v`, `build.tcl`, `sources.f`) LOẠI (P động 5,174 → 5,446). Bảng tổng hợp trong `REPORT.md` mục 9.
   CG fpga-r1 (diff thật): `sources.f` `../rtl/icg_sim.v` → `icg_fpga_ce.v`; `build.tcl` thêm `-gated_clock_conversion auto`
   (nếu `synth_opts.tcl` chưa có) và `-directive Explore` cho place/route. Agent chẩn đoán từ báo cáo: WNS 0 do time
   borrowing, đường găng cnt → en → latch nửa chu kỳ 2,65 ns, 2 TIMING-14, clock 3,28 mW; dự đoán P động "giảm nhẹ hoặc giữ
   nguyên", đo thật −21,6 %.
   **Gate sign-off bổ sung (25/11/2026, chạy thật baseline cả hai demo, `KẾT QUẢ: OK`):** người dùng duyệt mục 1–4: (1) DRC KLayout `make drc`
   (`asic_drc`, bộ luật `drc/sky130hd.lydrc` có trên máy); (2) mô phỏng gate-level: FPGA `fpga/tb_gls.v` trên netlist sau
   route (một khung 1 048 576 chu kỳ, kiểm LED PASS), ASIC `asic/gls/tb_gls_<DUT>.v` (testbench baseline bỏ kiểm tra hộp
   trắng) trên `6_final.v` + model cell Yosys từ `.lib` tt (`asic_gls_prep` ở khối asic) + `asic/gls/cells_extra.v` (dlclkp viết
   tay vì `.lib` mô tả bằng statetable), chạy Verilator ở khối chipyard (`asic_gls`); (3) STA sau route `asic/signoff.tcl` qua
   `make run RUN_SCRIPT=` của ORFS: corner tt (đọc `6_final.spef`) và tt + OCV ±10 % (`set_timing_derate`); trên máy chỉ có
   `.lib` tt nên chưa có corner ss/ff thật (script tự nhận nếu thêm `.lib` vào `platforms/sky130hd/lib`); antenna từ metrics
   `detailedroute__antenna__violating__nets` = 0; (4) lint `verilator --lint-only -Wall` RTL sạch (gate ở `sim_build`),
   methodology FPGA: Critical Warning/Error = 0 (`signoff_met`; baseline ghi lại, agent phải đạt).
   Thử trong sandbox: GLS ASIC với netlist Yosys + `.lib` tt PASS cả hai demo; cố ý bỏ latch trong model dlclkp thì
   testbench báo lỗi (xung clock giả); `tb_gls.v` FPGA chạy trên RTL bằng iverilog PASS.
   Chạy thật (`run_demo.py <demo> baseline --fpga-period 5.3`): NoCG `baseline-20261125-230550`, CG `baseline-20261125-231121`.
   Lint 0 cảnh báo; methodology NoCG 0 critical, CG latch 2 critical TIMING-14 (cảnh báo, job chạy tiếp); GLS FPGA PASS cả hai;
   DRC KLayout 0, antenna 0, LVS khớp; STA tt setup/hold WS NoCG 6,815/0,493, CG 6,957/0,406 ns; tt + OCV ±10 % NoCG
   6,477/0,447, CG 6,789/0,350 ns; GLS ASIC PASS (6 272/6 272) cả hai. Số khác trùng baseline 21:44/21:47. Lần đầu STA lỗi
   `wrong # args: should be "load_design design_file"` (ORFS bản mới chỉ nhận `.odb`); `signoff.tcl` giờ dò số tham số, đọc
   lại SDC nếu không có clock, và gate đòi clocks > 0. `clean_runs.py` dọn thêm `sweep-*` và thư mục mô phỏng mới.
   **Agent `--rounds 2` với đủ gate (26/11/2026, chạy thật, `KẾT QUẢ: OK` cả hai):** NoCG `agent-20261126-082319`: sim-r1
   NHẬN (51 → 55 bin, checked 6 277), sim-r2 không đổi; fpga-r1 LOẠI (`build.tcl`, không tốt hơn), fpga-r2 LOẠI
   (`NoCG_alu_fpga.v`, LUT+FF 280 → 273 nhưng WNS 0,588 → 0,456); asic-r1 NHẬN (cell 3 042,92, die 5 459,73, P 0,362 mW, trùng
   25/11), asic-r2 LOẠI (công suất +1,5 %). CG `agent-20261126-083923`: sim-r1 NHẬN (51 → 57, branch 8 → 10, checked 6 305);
   fpga-r1 NHẬN (`build.tcl` + `sources.f`, WNS 0 → 0,524, methodology critical 2 → 0, P động 6,602 → 5,193 mW, LUT+FF
   283 → 287), fpga-r2 LOẠI (P động 5,825 mW); asic-r1 NHẬN (cell 2 865,25, die 5 504,90, P 0,257 mW), asic-r2 LOẠI (công
   suất +2,7 %). Mọi vòng qua gate sign-off; lý do loại đều là "kém hơn".
   **Thư viện `flow/` (26/11/2026, viết xong, mới thử trong sandbox):** người dùng duyệt sau phỏng vấn: NoCG/CG là bản
   thử, flow thành mẫu cho project sau (RTL Verilog khác, SoC Chipyard, chỉ FPGA hoặc chỉ ASIC, board/PDK khác), chạy ổn
   trên `demo` thì nhập sang `setup`. Gộp `baseline.py`, `agent.py`, `status_page.py`, `fpga_sweep.py` (giống nhau ở hai
   demo, `baseline.py` chỉ khác 8 dòng), `run_demo.py`, `clean_runs.py` vào `flow/` ở gốc repo; mỗi demo còn nguồn thiết
   kế + `project.py` (phần chung ở `projects/demo-alu/common/alu_project.py`). File cố định dùng chung chuyển vào
   `flow/kit/` (`sim_main.cpp`, `power_saif.tcl`, `signoff.tcl`, `render_gds.py`, `cells_extra.v`), flow chép vào thư mục
   chạy. Điều phối: sau `finish`, `asic_drc` ‖ `asic_lvs` ‖ `asic_sta_<corner>` (mỗi task 0,25 slot `asic`, Ray cho resource
   lẻ, không sửa cluster) ‖ `asic_gls` (chipyard) chạy cùng lúc; `gls_prep` gộp vào `finish`; Sim → FPGA → ASIC vẫn lần lượt
   (người dùng chọn); `fpga_sim` giữ làm bộ lọc sớm. Trang status tiếng Anh (`flow/status.py`): flow có gate, timeline
   Gantt theo khối (thời điểm ghi trên worker), kết quả, log thu gọn; lý do nhận/loại và tóm tắt agent cũng tiếng Anh.
   Đổi tên khoá: `power_alu_w` → `power_inst_w`. Thử trong sandbox: Ray 2.54 + chialoops 2.0.1 cục bộ, Sim chạy thật
   (Verilator 5.020: NoCG 51/55 bin, 6 272 phép, trùng máy thật), FPGA/ASIC bằng task giả: 5 task kiểm tra song song
   5,9 s thay vì 13,5 s; LVS giả trượt thì dừng đúng `asic_lvs`; agent giả 2 vòng × 3 bước, `rtl/` bị hoàn lại. 
   Chạy thật trên cluster 26/11/2026: baseline NoCG `baseline-20261126-195910`, CG `baseline-20261126-200321`, `KẾT QUẢ: OK`, mọi số (coverage, LUT/FF, WNS, SAIF, diện tích, STA, GLS) trùng từng số với baseline 25/11; 5 task kiểm tra sau finish chạy song song 5,2 s (cộng lần lượt 12,3–12,5 s), `make drc`/`lvs`/`run` cùng `WORK_HOME` không xung đột. Agent `--rounds 1`: NoCG `agent-20261126-200829` nhận sim-r1 (51 → 55 bin), asic-r1 (die 7 534 → 5 460 µm², trùng lần trước), loại fpga-r1; CG `agent-20261126-201926` nhận sim-r1 (51 → 57, branch 8 → 10), fpga-r1 (sign-off, WNS 0 → 0,524, methodology 2 → 0), asic-r1 (cell 2 975 → 2 930, die 6 926 → 5 018 µm², công suất −6,4 %).
   **Khối RTL "cắm là chạy" (26/11/2026, viết xong, mới thử trong sandbox):** người dùng muốn project mới (khối RTL, sau
   này SoC) đưa vào flow là chạy, ít sửa; chốt: làm A (khối RTL) rồi B (SoC Chipyard), thử A bằng lõi ASCON của người
   dùng, FPGA không vỏ board chạy out-of-context, lint chỉ chặn lỗi, GLS dùng testbench Sim (sửa nhỏ RTL/tb), clock 10 ns.
   Thêm `flow/generate.py` (sinh `run_sim.sh`, `config.mk`, SDC, `build.tcl`/`sources.f`/`sim_cfg.tcl` out-of-context),
   `flow/kit/fpga/power_saif_ooc.tcl` (xsim testbench Sim trên `funcsim.v`, `-onfinish stop`, SAIF + log làm GLS),
   `flow/new.py`; `project.py` có `rtl`, `include_dirs`, `clocks`, `sim.tb/tb_top/dut_instance/pass_patterns/
   fail_patterns`, `sim.lint`, `fpga.mode`, `asic.utilization/...`; luật Sim của agent khi không có fcov dùng
   line/toggle/branch; prompt theo chế độ. Sửa lỗi cũ: lọc comment testbench bằng `re.S` nuốt cả phần sau `//` đầu
   tiên. `projects/ascon-core/`: lõi + tb người dùng gửi, tách `ascon_pkg.svh`, tb chờ `auth_valid` thay vì đọc `fsm_q`,
   `bdo_type` là `logic [3:0]`. Sandbox: Sim ASCON PASS (line 25/35, toggle 3007/3438, branch 44/60, lint 12 cảnh báo),
   tb chạy được kiểu GLS; ALU vẫn 51/55 và 51/57 bin, lint sạch. Yosys 0.33 sandbox lỗi cú pháp ở `logic [UROL-1:0][63:0]
   x0_aff1, ...`; chạy `sv2v` tải về bị sandbox chặn.
   Chạy lại NoCG baseline trên flow đã sửa (26/11/2026 21:01): trùng từng số. ASCON baseline: bước FPGA chạy gần 10 phút
   (người dùng báo, nghi race khi `start` và `key_valid` bật cùng lúc). Nguyên nhân nhiều khả năng: `glbl.v` của Vivado giữ
   GSR 100 ns đầu, testbench ASCON bắt đầu nạp khóa ở ~45 ns nên mọi flop của netlist bỏ qua, `send_key` chờ `key_ready`
   mãi. Sửa trong flow (không đụng tb): `power_saif_ooc.tcl` dùng bản chép `glbl.v` với `ROC_WIDTH` 1 ns; xsim và GLS
   Verilator có `timeout` (`sim.gls_timeout_s`, mặc định 600 s, in `GLS_TIMEOUT`). Đo thật trên máy (xsim snapshot của lần
   chạy, `get_value` mỗi 5 ns): bản chép `glbl.v` có `ROC_WIDTH = 1000` nhưng GSR vẫn bằng 1 tới 100 ns (xelab lấy `glbl` của
   thư viện dựng sẵn); `key_ready` luôn 0, `start`/`key_valid` bật ở 40 ns: xác nhận treo do GSR, không phải race của tb
   (bản RTL đổi flop sang gán blocking em dùng để thử race là mô hình sai: lõi tự chạy đua). Người dùng yêu cầu chạy đúng quy trình, không tự chế: gỡ cả bản chép `glbl.v` lẫn `add_force`; dùng
   `glbl.v` gốc của Vivado; testbench ASCON giữ reset 100 ns (thay 20 ns) trước kích thích, như testbench Vivado tự sinh. Giữ
   `timeout` cho mô phỏng netlist. Quy ước này ghi vào `flow/README.md` và `flow/new.py`.
   ASCON baseline Chạy thật trên cluster 26/11/2026 (`baseline-20261126-213109`, `KẾT QUẢ: OK`): Sim PASS, lint 12 cảnh báo, line 25/35, toggle 3007/3438, branch 44/60; FPGA out-of-context 100 MHz: LUT 1592, FF 473, WNS 1,292 / WHS 0,217 ns (Fmax ước lượng 114,8 MHz), methodology 0 critical (TIMING-18 mức Warning: chưa có độ trễ I/O), SAIF khớp 66 % net, P động 23,4 mW, GLS trên netlist PASS; ASIC sky130hd 10 ns: Yosys 0.68 đọc được SV, 48 859 µm² cell (util 44,7 %), 5 464 cell, 479 flop, setup/hold WS 2,626/0,474 ns (tt), 2,088/0,430 ns (OCV ±10 %), P 9,96 mW, DRC router/KLayout 0, antenna 0, LVS khớp, GLS PASS; route 605 s; kiểm tra sau finish song song 41,7 s (lần lượt 72,4 s).
   Agent `--rounds 1` chạy thật 26/11/2026 (`agent-20261126-215007`, `KẾT QUẢ: OK`): sim-r1 NHẬN (agent thêm kích thích vào tb: line 25 → 34/35, toggle 3007 → 3383, branch 44 → 57/60); fpga-r1 LOẠI (sửa `build.tcl`: WNS 1,292 → 0,71 ns, P động 23,4 → 30,5 mW); asic-r1 LOẠI (sửa `config.mk`: die −15 % nhưng cell 48 859 → 51 204 µm², P 9,96 → 9,80 mW; route 1 211 s). GLS ASIC của vòng ASIC dùng tb mới của sim-r1 và PASS.
