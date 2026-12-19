"""cnn_ext.py - gắn lõi tích chập 3x3 INT8 (soc/ip/cnn_core.v, chép nguyên từ projects/cnn-core/rtl) vào SoC LiteX qua
CSR. flow/kit/soc/litex_gen.py gọi extend(soc) khi project khai soc.ext: cnn_ext.py (thư mục hiện tại là soc/).

Ghép tay 19/12/2026, mốc của lần 4 (lần 3: agent tự ghép trong projects/cnn-soc-int). Lõi đặt IMG_WIDTH = 32 (phép kiểm
chạy ảnh 32x32) và OUT_CHANNELS = 2 (phép kiểm chỉ dùng 2 kênh). CPU thăm dò trạng thái (không ngắt, không FIFO, không
DMA): mỗi lần ghi một pixel, một thanh ghi chốt kết quả ra. Lõi ra kết quả 4 chu kỳ sau pixel làm đủ cửa sổ, nhanh hơn
một lần ghi CSR, nên một chỗ chốt là đủ; kết quả mới tới khi chỗ chốt còn đầy thì bật cờ ovf.

CSR (generated/csr.h, tiền tố cnn_):
  w     (ghi)  data[15:0], addr[20:16] = {kênh, k}: k 0..8 trọng số (data[7:0]), 9 scale, 10 shift; ghi là nạp ngay
  start (ghi)  ch[0]: kênh của ảnh mới; ghi là xung start một chu kỳ (bắt đầu ảnh mới, chốt kênh)
  pix   (ghi)  một pixel INT8; ghi là đưa vào lõi (input_valid một chu kỳ)
  out   (đọc)  data[7:0] kết quả đã chốt, valid[8], ovf[9] (mất kết quả vì chỗ chốt còn đầy)
  pop   (ghi)  xoá valid và ovf
Trình tự một ảnh: start, rồi với mỗi pixel: ghi pix; pixel ở hàng >= 2 và cột >= 2 làm đủ một cửa sổ: chờ out.valid, đọc
data, pop.
"""
import os

from migen import ClockSignal, If, Instance, Module, ResetSignal, Signal
from litex.soc.interconnect.csr import AutoCSR, CSR, CSRField, CSRStatus, CSRStorage

IP_DIR = "ip"
IP_FILES = ("cnn_core.v",)
IMG_WIDTH = 32
OUT_CHANNELS = 2


class CnnCSR(Module, AutoCSR):
    def __init__(self):
        self.w = CSRStorage(fields=[CSRField("data", size=16), CSRField("addr", size=5)])
        self.start = CSRStorage(fields=[CSRField("ch", size=1)])
        self.pix = CSRStorage(8)
        self.out = CSRStatus(fields=[CSRField("data", size=8), CSRField("valid", size=1), CSRField("ovf", size=1)])
        self.pop = CSR()

        o_valid, o_data = Signal(), Signal(8)
        full, ovf, data = Signal(), Signal(), Signal(8)
        self.sync += [
            If(o_valid,
                data.eq(o_data), full.eq(1),
                If(full & ~self.pop.re, ovf.eq(1)),
            ).Elif(self.pop.re,
                full.eq(0), ovf.eq(0),
            ),
        ]
        self.comb += [
            self.out.fields.data.eq(data), self.out.fields.valid.eq(full), self.out.fields.ovf.eq(ovf),
        ]
        self.specials += Instance(
            "cnn_core",
            p_IMG_WIDTH=IMG_WIDTH, p_OUT_CHANNELS=OUT_CHANNELS,
            i_clk=ClockSignal("sys"), i_rst=ResetSignal("sys"),        # reset đồng bộ mức cao, như LiteX
            i_w_we=self.w.re, i_w_addr=self.w.fields.addr, i_w_data=self.w.fields.data,
            i_ch_sel=self.start.fields.ch, i_start=self.start.re,
            i_input_valid=self.pix.re, i_input_data=self.pix.storage,
            o_output_valid=o_valid, o_output_data=o_data)


def extend(soc):
    for f in IP_FILES:
        soc.platform.add_source(os.path.abspath(os.path.join(IP_DIR, f)), language="verilog")
    soc.cnn = CnnCSR()
