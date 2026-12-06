"""generate.py - sinh các file mà project không tự viết, vào thư mục chạy (không ghi vào cây project).

Gọi từ Project.copy_sources. File nào project đã có thì giữ nguyên (demo ALU có đủ nên không sinh gì).
  sim/run_sim.sh        Verilator build testbench + RTL (coverage, sim_main.cpp của kit), chạy trong sim/build/
  asic/config.mk        ORFS: platform, DESIGN_NAME, VERILOG_FILES, include, SDC, CORE_UTILIZATION, PLACE_DENSITY
  asic/constraint.sdc   clock chính + độ trễ vào/ra (io_pct × chu kỳ), như designs/*/gcd của ORFS
  sim/tb_<dut>.v        (project SoC, soc.framework) testbench UART: clock + reset, giải mã serial_tx, in ký tự ra log,
                        PASS khi thấy soc.done (dấu nhắc BIOS `litex>`), FAIL khi quá max_cycles; soc.boot = spiflash:
                        thêm model SPI flash đọc rtl/<dut>_flash.init (ảnh firmware bước gen ghi)
  fpga/ (mode ooc)      sources.f (RTL), build.tcl (synth_design -mode out_of_context, place, route, báo cáo),
                        sim_cfg.tcl (testbench cho mô phỏng netlist sau route: SAIF + GLS)
  asic/ (asic.sram_macro)  macro/ (file macro chép từ asic.macro_lib), <dut>_sram_macro.v (wrapper), tapcell.tcl,
                        pdn.tcl, signoff/<macro>.cdl (CDL hộp đen); config.mk thay SRAM hành vi bằng wrapper và thêm
                        ADDITIONAL_LEFS/LIBS/GDS, MACRO_PLACE_HALO, TAPCELL_TCL, PDN_TCL (flow/macro.py)
  asic/signoff/sky130A_mr.drc (asic.drc_deck = precheck)  deck DRC precheck chép từ <macro_lib>/decks/
"""
from __future__ import annotations

from pathlib import Path

from flow import macro


def _write(path: Path, text: str, mode: int | None = None) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    if mode:
        path.chmod(mode)


def rtl_files(cfg: dict) -> list[str]:
    """File RTL đọc vào công cụ (bỏ header .svh/.vh: chúng được `include)."""
    return [r for r in cfg["rtl"] if not r.endswith((".svh", ".vh"))]


def run_sim(cfg: dict) -> str:
    s = cfg["sim"]
    inc = " ".join(f"-I../{d}" for d in cfg["include_dirs"])
    files = " ".join(f"../{r}" for r in rtl_files(cfg))
    tb = Path(s["tb"]).name
    cov = "--coverage" if s.get("coverage_toggle", True) else "--coverage-line --coverage-user"
    return f"""#!/usr/bin/env bash
# run_sim.sh - SINH BỞI flow/generate.py (project không có bản riêng). Build và chạy testbench bằng Verilator.
#   ./run_sim.sh [plusargs...]      BUILD_ONLY=1: chỉ build; SKIP_BUILD=1: chỉ chạy binary đã build
# Binary chạy trong build/ (file testbench ghi ra, ví dụ VCD, nằm ở đó); coverage ghi vào build/coverage.dat.
set -euo pipefail
cd "$(dirname "$0")"
B=build; mkdir -p "$B"
if [ "${{SKIP_BUILD:-0}}" != 1 ]; then
    verilator --cc --exe --build -j 4 --prefix Vtb --timing --trace {cov} -Wno-fatal -Wno-lint -Wno-style \\
        --timescale 1ns/1ps {inc} --top-module {s['tb_top']} -Mdir "$B/obj" -o Vtb \\
        {files} {tb} "$PWD/sim_main.cpp" > "$B/build.log" 2>&1 || {{ tail -30 "$B/build.log"; exit 1; }}
fi
[ "${{BUILD_ONLY:-0}}" = 1 ] && exit 0
rm -f "$B/coverage.dat"
for f in ../rtl/*.init; do [ -e "$f" ] && cp -f "$f" "$B/"; done   # $readmemh của bộ nhớ đọc theo thư mục chạy
cd "$B" && ./obj/Vtb "$@" +cov_file=coverage.dat | tee sim.log
"""


