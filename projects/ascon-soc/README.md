# ascon-soc: gắn lõi Ascon vào SoC LiteX, ưu tiên diện tích và công suất

Đề xuất 15/12/2026: SoC VexRiscv `minimal`, ROM 1 KiB, SRAM 8 KiB, boot thẻ SD, gắn lõi `projects/ascon-core` (chỉ giải
mã và kiểm tag), tối ưu theo diện tích và công suất. Làm theo 4 lần chạy:

| Lần | Nội dung | Trạng thái |
|---|---|---|
| 1 | Baseline IP `ascon-core` | Chạy thật 26/11/2026 (1 vector). 15/12/2026: testbench 11 vector KAT, sandbox PASS, cần chạy lại baseline |
| 2 | Baseline SoC chưa gắn Ascon | `project.yaml` ở commit 1de3e30 (lịch sử git); sandbox gen + Sim PASS; chưa chạy cluster |
| 3 | Agent ghép Ascon vào SoC (wrapper, firmware) | Bản ghép tay làm mẫu: `project.yaml` hiện tại, sandbox gen + Sim PASS. Chế độ agent chưa có (mục C) |
| 4 | Agent tối ưu, judge ưu tiên diện tích và công suất | Flow chưa hỗ trợ judge theo ưu tiên (mục C) |

## Cấu hình

| Thành phần | Giá trị |
|---|---|
| CPU | VexRiscv `minimal` (RV32I, không cache, không MUL/DIV) |
| ROM | 1 KiB, chỉ chứa boot ROM thẻ SD (`flow/kit/soc/boot/boot_sd.S`, 840 byte) |
| SRAM | 8 KiB ở `0x10000000`; ASIC: 4 macro `sky130_sram_2kbyte_1rw1r_32x512_8` |
| Ngoại vi, boot | UART 1 Mbaud, timer0, ctrl, SPIMaster thẻ SD; ảnh firmware từ sector 64 |
| Ascon | `soc/ip/ascon_core.sv` + `ascon_pkg.svh` chép nguyên từ `projects/ascon-core/rtl`, gắn qua CSR (`soc/ascon_ext.py`, khoá `soc.ext`) |
| Firmware | `soc/fw/`: 4 phép kiểm của kit + `ascon_test` (11 vector KAT, `soc/fw/ascon_vectors.h`) + đo chu kỳ |

Ước lượng tỉ lệ (từ số của `litex-soc-mini` và `ascon-core`, chưa đo trên SoC này): 4 macro khoảng 1,14 mm² cell, logic
SoC khoảng 0,17 mm², Ascon 0,049 mm² và 9,96 mW. Macro chiếm khoảng 84 % diện tích cell và cố định theo spec, nên phần
giảm được nằm ở die, wrapper và lõi Ascon.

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

SoC có Ascon (bản ghép tay):

```bash
python flow/run.py projects/ascon-soc baseline
```

Kết quả: `~/chia_demo/<project>/<run_id>/`. Chạy thử nhanh: thêm `--stages gen,sim`. SoC ước khoảng 1–1,5 giờ (chưa
kiểm chứng: soc-mini 2 macro 55 phút, picorv32-soc 8 macro có LVS 2 giờ). Muốn có số của SoC chưa gắn Ascon (lần 2) để
so chi phí ghép: lấy `project.yaml` của commit 1de3e30 vào một project riêng, chạy baseline.

## Chuẩn bị

### A. Vector từ lần 1 (xong 15/12/2026)

`projects/ascon-core/sim/gen_vectors.py` sinh `sim/ascon_vectors.svh` (testbench IP) và `soc/fw/ascon_vectors.h`
(firmware) từ cùng bộ 11 vector: 8 vector KAT chính thức Ascon-AEAD128, vector cũ của testbench, 2 ca tag sai. Mô hình
tham chiếu trong script độc lập với lõi, khớp đủ 1089 vector KAT. Chi tiết: `projects/ascon-core/README.md` mục
"Vector KAT".

sha256 (để biết agent không sửa):

| File | sha256 |
|---|---|
| `soc/fw/ascon_vectors.h` | `47e871777b1a8f75ddc30feb2bc0354e5337f29e8f6e949005ed500f2f8d69a9` |
| `soc/ip/ascon_core.sv` | `d71351542e15aea92021c38832849aa812d03a70be582ebaeff1da89df5f58ab` (trùng `ascon-core/rtl`) |
| `soc/ip/ascon_pkg.svh` | `c4606678f39172e053629b0a4edacd2aee6522aefcc984e22577814ad370a813` (trùng `ascon-core/rtl`) |

### B. Ghép tay Ascon vào SoC (xong 15/12/2026, mẫu cho lần 3)

- Flow: khoá `soc.ext` (`flow/project.py`, `flow/kit/soc/litex_gen.py`, `flow/README.md` mục SoC). Header `.svh` thêm
  bằng `add_source` được chép sang `rtl/`; khi có header, `include_dirs` của lần chạy là `rtl`.
- `soc/ascon_ext.py` (wrapper, mục trên), `soc/fw/main.c` (`ascon_test`, `ascon_cycles`).
- `project.yaml`: `soc.ext`, mẫu pass `ascon test: ok`, `sim.metrics` `ascon_cycles`, `agent.fw_keep` thêm `ascon_test`.

### C. Phần flow cho lần 3 và lần 4 (chưa làm)

- Chế độ agent ghép IP: agent chỉ được sửa wrapper và firmware; file trong `soc/ip/` và `ascon_vectors.h` kiểm sha256,
  khác thì loại vòng.
- Judge theo ưu tiên của project (ví dụ `agent.priority: [area, power]`): diện tích cell, die, công suất ASIC; LUT+FF và
  P động SAIF trên FPGA. WNS chỉ cần qua gate 100 MHz. `ascon_cycles` được chậm tối đa một hệ số chọn trước (ví dụ 2×).
- Lần 3 chấm bằng Sim + FPGA, ASIC chỉ chạy cho bản chọn (mỗi vòng ASIC có thể 1–2,5 giờ).
- Khối `claude` của cluster cần GCC RISC-V và Verilator để agent tự thử trước khi nộp.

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
