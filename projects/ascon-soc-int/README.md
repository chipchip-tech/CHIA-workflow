# ascon-soc-int: lần 2 và lần 3 của kế hoạch gắn lõi Ascon

Kế hoạch 4 lần và số liệu: `projects/ascon-soc/README.md`. Project này là SoC **chưa gắn Ascon**:

- `baseline` = **lần 2**: SoC trần, VexRiscv `minimal`, ROM 1 KiB, SRAM 8 KiB (ASIC: 4 macro), boot thẻ SD. Đây là mốc để
  tính chi phí gắn IP.
- `agent --steps integrate,asic` = **lần 3**: agent viết wrapper `soc/ascon_ext.py` và driver firmware để gắn lõi trong
  `soc/integrate/ip/`.

Cấu hình giống `ascon-soc`, chỉ khác ba điểm: không có `soc.ext`, không có mẫu pass của Ascon (bước integrate tự thêm),
mô tả agent khác.

## File cố định (`soc/integrate/`)

| File | Nguồn |
|---|---|
| `ip/ascon_core.sv`, `ip/ascon_pkg.svh` | chép nguyên `projects/ascon-core/rtl/` |
| `fw/ascon_vectors.h` | `projects/ascon-core/sim/gen_vectors.py` (11 vector KAT) |
| `fw/ascon_check.c` | harness: chạy vector qua `ascon_ip_decrypt()` (agent viết), in `ascon test: ok` và `ascon cycles: N` |

Các file này phải trùng với `projects/ascon-soc/soc/integrate/`. Sửa ở `ascon-soc` rồi chép sang đây.

## Agent làm gì ở bước integrate

Luật chung ở `flow/README.md` (mục Bước 3, phần "Gắn IP có sẵn vào SoC"). Riêng project này:

- Agent được sửa `soc/ascon_ext.py` (có `extend(soc)`) và `soc/fw/*.c|h`, trừ `ascon_check.c` và `ascon_vectors.h`.
- Gate gồm 4 tầng:
  - Sim phải ra đủ mẫu pass của kit và `ascon test: ok`.
  - Coverage dòng của `ascon_core.sv` phải đạt ít nhất 80 %. Bản ghép tay đạt 34/35; driver không đụng phần cứng chỉ
    đạt 7/35.
  - FPGA 100 MHz phải đạt sign-off. Công suất SAIF đo bằng chính firmware của vòng.
  - GLS trên netlist phải PASS.
- Vòng đầu qua gate được nhận. Các vòng sau chấm theo `priority: [area, power]` trên FPGA (LUT+FF và công suất động
  SAIF; WNS chỉ cần qua gate). `ascon cycles` không được vượt 2 × số của vòng đầu được nhận.
- Bước `asic` chạy sau đó: `asic-r0` đo bản đã gắn IP làm mốc, rồi các vòng tối ưu `config.mk` theo cùng ưu tiên.

## Lệnh

```bash
cd ~/CHIA-workflow && git pull
```

```bash
python scripts/chia-up-blocks.py --fpga --asic --litex
```

Lần 2:

```bash
python flow/run.py projects/ascon-soc-int baseline
```

Lần 3 (cần khối `claude`). Chỉ gắn IP và chấm bằng Sim + FPGA:

```bash
python flow/run.py projects/ascon-soc-int agent --steps integrate --rounds 3
```

Gắn IP rồi đo và tối ưu ASIC cho bản được chọn:

```bash
python flow/run.py projects/ascon-soc-int agent --steps integrate,asic --rounds 2
```

Thời gian ước lượng (chưa kiểm chứng): mỗi vòng integrate gồm gen, Sim khoảng 3 triệu chu kỳ, Vivado, SAIF và GLS,
khoảng 15–35 phút. Mỗi vòng ASIC khoảng 2 giờ (LVS 75 phút ở `ascon-soc`).

Sau lần 3, nếu muốn lấy bản của agent làm mốc cho lần 4 thay bản ghép tay: chép
`<run>/integrate-r<k>/soc/ascon_ext.py` và `soc/fw/` vào `projects/ascon-soc/`, rồi chạy baseline `ascon-soc`.

## Trạng thái

- 15/12/2026: tạo project. Thử trong sandbox (Ray cục bộ, gen + Sim thật bằng LiteX và Verilator, FPGA và Claude giả):
  - baseline `KẾT QUẢ: OK`;
  - agent `--steps integrate,fpga --rounds 4` cho kết quả đúng như mong đợi:

