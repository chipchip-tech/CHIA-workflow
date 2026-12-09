# Demo ALU (NoCG, CG): lịch sử và bẫy

Nạp tự động khi làm việc với file trong thư mục này. Chuyển nguyên văn từ `CLAUDE.md` gốc (mục nhánh `demo`) ngày 06/12/2026.

- Nhánh `demo` (mở 20/11/2026): demo flow Sim → FPGA → ASIC có agent, phạm vi ở `NOTES.md`. Demo 1 là ALU 8 bit,
hai demo riêng `projects/demo-alu/NoCG/` và `projects/demo-alu/CG/` (clock gating). Pha 1 baseline: `baseline.py` do CHIA điều
phối, **bước Sim đã chạy thật 20/11/2026** (build ở khối chipyard bằng Verilator 5.022 của Chipyard, chạy ở khối verilator,
`RESULT: PASS`, VCD và timeline vào `~/chia_demo/demo-alu/<demo>/<run_id>/`). Khối verilator KHÔNG có Verilator (image chỉ
chạy binary). **Bước FPGA đã chạy thật 21/11/2026** (vỏ `fpga/fpga_top.v`, Vivado 2025.1, bitstream, cả hai demo OK; số liệu
trong `NOTES.md`). **Bước ASIC đã chạy thật 21/11/2026** (ORFS sky130hd, `WORK_HOME` trong thư mục run, 6 task make, ra GDS, cả hai demo OK; CTS xử lý được ICG). Pha 1 baseline xong (chạy 2 lần ra đúng từng số: tất định). Pha 2 `agent.py` (Claude ở khối `claude`, mỗi bước tối đa 2 vòng, sửa trong thư mục vòng, CHIA đo lại, nhận/loại) chạy thử thật NoCG `--rounds 1` 21/11/2026 (`KẾT QUẢ: OK`: Sim nhận, FPGA loại vì kém hơn, ASIC nhận; die −27,5 %); sửa 2 lỗi lộ ra (context báo cáo, câu gate Sim). **Chạy chính `--rounds 2` cả hai demo 21/11/2026 (`KẾT QUẢ: OK`)**: Sim và ASIC nhận cả 2 vòng (die NoCG −38,4 %, CG −20,5 %; công suất CG −6,8 %), FPGA cả 4 vòng loại theo luật Pareto chặt (CG r1 WNS 1,5 → 4,5 ns, P động −60 % nhưng LUT+FF +3 ô); số liệu trong `NOTES.md`; giữ nguyên luật FPGA. Trang trạng thái `status.html` (`status_page.py`, ghi bởi baseline/agent, tự làm mới, giao diện tối) xem qua `run_demo.py` (nay là `flow/run.py`; submit job + http 127.0.0.1 + tự mở trình duyệt; `xdg-open` trong PATH của host là shim distrobox, dùng `/usr/bin/xdg-open`); nay là `flow/status.py`, đã chạy thật trên cluster (26/11/2026). `clean_runs.py` dọn `WORK_DIR` (mặc định chỉ liệt kê). Tổng quan và lệnh chạy: `projects/demo-alu/README.md`; báo cáo kết quả: `projects/demo-alu/REPORT.md`.
**LVS (25/11/2026, chạy thật):** task `asic_lvs` (`make lvs` của ORFS, KLayout 0.30.12, deck Ruby `sky130hd.lylvs`) sau
`finish`, gate ASIC thêm "LVS khớp"; `baseline.py --stages asic` cả hai demo `lvs: match`, khoảng 2,4 s, số ASIC khác trùng
21/11. Deck in `Congratulations! Netlists match.`; không có deck thì ORFS ghi `LVS not supported` vào `6_lvs.lvsdb`. CDL
viết một instance trên nhiều dòng (`+`). Thử cố ý làm sai (đổi CLK/D một flop trong CDL) ra `Netlists don't match`.
Chưa: chạy agent với gate LVS.
**Coverage Sim (25/11/2026, chạy thật `baseline.py --stages sim`: NoCG 51/55 bin, CG 51/57):** `sim/fcov_<DUT>.sv` (bin functional, `bind`, cố định), `sim_main.cpp`
(main của `--binary` không ghi `coverage.dat`), luật Sim đổi sang coverage (chi tiết `NOTES.md`). Verilator 5.020:
không có `##` trong `cover property`; `cover property` trong `generate` bị gộp một điểm.
**FPGA (25/11/2026):** `fpga/clock.xdc`, biến thể CG `latch`/`bufgce`/`ce`, công suất SAIF (`power_saif.tcl`, `tb_power.v`;
xelab cần `-debug typical`), `fpga_sweep.py fmax|power`. Chạy thật `baseline.py --stages fpga` ở 100 MHz: NoCG, CG bufgce, CG ce
OK. `fpga_sweep.py` chạy thật: Fmax NoCG 227, CG latch 128 (trượt vì hold), bufgce 196, ce 233 MHz; công suất SAIF ở
5,3 ns: không cách gating nào trên FPGA tốt hơn NoCG (bảng trong `NOTES.md`). Bẫy: `xelab -generic_top` khác
mặc định đổi tên scope (`tb_power(PERIOD_PS=…)`), SAIF rỗng mà không báo lỗi; dùng `xvlog -d`. Luật FPGA đổi 25/11: LUT+FF được kém ≤ 3 %. Baseline + agent `--rounds 2` chạy lại 25/11 (Sim, ASIC), FPGA chạy lại
riêng sau khi sửa lỗi vòng chép cây project (clock 10 ns thay vì 5,3 ns): CG fpga-r1 NHẬN (P động −21,6 %), NoCG giữ baseline.
Bảng tổng hợp: `REPORT.md` mục 9. Chưa: agent ASIC/Sim chạy lại sau lần sửa (không phụ thuộc `fpga/`).
**Gate sign-off (25/11/2026, chạy thật baseline cả hai demo, `KẾT QUẢ: OK`):** lint `-Wall`, methodology Vivado (CG latch
báo TIMING-14, chỉ cảnh báo ở baseline), GLS FPGA (`tb_gls.v`) và ASIC (`6_final.v` + model cell Yosys, khối chipyard), DRC
KLayout, antenna, STA sau route `asic/signoff.tcl` (tt và tt + OCV ±10 %, chỉ có `.lib` tt). ORFS trên máy: `load_design`
chỉ nhận `.odb`. **Agent `--rounds 2` với đủ gate chạy thật 26/11/2026** (`KẾT QUẢ: OK` cả hai): NoCG nhận sim-r1, asic-r1
(die −27,5 %); CG nhận sim-r1, fpga-r1 (methodology 2 → 0, P động −21,3 %), asic-r1 (die −20,5 %, công suất −20,4 %).
**Vỏ board có tương tác (09/12/2026, người dùng chọn switch + nút + UART; chỉ để thử, `fpga/` gốc giữ nguyên):**
`common/board/arty_a7_100t/` (`fpga_top.v` với `@DUT@`, `board.xdc`, `tb_board.v`), khai báo `fpga.board_dir: board` trong
`common/alu.yaml`. SW3 chọn tự kiểm/bằng tay, SW2..0 chọn phép, BTN0..3 ngẫu nhiên/a+1/b+1/lặp, mô hình tham chiếu
`ref_alu` riêng trong vỏ, UART 1 Mbaud. Sandbox: iverilog NoCG + CG 3 biến thể PASS (3,57 triệu chu kỳ, 17 s), cố ý sai SUB
thì FAIL; Yosys khoảng 770 LUT. Cluster 09/12/2026 NoCG `board-20261209-132940`: OK (Vivado LUT 621, WNS 3,821 ns, GLS PASS). **Board thật PASS 09/12/2026** (nạp JTAG `program_jtag.tcl`, miniterm
`/dev/ttyUSB1` 1 Mbaud): tự kiểm 4 khung đúng chữ ký, bấm 24 lần ADD/SUB đều PASS (`REPORT.md` mục 11).
