"""tasks_gen.py - task CHIA của bước gen (project SoC, soc.framework = "litex").

gen_soc  khối litex  chạy <run_dir>/soc/litex_gen.py bằng Python của venv LiteX ($LITEX_DIR/.venv, không phải Python
                     của Ray worker): SoCCore + BIOS (GCC RISC-V) → Verilog. Chép Verilog top, Verilog CPU và file .init
                     vào <run_dir>/rtl/ (các khối sau không cần LiteX). Gate: có Verilog top và ROM có BIOS.
"""
from __future__ import annotations

import json
import os
import re

from chia.base.ChiaFunction import ChiaFunction

from flow.common import profile_info, run_logged, timed


def litex_env() -> tuple[str, str, dict]:
    """(LITEX_DIR, python của venv, env như khi `source .venv/bin/activate`: Makefile BIOS gọi python3 trên PATH)."""
    d = os.environ.get("LITEX_DIR", "")
    venv = os.path.join(d, ".venv")
    env = {"VIRTUAL_ENV": venv, "PATH": f"{venv}/bin:{os.environ.get('PATH', '')}"}
    return d, os.path.join(venv, "bin", "python"), env


@ChiaFunction(resources={"litex": 1})
@timed
def gen_soc(run_dir: str, cfg: dict, timeout_s: int = 1800) -> dict:
    soc = cfg["soc"]
    sd = os.path.join(run_dir, "soc")
    ldir, py, env = litex_env()
    if not os.path.isfile(py):
        return {"ok": False, "log_tail": f"không có {py}: khối litex chưa có LITEX_DIR (scripts/setup-litex.sh)"}
    params = {**soc, "dut": cfg["dut"], "clk_hz": round(1e9 / float(cfg["clocks"][0]["period_ns"]))}
    with open(os.path.join(sd, "params.json"), "w") as f:
        json.dump(params, f, indent=2)
    rc, sec, tail = run_logged([py, f"{soc['framework']}_gen.py", "--params", "params.json", "--out", "build",
                                "--rtl", os.path.join(run_dir, "rtl")], sd, timeout_s, os.path.join(sd, "gen.log"), env)
    log = open(os.path.join(sd, "gen.log"), errors="replace").read()
    m = re.search(r"^GEN_JSON (\{.*\})$", log, re.M)
    info = json.loads(m.group(1)) if m else {}
    ok = rc == 0 and bool(info.get("rtl")) and info.get("rom_words", 0) > 0
    try:
        tag = open(os.path.join(ldir, "LITEX_TAG")).read().strip()
    except OSError:
        tag = None
    profile_info(step="gen_soc", ok=ok, seconds=sec)
    return {"ok": ok, "rc": rc, "seconds": sec, "framework": soc["framework"], "litex_tag": tag, **info,
            "log": os.path.join(sd, "gen.log"), "log_tail": tail if not ok else tail[-600:]}
