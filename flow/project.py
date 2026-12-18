"""project.py - đọc file khai báo project (`<project>/project.yaml`) và chuẩn bị thư mục của một lần chạy.

File khai báo là YAML (PyYAML có sẵn trong chia_env vì Ray cần), chỉ chứa số liệu. Hai khoá riêng:
- `extends: <file.yaml>`: gộp file cha trước (đường dẫn tính từ file đang đọc), file con ghi đè từng khoá lồng.
- `soc.framework: litex`: project là SoC do LiteX sinh ở bước `gen` (khối litex) thay vì RTL viết tay; RTL và testbench
  UART do flow sinh trong thư mục chạy (xem flow/README.md, mục SoC).
- `fpga.hook: <file.py>:<hàm>`: hàm móc `f(fpga_dir, opts) -> (list[str], dict)` thêm tuỳ chọn synth_design (code để
  riêng trong file .py; đường dẫn tính từ file YAML khai báo nó).
- `fpga.board_dir: <thư mục>`: vỏ board của project RTL cho lệnh `board` (đường dẫn tính từ file YAML khai báo nó).
Xem flow/README.md cho mọi trường; DEFAULTS ở dưới là giá trị khi project không ghi. Khoá lạ hoặc sai kiểu bị báo lỗi.
"""
from __future__ import annotations

import copy
import importlib.util
import os
import re
import shutil
from pathlib import Path

import yaml

DECL = "project.yaml"
KIT = Path(__file__).resolve().parent / "kit"
STEPS = ("gen", "sim", "fpga", "asic")
SOC_FRAMEWORKS = ("litex", "chipyard")


