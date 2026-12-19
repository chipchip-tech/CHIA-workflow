# picorv32-soc: SoC LiteX với PicoRV32, SRAM 16 KiB, boot từ thẻ SD

Thử flow với một SoC LiteX khác `litex-soc-mini` mà không sửa code flow, chỉ viết `project.yaml` (13–14/12/2026, người
dùng yêu cầu): đổi CPU, kích thước ROM và SRAM, giữ boot thẻ SD và firmware mẫu của kit.

## Cấu hình

| Thành phần | Giá trị |
|---|---|
| CPU | PicoRV32 `standard` (RV32IM; không có CSR machine-mode chuẩn, ngắt theo kiểu riêng của PicoRV32) |
| ROM | 8 KiB ở `0x0`, chỉ chứa boot ROM thẻ SD (`flow/kit/soc/boot/boot_sd.S`, 848 byte) |
| SRAM | 16 KiB ở `0x01000000` (bản đồ bộ nhớ LiteX cho PicoRV32 khác VexRiscv); ASIC: 8 macro `sky130_sram_2kbyte_1rw1r_32x512_8` |
| CSR | `0x82000000` |
| Ngoại vi, boot, firmware | như `litex-soc-mini`: UART 1 Mbaud, timer0, ctrl, SPIMaster thẻ SD; ảnh từ sector 64; firmware kit (4 phép kiểm) |

Giới hạn ROM: ORFS từ chối bộ nhớ lớn hơn `SYNTH_MEMORY_MAX_BITS` (project đặt 65 536 bit = 8 KiB). ROM lớn hơn phải
nâng giá trị này. ROM chỉ chứa boot ROM nên phần còn lại là số 0, Yosys tối ưu bỏ: tổng hợp thử cả SoC (sandbox
13/12/2026) ROM 2 KiB 16 171 cell, ROM 8 KiB 16 181 cell.

## Chuẩn bị

Gói `pythondata-cpu-picorv32` không có trong LiteX cấu hình `standard`: cài thêm theo `docs/install.md` mục 7 (máy head đã
cài 13/12/2026, SHA `f41d93dc42195872548b359d1fbb4594d25d7211`), rồi bật lại cluster.

## Lệnh

```bash
python scripts/chia-up-blocks.py --fpga --asic --litex
```

```bash
python flow/run.py projects/picorv32-soc baseline
```

Kết quả: `~/chia_demo/picorv32-soc/<run_id>/`. Chạy thử nhanh: `--stages gen,sim`.

## Trạng thái

- 13/12/2026, sandbox (GCC RISC-V 13.2): gen + Sim PASS, 1 591 909 chu kỳ, firmware 1 944 byte.
- 14/12/2026 17:01, **baseline chạy thật** (`baseline-20261214-170132`, **`KẾT QUẢ: OK`**, 157,9 phút):

| Bước | Số |
|---|---|
| Gen | firmware 1 888 byte (GCC 10.2), ảnh trên thẻ 1 896 byte, boot ROM 848 byte |
| Sim | PASS 6/6, 1 586 273 chu kỳ; line 425/515, branch 448/626; lint 274 cảnh báo, 0 lỗi |
| FPGA (ooc, 100 MHz) | LUT 2 300, FF 1 730, WNS 2,062 / WHS 0,094 ns (Fmax ước 126 MHz), P động SAIF 28,068 mW (tổng 112,296), GLS PASS; impl 81 s, SAIF + GLS 1 033 s |
| ASIC (sky130hd) | cell 2 530 550 µm², die 6 116 840 µm² (util 41,52 %), 16 309 cell, 3 205 flop, 861 buffer clock; setup / hold tt 0,874 / 0,355 ns, tt + OCV 0,181 / 0,132 ns; P 74,542 mW; DRC precheck 0, antenna 0, LVS khớp (8 macro hộp đen), GLS PASS |
| Thời gian ASIC | route 995 s, DRC 588 s, **LVS 7 215 s (2 giờ, 76 % thời gian cả lần chạy)**, GLS 135 s |

Ghi chú:
- 8 macro SRAM đặt và route được với `CORE_UTILIZATION` 40 mặc định (lần đầu flow chạy thật với hơn 2 macro).
- LVS là nút cổ chai: KLayout 1 luồng trích cả die 6 mm², phần lớn là filler quanh 8 macro. Agent ASIC tăng
  `CORE_UTILIZATION` sẽ làm LVS ngắn lại; mỗi vòng ASIC hiện khoảng 2,5 giờ.
- Slack setup tt + OCV còn 0,181 ns, mỏng hơn `litex-soc-mini` (0,806).
- Coverage không so được với `litex-soc-mini` (RTL CPU khác).

## Việc tiếp theo

- Agent `--rounds 2`: dự kiến vài giờ (ASIC 2 vòng khoảng 5 giờ). Firmware agent phải tránh CSR chuẩn (`mstatus`,
  `mcause`): prompt (`agent.description`) đã ghi.
