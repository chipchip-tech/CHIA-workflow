# flow: Sim → FPGA → ASIC do CHIA điều phối, dùng chung cho mọi project

Thư viện điều phối, gate, vòng agent Claude và trang status, tách ra từ demo ALU (`projects/demo-alu/`) ngày
26/11/2026. Một project chỉ cần nguồn thiết kế theo các quy ước dưới đây và một file khai báo `project.yaml`.
Nhánh `demo` dùng và kiểm chứng trước; ổn định thì nhập sang `setup` cho các project sau.
Trên `setup`/`main` chỉ có ví dụ `projects/demo-alu/`; các project ví dụ khác nhắc tới trong file này
(`ascon-core`, `litex-soc`, `litex-soc-mini`) nằm ở nhánh `demo`.

## Khung pha: Sim rồi FPGA và/hoặc ASIC

Mọi project đi theo cùng một khung (trước đây ở `docs/workflow-phases.md`). **Sim** luôn chạy trước và là gate cho mọi
thay đổi. Sau đó project rẽ sang **FPGA**, **ASIC**, hoặc cả hai; hai nhánh xuất phát cùng từ kết quả Sim, không nối
tiếp nhau.

```
                  ┌─► FPGA: tài nguyên + timing post-route trên một part cụ thể (Vivado)
Sim (bắt buộc) ───┤
                  └─► ASIC: synth → P&R → GDS trên một PDK cụ thể (ORFS, sky130hd)
```

Vì sao hai nhánh: thứ tối ưu cho FPGA thường không chuyển sang ASIC. Tài nguyên FPGA (LUT, FF, BRAM) không tương ứng
với diện tích ASIC; timing FPGA do routing chi phối, timing ASIC do độ sâu logic và cell. Bằng chứng: `project/rocket-fmax`
(30/10/2026) Fmax Yosys sky130 tăng lên 90,57 MHz trong khi Vivado post-route trên Artix-7 đứng yên ở 67,53 MHz; demo ALU
clock gating tốt hơn trên ASIC nhưng kém hơn trên FPGA.

Quy tắc chung, `flow/` đã hiện thực:

- Gate Sim chạy lại cho mọi thay đổi ở mọi pha; thay đổi làm fail gate bị loại.
- FPGA nhận/loại theo số post-route, không theo synth. ASIC đo tới route và sign-off (DRC, LVS, STA, GLS).
- Ngưỡng nhận lớn hơn nhiễu đo. Vivado và ORFS ở đây tất định (chạy lại ra đúng từng số), nên chỉ bỏ qua sai khác làm
  tròn; luật đổi chác ở `agent.tradeoff`.
- Không đo lại thứ đã đo: kết quả gắn với hash của nguồn (`hw_sha`).
- Thay đổi chỉ dành cho một nhánh (primitive Xilinx, macro SRAM, cell đặc biệt) phải tắt được bằng config, để không lẫn
  sang nhánh kia.
- Session Claude không tự sửa thiết kế khi project dùng agent: mọi chỉnh sửa do agent trong loop làm, session chỉ viết
  flow, tool và prompt.

## Hướng dẫn: đưa một khối RTL mới vào flow

Một khối RTL chỉ cần **RTL + testbench tự kiểm + `project.yaml`**. Mọi file còn lại flow tự sinh trong thư mục chạy
(`flow/generate.py`): `sim/run_sim.sh`, `asic/config.mk`, `asic/constraint.sdc`, và cho FPGA chế độ out-of-context
`fpga/build.tcl`, `sources.f`, `sim_cfg.tcl`. Ví dụ đã chạy thật: `projects/ascon-core/`. Ví dụ dưới đây giả sử có
`my_block.sv` (top `my_block`), header `my_pkg.svh` và `tb_my_block.sv`.

### Bước 0: kiểm testbench

Testbench theo đủ năm quy ước thì flow chạy được ngay. Đây cũng là những chỗ lõi ASCON đã phải sửa:

1. **Tự kiểm và in kết quả:** dòng `RESULT: PASS ...` / `RESULT: FAIL ...`, hoặc kiểu riêng (`[PASS] ...`, `TEST OK`)
   rồi khai báo regex ở bước 1.
2. **Chỉ đọc cổng của DUT**, không đọc `dut.fsm_q` hay tín hiệu bên trong: GLS (mô phỏng netlist ASIC và FPGA sau
   route) dùng lại chính testbench này, mà netlist không còn tên tín hiệu bên trong. `new.py` cảnh báo khi thấy.
3. **Kiểu và hằng tb dùng nằm trong file `.svh`/`.vh` riêng**, tb tự `include`. Khai báo đặt trong file RTL sẽ không
   còn khi chạy trên netlist. Khi GLS, flow define `GLS`.
4. **Giữ reset ít nhất 100 ns** trước kích thích đầu tiên: netlist Xilinx giữ mọi flop trong reset toàn cục (GSR,
   `glbl.v` của Vivado, flow không sửa) 100 ns đầu, theo quy trình mô phỏng gate-level chuẩn của Vivado.
5. **Một clock**, SystemVerilog mà Verilator 5.022 và Yosys 0.68 đọc được.

### Bước 1: tạo project

Trên head, từ gốc repo:

```bash
python flow/new.py projects/my-block --top my_block --rtl ~/src/my_block.sv ~/src/my_pkg.svh --tb ~/src/tb_my_block.sv --clock clk:10 --pass "TEST PASSED" --fail "ERROR"
```

- Chép RTL vào `rtl/`, tb vào `sim/`, viết `project.yaml` và `README.md`; kiểm ngay `module my_block` có trong RTL, tb có
  instance của DUT, tb có đọc tín hiệu bên trong không.
- Bỏ `--pass`/`--fail` nếu tb in dòng `RESULT:`. Tuỳ chọn khác: `--steps sim,asic` (bỏ FPGA), `--part`, `--platform`,
  `--title`.
- Mở `projects/my-block/project.yaml`, điền hai dòng TODO cho agent: `agent.description` (khối làm gì, giao tiếp thế
  nào) và `agent.sim_hints` (trường hợp biên tb nên phủ). Các trường khác xem mục "Khai báo project".
- Không cần `git push` để chạy: job mang theo nguyên thư mục repo trên head, kể cả file chưa commit.

### Bước 2: baseline

Cluster theo khối đã bật (`python scripts/chia-up-blocks.py --fpga --asic`, trong `chia_env`). Chạy thử riêng Sim
(khoảng 1 phút), rồi cả ba bước:

```bash
python flow/run.py projects/my-block baseline --stages sim
```
```bash
python flow/run.py projects/my-block baseline
```

Trình duyệt tự mở trang status. Flow chạy:

- **Sim** (khối sim → verilator): lint `-Wall` (mặc định chỉ chặn lỗi, cảnh báo ghi lại), build và chạy tb, xét
  PASS/FAIL theo regex, coverage line/toggle/branch của DUT, VCD.
- **FPGA** (khối vivado): synth + place & route out-of-context theo part khai báo, clock 10 ns; WNS/WHS, methodology,
  LUT/FF; chạy chính tb trên netlist sau route để lấy GLS và SAIF, ra công suất động.
- **ASIC** (khối asic): synth → floorplan → place → CTS → route → GDS; sau `finish`, DRC KLayout, LVS, STA mỗi corner
  và GLS ASIC chạy song song. STA đọc SPEF sau route; corner: tt và tt + OCV ±10 %. Từ 06/12/2026 chỉ hai corner này
  (người dùng chốt, ss/ff thêm lại khi có yêu cầu): `asic.sta_lib_corners: true` thì thêm mọi `.lib` ss/ff có trong
  `platforms/sky130hd/lib` (ORFS chỉ kèm tt; `scripts/setup-sky130-corners.sh` thêm `ss_100C_1v60` và `ff_n40C_1v95`
  qua ciel). Gate: hold ≥ 0 ở mọi corner; setup ≥ 0 ở mọi corner trừ các corner khớp `asic.sta_setup_report_only`
  (mặc định `ss_*`: setup chỉ báo cáo, hiện vàng trên trang status, ghi ở `sta_setup_ws_report_ns`). Người dùng chốt
  05/12/2026: tần số ASIC ghi "ở tt (gate tt + OCV ±10 %)", số ss ghi kèm; chuẩn sign-off công nghiệp lấy ss làm gate
  setup, nên tần số tt không phải tần số đảm bảo cho mọi chip. `sta_setup_ws_min_ns` chỉ tính corner gate. `LIB_FILES` của corner được ghép lại `ADDITIONAL_LIBS` (macro SRAM
  chỉ có `.lib` TT, nên ở ss/ff macro vẫn dùng timing TT). GLS ASIC (từ 05/12/2026): Verilator build với
  `--x-initial unique --x-assign unique`, chạy 2 lần giá trị đầu toàn 0 và toàn 1, rồi mỗi seed trong
  `asic.gls_rand_seeds` (mặc định 12345, 99999, 271828) với giá trị ngẫu nhiên; gate: mọi lần PASS. Verilator chỉ có 2
  trạng thái, nên đây là cách bắt flop thiếu reset (sandbox: bỏ reset lúc khởi động thì lần toàn 0 treo, lần toàn 1 và
  ngẫu nhiên lại PASS).

