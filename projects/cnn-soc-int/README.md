# cnn-soc-int: lần 2 và lần 3 của kế hoạch CNN

Kế hoạch 4 lần: `projects/cnn-core/README.md`. Project này là SoC **chưa gắn lõi CNN**:

- `baseline` = **lần 2**: SoC trần, VexRiscv `minimal`, ROM 1 KiB, SRAM 8 KiB (ASIC: 4 macro), boot thẻ SD. Đây là mốc để
  tính chi phí gắn IP.
- `agent --agent antigravity --steps integrate` = **lần 3**: agent Gemini viết wrapper `soc/cnn_ext.py` và driver
  firmware để gắn lõi trong `soc/integrate/ip/`.

Cấu hình giống `cnn-soc`, chỉ khác ba điểm: không có `soc.ext`, không có mẫu pass của CNN (bước integrate tự thêm), mô tả
agent khác. SoC trần trùng `ascon-soc-int`.

## File cố định (`soc/integrate/`)

Trùng `projects/cnn-soc/soc/integrate/` (bảng nguồn và sha256 ở `projects/cnn-soc/README.md`): `ip/cnn_core.v`,
`fw/cnn_vectors.h`, `fw/cnn_check.c`. Sửa ở `cnn-soc` rồi chép sang đây.

## Agent làm gì ở bước integrate

- Agent được sửa `soc/cnn_ext.py` (có `extend(soc)`) và `soc/fw/*.c|h`, trừ `cnn_check.c` và `cnn_vectors.h`. Phải hiện
  thực `cnn_ip_load()`, `cnn_ip_run()` và gọi `cnn_check()` trong `main()`.
- Gate:
  - Sim ra đủ mẫu pass của kit và `cnn test: ok`.
  - Coverage dòng của `cnn_core.v` 100 % (lý do ngưỡng này và giới hạn của nó: `projects/cnn-soc/README.md`, mục "Gate
    của agent").
  - FPGA 100 MHz đạt sign-off, công suất SAIF đo bằng firmware của vòng, GLS PASS.
  - ASIC nhanh (tới place) như `ascon-soc-int` từ 18/12/2026.
- Vòng đầu qua gate được nhận và làm mốc của `cnn cycles`; các vòng sau chấm theo `priority: [area, power]`, `cnn cycles`
  không quá 2 × mốc. Vì mốc tốc độ lấy từ vòng đầu, gate tốc độ không chặn được một vòng đầu tính bằng phần mềm: xem
  `agent.log` và wrapper của vòng được nhận.

## Lệnh

```bash
cd ~/CHIA-workflow && git pull
```

Lần 2:

```bash
python flow/run.py projects/cnn-soc-int baseline
```

Lần 3 (cần khối `antigravity`, `flow/README.md` mục "Agent Gemini (Antigravity)"):

```bash
python flow/run.py projects/cnn-soc-int agent --agent antigravity --steps integrate --rounds 3
```

## Trạng thái

- 19/12/2026, sandbox: gen + Sim PASS 6/6 mẫu, 1 368 294 chu kỳ, firmware kit 1 488 byte (trùng `ascon-soc-int`). Chưa
  chạy trên cluster.
