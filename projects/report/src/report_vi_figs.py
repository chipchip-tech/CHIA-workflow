# Hình cho báo cáo tiếng Việt (docs/BaoCao_CHIA.docx): sơ đồ và biểu đồ, style "Paper and Instruments"
# (xám + xanh patina, Calibri/Carlito). Số liệu lấy từ các deck đã chốt và REPORT.md của từng project.
# Chạy: python3 src/report_vi_figs.py  -> docs/fig/*.png
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

OUT = os.environ.get("FIG_OUT") or os.path.join(os.path.dirname(__file__), "..", "docs", "fig")
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"font.family": ["Carlito", "DejaVu Sans"], "font.size": 11})
INK, MUTE, LINE, EDGE, SOFT, BAR, PAT, PALE = "#1F1F1F", "#5E5E5E", "#E3E3E3", "#8C8C8C", "#F0F0F0", "#BDBDBD", "#1E6E6A", "#E3F1F0"
# FIG_ACCENT=navy: màu nhấn xanh navy cho bản theo template DESLab
if os.environ.get("FIG_ACCENT") == "navy":
    PAT, PALE = "#1B376C", "#E1E8F3"


def box(ax, x, y, w, h, a, b=None, dark=False, fill=None, fs=11):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.08",
                                fc=fill or (INK if dark else "white"), ec=INK if dark else EDGE, lw=0.9))
    c = "white" if dark else INK
    if b:
        ax.text(x + w / 2, y + h * 0.62, a, ha="center", va="center", color=c, fontsize=fs, weight="bold")
        ax.text(x + w / 2, y + h * 0.3, b, ha="center", va="center", color="#E6E6E6" if dark else MUTE, fontsize=fs - 2)
    else:
        ax.text(x + w / 2, y + h / 2, a, ha="center", va="center", color=c, fontsize=fs, weight="bold")


def arrow(ax, x1, y1, x2, y2, label=None, dy=0.12):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color=EDGE, lw=1.1))
    if label:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + dy, label, ha="center", va="bottom", fontsize=9, color=MUTE)


def canvas(w, h):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, w); ax.set_ylim(0, h); ax.axis("off")
    return fig, ax