IGN_BOARD = '''
            // Vỏ board: như flash thật, lệnh lạ thì bỏ qua tới khi cs_n lên (ví dụ giao dịch đầu mất 3 cạnh SCK qua
            // STARTUPE2, AR 52626; boot ROM đọc bỏ giao dịch đó).
            f_ign = 1'b1;
            $display("TB: spiflash ignored cmd 0x%h cycles=%0d", f_cmd, cyc);'''
IGN_SIM = '''
            $display("");
            $display("RESULT: FAIL spiflash cmd 0x%h unsupported cycles=%0d", f_cmd, cyc);
            $finish;'''


def soc_tb(cfg: dict, board: bool = False) -> str:
    """Testbench cho SoC có cổng clk, rst, serial_tx, serial_rx (litex_gen.py của kit): giải mã UART 8N1 trên serial_tx.
    board=True: module tb_board, DUT là vỏ board fpga_top (kit soc/board/arty_a7_100t: nút reset mức thấp, SCK lấy ở
    chân USRCCLKO của STARTUPE2, đổi bằng -d TB_CCLK=<đường dẫn>)."""
    soc, clk = cfg["soc"], cfg["clocks"][0]
    per = float(clk["period_ns"])
    cpb = max(4, round(1e9 / per / soc["uart_baud"]))
    done = str(soc["done"])
    n = len(done)
    spi = soc.get("boot") == "spiflash"
    spi_ports = ", .spiflash_clk(sck), .spiflash_cs_n(cs_n), .spiflash_mosi(mosi), .spiflash_miso(miso)" if spi else ""
    tb_top = "tb_board" if board else cfg["sim"]["tb_top"]
    if board:
        dut_inst = ("fpga_top dut (.CLK100MHZ(clk), .ck_rst(~rst), .uart_txd_in(rx), .uart_rxd_out(tx), .qspi_cs(cs_n), "
                    ".qspi_dq0(mosi), .qspi_dq1(miso), .qspi_dq2(), .qspi_dq3(), .led());\n"
                    "`ifndef TB_CCLK\n`define TB_CCLK dut.u_startup.USRCCLKO\n`endif\n"
                    "    assign sck = `TB_CCLK;")
    else:
        dut_inst = (f"{cfg['dut']} {cfg['sim']['dut_instance']} (.{clk['port']}(clk), .rst(rst), .serial_rx(rx), "
                    f".serial_tx(tx){spi_ports});")
    ignore = IGN_BOARD if board else IGN_SIM
    spi_model = f"""
    // Model SPI flash (soc.boot = spiflash): chế độ SPI 0, lệnh READ 0x03 và FAST READ 0x0B (8 chu kỳ dummy), địa chỉ
    // 24 bit, đọc liên tục khi cs_n còn thấp. Ảnh nằm ở FLASH_OFF (soc.flash_offset), cửa sổ FLASH_BYTES byte; ngoài cửa
    // sổ đọc ra 0xff. Nội dung: {cfg['dut']}_flash.init (mỗi dòng một byte hex, bước gen ghi;
    // +flash=<file> chọn ảnh khác, ví dụ ảnh tải công suất {cfg['dut']}_flash_power.init của SAIF), phần còn lại đọc ra
    // 0xff như flash đã xoá. Lệnh khác: RESULT: FAIL (tb_board: bỏ qua tới khi cs_n lên, như flash thật).
    wire sck, cs_n, mosi;
    reg  miso = 1'b1;
    localparam integer FLASH_BYTES = 65536, FLASH_OFF = {int(soc.get('flash_offset', 0))};
    reg [7:0] flash [0:FLASH_BYTES-1];
    reg [7:0] f_cmd = 8'h00;
    reg [23:0] f_addr = 24'h0;
    integer f_cnt = 0, f_k, f_i, f_a;
    reg [8*96-1:0] flash_file;
    initial begin
        for (f_i = 0; f_i < FLASH_BYTES; f_i = f_i + 1) flash[f_i] = 8'hff;
        if (!$value$plusargs("flash=%s", flash_file)) flash_file = "{cfg['dut']}_flash.init";
        $display("TB: flash image %0s", flash_file);
        $readmemh(flash_file, flash);
    end
    reg f_ign = 1'b0;
    always @(posedge cs_n) begin f_cnt = 0; f_ign = 1'b0; miso = 1'b1; end
    always @(posedge sck) if (!cs_n && !f_ign) begin
        if (f_cnt < 8) f_cmd = {{f_cmd[6:0], mosi}};
        else if (f_cnt < 32) f_addr = {{f_addr[22:0], mosi}};
        f_cnt = f_cnt + 1;
        if (f_cnt == 8 && f_cmd != 8'h03 && f_cmd != 8'h0b) begin{ignore}
        end
    end
    always @(negedge sck) if (!cs_n && !f_ign) begin
        f_k = f_cnt - (f_cmd == 8'h0b ? 40 : 32);
        if (f_k >= 0) begin
            f_a = f_addr + f_k / 8;
            miso = (f_a >= FLASH_OFF && f_a < FLASH_OFF + FLASH_BYTES) ? flash[f_a - FLASH_OFF][7 - f_k % 8] : 1'b1;
        end
    end
""" if spi else ""
    return f"""`timescale 1ns/1ps
// {tb_top}.v - SINH BỞI flow/generate.py (project SoC không có testbench riêng{"; vỏ board fpga_top" if board else ""}).
// Clock {per:g} ns, reset 16 chu kỳ, {"SPI flash nạp firmware, " if spi else ""}UART {soc['uart_baud']} baud ({cpb} chu kỳ/bit) trên serial_tx: in từng ký tự ra log;
// thấy "RX?" thì gửi "CHIA" vào serial_rx; sau ký tự thứ 8 reset SoC giữa chừng (+no_midrst: bỏ).
// Mã màu ANSI (ESC [ ... chữ cái) không tính vào chuỗi so khớp. RESULT: PASS khi chuỗi gần nhất là "{done}"; RESULT: FAIL khi quá +max_cycles. +vcd: ghi wave.vcd (rất lớn).
module {tb_top};
    reg clk = 1'b0, rst = 1'b1, rx = 1'b1;
    wire tx;
    always #({per / 2:g}) clk = ~clk;

    localparam integer CPB = {cpb};
    localparam [8*{n}-1:0] DONE = "{done}";
    reg [8*{n}-1:0] last = 0;
    reg [7:0] ch;
    reg esc = 1'b0;
    integer cyc = 0, nchar = 0, max_cycles = {int(soc['max_cycles'])}, i;
    always @(posedge clk) cyc <= cyc + 1;

    // Reset giữa chừng: sau ký tự thứ RST_AT trên serial_tx, giữ rst RST_LEN chu kỳ rồi nhả; SoC phải boot lại từ đầu
    // (các dòng kiểm bắt buộc in sau lần reset này). +no_midrst: bỏ.
    localparam integer RST_AT = 8, RST_LEN = 16;
    reg mid_go = 1'b0;
    always @(posedge mid_go) begin
        @(posedge clk);
        rst = 1'b1;
        repeat (RST_LEN) @(posedge clk);
        rst = 1'b0;
        $display("");
        $display("TB: mid-run reset done at cycle %0d", cyc);
    end

    // UART RX: thấy RX_PROMPT trên serial_tx thì gửi RX_DATA vào serial_rx (8N1, cùng baud, byte đầu chuỗi gửi trước).
    // Firmware của kit (uart_rx_test) in RX_PROMPT rồi đọc lại đúng RX_DATA.
    localparam [8*3-1:0] RX_PROMPT = "RX?";
    localparam [8*4-1:0] RX_DATA = "CHIA";
    reg [8*3-1:0] last_p = 0;
    reg rx_go = 1'b0;
    integer rb, rbit;
    always @(posedge rx_go) begin
        for (rb = 3; rb >= 0; rb = rb - 1) begin
            rx = 1'b0;
            repeat (CPB) @(posedge clk);
            for (rbit = 0; rbit < 8; rbit = rbit + 1) begin
                rx = RX_DATA[8*rb + rbit];
                repeat (CPB) @(posedge clk);
            end
            rx = 1'b1;
            repeat (CPB) @(posedge clk);
        end
        rx_go = 1'b0;
    end
{spi_model}
    // DUT đặt sau mọi khai báo tín hiệu nó nối tới (xvlog -sv không cho dùng tên trước khi khai báo).
    {dut_inst}

    initial begin
        if ($value$plusargs("max_cycles=%d", max_cycles)) ;
        if ($test$plusargs("vcd")) begin $dumpfile("wave.vcd"); $dumpvars(0, {tb_top}); end
        repeat (16) @(posedge clk);
        rst = 1'b0;
    end

    initial begin
        wait (!rst);
        wait (tx === 1'b1);
        forever begin
            @(negedge tx);
            repeat (CPB / 2) @(posedge clk);
            if (tx === 1'b0) begin
                for (i = 0; i < 8; i = i + 1) begin
                    repeat (CPB) @(posedge clk);
                    ch[i] = tx;
                end
                repeat (CPB) @(posedge clk);
                $write("%c", ch);
                nchar = nchar + 1;
                if (nchar == RST_AT && !mid_go && !$test$plusargs("no_midrst")) mid_go = 1'b1;
                if (ch == 8'h1b) esc = 1'b1;
                else if (esc) begin
                    if ((ch >= "A" && ch <= "Z") || (ch >= "a" && ch <= "z")) esc = 1'b0;
                end else begin
                    last_p = {{last_p[15:0], ch}};
                    if (last_p == RX_PROMPT) rx_go = 1'b1;
                    last = {"ch" if n == 1 else f"{{last[8*{n}-9:0], ch}}"};
                    if (last == DONE) begin
                        $display("");
                        $display("RESULT: PASS chars=%0d cycles=%0d", nchar, cyc);
                        $finish;
                    end
                end
            end
        end
    end

    always @(posedge clk) if (cyc >= max_cycles) begin
        $display("");
        $display("RESULT: FAIL timeout chars=%0d cycles=%0d", nchar, cyc);
        $finish;
    end
endmodule
"""


