# Chuyển docs/BaoCao_CHIA.pptx (bản người dùng chốt, 20 slide) sang template DESLab, gom còn 15 slide.
# Giữ master/layout/logo của template; nội dung (shape, bảng, ảnh) chép từ bản báo cáo; màu nhấn patina -> navy,
# font -> Tahoma; biểu đồ thay bằng bản navy trong docs/fig_navy (FIG_OUT=docs/fig_navy FIG_ACCENT=navy src/report_vi_figs.py).
# Chạy: python3 src/vi_deslab.py <BaoCao.pptx> <Template_DESLab.pptx> <fig_navy> <ra.pptx>
import copy, hashlib, io, os, sys
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.oxml.ns import qn

SRC, TPL, FIG, OUT = sys.argv[1:5]
REPO_FIG = os.path.join(os.path.dirname(__file__), "..", "docs", "fig")
COLORS = {"1E6E6A": "1B376C", "E3F1F0": "E1E8F3"}
MONO = ("Courier New",)

src = Presentation(SRC)
prs = Presentation(TPL)

# Ảnh biểu đồ: md5 của bản patina trong docs/fig -> blob bản navy
navy = {}
for f in os.listdir(FIG):
    old = os.path.join(REPO_FIG, f)
    if os.path.exists(old):
        navy[hashlib.md5(open(old, "rb").read()).hexdigest()] = open(os.path.join(FIG, f), "rb").read()

# --- dọn template: giữ bìa (1) và cảm ơn (5), lấy mẫu ô số trang từ slide 2
tpl_slides = list(prs.slides)
# Ribbon đổi từ đỏ DESLab sang xanh logo khoa (003F88); bìa bỏ 2 logo (người dùng tự thêm sau)
RIBBON = "003F88"
for part_el in [l._element for l in prs.slide_layouts] + [s._element for s in tpl_slides]:
    for c in part_el.iter(qn("a:srgbClr")):
        if c.get("val", "").upper() == "E13B20":
            c.set("val", RIBBON)
_tl = prs.slide_layouts.get_by_name("Title Slide")
for sh in list(_tl.shapes):
    if sh.shape_type == 13:
        sh._element.getparent().remove(sh._element)
numsp = next(copy.deepcopy(s._element) for s in tpl_slides[1].shapes
             if s.is_placeholder and s.placeholder_format.idx == 12)
sldIdLst = prs.slides._sldIdLst
for s in tpl_slides[1:4]:
    for sid in list(sldIdLst):
        if prs.part.related_part(sid.rId) is s.part:
            prs.part.drop_rel(sid.rId)
            sldIdLst.remove(sid)
from pptx.opc.packuri import PackURI
tpl_slides[4].part.partname = PackURI("/ppt/slides/slide999.xml")  # tránh trùng tên với slide mới
LAYOUT = prs.slide_layouts.get_by_name("Title and Content")


def restyle(el):
    for c in el.iter(qn("a:srgbClr")):
        v = c.get("val", "").upper()
        if v in COLORS:
            c.set("val", COLORS[v])
    for tag in ("a:rPr", "a:defRPr", "a:endParaRPr"):
        for r in el.iter(qn(tag)):
            lat = r.find(qn("a:latin"))
            if lat is not None and lat.get("typeface") in MONO:
                continue
            if lat is None:
                lat = r.makeelement(qn("a:latin"), {})
                # a:latin phải đứng sau ln/fill/effect..., trước ea/cs/sym/hlink
                kids = [k for k in r if k.tag in (qn("a:ea"), qn("a:cs"), qn("a:sym"), qn("a:hlinkClick"), qn("a:hlinkMouseOver"), qn("a:rtl"), qn("a:extLst"))]
                if kids:
                    kids[0].addprevious(lat)
                else:
                    r.append(lat)
            lat.set("typeface", "Tahoma")
            for t in ("a:ea", "a:cs"):
                e = r.find(qn(t))
                if e is not None:
                    e.set("typeface", "Tahoma")


