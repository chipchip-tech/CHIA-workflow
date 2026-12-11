# Báo cáo tiếng Việt (Word): cluster CHIA, flow, vòng agent, demo ALU, ASCON, SoC LiteX.
# Không đụng các deck trong guides/. Số liệu lấy từ các deck đã chốt, ../demo-alu/REPORT.md, ../litex-soc-mini/REPORT.md,
# ../ascon-core/README.md, docs/cluster-blocks.md, flow/README.md (xem REPORT.md mục 3 của session slide).
# Chạy: python3 src/report_vi_figs.py && python3 src/build_report_vi.py  -> docs/BaoCao_CHIA.docx
import os, re
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, "..", "docs")
FIG = os.path.join(DOCS, "fig") + "/"
IMG = os.path.join(HERE, "..", "img") + "/"
F, M = "Calibri", "Courier New"
INK, MUTE, LINE, PAT = RGBColor(0x1F, 0x1F, 0x1F), RGBColor(0x5E, 0x5E, 0x5E), "E3E3E3", RGBColor(0x1E, 0x6E, 0x6A)

doc = Document()
sec = doc.sections[0]
sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
sec.left_margin = sec.right_margin = Cm(2.3)
sec.top_margin, sec.bottom_margin = Cm(2.2), Cm(2.0)
W = 21.0 - 4.6  # bề rộng chữ (cm)

st = doc.styles["Normal"]
st.font.name, st.font.size, st.font.color.rgb = F, Pt(11), INK
st.element.rPr.rFonts.set(qn("w:eastAsia"), F)
st.paragraph_format.space_after, st.paragraph_format.line_spacing = Pt(6), 1.15
for name, size in (("Heading 1", 17), ("Heading 2", 13.5), ("Heading 3", 11.5)):
    h = doc.styles[name]
    h.font.name, h.font.size, h.font.bold, h.font.color.rgb = F, Pt(size), True, RGBColor(0x11, 0x11, 0x11)
    h.element.rPr.rFonts.set(qn("w:asciiTheme"), "") if False else None
    rf = h.element.rPr.rFonts
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(a), F)
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rf.get(qn(a)) is not None:
            del rf.attrib[qn(a)]
    h.paragraph_format.space_before = Pt(16 if name == "Heading 1" else 10)
    h.paragraph_format.space_after = Pt(6)
    h.paragraph_format.keep_with_next = True

fig_n = [0]; tab_n = [0]; h1_n = [0]; h2_n = [0]


def runs(p, text, size=None, color=None, bold=False, italic=False):
    """`code` -> Courier New; **đậm** không dùng."""
    for i, part in enumerate(re.split(r"`([^`]*)`", text)):
        if not part:
            continue
        r = p.add_run(part)
        if i % 2:
            r.font.name = M; r._element.rPr.rFonts.set(qn("w:eastAsia"), M)
            r.font.size = Pt((size or 11) - 1)
        elif size:
            r.font.size = Pt(size)
        if color is not None:
            r.font.color.rgb = color
        r.bold, r.italic = bold, italic
    return p


def H1(t):
    h1_n[0] += 1; h2_n[0] = 0
    doc.add_heading(f"{h1_n[0]}. {t}", level=1)


def H2(t):
    h2_n[0] += 1
    doc.add_heading(f"{h1_n[0]}.{h2_n[0]}. {t}", level=2)


def P(t, **k):
    p = doc.add_paragraph(); runs(p, t, **k); return p


def B(items):
    for t in items:
        p = doc.add_paragraph(style="List Bullet"); runs(p, t)
        p.paragraph_format.space_after = Pt(3)


def N(items):
    for i, t in enumerate(items, 1):
        p = doc.add_paragraph(); runs(p, f"{i}. " + t)
        p.paragraph_format.left_indent = Cm(0.6); p.paragraph_format.first_line_indent = Cm(-0.5)
        p.paragraph_format.space_after = Pt(3)


def cap(kind, t):
    if kind == "Hình":
        fig_n[0] += 1; n = fig_n[0]
    else:
        tab_n[0] += 1; n = tab_n[0]
    p = doc.add_paragraph()
    runs(p, f"{kind} {n}. ", size=10, color=MUTE, bold=True); runs(p, t, size=10, color=MUTE)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if kind == "Hình" else WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_after = Pt(10 if kind == "Hình" else 3)
    if kind != "Hình":
        p.paragraph_format.keep_with_next = True


def FIGR(path, t, w=W):
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(path, width=Cm(w)); p.paragraph_format.keep_with_next = True
    cap("Hình", t)


def border(cell, bottom=None, top=None):
    tcPr = cell._tc.get_or_add_tcPr()
    b = OxmlElement("w:tcBorders")
    for side, spec in (("top", top), ("bottom", bottom), ("left", None), ("right", None)):
        e = OxmlElement(f"w:{side}")
        if spec:
            e.set(qn("w:val"), "single"); e.set(qn("w:sz"), str(spec[0])); e.set(qn("w:color"), spec[1])
        else:
            e.set(qn("w:val"), "nil")
        b.append(e)
    tcPr.append(b)


def T(rows, widths, title=None, header=True, mono=(), size=10, first_bold=True):
    if title:
        cap("Bảng", title)
    t = doc.add_table(rows=len(rows), cols=len(rows[0]))
    t.alignment = WD_TABLE_ALIGNMENT.LEFT
    t.autofit = False
    for j, w in enumerate(widths):
        t.columns[j].width = Cm(w)
    grid = t._tbl.tblGrid
    for j, gc in enumerate(grid.findall(qn("w:gridCol"))):
        gc.set(qn("w:w"), str(int(widths[j] * 567)))
    for i, r in enumerate(rows):
        for j, c in enumerate(r):
            cell = t.cell(i, j); cell.width = Cm(widths[j])
            p = cell.paragraphs[0]; p.paragraph_format.space_after = Pt(0); p.paragraph_format.line_spacing = 1.05
            hdr = header and i == 0
            if j in mono and not hdr:
                rr = p.add_run(str(c)); rr.font.name = M; rr.font.size = Pt(size - 1)
            else:
                runs(p, str(c), size=size, color=MUTE if hdr else INK, bold=hdr or (first_bold and j == 0 and not hdr))
            border(cell, bottom=(8 if hdr else 4, "8C8C8C" if hdr else LINE))
        trPr = t.rows[i]._tr.get_or_add_trPr(); cs = OxmlElement("w:cantSplit"); trPr.append(cs)
        if hdr:
            th = OxmlElement("w:tblHeader"); trPr.append(th)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def QUOTE(src, lines):
    p = doc.add_paragraph(); runs(p, "Trích " + src, size=9.5, color=MUTE, bold=True)
    p.paragraph_format.space_after = Pt(1); p.paragraph_format.keep_with_next = True
    for i, l in enumerate(lines):
        q = doc.add_paragraph(); r = q.add_run(l); r.font.name = M; r.font.size = Pt(9.5)
        q.paragraph_format.left_indent = Cm(0.5); q.paragraph_format.space_after = Pt(0 if i < len(lines) - 1 else 8)
        q.paragraph_format.line_spacing = 1.0
        shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:fill"), "F0F0F0"); q._p.get_or_add_pPr().append(shd)


def field(p, instr):
    r = p.add_run(); f1 = OxmlElement("w:fldChar"); f1.set(qn("w:fldCharType"), "begin"); r._r.append(f1)
    r = p.add_run(); it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = instr; r._r.append(it)
    r = p.add_run(); f2 = OxmlElement("w:fldChar"); f2.set(qn("w:fldCharType"), "separate"); r._r.append(f2)
    r = p.add_run("(Bấm chuột phải, chọn Update Field để cập nhật)" if "TOC" in instr else "1")
    r = p.add_run(); f3 = OxmlElement("w:fldChar"); f3.set(qn("w:fldCharType"), "end"); r._r.append(f3)