| Vòng | Agent giả làm gì | Kết quả |
|---|---|---|
| integrate-r1 | chép bản ghép tay | NHẬN (IP 34/35 dòng, 10 445 chu kỳ) |
| integrate-r2 | sửa vector, bỏ `ascon_check()`, tự in `ascon test: ok` | vector bị hoàn lại; LOẠI vì vi phạm luật |
| integrate-r3 | bỏ docstring của wrapper (FPGA giả cho LUT nhỏ hơn) | NHẬN theo area/power |
| integrate-r4 | driver trả 0 ngay | LOẠI ở `sim_run` (`ascon test: FAIL`, IP 7/35 dòng) |
| fpga-r0 | (đo lại bản có IP làm mốc) | mốc mới |

- 15/12/2026, cluster: baseline (lần 2) `baseline-20261215-175138` `KẾT QUẢ: OK`, 82,6 phút (LVS 55 phút):

| Chỉ số | SoC chưa gắn IP |
|---|---|
| LUT / FF | 1 522 / 1 377 |
| WNS / WHS (ns) | 1,342 / 0,028 |
| Công suất động SAIF (mW) | 23,128 |
| Cell / die (µm²) | 1 327 610 / 3 186 650 |
| Công suất ASIC (mW) | 46,845 |
| STA setup tt / tt_ocv10 (ns) | 1,502 / 0,96 |
| Firmware (byte) / chu kỳ Sim | 1 432 / 1 366 582 |
| Coverage dòng / nhánh | 801/906 · 657/804 |

- 15/12/2026, cluster: agent (lần 3) `agent-20261215-191655`, `--steps integrate`, Claude thật, đang chạy khi gửi ảnh:
  - integrate-r1 NHẬN: wrapper 2 CSR (`ascon_data`, `ascon_ctl`), đọc `ascon_data` làm `bdo_ready`; IP 34/35 dòng;
    2 936 LUT, 1 920 FF, WNS 1,143 ns, 26,135 mW SAIF, `ascon cycles` 10 880. Agent viết mù (khối `claude` chưa có
    LiteX/GCC/Verilator) mà qua gate ngay vòng đầu.
  - integrate-r2 LOẠI theo area/power: đổi sang slave Wishbone, LUT+FF 4 856 → 4 920, SAIF 26,135 → 26,312 mW.
  - Trang status lúc đó ghi integrate-r3 là REJECTED dù vòng còn chạy (lỗi hiển thị giữa hai task, đã sửa).
  - Job dừng sau khi Claude xong integrate-r3: `FileNotFoundError` ở `Scope.enforce`. Gen nạp `soc/ascon_ext.py` nên
    Python ghi `soc/__pycache__/*.pyc`, file này lọt vào snapshot của vòng; agent r3 xoá thư mục đó và `enforce` không
    ghi lại được file vào thư mục đã mất. Đã sửa: bỏ qua `__pycache__`, gen không ghi `.pyc`, `enforce` tạo lại thư mục
    cha. Cần chạy lại lần 3 từ đầu.
- 16/12/2026, cluster: chạy lại lần 3 `agent-20261216-203600`, `--steps integrate --rounds 3`, `KẾT QUẢ: OK`, 121 phút,
  cả 3 vòng được nhận (IP 34/35 dòng mọi vòng):

| Vòng | Agent đổi gì | LUT / FF | SAIF động (mW) | WNS (ns) | `ascon cycles` |
|---|---|---|---|---|---|
| integrate-r1 | slave Wishbone riêng ở 0x80000000, lệnh mã hoá trong địa chỉ, đọc "peek" lấy keystream rồi firmware tự XOR, không chốt plaintext | 3 066 / 1 846 | 26,897 | 0,833 | 7 080 |
| integrate-r2 | bỏ mặt nạ 32 bit trước `bdi`; peek bằng `lw rd, 0(rs)` để VexRiscv đưa x0 lên `dat_w` | 3 047 / 1 847 | 26,616 | 0,856 | 7 130 |
| integrate-r3 | chuyển lõi sang bus CSR (bank 31), vá `CSRBankArray.get_buses()` của LiteX; peek là lệnh đọc thường | 2 947 / 1 848 | 26,077 | 0,679 | 7 079 |

  So với bản ghép tay ở `ascon-soc` (baseline 15/12: 3 059 LUT, 1 988 FF, 10 231 chu kỳ), bản r3 ít hơn 112 LUT và 140
  FF, giải mã nhanh hơn khoảng 31 %. Hai điểm cần biết: r2 chỉ hơn r1 18 LUT+FF (0,4 %), cỡ dao động của Vivado; r3 dựa
  vào hàm nội bộ của LiteX 2026.08, đổi bản LiteX có thể hỏng. Agent lo `soc/power_fw` còn driver cũ: không đúng, flow
  chép firmware của vòng sang `power_fw` trước khi đo.
