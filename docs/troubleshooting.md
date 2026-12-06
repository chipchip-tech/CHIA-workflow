# Lỗi đã gặp và cách sửa

Tra theo giai đoạn. Mọi dòng ở đây đã gặp thật trên máy (trừ mục 5, cluster nhiều máy, chưa kiểm chứng, và dòng ghi
"chưa gặp"). Lỗi khi chạy `flow/` (Sim FAIL, lint, GLS, timing): [flow/README.md](../flow/README.md) mục "Khi bị chặn".

## 1. Cài máy (Docker, SSH, conda)

| Triệu chứng | Nguyên nhân / cách sửa |
|---|---|
| `'docker' not found in login-shell PATH` | Docker chưa cài (Bazzite: chưa rebase sang bazzite-dx), hoặc `docker` chỉ có trong PATH của shell tương tác |
| `permission denied ... docker.sock` | User chưa vào group `docker` (`ujust dx-group` trên Bazzite), hoặc chưa đăng nhập lại |
| `chia up` hỏi mật khẩu hoặc treo ở SSH | Chưa thêm key vào `authorized_keys`, `ssh-agent` chưa có key, hoặc `sshd` chưa bật ([install.md](install.md) bước 2) |
| Worker không join cluster, không báo lỗi | Python/Ray trên head lệch với container: cần Python **3.10.19** (khớp tới bản vá) và Ray 2.54.0 |
| pip cài nhầm `anyio`/`httpx` cũ, import lỗi | pip lấy gói từ `~/.local`: `conda env config vars set PYTHONNOUSERSITE=1 -n chia_env` |
| `Permission denied` trong file mount (`-v`) | SELinux: thêm `:z` vào mount |
| Pull image timeout | Tăng `pull_timeout`, hoặc `docker pull` trước ([install.md](install.md) bước 5) |

## 2. Dựng Chipyard (`scripts/setup-chipyard.sh`)

Script dừng ở bước hỏng và in lệnh chạy tiếp; hỏng ở bước 1 thì phải xoá `.conda-lock-env`, `.conda-env` trước (script in
sẵn lệnh). Hỏng ở bước 6–9 (FireSim/FireMarshal) xem [install.md](install.md) bước 6.

| Triệu chứng | Nguyên nhân / cách sửa |
|---|---|
| Bước 1: `CondaHTTPError: HTTP 000 CONNECTION FAILED` | Mạng, không phải Chipyard. Script đã cho conda thử lại 10 lần; kiểm `curl -sI https://conda.anaconda.org/conda-forge/ \| head -1`, rồi chạy đúng hai lệnh script in ra. Cache gói conda nằm trong container tạm nên lần chạy lại tải lại từ đầu |
| Bước 1 *(chưa gặp, có thể gặp)*: `import sre_parse` | `build-setup.sh` 1.15.0 tạo env conda-lock không ghim Python; conda-forge có thể kéo Python ≥ 3.13. Thêm `"python<3.13"` vào dòng `conda create -y -p "$CONDA_LOCK_ENV_PATH" ...` trong `scripts/build-setup.sh` của Chipyard, xoá `.conda-lock-env`, `.conda-env` rồi chạy lại |
| Bước 2: `could not read Username for 'https://github.com'` khi clone `ibm/rocc-software` | Repo IBM đã bị xoá, Gemmini vẫn trỏ tới. Script tự trỏ sang bản sao `ucb-bar/rocc-software`; chạy lại đúng lệnh script in ra. Dòng `submodule_name: unbound variable` sau đó là lỗi phụ, bỏ qua |
| Script từ chối chạy, in ID container | Đang có container khác dựng cùng thư mục. `docker stop <ID>`; container của script trước 14/11/2026 không có nhãn, tìm bằng `docker ps --filter ancestor=ghcr.io/ucb-bar/chia-chisel-build:latest` |
| Sau khi dừng giữa bước 6: `fatal: Unable to find current revision in submodule path '<p>'` | Submodule FireSim tải dở. Xoá `.git/modules/sims/firesim/modules/<p>` và thư mục `sims/firesim/<p>`, rồi chạy lại |
| Sau khi dừng giữa bước 6: bước 7 lỗi `object cde is not a member of package org.chipsalliance` | Submodule đã clone nhưng chưa checkout (thư mục chỉ có `.git`). Dò và gỡ, xem lệnh dưới bảng |
| Bước 9: `sudo mount -o loop .../br-base.img ...` returned non-zero | FireMarshal cần root và thiết bị loop. Chạy riêng bước 8–9 với `--privileged` ([install.md](install.md) bước 6) |
| Bước 9 với `--privileged` vẫn `failed to setup loop device` | Host chưa từng dùng loop nên `/dev/loop0` tạo sau khi container khởi động. Script nay tự `mknod` loop0–7 |
| `CondaError: Run 'conda init'` | `env.sh` gọi `conda activate` khi conda chưa nạp: `source /home/ray/anaconda3/etc/profile.d/conda.sh` trước |
| `Not a conda environment: /var/home/.../.conda-env` | Bazzite: `/home` là symlink tới `/var/home`; Chipyard dựng theo đường dẫn thật. Mount bằng `$(realpath ~/tools/chipyard)` (`chia-up-blocks.py` đã làm) |
| Build đứng ở `make` hàng chục phút, `java` gần 0 % CPU, file `.part` trong `~/.cache/coursier` không lớn thêm | Coursier không có read timeout, một kết nối TCP tới Maven Central chết giữa chừng. Xem mục dưới bảng |

