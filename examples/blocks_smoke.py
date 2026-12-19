"""Kiểm tra các khối của configs/cluster-blocks.template.yaml đang bật.

  sim        Verilator của image chia-litex (`verilator --version`)
  vivado     `vivado -version`            (chỉ khi bật --fpga)
  asic       `openroad -version`, `yosys -V` (chỉ khi bật --asic)

Khối nào không có trong cluster thì bỏ qua. Chạy từ thư mục chứa file này:
  chia job submit --working-dir . -- python blocks_smoke.py
Từ 19/12/2026 repo bỏ Chipyard: không còn phần build RocketConfig bằng ChiselBuildNode (bản cũ trong lịch sử git).
"""
import os
import subprocess

import ray
from chia.base.ChiaFunction import ChiaFunction, get


def _run(cmd: list[str]) -> str:
    p = subprocess.run(cmd, capture_output=True, text=True)
    return (p.stdout + p.stderr).strip().splitlines()[0] if p.returncode == 0 else f"LỖI ({p.returncode}): {p.stderr[-300:]}"


@ChiaFunction(resources={"sim": 1})
def probe_sim() -> dict:
    return {"verilator": os.popen("which verilator").read().strip(), "version": _run(["verilator", "--version"])}


@ChiaFunction(resources={"vivado": 1})
def probe_vivado() -> dict:
    return {"which": os.popen("which vivado").read().strip(), "version": _run(["vivado", "-version"])}


@ChiaFunction(resources={"asic": 1})
def probe_asic() -> dict:
    flow = "/OpenROAD-flow-scripts/flow"
    return {"openroad": _run(["openroad", "-version"]), "yosys": _run(["yosys", "-V"]),
            "flow_writable": os.access(flow, os.W_OK)}


def main() -> None:
    ray.init(address="auto", ignore_reinit_error=True)
    res = ray.cluster_resources()
    ok = True

    sim = get(probe_sim.chia_remote())
    print("[sim]", sim)
    if not sim["verilator"]:
        print("[sim] LỖI: khối sim không có verilator (image chia-litex?)")
        ok = False
    if res.get("vivado"):
        print("[vivado]", get(probe_vivado.chia_remote()))
    else:
        print("[vivado] tắt, bỏ qua")
    if res.get("asic"):
        print("[asic]", get(probe_asic.chia_remote()))
    else:
        print("[asic] tắt, bỏ qua")

    print("KẾT QUẢ:", "OK" if ok else "CÓ LỖI")


if __name__ == "__main__":
    main()
