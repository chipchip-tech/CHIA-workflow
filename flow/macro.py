"""macro.py - macro SRAM (OpenRAM, sky130) thay bộ nhớ SRAM của SoC LiteX ở nhánh ASIC (asic.sram_macro).

Quy ước (người dùng chốt 03/12/2026): SoC có macro thì không kiểm DRC/LVS bên trong macro (dùng sign-off của nhà cung
cấp macro), chỉ kiểm phần thiết kế của mình: DRC bỏ vi phạm nằm trọn trong khung macro, LVS coi macro là hộp đen.

Các bước:
  split_sram     (bước gen, khối litex) cắt khối "Memory sram" LiteX sinh trong <dut>.v ra module <dut>_sram
                 (rtl/<dut>_sram.v, hành vi y như cũ). Sim và FPGA dùng bản này.
  stage          (driver, khi chép cây nguồn) chép .gds .lef .lib .v của macro từ thư viện (asic.macro_lib) vào
                 <run_dir>/asic/macro/, deck DRC precheck vào asic/signoff/; sinh wrapper asic/<dut>_sram_macro.v (cùng
                 tên module <dut>_sram, gọi một macro, hoặc nhiều macro theo bank khi soc.sram_kib lớn hơn một macro),
                 tapcell.tcl, pdn.tcl, CDL hộp đen của macro.
  config_lines   dòng thêm vào config.mk: thay rtl/<dut>_sram.v bằng wrapper, ADDITIONAL_LEFS/LIBS/GDS, halo, tapcell, PDN.
  drc_filter     (asic_drc) bỏ vi phạm nằm trọn trong khung một instance macro, đếm riêng.
  lvs_deck       (asic_lvs) bản chép deck LVS Ruby của platform thêm blank_circuit("<macro>").
"""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

PRECHECK_DECK = "sky130A_mr.drc"           # efabless mpw_precheck, bản 2024.2.11_01.09 (decks/ của thư viện macro)
# Mật độ kim loại tối đa (clear-area density, li1..met5): check klayout_met_min_ca_density của efabless mpw_precheck
# (checks/drc_checks/klayout/met_min_ca_density.lydrc, commit 0941bdc 14/09/2024, Apache-2.0), chép nguyên văn vào kit.
DENSITY_DECK = "met_min_ca_density.lydrc"
KIT_ASIC = Path(__file__).resolve().parent / "kit" / "asic"
MACRO_EXT = (".gds", ".lef", ".v", "_TT_1p8V_25C.lib")

# Khối LiteX sinh cho SRAM tích hợp (litex 2026.08, Migen → Verilog). Sai một dòng là báo lỗi, không đoán.
_SRAM_RE = re.compile(
    r"//-+\n// Memory sram: (?P<words>\d+)-words x (?P<width>\d+)-bit\n//-+\n"
    r"// Port 0 \| Read: Sync  \| Write: Sync \| Mode: Write-First \| Write-Granularity: (?P<gran>\d+)\s*\n"
    r"reg \[(?P<w1>\d+):0\] sram\[0:(?P<d1>\d+)\];\n"
    r"initial begin\n\t\$readmemh\(\"(?P<init>[\w.]+)\", sram\);\nend\n"
    r"reg \[(?P<a1>\d+):0\] sram_adr0;\n"
    r"always @\(posedge (?P<clk>\w+)\) begin : mem_write_block\n"
    r"\tinteger we_index;\n"
    r"\tfor\(we_index = 0; we_index < (?P<nwe>\d+); we_index=we_index\+1\)\n"
    r"\t\tif \((?P<we>\w+)\[we_index\]\)\n"
    r"\t\t\tsram\[(?P<adr>\w+)\]\[we_index\*(?P<g2>\d+) \+: (?P<g3>\d+)\] <= (?P<dw>\w+)\[we_index\*\d+ \+: \d+\];\n"
    r"\tsram_adr0 <= (?P=adr);\n"
    r"end\n"
    r"assign (?P<dr>\w+) = sram\[sram_adr0\];\n")


