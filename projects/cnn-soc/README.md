# cnn-soc: SoC VexRiscv + lõi CNN gắn tay (lần 4 của kế hoạch CNN)

Kế hoạch 4 lần: `projects/cnn-core/README.md`. Project này là **lần 4**: SoC đã gắn lõi tích chập bằng tay, làm mốc cho
agent Gemini tối ưu cả SoC theo diện tích rồi công suất. Lần 2 và 3 ở `projects/cnn-soc-int`.

SoC giống `ascon-soc`: VexRiscv `minimal`, ROM 1 KiB (boot ROM thẻ SD), SRAM 8 KiB (ASIC: 4 macro 2 KiB), boot thẻ
microSD, UART 1 Mbaud, 100 MHz.

## Bản gắn tay

- `soc/cnn_ext.py`: wrapper CSR, lõi đặt `IMG_WIDTH = 32`, `OUT_CHANNELS = 2`. CPU thăm dò: mỗi lần ghi `pix` là một
  pixel vào lõi; một thanh ghi chốt kết quả ra (`out`: data, valid, ovf), `pop` xoá. Lõi ra kết quả 4 chu kỳ sau pixel
  làm đủ cửa sổ, nhanh hơn một lần ghi CSR nên một chỗ chốt là đủ; mất kết quả thì cờ `ovf` bật và driver báo lỗi.
- `soc/fw/main.c`: firmware mẫu của kit cộng driver `cnn_ip_load()` (11 lần ghi `w` mỗi kênh) và `cnn_ip_run()`.
- `soc/ip/cnn_core.v`: chép nguyên `projects/cnn-core/rtl/cnn_core.v` (bản có tầng pipeline, baseline OK 19/12/2026).

## File cố định (`soc/integrate/`)

| File | Nguồn | sha256 (19/12/2026) |
|---|---|---|
| `ip/cnn_core.v` | chép nguyên `projects/cnn-core/rtl/cnn_core.v` | `eedd5c1a…` |
| `fw/cnn_vectors.h` | `python3 projects/cnn-core/model/cnn_model.py --soc-h <file>` | `71e41ace…` |
| `fw/cnn_check.c` | harness: nạp 2 kênh, chạy 3 lần (ảnh A kênh 0, ảnh A kênh 1, ảnh B kênh 0), so checksum 900 kết quả mỗi lần, in `cnn test: ok` và `cnn cycles: N` (chu kỳ lần chạy đầu) | `5536d833…` |

Bản chép trong `soc/ip/`, `soc/fw/` phải trùng `soc/integrate/` (`flow/project.py` kiểm), và cả thư mục phải trùng
`projects/cnn-soc-int/soc/integrate/`. Sửa ở đây rồi chép sang.

Ảnh 32×32 sinh bằng xorshift32 (CPU không có MUL), pixel là byte thấp có dấu. Checksum: `h = rotl(h, 5) ^ b` qua từng
byte, rồi XOR số byte. Model và harness phải tính giống nhau; mỗi lần chạy có khoảng 450 kết quả 0 (ReLU), 14–41 kết quả
bão hoà 127, còn lại ở giữa.

## Gate của agent

- Luật chung: `flow/README.md`, mục Bước 3, phần "Gắn IP có sẵn vào SoC".
- `agent.integrate.ip_min_line_pct: 100`. Thử 19/12/2026: driver chỉ nạp trọng số mà không đưa pixel nào vẫn được 17/18
  dòng của `cnn_core.v` (các khối `always` của lõi chạy cả khi rảnh), nên ngưỡng 80 % như Ascon không chặn được gì. Ngưỡng
  100 % buộc lõi ra ít nhất một kết quả, vẫn chưa chặn được driver tự tính tích chập bằng phần mềm rồi chỉ đẩy vài
  pixel qua lõi. Ở lần 4, gate tốc độ chặn được cách này: tính bằng phần mềm trên VexRiscv `minimal` (không MUL) ước
  chừng vài trăm nghìn chu kỳ mỗi ảnh, vượt 2 × mốc.
- `agent.perf: {metric: cnn_cycles, max_ratio: 2.0}`, `agent.priority: [area, power]`.

## Lệnh

Agent là Gemini, cần khối `antigravity` (`flow/README.md`, mục "Agent Gemini (Antigravity)").

```bash
cd ~/CHIA-workflow && git pull
```

```bash
python flow/run.py projects/cnn-soc baseline
```

```bash
python flow/run.py projects/cnn-soc agent --agent antigravity --steps integrate,sim,fpga,asic --rounds 2
```

## Trạng thái

- 19/12/2026, sandbox (LiteX trong scratchpad, Verilator 5.020, GCC RISC-V): gen + Sim PASS, đủ 7 mẫu pass (cả hai lần
  boot vì reset giữa chừng), 2 723 770 chu kỳ (dưới `max_cycles` 4 triệu), firmware 2 840 byte, boot ROM 840 byte,
  `cnn cycles: 93800` (khoảng 92 chu kỳ mỗi pixel, phần lớn là driver thăm dò CSR). Coverage dòng `cnn_core.v` 18/18,
  branch 15/16. Thử ngược: lõi để `IMG_WIDTH = 128` hoặc reset lõi mỗi lần `pop` thì `cnn test: FAIL 0x00000200` (lần chạy
  đầu thiếu kết quả); driver chỉ gửi 8 bit thấp của scale thì `FAIL 0x00000300` (sai checksum). Chưa chạy FPGA, ASIC.
