# ascon-soc: gắn lõi Ascon vào SoC LiteX, ưu tiên diện tích và công suất

Đề xuất 15/12/2026: SoC VexRiscv `minimal`, ROM 1 KiB, SRAM 8 KiB, boot thẻ SD, gắn lõi `projects/ascon-core` (chỉ giải
mã và kiểm tag), tối ưu theo diện tích và công suất. Làm theo 4 lần chạy:

| Lần | Nội dung | Trạng thái |
|---|---|---|
| 1 | Baseline IP `ascon-core` | Chạy thật 15/12/2026 với 11 vector KAT (`baseline-20261215-133023`, OK) |
| 2 | Baseline SoC chưa gắn Ascon | `projects/ascon-soc-int` (baseline); sandbox gen + Sim PASS; chưa chạy cluster |
| 3 | Agent ghép Ascon vào SoC (wrapper, firmware) | `projects/ascon-soc-int`, `agent --steps integrate[,asic]` (mục C). Bản ghép tay ở project này là mẫu, baseline chạy thật 15/12/2026 OK (`baseline-20261215-134158`) |
| 4 | Agent tối ưu, judge ưu tiên diện tích và công suất | Project này, `agent --steps integrate,sim,fpga,asic` (mục C). Cần chạy lại baseline (firmware đổi sang harness 15/12/2026) |

## Cấu hình

| Thành phần | Giá trị |
|---|---|
| CPU | VexRiscv `minimal` (RV32I, không cache, không MUL/DIV) |
| ROM | 1 KiB, chỉ chứa boot ROM thẻ SD (`flow/kit/soc/boot/boot_sd.S`, 840 byte) |
| SRAM | 8 KiB ở `0x10000000`; ASIC: 4 macro `sky130_sram_2kbyte_1rw1r_32x512_8` |
| Ngoại vi, boot | UART 1 Mbaud, timer0, ctrl, SPIMaster thẻ SD; ảnh firmware từ sector 64 |
| Ascon | `soc/ip/ascon_core.sv` + `ascon_pkg.svh` chép nguyên từ `projects/ascon-core/rtl`, gắn qua CSR (`soc/ascon_ext.py`, khoá `soc.ext`) |
| Firmware | `soc/fw/`: 4 phép kiểm của kit + driver `ascon_ip_decrypt()` (`main.c`) + harness cố định `ascon_check.c` (11 vector KAT trong `ascon_vectors.h`, đo chu kỳ) |

Đo thật (baseline 15/12/2026, mục Kết quả): 4 macro 1 138 150 µm², chiếm 82,6 % diện tích cell và cố định theo spec;
logic 240 200 µm². Phần giảm được nằm ở die, logic SoC, wrapper và lõi Ascon.

## Wrapper CSR (`soc/ascon_ext.py`)

Ưu tiên diện tích và công suất: CPU thăm dò trạng thái, không ngắt, không FIFO, không DMA, mỗi hướng một thanh ghi; đầu
vào lõi lấy thẳng từ `CSRStorage` nên đứng yên khi rảnh. CSR (tiền tố `ascon_` trong `generated/csr.h`):

| CSR | Hướng | Nội dung |
|---|---|---|
| `ctrl` | ghi | `valid[3:0]` byte hợp lệ, `type[7:4]` (nonce 1, AD 2, MSG 3, tag 4), `eot[8]`, `eoi[9]` |
| `key` | ghi | một word key; `key_valid` lên tới khi lõi nhận |
| `start` | ghi | xung `start` một chu kỳ. Có key đang chờ thì lõi nạp key mới, không thì dùng lại key cũ |
| `bdi` | ghi | một word dữ liệu vào; `bdi_valid = ctrl.valid` tới khi lõi nhận |
| `bdo` | đọc | word plaintext đã chốt, hợp lệ khi `bdo_full` |
| `pop` | ghi | giải phóng chỗ chốt `bdo` |
| `status` | đọc | `key_busy[0]`, `bdi_busy[1]`, `bdo_full[2]`, `auth_valid[3]`, `auth[4]` |

Những điểm khớp với lõi (đọc FSM của `ascon_core.sv`):
- `rst` của lõi tích cực mức thấp: nối `~ResetSignal("sys")`.
- Lõi ở IDLE chọn nạp key theo `key_valid` đúng lúc `start`: firmware ghi key word 0 trước, rồi `start`, rồi word 1..3.
- Ở ABS_MSG lõi chỉ nhận ciphertext khi `bdo_ready`, và đưa plaintext ra cùng chu kỳ: wrapper chốt `bdo` khi
  `bdo_valid & ~full`, `bdo_ready = ~full`.
