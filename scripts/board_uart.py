#!/usr/bin/env python3
"""board_uart.py - nghe UART của SoC trên board thật và chấm theo project.yaml (giống testbench Sim).

  python scripts/board_uart.py projects/litex-soc-mini [--port /dev/ttyUSB1] [--timeout 20]

Mở cổng nối tiếp (baud = soc.uart_baud, 8N1), in mọi ký tự nhận được, thấy "RX?" thì gửi "CHIA" (như testbench, cho
phép kiểm uart_rx_test của firmware). Dừng khi thấy soc.done hoặc hết --timeout giây. Bấm nút RESET của board sau khi
script chạy để xem từ đầu (firmware chạy một lần rồi dừng). Chấm: mọi sim.pass_patterns phải có, trừ các mẫu chỉ
testbench in ("TB: ...", "RESULT: ..."); không mẫu sim.fail_patterns nào được có.
Cần pyserial (`pip install pyserial` trong chia_env). Arty A7: FTDI tạo 2 cổng, UART là cổng thứ hai (thường ttyUSB1).
User phải trong nhóm dialout (Bazzite: `ujust add-user-to-dialout-group` hoặc `sudo usermod -aG dialout $USER`).
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from flow.project import Project  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--port", default="/dev/ttyUSB1")
    ap.add_argument("--timeout", type=float, default=20.0)
    args = ap.parse_args()
    try:
        import serial
    except ImportError:
        raise SystemExit("LỖI: thiếu pyserial: pip install pyserial")
    cfg = Project(args.project).cfg
    soc, sim = cfg["soc"], cfg["sim"]
    done = str(soc["done"])
    pats = [p for p in sim.get("pass_patterns") or [] if not re.search(r"TB:|RESULT:", p)]
    fails = sim.get("fail_patterns") or []
    ser = serial.Serial(args.port, int(soc["uart_baud"]), timeout=0.1)
    print(f"[uart] {args.port} {soc['uart_baud']} baud; bấm RESET trên board. Đợi {done!r} tối đa {args.timeout:g} s",
          flush=True)
    buf, sent, t_end = "", 0, time.time() + args.timeout
    while time.time() < t_end and done not in buf:
        data = ser.read(256)
        if not data:
            continue
        txt = data.decode("latin-1")
        sys.stdout.write(txt)
        sys.stdout.flush()
        buf += txt
        if buf.count("RX?") > sent:              # mỗi lần firmware hỏi (kể cả sau khi bấm RESET lại) trả lời một lần
            sent = buf.count("RX?")
            ser.write(b"CHIA")
    ser.close()
    clean = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", buf)
    miss = [p for p in pats if not re.search(p, clean, re.M)]
    bad = [p for p in fails if re.search(p, clean, re.M)]
    print()
    if done not in clean:
        miss.append(f"done {done!r} (hết {args.timeout:g} s)")
    ok = not miss and not bad
    print(f"[uart] {'PASS' if ok else 'FAIL'}" + ("" if ok else ": thiếu " + ", ".join(miss) +
                                                 ("; có " + ", ".join(bad) if bad else "")), flush=True)
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
