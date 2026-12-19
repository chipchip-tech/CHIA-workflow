# Cluster theo khối: Verilator + Vivado + ASIC + LiteX + agent

Cluster CHIA một máy gồm các khối bật/tắt được. Dùng chung cho mọi project. Cài công cụ cho từng khối:
[install.md](install.md) bước 5–10. Từ 19/12/2026 repo bỏ Chipyard (người dùng chốt): khối `sim` chạy Verilator của
image `chia-litex`, không còn mount Chipyard, cache JVM hay cờ `--no-chipyard`. Bản cũ của tài liệu (dựng Chipyard,
flow `fpga/` của Chipyard ra bitstream Arty, chế độ `--no-chipyard`) nằm trong lịch sử git.
Mọi công cụ nằm trong `~/tools` trên host và được mount vào container, nên sửa tay bằng editor được:

```
~/tools/
├── OpenROAD-flow-scripts/    ORFS chép từ image chia-orfs (khối asic)
├── Xilinx/2025.1/            Vivado (khối vivado, mount chỉ đọc)
└── litex/                    LiteX: các repo của litex_setup.py + venv .venv (khối litex; khối vivado chỉ đọc)
```

| Khối | Resource | Image | Mặc định | Trạng thái |
|---|---|---|---|---|
| `sim` | `sim` (flow: lint, build sim, GLS ASIC) | `chia-litex` tự build, chỉ mount `WORK_DIR` | bật | ✅ chạy thật 08/12/2026 (lúc đó qua cờ `--no-chipyard`): `blocks_smoke.py` OK, baseline `demo-alu/NoCG` đủ Sim → FPGA → ASIC → GLS; 19/12/2026 với script đã bỏ Chipyard: `blocks_smoke.py` `KẾT QUẢ: OK` |
| `verilator` | `verilator_run` | `chia-verilator-run` | bật | ✅ |
| `claude` | `claude_creds` | `chia-claude-code` + mount `~/.claude` | bật (`--no-claude` để tắt) | ✅ |
| `antigravity` | `antigravity_creds` | `chia-antigravity` (tự build, `docker/antigravity-ray.Dockerfile`) + mount `~/.gemini` | tắt (`--antigravity` để bật) | Chưa chạy thật (19/12/2026; agent Gemini, `flow/README.md` mục "Agent Gemini") |
| `vivado` | `vivado` | `chia-chisel-build` + mount `~/tools/Xilinx` | tắt (`--fpga`) | ✅ `vivado v2025.1` trong worker; `litex_smoke.py --fpga` ra bitstream Arty (mục 5) |
| `asic` | `asic` | `chia-orfs` tự build + mount `~/tools/OpenROAD-flow-scripts` | tắt (`--asic`) | ✅ `blocks_smoke.py` thấy openroad/yosys, `flow_writable` (08/11/2026) |
| `litex` | `litex` | `chia-litex` tự build (`chia-chisel-build` + Verilator, GCC RISC-V) + mount `~/tools/litex` | tắt (`--litex`) | ✅ chạy thật 01/12/2026: `litex_smoke.py --fpga` ra `KẾT QUẢ: OK` (mục 5) |

Image `chia-chisel-build` của CHIA chỉ còn làm nền: khối `vivado` chạy trực tiếp trên nó, `chia-litex` dựng FROM nó
(Ray và Python khớp head). Verilator của khối `sim` là 5.020 (image `chia-litex`); số lint/coverage của các baseline
chạy bằng Verilator 5.022 của Chipyard (trước 08/12/2026) có thể lệch, nên chạy lại baseline trước khi so.

File liên quan:

- `configs/cluster-blocks.template.yaml`: template, không `chia up` thẳng.
- `docs/install.md`: cài từ đầu theo từng bước (kể cả cài lại).
- `scripts/chia-up-blocks.py`: sinh `cluster.gen.yaml` theo khối và `chia up`.
- `docker/orfs-ray.Dockerfile`, `scripts/setup-orfs.sh`: image khối asic, chép ORFS ra `~/tools` để sửa tay.
- `docker/litex-ray.Dockerfile`, `scripts/setup-litex.sh`, `examples/litex_smoke.py`: image (khối sim và litex), dựng
  `~/tools/litex` và smoke test của khối litex (mục 5).