- `bdi_valid`, `eot`, `eoi` chỉ khác 0 khi có word chờ (lõi ở IDLE đọc `bdi_eoi` lúc `start`).
- Đoạn rỗng không gửi: `eoi` đặt ở word cuối của đoạn có dữ liệu cuối cùng (nonce khi AD và message đều rỗng).
- `auth_valid` của lõi giữ tới lần `start` sau, nên đọc thẳng, không cần chốt.

## Lệnh

```bash
cd ~/CHIA-workflow && git pull
```

```bash
python scripts/chia-up-blocks.py --fpga --asic --litex
```

Lần 1 (chạy lại baseline IP với 11 vector):

```bash
python flow/run.py projects/ascon-core baseline
```

SoC có Ascon (bản ghép tay). Phải chạy lại sau ngày 15/12/2026 vì firmware đã đổi sang harness:

```bash
python flow/run.py projects/ascon-soc baseline
```

Lần 4: agent tối ưu theo diện tích và công suất. Bước integrate sửa wrapper và driver; sim, fpga, asic như cũ nhưng
chấm theo `agent.priority`:

```bash
python flow/run.py projects/ascon-soc agent --steps integrate,sim,fpga,asic --rounds 2
```

Lần 2 và lần 3: `projects/ascon-soc-int/README.md`.

Kết quả: `~/chia_demo/<project>/<run_id>/`. Chạy thử nhanh: thêm `--stages gen,sim`. SoC ước khoảng 1–1,5 giờ (chưa
kiểm chứng: soc-mini 2 macro 55 phút, picorv32-soc 8 macro có LVS 2 giờ).

## Kết quả baseline (chạy thật 15/12/2026)

Lần 1, `ascon-core` (`baseline-20261215-133023`, `KẾT QUẢ: OK`, 6,9 phút): testbench 11 vector PASS (22 dòng `[PASS]`).
Coverage line 25 → 34/35, toggle 3007 → 3027/3438, branch 44 → 53/60 so với testbench cũ (1 vector). FPGA và ASIC trùng
từng số lần 26/11 (LUT 1592, FF 473, WNS 1,292 ns, 48 859 µm², 5 464 cell, 9,96 mW, setup OCV 2,088 ns), riêng P động
SAIF 23,4 → 30,541 mW vì tải mô phỏng dài hơn (11 phép giải mã thay vì 1).

SoC có Ascon ghép tay (`baseline-20261215-134158`, `KẾT QUẢ: OK`, 126,4 phút), so với `litex-soc-mini`
(`baseline-20261210-094859`). Chênh lệch gồm cả Ascon lẫn SRAM 4 → 8 KiB:

| | litex-soc-mini (4 KiB) | ascon-soc (8 KiB + Ascon) | Ghi chú |
|---|---|---|---|
| Firmware / boot ROM (byte) | 1 488 / 848 | 4 160 / 840 | firmware thêm driver + 11 vector |
| Sim (chu kỳ) | 1 368 294 | 2 836 810 | `ascon cycles` 10 231 (một phép giải mã kat1074 gồm driver) |
| Coverage line / branch | 801/906 · 657/804 | 879/986 · 747/898 | |
| LUT / FF | 1 527 / 1 377 | 3 059 / 1 988 | lõi riêng 1 592 / 473 |
| WNS / WHS FPGA (ns) | 0,652 / 0,094 | 0,798 / 0,038 | Fmax ước 108,7 MHz |
| P động SAIF FPGA (mW) | 21,222 | 26,203 | |
| Diện tích cell (µm²) | 738 971 (2 macro 569 077) | 1 378 350 (4 macro 1 138 150) | |
| Logic chuẩn (µm²) | 169 894 | 240 200 | +70 306; lõi riêng 48 859, phần còn lại khoảng 21 000 là wrapper, CSR, ghép 4 bank, buffer |
| Số cell | 12 181 | 18 326 | +6 145; lõi riêng 5 464 |
| Die (µm²) | 1 759 540 | 3 308 360 | util 42,23 → 41,83 % |
| Công suất ASIC (mW) | 37,269 | 51,882 | +14,6; lõi riêng 9,96 |
| Setup tt / OCV (ns) | 1,380 / 0,806 | 1,484 / 0,867 | hold OCV 0,101 → 0,143 |
| DRC, antenna, LVS, GLS | sạch | sạch; DRC trong macro 0; LVS khớp (macro hộp đen); GLS 5 kiểu giá trị đầu PASS | |