Submodule FireSim chưa checkout, dò rồi gỡ từng đường dẫn in ra (thay `sim/cde`):

```bash
cd ~/tools/chipyard/sims/firesim && git submodule foreach --recursive --quiet '[ -n "$(ls -A | grep -vx .git)" ] || echo "RỖNG: $displaypath"'
```

```bash
cd ~/tools/chipyard/sims/firesim && p=sim/cde && git -C "$p" reset -q --hard HEAD && git -C "$p" submodule update --init --recursive
```

Coursier treo: template cluster đã mount `JVM_CACHE` (mặc định `~/chia_cache/jvm`) vào cache coursier/sbt/ivy và đặt
`JAVA_TOOL_OPTIONS` timeout (connect 30 s, read 120 s); kiểm chứng 13/11/2026 không còn treo. Nếu vẫn gặp, cắt socket
của java từ host (container chạy `--net=host`), coursier sẽ thử lại:

```bash
sudo ss -tnp state established '( dport = :443 )' | grep java
```

```bash
sudo ss -K state established dst '[::ffff:104.18.19.12]' dport = :443
```

(thay IP bằng IP thấy ở lệnh đầu).

## 3. Bật và tắt cluster

| Triệu chứng | Nguyên nhân / cách sửa |
|---|---|
| `Head node ready` nhưng worker báo `Failed to connect to GCS at <IP>:6379` | systemd-logind tắt Ray head khi phiên SSH của `chia up` đóng. `loginctl enable-linger $USER` một lần; config trong repo đã chạy head trong `systemd-run --user --scope` |
| `expected ',' or ']', but got '{'` khi `chia up` | `compatible_ips: [${THIS_MACHINE}]` thiếu dấu nháy: viết `["${THIS_MACHINE}"]` |
| Ray head hỏi câu tương tác hoặc lấy sai IP | Thêm `--node-ip-address=<IP> --disable-usage-stats` vào lệnh khởi động head (config trong repo đã có; chế độ `tailnet:` thì CHIA tự thêm, không được thêm tay) |
| Port 6379/8265/8000 bị chiếm | Mỗi máy chỉ chạy được **một** head (`cluster_name: default`). Tắt cluster cũ trước |
| Worker có `RISCV=None`, `Did not find Verilator in PATH` | Ghi `env.sh` vào `~/.profile` vô ích (shell chạy `ray start` đã đọc trước). `source env.sh` trong `worker_setup_commands`; CHIA không thay `${VAR}` ở đó nên `chia-up-blocks.py` tự thay |
| `chia up --asic`: `Version mismatch ... Python: 3.10.22` | Ray so cả bản vá Python với head (3.10.19). Dockerfile đã ghim `python=3.10.19` |
| Build `chia-orfs` lỗi `AssertionError: Python (3, 14)` | `openroad/orfs` dùng Python 3.14; Dockerfile cài Python 3.10 riêng ở `/opt/raypy` cho Ray |
| Khối vivado in `Vivado v2024.2` dù host là 2025.1 | Image có sẵn `/usr/local/bin/vivado`; template đặt `Vivado/bin` của host lên đầu PATH |
| `settings64.sh: ... .settings64-Vitis_for_HLS.sh: No such file` | `settings64.sh` ghi cứng đường dẫn thật lúc cài: mount Xilinx đúng đường dẫn thật (`XILINX_DIR`, `chia-up-blocks.py` dùng `realpath`) |
| Vivado sập ngay sau `Routing Is Done` (`realloc(): invalid old size`, stack qua `libudev`) | Container chạy tay thiếu `--net=host` (bước kiểm license). Container của CHIA luôn có |
| `chia down`: `Head:` trống, mọi khối báo `scoped ray stop ... (is psutil available ...)`, không gỡ được gì | Shell không có `THIS_MACHINE`. Dùng `python scripts/chia-up-blocks.py --down` |
| `chia down`: container asic không bị xoá, báo `psutil` | Image ORFS thiếu `psutil` cho `python3` của nó; Dockerfile đã cài (build lại image cũ) |
| Container không có mount mới sau khi đổi config | `chia up` dùng lại container cũ đang chạy: `--down` rồi bật lại |
| `docker: command not found` | Đang ở trong container: `exit` ra host |