def pagebreak():
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


# Chân trang: tên báo cáo + số trang
fp = sec.footer.paragraphs[0]
runs(fp, "Flow thiết kế số có agent AI trên CHIA  ·  trang ", size=9, color=MUTE); field(fp, "PAGE")
for r in fp.runs:
    r.font.size = Pt(9); r.font.color.rgb = MUTE

# ================================================================ Bìa
for _ in range(7):
    doc.add_paragraph()
p = P("Flow thiết kế số có agent AI trên CHIA", size=28, bold=True, color=RGBColor(0x11, 0x11, 0x11))
p = P("Cluster CHIA, demo ALU và ASCON, SoC LiteX: cách chạy, input, output và kết quả đo", size=14, color=MUTE)
doc.add_paragraph()
p = P("●", size=14, color=RGBColor(0xC9, 0x8F, 0x00))
P("Giảng viên hướng dẫn: ThS. Phạm Thế Hùng", size=12)
P("Sinh viên: Phan Thành Nhân", size=12)
P("Ngày 11/12/2026", size=12, color=MUTE)
pagebreak()

P("Mục lục", size=17, bold=True)
field(doc.add_paragraph(), 'TOC \\o "1-2" \\h \\z \\u')
pagebreak()

# ================================================================ 1
H1("Mục tiêu và phạm vi")
P("Đề tài dùng framework CHIA để chạy một flow thiết kế vi mạch số mã nguồn mở cho cả FPGA và ASIC, rồi cho một agent AI "
  "(Claude) tối ưu từng bước của flow. Mỗi thiết kế đi qua mô phỏng (Sim), FPGA và ASIC. Mỗi bước có gate kiểm tra, "
  "và bước sau chỉ chạy khi bước trước qua gate. Agent chỉ đề xuất thay đổi, còn CHIA đo lại đề xuất đó trên công cụ thật "
  "rồi quyết định nhận hay loại.")
P("Báo cáo đi theo thứ tự: cách dựng cluster CHIA (mục 2), flow chạy thế nào và mỗi bước nhận gì, ra gì (mục 3), vòng agent "
  "(mục 4), rồi ba thiết kế đã chạy thật. Hai thiết kế đầu là RTL viết tay (mục 5 và 6), thiết kế thứ ba là một SoC sinh bằng "
  "LiteX (mục 7).")
T([["Thiết kế", "Mô tả", "Vai trò trong đề tài"],
   ["ALU 8 bit, NoCG và CG", "8 phép, pipeline 2 tầng; hai biến thể: clock enable thường (NoCG) và clock gating bằng ICG (CG)",
    "demo chính: nhỏ để mỗi bước chạy trong vài phút, có đủ Sim, FPGA, ASIC, agent và board"],
   ["ASCON", "lõi Ascon-AEAD128 giải mã và kiểm tag, bus 32 bit, khoảng 5 500 cell",
    "chứng minh flow dùng lại được: chỉ cần RTL, testbench và một file khai báo"],
   ["SoC LiteX (litex-soc-mini)", "VexRiscv, boot ROM 1 KiB, SRAM 4 KiB, firmware nằm trên thẻ microSD",
    "thiết kế cỡ SoC: thêm bước gen, macro SRAM ở ASIC, chạy trên board thật"]],
  [3.6, 6.4, 6.4], title="Ba thiết kế trong báo cáo")
P("Mọi số liệu trong báo cáo đo bằng công cụ thật trên một máy Bazzite (20 CPU, 23 GB RAM) và board Arty A7-100T. Vivado và "
  "OpenROAD ở đây tất định: chạy lại cùng đầu vào thì ra đúng từng số, nên so sánh giữa các lần chạy không cần trừ nhiễu đo. "
  "Agent thì không tất định, hai lần chạy agent có thể chọn hướng sửa khác nhau.")
P("Phạm vi: flow đi đủ RTL → GDS (ASIC) và RTL → netlist, bitstream (FPGA) với sign-off cơ bản. Đây chưa phải sign-off để "
  "tape-out; mục 8 liệt kê những phần còn thiếu.")

# ================================================================ 2
H1("Kiến trúc cluster CHIA")
H2("CHIA, Ray và Docker")
P("CHIA là framework co-design phần cứng và phần mềm của UC Berkeley, có agent AI, chạy trên Ray. Ray chia công việc thành "
  "task và giao task cho các worker. Ở đây mỗi worker là một container Docker chứa đúng bộ công cụ của một bước, nên gọi là "
  "một khối. Một task là một hàm Python được đánh dấu cần resource gì, ví dụ `vivado`; Ray chỉ đưa task đó tới khối có "
  "resource này.")
P("Driver là chương trình Python chạy trên máy thật (head). Driver gửi task, đợi kết quả, xét gate rồi quyết định có chạy "
  "bước tiếp theo hay không. Một job CHIA được gửi bằng `chia job submit`, kèm thư mục làm việc; Ray chép thư mục này vào "
  "mỗi container dưới dạng bản tạm.")
T([["Bước", "Việc xảy ra"],
   ["1", "Driver gọi task chạy mô phỏng, task này cần resource `verilator_run`"],
   ["2", "Ray gửi task tới container có resource đó (khối verilator)"],
   ["3", "Container chạy binary mô phỏng trong thư mục chạy chung và ghi log vào đó"],
   ["4", "Kết quả (PASS hay FAIL, số phép kiểm) trả về driver"],
   ["5", "Driver xét gate; chỉ khi qua gate thì task tiếp theo mới bắt đầu"]],
  [1.4, 15.0], title="Một task mô phỏng đi qua CHIA")

H2("Các khối của cluster")
P("Cluster chạy trên một máy, chia thành sáu khối bật tắt được. Ray head chạy trên máy thật, các khối là container trên "
  "cùng máy đó. Script `scripts/chia-up-blocks.py` kiểm công cụ, sinh file cấu hình cluster chỉ gồm các khối được chọn rồi "
  "gọi `chia up`.")
FIGR(FIG + "cluster.png", "Head, sáu khối và hai thư mục dùng chung")
T([["Khối", "Resource", "Image", "Công cụ", "Việc trong flow", "Bật bằng"],
   ["sim", "sim", "chia-litex", "Verilator 5.020", "lint, build testbench, GLS netlist ASIC", "luôn bật"],
   ["verilator", "verilator_run", "chia-verilator-run", "chạy binary mô phỏng", "chạy testbench đã build", "luôn bật"],
   ["vivado", "vivado", "chia-chisel-build + Vivado mount", "Vivado 2025.1", "synth, P&R, SAIF, GLS FPGA, bitstream", "--fpga"],
   ["asic", "asic", "chia-orfs (tự build)", "Yosys 0.68, OpenROAD, KLayout", "6 bước ORFS, DRC, LVS, STA", "--asic"],
   ["litex", "litex", "chia-litex + ~/tools/litex", "LiteX 2026.08, GCC RISC-V 10.2", "sinh SoC, biên dịch firmware và boot ROM", "--litex"],
   ["claude", "claude_creds", "chia-claude-code", "Claude Code (model opus)", "agent đọc báo cáo, sửa file", "bật mặc định"]],
  [1.7, 2.2, 3.4, 3.2, 4.0, 1.9], title="Sáu khối của cluster", size=9, mono=(5,))
P("Khối claude không có Verilator, Vivado hay ORFS. Agent vì vậy không tự build hay chạy thử được: nó chỉ sửa file, còn việc "
  "đo do CHIA làm ở các khối khác.")

