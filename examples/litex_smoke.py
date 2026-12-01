"""Kiểm tra khối litex (image chia-litex + LiteX trên host ở $LITEX_DIR, mặc định ~/tools/litex) qua job CHIA.

LiteX chạy bằng Python của venv `$LITEX_DIR/.venv` (scripts/setup-litex.sh dựng), không phải Python của Ray worker.

  1. probe      (khối litex): phiên bản Python của venv, LiteX (tag + SHA trong $LITEX_DIR/litex_frozen.py), GCC
                RISC-V, Verilator, meson.
  2. sim        (khối litex): `litex_sim --cpu-type=vexriscv` (SoC mặc định: VexRiscv, ROM 128 KiB, SRAM 8 KiB, UART
                ra console). litex_sim build BIOS, build Verilator rồi chạy; BIOS không tự thoát nên task đọc log tới
                dấu nhắc `litex>` thì dừng mô phỏng. Đạt khi có `BIOS CRC passed` và dấu nhắc.
  3. --fpga     (khối litex rồi khối vivado): xuất project Vivado Arty A7-100T bằng litex-boards
                (`--build --no-compile-gateware`: BIOS biên dịch và nạp vào ROM init, chưa chạy Vivado; `--no-compile`
                thì bỏ cả BIOS, ROM rỗng), rồi khối vivado chạy script build do LiteX sinh (`build_digilent_arty.sh`).
                Đạt khi ROM có BIOS, có .bit và đọc được WNS/WHS. Cần bật cluster với `--litex --fpga`
                (khối vivado mount $LITEX_DIR chỉ đọc để thấy Verilog CPU mà tcl trỏ tới).

Mọi file ghi vào <WORK_DIR>/litex-smoke/<thời điểm>/ (WORK_DIR mount cùng đường dẫn vào mọi khối).
Chạy từ thư mục chứa file này:
  chia job submit --working-dir . -- python litex_smoke.py [--fpga] [--cpu vexriscv] [--work-dir ~/chia_demo]
Xong khi in `KẾT QUẢ: OK`. Kiểm trong sandbox (ngoài CHIA, 01/12/2026): lệnh sim boot tới `litex>`, lệnh xuất Arty ra
tcl + build_digilent_arty.sh, ROM có BIOS (Vivado giả), LiteX trong LITEX_DIR dựng bằng
setup-litex.sh. Chưa chạy qua CHIA.
"""
from __future__ import annotations

import argparse
import glob
import os
import re
import signal
import subprocess
import sys
import time

import ray
from chia.base.ChiaFunction import ChiaFunction, get


def _litex() -> tuple[str, str, dict]:
    """(LITEX_DIR, python của venv, env cho tiến trình con như khi `source .venv/bin/activate`)."""
    d = os.environ.get("LITEX_DIR", "")
    venv = os.path.join(d, ".venv")
    env = {**os.environ, "VIRTUAL_ENV": venv, "PATH": f"{venv}/bin:{os.environ.get('PATH', '')}"}
    env.pop("PYTHONHOME", None)
    return d, os.path.join(venv, "bin", "python"), env


def _first_line(cmd: list[str], env: dict | None = None) -> str:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=60, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"LỖI: {e}"
    out = (p.stdout + p.stderr).strip().splitlines()
    return out[0] if p.returncode == 0 and out else f"LỖI ({p.returncode}): {' '.join(out[-3:])}"


@ChiaFunction(resources={"litex": 1})
def probe() -> dict:
    ldir, py, env = _litex()
    d = {"litex_dir": ldir, "python": _first_line([py, "--version"], env),
         "gcc": _first_line(["riscv64-unknown-elf-gcc", "--version"], env),
         "verilator": _first_line(["verilator", "--version"], env), "meson": _first_line(["meson", "--version"], env)}
    try:
        d["litex_tag"] = open(os.path.join(ldir, "LITEX_TAG")).read().strip()
        frozen = open(os.path.join(ldir, "litex_frozen.py")).read()
        for name in ("migen", "litex", "litex-boards", "pythondata-cpu-vexriscv"):
            m = re.search(rf'"{re.escape(name)}"\s*:\s*GitRepo\([^)]*sha1="?(?:0x)?([0-9a-f]{{7}})', frozen)
            d[f"sha_{name}"] = m.group(1) if m else "?"
    except OSError as e:
        d["litex_tag"] = f"LỖI: {e}"
    r = _first_line([py, "-c", "import litex, litex_boards; print('ok')"], env)
    d["import_litex"] = True if r == "ok" else r
    return d


@ChiaFunction(resources={"litex": 1})
def sim(out_dir: str, cpu: str, timeout_s: int = 1800) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    log_path = os.path.join(out_dir, "litex_sim.log")
    _, py, env = _litex()
    cmd = [py, "-m", "litex.tools.litex_sim", f"--cpu-type={cpu}", "--non-interactive",
           "--output-dir", os.path.join(out_dir, "build")]
    t0, text, prompt = time.time(), "", False
    with open(log_path, "w") as log:
        p = subprocess.Popen(cmd, cwd=out_dir, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, start_new_session=True, env=env)
        os.set_blocking(p.stdout.fileno(), False)
        while time.time() - t0 < timeout_s:
            chunk = p.stdout.read()
            if chunk:
                s = chunk.decode(errors="replace")
                log.write(s)
                log.flush()
                text = (text + s)[-20000:]
                if "litex>" in re.sub(r"\x1b\[[0-9;]*m", "", text):
                    prompt = True
                    break
            elif p.poll() is not None:
                break
            else:
                time.sleep(0.5)
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGTERM)
            try:
                p.wait(timeout=20)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
    full = re.sub(r"\x1b\[[0-9;]*m", "", open(log_path, errors="replace").read())
    crc = "BIOS CRC passed" in full
    soc = {k: (re.search(rf"^{k}:\s*(.+)$", full, re.M) or [None, None])[1] for k in ("CPU", "ROM", "SRAM")}
    return {"ok": crc and prompt, "bios_crc": crc, "prompt": prompt, "seconds": round(time.time() - t0, 1),
            "timeout": not prompt and time.time() - t0 >= timeout_s, "soc": soc, "log": log_path,
            "tail": full.strip().splitlines()[-6:]}


