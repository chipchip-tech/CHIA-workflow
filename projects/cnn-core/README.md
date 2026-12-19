# cnn-core: lõi tích chập 3×3 INT8 dạng streaming (lần 1 của kế hoạch CNN)

Lần 1 trong kế hoạch 4 lần gắn lõi CNN vào SoC LiteX VexRiscv, agent là Gemini qua Antigravity (người dùng chốt qua
phỏng vấn 19/12/2026):

| Lần | Project | Việc |
|---|---|---|
| 1 | `cnn-core` | Baseline lõi đứng riêng: Sim → FPGA → ASIC |
| 2 | `cnn-soc-int` | Baseline SoC VexRiscv chưa gắn lõi; lõi + harness firmware làm file cố định |
| 3 | `cnn-soc-int` | Agent Gemini bước `integrate`: tự viết wrapper CSR + driver để gắn lõi |
| 4 | `cnn-soc` | Agent tối ưu Sim/FPGA/ASIC trên SoC đã gắn (mốc: bản gắn tay) |

Ưu tiên khi chấm: diện tích rồi công suất, kèm gate tốc độ (số chu kỳ xử lý một ảnh không quá 2 × mốc). Trong SoC dùng
ảnh 32×32, 2 kênh ra (firmware sinh ảnh bằng xorshift32, so kết quả bằng checksum; `model/cnn_model.py --soc-h` sinh `cnn_vectors.h`). Người dùng chọn làm `cnn-core` trước,
chạy baseline trên cluster xong mới tạo hai project SoC.

## Nguồn