def _load_blocks_kit():
    """Bảng loại khối của kit soc/litex_blocks.py (file chỉ import LiteX bên trong hàm, đọc được không cần LiteX)."""
    spec = importlib.util.spec_from_file_location("chia_litex_blocks", KIT / "soc" / "litex_blocks.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_BLK = _load_blocks_kit()
BLOCK_TYPES, blocks_norm = _BLK.TYPES, _BLK.norm
BLOCK_FW_TESTS = ("gpio", "spi", "i2c", "timer", "uart")     # khối firmware tự kiểm và in "<name> test: ok"
BLOCK_PINS = ("gpio", "spi", "i2c", "pwm", "uart")           # khối có chân ra top (lệnh board chưa hỗ trợ)
# Tên đã dùng trong SoC LiteX của kit (CSR, vùng nhớ, cổng): khối thêm không được đặt trùng.
BLOCK_RESERVED = {"cpu", "ctrl", "identifier", "uart", "uart_phy", "timer0", "rom", "sram", "main_ram", "spiflash",
                  "spisdcard", "crg", "bus", "csr", "irq", "serial", "clk", "rst", "sdram", "leds"}

# Khoá soc agent không được đổi: testbench UART và firmware phụ thuộc vào chúng.
SOC_FIXED_KEYS = ("framework", "firmware", "done", "max_cycles", "uart_baud", "boot", "spiflash_mhz", "flash_offset",
                  "sdcard_mhz", "sd_sector", "ext", "blocks")
# soc.boot có bộ nhớ ngoài chứa firmware (boot ROM của kit chép vào SRAM): hậu tố ảnh rtl/<dut><hậu tố>.init.
EXT_BOOT = {"spiflash": "_flash", "sdcard": "_sdcard"}
# agent.priority: các nhóm chỉ số judge FPGA/ASIC chấm.
PRIORITIES = ("timing", "area", "power")

DEFAULTS = {
    "group": None,                      # thư mục nhóm trong WORK_DIR (mặc định: tên thư mục cha của project)
    "name": None,                       # tên project (mặc định: tên thư mục project)
    "dut": None,                        # BẮT BUỘC: module top của RTL
    "title": "",                        # một dòng mô tả, hiện trên trang status
    "steps": None,                      # bước bật: sim bắt buộc; fpga, asic tuỳ chọn; gen khi có soc.framework
                                        # (mặc định: [sim, fpga, asic], project SoC: [gen, sim]; SoC bật thêm
                                        # fpga/asic bằng cách ghi steps, FPGA chỉ có chế độ ooc vì chưa có vỏ board)
    "src_dirs": ["rtl", "sim", "fpga", "asic", "soc"],
    "rtl": None,                        # file RTL theo thứ tự đọc (tính từ project); mặc định rtl/*.v, rtl/*.sv
    "include_dirs": ["rtl"],            # thư mục `include (file .svh/.vh để ở đây)
    "clocks": [{"port": "clk", "period_ns": 10.0}],   # clock đầu tiên là clock chính (FPGA, ASIC)
    "soc": {                            # SoC sinh bằng framework (bước gen); framework None: project RTL viết tay
        "framework": None,              # "litex"; "chipyard": chưa làm
        "cpu": "vexriscv",              # mặc định giống litex_sim: VexRiscv, ROM 128 KiB (BIOS), SRAM 8 KiB, UART, timer
        "cpu_variant": None,            # None: biến thể mặc định của CPU (VexRiscv: standard)
        "rom_kib": 128,
        "sram_kib": 8,
        "main_ram_kib": 0,              # RAM chính tích hợp (0: không có, BIOS bỏ qua memtest)
        "uart_baud": 115200,
        "max_cycles": 50000000,         # testbench UART dừng (FAIL) sau ngần này chu kỳ nếu chưa thấy `done`
        "done": "litex>",               # chuỗi UART báo xong (dấu nhắc BIOS), tối đa 16 ký tự
        "firmware": None,               # None: ROM chứa BIOS LiteX; "fw": firmware trong soc/fw/ (kit có bản mẫu nếu
                                        # project không có) chạy thẳng trong ROM, không BIOS
        "identifier": True,             # khối identifier của LiteX (ROM chuỗi tên SoC); false: bỏ
        "boot": "rom",                  # "rom": firmware/BIOS nằm trong ROM. "spiflash": ROM chỉ chứa boot ROM (kit
                                        # soc/boot), firmware nằm trong SPI flash ngoài (LiteSPI 1x, memory-mapped),
                                        # boot ROM chép vào SRAM rồi chạy ở đó (cần firmware, SRAM chứa đủ firmware +
                                        # .bss + stack); testbench có model flash nạp rtl/<dut>_flash.init
        "spiflash_mhz": 25,             # xung SPI flash (LiteX làm tròn theo bộ chia chẵn của clock hệ thống)
        "flash_offset": 0,              # byte: vị trí ảnh firmware trong flash (bội 4 KiB). Board Arty: bitstream chiếm đầu
                                        # flash, đặt 0x400000; Sim/FPGA/ASIC dùng cùng giá trị (boot ROM đọc ở đó)
                                        # "sdcard" (10/12/2026): như spiflash nhưng firmware nằm trên thẻ SD đọc ở chế độ
                                        # SPI (LiteX add_spi_sdcard, CSR), boot ROM kit soc/boot/boot_sd.S; testbench có
                                        # model thẻ nạp rtl/<dut>_sdcard.init
        "sdcard_mhz": 12.5,             # xung SPI của thẻ SD sau khởi tạo (lúc khởi tạo luôn 400 kHz, chuẩn SD)
        "sd_sector": 64,                # sector 512 byte chứa đầu ảnh firmware trên thẻ (ghi thô, trước phân vùng đầu
                                        # tiên thường ở sector 2048; 64 như idbloader của Rockchip)
        "ext": None,                    # file Python trong soc/ (ví dụ "ascon_ext.py") có hàm extend(soc): gắn thêm khối
                                        # (IP RTL qua platform.add_source, wrapper CSR) vào SoC LiteX trước khi build.
                                        # Header .svh/.vh thêm bằng add_source cũng được chép sang rtl/ và vào include path
        "blocks": [],                   # (18/12/2026) khối thêm: [{type: gpio|spi|i2c|pwm|timer|uart|ext, name, ...}];
                                        # kit soc/litex_blocks.py (bảng loại, cổng, model testbench). Mỗi khối có kiểm
                                        # thì flow thêm "^<name> test: ok" vào sim.pass_patterns; firmware gọi
                                        # chia_blocks_check(report) (kit soc/fw/main.c đã gọi). Agent không đổi được.
    },
    "sim": {
        "kind": "verilator",            # "verilator": testbench Verilog/SV tự kiểm; "chipyard": chưa làm
        "tb": None,                     # testbench (mặc định sim/tb_<dut>.v hoặc .sv); flow tự sinh sim/run_sim.sh nếu thiếu
        "tb_top": None,                 # module top của testbench (mặc định tb_<dut>)
        "dut_instance": None,           # tên instance của DUT trong testbench (mặc định tự dò)
        "plusargs": {},                 # tên -> giá trị mặc định, truyền vào testbench dạng +tên=giá trị
        "pass_patterns": None,          # regex phải có trong log (mọi mẫu); None: dòng `RESULT: PASS`
        "fail_patterns": [],            # regex không được có trong log
        "fcov_module": None,            # module functional coverage (sim/fcov_<dut>.sv), tuỳ chọn
        "coverage_toggle": None,        # toggle coverage (chậm: SoC VexRiscv chậm khoảng 19 lần); None: bật, trừ project SoC
        "lint": "errors",               # "strict": -Wall phải sạch; "errors": chỉ chặn lỗi, ghi số cảnh báo; False: tắt
        "gls": True,                    # GLS ASIC/FPGA dùng testbench Sim (define GLS) nếu project không có tb GLS riêng
        "gls_timeout_s": 600,           # GLS treo trên netlist (ví dụ testbench chờ mãi) thì dừng sau ngần này giây
        "metrics": [],                  # số liệu riêng của project đọc từ log mô phỏng, hiện trên trang status:
                                        # [{"key": "latency_ns", "label": "Decrypt latency (ns)", "regex": r"done at (\d+)",
                                        #   "better": -1, "scale": 1}]: số ở nhóm 1 của lần khớp cuối, nhân scale;
                                        # "count": True thì lấy số lần khớp (không cần nhóm). better -1/0/+1 chỉ để tô
                                        # màu thay đổi; không ảnh hưởng gate hay luật nhận/loại của agent
    },
    "fpga": {
        "tool": "Vivado",
        "mode": None,                   # "board": project có fpga/build.tcl + vỏ board (bitstream); "ooc": out-of-context
                                        # (flow tự sinh build.tcl, không bitstream). Mặc định theo việc có fpga/build.tcl
        "part": None,                   # BẮT BUỘC khi bật fpga, ví dụ xc7a100tcsg324-1
        "board": "",                    # chỉ để hiển thị
        "board_dir": None,              # project RTL: thư mục vỏ board của lệnh `board` (tính từ file khai báo, như hook),
                                        # chứa <board>/fpga_top.v (@DUT@ thay bằng dut), board.xdc, tb_board.v
        "top": "fpga_top",
        "period_ns": None,              # mặc định của --fpga-period (None: chu kỳ của clock chính)
        "variants": {"rtl": {"replace": {}, "synth": [], "note": "RTL as is"}},
        "power_instance": None,         # instance dưới top để đọc công suất riêng (report_power -hierarchical)
        "hook": None,                   # "<file.py>:<hàm>": hàm móc f(fpga_dir, opts) -> (list[str], dict) thêm tuỳ chọn synth
        "opts": {},                     # tham số riêng của project, chuyển cho hàm móc
        "sweep_opt": None,              # fpga_sweep power: tên opt được quét
        "fixed": [],                    # file trong fpga/ agent không được sửa (ngoài file của kit)
        "saif_min_match_pct": 50,
    },
    "asic": {
        "platform": "sky130hd",
        "cell_prefix": "sky130_fd_sc_hd__",
        "tt_lib": "sky130_fd_sc_hd__tt_025C_1v80.lib",
        "sta_lib_corners": False,       # true: STA thêm mọi .lib corner thật (corner_glob, ví dụ ss/ff); false: chỉ tt, tt + OCV
        "corner_glob": "sky130_fd_sc_hd__[sf][sf]_*.lib",   # .lib corner thật (nếu có trong platforms/<p>/lib)
        "ocv_derate": 0.10,             # corner tt + OCV ±x (gate setup chính của tt)
        "sta_setup_report_only": ["ss_*"],  # corner (glob theo tên) chỉ báo cáo setup, không chặn gate; hold vẫn chặn.
                                        # Người dùng chốt 05/12/2026: ss_100C_1v60 chỉ báo cáo (tần số ghi rõ "ở tt").
        "icg_cell": "dlclkp",           # đếm ICG trong netlist
        "fixed_vars": ["PLATFORM", "DESIGN_NAME", "DESIGN_NICKNAME", "VERILOG_FILES", "VERILOG_INCLUDE_DIRS", "SDC_FILE"],
        "check_slots": 0.25,            # resource asic mỗi task kiểm tra sau finish (DRC, LVS, STA chạy song song)
        "utilization": 40,              # config.mk tự sinh: CORE_UTILIZATION, PLACE_DENSITY, độ trễ I/O (tỉ lệ chu kỳ)
        "place_density": 0.65,
        "stage_timeout_s": 3600,        # giới hạn giây mỗi task make của ASIC (synth…finish, DRC, LVS, STA)
        "io_pct": 0.2,
        "gls_rand_seeds": [12345, 99999, 271828],  # GLS ASIC: ngoài 2 lần giá trị đầu toàn 0, toàn 1, thêm mỗi seed (ngẫu nhiên)
                                        # (Verilator --x-initial unique); bắt lỗi thiếu reset mà 2 trạng thái che mất
        "num_cores": None,              # NUM_CORES của ORFS (openroad -threads). Trống: tự dò số CPU container thấy, dùng
                                        # 1/5 (20 CPU → 4, tối thiểu 1) để máy không quá nhiệt; đặt số để ghi đè
        "config_extra": [],             # dòng thêm vào config.mk tự sinh, ví dụ "export SYNTH_HDL_FRONTEND = slang"
        # Project SoC LiteX: macro SRAM OpenRAM thay bộ nhớ "sram" ở nhánh ASIC (Sim, FPGA giữ bản hành vi tách ra
        # rtl/<dut>_sram.v). Tên macro = thư mục trong macro_lib có <tên>.gds .lef .v _TT_1p8V_25C.lib (flow/macro.py).
        # Không kiểm DRC/LVS bên trong macro: DRC bỏ vi phạm nằm trọn trong khung macro, LVS coi macro là hộp đen.
        "sram_macro": None,
        "macro_lib": "~/tools/sram_lib",  # thư viện macro trên máy chạy driver (head); file chép vào thư mục chạy
        "macro_halo_um": 20,            # MACRO_PLACE_HALO và vùng cắt row của tapcell quanh macro
        # DRC sau finish: "orfs" (`make drc`, deck của platform) hoặc "precheck" (deck efabless sky130A_mr.drc trong
        # <macro_lib>/decks/, FEOL + BEOL + offgrid, chạy trên GDS đã chép hình pin sang lớp vẽ: asic/signoff/<dut>.gds).
        # Bỏ trống: SoC LiteX dùng precheck, project khác dùng orfs (quyết định của người dùng 04/12/2026). precheck chỉ
        # dành cho SoC LiteX.
        "drc_deck": None,
    },
    "agent": {
        "description": "",              # mô tả thiết kế cho prompt
        "variant": "",                  # thêm cho prompt (ví dụ có clock gating)
        "sim_hints": "",                # gợi ý hành vi cần kiểm ở bước sim
        "fpga_wrapper": "",             # mô tả vỏ FPGA (fpga_top) cho prompt; có thể dùng {tên} của info fpga
        # Project SoC (soc.framework): agent Sim sửa firmware soc/<firmware>/*.c|h; các hàm dưới đây trong main.c phải
        # giữ nguyên (phép kiểm bắt buộc), cùng lời gọi report(...) của chúng trong main() trước dòng soc.done.
        "fw_keep": [],
        # Project SoC: vòng Sim chỉ nhận firmware in soc.done trong tối đa fw_cycles_ratio x số chu kỳ của baseline
        # (0: tắt, chỉ còn soc.max_cycles). GLS netlist FPGA/ASIC chạy chính firmware này, xsim khoảng 3 500 chu kỳ/s, nên
        # firmware dài làm vòng FPGA/ASIC chậm theo (10/12/2026: phép kiểm chờ bus timeout 1 triệu chu kỳ).
        "fw_cycles_ratio": 1.5,
        # Project SoC: khoá của mục soc agent FPGA/ASIC được đổi (qua soc/knobs.json) -> danh sách giá trị cho phép,
        # ví dụ {cpu_variant: [minimal, lite]}. Đổi khoá thì gen + Sim chạy lại làm gate trước bước đó. Trống: không đổi.
        "soc_knobs": {},
        # Luật đổi chác của FPGA/ASIC (chốt 04/12/2026): vòng có chỉ số kém hơn vẫn được nhận nếu mỗi chỉ số kém không
        # quá max_loss_pct % và chỉ số tốt nhất lợi ít nhất ratio lần tổng phần kém (cùng tính bằng %). ratio 0: tắt
        # (Pareto chặt như trước). WNS tính % theo chu kỳ clock. Gate (timing, DRC, LVS, GLS) vẫn phải qua.
        "tradeoff": {"ratio": 5.0, "max_loss_pct": 5.0},
        # Ưu tiên của judge FPGA/ASIC (15/12/2026): None = luật cũ (FPGA: WNS và công suất động SAIF không được kém,
        # LUT+FF được kém 3 %; ASIC: diện tích cell, die, công suất). Danh sách con của [timing, area, power]: chỉ số
        # không có trong danh sách không được chấm (FPGA: timing = WNS, area = LUT+FF không còn biên 3 %, power = công
        # suất động SAIF; ASIC: area = cell và die, power = công suất; timing của ASIC chỉ là gate). Gate không đổi.
        "priority": None,
        # Giới hạn hiệu năng (15/12/2026): {metric: <key của sim.metrics>, max_ratio: 2.0}. Vòng nào chạy Sim (Sim,
        # integrate, FPGA/ASIC đổi knob) mà số đó lớn hơn max_ratio x mốc thì gate FAIL (số càng nhỏ càng tốt, ví dụ
        # chu kỳ). Mốc: số của baseline, hoặc của vòng integrate đầu tiên được nhận khi baseline chưa có số.
        "perf": None,
        # Bước agent "integrate" (lần 3/4 của kế hoạch gắn IP, 15/12/2026): agent viết wrapper soc/<ext> (soc.ext) và
        # driver firmware để gắn một IP có sẵn vào SoC LiteX. File cố định của project ở soc/integrate/: ip/* (RTL của
        # IP) chép vào soc/ip/, fw/* (vector, harness kiểm) chép vào soc/<firmware>/; agent không sửa được (kiểm sha256).
        #   {ext: ascon_ext.py, call: ascon_check, pass_patterns: ["ascon test: ok"], ip_rtl: [ascon_core.sv],
        #    ip_min_line_pct: 80, spec: "<giao tiếp của IP, mục tiêu>"}
        # call: hàm của harness main() phải gọi trước soc.done; firmware ngoài harness không được tự in chuỗi của
        # pass_patterns. ip_rtl + ip_min_line_pct: coverage dòng của RTL IP phải đạt ngưỡng (IP thật sự chạy, không giả
        # bằng phần mềm). Mỗi vòng chạy gen → Sim → FPGA, rồi (asic_quick, mặc định true khi project có bước asic,
        # 17/12/2026) ASIC nhanh synth → floorplan → place: judge chấm thêm diện tích và công suất sau place.
        "integrate": None,
    },
}

# File của kit: chép vào thư mục chạy nếu project không có bản riêng (cùng đường dẫn tương đối).
KIT_FILES = {
    "sim/sim_main.cpp": "sim/sim_main.cpp",
    "fpga/power_saif.tcl": "fpga/power_saif{ooc}.tcl",
    "asic/signoff.tcl": "asic/signoff.tcl",
    "asic/render_gds.py": "asic/render_gds.py",
    "asic/gls/cells_extra.v": "platforms/{platform}/cells_extra.v",
    "soc/litex_gen.py": "soc/litex_gen.py",
    "soc/litex_blocks.py": "soc/litex_blocks.py",
    "soc/fw/main.c": "soc/fw/main.c",
    "soc/fw/Makefile": "soc/fw/Makefile",
    "soc/fw/linker.ld": "soc/fw/linker.ld",
    "soc/fw/linker_sram.ld": "soc/fw/linker_sram.ld",
    "soc/boot/boot.S": "soc/boot/boot.S",
    "soc/boot/boot_sd.S": "soc/boot/boot_sd.S",
    "soc/boot/Makefile": "soc/boot/Makefile",
    "soc/boot/linker.ld": "soc/boot/linker.ld",
}


# Biến config.mk của phần gắn macro (flow/macro.py config_lines): cố định với agent khi có asic.sram_macro.
MACRO_VARS = ["ADDITIONAL_LEFS", "ADDITIONAL_LIBS", "ADDITIONAL_GDS", "MACRO_PLACE_HALO", "TAPCELL_TCL", "PDN_TCL"]

# Dict tự do (khoá do project đặt): không kiểm tên khoá bên trong.
FREE = {("sim", "plusargs"), ("fpga", "variants"), ("fpga", "opts"), ("agent", "soc_knobs")}


def _load_yaml(f: Path, prj_dir: Path, seen: tuple = ()) -> dict:
    """Đọc một file khai báo YAML, gộp chuỗi `extends`; đường dẫn hook, board_dir đổi sang tính từ thư mục project."""
    f = f.resolve()
    if f in seen:
        raise SystemExit(f"LỖI: extends vòng lặp: {' -> '.join(map(str, seen + (f,)))}")
    if not f.is_file():
        raise SystemExit(f"LỖI: không có {f}")
    try:
        d = yaml.safe_load(f.read_text()) or {}
    except yaml.YAMLError as ex:
        raise SystemExit(f"LỖI: {f} không phải YAML hợp lệ: {ex}")
    if not isinstance(d, dict):
        raise SystemExit(f"LỖI: {f} phải là một bảng khoá: giá trị")
    hook = (d.get("fpga") or {}).get("hook") if isinstance(d.get("fpga"), dict) else None
    if isinstance(hook, str) and ":" in hook:
        file, func = hook.rsplit(":", 1)
        d["fpga"]["hook"] = f"{os.path.relpath(f.parent / file, prj_dir)}:{func}"
    bdir = (d.get("fpga") or {}).get("board_dir") if isinstance(d.get("fpga"), dict) else None
    if isinstance(bdir, str):
        d["fpga"]["board_dir"] = os.path.relpath(f.parent / bdir, prj_dir)
    parent = d.pop("extends", None)
    if parent is None:
        return d
    return _merge(_load_yaml(f.parent / parent, prj_dir, seen + (f,)), d)


def _check_keys(default: dict, value: dict, path: tuple, err: list) -> None:
    """Khoá lạ (gõ sai) và kiểu sai so với DEFAULTS. Giá trị mặc định None thì nhận mọi kiểu."""
    for k, v in value.items():
        where = ".".join(path + (k,))
        if k not in default:
            err.append(f"khoá lạ {where}")
            continue
        dv = default[k]
        if dv is None or v is None or (where == "sim.lint" and v is False):
            continue
        if isinstance(dv, dict):
            if not isinstance(v, dict):
                err.append(f"{where} phải là bảng (dict)")
            elif path + (k,) not in FREE:
                _check_keys(dv, v, path + (k,), err)
        elif isinstance(dv, bool):
            if not isinstance(v, bool):
                err.append(f"{where} phải là true/false (đang là {v!r})")
        elif isinstance(dv, (int, float)):
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                err.append(f"{where} phải là số (đang là {v!r})")
        elif not isinstance(v, type(dv)):
            err.append(f"{where} phải là {type(dv).__name__} (đang là {v!r})")


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(out.get(k), dict) and isinstance(v, dict) and k != "variants" else v
    return out


class Project:
    """Khai báo project đã gộp mặc định. `cfg` (dict, pickle được) là phần task trên worker cần."""

    def __init__(self, path: str | Path):
        self.dir = Path(path).resolve()
        f = self.dir / DECL
        if not f.is_file():
            old = " (project.py không còn dùng: chuyển sang project.yaml, xem flow/README.md)" \
                if (self.dir / "project.py").is_file() else ""
            raise SystemExit(f"LỖI: không có {f}{old}")
        decl, err = _load_yaml(f, self.dir), []
        _check_keys(DEFAULTS, decl, (), err)
        if err:
            raise SystemExit(f"LỖI khai báo project {f}: " + "; ".join(err))
        c = _merge(DEFAULTS, decl)
        c["name"] = c["name"] or self.dir.name
        # projects/<tên>/: nhóm là chính tên project; projects/<nhóm>/<tên>/ (như demo-alu): nhóm là thư mục cha.
        c["group"] = c["group"] or (c["name"] if self.dir.parent.name == "projects" else self.dir.parent.name)
        soc = c["soc"]["framework"]
        if c["steps"] is None:
            c["steps"] = ["gen", "sim"] if soc else ["sim", "fpga", "asic"]
        if soc and not c["dut"]:
            c["dut"] = f"{soc}_soc"
        self.cfg = c
        self._resolve()
        self._check()

    def _resolve(self) -> None:
        """Điền các giá trị suy ra từ cây project (để task trên worker chỉ cần đọc cfg)."""
        c, d = self.cfg, self.dir
        s, f = c["sim"], c["fpga"]
        soc = c["soc"]["framework"]
        if soc:                                          # RTL do bước gen sinh vào <run_dir>/rtl (after_gen điền)
            c["rtl"], c["include_dirs"] = [], []
            if s["pass_patterns"] is None:
                s["pass_patterns"] = ["^RESULT: PASS"] if c["soc"]["firmware"] else ["BIOS CRC passed", "^RESULT: PASS"]
            if "^RESULT: FAIL" not in s["fail_patterns"]:
                s["fail_patterns"] = list(s["fail_patterns"]) + ["^RESULT: FAIL"]
            s["plusargs"] = {"max_cycles": c["soc"]["max_cycles"], **s["plusargs"]}
            blk = c["soc"]["blocks"] if isinstance(c["soc"]["blocks"], list) else []
            for b in blocks_norm([x for x in blk if isinstance(x, dict) and x.get("type") in BLOCK_TYPES]):
                # dòng kiểm của từng khối thêm (PWM: testbench tự kiểm); khai báo sai: _check_blocks báo lỗi
                if b["type"] in BLOCK_FW_TESTS and f"^{b['name']} test: ok" not in s["pass_patterns"]:
                    s["pass_patterns"] = list(s["pass_patterns"]) + [f"^{b['name']} test: ok"]
        if s["coverage_toggle"] is None:
            s["coverage_toggle"] = not soc
        if c["rtl"] is None:
            c["rtl"] = sorted(p.relative_to(d).as_posix() for ext in ("v", "sv") for p in (d / "rtl").glob(f"*.{ext}"))
        if s["lint"] is True:
            s["lint"] = "strict"
        s["tb_top"] = s["tb_top"] or f"tb_{c['dut']}"
        if s["tb"] is None:
            s["tb"] = next((f"sim/tb_{c['dut']}.{x}" for x in ("v", "sv") if (d / f"sim/tb_{c['dut']}.{x}").is_file()),
                           f"sim/tb_{c['dut']}.v")
        soc_tb = bool(soc) and not (d / s["tb"]).is_file()      # project SoC không có testbench: flow sinh tb UART
        if soc_tb:
            s["dut_instance"] = s["dut_instance"] or "dut"
        if s["dut_instance"] is None and (d / s["tb"]).is_file():
            text = re.sub(r"//[^\n]*", "", re.sub(r"/\*.*?\*/", "", (d / s["tb"]).read_text(errors="replace"), flags=re.S))
            m = re.search(rf"\b{re.escape(c['dut'])}\s+(?:#\s*\(.*?\)\s*)?(\w+)\s*\(", text, re.S)
            s["dut_instance"] = m.group(1) if m else "dut"
        if c["asic"]["drc_deck"] is None:
            c["asic"]["drc_deck"] = "precheck" if soc == "litex" else "orfs"
        if c["asic"]["sram_macro"]:                      # agent ASIC không được bỏ/đổi phần gắn macro của config.mk
            c["asic"]["fixed_vars"] = [*c["asic"]["fixed_vars"], *[v for v in MACRO_VARS
                                                                    if v not in c["asic"]["fixed_vars"]]]
        if f["mode"] is None:
            f["mode"] = "board" if (d / "fpga" / "build.tcl").is_file() else "ooc"
        if f["mode"] == "ooc":
            f["top"] = c["dut"]
            f["power_instance"] = None
        if f["period_ns"] is None:
            f["period_ns"] = float(c["clocks"][0]["period_ns"])
        c["generated"] = {"run_sim": not (d / "sim" / "run_sim.sh").is_file(),
                          "asic_config": not (d / "asic" / "config.mk").is_file(),
                          "gls_from_sim": not (d / "asic" / "gls" / f"tb_gls_{c['dut']}.v").is_file(),
                          "soc_tb": soc_tb}

    def _check(self) -> None:
        c, err = self.cfg, []
        if not c["dut"]:
            err.append("thiếu dut")
        for k in c["clocks"]:
            per = k.get("period_ns") if isinstance(k, dict) else None
            if not isinstance(k, dict) or not isinstance(k.get("port"), str) or isinstance(per, bool) \
                    or not isinstance(per, (int, float)) or per <= 0:
                err.append(f"clocks: mỗi clock cần port (chuỗi) và period_ns (số > 0): {k}")
        soc = c["soc"]["framework"]
        bad = [s for s in c["steps"] if s not in STEPS]
        if bad or "sim" not in c["steps"]:
            err.append(f"steps phải gồm sim và thuộc {STEPS} (đang là {c['steps']})")
        if soc is not None and soc not in SOC_FRAMEWORKS:
            err.append(f"soc.framework phải là một trong {SOC_FRAMEWORKS} (đang là {soc!r})")
        elif soc == "chipyard":
            err.append("soc.framework=chipyard chưa làm (mới có litex)")
        elif soc:
            if "gen" not in c["steps"]:
                err.append("project SoC (soc.framework) phải có bước gen trong steps")
            fw = c["soc"]["firmware"]
            if fw is not None and (not isinstance(fw, str) or not re.fullmatch(r"[\w.-]+", fw) or
                                   (fw != "fw" and not (self.dir / "soc" / fw / "Makefile").is_file())):
                err.append(f"soc.firmware phải là \"fw\" (bản mẫu của kit) hoặc thư mục soc/<tên>/ có Makefile "
                           f"(đang là {fw!r})")
            if c["soc"]["boot"] not in ("rom", *EXT_BOOT):
                err.append(f"soc.boot phải là rom, {', '.join(EXT_BOOT)} (đang là {c['soc']['boot']!r})")
            elif c["soc"]["boot"] in EXT_BOOT and not fw:
                err.append(f"soc.boot: {c['soc']['boot']} cần soc.firmware (BIOS LiteX không chạy từ SRAM)")
            err += self._check_blocks(c)
            ext = c["soc"]["ext"]
            if ext is not None and (not isinstance(ext, str) or not re.fullmatch(r"[\w.-]+\.py", ext)
                                    or not (self.dir / "soc" / ext).is_file()):
                err.append(f"soc.ext phải là tên file .py có trong soc/ (đang là {ext!r})")
            if not (isinstance(c["soc"]["sd_sector"], int) and 1 <= c["soc"]["sd_sector"] < 1 << 22):
                err.append("soc.sd_sector phải là số nguyên 1..4194303 (sector 512 byte, không ghi đè MBR ở sector 0)")
            if not re.fullmatch(r'[ -!#-\[\]-~]{1,16}', str(c["soc"]["done"])):
                err.append("soc.done phải dài 1-16 ký tự in được, không có \" hay \\")
            if "fpga" in c["steps"] and c["fpga"]["mode"] != "ooc":
                err.append("project SoC: fpga chỉ chạy chế độ ooc (vỏ board của SoC: lệnh riêng flow/board.py)")
            for k, vals in c["agent"]["soc_knobs"].items():
                if k not in c["soc"] or k in SOC_FIXED_KEYS:
                    err.append(f"agent.soc_knobs: {k!r} không phải khoá soc đổi được (cấm {', '.join(SOC_FIXED_KEYS)})")
                elif not isinstance(vals, list) or not vals or c["soc"][k] not in vals:
                    err.append(f"agent.soc_knobs.{k}: cần danh sách giá trị có cả giá trị hiện tại {c['soc'][k]!r}")
            if not all(isinstance(x, str) and re.fullmatch(r"[A-Za-z_]\w*", x) for x in c["agent"]["fw_keep"]):
                err.append("agent.fw_keep: danh sách tên hàm C")
        elif "gen" in c["steps"]:
            err.append("bước gen cần soc.framework (litex)")
        if not soc and c["soc"]["blocks"]:
            err.append("soc.blocks chỉ dành cho project SoC (soc.framework: litex)")
        if not soc and (c["agent"]["soc_knobs"] or c["agent"]["fw_keep"]):
            err.append("agent.soc_knobs / agent.fw_keep chỉ dành cho project SoC (soc.framework)")
        err += self._check_agent_ext(c)
        if c["agent"]["fw_cycles_ratio"] != 0 and c["agent"]["fw_cycles_ratio"] < 1:
            err.append("agent.fw_cycles_ratio: 0 (tắt) hoặc >= 1")
        t = c["agent"]["tradeoff"]
        if t["ratio"] < 0 or not 0 <= t["max_loss_pct"] <= 50:
            err.append("agent.tradeoff: ratio >= 0 (0 = tắt), 0 <= max_loss_pct <= 50")
        if c["sim"]["kind"] != "verilator":
            err.append(f"sim.kind={c['sim']['kind']!r} chưa hỗ trợ (mới có 'verilator'; 'chipyard' là việc sau)")
        if "fpga" in c["steps"] and not c["fpga"]["part"]:
            err.append("bật fpga nhưng thiếu fpga.part")
        if not c["rtl"] and not soc:
            err.append("không có file RTL (rtl/*.v, rtl/*.sv hoặc trường rtl)")
        for r in c["rtl"]:
            if not (self.dir / r).is_file():
                err.append(f"không có {r}")
        if not (self.dir / c["sim"]["tb"]).is_file() and not c["generated"]["soc_tb"]:
            err.append(f"không có testbench {c['sim']['tb']} (đặt sim.tb)")
        if not isinstance(c["sim"]["coverage_toggle"], bool):
            err.append("sim.coverage_toggle phải là true/false")
        for m in c["sim"]["metrics"]:
            if not re.fullmatch(r"[A-Za-z_]\w*", str(m.get("key", ""))) or not m.get("regex"):
                err.append(f"sim.metrics: mỗi mục cần key (tên biến) và regex: {m}")
                continue
            try:
                if not m.get("count") and re.compile(m["regex"]).groups < 1:
                    err.append(f"sim.metrics {m['key']}: regex cần một nhóm (...) chứa số")
            except re.error as ex:
                err.append(f"sim.metrics {m['key']}: regex lỗi ({ex})")
        a = c["asic"]
        if a["drc_deck"] not in ("orfs", "precheck"):
            err.append(f"asic.drc_deck phải là orfs hoặc precheck (đang là {a['drc_deck']!r})")
        elif a["drc_deck"] == "precheck" and soc != "litex":
            err.append("asic.drc_deck: precheck chỉ dành cho project SoC LiteX (project khác dùng orfs)")
        if a["sram_macro"] is not None:
            if soc != "litex" or "asic" not in c["steps"]:
                err.append("asic.sram_macro chỉ dành cho project SoC LiteX có bước asic")
            if not isinstance(a["sram_macro"], str) or not re.fullmatch(r"[\w.-]+", a["sram_macro"]):
                err.append(f"asic.sram_macro phải là tên macro (đang là {a['sram_macro']!r})")
            if a["platform"] != "sky130hd":
                err.append("asic.sram_macro mới làm cho sky130hd (macro OpenRAM sky130)")
        if c["fpga"]["mode"] not in ("board", "ooc"):
            err.append("fpga.mode phải là board hoặc ooc")
        bdir = c["fpga"]["board_dir"]
        if bdir is not None and (soc or not (self.dir / str(bdir)).is_dir()):
            err.append(f"fpga.board_dir chỉ cho project RTL và phải là thư mục có thật (đang là {bdir!r})")
        hook = c["fpga"]["hook"]
        if hook is not None:
            file, _, func = str(hook).rpartition(":")
            if not file or not func or not (self.dir / file).is_file():
                err.append(f"fpga.hook phải có dạng <file.py>:<hàm> với file có thật (đang là {hook!r})")
        if err:
            raise SystemExit(f"LỖI khai báo project {self.dir}: " + "; ".join(err))

    # --- thuộc tính hay dùng ---
    name = property(lambda s: s.cfg["name"])
    group = property(lambda s: s.cfg["group"])
    dut = property(lambda s: s.cfg["dut"])
    steps = property(lambda s: list(s.cfg["steps"]))

    def rel_root(self) -> str:
        """Thư mục các lần chạy, tính từ WORK_DIR: <group>/<name>, hoặc <name> khi nhóm trùng tên."""
        return self.name if self.group == self.name else f"{self.group}/{self.name}"

    def run_root(self, work_dir: str | Path) -> Path:
        return Path(work_dir) / self.rel_root()

    def clock(self) -> dict:
        return self.cfg["clocks"][0]

    def plusargs(self, overrides: dict | None = None) -> list[str]:
        vals = {**self.cfg["sim"]["plusargs"], **(overrides or {})}
        return [f"+{k}={v}" for k, v in vals.items()]

    # --- thư mục của lần chạy ---
    def copy_sources(self, dst: Path, src: Path | None = None, ignore=("build",)) -> None:
        """Chép cây nguồn (src_dirs) từ project (hoặc từ src, ví dụ bản tốt nhất của agent) sang dst, rồi thêm file của
        kit mà cây chưa có."""
        src = src or self.dir
        for sub in self.cfg["src_dirs"]:
            if (src / sub).is_dir():
                shutil.copytree(src / sub, dst / sub, ignore=shutil.ignore_patterns(*ignore))
        ooc = "_ooc" if self.cfg["fpga"]["mode"] == "ooc" else ""
        for rel, kit_rel in KIT_FILES.items():
            top = rel.split("/")[0]
            if top not in self.cfg["src_dirs"] or (top not in ("sim", "soc") and top not in self.cfg["steps"]):
                continue
            if top == "soc" and not (rel.startswith(f"soc/{self.cfg['soc']['framework']}_") or
                                     (rel.startswith("soc/fw/") and self.cfg["soc"]["firmware"] == "fw") or
                                     (rel.startswith("soc/boot/") and self.cfg["soc"]["boot"] in EXT_BOOT)):
                continue
            target = dst / rel
            k = KIT / kit_rel.format(platform=self.cfg["asic"]["platform"], ooc=ooc)
            if not target.exists() and k.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(k, target)
        soc = self.cfg.get("soc") or {}
        fw = soc.get("firmware")
        if fw and soc.get("boot") in EXT_BOOT and (dst / "soc" / fw).is_dir() and not (dst / "soc" / "power_fw").exists():
            # Tải đo công suất cố định: bản chép firmware của project lúc baseline. Agent chỉ sửa soc/<firmware>, cây của
            # vòng agent chép từ baseline nên giữ nguyên power_fw; SAIF của FPGA chạy ảnh này (litex_gen.py).
            shutil.copytree(dst / "soc" / fw, dst / "soc" / "power_fw", ignore=shutil.ignore_patterns(*ignore))
        from flow import generate
        generate.fill(self, dst)

    def _check_blocks(self, c: dict) -> list[str]:
        """soc.blocks: loại, khoá, tên (không trùng nhau, không trùng khối có sẵn của LiteX/flow), tham số hợp lệ."""
        blocks, err = c["soc"]["blocks"], []
        if not isinstance(blocks, list) or not all(isinstance(b, dict) and b.get("type") in BLOCK_TYPES for b in blocks):
            return [f"soc.blocks: danh sách bảng có type thuộc {sorted(BLOCK_TYPES)} (đang là {blocks!r})"]
        clk_hz = 1e9 / float(c["clocks"][0]["period_ns"])
        names = set()
        for b in blocks:
            t = b["type"]
            extra = BLOCK_TYPES[t][1]
            bad = set(b) - {"type", "name"} - set(extra) if t != "ext" else set(b) - {"type", "file"}
            if bad:
                err.append(f"soc.blocks {t}: khoá lạ {sorted(bad)} (được: name, {', '.join(extra) or '-'})")
                continue
            b = blocks_norm([b])[0]
            n = b["name"]
            if t == "ext":
                f = b.get("file")
                if not isinstance(f, str) or not re.fullmatch(r"[\w-]+\.py", f) or not (self.dir / "soc" / f).is_file():
                    err.append(f"soc.blocks ext: file phải là tên file .py có trong soc/ (đang là {f!r})")
                continue
            if not isinstance(n, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,15}", n) or n in BLOCK_RESERVED:
                err.append(f"soc.blocks {t}: name {n!r} phải khớp [a-z][a-z0-9_]{{0,15}} và không trùng "
                           f"{', '.join(sorted(BLOCK_RESERVED))}")
            elif n in names:
                err.append(f"soc.blocks: tên {n!r} trùng")
            names.add(n)
            num = lambda k: not isinstance(b[k], bool) and isinstance(b[k], (int, float))
            if t == "gpio" and not (isinstance(b["width"], int) and num("width") and 1 <= b["width"] <= 32):
                err.append(f"soc.blocks {n}: width là số nguyên 1..32 (đang là {b['width']!r})")
            if t == "spi" and not (num("freq_mhz") and b["freq_mhz"] > 0 and 2 <= -(-clk_hz // (b["freq_mhz"] * 1e6))
                                   <= 65535):
                err.append(f"soc.blocks {n}: freq_mhz cần clock chính / freq_mhz trong 2..65535 (đang là {b['freq_mhz']!r})")
            if t == "uart" and not (isinstance(b["baud"], int) and num("baud") and 0 < b["baud"] <= clk_hz / 16):
                err.append(f"soc.blocks {n}: baud là số nguyên dương, tối đa clock chính / 16 (đang là {b['baud']!r})")
        return err

    def _check_agent_ext(self, c: dict) -> list[str]:
        """agent.priority, agent.perf, agent.integrate (15/12/2026)."""
        err, a = [], c["agent"]
        pr = a["priority"]
        if pr is not None and (not isinstance(pr, list) or not pr or not set(pr) <= set(PRIORITIES)
                               or len(set(pr)) != len(pr)):
            err.append(f"agent.priority: danh sách khác rỗng, không lặp, thuộc {list(PRIORITIES)} (đang là {pr!r})")
        pf = a["perf"]
        if pf is not None:
            keys = {m.get("key") for m in c["sim"]["metrics"] if isinstance(m, dict)}
            r = pf.get("max_ratio") if isinstance(pf, dict) else None
            if not isinstance(pf, dict) or set(pf) - {"metric", "max_ratio"} or pf.get("metric") not in keys \
                    or isinstance(r, bool) or not isinstance(r, (int, float)) or r < 1:
                err.append(f"agent.perf: {{metric: <key của sim.metrics {sorted(k for k in keys if k)}>, max_ratio: số >= 1}}"
                           f" (đang là {pf!r})")
        it = a["integrate"]
        if it is None:
            return err
        need = {"ext", "call", "pass_patterns", "ip_rtl", "spec"}
        if not isinstance(it, dict) or not need <= set(it) or set(it) - need - {"ip_min_line_pct", "asic_quick"}:
            return err + [f"agent.integrate cần đúng các khoá {sorted(need)} (+ ip_min_line_pct, asic_quick) "
                          f"(đang là {it!r})"]
        if not isinstance(it.get("asic_quick", True), bool):
            err.append("agent.integrate.asic_quick: true/false")
        if c["soc"]["framework"] != "litex" or not c["soc"]["firmware"]:
            err.append("agent.integrate chỉ dành cho SoC LiteX có soc.firmware")
        if not isinstance(it["ext"], str) or not re.fullmatch(r"[\w-]+\.py", it["ext"]):
            err.append("agent.integrate.ext: tên file .py (đặt ở soc/, thành soc.ext)")
        elif c["soc"]["ext"] not in (None, it["ext"]):
            err.append(f"agent.integrate.ext ({it['ext']}) khác soc.ext ({c['soc']['ext']})")
        if not isinstance(it["call"], str) or not re.fullmatch(r"[A-Za-z_]\w*", it["call"]):
            err.append("agent.integrate.call: tên hàm C của harness")
        if not (isinstance(it["pass_patterns"], list) and it["pass_patterns"]
                and all(isinstance(x, str) for x in it["pass_patterns"])):
            err.append("agent.integrate.pass_patterns: danh sách regex")
        if not isinstance(it["spec"], str) or not it["spec"].strip():
            err.append("agent.integrate.spec: mô tả giao tiếp của IP cho prompt")
        n = it.get("ip_min_line_pct", 80)
        if isinstance(n, bool) or not isinstance(n, (int, float)) or not 0 <= n <= 100:
            err.append("agent.integrate.ip_min_line_pct: số 0..100")
        idir = self.dir / "soc" / "integrate"
        if not (idir / "ip").is_dir() or not (idir / "fw").is_dir():
            err.append("agent.integrate cần soc/integrate/ip/ (RTL của IP) và soc/integrate/fw/ (vector, harness)")
        elif not isinstance(it["ip_rtl"], list) or not it["ip_rtl"] \
                or not all(isinstance(x, str) and (idir / "ip" / x).is_file() for x in it["ip_rtl"]):
            err.append("agent.integrate.ip_rtl: danh sách file có trong soc/integrate/ip/")
        elif not any(re.search(rf"\b{re.escape(str(it['call']))}\s*\(", p.read_text(errors="replace"))
                     for p in (idir / "fw").glob("*.c")):
            err.append(f"agent.integrate.call: không thấy hàm {it['call']}() trong soc/integrate/fw/*.c")
        if not err and c["soc"]["ext"]:
            # Project đã gắn IP (lần 4): bản chép của file cố định trong soc/ phải trùng soc/integrate/ (gen dùng bản chép).
            for rel, src in self.integrate_files().items():
                if (self.dir / rel).is_file() and (self.dir / rel).read_bytes() != src.read_bytes():
                    err.append(f"{rel} khác soc/integrate/ (file cố định của agent.integrate): chép lại bản gốc")
        return err

    def integrate_files(self) -> dict[str, Path]:
        """File cố định của bước integrate: {đường dẫn trong cây chạy: file nguồn của project}."""
        it, fw = self.cfg["agent"]["integrate"], self.cfg["soc"]["firmware"]
        if not it:
            return {}
        idir = self.dir / "soc" / "integrate"
        out = {f"soc/ip/{p.name}": p for p in sorted((idir / "ip").iterdir()) if p.is_file()}
        out.update({f"soc/{fw}/{p.name}": p for p in sorted((idir / "fw").iterdir()) if p.is_file()})
        return out

    def after_gen(self, run_dir: str | Path, gen: dict) -> None:
        """Sau bước gen: RTL của project là các file gen chép vào <run_dir>/rtl; sinh nốt run_sim.sh (cần danh sách RTL)."""
        self.cfg["rtl"] = [f"rtl/{f}" for f in gen["rtl"]]
        if any(f.endswith((".svh", ".vh")) for f in gen["rtl"]):   # header của khối soc.ext: `include từ rtl/
            self.cfg["include_dirs"] = ["rtl"]
        from flow import generate
        generate.fill(self, Path(run_dir))

    def prepare_fpga(self, run_dir: str | Path, period_ns: float, variant: str, opts: dict | None = None) -> dict:
        """Ghi các file cố định của lần chạy vào <run_dir>/fpga: clock.xdc (chu kỳ), sources.f (biến thể),
        synth_opts.tcl (tuỳ chọn synth_design của biến thể + của hàm móc fpga_synth_args)."""
        f = self.cfg["fpga"]
        if variant not in f["variants"]:
            raise SystemExit(f"LỖI: biến thể FPGA {variant!r} không có; chọn trong {', '.join(f['variants'])}")
        v = f["variants"][variant]
        fpga = Path(run_dir, "fpga")
        (fpga / "clock.xdc").write_text(
            "## clock.xdc - chu kỳ clock của bước FPGA (flow ghi theo --fpga-period; agent không sửa được).\n"
            f"create_clock -name sys_clk -period {period_ns:.3f} [get_ports {self.clock()['port']}]\n")
        srcs = (fpga / "sources.f").read_text().splitlines()
        (fpga / "sources.f").write_text("\n".join(v.get("replace", {}).get(ln.strip(), ln) for ln in srcs) + "\n")
        o = {**f["opts"], **(opts or {})}
        args, info = list(v.get("synth", [])), {}
        hook = self._hook()
        if hook:
            extra, info = hook(fpga, o)
            args += list(extra)
        (fpga / "synth_opts.tcl").write_text(
            f"# synth_opts.tcl - biến thể {variant} ({v.get('note', '')}), opts {o}. Flow ghi, cố định.\n"
            "set synth_args {" + " ".join(args) + "}\n")
        return {"period_ns": period_ns, "variant": variant, "opts": o, "synth_args": args, **info}

    def _hook(self):
        """Hàm móc fpga.hook (nạp từ file .py khi cần), hoặc None."""
        if not self.cfg["fpga"]["hook"]:
            return None
        file, func = self.cfg["fpga"]["hook"].rsplit(":", 1)
        spec = importlib.util.spec_from_file_location(f"flow_hook_{self.dir.name}", self.dir / file)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if not callable(getattr(mod, func, None)):
            raise SystemExit(f"LỖI: fpga.hook: {file} không có hàm {func}")
        return getattr(mod, func)

    def variant_of(self, fpga_cfg: dict | None) -> dict:
        return self.cfg["fpga"]["variants"].get((fpga_cfg or {}).get("variant"), {})


def parse_kv(items: list[str] | None) -> dict:
    """['a=1', 'b=x'] -> {'a': 1, 'b': 'x'} (số được đổi sang int/float)."""
    out = {}
    for it in items or []:
        if "=" not in it:
            raise SystemExit(f"LỖI: {it!r} phải có dạng tên=giá_trị")
        k, v = it.split("=", 1)
        if re.fullmatch(r"-?\d+", v):
            v = int(v)
        elif re.fullmatch(r"-?\d*\.\d+", v):
            v = float(v)
        out[k.strip()] = v
    return out
