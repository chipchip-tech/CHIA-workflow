# Thư viện `flow/`: lịch sử và quy ước

Nạp tự động khi làm việc với file trong thư mục này. Chuyển nguyên văn từ `CLAUDE.md` gốc (mục nhánh `demo`) ngày 06/12/2026.

**Thư viện `flow/` (26/11/2026, chạy thật baseline + agent `--rounds 1` cả hai demo, `KẾT QUẢ: OK`, baseline trùng số 25/11):** code điều phối của hai demo gộp vào `flow/` ở gốc repo (mẫu cho
project sau, nhập sang `setup` khi ổn); mỗi project có `project.py` (từ 01/12/2026 là `project.yaml`, xem dưới). Lệnh: `python flow/run.py projects/demo-alu/<demo>
baseline|agent|sweep ...` (job submit từ gốc repo, `python -m flow.<pha> --project ...`). Sau `finish`, DRC ‖ LVS ‖ STA mỗi
corner (0,25 slot `asic`) ‖ GLS chạy cùng lúc. Trang status tiếng Anh. Script cũ `run_demo.py`, `status_page.py`,
`baseline.py`, `agent.py` trong demo đã xoá (còn trong lịch sử git); baseline cũ không dùng làm mốc cho agent mới được.
**Khối RTL "cắm là chạy" (26/11/2026):** project chỉ cần RTL + testbench tự kiểm + `project.py`
(`flow/new.py` tạo khung); flow sinh `run_sim.sh`, `config.mk`, SDC, Vivado out-of-context (`fpga.mode = "ooc"`, không
bitstream; SAIF + GLS bằng testbench Sim trên netlist); PASS/FAIL theo regex; lint mặc định `errors` (ALU giữ `strict`).
**Khai báo YAML (01/12/2026):** `project.py` thay bằng `project.yaml` (chỉ số liệu; `extends` gộp file cha, `fpga.hook:
<file.py>:<hàm>` cho code; khoá lạ/sai kiểu báo lỗi). ALU: `common/alu.yaml` + `common/alu_hooks.py`. Kiểm trong
sandbox: `cfg` 3 project trùng từng khoá bản Python, `EXP_SIG` của hàm móc trùng; baseline 3 project chạy lại trên cluster 01/12/2026 (người dùng báo chạy được; chưa đối chiếu từng số với lần trước).
**STA chỉ tt và tt + OCV (06/12/2026, người dùng chốt):** `asic.sta_lib_corners` mặc định `false`; ss/ff bật lại
bằng `true` khi có yêu cầu (code ss chỉ báo cáo setup vẫn giữ).
**Khối `sim` (08/12/2026):** resource `chipyard` của `sim_build`/`asic_gls` đổi tên thành `sim` (máy dùng Chipyard: khối
`sim` giữ thêm resource `chipyard`; `--no-chipyard`: image `chia-litex`, chỉ `sim`). Chạy thật baseline `demo-alu/NoCG`
ở chế độ `--no-chipyard`, số trùng bản Chipyard. Trang status hiện nhãn `chipyard` cho lần chạy cũ (giữ lại khi bỏ Chipyard
19/12/2026 để trang của lần chạy cũ vẫn đọc được).
**Lệnh `board` cho project RTL (09/12/2026, chạy thật trên cluster và board với demo-alu/NoCG):** `fpga.board_dir` (vỏ board của
project, chỉ để nạp thử, người dùng chốt: bản FPGA gốc của baseline/agent giữ nguyên; cluster `board-20261209-132940` OK, nạp JTAG lên Arty Rev E, bấm nút PASS); `build.tcl` của kit dùng chung SoC
và RTL (báo cáo SPI chỉ khi có cổng `qspi_cs`, `.mcs` chỉ bitstream khi không có firmware, `synth_opts.tcl`), thêm
`program_jtag.tcl`. Agent so `project.yaml` với baseline bỏ qua khoá flow thêm sau mà project để mặc định (thêm `board_dir` từng bắt chạy lại baseline litex-soc-mini). Đường SoC chạy lại sau khi sửa (`litex-soc-mini` `board-20261209-135137`, OK): WNS, slack SPI, kích thước bitstream trùng bản 06/12.
**Boot từ thẻ SD (09/12/2026, người dùng chốt cho litex-soc-mini: chỉ SD, bỏ SPI flash khỏi SoC; thử trong sandbox, chưa chạy trên cluster/board):** `soc.boot: sdcard` (`sd_sector`, `sdcard_mhz`), boot ROM `kit/soc/boot/boot_sd.S`, model thẻ SD trong testbench sinh (plusarg ảnh đổi tên `+flash=` → `+bootimg=`), ảnh `rtl/<dut>_sdcard.init` không tính vào phần cứng (`hw_sha`), vỏ board `*_sdcard` của kit, `scripts/sdcard_write.sh`. `spiflash` vẫn chạy (sandbox: trùng 365 830 chu kỳ). 10/12/2026: agent so `project.yaml` với baseline bỏ qua khoá `*timeout_s` (litex-soc-mini nâng `sim.gls_timeout_s` 600 → 1800: xsim trên netlist FPGA khoảng 3 500 chu kỳ/s, firmware agent 3,37 triệu chu kỳ). Số giây bước FPGA in ở log/status chỉ là impl, không gồm SAIF + GLS (xem thanh timeline). `fpga/sim_cfg.tcl` sinh lúc baseline nên agent (dùng cây baseline) giữ `sim_timeout` cũ: từ 10/12/2026 task FPGA ghi lại theo cfg trước khi chạy xsim. Cũng 10/12/2026 (người dùng chốt; chạy thật `agent-20261210-170434` OK, firmware sim-r2 1,85 triệu chu kỳ, vòng FPGA khoảng 16 phút): gate
`agent.fw_cycles_ratio` (mặc định 1,5 × chu kỳ baseline) cho firmware vòng Sim, prompt cấm chờ bus timeout; không phải
chạy lại baseline (agent không so mục `agent` với baseline).

