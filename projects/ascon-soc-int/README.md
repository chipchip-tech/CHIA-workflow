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

- Chưa chạy trên cluster, chưa chạy với Claude thật.
