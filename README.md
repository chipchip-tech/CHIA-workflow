# CHIA-workflow

Flow có agent AI, tự động hoá quá trình thiết kế vi mạch số trên [CHIA](https://github.com/ucb-bar/chia) (framework
co-design phần cứng/phần mềm của UC Berkeley, chạy trên Ray và Docker). Mỗi project khai báo một file `project.yaml`;
flow chạy mô phỏng RTL (Verilator), FPGA (Vivado) và ASIC (OpenROAD-flow-scripts, sky130hd) trên cluster, chấm gate
từng bước, và để agent Claude sửa thiết kế rồi đo lại PPA. Hỗ trợ khối RTL thường và SoC LiteX (tới bitstream nạp
board Arty A7-100T). Kèm tài liệu, config và script dựng cluster CHIA với Chipyard, LiteX, Vivado, OpenROAD.

Đã chạy thật trên Bazzite (Fedora Atomic, Docker). Distro Linux khác có Docker nhiều khả năng dùng được, nhưng chưa
thử; tài liệu cài đặt viết cho Bazzite.

Bối cảnh cho session Claude Code mới: [CLAUDE.md](CLAUDE.md).

## Nhánh

- `main`: bản ổn định, hạn chế đụng.
- `setup`: tài liệu, config, script dùng chung, thư viện `flow/` và ví dụ `projects/demo-alu/`.
- `demo`: nơi phát triển `flow/`, chứa thêm các project ví dụ khác: `ascon-core` (khối RTL), `litex-soc`,
  `litex-soc-mini` (SoC LiteX boot SPI flash, macro SRAM, board Arty). `flow/` và `demo-alu` đồng bộ từ đây sang `setup`.
- `project/<tên>`: mỗi project một nhánh, tách từ `setup`, code nằm trong `projects/<tên>/`. Các nhánh hiện có
  (`ascon-secureboot`, `rocket-fmax`, `minsoc-fmax`, `soc-fmax`, `soc-fmax-sky130`) viết cho Chipyard 1.10.0 hoặc
  trước khi có `flow/`; chưa chuyển sang bản hiện tại. Mỗi project theo khung pha trong
  [docs/workflow-phases.md](docs/workflow-phases.md).

Chi tiết xem mục "Quy ước nhánh" trong [CLAUDE.md](CLAUDE.md).

## Bắt đầu nhanh

Cài máy theo [docs/setup-bazzite.md](docs/setup-bazzite.md) (mục 1–4), rồi dùng **cluster theo khối**
([docs/cluster-blocks.md](docs/cluster-blocks.md)): đây là cách chạy chính cho mọi project. Chạy trên Chipyard gốc
**1.15.0**, dựng theo [docs/reinstall.md](docs/reinstall.md); cả 5 khối đã chạy thật (14/11/2026), kể cả flow FPGA ra
bitstream Arty A7-100T qua job CHIA. `configs/cluster-local.yaml` (Chipyard có sẵn trong image) giữ lại cho Hello World.

Chạy flow với ví dụ ALU: bật cluster bằng `python scripts/chia-up-blocks.py --fpga --asic`, rồi làm theo mục "Chạy"
của [projects/demo-alu/README.md](projects/demo-alu/README.md) (baseline khoảng 3–4 phút, agent 2 vòng 15–20 phút).

Khối RTL mới chỉ cần RTL, testbench tự kiểm và `project.yaml`; `flow/new.py` tạo khung:

```bash
python flow/new.py projects/<tên> --top <module> --rtl <file.v ...> --tb <tb.v> --pass "<regex PASS>"
```

Hướng dẫn đủ ở đầu [flow/README.md](flow/README.md).

## Flow

- [flow/README.md](flow/README.md): thư viện điều phối Sim → FPGA → ASIC: khai báo `project.yaml`, lệnh `baseline`,
  `agent`, `sweep`, `board`, gate, luật nhận/loại của agent, trang status, SoC LiteX, macro SRAM, board.
- [projects/demo-alu/](projects/demo-alu/README.md): ví dụ ALU 8 bit, hai bản NoCG và CG (clock gating), kèm
  [REPORT.md](projects/demo-alu/REPORT.md) số liệu đã chạy.
- [docs/demo-task.md](docs/demo-task.md): đề bài và phạm vi demo ban đầu.

## Tài liệu

- [docs/setup-bazzite.md](docs/setup-bazzite.md): cài đặt trên Bazzite (Docker qua bazzite-dx, SSH, conda/`chia_env`, image CHIA, Hello World, agent AI, Chipyard native trong distrobox).
- [docs/usage-local.md](docs/usage-local.md): dùng CHIA trên một máy: bật/tắt cluster, chạy job, viết loop (`@ChiaFunction`, resources), LLM và `ChiaTool`, các node có sẵn, cache/bypass, profiling, loop mẫu.
- [docs/usage-remote.md](docs/usage-remote.md): dùng thêm worker trên máy remote: chuẩn bị máy, firewall, SSH, `cluster-lan.yaml`, ghim và rải task qua nhiều máy, Tailscale/`tailnet:`.
- [docs/workflow-phases.md](docs/workflow-phases.md): khung chung cho mọi project: Simulate (bắt buộc) rồi rẽ sang FPGA và/hoặc ASIC; mục tiêu, tiêu chí vào/ra, quy tắc chung của từng pha.
- [docs/cluster-blocks.md](docs/cluster-blocks.md): cluster theo khối bật/tắt được: Chipyard gốc (tag 1.15.0) mount từ host, Verilator, Claude Code, Vivado (FPGA), OpenROAD-flow-scripts (ASIC); dựng Chipyard, bật cluster, lỗi đã gặp.
- [docs/reinstall.md](docs/reinstall.md): cài lại toàn bộ CHIA từ đầu với Chipyard gốc 1.15.0, từng bước (xoá, `chia_env`, Chipyard đủ 11 bước, ORFS, cluster).
- [docs/chipyard-minimal-soc.md](docs/chipyard-minimal-soc.md): SoC nền tối giản `MinimalSoCConfig` (1 Rocket, L2 128 KiB) cho mọi project: cài vào Chipyard, build, kiểm tra, kế thừa. Spec: [docs/minimal-soc-config-spec.md](docs/minimal-soc-config-spec.md).
- [docs/prompt-template.md](docs/prompt-template.md): template prompt để mở session Claude Code mới cho một project, kèm bước phỏng vấn để dựng prompt.