def put(dst, s_no, idx):
    """Chép shape idx của slide nguồn s_no sang slide dst, trả về shape mới."""
    sslide = src.slides[s_no - 1]
    sh = list(sslide.shapes)[idx]
    el = copy.deepcopy(sh._element)
    for blip in el.iter(qn("a:blip")):
        rid = blip.get(qn("r:embed"))
        blob = sslide.part.related_part(rid).blob
        blob = navy.get(hashlib.md5(blob).hexdigest(), blob)
        _, nrid = dst.part.get_or_add_image_part(io.BytesIO(blob))
        blip.set(qn("r:embed"), nrid)
    restyle(el)
    dst.shapes._spTree.append(el)
    return dst.shapes[-1]


def box(shp, x=None, y=None, w=None, h=None):
    if w is not None:
        w = Inches(w)
        if shp.has_table:
            k = w / shp.width
            for gc in shp._element.iter(qn("a:gridCol")):
                gc.set("w", str(int(int(gc.get("w")) * k)))
        if shp.shape_type == 13 and h is None:
            h = shp.height * w / shp.width / 914400
        shp.width = w
    if h is not None:
        shp.height = Inches(h)
    if x is not None:
        shp.left = Inches(x)
    if y is not None:
        shp.top = Inches(y)
    return shp


def shift(dst, s_no, idxs, dx=0.0, dy=0.0):
    for i in idxs:
        sh = put(dst, s_no, i)
        sh.left = Emu(sh.left + Inches(dx))
        sh.top = Emu(sh.top + Inches(dy))


def content(s_no):
    return range(3, len(src.slides[s_no - 1].shapes))


slides = []


def new(title):
    s = prs.slides.add_slide(LAYOUT)
    s.shapes.title.text = title
    slides.append(s)
    return s


# 2. Tổng quan
s = new("Tổng quan: mục tiêu và ba thiết kế"); shift(s, 2, content(2), dy=-0.3)
# 3. Cluster
s = new("Cấu trúc cluster CHIA"); shift(s, 3, content(3), dy=-0.3)
# 4. Flow + input/output/gate
s = new("Flow chạy và gate của từng bước")
shift(s, 4, range(4, 11), dy=-0.46)
box(put(s, 4, 3), 8.4, 1.0, 4.1, 2.3)
shift(s, 4, range(14, 28), dy=-2.1)
box(put(s, 6, 3), 0.85, 4.45, 11.65)
# 5. Project
s = new("Project khai báo gì"); shift(s, 5, content(5), dy=-0.3)
# 6. Vòng agent + luật nhận
s = new("Vòng agent và luật nhận")
shift(s, 8, range(5, 20), dy=-0.8)
box(put(s, 9, 3), 0.85, 3.35, 11.65)
box(put(s, 9, 4), 0.85, 5.15, 11.65, 1.7)
# 7. ALU baseline
s = new("Thiết kế và baseline của ALU 8 bit"); shift(s, 10, content(10), dy=-0.3)
# 8. ALU agent
s = new("Agent trên ALU: thêm phép kiểm, sửa clock gating, giảm die")
box(put(s, 11, 3), 0.85, 1.0, 5.4)
box(put(s, 11, 7), 6.6, 1.0, 5.9)
box(put(s, 12, 3), 0.85, 3.7, 3.9)
shift(s, 12, range(4, 8), dx=-0.75, dy=2.3)
box(put(s, 12, 13), 8.6, 3.8, 3.9, 2.9)
# 9. ALU board
s = new("Chạy ALU trên board Arty A7-100T"); shift(s, 13, content(13), dy=-0.3)
# 10. ASCON
s = new("Thử lõi ASCON mà không sửa flow"); shift(s, 14, content(14), dy=-0.3)
# 11. SoC kiến trúc
s = new("Kiến trúc SoC LiteX và trình tự boot"); shift(s, 15, content(15), dy=-0.3)
# 12. SoC baseline + board
s = new("SoC: baseline và chạy trên board")
box(put(s, 16, 3), 0.85, 1.0, 6.03)
box(put(s, 17, 3), 0.85, 3.55, 6.03)
box(put(s, 17, 4), 0.85, 5.3, 6.03, 0.9)
box(put(s, 16, 4), 7.25, 1.0, 2.6, 2.6)
box(put(s, 17, 5), 10.05, 1.0, 2.45, 0.3)
box(put(s, 17, 6), 10.05, 1.34, 2.45, 2.26)
box(put(s, 16, 5), 7.25, 3.85, 5.25, 1.8)
# 13. SoC agent
s = new("SoC: agent ở Sim, FPGA và ASIC")
box(put(s, 18, 3), 0.85, 1.0, 3.2)
box(put(s, 18, 5), 4.35, 1.0, 8.15)
box(put(s, 18, 6), 4.35, 2.55, 8.15, 0.5)
box(put(s, 18, 4), 4.35, 3.05, 8.15, 0.7)
box(put(s, 19, 3), 0.85, 3.95, 2.9)
box(put(s, 19, 4), 4.1, 3.95, 2.3, 2.3)
box(put(s, 19, 5), 4.1, 6.28, 2.3, 0.55)
box(put(s, 19, 6), 6.75, 4.45, 1.8, 1.8)
box(put(s, 19, 7), 6.5, 6.28, 2.3, 0.55)
box(put(s, 19, 8), 9.0, 3.95, 3.5, 2.6)
# 14. Giới hạn
s = new("Giới hạn và kế hoạch tiếp theo"); shift(s, 20, content(20), dy=-0.3)