def save(fig, name):
    fig.savefig(os.path.join(OUT, name), dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# 1. Cluster
fig, ax = canvas(10, 5.6)
box(ax, 2.6, 4.45, 4.8, 0.85, "Head: máy thật (Bazzite)", "Ray head · driver flow/run.py · trang status", dark=True)
ws = [("sim", "Verilator 5.020\nlint, build, GLS ASIC"), ("verilator", "chạy binary\nmô phỏng"), ("vivado", "Vivado 2025.1\nFPGA, SAIF, GLS"),
      ("asic", "Yosys, OpenROAD\nKLayout"), ("litex", "LiteX 2026.08\nGCC RISC-V"), ("claude", "Claude Code\nagent sửa file")]
for i, (a, b) in enumerate(ws):
    x = 0.1 + i * 1.65
    ax.add_patch(FancyBboxPatch((x, 2.35), 1.5, 1.25, boxstyle="round,pad=0,rounding_size=0.08", fc="white", ec=EDGE, lw=0.9))
    ax.text(x + 0.75, 3.3, a, ha="center", va="center", fontsize=11, weight="bold", color=INK)
    ax.text(x + 0.75, 2.8, b, ha="center", va="center", fontsize=8.5, color=MUTE, linespacing=1.3)
    arrow(ax, 5.0, 4.45, x + 0.75, 3.6)
    ax.plot([x + 0.75, x + 0.75], [2.35, 1.5], color=LINE, lw=1.0, ls="--")
ax.text(7.55, 4.87, "SSH + docker: bật container\nRay: giao task theo resource", ha="left", va="center", fontsize=9, color=MUTE, linespacing=1.4)
ax.add_patch(FancyBboxPatch((0.1, 0.95), 9.75, 0.55, boxstyle="round,pad=0,rounding_size=0.06", fc=PALE, ec=PALE))
ax.text(4.97, 1.22, "WORK_DIR ~/chia_demo: thư mục chạy chung, mount ghi được vào mọi khối (RTL, log, bitstream, GDS, file agent sửa)",
        ha="center", va="center", fontsize=9.5, color=INK)
ax.add_patch(FancyBboxPatch((0.1, 0.15), 9.75, 0.55, boxstyle="round,pad=0,rounding_size=0.06", fc=SOFT, ec=LINE))
ax.text(4.97, 0.42, "~/tools trên host: OpenROAD-flow-scripts, Xilinx/2025.1, litex; mount đúng đường dẫn thật vào khối cần dùng",
        ha="center", va="center", fontsize=9.5, color=INK)
save(fig, "cluster.png")

# 2. Flow
fig, ax = canvas(10, 4.2)
box(ax, 0.1, 2.6, 1.6, 0.9, "gen", "chỉ SoC · litex")
box(ax, 2.2, 2.6, 1.7, 0.9, "Sim", "sim → verilator", dark=True)
box(ax, 4.6, 3.1, 2.0, 0.85, "FPGA", "vivado")
box(ax, 4.6, 1.95, 2.0, 0.85, "ASIC", "asic (+ GLS ở sim)")
arrow(ax, 1.7, 3.05, 2.2, 3.05); arrow(ax, 3.9, 3.15, 4.6, 3.5); arrow(ax, 3.9, 2.95, 4.6, 2.4)
ax.text(7.0, 3.85, "Gate FPGA", fontsize=10, weight="bold", color=PAT)
ax.text(7.0, 3.2, "WNS, WHS ≥ 0 · methodology 0 critical\nGLS netlist sau route PASS · công suất SAIF", fontsize=9, color=INK, linespacing=1.4)
ax.text(7.0, 2.55, "Gate ASIC", fontsize=10, weight="bold", color=PAT)
ax.text(7.0, 1.75, "GDS · router DRC 0 · antenna 0 · DRC KLayout\nLVS khớp · STA tt và tt + OCV ±10 %\nGLS trên 6_final.v PASS", fontsize=9, color=INK, linespacing=1.4)
ax.text(2.2, 2.5, "Gate Sim: lint không lỗi\ntestbench PASS, coverage", va="top", fontsize=9, color=MUTE, linespacing=1.4)
st = ["synth", "floorplan", "place", "cts", "route", "finish"]
for i, s in enumerate(st):
    x = 0.1 + i * 1.08
    box(ax, x, 0.3, 0.95, 0.55, s, fs=9.5)
    if i < len(st) - 1:
        arrow(ax, x + 0.95, 0.575, x + 1.08, 0.575)
arrow(ax, 6.43, 0.575, 6.75, 0.575)
box(ax, 6.75, 0.3, 3.1, 0.55, "DRC ‖ LVS ‖ STA ‖ GLS (song song)", fs=9.5, fill=PALE)
ax.text(0.1, 1.05, "Bước ASIC: 6 task ORFS lần lượt, sau finish bốn phép kiểm chạy cùng lúc", fontsize=9, color=MUTE)
save(fig, "flow.png")

# 3. Vòng agent
fig, ax = canvas(10, 2.3)
st = [("1. Chép", "bản tốt nhất"), ("2. Claude sửa", "file được phép"), ("3. CHIA hoàn lại", "sửa ngoài phạm vi"),
      ("4. Đo lại", "công cụ thật"), ("5. Gate", "qua / hỏng"), ("6. So sánh", "nhận / loại")]
for i, (a, b) in enumerate(st):
    x = 0.1 + i * 1.65
    box(ax, x, 0.9, 1.4, 0.95, a, b, dark=(i == 1), fs=10.5)
    if i < len(st) - 1:
        arrow(ax, x + 1.4, 1.375, x + 1.65, 1.375)
ax.annotate("", xy=(0.8, 0.85), xytext=(9.0, 0.85), arrowprops=dict(arrowstyle="-|>", color=PAT, lw=1.1, connectionstyle="arc3,rad=-0.12"))
ax.text(4.9, 0.05, "vòng được nhận thành bản tốt nhất cho vòng sau và bước sau", ha="center", fontsize=9.5, color=PAT)
save(fig, "agent_loop.png")

# 4. SoC
fig, ax = canvas(10, 4.4)
ax.add_patch(FancyBboxPatch((0.1, 0.9), 7.2, 3.35, boxstyle="round,pad=0,rounding_size=0.1", fc=SOFT, ec=LINE))
ax.text(0.3, 4.0, "TRÊN CHIP", fontsize=9, color=MUTE, family="DejaVu Sans Mono")
box(ax, 2.35, 3.2, 2.7, 0.75, "VexRiscv minimal", "RV32I, không cache, không MUL/DIV", dark=True)
ax.add_patch(FancyBboxPatch((0.3, 2.45), 6.8, 0.32, boxstyle="round,pad=0,rounding_size=0.03", fc=LINE, ec=LINE))
ax.text(3.7, 2.61, "Bus Wishbone 32 bit · CSR ở 0xf0000000", ha="center", va="center", fontsize=9.5, weight="bold")
arrow(ax, 3.7, 3.2, 3.7, 2.77)
per = [("Boot ROM", "1 KiB · 0x0"), ("SRAM", "4 KiB · 0x10000000"), ("SPI thẻ SD", "SPIMaster 8 bit"), ("UART", "1 Mbaud"), ("Timer0", "+ ctrl")]
for i, (a, b) in enumerate(per):
    x = 0.3 + i * 1.38
    box(ax, x, 1.15, 1.26, 0.85, a, b, fs=10)
    arrow(ax, x + 0.63, 2.45, x + 0.63, 2.0)
box(ax, 2.2, 0.0, 2.2, 0.6, "Thẻ microSD (ngoài chip)", "firmware từ sector 64", fs=9.5)
arrow(ax, 3.39, 1.15, 3.3, 0.6)
ax.text(7.6, 3.9, "Trình tự boot", fontsize=10.5, weight="bold", color=INK)
seq = ["1. Reset: CPU chạy boot ROM (848 byte)", "2. Khởi động thẻ ở 400 kHz:", "    CMD0, CMD8, ACMD41, CMD58, CMD16",
       "3. SCK 12,5 MHz, CMD17 đọc sector", "4. Kiểm magic CHIA, kích thước", "    rồi chép vào SRAM",
       "5. Nhảy tới SRAM, firmware chạy", "    4 phép kiểm, in CHIA FW DONE", "", "Lỗi: BOOT FAIL <mã> rồi dừng"]
for i, t in enumerate(seq):
    ax.text(7.6, 3.5 - i * 0.3, t, fontsize=9, color=INK if t and not t.startswith("Lỗi") else MUTE)
save(fig, "soc.png")


# Biểu đồ
def bars(name, cats, series, title, ylabel=None, fmt="{:g}", colors=None, figsize=(6, 3.2), ylim=None, legend=True):
    import numpy as np
    fig, ax = plt.subplots(figsize=figsize)
    n = len(series); w = 0.8 / n; xs = np.arange(len(cats))
    colors = colors or [BAR, PAT, "#7A7A7A"]
    for k, (lab, vals) in enumerate(series):
        b = ax.bar(xs + (k - (n - 1) / 2) * w, vals, w * 0.9, color=colors[k], label=lab)
        for r, v in zip(b, vals):
            ax.text(r.get_x() + r.get_width() / 2, v + (0.01 * (ylim[1] if ylim else max(max(s[1]) for s in series)) if v >= 0 else -0.04 * abs(min(min(s[1]) for s in series))),
                    fmt.format(v), ha="center", va="bottom" if v >= 0 else "top", fontsize=9)
    ax.set_xticks(xs); ax.set_xticklabels(cats)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(EDGE); ax.set_yticks([])
    ax.axhline(0, color=EDGE, lw=0.8)
    if ylim:
        ax.set_ylim(*ylim)
    ax.set_title(title, fontsize=11, color=MUTE)
    if legend and n > 1:
        ax.legend(frameon=False, fontsize=9, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=n)
    save(fig, name)


bars("alu_fpga_variants.png", ["NoCG", "CG latch", "CG bufgce", "CG ce"],
     [("Fmax (MHz)", [227.3, 128.2, 196.1, 232.6])], "ALU trên Artix-7: Fmax theo cách gating", fmt="{:.1f}", colors=[BAR], ylim=(0, 260))
bars("alu_asic_agent.png", ["Diện tích die", "Diện tích cell", "Công suất"],
     [("NoCG", [-38.4, -1.8, -1.3]), ("CG", [-20.5, -3.7, -20.4])], "ALU ASIC: vòng tốt nhất của agent so với baseline (%)", fmt="{:+.1f}", ylim=(-45, 5))
bars("ascon_cov.png", ["Line", "Toggle", "Branch"],
     [("baseline", [71.4, 87.5, 73.3]), ("sim-r1", [97.1, 98.4, 95.0])], "ASCON: coverage trước và sau sim-r1 (%)", fmt="{:.1f}", ylim=(0, 110))
bars("soc_sim.png", ["baseline", "sim-r1 (loại)", "sim-r2"],
     [("line / 906", [801, 828, 828]), ("branch / 804", [657, 749, 746])], "SoC: coverage theo vòng Sim", fmt="{:g}", ylim=(0, 950))
bars("soc_die.png", ["baseline", "asic-r1", "asic-r2"],
     [("die (mm²)", [1.76, 1.28, 1.08])], "SoC: diện tích die theo vòng ASIC (mm²)", fmt="{:.2f}", colors=[PAT], ylim=(0, 2.0), figsize=(4.6, 3.0))
bars("soc_time.png", ["02/12", "03/12", "10/12"],
     [("phút", [271, 136, 55.3])], "SoC: thời gian cả flow baseline (phút)", fmt="{:g}", colors=[PAT], ylim=(0, 300), figsize=(4.6, 3.0))
print("figs ->", os.path.abspath(OUT))
