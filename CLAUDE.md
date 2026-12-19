# CLAUDE.md

Bối cảnh cho các session Claude Code làm việc trong repo này. Cập nhật file này khi trạng thái thay đổi (thứ gì đã chạy
được, việc gì xong). Lịch sử chi tiết nằm trong tài liệu tương ứng và trong lịch sử git; file này chỉ giữ thứ session
cần biết ngay.

## Mục đích

Flow có agent AI, tự động hoá thiết kế vi mạch số (Sim → FPGA → ASIC) trên [CHIA](https://github.com/ucb-bar/chia),
framework co-design phần cứng/phần mềm của UC Berkeley, chạy trên Ray và Docker. Tài liệu chính thức của CHIA ở
<https://docs.chialoops.ai/en/latest/>; sandbox của Claude Code thường không resolve được domain này, nên đọc thẳng
`docs/*.rst` trong repo `ucb-bar/chia`. Paper: arXiv:2606.27350. Bản đồ tài liệu: `README.md`.

## Máy của người dùng (head)

Máy Bazzite của người quản lý: [`docs/head-bazzite.md`](docs/head-bazzite.md) (OS, phần cứng, `chia_env`, `~/tools`
trên ổ USB, không `git push` được). Đọc trước khi đưa lệnh cho người dùng.

## Đã kiểm chứng và chưa

| Phần | Trạng thái |
|---|---|
| `docs/install.md` bước 1–10 | Chạy thật: lần đầu 10/2026, cài lại từ đầu 14/11/2026, LiteX 01/12/2026. Viết lại 19/12/2026 khi bỏ Chipyard (bỏ bước dựng Chipyard và Hello World, đánh số lại): bước 5 mới (cluster nhỏ không Chipyard) chưa chạy thật |
| Cluster theo khối (6 khối) | Chạy thật: `blocks_smoke.py` và `litex_smoke.py --fpga` ra `KẾT QUẢ: OK`; `chia-up-blocks.py --down` gỡ sạch (`docs/cluster-blocks.md`) |
| `flow/` + `projects/demo-alu` | Chạy thật baseline, agent, board (chi tiết `flow/CLAUDE.md`, `projects/demo-alu/CLAUDE.md`) |
| `soc.blocks` (ngoại vi gắn từ YAML, 18/12/2026) | Thử trong sandbox: gen + Sim PASS với `projects/periph-soc`, thử ngược từng model; chưa chạy FPGA/ASIC trên cluster |
| Agent Gemini (`--agent antigravity`, khối `antigravity`, 19/12/2026) | Thử trong sandbox với `agy` giả (thành công, lỗi đăng nhập, hết giờ); chưa build image, chưa chạy `agy` thật |
| Khối `sim` chạy `chia-litex` (không Chipyard) + `~/tools` trên ổ USB | Chạy thật 08/12/2026 qua cờ `--no-chipyard`: `blocks_smoke.py` OK, baseline `demo-alu/NoCG` đủ Sim → FPGA → ASIC → GLS `KẾT QUẢ: OK` (`docs/head-bazzite.md`). Từ 19/12/2026 là cấu hình duy nhất (repo bỏ Chipyard, người dùng chốt); chạy thật 19/12/2026 với `chia-up-blocks.py` mới: `blocks_smoke.py` `KẾT QUẢ: OK` (Verilator 5.020, `vivado v2025.1`, Yosys 0.68, `flow_writable`) |
| `litex-soc-mini` trên board Arty A7-100T (Rev E) | Chạy thật 09/12/2026: lệnh `board`, nạp flash từ host, `board_uart.py` PASS (`projects/litex-soc-mini/README.md`, nhánh `demo`; máy cắm board: `docs/head-bazzite.md`) |
| Boot từ thẻ SD (`soc.boot: sdcard`, Pmod MicroSD ở JD, `scripts/sdcard_write.sh`) | Chạy thật 10/12/2026: baseline, `board` `KẾT QUẢ: OK`, board thật boot từ thẻ PASS, agent `--rounds 2` OK (`projects/litex-soc-mini/README.md`, `REPORT.md` mục 4–6) |
| `scripts/setup-sky130-corners.sh` | Chưa chạy (sandbox không tải được PDK); cú pháp ciel 3.3.0 đã đối chiếu |
| Nhiều máy: `cluster-lan.yaml`, `prepare-remote-worker.sh`, `check-remote-worker.sh`, Tailscale | Chưa chạy |
| Phần linger trong `check-bazzite-env.sh` | Chưa chạy (thêm sau lần chạy script) |

Lỗi đã gặp và cách sửa: `docs/troubleshooting.md` (gặp lỗi mới thì thêm vào đó). Lỗi riêng của `flow/`: `flow/README.md`
mục "Khi bị chặn".

## Ghi chú kỹ thuật về CHIA (đã đối chiếu mã nguồn 2.0.1 và chạy thật)

- CHIA luôn gọi `docker` (`DockerConfig.engine` cố định). Lệnh chạy qua `ssh -A ... bash --login`; container chạy
  `--net=host --init`. `chia up` SSH vào `head_ip` cả khi chỉ có 1 máy. Chế độ `tailnet:` tự thêm `--node-ip-address`.
- Worker docker: CHIA gộp `worker_env_commands`, `setup_commands`, `worker_setup_commands`, `worker_start_ray_commands`
  thành MỘT script chạy qua `docker exec -i ... bash --login` (`chia/cluster/node_setup.py`), với `set -e` nhưng lỗi giữa
  chuỗi `&&` bị che. Biến đặt ở `worker_setup_commands` đi vào Ray worker; ghi vào `~/.profile` thì không.
- `${VAR}` chỉ được thay trong `run_options`, không thay trong `worker_setup_commands` (`chia-up-blocks.py` tự thay). Kết
  quả thay là chuỗi nên không dùng cho `num_workers`. `num_workers: 0` thì node bị bỏ qua (dùng để tắt khối).
- Tên container thực tế là `container_name` + `-<chỉ số>`. `DockerConfig.pull_before_run: false` để dùng image tự build.
- Ray kiểm Python của worker khớp head tới **bản vá**. Ray đặt `OMP_NUM_THREADS=1` trong task nên `nproc` trả 1: truyền
  số luồng rõ ràng (`flow/` làm cho ORFS từ 04/12/2026; số thời gian ASIC trước đó là 1 luồng).
- `BashTool(..., timeout_seconds=120)` giữ resource tới khi `.stop()`.
- Profiler bật thì ObjectRef truyền thẳng sang task khác đến nơi dưới dạng `_ProfiledResult`: `get()` rồi truyền giá trị.
- Cache (`_chia_tag`) chỉ phân biệt theo tag, chỉ ghi khi `get()`; actor cache lưu pickle nên luôn
  `chia job submit --working-dir .` từ đúng thư mục project.
- `chia job logs -f` có thể ngắt mà job vẫn chạy; `Ctrl+C` không dừng job: `chia job stop <id>`.
- Repo bỏ Chipyard từ 19/12/2026 (người dùng chốt): không còn `setup-chipyard.sh`, cờ `--no-chipyard`, mount Chipyard;
  `soc.framework`/`sim.kind` không còn giá trị `chipyard`. Ghi chú kỹ thuật Chipyard cũ (1.15.0 so với 1.10.0,
  `ChiselBuildNode`) nằm trong lịch sử git của file này.

## Quy ước làm việc

- Trả lời người dùng bằng **tiếng Việt**.
- Theo **Quy ước nhánh** ở dưới. **Không tạo PR** trừ khi người dùng yêu cầu.
- Trước khi tạo, xoá hoặc tách file tài liệu, **liệt kê file hiện có và file dự định thay đổi để người dùng duyệt**.
- Claude không chạy được lệnh trên máy người dùng: đưa lệnh cho người dùng chạy, rồi đọc log họ gửi lại.
- Ghi rõ phần nào đã kiểm chứng và phần nào chưa. Khi một thứ chạy được hoặc gặp lỗi mới, cập nhật docs và file này.

## Quy ước nhánh

| Nhánh | Chứa gì | Ghi chú |
|---|---|---|
| `main` | Bản ổn định | **Hạn chế đụng.** Chỉ nhận merge từ `setup` qua PR, khi người dùng yêu cầu. |
| `setup` | Tài liệu, config, script, `flow/`, ví dụ `projects/demo-alu/`, `CLAUDE.md` | Sửa phần dùng chung ở đây (riêng `flow/` và `demo-alu`: sửa ở `demo`, đồng bộ sang). |
| `demo` | Như `setup` + các project ví dụ khác | Nơi phát triển `flow/` (xem dưới). |
| `project/<tên>` | Một project, code trong `projects/<tên>/` | Tách từ `setup`. Tên viết thường, nối bằng `-`. |

- Mở project mới: `git checkout -b project/<tên> origin/setup`, tạo `projects/<tên>/` bằng `flow/new.py`, kèm `README.md`
  (mục tiêu, lệnh chạy, trạng thái kiểm chứng). Mọi project theo khung pha ở `flow/README.md` mục "Khung pha".
- Trong nhánh project, chỉ sửa `projects/<tên>/` và thêm một mục ngắn vào `CLAUDE.md`. Điều gì dùng chung thì sửa trên
  `setup` rồi `git merge origin/setup` vào nhánh project.
- Không rebase hay force-push `setup`, `demo`, `project/*`.
- Session được giao nhánh `claude/*` thì vẫn push lên nhánh đó, nhưng checkout đúng nhánh gốc. Được người dùng cho
  phép thì push luôn lên nhánh đích.
- Nhánh `demo` (mở 20/11/2026): `flow/` (lệnh `python flow/run.py projects/<tên> baseline|agent|sweep|board`) và các
  project `demo-alu`, `ascon-core`, `litex-soc`, `litex-soc-mini` (SoC LiteX, boot thẻ SD từ 09/12/2026 (board thật PASS 10/12), trước đó SPI flash, macro SRAM, board Arty),
  `picorv32-soc` (SoC LiteX PicoRV32, ROM 8 KiB, SRAM 16 KiB = 8 macro, boot thẻ SD; baseline chạy thật OK 14/12/2026),
  `ascon-soc` (VexRiscv minimal, ROM 1 KiB, SRAM 8 KiB = 4 macro, boot thẻ SD, lõi `ascon-core` gắn tay qua CSR bằng khoá `soc.ext`, firmware kiểm 11 vector KAT; kế hoạch 4 lần, ưu tiên diện tích/công suất; baseline chạy thật OK 15/12/2026: 3 059 LUT, 1,38 mm² cell (macro 82,6 %), 51,9 mW, LVS 75 phút; sau đó firmware chuyển sang harness cố định, baseline chạy lại 17/12/2026 trùng số phần cứng; lần 4 agent `--steps integrate,sim,fpga,asic --rounds 2` chạy thật 17/12/2026 OK, 313 phút: FPGA 2 784 LUT, 23,9 mW SAIF (-8,6 %), ASIC die -18,7 % nhưng cell +1,6 %, công suất +2,5 % vì wrapper của bước integrate chỉ chấm trên FPGA; chạy lại 18/12/2026 có ASIC nhanh trong integrate, bản cuối OK 235 phút: 2 wrapper bị loại vì công suất ASIC sau place tăng, FPGA 2 830 LUT, 23,7 mW SAIF (-9,6 %), ASIC die -20,0 %, cell -0,8 %, công suất +0,6 %),
  `ascon-soc-int` (lần 2 + 3: SoC chưa gắn Ascon, agent bước `integrate` gắn IP; chạy thật: baseline 15/12/2026 OK, agent `--steps integrate --rounds 3` 16/12/2026 OK, 3/3 vòng nhận, bản cuối 2 947 LUT, 1 848 FF, 26,1 mW, 7 079 chu kỳ),
  `periph-soc` (mẫu cho khoá `soc.blocks` mở 18/12/2026: VexRiscv minimal + GPIO, SPI, I2C, PWM, timer, UART phụ; sandbox gen + Sim PASS, chưa chạy trên cluster),
  `my-soc` (khung SoC để người dùng tự điền, 19/12/2026: GPIO + khối RTL mẫu qua `ext`; sandbox gen + Sim PASS),
  `cnn-core` (lần 1 kế hoạch gắn lõi CNN vào SoC VexRiscv, agent Gemini, 19/12/2026: lõi tích chập 3×3 INT8 viết lại theo README của `Senthil7271/CNN_Accelarator` vì repo không có RTL; baseline cluster 19/12/2026 lộ lỗi SAIF của kit (đã sửa), dừng ở STA tt + OCV nên thêm 1 tầng pipeline; chạy lại OK: 1 025 LUT, 23,2 mW SAIF, ASIC 188 043 µm² cell, 32,5 mW, OCV setup 0,443 ns),
  `cnn-soc-int` (lần 2 + 3 kế hoạch CNN: SoC VexRiscv chưa gắn lõi, agent Gemini bước `integrate`; sandbox gen + Sim PASS, chưa chạy cluster),
  `cnn-soc` (lần 4: lõi CNN gắn tay qua CSR, `IMG_WIDTH` 32, 2 kênh, harness cố định ảnh 32×32 so checksum; sandbox gen + Sim PASS, `cnn cycles` 93 800; gate coverage dòng IP đặt 100 % vì driver không đưa pixel vẫn được 17/18 dòng),
  `report` (slide). **Đồng bộ sang `setup` (06/12/2026, người dùng chốt):** mọi thứ ngoài `projects/` cộng
  `projects/demo-alu/`, mỗi lần đưa lên `main`; các project khác chỉ ở `demo`. Lịch sử chạy, số liệu, bẫy và quyết định
  của người dùng nằm trong `CLAUDE.md` của từng thư mục (`flow/CLAUDE.md` có các luật chung đã chốt): đọc trước khi sửa.
  Trên `demo` có 2 session: session làm việc (mọi thứ trừ `projects/report/**`) và session slide (chỉ `projects/report/**`).
- Project cũ: `project/ascon-secureboot` (RoCC Ascon-Hash256, secure boot; xong M1–M4), `project/rocket-fmax` (Fmax
  RocketTile), `project/minsoc-fmax` (Fmax `MinimalSoCConfig`; kết quả agent trong fork, nhánh `minsoc-fmax/agent`),
  `project/soc-fmax` (xong 06/11/2026, lịch sử git tách riêng), `project/soc-fmax-sky130` (Chipyard 1.15.0, SoC trên
  sky130hd tới place, fakeram). Đều viết cho Chipyard; từ 19/12/2026 repo bỏ Chipyard nên các nhánh này chỉ còn là lưu
  trữ, không chạy lại được với cluster hiện tại.

## Việc tiếp theo (gợi ý)

1. Mở project mới theo **Quy ước nhánh**, dùng `flow/` (khung `flow/new.py`, ví dụ `projects/demo-alu/`).
2. Khi có máy thứ hai: làm theo `docs/multi-machine.md`, kiểm chứng `cluster-lan.yaml`.