- `docker/antigravity-ray.Dockerfile`: image khối antigravity.
- `examples/blocks_smoke.py`: kiểm tra các khối đang bật.

## 1. Bật cluster

```bash
conda activate chia_env && cd ~/CHIA-workflow
```

```bash
python scripts/chia-up-blocks.py
```

Thêm `--fpga`, `--asic`, `--litex`, `--antigravity`, `--no-claude` tuỳ nhu cầu; `--dry-run` để chỉ xem config.
`--verilator-slots N` cho N sim chạy song song trong container verilator (mặc định 1). `ASIC_MEM=20g` đổi giới hạn RAM
của container asic (mặc định `12g`; flow quá giới hạn thì container bị OOM-kill, không ảnh hưởng máy). ORFS khác chỗ
mặc định thì `ORFS_DIR`, Vivado thì `XILINX_DIR`, `VIVADO_VERSION`, LiteX thì `LITEX_DIR`.

**Thư mục làm việc chung `WORK_DIR`** (mặc định `~/chia_demo`, kiểm chứng 20/11/2026): script tạo thư mục nếu chưa có và
mount nó **cùng đường dẫn thật** (`/var/home/...`) vào mọi khối, ghi được. Lưu ý: tạo lại container (`--down` rồi bật
lại) mới có mount mới; `chia up` gặp container cũ đang chạy thì dùng lại nó. Loop ghi file lớn (VCD, bitstream, GDS, báo
cáo) và file agent sửa vào đây, vì `--working-dir` chỉ chép code vào mỗi container dưới dạng bản tạm. Đổi chỗ bằng
`WORK_DIR=/đường/dẫn`. Script kiểm trước: image `chia-litex` (khối sim) đã build, Vivado có `settings64.sh`, image
`chia-orfs` đã build, Claude đã đăng nhập.

Tắt cluster (từ `~/CHIA-workflow`):

```bash
python scripts/chia-up-blocks.py --down
```

Lệnh này đặt `THIS_MACHINE` như lúc bật rồi gọi `chia down cluster.gen.yaml -y`. Gọi thẳng `chia down` khi shell không có
`THIS_MACHINE` thì `head_ip` rỗng: CHIA in `Head:` trống, mọi `scoped ray stop` báo `is psutil available ...` và không
container nào bị gỡ (gặp 15/11/2026).

`cluster_name` là `default` như các config khác: mỗi lúc chỉ chạy một cluster.
Tên container thực tế có hậu tố `-0` (ví dụ `chia-sim-dingus-0`; trước 08/12/2026 khối sim tên `chipyard`, container `chia-chipyard-*`).

## 2. Kiểm tra

```bash
cd ~/CHIA-workflow/examples && chia job submit --working-dir . -- python blocks_smoke.py
```

Cần thấy `[sim]` có đường dẫn `verilator` và `Verilator 5.020`, khối bật thêm in phiên bản công cụ, rồi `KẾT QUẢ: OK`.

## 3. Khối vivado (FPGA)

Vivado cài trên host ở `~/tools/Xilinx/<phiên bản>/Vivado` (bố cục từ 2025.1), mount chỉ đọc đúng cùng đường dẫn thật
(`settings64.sh` ghi cứng đường dẫn lúc cài). Thư mục khác thì đặt `XILINX_DIR`. Phiên bản lấy từ `VIVADO_VERSION` (mặc
định `2025.1`). `flow/` chạy Vivado out-of-context theo part, lệnh `board` dùng vỏ board của kit; không cần board file
Digilent.

Chạy Vivado tay ngoài CHIA thì container phải có `--net=host`: thiếu nó Vivado sập ngay sau `Routing Is Done`
(`realloc(): invalid old size`, bước kiểm license lấy thông tin máy qua `libudev`; gặp 14/11/2026). Container của CHIA
luôn có `--net=host`.

## 4. Khối asic (OpenROAD-flow-scripts)

Image `chia-orfs` và `~/tools/OpenROAD-flow-scripts`: [install.md](install.md) bước 6. Khối asic mount thư mục này đè lên
`/OpenROAD-flow-scripts`, chạy bằng UID của host nên kết quả trong `flow/results` sửa/xoá được trên host. Giới hạn RAM
của container: `ASIC_MEM` (mục 1).

## 5. Khối litex (LiteX, tuỳ chọn)

