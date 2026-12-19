# Lỗi đã gặp và cách sửa

Tra theo giai đoạn. Mọi dòng ở đây đã gặp thật trên máy (trừ mục 4, cluster nhiều máy, chưa kiểm chứng, và dòng ghi
"chưa gặp"). Lỗi khi dựng Chipyard (repo bỏ Chipyard từ 19/12/2026) nằm trong lịch sử git của file này. Lỗi khi chạy `flow/` (Sim FAIL, lint, GLS, timing): [flow/README.md](../flow/README.md) mục "Khi bị chặn".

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

## 2. Bật và tắt cluster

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

## 3. Job, loop CHIA và agent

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
| FPGA dừng `SAIF khớp 35.0 % net (cần >= 50 %)`; `report_switching_activity` cho nhiều net `(D)` tên có ngoặc giữa (`acc_reg[11]_i_12_n_6`) | xsim ghi tên escaped thành `\\acc_reg\[11\]_i_12_n_6\ `, `read_saif` không ghép. Kit `power_saif*.tcl` tự đổi tên từ 19/12/2026 (`xsim_pw/act_fix.saif`; `cnn-core`: 752 → 2 076/2 171). Kiểm tay: mở `out/post_route.dcp`, `read_saif`, `report_switching_activity -file x.rpt [get_nets -hier -top_net_of_hierarchical_group]`, đếm `(S)`/`(D)` |
| Build bị kill giữa chừng, máy đơ | Hết RAM: giảm số job `make`, giới hạn RAM container (`ASIC_MEM`) |

## 4. Cluster nhiều máy (chưa kiểm chứng)

Viết từ docs và mã nguồn CHIA, chưa có máy thứ hai để thử. Xem [multi-machine.md](multi-machine.md).

| Triệu chứng | Nguyên nhân / cách sửa |
|---|---|
| `chia up` treo ở `Waiting for SSH to worker <REMOTE_IP>` | Chưa `ssh-copy-id`, `ssh-agent` chưa có key, sai `REMOTE_USER`, hoặc sshd trên remote chưa bật |
| Worker remote báo `Failed to connect to GCS at <HEAD_IP>:6379` | Firewall head chặn remote, hoặc `HEAD_IP` là IP remote không tới được (ví dụ IP Docker bridge) |
| Node remote lúc có lúc không, task treo khi lấy kết quả | Thiếu chiều head → remote: mở firewall trên remote cho IP head |
| Agent không kết nối được `http://<ip>:8000/...` | Firewall chặn cổng tool server giữa hai máy |
| LLM sửa RTL nhưng bản build không đổi | Tool và build chạy ở hai container khác nhau: ghim bằng resource riêng theo máy, hoặc dùng thư mục chung |
| Dữ liệu chuyển chậm qua Tailscale | Ghim build và simulate trên cùng máy |