Thời gian: route 868 s, DRC 406 s, LVS 4 491 s (75 phút, 59 % thời gian chạy), GLS ASIC 268 s, FPGA 90 s (SAIF + GLS
1 998 s chạy song song với ASIC). LVS là nút cổ chai: vòng ASIC của agent (lần 4) sẽ mất khoảng 2 giờ mỗi vòng.

## Chuẩn bị

### A. Vector từ lần 1 (xong 15/12/2026)

`projects/ascon-core/sim/gen_vectors.py` sinh `sim/ascon_vectors.svh` (testbench IP) và `soc/fw/ascon_vectors.h`
(firmware) từ cùng bộ 11 vector: 8 vector KAT chính thức Ascon-AEAD128, vector cũ của testbench, 2 ca tag sai. Mô hình
tham chiếu trong script độc lập với lõi, khớp đủ 1089 vector KAT. Chi tiết: `projects/ascon-core/README.md` mục
"Vector KAT".

sha256 (để biết agent không sửa):

| File | sha256 |
|---|---|
| `soc/integrate/fw/ascon_vectors.h` | `103317bb75bef7a6aed5f28e4cd26c5bdd2c54b4bd2b8427ad24f8e46e8027f1` (từ 15/12/2026, có `ASCON_VECTORS_DATA`) |
| `soc/integrate/fw/ascon_check.c` | `4c7aa9561ebcaa950383632f1f707accacf2a6374d3fc5a4c74a7bc5f0dccf91` (harness) |
| `soc/ip/ascon_core.sv` | `d71351542e15aea92021c38832849aa812d03a70be582ebaeff1da89df5f58ab` (trùng `ascon-core/rtl`) |
| `soc/ip/ascon_pkg.svh` | `c4606678f39172e053629b0a4edacd2aee6522aefcc984e22577814ad370a813` (trùng `ascon-core/rtl`) |

### B. Ghép tay Ascon vào SoC (xong 15/12/2026, mẫu cho lần 3)

- Flow: khoá `soc.ext` (`flow/project.py`, `flow/kit/soc/litex_gen.py`, `flow/README.md` mục SoC). Header `.svh` thêm
  bằng `add_source` được chép sang `rtl/`; khi có header, `include_dirs` của lần chạy là `rtl`.
- `soc/ascon_ext.py` (wrapper, mục trên), `soc/fw/main.c` (driver). Từ 15/12/2026 phép kiểm nằm ở harness cố định
  `soc/integrate/fw/ascon_check.c`, chép sang `soc/fw/` (trước đó là `ascon_test`, `ascon_cycles` trong `main.c`).
- `project.yaml`: `soc.ext`, mẫu pass `ascon test: ok`, `sim.metrics` `ascon_cycles`, `agent.integrate`, `agent.priority`,
  `agent.perf`.

### C. Phần flow cho lần 3 và lần 4 (xong 15/12/2026, thử trong sandbox)

Chi tiết: `flow/README.md`, mục Bước 3, phần "Gắn IP có sẵn vào SoC".

- Bước agent `integrate` (`agent.integrate`):
  - agent sửa wrapper `soc/ascon_ext.py` và driver trong `soc/fw/`;
  - file cố định trong `soc/integrate/` (RTL IP, vector, harness) được kiểm sha256;
  - `main()` phải gọi `ascon_check()`; firmware không được tự in dòng của harness;
  - coverage dòng của `ascon_core.sv` phải đạt ít nhất 80 %;
  - mỗi vòng chạy gen → Sim → FPGA, công suất SAIF đo bằng firmware của vòng.
- `agent.priority: [area, power]`: FPGA chấm LUT+FF và công suất động SAIF, ASIC chấm diện tích cell, die và công suất.
  WNS và slack chỉ cần qua gate.
- `agent.perf: {metric: ascon_cycles, max_ratio: 2.0}`: mọi vòng có Sim phải giữ `ascon cycles` ≤ 2 × mốc.
- Lần 3 chấm bằng Sim + FPGA. ASIC chỉ chạy cho bản được chọn (`--steps integrate,asic`).
- Chưa làm: cài GCC RISC-V và Verilator vào khối `claude` để agent tự thử trước khi nộp. Hiện agent viết "mù" rồi để
  CHIA đo.