H2("Công cụ trên host và thư mục chạy chung")
B(["Mọi công cụ nằm trên host ở `~/tools` (`OpenROAD-flow-scripts`, `Xilinx/2025.1`, `litex`) và được mount vào khối cần "
   "dùng, đúng đường dẫn thật. Vì thế có thể sửa công cụ bằng editor trên host mà không phải build lại image. Vivado được mount "
   "chỉ đọc. `~/tools` có thể nằm trên ổ ngoài; máy head hiện đặt nó trên một ổ USB 128 GB.",
   "Thư mục chạy chung `WORK_DIR` (mặc định `~/chia_demo`) được mount ghi được vào mọi khối. Bước trước ghi kết quả vào đây "
   "và bước sau đọc từ đây: binary mô phỏng, log, VCD, bitstream, GDS, báo cáo, và cả các file agent sửa.",
   "Kết quả mỗi lần chạy nằm ở `<WORK_DIR>/<nhóm>/<project>/<run_id>/`, ví dụ `~/chia_demo/demo-alu/NoCG/baseline-20261208-203912/`."])
H2("Bật và tắt cluster")
P("Mọi lệnh chạy trong env `chia_env` (Python 3.10.19, Ray 2.54.0, `chialoops` 2.0.1). Ray kiểm phiên bản Python của worker "
  "phải khớp head tới bản vá.")
T([["Việc", "Lệnh"],
   ["Bật đủ khối", "python scripts/chia-up-blocks.py --fpga --asic --litex"],
   ["Kiểm các khối", "chia job submit --working-dir . -- python blocks_smoke.py --clean"],
   ["Tắt", "python scripts/chia-up-blocks.py --down"]],
  [3.0, 13.4], mono=(1,), title="Lệnh bật, kiểm tra và tắt cluster")
P("Tên container có dạng `chia-<khối>-<user>-0`. Container asic bị giới hạn RAM bằng `ASIC_MEM` (mặc định 12 GB) để flow "
  "dùng quá bộ nhớ thì chỉ container đó bị dừng, máy vẫn chạy bình thường.")

# ================================================================ 3
H1("Flow Sim → FPGA → ASIC")
H2("Khung pha")
P("Mọi project đi theo cùng một khung. Sim luôn chạy trước và là gate cho mọi thay đổi. Sau Sim, project rẽ sang FPGA, ASIC "
  "hoặc cả hai; hai nhánh cùng xuất phát từ kết quả Sim, không nối tiếp nhau. Lý do tách hai nhánh là tối ưu cho FPGA "
  "thường không chuyển được sang ASIC: tài nguyên FPGA (LUT, FF) không tương ứng với diện tích ASIC, và timing FPGA phụ "
  "thuộc chủ yếu vào routing. Demo ALU cho thấy rõ điều này: clock gating làm ASIC tốt hơn nhưng làm FPGA kém đi (mục 5).")
FIGR(FIG + "flow.png", "Flow và gate của từng bước; bước gen chỉ có ở project SoC")
P("Thay đổi chỉ dành cho một nhánh (primitive của Xilinx, macro SRAM) phải tắt được bằng cấu hình, để không lẫn sang nhánh kia. "
  "Kết quả đo gắn với hash của nguồn phần cứng (`hw_sha`), nên phần cứng đã đo thì không đo lại.")

H2("Project khai báo gì")
P("Một khối RTL chỉ cần ba thứ: RTL, một testbench tự kiểm và file `project.yaml`. Các file còn lại flow tự sinh trong thư mục "
  "chạy: script mô phỏng `run_sim.sh`, `config.mk` và SDC cho ORFS, `build.tcl` cho Vivado chế độ out-of-context. File "
  "`project.yaml` chỉ chứa số liệu: tên top (`dut`), clock, part FPGA, platform ASIC, regex PASS/FAIL, mô tả cho agent. "
  "Khoá gõ sai hoặc sai kiểu bị báo lỗi trước khi gửi job. Lệnh `flow/new.py` tạo sẵn khung project.")
P("Testbench phải theo năm quy ước để flow dùng lại được nó ở mọi bước:")
N(["Tự kiểm và in kết quả: dòng `RESULT: PASS` hoặc `RESULT: FAIL`, hoặc dòng riêng khớp regex khai báo trong `project.yaml`.",
   "Chỉ đọc cổng của DUT. Testbench này còn chạy trên netlist (GLS), mà netlist không còn tên tín hiệu bên trong.",
   "Kiểu và hằng dùng chung đặt trong file `.svh` hoặc `.vh` riêng.",
   "Giữ reset ít nhất 100 ns, vì netlist Xilinx giữ mọi flop trong reset toàn cục (GSR) 100 ns đầu.",
   "Một clock, SystemVerilog mà Verilator 5.020 và Yosys 0.68 đọc được."])
T([["Việc", "Lệnh"],
   ["Tạo project", "python flow/new.py projects/<p> --top <mod> --rtl <files> --tb <tb> --clock clk:10"],
   ["Baseline", "python flow/run.py projects/<p> baseline"],
   ["Agent", "python flow/run.py projects/<p> agent --rounds 2"],
   ["Lên board", "python flow/run.py projects/<p> board"],
   ["Dọn đĩa", "python flow/clean_runs.py --only <p>"]],
  [2.6, 13.8], mono=(1,), title="Các lệnh của flow, chạy trên head trong chia_env")

H2("Input, output và gate của từng bước")
T([["Bước", "Input", "Output", "Gate"],
   ["gen (SoC)", "project.yaml (CPU, ROM, SRAM, boot), firmware C", "Verilog SoC, file nạp ROM, ảnh firmware", "SoC, firmware, boot ROM build được; firmware vừa SRAM"],
   ["Sim", "RTL, testbench, module functional coverage (tuỳ chọn)", "sim.log có dòng RESULT, coverage line/toggle/branch, VCD, báo cáo lint", "lint không lỗi (ALU: -Wall sạch); testbench PASS"],
   ["FPGA", "RTL, part, clock, build.tcl", "netlist sau route hoặc bitstream; báo cáo timing, util, methodology, power; log GLS", "WNS, WHS ≥ 0; methodology 0 critical; GLS PASS"],
   ["ASIC", "RTL, config.mk, SDC, sky130hd", "GDS, ảnh layout, báo cáo ORFS, kết quả DRC, LVS, STA, GLS", "GDS; router DRC 0; antenna 0; DRC KLayout 0; LVS khớp; STA ≥ 0; GLS PASS"]],
  [1.9, 4.4, 5.3, 4.8], title="Input, output và gate của từng bước", size=9)
P("Sim chạy ở hai khối: khối sim lint và build testbench bằng Verilator, khối verilator chạy binary. Coverage line, toggle, "
  "branch đo trên DUT; project có thể thêm module functional coverage (bin) gắn vào DUT bằng `bind`.")
P("FPGA chạy một task trên khối vivado: synth, place, route, báo cáo, rồi chạy chính testbench Sim trên netlist sau route "
  "bằng xsim. Lần chạy đó vừa là GLS vừa ghi file SAIF (mức chuyển mạch của từng net), và Vivado tính công suất động từ "
  "SAIF thay cho ước lượng vector-less. Ở baseline, timing hay methodology chưa đạt chỉ là cảnh báo; ở vòng agent thì là gate.")
P("ASIC chạy OpenROAD-flow-scripts trên sky130hd thành sáu task lần lượt: synth, floorplan, place, CTS, route, finish. Sau "
  "finish, bốn phép kiểm chạy song song: DRC bằng KLayout, LVS (layout so với netlist), STA đọc SPEF sau route ở hai corner "
  "(tt và tt + OCV ±10 %), và GLS trên `6_final.v`. GLS ASIC chạy năm lần với giá trị đầu toàn 0, toàn 1 và ba seed ngẫu "
  "nhiên, để bắt flop thiếu reset. Công suất ASIC là ước lượng vector-less của OpenROAD.")