## Luật chung cho mọi project (người dùng đã chốt; chi tiết trong `projects/litex-soc-mini/CLAUDE.md`, nhánh `demo`)

- Luật đổi chác `agent.tradeoff` cho FPGA/ASIC: nhận khi lợi ≥ 5 × tổng hại, mỗi hại ≤ 5 %.
- STA: `asic.sta_lib_corners` mặc định `false` (chỉ tt và tt + OCV); khi bật, `ss_*` chỉ báo cáo setup (`asic.sta_setup_report_only`).
- Deck DRC precheck efabless chỉ cho SoC LiteX; project khác giữ deck ORFS (khai báo precheck ở project khác báo lỗi).
- SoC có macro: bỏ qua DRC/LVS bên trong macro (DRC loại phần trong macro, LVS coi macro là hộp đen).
- GLS ASIC chạy 5 kiểu giá trị đầu (`asic.gls_rand_seeds`). GLS Xilinx: giữ reset >= 100 ns, không sửa `glbl.v`/force GSR.
- `hw_sha` phải bỏ các dòng ngày giờ LiteX ghi vào `.v` (`// Date :`, `Auto-Generated by LiteX on`), không thì vòng r0 đo lại vô ích. Đã kiểm chứng trên cluster 09/12/2026: agent litex-soc-mini đổi firmware mà không có vòng r0.

**Bước agent `integrate`, `agent.priority`, `agent.perf` (15/12/2026, người dùng yêu cầu cho kế hoạch 4 lần gắn IP; thử trong sandbox: Ray cục bộ, gen + Sim thật, FPGA/Claude giả; cluster 16/12/2026: `ascon-soc-int` `--steps integrate --rounds 3` OK, Claude thật qua gate ngay vòng 1; lỗi `__pycache__` trong snapshot đã sửa):** agent gắn IP có sẵn vào SoC LiteX (wrapper `soc.ext` + driver firmware), file cố định ở `soc/integrate/` (RTL IP, vector, harness) kiểm sha256, coverage dòng RTL IP làm gate chống giải mã bằng phần mềm, SAIF của vòng integrate chạy chính firmware của vòng; judge chọn nhóm chỉ số theo `agent.priority`; `agent.perf` giới hạn chỉ số `sim.metrics` theo bội số mốc. Project mẫu: `projects/ascon-soc-int` (lần 2 + 3), `projects/ascon-soc` (lần 4). 17/12/2026 (người dùng chốt, sau lần 4 trên cluster: wrapper nhỏ trên FPGA làm ASIC xấu đi mà bước integrate không thấy): thêm ASIC nhanh vào gate + judge của integrate (`asic_quick`, ORFS tới place + `kit/asic/quick.tcl`, mốc `integrate-r0`); thử sandbox với FPGA/ASIC giả. 18/12/2026 cluster: `quick.tcl` chạy được với OpenROAD thật (78 s cho synth → place → quick trên `ascon-soc`: 1 359 410 µm², 37,6 mW, setup sau place 0,565 ns) nhưng OpenROAD in `um^2` chứ không phải `u^2` nên regex đọc diện tích hỏng, đã sửa (cả dòng dự phòng của `_metrics` sau finish). Chạy lại `agent-20261218-143559` (`--steps integrate --rounds 1`) OK: `integrate-r0` 77 s, `integrate-r1` nhận (FPGA LUT+FF -3,7 %, SAIF -0,6 %; ASIC sau place diện tích như cũ, công suất -0,5 %, setup sau place 0,565 → 0,395 ns). Chưa biết số sau place có báo trước được phần tăng sau CTS/route như ở lần 4 không. `agent-20261218-152309`: ASIC nhanh loại một wrapper FPGA nhỏ hơn 1,1 % nhưng ASIC sau place lớn hơn 2,1 % (gate làm đúng việc); vẫn chưa đối chiếu được place với finish. Lệnh `measure` (đối chiếu place với finish) thêm rồi xoá cùng ngày: người dùng chốt đóng băng `flow/`, chỉ sửa lỗi chạy thật.