def split_sram(rtl_dir: str, top_file: str, dut: str) -> dict:
    """Cắt khối SRAM khỏi rtl/<top_file>, ghi rtl/<dut>_sram.v. Trả {ok, file, words, width, ...} hoặc {ok: False, error}."""
    top = Path(rtl_dir, top_file)
    text = top.read_text()
    found = list(_SRAM_RE.finditer(text))
    if len(found) != 1:
        n = text.count("// Memory sram:")
        return {"ok": False, "error": f"{top_file}: thấy {n} khối 'Memory sram', khớp mẫu LiteX {len(found)} khối "
                                      "(cần đúng 1; LiteX đổi cách sinh bộ nhớ? xem flow/macro.py _SRAM_RE)"}
    m = found[0]
    words, width, gran = int(m["words"]), int(m["width"]), int(m["gran"])
    abits = int(m["a1"]) + 1
    if int(m["w1"]) + 1 != width or int(m["d1"]) + 1 != words or 1 << abits != words or \
            int(m["nwe"]) * gran != width or int(m["g2"]) != gran or int(m["g3"]) != gran:
        return {"ok": False, "error": f"khối SRAM không nhất quán: {m.group(0)[:200]}"}
    init = Path(rtl_dir, m["init"])
    if init.is_file() and init.read_text().strip():
        return {"ok": False, "error": f"{m['init']} có dữ liệu: macro không nạp sẵn nội dung được (SRAM phải trống)"}
    mod, nwe = f"{dut}_sram", int(m["nwe"])
    inst = (f"// SRAM tách ra module {mod} (flow/macro.py): nhánh ASIC thay bằng macro\n"
            f"{mod} {mod}_i (.clk({m['clk']}), .adr({m['adr']}), .we({m['we']}), .dat_w({m['dw']}), "
            f".dat_r({m['dr']}));\n")
    top.write_text(text[:m.start()] + inst + text[m.end():])
    beh = f"""// {mod}.v - SINH BỞI flow/macro.py: khối SRAM LiteX ({words} x {width} bit, ghi theo byte, đọc đồng bộ,
// write-first) tách khỏi {top_file}, hành vi giữ nguyên. Sim và FPGA dùng file này; ASIC dùng asic/{mod}_macro.v.
module {mod} (
    input  wire                clk,
    input  wire [{abits - 1}:0]          adr,
    input  wire [{nwe - 1}:0]          we,
    input  wire [{width - 1}:0]         dat_w,
    output wire [{width - 1}:0]         dat_r
);
reg [{width - 1}:0] sram[0:{words - 1}];
reg [{abits - 1}:0] sram_adr0;
always @(posedge clk) begin : mem_write_block
\tinteger we_index;
\tfor(we_index = 0; we_index < {nwe}; we_index=we_index+1)
\t\tif (we[we_index])
\t\t\tsram[adr][we_index*{gran} +: {gran}] <= dat_w[we_index*{gran} +: {gran}];
\tsram_adr0 <= adr;
end
assign dat_r = sram[sram_adr0];
endmodule
"""
    Path(rtl_dir, f"{mod}.v").write_text(beh)
    return {"ok": True, "file": f"{mod}.v", "words": words, "width": width, "gran": gran, "abits": abits}


# ---------------------------------------------------------------------------
# driver: chép file macro và sinh file của nhánh ASIC
# ---------------------------------------------------------------------------

def macro_params(vfile: Path) -> dict:
    """Tham số của model Verilog OpenRAM (DATA_WIDTH, ADDR_WIDTH, NUM_WMASKS) và tên các cổng."""
    t = vfile.read_text()
    p = {k: int(v) for k, v in re.findall(r"parameter\s+(DATA_WIDTH|ADDR_WIDTH|NUM_WMASKS)\s*=\s*(\d+)", t)}
    ports = set(re.findall(r"^\s*(?:input|output|inout)\b[^;]*?(\w+)\s*;", t, re.M))
    return {**p, "ports": ports}


