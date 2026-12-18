"""tasks_asic.py - task CHIA của bước ASIC (ORFS, khối asic; GLS ở khối sim).

asic_stage(synth|floorplan|place|cts|route|finish)  `make <stage>` của ORFS, WORK_HOME trong thư mục chạy. finish còn đọc
        số liệu (metrics JSON, 6_finish.rpt, netlist), vẽ ảnh layout, và chuẩn bị GLS (model cell Yosys từ .lib tt).
Sau finish, các kiểm tra sign-off độc lập nhau chạy CÙNG LÚC (mỗi task xin cfg.asic.check_slots của resource asic):
asic_drc     `make drc`: KLayout chạy bộ luật DRC đầy đủ của platform trên GDS cuối; gate: 0 vi phạm. asic.drc_deck =
             precheck: deck efabless sky130A_mr.drc (xem _drc_precheck); có macro thì bỏ vi phạm trong khung macro
asic_lvs     `make lvs`: KLayout so GDS với netlist CDL; gate: khớp. Có asic.sram_macro: macro là hộp đen
asic_sta     một corner: kit asic/signoff.tcl qua `make run` (SPEF sau route, derate OCV hoặc .lib corner thật);
             gate: setup và hold slack >= 0, có ít nhất một clock
asic_quick   (bước agent integrate) synth → floorplan → place rồi kit asic/quick.tcl: diện tích instance, công suất
             vector-less và setup slack ước lượng sau place, để so wrapper/driver của các vòng mà không chờ route + LVS
asic_gls     (khối sim) Verilator chạy asic/gls/tb_gls_<dut>.v trên 6_final.v + model cell; gate: RESULT: PASS
"""
from __future__ import annotations

import fnmatch
import glob
import json
import os
import re
import shutil
from pathlib import Path

from chia.base.ChiaFunction import ChiaFunction

from flow import macro
from flow.common import judge_log, num, profile_info, read, run_logged, sh, timed

ORFS_FLOW = "/OpenROAD-flow-scripts/flow"            # trong khối asic (ORFS của host mount vào đây)
MAKE_STAGES = ["synth", "floorplan", "place", "cts", "route", "finish"]


def paths(run_dir: str, cfg: dict) -> dict:
    asic = os.path.join(run_dir, "asic")
    work = os.path.join(asic, "orfs")
    sub = os.path.join(cfg["asic"]["platform"], cfg["dut"], "base")
    return {"asic": asic, "work": work, "config": os.path.join(asic, "config.mk"), "cores": num_cores(cfg),
            **{k: os.path.join(work, k, sub) for k in ("logs", "reports", "results")}}


