"""measure.py - đo lại ASIC đầy đủ một vòng agent đã có, không có Claude (18/12/2026).

Dùng để đối chiếu số ASIC nhanh (sau place, bước integrate) với số sau finish của CÙNG một bản thiết kế:
  python flow/run.py projects/ascon-soc measure --from agent-20261218-143559/integrate-r1
--from: thư mục vòng (tuyệt đối, hoặc tính từ thư mục các lần chạy của project trong WORK_DIR). Cấu hình (danh sách RTL,
soc.ext, mẫu pass của harness) lấy từ results/agent.json của lần agent đó; plusargs từ baseline của lần agent đó.

Chạy trong <WORK_DIR>/<project>/measure-<thời điểm>/: chép cây nguồn của vòng (bỏ kết quả build), chạy asic_quick (synth
→ floorplan → place + kit asic/quick.tcl) rồi ASIC đầy đủ (make dùng lại kết quả tới place, rồi CTS → route → finish,
DRC ‖ LVS ‖ STA ‖ GLS). Ghi results/measure.json và results/measure.md (số sau place, sau finish, và số sau finish của
baseline để so).
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import ray
from chia.trace.profiler import start_collector

from flow import agent as A
from flow.baseline import check_cluster, finish_profile, task_logger
from flow.orchestrate import Runner, asic_merged, first_failed, run_asic
from flow.project import Project

ROWS = [("Cell area (um2)", "qa_area_um2", "area_um2"), ("Power (W)", "qa_power_w", "power_total_w"),
        ("Setup WS (ns)", "qa_setup_ws_ns", "setup_ws_ns")]


def round_cfg(prj: Project, rep: dict, name: str) -> dict:
    """cfg của vòng như agent đã đo: cfg của lần agent + RTL/include_dirs của vòng + soc.ext và mẫu pass của integrate."""
    cfg = dict(rep.get("cfg") or prj.cfg)
    rnd = next((r for r in rep.get("rounds", []) if r.get("round") == name), None)
    if rnd is None:
        raise SystemExit(f"LỖI: agent.json không có vòng {name}")
    m = rnd.get("measure") or {}
    if m.get("rtl"):
        cfg = {**cfg, "rtl": list(m["rtl"]), "include_dirs": list(m.get("include_dirs") or [])}
    integ = (cfg.get("agent") or {}).get("integrate")
    if rnd.get("step") == "integrate" and integ:
        pats = list(cfg["sim"]["pass_patterns"] or [])
        cfg = {**cfg, "soc": {**cfg["soc"], "ext": integ["ext"]},
               "sim": {**cfg["sim"], "pass_patterns": pats + [x for x in integ["pass_patterns"] if x not in pats]}}
    return cfg


def fmt(v) -> str:
    if v is None:
        return "-"
    return f"{v:.6g}" if isinstance(v, float) else str(v)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True)
    ap.add_argument("--work-dir", default=os.path.realpath(os.path.expanduser("~/chia_demo")))
    ap.add_argument("--run-id", default=time.strftime("measure-%Y%m%d-%H%M%S"))
    ap.add_argument("--from", dest="src", required=True, help="thư mục vòng agent, ví dụ agent-<thời điểm>/integrate-r1")
    args = ap.parse_args()

    prj = Project(args.project)
    root = prj.run_root(args.work_dir)
    src = Path(args.src) if os.path.isabs(args.src) else root / args.src
    src = src.resolve()
    agent_json = src.parent / "results" / "agent.json"
    if not (src / "rtl").is_dir() or not agent_json.is_file():
        raise SystemExit(f"LỖI: {src} không phải thư mục vòng của một lần agent (cần {src}/rtl và {agent_json})")
    rep = json.loads(agent_json.read_text())
    cfg = round_cfg(prj, rep, src.name)
    base_dir = Path(rep["baseline"])
    base_rep = json.loads((base_dir / "results" / "baseline.json").read_text())
    plus = prj.plusargs((base_rep.get("params") or {}).get("plusargs"))

    tag = f"[measure {prj.name}]"
    run_dir = root / args.run_id
    if run_dir.exists():
        raise SystemExit(f"LỖI: {run_dir} đã có, chọn --run-id khác")
    (run_dir / "results").mkdir(parents=True)
    cand = run_dir / src.name
    A.Scope(prj).copy_tree(src, cand)

    ray.init(address="auto", ignore_reinit_error=True)
    check_cluster(["asic", "sim"])
    start_collector(log_dir=str(run_dir / "profile"))
    report = {"project": prj.name, "phase": "measure", "run_id": args.run_id, "run_dir": str(run_dir),
              "source": str(src), "baseline": str(base_dir), "t0": time.time()}
    R = Runner(report, lambda final=False: None, task_logger(tag))
    print(f"{tag} run_dir = {run_dir}\n{tag} vòng = {src}", flush=True)

    q = A.asic_quick(R, cand, cfg, src.name)
    sub = run_asic(R, str(cand), cfg, plus, src.name) if q.get("ok") else {}
    fin = A.metrics_of("asic", asic_merged(sub)) if sub else {}
    report.update(quick={k: q.get(k) for k in A.QA_KEYS}, quick_ok=bool(q.get("ok")), asic=fin,
                  asic_ok=bool(sub) and first_failed(sub) is None, asic_failed_at=first_failed(sub) if sub else "asic_quick",
                  agent_quick=((next(r for r in rep["rounds"] if r["round"] == src.name).get("measure") or {})
                               .get("metrics") or {}).get("qa_area_um2"))
    base_fin = A.base_metrics(base_rep).get("asic") or {}
    report["baseline_asic"] = base_fin
    finish_profile(run_dir, report)
    (run_dir / "results" / "measure.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str))

    lines = [f"# {prj.name}: đo lại {src.parent.name}/{src.name}\n",
             "| | Vòng: sau place | Vòng: sau finish | Baseline: sau finish |", "|---|---|---|---|"]
    for name, kq, kf in ROWS:
        lines.append(f"| {name} | {fmt(report['quick'].get(kq))} | {fmt(fin.get(kf))} | {fmt(base_fin.get(kf))} |")
    for name, k in [("Die area (um2)", "die_area_um2"), ("Cells", "n_logic_cells"), ("Clock buffers", "n_clkbuf"),
                    ("STA setup WS min (ns)", "sta_setup_ws_min_ns"), ("LVS", "lvs"), ("GLS", "gls_result")]:
        lines.append(f"| {name} | | {fmt(fin.get(k))} | {fmt(base_fin.get(k))} |")
    if report["agent_quick"] is not None:
        lines.append(f"\nDiện tích sau place lúc agent đo vòng này: {fmt(report['agent_quick'])} um2 (kiểm place lặp lại).")
    (run_dir / "results" / "measure.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines), flush=True)
    ok = report["quick_ok"] and report["asic_ok"]
    print(f"KẾT QUẢ: {'OK' if ok else 'DỪNG ở ' + str(report['asic_failed_at'])}", flush=True)
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