H2("Theo dõi lần chạy")
P("Lệnh `flow/run.py` gửi job rồi mở trang `status.html` trên trình duyệt. Trang tự làm mới, cho thấy bước nào đang chạy, gate "
  "nào đã qua, timeline của từng task theo khối và bảng số liệu. Mọi số cũng ghi vào `results/baseline.json` hoặc "
  "`results/agent.json`, và vòng agent có thêm `results/compare.md`.")
FIGR(IMG + "status_nocg_baseline.png", "Trang status của lần chạy baseline chỉ có Sim, ALU NoCG", w=14)

# ================================================================ 4
H1("Vòng agent")
H2("Một vòng gồm những gì")
P("Lệnh `agent --rounds 2` lấy baseline gần nhất có kết quả OK làm mốc, rồi đi lần lượt Sim, FPGA, ASIC. Mỗi bước có tối đa "
  "hai vòng. Vòng được nhận trở thành bản tốt nhất cho vòng sau và cho bước sau.")
FIGR(FIG + "agent_loop.png", "Sáu bước của một vòng agent")
N(["Chép bản tốt nhất hiện tại sang thư mục của vòng (ví dụ `sim-r1/`).",
   "Task trên khối claude: Claude đọc báo cáo và lịch sử, sửa các file được phép ngay trong thư mục vòng.",
   "CHIA hoàn lại mọi sửa ngoài phạm vi và kiểm luật: không đổi part, clock, tên thiết kế, file nguồn RTL, SDC.",
   "Đo lại bước đó trên công cụ thật, ở khối tương ứng.",
   "Xét gate của bước. Vòng hỏng gate bị loại.",
   "So với bản tốt nhất theo luật nhận của bước, rồi nhận hoặc loại."])
H2("Agent nhận gì và ghi lại gì")
T([["File", "Nội dung"],
   ["TASK.md", "prompt: mô tả thiết kế (`agent.description`), gợi ý của project, file được sửa, luật nhận"],
   ["context/", "báo cáo của bản tốt nhất: log Sim và coverage, điểm chưa phủ, báo cáo Vivado, báo cáo ORFS"],
   ["lịch sử", "các vòng trước: agent sửa gì, số đo, lý do nhận hay loại, dòng lỗi nếu vòng hỏng"],
   ["summary.md", "agent tự giải thích đã đọc thấy gì, sửa gì, chờ kết quả gì"],
   ["changes.diff", "phần sửa còn lại sau khi CHIA hoàn lại sửa ngoài phạm vi"],
   ["stream.log", "toàn bộ phiên làm việc của Claude"]],
  [2.6, 13.8], mono=(0,), title="File trong thư mục agent của mỗi vòng")
H2("Agent được sửa gì")
T([["Bước", "Được sửa", "Khoá"],
   ["Sim", "testbench (RTL); firmware `soc/fw/*.c|h` (SoC, giữ nguyên các hàm kiểm bắt buộc)", "RTL, module functional coverage"],
   ["FPGA", "`build.tcl`, file `.v` mới chỉ dùng cho FPGA, `sources.f`; `soc/knobs.json` (biến thể CPU, SoC)", "RTL, vỏ FPGA, chân, clock, part"],
   ["ASIC", "`config.mk` (utilization, density, tuỳ chọn synth, CTS...); `soc/knobs.json` (SoC)", "tên thiết kế, nguồn, PDK, clock, biến gắn với macro"]],
  [1.6, 9.0, 5.8], title="Phạm vi sửa của agent")
P("Vì RTL bị khoá, mọi tối ưu chỉ cho FPGA phải nằm trong file mới ở thư mục `fpga/`, và không lan sang ASIC.")
H2("Luật nhận và loại")
T([["Bước", "Nhận khi"],
   ["Sim", "qua gate, có coverage tăng và không coverage nào giảm (ALU: số bin functional tăng; SoC: firmware chạy không quá 1,5 lần số chu kỳ baseline)"],
   ["FPGA", "qua gate; WNS và công suất động SAIF không kém, LUT+FF kém không quá 3 %, ít nhất một chỉ số tốt hơn"],
   ["ASIC", "qua gate; diện tích cell, diện tích die, công suất không kém quá 1 %, ít nhất một chỉ số tốt hơn quá 1 %"]],
  [1.6, 14.8], title="Luật nhận của từng bước")
P("Luật FPGA và ASIC ở trên là Pareto chặt. Từ 04/12/2026 có thêm luật đổi chác (`agent.tradeoff`): vòng có chỉ số kém hơn vẫn "
  "được nhận nếu mỗi chỉ số kém không quá 5 % và chỉ số lợi nhất lợi ít nhất 5 lần tổng phần kém (WNS tính theo % chu kỳ). "
  "Luật này chỉ áp cho các lần chạy từ ngày đó, tức là SoC ở mục 7. Kết quả ALU và ASCON chấm theo Pareto chặt và giữ nguyên.")
B(["FPGA: vòng có checksum route của Vivado trùng bản tốt nhất bị loại, vì agent đổi tuỳ chọn mà Vivado vẫn ra đúng thiết kế cũ.",
   "Khi phần cứng của bản tốt nhất khác baseline, bước FPGA hoặc ASIC mở đầu bằng vòng tham chiếu `r0`: đo lại bản tốt nhất, "
   "không có agent, để các vòng sau có mốc so sánh đúng."])

# ================================================================ 5
H1("Demo ALU 8 bit")
H2("Thiết kế")
P("ALU 8 bit có 8 phép (ADD, SUB, AND, OR, XOR, SHL, SHR, SLT), pipeline 2 tầng và cờ `zero`, `carry`, `valid`. Hai biến thể "
  "dùng chung testbench:")
B(["NoCG: thanh ghi đầu vào dùng clock enable. Khi `en = 0`, mux đưa giá trị cũ quay lại flop.",
   "CG: clock gating bằng module `icg`. Trong mô phỏng là latch + AND, ở ASIC là cell `sky130_fd_sc_hd__dlclkp`. Khi `en = 0`, "
   "clock của flop dừng hẳn và không cần mux hồi tiếp."])
P("Testbench tự kiểm so với mô hình tham chiếu viết riêng: seed 1, 20 000 chu kỳ, `en` bật 30 % số chu kỳ. Module functional "
  "coverage có 55 bin (NoCG) và 57 bin (CG). FPGA chạy trên Artix-7 100T với vỏ `fpga_top`: LFSR sinh phép và toán hạng ngẫu "
  "nhiên, MISR gộp mọi kết quả thành một chữ ký, 4 LED báo PASS, FAIL, xong. ASIC chạy sky130hd ở 10 ns.")
H2("Baseline")
T([["Bước", "Chỉ số", "NoCG", "CG"],
   ["Sim", "kết quả, lint -Wall", "PASS, 0 cảnh báo", "PASS, 0 cảnh báo"],
   ["", "bin functional", "51/55", "51/57"],
   ["", "line, toggle, branch", "15/16, 62/62, 8/8", "14/15, 68/69, 8/10"],
   ["FPGA 188,7 MHz", "WNS (ns)", "0,588", "0 (latch mượn thời gian)"],
   ["", "methodology critical", "0", "2 (TIMING-14)"],
   ["", "công suất động SAIF (mW)", "5,575", "6,602"],
   ["", "LUT+FF", "280", "283"],
   ["ASIC 10 ns", "diện tích cell / die (µm²)", "3 078 / 7 534", "2 975 / 6 926"],
   ["", "số cell (ICG, buffer clock)", "356 (0, 9)", "306 (2, 18)"],
   ["", "setup slack tt / tt + OCV (ns)", "6,815 / 6,477", "6,957 / 6,789"],
   ["", "công suất (mW)", "0,368", "0,324"],
   ["", "DRC, antenna, LVS, GLS", "0, 0, khớp, PASS", "0, 0, khớp, PASS"]],
  [3.2, 5.2, 3.8, 4.2], title="Baseline ALU (Verilator 5.020, chạy lại 08/12/2026, trùng từng số các lần trước)", size=9.5)