## Trạng thái

- 15/12/2026: tạo project (lần 2). Sandbox (GCC RISC-V 13.2, Verilator 5.020): gen + Sim PASS 6/6, 1 368 294 chu kỳ,
  firmware kit 1 488 byte, boot ROM 848 byte, SRAM tách 4 macro (2048 word). Chưa chạy trên cluster.
- 15/12/2026: ghép tay Ascon (mục B). Sandbox: gen + Sim PASS, đủ 7 mẫu pass (cả hai lần boot vì reset giữa chừng),
  2 841 957 chu kỳ (dưới `max_cycles` 4 triệu; GLS xsim khoảng 810 s, dưới `gls_timeout_s` 1800), firmware 4 272 byte
  (SRAM 8 KiB), boot ROM 840 byte, `ascon cycles: 10439` cho một phép giải mã chuẩn (kat1074: AD 17 byte, CT 32 byte;
  phần lớn là driver thăm dò CSR trên VexRiscv minimal). Thử ngược: sửa một byte plaintext mong đợi thì firmware in
  `ascon test: FAIL 0x00000204` (vector 4 sai plaintext), Sim FAIL theo mẫu `test: FAIL`. RTL đọc vào FPGA/ASIC:
  `litex_soc.v`, `VexRiscv_Min.v`, `chia_rst_sync.v`, `ascon_core.sv`, SRAM; không trùng tên module. Chưa kiểm FPGA,
  ASIC (sandbox không có Vivado/ORFS; Yosys 0.33 không đọc được cổng mảng packed của lõi, Yosys 0.68 của ORFS đọc được).
- 15/12/2026: baseline trên cluster cả `ascon-core` (11 vector) và `ascon-soc` (ghép tay): `KẾT QUẢ: OK`, số ở mục Kết quả
  baseline. Trên cluster firmware 4 160 byte, `ascon cycles` 10 231 (sandbox 4 272 byte, 10 439: GCC khác bản).
- 15/12/2026, sau baseline trên: phép kiểm chuyển sang harness cố định `ascon_check.c`; `ascon_vectors.h` chỉ chứa dữ
  liệu khi có `ASCON_VECTORS_DATA` (bảng sha256 mục A đã cập nhật; bản chép trong `soc/fw/`, `soc/ip/` phải trùng `soc/integrate/`, `flow/project.py` kiểm). Sandbox: gen + Sim
  PASS, 2 862 549 chu kỳ, firmware 4 552 byte, `ascon cycles` 10 445. Thử lần 4 trong sandbox (baseline gen + Sim thật,
  agent và FPGA giả, `--steps integrate,sim,fpga`): chạy hết, không vòng nào bị báo lỗi nhầm. Phải chạy lại baseline trên
  cluster: agent từ chối baseline có bản khác của file cố định (cây baseline 15/12 chưa có `ascon_check.c`).
- 17/12/2026, cluster: chạy lại baseline sau khi đổi harness (`baseline-20261217-154745`, `KẾT QUẢ: OK`, 126,4 phút).
  Phần cứng trùng từng số bản 15/12 (3 059 LUT, 1 988 FF, WNS 0,798 ns; 1 378 350 µm² cell, die 3 308 360 µm², 51,882 mW,
  OCV setup 0,867 ns); SAIF 26,178 mW (tải firmware mới); firmware 4 440 byte, 2 857 450 chu kỳ, `ascon cycles` 10 242;
  LVS 4 467 s.
- 17/12/2026, cluster: lần 4, agent `--steps integrate,sim,fpga,asic --rounds 2` (`agent-20261217-181127`,
  `KẾT QUẢ: OK`, 313 phút). Nhận `integrate-r1`, `sim-r1`, `fpga-r1`, `asic-r1`:

| Vòng | Agent đổi gì | Kết quả |
|---|---|---|
| integrate-r1 | Wrapper: key và bdi dùng chung 1 thanh ghi 32 bit, bỏ chốt `bdo` (đọc thẳng từ lõi, `pop` tạo `bdo_ready` 1 chu kỳ), `type` 3 bit. Giữ nguyên tên CSR | NHẬN: LUT 3 059 → 2 941, FF 1 988 → 1 919, WNS 0,798 → 1,109 ns, SAIF 26,178 → 25,834 mW, `ascon cycles` 10 200 |
| integrate-r2 | Không đổi: chỉ còn bớt được 1 FF | Dừng bước integrate |
| sim-r1 | Firmware thêm kiểm `alu`, `exc` (7 loại ngoại lệ), `irq` (ngắt timer thật), `periph` (ctrl, UART, SPI loopback) | NHẬN: line 879 → 904, branch 747 → 836; 3,59 triệu chu kỳ |
| sim-r2 | Thêm kiểm `csr` (ngắt phần mềm MSIP, CSR PMP/HPM) | LOẠI: chính kiểm mới in `csr test: FAIL 0x800000bb` |
| fpga-r0 | Đo lại bản có wrapper mới làm mốc | mốc |
| fpga-r1 | `build.tcl`: synth `AreaOptimized_high`, `opt_design -directive ExploreArea`, `power_opt_design` chỉ cho BRAM | NHẬN: LUT 2 784, FF 1 951, SAIF 23,921 mW (-8,6 % so baseline), WNS 0,362 ns |
| fpga-r2 | `ExploreSequentialArea` + `opt_design -remap` | LOẠI: LUT+FF tăng 1 %, công suất chỉ giảm 0,4 % |
| asic-r0 | Đo lại bản có wrapper mới làm mốc | cell 1 412 190 µm², die 3 359 800 µm², 54,06 mW, setup khoảng 0,88 ns (OCV 0,20) |
| asic-r1 | `CORE_UTILIZATION` 40 → 50 | NHẬN: die 2 688 520 µm² (-18,7 % so baseline), cell 1 400 100, 53,18 mW, setup 0,83 ns, OCV 0,152 ns; LVS 2 611 s |
| asic-r2 | `CORE_UTILIZATION` 50 → 58 | LOẠI ở floorplan (`MPL-0003`: 4 macro kèm halo không còn chỗ), mất 39 s |

  Nhận xét:
  - Wrapper của integrate-r1 nhỏ hơn trên FPGA nhưng lớn hơn trên ASIC: asic-r0 so với baseline cell +2,5 %, công suất
    +4,2 %, setup slack giảm khoảng 0,6 ns (đọc `bdo` thẳng từ lõi kéo dài đường đọc CSR, ORFS phải chèn buffer). Bước
    integrate chỉ chấm trên FPGA nên không thấy. Kết quả ASIC cuối so với baseline: die -18,7 % (chỉ nhờ
    `CORE_UTILIZATION`), cell +1,6 %, công suất +2,5 %. Giả thuyết về đường đọc `bdo` chưa kiểm bằng báo cáo timing.
  - Agent tưởng `soc/power_fw` cố định nên giữ nguyên tên CSR và không dám đổi giao diện (r2 dừng vì lý do này). Thực ra
    flow chép firmware của vòng vào `power_fw` trước khi đo; prompt integrate đã ghi rõ từ 17/12/2026.
- 18/12/2026, cluster: thử ASIC nhanh trong bước integrate. Lần đầu `integrate-r0` hỏng vì regex đọc `u^2` (OpenROAD in
  `um^2`), đã sửa. Chạy lại `agent-20261218-143559` (`--steps integrate --rounds 1`, 44 phút, `KẾT QUẢ: OK`):
  `integrate-r0` đo baseline sau place 1 359 410 µm², 37,6 mW, setup 0,565 ns (77 s); `integrate-r1` NHẬN: wrapper 4 CSR
  (data chung cho key/bdi, ctrl ghi-only có bit start, đọc `bdo` làm `bdo_ready`), LUT 3 059 → 2 946, FF 1 988 → 1 915,
  SAIF 26,178 → 26,018 mW, ASIC sau place 1 359 258 µm², 37,4 mW, setup 0,395 ns, `ascon cycles` 10 242 → 9 864.
  Wrapper này giống integrate-r1 của lần 4 (bản đó làm ASIC sau finish tăng 2,5 % cell): sau place chưa thấy tăng, nên
  cần một lần chạy tới finish để biết số sau place có báo trước được không.
