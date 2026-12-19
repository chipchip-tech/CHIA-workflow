# Image cho khối `litex`: công cụ hệ thống mà LiteX cần (Verilator, GCC RISC-V, thư viện của litex_sim), làm worker CHIA.
# Bản thân LiteX KHÔNG nằm trong image: nó ở ~/tools/litex trên host (mã nguồn + venv), dựng bằng scripts/setup-litex.sh
# và mount vào khối litex (cùng đường dẫn thật), giống ORFS. Image này cũng chạy khối `sim` (Verilator cho flow/).
#
# Build (từ thư mục gốc repo; khoảng 10-20 phút, phần lớn là compile Verilator):
#   docker build -t chia-litex:latest -f docker/litex-ray.Dockerfile docker
#
# Dựng FROM image của khối vivado (`chia-chisel-build`), nên Ray và Python của worker giống hệt khối đó (khớp
# head tới bản vá). venv của LiteX trên host tạo từ Python này (/home/ray/anaconda3), nên chỉ chạy được trong image
# chia-chisel-build hoặc image dựng từ nó.
#
# Verilator build từ nguồn (bản Ubuntu 22.04 là 4.038, quá cũ cho litex_sim). GCC RISC-V lấy từ apt, như
# `litex_setup.py --gcc=riscv` làm trên Debian/Ubuntu.
# Build thật trên máy người dùng 01/12/2026; khối litex chạy litex_smoke.py --fpga ra KẾT QUẢ: OK.
ARG BASE=ghcr.io/ucb-bar/chia-chisel-build:latest
FROM ${BASE}

ARG VERILATOR_TAG=v5.020

USER root
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      git curl ca-certificates make g++ autoconf flex bison help2man perl libfl2 libfl-dev zlib1g-dev \
      libevent-dev libjson-c-dev gcc-riscv64-unknown-elf \
 && rm -rf /var/lib/apt/lists/*

# Verilator vào /usr/local.
RUN git clone -q --depth 1 -b ${VERILATOR_TAG} https://github.com/verilator/verilator /tmp/verilator \
 && cd /tmp/verilator && autoconf && ./configure --prefix=/usr/local && make -j"$(nproc)" && make install \
 && cd / && rm -rf /tmp/verilator

# Kiểm nhanh: đủ công cụ, Python của Ray có venv (setup-litex.sh tạo venv từ nó).
RUN riscv64-unknown-elf-gcc --version | head -1 && verilator --version \
 && /home/ray/anaconda3/bin/python -c "import sys, venv, ensurepip; print(sys.version)"
USER ray
