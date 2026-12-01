#!/usr/bin/env python3
"""litex_gen.py - sinh SoC LiteX cho bước gen của flow (chạy bằng Python của venv LiteX, khối litex).

Flow chép file này vào <run_dir>/soc/ (project có soc/litex_gen.py riêng thì dùng bản đó) rồi chạy:
  $LITEX_DIR/.venv/bin/python soc/litex_gen.py --params soc/params.json --out soc/build --rtl rtl
params.json là mục `soc` của project.yaml cộng `dut` (tên module top) và `clk_hz` (clock chính).

SoC: SoCCore của LiteX trên một platform chung (không gắn hãng FPGA): cổng clk, rst (tích cực mức cao), serial_tx,
serial_rx; CRG không dùng primitive của hãng (litex.build.io.CRG), nên Verilog đọc được bằng Verilator, Vivado, Yosys.
ROM chứa BIOS LiteX (mặc định), hoặc firmware của project khi params có `firmware` (thư mục trong soc/, ví dụ fw):
Builder biên dịch thư viện phần mềm LiteX (không BIOS), rồi make firmware (Makefile của thư mục đó) thành fw.bin và
nạp vào ROM (hook init_mems của Builder, trước khi ghi Verilog). Không gọi công cụ FPGA nào.
`identifier: false` bỏ khối identifier (ROM chuỗi tên SoC).
Chép vào <rtl>: Verilog top (<dut>.v), Verilog của CPU (từ pythondata-cpu-* trong LITEX_DIR) và file .init của bộ nhớ,
để các khối khác không cần LiteX. In một dòng `GEN_JSON {...}` tóm tắt kết quả.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

from migen import ClockDomain  # noqa: F401  (kiểm migen có trong venv)
from litex.build.generic_platform import GenericPlatform, Pins, Subsignal
from litex.build.io import CRG
from litex.soc.integration.builder import Builder
from litex.soc.integration.common import get_mem_data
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
    def __init__(self, p, fw_src=None, out=""):
        platform = Platform(device="", io=IOS)
        platform.name = p["dut"]
        self.fw_src, self.fw_out, self.fw_bytes = fw_src, out, 0
        SoCCore.__init__(self, platform, int(p["clk_hz"]),
                         ident=f"CHIA flow {p['dut']}" if p.get("identifier", True) else "", ident_version=True,
                         # Có firmware: ROM "đã nạp" (giá trị tạm) để Builder không biên dịch BIOS; init_mems nạp thật.
                         integrated_rom_init=[0] if fw_src else None,
                         cpu_type=p["cpu"], cpu_variant=p.get("cpu_variant"),
                         integrated_rom_size=int(p["rom_kib"]) * 1024,
                         integrated_sram_size=int(p["sram_kib"]) * 1024,
                         integrated_main_ram_size=int(p["main_ram_kib"]) * 1024,
                         uart_name="serial", uart_baudrate=int(p["uart_baud"]))
        self.crg = CRG(platform.request("clk"), platform.request("rst"))

    def init_mems(self, **kwargs):
        """Builder gọi sau khi biên dịch thư viện phần mềm, trước khi ghi Verilog: build firmware, nạp vào ROM."""
        if not self.fw_src:
            return
        b = os.path.join(self.fw_out, "fw")
        os.makedirs(b, exist_ok=True)
        subprocess.check_call(["make", "-C", b, "-f", os.path.join(self.fw_src, "Makefile"),
                               f"BUILD_DIR={self.fw_out}", f"FW_SRC={self.fw_src}"])
        binf = os.path.join(b, "fw.bin")
        self.fw_bytes = os.path.getsize(binf)
        data = get_mem_data(binf, data_width=self.bus.data_width, endianness=self.cpu.endianness)
        depth = self.bus.regions["rom"].size // (self.bus.data_width // 8)
        if len(data) > depth:
            raise SystemExit(f"firmware {self.fw_bytes} byte lớn hơn ROM {depth * 4} byte (tăng soc.rom_kib)")
        self.init_rom("rom", data + [0] * (depth - len(data)), auto_size=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--params", required=True)
    ap.add_argument("--out", required=True, help="thư mục build của LiteX")
    ap.add_argument("--rtl", required=True, help="thư mục nhận Verilog + .init")
    a = ap.parse_args()
    p = json.load(open(a.params))
    out, rtl = os.path.abspath(a.out), os.path.abspath(a.rtl)

    fw = p.get("firmware")
    fw_src = os.path.abspath(fw) if fw else None
    if fw_src and not os.path.isfile(os.path.join(fw_src, "Makefile")):
        raise SystemExit(f"không có {fw_src}/Makefile (firmware)")
    soc = SoC(p, fw_src, out)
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
        "bios_bytes": os.path.getsize(bios) if os.path.isfile(bios) and not fw_src else 0,
        "firmware": fw, "fw_bytes": soc.fw_bytes,
        "rom_words": sum(1 for _ in open(os.path.join(gw, f"{p['dut']}_rom.init"))) if f"{p['dut']}_rom.init" in inits else 0,
        "verilog_lines": sum(1 for _ in open(top)),
        "python": sys.version.split()[0]}), flush=True)


if __name__ == "__main__":
    main()