`KẾT QUẢ: OK` là qua mọi gate. Kết quả ở `~/chia_demo/my-block/baseline-<giờ>/`. Khối cỡ ASCON mất khoảng 13 phút,
phần lớn là route.

### Bước 3: agent

```bash
python flow/run.py projects/my-block agent --rounds 2
```

Lấy baseline OK mới nhất làm mốc. Mỗi bước, Claude sửa đúng phần được phép (Sim: tb; FPGA: `build.tcl`; ASIC:
`config.mk`; RTL cố định), CHIA đo lại qua đủ gate, rồi nhận nếu tốt hơn (Sim: coverage tăng; FPGA: WNS và công suất
không kém; ASIC: diện tích và công suất không kém), loại nếu không.

Luật đổi chác cho FPGA/ASIC (từ 04/12/2026, `agent.tradeoff` trong `project.yaml`, mặc định `ratio: 5`,
`max_loss_pct: 5`): vòng có chỉ số kém hơn vẫn được nhận khi mỗi chỉ số kém không quá `max_loss_pct` % và chỉ số
tốt nhất lợi ít nhất `ratio` lần tổng phần kém (cùng tính %, WNS tính theo chu kỳ clock). Gate vẫn phải qua. `ratio: 0`
trả về Pareto chặt như trước. Ví dụ litex-soc-mini asic-r1 04/12: die −20 %, công suất +2 % → 20 ≥ 5 × 2, nhận.
Kết quả cũ (ALU, ASCON, chạy trước 04/12/2026) giữ nguyên, chấm theo luật Pareto chặt; người dùng chốt 05/12/2026 không chấm
lại. Chạy lại agent các project đó thì luật mới tự áp dụng.
FPGA: vòng có checksum route của Vivado trùng bản tốt nhất bị loại vì không đổi gì.

Project SoC (bước gen) dùng cùng lệnh, phạm vi sửa khác:

- **Sim**: Claude sửa firmware `soc/fw/*.c|h`. Các hàm trong `agent.fw_keep` phải giữ nguyên thân, lời gọi
  `report(...)` của chúng phải còn trong `main()` và chạy trước dòng `soc.done`; được thêm phép kiểm mới. Mỗi vòng chạy
  lại gen (biên dịch firmware, nạp ROM) rồi Sim. Luật nhận: line/branch coverage của toàn SoC tăng. Context có
  `generated/csr.h|soc.h|mem.h` và `uncovered.txt` (điểm line/branch chưa phủ theo file). Gate thêm (10/12/2026, chạy
  thật với litex-soc-mini): firmware phải in `soc.done` trong `agent.fw_cycles_ratio` (mặc định 1,5) × số chu kỳ của baseline,
  không quá `soc.max_cycles`; quá thì vòng hỏng gate ở `sim_run`. Lý do: GLS netlist FPGA/ASIC chạy chính firmware này
  (xsim khoảng 3 500 chu kỳ/s); prompt cũng cấm phép kiểm chờ bus timeout (1 triệu chu kỳ) và vòng lặp chờ dài.
- **FPGA / ASIC**: `build.tcl` / `config.mk` như khối RTL, cộng thêm `soc/knobs.json` nếu project khai báo
  `agent.soc_knobs` (ví dụ `cpu_variant: [minimal, lite, standard]`). Đổi knob thì vòng đó chạy gen, cập nhật danh sách
  RTL (`run_sim.sh`, `sources.f`, `VERILOG_FILES`), qua gate Sim rồi mới đo bước đó.
- Khi ROM/RTL của bản tốt nhất khác baseline (ví dụ Sim vừa nhận firmware mới), bước FPGA/ASIC mở đầu bằng vòng
  tham chiếu `<bước>-r0`: đo lại bản tốt nhất, không có agent, làm mốc so sánh cho các vòng sau. Với `soc.boot:
  spiflash` hoặc `sdcard`, ảnh ngoài chip (`rtl/*_flash.init`, `rtl/*_sdcard.init`) không tính vào phần cứng: firmware
  mới không kéo theo `asic-r0`. Từ 05/12/2026 SAIF của FPGA chạy ảnh tải cố định `rtl/*_flash_power.init` (hoặc
  `*_sdcard_power.init`; firmware `soc/power_fw`, chép từ firmware
  của project lúc baseline, agent không sửa), nên firmware mới cũng không kéo theo `fpga-r0`; baseline cũ chưa có ảnh
  này thì vẫn đo lại. Dòng `// Date :` LiteX ghi vào `.v` mỗi lần gen được bỏ khi băm.
- Cấu hình `dut`, `clocks`, `soc`, `sim`, `fpga`, `asic` phải trùng baseline; khác thì chạy lại baseline.

**Gắn IP có sẵn vào SoC: bước `integrate`, ưu tiên, giới hạn hiệu năng** (15/12/2026; thử trong sandbox với gen + Sim
thật, FPGA và Claude giả; chưa chạy trên cluster). Kế hoạch 4 lần của `projects/ascon-soc/README.md`: lần 1 baseline
IP, lần 2 baseline SoC chưa có IP, lần 3 agent gắn IP, lần 4 agent tối ưu.

- Khai báo trong `agent.integrate` (bảng dưới) và thư mục cố định `soc/integrate/`: `ip/*` (RTL của IP) chép vào
  `soc/ip/` của cây vòng, `fw/*` (vector, harness kiểm) chép vào `soc/<firmware>/`. Harness (ví dụ
  `ascon_check.c`) khai báo hàm driver mà agent phải viết (`ascon_ip_decrypt`), chạy vector, tự in dòng kiểm và số đo.
- `python flow/run.py <project> agent --steps integrate,asic` (lần 3, project chưa có `soc.ext`) hoặc
  `--steps integrate,sim,fpga,asic` (lần 4, project đã gắn IP). `integrate` phải chạy đầu tiên; mặc định có
  `agent.integrate` thì các bước là `integrate` + các bước của project.
- Agent được sửa `soc/<ext>` (wrapper, `extend(soc)`) và `soc/<firmware>/*.c|h` trừ file cố định. Luật: wrapper có
  `extend`, file cố định giữ nguyên (sha256 với `soc/integrate/`), `main()` gọi hàm `call` của harness trước `soc.done`,
  firmware ngoài harness không chứa chuỗi đầu dòng của harness (`ascon test:`, `ascon cycles:`), các hàm
  `agent.fw_keep` giữ nguyên.
- Mỗi vòng: gen (với `soc.ext`) → Sim (mẫu pass của project + `integrate.pass_patterns`; coverage dòng của
  `integrate.ip_rtl` ≥ `ip_min_line_pct`, chặn giải mã bằng phần mềm) → FPGA (sign-off, SAIF chạy chính firmware của
  vòng, GLS). Bản tốt nhất chưa có IP thì vòng đầu qua gate được nhận; sau đó chấm như FPGA theo `agent.priority`.
- ASIC nhanh (`agent.integrate.asic_quick`, mặc định `true` khi project có bước `asic`; thêm 17/12/2026): sau FPGA, vòng
  chạy thêm ORFS synth → floorplan → place và `flow/kit/asic/quick.tcl` (diện tích instance gồm macro, công suất
  vector-less với RC ước lượng sau place, setup slack chỉ ghi lại). Judge chấm thêm hai số này theo `agent.priority`
  (ngưỡng 0,1 %). Bản tốt nhất đã có IP (lần 4) thì `integrate-r0` đo mốc này trước. Lý do: lần 4 trên cluster
  (17/12/2026) wrapper nhỏ hơn trên FPGA lại làm ASIC tăng 2,5 % cell, 4,2 % công suất. Chưa chạy trên cluster.
  Vòng được nhận thành mốc: các bước sau đo bản có IP (`fpga-r0`, `asic-r0`), `soc/power_fw` là firmware của vòng đó,
  mốc chu kỳ của `fw_cycles_ratio` là số chu kỳ của vòng đó.
- `agent.priority` (mọi project): chỉ chấm nhóm chỉ số được liệt kê. FPGA: `timing` = WNS, `area` = LUT+FF (bỏ biên
  3 %), `power` = công suất động SAIF; ASIC: `area` = diện tích cell và die, `power` = công suất, `timing` = setup slack
  xấu nhất. Không khai báo thì giữ luật cũ.
- `agent.perf`: `{metric: <key của sim.metrics>, max_ratio}`: mọi vòng có Sim mà số đó lớn hơn `max_ratio` × mốc thì
  hỏng gate (`sim_run`). Mốc: số của baseline, hoặc của vòng integrate đầu tiên được nhận.
- Sau lần 3: chép wrapper và firmware của vòng được chọn (`<run>/integrate-r<k>/soc/<ext>`, `soc/fw/`) vào project,
  thêm `soc.ext`, mẫu pass vào `project.yaml`, chạy baseline: đó là mốc của lần 4 (`projects/ascon-soc` làm theo cách
  này, bản ghép tay).

### Agent Gemini (Antigravity)

