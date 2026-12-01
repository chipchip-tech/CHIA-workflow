#!/usr/bin/env bash
# Dựng LiteX trên host (mặc định ~/tools/litex) để khối `litex` (và khối vivado, chỉ đọc) mount vào, giống Chipyard và ORFS.
#
# Chạy trong container của image chia-litex (bằng UID của host, nên file trên host sửa/xoá được):
#   1. venv `<LITEX_DIR>/.venv` tạo từ Python của image (/home/ray/anaconda3, cùng Python với Ray worker), + meson, ninja
#      (LiteX build picolibc của BIOS bằng meson);
#   2. quy trình chính thức của LiteX: litex_setup.py --init --install --config=standard --tag=<TAG> (clone các repo vào
#      <LITEX_DIR>, cài editable vào venv). Repo có tag (litex, litedram, litex-boards...) đứng ở tag; repo pythondata-*
#      lấy HEAD lúc chạy. litex_setup.py tự cập nhật chính nó và danh sách repo từ nhánh master (hành vi của script gốc);
#   3. litex_setup.py --freeze ghi SHA thật của từng repo vào <LITEX_DIR>/litex_frozen.py.
#
# Cách dùng (sau khi build image: docker build -t chia-litex:latest -f docker/litex-ray.Dockerfile docker):
#   scripts/setup-litex.sh [--verify] [--tag 2026.08] [LITEX_DIR]
#     LITEX_DIR  mặc định $LITEX_DIR, hoặc ~/tools/litex
#     --verify   chạy litex_sim VexRiscv tới dấu nhắc BIOS `litex>` (khoảng 1 phút), in VERIFY_OK
# Cần mạng tới github.com và git.m-labs.hk (migen).
#
# Chưa chạy thật. Trong sandbox (01/12/2026, ngoài docker) các bước 1-3 và --verify chạy được với tag 2026.08.
set -euo pipefail

IMAGE="chia-litex:latest"
PY=/home/ray/anaconda3/bin/python
TAG=2026.08 VERIFY=0 DEST=""
while [ $# -gt 0 ]; do
    case "$1" in
        --verify) VERIFY=1; shift ;;
        --tag) TAG="$2"; shift 2 ;;
        -h|--help) sed -n '2,19p' "$0"; exit 0 ;;
        *) DEST="$1"; shift ;;
    esac
done
DEST="$(realpath -m "${DEST:-${LITEX_DIR:-$HOME/tools/litex}}")"

docker image inspect "$IMAGE" >/dev/null 2>&1 \
    || { echo "LỖI: chưa có $IMAGE. Build: docker build -t $IMAGE -f docker/litex-ray.Dockerfile docker" >&2; exit 1; }

run() {   # chạy lệnh bash trong container, thư mục LiteX mount cùng đường dẫn thật
    docker run --rm -i --user "$(id -u):$(id -g)" -e HOME=/tmp -e DEST="$DEST" -e TAG="$TAG" -e PY="$PY" \
        -v "$DEST:$DEST:z" -w "$DEST" "$IMAGE" bash -c "$1"
}

if [ -f "$DEST/LITEX_TAG" ]; then
    echo "== $DEST đã dựng (tag $(cat "$DEST/LITEX_TAG")), không chạy lại (xoá thư mục nếu muốn dựng lại)."
else
    mkdir -p "$DEST"
    echo "== Dựng LiteX $TAG vào $DEST (khoảng 1 GB)..."
    run '
        set -eo pipefail
        "$PY" -m venv .venv
        . .venv/bin/activate
        python -m pip install -q --upgrade pip
        python -m pip install -q meson ninja
        curl -fsSL -o litex_setup.py "https://raw.githubusercontent.com/enjoy-digital/litex/$TAG/litex_setup.py"
        python litex_setup.py --init --install --config=standard --tag="$TAG"
        python litex_setup.py --freeze --freeze-output litex_frozen.py --dev
        python -c "import litex, litex_boards, litedram, liteeth, pythondata_cpu_vexriscv"
        echo "$TAG" > LITEX_TAG'
    echo "== Xong: $DEST (tag $TAG; SHA từng repo trong litex_frozen.py)"
fi

if [ "$VERIFY" = 1 ]; then
    run '
        set -eo pipefail
        out=$(mktemp -d)
        . .venv/bin/activate
        python - "$out" <<"EOF"
import os, re, signal, subprocess, sys, time
out = sys.argv[1]
p = subprocess.Popen([sys.executable, "-m", "litex.tools.litex_sim", "--cpu-type=vexriscv", "--non-interactive",
                      "--output-dir", out + "/build"], cwd=out, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                     stderr=subprocess.STDOUT, start_new_session=True)
text, t0 = "", time.time()
while time.time() - t0 < 1200:              # dấu nhắc `litex>` không kết thúc bằng xuống dòng: đọc từng khúc
    chunk = os.read(p.stdout.fileno(), 4096)
    if not chunk:
        break
    text += chunk.decode(errors="replace")
    if "litex>" in re.sub(r"\x1b\[[0-9;]*m", "", text):
        break
text = re.sub(r"\x1b\[[0-9;]*m", "", text)
os.killpg(p.pid, signal.SIGTERM)
print("\n".join(l for l in text.splitlines() if re.match(r"\s*(BIOS|CPU|ROM|SRAM)", l)))
sys.exit(0 if "BIOS CRC passed" in text and "litex>" in text else 1)
EOF
        echo VERIFY_OK'
fi

echo "== Bật khối litex: python scripts/chia-up-blocks.py --litex [--fpga]"
