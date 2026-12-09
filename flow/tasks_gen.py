"""tasks_gen.py - task CHIA của bước gen (project SoC, soc.framework = "litex").

gen_soc  khối litex  chạy <run_dir>/soc/litex_gen.py bằng Python của venv LiteX ($LITEX_DIR/.venv, không phải Python
                     của Ray worker): SoCCore + BIOS (GCC RISC-V) → Verilog. Chép Verilog top, Verilog CPU và file .init
                     vào <run_dir>/rtl/ (các khối sau không cần LiteX). Gate: có Verilog top và ROM có BIOS (hoặc
                     firmware, hoặc boot ROM); soc.boot = spiflash: có ảnh flash rtl/<dut>_flash.init;
                     sdcard: ảnh thẻ rtl/<dut>_sdcard.init.
                     soc/knobs.json (nếu có, agent FPGA/ASIC ghi): giá trị trong agent.soc_knobs ghi đè mục soc.
                     asic.sram_macro: tách khối SRAM ra rtl/<dut>_sram.v (flow/macro.py), nhánh ASIC thay bằng macro.
"""
from __future__ import annotations

import json
import os
import re

from chia.base.ChiaFunction import ChiaFunction

from flow.common import profile_info, run_logged, timed
from flow.macro import split_sram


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
    knobs = (cfg.get("agent") or {}).get("soc_knobs") or {}
    kf = os.path.join(sd, "knobs.json")
    if knobs and os.path.isfile(kf):                     # agent (FPGA/ASIC) đổi cấu hình SoC trong giới hạn soc_knobs
        try:
            over = json.load(open(kf))
        except ValueError as ex:
            return {"ok": False, "log_tail": f"soc/knobs.json lỗi: {ex}"}
        for k, v in over.items():
            if k not in knobs or v not in knobs[k]:
                return {"ok": False, "log_tail": f"soc/knobs.json: {k}={v!r} không nằm trong agent.soc_knobs"}
            params[k] = v
    with open(os.path.join(sd, "params.json"), "w") as f:
        json.dump(params, f, indent=2)
    rc, sec, tail = run_logged([py, f"{soc['framework']}_gen.py", "--params", "params.json", "--out", "build",
                                "--rtl", os.path.join(run_dir, "rtl")], sd, timeout_s, os.path.join(sd, "gen.log"), env)
    log = open(os.path.join(sd, "gen.log"), errors="replace").read()
    m = re.search(r"^GEN_JSON (\{.*\})$", log, re.M)
    info = json.loads(m.group(1)) if m else {}
    ok = rc == 0 and bool(info.get("rtl")) and info.get("rom_words", 0) > 0
    sfx = {"spiflash": "_flash", "sdcard": "_sdcard"}.get(soc.get("boot"))
    if ok and sfx:                       # firmware trong SPI flash/thẻ SD: phải có ảnh cho testbench
        ok = info.get("flash_bytes", 0) > 0 and os.path.isfile(os.path.join(run_dir, "rtl", f"{cfg['dut']}{sfx}.init"))
    split = None
    if ok and cfg["asic"].get("sram_macro") and "asic" in cfg["steps"]:
        # Nhánh ASIC thay SRAM bằng macro: tách khối SRAM ra module riêng (Sim, FPGA dùng bản hành vi này).
        split = split_sram(os.path.join(run_dir, "rtl"), f"{cfg['dut']}.v", cfg["dut"])
        if split["ok"]:
            info["rtl"] = [*info["rtl"], split["file"]]
        else:
            ok, tail = False, f"tách SRAM cho macro lỗi: {split['error']}\n" + tail
    try:
        tag = open(os.path.join(ldir, "LITEX_TAG")).read().strip()
    except OSError:
        tag = None
    profile_info(step="gen_soc", ok=ok, seconds=sec)
    return {"ok": ok, "rc": rc, "seconds": sec, "framework": soc["framework"], "litex_tag": tag, **info,
            "knobs": {k: params[k] for k in knobs}, "sram_split": split,
            "log": os.path.join(sd, "gen.log"), "log_tail": tail if not ok else tail[-600:]}