Từ 19/12/2026, `--agent antigravity` thay Claude Code bằng Gemini qua CLI `agy` của Google Antigravity (lớp
`AntigravityLLM` của CHIA 2.0.1). Prompt, phạm vi sửa, luật chấm giữ nguyên; phiên agent chạy trên khối `antigravity`
(resource `antigravity_creds`). Đăng nhập bằng tài khoản Google (OAuth, `agy` không có đường dùng API key). Thử trong
sandbox với `agy` giả: thành công có sửa file, chưa đăng nhập (dừng flow với lỗi `auth:`), hết giờ, prompt dài hơn
100 KB (trỏ `agent/TASK.md`); trang trạng thái đổi nhãn theo agent. **Chưa chạy với `agy` thật**: build image, đăng
nhập trong container, chất lượng sửa của Gemini với prompt viết cho Claude đều chưa kiểm.

1. Build image (FROM `chia-claude-code`, thêm `agy` cài bằng script chính thức của Google):

   ```bash
   docker build -t chia-antigravity:latest -f docker/antigravity-ray.Dockerfile docker
   ```

2. Đăng nhập một lần, token lưu trong `~/.gemini` của host (mount vào khối `antigravity`):

   ```bash
   mkdir -p ~/.gemini && docker run --rm -it --user $(id -u):$(id -g) -e HOME=/home/ray -v ~/.gemini:/home/ray/.gemini:z chia-antigravity:latest agy
   ```

   Làm theo đường dẫn đăng nhập `agy` in ra, xong thoát. Phải thấy thư mục `~/.gemini/antigravity-cli`.

3. Bật cluster có khối `antigravity` (thêm `--fpga --asic --litex` như thường lệ):

   ```bash
   python scripts/chia-up-blocks.py --fpga --asic --litex --antigravity
   ```

4. Chạy agent; `--model` để trống thì dùng model mặc định của `agy`. `--effort`, `--max-turns` chỉ có nghĩa với Claude:

   ```bash
   python flow/run.py projects/<tên> agent --agent antigravity --rounds 2
   ```

So kết quả Gemini với Claude thì chạy cùng project, cùng baseline (`--baseline <run_dir>`).

### Bước 4: dọn đĩa

```bash
python flow/clean_runs.py --only my-block
```

Mặc định chỉ liệt kê; thêm `--yes` để xoá thật.

### SoC sinh bằng framework (bước gen)

Thay vì RTL viết tay, project khai báo `soc.framework: litex` và flow thêm bước **gen** trước Sim. Project mẫu
`projects/litex-soc/` chỉ có hai dòng khai báo:

```yaml
soc:
  framework: litex
```

- **gen** (khối litex, `flow/tasks_gen.py`): chạy `soc/litex_gen.py` của kit bằng Python của venv LiteX
  (`$LITEX_DIR/.venv`). SoCCore trên platform chung (cổng `clk`, `rst` mức cao, `serial_tx`, `serial_rx`; CRG không
  dùng primitive hãng; từ 05/12/2026 CRG riêng: reset qua bộ đồng bộ 2 flop `chia_rst_sync.v`, assert bất đồng bộ,
  nhả đồng bộ, không dựa vào giá trị khởi tạo; CRG của LiteX chỉ lấy mẫu `rst` qua 1 flop có init = 1, ASIC không có
  init), BIOS biên dịch bằng GCC RISC-V và nạp vào ROM, Verilog top + Verilog CPU (từ
  `pythondata-cpu-*`) + file `.init` chép vào `<run_dir>/rtl/`. Gate: có Verilog, ROM có BIOS. Sau đó flow sinh
  `sim/run_sim.sh` theo danh sách RTL vừa có.
- **sim**: như khối RTL, testbench do flow sinh (`sim/tb_<dut>.v`): clock, reset, giải mã UART 8N1 trên `serial_tx`,
  in từng ký tự ra log, bỏ mã màu ANSI khi so khớp; `RESULT: PASS` khi thấy `soc.done` (mặc định `litex>`), FAIL khi
  quá `soc.max_cycles`. Gate mặc định: `BIOS CRC passed` và `RESULT: PASS`. Toggle coverage tắt mặc định
  (`sim.coverage_toggle`): với VexRiscv nó làm mô phỏng chậm khoảng 19 lần.
- Khoá `soc`: `cpu` (mặc định `vexriscv`), `cpu_variant`, `rom_kib` (128), `sram_kib` (8), `main_ram_kib` (0),
  `uart_baud` (115200), `max_cycles` (50 000 000), `done`. `dut` mặc định `litex_soc`, `steps` mặc định `[gen, sim]`.
  Project có thể tự viết `soc/litex_gen.py` hoặc `sim/tb_<dut>.v` thay bản của kit.
- CPU dùng được (13/12/2026, đối chiếu máy head): `scripts/setup-litex.sh` cài LiteX cấu hình `standard`, chỉ có gói
  `pythondata-cpu-` lm32, minerva, mor1kx, naxriscv, sentinel, serv, veer_eh1, vexiiriscv, vexriscv, vexriscv-smp.
  PicoRV32, Ibex, CV32E40P, Rocket, CVA6... bị cấu hình `standard` bỏ: đặt `cpu: picorv32` thì gen báo lỗi, phải cài
  thêm gói (`docs/install.md` mục 7). PicoRV32 (13/12/2026): đã cài trên máy head; project `projects/picorv32-soc` (nhánh `demo`:
  `cpu_variant: standard`, ROM 8 KiB, SRAM 16 KiB = 8 macro, boot thẻ SD, firmware kit không sửa) chạy thật baseline 14/12/2026
  `KẾT QUẢ: OK` (Sim 1 586 273 chu kỳ, FPGA WNS 2,062 ns, ASIC die 6,1 mm², LVS 2 giờ). Đã chạy thật trên cluster:
  VexRiscv (`minimal`, `standard`), PicoRV32 (`standard`); đổi CPU trong VexRiscv bằng `cpu_variant` (`minimal`,
  `lite`, `standard`, `imac`, `full`...). CPU khác chưa thử: image chỉ có GCC RISC-V, boot ROM thẻ SD là RV32I, firmware
  kit dùng trap chuẩn (`mcause`); VexRiscv-SMP/VexiiRiscv/NaxRiscv sinh RTL bằng SpinalHDL (cần Java), Minerva/Sentinel
  cần Amaranth, SERV khoảng 32 chu kỳ mỗi lệnh.
- **fpga, asic** (01/12/2026, chưa chạy): project SoC bật bằng `steps: [gen, sim, fpga, asic]`. FPGA chỉ chế độ `ooc`
  (chưa có vỏ board); `clock.xdc`/`sources.f` ghi sau gen; `build.tcl` chép `rtl/*.init` vào `fpga/` cho `$readmemh`.
  ASIC dùng `config.mk` tự sinh; bộ nhớ lớn cần `SYNTH_MEMORY_MAX_BITS` (ORFS mặc định 4096 bit) trong
  `asic.config_extra`. GLS FPGA/ASIC chạy testbench UART trên netlist: với BIOS (30,9 triệu chu kỳ) xsim trên netlist FPGA
  ước lượng khoảng 10 giờ (chạy thật 01/12/2026: 600 s mới tới banner), nên litex-soc đặt `sim.gls_timeout_s` 12 giờ;
  timeout của lệnh Vivado (power_saif.tcl) và GLS ASIC tự nới theo khoá này.
- **Firmware thay BIOS** (`soc.firmware: fw`): ROM chứa chương trình của project (`soc/fw/`, kit có bản mẫu
  `flow/kit/soc/fw/`: `main.c` phép kiểm cpu/sram/timer, `Makefile` theo mẫu `software/demo` của LiteX, `linker.ld`
  chạy thẳng trong ROM). `litex_gen.py` cho ROM giá trị tạm để Builder không biên dịch BIOS, biên dịch thư viện LiteX,
  rồi hook `init_mems` make firmware và nạp `fw.bin` vào ROM. Gate mặc định khi có firmware: `RESULT: PASS`; project đặt
  thêm dòng kiểm trong `sim.pass_patterns`. `soc.identifier: false` bỏ khối identifier. Project mẫu
  `projects/litex-soc-mini/`. `main.c` của kit tự định nghĩa `litex_startup_init` và `isr` (bản của libbase kéo theo
  `printf` và driver UART dùng ngắt, khoảng 2,5 KiB).
- **Boot từ SPI flash** (`soc.boot: spiflash`, 04/12/2026, thử trong sandbox, chưa chạy trên cluster): `litex_gen.py`
  thêm SPI flash ngoài (LiteSPI 1x, memory-mapped, model W25Q128JV, lệnh FAST READ `0x0B`, xung `soc.spiflash_mhz`,
  mặc định 25 MHz; cổng `spiflash_cs_n/clk/mosi/miso`). ROM chỉ chứa boot ROM (`flow/kit/soc/boot/boot.S`, địa chỉ lấy
  từ `boot_cfg.h` do `litex_gen.py` sinh): đọc ảnh ở offset 0 của flash (magic `CHIA`, số byte, `fw.bin`), chép vào
  đầu SRAM rồi nhảy tới; sai magic hoặc ảnh lớn hơn SRAM thì in `BOOT FAIL`. Firmware link vào SRAM
  (`soc/fw/linker_sram.ld`), ảnh ghi ra `rtl/<dut>_flash.init` (mỗi dòng một byte hex). Testbench do flow sinh có model
  SPI flash (chế độ 0, `0x03`/`0x0B`, đọc liên tục, phần chưa ghi đọc ra `0xff`, lệnh khác là FAIL; `+bootimg=<file>`
  chọn ảnh khác, trước 09/12/2026 tên là `+flash=`); Sim, GLS FPGA và GLS ASIC chép `rtl/*.init` vào thư mục chạy. Gate gen thêm: có ảnh flash. Cần
  `soc.firmware`. Có `soc/power_fw/` thì gen build thêm ảnh tải công suất `rtl/<dut>_flash_power.init`;
  `power_saif.tcl` (OOC) khi thấy ảnh này chạy xsim 2 lần: GLS với firmware test (`xsim_pw/xsim.log`) và SAIF với
  `-testplusarg bootimg=<ảnh tải>` (`xsim_pw/xsim_power.log`, cũng phải PASS).