def lef_pins(lef: Path, name: str) -> tuple[list[str], tuple[float, float]]:
    t = lef.read_text()
    m = re.search(rf"^MACRO\s+{re.escape(name)}\b(.*?)^END\s+{re.escape(name)}\b", t, re.M | re.S)
    if not m:
        raise SystemExit(f"LỖI: {lef} không có MACRO {name}")
    body = m.group(1)
    size = re.search(r"SIZE\s+([\d.]+)\s+BY\s+([\d.]+)", body)
    pins = re.findall(r"^\s*PIN\s+(\S+)", body, re.M)
    return pins, (float(size.group(1)), float(size.group(2)))


def lib_dir(cfg: dict) -> Path:
    return Path(os.path.realpath(os.path.expanduser(cfg["asic"]["macro_lib"])))


def stage(cfg: dict, dst: Path) -> None:
    """Chép file macro và deck vào thư mục chạy, sinh wrapper/tapcell/PDN/CDL. File đã có (vòng agent chép từ bản
    trước) thì giữ. Thiếu file trong thư viện thì dừng với lỗi rõ."""
    a, dut = cfg["asic"], cfg["dut"]
    name = a["sram_macro"]
    mdir, sdir = dst / "asic" / "macro", dst / "asic" / "signoff"
    sdir.mkdir(parents=True, exist_ok=True)
    if a["drc_deck"] == "precheck" and not (sdir / PRECHECK_DECK).is_file():
        f = lib_dir(cfg) / "decks" / PRECHECK_DECK
        if not f.is_file():
            raise SystemExit(f"LỖI: thiếu deck DRC precheck {f}")
        shutil.copy2(f, sdir / PRECHECK_DECK)
    if a["drc_deck"] == "precheck" and not (sdir / DENSITY_DECK).is_file():
        shutil.copy2(KIT_ASIC / DENSITY_DECK, sdir / DENSITY_DECK)
    if not name:
        return
    src = lib_dir(cfg) / name
    mdir.mkdir(parents=True, exist_ok=True)
    for ext in MACRO_EXT:
        f = src / f"{name}{ext}"
        if not (mdir / f.name).is_file():
            if not f.is_file():
                raise SystemExit(f"LỖI: thiếu {f} (thư viện macro asic.macro_lib; xem projects/litex-soc-mini/README.md)")
            shutil.copy2(f, mdir / f.name)

    p = macro_params(mdir / f"{name}.v")
    need = {"clk0", "csb0", "web0", "wmask0", "addr0", "din0", "dout0", "clk1", "csb1", "addr1"}
    if not need <= p["ports"] or not {"DATA_WIDTH", "ADDR_WIDTH", "NUM_WMASKS"} <= set(p):
        raise SystemExit(f"LỖI: {name}.v không phải macro OpenRAM 1rw1r (cần cổng {sorted(need)})")
    dw, aw, nm = p["DATA_WIDTH"], p["ADDR_WIDTH"], p["NUM_WMASKS"]
    mod = f"{dut}_sram"
    # SRAM LiteX: bus 32 bit, sram_kib KiB. Lớn hơn một macro thì ghép nhiều macro (bank), số bank là luỹ thừa của 2.
    words = int(cfg["soc"]["sram_kib"]) * 1024 // (dw // 8)
    nb = words // (1 << aw)
    if dw != 32 or nb < 1 or nb * (1 << aw) != words or nb & (nb - 1):
        raise SystemExit(f"LỖI: SRAM {cfg['soc']['sram_kib']} KiB không ghép được từ macro {name} "
                         f"({1 << aw} x {dw} bit): cần bus 32 bit và số macro là luỹ thừa của 2")
    ab = aw + (nb.bit_length() - 1)                      # số bit địa chỉ của SRAM LiteX
    hdr = f"""// {mod}_macro.v - SINH BỞI flow/macro.py: module {mod} (cùng cổng với rtl/{mod}.v, {words} x {dw} bit) gọi
// {nb} macro {name} ({1 << aw} x {dw} bit). Cổng 0 đọc/ghi: ghi khi có byte nào được ghi (web0 = ~|we), wmask0 = we.
// Macro chốt địa chỉ ở cạnh lên, dữ liệu đọc có trước cạnh lên kế tiếp: cùng độ trễ 1 chu kỳ như SRAM LiteX. Cổng 1
// (chỉ đọc) không dùng: csb1 = 1. Chân nguồn vccd1/vssd1 nối bằng PDN (asic/pdn.tcl).
module {mod} (
    input  wire          clk,
    input  wire [{ab - 1}:0]    adr,
    input  wire [{nm - 1}:0]    we,
    input  wire [{dw - 1}:0]   dat_w,
    output wire [{dw - 1}:0]   dat_r
);
"""
    if nb == 1:
        body = f"""wire [{dw - 1}:0] dout1_unused;
{name} sram_macro (
    .clk0(clk), .csb0(1'b0), .web0(~|we), .wmask0(we), .addr0(adr), .din0(dat_w), .dout0(dat_r),
    .clk1(clk), .csb1(1'b1), .addr1({aw}'d0), .dout1(dout1_unused)
);
"""
    else:
        sb = ab - aw
        body = (f"// {nb} bank theo bit địa chỉ cao adr[{ab - 1}:{aw}]: chỉ bank được chọn bật chip (csb0 = 0); chọn bank chốt\n"
                f"// ở cạnh lên để chọn dữ liệu đọc ở chu kỳ sau (khớp độ trễ đọc của macro).\n"
                f"wire [{sb - 1}:0] bank = adr[{ab - 1}:{aw}];\n"
                f"reg  [{sb - 1}:0] bank_q;\n"
                f"always @(posedge clk) bank_q <= bank;\n"
                f"wire [{nb * dw - 1}:0] dout0, dout1_unused;\n"
                f"assign dat_r = dout0[bank_q * {dw} +: {dw}];\n")
        for i in range(nb):
            body += (f"{name} sram_macro_{i} (\n"
                     f"    .clk0(clk), .csb0(bank != {sb}'d{i}), .web0(~|we), .wmask0(we), .addr0(adr[{aw - 1}:0]),\n"
                     f"    .din0(dat_w), .dout0(dout0[{i * dw} +: {dw}]),\n"
                     f"    .clk1(clk), .csb1(1'b1), .addr1({aw}'d0), .dout1(dout1_unused[{i * dw} +: {dw}])\n);\n")
    _put(dst / "asic" / f"{mod}_macro.v", hdr + body + "endmodule\n")
    h = float(a["macro_halo_um"])
    base = f'tapcell -distance 14 -tapcell_master "$::env(TAP_CELL_NAME)" -halo_width_x {h:g} -halo_width_y {h:g}'
    _put(dst / "asic" / "tapcell.tcl",
         "# tapcell.tcl - SINH BỞI flow/macro.py: như tapcell của sky130hd, cắt row trong halo macro và bỏ mảnh row\n"
         "# ngắn hơn 2 x halo (mảnh row hẹp giữa mép core và macro làm PDN lỗi PDN-0179, docs/fakeram-sky130.md của nhánh project/soc-fmax-sky130).\n"
         f"if {{[catch {{{base} -row_min_width {2 * h:g}}} e]}} {{\n"
         '  puts "tapcell -row_min_width lỗi ($e), chạy lại không có"\n'
         f"  {base}\n}}\n")
    _put(dst / "asic" / "pdn.tcl",
         "# pdn.tcl - SINH BỞI flow/macro.py: nối chân nguồn macro OpenRAM (vccd1, vssd1) vào VDD/VSS rồi dùng PDN\n"
         "# của platform (lưới macro met4-met5 có sẵn trong đó).\n"
         "add_global_connection -net {VDD} -inst_pattern {.*} -pin_pattern {^vccd1$} -power\n"
         "add_global_connection -net {VSS} -inst_pattern {.*} -pin_pattern {^vssd1$} -ground\n"
         "global_connect\n"
         'puts "CHIA_MACRO_PDN: vccd1/vssd1 -> VDD/VSS"\n'
         "source $::env(PLATFORM_DIR)/pdn.tcl\n")
    pins, _ = lef_pins(mdir / f"{name}.lef", name)
    lines, cur = [], f".SUBCKT {name}"
    for pn in pins:
        if len(cur) + len(pn) > 100:
            lines.append(cur)
            cur = "+"
        cur += " " + pn
    lines.append(cur)
    _put(sdir / f"{name}.cdl",
         f"* {name}.cdl - SINH BỞI flow/macro.py: hộp đen (chỉ chân, theo LEF) cho LVS cấp top; bên trong macro\n"
         "* dùng sign-off của nhà cung cấp (không kiểm lại).\n" + "\n".join(lines) + "\n.ENDS\n")


