# Thay 4 sơ đồ dạng ảnh trong docs/BaoCao_CHIA.pptx (bản người dùng sửa tay) bằng shape/text box sửa được.
# Chạy: python3 src/vi_shapes.py <vào.pptx> <ra.pptx>
import sys
from pptx import Presentation
from pptx.util import Emu, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn
from lxml import etree

INK, MUTE, LINE, EDGE, SOFT, PAT, PALE, WHITE = (RGBColor.from_string(c) for c in
    ("1F1F1F", "5E5E5E", "E3E3E3", "8C8C8C", "F0F0F0", "1E6E6A", "E3F1F0", "FFFFFF"))


class Frame:
    """Toạ độ sơ đồ (đơn vị, gốc dưới trái như matplotlib) -> EMU trên slide."""
    def __init__(self, slide, left, top, width, height, W, H, fscale=1.0):
        self.s, self.L, self.T = slide, left, top
        self.k = min(width / W, height / H)
        self.H, self.fscale = H, fscale

    def xy(self, x, y):
        return Emu(int(self.L + x * self.k)), Emu(int(self.T + (self.H - y) * self.k))

    def fs(self, f):
        return Pt(max(10, round(f * self.fscale, 1)))

    def rect(self, x, y, w, h, fill=WHITE, line=EDGE, rounded=True):
        X, Y = self.xy(x, y + h)
        sh = self.s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE,
                                     X, Y, Emu(int(w * self.k)), Emu(int(h * self.k)))
        if rounded:
            sh.adjustments[0] = 0.08
        sh.fill.solid(); sh.fill.fore_color.rgb = fill
        sh.line.color.rgb = line; sh.line.width = Pt(0.9)
        sh.shadow.inherit = False
        tf = sh.text_frame
        tf.margin_left = tf.margin_right = Emu(45720); tf.margin_top = tf.margin_bottom = Emu(18288)
        tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.text = ""
        return sh

    def lines(self, tf, rows, align=PP_ALIGN.CENTER):
        """rows: [(text, size, color, bold, mono)]"""
        for i, (t, f, c, b, *m) in enumerate(rows):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = align
            r = p.add_run(); r.text = t
            r.font.size = self.fs(f); r.font.bold = b; r.font.color.rgb = c
            r.font.name = "Courier New" if (m and m[0]) else "Calibri"

    def box(self, x, y, w, h, a, b=None, dark=False, fill=None, f=11):
        sh = self.rect(x, y, w, h, fill=fill or (INK if dark else WHITE), line=INK if dark else EDGE)
        rows = [(a, f, WHITE if dark else INK, True)]
        for ln in (b.split("\n") if b else []):
            rows.append((ln, f - 2, RGBColor.from_string("E6E6E6") if dark else MUTE, False))
        self.lines(sh.text_frame, rows)
        return sh

    def text(self, x, y, w, h, rows, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
        X, Y = self.xy(x, y + h)
        tb = self.s.shapes.add_textbox(X, Y, Emu(int(w * self.k)), Emu(int(h * self.k)))
        tf = tb.text_frame; tf.word_wrap = True; tf.vertical_anchor = anchor
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        self.lines(tf, rows, align)
        return tb

    def arrow(self, x1, y1, x2, y2, color=EDGE, dash=False, head=True):
        X1, Y1 = self.xy(x1, y1); X2, Y2 = self.xy(x2, y2)
        c = self.s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, X1, Y1, X2, Y2)
        c.line.color.rgb = color; c.line.width = Pt(1.1)
        ln = c.line._get_or_add_ln()
        if dash:
            d = etree.SubElement(ln, qn("a:prstDash")); d.set("val", "dash")
        if head:
            t = etree.SubElement(ln, qn("a:tailEnd")); t.set("type", "triangle"); t.set("w", "med"); t.set("len", "med")
        return c


def take_picture(slide):
    pic = [s for s in slide.shapes if s.shape_type == 13][0]
    box = (pic.left, pic.top, pic.width, pic.height)
    pic._element.getparent().remove(pic._element)
    return box


def find(prs, title):
    for s in prs.slides:
        for sh in s.shapes:
            if sh.has_text_frame and sh.text_frame.text.strip() == title:
                return s
    raise SystemExit("không thấy slide: " + title)


