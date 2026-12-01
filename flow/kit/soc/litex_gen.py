#!/usr/bin/env python3
"""litex_gen.py - sinh SoC LiteX cho bước gen của flow (chạy bằng Python của venv LiteX, khối litex).

Flow chép file này vào <run_dir>/soc/ (project có soc/litex_gen.py riêng thì dùng bản đó) rồi chạy:
  $LITEX_DIR/.venv/bin/python soc/litex_gen.py --params soc/params.json --out soc/build --rtl rtl
params.json là mục `soc` của project.yaml cộng `dut` (tên module top) và `clk_hz` (clock chính).

SoC: SoCCore của LiteX trên một platform chung (không gắn hãng FPGA): cổng clk, rst (tích cực mức cao), serial_tx,
serial_rx; CRG không dùng primitive của hãng (litex.build.io.CRG), nên Verilog đọc được bằng Verilator, Vivado, Yosys.
Builder biên dịch BIOS (GCC RISC-V) và nạp vào ROM, rồi ghi Verilog; không gọi công cụ FPGA nào.
Chép vào <rtl>: Verilog top (<dut>.v), Verilog của CPU (từ pythondata-cpu-* trong LITEX_DIR) và file .init của bộ nhớ,
để các khối khác không cần LiteX. In một dòng `GEN_JSON {...}` tóm tắt kết quả.
"""
import argparse
import json
import os
import shutil
import sys

from migen import ClockDomain  # noqa: F401  (kiểm migen có trong venv)
from litex.build.generic_platform import GenericPlatform, Pins, Subsignal
from litex.build.io import CRG
from litex.soc.integration.builder import Builder
from litex.soc.integration.soc_core import SoCCore

IOS = [
    ("clk", 0, Pins(1)),
    ("rst", 0, Pins(1)),
    ("serial", 0, Subsignal("tx", Pins(1)), Subsignal("rx", Pins(1))),
]


class Platform(GenericPlatform):
    """Platform không gắn hãng: build() chỉ ghi Verilog (cách litex_soc_gen.py của LiteX làm)."""

    def build(self, fragment, build_dir, build_name, **kwargs):
        os.makedirs(build_dir, exist_ok=True)
        cwd = os.getcwd()
        os.chdir(build_dir)
        try:
            self.get_verilog(fragment, name=build_name).write(f"{build_name}.v")
        finally:
            os.chdir(cwd)


class SoC(SoCCore):
    def __init__(self, p: dict):
        platform = Platform(device="", io=IOS)
        platform.name = p["dut"]
        SoCCore.__init__(self, platform, int(p["clk_hz"]),
                         ident=f"CHIA flow {p['dut']}", ident_version=True,
                         cpu_type=p["cpu"], cpu_variant=p.get("cpu_variant"),
                         integrated_rom_size=int(p["rom_kib"]) * 1024,
                         integrated_sram_size=int(p["sram_kib"]) * 1024,
                         integrated_main_ram_size=int(p["main_ram_kib"]) * 1024,
                         uart_name="serial", uart_baudrate=int(p["uart_baud"]))
        self.crg = CRG(platform.request("clk"), platform.request("rst"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--params", required=True)
    ap.add_argument("--out", required=True, help="thư mục build của LiteX")
    ap.add_argument("--rtl", required=True, help="thư mục nhận Verilog + .init")
    a = ap.parse_args()
    p = json.load(open(a.params))
    out, rtl = os.path.abspath(a.out), os.path.abspath(a.rtl)

    soc = SoC(p)
    gw = os.path.join(out, "gateware")
    builder = Builder(soc, output_dir=out, gateware_dir=gw, compile_software=True, compile_gateware=False,
                      csr_json=os.path.join(out, "csr.json"))
    builder.build(build_name=p["dut"])

    os.makedirs(rtl, exist_ok=True)
    files = []
    top = os.path.join(gw, f"{p['dut']}.v")
    srcs = [top] + sorted({os.path.abspath(f) for f, lang, _ in soc.platform.sources if lang in ("verilog", "systemverilog")})
    for f in srcs:
        dst = os.path.join(rtl, os.path.basename(f))
        shutil.copy2(f, dst)
        files.append(os.path.basename(f))
    inits = sorted(f for f in os.listdir(gw) if f.endswith(".init"))
    for f in inits:
        shutil.copy2(os.path.join(gw, f), os.path.join(rtl, f))
    bios = os.path.join(out, "software", "bios", "bios.bin")
    mem = {name: {"base": hex(r.origin), "size": r.size} for name, r in soc.bus.regions.items()}
    print("GEN_JSON " + json.dumps({
        "rtl": files, "init": inits, "cpu": p["cpu"], "cpu_variant": soc.cpu.variant if hasattr(soc.cpu, "variant") else None,
        "clk_hz": int(p["clk_hz"]), "uart_baud": int(p["uart_baud"]), "regions": mem,
        "bios_bytes": os.path.getsize(bios) if os.path.isfile(bios) else 0,
        "rom_words": sum(1 for _ in open(os.path.join(gw, f"{p['dut']}_rom.init"))) if f"{p['dut']}_rom.init" in inits else 0,
        "verilog_lines": sum(1 for _ in open(top)),
        "python": sys.version.split()[0]}), flush=True)


if __name__ == "__main__":
    main()