**Khối thêm theo danh sách `soc.blocks` (18/12/2026, người dùng yêu cầu và duyệt thiết kế qua phỏng vấn, mở băng `flow/` cho việc này; thử trong sandbox, chưa chạy trên cluster):** khoá `soc.blocks` gắn GPIO, SPI master, I2C bitbang, PWM, timer phụ, UART phụ và nhiều IP `ext` (`kit/soc/litex_blocks.py`). Chân tách vào/ra, không tristate (người dùng chốt). Testbench sinh có model cho từng khối; firmware kit gọi `chia_blocks_check()` (header `generated/chia_blocks.h`), flow tự thêm `^<tên> test: ok` vào pass_patterns; PWM do testbench đo duty. Agent không đổi được khoá; lệnh `board` báo lỗi khi có khối có chân. Project mẫu `projects/periph-soc` (chỉ ở `demo`): gen + Sim PASS 2 372 917 chu kỳ, làm hỏng từng model thì đúng khối đó FAIL; `litex-soc-mini`, `ascon-soc` chạy lại trùng số cũ. Ba lỗi lộ ra khi thử và đã sửa: `$finish` của Verilator không dừng ngay nên testbench in cả FAIL lẫn PASS; khai `type` lạ làm `project.py` crash thay vì báo lỗi; mục `ext` không có tên làm bước sinh header crash.

**Agent Gemini qua Antigravity (19/12/2026, người dùng yêu cầu; thử trong sandbox với `agy` giả, chưa chạy thật):** `python flow/run.py <project> agent --agent antigravity`: hàm `agent_session_agy` (lớp `AntigravityLLM` của CHIA 2.0.1, resource `antigravity_creds`, khối `antigravity` bật bằng `chia-up-blocks.py --antigravity`, image `docker/antigravity-ray.Dockerfile` chưa build thử). Prompt/phạm vi/luật chấm giữ nguyên; prompt > 100 KB thì trỏ `agent/TASK.md` (agy nhận prompt qua argv). `AntigravityLLM` nuốt TimeoutExpired nên hết giờ nhận ra bằng thời gian chạy. Trang trạng thái lấy nhãn agent từ `agent.json` (`agent_label`, `agent_block`).

**Bỏ Chipyard khỏi repo (19/12/2026, người dùng chốt và duyệt danh sách file):** xoá `scripts/setup-chipyard.sh`, `tests/`;
`chia-up-blocks.py` không còn `--no-chipyard`, `CHIPYARD_FORK`, `JVM_CACHE` (khối `sim` luôn chạy `chia-litex`); `project.py`
bỏ giá trị `chipyard` của `soc.framework`/`sim.kind`; `blocks_smoke.py` chỉ kiểm Verilator. Code chạy (`tasks_*`, agent) không
đổi vì `flow/` đã chỉ dùng resource `sim` từ 08/12/2026. Dry-run: cấu hình sinh ra trùng bản `--no-chipyard` cũ (chỉ khác
`pull_timeout` và biến timeout của sbt). Ghi chép lịch sử nhắc Chipyard giữ nguyên (người dùng chốt). Chạy thật 19/12/2026: cluster bật bằng script mới,
`blocks_smoke.py` `KẾT QUẢ: OK` (sim Verilator 5.020, vivado v2025.1, asic Yosys 0.68 + `flow_writable`).

**Sửa tên net trong SAIF (19/12/2026, lỗi chạy thật baseline `cnn-core`):** xsim ghi tên escaped identifier của netlist
funcsim (`\prod[0][11]_i_17_n_0`) thành `\\prod\[0\]\[11\]_i_17_n_0\ `, `read_saif` không ghép được và gán toggle mặc định
(0,5 / 12,5 %). `cnn-core` (nhiều mảng 2 chiều, LUTRAM) chỉ khớp 752/2 171 net, flow dừng ở ngưỡng 50 %. Hai `power_saif*.tcl`
của kit bỏ `\\` đầu và `\ ` cuối trước khi đọc (`xsim_pw/act_fix.saif`, bản gốc giữ). Người dùng thử tay trên Vivado
2025.1 với `sed` cùng biểu thức: 2 076/2 171 net khớp, động 22,50 → 21,74 mW; `regsub` của kit trùng output `sed` (tclsh).
Hệ quả: số SAIF của project khác có thể đổi (Ascon trước đây khớp 66 %); agent lấy kit mới cho vòng đầu nên baseline chạy
trước 19/12/2026 phải chạy lại trước khi so công suất.
