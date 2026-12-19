"""my_ip_ext.py - WRAPPER MẪU: gắn soc/ip/my_ip.v vào SoC LiteX qua CSR (thay bằng wrapper cho khối của bạn).

project.yaml khai `- {type: ext, file: my_ip_ext.py}` trong soc.blocks; litex_gen.py gọi extend(soc) lúc sinh SoC, thư
mục hiện tại là soc/ của lần chạy. CSR ra generated/csr.h với tiền tố bằng tên module gắn vào SoC (ở đây my_ip_):
  my_ip_a_write(x), my_ip_b_write(x)   ghi hai toán hạng
  my_ip_y_read()                       đọc tổng (sau 1 chu kỳ)
Khối có cổng ra ngoài chip thì testbench do flow sinh không nối được: giữ mọi tín hiệu của khối bên trong SoC (qua CSR).
"""
import os

from migen import ClockSignal, Instance, ResetSignal
from litex.gen import LiteXModule
from litex.soc.interconnect.csr import CSRStatus, CSRStorage

IP_FILES = ["ip/my_ip.v"]        # TODO: mọi file RTL của khối (.v, .sv; header .svh/.vh cũng liệt kê ở đây)


class MyIP(LiteXModule):
    def __init__(self):
        self.a = CSRStorage(32, description="Toán hạng a")
        self.b = CSRStorage(32, description="Toán hạng b")
        self.y = CSRStatus(32, description="a + b")
        self.specials += Instance(
            "my_ip",
            i_clk=ClockSignal("sys"), i_rst=ResetSignal("sys"),
            i_a=self.a.storage, i_b=self.b.storage, o_y=self.y.status)


def extend(soc):
    for f in IP_FILES:
        lang = "systemverilog" if f.endswith((".sv", ".svh")) else "verilog"
        soc.platform.add_source(os.path.abspath(f), language=lang)
    soc.add_module(name="my_ip", module=MyIP())
