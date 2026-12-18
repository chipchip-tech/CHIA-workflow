"""litex_blocks.py - các khối gắn thêm vào SoC LiteX theo khoá `soc.blocks` của project.yaml (18/12/2026).

litex_gen.py (cùng thư mục, chạy bằng Python của venv LiteX) gọi:
  ios(blocks)                    -> danh sách IO thêm vào platform (cổng top mới của <dut>)
  add(soc, blocks, prj_soc_dir)  -> gắn khối vào SoC (trước khi Builder chạy)
  c_header(blocks)               -> nội dung generated/chia_blocks.h: hàm kiểm từng khối cho firmware

Mỗi mục của soc.blocks là một bảng có `type`; `name` mặc định theo bảng TYPES dưới (tên CSR, tên cổng, tên dòng kiểm).
Chân ra ngoài tách riêng vào/ra, không dùng tristate (flow ASIC sky130 không có pad tristate): testbench do flow sinh
(flow/generate.py) có model cho từng loại, firmware gọi chia_blocks_check(report) và in "<name> test: ok".

| type  | Khoá thêm (mặc định)        | Cổng top                                   | Model trong testbench               |
|-------|-----------------------------|--------------------------------------------|-------------------------------------|
| gpio  | width (8)                   | <n>_o[width], <n>_i[width]                 | nối <n>_o -> <n>_i                  |
| spi   | freq_mhz (10)               | <n>_clk, <n>_cs_n, <n>_mosi, <n>_miso      | slave mode 0: trả 0xa5, rồi ~byte trước |
| i2c   | (không)                     | <n>_scl, <n>_sda_o (0 = kéo thấp), <n>_sda_i | EEPROM 256 byte ở địa chỉ 0x50    |
| pwm   | (không)                     | <n>                                        | đo duty, firmware đặt 25/100        |
| timer | (không)                     | (không)                                    | (không cần)                         |
| uart  | baud (115200)               | <n>_tx, <n>_rx                             | nối <n>_tx -> <n>_rx                |
| ext   | file (bắt buộc)             | do file tự thêm (testbench không nối)      | (không)                             |

Kiểu ext: soc/<file>.py có hàm extend(soc), như soc.ext nhưng được nhiều file (IP RTL tự viết + wrapper CSR).
"""
import importlib.util
import os
import sys

TYPES = {        # type -> (tên mặc định, khoá thêm và giá trị mặc định); flow/project.py có bản kiểm tương ứng
    "gpio": ("gpio", {"width": 8}),
    "spi": ("spi0", {"freq_mhz": 10}),
    "i2c": ("i2c0", {}),
    "pwm": ("pwm0", {}),
    "timer": ("timer1", {}),
    "uart": ("uart1", {"baud": 115200}),
    "ext": (None, {"file": None}),
}
PWM_PERIOD, PWM_WIDTH = 100, 25   # firmware đặt, testbench đo lại (flow/generate.py dùng cùng số)
SPI_FIRST = 0xa5                  # byte đầu model SPI trả về
I2C_ADDR = 0x50


def norm(blocks):
    """Điền tên và khoá mặc định (bản giống flow/project.py)."""
    out = []
    for b in blocks or []:
        name, extra = TYPES[b["type"]]
        out.append({"name": name, **extra, **b})
    return out


def ios(blocks):
    from litex.build.generic_platform import Pins, Subsignal
    io = []
    for b in norm(blocks):
        t, n = b["type"], b["name"]
        if t == "gpio":
            w = int(b["width"])
            io.append((n, 0, Subsignal("o", Pins(w)), Subsignal("i", Pins(w))))
        elif t == "spi":
            io.append((n, 0, Subsignal("clk", Pins(1)), Subsignal("cs_n", Pins(1)), Subsignal("mosi", Pins(1)),
                       Subsignal("miso", Pins(1))))
        elif t == "i2c":
            io.append((n, 0, Subsignal("scl", Pins(1)), Subsignal("sda_o", Pins(1)), Subsignal("sda_i", Pins(1))))
        elif t == "pwm":
            io.append((n, 0, Pins(1)))
        elif t == "uart":
            io.append((n, 0, Subsignal("tx", Pins(1)), Subsignal("rx", Pins(1))))
    return io