def cluster(prs):
    s = find(prs, "Cluster: head và sáu khối")
    L, T, Wd, Hd = take_picture(s)
    g = Frame(s, 777240, T, 10652760, Hd - 150000, 10, 5.6, fscale=1.1)
    g.box(2.6, 4.45, 4.8, 0.85, "Head: máy thật (Bazzite)", "Ray head · driver flow/run.py · trang status", dark=True)
    g.text(7.55, 4.45, 2.45, 0.85, [("SSH + docker: bật container", 9, MUTE, False), ("Ray: giao task theo resource", 9, MUTE, False)],
           anchor=MSO_ANCHOR.MIDDLE)
    ws = [("sim", "Verilator 5.020\nlint, build, GLS ASIC"), ("verilator", "chạy binary\nmô phỏng"),
          ("vivado", "Vivado 2025.1\nFPGA, SAIF, GLS"), ("asic", "Yosys, OpenROAD\nKLayout"),
          ("litex", "LiteX 2026.08\nGCC RISC-V"), ("claude", "Claude Code\nagent sửa file")]
    for i, (a, b) in enumerate(ws):
        x = 0.1 + i * 1.65
        g.arrow(5.0, 4.45, x + 0.75, 3.6)
        g.box(x, 2.35, 1.5, 1.25, a, b, f=11)
        g.arrow(x + 0.75, 2.35, x + 0.75, 1.5, color=LINE, dash=True, head=False)
    sh = g.rect(0.1, 0.95, 9.75, 0.55, fill=PALE, line=PALE)
    g.lines(sh.text_frame, [("WORK_DIR ~/chia_demo: thư mục chạy chung, mount ghi được vào mọi khối (RTL, log, bitstream, GDS, file agent sửa)", 9.5, INK, False)])
    sh = g.rect(0.1, 0.15, 9.75, 0.55, fill=SOFT, line=LINE)
    g.lines(sh.text_frame, [("~/tools trên host: OpenROAD-flow-scripts, Xilinx/2025.1, litex; mount đúng đường dẫn thật vào khối cần dùng", 9.5, INK, False)])


def flow(prs):
    s = find(prs, "Flow: Sim rồi FPGA và/hoặc ASIC")
    L, T, Wd, Hd = take_picture(s)
    g = Frame(s, L, T, Wd, 4400000, 10, 4.2, fscale=1.0)
    g.box(0.1, 2.6, 1.6, 0.9, "gen", "chỉ SoC · litex")
    g.box(2.2, 2.6, 1.7, 0.9, "Sim", "sim → verilator", dark=True)
    g.box(4.6, 3.1, 2.0, 0.85, "FPGA", "vivado")
    g.box(4.6, 1.95, 2.0, 0.85, "ASIC", "asic (+ GLS ở sim)")
    g.arrow(1.7, 3.05, 2.2, 3.05); g.arrow(3.9, 3.15, 4.6, 3.5); g.arrow(3.9, 2.95, 4.6, 2.4)
    g.text(2.2, 1.6, 2.3, 0.85, [("Gate Sim: lint không lỗi,", 9, MUTE, False), ("testbench PASS, coverage", 9, MUTE, False)])
    g.text(6.85, 3.0, 3.15, 1.1, [("Gate FPGA", 10, PAT, True), ("WNS, WHS ≥ 0 · methodology 0 critical", 9, INK, False),
                                  ("GLS sau route PASS · công suất SAIF", 9, INK, False)])
    g.text(6.85, 1.55, 3.15, 1.35, [("Gate ASIC", 10, PAT, True), ("GDS · DRC router, antenna = 0 · DRC KLayout", 9, INK, False),
                                    ("LVS khớp · STA tt và tt + OCV ±10 %", 9, INK, False), ("GLS trên 6_final.v PASS", 9, INK, False)])
    g.text(0.1, 1.0, 9.0, 0.35, [("Bước ASIC: 6 task ORFS lần lượt, sau finish bốn phép kiểm chạy cùng lúc", 9, MUTE, False)])
    st = ["synth", "floorplan", "place", "cts", "route", "finish"]
    for i, t in enumerate(st):
        x = 0.1 + i * 1.08
        g.box(x, 0.3, 0.95, 0.55, t, f=9)
        if i < 5:
            g.arrow(x + 0.95, 0.575, x + 1.08, 0.575)
    g.arrow(6.43, 0.575, 6.75, 0.575)
    g.box(6.75, 0.3, 3.1, 0.55, "DRC ‖ LVS ‖ STA ‖ GLS (song song)", fill=PALE, f=9)