- 18/12/2026, cluster: `agent-20261218-152309` (`--steps integrate,asic --rounds 1`, 90 phút, `KẾT QUẢ: OK`).
  `integrate-r1` LOẠI nhờ ASIC nhanh: wrapper 2 CSR (`bdo_ready` nối 1, plaintext ghi đè vào thanh ghi data) cho FPGA
  LUT+FF -1,1 % nhưng ASIC sau place diện tích +2,1 % (1 359 410 → 1 388 040 µm²), công suất +1,9 % (37,6 → 38,3 mW).
  Bước integrate không có bản mới nên không có `asic-r0`; `asic-r1` chạy trên bản baseline: `CORE_UTILIZATION` 40 → 55,
  NHẬN theo luật đổi chác (die 3 308 360 → 2 407 000 µm², -27,2 %; cell -0,8 %; công suất 51,88 → 53,36 mW, +2,9 %;
  buffer clock 754 → 853; setup OCV 0,867 → 1,133 ns; LVS 1 800 s). Câu hỏi số sau place có báo trước số sau finish
  không vẫn chưa trả lời được (chưa có bản wrapper nào vừa qua integrate vừa chạy tới finish trong cùng lần).
- 18/12/2026, cluster: **lần 4 chạy lại, bản cuối** (`agent-20261218-171446`, `--steps integrate,sim,fpga,asic
  --rounds 2`, `KẾT QUẢ: OK`, 234,8 phút, 40 task CHIA, tối đa 5 task song song). Có ASIC nhanh trong bước integrate.
  Nhận `sim-r2`, `fpga-r1`, `fpga-r2`, `asic-r1`:

| Vòng | Agent đổi gì | Kết quả |
|---|---|---|
| integrate-r0 | Đo baseline sau place làm mốc | 1 359 410 µm², 37,6 mW, setup 0,565 ns (79 s) |
| integrate-r1 | Wrapper 4 CSR: key/bdi chung 1 thanh ghi, bỏ chốt `bdo`, đọc `bdo` làm `bdo_ready`, `start` là bit của ctrl | LOẠI: LUT+FF -3,7 % (5 047 → 4 859) nhưng ASIC sau place công suất +4,0 % (37,6 → 39,1 mW), SAIF +0,4 % |
| integrate-r2 | Như r1, thêm CSR `ack` ghi sau khi đọc `bdo`, `status` ở địa chỉ 0, `start` thành CSR riêng | LOẠI: LUT+FF -2,6 %, ASIC sau place diện tích +0,5 %, công suất +3,2 %, SAIF +1,0 % |
| sim-r1 | Firmware thêm kiểm `alu`, `csr`, `except`, `irq`, `periph` | LOẠI: `irq test: FAIL 0x00000001` (ngắt phần mềm), hết 4 triệu chu kỳ |
| sim-r2 | Giữ phần r1 đã qua, bỏ ngắt phần mềm, gộp báo cáo | NHẬN: line 879 → 907, branch 747 → 846 |
| fpga-r1 | `build.tcl`: synth `AreaOptimized_medium`, `opt_design ExploreArea`, `power_opt_design` chỉ BRAM, place/route `Explore` | NHẬN: LUT+FF 5 047 → 4 877, SAIF 26,178 → 23,806 mW |
| fpga-r2 | `AreaOptimized_high`, `ExploreSequentialArea`, `phys_opt` chỉ khi WNS âm | NHẬN: LUT 2 830, FF 2 021, SAIF 23,657 mW (-9,6 %), vector-less 79 → 69 mW, WNS 0,533 ns |
| asic-r1 | `CORE_UTILIZATION` 40 → 50 | NHẬN: die 3 308 360 → 2 647 370 µm² (-20,0 %), cell 1 378 350 → 1 367 870 (-0,8 %), công suất 51,882 → 52,208 mW (+0,6 %, trong ngưỡng 1 %), setup OCV 0,867 → 1,052 ns, DRC 0, LVS match (2 212 s), GLS 7/7 |
| asic-r2 | `CORE_UTILIZATION` 50 → 58 | LOẠI ở floorplan (`MPL-0003`, như lần 17/12), mất 38 s |

  Nhận xét:
  - So với lần 4 ngày 17/12: lần đó wrapper chỉ chấm trên FPGA nên được nhận, rồi ASIC cuối cell +1,6 %, công suất
    +2,5 %. Lần này ASIC nhanh loại cả hai wrapper ngay trong bước integrate (mỗi lần đo khoảng 80 s), nên ASIC cuối
    giữ wrapper tay: cell -0,8 %, công suất +0,6 %, die -20,0 %.
  - Bước integrate không nhận vòng nào, nên số FPGA và ASIC cuối đều tính trên wrapper tay của baseline.
  - asic-r2 lặp lại đúng lỗi `CORE_UTILIZATION` 58 của lần 17/12: agent không nhớ giữa các lần chạy.
  - Không có lỗi runtime của `flow/`; `flow/` vẫn đóng băng.