QUOTE("log Sim, NoCG baseline", ["RESULT: PASS dut=NoCG_alu seed=1 cycles=20249 ... checked=6272 errors=0"])
P("Ở Sim hai biến thể cho cùng kết quả: mô phỏng RTL không thấy được chi phí của clock gating. Trên FPGA, CG kém hơn. ICG "
  "thành latch + AND trong LUT, clock bị gate rời mạng clock chuyên dụng và đi trên routing thường. WNS chỉ bằng 0 nhờ latch "
  "mượn thời gian, Vivado báo 2 lỗi critical TIMING-14 (LUT trên cây clock) nên CG trượt sign-off, và công suất động cao hơn "
  "18 %. Quét Fmax với ba cách gating cho thấy cách dùng clock enable của flop (biến thể `ce`) đạt Fmax cao nhất.")
FIGR(FIG + "alu_fpga_variants.png", "Fmax của ALU trên Artix-7 theo cách gating", w=11)
P("Trên ASIC thì ngược lại: ICG thay được mux hồi tiếp nên CG ít hơn 50 cell, diện tích giảm 3 % và công suất giảm 12 %. "
  "Đổi lại, số buffer clock gấp đôi. CTS của OpenROAD xử lý đúng cell ICG.")
QUOTE("log LVS, NoCG baseline", ["INFO : Congratulations! Netlists match."])

H2("Agent")
P("Agent chạy hai vòng mỗi bước với đủ gate sign-off (26/11/2026; bước ASIC của NoCG chạy lại 30/11/2026).")
T([["", "NoCG: baseline → agent", "CG: baseline → agent"],
   ["Sim: bin functional", "51/55 → 55/55 (r1)", "51/57 → 57/57, branch 8 → 10 (r1)"],
   ["Sim: số phép so sánh", "6 272 → 6 277", "6 272 → 6 305"],
   ["FPGA", "2 vòng loại, giữ baseline", "r1 nhận, r2 loại"],
   ["FPGA: WNS (ns), methodology", "0,588; 0", "0 → 0,524; 2 → 0"],
   ["FPGA: công suất SAIF (mW)", "5,575", "6,602 → 5,193 (−21,3 %)"],
   ["ASIC: diện tích die", "−38,4 % (7 534 → 4 642 µm²)", "−20,5 % (6 926 → 5 505 µm²)"],
   ["ASIC: diện tích cell, công suất", "−1,8 %, −1,3 %", "−3,7 %, −20,4 %"]],
  [5.0, 5.6, 5.8], title="Agent ALU so với baseline", size=9.5)
P("Sim: ở vòng 1 agent thêm khoảng 10 đến 15 phép kiểm đặt đúng chỗ còn thiếu: reset giữa lúc đang chạy, `en` đổi khi clock "
  "đang ở mức cao. Cả hai biến thể đạt đủ bin ngay vòng 1; vòng 2 không còn gì để phủ. Các phép kiểm mới sau đó chạy lại trên "
  "netlist ASIC (GLS) và vẫn PASS.")
QUOTE("log Sim, CG sau sim-r1", ["FCOV: hit=57 total=57", "FCOV_MISS: -"])
T([["Vòng", "Agent làm gì", "Đo được", "Kết quả"],
   ["NoCG r1", "tuỳ chọn Vivado trong build.tcl", "gần như không đổi", "loại"],
   ["NoCG r2", "file ALU riêng cho FPGA", "LUT+FF −7; WNS 0,588 → 0,456 ns", "loại"],
   ["CG r1", "đổi clock bị gate thành clock enable của flop (gated_clock_conversion của Vivado)", "critical 2 → 0; WNS 0 → 0,524 ns; công suất −21,3 %; LUT+FF +1,4 %", "nhận"],
   ["CG r2", "build.tcl", "WNS tăng, công suất +12 %", "loại"]],
  [1.8, 5.8, 6.4, 2.4], title="Các vòng FPGA của agent", size=9.5)
P("Ở CG r1, agent tự đọc báo cáo Vivado, nhận ra latch và lỗi TIMING-14, rồi làm đúng khuyến nghị của AMD: gate bằng clock "
  "enable của flop, không đặt logic trên clock.")
QUOTE("summary của agent, CG fpga-r1 (viết trước khi build)", ['"WNS is exactly 0.000 ns only because the latch borrows time."'])
P("ASIC: agent chỉ sửa `config.mk`. NoCG r1 bật `ABC_AREA` và nâng `CORE_UTILIZATION` từ 40 lên 55 (die −27,5 %); r2 nâng "
  "utilization lên 65 và density 0,80 (die −38,4 %), cả hai vòng được nhận. CG r1 được nhận; CG r2 thu die thêm nhưng công "
  "suất tăng 2,7 % nên bị loại. Mọi vòng, kể cả vòng bị loại, đều qua đủ gate sign-off.")
FIGR(FIG + "alu_asic_agent.png", "Vòng ASIC tốt nhất của agent so với baseline (%)", w=11)
# 4 ảnh layout cùng tỉ lệ: cạnh ∝ √(die)
tbl = doc.add_table(rows=2, cols=4); tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
S = 3.6
for j, (f, a, t, n) in enumerate([("NoCG_baseline", 7534.24, "NoCG baseline", "7 534 µm²"), ("NoCG_agent", 4641.7, "NoCG agent", "4 642 µm²"),
                                  ("CG_baseline", 6925.57, "CG baseline", "6 926 µm²"), ("CG_agent", 5504.90, "CG agent", "5 505 µm²")]):
    c = tbl.cell(0, j); c.width = Cm(4.1)
    p = c.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(IMG + f + "_layout.png", width=Cm(S * (a / 7534.24) ** 0.5))
    q = tbl.cell(1, j).paragraphs[0]; q.alignment = WD_ALIGN_PARAGRAPH.CENTER
    runs(q, t + "\n" + n, size=9.5)
    for cc in (c, tbl.cell(1, j)):
        border(cc)
cap("Hình", "Layout ALU cùng tỉ lệ (cạnh ảnh tỉ lệ với căn bậc hai diện tích die). Ảnh NoCG agent là của lần chạy 21/11/2026, cùng die 4 642 µm²")

H2("Chạy trên board Arty A7-100T")
P("Ngoài bước FPGA của flow, ALU NoCG còn được nạp lên board Arty A7-100T (Rev E) thật qua JTAG. Lệnh `board` dựng một vỏ "
  "board riêng ở 100 MHz; bước FPGA của baseline và agent không đổi.")
B(["SW3 = 0: tự kiểm bằng LFSR + MISR, in chữ ký qua UART mỗi 128 khung.",
   "SW3 = 1: SW2..SW0 chọn phép; BTN0 sinh a, b ngẫu nhiên, BTN1 tăng a, BTN2 tăng b, BTN3 lặp lại. Mỗi lần bấm, vỏ so kết quả "
   "ALU với mô hình tham chiếu viết riêng, in một dòng UART và báo bằng LED RGB."])
T([["Chỉ số", "Giá trị"],
   ["Lần build board (board-20261209-132940)", "OK, 72,5 s"],
   ["LUT / FF", "621 / 398"],
   ["WNS / WHS ở 100 MHz", "3,821 / 0,145 ns"],
   ["Bitstream", "565 983 byte"],
   ["GLS vỏ board", "RESULT: PASS"],
   ["Tự kiểm trên board", "4 khung, chữ ký khớp"],
   ["Bấm tay (ADD, SUB)", "24 lần, đều PASS"]],
  [7.0, 9.4], title="ALU NoCG trên board thật, 09/12/2026")
