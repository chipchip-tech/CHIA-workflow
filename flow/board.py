"""board.py - dựng SoC LiteX lên board thật (vỏ board + bitstream + ảnh nạp SPI flash), do CHIA điều phối.

Chạy từ GỐC repo, cluster có khối litex và vivado:
  chia job submit --working-dir . -- python -m flow.board --project projects/litex-soc-mini [--board arty_a7_100t]
Lệnh tiện hơn: python flow/run.py <project> board

Các bước:
  Gen    gen_soc (khối litex): sinh lại SoC + firmware từ project.yaml (cùng bước gen của baseline: cùng RTL, cùng ảnh)
  Board  board (khối vivado): vỏ board của kit flow/kit/soc/board/<board>/ (fpga_top.v, board.xdc, build.tcl), bitstream,
         .mcs (bitstream ở 0x0, firmware ở soc.flash_offset), GLS: testbench SoC chạy trên netlist sau route của cả vỏ
         board (STARTUPE2, model SPI flash, UART, reset giữa chừng). Gate: timing đạt, GLS PASS.
Không thay bước FPGA của baseline/agent (vẫn out-of-context); lệnh này chỉ đóng gói bản hiện tại của project để nạp board.
Kết quả: <WORK_DIR>/<group>/<project>/<run_id>/board/ (out/fpga_top.bit, out/fpga_top.mcs, program_flash.tcl, reports/),
results/board.json. Nạp board và nghe UART: xem flow/README.md mục "Board".
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import ray

from flow.baseline import check_cluster, print_gen, task_logger
from flow.generate import rtl_files, soc_tb
from flow.orchestrate import Runner, run_gen
from flow.project import KIT, Project
from flow import tasks_fpga as F

BOARDS = {"arty_a7_100t": {"part": "xc7a100tcsg324-1", "clk_ns": 10.0, "flash_bytes": 16 << 20}}


def init_to_bin(init: Path, out: Path) -> int:
    """Ảnh flash của bước gen (mỗi dòng một byte hex) -> file nhị phân cho write_cfgmem -loaddata."""
    data = bytes(int(x, 16) for x in init.read_text().split())
    out.write_bytes(data)
    return len(data)


def check(cfg: dict, board: str) -> None:
    b = BOARDS[board]
    soc = cfg.get("soc") or {}
    err = []
    if soc.get("framework") != "litex" or soc.get("boot") != "spiflash":
        err.append("lệnh board cần SoC LiteX boot từ SPI flash (soc.framework: litex, soc.boot: spiflash)")
    if abs(float(cfg["clocks"][0]["period_ns"]) - b["clk_ns"]) > 1e-6:
        err.append(f"clock của SoC phải là {b['clk_ns']} ns (vỏ {board} nối thẳng clock của board, không MMCM)")
    if cfg["fpga"]["part"] != b["part"]:
        err.append(f"fpga.part {cfg['fpga']['part']} khác part của board {b['part']}")
    off = int(soc.get("flash_offset", 0))
    # Bitstream 100T không nén khoảng 3,8 MB; ảnh firmware phải nằm sau nó (write_cfgmem cũng báo lỗi nếu chồng nhau).
    if off < (4 << 20) or off % 65536:
        err.append(f"soc.flash_offset {off} phải >= 4 MiB (sau bitstream) và chia hết 64 KiB (sector flash)")
    if err:
        raise SystemExit("LỖI: " + "; ".join(err))


def prepare(prj: Project, run_dir: Path, board: str) -> Path:
    """<run_dir>/board/: file của kit (thay @DUT@), sources.f, tb_board.v, fw.bin."""
    cfg = prj.cfg
    kit = KIT / "soc" / "board" / board
    bd = run_dir / "board"
    bd.mkdir()
    for f in kit.iterdir():
        if f.is_file():
            (bd / f.name).write_text(f.read_text().replace("@DUT@", cfg["dut"]))
    (bd / "sources.f").write_text("# sources.f - flow/board.py: RTL của SoC (bản Sim/FPGA) + vỏ board.\n"
                                  + "\n".join(f"../{r}" for r in rtl_files(cfg)) + "\nfpga_top.v\n")
    (bd / "tb_board.v").write_text(soc_tb(cfg, board=True))
    n = init_to_bin(run_dir / "rtl" / f"{cfg['dut']}_flash.init", bd / "fw.bin")
    print(f"[board {prj.name}] ảnh firmware {n} byte -> board/fw.bin (đặt ở 0x{int(cfg['soc']['flash_offset']):x})",
          flush=True)
    return bd


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True)
    ap.add_argument("--work-dir", default=os.path.realpath(os.path.expanduser("~/chia_demo")))
    ap.add_argument("--run-id", default=time.strftime("board-%Y%m%d-%H%M%S"))
    ap.add_argument("--board", default="arty_a7_100t", choices=sorted(BOARDS))
    args = ap.parse_args()

    prj = Project(args.project)
    cfg = prj.cfg
    check(cfg, args.board)
    tag = f"[board {prj.name}]"
    run_dir = prj.run_root(args.work_dir) / args.run_id
    if run_dir.exists():
        raise SystemExit(f"LỖI: {run_dir} đã có, chọn --run-id khác")
    prj.copy_sources(run_dir)
    (run_dir / "results").mkdir()

    ray.init(address="auto", ignore_reinit_error=True)
    check_cluster(["gen", "fpga"])
    report = {"project": prj.name, "phase": "board", "board": args.board, "run_id": args.run_id,
              "run_dir": str(run_dir), "steps": {}, "stopped_at": None, "t0": time.time()}
    out = run_dir / "results" / "board.json"
    save = lambda: out.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str))
    R = Runner(report, save, task_logger(tag))
    print(f"{tag} run_dir = {run_dir}", flush=True)
    d = str(run_dir)

    g = run_gen(R, d, cfg)["gen_soc"]
    report["steps"]["gen_soc"] = g
    print_gen(tag, g)
    if not g.get("ok"):
        report["stopped_at"] = "gen_soc"
    else:
        prj.after_gen(run_dir, g)
        prepare(prj, run_dir, args.board)
        b = R.run("board", F.board_build.chia_remote(d, cfg, int(cfg["soc"]["flash_offset"])))
        report["steps"]["board"] = b
        print(f"{tag} {b.get('vivado')}: LUT={b.get('lut')} FF={b.get('ff')} WNS={b.get('wns_ns')} WHS={b.get('whs_ns')} "
              f"ns (timing {'đạt' if b.get('timing_met') else 'KHÔNG đạt'}); SPI slack ra {b.get('spi_out_slack_ns')} / "
              f"vào {b.get('spi_in_slack_ns')} ns; methodology critical={b.get('methodology_critical')}", flush=True)
        print(f"{tag} bitstream {b.get('bitstream')} ({b.get('bit_bytes')} byte); mcs {b.get('mcs')}", flush=True)
        print(f"{tag} GLS vỏ board: {b.get('gls_result')}", flush=True)
        if not b.get("ok"):
            report["stopped_at"] = "board"
        else:
            print(f"{tag} nạp: cd {run_dir / 'board'} && vivado -mode batch -nojournal -source program_flash.tcl "
                  "-tclargs out/fpga_top.mcs", flush=True)
    save()
    print(f"{tag} số liệu: {out}", flush=True)
    print(f"KẾT QUẢ: {'OK' if report['stopped_at'] is None else 'DỪNG ở ' + report['stopped_at']}", flush=True)
    raise SystemExit(0 if report["stopped_at"] is None else 1)


if __name__ == "__main__":
    main()