def _modules():
    """Lớp Migen dùng chung (import muộn: file này cũng được flow/project.py đọc TYPES mà không có LiteX)."""
    from migen import Signal
    from migen.genlib.cdc import MultiReg
    from litex.gen import LiteXModule
    from litex.soc.interconnect.csr import CSRField, CSRStatus, CSRStorage

    class ChiaGPIO(LiteXModule):
        """Thanh ghi ra `out` (lái <n>_o) và thanh ghi vào `in` (<n>_i qua bộ đồng bộ 2 flop)."""

        def __init__(self, pads, width):
            self._out = CSRStorage(width, name="out", description="Giá trị lái ra chân <n>_o.")
            self._in = CSRStatus(width, name="in", description="Giá trị đọc ở chân <n>_i (đồng bộ 2 flop).")
            self.comb += pads.o.eq(self._out.storage)
            self.specials += MultiReg(pads.i, self._in.status)

    class ChiaI2C(LiteXModule):
        """I2C bitbang, cùng bố cục CSR với I2CMaster của LiteX (w: scl, oe, sda; r: sda) nhưng chân SDA tách ra/vào:
        <n>_sda_o = 0 khi kéo thấp (oe = 1 và sda = 0), 1 khi thả (điện trở kéo lên ngoài chip)."""

        def __init__(self, pads):
            self._w = CSRStorage(fields=[CSRField("scl", size=1, offset=0, reset=1),
                                         CSRField("oe", size=1, offset=1),
                                         CSRField("sda", size=1, offset=2, reset=1)], name="w")
            self._r = CSRStatus(fields=[CSRField("sda", size=1, offset=0)], name="r")
            sda_i = Signal()
            self.comb += [pads.scl.eq(self._w.fields.scl),
                          pads.sda_o.eq(~(self._w.fields.oe & ~self._w.fields.sda))]
            self.specials += MultiReg(pads.sda_i, sda_i)
            self.comb += self._r.fields.sda.eq(sda_i)

    return ChiaGPIO, ChiaI2C