# --- bìa
cover = tpl_slides[0]
for sh in cover.shapes:
    tf = None
    if sh.shape_type == 6:
        for g in sh.shapes:
            if g.has_text_frame and g.text_frame.text.strip():
                tf = g.text_frame
        if tf is not None:
            r = tf.paragraphs[0].runs[0]; r.text = "FLOW THIẾT KẾ SỐ CÓ AGENT AI TRÊN CHIA"; r.font.size = Pt(28)
            for x in tf.paragraphs[0].runs[1:]:
                x._r.getparent().remove(x._r)
    elif sh.has_text_frame and sh.text_frame.text.startswith("Project"):
        p = sh.text_frame.paragraphs[0]; p.runs[0].text = "Project: Cluster CHIA, demo ALU và ASCON, SoC LiteX"
        for x in p.runs[1:]:
            x._r.getparent().remove(x._r)
    elif sh.has_text_frame and sh.text_frame.text.startswith("Name"):
        rows = ["GVHD: PGS.TS Lê Đức Hùng, ThS. Phạm Thế Hùng", "Sinh viên: Phan Thành Nhân"]
        ps = sh.text_frame.paragraphs
        for p, t in zip(ps, rows):
            p.runs[0].text = t
            for x in p.runs[1:]:
                x._r.getparent().remove(x._r)
        for p in ps[len(rows):]:
            p._p.getparent().remove(p._p)
        sh.left = Inches(2.0); sh.width = Inches(8.33)

# --- thứ tự: bìa, nội dung, cảm ơn; số trang n/N
ids = list(sldIdLst)
thanks = ids[1]
sldIdLst.remove(thanks); sldIdLst.append(thanks)
N = len(sldIdLst)
for i, s in enumerate(slides, start=2):
    el = copy.deepcopy(numsp)
    s.shapes._spTree.append(el)
    ph = s.shapes[-1]
    para = ph.text_frame.paragraphs[0]._p
    for f in para.findall(qn("a:fld")):
        para.remove(f)
    r = ph.text_frame.paragraphs[0].runs
    r[0].text = f"{i}/{N}"
    for x in r[1:]:
        x._r.getparent().remove(x._r)
prs.save(OUT)
print("slides:", N)