QUOTE("log UART trên board", ["AUTO frames=0081 sig=EACBE87B exp=EACBE87B PASS", "#0013 SUB a=8B b=34 -> y=57 z=0 c=0 | ref y=57 z=0 c=0 | PASS"])
P("Bấm tay mới thử ADD và SUB; 6 phép còn lại đã có trong GLS của vỏ board và trong khung tự kiểm (chuỗi LFSR phủ cả 8 phép).")

# ================================================================ 6
H1("Thiết kế thứ hai: ASCON")
P("ASCON là lõi Ascon-AEAD128 chỉ giải mã và kiểm tag, bus 32 bit, mỗi chu kỳ một vòng Ascon-p, clock 10 ns. Lõi này chưa từng "
  "chạy với CHIA. Mục đích là kiểm tra flow dùng lại được: project chỉ gồm RTL, testbench và `project.yaml` khoảng 20 dòng, "
  "không sửa gì trong `flow/`. FPGA chạy out-of-context (không vỏ board, không bitstream).")
P("Logic không đổi. Testbench phải sửa ba chỗ để chạy được trên netlist: tách khai báo chung ra `ascon_pkg.svh`, chờ cổng "
  "`auth_valid` thay vì đọc trạng thái FSM bên trong, và giữ reset 100 ns thay vì 20 ns.")
T([["Bước", "Baseline (chạy 2 lần, trùng từng số)"],
   ["Sim", "PASS; lint 12 cảnh báo, 0 lỗi; line 25/35, toggle 3 007/3 438, branch 44/60"],
   ["FPGA (Artix-7 100T, 100 MHz)", "LUT 1 592, FF 473; WNS 1,292 / WHS 0,217 ns (≈ 114,8 MHz); methodology 0 critical; công suất động SAIF 23,4 mW; GLS PASS"],
   ["ASIC (sky130hd, 10 ns)", "5 464 cell, 479 flop; cell / die 48 859 / 111 934 µm²; setup/hold 2,626/0,474 ns (tt), 2,088/0,430 ns (OCV); 9,96 mW; DRC 0, antenna 0, LVS khớp, GLS PASS"],
   ["Thời gian", "cả lần chạy 13,3 phút, route khoảng 10 phút; bốn phép kiểm sau finish chạy song song 41,7 s (lần lượt 72,4 s)"]],
  [4.6, 11.8], title="Baseline ASCON", size=9.5)
P("Agent chạy một vòng mỗi bước. Sim-r1 được nhận: agent tự viết mô hình tham chiếu Ascon-AEAD128 trong testbench và thêm 10 "
  "trường hợp biên (AD hoặc thông điệp rỗng, tag sai, dừng giữa chừng). Fpga-r1 bị loại (WNS 1,29 → 0,71 ns, công suất 23,4 → "
  "30,5 mW). Asic-r1 bị loại vì die giảm 15 % nhưng cell tăng 4,8 %. GLS ASIC của vòng ASIC chạy testbench mới của sim-r1 và PASS.")
FIGR(FIG + "ascon_cov.png", "Coverage ASCON trước và sau sim-r1", w=10)
QUOTE("summary của agent, ASCON sim-r1 (viết trước khi chạy)",
      ['"If it has a bug, the new checks will print [FAIL] and the round will be', ' rejected, not accepted with wrong values."'])
P("Kết quả cho thấy một thiết kế khoảng 5 000 cell qua được cùng các gate sign-off như ALU mà không phải viết vỏ hay script "
  "build riêng. Methodology của FPGA còn 120 cảnh báo TIMING-18 (chưa đặt độ trễ I/O), không có lỗi critical.")

# ================================================================ 7
H1("Thiết kế thứ ba: SoC LiteX")
H2("Kiến trúc")
P("`litex-soc-mini` là một SoC sinh bằng LiteX. Mục tiêu là đưa một SoC qua đủ bốn bước gen → Sim → FPGA → ASIC trên CHIA, có "
  "gate ở từng bước, chạy được trên board FPGA thật, rồi cho agent tối ưu từng bước.")
FIGR(FIG + "soc.png", "Khối của SoC và trình tự boot từ thẻ microSD")
T([["Thành phần", "Giá trị"],
   ["CPU", "VexRiscv `minimal` (RV32I, không cache, không MUL/DIV)"],
   ["Clock, reset", "100 MHz (10 ns) cho Sim, FPGA, ASIC; reset qua bộ đồng bộ 2 flop"],
   ["Bus", "Wishbone 32 bit, CSR ở 0xf0000000"],
   ["Boot ROM", "1 KiB ở 0x0, code 848 byte (assembly, không dùng stack)"],
   ["SRAM", "4 KiB ở 0x10000000: firmware, .bss, stack"],
   ["Thẻ microSD", "ngoài chip, chế độ SPI qua SPIMaster 8 bit của LiteX; ảnh firmware ghi thô từ sector 64"],
   ["Ngoại vi", "ctrl, UART 1 Mbaud, timer0, SPI thẻ SD"],
   ["SRAM ở ASIC", "2 macro efabless `sky130_sram_2kbyte_1rw1r_32x512_8` (683,1 × 416,5 µm mỗi macro), ghép theo bank"]],
  [3.4, 13.0], title="Thành phần của SoC")
P("Boot ROM khởi động thẻ theo chuẩn SD ở chế độ SPI: 80 xung SCK ở 400 kHz, CMD0, CMD8, lặp CMD55 + ACMD41 tới khi thẻ sẵn "
  "sàng, CMD58, CMD16. Sau đó SCK tăng lên 12,5 MHz và boot ROM đọc từng sector bằng CMD17 từ sector 64. Header ảnh có magic "
  "`CHIA` và số byte firmware; boot ROM chép firmware vào SRAM rồi nhảy tới đó. Firmware in `cpu test: ok`, `sram test: ok`, "
  "`timer test: ok`, gửi `RX?` và chờ trả lời `CHIA` (`uart_rx test: ok`), rồi in `CHIA FW DONE`. Lỗi ở bước nào thì boot ROM "
  "in `BOOT FAIL <mã>` rồi dừng.")
P("Firmware nằm trên thẻ nên đổi firmware không đổi phần cứng: ASIC không phải đo lại, còn trên board chỉ cần ghi lại thẻ và "
  "bấm RESET. Sim và FPGA dùng SRAM hành vi; chỉ nhánh ASIC thay bằng macro.")
H2("Bước gen và những gì khác ALU")
B(["gen chạy trên khối litex: LiteX sinh Verilog SoC, GCC RISC-V biên dịch firmware và boot ROM. Gate: build được và firmware vừa SRAM.",
   "Testbench do flow sinh: giải mã UART, mô hình thẻ SD theo chuẩn (CMD0 cần đủ 74 xung và CRC đúng, CMD8 cần CRC 0x87, ACMD41 "
   "bận 2 lần đầu, SCK nhanh hơn 400 kHz trước khi thẻ sẵn sàng là FAIL). Testbench reset SoC giữa chừng sau ký tự UART thứ 8, "
   "nên firmware boot hai lần.",
   "ASIC thay SRAM bằng macro: flow tách khối SRAM ra module riêng, sinh wrapper gọi macro, script tapcell và PDN riêng. DRC "
   "dùng deck precheck của efabless (gồm cả mật độ kim loại) và bỏ vi phạm nằm trong khung macro; LVS coi macro là hộp đen, chỉ "
   "kiểm dây nối vào chân.",
   "SAIF của FPGA chạy một tải cố định (bản sao firmware baseline), nên công suất FPGA giữa các vòng chỉ đổi theo phần cứng.",
   "Thêm bước board: vỏ board cho Arty A7-100T, thẻ qua module Pmod MicroSD ở cổng JD."])