def agent(prs):
    s = find(prs, "Vòng agent")
    L, T, Wd, Hd = take_picture(s)
    g = Frame(s, L, T, Wd, Hd, 10, 2.3, fscale=1.15)
    st = [("1. Chép", "bản tốt nhất"), ("2. Claude sửa", "file được phép"), ("3. CHIA hoàn lại", "sửa ngoài phạm vi"),
          ("4. Đo lại", "công cụ thật"), ("5. Gate", "qua / hỏng"), ("6. So sánh", "nhận / loại")]
    for i, (a, b) in enumerate(st):
        x = 0.1 + i * 1.65
        g.box(x, 0.9, 1.4, 0.95, a, b, dark=(i == 1), f=10.5)
        if i < 5:
            g.arrow(x + 1.4, 1.375, x + 1.65, 1.375)
    g.arrow(9.0, 0.9, 9.0, 0.6, color=PAT, head=False)
    g.arrow(9.0, 0.6, 0.8, 0.6, color=PAT, head=False)
    g.arrow(0.8, 0.6, 0.8, 0.9, color=PAT)
    g.text(0.1, 0.05, 9.8, 0.4, [("vòng được nhận thành bản tốt nhất cho vòng sau và bước sau", 9.5, PAT, False)], align=PP_ALIGN.CENTER)


def soc(prs):
    s = find(prs, "Thiết kế thứ ba: SoC LiteX")
    L, T, Wd, Hd = take_picture(s)
    g = Frame(s, L, T, Wd, Hd + 600000, 10, 4.4, fscale=1.0)
    g.rect(0.1, 0.9, 7.2, 3.35, fill=SOFT, line=LINE)
    g.text(0.3, 3.85, 1.5, 0.3, [("TRÊN CHIP", 9, MUTE, False, True)])
    g.box(2.35, 3.2, 2.7, 0.75, "VexRiscv minimal", "RV32I, không cache, không MUL/DIV", dark=True)
    bus = g.rect(0.3, 2.45, 6.8, 0.32, fill=LINE, line=LINE, rounded=False)
    g.lines(bus.text_frame, [("Bus Wishbone 32 bit · CSR ở 0xf0000000", 9.5, INK, True)])
    g.arrow(3.7, 3.2, 3.7, 2.77)
    per = [("Boot ROM", "1 KiB · 0x0"), ("SRAM", "4 KiB · 0x10000000"), ("SPI thẻ SD", "SPIMaster 8 bit"),
           ("UART", "1 Mbaud"), ("Timer0", "+ ctrl")]
    for i, (a, b) in enumerate(per):
        x = 0.3 + i * 1.38
        g.arrow(x + 0.63, 2.45, x + 0.63, 2.0)
        g.box(x, 1.15, 1.26, 0.85, a, b, f=10)
    g.arrow(3.39, 1.15, 3.3, 0.6)
    g.box(2.2, 0.0, 2.2, 0.6, "Thẻ microSD (ngoài chip)", "firmware từ sector 64", f=9.5)
    seq = [("Trình tự boot", 10.5, INK, True), ("1. Reset: CPU chạy boot ROM", 9, INK, False),
           ("2. Khởi động thẻ ở 400 kHz (CMD0, CMD8, ACMD41, CMD58, CMD16)", 9, INK, False),
           ("3. SCK 12,5 MHz, CMD17 đọc sector", 9, INK, False), ("4. Kiểm magic CHIA và kích thước, chép vào SRAM", 9, INK, False),
           ("5. Nhảy tới SRAM; firmware chạy 4 phép kiểm, in CHIA FW DONE", 9, INK, False),
           ("Lỗi: BOOT FAIL <mã> rồi dừng", 9, MUTE, False)]
    g.text(7.5, 0.4, 2.5, 3.85, seq)


prs = Presentation(sys.argv[1])
for fn in (cluster, flow, agent, soc):
    fn(prs)
prs.save(sys.argv[2])