- **Boot từ thẻ SD** (`soc.boot: sdcard`, 09/12/2026; chạy thật 10/12/2026 với litex-soc-mini: baseline, board, board thật PASS): như `spiflash`
  nhưng SoC không có LiteSPI; `litex_gen.py` gọi `add_spi_sdcard` của LiteX (SPIMaster 8 bit, cổng
  `spisdcard_clk/cs_n/mosi/miso`). Boot ROM `flow/kit/soc/boot/boot_sd.S` (836 byte, vừa ROM 1 KiB): SCK 400 kHz, 80
  xung với CS cao, CMD0, CMD8 (kiểm `0x1AA`), CMD55 + ACMD41 (HCS) tới khi thẻ sẵn sàng, CMD58 (CCS: SDHC đánh địa chỉ
  theo block, SDSC theo byte), CMD16 512, rồi chuyển SCK lên `soc.sdcard_mhz` (mặc định 12,5) và đọc từng sector bằng
  CMD17 từ `soc.sd_sector` (mặc định 64, vùng trống trước phân vùng đầu của thẻ đã định dạng). Ảnh cùng định dạng ảnh
  flash (magic `CHIA`, số byte, `fw.bin`), ghi ra `rtl/<dut>_sdcard.init`. Lỗi in `BOOT FAIL <bước>` theo trình tự ở đầu
  `boot_sd.S`: `2` không có thẻ / thẻ không trả lời CMD0, `3` CMD8 (thẻ v1 cũ), `4` ACMD41 hết lượt chờ, `5` CMD58, `6`
  CMD16, `7` CMD17 / chờ token, `9` sai magic, `A` ảnh lớn hơn SRAM. Testbench có model thẻ theo chuẩn SD chế độ SPI: bỏ qua
  CMD0 nếu chưa có >= 74 xung CS cao hoặc CRC sai, CMD8 cần CRC `0x87`, ACMD41 bận 2 lần đầu, CMD17 trả `FF FF FE` +
  512 byte + CRC giả; SCK nhanh hơn 400 kHz trước khi ACMD41 xong hoặc nhanh hơn 25 MHz sau đó là `RESULT: FAIL`.
  Plusarg: `+bootimg=<file>`, `+sd_sdsc` (thẻ SDSC), `+sd_nocard`. Thử trong sandbox 09/12/2026 (litex-soc-mini, firmware
  kit 1488 byte): SDHC và SDSC PASS ở 1 368 294 chu kỳ (SPI flash: 365 830; phần lớn chênh lệch do khởi động thẻ ở 400
  kHz, 2 lần boot vì reset giữa chừng); không thẻ, sai magic, ảnh quá lớn ra `BOOT FAIL 2/9/A`; boot ROM sửa cho
  khởi động ở 12,5 MHz thì model báo FAIL; `tb_board.v` + vỏ SD trên RTL (Verilator) PASS.
- **Khối thêm của project** (`soc.ext`, 15/12/2026; thử trong sandbox với `ascon-soc`, chưa chạy trên cluster):
  `soc.ext: <file>.py` (file trong `soc/` của project) có hàm `extend(soc)`; `litex_gen.py` gọi sau các ngoại vi của kit
  (LiteX xếp lại địa chỉ CSR; boot ROM, firmware lấy địa chỉ từ `csr.h`). Trong đó project thêm RTL bằng
  `soc.platform.add_source(<đường dẫn>, language="systemverilog")` và gắn module Migen (ví dụ wrapper CSR: `soc.ascon = AsconCSR()`, CSR ra `generated/csr.h` với tiền tố
  tên đó). Header `.svh/.vh` thêm bằng `add_source` cũng được chép sang `rtl/` của lần chạy; khi có header, `include_dirs`
  của lần chạy là `rtl` (Verilator, Vivado, ORFS), không thì giữ rỗng như cũ. Agent không đổi được khoá này. Mẫu:
  `projects/ascon-soc/soc/ascon_ext.py` (lõi Ascon-AEAD128 SV qua CSR thăm dò). Thử: `ascon-soc` gen + Sim PASS (firmware
  kiểm 11 vector KAT); `litex-soc-mini` (không có `ext`) trùng số cũ 1 368 294 chu kỳ. Yosys 0.33 trong sandbox không đọc
  được cổng mảng packed của lõi (Yosys 0.68 của ORFS đọc được, baseline `ascon-core`), nên FPGA/ASIC chưa kiểm.
- **Khối thêm theo danh sách** (`soc.blocks`, 18/12/2026; thử trong sandbox với `projects/periph-soc`, chưa chạy trên
  cluster): mỗi mục là một bảng có `type`, `name` tuỳ chọn và khoá riêng của loại; code ở `kit/soc/litex_blocks.py`
  (chép sang `soc/` của lần chạy). Chân ra ngoài tách vào/ra, không tristate (flow ASIC sky130 không có pad tristate):

  | type | Khoá (mặc định) | Cổng top | Model trong testbench sinh | Kiểm |
  |---|---|---|---|---|
  | `gpio` | `name` (gpio), `width` (8, tối đa 32) | `<n>_o`, `<n>_i` | nối `<n>_o` → `<n>_i` | firmware ghi 3 mẫu, đọc lại |
  | `spi` | `name` (spi0), `freq_mhz` (10) | `<n>_clk`, `<n>_cs_n`, `<n>_mosi`, `<n>_miso` | slave mode 0: trả 0xa5, rồi đảo bit byte trước | firmware truyền 2 byte |
  | `i2c` | `name` (i2c0) | `<n>_scl`, `<n>_sda_o` (0 = kéo thấp), `<n>_sda_i` | EEPROM 256 byte ở 0x50, SDA nối AND | firmware ghi 2 byte, đọc lại, địa chỉ 0x51 phải NACK |
  | `pwm` | `name` (pwm0) | `<n>` | đo duty 1 000 chu kỳ từ cạnh lên đầu | testbench: firmware đặt 25/100, phải được 250 ± 2 |
  | `timer` | `name` (timer1) | không | không | firmware như `timer_test` |
  | `uart` | `name` (uart1), `baud` (115200) | `<n>_tx`, `<n>_rx` | nối `<n>_tx` → `<n>_rx` | firmware gửi 2 byte, đọc lại |
  | `ext` | `file` (bắt buộc) | do file tự thêm | không | không |

  `ext` như `soc.ext` nhưng được nhiều file (IP RTL tự viết + wrapper CSR); file đó không nên thêm cổng top, vì
  testbench sinh không nối chúng. `litex_gen.py` ghi `generated/chia_blocks.h` (mỗi khối một hàm kiểm) trước khi build
  firmware; `main.c` của kit gọi `chia_blocks_check(report)` sau `uart_rx_test`, mỗi khối in `<n> test: ok`, flow tự
  thêm `^<n> test: ok` vào `sim.pass_patterns`. PWM do testbench kiểm: thấy `soc.done` thì in `TB: <n> duty .. ok`,
  sai thì in `RESULT: FAIL <n> duty ...` thay cho PASS. Firmware riêng của project muốn dùng thì
  `#include <generated/chia_blocks.h>` và gọi `chia_blocks_check(report)` trước `soc.done`. SDC ASIC thêm false path cho
  chân GPIO, UART phụ, I2C, PWM (vào đi qua bộ đồng bộ 2 flop); SPI giữ độ trễ I/O như SPI flash. Agent không đổi được
  khoá này. Lệnh `board` báo lỗi khi có khối có chân (vỏ `fpga_top` của kit chưa gán chân cho chúng). Khai sai (loại lạ,
  khoá lạ, tên trùng hoặc trùng khối có sẵn, `width`/`freq_mhz`/`baud` ngoài giới hạn, file `ext` không có) báo lỗi
  ngay khi đọc project.
- **Testbench SoC (từ 05/12/2026)**: thấy `RX?` trên `serial_tx` thì gửi `CHIA` vào `serial_rx` (8N1, cùng baud);
  firmware kit có `uart_rx_test` đọc lại qua FIFO RX. Sau ký tự UART thứ 8, testbench giữ `rst` 16 chu kỳ rồi nhả
  (in `TB: mid-run reset done`), SoC phải boot lại từ đầu; `+no_midrst` bỏ. SDC ASIC của SoC LiteX thêm
  `set_false_path` từ `rst`, `serial_rx` (đã có bộ đồng bộ 2 flop) và tới `serial_tx`; SPI flash giữ độ trễ I/O theo
  chu kỳ (LiteSPI tạo SCK và lấy mẫu MISO bằng clock sys). Chưa làm: test truy cập địa chỉ không tồn tại (bus timeout
  mặc định của LiteX 10^6 chu kỳ, gấp 4 lần cả bài test).
