# Áp bộ màu lưu đồ (navy CHIA, cam agent, xanh nhạt gate) và sửa chữ cho BaoCao_CHIA_DESLab.pptx bản người dùng sửa tay.
# Chạy: python3 src/vi_deslab_colors.py <vào.pptx> <ra.pptx> [--keep-colors]  (--keep-colors: chỉ sửa chữ, giữ màu)
import re, sys
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn
from lxml import etree

PRI, AG_BG, AG, EDGE, TXT, GATE, CONT, ARROW, EXT, BUS = (
    "003F88", "FDF1E1", "C26A00", "8FA6C9", "1F2A44", "E3EEF9", "F1F4F9", "5B6B85", "9AA3AE", "DDE5F0")


def solid(parent, val):
    for f in parent.findall(qn("a:solidFill")):
        parent.remove(f)
    sf = etree.SubElement(parent, qn("a:solidFill"))
    c = etree.SubElement(sf, qn("a:srgbClr")); c.set("val", val)
    return sf


def get_fill(sp):
    f = sp.spPr.find(qn("a:solidFill"))
    c = f.find(qn("a:srgbClr")) if f is not None else None
    return c.get("val").upper() if c is not None else None


def set_fill(sp, val):
    spPr = sp.spPr
    sf = solid(spPr, val)
    # solidFill phải đứng trước a:ln
    ln = spPr.find(qn("a:ln"))
    if ln is not None:
        ln.addprevious(sf)


def set_line(sp, val=None, dash=None, none=False):
    spPr = sp.spPr
    ln = spPr.find(qn("a:ln"))
    if ln is None:
        ln = etree.SubElement(spPr, qn("a:ln"))
    for k in list(ln):
        if k.tag in (qn("a:solidFill"), qn("a:noFill"), qn("a:prstDash")):
            ln.remove(k)
    if none:
        ln.insert(0, etree.Element(qn("a:noFill")))
        return
    sf = etree.Element(qn("a:solidFill")); c = etree.SubElement(sf, qn("a:srgbClr")); c.set("val", val)
    ln.insert(0, sf)
    if dash:
        d = etree.Element(qn("a:prstDash")); d.set("val", dash); sf.addnext(d)


def text_color(sh, val, only=None):
    for r in sh._element.iter(qn("a:rPr")):
        sf = r.find(qn("a:solidFill"))
        c = sf.find(qn("a:srgbClr")) if sf is not None else None
        if c is None or (only and c.get("val").upper() not in only):
            continue
        c.set("val", val)


def recolor(slide):
    for sh in slide.shapes:
        el = sh._element
        if el.tag == qn("p:cxnSp"):
            ln = el.spPr.find(qn("a:ln"))
            c = ln.find(qn("a:solidFill") + "/" + qn("a:srgbClr")) if ln is not None else None
            if c is not None:
                c.set("val", PRI if c.get("val").upper() in ("1B376C", "1E6E6A") else ARROW)
            continue
        if el.tag != qn("p:sp") or not sh.has_text_frame or el.spPr.find(qn("a:prstGeom")) is None:
            text_color(sh, TXT, {"1F1F1F"})
            continue
        t = sh.text_frame.text.strip()
        fill = get_fill(el)
        if t.lower().startswith("claude") or t.startswith("2. Claude"):
            set_fill(el, AG_BG); set_line(el, AG); text_color(sh, AG)
        elif fill == "1F1F1F":
            set_fill(el, PRI); set_line(el, PRI)
        elif t.startswith("DRC") or t.startswith("5. Gate"):
            set_fill(el, GATE); set_line(el, PRI); text_color(sh, TXT, {"1F1F1F"})
        elif t.startswith("Thẻ microSD"):
            set_line(el, EXT, dash="dash"); text_color(sh, TXT, {"1F1F1F"})
        elif fill in ("F0F0F0", "E1E8F3", "E3F1F0") and (t == "" or "chia_demo" in t):
            set_fill(el, CONT); set_line(el, none=True); text_color(sh, TXT, {"1F1F1F"})
        elif fill == "E3E3E3":
            set_fill(el, BUS); set_line(el, none=True); text_color(sh, TXT, {"1F1F1F"})
        elif fill == "FFFFFF":
            set_line(el, EDGE); text_color(sh, TXT, {"1F1F1F"})


def retext(slide, old, new):
    n = 0
    for sh in slide.shapes:
        if not sh.has_text_frame:
            continue
        for p in sh.text_frame.paragraphs:
            t = "".join(r.text for r in p.runs)
            if old in t and p.runs:
                p.runs[0].text = t.replace(old, new)
                for r in p.runs[1:]:
                    r._r.getparent().remove(r._r)
                n += 1
    assert n, old


prs = Presentation(sys.argv[1])
S = list(prs.slides)
N = len(S)
for s in S:
    for sh in s.shapes:
        if sh.has_text_frame:
            for p in sh.text_frame.paragraphs:
                for r in p.runs:
                    if re.fullmatch(r"\d+/\d+", r.text.strip()):
                        r.text = r.text.split("/")[0] + f"/{N}"
if "--keep-colors" not in sys.argv:
    for i in (3, 4, 5, 6, 11):
        recolor(S[i - 1])
retext(S[5], "cho vòng chạy và các bước sau", "cho vòng tiếp theo và các bước sau")
retext(S[12], "WNS mất 0,8 % chu kỳ.", "WNS mất 0,8 % chu kỳ: lợi chưa đủ 5 lần hại nên loại.")

# Giới hạn ở góc dưới phải slide 13
s13 = S[12]
bul = next(sh for sh in s13.shapes if sh.has_text_frame and sh.text_frame.text.startswith("asic-r1"))
bul.height = Inches(1.15)
lab = s13.shapes.add_textbox(Inches(9.0), Inches(5.2), Inches(3.5), Inches(0.3))
from pptx.enum.text import PP_ALIGN
lab.text_frame.word_wrap = True
lab.text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT
r = lab.text_frame.paragraphs[0].add_run(); r.text = "GIỚI HẠN"
r.font.size = Pt(11); r.font.bold = True; r.font.name = "Tahoma"; r.font.color.rgb = RGBColor.from_string(PRI)
tb = s13.shapes.add_textbox(Inches(9.0), Inches(5.5), Inches(3.5), Inches(1.3))
tf = tb.text_frame; tf.word_wrap = True
src_p = bul.text_frame.paragraphs[0]._p
rows = ["Chưa đủ sign-off tape-out: STA 2 corner, chưa SDF, LEC, CDC.",
        "Công suất ASIC tính vector-less; DRC/LVS bỏ qua bên trong macro.",
        "Agent không tất định, mỗi cấu hình mới chạy một lần."]
import copy
body = tf._txBody
for p in body.findall(qn("a:p")):
    body.remove(p)
for t in rows:
    p = copy.deepcopy(src_p)
    rs = p.findall(qn("a:r"))
    for x in rs[1:]:
        p.remove(x)
    rs[0].find(qn("a:t")).text = t
    body.append(p)
prs.save(sys.argv[2])
