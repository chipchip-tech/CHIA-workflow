# CHIA-workflow

Flow có agent AI, tự động hoá quá trình thiết kế vi mạch số trên [CHIA](https://github.com/ucb-bar/chia) (framework
co-design phần cứng/phần mềm của UC Berkeley, chạy trên Ray và Docker). Mỗi project khai báo một file `project.yaml`.
Flow chạy mô phỏng RTL (Verilator), FPGA (Vivado) và ASIC (OpenROAD-flow-scripts, sky130hd) trên cluster, chấm gate
từng bước, rồi để agent Claude sửa thiết kế và đo lại PPA. Hỗ trợ khối RTL thường và SoC LiteX, tới bitstream nạp board
Arty A7-100T.

Đã chạy thật trên Bazzite (Fedora Atomic, Docker). Distro Linux khác có Docker nhiều khả năng dùng được nhưng chưa thử.

## Làm theo thứ tự

| Bước | Đọc | Kết quả |
|---|---|---|
| 1. Cài đặt | [docs/install.md](docs/install.md) | Docker, SSH, `chia_env`, Chipyard, ORFS, LiteX, Vivado, Claude Code; cluster đủ khối, smoke test `KẾT QUẢ: OK` |
| 2. Cluster | [docs/cluster-blocks.md](docs/cluster-blocks.md) | Hiểu từng khối, bật/tắt (`scripts/chia-up-blocks.py`), biến môi trường, thư mục `WORK_DIR` |
| 3. Chạy ví dụ | [projects/demo-alu/README.md](projects/demo-alu/README.md) | Baseline (3–4 phút) và agent 2 vòng (15–20 phút) cho ALU 8 bit, trang status |
| 4. Project của bạn | [flow/README.md](flow/README.md) | Khung pha, đưa khối RTL mới vào flow, khai báo `project.yaml`, lệnh `baseline`/`agent`/`sweep`/`board` |
| Gặp lỗi | [docs/troubleshooting.md](docs/troubleshooting.md) | Lỗi đã gặp theo giai đoạn: cài máy, dựng Chipyard, cluster, job/agent |

Khối RTL mới chỉ cần RTL, testbench tự kiểm và `project.yaml`; `flow/new.py` tạo khung:

```bash
python flow/new.py projects/<tên> --top <module> --rtl <file.v ...> --tb <tb.v> --pass "<regex PASS>"
```

## Tài liệu thêm

- [docs/chia-api.md](docs/chia-api.md): viết loop CHIA của riêng mình: `@ChiaFunction`, resources, LLM và `ChiaTool`,
  node có sẵn, cache/bypass, profiling.
- [docs/head-bazzite.md](docs/head-bazzite.md): cấu hình riêng máy head của người quản lý (Bazzite, `~/tools` trên ổ
  USB, không Chipyard). Không cần khi cài máy mới.
- [docs/multi-machine.md](docs/multi-machine.md): thêm máy worker (firewall, SSH, `cluster-lan.yaml`, Tailscale).
  Chưa kiểm chứng.
- [projects/demo-alu/REPORT.md](projects/demo-alu/REPORT.md): kết quả demo ALU; [NOTES.md](projects/demo-alu/NOTES.md):
  phạm vi và nhật ký chạy.
- [CLAUDE.md](CLAUDE.md): ngữ cảnh cho session Claude Code (máy, quy ước, ghi chú CHIA).

## Thư mục

| Thư mục | Nội dung |
|---|---|
| `flow/` | Thư viện điều phối Sim → FPGA → ASIC, agent, trang status; `flow/kit/` là file cố định flow chép vào thư mục chạy |
| `projects/demo-alu/` | Ví dụ: ALU 8 bit, bản NoCG và CG (clock gating) |
| `scripts/` | Dựng công cụ (`setup-chipyard.sh`, `setup-orfs.sh`, `setup-litex.sh`, `setup-sky130-corners.sh`), bật cluster (`chia-up-blocks.py`), kiểm máy (`check-bazzite-env.sh`), nghe UART board (`board_uart.py`), chuẩn bị máy remote |
| `configs/` | `cluster-blocks.template.yaml` (cách chạy chính, qua `chia-up-blocks.py`), `cluster-local.yaml` (Hello World), `cluster-lan.yaml` (nhiều máy) |
| `docker/` | Image tự build: `chia-orfs` (khối asic), `chia-litex` (khối litex) |
| `examples/` | Smoke test: `blocks_smoke.py` (mọi khối), `litex_smoke.py` (khối litex, `--fpga` ra bitstream) |
| `tests/` | `test_setup_chipyard.sh`: test script dựng Chipyard với `git`/`docker` giả: `bash tests/test_setup_chipyard.sh` |

## Nhánh

- `main`: bản ổn định, chỉ nhận merge từ `setup` qua PR.
- `setup`: tài liệu, config, script, `flow/` và ví dụ `projects/demo-alu/`.
- `demo`: nơi phát triển `flow/`, có thêm các project ví dụ: `ascon-core` (khối RTL), `litex-soc`, `litex-soc-mini` (SoC
  LiteX boot SPI flash, macro SRAM, board Arty). `flow/` và `demo-alu` đồng bộ từ đây sang `setup`.
- `project/<tên>`: project cũ (`ascon-secureboot`, `rocket-fmax`, `minsoc-fmax`, `soc-fmax`, `soc-fmax-sky130`), viết cho
  Chipyard 1.10.0 hoặc trước khi có `flow/`; chưa chuyển sang bản hiện tại.

Quy ước chi tiết: mục "Quy ước nhánh" trong [CLAUDE.md](CLAUDE.md).