def asic_config(cfg: dict) -> str:
    a = cfg["asic"]
    rep, mlines = macro.config_lines(cfg) if a.get("sram_macro") else ({}, [])
    files = " \\\n                          ".join(f"$(FLOW_PRJ_DIR)../{rep.get(r, r)}" for r in rtl_files(cfg))
    if rep and not set(rep) <= set(rtl_files(cfg)):
        raise SystemExit(f"LỖI: asic.sram_macro: RTL không có {', '.join(rep)} (bước gen chưa tách SRAM?)")
    inc = " ".join(f"$(FLOW_PRJ_DIR)../{d}" for d in cfg["include_dirs"])
    extra = "".join(f"{x}\n" for x in a.get("config_extra", []))
    return f"""# config.mk - SINH BỞI flow/generate.py (project không có bản riêng). ORFS {a['platform']}, RTL → GDS.
# Agent ở pha 2 được sửa file này (không đổi PLATFORM, DESIGN_*, VERILOG_*, SDC_FILE).
FLOW_PRJ_DIR := $(dir $(DESIGN_CONFIG))

export PLATFORM             = {a['platform']}
export DESIGN_NAME          = {cfg['dut']}
export DESIGN_NICKNAME      = {cfg['dut']}
export VERILOG_FILES        = {files}
export VERILOG_INCLUDE_DIRS = {inc}
export SDC_FILE             = $(FLOW_PRJ_DIR)constraint.sdc

export CORE_UTILIZATION     = {a['utilization']}
export PLACE_DENSITY        = {a['place_density']}
{"".join(x + chr(10) for x in mlines)}{extra}"""


