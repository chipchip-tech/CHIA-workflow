# Cài đặt: từ máy trắng tới cluster chạy được flow

Làm lần lượt từ bước 1 tới bước 10. Mỗi bước có dòng **Xong khi** để biết đã qua. Làm cùng Claude Code thì gửi đuôi
kết quả của mỗi bước trước khi sang bước sau. Gặp lỗi thì tra [troubleshooting.md](troubleshooting.md).

Tài liệu dựa trên docs chính thức của [CHIA](https://github.com/ucb-bar/chia) (thư mục `docs/`, cũng là
<https://docs.chialoops.ai/en/latest/>), paper [arXiv:2606.27350](https://arxiv.org/abs/2606.27350) và những gì đã chạy
thật trên Bazzite.

**Trạng thái:** đã chạy thật trên Bazzite (`bazzite-dx-nvidia`): bước 1–4 lần đầu (10/2026), bước 3–6 và 10 khi cài lại
từ đầu (14/11/2026), bước 7 LiteX (01/12/2026), cluster không Chipyard (khối `sim` chạy image `chia-litex`) từ 08/12/2026.
Bước 8 (Vivado) cài tay trước đó, các lệnh ở đây chỉ ghi lại bố cục. Distro Linux khác chưa thử: chỗ nào riêng cho
Bazzite đều ghi rõ. Từ 19/12/2026 repo bỏ Chipyard (người dùng chốt): bước dựng Chipyard và Hello World của CHIA (cần
Chipyard) đã xoá, bản cũ trong lịch sử git; bước 5 chỉ còn kiểm CHIA bằng một cluster nhỏ.

## Máy cần gì

Mỗi khối công cụ (Verilator, Vivado, ORFS, LiteX, Claude Code) là một Docker container nối vào Ray head trên
máy thật. Driver Python của flow chạy trên head. Vì vậy máy thật chỉ cần:

| Thành phần | Vai trò |
|---|---|
| Docker rootful (lệnh `docker`) | CHIA luôn gọi `docker pull/run/exec` qua SSH (`engine` cố định là `"docker"`, không hỗ trợ Podman) |
| SSH server + key, không mật khẩu | `chia up` SSH vào chính `head_ip`, kể cả khi chỉ có 1 máy |
| conda + Python **3.10.19** | Env `chia_env` chứa `chialoops` 2.0.1 và Ray 2.54.0; phải khớp tới bản vá với Python trong container |
| `rsync`, `git` | `chia job submit` rsync thư mục làm việc lên cluster |

Cấu hình: x86_64, nên ≥ 32 GB RAM (23 GB vẫn chạy được, `check-bazzite-env.sh` chỉ cảnh báo), ≥ 150 GB trống cho image
và công cụ.

Mọi công cụ nằm trên host ở `~/tools` và được mount vào container, nên sửa tay bằng editor được:

```
~/tools/
├── OpenROAD-flow-scripts/    ORFS chép từ image chia-orfs (bước 6)
├── litex/                    LiteX + venv .venv (bước 7)
└── Xilinx/2025.1/            Vivado (bước 8)
```

## 1. Docker

**Bazzite:** hệ immutable (Fedora Atomic), `/usr` chỉ đọc, `$HOME` (`/var/home/<user>`) và `/var` ghi được. Chuyển sang
[bazzite-dx](https://github.com/ublue-os/bazzite-dx) để có `docker-ce`. Chọn đúng biến thể đang dùng, đừng đổi giữa KDE
và GNOME bằng rebase:

```bash
brh rebase bazzite-dx-nvidia:stable
```

(Các biến thể khác: `bazzite-dx:stable` cho KDE, `bazzite-dx-gnome:stable`, `bazzite-dx-nvidia-gnome:stable`. Máy chưa
có `brh` thì `rpm-ostree rebase ostree-image-signed:docker://ghcr.io/ublue-os/bazzite-dx:stable`.) Reboot, rồi thêm user
vào group `docker` và reboot lần nữa:

```bash
ujust dx-group
```

Quay lại bản cũ: `rpm-ostree rollback`, hoặc chọn deployment cũ ở menu boot.

**Distro khác:** cài Docker Engine theo hướng dẫn của Docker, thêm user vào group `docker` (`sudo usermod -aG docker
$USER`), đăng nhập lại.

```bash
docker run --rm hello-world
```

**Xong khi:** `hello-world` chạy không cần `sudo`.

## 2. SSH, linger, `.bashrc`

`chia up` SSH (kèm `-A`) tới `head_ip`, kể cả khi đó là chính máy bạn:

```bash
sudo systemctl enable --now sshd
```

```bash
ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519 && cat ~/.ssh/id_ed25519.pub >> ~/.ssh/authorized_keys && chmod 700 ~/.ssh && chmod 600 ~/.ssh/authorized_keys
```

```bash
eval "$(ssh-agent -s)" && ssh-add ~/.ssh/id_ed25519
```

systemd-logind tắt mọi tiến trình của một phiên SSH khi phiên đóng, kể cả Ray head do `chia up` bật. Cho phép tiến trình
của user sống tiếp (một lần):

```bash
loginctl enable-linger $USER
```

Các config cluster trong repo đã chạy Ray head trong `systemd-run --user --scope`; cần thêm linger ở trên.

CHIA chạy lệnh qua `bash --login -c` và `source ~/.bashrc`. Nếu `~/.bashrc` có đoạn `case $- in *i*) ;; *) return;;
esac` (thoát sớm khi không tương tác) thì xoá nó, hoặc chuyển khối `conda initialize` lên trước. `.bashrc` mặc định
của Bazzite không có đoạn này:

```bash
grep -n 'case \$- in' ~/.bashrc || echo "OK, không có"
```

```bash
ssh $USER@$(hostname -I | awk '{print $1}') 'bash --login -c "command -v docker && docker ps"'
```

**Xong khi:** lệnh SSH cuối không hỏi mật khẩu và in đường dẫn `docker`.

## 3. Conda và `chia_env`

Cài conda vào `$HOME`, không cài vào `/usr` hay trong distrobox: `chia up` SSH vào máy thật nên phải thấy `conda`.

```bash
cd ~ && curl -LO "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-x86_64.sh" && bash Miniforge3-Linux-x86_64.sh -b -p ~/miniforge3 && ~/miniforge3/bin/conda init bash
```

Mở terminal mới, rồi tạo env. `PYTHONNOUSERSITE=1` để pip không lấy gói từ `~/.local` (từng gây lỗi `anyio`/`httpx`):

```bash
conda create -n chia_env python=3.10.19 -y
```

```bash
conda env config vars set PYTHONNOUSERSITE=1 -n chia_env
```

```bash
conda activate chia_env && pip install chialoops==2.0.1
```

```bash
python -V; ray --version; python -c "import site; print(site.ENABLE_USER_SITE)"; chia --help | head -3
```

**Xong khi:** `Python 3.10.19`, `ray, version 2.54.0`, `False`, và `chia --help` chạy được.

## 4. Clone repo và kiểm môi trường

```bash
git clone https://github.com/chipchip-tech/CHIA-workflow.git ~/CHIA-workflow
```

```bash
cd ~/CHIA-workflow && scripts/check-bazzite-env.sh
```

Script chỉ đọc: kiểm docker, linger, sshd, SSH không mật khẩu, conda, `chia_env`, phiên bản Python/Ray, `rsync`, dung
lượng `/var`. Tên có "bazzite" nhưng các mục kiểm dùng được trên distro khác.

**Xong khi:** pass hết (WARN về RAM là bình thường).

## 5. Image CHIA và kiểm CHIA

Pull trước các image lớn để dễ theo dõi (`chia up` cũng tự pull). `chia-chisel-build` là image nền của khối `vivado` và
của image `chia-litex` (bước 7), không dùng Chipyard trong đó:

```bash
docker pull ghcr.io/ucb-bar/chia-chisel-build:latest && docker pull ghcr.io/ucb-bar/chia-verilator-run:latest && docker pull ghcr.io/ucb-bar/chia-claude-code:latest && docker pull ghcr.io/ucb-bar/chia-opencode:latest
```

Bật cluster nhỏ `configs/cluster-local.yaml` (Verilator + OpenCode) để chắc Docker, SSH, Ray và CHIA chạy được trước khi
dựng công cụ; bỏ qua được:

```bash
cd ~/CHIA-workflow && conda activate chia_env && export THIS_MACHINE=$(hostname -I | awk '{print $1}') && chia up configs/cluster-local.yaml -y && ray status
```

```bash
chia down ~/CHIA-workflow/configs/cluster-local.yaml -y
```

**Xong khi:** `ray status` thấy 3 node (head, verilator, opencode) với resource `verilator_run` và `opencode_creds`.

Viết loop CHIA của riêng mình: [chia-api.md](chia-api.md).

## 6. OpenROAD-flow-scripts (khối asic)

```bash
cd ~/CHIA-workflow && docker build -t chia-orfs:latest -f docker/orfs-ray.Dockerfile docker
```

Image cài Ray 2.54.0 và `chialoops` 2.0.1 lên `openroad/orfs`. `openroad/orfs` dùng Python 3.14 nên Ray chạy trong một
Python 3.10.19 riêng ở `/opt/raypy`; `python3` của image giữ nguyên cho script ORFS.

```bash
cd ~/CHIA-workflow && scripts/setup-orfs.sh --verify
```

Script `docker cp` `/OpenROAD-flow-scripts` của image ra `~/tools/OpenROAD-flow-scripts` (chép từ image để script khớp
đúng bản OpenROAD/Yosys đã build), rồi `git init` thư mục `flow/` để theo dõi sửa tay. Khối asic mount thư mục này đè lên
`/OpenROAD-flow-scripts` và chạy bằng UID của host.

**Xong khi:** `VERIFY_OK` (flow mẫu `nangate45/gcd`).

Corner STA ss/ff của sky130 (mặc định tắt, `asic.sta_lib_corners: true` mới cần) tải bằng
`scripts/setup-sky130-corners.sh`; chưa chạy thử trên máy thật.

## 7. LiteX (khối litex, và image của khối sim)

Image `chia-litex` **bắt buộc** kể cả khi không làm SoC LiteX: khối `sim` (lint, build sim, GLS ASIC của flow) chạy
Verilator của image này. Image chỉ chứa công cụ hệ thống, LiteX nằm trên host ở `~/tools/litex`. Build image (10–20 phút, phần lớn là compile
Verilator 5.020; dựng FROM `chia-chisel-build` nên Ray và Python khớp head; thêm `gcc-riscv64-unknown-elf` của apt):

```bash
cd ~/CHIA-workflow && docker build -t chia-litex:latest -f docker/litex-ray.Dockerfile docker
```

Dựng LiteX (3–5 phút, 1 GB; cần mạng tới `github.com` và `git.m-labs.hk`):

```bash
cd ~/CHIA-workflow && scripts/setup-litex.sh --verify
```

Script tạo venv `~/tools/litex/.venv` từ Python của image, chạy `litex_setup.py --init --install --config=standard
--tag=2026.08`, ghi SHA từng repo vào `litex_frozen.py`. Đổi bản: `--tag`. Dựng lại: xoá `~/tools/litex` rồi chạy lại.

**Xong khi:** `VERIFY_OK` (`litex_sim` VexRiscv tới dấu nhắc BIOS `litex>`).

**Thêm CPU ngoài cấu hình `standard`** (tuỳ chọn; `standard` không có PicoRV32, Ibex, CV32E40P, Rocket...; danh sách có
sẵn ở `flow/README.md` mục SoC). Clone gói `pythondata-cpu-<tên>` rồi cài vào venv **trong container** `chia-litex`
(venv dựng bằng Python của image, `pip` của venv không chạy trên host: `bad interpreter`). Ví dụ PicoRV32 (chạy thật trên
máy head 13/12/2026, SHA `f41d93dc42195872548b359d1fbb4594d25d7211`):

```bash
cd ~/tools/litex && git clone https://github.com/litex-hub/pythondata-cpu-picorv32
```

```bash
D=$(realpath ~/tools/litex) && docker run --rm -i --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$D:$D:z" -w "$D" chia-litex:latest bash -c '. .venv/bin/activate && python -m pip install -e pythondata-cpu-picorv32 && python -c "import pythondata_cpu_picorv32; print(\"PICORV32_OK\")"'
```

Xong khi in `PICORV32_OK` (nhiều cảnh báo `BuildBackendWarning` của setuptools là bình thường). Ghi SHA:
`git -C ~/tools/litex/pythondata-cpu-picorv32 rev-parse HEAD`. Cluster đang chạy thì tắt rồi bật lại để khối litex
nạp gói mới.

## 8. Vivado (khối vivado)

Cài Vivado bằng trình cài của AMD (cần tài khoản AMD), bản **2025.1**, có thiết bị Artix-7, vào `~/tools/Xilinx`. Bố
cục từ 2025.1 là `~/tools/Xilinx/2025.1/Vivado/settings64.sh`. `settings64.sh` ghi cứng đường dẫn lúc cài, nên khối
vivado mount Xilinx đúng đường dẫn thật (`chia-up-blocks.py` tự lo). Cài chỗ khác thì đặt `XILINX_DIR`, bản khác thì
`VIVADO_VERSION`.

```bash
source ~/tools/Xilinx/2025.1/Vivado/settings64.sh && vivado -version | head -1
```

`flow/` và LiteX chỉ dùng part (`xc7a100tcsg324-1`), không cần board file Digilent.

Nạp board thật cần thêm quyền cổng USB: [`flow/README.md`](../flow/README.md) mục Board.

**Xong khi:** in `vivado v2025.1`.

## 9. Claude Code (khối claude)

Agent của flow chạy Claude Code trong container `chia-claude-code`; credentials nằm trên host và được mount vào.

```bash
curl -fsSL https://claude.ai/install.sh | bash
```

```bash
claude
```

Đăng nhập một lần để tạo `~/.claude`, thoát, rồi chép file cấu hình vào chỗ container đọc:

```bash
cp ~/.claude.json ~/.claude/.claude.json
```

**Xong khi:** có `~/.claude/.claude.json` (`chia-up-blocks.py` kiểm file này; không dùng agent thì bật cluster với
`--no-claude`).

## 10. Bật cluster đủ khối và kiểm tra

```bash
cd ~/CHIA-workflow && conda activate chia_env && python scripts/chia-up-blocks.py --fpga --asic --litex
```

```bash
cd ~/CHIA-workflow/examples && chia job submit --working-dir . -- python blocks_smoke.py
```

```bash
cd ~/CHIA-workflow/examples && chia job submit --working-dir . -- python litex_smoke.py --fpga
```

Ý nghĩa từng khối, tuỳ chọn và biến môi trường: [cluster-blocks.md](cluster-blocks.md).
Tắt (luôn dùng lệnh này, đừng gọi thẳng `chia down`):

```bash
cd ~/CHIA-workflow && python scripts/chia-up-blocks.py --down
```

**Xong khi:** `blocks_smoke.py` in `[sim]` có đường dẫn `verilator` và `Verilator 5.020`, `vivado v2025.1`, `KẾT QUẢ:
OK`; `litex_smoke.py` in `KẾT QUẢ: OK`.

Tiếp theo: chạy ví dụ [`projects/demo-alu`](../projects/demo-alu/README.md), hoặc đưa khối RTL của mình vào
[`flow/`](../flow/README.md).

---

## Phụ lục A. Cài lại từ đầu

Dùng khi muốn xoá mọi thứ CHIA đã dựng rồi làm lại từ bước 3. Giữ: Vivado, `~/.claude`, Miniforge, docker, sshd, linger,
`.bashrc`, khoá SSH, image `ghcr.io/ucb-bar/chia-*`.

**Kiểm kê trước (chỉ đọc).** Thư mục trong `~/tools` là nơi sửa tay, nên xem có commit hay thay đổi chỉ nằm ở đó không
(kể cả trong submodule):

```bash
docker ps -a --format '{{.Names}}\t{{.Image}}\t{{.Status}}'; conda env list; du -sh ~/tools/* ~/chia_cache 2>&1; df -h /var
```

```bash
for r in ~/tools/OpenROAD-flow-scripts/flow; do echo "== $r"; git -C $r status --short | head; git -C $r log --oneline --branches --not --remotes | head; done
```

Có thứ cần giữ thì lưu vào `~/archive` trước (`git bundle` cho commit cục bộ, `cp -a` cho kết quả sinh ra).

**Dừng cluster và container sót** (liệt kê trước, chỉ xoá khi đúng là của CHIA):

```bash
cd ~/CHIA-workflow && conda activate chia_env && python scripts/chia-up-blocks.py --down
```

```bash
docker ps -a --format '{{.Names}}' | grep -E '^chia-'
```

```bash
docker ps -a --format '{{.Names}}' | grep -E '^chia-' | xargs -r docker rm -f; ray stop
```

**Xoá (không hoàn tác được):**

```bash
conda deactivate; conda env remove -n chia_env -y
```

```bash
rm -rf ~/tools/OpenROAD-flow-scripts ~/tools/litex
```

```bash
docker rmi chia-orfs:latest chia-litex:latest
```

```bash
mkdir -p ~/archive && mv ~/CHIA-workflow ~/archive/CHIA-workflow-$(date +%Y%m%d)
```

Rồi làm lại từ bước 3. Lần cài lại 14/11/2026 đã chạy đủ các bước này (lúc đó còn Chipyard). Máy đã dựng Chipyard
trước 19/12/2026 có thể xoá `~/tools/chipyard` và `~/chia_cache` (cache JVM của sbt): repo không còn dùng.

## Phụ lục B. Tuỳ chọn khác

- **Phát triển chính CHIA** (bản editable): `git clone --recurse-submodules https://github.com/ucb-bar/chia.git
  ~/work/chia && pip install -e ~/work/chia`.
- **Agent khác:** mỗi agent một container. Gemini qua Antigravity đã có trong flow (`flow/README.md` mục "Agent
  Gemini"). Vertex: cài `gcloud` vào
  `$HOME`, `gcloud auth application-default login`, mount `~/.config/gcloud` theo `docs/user_guides/google_auth.rst` của
  CHIA. GitHub: `export GITHUB_TOKEN=...`.
- **GPU** (`chia-vllm`, `chia-ollama`): Bazzite dùng biến thể `-nvidia`; kiểm bằng
  `docker run --rm --gpus all nvidia/cuda:12.4.1-base-ubuntu22.04 nvidia-smi`.
- **Nhiều máy:** [multi-machine.md](multi-machine.md) (chưa kiểm chứng).