Repo [`Senthil7271/CNN_Accelarator`](https://github.com/Senthil7271/CNN_Accelarator) (commit `73556a2`, 02/03/2026)
**không có RTL**: cả 20 commit chỉ sửa `README.md` và `assets/banner.svg`. `rtl/cnn_core.v` viết lại theo README đó:
streaming 1 pixel/chu kỳ, line buffer, cửa sổ 3×3, 9 MAC INT8 song song, cộng dồn 32 bit, ReLU, lượng tử hoá
`(acc × scale) >> shift`, tham số `DATA_WIDTH`, `WEIGHT_WIDTH`, `ACC_WIDTH`, `IMG_WIDTH` (128), `KERNEL_SIZE` (3),
`OUT_CHANNELS` (8), giao diện `input_valid/input_data` → `output_valid/output_data`.

README bỏ trống mấy chỗ sau; người dùng duyệt cách làm 19/12/2026:

- Mỗi lượt quét ảnh ra **một kênh** (khớp con số "~163 µs mỗi kênh" của README và 9 MAC).
- Nạp trọng số qua cổng riêng `w_we/w_addr/w_data`: `w_addr = {kênh, k}`, k = 0..8 trọng số INT8 có dấu (hàng trước,
  trái sang phải), 9 = scale 16 bit không dấu, 10 = shift 5 bit. Xung `start` bắt đầu ảnh mới và chốt `ch_sel`.
- Tích chập "valid", không đệm viền: ảnh W × H ra (W − 2) × (H − 2) kết quả theo thứ tự quét hàng.
- Bias = 0; `out = min((relu(acc) × scale) >> shift, 127)`.

Thêm (không có trong README): reset `rst` đồng bộ mức cao (nối thẳng reset của LiteX); không backpressure, kết quả ra
ở cạnh clock thứ 4 sau pixel làm đủ cửa sổ; pipeline chạy liên tục nên kết quả cuối ra hết sau khi ngừng đưa pixel;
`start` giữa hàng bỏ dở ảnh đang chạy (cửa sổ đã đủ vẫn ra kết quả).

## File

| File | Nội dung |
|---|---|
| `rtl/cnn_core.v` | Lõi (Verilog-2001, một clock) |
| `model/cnn_model.py` | Mô hình chuẩn viết thẳng từ công thức (không theo cấu trúc line buffer của RTL) + bộ sinh vector |
| `sim/cnn_vectors.svh` | Vector sinh từ model (đừng sửa tay) |
| `sim/tb_cnn_core.sv` | Testbench tự kiểm: nạp trọng số, đưa 13 ảnh, so từng kết quả theo thứ tự ra |

Bộ test (13 ảnh rộng 128, 4 090 kết quả): ảnh đúng 3 hàng, ảnh 16 hàng, luồng vào có khoảng trống, `start` cùng chu kỳ
với pixel đầu ngay sau pixel cuối của ảnh trước, ảnh bỏ dở giữa hàng 3 rồi ảnh mới sát ngay sau, nạp lại trọng số kênh
0 và 3 giữa chừng, pixel/trọng số cực trị, scale 65 535 với shift 0 (bão hoà), shift 31 (về 0). Sinh lại vector:

```bash
python3 projects/cnn-core/model/cnn_model.py --svh projects/cnn-core/sim/cnn_vectors.svh
```

## Chạy

```bash
python flow/run.py projects/cnn-core baseline
```

## Trạng thái

- 19/12/2026, sandbox (Verilator 5.020): Sim PASS, cả 13 ảnh, 4 090 kết quả khớp model (0: 2 063, 127: 306, ở giữa:
  1 721). Lint `-Wall`: 0 lỗi, 3 cảnh báo (2 `WIDTHEXPAND`, 1 `UNUSEDPARAM` cho `KERNEL_SIZE`). Thử ngược bằng cách cài
  lỗi vào RTL: lật kernel trái/phải, lật trên/dưới, bỏ ReLU, bão hoà ở 255, valid sớm 1 cột, `start` không xoá bộ đếm
  cột, không xoá bộ đếm hàng, ghi trọng số sai kênh, bỏ qua shift: cả 9 đều FAIL. Một lỗi cài vào không đổi kết quả nên
  không bắt được, đúng như mong đợi (`start` không chốt kênh cùng chu kỳ: cửa sổ chỉ đủ từ hàng 3, lúc đó kênh đã chốt).
  Lúc viết bộ test, model ban đầu coi ảnh bỏ dở là không có kết quả; RTL streaming vẫn ra kết quả cho các cửa sổ đã đủ,
  model đã sửa theo hành vi này. Yosys 0.33 (generic): khoảng 16 500 ô, 3 041 flip-flop (line buffer 2 × 128 × 8 bit,
  trọng số 8 kênh).
- 19/12/2026, cluster `baseline-20261219-182608`: DỪNG ở fpga. Sim PASS, coverage line 16/16, branch 15/16, toggle
  564/666. FPGA out-of-context 100 MHz: 1 027 LUT, 235 FF, 4 DSP48E1, 1 RAMB18, 63 macro LUTRAM (line buffer, trọng
  số); WNS -1,556 ns (Fmax ước lượng 86,5 MHz, timing không đạt, flow chỉ ghi lại). Dừng vì SAIF chỉ khớp 35 % net:
  tên escaped của các net tổ hợp (`prod[0][11]_i_17_n_0`) không ghép được. Thử tay trên Vivado với SAIF đã đổi tên:
  2 076/2 171 net khớp, động 21,7 mW. Kit `power_saif*.tcl` đã sửa (`flow/CLAUDE.md`).
- 19/12/2026, cluster `baseline-20261219-184204` (kit SAIF mới): DỪNG ở `asic_sta_tt_ocv10`. FPGA qua mọi gate trừ
  timing: SAIF khớp 96 %, động 21,735 mW, GLS PASS. ASIC sky130hd 10 ns: cell 186 659 µm², die 418 978 µm²
  (util 45,1 %), 11 385 cell, 3 062 flop, 32 mW, DRC/LVS sạch, GLS PASS, route 517 s; STA tt setup +0,268 ns nhưng
  tt + OCV ±10 % -0,712 ns. Yosys: đường dài nhất đi từ thanh ghi `scale` qua nhân 32×16, dịch, bão hoà trong một chu kỳ.
  Người dùng chọn thêm 1 tầng pipeline (giữ 10 ns vì các SoC VexRiscv chạy 100 MHz): chốt tích `qprod` rồi mới dịch và
  bão hoà, kết quả ra ở cạnh thứ 4 thay vì thứ 3. Sandbox: Sim PASS 4 090 kết quả, lint 0 lỗi; Yosys generic độ sâu
  logic 104 → 94 (phép nhân vẫn là đường dài nhất).
- 19/12/2026, cluster `baseline-20261219-190128` (bản có tầng pipeline): **KẾT QUẢ: OK**, 12,5 phút. Sim PASS, coverage
  line 18/18, branch 15/16, toggle 570/672. FPGA 100 MHz: 1 025 LUT, 258 FF, WNS 0,285 / WHS 0,166 ns (Fmax ước lượng
  102,9 MHz), methodology 0 critical, SAIF khớp 96 %, động 23,193 mW (tổng 107,163), GLS PASS. ASIC sky130hd 10 ns:
  cell 188 043 µm², die 424 387 µm² (util 44,75 %), 11 468 cell, 3 110 flop, 557 buffer clock, 32,5 mW; STA tt setup
  1,435 / hold 0,327 ns, tt + OCV ±10 % setup 0,443 / hold 0,261 ns; DRC/antenna 0, LVS khớp, GLS PASS; route 449 s.
  Đây là mốc của lần 1.
