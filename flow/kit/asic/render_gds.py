# render_gds.py - vẽ GDS ra PNG bằng KLayout (không cần màn hình), cho trang trạng thái, slide, video.
#   klayout -zz -r render_gds.py -rd gds=<file.gds> -rd png=<file.png> [-rd lyp=<file.lyp>]
#           [-rd layers=68/20,69/20,...] [-rd png_zoom=<file.png>] [-rd zoom_um=80] [-rd size=2000]
# Hai ảnh:
#   png       toàn chip. Có `layers` thì chỉ hiện các lớp đó (thường là kim loại + via): ở độ phân giải này các lớp
#             FEOL (nwell, diff, poly, li1) của hàng trăm nghìn cell và filler phủ kín vùng lõi thành một mảng màu,
#             che mất dây và vị trí macro.
#   png_zoom  một ô vuông cạnh zoom_um (mặc định 80 µm, tối đa 1/6 cạnh chip) quanh chỗ cell logic dày nhất (không tính filler, tap, decap, macro), hiện đủ
#             mọi lớp: thấy từng cell và dây nối.
import pya

size = int(globals().get("size", 2000))  # noqa: F821 (biến từ -rd)
lv = pya.LayoutView()
lv.load_layout(gds, True)  # noqa: F821
lyp = globals().get("lyp", "")
if lyp:
    lv.load_layer_props(lyp)
else:
    lv.add_missing_layers()
lv.max_hier()
lv.set_config("background-color", "#000000")
lv.set_config("grid-visible", "false")
lv.set_config("text-visible", "false")


def show(pred):
    it = lv.begin_layers()
    while not it.at_end():
        lp = it.current()
        if not lp.has_children():
            n = lp.dup()
            n.visible = pred(lp)
            lv.set_layer_properties(it, n)
        it.next()


keep = {s.strip() for s in globals().get("layers", "").split(",") if s.strip()}
if keep:
    show(lambda lp: f"{lp.source_layer}/{lp.source_datatype}" in keep)
lv.zoom_fit()
lv.save_image(png, size, size)  # noqa: F821
print("RENDER_DONE", png)  # noqa: F821

png_zoom = globals().get("png_zoom", "")
if png_zoom:
    cv = lv.active_cellview()  # active_cellview_index là hàm ở KLayout 0.28, thuộc tính ở 0.30
    ly, top = cv.layout(), cv.cell
    die = top.dbbox()
    side = min(max(die.width(), die.height()) / 6.0, float(globals().get("zoom_um", 80)))
    # Đếm cell logic theo lưới ô cỡ `side`; macro là instance có bbox lớn hơn 1/4 ô.
    skip = ("fill", "decap", "tap", "tapvpwrvgnd", "diode")
    bins = {}
    for inst in top.each_inst():
        name = inst.cell.name.lower()
        if any(name.split("__")[-1].startswith(s) for s in skip):
            continue
        b = inst.dbbox()
        if b.width() * b.height() > side * side / 4:
            continue
        c = b.center()
        k = (int((c.x - die.left) // side), int((c.y - die.bottom) // side))
        bins[k] = bins.get(k, 0) + 1
    if bins:
        (i, j), _ = max(bins.items(), key=lambda kv: kv[1])
        box = pya.DBox(die.left + i * side, die.bottom + j * side, die.left + (i + 1) * side, die.bottom + (j + 1) * side)
    else:
        box = die
    show(lambda lp: True)
    lv.zoom_box(box)
    lv.save_image(png_zoom, size, size)
    print("RENDER_ZOOM", png_zoom, f"{box.left:.0f},{box.bottom:.0f} {box.width():.0f}x{box.height():.0f} um")