def asic_sdc(cfg: dict) -> str:
    clk, pct = cfg["clocks"][0], cfg["asic"]["io_pct"]
    return f"""# constraint.sdc - SINH BỞI flow/generate.py: clock chính và độ trễ vào/ra {pct:g} × chu kỳ (như gcd của ORFS).
current_design {cfg['dut']}
set clk_name  core_clock
set clk_port_name {clk['port']}
set clk_period {clk['period_ns']}
set clk_io_pct {pct}
set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port
set non_clock_inputs [lsearch -inline -all -not -exact [all_inputs] $clk_port]
set_input_delay  [expr $clk_period * $clk_io_pct] -clock $clk_name $non_clock_inputs
set_output_delay [expr $clk_period * $clk_io_pct] -clock $clk_name [all_outputs]
""" + ("""# SoC LiteX (từ 05/12/2026): tín hiệu bất đồng bộ với clock, đã có bộ đồng bộ 2 flop trong thiết kế: rst (chia_rst_sync
# của litex_gen.py), serial_rx (MultiReg của LiteX UART); serial_tx là UART, bên nhận lấy mẫu theo baud của nó. Không
# kiểm timing từ/tới các chân này; từ đầu ra bộ đồng bộ vào thiết kế là đường đồng bộ, STA vẫn kiểm. SPI flash giữ độ
# trễ I/O theo chu kỳ ở trên: LiteSPI
# tạo SCK bằng flop chạy clock sys và lấy mẫu MISO bằng clock sys, nên ràng buộc theo clock sys là đúng mô hình.
set_false_path -from [get_ports -quiet {rst serial_rx}]
set_false_path -to   [get_ports -quiet {serial_tx}]
""" if (cfg.get("soc") or {}).get("framework") == "litex" else "")