def _put(path: Path, text: str) -> None:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def config_lines(cfg: dict) -> tuple[dict, list[str]]:
    """(thay thế trong VERILOG_FILES, dòng thêm vào config.mk)."""
    a, dut = cfg["asic"], cfg["dut"]
    name, h = a["sram_macro"], float(a["macro_halo_um"])
    m = f"$(FLOW_PRJ_DIR)macro/{name}"
    return ({f"rtl/{dut}_sram.v": f"asic/{dut}_sram_macro.v"}, [
        f"# Macro SRAM {name} (asic.sram_macro, flow/macro.py): Yosys đọc .lib làm hộp đen.",
        f"export ADDITIONAL_LEFS    = {m}.lef",
        f"export ADDITIONAL_LIBS    = {m}_TT_1p8V_25C.lib",
        f"export ADDITIONAL_GDS     = {m}.gds",
        f"export MACRO_PLACE_HALO   = {h:g} {h:g}",
        "export TAPCELL_TCL        = $(FLOW_PRJ_DIR)tapcell.tcl",
        "export PDN_TCL            = $(FLOW_PRJ_DIR)pdn.tcl",
    ])


# ---------------------------------------------------------------------------
# kiểm tra sau finish (khối asic)
# ---------------------------------------------------------------------------

PINS_RB = r"""# pins_drawn.rb - SINH BỞI flow/macro.py. Chép hình pin (datatype 16) của cell top sang lớp vẽ (datatype 20) và in
# khung các instance macro. ORFS ghi pin DEF (vốn là kim loại) chỉ ra lớp .pin của GDS; DRC precheck chỉ đọc lớp vẽ.
ly = RBA::Layout.new
ly.read($input)
top = ly.cell($top_cell) || ly.top_cell
[67, 68, 69, 70, 71, 72].each do |l|
  pin = ly.find_layer(l, 16)
  next if pin.nil?
  drw = ly.layer(l, 20)
  n = 0
  top.shapes(pin).each { |s| next if s.is_text?; top.shapes(drw).insert(s); n += 1 }
  puts "PINS_DRAWN #{l}/16 #{n}"
end
top.each_inst do |i|
  next unless i.cell.name == $macro
  b = i.dbbox
  puts "MACRO_BBOX #{i.cell.name} #{b.left} #{b.bottom} #{b.right} #{b.top}"
end
ly.write($output)
puts "PINS_DONE"
"""


