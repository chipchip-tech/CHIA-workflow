"""generate.py - sinh các file mà project không tự viết, vào thư mục chạy (không ghi vào cây project).

Gọi từ Project.copy_sources. File nào project đã có thì giữ nguyên (demo ALU có đủ nên không sinh gì).
  sim/run_sim.sh        Verilator build testbench + RTL (coverage, sim_main.cpp của kit), chạy trong sim/build/
  asic/config.mk        ORFS: platform, DESIGN_NAME, VERILOG_FILES, include, SDC, CORE_UTILIZATION, PLACE_DENSITY
  asic/constraint.sdc   clock chính + độ trễ vào/ra (io_pct × chu kỳ), như designs/*/gcd của ORFS
  sim/tb_<dut>.v        (project SoC, soc.framework) testbench UART: clock + reset, giải mã serial_tx, in ký tự ra log,
                        PASS khi thấy soc.done (dấu nhắc BIOS `litex>`), FAIL khi quá max_cycles; soc.boot = spiflash:
                        thêm model SPI flash đọc rtl/<dut>_flash.init (ảnh firmware bước gen ghi); soc.boot = sdcard:
                        model thẻ SD chế độ SPI đọc rtl/<dut>_sdcard.init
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


SD_MODEL = """
    // Model thẻ SD (soc.boot = sdcard), chế độ SPI 0 (SD Physical Layer Simplified Spec, phần SPI): nhận lệnh 6 byte
    // (01xxxxxx, tham số 32 bit, CRC7|1), trả R1 sau 1 byte chờ (Ncr). Kiểm những gì thẻ thật đòi:
    //   - trước CMD0 đầu tiên phải có >= 74 xung với CS cao, CMD0 phải có CRC 0x95; thiếu: thẻ không trả lời
    //   - CMD8 phải có CRC 0x87 (sai: R1 0x09), trả R7 lặp lại điện áp + mẫu kiểm
    //   - ACMD41 (sau CMD55) bận 2 lần rồi xong; thẻ SDHC cần HCS = 1, không có thì bận mãi
    //   - trước khi ACMD41 xong, xung SCK phải <= 400 kHz; sau đó <= 25 MHz; nhanh hơn: RESULT: FAIL
    //   - CMD58 trả OCR (CCS = 1: SDHC, +sd_sdsc: thẻ SDSC, CCS = 0, CMD17 theo địa chỉ byte bội 512)
    //   - CMD17: R1, 2 byte chờ, token 0xFE, 512 byte, 2 byte CRC; lệnh khác: R1 có bit lệnh lạ (0x04)
    // Ảnh {img} (mỗi dòng một byte hex, bước gen ghi; +bootimg=<file> chọn ảnh khác, ví dụ ảnh tải công suất của SAIF)
    // nằm từ sector {sector} (byte SD_BASE), cửa sổ SD_BYTES byte; ngoài cửa sổ đọc ra 0x00. +sd_nocard: không cắm thẻ.
    wire sck, cs_n, mosi;
    reg  miso = 1'b1;
    localparam integer SD_BYTES = 16384, SD_BASE = {base};
    reg [7:0] sdmem [0:SD_BYTES-1];
    reg [8*96-1:0] sd_file;
    reg sd_sdsc = 1'b0, sd_nocard = 1'b0;
    integer sd_i;
    initial begin
        for (sd_i = 0; sd_i < SD_BYTES; sd_i = sd_i + 1) sdmem[sd_i] = 8'h00;
        if (!$value$plusargs("bootimg=%s", sd_file)) sd_file = "{img}";
        sd_sdsc = $test$plusargs("sd_sdsc");
        sd_nocard = $test$plusargs("sd_nocard");
        if (sd_nocard) $display("TB: sdcard none");
        else begin
            $display("TB: sdcard image %0s (%0s)", sd_file, sd_sdsc ? "SDSC" : "SDHC");
            $readmemh(sd_file, sdmem);
        end
    end
    reg [7:0] sd_in = 8'hff, sd_out = 8'hff;
    reg [7:0] sd_q [0:1023];
    reg [7:0] sd_c [0:5];
    integer sd_bit = 0, sd_qh = 0, sd_qt = 0, sd_cn = 0, sd_pre = 0, sd_acmd = 0, sd_a, sd_k;
    reg sd_spi = 1'b0, sd_app = 1'b0, sd_ready = 1'b0;
    reg [31:0] sd_arg;
    reg [5:0] sd_idx;
    reg [7:0] sd_r1;
    real sd_t = 0.0;
    task sd_push(input [7:0] b);
        begin sd_q[sd_qt] = b; sd_qt = sd_qt + 1; end
    endtask
    task sd_exec;
        begin
            sd_idx = sd_c[0][5:0];
            sd_arg = {{sd_c[1], sd_c[2], sd_c[3], sd_c[4]}};
            sd_r1 = sd_ready ? 8'h00 : 8'h01;
            if (!sd_spi) begin
                if (sd_idx == 0 && sd_c[5] == 8'h95 && sd_pre >= 74) begin
                    sd_spi = 1'b1;
                    sd_push(8'hff); sd_push(8'h01);
                end else
                    $display("TB: sdcard ignored CMD%0d before init (%0d clocks with CS high, CRC %h)", sd_idx, sd_pre, sd_c[5]);
            end else begin
                sd_push(8'hff);
                if (sd_idx == 0) begin
                    sd_ready = 1'b0; sd_acmd = 0;
                    sd_push(sd_c[5] == 8'h95 ? 8'h01 : 8'h09);
                end else if (sd_idx == 8) begin
                    if (sd_c[5] != 8'h87) sd_push(sd_r1 | 8'h08);
                    else begin
                        sd_push(sd_r1); sd_push(8'h00); sd_push(8'h00); sd_push({{4'h0, sd_arg[11:8]}}); sd_push(sd_arg[7:0]);
                    end
                end else if (sd_idx == 55) sd_push(sd_r1);
                else if (sd_idx == 41 && sd_app) begin
                    if (sd_sdsc || sd_arg[30]) sd_acmd = sd_acmd + 1;
                    if (sd_acmd >= 3) sd_ready = 1'b1;
                    sd_push(sd_ready ? 8'h00 : 8'h01);
                end else if (sd_idx == 58) begin
                    sd_push(sd_r1); sd_push({{sd_ready, sd_ready & ~sd_sdsc, 6'h00}}); sd_push(8'hff); sd_push(8'h80); sd_push(8'h00);
                end else if (sd_idx == 16) sd_push(sd_arg == 512 ? sd_r1 : sd_r1 | 8'h40);
                else if (sd_idx == 17 && sd_ready) begin
                    if (sd_sdsc && sd_arg[8:0] != 0) sd_push(8'h20);
                    else begin
                        sd_a = (sd_sdsc ? sd_arg : sd_arg * 512) - SD_BASE;
                        sd_push(8'h00); sd_push(8'hff); sd_push(8'hff); sd_push(8'hfe);
                        for (sd_k = 0; sd_k < 512; sd_k = sd_k + 1)
                            sd_push((sd_a + sd_k >= 0 && sd_a + sd_k < SD_BYTES) ? sdmem[sd_a + sd_k] : 8'h00);
                        sd_push(8'h00); sd_push(8'h00);
                    end
                end else sd_push(sd_r1 | 8'h04);
                sd_app = sd_idx == 55;
            end
        end
    endtask
    always @(posedge cs_n) begin sd_bit = 0; sd_cn = 0; sd_qh = 0; sd_qt = 0; sd_out = 8'hff; miso = 1'b1; end
    always @(posedge sck) if (!sd_nocard) begin
        if (cs_n) begin
            if (!sd_spi) sd_pre = sd_pre + 1;
        end else begin
            if (sd_t > 0.0 && $realtime - sd_t < (sd_ready ? 39.9 : 2490.0)) begin
                $display("");
                $display("RESULT: FAIL sdcard SCK period %0.1f ns (max %0s) cycles=%0d", $realtime - sd_t,
                         sd_ready ? "25 MHz" : "400 kHz before ACMD41 done", cyc);
                $finish;
            end
            sd_t = $realtime;
            sd_in = {{sd_in[6:0], mosi}};
            sd_bit = sd_bit + 1;
            if (sd_bit == 8) begin
                sd_bit = 0;
                if (sd_cn > 0 || (sd_in[7:6] == 2'b01 && sd_qh == sd_qt)) begin
                    sd_c[sd_cn] = sd_in;
                    sd_cn = sd_cn + 1;
                    if (sd_cn == 6) begin sd_cn = 0; sd_qh = 0; sd_qt = 0; sd_exec; end
                end
                if (sd_qh < sd_qt) begin sd_out = sd_q[sd_qh]; sd_qh = sd_qh + 1; end
                else sd_out = 8'hff;
            end
        end
    end
    always @(negedge sck) if (!cs_n && !sd_nocard) miso = sd_out[7 - sd_bit];
"""


# ---- soc.blocks (18/12/2026): model của các khối có chân (kit soc/litex_blocks.py). @N@ thay bằng tên khối. ----
BLK_GPIO = """
    // soc.blocks gpio @N@: nối <n>_o -> <n>_i (firmware ghi mẫu rồi đọc lại).
    wire [@W@-1:0] @N@_o;
    wire [@W@-1:0] @N@_i = @N@_o;
"""
BLK_UART = """
    // soc.blocks uart @N@: nối <n>_tx -> <n>_rx (firmware gửi 2 byte rồi đọc lại).
    wire @N@_tx;
    wire @N@_rx = @N@_tx;
"""
BLK_SPI = """
    // soc.blocks spi @N@: slave SPI mode 0 (lấy mẫu MOSI cạnh lên SCK, đổi MISO cạnh xuống). Lần truyền đầu trả @FIRST@,
    // mỗi byte sau trả đảo bit của byte nhận ngay trước.
    wire @N@_clk, @N@_cs_n, @N@_mosi;
    reg  @N@_miso = 1'b1;
    reg [7:0] @N@_tx = 8'h@FIRSTHEX@, @N@_rx = 8'h00;
    integer @N@_n = 0;
    always @(negedge @N@_cs_n) begin @N@_n = 0; @N@_miso = @N@_tx[7]; end
    always @(posedge @N@_clk) if (@N@_cs_n === 1'b0) begin
        @N@_rx = {@N@_rx[6:0], @N@_mosi};
        @N@_n = @N@_n + 1;
        if (@N@_n == 8) begin @N@_tx = ~@N@_rx; @N@_n = 0; end
    end
    always @(negedge @N@_clk) if (@N@_cs_n === 1'b0) @N@_miso = @N@_tx[7 - @N@_n];
"""
BLK_I2C = """
    // soc.blocks i2c @N@: SDA kéo lên, nối AND giữa master (<n>_sda_o, 0 = kéo thấp) và model; SCL chỉ master lái.
    // Model EEPROM 256 byte ở địa chỉ 7 bit @ADDR@: ghi <địa chỉ ô><dữ liệu...>, đọc tiếp từ con trỏ (cả sau Sr).
    wire @N@_scl, @N@_sda_o;
    reg  @N@_slv = 1'b1;
    wire @N@_sda = @N@_sda_o & @N@_slv;
    wire @N@_sda_i = @N@_sda;
    reg [7:0] @N@_mem [0:255];
    reg [7:0] @N@_sh = 8'h00, @N@_ptr = 8'h00, @N@_rd = 8'h00;
    reg [2:0] @N@_st = 3'd0;      // 0 rảnh, 1 địa chỉ, 2 ô nhớ, 3 ghi, 4 đọc, 5 chờ STOP
    reg @N@_rw = 1'b0, @N@_mack = 1'b0;
    integer @N@_c = 0;
    always @(negedge @N@_sda) if (@N@_scl === 1'b1) begin @N@_st = 3'd1; @N@_c = 0; @N@_slv = 1'b1; end   // START, Sr
    always @(posedge @N@_sda) if (@N@_scl === 1'b1) begin @N@_st = 3'd0; @N@_c = 0; @N@_slv = 1'b1; end   // STOP
    always @(posedge @N@_scl) if (@N@_st != 3'd0 && @N@_st != 3'd5) begin
        @N@_c = @N@_c + 1;
        if (@N@_st != 3'd4 && @N@_c <= 8) @N@_sh = {@N@_sh[6:0], @N@_sda};
        if (@N@_st == 3'd4 && @N@_c == 9) @N@_mack = (@N@_sda === 1'b0);
    end
    always @(negedge @N@_scl) if (@N@_st != 3'd0 && @N@_st != 3'd5) begin
        if (@N@_st != 3'd4 && @N@_c == 8) begin               // 8 bit đã nhận: ACK hoặc NACK ở xung thứ 9
            if (@N@_st == 3'd1) begin
                @N@_rw = @N@_sh[0];
                @N@_slv = (@N@_sh[7:1] == 7'h@ADDRHEX@) ? 1'b0 : 1'b1;
            end else begin
                if (@N@_st == 3'd2) @N@_ptr = @N@_sh;
                else begin @N@_mem[@N@_ptr] = @N@_sh; @N@_ptr = @N@_ptr + 8'd1; end
                @N@_slv = 1'b0;
            end
        end else if (@N@_c == 9) begin                        // hết xung ACK: chuyển trạng thái
            @N@_c = 0;
            @N@_slv = 1'b1;
            if (@N@_st == 3'd1) @N@_st = (@N@_sh[7:1] != 7'h@ADDRHEX@) ? 3'd5 : (@N@_rw ? 3'd4 : 3'd2);
            else if (@N@_st == 3'd2) @N@_st = 3'd3;
            else if (@N@_st == 3'd4 && !@N@_mack) @N@_st = 3'd5;
            if (@N@_st == 3'd4) begin
                @N@_rd = @N@_mem[@N@_ptr];
                @N@_ptr = @N@_ptr + 8'd1;
                @N@_slv = @N@_rd[7];
            end
        end else if (@N@_st == 3'd4) begin
            @N@_slv = (@N@_c <= 7) ? @N@_rd[7 - @N@_c] : 1'b1;   // c = 8: thả SDA cho master ACK
        end
    end
"""
BLK_PWM = """
    // soc.blocks pwm @N@: từ cạnh lên đầu tiên đếm @WIN@ chu kỳ clock, đếm số chu kỳ mức cao; firmware đặt
    // @WIDTH@/@PERIOD@ nên phải được @HIGH@ (sai lệch tối đa 2). Kết quả in khi thấy soc.done.
    wire @N@;
    reg @N@_d = 1'b0, @N@_on = 1'b0;
    integer @N@_cyc = 0, @N@_high = 0;
    always @(posedge clk) begin
        @N@_d <= @N@;
        if (!rst && !@N@_on && @N@ === 1'b1 && @N@_d === 1'b0) @N@_on <= 1'b1;
        if (@N@_on && @N@_cyc < @WIN@) begin
            @N@_cyc <= @N@_cyc + 1;
            if (@N@ === 1'b1) @N@_high <= @N@_high + 1;
        end
    end
"""
BLK_PWM_DONE = """                        if (@N@_cyc < @WIN@ || @N@_high < @HIGH@ - 2 || @N@_high > @HIGH@ + 2) begin
                            $display("");
                            $display("RESULT: FAIL @N@ duty %0d/%0d (cần @HIGH@/@WIN@)", @N@_high, @N@_cyc);
                            blk_fail = 1'b1;
                        end else begin
                            $display("");
                            $display("TB: @N@ duty %0d/%0d ok", @N@_high, @N@_cyc);
                        end
"""


def _blocks_tb(cfg: dict) -> tuple[str, str, str]:
    """(khai báo + model, cổng nối vào DUT, kiểm khi thấy soc.done) cho các khối soc.blocks có chân."""
    from flow.project import _BLK
    models, ports, done = [], [], []
    for b in _BLK.norm((cfg.get("soc") or {}).get("blocks")):
        t, n = b["type"], b["name"]
        r = lambda text, **kw: _sub(text, N=n, **kw)
        if t == "gpio":
            models.append(r(BLK_GPIO, W=str(int(b["width"]))))
            ports += [f".{n}_o({n}_o)", f".{n}_i({n}_i)"]
        elif t == "uart":
            models.append(r(BLK_UART))
            ports += [f".{n}_tx({n}_tx)", f".{n}_rx({n}_rx)"]
        elif t == "spi":
            models.append(r(BLK_SPI, FIRST=f"0x{_BLK.SPI_FIRST:02x}", FIRSTHEX=f"{_BLK.SPI_FIRST:02x}"))
            ports += [f".{n}_{x}({n}_{x})" for x in ("clk", "cs_n", "mosi", "miso")]
        elif t == "i2c":
            models.append(r(BLK_I2C, ADDR=f"0x{_BLK.I2C_ADDR:02x}", ADDRHEX=f"{_BLK.I2C_ADDR:02x}"))
            ports += [f".{n}_scl({n}_scl)", f".{n}_sda_o({n}_sda_o)", f".{n}_sda_i({n}_sda_i)"]
        elif t == "pwm":
            win = 10 * _BLK.PWM_PERIOD
            kw = dict(WIN=str(win), WIDTH=str(_BLK.PWM_WIDTH), PERIOD=str(_BLK.PWM_PERIOD),
                      HIGH=str(10 * _BLK.PWM_WIDTH))
            models.append(r(BLK_PWM, **kw))
            ports.append(f".{n}({n})")
            done.append(r(BLK_PWM_DONE, **kw))
    return "".join(models), "".join(", " + x for x in ports), "".join(done)


def _sub(text: str, **kw) -> str:
    for k, v in kw.items():
        text = text.replace(f"@{k}@", v)
    return text


def soc_tb(cfg: dict, board: bool = False) -> str:
    """Testbench cho SoC có cổng clk, rst, serial_tx, serial_rx (litex_gen.py của kit): giải mã UART 8N1 trên serial_tx.
    board=True: module tb_board, DUT là vỏ board fpga_top (kit soc/board/arty_a7_100t: nút reset mức thấp, SCK lấy ở
    chân USRCCLKO của STARTUPE2, đổi bằng -d TB_CCLK=<đường dẫn>)."""
    soc, clk = cfg["soc"], cfg["clocks"][0]
    per = float(clk["period_ns"])
    cpb = max(4, round(1e9 / per / soc["uart_baud"]))
    done = str(soc["done"])
    n = len(done)
    boot = soc.get("boot")
    spi, sd = boot == "spiflash", boot == "sdcard"
    spi_ports = (", .spiflash_clk(sck), .spiflash_cs_n(cs_n), .spiflash_mosi(mosi), .spiflash_miso(miso)" if spi else
                 ", .spisdcard_clk(sck), .spisdcard_cs_n(cs_n), .spisdcard_mosi(mosi), .spisdcard_miso(miso)" if sd else "")
    tb_top = "tb_board" if board else cfg["sim"]["tb_top"]
    blk_models, blk_ports, blk_done = ("", "", "") if board else _blocks_tb(cfg)
    if board and sd:
        dut_inst = ("fpga_top dut (.CLK100MHZ(clk), .ck_rst(~rst), .uart_txd_in(rx), .uart_rxd_out(tx), .sd_cs_n(cs_n), "
                    ".sd_mosi(mosi), .sd_miso(miso), .sd_sck(sck), .led());")
    elif board:
        dut_inst = ("fpga_top dut (.CLK100MHZ(clk), .ck_rst(~rst), .uart_txd_in(rx), .uart_rxd_out(tx), .qspi_cs(cs_n), "
                    ".qspi_dq0(mosi), .qspi_dq1(miso), .qspi_dq2(), .qspi_dq3(), .led());\n"
                    "`ifndef TB_CCLK\n`define TB_CCLK dut.u_startup.USRCCLKO\n`endif\n"
                    "    assign sck = `TB_CCLK;")
    else:
        dut_inst = (f"{cfg['dut']} {cfg['sim']['dut_instance']} (.{clk['port']}(clk), .rst(rst), .serial_rx(rx), "
                    f".serial_tx(tx){spi_ports}{blk_ports});")
    ignore = IGN_BOARD if board else IGN_SIM
    spi_model = f"""
    // Model SPI flash (soc.boot = spiflash): chế độ SPI 0, lệnh READ 0x03 và FAST READ 0x0B (8 chu kỳ dummy), địa chỉ
    // 24 bit, đọc liên tục khi cs_n còn thấp. Ảnh nằm ở FLASH_OFF (soc.flash_offset), cửa sổ FLASH_BYTES byte; ngoài cửa
    // sổ đọc ra 0xff. Nội dung: {cfg['dut']}_flash.init (mỗi dòng một byte hex, bước gen ghi;
    // +bootimg=<file> chọn ảnh khác, ví dụ ảnh tải công suất {cfg['dut']}_flash_power.init của SAIF), phần còn lại đọc ra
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
        if (!$value$plusargs("bootimg=%s", flash_file)) flash_file = "{cfg['dut']}_flash.init";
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
""" if spi else SD_MODEL.replace("{img}", f"{cfg['dut']}_sdcard.init").replace(
        "{base}", str(int(soc.get("sd_sector", 64)) * 512)).replace(
        "{sector}", str(int(soc.get("sd_sector", 64)))).replace("{{", "{").replace("}}", "}") if sd else ""
    return f"""`timescale 1ns/1ps
// {tb_top}.v - SINH BỞI flow/generate.py (project SoC không có testbench riêng{"; vỏ board fpga_top" if board else ""}).
// Clock {per:g} ns, reset 16 chu kỳ, {"SPI flash nạp firmware, " if spi else "thẻ SD nạp firmware, " if sd else ""}UART {soc['uart_baud']} baud ({cpb} chu kỳ/bit) trên serial_tx: in từng ký tự ra log;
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
    reg blk_fail = 1'b0;     // soc.blocks: testbench tự kiểm (PWM) hỏng thì không in PASS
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
{spi_model}{blk_models}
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
{blk_done}                        if (!blk_fail) begin   // $finish của Verilator không dừng ngay: chỉ in một kết quả
                            $display("");
                            $display("RESULT: PASS chars=%0d cycles=%0d", nchar, cyc);
                        end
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
""" + _blocks_sdc(cfg) if (cfg.get("soc") or {}).get("framework") == "litex" else "")


def _blocks_sdc(cfg: dict) -> str:
    """soc.blocks: chân bất đồng bộ với clock (GPIO, UART phụ, I2C; vào có bộ đồng bộ 2 flop) không kiểm timing. SPI giữ
    độ trễ I/O như SPI flash (SCK do flop clock sys tạo, MISO lấy mẫu bằng clock sys)."""
    from flow.project import _BLK
    ins, outs = [], []
    for b in _BLK.norm(cfg["soc"].get("blocks")):
        n = b["name"]
        ins += {"gpio": [f"{n}_i*"], "uart": [f"{n}_rx"], "i2c": [f"{n}_sda_i"]}.get(b["type"], [])
        outs += {"gpio": [f"{n}_o*"], "uart": [f"{n}_tx"], "i2c": [f"{n}_scl", f"{n}_sda_o"], "pwm": [n]}.get(b["type"], [])
    if not ins and not outs:
        return ""
    return ("# soc.blocks: chân GPIO/UART phụ/I2C/PWM bất đồng bộ với clock (vào qua bộ đồng bộ 2 flop), không kiểm timing.\n"
            + (f"set_false_path -from [get_ports -quiet {{{' '.join(ins)}}}]\n" if ins else "")
            + (f"set_false_path -to   [get_ports -quiet {{{' '.join(outs)}}}]\n" if outs else ""))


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