## Config

- [configs/cluster-local.yaml](configs/cluster-local.yaml): cluster một máy (head + chipyard + verilator + opencode). Đã chạy thật hết 4 bước Hello World trên Bazzite.
- [configs/cluster-blocks.template.yaml](configs/cluster-blocks.template.yaml): template cluster theo khối (chipyard, verilator, claude bật; vivado, asic tắt). **Cách chạy chính.** Không `chia up` thẳng, dùng `scripts/chia-up-blocks.py`.
- [configs/cluster-lan.yaml](configs/cluster-lan.yaml): head + một máy remote (chipyard và verilator trên cả hai máy).

## Script

- [scripts/check-bazzite-env.sh](scripts/check-bazzite-env.sh): chạy trên head, kiểm tra máy đã sẵn sàng chạy `chia up` chưa (chỉ đọc).
- [scripts/prepare-remote-worker.sh](scripts/prepare-remote-worker.sh): chạy trên máy remote để cài sshd, Docker, rsync và mở firewall cho head (hỏi trước mỗi bước).
- [scripts/check-remote-worker.sh](scripts/check-remote-worker.sh): chạy trên head, kiểm tra máy remote qua SSH (chỉ đọc).
- [scripts/setup-chipyard.sh](scripts/setup-chipyard.sh): clone Chipyard gốc (ghim tag, mặc định 1.15.0) vào `~/tools/chipyard` và chạy đủ 11 bước `build-setup.sh` trong container `chia-chisel-build`; hỏng thì in bước và lệnh chạy lại; `--verify` build và chạy thử RocketConfig; `--privileged` cho bước 9 (FireMarshal mount loop).
- [scripts/setup-orfs.sh](scripts/setup-orfs.sh): chép OpenROAD-flow-scripts từ image `chia-orfs` ra `~/tools` để sửa tay; `--verify` chạy flow mẫu nangate45/gcd.
- [scripts/chia-up-blocks.py](scripts/chia-up-blocks.py): sinh `cluster.gen.yaml` từ template theo khối (`--fpga`, `--asic`, `--litex`, `--no-claude`) và `chia up`.
- [scripts/setup-litex.sh](scripts/setup-litex.sh): cài LiteX (tag ghim) vào `~/tools/litex` cho khối litex.
- [scripts/setup-sky130-corners.sh](scripts/setup-sky130-corners.sh): tải thư viện corner ss/ff của sky130 (chưa chạy thử).
- [scripts/board_uart.py](scripts/board_uart.py): nghe UART của SoC trên board thật và chấm theo `project.yaml`.
- [scripts/install-chipyard-config.sh](scripts/install-chipyard-config.sh): copy `chipyard/*.scala` (Config dùng chung, ví dụ `MinimalSoCConfig`) vào Chipyard, in `diff` và `sha256sum`, kiểm tra mixin theo package và tên lớp.

## Chipyard

- [chipyard/MinimalSoCConfig.scala](chipyard/MinimalSoCConfig.scala): SoC nền tối giản cho mọi project.

## Docker

- [docker/orfs-ray.Dockerfile](docker/orfs-ray.Dockerfile): image `chia-orfs` cho khối asic (OpenROAD-flow-scripts + Ray).
- [docker/litex-ray.Dockerfile](docker/litex-ray.Dockerfile): image `chia-litex` cho khối litex (Verilator + GCC RISC-V).

## Ví dụ

- [examples/rtl_agent_loop.py](examples/rtl_agent_loop.py): loop agent sửa RTL → build → mô phỏng song song → đưa lỗi vào prompt vòng sau.
- [examples/blocks_smoke.py](examples/blocks_smoke.py): kiểm tra các khối đang bật của cluster theo khối (môi trường Chipyard, build Verilator, `vivado -version`, `openroad -version`).
- [examples/litex_smoke.py](examples/litex_smoke.py): kiểm khối litex (sim SoC tới `litex>`, `--fpga` ra bitstream Arty).
- [examples/fpga_smoke.py](examples/fpga_smoke.py): build bitstream Arty A7-100T (`RocketArty100TConfig`) bằng flow `fpga/` của Chipyard trên khối vivado, in WNS/WHS.

## Test

- [tests/test_setup_chipyard.sh](tests/test_setup_chipyard.sh), [tests/test_install_chipyard_config.sh](tests/test_install_chipyard_config.sh): test hai script trên với Chipyard, `git`, `docker` giả, chạy được không cần máy thật: `bash tests/<file>`.
