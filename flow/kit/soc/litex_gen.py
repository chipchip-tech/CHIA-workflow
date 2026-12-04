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
`boot: spiflash`: thêm SPI flash ngoài (LiteSPI 1x, đọc qua cửa sổ memory-mapped, lệnh FAST READ 0x0B, model W25Q128JV),
cổng spiflash_cs_n/clk/mosi/miso. ROM chỉ chứa boot ROM (soc/boot/boot.S: chép firmware từ flash sang SRAM rồi nhảy
tới đầu SRAM); firmware link vào SRAM (soc/fw/linker_sram.ld) và ghi thành ảnh flash rtl/<dut>_flash.init (mỗi dòng
một byte hex: magic "CHIA", số byte, fw.bin) cho model flash của testbench.
Chép vào <rtl>: Verilog top (<dut>.v), Verilog của CPU (từ pythondata-cpu-* trong LITEX_DIR) và file .init của bộ nhớ,
để các khối khác không cần LiteX. In một dòng `GEN_JSON {...}` tóm tắt kết quả.
"""
import argparse
import json
import os
import re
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


SPIFLASH_IOS = [
    ("spiflash", 0, Subsignal("cs_n", Pins(1)), Subsignal("clk", Pins(1)), Subsignal("mosi", Pins(1)),
     Subsignal("miso", Pins(1))),
]
BOOT_MAGIC = 0x43484941                 # "CHIA", khớp boot.S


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
    def __init__(self, p, fw_src=None, out="", boot_src=None, rtl=""):
        spi = p.get("boot", "rom") == "spiflash"
        platform = Platform(device="", io=IOS + (SPIFLASH_IOS if spi else []))
        platform.name = p["dut"]
        self.fw_src, self.fw_out, self.fw_bytes = fw_src, out, 0
        self.boot_src, self.boot_bytes, self.rtl, self.dut = (boot_src if spi else None), 0, rtl, p["dut"]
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
        if spi:
            from litespi.modules import W25Q128JV
            from litespi.opcodes import SpiNorFlashOpCodes
            self.add_spi_flash(mode="1x", module=W25Q128JV(SpiNorFlashOpCodes.READ_1_1_1_FAST),
                               clk_freq=float(p.get("spiflash_mhz", 25)) * 1e6, with_master=False)

    def _make(self, name, src, *args):
        b = os.path.join(self.fw_out, name)
        os.makedirs(b, exist_ok=True)
        subprocess.check_call(["make", "-C", b, "-f", os.path.join(src, "Makefile"), f"BUILD_DIR={self.fw_out}", *args])
        return os.path.join(b, f"{name}.bin")

    def _boot_cfg(self):
        """boot_cfg.h cho boot.S: địa chỉ dạng số thuần (csr.h/mem.h của LiteX có code C và hậu tố L, assembler không đọc
        được). Địa chỉ CSR UART lấy từ csr.h vừa sinh."""
        csr = open(os.path.join(self.fw_out, "software", "include", "generated", "csr.h")).read()
        base = int(re.search(r"#define CSR_BASE (0x[0-9a-fA-F]+)L?", csr).group(1), 16)
        off = lambda n: int(re.search(rf"#define CSR_{n}_ADDR \(CSR_BASE \+ (0x[0-9a-fA-F]+)L?\)", csr).group(1), 16)
        r = self.bus.regions
        vals = {"SPIFLASH_BASE": r["spiflash"].origin, "SRAM_BASE": r["sram"].origin, "SRAM_SIZE": r["sram"].size,
                "UART_RXTX": base + off("UART_RXTX"), "UART_TXFULL": base + off("UART_TXFULL")}
        b = os.path.join(self.fw_out, "boot")
        os.makedirs(b, exist_ok=True)
        with open(os.path.join(b, "boot_cfg.h"), "w") as f:
            f.write("/* boot_cfg.h - SINH BỞI litex_gen.py */\n" + "".join(f"#define {k} 0x{v:08x}\n" for k, v in vals.items()))

    def init_mems(self, **kwargs):
        """Builder gọi sau khi biên dịch thư viện phần mềm, trước khi ghi Verilog: build firmware (và boot ROM khi
        boot = spiflash), nạp vào ROM hoặc ghi ảnh flash."""
        if not self.fw_src:
            return
        ld = ["LDSCRIPT=linker_sram.ld"] if self.boot_src else []
        binf = self._make("fw", self.fw_src, f"FW_SRC={self.fw_src}", *ld)
        self.fw_bytes = os.path.getsize(binf)
        rom_bin = binf
        if self.boot_src:
            sram = self.bus.regions["sram"].size
            fw = open(binf, "rb").read()
            fw += b"\0" * (-len(fw) % 4)
            # Firmware + .bss + stack phải nằm trong SRAM: kiểm phần ảnh, phần còn lại do linker (_end < _fstack).
            if len(fw) > sram:
                raise SystemExit(f"firmware {len(fw)} byte lớn hơn SRAM {sram} byte (tăng soc.sram_kib)")
            img = BOOT_MAGIC.to_bytes(4, "little") + len(fw).to_bytes(4, "little") + fw
            os.makedirs(self.rtl, exist_ok=True)
            with open(os.path.join(self.rtl, f"{self.dut}_flash.init"), "w") as f:
                f.write("".join(f"{x:02x}\n" for x in img))
            self.flash_bytes = len(img)
            self._boot_cfg()
            rom_bin = self._make("boot", self.boot_src, f"BOOT_SRC={self.boot_src}")
            self.boot_bytes = os.path.getsize(rom_bin)
        data = get_mem_data(rom_bin, data_width=self.bus.data_width, endianness=self.cpu.endianness)
        depth = self.bus.regions["rom"].size // (self.bus.data_width // 8)
        if len(data) > depth:
            what = "boot ROM" if self.boot_src else "firmware"
            raise SystemExit(f"{what} {len(data) * 4} byte lớn hơn ROM {depth * 4} byte (tăng soc.rom_kib)")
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
    boot = os.path.abspath("boot") if p.get("boot", "rom") == "spiflash" else None
    if boot and not fw_src:
        raise SystemExit("boot: spiflash cần firmware")
    if boot and not os.path.isfile(os.path.join(boot, "Makefile")):
        raise SystemExit(f"không có {boot}/Makefile (boot ROM)")
    soc = SoC(p, fw_src, out, boot, rtl)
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
        "firmware": fw, "fw_bytes": soc.fw_bytes, "boot": p.get("boot", "rom"), "boot_bytes": soc.boot_bytes,
        "flash_bytes": getattr(soc, "flash_bytes", 0),
        "rom_words": sum(1 for _ in open(os.path.join(gw, f"{p['dut']}_rom.init"))) if f"{p['dut']}_rom.init" in inits else 0,
        "verilog_lines": sum(1 for _ in open(top)),
        "python": sys.version.split()[0]}), flush=True)


if __name__ == "__main__":
    main()
