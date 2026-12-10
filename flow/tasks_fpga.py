"""tasks_fpga.py - task CHIA của bước FPGA (Vivado, khối vivado).

fpga_sim    xsim fpga/tb_fpga_top.v trên đúng các file của sources.f (UNISIM). Chỉ agent dùng: bộ lọc sớm vài giây, chặn
            file .v agent viết sai trước khi tốn khoảng 1 phút build.
fpga_build  build.tcl tới bitstream; rồi power_saif.tcl (kit): netlist sau route + xsim tb_power.v, SAIF, report_power;
            rồi mô phỏng gate-level netlist sau route với tb_gls.v. ok: có .bit, clock đúng clock.xdc, đo được công suất
            SAIF, GLS PASS. timing_met / signoff_met (thêm methodology không Critical) là gate của agent; baseline chỉ
            ghi lại (ở clock cao bản baseline có thể chưa đạt).
Quy ước của project: fpga/build.tcl đọc sources.f, clock.xdc, synth_opts.tcl, ghi out/<top>.bit, out/post_route.dcp,
reports/{util,timing,power,methodology}.rpt; tb_power.v gọi top là `dut`; tb_gls.v in `RESULT: PASS gls`.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from chia.base.ChiaFunction import ChiaFunction

from flow.common import judge_log, num, profile_info, read, sh, timed


def sources(fpga_dir: str) -> list[str]:
    lines = Path(fpga_dir, "sources.f").read_text().splitlines()
    return [ln.strip() for ln in lines if ln.strip() and not ln.strip().startswith("#")]


def timing(text: str) -> dict:
    """Dòng số ngay dưới tiêu đề WNS(ns) của Design Timing Summary."""
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        if ln.strip().startswith("WNS(ns)") and i + 2 < len(lines):
            v = lines[i + 2].split()
            try:
                return {"wns_ns": float(v[0]), "tns_ns": float(v[1]), "whs_ns": float(v[4]),
                        "ths_ns": float(v[5]), "hold_failing_endpoints": int(float(v[6]))}
            except (IndexError, ValueError):
                break
    return {}


def period_of(fpga: str) -> float | None:
    m = re.search(r"-period\s+([\d.]+)", read(os.path.join(fpga, "clock.xdc")))
    return float(m.group(1)) if m else None


def power(text: str, inst: str | None) -> dict:
    """report_power (W hoặc mW): tổng, động, tĩnh, độ tin cậy, tỉ lệ net khớp SAIF, công suất của một instance."""
    unit = {"W": 1.0, "mW": 1e-3, "uW": 1e-6}

    def val(label):
        m = re.search(rf"^\|\s*{label} \((W|mW|uW)\)\s*\|\s*([\d.]+)", text, re.M)
        return float(m.group(2)) * unit[m.group(1)] if m else None
    hu = re.search(r"^\|\s*Name\s*\|\s*Power \((W|mW|uW)\)\s*\|", text, re.M)
    im = re.search(rf"^\|\s+{re.escape(inst)}\s+\|\s*([\d.]+)", text, re.M) if inst else None
    conf = re.search(r"^\|\s*Confidence Level\s*\|\s*(\w+)", text, re.M)
    match = re.search(r"^\|\s*Design Nets Matched\s*\|\s*([\d.]+)%", text, re.M)
    return {"total_w": val("Total On-Chip Power"), "dynamic_w": val("Dynamic"), "static_w": val("Device Static"),
            "inst_w": float(im.group(1)) * unit[hu.group(1)] if im and hu else None,
            "confidence": conf.group(1) if conf else None,
            "nets_matched_pct": float(match.group(1)) if match else None}


@ChiaFunction(resources={"vivado": 1})
@timed
def fpga_sim(run_dir: str, cfg: dict) -> dict:
    """tb_fpga_top.v với đúng các file của sources.f; gate: RESULT: PASS fpga_top."""
    fpga = os.path.join(run_dir, "fpga")
    srcs = " ".join(sources(fpga))
    top = cfg["fpga"]["top"]
    cmd = (f"rm -rf xsim.dir && xvlog -nolog tb_{top}.v {srcs} $XILINX_VIVADO/data/verilog/src/glbl.v"
           f" && xelab -nolog --timescale 1ns/1ps -L unisims_ver -s tbsim tb_{top} glbl && xsim -nolog tbsim -R")
    rc, log, sec = sh(cmd, fpga, timeout=1200)
    Path(fpga, "xsim.log").write_text(log)
    m = re.search(rf"^RESULT: (PASS|FAIL) {top}", log, re.M)
    res = {"ok": rc == 0 and bool(m) and m.group(1) == "PASS", "rc": rc, "seconds": sec,
           "result": m.group(0) if m else None, "log_tail": log[-3000:]}
    profile_info(step="fpga_sim", ok=res["ok"], seconds=sec)
    return res


@ChiaFunction(resources={"vivado": 1})
@timed
def fpga_build(run_dir: str, cfg: dict, timeout_s: int = 3600, power_cycles: int = 20000) -> dict:
    f = cfg["fpga"]
    ooc = f.get("mode") == "ooc"
    fpga = os.path.join(run_dir, "fpga")
    os.makedirs(os.path.join(fpga, "out"), exist_ok=True)
    _, ver, _ = sh("vivado -version | head -1", fpga)
    rc, out, sec = sh("vivado -mode batch -nojournal -log out/vivado.log -source build.tcl", fpga, timeout=timeout_s)
    rep = lambda name: read(os.path.join(fpga, "reports", name))
    util, log, tim = rep("util.rpt"), read(os.path.join(fpga, "out", "vivado.log")), rep("timing.rpt")
    vl = power(rep("power.rpt"), None)
    bit = os.path.join(fpga, "out", f"{f['top']}.bit")
    period = period_of(fpga)
    clk = re.search(r"^\s*sys_clk\s+\{[^}]*\}\s+([\d.]+)\s+([\d.]+)", tim, re.M)
    dcp = os.path.join(fpga, "out", "post_route.dcp")
    res = {
        "vivado": ver.strip(), "rc": rc, "seconds": sec, "mode": f.get("mode", "board"),
        "bitstream": bit if os.path.isfile(bit) else None, "routed": os.path.isfile(dcp),
        **timing(tim),
        "clock_period_ns": period, "clock_mhz": round(1000 / period, 2) if period else None,
        "clock_in_report_ns": float(clk.group(1)) if clk else None,
        "lut": num(r"^\|\s*Slice LUTs\*?\s*\|\s*(\d+)", util, int),
        "ff": num(r"^\|\s*Slice Registers\s*\|\s*(\d+)", util, int),
        "bufg": num(r"^\|\s*BUFGCTRL\s*\|\s*(\d+)", util, int),
        "power_total_vl_w": vl["total_w"], "power_dynamic_vl_w": vl["dynamic_w"],
        "critical_warnings": len(re.findall(r"^CRITICAL WARNING:", log, re.M)),
        "warnings": len(re.findall(r"^WARNING:", log, re.M)),
        "warning_ids": sorted(set(re.findall(r"^(?:CRITICAL )?WARNING: \[([^\]]+)\]", log, re.M))),
        "reports": os.path.join(fpga, "reports"),
        # Checksum netlist sau route: trùng nhau thì hai lần chạy ra đúng cùng một placement + routing.
        "route_checksum": (re.findall(r"^Ending Routing Task \| Checksum: (\w+)", log, re.M) or [None])[-1],
    }
    wns, whs = res.get("wns_ns"), res.get("whs_ns")
    res["fmax_est_mhz"] = round(1000 / (period - wns), 1) if period and wns is not None and period - wns > 0 else None
    res["timing_met"] = wns is not None and wns >= 0 and (whs is None or whs >= 0)
    clock_ok = period is not None and res["clock_in_report_ns"] is not None and \
        abs(res["clock_in_report_ns"] - period) < 1e-3
    tail = out[-3000:]
    power_ok = power_cycles <= 0
    if res["routed"] and power_cycles > 0:
        # Mô phỏng netlist trong power_saif.tcl tự dừng sau sim.gls_timeout_s; chừa thêm 15 phút cho mở checkpoint,
        # biên dịch xsim và report_power.
        # Có ảnh tải công suất (SoC LiteX) thì xsim chạy 2 lần (GLS + SAIF), mỗi lần tối đa gls_timeout_s.
        gto = int(cfg["sim"].get("gls_timeout_s", 600))
        ptime = max(timeout_s, 2 * gto + 900)
        # sim_cfg.tcl do flow sinh lúc chép nguồn; agent dùng lại cây baseline nên giá trị có thể cũ (10/12/2026:
        # litex-soc-mini nâng gls_timeout_s lên 1800 sau baseline, xsim vẫn dừng ở 600 s). Ghi lại theo cfg hiện hành.
        scfg = os.path.join(fpga, "sim_cfg.tcl")
        if os.path.isfile(scfg):
            txt = open(scfg).read()
            new = re.sub(r"^set sim_timeout .*$", f"set sim_timeout {gto}", txt, flags=re.M)
            if new == txt and "sim_timeout" not in txt:
                new = txt.rstrip("\n") + f"\nset sim_timeout {gto}\n"
            if new != txt:
                open(scfg, "w").write(new)
        prc, pout, psec = sh(f"vivado -mode batch -nojournal -log out/power.log -source power_saif.tcl "
                             f"-tclargs {period} {power_cycles}", fpga, timeout=ptime)
        p = power(rep("power_saif.rpt"), f.get("power_instance"))
        res.update({"power_seconds": psec, "power_cycles": power_cycles, "power_total_w": p["total_w"],
                    "power_dynamic_w": p["dynamic_w"], "power_static_w": p["static_w"], "power_inst_w": p["inst_w"],
                    "power_confidence": p["confidence"], "saif_nets_matched_pct": p["nets_matched_pct"]})
        # SAIF chỉ có nghĩa khi phần lớn net khớp tên; khớp ít thì Vivado tự ước lượng như vector-less.
        res["saif_ok"] = (p["nets_matched_pct"] or 0) >= f["saif_min_match_pct"]
        power_ok = prc == 0 and p["dynamic_w"] is not None and res["saif_ok"]
        if not power_ok:
            tail += (f"\nSAIF khớp {p['nets_matched_pct']} % net (cần >= {f['saif_min_match_pct']} %)"
                     if not res["saif_ok"] else "") + "\n--- power_saif.tcl ---\n" + pout[-3000:]
    meth = {}
    for rule, sev, n in re.findall(r"^\|\s*([A-Z]+-\d+)\s*\|\s*(Critical Warning|Error|Warning|Advisory)\s*\|[^|]*\|\s*(\d+)",
                                   rep("methodology.rpt"), re.M):
        meth[rule] = {"severity": sev, "count": int(n)}
    res["methodology"] = meth
    res["methodology_critical"] = sum(v["count"] for v in meth.values() if v["severity"] in ("Critical Warning", "Error"))
    res["signoff_met"] = res["timing_met"] and res["methodology_critical"] == 0
    gls_ok = power_cycles <= 0
    if ooc and power_ok and power_cycles > 0:
        # Out-of-context: lần mô phỏng ghi SAIF chính là testbench của Sim chạy trên netlist sau route (GLS).
        glog = read(os.path.join(fpga, "xsim_pw", "xsim.log"))
        gls_ok, gres, _ = judge_log(glog, cfg)
        res.update({"gls_ok": gls_ok, "gls_result": gres})
        if not gls_ok:
            tail += "\n--- mô phỏng gate-level (testbench Sim trên netlist sau route) ---\n" + glog[-2000:]
        plog_f = os.path.join(fpga, "xsim_pw", "xsim_power.log")
        res["power_workload"] = "soc/power_fw (fixed)" if os.path.isfile(plog_f) else "sim testbench"
        if os.path.isfile(plog_f):
            # SAIF chạy ảnh tải cố định: lần chạy đó cũng phải PASS, công suất của một lần chạy hỏng không dùng được.
            plog = read(plog_f)
            pok, pres, _ = judge_log(plog, cfg)
            res["power_run_result"] = pres
            if not pok:
                gls_ok = res["gls_ok"] = False
                tail += "\n--- lần chạy tải công suất (soc/power_fw trên netlist sau route) ---\n" + plog[-2000:]
    elif power_ok and power_cycles > 0 and os.path.isfile(os.path.join(fpga, "out", "funcsim.v")):
        ps = int(round(period * 1000 / 2)) * 2
        grc, gout, gsec = sh("rm -rf xsim_gls && mkdir xsim_gls && cd xsim_gls && "
                             f"xvlog -nolog -d TB_PERIOD_PS={ps} ../out/funcsim.v ../tb_gls.v "
                             "$XILINX_VIVADO/data/verilog/src/glbl.v && "
                             "xelab -nolog -L unisims_ver -s tbg tb_gls glbl && xsim -nolog tbg -R",
                             fpga, timeout=timeout_s)
        Path(fpga, "xsim_gls.log").write_text(gout)
        m = re.search(r"^RESULT: (PASS|FAIL) gls", gout, re.M)
        gls_ok = grc == 0 and bool(m) and m.group(1) == "PASS"
        res.update({"gls_ok": gls_ok, "gls_seconds": gsec, "gls_result": m.group(0) if m else None})
        if not gls_ok:
            tail += "\n--- mô phỏng gate-level (tb_gls.v) ---\n" + gout[-2000:]
    elif power_cycles > 0:
        res["gls_ok"] = False
    built = res["routed"] if ooc else res["bitstream"] is not None
    res["ok"] = rc == 0 and built and wns is not None and clock_ok and power_ok and gls_ok
    if not clock_ok:
        tail += f"\nclock trong timing.rpt ({res['clock_in_report_ns']}) khác clock.xdc ({period})"
    res["log_tail"] = tail
    profile_info(step="fpga", ok=res["ok"], seconds=sec, wns_ns=wns, lut=res["lut"], ff=res["ff"])
    return res


@ChiaFunction(resources={"vivado": 1})
@timed
def board_build(run_dir: str, cfg: dict, flash_offset: int | None, timeout_s: int = 3600) -> dict:
    """Vỏ board (flow/board.py chuẩn bị <run_dir>/board/): build.tcl tới bitstream + .mcs (bitstream ở 0x0; SoC: thêm
    firmware ở flash_offset, project RTL: flash_offset None, chỉ bitstream), rồi GLS: tb_board.v (DUT là fpga_top) trên
    netlist funcsim sau route (SoC: kèm model flash). ok: có .bit và .mcs, timing đạt (WNS, WHS >= 0), GLS PASS theo
    sim.pass_patterns. Methodology chỉ ghi lại."""
    bd = os.path.join(run_dir, "board")
    os.makedirs(os.path.join(bd, "out"), exist_ok=True)
    _, ver, _ = sh("vivado -version | head -1", bd)
    targs = f"{flash_offset} fw.bin" if flash_offset is not None else "0"
    rc, out, sec = sh(f"vivado -mode batch -nojournal -log out/vivado.log -source build.tcl -tclargs {targs}",
                      bd, timeout=timeout_s)
    rep = lambda name: read(os.path.join(bd, "reports", name))
    util, log, tim = rep("util.rpt"), read(os.path.join(bd, "out", "vivado.log")), rep("timing.rpt")
    bit, mcs = (os.path.join(bd, "out", f"fpga_top.{x}") for x in ("bit", "mcs"))
    res = {"vivado": ver.strip(), "rc": rc, "seconds": sec, **timing(tim),
           "bitstream": bit if os.path.isfile(bit) else None, "bit_bytes": os.path.getsize(bit) if os.path.isfile(bit) else None,
           "mcs": mcs if os.path.isfile(mcs) else None, "flash_offset": flash_offset,
           "lut": num(r"^\|\s*Slice LUTs\*?\s*\|\s*(\d+)", util, int),
           "ff": num(r"^\|\s*Slice Registers\s*\|\s*(\d+)", util, int),
           "power_vl_w": power(rep("power.rpt"), None)["total_w"],
           "critical_warnings": len(re.findall(r"^CRITICAL WARNING:", log, re.M)),
           "warning_ids": sorted(set(re.findall(r"^(?:CRITICAL )?WARNING: \[([^\]]+)\]", log, re.M))),
           "reports": os.path.join(bd, "reports")}
    # Đường SPI (set_max_delay của board.xdc): slack nhỏ nhất của report_timing trong spi_out.rpt / spi_in.rpt.
    for k in ("spi_out", "spi_in"):
        s = re.findall(r"^\s*slack(?: \(\w+\))?\s+(-?[\d.]+)", rep(f"{k}.rpt"), re.M)
        res[f"{k}_slack_ns"] = min(float(x) for x in s) if s else None
    wns, whs = res.get("wns_ns"), res.get("whs_ns")
    res["timing_met"] = wns is not None and wns >= 0 and whs is not None and whs >= 0
    meth = {}
    for rule, sev, n in re.findall(r"^\|\s*([A-Z]+-\d+)\s*\|\s*(Critical Warning|Error|Warning|Advisory)\s*\|[^|]*\|\s*(\d+)",
                                   rep("methodology.rpt"), re.M):
        meth[rule] = {"severity": sev, "count": int(n)}
    res["methodology"] = meth
    res["methodology_critical"] = sum(v["count"] for v in meth.values() if v["severity"] in ("Critical Warning", "Error"))
    tail = out[-3000:]
    gls_ok = False
    if os.path.isfile(os.path.join(bd, "out", "funcsim.v")):
        gto = int(cfg["sim"].get("gls_timeout_s", 600))
        grc, gout, gsec = sh("rm -rf xsim_gls && mkdir xsim_gls && cd xsim_gls && "
                             "{ cp ../../rtl/*.init . 2>/dev/null || true; } && "
                             "xvlog -nolog ../out/funcsim.v ../tb_board.v $XILINX_VIVADO/data/verilog/src/glbl.v && "
                             "xelab -nolog -L unisims_ver -s tbb tb_board glbl && "
                             f"timeout {gto} xsim -nolog tbb -R", bd, timeout=gto + 900)
        Path(bd, "xsim_gls.log").write_text(gout)
        gls_ok, gres, _ = judge_log(gout, cfg)
        gls_ok = gls_ok and grc == 0
        res.update({"gls_ok": gls_ok, "gls_seconds": gsec, "gls_result": gres})
        if not gls_ok:
            tail += "\n--- GLS vỏ board (tb_board.v trên out/funcsim.v) ---\n" + gout[-2500:]
    res["ok"] = rc == 0 and bool(res["bitstream"]) and bool(res["mcs"]) and res["timing_met"] and gls_ok
    res["log_tail"] = tail
    profile_info(step="board", ok=res["ok"], seconds=sec, wns_ns=wns, lut=res["lut"])
    return res