- **Macro SRAM ở nhánh ASIC** (`asic.sram_macro`, `flow/macro.py`, 03/12/2026): thay bộ nhớ `sram` của SoC LiteX bằng
  macro OpenRAM (sky130) chỉ ở ASIC; quy ước của người dùng: không kiểm DRC/LVS bên trong macro, chỉ kiểm thiết kế
  của mình. Các bước:
  - gen: tách khối "Memory sram" khỏi `<dut>.v` ra module `<dut>_sram` (`rtl/<dut>_sram.v`, hành vi giữ nguyên; mẫu
    khối LiteX khớp chặt, lệch là lỗi). Sim và FPGA dùng bản này.
  - driver (khi chép nguồn): chép `.gds .lef .v _TT_1p8V_25C.lib` của macro từ `asic.macro_lib/<tên>/` (mặc định
    `~/tools/sram_lib`, trên máy chạy driver) vào `asic/macro/`; sinh `asic/<dut>_sram_macro.v` (cùng module
    `<dut>_sram`, gọi macro: cổng 0 đọc/ghi, `csb0 = 0`, `web0 = ~|we`, `wmask0 = we`; cổng 1 tắt; SRAM lớn hơn một
    macro thì ghép 2^k macro theo bank: bit địa chỉ cao chọn bank, `csb0` chỉ bật ở bank được chọn, chọn bank chốt
    một chu kỳ để lấy dữ liệu đọc), `asic/tapcell.tcl`
    (cắt row trong halo `asic.macro_halo_um`), `asic/pdn.tcl` (nối `vccd1`/`vssd1` vào VDD/VSS rồi dùng PDN của
    platform), CDL hộp đen `asic/signoff/<tên>.cdl` (chỉ chân, theo LEF). `config.mk` thay `rtl/<dut>_sram.v` bằng
    wrapper, thêm `ADDITIONAL_LEFS/LIBS/GDS`, `MACRO_PLACE_HALO`, `TAPCELL_TCL`, `PDN_TCL` (các biến này vào
    `asic.fixed_vars`). Floorplan kiểm log có dòng `CHIA_MACRO_PDN` (ORFS dùng đúng `pdn.tcl`).
  - DRC (`asic.drc_deck: precheck`, mặc định của mọi SoC LiteX, có macro hay không): deck efabless `sky130A_mr.drc` (chép từ `<macro_lib>/decks/`), FEOL + BEOL +
    offgrid, chạy trên `asic/signoff/<dut>.gds` = GDS cuối có hình pin của cell top chép từ datatype 16 sang 20 (ORFS
    ghi pin DEF chỉ ra lớp `.pin`; deck precheck chỉ đọc lớp vẽ). Vi phạm có mọi toạ độ nằm trong khung một instance
    macro bị bỏ và đếm riêng (`drc_in_macro`). Từ 05/12/2026 chạy thêm check mật độ kim loại của efabless
    (`met_min_ca_density.lydrc` của `mpw_precheck`, commit `0941bdc`, Apache-2.0, chép nguyên văn vào
    `flow/kit/asic/`): clear-area density li1..met4 ≥ 0,4, met5 ≥ 0,24 trên cả khối (tính cả macro); mật độ từng lớp
    ghi vào `drc_ca_density`, vi phạm cộng vào số DRC. Gate: 0 vi phạm còn lại.
  - LVS: `make lvs` với `CDL_FILE` = CDL platform + CDL hộp đen và bản chép deck Ruby có `blank_circuit` cho tên macro
    (thường và viết hoa: netlist CDL bị viết hoa), chèn trước `align`; chân của macro bên layout không có trong LEF
    (body toàn cục `VNB` do deck đặt) bị bỏ. Hai phía đều là circuit "abstract" nên KLayout ghép chân theo tên.
  - GLS ASIC: thêm model Verilog của macro (bản chép tắt `VERBOSE`).
- Agent cho SoC: xem Bước 3. Chưa có: sweep FPGA cho SoC (từ chối project SoC). Sweep ASIC
  chạy được với SoC (lấy RTL từ baseline).
- Board (06/12/2026, lệnh `board`; chạy thật trên cluster với litex-soc-mini, `KẾT QUẢ: OK`; nạp board Arty A7 Rev E thật 09/12/2026, UART PASS): SoC LiteX boot từ SPI
  flash lên Arty A7-100T. Bước FPGA của baseline/agent vẫn out-of-context; `flow/board.py` gen lại SoC từ `project.yaml`
  rồi dựng vỏ của kit `kit/soc/board/arty_a7_100t/` trên khối vivado:
  - `fpga_top.v`: khác vỏ ALU ở chỗ SoC tự kiểm bằng CPU + firmware qua UART, nên vỏ chỉ nối chân (ALU không có đường
    I/O nên vỏ của nó tự sinh vector LFSR/MISR và báo bằng LED). Clock E3 nối thẳng `clk` (SoC phải là 10 ns), nút
    `ck_rst` → `rst` (đảo mức, CRG của SoC đồng bộ 2 flop), UART A9/D10, SPI flash cấu hình: SCK qua `STARTUPE2.USRCCLKO`
    ra chân CCLK, CS L13, MOSI K17, MISO K18, DQ2/DQ3 giữ 1; LED 0 nhịp tim, LED 1 sáng khi giữ reset.
  - `board.xdc`: chân theo master XDC của Digilent, cấu hình SPIx4 33 MHz nén; UART/reset/LED false path; SPI chặn phần
    trễ trong FPGA bằng `set_max_delay -datapath_only` (flop → pad 8 ns, pad MISO → flop 6 ns), phần ngoài theo
    datasheet: cửa sổ MISO là nửa chu kỳ SCK (12,5 MHz: 40 ns) phải chứa route tới USRCCLKO khoảng 3 + T_USRCCLKO 7,5
    (DS181, -1) + bo mạch 0,6 + tV flash 8 + 6 = 25,1 ns. Ở 25 MHz (20 ns) không còn biên, nên project lên board đặt
    `soc.spiflash_mhz: 12.5`.
  - `build.tcl`: bitstream, `out/funcsim.v`, `write_cfgmem` ra `out/fpga_top.mcs` (bitstream ở 0x0, ảnh firmware
    `fw.bin` ở `soc.flash_offset`, phải >= 4 MiB và chia hết 64 KiB); `program_flash.tcl` nạp `.mcs` qua cáp USB.
  - GLS: testbench SoC sinh với `board=True` (`tb_board.v`, DUT là `fpga_top`, SCK lấy ở chân `USRCCLKO`) trên netlist
    sau route. Gate: `.bit` + `.mcs`, WNS/WHS >= 0, GLS PASS theo `sim.pass_patterns`; methodology chỉ ghi lại.
  - 3 cạnh SCK đầu sau cấu hình không ra chân CCLK (AMD AR 52626): boot ROM đọc bỏ một word trước khi đọc magic. Model
    flash của `tb_board.v` bỏ qua lệnh lạ tới khi CS lên như flash thật (testbench Sim thường vẫn FAIL ngay). Thử trong
    sandbox với `STARTUPE2` giả nuốt 3 cạnh: có lần đọc bỏ thì PASS; bỏ nó thì lần boot đầu in `BOOT FAIL`, lần reset giữa
    chừng của testbench cứu lại nên vẫn ra `RESULT: PASS`; `fail_patterns` phải có `"BOOT FA"` (reset cắt dòng sau ký tự
    thứ 8) mới chặn được. Model unisim của Vivado không mô phỏng chuyện này.
  - `soc.boot: sdcard` (09/12/2026; board thật Arty A7 Rev E + Pmod MicroSD PASS 10/12/2026): vỏ `fpga_top_sdcard.v` + `board_sdcard.xdc` (`board.py`
    chép thành `fpga_top.v`, `board.xdc`). Thẻ microSD qua module Pmod MicroSD của Digilent ở cổng JD, chân theo
    litex-boards (`sdcard_pmod_io("pmodd")`): JD1 D4 CS#, JD2 D3 MOSI, JD3 F4 MISO, JD4 F3 SCK, kéo lên CS#/MOSI/MISO;
    SCK ra chân thường nên không cần `STARTUPE2` và không có chuyện 3 cạnh đầu bị nuốt. Ràng buộc: flop → pad 8 ns,
    pad MISO → flop 6 ns; cửa sổ 40 ns ở 12,5 MHz chứa 8 + dây ~2 + tODLY của thẻ 14 + 6 = 30 ns. `.mcs` chỉ có
    bitstream (flash của board chỉ để FPGA tự cấu hình lúc bật nguồn); firmware ra `board/sdcard.bin`, ghi lên thẻ bằng
    `scripts/sdcard_write.sh <sdcard.bin> /dev/sdX [<sector>]`: từ chối thiết bị không phải ổ rời (removable hoặc MMC; ổ USB cố định bị từ chối),
    thẻ có phân vùng đang mount, ảnh chồng lên phân vùng đầu (đọc thẳng bảng MBR/GPT), sector < 34 trên thẻ GPT; hỏi
    `YES`, `dd seek=<sector> conv=fsync`, đọc lại so khớp (thử trên loop device trong sandbox, bỏ phép kiểm ổ rời). Đổi
    firmware chỉ cần ghi lại thẻ và bấm RESET, không build lại bitstream. Thẻ có phân vùng đầu trước sector 67 (gặp thật:
    thẻ từng ghi ảnh boot thô, phân vùng đầu ở sector 34) bị từ chối; phân vùng lại cả thẻ: `wipefs -a`, `sfdisk` với
    `start=2048, type=c`, `mkfs.vfat -F 32` (lệnh đủ ở README của litex-soc-mini).
  - Trên máy cắm board: `scripts/board_uart.py <project>` nghe UART (pyserial, baud của project), trả lời `RX?` bằng
    `CHIA`, chấm theo `pass_patterns` (bỏ mẫu `TB:`/`RESULT:` chỉ testbench in) và `fail_patterns`.

