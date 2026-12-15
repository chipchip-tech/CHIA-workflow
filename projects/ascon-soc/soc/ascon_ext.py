"""ascon_ext.py - gắn lõi Ascon-AEAD128 (soc/ip/ascon_core.sv, chép nguyên từ projects/ascon-core/rtl) vào SoC LiteX
qua CSR. flow/kit/soc/litex_gen.py gọi extend(soc) khi project khai soc.ext: ascon_ext.py (thư mục hiện tại là soc/).

Ghép tay 15/12/2026, làm mẫu cho lần 3 (agent ghép IP). Ưu tiên diện tích và công suất: CPU thăm dò trạng thái (không
ngắt), không FIFO, không DMA; mỗi hướng một thanh ghi. Đầu vào của lõi lấy thẳng từ CSRStorage nên đứng yên khi rảnh.

CSR (generated/csr.h, tiền tố ascon_):
  ctrl   (ghi)  valid[3:0] (byte hợp lệ của bdi), type[7:4] (D_NONCE 1, D_AD 2, D_MSG 3, D_TAG 4), eot[8], eoi[9]
  key    (ghi)  một word key; ghi thì key_valid lên tới khi lõi nhận (key_ready)
  start  (ghi)  xung start một chu kỳ. Lõi ở IDLE: đang có key chờ (key_busy) thì nạp key mới, không thì dùng lại key cũ
  bdi    (ghi)  một word dữ liệu vào; ghi thì bdi_valid = ctrl.valid tới khi lõi nhận
  bdo    (đọc)  word ra đã chốt (plaintext); hợp lệ khi bdo_full
  pop    (ghi)  giải phóng chỗ chốt bdo (CSRStatus không báo lúc bị đọc)
  status (đọc)  key_busy[0], bdi_busy[1], bdo_full[2], auth_valid[3], auth[4]
Trình tự một phép giải mã: ghi key word 0, start, key word 1..3; với mỗi word: ctrl, bdi, chờ bdi_busy = 0 (D_MSG: đọc
bdo rồi pop); cuối cùng chờ auth_valid và đọc auth. eoi ở word cuối của đoạn có dữ liệu cuối cùng (trước tag).
"""
import os

from migen import ClockSignal, If, Instance, Module, Replicate, ResetSignal, Signal
from litex.soc.interconnect.csr import AutoCSR, CSR, CSRField, CSRStatus, CSRStorage

IP_DIR = "ip"
IP_FILES = ("ascon_pkg.svh", "ascon_core.sv")


class AsconCSR(Module, AutoCSR):
    def __init__(self):
        self.ctrl = CSRStorage(fields=[
            CSRField("valid", size=4, description="byte hợp lệ của bdi"),
            CSRField("type", size=4, description="D_NONCE 1, D_AD 2, D_MSG 3, D_TAG 4"),
            CSRField("eot", size=1), CSRField("eoi", size=1)])
        self.key = CSRStorage(32)
        self.start = CSR()
        self.bdi = CSRStorage(32)
        self.bdo = CSRStatus(32)
        self.pop = CSR()
        self.status = CSRStatus(fields=[
            CSRField("key_busy", size=1), CSRField("bdi_busy", size=1), CSRField("bdo_full", size=1),
            CSRField("auth_valid", size=1), CSRField("auth", size=1)])

        key_pend, bdi_pend, full = Signal(), Signal(), Signal()
        key_ready, bdi_ready = Signal(), Signal()
        bdo, bdo_valid = Signal(32), Signal()
        bdo_type, bdo_eot = Signal(4), Signal()
        auth, auth_valid = Signal(), Signal()
        bdo_ready = ~full

        self.sync += [
            If(self.key.re, key_pend.eq(1)).Elif(key_pend & key_ready, key_pend.eq(0)),
            If(self.bdi.re, bdi_pend.eq(1)).Elif(bdi_pend & bdi_ready, bdi_pend.eq(0)),
            # Lõi chỉ đưa bdo_valid ở ABS_MSG, cùng chu kỳ nhận word ciphertext (bdi_ready = bdo_ready).
            If(bdo_valid & bdo_ready, full.eq(1), self.bdo.status.eq(bdo)).Elif(self.pop.re, full.eq(0)),
        ]
        self.comb += [
            self.status.fields.key_busy.eq(key_pend), self.status.fields.bdi_busy.eq(bdi_pend),
            self.status.fields.bdo_full.eq(full), self.status.fields.auth_valid.eq(auth_valid),
            self.status.fields.auth.eq(auth),
        ]
        f = self.ctrl.fields
        self.specials += Instance(
            "ascon_core",
            i_clk=ClockSignal("sys"), i_rst=~ResetSignal("sys"),       # reset của lõi tích cực mức thấp
            i_key=self.key.storage, i_key_valid=key_pend, o_key_ready=key_ready,
            # Tín hiệu bdi chỉ khác 0 khi đang có word chờ (bdi_valid, eot, eoi); type đứng yên theo ctrl.
            i_bdi=self.bdi.storage, i_bdi_valid=f.valid & Replicate(bdi_pend, 4),
            o_bdi_ready=bdi_ready, i_bdi_type=f.type, i_bdi_eot=f.eot & bdi_pend, i_bdi_eoi=f.eoi & bdi_pend,
            i_start=self.start.re,
            o_bdo=bdo, o_bdo_valid=bdo_valid, i_bdo_ready=bdo_ready, o_bdo_type=bdo_type, o_bdo_eot=bdo_eot,
            o_auth=auth, o_auth_valid=auth_valid)


def extend(soc):
    for f in IP_FILES:
        soc.platform.add_source(os.path.abspath(os.path.join(IP_DIR, f)), language="systemverilog")
    soc.ascon = AsconCSR()