def add(soc, blocks, prj_soc_dir="."):
    ChiaGPIO, ChiaI2C = _modules()
    for b in norm(blocks):
        t, n = b["type"], b["name"]
        if t == "gpio":
            soc.add_module(name=n, module=ChiaGPIO(soc.platform.request(n), int(b["width"])))
        elif t == "spi":
            from litex.soc.cores.spi import SPIMaster
            soc.add_module(name=n, module=SPIMaster(soc.platform.request(n), 8, soc.sys_clk_freq,
                                                    float(b["freq_mhz"]) * 1e6))
        elif t == "i2c":
            soc.add_module(name=n, module=ChiaI2C(soc.platform.request(n)))
        elif t == "pwm":
            from litex.soc.cores.pwm import PWM
            soc.add_module(name=n, module=PWM(soc.platform.request(n)))
        elif t == "timer":
            from litex.soc.cores.timer import Timer
            soc.add_module(name=n, module=Timer())       # không nối ngắt: firmware thăm dò ev_pending
        elif t == "uart":
            from litex.soc.cores.uart import RS232PHY, UART
            phy = RS232PHY(soc.platform.request(n), soc.sys_clk_freq, int(b["baud"]))
            soc.add_module(name=n + "_phy", module=phy)
            soc.add_module(name=n, module=UART(phy))     # không nối ngắt: firmware thăm dò rxempty
        elif t == "ext":
            sys.dont_write_bytecode = True
            path = os.path.abspath(os.path.join(prj_soc_dir, b["file"]))
            spec = importlib.util.spec_from_file_location("chia_block_" + b["file"][:-3], path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            mod.extend(soc)


# ---- Hàm kiểm cho firmware (C). Mỗi khối một hàm static; chia_blocks_check gọi lần lượt và in qua report(). ----

C_HEAD = """/* chia_blocks.h - SINH BỞI litex_blocks.py (khoá soc.blocks). Firmware gọi chia_blocks_check(report):
 * mỗi khối in một dòng "<tên> test: ok" hoặc "<tên> test: FAIL 0x...", flow thêm các dòng ok vào sim.pass_patterns.
 * Model của từng khối nằm trong testbench do flow sinh (flow/generate.py). PWM không in dòng: testbench đo duty. */
#ifndef CHIA_BLOCKS_H
#define CHIA_BLOCKS_H
#include <stdint.h>
#include <generated/csr.h>

typedef int (*chia_report_fn)(const char *name, int ok, uint32_t info);

static inline void chia_blk_wait(int n)
{
    for (volatile int i = 0; i < n; i++)
        ;
}
"""

C_GPIO = """
static int chia_{n}_test(uint32_t *info)
{{
    static const uint32_t pat[3] = {{0x55555555u, 0xaaaaaaaau, 0x12345678u}};
    const uint32_t m = {mask}u;
    for (int k = 0; k < 3; k++) {{
        {n}_out_write(pat[k] & m);
        chia_blk_wait(4);
        uint32_t v = {n}_in_read();
        if (v != (pat[k] & m)) {{
            *info = ((uint32_t)k << 24) | (v & 0xffffffu);
            return 0;
        }}
    }}
    {n}_out_write(0);
    return 1;
}}
"""

C_SPI = """
#ifndef CSR_{N}_CONTROL_LENGTH_OFFSET
#define CSR_{N}_CONTROL_LENGTH_OFFSET 8
#endif
static int chia_{n}_xfer(uint8_t tx, uint32_t *rx)
{{
    {n}_mosi_write(tx);
    {n}_control_write((8u << CSR_{N}_CONTROL_LENGTH_OFFSET) | 1u);
    chia_blk_wait(2);
    uint32_t k = 0;
    while (!({n}_status_read() & 1u))
        if (++k > 100000u)
            return 0;
    *rx = {n}_miso_read() & 0xffu;
    return 1;
}}

/* Model trong testbench: lần truyền đầu trả {first:#04x}, mỗi lần sau trả đảo bit của byte nhận lần trước. */
static int chia_{n}_test(uint32_t *info)
{{
    uint32_t a = 0, b = 0;
    if (!chia_{n}_xfer(0x3c, &a) || !chia_{n}_xfer(0x00, &b)) {{
        *info = 0xdead0000u;
        return 0;
    }}
    *info = (a << 8) | b;
    return a == {first:#04x}u && b == 0xc3u;
}}
"""

C_I2C = """
/* I2C bitbang (w: bit0 scl, bit1 oe, bit2 sda; r: bit0 sda). SDA kéo thấp khi oe = 1 và sda = 0. */
static void chia_{n}_set(int scl, int sda)
{{
    {n}_w_write((uint32_t)(scl ? 1 : 0) | (sda ? 4u : 2u));
    chia_blk_wait(2);
}}

static int chia_{n}_sda(void)
{{
    return (int)({n}_r_read() & 1u);
}}

static void chia_{n}_start(void)
{{
    chia_{n}_set(1, 1);
    chia_{n}_set(1, 0);
    chia_{n}_set(0, 0);
}}

static void chia_{n}_stop(void)
{{
    chia_{n}_set(0, 0);
    chia_{n}_set(1, 0);
    chia_{n}_set(1, 1);
}}

static int chia_{n}_wr(uint8_t v)          /* trả 1 khi slave ACK */
{{
    for (int i = 7; i >= 0; i--) {{
        int bit = (v >> i) & 1;
        chia_{n}_set(0, bit);
        chia_{n}_set(1, bit);
        chia_{n}_set(0, bit);
    }}
    chia_{n}_set(0, 1);
    chia_{n}_set(1, 1);
    int ack = !chia_{n}_sda();
    chia_{n}_set(0, 1);
    return ack;
}}

static uint8_t chia_{n}_rd(int ack)
{{
    uint8_t v = 0;
    chia_{n}_set(0, 1);
    for (int i = 0; i < 8; i++) {{
        chia_{n}_set(1, 1);
        v = (uint8_t)((v << 1) | chia_{n}_sda());
        chia_{n}_set(0, 1);
    }}
    chia_{n}_set(0, !ack);
    chia_{n}_set(1, !ack);
    chia_{n}_set(0, !ack);
    chia_{n}_set(0, 1);
    return v;
}}

/* Model trong testbench: EEPROM 256 byte ở địa chỉ {addr:#04x}. Ghi 2 byte ở 0x10, đọc lại; địa chỉ khác phải NACK. */
static int chia_{n}_test(uint32_t *info)
{{
    int ok = 1;
    chia_{n}_start();
    ok &= chia_{n}_wr({addr:#04x} << 1);
    ok &= chia_{n}_wr(0x10);
    ok &= chia_{n}_wr(0x5a);
    ok &= chia_{n}_wr(0xc3);
    chia_{n}_stop();
    if (!ok) {{
        *info = 0x100u;
        return 0;
    }}
    chia_{n}_start();
    ok &= chia_{n}_wr({addr:#04x} << 1);
    ok &= chia_{n}_wr(0x10);
    chia_{n}_start();
    ok &= chia_{n}_wr(({addr:#04x} << 1) | 1);
    uint8_t a = chia_{n}_rd(1), b = chia_{n}_rd(0);
    chia_{n}_stop();
    chia_{n}_start();
    int nack = !chia_{n}_wr(({addr:#04x} + 1) << 1);
    chia_{n}_stop();
    *info = ((uint32_t)ok << 24) | ((uint32_t)nack << 16) | ((uint32_t)a << 8) | b;
    return ok && nack && a == 0x5a && b == 0xc3;
}}
"""

C_TIMER = """
static int chia_{n}_test(uint32_t *info)
{{
    {n}_en_write(0);
    {n}_reload_write(0);
    {n}_load_write(200);
    {n}_ev_pending_write({n}_ev_pending_read());
    {n}_en_write(1);
    {n}_update_value_write(1);
    uint32_t v1 = {n}_value_read();
    chia_blk_wait(10);
    {n}_update_value_write(1);
    uint32_t v2 = {n}_value_read();
    int k = 0;
    while (!({n}_ev_pending_read() & 1) && k < 10000)
        k++;
    {n}_en_write(0);
    *info = (v1 << 16) | (v2 & 0xffffu);
    return v2 < v1 && k < 10000;
}}
"""

C_UART = """
/* Model trong testbench: <n>_tx nối thẳng <n>_rx. Gửi 2 byte, đọc lại qua FIFO RX. */
static int chia_{n}_test(uint32_t *info)
{{
    static const uint8_t want[2] = {{0x5a, 0xa5}};
    while (!{n}_rxempty_read()) {{
        (void){n}_rxtx_read();
        {n}_ev_pending_write(2);
    }}
    for (int k = 0; k < 2; k++) {{
        while ({n}_txfull_read())
            ;
        {n}_rxtx_write(want[k]);
        uint32_t t = 0;
        while ({n}_rxempty_read())
            if (++t > {polls}u) {{
                *info = 0x100u + (uint32_t)k;
                return 0;
            }}
        uint32_t c = {n}_rxtx_read() & 0xffu;
        {n}_ev_pending_write(2);
        if (c != want[k]) {{
            *info = ((uint32_t)k << 8) | c;
            return 0;
        }}
    }}
    return 1;
}}
"""

C_PWM = """
/* PWM: đặt chu kỳ {period}, độ rộng {width} rồi để chạy; testbench đo duty và in kết quả trước RESULT. */
static void chia_{n}_start(void)
{{
    {n}_enable_write(0);
    {n}_period_write({period});
    {n}_width_write({width});
    {n}_enable_write(1);
}}
"""


def c_header(blocks, clk_hz=100e6):
    parts, calls = [C_HEAD], []
    for b in norm(blocks):
        t, n = b["type"], b["name"]
        if t == "ext":                   # IP của project: không có hàm kiểm chung
            continue
        f = {"n": n, "N": n.upper()}
        if t == "gpio":
            parts.append(C_GPIO.format(**f, mask=hex((1 << int(b["width"])) - 1)))
        elif t == "spi":
            parts.append(C_SPI.format(**f, first=SPI_FIRST))
        elif t == "i2c":
            parts.append(C_I2C.format(**f, addr=I2C_ADDR))
        elif t == "timer":
            parts.append(C_TIMER.format(**f))
        elif t == "uart":
            # Chờ tối đa khoảng 4 byte (vòng thăm dò tốn >= 4 chu kỳ).
            parts.append(C_UART.format(**f, polls=int(40 * clk_hz / int(b["baud"]) / 4) + 1000))
        elif t == "pwm":
            parts.append(C_PWM.format(**f, period=PWM_PERIOD, width=PWM_WIDTH))
            calls.append(f"    chia_{n}_start();\n")
            continue
        else:
            continue
        calls.append(f"    {{\n        uint32_t info = 0;\n        int ok = chia_{n}_test(&info);\n"
                     f"        report(\"{n}\", ok, info);\n    }}\n")
    parts.append("\nstatic void chia_blocks_check(chia_report_fn report)\n{\n    (void)report;\n" + "".join(calls) +
                 "}\n\n#endif\n")
    return "".join(parts)