- Board cho project RTL (09/12/2026; chạy thật với demo-alu/NoCG: cluster `KẾT QUẢ: OK`, nạp JTAG lên Arty A7 Rev E, bấm nút PASS): project khai báo `fpga.board_dir`
  (thư mục vỏ board của riêng project, tính từ file YAML như `fpga.hook`) chứa `<board>/fpga_top.v` (`@DUT@` thay bằng
  `dut`), `board.xdc`, `tb_board.v`. `flow/board.py` chép chúng cùng `build.tcl`, `program_jtag.tcl`, `program_flash.tcl`
  của kit; `sources.f` lấy RTL theo biến thể FPGA (`--variant`, mặc định biến thể đầu; `replace` đổi thành
  `../fpga/<file>`, `synth` ghi vào `synth_opts.tcl`). Không có bước gen; `.mcs` chỉ chứa bitstream. Gate như SoC: `.bit`
  + `.mcs`, WNS/WHS >= 0, GLS `tb_board.v` trên netlist sau route PASS. Vỏ này chỉ để nạp board thử; bước FPGA của
  baseline/agent vẫn đo `fpga/fpga_top.v` của project. Ví dụ: `projects/demo-alu/common/board/` (switch, nút, LED, UART).
  Nạp nhanh qua JTAG (mất khi tắt nguồn): `program_jtag.tcl out/fpga_top.bit`; nạp lâu dài: `program_flash.tcl out/fpga_top.mcs`.
  Tắt nguồn thì FPGA nạp lại thứ đang có trong flash, không cần xoá flash. Từ 10/12/2026 lệnh `board` in JTAG làm cách nạp mặc định
  cho project RTL và SoC boot thẻ SD; SoC boot `spiflash` vẫn phải nạp flash vì firmware nằm trong đó.

### Khi bị chặn

| Hiện tượng | Nguyên nhân thường gặp | Sửa |
|---|---|---|
| Sim FAIL dù tb in đúng | regex `--pass` không khớp | sửa `sim.pass_patterns` trong `project.yaml` (regex để trong nháy đơn) |
| Lint chặn | lỗi lint thật (không phải cảnh báo) | sửa RTL, hoặc tạm `"lint": False` |
| GLS FPGA treo hoặc FAIL | tb đọc tín hiệu bên trong, hoặc reset dưới 100 ns | quy ước 2 và 4 ở bước 0 |
| ASIC dừng ở synth | Yosys không đọc được cú pháp SV đó | viết lại đoạn đó |
| Timing âm | 10 ns quá nhanh cho khối | tăng `period_ns` trong `clocks` |
| FPGA dừng: `SAIF khớp x % net (cần >= 50 %)` | tên net escaped (`\a[0][1]_i_2_n_0`) không ghép được; từ 19/12/2026 `power_saif*.tcl` tự đổi tên (`xsim_pw/act_fix.saif`) | còn dưới 50 % thì xem `report_switching_activity` (net `(D)` là chưa khớp), `docs/troubleshooting.md` mục 3 |

