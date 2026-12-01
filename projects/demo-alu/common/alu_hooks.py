"""alu_hooks.py - hàm móc FPGA của hai demo ALU (khai báo ở alu.yaml: `fpga.hook: alu_hooks.py:fpga_synth_args`)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

EN_THR_DEFAULT = 38                     # fpga_top: tỉ lệ gửi phép = EN_THR/128 (38 ~ 30 %), EXP_SIG mặc định ứng với nó


def en_thr(en_pct: float) -> int:
    return EN_THR_DEFAULT if round(en_pct) == 30 else max(0, min(128, round(en_pct * 128 / 100)))


def fpga_synth_args(fpga_dir: Path, opts: dict) -> tuple[list[str], dict]:
    """opts["en_pct"]: tỉ lệ chu kỳ có phép gửi tới ALU trong fpga_top (LFSR). Khác 30 % thì thêm generic EN_THR và
    EXP_SIG (chữ ký mong đợi tính bằng fpga/golden_sig.py)."""
    thr = en_thr(float(opts.get("en_pct", 30)))
    if thr == EN_THR_DEFAULT:
        return [], {"en_thr": thr}
    spec = importlib.util.spec_from_file_location("golden_sig", Path(fpga_dir) / "golden_sig.py")
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    sig, _ = g.golden(1048576, 0xACE12025, thr)
    return ["-generic", f"EN_THR=8'd{thr}", "-generic", f"EXP_SIG=32'h{sig:08X}"], {"en_thr": thr}