T([["Bước", "Khối", "Gate"],
   ["gen", "litex", "SoC, firmware, boot ROM build được; firmware vừa SRAM"],
   ["Sim", "sim, verilator", "lint không lỗi; đủ 4 dòng kiểm, CHIA FW DONE, không FAIL hay BOOT FAIL, trong 4 triệu chu kỳ"],
   ["FPGA", "vivado", "WNS, WHS ≥ 0; methodology 0 critical; công suất SAIF; GLS trên netlist sau route"],
   ["ASIC", "asic, sim", "router DRC 0, antenna 0, DRC precheck sạch, LVS khớp, STA tt và tt + OCV ≥ 0, GLS 5 kiểu giá trị đầu"],
   ["board", "vivado", "timing vỏ board (cả chân SPI thẻ), bitstream, GLS vỏ board với mô hình thẻ SD"]],
  [1.6, 2.6, 12.2], title="Gate của SoC", size=9.5)

H2("Baseline")
P("Baseline `baseline-20261210-094859` cho `KẾT QUẢ: OK` sau 55,3 phút.")
T([["Bước", "Chỉ số", "Giá trị"],
   ["Sim", "kết quả", "PASS, 1 366 582 chu kỳ (2 lần boot, phần lớn là khởi động thẻ ở 400 kHz)"],
   ["", "firmware / ảnh trên thẻ / boot ROM", "1 432 / 1 440 (3 sector) / 848 byte"],
   ["", "line, branch (toàn SoC)", "801/906, 657/804"],
   ["FPGA 100 MHz", "LUT / FF / BUFG", "1 527 / 1 377 / 0"],
   ["", "WNS / WHS", "0,652 / 0,094 ns (Fmax ước lượng 107 MHz)"],
   ["", "methodology critical, GLS", "0, PASS"],
   ["", "công suất động SAIF / tổng", "21,222 / 105,267 mW"],
   ["ASIC sky130hd", "diện tích cell", "738 971 µm², trong đó 2 macro 569 077 µm²"],
   ["", "die, util", "1 759 540 µm², 42,23 %"],
   ["", "cell logic / flop / buffer clock", "12 181 / 2 787 / 563"],
   ["", "setup / hold, tt", "1,380 / 0,280 ns"],
   ["", "setup / hold, tt + OCV ±10 %", "0,806 / 0,101 ns"],
   ["", "công suất", "37,269 mW (vector-less)"],
   ["", "DRC, antenna, LVS, GLS", "sạch, 0, khớp (macro hộp đen, 30,4 phút), PASS cả 5 kiểu"]],
  [2.8, 5.2, 8.4], title="Baseline SoC", size=9.5)
P("Hai macro SRAM chiếm 569 077 µm² trong 738 971 µm² diện tích cell, nên phần lớn diện tích là bộ nhớ chứ không phải logic. "
  "LVS (KLayout, một luồng) là bước dài nhất, lâu hơn cả route.")
FIGR(IMG + "soc_baseline_layout.png", "Layout baseline SoC, chỉ vẽ kim loại và via; die 1 759 540 µm²", w=8.5)

H2("Chạy trên board Arty A7-100T")
P("Bitstream nạp qua JTAG từ máy cắm board bằng Vivado 2025.1, rồi firmware được ghi vào thẻ SD bằng `scripts/sdcard_write.sh`.")
T([["Bước", "Kết quả"],
   ["board trên cluster (board-20261210-135727)", "OK, Vivado 83 s; LUT 1 507, FF 1 404; WNS 1,366 / WHS 0,024 ns ở 100 MHz; slack chân SPI thẻ ra 2,103 / vào 3,159 ns; bitstream 606 147 byte; GLS vỏ board PASS"],
   ["1. Nạp bitstream", "qua JTAG, Vivado 2025.1"],
   ["2. Ghi firmware vào thẻ", "thẻ 8 GB, sector 64: ghi 1 440 byte, đọc lại khớp"],
   ["UART 1 Mbaud sau nút RESET", "đủ 4 phép kiểm ok và CHIA FW DONE: PASS"]],
  [5.2, 11.2], title="SoC trên board thật, 10/12/2026", size=9.5)
QUOTE("UART của board sau RESET", ["CHIA firmware", "cpu test: ok", "sram test: ok", "timer test: ok", "RX?", "uart_rx test: ok", "CHIA FW DONE"])
P("Trên phần cứng thật đã kiểm được: khởi động thẻ theo chuẩn SD, đọc firmware qua SPI ở 12,5 MHz, firmware chạy trong SRAM, "
  "UART hai chiều và bộ đồng bộ reset với nút RESET. Đây là bản FPGA; bản ASIC có macro SRAM mới qua mô phỏng gate-level.")

H2("Agent")
P("Lần chạy `agent-20261210-170434` (`--rounds 2`) cho `KẾT QUẢ: OK` sau 124,2 phút, 36 task, tối đa 5 task cùng lúc. Không có "
  "vòng tham chiếu r0 vì firmware mới không làm thay đổi phần cứng.")
T([["Vòng", "Agent sửa", "Line", "Branch", "Chu kỳ", "Firmware", "Kết quả"],
   ["baseline", "", "801", "657", "1 366 582", "1 432 B", ""],
   ["sim-r1", "thêm kiểm csr, exc (ecall, ngắt phần mềm, ngắt timer), alu, periph, spi", "828", "749", "2 331 240", "2 672 B", "loại"],
   ["sim-r2", "bỏ ngắt phần mềm, gộp còn csr và periph, rút gọn để vừa 5 sector", "828", "746", "1 853 944", "2 448 B", "nhận"]],
  [1.6, 6.4, 1.2, 1.3, 2.1, 1.8, 1.4], title="Các vòng Sim của SoC", size=9)
P("Sim-r1 hỏng hai chỗ: ngắt phần mềm MSIP không bao giờ tới vì RTL nối cứng 0, và firmware vượt giới hạn 2 049 873 chu kỳ. Ở "
  "vòng sau, agent đọc log, tự tìm ra cả hai lỗi và tính được mỗi sector 512 byte tốn khoảng 113 000 chu kỳ đọc thẻ, nên cắt "
  "firmware xuống 5 sector. Tổng cộng line tăng 801 → 828 (+3,4 %), branch 657 → 746 (+13,5 %); bốn phép kiểm bắt buộc giữ nguyên.")
FIGR(FIG + "soc_sim.png", "Coverage SoC theo vòng Sim", w=10)
T([["Vòng", "Agent sửa", "LUT", "WNS / WHS (ns)", "P động SAIF (mW)", "Kết quả"],
   ["baseline", "", "1 527", "0,652 / 0,094", "21,222", ""],
   ["fpga-r1", "power_opt_design; Explore cho opt, place, route; phys_opt AggressiveExplore", "1 562", "0,725 / 0,038", "21,066 (−0,7 %)", "nhận"],
   ["fpga-r2", "thêm synth PowerOptimized_high, opt ExploreWithRemap", "1 513", "0,648 / 0,038", "20,874 (−0,9 %)", "loại"]],
  [1.6, 6.6, 1.3, 2.4, 2.7, 1.8], title="Các vòng FPGA của SoC (FF giữ 1 377)", size=9)
P("Fpga-r1 tốt hơn cả WNS lẫn công suất, LUT tăng 2,3 % (dưới ngưỡng 3 %). Fpga-r2 giảm LUT+FF 1,7 % và công suất thêm 0,9 % "
  "nhưng WNS mất 0,8 % chu kỳ; luật đổi chác cần lợi ít nhất 5 lần hại nên vòng này bị loại.")
