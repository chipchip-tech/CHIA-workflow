#!/usr/bin/env python3
"""litex_gen.py - sinh SoC LiteX cho bước gen của flow (chạy bằng Python của venv LiteX, khối litex).

Flow chép file này vào <run_dir>/soc/ (project có soc/litex_gen.py riêng thì dùng bản đó) rồi chạy:
  $LITEX_DIR/.venv/bin/python soc/litex_gen.py --params soc/params.json --out soc/build --rtl rtl
params.json là mục `soc` của project.yaml cộng `dut` (tên module top) và `clk_hz` (clock chính).

SoC: SoCCore của LiteX trên một platform chung (không gắn hãng FPGA): cổng clk, rst (tích cực mức cao), serial_tx,
serial_rx; CRG không dùng primitive của hãng, nên Verilog đọc được bằng Verilator, Vivado, Yosys. CRG riêng (từ
05/12/2026, thay litex.build.io.CRG): reset sys qua bộ đồng bộ 2 flop chia_rst_sync.v (assert bất đồng bộ, nhả đồng bộ;
không dựa vào giá trị khởi tạo của flop, ASIC không có). CRG của LiteX lấy mẫu rst qua đúng 1 flop có init = 1.
ROM chứa BIOS LiteX (mặc định), hoặc firmware của project khi params có `firmware` (thư mục trong soc/, ví dụ fw):
Builder biên dịch thư viện phần mềm LiteX (không BIOS), rồi make firmware (Makefile của thư mục đó) thành fw.bin và
nạp vào ROM (hook init_mems của Builder, trước khi ghi Verilog). Không gọi công cụ FPGA nào.
`identifier: false` bỏ khối identifier (ROM chuỗi tên SoC).
`boot: sdcard` (09/12/2026): như spiflash nhưng không có LiteSPI; thêm bộ SPI master cho thẻ SD (add_spi_sdcard của LiteX,
CSR, cổng spisdcard_clk/cs_n/mosi/miso), boot ROM soc/boot/boot_sd.S (khởi tạo thẻ ở 400 kHz, đọc sector thô từ
soc.sd_sector ở soc.sdcard_mhz), ảnh thẻ rtl/<dut>_sdcard.init (cùng định dạng ảnh flash), ảnh tải công suất
rtl/<dut>_sdcard_power.init.
`boot: spiflash`: thêm SPI flash ngoài (LiteSPI 1x, đọc qua cửa sổ memory-mapped, lệnh FAST READ 0x0B, model W25Q128JV),
cổng spiflash_cs_n/clk/mosi/miso. ROM chỉ chứa boot ROM (soc/boot/boot.S: chép firmware từ flash sang SRAM rồi nhảy
tới đầu SRAM); firmware link vào SRAM (soc/fw/linker_sram.ld) và ghi thành ảnh flash rtl/<dut>_flash.init (mỗi dòng
một byte hex: magic "CHIA", số byte, fw.bin) cho model flash của testbench. Có soc/power_fw/ (tải đo công suất cố
định, flow chép lúc baseline): thêm ảnh rtl/<dut>_flash_power.init, SAIF của FPGA chạy ảnh này.
Chép vào <rtl>: Verilog top (<dut>.v), Verilog của CPU (từ pythondata-cpu-* trong LITEX_DIR) và file .init của bộ nhớ,
để các khối khác không cần LiteX. In một dòng `GEN_JSON {...}` tóm tắt kết quả.
`blocks` (18/12/2026): ngoại vi và IP thêm theo soc.blocks (litex_blocks.py cùng thư mục): cổng top mới, khối gắn sau
soc.ext, và generated/chia_blocks.h (hàm kiểm từng khối) ghi trước khi build firmware.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

from migen import ClockDomain, Instance, Module
from litex.build.generic_platform import GenericPlatform, Pins, Subsignal
from litex.soc.integration.builder import Builder
from litex.soc.integration.common import get_mem_data
from litex.soc.integration.soc_core import SoCCore

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import litex_blocks  # noqa: E402  (cùng thư mục soc/ của thư mục chạy)

IOS = [
    ("clk", 0, Pins(1)),
    ("rst", 0, Pins(1)),
    ("serial", 0, Subsignal("tx", Pins(1)), Subsignal("rx", Pins(1))),
]


SPISDCARD_IOS = [
    ("spisdcard", 0, Subsignal("clk", Pins(1)), Subsignal("cs_n", Pins(1)), Subsignal("mosi", Pins(1)),
     Subsignal("miso", Pins(1))),
]
SD_INIT_HZ = 400e3                      # xung SPI lúc khởi tạo thẻ (chuẩn SD: <= 400 kHz tới khi ACMD41 xong)
SPIFLASH_IOS = [
    ("spiflash", 0, Subsignal("cs_n", Pins(1)), Subsignal("clk", Pins(1)), Subsignal("mosi", Pins(1)),
     Subsignal("miso", Pins(1))),
]
BOOT_MAGIC = 0x43484941                 # "CHIA", khớp boot.S


RST_SYNC_V = """// chia_rst_sync.v - SINH BỞI litex_gen.py (kit flow/kit/soc). Bộ đồng bộ reset 2 flop: rst_in lên thì rst_out lên
// ngay (bất đồng bộ, không cần clock), rst_in xuống thì rst_out xuống sau 2 cạnh lên của clk (đồng bộ, chống metastable).
// Không có giá trị khởi tạo: lúc bật nguồn rst_out đúng nhờ chân rst, không nhờ init của flop.
module chia_rst_sync (
    input  wire clk,
    input  wire rst_in,
    output wire rst_out
);
    (* ASYNC_REG = "TRUE" *) reg [1:0] sync;
    always @(posedge clk or posedge rst_in)
        if (rst_in) sync <= 2'b11;
        else        sync <= {sync[0], 1'b0};
    assign rst_out = sync[1];
endmodule
"""


class CRG(Module):
    """Một miền clock sys; reset = rst ngoài qua chia_rst_sync (đồng bộ 2 flop), dùng làm reset đồng bộ của LiteX."""

    def __init__(self, platform, clk, rst, out_dir):
        self.clock_domains.cd_sys = ClockDomain("sys")
        self.comb += self.cd_sys.clk.eq(clk)
        self.specials += Instance("chia_rst_sync", i_clk=clk, i_rst_in=rst, o_rst_out=self.cd_sys.rst)
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "chia_rst_sync.v")
        with open(path, "w") as f:
            f.write(RST_SYNC_V)
        platform.add_source(path)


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
    def __init__(self, p, fw_src=None, out="", boot_src=None, rtl="", power_src=None):
        self.chia_boot = boot = p.get("boot", "rom")
        spi = boot in ("spiflash", "sdcard")    # có bộ nhớ ngoài chứa firmware, boot ROM chép vào SRAM
        self.img_suffix = {"spiflash": "_flash", "sdcard": "_sdcard"}.get(boot, "")
        self.chia_blocks = p.get("blocks") or []
        platform = Platform(device="", io=IOS + {"spiflash": SPIFLASH_IOS, "sdcard": SPISDCARD_IOS}.get(boot, [])
                            + litex_blocks.ios(self.chia_blocks))
        platform.name = p["dut"]
        self.fw_src, self.fw_out, self.fw_bytes = fw_src, out, 0
        self.boot_src, self.boot_bytes, self.rtl, self.dut = (boot_src if spi else None), 0, rtl, p["dut"]
        # soc/power_fw (Project.copy_sources chép từ firmware của project lúc baseline): ảnh tải công suất cố định.
        self.power_src = power_src if spi else None
        self.chia_flash_off = int(p.get("flash_offset", 0))   # vị trí ảnh firmware trong flash (board: sau bitstream)
        SoCCore.__init__(self, platform, int(p["clk_hz"]),
                         ident=f"CHIA flow {p['dut']}" if p.get("identifier", True) else "", ident_version=True,
                         # Có firmware: ROM "đã nạp" (giá trị tạm) để Builder không biên dịch BIOS; init_mems nạp thật.
                         integrated_rom_init=[0] if fw_src else None,
                         cpu_type=p["cpu"], cpu_variant=p.get("cpu_variant"),
                         integrated_rom_size=int(p["rom_kib"]) * 1024,
                         integrated_sram_size=int(p["sram_kib"]) * 1024,
                         integrated_main_ram_size=int(p["main_ram_kib"]) * 1024,
                         uart_name="serial", uart_baudrate=int(p["uart_baud"]))
        self.crg = CRG(platform, platform.request("clk"), platform.request("rst"), out)
        self.chia_sd = (p.get("sdcard_mhz", 12.5), int(p.get("sd_sector", 64)))
        if boot == "sdcard":
            # SPIMaster 8 bit, CSR (control/status/mosi/miso/cs/loopback/clk_divider), bộ chia mặc định = 400 kHz.
            self.add_spi_sdcard(spi_clk_freq=SD_INIT_HZ)
        elif spi:
            from litespi.modules import W25Q128JV
            from litespi.opcodes import SpiNorFlashOpCodes
            self.add_spi_flash(mode="1x", module=W25Q128JV(SpiNorFlashOpCodes.READ_1_1_1_FAST),
                               clk_freq=float(p.get("spiflash_mhz", 25)) * 1e6, with_master=False)
        # soc.ext: khối thêm của project (soc/<ext>.py, hàm extend(soc)), ví dụ IP RTL + wrapper CSR. LiteX tự xếp lại địa
        # chỉ CSR (ascon-soc: CSR ascon_ ở bank 0); boot ROM và firmware lấy địa chỉ từ csr.h nên không phụ thuộc.
        self.chia_ext = p.get("ext")
        if self.chia_ext:
            import importlib.util
            sys.dont_write_bytecode = True   # không để soc/__pycache__ lại trong cây project/vòng agent
            spec = importlib.util.spec_from_file_location("chia_soc_ext", os.path.abspath(self.chia_ext))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            mod.extend(self)
        litex_blocks.add(self, self.chia_blocks, ".")

    def _blocks_header(self):
        inc = os.path.join(self.fw_out, "software", "include", "generated")
        os.makedirs(inc, exist_ok=True)
        with open(os.path.join(inc, "chia_blocks.h"), "w") as f:
            f.write(litex_blocks.c_header(self.chia_blocks, self.sys_clk_freq))

    def _make(self, name, src, *args, binname=None):
        b = os.path.join(self.fw_out, name)
        os.makedirs(b, exist_ok=True)
        subprocess.check_call(["make", "-C", b, "-f", os.path.join(src, "Makefile"), f"BUILD_DIR={self.fw_out}", *args])
        return os.path.join(b, binname or f"{name}.bin")

    def _flash_image(self, binf, suffix):
        """Ảnh SPI flash rtl/<dut><suffix>.init (mỗi dòng một byte hex: magic "CHIA", số byte, firmware). Trả số byte."""
        sram = self.bus.regions["sram"].size
        fw = open(binf, "rb").read()
        fw += b"\0" * (-len(fw) % 4)
        # Firmware + .bss + stack phải nằm trong SRAM: kiểm phần ảnh, phần còn lại do linker (_end < _fstack).
        if len(fw) > sram:
            raise SystemExit(f"firmware {os.path.basename(os.path.dirname(binf))} {len(fw)} byte lớn hơn SRAM {sram} byte "
                             "(tăng soc.sram_kib)")
        img = BOOT_MAGIC.to_bytes(4, "little") + len(fw).to_bytes(4, "little") + fw
        os.makedirs(self.rtl, exist_ok=True)
        with open(os.path.join(self.rtl, f"{self.dut}{suffix}.init"), "w") as f:
            f.write("".join(f"{x:02x}\n" for x in img))
        return len(img)

    def _boot_cfg(self):
        """boot_cfg.h cho boot.S / boot_sd.S: địa chỉ dạng số thuần (csr.h/mem.h của LiteX có code C và hậu tố L,
        assembler không đọc được). Địa chỉ CSR lấy từ csr.h vừa sinh."""
        csr = open(os.path.join(self.fw_out, "software", "include", "generated", "csr.h")).read()
        base = int(re.search(r"#define CSR_BASE (0x[0-9a-fA-F]+)L?", csr).group(1), 16)
        off = lambda n: int(re.search(rf"#define CSR_{n}_ADDR \(CSR_BASE \+ (0x[0-9a-fA-F]+)L?\)", csr).group(1), 16)
        r = self.bus.regions
        vals = {"SRAM_BASE": r["sram"].origin, "SRAM_SIZE": r["sram"].size,
                "UART_RXTX": base + off("UART_RXTX"), "UART_TXFULL": base + off("UART_TXFULL")}
        if self.chia_boot == "sdcard":
            mhz, sector = self.chia_sd
            hz = self.sys_clk_freq
            fast = max(2, -(-int(hz) // int(float(mhz) * 1e6)))      # bộ chia >= 2, làm tròn lên (không vượt sdcard_mhz)
            sd0 = base + off("SPISDCARD_CONTROL")
            vals.update({"SD_CSR": sd0, "SD_SECTOR": sector, "SD_DIV_INIT": -(-int(hz) // int(SD_INIT_HZ)),
                         "SD_DIV_FAST": fast,
                         **{f"SD_{n}_OFF": base + off(f"SPISDCARD_{n}") - sd0
                            for n in ("CONTROL", "STATUS", "MOSI", "MISO", "CS", "CLK_DIVIDER")}})
            self.sd_spi_hz = hz / fast
        else:
            img = self.chia_flash_off
            if img < 0 or img % 4096 or img + max(self.flash_bytes, getattr(self, "power_flash_bytes", 0)) > r["spiflash"].size:
                raise SystemExit(f"soc.flash_offset 0x{img:x}: phải là bội 4 KiB và ảnh {self.flash_bytes} byte phải nằm trong "
                                 f"flash {r['spiflash'].size} byte")
            vals.update({"SPIFLASH_BASE": r["spiflash"].origin, "FLASH_IMG": r["spiflash"].origin + img})
        b = os.path.join(self.fw_out, "boot")
        os.makedirs(b, exist_ok=True)
        with open(os.path.join(b, "boot_cfg.h"), "w") as f:
            f.write("/* boot_cfg.h - SINH BỞI litex_gen.py */\n" + "".join(f"#define {k} 0x{v:08x}\n" for k, v in vals.items()))

    def init_mems(self, **kwargs):
        """Builder gọi sau khi biên dịch thư viện phần mềm, trước khi ghi Verilog: build firmware (và boot ROM khi
        boot = spiflash), nạp vào ROM hoặc ghi ảnh flash."""
        if not self.fw_src:
            return
        self._blocks_header()
        ld = ["LDSCRIPT=linker_sram.ld"] if self.boot_src else []
        binf = self._make("fw", self.fw_src, f"FW_SRC={self.fw_src}", *ld)
        self.fw_bytes = os.path.getsize(binf)
        rom_bin = binf
        if self.boot_src:
            self.flash_bytes = self._flash_image(binf, self.img_suffix)
            if self.power_src:          # tải đo công suất cố định (agent không sửa): ảnh riêng cho SAIF
                pbin = self._make("power_fw", self.power_src, f"FW_SRC={self.power_src}", *ld, binname="fw.bin")
                self.power_fw_bytes = os.path.getsize(pbin)
                self.power_flash_bytes = self._flash_image(pbin, self.img_suffix + "_power")
            self._boot_cfg()
            asm = "boot_sd.S" if self.chia_boot == "sdcard" else "boot.S"
            rom_bin = self._make("boot", self.boot_src, f"BOOT_SRC={self.boot_src}", f"BOOT_ASM={asm}")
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
    boot = os.path.abspath("boot") if p.get("boot", "rom") in ("spiflash", "sdcard") else None
    if boot and not fw_src:
        raise SystemExit(f"boot: {p['boot']} cần firmware")
    if boot and not os.path.isfile(os.path.join(boot, "Makefile")):
        raise SystemExit(f"không có {boot}/Makefile (boot ROM)")
    power = os.path.abspath("power_fw") if boot and os.path.isfile(os.path.join("power_fw", "Makefile")) else None
    soc = SoC(p, fw_src, out, boot, rtl, power)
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
        "firmware": fw, "fw_bytes": soc.fw_bytes, "ext": soc.chia_ext,
        "blocks": [b["name"] or b["file"] for b in litex_blocks.norm(soc.chia_blocks)], "boot": p.get("boot", "rom"), "boot_bytes": soc.boot_bytes,
        "flash_bytes": getattr(soc, "flash_bytes", 0), "flash_offset": int(p.get("flash_offset", 0)),
        "sd_sector": int(p.get("sd_sector", 64)) if p.get("boot") == "sdcard" else None,
        "sd_spi_hz": getattr(soc, "sd_spi_hz", None),
        "power_fw_bytes": getattr(soc, "power_fw_bytes", 0), "power_flash_bytes": getattr(soc, "power_flash_bytes", 0),
        "rom_words": sum(1 for _ in open(os.path.join(gw, f"{p['dut']}_rom.init"))) if f"{p['dut']}_rom.init" in inits else 0,
        "verilog_lines": sum(1 for _ in open(top)),
        "python": sys.version.split()[0]}), flush=True)


if __name__ == "__main__":
    main()