def drc_filter(lyrdb: str, boxes: list[tuple[float, float, float, float]]) -> dict:
    """Đếm vi phạm trong report KLayout (.lyrdb), bỏ vi phạm có mọi toạ độ nằm trong khung một macro."""
    db = Path(lyrdb).read_text(errors="replace")
    items = db.split("<items>", 1)[1] if "<items>" in db else ""
    keep, drop = {}, {}
    for it in re.findall(r"<item>(.*?)</item>", items, re.S):
        cat = re.search(r"<category>'?([^<']+)'?</category>", it)
        cat = cat.group(1) if cat else "?"
        vals = " ".join(re.findall(r"<value>(.*?)</value>", it, re.S))
        pts = [(float(x), float(y)) for x, y in re.findall(r"(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)", vals)]
        inside = bool(pts) and any(all(b[0] <= x <= b[2] and b[1] <= y <= b[3] for x, y in pts) for b in boxes)
        d = drop if inside else keep
        d[cat] = d.get(cat, 0) + 1
    srt = lambda d: dict(sorted(d.items(), key=lambda kv: -kv[1])[:20])
    return {"drc_klayout": sum(keep.values()), "drc_rules": srt(keep),
            "drc_in_macro": sum(drop.values()), "drc_in_macro_rules": srt(drop)}