[LiteX](https://github.com/enjoy-digital/litex) dựng SoC bằng Python (Migen): CPU (VexRiscv, PicoRV32, Rocket...),
bus, UART, DRAM, rồi xuất Verilog, BIOS và project Vivado cho board có trong `litex-boards` (có Arty A7). Đây là cách
duy nhất repo dùng để sinh SoC (từ 19/12/2026 repo bỏ Chipyard).

Bố cục giống ORFS: image chỉ chứa công cụ hệ thống, LiteX nằm trên host ở `~/tools/litex` và được mount vào.

Image `chia-litex` và `~/tools/litex`: [install.md](install.md) bước 7.

**Bật cluster và smoke test:**

```bash
python scripts/chia-up-blocks.py --litex --fpga
```

```bash
cd ~/CHIA-workflow/examples && chia job submit --working-dir . -- python litex_smoke.py --fpga
```

- Khối litex mount `~/tools/litex` cùng đường dẫn thật và đặt `LITEX_DIR`; task gọi `$LITEX_DIR/.venv/bin/python` (Ray
  worker vẫn chạy Python của image). Bật cùng `--fpga` thì khối vivado mount thêm `~/tools/litex` chỉ đọc: file tcl
  LiteX sinh ra trỏ thẳng tới Verilog CPU trong `~/tools/litex/pythondata-cpu-*`.
- Bỏ `--fpga` (ở cả hai lệnh) nếu chỉ kiểm mô phỏng.
- `litex_smoke.py`: probe (phiên bản, SHA), `litex_sim --cpu-type=vexriscv` (BIOS không tự thoát: task đọc log tới dấu
  nhắc `litex>` rồi dừng), `--fpga`: xuất project Arty A7-100T (`litex_boards.targets.digilent_arty --build
  --no-compile-gateware`: BIOS biên dịch vào ROM, chưa chạy Vivado; `--no-compile` thì ROM rỗng) ở khối litex, rồi khối
  vivado chạy `build_digilent_arty.sh` do LiteX sinh. Kết quả trong `~/chia_demo/litex-smoke/<thời điểm>/`. Xong khi in
  `KẾT QUẢ: OK`.

**Chạy thật trên máy người dùng (01/12/2026):** build image, `setup-litex.sh --verify`, `chia-up-blocks.py --fpga --asic
--litex` (6 khối lên), rồi `litex_smoke.py --fpga` qua job CHIA ra `KẾT QUẢ: OK`:

| Bước | Kết quả |
|---|---|
| probe | Python 3.10.19 (venv), GCC RISC-V 10.2.0, Verilator 5.020, meson 1.12.1, tag 2026.08 (litex `b6ae9e0`, litex-boards `e430792`, vexriscv `642ecfe`, migen `4c2ae8d`) |
| sim | VexRiscv, ROM 128 KiB, SRAM 8 KiB, BIOS CRC passed, tới `litex>` sau 8 s |
| xuất Arty A7-100T | rc 0, ROM 7 355 từ BIOS |
| bitstream (khối vivado, Vivado 2025.1) | rc 0, 1,9 phút, `.bit` 3 825 914 byte, WNS 0,605 ns, WHS 0,047 ns |

GCC 10.2 của apt (Ubuntu 22.04) build được BIOS. Chưa: nạp bitstream lên board thật.

Khối litex còn chạy bước gen của `flow/` cho project SoC (`soc.framework: litex`, ví dụ `projects/litex-soc/` ở nhánh `demo`; xem
`flow/README.md` mục SoC).

Trước đó, trong sandbox (Ubuntu 24.04, Python 3.13, Verilator
5.020, GCC 13.2; `docker` giả chạy lệnh tại chỗ; migen lấy từ mirror GitHub vì sandbox chặn `git.m-labs.hk`):
`setup-litex.sh --verify` chạy hết (3 phút, `VERIFY_OK`, BIOS boot tới `litex>`), `litex_smoke.py --fpga` với Vivado
giả ra `KẾT QUẢ: OK` (sim 19 s, ROM 7 067 từ BIOS, tcl trỏ vào `LITEX_DIR`). Trên máy người dùng image là Ubuntu 22.04
(GCC RISC-V 10.2 của apt): khác sandbox ở bản GCC.

## Lỗi đã gặp

Xem [troubleshooting.md](troubleshooting.md) mục bật/tắt cluster và từng khối.
