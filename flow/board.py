"""board.py - dựng project lên board thật (vỏ board + bitstream + ảnh nạp SPI flash), do CHIA điều phối.

Chạy từ GỐC repo, cluster có khối vivado (SoC LiteX: thêm khối litex):
  chia job submit --working-dir . -- python -m flow.board --project projects/litex-soc-mini [--board arty_a7_100t]
Lệnh tiện hơn: python flow/run.py <project> board

Hai loại project:
  SoC LiteX (soc.framework: litex, boot spiflash hoặc sdcard):
    Gen    gen_soc (khối litex): sinh lại SoC + firmware từ project.yaml (cùng bước gen của baseline: cùng RTL, cùng ảnh)
    Board  board (khối vivado): vỏ board của kit flow/kit/soc/board/<board>/ (fpga_top.v, board.xdc, build.tcl),
           bitstream, .mcs (bitstream ở 0x0, firmware ở soc.flash_offset), GLS: testbench SoC chạy trên netlist sau route
           của cả vỏ board (STARTUPE2, model SPI flash, UART, reset giữa chừng).
           boot sdcard: vỏ fpga_top_sdcard.v + board_sdcard.xdc (thẻ microSD qua Pmod MicroSD ở cổng JD), .mcs chỉ có
           bitstream, firmware ra board/sdcard.bin để ghi lên thẻ (scripts/sdcard_write.sh); GLS kèm model thẻ SD.
  Project RTL có fpga.board_dir (ví dụ demo-alu): vỏ board của project <board_dir>/<board>/ (fpga_top.v với @DUT@,
    board.xdc, tb_board.v) + build.tcl, program_*.tcl của kit; RTL theo biến thể FPGA --variant (mặc định biến thể
    đầu). Board: bitstream, .mcs (chỉ bitstream), GLS: tb_board.v trên netlist sau route.
Gate: timing đạt, GLS PASS. Không thay bước FPGA của baseline/agent; lệnh này chỉ đóng gói bản hiện tại của project để
nạp board. Kết quả: <WORK_DIR>/<group>/<project>/<run_id>/board/ (out/fpga_top.bit, out/fpga_top.mcs,
program_jtag.tcl, program_flash.tcl, reports/), results/board.json. Nạp board: xem flow/README.md mục "Board".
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


def check(cfg: dict, board: str, prj_dir: Path) -> None:
    b = BOARDS[board]
    soc = cfg.get("soc") or {}
    err = []
    if not soc.get("framework"):                    # project RTL: vỏ board của project
        bd = prj_dir / str(cfg["fpga"]["board_dir"] or "") / board
        if not cfg["fpga"]["board_dir"]:
            err.append("project RTL cần fpga.board_dir (thư mục vỏ board: <board>/fpga_top.v, board.xdc, tb_board.v)")
        else:
            err += [f"thiếu {bd / f}" for f in ("fpga_top.v", "board.xdc", "tb_board.v") if not (bd / f).is_file()]
        if cfg["fpga"]["part"] != b["part"]:
            err.append(f"fpga.part {cfg['fpga']['part']} khác part của board {b['part']}")
        if err:
            raise SystemExit("LỖI: " + "; ".join(err))
        return
    if soc.get("framework") != "litex" or soc.get("boot") not in ("spiflash", "sdcard"):
        err.append("lệnh board cần SoC LiteX boot từ SPI flash hoặc thẻ SD (soc.framework: litex, "
                   "soc.boot: spiflash | sdcard)")
    from flow.project import BLOCK_PINS
    pins = [x.get("name") or x["type"] for x in soc.get("blocks") or [] if x.get("type") in BLOCK_PINS]
    if pins:
        err.append(f"lệnh board chưa hỗ trợ khối có chân của soc.blocks ({', '.join(pins)}): vỏ fpga_top của kit chưa "
                   "gán chân cho chúng")
    if abs(float(cfg["clocks"][0]["period_ns"]) - b["clk_ns"]) > 1e-6:
        err.append(f"clock của SoC phải là {b['clk_ns']} ns (vỏ {board} nối thẳng clock của board, không MMCM)")
    if cfg["fpga"]["part"] != b["part"]:
        err.append(f"fpga.part {cfg['fpga']['part']} khác part của board {b['part']}")
    off = int(soc.get("flash_offset", 0)) if soc.get("boot") == "spiflash" else 4 << 20
    # Bitstream 100T không nén khoảng 3,8 MB; ảnh firmware phải nằm sau nó (write_cfgmem cũng báo lỗi nếu chồng nhau).
    if off < (4 << 20) or off % 65536:
        err.append(f"soc.flash_offset {off} phải >= 4 MiB (sau bitstream) và chia hết 64 KiB (sector flash)")
    if err:
        raise SystemExit("LỖI: " + "; ".join(err))


def prepare(prj: Project, run_dir: Path, board: str) -> Path:
    """<run_dir>/board/: file của kit (thay @DUT@), sources.f, tb_board.v; boot spiflash: fw.bin (ảnh firmware cho
    .mcs); boot sdcard: vỏ *_sdcard (fpga_top_sdcard.v, board_sdcard.xdc chép thành fpga_top.v, board.xdc) và sdcard.bin
    (ảnh ghi lên thẻ từ sector soc.sd_sector, scripts/sdcard_write.sh)."""
    cfg = prj.cfg
    sd = cfg["soc"]["boot"] == "sdcard"
    kit = KIT / "soc" / "board" / board
    bd = run_dir / "board"
    bd.mkdir()
    for f in kit.iterdir():
        shell = f.stem in ("fpga_top", "board", "fpga_top_sdcard", "board_sdcard")   # vỏ theo kiểu boot
        if not f.is_file() or (shell and f.stem.endswith("_sdcard") != sd):
            continue
        (bd / f.name.replace("_sdcard", "")).write_text(f.read_text().replace("@DUT@", cfg["dut"]))
    (bd / "sources.f").write_text("# sources.f - flow/board.py: RTL của SoC (bản Sim/FPGA) + vỏ board.\n"
                                  + "\n".join(f"../{r}" for r in rtl_files(cfg)) + "\nfpga_top.v\n")
    (bd / "tb_board.v").write_text(soc_tb(cfg, board=True))
    if sd:
        n = init_to_bin(run_dir / "rtl" / f"{cfg['dut']}_sdcard.init", bd / "sdcard.bin")
        print(f"[board {prj.name}] ảnh firmware {n} byte -> board/sdcard.bin (ghi lên thẻ từ sector "
              f"{int(cfg['soc']['sd_sector'])})", flush=True)
    else:
        n = init_to_bin(run_dir / "rtl" / f"{cfg['dut']}_flash.init", bd / "fw.bin")
        print(f"[board {prj.name}] ảnh firmware {n} byte -> board/fw.bin (đặt ở 0x{int(cfg['soc']['flash_offset']):x})",
              flush=True)
    return bd


def prepare_rtl(prj: Project, run_dir: Path, board: str, variant: str) -> Path:
    """<run_dir>/board/ của project RTL: build.tcl, program_*.tcl của kit; vỏ của project (thay @DUT@); sources.f theo
    biến thể FPGA (replace: ../rtl/x -> ../fpga/<file>); synth_opts.tcl với tuỳ chọn synth của biến thể."""
    cfg = prj.cfg
    bd = run_dir / "board"
    bd.mkdir()
    kit = KIT / "soc" / "board" / board
    for name in ("build.tcl", "program_jtag.tcl", "program_flash.tcl"):
        (bd / name).write_text((kit / name).read_text())
    src = prj.dir / str(cfg["fpga"]["board_dir"]) / board
    for f in src.iterdir():
        if f.is_file():
            (bd / f.name).write_text(f.read_text().replace("@DUT@", cfg["dut"]))
    v = cfg["fpga"]["variants"][variant]
    rep = v.get("replace") or {}
    files = [rep.get(f"../{r}") and f"../fpga/{rep[f'../{r}']}" or f"../{r}" for r in rtl_files(cfg)]
    (bd / "sources.f").write_text(f"# sources.f - flow/board.py: RTL của project (biến thể FPGA {variant}) + vỏ board.\n"
                                  + "\n".join(files) + "\nfpga_top.v\n")
    if v.get("synth"):
        (bd / "synth_opts.tcl").write_text(f"set synth_args {{{' '.join(v['synth'])}}}\n")
    print(f"[board {prj.name}] vỏ board {src}, biến thể FPGA {variant}: {', '.join(files)}", flush=True)
    return bd


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True)
    ap.add_argument("--work-dir", default=os.path.realpath(os.path.expanduser("~/chia_demo")))
    ap.add_argument("--run-id", default=time.strftime("board-%Y%m%d-%H%M%S"))
    ap.add_argument("--board", default="arty_a7_100t", choices=sorted(BOARDS))
    ap.add_argument("--variant", help="project RTL: biến thể FPGA (fpga.variants), mặc định biến thể đầu")
    args = ap.parse_args()

    prj = Project(args.project)
    cfg = prj.cfg
    check(cfg, args.board, prj.dir)
    is_soc = bool(cfg["soc"]["framework"])
    variant = args.variant or next(iter(cfg["fpga"]["variants"]))
    if not is_soc and variant not in cfg["fpga"]["variants"]:
        raise SystemExit(f"LỖI: --variant {variant}: không có trong fpga.variants ({', '.join(cfg['fpga']['variants'])})")
    tag = f"[board {prj.name}]"
    run_dir = prj.run_root(args.work_dir) / args.run_id
    if run_dir.exists():
        raise SystemExit(f"LỖI: {run_dir} đã có, chọn --run-id khác")
    prj.copy_sources(run_dir)
    (run_dir / "results").mkdir()

    ray.init(address="auto", ignore_reinit_error=True)
    check_cluster(["gen", "fpga"] if is_soc else ["fpga"])
    report = {"project": prj.name, "phase": "board", "board": args.board, "run_id": args.run_id,
              "variant": None if is_soc else variant,
              "run_dir": str(run_dir), "steps": {}, "stopped_at": None, "t0": time.time()}
    out = run_dir / "results" / "board.json"
    save = lambda: out.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str))
    R = Runner(report, save, task_logger(tag))
    print(f"{tag} run_dir = {run_dir}", flush=True)
    d = str(run_dir)

    b = None
    if is_soc:
        g = run_gen(R, d, cfg)["gen_soc"]
        report["steps"]["gen_soc"] = g
        print_gen(tag, g)
        if not g.get("ok"):
            report["stopped_at"] = "gen_soc"
        else:
            prj.after_gen(run_dir, g)
            prepare(prj, run_dir, args.board)
            off = int(cfg["soc"]["flash_offset"]) if cfg["soc"]["boot"] == "spiflash" else None
            b = R.run("board", F.board_build.chia_remote(d, cfg, off))
    else:
        prepare_rtl(prj, run_dir, args.board, variant)
        b = R.run("board", F.board_build.chia_remote(d, cfg, None))
    if b is not None:
        report["steps"]["board"] = b
        spi = (f"; SPI slack ra {b.get('spi_out_slack_ns')} / vào {b.get('spi_in_slack_ns')} ns" if is_soc else "")
        print(f"{tag} {b.get('vivado')}: LUT={b.get('lut')} FF={b.get('ff')} WNS={b.get('wns_ns')} WHS={b.get('whs_ns')} "
              f"ns (timing {'đạt' if b.get('timing_met') else 'KHÔNG đạt'}){spi}; "
              f"methodology critical={b.get('methodology_critical')}", flush=True)
        print(f"{tag} bitstream {b.get('bitstream')} ({b.get('bit_bytes')} byte); mcs {b.get('mcs')}", flush=True)
        print(f"{tag} GLS vỏ board: {b.get('gls_result')}", flush=True)
        if not b.get("ok"):
            report["stopped_at"] = "board"
        else:
            cd = f"cd {run_dir / 'board'} && vivado -mode batch -nojournal -source"
            # Boot spiflash: firmware nằm trong flash nên phải nạp flash. Còn lại (RTL, boot thẻ SD): mặc định JTAG, mất
            # khi tắt nguồn (10/12/2026, người dùng chốt); flash chỉ khi muốn board tự chạy lúc bật nguồn.
            if not is_soc or cfg["soc"]["boot"] != "spiflash":
                print(f"{tag} nạp (JTAG, mất khi tắt nguồn): {cd} program_jtag.tcl -tclargs out/fpga_top.bit",
                      flush=True)
                print(f"{tag} tuỳ chọn, nạp lâu dài vào SPI flash: {cd} program_flash.tcl -tclargs out/fpga_top.mcs",
                      flush=True)
            else:
                print(f"{tag} nạp (SPI flash, có firmware): {cd} program_flash.tcl -tclargs out/fpga_top.mcs",
                      flush=True)
            if is_soc and cfg["soc"]["boot"] == "sdcard":
                print(f"{tag} ghi firmware lên thẻ SD (máy có đầu đọc thẻ): scripts/sdcard_write.sh "
                      f"{run_dir / 'board' / 'sdcard.bin'} /dev/sdX {int(cfg['soc']['sd_sector'])}", flush=True)
    save()
    print(f"{tag} số liệu: {out}", flush=True)
    print(f"KẾT QUẢ: {'OK' if report['stopped_at'] is None else 'DỪNG ở ' + report['stopped_at']}", flush=True)
    raise SystemExit(0 if report["stopped_at"] is None else 1)


if __name__ == "__main__":
    main()