Project có vỏ board riêng (`fpga/build.tcl`, `fpga_top.v`, tb riêng) thì chạy chế độ `board` như demo ALU (mục "Quy ước
nguồn khi project tự viết file"). SoC chỉ sinh bằng LiteX (repo bỏ Chipyard từ 19/12/2026).

## Lệnh

Chạy trên head, trong `chia_env`, cluster theo khối đã bật (`python scripts/chia-up-blocks.py --fpga --asic`):

```bash
python flow/run.py <project> baseline [--fpga-period 5.3] [--stages sim,fpga,asic] [--plusarg k=v] [--fpga-opt k=v]
```
```bash
python flow/run.py <project> agent [--rounds 2] [--steps sim,fpga,asic] [--baseline <run_dir>]
```
```bash
python flow/run.py <project> sweep fmax|power [--period 5.3] [--values 10,30]
```
```bash
python flow/run.py <project> sweep asic --values 0.5,0.4 [--var PLACE_DENSITY] [--from <baseline run_dir>]
```
```bash
python flow/run.py <project> board
```
```bash
python flow/run.py show <run_dir>
```
```bash
python flow/clean_runs.py [--yes] [--only <group>/<project>]
```

`run.py` submit job từ gốc repo (`chia job submit --working-dir . -- python -m flow.<pha> --project <project>`), phục vụ
`WORK_DIR` qua `http://127.0.0.1:8765` và mở trang status. `clean_runs.py` mặc định chỉ liệt kê; nó dọn cả các lần `examples/litex_smoke.py`
(giữ lần mới nhất, `--keep-smoke`), thư mục khác trong `WORK_DIR` chỉ in dung lượng. Kết quả: `<WORK_DIR>/<group>/<project>/<run_id>/`
(`projects/<tên>/` không có nhóm: `<WORK_DIR>/<tên>/<run_id>/`).

## Các file

| File | Việc |
|---|---|
| `project.py` | đọc `<project>/project.yaml` (gộp `extends`, kiểm khoá lạ và kiểu), gộp mặc định, chép nguồn + kit vào thư mục chạy, ghi `clock.xdc`/`sources.f`/`synth_opts.tcl` của FPGA |
| `orchestrate.py` | gửi task, đợi song song (`ray.wait`), ghi sự kiện cho trang status; các nhánh `run_gen`, `run_sim`, `run_fpga`, `run_asic` dùng chung cho baseline và agent |
| `tasks_gen.py`, `tasks_sim.py`, `tasks_fpga.py`, `tasks_asic.py` | các task CHIA và cách đọc kết quả của công cụ |
| `baseline.py` | pha 1 |
| `board.py` | Lên board: SoC (gen + vỏ board của kit) hoặc project RTL (vỏ `fpga.board_dir`), bitstream, `.mcs`, GLS vỏ board (`results/board.json`, không có trang status) |
| `agent.py` | pha 2 + `results/compare.md`; luật phạm vi sửa và luật nhận/loại |
| `status.py` | trang status (tiếng Anh): flow có gate, timeline Gantt theo khối, kết quả, log và file. Dùng chung cho mọi project: số ô flow và cột kết quả theo `steps` (1–3 bước), nhãn công cụ và dòng thông tin (DUT, clock, part, platform) lấy từ `project.yaml`, dòng ICG/công suất instance chỉ hiện khi project có, thêm dòng của `sim.metrics` |
| `sweep.py` | quét FPGA: Fmax từng biến thể, công suất SAIF theo một opt của project; quét ASIC: một biến ORFS trên bản baseline (02/12/2026, thử trong sandbox với `run_asic` giả, chưa chạy trên cluster): mỗi điểm chép baseline, chỉ đổi dòng `export <VAR>` của `asic/config.mk`, chạy đủ ASIC và gate, các điểm chạy lần lượt để thời gian route so được; bảng có dòng baseline, số vi phạm DRT mỗi vòng |
| `run.py`, `clean_runs.py` | submit + mở trang; dọn `WORK_DIR` |
| `macro.py` | macro SRAM ở nhánh ASIC: tách SRAM LiteX, chép file macro, wrapper/tapcell/PDN/CDL hộp đen, lọc DRC trong macro, deck LVS hộp đen |
| `kit/` | file cố định chép vào thư mục chạy nếu project không có bản riêng: `sim/sim_main.cpp`, `fpga/power_saif.tcl`, `asic/signoff.tcl`, `asic/render_gds.py` (ảnh `layout.png` toàn chip, với sky130 chỉ vẽ kim loại + via), `platforms/<platform>/cells_extra.v` → `asic/gls/cells_extra.v`, `soc/litex_gen.py` (project SoC), `soc/litex_blocks.py` (`soc.blocks`), `soc/fw/` (`soc.firmware: fw`), `soc/boot/` (`soc.boot: spiflash`: `boot.S`; `sdcard`: `boot_sd.S`), `soc/board/<board>/` (vỏ board của lệnh `board`) |

## Đồ thị task

```
[gen_soc (litex), project SoC] ─► sim_build (sim) ─► sim_run (verilator) ─► fpga [fpga_sim trước ở pha 2] (vivado)
  ─► asic_synth ─► floorplan ─► place ─► cts ─► route ─► finish (asic, lần lượt)
       └─► asic_drc ‖ asic_lvs ‖ asic_sta_<corner>… (asic, mỗi task cfg.asic.check_slots = 0,25 slot) ‖ asic_gls (sim)
```

Bước sau chỉ chạy khi bước trước qua gate. Ở baseline, FPGA chưa đạt sign-off (timing, methodology) chỉ là cảnh báo;
ở agent là gate. Mỗi task ghi `t_start`/`t_end` trên worker, nên timeline của trang status đúng cả khi chạy song song.

## Khai báo project (`<project>/project.yaml`)

File YAML chỉ chứa số liệu (từ 01/12/2026; trước đó là `project.py`, nay không còn đọc). Flow gộp nó với `DEFAULTS`
trong `flow/project.py`, đọc bằng `yaml.safe_load` (PyYAML có sẵn trong `chia_env` vì Ray cần). Khoá gõ sai hoặc sai
kiểu (ví dụ `steps: sim` thay vì `[sim]`) bị báo lỗi ngay khi đọc, trước khi submit job.

```yaml
# projects/demo-alu/CG/project.yaml
extends: ../common/alu.yaml          # gộp file cha trước, file này ghi đè từng khoá lồng (fpga.variants thay cả bảng)
dut: CG_alu
title: 8-bit ALU with clock gating (ICG on input and output registers)
fpga:
  variants:
    latch: {replace: {}, synth: [], note: "icg_sim.v as is: latch + LUT on the clock path"}
    ce:    {replace: {../rtl/icg_sim.v: icg_fpga_ce.v}, synth: [-gated_clock_conversion, auto], note: ...}
```

- Regex để trong **nháy đơn** (`'\[PASS\]'`): YAML không xử lý `\` trong nháy đơn; nháy kép thì phải viết `\\`.
- Đoạn văn dài (mô tả cho agent) viết sau `>-`, xuống dòng thoải mái, YAML nối lại thành một dòng.
- Chuỗi có `: ` hoặc bắt đầu bằng `[`, `{`, `*`, `#` phải để trong nháy. Giá trị `yes/no/on/off` là true/false.
- `extends: <file.yaml>`: đường dẫn tính từ file đang khai báo; nối được nhiều tầng.
- Code (nếu cần) để riêng trong file `.py`, trỏ tới bằng `fpga.hook: <file.py>:<hàm>` (đường dẫn tính từ file YAML
  khai báo nó). Hàm `f(fpga_dir, opts) -> (list tham số synth_design, dict info)`; info đưa vào prompt agent (ví dụ
  `en_thr`). Demo ALU: `common/alu_hooks.py:fpga_synth_args` tính `EXP_SIG` khi đổi tỉ lệ gửi phép.

Bảng dưới ghi tên trường theo dạng `bảng.khoá`:

| Trường | Ý nghĩa |
|---|---|
| `dut` | **bắt buộc**: module top của RTL |
| `name`, `group` | mặc định: tên thư mục project và thư mục cha |
| `title` | một dòng mô tả, hiện trên trang status |
| `steps` | `[sim, fpga, asic]`; `sim` bắt buộc, `fpga`/`asic` tắt được |
| `rtl`, `include_dirs` | file RTL theo thứ tự đọc (mặc định `rtl/*.v`, `rtl/*.sv`; header `.svh/.vh` được `include từ `include_dirs`, mặc định `["rtl"]`) |
| `clocks` | `[{port: clk, period_ns: 10}]`; clock đầu là clock chính (SDC, XDC, chu kỳ FPGA mặc định). Mới hỗ trợ một clock |
| `sim.kind` | `"verilator"` (testbench Verilog/SV tự kiểm), loại duy nhất |
| `sim.tb`, `sim.tb_top`, `sim.dut_instance` | testbench (mặc định `sim/tb_<dut>.v/.sv`), module top (mặc định `tb_<dut>`), instance DUT (tự dò) |
| `sim.pass_patterns`, `sim.fail_patterns` | regex: mọi mẫu pass phải có, không mẫu fail nào được có trong log; không khai báo thì dùng dòng `RESULT: PASS` |
| `sim.lint` | `errors` (mặc định: lỗi lint mới chặn, cảnh báo ghi lại), `strict` (-Wall sạch, demo ALU), `false` |
| `sim.plusargs` | plusarg mặc định của testbench |
| `sim.fcov_module` | module functional coverage (tuỳ chọn); không có thì luật Sim của agent dùng line/toggle/branch |
| `sim.metrics` | số liệu riêng của project đọc từ log mô phỏng, hiện ở bảng Sim của trang status và `compare.md`: `[{key, label, regex, better, scale}]` (nhóm 1 của lần khớp cuối) hoặc `count: true` (số lần khớp). Chỉ để xem, không ảnh hưởng gate hay luật agent |
| `fpga.mode` | `"board"` (có `fpga/build.tcl` + vỏ board, ra bitstream) hoặc `"ooc"` (mặc định khi không có: out-of-context, không bitstream; công suất SAIF và GLS chạy testbench Sim trên netlist sau route) |
| `fpga.part`, `fpga.board`, `fpga.top`, `fpga.period_ns` | part (bắt buộc khi bật fpga), tên board để hiển thị, top, chu kỳ mặc định (mặc định: chu kỳ clock chính) |
| `fpga.variants` | `{tên: {replace: {dòng sources.f: file thay}, synth: [tham số], note}}`; biến thể đầu là mặc định |
| `fpga.power_instance` | instance dưới top đọc công suất riêng |
| `fpga.hook` | `<file.py>:<hàm>`: hàm móc thêm tham số synth_design (xem trên) |
| `fpga.board_dir` | project RTL: thư mục vỏ board cho lệnh `board` (`<board>/fpga_top.v` với `@DUT@`, `board.xdc`, `tb_board.v`); chỉ dùng khi nạp board |
| `fpga.opts`, `fpga.sweep_opt` | tham số riêng cho hàm móc; opt được `sweep power` quét |
| `fpga.fixed` | file `.v` trong `fpga/` agent không được sửa (ngoài `fpga_top.v`, `tb_*.v`) |
| `asic.platform`, `asic.cell_prefix`, `asic.tt_lib`, `asic.corner_glob`, `asic.ocv_derate` | platform ORFS, thư viện tt cho GLS, `.lib` corner thật (nếu có), derate OCV |
| `asic.sta_lib_corners` | `false` (mặc định từ 06/12/2026): STA chỉ tt và tt + OCV; `true`: thêm mọi `.lib` khớp `corner_glob` (ss/ff) |
| `asic.sta_setup_report_only` | glob tên corner chỉ báo cáo setup, hold vẫn là gate (mặc định `["ss_*"]`; `[]` để ss chặn gate như chuẩn sign-off) |
| `asic.gls_rand_seeds` | seed của các lần GLS ASIC với giá trị đầu ngẫu nhiên, ngoài 2 lần toàn 0 và toàn 1 (mặc định `[12345, 99999, 271828]`; Verilator 5.020 với seed nhỏ cho giá trị gần toàn 1) |
| `asic.fixed_vars` | biến `config.mk` agent không được đổi (có `asic.sram_macro` thì thêm các biến gắn macro) |
| `asic.sram_macro`, `asic.macro_lib`, `asic.macro_halo_um` | (SoC LiteX, sky130hd) tên macro OpenRAM thay SRAM ở ASIC, thư viện macro trên máy driver (mặc định `~/tools/sram_lib`), halo quanh macro (µm, mặc định 20) |
| `asic.drc_deck` | `orfs` (`make drc`) hoặc `precheck` (deck efabless `sky130A_mr.drc` trong `<macro_lib>/decks/`, xem mục SoC). Bỏ trống: SoC LiteX dùng `precheck`, project khác `orfs`; `precheck` chỉ cho SoC LiteX (người dùng chốt 04/12/2026) |
| `asic.utilization`, `asic.place_density`, `asic.io_pct`, `asic.config_extra`, `asic.stage_timeout_s` | cho `config.mk`/SDC tự sinh: CORE_UTILIZATION, PLACE_DENSITY, độ trễ vào/ra (tỉ lệ chu kỳ), dòng thêm (ví dụ `export SYNTH_HDL_FRONTEND = slang`); giới hạn giây mỗi task make của ASIC: synth…finish, DRC, LVS, STA (mặc định 3 600) |
| `asic.num_cores` | `NUM_CORES` truyền cho mọi lệnh make ORFS (`openroad -threads`); trống (mặc định) = tự dò số CPU container thấy và dùng 1/5 (20 → 4, tối thiểu 1); đặt số để ghi đè (không vượt số CPU). Phải đặt rõ: Ray đặt `OMP_NUM_THREADS=1` cho task, `nproc` tôn trọng biến này nên ORFS tự dò ra 1 luồng (mọi lần chạy ASIC trước 04/12/2026 đều 1 luồng) |
| `agent.description`, `agent.variant`, `agent.sim_hints`, `agent.fpga_wrapper` | đoạn mô tả đưa vào prompt (`fpga_wrapper` dùng được `{en_thr}`… của info) |
| `agent.fw_keep` | (SoC) tên hàm C trong firmware agent phải giữ nguyên, kèm lời gọi `report` của chúng |
| `agent.integrate` | (SoC LiteX) bước agent gắn IP: `{ext, call, pass_patterns, ip_rtl, ip_min_line_pct (mặc định 80), asic_quick (mặc định true), spec}`, file cố định ở `soc/integrate/ip/` và `soc/integrate/fw/` (mục Bước 3) |
| `agent.priority` | nhóm chỉ số judge FPGA/ASIC chấm: danh sách con của `[timing, area, power]`; trống: luật cũ |
| `agent.perf` | `{metric, max_ratio}`: chỉ số `sim.metrics` (nhỏ hơn tốt hơn) không được vượt `max_ratio` × mốc |
| `agent.fw_cycles_ratio` | (SoC) số chu kỳ tối đa firmware vòng Sim, tính theo bội số chu kỳ baseline (mặc định 1,5; 0 tắt) |
| `agent.soc_knobs` | (SoC) khoá `soc` agent được đổi qua `soc/knobs.json` và danh sách giá trị cho phép (phải chứa giá trị hiện tại; không gồm `framework`, `firmware`, `done`, `max_cycles`, `uart_baud`, `boot`, `spiflash_mhz`, `flash_offset`, `sdcard_mhz`, `sd_sector`, `ext`) |

## Quy ước nguồn khi project tự viết file (chế độ board, như demo ALU)

- `rtl/*.v`: RTL cố định.
- `sim/run_sim.sh` nhận `BUILD_ONLY=1` / `SKIP_BUILD=1`, build ra `build/obj/Vtb` (`--prefix Vtb`, `sim_main.cpp` của
  kit), ghi `build/coverage.dat`; testbench `sim/tb_<dut>.v` in `RESULT: PASS|FAIL k=v ...` (có `checked=`, `errors=`);
  `sim/fcov_<dut>.sv` in `FCOV: hit=<n> total=<m>` và `FCOV_MISS: ...`.
- `fpga/build.tcl` đọc `sources.f`, `clock.xdc`, source `synth_opts.tcl`; ghi `out/<top>.bit`, `out/post_route.dcp`,
  `reports/{util,timing,power,methodology,clock_util}.rpt`. `tb_<top>.v` in `RESULT: PASS <top>`; `tb_power.v` đặt top
  tên `dut`, nhận macro `TB_PERIOD_PS`, `TB_CYCLES`; `tb_gls.v` in `RESULT: PASS gls`. Clock tên `sys_clk`, cổng `clk`.
- `asic/config.mk` cho ORFS (đường dẫn tính theo `$(dir $(DESIGN_CONFIG))`), `asic/gls/tb_gls_<dut>.v` (testbench chạy
  trên netlist, không kiểm tra hộp trắng).

## Trạng thái

- Chạy thật trên cluster 26/11/2026: baseline NoCG `baseline-20261126-195910`, CG `baseline-20261126-200321`, `KẾT QUẢ: OK`, mọi số (coverage, LUT/FF, WNS, SAIF, diện tích, STA, GLS) trùng từng số với baseline 25/11; 5 task kiểm tra sau finish chạy song song 5,2 s (cộng lần lượt 12,3–12,5 s), `make drc`/`lvs`/`run` cùng `WORK_HOME` không xung đột. Agent `--rounds 1`: NoCG `agent-20261126-200829` nhận sim-r1 (51 → 55 bin), asic-r1 (die 7 534 → 5 460 µm², trùng lần trước), loại fpga-r1; CG `agent-20261126-201926` nhận sim-r1 (51 → 57, branch 8 → 10), fpga-r1 (sign-off, WNS 0 → 0,524, methodology 2 → 0), asic-r1 (cell 2 975 → 2 930, die 6 926 → 5 018 µm², công suất −6,4 %).
- Trước đó thử trong sandbox (Ray cục bộ, FPGA/ASIC giả): trang status lúc lỗi, agent hoàn lại sửa ngoài phạm vi.
- 26/11/2026: khối RTL "cắm là chạy" (file tự sinh, `.sv` + header, PASS/FAIL theo regex, lint `errors`, FPGA
  out-of-context, GLS dùng testbench Sim, `flow/new.py`). Thử trong sandbox với `projects/ascon-core`: Sim chạy thật
  (Verilator 5.020, PASS, line 25/35, toggle 3007/3438, branch 44/60), FPGA/ASIC giả; demo ALU vẫn ra đúng số Sim cũ.
  ASCON chạy thật trên cluster 26/11/2026 (`baseline-20261126-213109`, `KẾT QUẢ: OK`): Sim PASS, lint 12 cảnh báo, line 25/35, toggle 3007/3438, branch 44/60; FPGA out-of-context 100 MHz: LUT 1592, FF 473, WNS 1,292 / WHS 0,217 ns (Fmax ước lượng 114,8 MHz), methodology 0 critical (TIMING-18 mức Warning: chưa có độ trễ I/O), SAIF khớp 66 % net, P động 23,4 mW, GLS trên netlist PASS; ASIC sky130hd 10 ns: Yosys 0.68 đọc được SV, 48 859 µm² cell (util 44,7 %), 5 464 cell, 479 flop, setup/hold WS 2,626/0,474 ns (tt), 2,088/0,430 ns (OCV ±10 %), P 9,96 mW, DRC router/KLayout 0, antenna 0, LVS khớp, GLS PASS; route 605 s; kiểm tra sau finish song song 41,7 s (lần lượt 72,4 s). Lỗi lộ ra và cách sửa: GLS FPGA treo vì testbench bắt
  đầu trước khi GSR của netlist Xilinx nhả (100 ns): testbench giữ reset 100 ns (quy trình chuẩn, không sửa `glbl.v`).
  Agent `--rounds 1` chạy thật 26/11/2026 (`agent-20261126-215007`, `KẾT QUẢ: OK`): sim-r1 NHẬN (agent thêm kích thích vào tb: line 25 → 34/35, toggle 3007 → 3383, branch 44 → 57/60); fpga-r1 LOẠI (sửa `build.tcl`: WNS 1,292 → 0,71 ns, P động 23,4 → 30,5 mW); asic-r1 LOẠI (sửa `config.mk`: die −15 % nhưng cell 48 859 → 51 204 µm², P 9,96 → 9,80 mW; route 1 211 s). GLS ASIC của vòng ASIC dùng tb mới của sim-r1 và PASS.
- 01/12/2026: khai báo chuyển từ `project.py` sang `project.yaml` (`extends`, `fpga.hook`, kiểm khoá lạ/kiểu). Kiểm
  trong sandbox: `cfg` của 3 project đọc từ YAML trùng từng khoá với bản Python (chỉ thêm `fpga.hook`), tuỳ chọn synth
  của hàm móc ALU ở 10/30/70 % trùng (`EXP_SIG`); baseline 3 project chạy lại trên cluster 01/12/2026, người dùng báo chạy được (chưa đối chiếu từng số).
- 01/12/2026: bước gen (SoC LiteX, `projects/litex-soc`). Thử trong sandbox (Ray cục bộ, LiteX 2026.08, Verilator 5.020,
  GCC RISC-V 13.2), `KẾT QUẢ: OK`: gen 3,7 s (BIOS 23 292 byte, ROM 5 823 từ, RTL `litex_soc.v` + `VexRiscv.v`);
  sim_build 15 s (lint 387 cảnh báo, không lỗi); sim_run 47 s: BIOS CRC passed, tới `litex>` sau 30 906 370 chu kỳ,
  824 ký tự UART; line 850/965, branch 1027/1190. Phần lớn số chu kỳ là BIOS chờ nạp qua serial (`Timeout`). Lần đầu
  có toggle coverage: 500 000 chu kỳ mất 14 s (không toggle: 0,74 s), nên tắt toggle cho SoC. Kiểm lại cùng lúc: Sim
  của ASCON, NoCG, CG ra đúng số cũ; khai báo sai (thiếu gen, chipyard, khoá lạ) báo lỗi. Chưa chạy trên
  cluster.
- 03/12/2026, agent cho SoC thử trong sandbox với gen + Sim thật (LiteX, Verilator), FPGA/ASIC/Claude giả
  (`KẾT QUẢ: OK`): sim-r1 thêm phép kiểm half-word vào firmware, NHẬN (line 699 → 708), sửa tb ngoài phạm vi bị hoàn lại;
  sim-r2 bỏ phép kiểm timer, LOẠI vì vi phạm luật; fpga-r0/asic-r0 đo lại bản có firmware mới; fpga-r2 đổi knob
  `cpu_variant: lite`, gen ra `VexRiscv_Lite.v`, danh sách RTL cập nhật, Sim PASS rồi mới đo; asic-r1 knob sai giá trị,
  LOẠI. Chưa chạy trên cluster.
- 03/12/2026, macro SRAM ở ASIC (`flow/macro.py`, project `litex-soc-mini`), thử trong sandbox: tách SRAM + Sim PASS,
  RTL + wrapper + model macro PASS, file sinh đúng, baseline giả `KẾT QUẢ: OK`, DRC precheck + lọc trong macro trên GDS
  tổng hợp, LVS hộp đen (đúng thì khớp, chập net thì không). Chưa chạy trên cluster (synth/floorplan/route với macro,
  `write_cdl`, GLS netlist thật chưa thử được vì sandbox không có OpenROAD).
- Chưa có: nhiều clock, `flow.sweep` trên cluster. Bước `mem` tự sinh macro bằng OpenRAM.