def num_cores(cfg: dict) -> int:
    """Số luồng cho OpenROAD/Yosys. Ray đặt OMP_NUM_THREADS=1 cho task và `nproc` tôn trọng biến này, nên ORFS tự dò ra 1
    (route chạy `openroad -threads 1`, phát hiện 04/12/2026). asic.num_cores nếu có (không quá số CPU thấy được), không
    thì 1/5 số CPU container thấy (20 → 4), tối thiểu 1."""
    avail = len(os.sched_getaffinity(0))
    n = cfg["asic"].get("num_cores")
    return max(1, min(int(n), avail)) if n else max(1, avail // 5)


def _make(P: dict, target: str, timeout_s: int, log_name: str, extra: list[str] | None = None,
          env: dict | None = None, cores: int | None = None) -> tuple[int, float, str]:
    cmd = ["make", "-C", ORFS_FLOW, f"DESIGN_CONFIG={P['config']}", f"WORK_HOME={P['work']}", target, *(extra or [])]
    env = {**(env or {}), "NUM_CORES": str(cores or P["cores"])}
    return run_logged(cmd, ORFS_FLOW, timeout_s, os.path.join(P["asic"], "make", f"{log_name}.log"), env)


def _lib_dir(cfg: dict) -> Path:
    return Path(ORFS_FLOW, "platforms", cfg["asic"]["platform"], "lib")


def sta_corners(cfg: dict) -> list[tuple[str, str | None, float]]:
    """(tên, .lib hoặc None = LIB_FILES của flow, derate): tt, tt + OCV, và (asic.sta_lib_corners) mọi .lib corner thật
    có trên máy. Từ 06/12/2026 mặc định chỉ tt và tt + OCV (người dùng chốt; ss/ff bật lại khi cần)."""
    a = cfg["asic"]
    out = [("tt", None, 0.0)]
    if a.get("ocv_derate"):
        out.append((f"tt_ocv{int(round(a['ocv_derate'] * 100))}", None, float(a["ocv_derate"])))
    for lib in (sorted(_lib_dir(cfg).glob(a["corner_glob"])) if a.get("sta_lib_corners") else []):
        out.append((lib.stem.replace(a["cell_prefix"], ""), str(lib), 0.0))
    return out


@ChiaFunction(resources={"asic": 1})
@timed
def asic_stage(run_dir: str, cfg: dict, stage: str, timeout_s: int = 3600) -> dict:
    P = paths(run_dir, cfg)
    rc, sec, tail = _make(P, stage, timeout_s, stage)
    res = {"stage": stage, "rc": rc, "seconds": sec, "ok": rc == 0, "log_tail": tail}
    if stage == "synth":
        _, ver, _ = sh("yosys -V; openroad -version 2>/dev/null | head -1", ORFS_FLOW)
        res["tools"] = ver.strip()
        if rc == 0 and not os.path.isdir(P["results"]):
            res["ok"] = False
            res["log_tail"] = f"make synth xong nhưng không có {P['results']}: ORFS này không nhận WORK_HOME?\n" + tail
    if stage == "floorplan" and rc == 0 and cfg["asic"].get("sram_macro"):
        # PDN_TCL của design phải được ORFS dùng (platform đặt PDN_TCL bằng ?=), nếu không chân nguồn macro bỏ ngỏ.
        logs = " ".join(read(os.path.join(P["logs"], f)) for f in sorted(os.listdir(P["logs"]))
                        if f.startswith("2_")) if os.path.isdir(P["logs"]) else ""
        if "CHIA_MACRO_PDN" not in logs + read(os.path.join(P["asic"], "make", "floorplan.log")):
            res["ok"] = False
            res["log_tail"] = ("floorplan xong nhưng log không có CHIA_MACRO_PDN: ORFS không dùng asic/pdn.tcl "
                               "(platform ghi PDN_TCL bằng =?), chân vccd1/vssd1 của macro chưa nối\n" + tail)
    if stage == "finish" and rc == 0:
        res.update(_metrics(P, cfg))
        g = _gls_prep(P, cfg, timeout_s)
        res["gls_prep_ok"] = g["ok"]
        res["sta_corner_list"] = [list(c) for c in sta_corners(cfg)]
        res["ok"] = res["gate_ok"] and g["ok"]
        if not g["ok"]:
            res["log_tail"] = "chuẩn bị GLS (Yosys) lỗi:\n" + g["log_tail"]
    profile_info(step=f"asic_{stage}", ok=res["ok"], seconds=sec)
    return res


@ChiaFunction(resources={"asic": 1})
@timed
def asic_quick(run_dir: str, cfg: dict, timeout_s: int = 3600) -> dict:
    """Đo ASIC nhanh cho bước integrate (17/12/2026): make synth, floorplan, place rồi quick.tcl trên 3_place.odb.
    Trả qa_area_um2 (instance, gồm macro), qa_power_w (vector-less, RC ước lượng sau place), qa_setup_ws_ns, qa_instances.
    Gate: các bước make xong và đọc được diện tích, công suất. Setup slack sau place chưa có cây clock: chỉ ghi lại."""
    P = paths(run_dir, cfg)
    res = {"rc": 0, "seconds": 0.0, "ok": False, "log_tail": ""}
    for st in ("synth", "floorplan", "place"):
        rc, sec, tail = _make(P, st, timeout_s, st)
        res["seconds"] += sec
        if rc != 0:
            res.update(rc=rc, stage=st, log_tail=tail)
            profile_info(step="asic_quick", ok=False, seconds=res["seconds"])
            return res
    tcl = os.path.join(P["asic"], "quick.tcl")
    shutil.copyfile(Path(__file__).parent / "kit" / "asic" / "quick.tcl", tcl)   # bản của flow, không lấy từ cây vòng
    rc, sec, tail = _make(P, "run", timeout_s, "quick", [f"RUN_SCRIPT={tcl}", "RUN_LOG_NAME_STEM=quick"])
    res["seconds"] += sec
    text = read(os.path.join(P["asic"], "make", "quick.log"))
    m = re.search(r"^QUICK parasitics=(\S+) instances=(\S+) setup_ws=(\S+)", text, re.M)
    f = lambda x: None if x in (None, "NA") else float(x)
    res.update(rc=rc, stage="quick", qa_parasitics=m.group(1) if m else None,
               qa_instances=_int_or_none(m.group(2)) if m else None, qa_setup_ws_ns=f(m.group(3)) if m else None,
               qa_area_um2=num(r"^Design area\s+([\d.]+)\s+um?\^2", text),
               qa_power_w=num(r"^Total\s+\S+\s+\S+\s+\S+\s+([\d.eE+-]+)", text))
    res["ok"] = rc == 0 and res["qa_area_um2"] is not None and res["qa_power_w"] is not None
    res["log_tail"] = "" if res["ok"] else (tail if rc else "quick.tcl: không đọc được diện tích/công suất\n" + text)[-2000:]
    profile_info(step="asic_quick", ok=res["ok"], seconds=res["seconds"])
    return res


def _int_or_none(x):
    return int(x) if x and x.isdigit() else None


def _metrics(P: dict, cfg: dict) -> dict:
    """Số liệu sau finish: metrics JSON của ORFS (logs/*.json), báo cáo 6_finish.rpt, netlist 6_final.v."""
    metrics = {}
    for f in sorted(Path(P["logs"]).glob("*.json")):
        try:
            metrics.update(json.loads(f.read_text()))
        except (OSError, ValueError):
            pass
    fin = read(os.path.join(P["reports"], "6_finish.rpt"))

    def m(keys, pattern=None):
        for k in keys:
            if isinstance(metrics.get(k), (int, float)):
                return metrics[k]
        return num(pattern, fin) if pattern else None

    gds = os.path.join(P["results"], "6_final.gds")
    r = {
        "gds": gds if os.path.isfile(gds) else None,
        "setup_ws_ns": m(["finish__timing__setup__ws"], r"^worst slack max\s+(-?[\d.]+)"),
        "hold_ws_ns": m(["finish__timing__hold__ws"], r"^worst slack min\s+(-?[\d.]+)"),
        "setup_tns_ns": m(["finish__timing__setup__tns"], r"^tns(?: max)?\s+(-?[\d.]+)"),
        "area_um2": m(["finish__design__instance__area"], r"^Design area\s+([\d.]+)\s+um?\^2"),
        "util_pct": m(["finish__design__instance__utilization"], r"^Design area\s+[\d.]+\s+um?\^2\s+([\d.]+)%"),
        "core_area_um2": m(["finish__design__core__area", "floorplan__design__core__area"]),
        "die_area_um2": m(["finish__design__die__area", "floorplan__design__die__area"]),
        "stdcells": m(["finish__design__instance__count__stdcell"]),
        "power_total_w": m(["finish__power__total"], r"^Total\s+\S+\s+\S+\s+\S+\s+([\d.eE+-]+)"),
        "drc_errors": m(["detailedroute__route__drc_errors", "route__drc_errors"]),
        "antenna_nets": m(["detailedroute__antenna__violating__nets", "finish__antenna__violating__nets"]),
        "clock_period_ns": m(["finish__timing__clock__period"]),
    }
    if isinstance(r["util_pct"], float) and r["util_pct"] <= 1.0 and "finish__design__instance__utilization" in metrics:
        r["util_pct"] = round(100 * r["util_pct"], 2)           # metrics JSON ghi tỉ lệ 0..1
    pre = cfg["asic"]["cell_prefix"]
    cells = {}
    for t in re.findall(rf"^\s*{re.escape(pre)}(\w+?)_\d+\s+\S+\s*\(", read(os.path.join(P["results"], "6_final.v")), re.M):
        cells[t] = cells.get(t, 0) + 1
    logic = {k: v for k, v in cells.items() if not k.startswith(("tapvpwrvgnd", "decap", "fill", "tap"))}
    r["cells"] = dict(sorted(logic.items(), key=lambda kv: -kv[1]))
    r["n_flop"] = sum(v for k, v in logic.items() if re.match(r"(s?df|edf|sedf|dlx|dlr)", k))
    r["n_icg"] = sum(v for k, v in logic.items() if cfg["asic"]["icg_cell"] in k)
    r["n_clkbuf"] = sum(v for k, v in logic.items() if k.startswith(("clkbuf", "clkinv", "clkdlybuf")))
    r["n_logic_cells"] = sum(logic.values())
    steps = {}
    for f in sorted(Path(P["logs"]).glob("*.log")):
        mm = re.search(r"Elapsed time: (?:(\d+):)?(\d+):([\d.]+)", read(str(f)))
        if mm:
            steps[f.stem] = round(int(mm.group(1) or 0) * 3600 + int(mm.group(2)) * 60 + float(mm.group(3)), 1)
    r["orfs_step_seconds"] = steps
    png = os.path.join(P["asic"], "layout.png")
    if r["gds"]:
        lyp = next(iter(sorted(Path(ORFS_FLOW, "platforms", cfg["asic"]["platform"]).glob("*.lyp"))), None)
        cmd = f"klayout -zz -r render_gds.py -rd gds={r['gds']} -rd png={png}" + (f" -rd lyp={lyp}" if lyp else "")
        # Ảnh toàn chip chỉ vẽ kim loại + via: lớp FEOL của cell và filler phủ kín lõi thành một mảng màu.
        if cfg["asic"]["platform"].startswith("sky130"):
            cmd += " -rd layers=" + ",".join(f"{m}/{d}" for m in range(68, 73) for d in (20, 44) if (m, d) != (72, 44)) \
                + ",235/4"
        _, out, _ = sh(cmd, P["asic"], timeout=600)
        r["layout_png"] = png if os.path.isfile(png) else None
        if not r["layout_png"]:
            r["layout_png_error"] = out[-1000:]
    r["reports"] = P["reports"]
    r["metrics_json"] = {k: v for k, v in metrics.items() if isinstance(v, (int, float, str))}
    r["gate_ok"] = (r["gds"] is not None and r["setup_ws_ns"] is not None and r["setup_ws_ns"] >= 0
                    and (r["hold_ws_ns"] is None or r["hold_ws_ns"] >= 0) and not r["drc_errors"]
                    and r["antenna_nets"] == 0)
    return r


def _gls_prep(P: dict, cfg: dict, timeout_s: int) -> dict:
    """Model Verilog của cell từ .lib tt (asic/gls/build/cells.v; cell Yosys không chuyển được, ví dụ ICG dlclkp mô tả
    bằng statetable, nằm trong asic/gls/cells_extra.v của kit) và bản chép netlist 6_final.v."""
    b = os.path.join(P["asic"], "gls", "build")
    os.makedirs(b, exist_ok=True)
    lib = _lib_dir(cfg) / cfg["asic"]["tt_lib"]
    net = os.path.join(P["results"], "6_final.v")
    rc, out, _ = sh(f"yosys -q -p 'read_liberty -ignore_miss_func {lib}; write_verilog -noattr cells.v' && "
                    f"cp {net} 6_final.v", b, timeout=timeout_s)
    ok = rc == 0 and os.path.isfile(os.path.join(b, "cells.v")) and os.path.isfile(os.path.join(b, "6_final.v"))
    name = cfg["asic"].get("sram_macro")
    if ok and name:                    # model Verilog của macro (nhà cung cấp), tắt in từng lần truy cập (VERBOSE)
        src = read(os.path.join(P["asic"], "macro", f"{name}.v"))
        mdl, n = re.subn(r"(parameter\s+VERBOSE\s*=\s*)1\b", r"\g<1>0", src)
        if n != 1:
            return {"ok": False, "log_tail": f"model {name}.v: không thấy đúng một dòng 'parameter VERBOSE = 1'"}
        open(os.path.join(b, "macro_model.v"), "w").write(mdl)
    return {"ok": ok, "log_tail": out[-2000:]}


@ChiaFunction(resources={"asic": 1})
@timed
def asic_drc(run_dir: str, cfg: dict, timeout_s: int = 3600) -> dict:
    P = paths(run_dir, cfg)
    if cfg["asic"]["drc_deck"] == "precheck":
        res = _drc_precheck(P, cfg, timeout_s)
    else:
        rc, sec, tail = _make(P, "drc", timeout_s, "drc")
        res = {"rc": rc, "seconds": sec, "log_tail": tail, "drc_deck": "orfs", **_drc_result(P)}
    res["ok"] = res["rc"] == 0 and res["drc_klayout"] == 0
    sec = res["seconds"]
    profile_info(step="asic_drc", ok=res["ok"], seconds=sec)
    return res


def _drc_precheck(P: dict, cfg: dict, timeout_s: int) -> dict:
    """Deck precheck efabless (sky130A_mr.drc: FEOL, BEOL, offgrid) trên GDS cuối đã chép hình pin sang lớp vẽ
    (asic/signoff/<dut>.gds, KLayout Ruby asic/signoff/pins_drawn.rb). Có macro thì bỏ vi phạm nằm trọn trong khung
    macro (đếm riêng drc_in_macro)."""
    sd = os.path.join(P["asic"], "signoff")
    os.makedirs(sd, exist_ok=True)
    dut, name = cfg["dut"], cfg["asic"].get("sram_macro") or ""
    gds, rb = os.path.join(sd, f"{dut}.gds"), os.path.join(sd, "pins_drawn.rb")
    open(rb, "w").write(macro.PINS_RB)
    rc, out, s1 = sh(f"klayout -b -r {rb} -rd input={P['results']}/6_final.gds -rd output={gds} -rd top_cell={dut} "
                     f"-rd macro={name or '-'}", sd, timeout=timeout_s)
    boxes = [tuple(map(float, ln.split()[2:6])) for ln in out.splitlines() if ln.startswith("MACRO_BBOX ")]
    pins = {ln.split()[1]: int(ln.split()[2]) for ln in out.splitlines() if ln.startswith("PINS_DRAWN ")}
    base = {"drc_deck": "precheck", "drc_gds": gds, "drc_pins_drawn": pins, "drc_macro_boxes": boxes}
    if rc != 0 or "PINS_DONE" not in out or (name and not boxes):
        return {"rc": rc or 1, "seconds": s1, "drc_klayout": None, "drc_status": "error", **base,
                "log_tail": "chép hình pin / tìm macro trong GDS lỗi" + (f" (không thấy instance {name})" if name and
                                                                          not boxes else "") + ":\n" + out[-1500:]}
    lyrdb = os.path.join(sd, "drc_precheck.lyrdb")
    rc, sec, tail = run_logged(["klayout", "-b", "-r", os.path.join(sd, macro.PRECHECK_DECK), "-rd", f"input={gds}",
                                "-rd", f"report={lyrdb}", "-rd", f"top_cell={dut}", "-rd", "feol=true", "-rd",
                                "beol=true", "-rd", "offgrid=true", "-rd", "thr=4"], sd, timeout_s,
                               os.path.join(sd, "drc_precheck.log"))
    if rc != 0 or not os.path.isfile(lyrdb):
        return {"rc": rc or 1, "seconds": s1 + sec, "drc_klayout": None, "drc_status": "error", **base, "log_tail": tail}
    f = macro.drc_filter(lyrdb, boxes)
    # Mật độ kim loại tối đa trên toàn khối (check riêng của efabless precheck, không bỏ phần macro: mật độ tính cả khối).
    dens_db = os.path.join(sd, "density.lyrdb")
    rc2, sec2, tail2 = run_logged(["klayout", "-b", "-r", os.path.join(sd, macro.DENSITY_DECK), "-rd", f"input={gds}",
                                   "-rd", f"top_cell={dut}", "-rd", f"report={dens_db}"], sd, timeout_s,
                                  os.path.join(sd, "density.log"))
    dlog = read(os.path.join(sd, "density.log"))
    dens = {m.group(1): round(float(m.group(2)), 4) for m in re.finditer(r"(\w+)_ca_density is ([\d.eE+-]+)", dlog)}
    if rc2 != 0 or not os.path.isfile(dens_db) or len(dens) < 6:
        return {"rc": rc2 or 1, "seconds": round(s1 + sec + sec2, 2), "drc_klayout": None, "drc_status": "error", **base,
                **f, "log_tail": "kiểm mật độ kim loại (met_min_ca_density.lydrc) lỗi:\n" + tail2[-1500:]}
    nd = read(dens_db).count("<item>")
    f["drc_main"], f["drc_density_violations"], f["drc_ca_density"] = f["drc_klayout"], nd, dens
    f["drc_klayout"] += nd
    if nd:
        f.setdefault("drc_rules", {})
        for r in re.findall(r"<category>'?([^<']+)'?</category>", read(dens_db).split("<items>", 1)[-1]):
            f["drc_rules"][r] = f["drc_rules"].get(r, 0) + 1
    return {"rc": 0, "seconds": round(s1 + sec + sec2, 2), **base, **f, "drc_lyrdb": lyrdb, "drc_density_lyrdb": dens_db,
            "drc_status": "clean" if f["drc_klayout"] == 0 else "violations", "log_tail": tail[-1500:]}


def _drc_result(P: dict) -> dict:
    """reports/6_drc.lyrdb (XML, mỗi vi phạm một <item>), 6_drc_count.rpt (số vi phạm). Platform không có bộ luật thì
    ORFS ghi "DRC not supported" vào lyrdb."""
    lyrdb = os.path.join(P["reports"], "6_drc.lyrdb")
    db = read(lyrdb)
    if "not supported" in db[:200]:
        return {"drc_klayout": None, "drc_status": "unsupported", "drc_lyrdb": lyrdb,
                "log_tail": "ORFS này không có bộ luật DRC KLayout cho platform (KLAYOUT_DRC_FILE rỗng)"}
    if not db:
        return {"drc_klayout": None, "drc_status": "missing", "drc_lyrdb": None}
    items = db.split("<items>", 1)[1] if "<items>" in db else ""
    rules = {}
    for r in re.findall(r"<category>'?([^<']+)'?</category>", items):
        rules[r] = rules.get(r, 0) + 1
    n = sum(rules.values())
    cnt = read(os.path.join(P["reports"], "6_drc_count.rpt")).strip()
    if cnt.isdigit():
        n = int(cnt)
    return {"drc_klayout": n, "drc_status": "clean" if n == 0 else "violations",
            "drc_rules": dict(sorted(rules.items(), key=lambda kv: -kv[1])[:20]), "drc_lyrdb": lyrdb}


@ChiaFunction(resources={"asic": 1})
@timed
def asic_lvs(run_dir: str, cfg: dict, timeout_s: int = 3600) -> dict:
    """Deck Python in "Congratulations! Netlists match." hoặc "Netlists don't match" và luôn thoát 0, nên phải đọc
    chữ; deck Ruby ghi trạng thái vào 6_lvs.lvsdb. Không có deck thì ORFS ghi "LVS not supported" vào lvsdb."""
    P = paths(run_dir, cfg)
    extra, name = [], cfg["asic"].get("sram_macro")
    if name:                                  # macro là hộp đen: CDL chỉ chân + deck có blank_circuit
        sd = os.path.join(P["asic"], "signoff")
        rc, out, _ = sh(f"make -s -C {ORFS_FLOW} DESIGN_CONFIG={P['config']} WORK_HOME={P['work']} "
                        "print-KLAYOUT_LVS_FILE print-CDL_FILE", ORFS_FLOW, timeout=300)
        v = dict(re.findall(r"^(KLAYOUT_LVS_FILE|CDL_FILE)\s*[:=]\s*(\S+)\s*$", out, re.M))
        if len(v) != 2 or not all(os.path.isfile(x) for x in v.values()):
            return {"ok": False, "rc": 1, "seconds": 0, "lvs": "error", "log_tail": "không đọc được KLAYOUT_LVS_FILE/"
                    f"CDL_FILE của platform (make print-...):\n{out[-1500:]}"}
        deck = os.path.join(sd, "lvs_macro_blackbox" + os.path.splitext(v["KLAYOUT_LVS_FILE"])[1])
        pins, _ = macro.lef_pins(Path(P["asic"], "macro", f"{name}.lef"), name)
        err = macro.lvs_deck(v["KLAYOUT_LVS_FILE"], name, deck, pins)
        if err:
            return {"ok": False, "rc": 1, "seconds": 0, "lvs": "error", "log_tail": err}
        cdl = os.path.join(sd, "cdl_with_macro.cdl")
        open(cdl, "w").write(read(v["CDL_FILE"]) + "\n" + read(os.path.join(sd, f"{name}.cdl")))
        extra = [f"KLAYOUT_LVS_FILE={deck}", f"CDL_FILE={cdl}"]
        # 6_final.cdl do write_cdl -masters $CDL_FILE sinh và chỉ phụ thuộc 6_final.v: bản cũ (không có CDL macro) phải
        # xoá để make sinh lại với CDL hộp đen.
        stale = [os.path.join(P["results"], "6_final.cdl"),
                 os.path.join(P["work"], "objects", os.path.relpath(P["results"], os.path.join(P["work"], "results")),
                              "6_final_concat.cdl")]
        for f in stale:
            if os.path.isfile(f):
                os.remove(f)
    rc, sec, tail = _make(P, "lvs", timeout_s, "lvs", extra)
    lvsdb = os.path.join(P["results"], "6_lvs.lvsdb")
    db = read(lvsdb)
    log = read(os.path.join(P["logs"], "6_lvs.log")) + read(os.path.join(P["asic"], "make", "lvs.log"))
    dut = cfg["dut"]
    if "not supported" in db[:200]:
        st = "unsupported"
    elif re.search(r"Netlists don'?t match|Netlists do not match", log):
        st = "mismatch"
    elif re.search(r"Netlists match", log):
        st = "match"
    else:
        m = re.search(rf"circuit\({dut} {dut} (\w+)", db)
        st = {"match": "match", "nomatch": "mismatch", "mismatch": "mismatch"}.get(m.group(1), "unknown") if m \
            else "unknown"
    res = {"rc": rc, "seconds": sec, "lvs": st, "lvsdb": lvsdb if os.path.isfile(lvsdb) else None,
           "lvs_blackbox": [name] if name else [],
           "lvs_log": os.path.join(P["logs"], "6_lvs.log"), "log_tail": tail, "ok": rc == 0 and st == "match"}
    profile_info(step="asic_lvs", ok=res["ok"], seconds=sec)
    return res


def setup_report_only(cfg: dict, corner: str) -> bool:
    """Corner chỉ báo cáo setup (asic.sta_setup_report_only, glob theo tên corner); hold ở corner đó vẫn là gate."""
    return any(fnmatch.fnmatch(corner, g) for g in cfg["asic"].get("sta_setup_report_only") or [])


@ChiaFunction(resources={"asic": 1})
@timed
def asic_sta(run_dir: str, cfg: dict, corner: list, timeout_s: int = 3600) -> dict:
    """Một corner STA sau route. corner = [tên, .lib hoặc None, derate]."""
    name, lib, derate = corner
    P = paths(run_dir, cfg)
    extra = [f"RUN_SCRIPT={os.path.join(P['asic'], 'signoff.tcl')}", f"RUN_LOG_NAME_STEM=sta_{name}"]
    addl = []
    if lib:
        # LIB_FILES trên dòng lệnh make ghi đè cả phần `+= $(ADDITIONAL_LIBS)` của platform: phải ghép lại .lib của macro
        # (macro SRAM efabless chỉ có .lib TT, nên ở corner ss/ff macro vẫn dùng timing TT; ghi vào kết quả).
        rc0, out0, _ = sh(f"make -s -C {ORFS_FLOW} DESIGN_CONFIG={P['config']} WORK_HOME={P['work']} "
                          "print-ADDITIONAL_LIBS", ORFS_FLOW, timeout=300)
        mm = re.search(r"^ADDITIONAL_LIBS\s*[:=]\s*(.*)$", out0, re.M)
        if cfg["asic"].get("sram_macro") and not (mm and mm.group(1).split()):
            return {"corner": name, "lib": lib, "derate": derate, "rc": 1, "seconds": 0, "ok": False,
                    "log_tail": f"không đọc được ADDITIONAL_LIBS (make print-ADDITIONAL_LIBS):\n{out0[-1500:]}"}
        addl = mm.group(1).split() if mm else []
        extra.append("LIB_FILES=" + " ".join([lib, *addl]))
    rc, sec, tail = _make(P, "run", timeout_s, f"sta_{name}", extra,
                          env={"SIGNOFF_CORNER": name, "SIGNOFF_DERATE": str(derate)})
    text = read(os.path.join(P["asic"], "make", f"sta_{name}.log"))
    m = re.search(r"^SIGNOFF corner=\S+ parasitics=(\S+) derate=\S+ libs=\d+ (?:clocks=(?P<clk>\d+) )?"
                  r"setup_ws=(\S+) setup_tns=(\S+) hold_ws=(\S+) hold_tns=(\S+)", text, re.M)
    f = lambda x: None if x in (None, "NA") else float(x)
    c = {"corner": name, "lib": lib or "LIB_FILES của flow", "derate": derate, "rc": rc, "seconds": sec}
    if addl:
        c["extra_libs"] = [os.path.basename(x) for x in addl]
    if m:
        c.update({"parasitics": m.group(1), "setup_ws_ns": f(m.group(3)), "setup_tns_ns": f(m.group(4)),
                  "hold_ws_ns": f(m.group(5)), "hold_tns_ns": f(m.group(6))})
        if m.group("clk") is not None:
            c["clocks"] = int(m.group("clk"))
    if c.get("setup_ws_ns") is None:                  # dự phòng: dòng in của report_worst_slack
        ws = re.findall(r"^worst slack (?:max )?(-?[\d.]+)", text, re.M)
        wh = re.findall(r"^worst slack min (-?[\d.]+)", text, re.M)
        c["setup_ws_ns"] = float(ws[0]) if ws else None
        c["hold_ws_ns"] = c.get("hold_ws_ns") or (float(wh[0]) if wh else None)
    # Corner trong asic.sta_setup_report_only (mặc định ss_*): setup chỉ báo cáo, hold vẫn chặn gate.
    c["setup_report_only"] = setup_report_only(cfg, name)
    c["setup_met"] = c.get("setup_ws_ns") is not None and c["setup_ws_ns"] >= 0
    c["ok"] = rc == 0 and c.get("setup_ws_ns") is not None and (c["setup_met"] or c["setup_report_only"]) and \
        c.get("hold_ws_ns") is not None and c["hold_ws_ns"] >= 0 and c.get("clocks", 1) > 0
    c["log_tail"] = "" if c["ok"] else tail[-1500:]
    profile_info(step=f"asic_sta_{name}", ok=c["ok"], seconds=sec)
    return c


@ChiaFunction(resources={"sim": 1})
@timed
def asic_gls(run_dir: str, cfg: dict, plusargs: list[str], timeout_s: int = 1800) -> dict:
    """Mô phỏng gate-level của netlist ASIC sau route bằng Verilator của khối sim. Gate: RESULT: PASS."""
    dut, s = cfg["dut"], cfg["sim"]
    b = os.path.join(run_dir, "asic", "gls", "build")
    own = os.path.join(run_dir, "asic", "gls", f"tb_gls_{dut}.v")
    # Testbench GLS riêng của project nếu có (demo ALU), không thì chính testbench của Sim với define GLS.
    tb = own if os.path.isfile(own) else os.path.join(run_dir, s["tb"])
    top = f"tb_{dut}" if os.path.isfile(own) else s["tb_top"]
    inc = "" if os.path.isfile(own) else "--timescale 1ns/1ps -DGLS " + " ".join(
        f"-I{os.path.join(run_dir, d)}" for d in cfg.get("include_dirs", []))
    mdl = " macro_model.v" if cfg["asic"].get("sram_macro") else ""
    # $readmemh của testbench (ví dụ ảnh SPI flash của SoC LiteX, rtl/<dut>_flash.init) đọc theo thư mục chạy.
    for f in glob.glob(os.path.join(run_dir, "rtl", "*.init")):
        shutil.copy2(f, b)
    # Verilator chỉ có 2 trạng thái: flop và latch không có giá trị đầu (model cell, macro) mặc định thành 0, che lỗi
    # thiếu reset. Build với --x-initial/--x-assign unique rồi chạy: "zero" (mọi giá trị đầu 0, như trước), "ones" (mọi
    # bit 1) và mỗi seed trong asic.gls_rand_seeds (giá trị ngẫu nhiên, +verilator+rand+reset+2; Verilator 5.020 với seed
    # nhỏ cho giá trị gần toàn 1, nên dùng seed lớn). Gate: mọi lần PASS.
    tmo = int(cfg["sim"].get("gls_timeout_s", 600))
    rc, out, sec = sh(f"verilator --binary --timing --x-initial unique --x-assign unique -Wno-fatal -Wno-lint -Wno-style "
                      f"{inc} --top-module {top} -Mdir obj -o Vgls {tb} 6_final.v cells.v ../cells_extra.v{mdl} "
                      "> build.log 2>&1", b, timeout=max(timeout_s, 1200))
    if rc != 0:
        res = {"ok": False, "rc": rc, "seconds": sec, "gls_result": None,
               "log_tail": read(os.path.join(b, "build.log"))[-2000:]}
        profile_info(step="asic_gls", ok=False, seconds=sec)
        return res
    runs = [("zero", "+verilator+rand+reset+0"), ("ones", "+verilator+rand+reset+1")] + [
        (f"seed{n}", f"+verilator+rand+reset+2 +verilator+seed+{int(n)}") for n in cfg["asic"].get("gls_rand_seeds", [])]
    per, first = {}, None
    for name, init in runs:
        log = "sim.log" if name == "zero" else f"sim_{name}.log"
        r, o, t = sh(f"timeout {tmo} ./obj/Vgls {init} {' '.join(plusargs)} | tee {log}; "
                     "rc=${PIPESTATUS[0]}; [ $rc = 124 ] && echo 'GLS_TIMEOUT: mô phỏng netlist quá giờ (testbench treo?)'; "
                     "exit $rc", b, timeout=tmo + 300)
        passed, result, fields = judge_log(o, cfg)
        per[name] = {"ok": r == 0 and passed, "rc": r, "seconds": t, "gls_result": result}
        sec += t
        if first is None or (first[0]["ok"] and not per[name]["ok"]):
            first = (per[name], fields, o)                 # kết quả hiển thị: lần zero, hoặc lần hỏng đầu tiên
    bad = [k for k, v in per.items() if not v["ok"]]
    shown, fields, o = first
    res = {"ok": not bad, "rc": shown["rc"], "seconds": round(sec, 2),
           "gls_result": shown["gls_result"] if not bad else f"{bad[0]}: {shown['gls_result'] or 'no result'}",
           "gls_checked": fields.get("checked"), "gls_init_runs": per, "gls_failed_inits": bad,
           "log_tail": o[-2000:] if not bad else f"GLS hỏng ở {', '.join(bad)} (giá trị đầu của flop: zero = 0, ones = 1, "
                                           f"seedN = ngẫu nhiên):\n" + o[-2000:]}
    profile_info(step="asic_gls", ok=res["ok"], seconds=sec)
    return res


def sta_summary(corners: dict) -> dict:
    """Gộp kết quả các task asic_sta thành số liệu của bước (corner xấu nhất). Setup xấu nhất chỉ tính corner gate;
    corner chỉ báo cáo setup (ss) ghi riêng ở sta_setup_ws_report_ns."""
    worst = lambda k, cs: min((c[k] for c in cs if c.get(k) is not None), default=None)
    gate = [c for c in corners.values() if not c.get("setup_report_only")]
    rep = {k: c.get("setup_ws_ns") for k, c in corners.items() if c.get("setup_report_only")}
    return {"sta_corners": {k: {kk: vv for kk, vv in v.items() if kk != "log_tail"} for k, v in corners.items()},
            "sta_setup_ws_min_ns": worst("setup_ws_ns", gate), "sta_hold_ws_min_ns": worst("hold_ws_ns", corners.values()),
            "sta_setup_ws_report_ns": rep,
            "sta_setup_ws_report_min_ns": min((v for v in rep.values() if v is not None), default=None),
            "sta_real_corners": [k for k, v in corners.items() if v.get("lib") != "LIB_FILES của flow"],
            "sta_ok": bool(corners) and all(c.get("ok") for c in corners.values())}
