# Image cho khối `litex`: LiteX (SoC builder Python) + Verilator + GCC RISC-V, làm worker CHIA.
#
# Build (từ thư mục gốc repo; khoảng 15-25 phút, cần mạng tới github.com và git.m-labs.hk cho migen):
#   docker build -t chia-litex:latest -f docker/litex-ray.Dockerfile docker
#
# Dựng FROM image của khối chipyard/vivado (`chia-chisel-build`), nên Ray và Python của worker giống hệt khối đó
# (khớp head tới bản vá). Khi bật `chia-up-blocks.py --litex --fpga`, khối vivado cũng chạy image này: Vivado đọc
# file tcl do LiteX sinh, mà tcl trỏ thẳng tới Verilog của CPU trong /opt/litex (pythondata-cpu-*), nên hai khối phải
# thấy LiteX ở cùng đường dẫn.
#
# LiteX cài đúng quy trình chính thức: litex_setup.py --init --install --config=standard --tag=<LITEX_TAG> vào Python
# của Ray (/home/ray/anaconda3). Repo có tag (litex, litedram, litex-boards...) đứng ở tag; repo pythondata-* lấy
# HEAD lúc build: SHA thật ghi ở /opt/litex/litex_frozen.py (litex_setup.py --freeze), smoke test in ra.
# litex_setup.py tự cập nhật chính nó và danh sách repo từ nhánh master của LiteX lúc chạy (hành vi của script gốc).
#
# Verilator build từ nguồn (bản Ubuntu 22.04 là 4.038, quá cũ cho litex_sim). GCC RISC-V lấy từ apt, như
# `litex_setup.py --gcc=riscv` làm trên Debian/Ubuntu. Kiểm trong sandbox 01/12/2026 (Ubuntu 24.04, Python 3.13,
# Verilator 5.020, GCC 13.2): litex_sim VexRiscv boot BIOS tới `litex>`; xuất project Vivado Arty A7-100T được.
# Chưa build image này thật (sandbox không kéo được chia-chisel-build).
ARG BASE=ghcr.io/ucb-bar/chia-chisel-build:latest
FROM ${BASE}

ARG LITEX_TAG=2026.08
ARG VERILATOR_TAG=v5.020
ARG RAY_USER=ray
ARG RAY_PY=/home/ray/anaconda3/bin/python

USER root
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      git curl ca-certificates make g++ autoconf flex bison help2man perl libfl2 libfl-dev zlib1g-dev \
      libevent-dev libjson-c-dev gcc-riscv64-unknown-elf \
 && rm -rf /var/lib/apt/lists/*

# Verilator vào /usr/local (khối vivado nạp env.sh của Chipyard nên verilator của Chipyard vẫn đứng trước trên PATH).
RUN git clone -q --depth 1 -b ${VERILATOR_TAG} https://github.com/verilator/verilator /tmp/verilator \
 && cd /tmp/verilator && autoconf && ./configure --prefix=/usr/local && make -j"$(nproc)" && make install \
 && cd / && rm -rf /tmp/verilator && verilator --version

RUN mkdir -p /opt/litex && chown "${RAY_USER}" /opt/litex
USER ${RAY_USER}
WORKDIR /opt/litex
# meson + ninja: LiteX build picolibc của BIOS bằng meson.
RUN ${RAY_PY} -m pip install --no-cache-dir meson ninja \
 && curl -fsSL -o litex_setup.py https://raw.githubusercontent.com/enjoy-digital/litex/${LITEX_TAG}/litex_setup.py \
 && ${RAY_PY} litex_setup.py --init --install --config=standard --tag=${LITEX_TAG} \
 && ${RAY_PY} litex_setup.py --freeze --freeze-output /opt/litex/litex_frozen.py --dev \
 && echo "${LITEX_TAG}" > /opt/litex/LITEX_TAG

# Kiểm nhanh: LiteX import được bằng Python của Ray, đủ công cụ cho litex_sim và BIOS.
RUN ${RAY_PY} -c "import sys, litex, litex_boards, litedram, liteeth, pythondata_cpu_vexriscv; print(sys.version)" \
 && riscv64-unknown-elf-gcc --version | head -1 && verilator --version \
 && PATH="$(dirname ${RAY_PY}):$PATH" meson --version && ray --version
WORKDIR /home/${RAY_USER}
