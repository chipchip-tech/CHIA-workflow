# CLAUDE.md

Bối cảnh cho các session Claude Code làm việc trong repo này. Cập nhật file này khi
trạng thái thay đổi (thứ gì đã chạy được, việc gì xong).

## Mục đích

Ghi chú, config và script để chạy [CHIA](https://github.com/ucb-bar/chia) trên Bazzite.
CHIA là framework co-design phần cứng/phần mềm của UC Berkeley, dùng agent AI, chạy
trên Ray và Docker. Tài liệu chính thức nằm ở <https://docs.chialoops.ai/en/latest/>.
Từ sandbox của Claude Code thường không resolve được domain này, nên đọc thẳng
`docs/*.rst` trong repo `ucb-bar/chia`. Paper: arXiv:2606.27350.

## Máy của người dùng (head)

- OS: `ghcr.io/ublue-os/bazzite-dx-nvidia:stable`. Đã chạy `ujust dx-group`; `docker`
  dùng được không cần sudo.
- User `dingus`, home `/var/home/dingus`. IP LAN từng là `192.168.1.3`, có lần là
  `10.232.8.80`. `THIS_MACHINE` tự dò nên không phải sửa config.
- 20 CPU, 23 GB RAM (dưới mức 32 GB khuyến nghị nhưng vẫn build được RocketConfig với
  `make -j 32`), 1 GPU NVIDIA, khoảng 259 GB trống ở `/var`.
- sshd đã bật. SSH không mật khẩu vào chính máy đã chạy được. Đã chạy
  `loginctl enable-linger`.
- Miniforge ở `~/miniforge3`. Env `chia_env`: Python 3.10.19, Ray 2.54.0,
  `chialoops` 2.0.1 (cài từ PyPI).
- pip từng lấy `anyio`/`httpx`/`httpcore`/`h11` từ `~/.local` (user site). `chia_env` tạo lại 14/11/2026 với
  `PYTHONNOUSERSITE=1` (đã xác nhận: `site.ENABLE_USER_SITE` = `False`).
- Sau khi cài lại (08/11/2026): `~/CHIA-workflow` là bản `git clone` thật (nhánh `setup`), cập nhật
  bằng `git pull`. `chialoops` cài từ PyPI, không còn `~/work/chia`. Người dùng **không `git push`
  được** (GitHub đăng nhập bằng Google): muốn đưa file từ máy họ lên repo thì dùng GitHub web,
  `gh auth login`, hoặc họ dán nội dung để session dựng lại.
- Chưa có máy remote nào.
- Vivado 2025.1 cài ở `~/tools/Xilinx/2025.1` (bố cục `2025.1/Vivado/settings64.sh`; host in `v2025.1`).
- **08/11/2026: đã gỡ sạch CHIA** (`chia_env`, `~/work/chia`, `~/chia_cache`, image `chia-*`, fork cũ;
  `~/CHIA-workflow` cũ chuyển vào `~/archive/`) để cài lại từ đầu và kiểm chứng tài liệu. Giữ
  `~/tools/Xilinx`, `~/.claude`, Miniforge và thiết lập hệ thống (docker, sshd, linger, `.bashrc`).
  Cache của `rocket-fmax` đã mất.
- Bố cục: mọi công cụ trong `~/tools`: `chipyard/` (Chipyard gốc `ucb-bar/chipyard`, ghim tag **1.15.0**, nhánh
  cục bộ `local-1.15.0`), `OpenROAD-flow-scripts/` (chép từ image `chia-orfs`), `Xilinx/2025.1/`, `litex/` (từ 01/12/2026, `scripts/setup-litex.sh`). Sửa tay trên host,
  build trong container (`docs/cluster-blocks.md`).
- **14/11/2026: bỏ fork RISCVTutorial (Chipyard 1.10.0), chuyển sang Chipyard gốc 1.15.0** và giữ cố định ở bản đó
  (đồng bộ tiếp là việc riêng). Dựng lại toàn bộ CHIA từ đầu theo `docs/reinstall.md`: **xong cả 8 bước**, IP LAN lúc
  đó `192.168.1.7`. `build-setup.sh` chạy **đủ 11 bước** (bước 9 FireMarshal cần `setup-chipyard.sh --privileged`).
  Mất 8 lần chạy bước 5; lỗi và cách gỡ ghi trong bước 5 của `reinstall.md`: mạng conda, hai container dựng cùng lúc
  (script giờ gắn nhãn và từ chối chạy trùng), `ibm/rocc-software` bị xoá (script trỏ sang bản sao `ucb-bar`), dừng
  giữa bước 6 để lại submodule FireSim tải dở hoặc chưa checkout (`git submodule status` không thấy), FireSim cũng in
  `Setup complete!` (script chỉ tin dòng đứng sau `BEGINNING STEP` cuối), FireMarshal `mount -o loop` cần
  `--privileged` + `mknod` loop0–7.
- Trước khi xoá fork đã lưu: `~/archive/RISCVTutorial-20261114/` (bundle + patch `minsoc-fmax`: repo gốc 16,
  `rocket-chip` 11, `sifive-cache` 8 commit; `submodule-heads.txt`; checkpoint Vivado `minsoc-vivado` 2.3 GB),
  `~/archive/ORFS-minsoc-20261114/` (`minsoc_*`, 2.8 GB), `~/CHIA-workflow` cũ ở `~/archive/CHIA-workflow-20261114`.
- Flow `fpga/` Arty A7-100T cần board file Digilent trong Vivado và `--net=host` (thiếu thì Vivado 2025.1 sập ở kiểm
  license qua libudev sau `Routing Is Done`; container của CHIA luôn có), xem `docs/cluster-blocks.md` mục 4.

## Đã kiểm chứng và chưa kiểm chứng

**Đã chạy thật trên máy người dùng:**
- `check-bazzite-env.sh`: pass hết, chỉ có WARN về RAM.
- `chia up` cluster 1 máy, `ray status` thấy đủ node.
- Hello World step 1–4. Step 4 cho ra `Hello World (#4) from instruction 1000! again`.
- Fork RISCVTutorial gắn vào CHIA (08/11/2026): dựng bằng tay trong container, build Verilator
  `RocketConfig` + chạy `rv64ui-p-simple` (`EXIT=0`), rồi `ChiselBuildNode` qua CHIA ra
  `SUCCESS: True` (với `clean=False`). Đây là khối `chipyard` của `docs/cluster-blocks.md`.
- Cài lại từ đầu (08/11/2026): `setup-chipyard-fork.sh --clone ... --verify` vào `~/tools/RISCVTutorial`,
  `chia-up-blocks.py` (chipyard + verilator + claude), `blocks_smoke.py --clean` ra
  `SUCCESS=True`, `KẾT QUẢ: OK` (sau 2 lỗi: `${VAR}` trong `worker_setup_commands`, `/home` → `/var/home`).
- `docker/orfs-ray.Dockerfile` build được (Ray trong Python 3.10 riêng `/opt/raypy`; `openroad/orfs` dùng 3.14),
  `setup-orfs.sh --verify` chép 1.44 GB ra `~/tools/OpenROAD-flow-scripts`, flow `nangate45/gcd` ra `VERIFY_OK`.
- `chia-up-blocks.py --asic` + `blocks_smoke.py --no-build`: khối asic thấy Yosys 0.68, `flow_writable: True`
  (`openroad -version` in `unknown` vì image build không có git sha, không phải lỗi).
- `--fpga --asic`: cả 5 khối lên cùng lúc, `blocks_smoke.py` ra `KẾT QUẢ: OK`. Khối vivado in
  `Vivado v2024.2` vì image `chia-chisel-build` có sẵn `/usr/local/bin/vivado`; đã sửa PATH. Sau đó lộ lỗi thật: `settings64.sh` ghi cứng `/var/home/...`, nên Xilinx
  phải mount đúng đường dẫn thật (`XILINX_DIR`). Chạy lại (09/11/2026): `which` ra
  `/var/home/dingus/tools/Xilinx/2025.1/Vivado/bin/vivado`, `vivado v2025.1`, `KẾT QUẢ: OK`.
- `MinimalSoCConfig` (`chipyard/`, `scripts/install-chipyard-config.sh`, `docs/chipyard-minimal-soc.md`,
  09/11/2026): SoC nền 1 Rocket + L2 128 KiB trên fork. Build Verilator, `rv64ui-p-simple` và `hello.riscv`
  `EXIT=0`, L2 131072 byte, không có GPIO/SPI/I2C/PWM/scratchpad. Project mới kế thừa config này.
- `chia down` không xoá được container asic (`scoped ray stop ... psutil`): `python3` trên PATH của image là
  `/opt/orfs-python` (3.14), không có `psutil`. Dockerfile đã cài `psutil`; kiểm chứng 09/11/2026:
  `ok=True`, container bị xoá sạch.
- `python scripts/chia-up-blocks.py --down` (tự dò `THIS_MACHINE`; gọi thẳng `chia down` khi thiếu biến này thì `Head:` rỗng,
  mọi `scoped ray stop` báo `psutil` và không xoá gì): kiểm chứng 15/11/2026, 4 container + Ray head `ok=True`, `docker ps` rỗng.

**Đã chạy thật trên Chipyard 1.15.0** (14/11/2026; các mục có fork ở trên là với 1.10.0): toàn bộ `docs/reinstall.md`
(bước 0–8): `scripts/setup-chipyard.sh --verify` (`VERIFY_OK`; bước 8–9 của `build-setup.sh` chạy riêng sau với `--privileged`),
`install-chipyard-config.sh` + `MinimalSoCConfig` bản 1.15.0, ORFS, cluster theo khối đủ 5 khối (`KẾT QUẢ: OK`).
Sau đó: bước 9 FireMarshal (`--privileged`), flow `fpga/` Arty A7-100T ra bitstream (container tay cùng image/mount
với khối vivado, `--net=host`), rồi qua job CHIA: `examples/fpga_smoke.py --clean` trên khối `vivado` ra `rc: 0`,
11,1 phút, `.bit` 3 825 916 byte, WNS 0,129 / WHS −0,063 ns, `KẾT QUẢ: OK`; `chia down` sạch. Chưa có trên 1.15.0:
các project cũ.

**Đã chạy thật 15/11/2026** (project `soc-fmax-sky130`, M1): `scripts/fakeram_sky130.py` qua ORFS sky130hd tới place
(10 macro của `MinimalSoCConfig`: Yosys, macro placement, PDN, OpenSTA). Kênh hẹp giữa macro và mép core cần cắt row
trong halo khi tapcell (`PDN-0179`, xem `docs/fakeram-sky130.md`). `chia-up-blocks.py --verilator-slots 4` (4 sim song
song) và `ASIC_MEM=20g`.

**Chưa chạy thử** (viết từ docs và mã nguồn CHIA):
- `configs/cluster-lan.yaml`, `prepare-remote-worker.sh`, `check-remote-worker.sh`.
- `examples/rtl_agent_loop.py`: mới qua `py_compile`, API đã đối chiếu với mã nguồn CHIA 2.0.1.
- `scripts/setup-sky130-corners.sh` (05/12/2026): sandbox không tải được PDK (proxy chặn máy chủ ciel); cú pháp ciel 3.3.0 đã đối chiếu.
- Phần linger trong `check-bazzite-env.sh` (thêm sau lần chạy script).
- Tailscale/`tailnet:`, phương án Podman rootless.

## Các lỗi đã gặp trên Bazzite và cách sửa

1. **Ray head chết ngay sau `chia up`**, dù CHIA vẫn in `Head node ready`. Worker báo
   `Failed to connect to GCS at 192.168.1.3:6379`. Nguyên nhân: systemd-logind tắt mọi
   tiến trình của phiên SSH khi phiên đóng. Sửa: chạy `loginctl enable-linger $USER`, rồi
   thêm `systemd-run --user --scope --quiet` trước `ray start --head ...` trong
   `head_start_ray_commands`. Worker trong container thì không bị ảnh hưởng.
2. **YAML lỗi `expected ',' or ']', but got '{'`** ở `cluster-opencode.yaml` gốc vì
   `compatible_ips: [${THIS_MACHINE}]` thiếu dấu nháy. Sửa: gộp worker opencode vào
   `cluster.yaml` và viết `compatible_ips: ["${THIS_MACHINE}"]`.
3. **`OpenCodeLLM` báo `Timeout on attempt 1/3`**: `timeout_seconds` mặc định 600 giây
   cho mỗi lượt, mà agent tự build thử. Tăng `timeout_seconds`, hoặc dặn agent không build.
4. **`Ctrl+C` không dừng job**. Dùng `chia job stop <id>`.
5. Thêm `--node-ip-address=<IP>` và `--disable-usage-stats` vào lệnh khởi động Ray head
   để khỏi phụ thuộc IP tự dò và câu hỏi tương tác.

6. **Fork Chipyard 1.10 trong image CHIA** (riêng 1.10; Chipyard gốc 1.15.0 tự tạo env conda-lock và đứng
   trên tag release nên không cần `conda-lock==1.4.0` hay `-f`): thiếu `conda-lock` (cài `conda-lock==1.4.0`);
   `build-setup.sh` hỏi `y/n` mãi khi không có bàn phím vì fork không đứng trên tag release (dùng
   `-f`); `env.sh` của fork gọi `conda activate` nên phải `source .../anaconda3/etc/profile.d/conda.sh`
   trước. `/home` là symlink tới `/var/home`: fork ghi cứng đường dẫn thật, mount phải dùng `realpath`.
   `TutorialStarterConfig` cố ý không có core, build lỗi; thử bằng `RocketConfig`.
   Chipyard 1.10: `WithInclusiveCache` không có tham số `nBanks` (comment trong `TutorialConfigs.scala`
   ghi sai), dùng `WithNBanks(n)`. Thư mục build là `generated-src/chipyard.harness.TestHarness.<Config>`.
7. **sbt/coursier treo vô hạn khi build** (java 0% CPU, `.part` đứng yên): socket TCP chết tới Maven Central,
   coursier không có read timeout; cache coursier không mount nên mất sau mỗi `chia up`. Gỡ tạm: `sudo ss -K`
   socket của java trên host. Sửa gốc (12/11/2026, **đã kiểm chứng 13/11**: cache coursier 234 MB sau build, không treo): mount `JVM_CACHE` + `JAVA_TOOL_OPTIONS`
   timeout trong khối chipyard (`docs/cluster-blocks.md`).

## Ghi chú kỹ thuật về CHIA (đã đối chiếu mã nguồn)

- CHIA luôn gọi lệnh `docker` (`DockerConfig.engine` cố định là `"docker"`). Lệnh chạy
  qua `ssh -A ... bash --login`. Container chạy với `--net=host --init`.
- `chia up` SSH vào `head_ip` ngay cả khi chỉ có 1 máy.
- Ở chế độ `tailnet:`, CHIA tự thêm `--node-ip-address` vào lệnh khởi động head, nên
  không được thêm thủ công.
- `ChiselBuildNode.build` khi lỗi **không raise** mà trả `BuildArtifact(success=False)`.
- `BashTool(name, work_dir, timeout_seconds=120, task_options=...)`. Tool đang chạy giữ
  resource cho tới khi gọi `.stop()`.
- Image Chipyard của CHIA dùng nhánh `chia_artifact` của `ucb-bar/chipyard` (= 1.14.0 + vá CHIA), Ubuntu 22.04.
- Chipyard 1.15.0 so với 1.10.0 (đối chiếu mã nguồn 14/11/2026): `WithNBigCores` chuyển sang package
  `freechips.rocketchip.rocket` (tham số giữ nguyên), `RocketConfig` dùng `WithNHugeCores`; `AbstractConfig` thêm
  scratchpad 64 KiB (bỏ bằng `testchipip.soc.WithNoScratchpads`); `tests/` build bằng CMake
  (`tests/build/hello.riscv`); `build-setup.sh` có bước 10 cài CIRCT, bước 1 thoát nếu `.conda-env` đã có (chạy
  lại phải `-s 1` và `source env.sh`; `setup-chipyard.sh` in sẵn lệnh), env conda-lock không ghim Python (lỗi
  `sre_parse` có thể quay lại, xem `docs/setup-bazzite.md` mục 7).
- Worker docker: CHIA gộp `worker_env_commands`, `setup_commands`, `worker_setup_commands` và
  `worker_start_ray_commands` thành MỘT script chạy qua `docker exec -i ... bash --login`
  (`chia/cluster/node_setup.py`). Biến môi trường đặt ở `worker_setup_commands` đi vào Ray worker;
  ghi vào `~/.profile` thì không (shell đã đọc `.profile` trước).
- Tên container thực tế là `container_name` + hậu tố `-<chỉ số>` (ví dụ `chia-riscvtut-dingus-0`).
- `num_workers: 0` thì node bị bỏ qua: dùng để tắt khối. `${VAR}` KHÔNG được thay trong `worker_setup_commands` (kiểm chứng 08/11/2026: Ray worker có `RISCV=None`), chỉ thay trong `run_options`; `chia-up-blocks.py` tự thay biến của template. Kể cả khi được thay, nhưng
  kết quả vẫn là chuỗi, nên không dùng được cho `num_workers` (so sánh với số sẽ lỗi).
- `ChiselBuildNode(chipyard_path, config, ...)` chỉ `cd <path>/sims/verilator && make -j N CONFIG=...`
  với môi trường của worker; mặc định `clean=True` chạy `make clean` (xoá cả `chipyard.jar`).
  Không phụ thuộc gì riêng của nhánh `chia_artifact`, nên fork Chipyard 1.10 dùng được.

Kiểm chứng khi chạy thật (project `rocket-fmax`, 25/10/2026):
- Khi bật profiler (`start_collector`), ObjectRef trả về từ `chia_remote` mà truyền thẳng vào
  một task khác sẽ đến nơi dưới dạng lớp bọc `_ProfiledResult` (lỗi kiểu
  `'_ProfiledResult' object has no attribute ...`). Chỉ `get()` mới gỡ lớp bọc, nên phải `get()`
  rồi truyền giá trị.
- Cache (`_chia_tag`) chỉ phân biệt theo tag, không theo tên hàm hay tham số, và chỉ được ghi khi
  `get()` kết quả. Nên đưa các tham số vào tag (ví dụ `baseline_synth_v2_p21p2`).
- Actor cache là detached và lưu đối tượng Python bằng pickle. Vì vậy module định nghĩa
  dataclass trả về phải import được lúc đọc lại: luôn `chia job submit --working-dir .` từ
  đúng thư mục project.
- Script worker chạy với `set -e`, nhưng lệnh hỏng ở giữa chuỗi `a && b && c` KHÔNG làm dừng script:
  `ray start` vẫn chạy với môi trường thiếu, lỗi bị che. Dùng `;` hoặc kiểm tra kết quả bằng probe.
- Ray kiểm phiên bản Python của worker khớp head tới **bản vá** (3.10.19 ≠ 3.10.22 là lỗi).
- `DockerConfig.pull_before_run: false` để dùng image tự build tại máy.
- `chia job logs -f` có thể ngắt kết nối mà job vẫn chạy; dừng job bằng `chia job stop <id>`.
- Ray đặt `OMP_NUM_THREADS=1` trong task, và GNU `nproc` tôn trọng biến này: công cụ tự dò số lõi bằng `nproc` (ORFS
  `NUM_CORES`) chỉ chạy 1 luồng. Phát hiện 04/12/2026 (route litex-soc-mini `openroad -threads 1`); `flow/` giờ truyền
  `NUM_CORES` rõ ràng (mặc định 1/5 số CPU container thấy, `asic.num_cores` để ghi đè). Mọi số thời gian ASIC trước ngày này là 1 luồng.

## Quy ước làm việc

- Trả lời người dùng bằng **tiếng Việt**.
- Theo **Quy ước nhánh** ở dưới. **Không tạo PR** trừ khi người dùng yêu cầu.
- Trước khi tạo, xoá hoặc tách file tài liệu, **liệt kê file hiện có và file dự định
  thay đổi để người dùng duyệt**.
- Claude không chạy được lệnh trên máy người dùng: đưa lệnh cho người dùng chạy, rồi đọc
  log họ gửi lại.
- Ghi rõ phần nào đã kiểm chứng và phần nào chưa. Khi một thứ chạy được hoặc gặp lỗi
  mới, cập nhật docs và file này.

## Quy ước nhánh

| Nhánh | Chứa gì | Ghi chú |
|---|---|---|
| `main` | Bản ổn định | **Hạn chế đụng.** Chỉ nhận merge từ `setup` qua PR, khi người dùng yêu cầu. |
| `setup` | Tài liệu, config, script chung, `CLAUDE.md` | Sửa phần dùng chung cho mọi project ở đây. |
| `project/<tên>` | Một project, code nằm trong `projects/<tên>/` | Tách từ `setup`. Tên viết thường, nối bằng `-`. |

- Mở project mới: `git checkout -b project/<tên> origin/setup`, rồi tạo `projects/<tên>/`
  kèm `README.md` (mục tiêu, lệnh chạy, trạng thái kiểm chứng, mục **Pha**).
- Mọi project phần cứng theo khung `docs/workflow-phases.md`: **Simulate** (bắt buộc, chốt
  gate và ngân sách) rồi rẽ sang **FPGA** và/hoặc **ASIC** (hai nhánh song song, thay đổi
  chỉ dành cho một nhánh phải tắt được bằng config).
- Trong nhánh project, chỉ sửa `projects/<tên>/`, và thêm một mục ngắn về project vào
  `CLAUDE.md`. Nếu phát hiện điều gì dùng chung (lỗi Bazzite mới, ghi chú CHIA), sửa trên
  `setup` rồi `git merge origin/setup` vào nhánh project. Không sửa docs chung ngay trong
  nhánh project.
- Không rebase hay force-push các nhánh `setup` và `project/*`.
- Session Claude Code được giao nhánh `claude/*` thì vẫn push lên nhánh đó, nhưng phải
  checkout đúng nhánh `setup` hoặc `project/<tên>` làm gốc. Khi được người dùng cho phép,
  push luôn lên nhánh đích.
- Project hiện có: `project/ascon-secureboot` (RoCC Ascon-Hash256, secure boot; xong M1–M4),
  `project/rocket-fmax` (tối ưu Fmax RocketTile; chi tiết trong `CLAUDE.md` của nhánh đó).
  Ngoài ra còn `project/minsoc-fmax` (Fmax `MinimalSoCConfig` FPGA/ASIC, đang chạy tới 13/11/2026; kết quả agent nằm
  trong fork, nhánh `minsoc-fmax/agent` của repo gốc + submodule `rocket-chip`, `sifive-cache`) và `project/soc-fmax`
  (project cũ, xong 06/11/2026, lịch sử git tách khỏi `setup`; giữ nguyên).
  **Tất cả viết cho Chipyard 1.10.0** (fork RISCVTutorial): sau khi chuyển sang 1.15.0 mã Scala của chúng có thể
  không build được (mixin đổi package, scratchpad). Chưa sửa; khi quay lại project nào thì `git merge origin/setup`
  và chuyển nó sang 1.15.0 trước.
- `project/soc-fmax-sky130` (mở 15/11/2026, Chipyard 1.15.0): loop agent tối ưu Fmax cả SoC `MinimalSoCConfig`
  (`DigitalTop`) trên sky130hd đo bằng ORFS sau place, fakeram, bậc chu kỳ 10 → 5 ns; chi tiết trong nhánh đó.
- Nhánh `demo` (mở 20/11/2026): demo flow Sim → FPGA → ASIC có agent, phạm vi ở `docs/demo-task.md`. Demo 1 là ALU 8 bit,
  hai demo riêng `projects/demo-alu/NoCG/` và `projects/demo-alu/CG/` (clock gating). Pha 1 baseline: `baseline.py` do CHIA điều
  phối, **bước Sim đã chạy thật 20/11/2026** (build ở khối chipyard bằng Verilator 5.022 của Chipyard, chạy ở khối verilator,
  `RESULT: PASS`, VCD và timeline vào `~/chia_demo/demo-alu/<demo>/<run_id>/`). Khối verilator KHÔNG có Verilator (image chỉ
  chạy binary). **Bước FPGA đã chạy thật 21/11/2026** (vỏ `fpga/fpga_top.v`, Vivado 2025.1, bitstream, cả hai demo OK; số liệu
  trong `docs/demo-task.md`). **Bước ASIC đã chạy thật 21/11/2026** (ORFS sky130hd, `WORK_HOME` trong thư mục run, 6 task make, ra GDS, cả hai demo OK; CTS xử lý được ICG). Pha 1 baseline xong (chạy 2 lần ra đúng từng số: tất định). Pha 2 `agent.py` (Claude ở khối `claude`, mỗi bước tối đa 2 vòng, sửa trong thư mục vòng, CHIA đo lại, nhận/loại) chạy thử thật NoCG `--rounds 1` 21/11/2026 (`KẾT QUẢ: OK`: Sim nhận, FPGA loại vì kém hơn, ASIC nhận; die −27,5 %); sửa 2 lỗi lộ ra (context báo cáo, câu gate Sim). **Chạy chính `--rounds 2` cả hai demo 21/11/2026 (`KẾT QUẢ: OK`)**: Sim và ASIC nhận cả 2 vòng (die NoCG −38,4 %, CG −20,5 %; công suất CG −6,8 %), FPGA cả 4 vòng loại theo luật Pareto chặt (CG r1 WNS 1,5 → 4,5 ns, P động −60 % nhưng LUT+FF +3 ô); số liệu trong `docs/demo-task.md`; giữ nguyên luật FPGA. Trang trạng thái `status.html` (`status_page.py`, ghi bởi baseline/agent, tự làm mới, giao diện tối) xem qua `run_demo.py` (nay là `flow/run.py`; submit job + http 127.0.0.1 + tự mở trình duyệt; `xdg-open` trong PATH của host là shim distrobox, dùng `/usr/bin/xdg-open`); nay là `flow/status.py`, đã chạy thật trên cluster (26/11/2026). `clean_runs.py` dọn `WORK_DIR` (mặc định chỉ liệt kê). Tổng quan và lệnh chạy: `projects/demo-alu/README.md`; báo cáo kết quả: `projects/demo-alu/REPORT.md`.
  Chạy `chia-up-blocks.py` phải trong `chia_env` (env `base` không có lệnh `chia`).
  **LVS (25/11/2026, chạy thật):** task `asic_lvs` (`make lvs` của ORFS, KLayout 0.30.12, deck Ruby `sky130hd.lylvs`) sau
  `finish`, gate ASIC thêm "LVS khớp"; `baseline.py --stages asic` cả hai demo `lvs: match`, khoảng 2,4 s, số ASIC khác trùng
  21/11. Deck in `Congratulations! Netlists match.`; không có deck thì ORFS ghi `LVS not supported` vào `6_lvs.lvsdb`. CDL
  viết một instance trên nhiều dòng (`+`). Thử cố ý làm sai (đổi CLK/D một flop trong CDL) ra `Netlists don't match`.
  Chưa: chạy agent với gate LVS.
  **Coverage Sim (25/11/2026, chạy thật `baseline.py --stages sim`: NoCG 51/55 bin, CG 51/57):** `sim/fcov_<DUT>.sv` (bin functional, `bind`, cố định), `sim_main.cpp`
  (main của `--binary` không ghi `coverage.dat`), luật Sim đổi sang coverage (chi tiết `docs/demo-task.md`). Verilator 5.020:
  không có `##` trong `cover property`; `cover property` trong `generate` bị gộp một điểm.
  **FPGA (25/11/2026):** `fpga/clock.xdc`, biến thể CG `latch`/`bufgce`/`ce`, công suất SAIF (`power_saif.tcl`, `tb_power.v`;
  xelab cần `-debug typical`), `fpga_sweep.py fmax|power`. Chạy thật `baseline.py --stages fpga` ở 100 MHz: NoCG, CG bufgce, CG ce
  OK. `fpga_sweep.py` chạy thật: Fmax NoCG 227, CG latch 128 (trượt vì hold), bufgce 196, ce 233 MHz; công suất SAIF ở
  5,3 ns: không cách gating nào trên FPGA tốt hơn NoCG (bảng trong `docs/demo-task.md`). Bẫy: `xelab -generic_top` khác
  mặc định đổi tên scope (`tb_power(PERIOD_PS=…)`), SAIF rỗng mà không báo lỗi; dùng `xvlog -d`. Luật FPGA đổi 25/11: LUT+FF được kém ≤ 3 %. Baseline + agent `--rounds 2` chạy lại 25/11 (Sim, ASIC), FPGA chạy lại
  riêng sau khi sửa lỗi vòng chép cây project (clock 10 ns thay vì 5,3 ns): CG fpga-r1 NHẬN (P động −21,6 %), NoCG giữ baseline.
  Bảng tổng hợp: `REPORT.md` mục 9. Chưa: agent ASIC/Sim chạy lại sau lần sửa (không phụ thuộc `fpga/`).
  **Gate sign-off (25/11/2026, chạy thật baseline cả hai demo, `KẾT QUẢ: OK`):** lint `-Wall`, methodology Vivado (CG latch
  báo TIMING-14, chỉ cảnh báo ở baseline), GLS FPGA (`tb_gls.v`) và ASIC (`6_final.v` + model cell Yosys, khối chipyard), DRC
  KLayout, antenna, STA sau route `asic/signoff.tcl` (tt và tt + OCV ±10 %, chỉ có `.lib` tt). ORFS trên máy: `load_design`
  chỉ nhận `.odb`. **Agent `--rounds 2` với đủ gate chạy thật 26/11/2026** (`KẾT QUẢ: OK` cả hai): NoCG nhận sim-r1, asic-r1
  (die −27,5 %); CG nhận sim-r1, fpga-r1 (methodology 2 → 0, P động −21,3 %), asic-r1 (die −20,5 %, công suất −20,4 %).
  **Thư viện `flow/` (26/11/2026, chạy thật baseline + agent `--rounds 1` cả hai demo, `KẾT QUẢ: OK`, baseline trùng số 25/11):** code điều phối của hai demo gộp vào `flow/` ở gốc repo (mẫu cho
  project sau, nhập sang `setup` khi ổn); mỗi project có `project.py` (từ 01/12/2026 là `project.yaml`, xem dưới). Lệnh: `python flow/run.py projects/demo-alu/<demo>
  baseline|agent|sweep ...` (job submit từ gốc repo, `python -m flow.<pha> --project ...`). Sau `finish`, DRC ‖ LVS ‖ STA mỗi
  corner (0,25 slot `asic`) ‖ GLS chạy cùng lúc. Trang status tiếng Anh. Script cũ `run_demo.py`, `status_page.py`,
  `baseline.py`, `agent.py` trong demo đã xoá (còn trong lịch sử git); baseline cũ không dùng làm mốc cho agent mới được.
  **Khối RTL "cắm là chạy" (26/11/2026):** project chỉ cần RTL + testbench tự kiểm + `project.py`
  (`flow/new.py` tạo khung); flow sinh `run_sim.sh`, `config.mk`, SDC, Vivado out-of-context (`fpga.mode = "ooc"`, không
  bitstream; SAIF + GLS bằng testbench Sim trên netlist); PASS/FAIL theo regex; lint mặc định `errors` (ALU giữ `strict`).
  Project thử: `projects/ascon-core/` (lõi Ascon-AEAD128 giải mã của người dùng; tách `ascon_pkg.svh`, tb chỉ dùng cổng).
  **ASCON baseline chạy thật 26/11/2026, `KẾT QUẢ: OK`** (FPGA OOC 100 MHz WNS 1,29 ns, GLS PASS; ASIC 48 859 µm², setup WS
  2,63 ns, DRC/LVS sạch, GLS PASS; route 10 phút). GLS Xilinx: testbench phải giữ reset >= 100 ns (GSR của `glbl.v`), không
  sửa `glbl.v`/force GSR (người dùng yêu cầu đúng quy trình). **Agent `--rounds 1` chạy thật 26/11/2026, `KẾT QUẢ: OK`**: nhận sim-r1 (line 25 → 34/35, branch 44 → 57/60), loại fpga-r1 (WNS kém), asic-r1 (cell +4,8 % dù die −15 %); vòng ASIC mất khoảng 21 phút (route 1 211 s). Trang status dùng chung cho mọi project (26/11/2026, thử trong sandbox với Sim thật + FPGA/ASIC giả: ASCON 3 bước, Sim + ASIC, chỉ Sim, ALU NoCG, trang agent, bề rộng điện thoại): bố cục theo `steps`, nhãn lấy từ `project.py`, `sim.metrics` cho số liệu riêng (ASCON: số dòng `[PASS]`). Baseline ASCON chạy lại trên cluster sau khi sửa trang (26/11/2026 22:34, `KẾT QUẢ: OK`): trùng từng số lần đầu (tất định), `sim.metrics` ra `pass_lines=2`. Phần B (SoC Chipyard) làm sau.
  **Khai báo YAML (01/12/2026):** `project.py` thay bằng `project.yaml` (chỉ số liệu; `extends` gộp file cha, `fpga.hook:
  <file.py>:<hàm>` cho code; khoá lạ/sai kiểu báo lỗi). ALU: `common/alu.yaml` + `common/alu_hooks.py`. Kiểm trong
  sandbox: `cfg` 3 project trùng từng khoá bản Python, `EXP_SIG` của hàm móc trùng; baseline 3 project chạy lại trên cluster 01/12/2026 (người dùng báo chạy được; chưa đối chiếu từng số với lần trước).
  **Bước gen (01/12/2026, thử trong sandbox, chưa chạy trên cluster):** `soc.framework: litex` trong `project.yaml` thêm
  bước gen (khối litex, `flow/tasks_gen.py` + `flow/kit/soc/litex_gen.py`) trước Sim; flow sinh testbench UART, PASS khi
  BIOS tới `litex>`. Project mẫu `projects/litex-soc/` (cấu hình mặc định: VexRiscv, ROM 128 KiB, SRAM 8 KiB): sandbox
  `KẾT QUẢ: OK`, boot 30,9 triệu chu kỳ, sim 47 s. Toggle coverage tắt cho SoC (chậm 19 lần). FPGA (ooc)/ASIC cho SoC
  bật bằng `steps` (litex-soc khai báo đủ 4 bước). Chạy thật 01/12/2026: gen, Sim PASS, FPGA OOC 100 MHz WNS 1,163 ns nhưng GLS xsim
  quá 600 s (BIOS 30,9 triệu chu kỳ, ước lượng 10 giờ); `gls_timeout_s` nâng lên 12 giờ, ASIC chưa chạy.
  `projects/litex-soc-mini/` (01/12/2026): VexRiscv minimal, ROM 8 KiB chứa firmware (`soc.firmware: fw`, kit
  `flow/kit/soc/fw/`, không BIOS), SRAM 1 KiB, UART 1 Mbaud, không identifier; sandbox gen + Sim PASS sau 121 111 chu kỳ;
  baseline cluster 01/12/2026: Sim PASS, FPGA OK (LUT 1 305, FF 1 190, WNS 0,617 ns, GLS PASS), ASIC dừng ở route (hết 3 600 s,
  còn 12 903 vi phạm DRT); giữ cấu hình, `asic.stage_timeout_s` 8 giờ; chạy lại 19:40: route xong sau 3,1 giờ, finish ra GDS (29 580 cell, setup WS 1,94 ns) nhưng antenna 16 net nên dừng ở `asic_finish`. Tăng `MAX_REPAIR_ANTENNAS_ITER_DRT` lên 12, chạy lại 02/12/2026: **`KẾT QUẢ: OK`** (271 phút; route 4,05 giờ, antenna 0, DRC KLayout sạch, LVS khớp sau 22 phút, STA tt + OCV setup 0,96 ns, GLS ASIC PASS). Để route nhanh hơn: `flow/sweep.py asic` (02/12/2026, thử trong sandbox với task giả) quét một biến ORFS trên bản baseline, chạy lần lượt; chạy thật 02/12/2026 với `PLACE_DENSITY` 0,3/0,4/0,5: cả ba qua đủ gate, route 4,05 → khoảng 1,8 giờ (ASIC 4,47 → 2,2 giờ), đổi lại cell +0,7 %, P +2 %, STA tt + OCV setup 0,96 → 0,34–0,42 ns; 0,3 và 0,4 ra trùng từng số vì OpenROAD tự nâng lên mật độ đều 0,42 (`GPL-0302`, đã kiểm log); người dùng chọn 0,5 (`project.yaml`), chưa chạy lại baseline. Thử thay SRAM bằng macro OpenRAM (`64x256_8`; bản 32 bit bị ORFS đánh dấu BROKEN): DRC KLayout trên GDS macro một mình ra 263 230 vi phạm (03/12/2026, chủ yếu m1.4, li.3; bitcell dùng luật SRAM, macro dựng với `-n` không ai ký DRC/LVS), nên dừng hướng này. 03/12/2026 người dùng chốt giữ sky130hd (không đổi PDK), SRAM dạng flop, density 0,5; baseline mới `baseline-20261203-134352` **`KẾT QUẢ: OK`**, 136 phút (cũ 271), ASIC trùng từng số điểm 0,5 của sweep (route 1,79 giờ, LVS 23 phút là bước dài nhất sau route). Agent SoC (03/12/2026, thử trong sandbox với gen + Sim thật, FPGA/ASIC/Claude giả, `KẾT QUẢ: OK`; chưa chạy trên cluster): Sim sửa firmware (`agent.fw_keep`: hàm kiểm giữ nguyên, `report` trước `soc.done`), FPGA/ASIC sửa `build.tcl`/`config.mk` + `soc/knobs.json` (`agent.soc_knobs`, đổi knob thì gen + gate Sim trước khi đo), vòng `r0` đo lại bản tốt nhất khi ROM/RTL khác baseline. Macro SRAM (03/12/2026, chạy thật trên máy): `sky130_sram_1kbyte_1rw1r_32x256_8` của efabless sạch DRC theo deck precheck `sky130A_mr.drc` (0 vi phạm; deck ORFS báo 131 838 vì không áp luật vùng `areaid.ce`); LVS macro bằng KLayout chưa khớp (lỗi deck OpenRAM). Phát hiện: deck DRC ORFS đặt `FEOL = false` và gộp hình pin vào m3, nên bỏ sót m3.6 ở chân `rst` của baseline. **Người dùng chốt: SoC có macro thì bỏ qua DRC/LVS bên trong macro, chỉ kiểm thiết kế của mình** (DRC loại phần trong macro, LVS coi macro là hộp đen). Kế hoạch: bước `mem` + thư viện macro (thiếu thì sinh bằng OpenRAM, có rồi thì dùng lại), boot ROM nhỏ + firmware trong SRAM. Agent `--rounds 1` chạy thật 03/12/2026 (`agent-20261203-163818`, dừng giữa asic-r0 sau hơn 6 giờ route): sim-r1 nhận (firmware thêm 8 phép kiểm: trap, ngắt timer, CSR…; line 520 → 558, branch 517 → 619, ROM khoảng 7,5/8 KiB), fpga-r1 nhận (`power_opt_design` BRAM + directive: WNS 0,617 → 1,07 ns, P động −7,6 % so với r0); ROM logic to theo firmware làm route ASIC chậm (baseline 1,8 giờ). **Macro SRAM ở ASIC (03/12/2026, `flow/macro.py`, thử trong sandbox, chưa chạy trên cluster):** `asic.sram_macro` (litex-soc-mini: `sky130_sram_1kbyte_1rw1r_32x256_8`, thư viện `~/tools/sram_lib`) tách SRAM LiteX ra `rtl/<dut>_sram.v` (Sim/FPGA giữ bản hành vi), ASIC thay bằng wrapper gọi macro + `tapcell.tcl`/`pdn.tcl` riêng; `asic.drc_deck: precheck` chạy deck efabless `sky130A_mr.drc` (FEOL + BEOL) trên GDS đã chép hình pin top sang lớp vẽ (sửa m3.6 chân `rst`), bỏ vi phạm trong khung macro; LVS hộp đen: `blank_circuit` tên macro thường + viết hoa trước `align`, trước `compare` bỏ chân `VNB` của macro (ngắt ở subcircuit trước, không thì KLayout 0.28 crash), CDL hộp đen chỉ có chân LEF; GLS ASIC thêm model macro. Sandbox: Sim PASS cùng số chu kỳ, LVS GDS tổng hợp đúng thì khớp, chập net thì không (đảo hai net chỉ nối chân top thì vẫn khớp vì đồ thị tương đương). 04/12/2026 người dùng chốt: deck precheck chỉ cho SoC LiteX (mặc định khi `soc.framework: litex`, cả litex-soc), project khác giữ deck ORFS (khai báo precheck ở project khác báo lỗi). Baseline với macro chạy thật 04/12/2026 (`baseline-20261204-072513`): gen, Sim, FPGA OK (WNS 1,011 ns, LUT 1 297); ASIC floorplan có `CHIA_MACRO_PDN`, macro đặt được nhưng chỉ 11/106 chân khớp lưới track (`MPL-0002`), route quá 3,7 giờ ở 1 luồng (lỗi `NUM_CORES` ở trên). Chạy lại 8 luồng (`baseline-20261204-164703`): route 2,4 giờ, DRC/antenna 0, nhưng dừng ở `asic_finish` vì setup WS −0,018 ns (đường dBus → ROM logic, +1,10 ns sau global route, tụt sau detailed route do dây thật + diode antenna; ORFS không repair sau DRT); thêm `SETUP_SLACK_MARGIN = 2.0`, chưa chạy lại. **Boot từ SPI flash (04/12/2026, người dùng chốt, thử trong sandbox, chưa chạy trên cluster):** `soc.boot: spiflash`
  (LiteSPI 1x memory-mapped, model W25Q128JV, FAST READ; boot ROM `flow/kit/soc/boot/boot.S` 140 byte chép ảnh flash vào
  SRAM rồi nhảy; firmware link vào SRAM `linker_sram.ld`; ảnh `rtl/<dut>_flash.init`; testbench sinh có model SPI flash).
  `main.c` của kit tự định nghĩa `litex_startup_init`/`isr`: firmware 4,9 → 1,3 KiB (libbase kéo `printf`). litex-soc-mini:
  ROM 1 KiB, SRAM 4 KiB = 2 macro `sky130_sram_2kbyte_1rw1r_32x512_8` (`flow/macro.py` ghép bank; thư viện efabless chỉ có
  macro 32 bit 1 KiB và 2 KiB). Sandbox: Sim PASS 169 709 chu kỳ, cả với wrapper 2 macro + model OpenRAM; ảnh hỏng in
  `BOOT FAIL`. Ảnh flash không tính vào phần cứng (`hw_sha`): firmware mới không bắt FPGA/ASIC đo lại. **Baseline chạy
  thật 04/12/2026 (`baseline-20261204-201152`), `KẾT QUẢ: OK`, 51,5 phút (cũ 136):** Sim PASS 168 365 chu kỳ, FPGA WNS
  1,075 ns, P động SAIF 18,75 mW, GLS PASS; ASIC 2 macro (569 077 µm²), route 17 phút, DRC precheck sạch, LVS hộp đen khớp
  (30 phút, nay là bước dài nhất), setup WS 1,858 ns (tt + OCV 0,916), GLS ASIC PASS. Hai lỗi lộ ra trước đó: xvlog cấm
  dùng tên trước khai báo (testbench SPI), xsim không thấy `*_flash.init` (chép vào `xsim_pw/`). Ảnh layout
  (`render_gds.py`): toàn chip chỉ vẽ kim loại + via (FEOL của 120 nghìn filler phủ kín lõi thành một mảng xanh); thử
  trong sandbox với layout giả, chưa chạy trên cluster. Agent `--rounds 1` 04/12/2026 (`agent-20261204-214919`): cả 3
  vòng loại (firmware tràn SRAM 168 byte; FPGA directive `Explore` ra đúng checksum route cũ; ASIC die −20 % nhưng
  công suất +2 %). Sau đó: history giữ dòng lỗi linker, FPGA loại vòng trùng checksum, **luật đổi chác** `agent.tradeoff`
  (người dùng chốt: lợi lớn hơn nhiều so với hại thì nhận; mặc định lợi ≥ 5 × tổng hại, mỗi hại ≤ 5 %, áp cho FPGA/ASIC
  mọi project). Agent `--rounds 2` chạy thật 04/12/2026 (`agent-20261204-225539`, `KẾT QUẢ: OK`, 165 phút): nhận sim-r1, sim-r2 (branch 593 → 723), fpga-r1 (đổi chác: P động −4,7 %, WNS −0,9 % chu kỳ), asic-r1 (đổi chác), asic-r2 (die −35,4 % so với baseline, công suất +2,6 %). Lộ lỗi: `hw_sha` băm cả dòng `// Date :` LiteX ghi vào `.v`, nên asic-r0 đo lại 53 phút vô ích; sửa bỏ dòng này, ASIC không tính ảnh flash, FPGA tính (SAIF chạy firmware). Chưa chạy lại sau lần sửa. Báo cáo số liệu cho slide: `projects/litex-soc-mini/REPORT.md` (05/12/2026). Rà soát theo chuẩn thiết kế 05/12/2026 (thử trong sandbox, **chưa chạy trên cluster**): CRG riêng với bộ đồng bộ reset 2 flop (`chia_rst_sync.v`; CRG LiteX chỉ 1 flop có init = 1); testbench SoC trả lời `RX?` bằng `CHIA` (firmware kit thêm `uart_rx_test`) và reset SoC giữa chừng sau ký tự UART thứ 8; SAIF FPGA chạy tải cố định `soc/power_fw` (GLS chạy firmware test); SDC SoC false path `rst`/`serial_rx`/`serial_tx`; STA thêm corner ss/ff khi có `.lib` (`scripts/setup-sky130-corners.sh`, ciel; `LIB_FILES` ghép lại `.lib` macro); GLS ASIC mọi project chạy 5 kiểu giá trị đầu (toàn 0, toàn 1, 3 seed; `asic.gls_rand_seeds`); DRC precheck thêm check mật độ kim loại của efabless (`flow/kit/asic/met_min_ca_density.lydrc`). Đã kiểm: STA cũ đọc SPEF. Sandbox: Sim PASS 268 578 chu kỳ, GLS trên netlist Yosys sky130 PASS cả 5 kiểu, bỏ reset thì lần toàn 0 treo. Phải chạy lại baseline + agent. Baseline 05/12/2026 21:06 (chạy thật, 43,9 phút): mọi gate qua trừ STA ss_100C_1v60 setup −4,25 ns (100 MHz ở tt ≈ 70 MHz ở ss); hold đạt mọi corner. Người dùng chốt: ss chỉ báo cáo setup (`asic.sta_setup_report_only`, mặc định `ss_*`, mọi project), gate setup tt + OCV và ff, hold mọi corner. Chạy lại 05/12/2026: baseline `baseline-20261205-221405` **`KẾT QUẢ: OK`** (43,3 phút, trùng số), agent `--rounds 2` `agent-20261205-225807` **`KẾT QUẢ: OK`** (136,4 phút): sim-r1 nhận (branch 621 → 733), fpga-r1/r2 nhận (WNS 0,79 → 1,221 ns, P động SAIF −4,3 %), asic-r1/r2 nhận (die −39,3 %, công suất +1,9 %, ss setup −4,25 → −5,175 ns chỉ báo cáo). Lộ lỗi `hw_sha` bỏ sót dòng `Auto-Generated by LiteX on` (r0 đo lại 46 phút vô ích), đã sửa, chưa chạy lại. Số liệu: `REPORT.md` mục 9.
  **Board Arty A7-100T, phần A (06/12/2026, thử trong sandbox, chưa chạy trên cluster, chưa nạp board):** lệnh
  `python flow/run.py <project> board` (`flow/board.py`: gen + vỏ của kit `flow/kit/soc/board/arty_a7_100t/` trên khối
  vivado: `fpga_top.v` chỉ nối chân vì SoC tự kiểm qua UART, `STARTUPE2` cho SCK, `board.xdc`, bitstream, `.mcs` với ảnh
  firmware ở `soc.flash_offset`, GLS `tb_board.v` trên netlist sau route); `scripts/board_uart.py` nghe UART trên máy cắm
  board. litex-soc-mini: `flash_offset` 4 MiB, SCK 12,5 MHz (25 MHz không còn biên với trễ worst-case STARTUPE2 + flash),
  `max_cycles` 2 triệu, `fail_patterns` thêm `BOOT FA`; boot ROM đọc bỏ một word (AR 52626: 3 cạnh SCK đầu không ra
  chân). Sandbox: Sim PASS 365 830 chu kỳ; vỏ board với STARTUPE2 giả nuốt 3 cạnh PASS, bỏ lần đọc bỏ thì FAIL (trước khi
  thêm `BOOT FA`, reset giữa chừng của testbench che lỗi). Baseline chạy lại 06/12/2026 (`baseline-20261206-113426`,
  **`KẾT QUẢ: OK`**, 44,8 phút, chỉ STA tt + tt OCV; Sim 357 846 chu kỳ; `REPORT.md` mục 10). Lệnh `board` chạy thật 06/12/2026 (`board-20261206-122745`, **`KẾT QUẢ: OK`**: WNS 1,123 / WHS 0,024 ns, slack SPI ra 2,191 /
  vào 3,434 ns, bitstream nén 718 855 byte, `.mcs` có `fw.bin` ở 0x400000, GLS vỏ board PASS; `check_timing` báo
  `partial_input_delay` ở `qspi_dq1`, giải thích trong README project). Chưa nạp board; chờ đời board.
  **STA chỉ tt và tt + OCV (06/12/2026, người dùng chốt):** `asic.sta_lib_corners` mặc định `false`; ss/ff bật lại
  bằng `true` khi có yêu cầu (code ss chỉ báo cáo setup vẫn giữ).
  Chưa: `chipyard`.
  **Khối litex (01/12/2026, chạy thật: `litex_smoke.py --fpga` ra `KẾT QUẢ: OK`, sim tới `litex>` 8 s, bitstream Arty 1,9 phút, WNS 0,605 / WHS 0,047 ns):** LiteX ở `~/tools/litex` như công cụ khác (`scripts/setup-litex.sh`: venv từ
  Python của image + `litex_setup.py` tag 2026.08, SHA trong `litex_frozen.py`); image `chia-litex` (`docker/litex-ray.Dockerfile`
  = `chia-chisel-build` + Verilator 5.020 + GCC RISC-V apt) chỉ chứa công cụ; `chia-up-blocks.py --litex` mount
  `~/tools/litex` (cùng `--fpga` thì khối vivado mount chỉ đọc vì tcl LiteX trỏ vào đó); `examples/litex_smoke.py` (sim tới
  `litex>`, `--fpga` ra bitstream Arty). GCC RISC-V 10.2 của apt build được BIOS. Chưa nạp board. Chi tiết `docs/cluster-blocks.md` mục 6.
  **Từ 24/11/2026 chia 2 session trên nhánh `demo`:** session làm việc (củng cố demo ALU, sửa mọi thứ trừ `report/`) và
  session slide (chỉ sửa `projects/report/**`, chuyển từ `projects/demo-alu/report/` ngày 28/11/2026; brief ở `projects/report/REPORT.md`, 4 deck tiếng Anh `projects/report/guides/`).
  Báo cáo cũ `ProgressReport_22-11.pptx`, `Draft_22-11-2026.docx` đã xoá khỏi nhánh (còn trong lịch sử git).

## Việc tiếp theo (gợi ý)

1. (Xong 14/11/2026) `docs/reinstall.md` chạy hết trên Chipyard 1.15.0.
2. (Xong 14/11/2026) FireMarshal bước 9 (`--privileged`), flow `fpga/` ra bitstream Arty A7-100T (tay và qua job CHIA).
3. Mở project mới theo **Quy ước nhánh**, dùng cluster theo khối (`docs/cluster-blocks.md`), config kế thừa
   `chipyard.MinimalSoCConfig` (nền mặc định cho mọi project).
4. Chuyển `project/ascon-secureboot`, `project/rocket-fmax` sang Chipyard 1.15.0 khi quay lại.
5. Chạy thử `examples/rtl_agent_loop.py` (đang trỏ `/home/ray/chipyard` của image; muốn dùng Chipyard trên host thì
   đổi sang `~/tools/chipyard` và resource `chipyard` của cluster theo khối).
6. `litex-soc-mini` lên board Arty A7-100T: chạy lại baseline, chạy lệnh `board` trên cluster, rồi nạp + `board_uart.py` khi có board (cần đời board, udev, `dialout`).
7. Khi có máy thứ hai: làm theo `docs/usage-remote.md`, kiểm chứng `cluster-lan.yaml`.