T([["Vòng", "Agent sửa", "Die (µm²)", "Buffer clock", "Setup tt + OCV (ns)", "P (mW)", "Kết quả"],
   ["baseline", "", "1 759 540", "563", "0,806", "37,27", ""],
   ["asic-r1", "CORE_UTILIZATION 40 → 55", "1 280 330", "660", "1,216", "38,88", "nhận (đổi chác)"],
   ["asic-r2", "CORE_UTILIZATION 55 → 65, CTS_BUF_LIST = clkbuf_4 clkbuf_8", "1 083 690", "953", "0,183", "38,40", "nhận"]],
  [1.6, 5.4, 2.1, 1.8, 2.3, 1.4, 2.2], title="Các vòng ASIC của SoC", size=9)
P("So với baseline: die giảm 38,4 % (1,76 → 1,08 mm²), cell giảm 1,5 %, công suất tăng 3,0 %. Asic-r1 được nhận theo luật đổi "
  "chác (die −27,2 % so với công suất +4,3 %). Asic-r2 tốt hơn r1 ở cả die và công suất: buffer clock nhỏ hơn làm số buffer "
  "tăng nhưng công suất clock giảm. Đổi lại, slack setup ở tt + OCV chỉ còn 0,183 ns. Mọi vòng qua đủ gate.")
tbl = doc.add_table(rows=2, cols=3); tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
S = 5.6
cells = [("chart", None, None), ("soc_baseline_layout", 1759540, "Baseline\n1 759 540 µm²"), ("soc_agent_layout", 1083690, "asic-r2\n1 083 690 µm²")]
for j, (f, a, t) in enumerate(cells):
    c = tbl.cell(0, j); p = c.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if f == "chart":
        p.add_run().add_picture(FIG + "soc_die.png", width=Cm(5.4))
    else:
        p.add_run().add_picture(IMG + f + ".png", width=Cm(S * (a / 1759540) ** 0.5))
    if t:
        runs(tbl.cell(1, j).paragraphs[0], t, size=9.5); tbl.cell(1, j).paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    for cc in (c, tbl.cell(1, j)):
        border(cc)
cap("Hình", "Die SoC theo vòng ASIC và layout baseline, asic-r2 cùng tỉ lệ (kim loại và via)")
T([["Việc", "Thời gian"],
   ["Claude, mỗi vòng", "Sim 276 s và 138 s; FPGA 26 s và 35 s; ASIC 37 s và 43 s"],
   ["Đo một vòng Sim (gen + build + chạy)", "9 s"],
   ["Đo một vòng FPGA", "khoảng 16 phút (impl 83–87 s, SAIF + GLS xsim 867–884 s)"],
   ["Đo một vòng ASIC", "42 phút (r1) và 52 phút (r2); route 10 và 19 phút, LVS 26 phút"]],
  [6.0, 10.4], title="Thời gian của lần chạy agent SoC", size=9.5)
P("Phần lớn thời gian là CHIA đo lại trên công cụ thật; Claude chỉ mất vài chục giây đến vài phút mỗi vòng.")

H2("Các mốc chính")
P("Cùng mục tiêu và cùng gate, SoC đổi cấu hình qua nhiều lần chạy thật trước khi tới bản hiện tại.")
T([["Mốc", "Cấu hình", "Cả flow", "Kết quả ASIC"],
   ["02/12", "firmware trong ROM 8 KiB (thành logic), SRAM 1 KiB bằng flop", "271 phút (route 4,05 giờ)", "29 580 cell, 99,6 mW"],
   ["03/12", "như trên, PLACE_DENSITY 0,5", "136 phút (route 1,79 giờ)", "30 010 cell, 101,9 mW"],
   ["03/12", "thử macro OpenRAM 64x256_8", "", "263 230 vi phạm DRC trên macro một mình, bỏ hướng này"],
   ["04/12", "ROM 8 KiB logic, SRAM = macro efabless", "(route 2,4 giờ)", "setup WS −0,018 ns (đường dBus → ROM), dừng ở gate"],
   ["10/12", "firmware trên thẻ SD, boot ROM 1 KiB, SRAM 4 KiB = 2 macro", "55,3 phút", "12 181 cell logic, 37,3 mW, đủ gate"]],
  [1.3, 6.2, 3.6, 5.3], title="Hành trình của SoC", size=9.5)
FIGR(FIG + "soc_time.png", "Thời gian cả flow baseline SoC qua các mốc", w=8)
B(["Firmware trong ROM làm ROM thành một khối logic tổ hợp lớn: firmware càng đầy thì route càng lâu, và đường dBus → ROM "
   "thành critical. Đưa firmware ra thẻ SD làm phần cứng ASIC không còn phụ thuộc firmware, route còn khoảng 10 đến 19 phút.",
   "SRAM bằng flop chiếm phần lớn cell. Macro efabless có DRC sạch theo deck precheck, đổi lại die lớn hơn (2 macro chiếm gần "
   "0,57 mm²) và agent phải thu die lại.",
   "Firmware ngoài chip chuyển chi phí sang thời gian mô phỏng: khởi động thẻ ở 400 kHz và đọc từng sector làm Sim lên 1,37 "
   "triệu chu kỳ. Vì vậy flow giới hạn số chu kỳ của firmware do agent viết."])

# ================================================================ 8
H1("Giới hạn")
B(["Chưa phải sign-off để tape-out. STA chỉ chạy tt và tt + OCV ±10 %, không có corner ss/ff thật. Với SoC, một lần thử corner "
   "ss_100C_1v60 cho thấy hụt setup khoảng 4 ns ở 100 MHz, và bản ASIC tốt nhất của agent còn slack tt + OCV 0,183 ns.",
   "GLS chạy zero-delay, không SDF; chưa có LEC giữa RTL và netlist.",
   "Công suất ASIC là ước lượng vector-less của OpenROAD, không dùng hoạt động thật như SAIF bên FPGA.",
   "Mới hỗ trợ một clock, chưa kiểm CDC và RDC.",
   "SoC: DRC và LVS bỏ qua phần bên trong macro SRAM (macro efabless đã qua precheck, chỉ có thư viện tt). Ảnh firmware trên thẻ "
   "không có checksum, chỉ kiểm magic và kích thước. Thẻ SD đời cũ (v1, dưới 2 GB) cho `BOOT FAIL 3`.",
   "FPGA của baseline và agent chạy out-of-context hoặc với vỏ tự kiểm; agent chưa tối ưu bản chạy trên board.",
   "Bin functional coverage của ALU viết tay. Agent không tất định; mỗi cấu hình mới chạy một lần.",
   "SoC chưa có pad ring (GDS là hard macro, chưa phải chip), không PLL, chưa phân tích IR drop, chưa có DFT."])

# ================================================================ 9
H1("Việc tiếp theo")
B(["Tối ưu RTL của SoC trong mức cho phép: giữ nguyên cổng, bản đồ bộ nhớ, trình tự boot thẻ SD, bốn phép kiểm và mọi gate; "
   "thử cấu hình VexRiscv, tham số ngoại vi LiteX, bỏ phần không dùng; đo bằng cùng flow baseline + agent và so với baseline "
   "hiện tại.",
   "Sau đó, khi có mục tiêu cụ thể: CRC cho ảnh firmware, công suất ASIC từ hoạt động của GLS thay cho vector-less, GLS có SDF, "
   "LEC, pad ring, DFT.",
   "Chạy cluster trên nhiều máy (worker ở máy khác trong LAN hoặc máy ảo qua Tailscale). Phần này mới có kế hoạch và script, "
   "chưa chạy thử."])

# Word hỏi cập nhật mục lục khi mở file
s_el = doc.settings.element
u = OxmlElement("w:updateFields"); u.set(qn("w:val"), "true"); s_el.append(u)
out = os.path.join(DOCS, "BaoCao_CHIA.docx")
doc.save(out)
print("written", os.path.abspath(out))