@ChiaFunction(resources={"litex": 1})
def export_arty(out_dir: str, cpu: str) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    _, py, env = _litex()
    cmd = [py, "-m", "litex_boards.targets.digilent_arty", "--variant=a7-100", f"--cpu-type={cpu}",
           "--build", "--no-compile-gateware", "--output-dir", out_dir]
    with open(os.path.join(out_dir, "export.log"), "w") as log:
        rc = subprocess.run(cmd, cwd=out_dir, stdout=log, stderr=subprocess.STDOUT, timeout=1800, env=env).returncode
    gw = os.path.join(out_dir, "gateware")
    script = os.path.join(gw, "build_digilent_arty.sh")
    rom = os.path.join(gw, "digilent_arty_rom.init")
    rom_words = sum(1 for _ in open(rom)) if os.path.isfile(rom) else 0
    bios = os.path.isfile(os.path.join(out_dir, "software", "bios", "bios.bin"))
    return {"ok": rc == 0 and os.path.isfile(script) and bios and rom_words > 0, "rc": rc, "gateware": gw,
            "script": script, "bios": bios, "rom_words": rom_words}


def _timing(path: str) -> dict:
    """WNS/WHS từ bảng 'Design Timing Summary' (dòng số dưới tiêu đề WNS(ns))."""
    try:
        lines = open(path).read().splitlines()
    except OSError as e:
        return {"error": str(e)}
    for i, ln in enumerate(lines):
        if ln.strip().startswith("WNS(ns)"):
            vals = lines[i + 2].split()
            try:
                return {"wns_ns": float(vals[0]), "whs_ns": float(vals[4])}
            except (IndexError, ValueError):
                break
    return {"error": "không đọc được WNS/WHS"}


@ChiaFunction(resources={"vivado": 1})
def build_bitstream(gateware: str, timeout_s: int = 3600) -> dict:
    t0 = time.time()
    with open(os.path.join(gateware, "vivado_run.log"), "w") as log:
        try:
            rc = subprocess.run(["bash", "build_digilent_arty.sh"], cwd=gateware, stdout=log,
                                stderr=subprocess.STDOUT, timeout=timeout_s).returncode
        except subprocess.TimeoutExpired:
            rc = "timeout"
    bit = os.path.join(gateware, "digilent_arty.bit")
    r = {"rc": rc, "minutes": round((time.time() - t0) / 60, 1), "bit": bit,
         "bit_bytes": os.path.getsize(bit) if os.path.isfile(bit) else 0,
         "vivado": _first_line(["vivado", "-version"]),
         **_timing(os.path.join(gateware, "digilent_arty_timing.rpt"))}
    r["ok"] = rc == 0 and r["bit_bytes"] > 0 and "wns_ns" in r
    return r


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cpu", default="vexriscv", help="CPU của LiteX (mặc định vexriscv)")
    ap.add_argument("--fpga", action="store_true", help="thêm bước xuất project Arty và build bitstream ở khối vivado")
    ap.add_argument("--work-dir", default=os.environ.get("WORK_DIR", "~/chia_demo"))
    ap.add_argument("--sim-timeout", type=int, default=1800)
    args = ap.parse_args()

    ray.init(address="auto", ignore_reinit_error=True)
    res = ray.cluster_resources()
    if res.get("litex", 0) < 1:
        sys.exit("LỖI: cluster không có khối litex: bật bằng `python scripts/chia-up-blocks.py --litex [--fpga]`")
    if args.fpga and res.get("vivado", 0) < 1:
        sys.exit("LỖI: --fpga cần khối vivado: bật bằng `python scripts/chia-up-blocks.py --litex --fpga`")
    root = os.path.join(os.path.realpath(os.path.expanduser(args.work_dir)), "litex-smoke",
                        time.strftime("%Y%m%d-%H%M%S"))
    print("[litex] thư mục:", root, flush=True)
    ok = True

    pr = get(probe.chia_remote())
    print("[litex] probe:", pr, flush=True)
    ok &= pr.get("import_litex") is True and not str(pr.get("gcc", "")).startswith("LỖI") \
        and not str(pr.get("verilator", "")).startswith("LỖI")

    s = get(sim.chia_remote(os.path.join(root, "sim"), args.cpu, args.sim_timeout))
    print(f"[litex] sim: ok={s['ok']} bios_crc={s['bios_crc']} prompt={s['prompt']} {s['seconds']} s, SoC {s['soc']}",
          flush=True)
    print("[litex] sim log:", s["log"])
    for ln in s["tail"]:
        print("   |", ln)
    ok &= s["ok"]

    if args.fpga:
        e = get(export_arty.chia_remote(os.path.join(root, "arty"), args.cpu))
        print("[litex] xuất project Arty:", e, flush=True)
        ok &= e["ok"]
        if e["ok"]:
            b = get(build_bitstream.chia_remote(e["gateware"]))
            print("[vivado] bitstream:", b, flush=True)
            ok &= b["ok"]

    print("KẾT QUẢ:", "OK" if ok else "CÓ LỖI")


if __name__ == "__main__":
    main()