def fpga_ooc(cfg: dict) -> dict[str, str]:
    f, s = cfg["fpga"], cfg["sim"]
    srcs = "\n".join(f"../{r}" for r in rtl_files(cfg))
    inc = " ".join(f"../{d}" for d in cfg["include_dirs"])
    build = f"""# build.tcl - SINH BỞI flow/generate.py: Vivado out-of-context cho khối {cfg['dut']} (không vỏ board, không
# bitstream). Agent ở pha 2 được sửa file này (giữ part, đọc clock.xdc và synth_opts.tcl).
#   cd <run_dir>/fpga && vivado -mode batch -nojournal -log out/vivado.log -source build.tcl
set part  {f['part']}
set top   {cfg['dut']}
file mkdir out reports
# $readmemh của bộ nhớ (ví dụ ROM BIOS của SoC LiteX) đọc file .init theo thư mục chạy: chép từ rtl/ sang đây.
foreach f [glob -nocomplain ../rtl/*.init] {{ file copy -force $f . }}
set fh [open sources.f]
set srcs {{}}
foreach ln [split [read $fh] "\\n"] {{ set ln [string trim $ln]; if {{$ln ne "" && [string index $ln 0] ne "#"}} {{ lappend srcs $ln }} }}
close $fh
read_verilog -sv $srcs
read_xdc clock.xdc
set synth_args {{}}
if {{[file exists synth_opts.tcl]}} {{ source synth_opts.tcl }}
synth_design -top $top -part $part -mode out_of_context -include_dirs {{{inc}}} {{*}}$synth_args
report_utilization -file reports/post_synth_util.rpt
opt_design
place_design
route_design
report_utilization     -file reports/util.rpt
report_utilization     -hierarchical -file reports/util_hier.rpt
report_timing_summary  -max_paths 10 -file reports/timing.rpt
report_clock_utilization -file reports/clock_util.rpt
report_power           -file reports/power.rpt
report_methodology     -file reports/methodology.rpt
report_drc             -file reports/drc.rpt
write_checkpoint -force out/post_route.dcp
puts "BUILD_DONE"
"""
    tbfiles = " ".join(f"../../{x}" for x in [s["tb"]])
    incs = " ".join(f"../../{d}" for d in cfg["include_dirs"])
    simcfg = f"""# sim_cfg.tcl - SINH BỞI flow/generate.py: testbench chạy trên netlist sau route (power_saif.tcl của kit).
set tb_top   {s['tb_top']}
set dut_inst {s['dut_instance']}
set tb_files {{{tbfiles}}}
set inc_dirs {{{incs}}}
set sim_timeout {s.get('gls_timeout_s', 600)}
"""
    return {"sources.f": "# sources.f - SINH BỞI flow/generate.py: RTL đọc vào Vivado (đường dẫn tính từ fpga/).\n" + srcs + "\n",
            "build.tcl": build, "sim_cfg.tcl": simcfg}


def fill(prj, dst: Path) -> None:
    cfg = prj.cfg
    if cfg["generated"].get("soc_tb"):
        _write(dst / "sim" / f"tb_{cfg['dut']}.v", soc_tb(cfg))
    if "asic" in cfg["steps"] and (cfg["asic"]["sram_macro"] or cfg["asic"]["drc_deck"] == "precheck"):
        macro.stage(cfg, dst)                # file macro, deck DRC precheck (chép từ thư viện trên máy driver)
    if not cfg["rtl"]:                       # project SoC trước bước gen: chưa có RTL, after_gen gọi lại
        return
    if cfg["generated"]["run_sim"]:
        _write(dst / "sim" / "run_sim.sh", run_sim(cfg), 0o755)
    if "asic" in cfg["steps"] and cfg["generated"]["asic_config"]:
        _write(dst / "asic" / "config.mk", asic_config(cfg))
        _write(dst / "asic" / "constraint.sdc", asic_sdc(cfg))
    if "fpga" in cfg["steps"] and cfg["fpga"]["mode"] == "ooc":
        for name, text in fpga_ooc(cfg).items():
            _write(dst / "fpga" / name, text)