## 4. Job, loop CHIA và agent

| Triệu chứng | Nguyên nhân / cách sửa |
|---|---|
| `No available node types can fulfill resource request {'xxx': ...}` | Không container nào quảng bá resource `xxx`: bật khối đó (`--fpga`, `--asic`, `--litex`) hoặc thêm node type rồi `chia up --add` |
| Task treo ở PENDING, `chia status` cho thấy resource đã dùng hết | Một `ChiaTool` chưa `stop()` vẫn giữ slot, hoặc job cũ vẫn chạy (`chia job list`) |
| Job vẫn chạy sau `Ctrl+C`; `chia job logs -f` ngắt mà job vẫn chạy | Đúng thiết kế. Dừng bằng `chia job stop <id>` |
| `Timeout on attempt 1/3` ở LLM | `timeout_seconds` mặc định 600 giây mỗi lượt mà agent tự build. Tăng `timeout_seconds`, hoặc dặn agent không build |
| Lệnh agent bị cắt ngang sau 120 giây | `BashTool(timeout_seconds=...)`, hoặc `AsyncBashTool` |
| `FileNotFoundError` cho file vừa tạo ở node trước | Hai node chạy ở hai container: truyền bytes/str, hoặc ghi vào `WORK_DIR` (mount chung mọi khối) |
| `'_ProfiledResult' object has no attribute ...` | Bật profiler mà truyền thẳng ObjectRef sang task khác: `get()` rồi truyền giá trị |
| Đọc cache ra lỗi import dataclass | Actor cache lưu bằng pickle: luôn `chia job submit --working-dir .` từ đúng thư mục project |
| Lệnh hỏng giữa chuỗi `a && b && c` trong `worker_setup_commands` mà không dừng | Script worker chạy `set -e` nhưng `&&` che lỗi: dùng `;` hoặc kiểm bằng probe |
| Công cụ tự dò số lõi chỉ chạy 1 luồng | Ray đặt `OMP_NUM_THREADS=1`, GNU `nproc` tôn trọng biến này. Truyền số luồng rõ ràng (`flow/` đã làm cho ORFS) |
| Build bị kill giữa chừng, máy đơ | Hết RAM: giảm số job `make`, giới hạn RAM container (`ASIC_MEM`) |

## 5. Cluster nhiều máy (chưa kiểm chứng)

Viết từ docs và mã nguồn CHIA, chưa có máy thứ hai để thử. Xem [multi-machine.md](multi-machine.md).

| Triệu chứng | Nguyên nhân / cách sửa |
|---|---|
| `chia up` treo ở `Waiting for SSH to worker <REMOTE_IP>` | Chưa `ssh-copy-id`, `ssh-agent` chưa có key, sai `REMOTE_USER`, hoặc sshd trên remote chưa bật |
| Worker remote báo `Failed to connect to GCS at <HEAD_IP>:6379` | Firewall head chặn remote, hoặc `HEAD_IP` là IP remote không tới được (ví dụ IP Docker bridge) |
| Node remote lúc có lúc không, task treo khi lấy kết quả | Thiếu chiều head → remote: mở firewall trên remote cho IP head |
| Agent không kết nối được `http://<ip>:8000/...` | Firewall chặn cổng tool server giữa hai máy |
| LLM sửa RTL nhưng bản build không đổi | Tool và build chạy ở hai container chipyard khác nhau: ghim bằng resource riêng |
| Dữ liệu chuyển chậm qua Tailscale | Ghim build và simulate trên cùng máy |