def lvs_deck(deck: str, macro: str, out: str, pins: list[str]) -> str | None:
    """Chép deck LVS Ruby của platform, coi macro là hộp đen. Trả lỗi hoặc None.

    - blank_circuit("<macro>") chèn trước lệnh đầu tiên trong align / netlist.simplify / compare (circuit blank không bị
      purge khi simplify). Hai lần: mẫu tên phân biệt hoa thường, còn netlist CDL (SPICE) đã bị viết hoa. Cả hai phía
      là "abstract" (chân có tên, không net) nên KLayout ghép chân theo tên.
    - Ngay trước compare: bên layout deck gán body toàn cục (VNB) thành chân của macro; LEF và CDL hộp đen không có chân
      này. Chân không có trong LEF bị bỏ (in ra log), sau khi ngắt nó ở mọi subcircuit gọi macro (không ngắt thì KLayout
      0.28 crash lúc so sánh).
    Thử trong sandbox (KLayout 0.28.16, deck sky130hd.lylvs, GDS tổng hợp): đúng thì khớp, chập hai net thì không khớp.
    """
    if deck.endswith(".py"):
        return f"deck LVS {deck} là Python: chưa hỗ trợ hộp đen macro (mới làm deck Ruby .lylvs)"
    t = Path(deck).read_text()
    m = re.search(r"^[ \t]*(?:align\b|netlist\.simplify\b|(?:if\s+!?\s*)?compare\b)", t, re.M)
    c = re.search(r"^[ \t]*(?:if\s+!?\s*|unless\s+)?compare\b", t, re.M)
    if not m or not c:
        return f"không thấy align / netlist.simplify / compare trong {deck}"
    blank = (f"# flow/macro.py: macro {macro} là hộp đen (bên trong dùng sign-off của nhà cung cấp)\n"
             f'blank_circuit("{macro}")\nblank_circuit("{macro.upper()}")\n')
    prune = (f"# flow/macro.py: hộp đen {macro} chỉ giữ chân có trong LEF\n"
             f"_bb_pins = %w({' '.join(pins)})\n"
             f'_bb = netlist.circuit_by_name("{macro}")\n'
             f'raise "LVS: không thấy circuit macro {macro} trong layout" unless _bb\n'
             "_bb.each_pin.to_a.each do |_p|\n"
             "  next if _bb_pins.include?(_p.name)\n"
             '  puts "LVS hộp đen: bỏ chân #{_p.name.inspect} của macro (không có trong LEF)"\n'
             "  _bb.each_ref { |_sc| _sc.disconnect_pin(_p) }\n"
             "  _bb.remove_pin(_p.id)\n"
             "end\n")
    if c.start() == m.start():
        res = t[:m.start()] + blank + prune + t[m.start():]
    else:
        res = t[:m.start()] + blank + t[m.start():c.start()] + prune + t[c.start():]
    Path(out).write_text(res)
    return None
