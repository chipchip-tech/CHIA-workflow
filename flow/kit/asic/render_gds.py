# render_gds.py - vẽ GDS ra PNG bằng KLayout (không cần màn hình), cho trang trạng thái, slide, video.
#   klayout -zz -r render_gds.py -rd gds=<file.gds> -rd png=<file.png> [-rd lyp=<file.lyp>]
#           [-rd layers=68/20,69/20,...] [-rd size=2000]
# Có `layers` thì chỉ hiện các lớp đó (thường là kim loại + via): ở độ phân giải toàn chip, các lớp FEOL (nwell, diff,
# poly, li1) của hàng trăm nghìn cell và filler phủ kín vùng lõi thành một mảng màu, che mất dây và vị trí macro.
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

