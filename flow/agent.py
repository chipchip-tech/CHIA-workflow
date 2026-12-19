"""agent.py - Pha 2 (agent AI tối ưu từng bước: Claude Code, hoặc Gemini qua Antigravity với --agent antigravity) của
một project, do CHIA điều phối.

Chạy từ GỐC repo, cluster bật đủ khối (`chia-up-blocks.py --fpga --asic`):
  chia job submit --working-dir . -- python -m flow.agent --project projects/demo-alu/NoCG [--baseline <run_dir>]
      [--steps sim,fpga,asic] [--rounds 2] [--agent claude|antigravity] [--model opus] [--effort high]
      [--agent-timeout 1200]
Lệnh tiện hơn: python flow/run.py <project> agent [tham số như trên].
--baseline mặc định là lần baseline mới nhất có KẾT QUẢ OK và chạy đủ các bước của project.

Với từng bước (Sim → FPGA → ASIC), tối đa --rounds vòng:
  1. chép cây nguồn của bản tốt nhất hiện tại (lúc đầu là bản đã chuẩn bị như baseline) sang thư mục vòng <step>-r<k>/;
  2. task CHIA trên khối claude: Claude Code đọc báo cáo của bản tốt nhất (agent/context/), sửa file ĐƯỢC PHÉP của bước
     đó ngay trong thư mục vòng (khối claude không có Verilator/Vivado/ORFS); sửa ngoài phạm vi bị hoàn lại;
  3. CHIA đo lại bước đó trên các khối như baseline (flow/orchestrate.py, cùng đồ thị task) và gate:
       sim   chỉ sửa sim/tb_<dut>.v; nhận nếu vẫn PASS, functional coverage tăng và line/toggle/branch không giảm
             (đã đủ mọi bin thì chỉ nhận khi line/toggle/branch tăng)
       fpga  chỉ sửa fpga/build.tcl, fpga/sources.f, file .v mới trong fpga/; gate: fpga_sim (lọc sớm) PASS, có .bit,
             đúng clock của baseline, sign-off (WNS >= 0, WHS >= 0, methodology không Critical), SAIF, GLS; nhận nếu
             bản tốt nhất chưa đạt sign-off, hoặc không kém ở WNS và công suất động, LUT+FF kém <= 3 %, tốt hơn ở một
       asic  chỉ sửa asic/config.mk (không đổi design, file nguồn, SDC); gate như baseline (GDS, slack, DRC router và
             KLayout, antenna, LVS, STA mọi corner, GLS); nhận nếu không kém quá 1 % ở diện tích cell, diện tích die,
             công suất và tốt hơn quá 1 % ở một
  4. agent không đổi gì (cho là không còn gì đáng sửa) thì dừng bước đó.
rtl/ không ai sửa: tối ưu riêng của FPGA không mang sang ASIC.
Project SoC (soc.framework, RTL do bước gen sinh): nguồn của vòng đầu là cây của baseline (có rtl/ do gen sinh).
       sim   chỉ sửa firmware soc/<firmware>/*.c|h; giữ nguyên các hàm agent.fw_keep và lời gọi report(...) của chúng;
             mỗi vòng chạy lại gen (firmware vào ROM, hoặc vào ảnh SPI flash/thẻ SD khi soc.boot = spiflash/sdcard)
             rồi Sim; luật
             nhận như Sim không có fcov (line/branch)
       fpga  chỉ sửa fpga/build.tcl và soc/knobs.json (giá trị trong agent.soc_knobs); asic: asic/config.mk và
             soc/knobs.json. Đổi knobs thì gen + Sim chạy lại làm gate trước khi đo bước đó
       Firmware hay knobs đã nhận làm ROM/RTL khác baseline, nên trước vòng đầu của FPGA/ASIC đo lại bản tốt nhất làm mốc
       (vòng <step>-r0, không có agent). soc.boot = spiflash/sdcard: firmware nằm trong ảnh flash/thẻ SD (ngoài chip),
       không làm
       phần cứng khác nên ASIC không đo lại. FPGA: công suất SAIF chạy ảnh tải cố định soc/power_fw (từ 05/12/2026) nên
       cũng không đo lại; baseline cũ không có ảnh này thì FPGA đo lại (75 s) vì SAIF chạy firmware test.
Bước integrate (15/12/2026, project có agent.integrate; chạy trước các bước khác): agent viết wrapper soc/<ext>
(soc.ext) và driver trong firmware để gắn một IP có sẵn (soc/integrate/ip/) vào SoC LiteX; file cố định của
soc/integrate/ (RTL của IP, vector, harness kiểm) chép vào cây vòng và không sửa được. Mỗi vòng: gen → Sim (mẫu pass của
integrate, coverage dòng của RTL IP >= ip_min_line_pct) → FPGA (công suất SAIF chạy chính firmware của vòng). Bản tốt
nhất chưa có IP thì vòng đầu qua gate được nhận; sau đó chấm như FPGA theo agent.priority. agent.perf: chỉ số của
sim.metrics (ví dụ chu kỳ) không được vượt max_ratio x mốc ở mọi vòng có Sim.
Kết quả: <WORK_DIR>/<group>/<project>/<run_id>/ (source/, <step>-r<k>/, results/agent.json, results/compare.md,
status.html, profile/). Vòng bị loại được dọn file lớn.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import ray
from chia.base.ChiaFunction import ChiaFunction
from chia.trace.profiler import start_collector

from flow import status as ST
from flow.baseline import check_cluster, finish_profile, task_logger
from flow.common import profile_info, sha256, timed
from flow import generate as GN
from flow.orchestrate import Runner, asic_merged, first_failed, run_asic, run_fpga, run_gen, run_sim
from flow.project import DEFAULTS, Project
from flow.tasks_fpga import sources
from flow import tasks_asic as TA

# Không chép sang vòng mới (kết quả build), và là thứ được dọn ở vòng bị loại.
BUILD_NAMES = {"build", "out", "reports", "orfs", "make", "xsim.dir", ".Xil", "agent", "xsim_pw", "xsim_gls",
               "__pycache__"}   # Python tự ghi .pyc khi gen nạp soc/<ext>.py hoặc agent tự kiểm cú pháp
BUILD_FILES = {"layout.png", "xsim.log", "xsim_gls.log"}
ORFS_HOST = os.path.realpath(os.path.expanduser(os.environ.get("ORFS_DIR", "~/tools/OpenROAD-flow-scripts")))
NO_CHANGE = "no change by the agent"
FPGA_FIXED = {"fpga_top.v", "tb_fpga_top.v", "tb_power.v", "tb_gls.v"}
KNOBS = "soc/knobs.json"                     # project SoC: cấu hình SoC agent FPGA/ASIC được đổi (agent.soc_knobs)


def fpga_fixed(cfg: dict) -> set[str]:
    """File .v trong fpga/ agent không được sửa: vỏ board và testbench của nó (mode board), cộng fpga.fixed."""
    return (FPGA_FIXED if cfg["fpga"].get("mode", "board") == "board" else set()) | set(cfg["fpga"]["fixed"])


# ---------------------------------------------------------------------------
# Khối claude: Claude Code chạy trong thư mục vòng
# ---------------------------------------------------------------------------

def _workdir_llm_class():
    """ClaudeCodeLLM với cwd = thư mục vòng và giới hạn thời gian thật (bản streaming gốc của CHIA 2.0.1 chờ không
    giới hạn). Như WorkdirClaudeLLM của project soc-fmax-sky130 (đã chạy thật). Import trễ: chỉ khối claude cần."""
    from chia.models.claude import ClaudeCodeLLM, ClaudeCodeQueryResult

    class WorkdirClaudeLLM(ClaudeCodeLLM):
        def __init__(self, *args, cwd: str, effort: str | None = None, max_turns: int | None = None, **kwargs):
            kwargs.setdefault("log_stream", True)
            super().__init__(*args, **kwargs)
            self.cwd = cwd
            extra = (["--effort", effort] if effort else []) + (["--max-turns", str(max_turns)] if max_turns else [])
            self.extra_cli_args = extra + list(self.extra_cli_args or [])
            self.stream_text = ""
            self.timed_out = False

        def _run_claude_streaming(self, user_message, tools=None):
            cmd = self._build_cmd(tools)
            env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
            parts: list[str] = []
            stream: list[str] = [f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {' '.join(cmd[:4])} (cwd {self.cwd})\n\n"]
            lock = threading.Lock()

            class _Tee:
                def write(self, s):
                    stream.append(s)

                def flush(self):
                    pass

            tee = _Tee()
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, env=env, cwd=self.cwd, start_new_session=True)
            proc.stdin.write(user_message)
            proc.stdin.close()
            err: list[str] = []

            def drain_out():
                for line in proc.stdout:
                    if line.strip():
                        with lock:
                            self._process_event_line(line.strip(), tee, parts)

            def drain_err():
                for line in proc.stderr:
                    with lock:
                        err.append(line)
                        stream.append(f"[stderr] {line}")

            th = [threading.Thread(target=drain_out, daemon=True), threading.Thread(target=drain_err, daemon=True)]
            for t in th:
                t.start()
            try:
                proc.wait(timeout=self.timeout_seconds)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, 9)
                except (ProcessLookupError, PermissionError):
                    proc.kill()
                proc.wait()
                for t in th:
                    t.join(10)
                self.timed_out = True
                self.stream_text = "".join(stream) + f"\n[hết {self.timeout_seconds} s: đã giết claude]\n"
                raise
            for t in th:
                t.join()
            self.stream_text = "".join(stream)
            return ClaudeCodeQueryResult(result="".join(parts), returncode=proc.returncode, stderr="".join(err),
                                         stream_result="")

    return WorkdirClaudeLLM


@ChiaFunction(resources={"claude_creds": 1}, max_retries=0)
@timed
def agent_session(cand: str, prompt: str, model: str, effort: str, max_turns: int, timeout_s: int,
                  name: str = "agent") -> dict:
    """Một phiên Claude Code trong thư mục vòng (WORK_DIR mount cùng đường dẫn vào khối claude). Không raise."""
    from chia.models.claude import AuthenticationError, BillingError, RateLimitError
    t0 = time.time()
    out = {"summary": "", "error": ""}
    if not os.path.isdir(cand):
        out.update(error=f"setup: khối claude không thấy {cand}: thiếu mount WORK_DIR (dựng lại cluster)", ok=False)
        return out
    llm = _workdir_llm_class()(model=model, cwd=cand, effort=effort or None, max_turns=max_turns or None,
                               timeout_seconds=timeout_s, retries=1, logging_name=f"flow_{name}_agent")
    try:
        res = llm.prompt(prompt, [])
        if not res.success:
            out["error"] = "hết giờ" if llm.timed_out else "claude lỗi (xem stream.log)"
        out["summary"] = (res.result or "").strip()[-4000:]
    except RateLimitError as e:
        out["error"] = f"rate_limit: {e}"
    except (AuthenticationError, BillingError) as e:
        out["error"] = f"auth: {e}"
    except Exception as e:      # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {e}"
    Path(cand, "agent", "stream.log").write_text(llm.stream_text or "")
    out["seconds"] = round(time.time() - t0, 1)
    out["ok"] = not out["error"]
    profile_info(step="agent", cand=os.path.basename(cand), seconds=out["seconds"], error=out["error"])
    return out


# Agent Gemini qua Google Antigravity (19/12/2026): CLI `agy` (lớp AntigravityLLM của CHIA 2.0.1) trên khối antigravity.
# Cùng prompt, phạm vi sửa và luật chấm như Claude; agy sửa file thẳng trong thư mục vòng (--dangerously-skip-permissions).
AGENTS = {   # --agent -> resource của cluster, khối, nhãn trên trang status, model mặc định
    "claude": {"res": "claude_creds", "block": "claude", "label": "Claude", "model": "opus"},
    "antigravity": {"res": "antigravity_creds", "block": "antigravity", "label": "Gemini (Antigravity)", "model": None},
}
AGY_ARGV_MAX = 100_000   # prompt truyền qua --print (một tham số argv, Linux giới hạn 128 KiB): dài hơn thì trỏ TASK.md


@ChiaFunction(resources={"antigravity_creds": 1}, max_retries=0)
@timed
def agent_session_agy(cand: str, prompt: str, model: str | None, timeout_s: int, name: str = "agent") -> dict:
    """Một phiên Antigravity (agy) trong thư mục vòng (WORK_DIR mount cùng đường dẫn vào khối antigravity). Không raise.
    Đăng nhập Google OAuth nằm trong ~/.gemini mount vào khối (scripts/chia-up-blocks.py --antigravity)."""
    from chia.models.antigravity import AntigravityLLM, AuthenticationError, BillingError, RateLimitError
    t0 = time.time()
    out = {"summary": "", "error": ""}
    if not os.path.isdir(cand):
        out.update(error=f"setup: khối antigravity không thấy {cand}: thiếu mount WORK_DIR (dựng lại cluster)", ok=False)
        return out
    if shutil.which("agy") is None:
        out.update(error="setup: khối antigravity không có lệnh agy (image chia-antigravity, docker/antigravity-ray."
                         "Dockerfile)", ok=False)
        return out
    msg = prompt if len(prompt.encode()) <= AGY_ARGV_MAX else (
        "Your full task is in agent/TASK.md in the current directory. Read it completely and follow it exactly.")
    llm = AntigravityLLM(model=model or None, work_dir=cand, timeout_seconds=timeout_s, retries=1,
                         dangerously_skip_permissions=True, logging_name=f"flow_{name}_agy")
    stream = ""
    try:
        res = llm.prompt(msg, [])
        stream = res.stream_result or ""
        if not res.success:
            # AntigravityLLM nuốt TimeoutExpired và trả success=False: phân biệt hết giờ bằng thời gian đã chạy.
            out["error"] = "hết giờ" if time.time() - t0 >= timeout_s else "agy lỗi (xem stream.log)"
        out["summary"] = (res.result or "").strip()[-4000:]
    except RateLimitError as e:
        out["error"] = f"rate_limit: {e}"
    except (AuthenticationError, BillingError) as e:
        out["error"] = f"auth: {e} (đăng nhập lại agy, xem flow/README.md mục Agent Gemini)"
    except Exception as e:      # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {e}"
    Path(cand, "agent", "stream.log").write_text(stream)
    out["seconds"] = round(time.time() - t0, 1)
    out["ok"] = not out["error"]
    profile_info(step="agent", cand=os.path.basename(cand), seconds=out["seconds"], error=out["error"])
    return out


# ---------------------------------------------------------------------------
# Phạm vi sửa của từng bước
# ---------------------------------------------------------------------------

class Scope:
    def __init__(self, prj: Project):
        self.prj, self.cfg, self.dut = prj, prj.cfg, prj.dut
        self.soc = bool(prj.cfg["soc"]["framework"])
        self.fw = f"soc/{prj.cfg['soc']['firmware']}" if self.soc and prj.cfg["soc"]["firmware"] else None
        self.knobs = prj.cfg["agent"]["soc_knobs"] if self.soc else {}
        self.integ = prj.cfg["agent"]["integrate"] if self.soc else None
        self.fixed = prj.integrate_files()               # {đường dẫn trong cây vòng: file nguồn cố định của project}

    def snapshot(self, root: Path) -> dict[str, bytes]:
        snap = {}
        for sub in self.cfg["src_dirs"]:
            for p in (root / sub).rglob("*"):
                rel = p.relative_to(root)
                if p.is_file() and not any(part in BUILD_NAMES for part in rel.parts) and p.name not in BUILD_FILES:
                    snap[str(rel)] = p.read_bytes()
        return snap

    def allowed(self, step: str, rel: str) -> bool:
        if self.soc:
            fw_file = bool(self.fw) and bool(re.fullmatch(re.escape(self.fw) + r"/[\w.-]+\.[ch]", rel)) \
                and rel not in self.fixed
            if step == "integrate":
                return fw_file or (bool(self.integ) and rel == f"soc/{self.integ['ext']}")
            if step == "sim":
                return fw_file
            if rel == KNOBS:
                return bool(self.knobs) and step in ("fpga", "asic")
            return rel == {"fpga": "fpga/build.tcl", "asic": "asic/config.mk"}.get(step)
        if step == "sim":
            return rel == self.cfg["sim"]["tb"]
        if step == "fpga":
            if rel in ("fpga/build.tcl", "fpga/sources.f"):
                return True
            fixed = {f"fpga/{x}" for x in fpga_fixed(self.cfg)}
            return rel.startswith("fpga/") and rel.count("/") == 1 and rel.endswith(".v") and rel not in fixed
        if step == "asic":
            return rel == "asic/config.mk"
        return False

    def violations(self, step: str, cand: Path, before: dict[str, bytes]) -> list[str]:
        """Kiểm tra nội dung của file được phép sửa (công bằng với baseline: cùng clock, part, design)."""
        bad = []
        if self.soc:
            if step in ("sim", "integrate"):
                bad += self.fw_violations(cand, before)
                if self.integ and (step == "integrate" or (cand / "soc" / self.integ["ext"]).is_file()):
                    bad += self.integ_violations(cand)
            elif (cand / KNOBS).is_file() and self.knobs:
                bad += knob_violations((cand / KNOBS).read_text(), self.knobs)
        if step == "sim" and not self.soc:
            tb = re.sub(r"//[^\n]*", "", re.sub(r"/\*.*?\*/", "", (cand / self.cfg["sim"]["tb"]).read_text(errors="replace"),
                                                flags=re.S))
            names = [n for n in ("u_fcov", self.cfg["sim"].get("fcov_module")) if n]
            if re.search(r"\b(" + "|".join(map(re.escape, names)) + r")\b|\$coverage|coverage_(?:on|off)", tb):
                bad.append("tb references or disables coverage (fcov is fixed)")
        if step == "fpga":
            tcl = (cand / "fpga/build.tcl").read_text()
            if self.cfg["fpga"]["part"] not in tcl:
                bad.append("build.tcl changes the part")
            code = re.sub(r"#.*", "", tcl)
            for need in ("clock.xdc", "synth_opts.tcl"):
                if need not in code:
                    bad.append(f"build.tcl does not read {need} (clock and variant are fixed by the baseline)")
            if re.search(r"\b(create_clock|create_generated_clock|set_false_path|set_multicycle_path|set_max_delay)\b",
                         code):
                bad.append("build.tcl adds/changes timing constraints (the clock is fixed by the .xdc)")
            try:
                srcs = sources(str(cand / "fpga"))
            except OSError:
                srcs = []
            if self.cfg["fpga"].get("mode", "board") == "board" and f"{self.cfg['fpga']['top']}.v" not in srcs:
                bad.append(f"sources.f lacks {self.cfg['fpga']['top']}.v")
            for s in srcs:
                if not (cand / "fpga" / s).is_file():
                    bad.append(f"sources.f lists a missing file {s}")
        if step == "asic":
            old = mk_vars(before.get("asic/config.mk", b"").decode())
            new = mk_vars((cand / "asic/config.mk").read_text())
            for k in self.cfg["asic"]["fixed_vars"]:
                if old.get(k) != new.get(k):
                    bad.append(f"config.mk changes {k}")
        return bad

    def fw_violations(self, cand: Path, before: dict[str, bytes]) -> list[str]:
        """Firmware: hàm agent.fw_keep giữ nguyên văn (bỏ qua comment, khoảng trắng); lời gọi report(...) của chúng trong
        main() giữ nguyên và đứng trước chuỗi soc.done; tên của chúng không được in từ chỗ khác (không giả dòng bắt buộc)."""
        if not self.fw:
            return []
        bad, keep, done = [], self.cfg["agent"]["fw_keep"], str(self.cfg["soc"]["done"])
        old = c_strip(before.get(f"{self.fw}/main.c", b"").decode(errors="replace"))
        files = sorted((cand / self.fw).glob("*.[ch]"))
        new_all = norm_ws(" ".join(c_strip(p.read_text(errors="replace")) for p in files))
        new_main = c_function(c_strip((cand / self.fw / "main.c").read_text(errors="replace")), "main") \
            if (cand / self.fw / "main.c").is_file() else None
        if new_main is None:
            return [f"{self.fw}/main.c has no main()"]
        new_main = norm_ws(new_main)
        old_main = c_function(old, "main") or ""
        for name in keep:
            body = c_function(old, name)
            if body is None:
                bad.append(f"fw_keep: {name}() is not in the current main.c")
                continue
            if norm_ws(body) not in new_all:
                bad.append(f"firmware changes or removes the required check {name}()")
        pos = []
        for ln in old_main.splitlines():
            if "report(" in ln and any(re.search(rf"\b{n}\s*\(", ln) for n in keep):
                call = norm_ws(ln)
                i = new_main.find(call)
                if i < 0:
                    bad.append(f"main() no longer runs `{call}`")
                    continue
                pos.append(i)
                tag = re.search(r'report\(\s*"([^"]*)"', ln)
                if tag and new_all.count(f'"{tag.group(1)}"') != old.count(f'"{tag.group(1)}"'):
                    bad.append(f'the name "{tag.group(1)}" of a required check is used elsewhere')
                if tag and f"{tag.group(1)} test" in new_all:
                    bad.append(f'firmware prints "{tag.group(1)} test" itself')
        j = new_main.find(done)
        if j < 0:
            bad.append(f'main() no longer prints "{done}"')
        elif pos and max(pos) > j:
            bad.append(f'a required check runs after "{done}"')
        return bad

    def put_fixed(self, cand: Path) -> None:
        """Bước integrate: chép file cố định của soc/integrate/ (RTL IP, vector, harness) vào cây vòng."""
        for rel, src in self.fixed.items():
            (cand / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, cand / rel)

    def integ_violations(self, cand: Path) -> list[str]:
        """Bước integrate (và Sim khi đã có IP): wrapper có extend(soc); file cố định không đổi; main() gọi harness trước
        soc.done; firmware của agent không tự in chuỗi của harness (không giả dòng kiểm)."""
        it, bad = self.integ, []
        ext = cand / "soc" / it["ext"]
        if not ext.is_file() or not re.search(r"^def\s+extend\s*\(", ext.read_text(errors="replace"), re.M):
            bad.append(f"soc/{it['ext']} must define extend(soc)")
        for rel, src in self.fixed.items():
            if not (cand / rel).is_file() or (cand / rel).read_bytes() != src.read_bytes():
                bad.append(f"fixed file {rel} changed or missing")
        main_c = cand / self.fw / "main.c"
        body = c_function(c_strip(main_c.read_text(errors="replace")), "main") if main_c.is_file() else None
        done = str(self.cfg["soc"]["done"])
        if body is None:
            bad.append(f"{self.fw}/main.c has no main()")
        else:
            body = norm_ws(body)
            i, j = re.search(rf"\b{re.escape(it['call'])}\s*\(", body), body.find(done)
            if not i:
                bad.append(f"main() does not call {it['call']}() (the fixed IP check)")
            elif j >= 0 and i.start() > j:
                bad.append(f'{it["call"]}() runs after "{done}"')
        # Đầu dòng của harness (mẫu pass của integrate, regex của agent.perf) tới dấu ':' đầu tiên, ví dụ "ascon test:".
        pats = list(it["pass_patterns"])
        pf = self.cfg["agent"].get("perf")
        pats += [m["regex"] for m in self.cfg["sim"]["metrics"] if pf and m.get("key") == pf["metric"]]
        heads = set()
        for pat in pats:
            lead = re.match(r"\^?((?:[^\\()\[\]{}.*+?|$^]|\\[^dswDSW0-9])*)", pat).group(1).replace("\\", "")
            lead = lead.split(":")[0] + ":" if ":" in lead else lead
            if len(lead.strip()) >= 4:
                heads.add(lead.strip())
        for p in sorted((cand / self.fw).glob("*.[ch]")):
            rel = str(p.relative_to(cand))
            if rel in self.fixed:
                continue
            for x in re.findall(r'"((?:[^"\\]|\\.)*)"', c_strip(p.read_text(errors="replace"))):
                if any(h in x for h in heads):
                    bad.append(f"{rel} prints a line of the fixed IP check ({x!r})")
        return bad

    def enforce(self, step: str, cand: Path, before: dict[str, bytes]) -> tuple[list[str], list[str]]:
        """Hoàn lại mọi thay đổi ngoài phạm vi. Trả (file đổi được giữ, file bị hoàn lại)."""
        after = self.snapshot(cand)
        kept, dropped = [], []
        for rel in sorted(set(before) | set(after)):
            if before.get(rel) == after.get(rel):
                continue
            if self.allowed(step, rel):
                kept.append(rel)
                continue
            dropped.append(rel)
            p = cand / rel
            if rel in before:
                p.parent.mkdir(parents=True, exist_ok=True)   # agent có thể đã xoá cả thư mục chứa
                p.write_bytes(before[rel])
            else:
                p.unlink(missing_ok=True)
        return kept, dropped

    def copy_tree(self, src: Path, dst: Path) -> None:
        ign = shutil.ignore_patterns(*BUILD_NAMES, *BUILD_FILES)
        for sub in self.cfg["src_dirs"]:
            if (src / sub).is_dir():
                shutil.copytree(src / sub, dst / sub, ignore=ign)


def c_strip(text: str) -> str:
    """Bỏ comment C (không xử lý dấu // nằm trong chuỗi: firmware không có)."""
    return re.sub(r"//[^\n]*", "", re.sub(r"/\*.*?\*/", "", text, flags=re.S))


def norm_ws(text: str) -> str:
    return " ".join(text.split())


def c_function(text: str, name: str) -> str | None:
    """Định nghĩa hàm C `name` (từ đầu dòng khai báo tới dấu } đóng), hoặc None."""
    m = re.search(rf"^[^\n;{{}}]*\b{re.escape(name)}\s*\([^;{{}}]*\)\s*\{{", text, re.M)
    if not m:
        return None
    depth, i = 0, m.end() - 1
    while i < len(text):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return text[m.start():i + 1]
        i += 1
    return None


def fail_excerpt(tail: str, n: int = 1500) -> str:
    """Đoạn log lỗi cho history.json của vòng sau: các dòng báo lỗi (linker, compiler, make) đứng trước, rồi phần
    cuối log. Chỉ lấy phần cuối thì dễ chỉ còn traceback Python, mất dòng lỗi thật (ví dụ `region sram overflowed`)."""
    errs = [ln for ln in tail.splitlines()
            if re.search(r"error|overflow|undefined reference|will not fit|FAIL", ln, re.I)
            and not ln.lstrip().startswith(("File ", "raise ", "subprocess."))][:15]
    head = ("error lines:\n" + "\n".join(errs) + "\n...\n") if errs else ""
    return head + tail[-max(n - len(head), 500):]


def knob_violations(text: str, knobs: dict) -> list[str]:
    try:
        d = json.loads(text)
    except ValueError as ex:
        return [f"{KNOBS} is not valid JSON ({ex})"]
    if not isinstance(d, dict):
        return [f"{KNOBS} must be a JSON object"]
    return [f"{KNOBS}: {k}={v!r} is not allowed (allowed: {knobs.get(k, 'no such knob')})"
            for k, v in d.items() if k not in knobs or v not in knobs[k]]


def hw_sha(d: Path, flash: bool = False) -> dict:
    """Băm RTL + nội dung bộ nhớ (.init) của một cây: khác baseline thì FPGA/ASIC phải đo lại làm mốc. Ảnh SPI flash
    (rtl/*_flash.init, soc.boot = spiflash) hoặc ảnh thẻ SD (rtl/*_sdcard.init, soc.boot = sdcard) nằm ngoài chip nên
    chỉ tính khi flash=True (FPGA: công suất SAIF và GLS
    chạy firmware, firmware khác thì hoạt động khác). Bỏ các dòng giờ gen LiteX ghi vào file .v mỗi lần gen: không
    bỏ thì mọi lần gen lại đều thành "RTL khác" và FPGA/ASIC đo lại vô ích (agent-20261204-225539: asic-r0 53 phút ra
    đúng từng số baseline). Từ 05/12/2026 có ảnh tải công suất cố định (rtl/*_flash_power.init, firmware soc/power_fw
    agent không sửa): SAIF chạy ảnh đó, nên ảnh firmware test không tính cả ở FPGA (GLS vẫn chạy firmware test ở mọi vòng)."""
    ext = ("_flash.init", "_sdcard.init")                 # ảnh firmware ngoài chip (SPI flash hoặc thẻ SD)
    power = any(f for x in ext for f in (d / "rtl").glob("*" + x.replace(".init", "_power.init")))
    files = sorted([f for x in ("*.v", "*.sv", "*.svh", "*.vh") for f in (d / "rtl").glob(x)]
                   + [f for f in (d / "rtl").glob("*.init")
                                                     if (flash and not power) or not f.name.endswith(ext)])
    # LiteX ghi giờ gen ở 2 chỗ: `// Date : ...` đầu file và `//  Auto-Generated by LiteX on ...` gần cuối (bỏ sót chỗ
    # thứ hai thì agent-20261205-225807 vẫn đo lại fpga-r0 + asic-r0 45 phút, ra trùng từng số baseline).
    date = re.compile(rb"^//\s*(?:Date\s*:|Auto-Generated by LiteX on\b).*$", re.M)
    return {f.name: hashlib.sha256(date.sub(b"", f.read_bytes()) if f.suffix != ".init" else f.read_bytes()).hexdigest()
            for f in files}


def refresh_rtl_lists(cfg: dict, cand: Path) -> None:
    """gen đổi danh sách file RTL (ví dụ biến thể CPU khác): sinh lại các chỗ liệt kê file RTL trong thư mục vòng
    (run_sim.sh, fpga/sources.f của chế độ ooc, khối VERILOG_FILES của config.mk); phần agent sửa được giữ nguyên."""
    if cfg["generated"]["run_sim"]:
        (cand / "sim" / "run_sim.sh").write_text(GN.run_sim(cfg))
    if "fpga" in cfg["steps"] and cfg["fpga"].get("mode") == "ooc" and (cand / "fpga").is_dir():
        (cand / "fpga" / "sources.f").write_text(GN.fpga_ooc(cfg)["sources.f"])
    mk = cand / "asic" / "config.mk"
    if "asic" in cfg["steps"] and cfg["generated"]["asic_config"] and mk.is_file():
        pat = re.compile(r"^export VERILOG_FILES\s*=(?:[^\n]*\\\n)*[^\n]*\n", re.M)
        new = pat.search(GN.asic_config(cfg))
        if new and pat.search(mk.read_text()):
            mk.write_text(pat.sub(lambda _: new.group(0), mk.read_text(), count=1))
        inc = re.search(r"^export VERILOG_INCLUDE_DIRS\s*=.*$", GN.asic_config(cfg), re.M)
        if inc:
            mk.write_text(re.sub(r"^export VERILOG_INCLUDE_DIRS\s*=.*$", lambda _: inc.group(0), mk.read_text(),
                                 count=1, flags=re.M))
    tcl = cand / "fpga" / "build.tcl"
    if tcl.is_file():
        # Khối thêm có header .svh (soc.ext): include_dirs của synth_design theo cfg (phần còn lại agent sửa được giữ).
        inc = " ".join(f"../{d}" for d in cfg["include_dirs"])
        tcl.write_text(re.sub(r"-include_dirs \{[^}]*\}", lambda _: f"-include_dirs {{{inc}}}", tcl.read_text()))


def mk_vars(text: str) -> dict[str, str]:
    """Biến của config.mk (gộp dòng nối bằng \\), để kiểm tra các biến cố định."""
    text = re.sub(r"\\\n", " ", text)
    out = {}
    for m in re.finditer(r"^\s*(?:export\s+)?(\w+)\s*[:?]?=\s*(.*)$", text, re.M):
        out[m.group(1)] = " ".join(m.group(2).split())
    return out


def diff(cand: Path, before: dict[str, bytes], files: list[str]) -> str:
    import difflib
    out = []
    for rel in files:
        a = before.get(rel, b"").decode(errors="replace").splitlines(keepends=True)
        p = cand / rel
        b = p.read_text(errors="replace").splitlines(keepends=True) if p.is_file() else []
        out += difflib.unified_diff(a, b, f"a/{rel}", f"b/{rel}")
    return "".join(out)


# ---------------------------------------------------------------------------
# Đo và so sánh
# ---------------------------------------------------------------------------

def measure(R: Runner, step: str, cand: Path, cfg: dict, prj: Project, params: dict, round_: str,
            regen: bool = False) -> dict:
    """Chạy lại bước trên các khối như baseline. Trả {ok, metrics, sub: {task: kết quả}, failed_at, rtl}.
    regen (project SoC): chạy gen trước (firmware/knobs mới); với FPGA/ASIC thì Sim chạy lại làm gate."""
    d, plus = str(cand), prj.plusargs(params.get("plusargs"))
    pre = {}

    def result(sub: dict) -> dict:
        failed = first_failed(sub)
        last = asic_merged(sub) if step == "asic" else (list(sub.values())[-1] if sub else {})
        return {"ok": failed is None and bool(sub), "failed_at": failed, "metrics": metrics_of(step, last),
                "rtl": list(cfg["rtl"]), "include_dirs": list(cfg.get("include_dirs", [])),
                "sub": {k: {kk: vv for kk, vv in v.items() if kk not in ("metrics_json", "cells")} for k, v in sub.items()}}

    if regen:
        pre.update(run_gen(R, d, cfg, round_))
        if not pre["gen_soc"].get("ok"):
            return result(pre)
        rtl = [f"rtl/{f}" for f in pre["gen_soc"]["rtl"]]
        inc = ["rtl"] if any(r.endswith((".svh", ".vh")) for r in rtl) else list(cfg.get("include_dirs", []))
        if rtl != list(cfg["rtl"]) or inc != list(cfg.get("include_dirs", [])):
            cfg = {**cfg, "rtl": rtl, "include_dirs": inc}
            refresh_rtl_lists(cfg, cand)
        if step != "sim":
            pre.update(run_sim(R, d, cfg, plus, round_))
            if first_failed(pre):
                return result(pre)
    if step == "sim":
        sub = run_sim(R, d, cfg, plus, round_)
    elif step == "fpga":
        sub = run_fpga(R, d, cfg, params.get("power_cycles", 20000), early_sim=True, round_=round_)
        f = sub.get("fpga")
        if f and f.get("ok"):
            want = (params.get("fpga") or {}).get("period_ns")
            got = f.get("clock_period_ns")
            if want is not None and (got is None or abs(got - want) > 1e-6):   # cùng clock với baseline
                f["ok"] = False
                f["log_tail"] = f"round clock ({got} ns) differs from the baseline ({want} ns)\n" + f.get("log_tail", "")
            elif not f.get("signoff_met"):                 # gate của agent: timing + methodology ở clock baseline
                f["ok"] = False
                f["log_tail"] = (f"not signed off: WNS {f.get('wns_ns')} WHS {f.get('whs_ns')} ns, methodology "
                                 f"critical {f.get('methodology_critical')} {f.get('methodology')}\n") + f.get("log_tail", "")
    else:
        sub = run_asic(R, d, cfg, plus, round_)
    return result({**pre, **sub})


SIM_KEYS = ("fcov_hit", "fcov_total", "fcov_miss", "cov_line", "cov_line_total", "cov_toggle", "cov_toggle_total",
            "cov_branch", "cov_branch_total")
FPGA_KEYS = ("route_checksum", "wns_ns", "whs_ns", "tns_ns", "timing_met", "signoff_met", "methodology_critical", "methodology", "gls_ok",
             "clock_mhz", "fmax_est_mhz", "lut", "ff", "bufg", "power_total_w", "power_dynamic_w", "power_inst_w",
             "power_dynamic_vl_w", "power_confidence", "saif_nets_matched_pct", "warnings", "critical_warnings",
             "warning_ids", "bitstream")
ASIC_KEYS = ("area_um2", "die_area_um2", "core_area_um2", "util_pct", "n_logic_cells", "n_flop", "n_icg", "n_clkbuf",
             "setup_ws_ns", "hold_ws_ns", "power_total_w", "drc_errors", "drc_klayout", "lvs", "antenna_nets",
             "sta_setup_ws_min_ns", "sta_hold_ws_min_ns", "sta_setup_ws_report_min_ns", "gls_result", "gds", "layout_png")


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def metrics_of(step: str, r: dict) -> dict:
    if step == "sim":
        return {"checked": _int(r.get("checked")), "errors": _int(r.get("errors")), "result": r.get("result"),
                **{k: r.get(k) for k in SIM_KEYS}, **{k: v for k, v in r.items() if k.startswith("x_")}}
    return {k: r.get(k) for k in (FPGA_KEYS if step == "fpga" else ASIC_KEYS)}


def fw_cycle_limit(c: dict, params: dict) -> int | None:
    """Project SoC: số chu kỳ tối đa firmware của vòng Sim được dùng (agent.fw_cycles_ratio x baseline, không quá
    soc.max_cycles). None khi tắt hoặc baseline không có số chu kỳ."""
    r, base = c["agent"].get("fw_cycles_ratio") or 0, _int(params.get("cycles"))
    if not c["soc"].get("framework") or not r or not base:
        return None
    return min(int(r * base), int(c["soc"]["max_cycles"]))


def perf_gate(c: dict, m: dict, ref) -> str | None:
    """agent.perf: chỉ số sim.metrics của vòng (lần Sim cuối) không được vượt max_ratio x mốc. Trả lý do FAIL hoặc None."""
    pf = c["agent"].get("perf")
    run = m["sub"].get("sim_run")
    if not pf or ref is None or not run:
        return None
    v = run.get(f"x_{pf['metric']}")
    lim = pf["max_ratio"] * float(ref)
    if v is None:
        return f"performance metric {pf['metric']} not printed (reference {ref:g})"
    if v > lim:
        return (f"performance limit: {pf['metric']} {v:g} > {pf['max_ratio']:g} x reference {ref:g} = {lim:g} "
                "(agent.perf)")
    return None


def ip_line_cov(cand: Path, names: list[str]) -> tuple[int, int]:
    """Coverage dòng của các file RTL IP (bước integrate): (điểm đã gặp, tổng) từ coverage.dat của vòng."""
    from flow.tasks_sim import struct_cov
    dat = cand / "sim" / "build" / "coverage.dat"
    c = struct_cov(dat.read_text(errors="replace") if dat.is_file() else "", set(names)).get("line", [0, 0])
    return c[0], c[1]


def judge_sim(best: dict, new: dict) -> tuple[bool, str]:
    """Luật Sim: không loại coverage nào của DUT được giảm; nhận khi số bin functional tăng, hoặc (đã đủ mọi bin) khi
    line/toggle/branch tăng. checked chỉ để báo cáo."""
    kinds = [("functional", "fcov_hit"), ("line", "cov_line"), ("toggle", "cov_toggle"), ("branch", "cov_branch")]
    worse, better, notes = [], [], []
    for name, k in kinds:
        a, b = best.get(k), new.get(k)
        if a is None or b is None:
            if a is not None or b is not None:          # loại coverage không đo (fcov, toggle tắt): không ghi
                notes.append(f"{name} ?")
            continue
        notes.append(f"{name} {a} → {b}")
        if b < a:
            worse.append(name)
        elif b > a:
            better.append(name)
    if best.get("checked") is not None or new.get("checked") is not None:
        notes.append(f"checked {best.get('checked')} → {new.get('checked')}")
    if best.get("fcov_hit") is None:                     # project không có functional coverage: chỉ line/toggle/branch
        ok = not worse and bool(better)
        why = ("more coverage: " + ", ".join(better)) if ok else (("coverage dropped: " + ", ".join(worse)) if worse
                                                                    else "no new line/toggle/branch coverage")
        return ok, why + " (" + "; ".join(notes) + ")"
    if new.get("fcov_hit") is None:
        return False, "FCOV line not found (" + "; ".join(notes) + ")"
    full = best.get("fcov_hit") is not None and best.get("fcov_hit") == best.get("fcov_total")
    ok = not worse and ("functional" in better or (full and bool(better)))
    if ok:
        why = "more coverage: " + ", ".join(better)
    elif worse:
        why = "coverage dropped: " + ", ".join(worse)
    else:
        why = "no new coverage" + (" (every functional bin already hit)" if full else " (no new functional bin)")
    return ok, why + " (" + "; ".join(notes) + ")"


def judge(step: str, best: dict, new: dict, tradeoff: dict | None = None,
          priority: list[str] | None = None) -> tuple[bool, str]:
    """So bản mới với bản tốt nhất (đã qua gate). Công cụ tất định, nên ngưỡng chỉ bỏ qua sai khác làm tròn.
    priority (agent.priority): None = luật cũ; danh sách con của timing/area/power = chỉ chấm các nhóm đó."""
    asic_q = step == "integrate"
    if step == "integrate":
        step = "fpga"
    if step == "sim":
        return judge_sim(best, new)
    if step == "fpga":
        if best.get("signoff_met", best.get("timing_met")) is False:   # bản mới đã qua gate nên đạt sign-off
            return True, (f"signs off at {new.get('clock_mhz')} MHz (WNS {best.get('wns_ns')} → {new.get('wns_ns')} "
                          f"ns, methodology critical {best.get('methodology_critical')} → "
                          f"{new.get('methodology_critical')}); the best version did not")
        ca, cb = best.get("route_checksum"), new.get("route_checksum")
        if ca and ca == cb:                              # Vivado ra đúng cùng thiết kế sau route (gặp 04/12/2026)
            return False, (f"same routed design as the current best (Vivado routing checksum {cb}): the edits did not "
                           "change placement or routing")
        # Công suất động SAIF, ngưỡng 0,02 mW chỉ bỏ qua làm tròn. LUT+FF được kém tối đa 3 % (chốt 25/11/2026).
        crit = [("WNS", "wns_ns", +1, 0.02), ("dynamic power", "power_dynamic_w", -1, 0.00002),
                ("LUT+FF", None, -1, ("pct", 0.03))]
        if priority:                                     # LUT+FF là chỉ số chính khi ưu tiên area: không còn biên 3 %
            group = {"WNS": "timing", "dynamic power": "power", "LUT+FF": "area"}
            crit = [(n, k, sg, ("pct", 0.0) if n == "LUT+FF" else t) for n, k, sg, t in crit if group[n] in priority]
        if asic_q and best.get("qa_area_um2") is not None and new.get("qa_area_um2") is not None:
            # Đo ASIC nhanh sau place (17/12/2026): wrapper nhỏ trên FPGA có thể lớn hơn trên ASIC (ascon-soc lần 4).
            # Ngưỡng 0,1 % chỉ bỏ qua dao động nhỏ của place.
            qa = [("ASIC area (placed)", "qa_area_um2", -1, ("rel", 0.001), "area"),
                  ("ASIC power (placed)", "qa_power_w", -1, ("rel", 0.001), "power")]
            crit += [(n, k, sg, t) for n, k, sg, t, g in qa if not priority or g in priority]
    else:
        crit = [("cell area", "area_um2", -1, 0.01), ("die area", "die_area_um2", -1, 0.01),
                ("power", "power_total_w", -1, 0.01)]
        if priority:
            group = {"cell area": "area", "die area": "area", "power": "power"}
            crit = [c for c in crit if group[c[0]] in priority]
            if "timing" in priority:
                crit.append(("setup slack", "sta_setup_ws_min_ns", +1, 0.01))
    worse, better, notes, pct = [], [], [], {}
    period = 1000 / new["clock_mhz"] if step == "fpga" and new.get("clock_mhz") else None
    for name, key, sign, tol in crit:
        if key is None:
            a, b = (best.get("lut") or 0) + (best.get("ff") or 0), (new.get("lut") or 0) + (new.get("ff") or 0)
        else:
            a, b = best.get(key), new.get(key)
        if a is None or b is None:
            if not (name == "functional" and best.get("fcov_hit") is None):   # project không có fcov: không ghi
                notes.append(f"{name} ?")
            continue
        delta = (b - a) * sign                                   # > 0: tốt hơn
        base = period if key == "wns_ns" else abs(a)             # WNS: % theo chu kỳ clock
        pct[name] = 100 * delta / base if base else 0.0
        if isinstance(tol, tuple) and tol[0] == "rel":           # ("rel", x): ngưỡng theo tỉ lệ của bản tốt nhất
            thr = tol[1] * abs(a)
            if delta < -thr:
                worse.append(name)
            elif delta > thr:
                better.append(name)
            notes.append(f"{name} {a:g} → {b:g}")
            continue
        if isinstance(tol, tuple):                               # ("pct", x): được kém x, tốt hơn khi vượt 0,5
            if delta < -max(0.5, tol[1] * abs(a)):
                worse.append(name)
            elif delta > 0.5:
                better.append(name)
            notes.append(f"{name} {a:g} → {b:g}")
            continue
        thr = tol * abs(a) if step == "asic" else tol            # asic: theo tỉ lệ (1 %)
        if delta < -thr:
            worse.append(name)
        elif delta > thr:
            better.append(name)
        notes.append(f"{name} {a:g} → {b:g}")
    ok = not worse and bool(better)
    why = ("better: " + ", ".join(better)) if ok else (("worse: " + ", ".join(worse)) if worse else "not better")
    if priority:
        notes.append("judged on " + "/".join(priority))
    t = tradeoff or {}
    if worse and better and t.get("ratio", 0) > 0:
        # Luật đổi chác (chốt 04/12/2026): lợi lớn hơn nhiều so với hại thì nhận.
        loss = {n: -pct[n] for n in worse}
        gain_name = max(better, key=lambda n: pct[n])
        gain, total = pct[gain_name], sum(loss.values())
        desc = (f"gain {gain_name} {gain:.1f} % vs loss " + ", ".join(f"{n} {v:.1f} %" for n, v in loss.items())
                + f"; needs gain >= {t['ratio']:g} x loss, each loss <= {t['max_loss_pct']:g} %")
        if all(v <= t["max_loss_pct"] for v in loss.values()) and gain >= t["ratio"] * total:
            ok, why = True, "trade-off accepted: " + desc
        else:
            why = "worse: " + ", ".join(worse) + " (trade-off rejected: " + desc + ")"
    return ok, why + " (" + "; ".join(notes) + ")"


# ---------------------------------------------------------------------------
# Prompt và context
# ---------------------------------------------------------------------------

COMMON = """You are the optimization agent of a CHIA flow (Sim -> FPGA -> ASIC) for `{dut}`: {description}
{variant}
Your working directory is a copy of the design tree: rtl/ (shared RTL, READ-ONLY: FPGA-only and ASIC-only changes must
not leak into the other flow), sim/, fpga/, asic/. Context for this step is in agent/context/ (start with
agent/context/README.md). Verilator, Vivado and OpenROAD are NOT installed here: do not try to build or run them. After
you finish, the CHIA loop measures your edits on the real tools and keeps them only if they pass the gate and improve
the result. Edits outside the allowed files below are reverted automatically.
If after evaluating the reports you think nothing worthwhile can be improved in this step, change nothing and say so:
that is an acceptable result.
Finish with a short summary IN ENGLISH (at most 8 lines) for the demo slides: what the reports showed, what you
changed and why, what you expect to improve.
"""

STEP_TEXT = {
    "sim": """STEP: SIMULATION. Evaluate the self-checking testbench {tb} against the RTL: which behaviours and
corner cases are not checked yet ({sim_hints}).
Allowed file: {tb} only. Add stimulus and checks; keep the plusargs and the way the testbench reports its result
({result_rule}). The RTL is the reference behaviour: a new check that fails means your round is rejected, so make sure
the expected values follow the RTL (or the reference algorithm) exactly.{gls_note}
{cov_text}
Gate: lint of the RTL (no new error), Verilator build + run with the same plusargs as baseline passes.""",
    "fpga": """STEP: FPGA. {fpga_tool}, part {part}, clock {mhz} MHz ({period} ns) from fpga/clock.xdc (FIXED).
{fpga_wrapper}
Read the reports of the current best build in agent/context/ (timing, utilization, clock utilization, methodology,
warnings, power_saif.rpt). Power is measured with real activity: the routed netlist is simulated with {power_tb} and
the SAIF is read back (fpga/power_saif.tcl, FIXED); power.rpt is the old vector-less estimate, for reference only.
Goal: if the current best version does not pass sign-off at this clock (WNS >= 0, WHS >= 0 and no Critical Warning or
Error in report_methodology, e.g. TIMING-14 LUT on the clock tree), make it pass; otherwise improve
WNS and/or dynamic power (SAIF) and/or LUT+FF. WNS and dynamic power must not get worse; LUT+FF may grow by at most 3 %.
Allowed files: fpga/build.tcl (synthesis/implementation options and directives; do NOT add or change clocks or timing
exceptions, do NOT change the part), fpga/sources.f (the Verilog files read by Vivado), new Verilog files
fpga/<name>.v (for example an FPGA-specific implementation of a module from rtl/ with the SAME module name and ports;
then replace the rtl/ file by yours in sources.f). Not allowed: rtl/, {fpga_fixed}fpga/power_saif.tcl,
fpga/synth_opts.tcl, fpga/sim_cfg.tcl, the .xdc files. build.tcl must keep reading clock.xdc and sourcing synth_opts.tcl.
Note: with positive slack, implementation directives alone (place/route/phys_opt -directive ...) may reproduce the exact same
routed design; a round whose Vivado routing checksum equals the current best is rejected as unchanged.
Gate: {fpga_gate}WNS >= 0 and WHS >= 0 at the clock of clock.xdc, no Critical Warning/Error in report_methodology,
SAIF power measured, and the gate-level simulation of the routed netlist ({gls_tb}) passes.""",
    "asic": """STEP: ASIC. OpenROAD-flow-scripts, {platform}, RTL -> GDS, clock from asic/constraint.sdc (fixed).
Read the reports and metrics of the current best run in agent/context/ (ORFS final report, synthesis statistics,
metrics JSON, ORFS variable reference if present).
Goal: reduce standard-cell area, die area and/or power (power is OpenSTA's default-activity estimate) by at least 1 %
in one of them without making the others worse, with timing still closed (setup and hold slack >= 0) and no DRC.
Allowed file: asic/config.mk (ORFS variables such as CORE_UTILIZATION, PLACE_DENSITY, ABC_AREA, synthesis, repair and
CTS options). Do NOT change {fixed_vars}.
Gate: GDS written, setup/hold slack >= 0, router DRC errors = 0, no antenna violation, KLayout DRC sign-off clean (full
rule deck on the final GDS), LVS clean (KLayout: the layout GDS matches the CDL netlist), post-route STA with
setup/hold slack >= 0 ({corners}), and the gate-level simulation of the routed netlist (6_final.v with
the cell models) passes the testbench. Too high a utilization fails placement or routing and the round is rejected.""",
}


SOC_TEXT = {
    "sim": """STEP: SIMULATION (firmware). The RTL in rtl/ is generated by LiteX from the SoC configuration and is READ-ONLY;
the UART testbench {tb} is generated by the flow and FIXED (it answers the "RX?" prompt with "CHIA" on serial_rx and
resets the SoC once after the 8th UART character, so the firmware runs twice from boot). What you improve is the
firmware that runs from ROM (or, with an external boot (SPI flash or SD card), from SRAM after the boot ROM copies it):
{fw}/ (C, built with LiteX's libbase; CSR accessors in agent/context/generated/csr.h, memory map in soc.h/mem.h).
Goal: increase the structural coverage of the SoC RTL measured by Verilator: line and branch coverage of the generated
RTL files (metrics.json; agent/context/uncovered.txt lists the RTL lines whose line or branch point was never hit) by
exercising more of the hardware from firmware: more instruction kinds and corner cases for the CPU, more SRAM access
patterns (word/half/byte), timer modes, UART and ctrl CSRs. The round is accepted only if no coverage kind decreases and
at least one increases.
Allowed files: {fw}/*.c and {fw}/*.h (edit main.c or add files; every .c in that directory is compiled). Not allowed:
{fw}/Makefile, {fw}/linker*.ld and anything outside {fw}/.
Required checks (FIXED): the functions {fw_keep} in main.c must stay exactly as they are, and their report(...) calls in
main() must stay and run before the line that prints "{done}". Do not print their names from other code. Every required
line must still appear: {result_rule}. Add new checks with the same report(name, ok, info) helper and NEW names; a new
check that prints FAIL fails the round, so compute every expected value exactly (by hand or from the C semantics).
Limits: the firmware ({fw_bytes} bytes now) must fit in the {rom_kib} KiB ROM, use the {sram_kib} KiB SRAM (stack
included), and print "{done}" within {cycle_limit} cycles (now {cycles}). The gate-level simulations of the FPGA and
ASIC netlists run this firmware at only a few thousand cycles per second, so keep it short: do not add checks that wait
for the bus timeout (an access to an unmapped address stalls the CPU for about 1 million cycles) or long delay loops. The CPU is {cpu} ({cpu_variant}); the compiler
flags already match it: do not use inline assembly for instructions this CPU does not implement.
Gate: the SoC is regenerated with your firmware (LiteX + GCC), then Verilator lint + build, and the UART testbench must
print every required line and RESULT: PASS.
Note: with an external boot (SPI flash or SD card), FPGA power (SAIF) is measured with a fixed workload (soc/power_fw,
a copy of the baseline firmware), not with your firmware; the gate-level simulations of the FPGA and ASIC netlists run your firmware. With the
firmware in ROM it is part of the hardware, so FPGA and ASIC are re-measured with it.""",
    "fpga": """STEP: FPGA. {fpga_tool}, part {part}, clock {mhz} MHz ({period} ns) from fpga/clock.xdc (FIXED). The design is
the LiteX SoC {dut}, implemented out of context (no board, I/O unconstrained); its RTL is generated by LiteX (READ-ONLY).
Read the reports of the current best build in agent/context/ (timing, utilization, methodology, warnings,
power_saif.rpt: power with real activity from simulating the routed netlist with the fixed power workload
soc/power_fw; the firmware test runs separately on the same netlist as the gate-level simulation).
Goal: improve WNS and/or dynamic power (SAIF) and/or LUT+FF at this clock; WNS and dynamic power must not get worse and
LUT+FF may grow by at most 3 %. If the current best does not sign off (WNS >= 0, WHS >= 0, no Critical methodology
warning), make it sign off.
Allowed files: fpga/build.tcl (synthesis/implementation options and directives; do NOT add or change clocks or timing
exceptions, do NOT change the part; keep reading clock.xdc and sourcing synth_opts.tcl).{knob_text}
Note: with positive slack, implementation directives alone (place/route/phys_opt -directive ...) may reproduce the exact same
routed design; a round whose Vivado routing checksum equals the current best is rejected as unchanged.
Gate: {knob_gate}out-of-context implementation completes, WNS >= 0 and WHS >= 0, no Critical Warning/Error in
report_methodology, SAIF power measured, and the gate-level simulation of the routed netlist passes the firmware test.""",
}


INTEGRATE_TEXT = """STEP: IP INTEGRATION. The SoC {dut} is generated by LiteX from its configuration; the RTL in rtl/ is
regenerated every round (READ-ONLY). Your job: attach the existing IP in soc/ip/ (FIXED, do not edit it) to the SoC and
write its firmware driver, so that the fixed check {call}() passes.
IP and goal: {spec}
What you write:
1. soc/{ext}: a Python file with `def extend(soc)`; the flow's generator (soc/litex_gen.py, read it) imports it and
   calls extend(soc) after the kit peripherals, with soc/ as the current directory. Add the IP sources with
   soc.platform.add_source(os.path.abspath("ip/<file>"), language="systemverilog") (headers too: they are copied next
   to the RTL and put on the include path) and a Migen module that instantiates the IP (Instance) and connects it to the
   CPU, typically through CSRs (litex.soc.interconnect.csr: CSRStorage, CSRStatus, CSR with .re/.we, AutoCSR); assign it
   as an attribute of soc (soc.<name> = YourModule()) so its CSRs appear in generated/csr.h as <name>_<csr>_read/_write.
   One clock domain "sys": ClockSignal("sys"), ResetSignal("sys") (active high, synchronous). Read the IP RTL for its
   reset polarity and handshake.
2. Firmware {fw}/*.c|h: implement the functions the fixed harness declares and does not define ({harness}: read it), and
   call {call}() from main() before the line that prints "{done}". Do not print the harness's lines yourself.
FIXED (edits are reverted, a changed copy fails the round): {fixed}, rtl/, the required checks {fw_keep} in main.c.
Gate: the SoC is generated with your wrapper and firmware (LiteX + GCC); Verilator lint, build and run print every
required line ({result_rule}); the IP RTL is really exercised (line coverage of {ip_rtl} >= {ip_min} %, so a software
implementation of the IP's function fails); {perf_gate}then Vivado out of context at {mhz} MHz signs off (WNS >= 0,
WHS >= 0, no critical methodology warning), SAIF power is measured with YOUR firmware as the workload, and the
gate-level simulation of the routed netlist passes. soc/power_fw is replaced by a copy of your {fw}/ before measuring,
so the old copy there does not constrain your register interface (do not edit it; edits are reverted).{asic_quick_gate}
Judge: while the current best has no IP, the first round that passes the gate is accepted. Afterwards a round must be
better on the FPGA metrics of the project priority ({judged}){asic_quick_judge}, with the trade-off rule below.
Limits: the firmware with .bss and stack must fit the {sram_kib} KiB SRAM and print "{done}" within {cycle_limit}
cycles (gate-level simulation runs a few thousand cycles per second: no bus-timeout waits or long delay loops). CPU:
{cpu} ({cpu_variant}); the compiler flags already match it. LiteX and GCC are NOT installed here either: write
carefully, the round is measured after you finish.
Context: agent/context/ has the current csr.h/soc.h/mem.h, the simulation log and the FPGA reports of the current best
(if the current best has no IP yet, the reports are of the SoC without it)."""


def priority_text(step: str, c: dict, params: dict) -> str:
    """Ưu tiên (agent.priority) và giới hạn hiệu năng (agent.perf) cho prompt."""
    out, pr, pf = "", c["agent"].get("priority"), c["agent"].get("perf")
    if pr and step in ("fpga", "asic", "integrate"):
        what = {"fpga": {"timing": "WNS", "area": "LUT+FF (no 3 % allowance)", "power": "dynamic power (SAIF)"},
                "asic": {"timing": "worst setup slack", "area": "cell area and die area", "power": "power"}}
        w = what["asic" if step == "asic" else "fpga"]
        out += (f"\nPROJECT PRIORITY (overrides the goal above): {', '.join(pr)}. Only these metrics are judged: "
                + ", ".join(w[p] for p in pr) + ". Metrics outside the priority are not judged (they only have to "
                "pass the gate).")
    if pf and step in ("sim", "integrate", "fpga", "asic"):
        ref = params.get("perf_ref")
        out += (f"\nPERFORMANCE LIMIT: the firmware metric {pf['metric']} (sim.metrics, smaller is better) must stay "
                f"<= {pf['max_ratio']:g} x the reference" + (f" {ref:g}" if ref is not None else
                                                                  " (set by the first accepted integration)")
                + " in every round that runs the simulation; above it the round fails.")
    return out


def knob_text(step: str, prj: Project) -> tuple[str, str]:
    knobs = prj.cfg["agent"]["soc_knobs"]
    if not knobs:
        return "", ""
    allowed = "; ".join(f"{k} in {v} (baseline {prj.cfg['soc'][k]!r})" for k, v in knobs.items())
    return (f"\n{KNOBS}: SoC generator options you may change (JSON object, current values): {allowed}. Changing one "
            f"regenerates the SoC (another RTL) for the {step.upper()} flow only; it costs a full extra measurement, so "
            "change it only with a clear reason from the reports.",
            f"if {KNOBS} changed: SoC generation and the firmware simulation pass first; ")


def build_prompt(step: str, prj: Project, params: dict) -> str:
    c = prj.cfg
    sim, fp = c["sim"], c["fpga"]
    ooc = fp.get("mode", "board") == "ooc"
    f = params.get("fpga") or {"period_ns": fp["period_ns"]}
    if sim.get("fcov_module"):
        cov = (f"Coverage is measured, not counted by you: sim/fcov_{prj.dut}.sv (FIXED, bound into the DUT) defines the "
               "functional coverage bins of the specification and prints `FCOV: hit=<n> total=<m>` and `FCOV_MISS: <bins "
               "not hit>` (see sim.log in the context); Verilator also measures line/toggle/branch coverage of the DUT. "
               f"Do not edit or reference fcov_{prj.dut}.sv / u_fcov from the testbench (that round is rejected). The "
               "round is accepted only if no coverage kind of the DUT decreases and the number of functional bins hit "
               "increases (when every bin is already hit: only if line/toggle/branch coverage increases). Adding "
               "comparisons alone does not count.")
    else:
        cov = ("Coverage is measured by Verilator: line, toggle and branch coverage of the RTL files (metrics.json in the "
               "context). The round is accepted only if none of them decreases and at least one increases. Adding "
               "comparisons that exercise nothing new does not count.")
    rule = ("the final `RESULT: PASS|FAIL k=v ...` line and its counters; `checked` must count every comparison"
            if not sim.get("pass_patterns") else
            "every line matching " + ", ".join(f"/{p}/" for p in sim["pass_patterns"]) + " must appear and no line "
            "matching " + (", ".join(f"/{p}/" for p in sim.get("fail_patterns") or []) or "a failure pattern"))
    fixed = sorted(fpga_fixed(c))
    fmt = {**{k: v for k, v in f.items() if isinstance(v, (int, float, str))}, "dut": prj.dut, "tb": sim["tb"],
           "period": f"{f['period_ns']:g}", "mhz": f"{1000 / f['period_ns']:.4g}", "part": fp["part"],
           "fpga_tool": fp["tool"], "top": fp["top"], "platform": c["asic"]["platform"],
           "fpga_fixed": "".join(f"fpga/{x}, " for x in fixed),
           "fixed_vars": ", ".join(c["asic"]["fixed_vars"]), "sim_hints": c["agent"]["sim_hints"] or "...",
           "cov_text": cov, "result_rule": rule,
           "gls_note": (" The same testbench also runs on the synthesized netlists (gate-level simulation, with the macro "
                        "GLS defined): do not read signals inside the DUT, only its ports, or the gate-level step fails."
                        if c["generated"].get("gls_from_sim") else ""),
           "power_tb": f"the simulation testbench {sim['tb']}" if ooc else "fpga/tb_power.v",
           "gls_tb": f"the simulation testbench {sim['tb']}" if ooc else "fpga/tb_gls.v, FIXED",
           "fpga_gate": ("the out-of-context implementation (synthesis, place, route; no board, no bitstream) completes, "
                         if ooc else f"fpga/tb_{fp['top']}.v in xsim with the UNISIM library prints RESULT: PASS "
                         f"{fp['top']}, the bitstream is written, "),
           "corners": "setup and hold at tt" + (f" and tt with +/-{c['asic']['ocv_derate'] * 100:g} % OCV derate"
                                                if c["asic"].get("ocv_derate") else "")
                      + ((" and at the real corner libraries if installed; at corners matching "
                          + (", ".join(c["asic"].get("sta_setup_report_only") or []) or "none")
                          + " only hold is a gate, their setup slack is reported (it may be negative) and is not judged")
                         if c["asic"].get("sta_lib_corners") else "")}
    wrapper = c["agent"]["fpga_wrapper"] or ("The block is implemented out of context (no board wrapper, I/O "
                                             "unconstrained)." if ooc else "")
    fmt["fpga_wrapper"] = wrapper.format(**fmt)
    text = STEP_TEXT.get(step, "")
    if c["soc"]["framework"]:
        soc, gen = c["soc"], params.get("gen") or {}
        kt, kg = knob_text(step, prj)
        fmt.update({**{k: soc[k] for k in ("rom_kib", "sram_kib", "max_cycles", "done", "cpu")},
                    "cpu_variant": soc.get("cpu_variant") or "default variant", "fw": f"soc/{soc['firmware']}",
                    "fw_keep": ", ".join(f"{n}()" for n in c["agent"]["fw_keep"]) or "(none declared)",
                    "fw_bytes": gen.get("fw_bytes", "?"), "cycles": params.get("cycles", "?"),
                    "cycle_limit": fw_cycle_limit(c, params) or soc["max_cycles"],
                    "knob_text": kt, "knob_gate": kg})
        if step == "integrate":
            it, fixed = c["agent"]["integrate"], sorted(prj.integrate_files())
            pf = c["agent"].get("perf")
            text = INTEGRATE_TEXT
            fmt.update({"call": it["call"], "spec": " ".join(it["spec"].split()), "ext": it["ext"],
                        "harness": ", ".join(f for f in fixed if f.endswith(".c")) or "-",
                        "fixed": ", ".join(fixed), "ip_rtl": ", ".join(it["ip_rtl"]),
                        "ip_min": f"{it.get('ip_min_line_pct', 80):g}",
                        "judged": ", ".join(c["agent"].get("priority") or ["timing", "area", "power"]),
                        "perf_gate": (f"the firmware metric {pf['metric']} stays within {pf['max_ratio']:g} x its "
                                      "reference; " if pf else "")})
            q = it.get("asic_quick", True) and "asic" in prj.steps
            fmt["asic_quick_gate"] = (
                f"\nThen a quick ASIC run (Yosys synthesis, floorplan and placement on {c['asic']['platform']}, no clock "
                "tree or routing) must finish; it reports the placed instance area (macros included) and the vector-less "
                "power estimated after placement. FPGA and ASIC can disagree: fewer LUTs do not guarantee a smaller or "
                "lower-power ASIC." if q else "")
            fmt["asic_quick_judge"] = (" and on the quick ASIC numbers of the same groups (placed area for area, placed "
                                       "power for power; 0.1 % threshold)" if q else "")
            fmt["cycle_limit"] = soc["max_cycles"]      # firmware có IP dài hơn baseline: chỉ giới hạn soc.max_cycles
            fmt["result_rule"] = "every line matching " + ", ".join(
                f"/{p}/" for p in list(sim.get("pass_patterns") or []) + it["pass_patterns"]) + " must appear"
        elif step == "asic":
            text = text.replace("Allowed file: asic/config.mk", "Allowed files: asic/config.mk") \
                .replace("Do NOT change {fixed_vars}.", "Do NOT change {fixed_vars}.{knob_text}") \
                .replace("Gate: GDS written", "Gate: {knob_gate}GDS written")
        else:
            text = SOC_TEXT[step]
            ext = {"spiflash": "external SPI flash", "sdcard": "SD card (SPI mode)"}.get(soc.get("boot"))
            if step == "sim" and ext:
                text = text.replace("firmware that runs from ROM (or, with an external boot (SPI flash or SD card), "
                                    "from SRAM after the boot ROM copies it):",
                                    f"firmware that the boot ROM copies from the {ext} into SRAM and runs there:") \
                    .replace("must fit in the {rom_kib} KiB ROM, use the {sram_kib} KiB SRAM (stack\nincluded),",
                             "must fit in the {sram_kib} KiB SRAM together with its .bss and stack,")
    t = c["agent"]["tradeoff"]
    text += priority_text(step, c, params).replace("{", "{{").replace("}", "}}")
    if step in ("fpga", "asic", "integrate") and t["ratio"] > 0:
        text += (f"\nTrade-off rule: a round that makes some metric worse is still accepted when each worse metric loses "
                 f"at most {t['max_loss_pct']:g} % and the best improved metric gains at least {t['ratio']:g} times the "
                 f"total loss (all in %{', WNS as a percentage of the clock period' if step != 'asic' else ''}); the "
                 f"gate must still pass.")
    return (COMMON.format(dut=prj.dut, description=c["agent"]["description"], variant=c["agent"]["variant"])
            + "\n" + text.format(**fmt) + "\n")


def write_context(step: str, prj: Project, cand: Path, best_dir: Path, best_m: dict, base_m: dict,
                  history: list) -> None:
    c = cand / "agent" / "context"
    c.mkdir(parents=True, exist_ok=True)
    files, metrics = [], {}

    def put(src: Path, name: str, limit: int = 300_000):
        if src.is_file():
            (c / name).write_text(src.read_text(errors="replace")[-limit:])
            files.append(name)

    if step in ("sim", "integrate"):
        put(best_dir / "sim" / "build" / "sim.log", "sim.log")
        if prj.cfg["soc"]["framework"]:
            gen = best_dir / "soc" / "build" / "software" / "include" / "generated"
            for h in ("csr.h", "soc.h", "mem.h"):
                if (gen / h).is_file():
                    (c / "generated").mkdir(exist_ok=True)
                    put(gen / h, f"generated/{h}")
            unc = uncovered(best_dir / "sim" / "build" / "coverage.dat", {p.name for p in (best_dir / "rtl").glob("*.v")})
            if unc and step == "sim":
                (c / "uncovered.txt").write_text(unc)
                files.append("uncovered.txt")
    if step in ("fpga", "integrate"):
        for f in sorted((best_dir / "fpga" / "reports").glob("*.rpt")):
            put(f, f"fpga_{f.name}")
        log = best_dir / "fpga" / "out" / "vivado.log"
        if log.is_file():
            warn = [ln for ln in log.read_text(errors="replace").splitlines() if "WARNING" in ln]
            (c / "vivado_warnings.txt").write_text("\n".join(warn[:500]))
            files.append("vivado_warnings.txt")
    if step == "asic":
        sub = Path(prj.cfg["asic"]["platform"], prj.dut, "base")
        for f in sorted((best_dir / "asic" / "orfs" / "reports" / sub).glob("*")):
            if f.suffix in (".rpt", ".txt", ".log"):
                put(f, f"asic_{f.name}")
        for f in sorted((best_dir / "asic" / "orfs" / "logs" / sub).glob("*.json")):
            try:
                metrics.update(json.loads(f.read_text()))
            except (OSError, ValueError):
                pass
        (c / "asic_metrics.json").write_text(json.dumps(metrics, indent=1))
        files.append("asic_metrics.json")
        put(Path(ORFS_HOST, "flow", "scripts", "variables.yaml"), "orfs_variables.yaml", 2_000_000)
    if not [f for f in files if f not in ("asic_metrics.json", "orfs_variables.yaml")] or (step == "asic" and not metrics):
        print(f"[agent {prj.name}] CẢNH BÁO: context {step} không có báo cáo từ {best_dir}", flush=True)
    (c / "metrics.json").write_text(json.dumps({"baseline": base_m, "current_best": best_m}, indent=2,
                                               ensure_ascii=False, default=str))
    (c / "history.json").write_text(json.dumps(history, indent=2, ensure_ascii=False, default=str))
    (c / "README.md").write_text(
        f"# Context for step {step} ({prj.name})\n\n"
        "- metrics.json: metrics of the baseline and of the current best version (what you must beat)\n"
        "- history.json: earlier rounds of this agent run (changes, result, accepted or not)\n"
        + "".join(f"- {f}\n" for f in files if f not in ("metrics.json", "history.json")))


def uncovered(dat: Path, dut_files: set[str], limit: int = 200_000) -> str:
    """Điểm line/branch chưa gặp của file RTL (coverage.dat của Verilator), gom theo file: `file: kind dòng,dòng-dòng`."""
    if not dat.is_file():
        return ""
    miss: dict[tuple[str, str], set[int]] = {}
    for key, n in re.findall(r"^C '(.*)' (\d+)$", dat.read_text(errors="replace"), re.M):
        f = dict(re.findall(r"\x01([^\x02]+)\x02([^\x01]*)", key))
        name, kind = os.path.basename(f.get("f", "")), f.get("page", "?").split("/")[0].removeprefix("v_")
        if name in dut_files and kind in ("line", "branch") and int(n) == 0 and f.get("l", "").isdigit():
            miss.setdefault((name, kind), set()).add(int(f["l"]))

    def ranges(xs):
        out, xs = [], sorted(xs)
        for x in xs:
            if out and x == out[-1][1] + 1:
                out[-1][1] = x
            else:
                out.append([x, x])
        return ",".join(f"{a}" if a == b else f"{a}-{b}" for a, b in out)
    text = "# RTL lines with a line or branch coverage point never hit (Verilator coverage.dat of the current best)\n"
    text += "".join(f"{f}: {k} {ranges(v)}\n" for (f, k), v in sorted(miss.items()))
    return text[:limit]


def slim(d: Path, prj: Project, keep_outputs: bool) -> None:
    """Dọn file lớn của một vòng. Luôn dọn binary/checkpoint/ORFS objects; vòng bị loại dọn cả bitstream, GDS, VCD."""
    junk = [d / "sim/build/obj", d / "fpga/out/post_route.dcp", d / "fpga/xsim.dir", d / "fpga/.Xil",
            d / "fpga/xsim_pw/xsim.dir", d / "fpga/xsim_gls", d / "asic/orfs/objects", d / "asic/gls/build/obj"]
    res = d / "asic/orfs/results" / prj.cfg["asic"]["platform"] / prj.dut / "base"
    if res.is_dir():
        junk += [f for f in res.glob("*.odb") if f.name != "6_final.odb"]
    if not keep_outputs:
        junk += [d / "sim/build/wave.vcd", d / f"fpga/out/{prj.cfg['fpga']['top']}.bit", res]
    for p in junk:
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        elif p.exists():
            try:
                p.unlink()
            except OSError:
                pass


def asic_quick(R: Runner, cand: Path, cfg: dict, round_: str) -> dict:
    """Đo ASIC nhanh (synth → place + quick.tcl) trên cây vòng. Trả kết quả task; số liệu ở các khoá qa_*."""
    return R.run("asic_quick", TA.asic_quick.chia_remote(str(cand), cfg, int(cfg["asic"].get("stage_timeout_s", 3600))),
                 round_)


QA_KEYS = ("qa_area_um2", "qa_power_w", "qa_setup_ws_ns", "qa_instances")


def latest_baseline(prj: Project, work: Path) -> Path | None:
    for d in sorted(prj.run_root(work).glob("baseline-*"), reverse=True):
        try:
            rep = json.loads((d / "results" / "baseline.json").read_text())
            if rep.get("stopped_at") is None and set(rep.get("params", {}).get("stages", [])) >= set(prj.steps):
                return d
        except (OSError, ValueError):
            continue
    return None


def base_metrics(rep: dict) -> dict:
    s = rep["steps"]
    return {"sim": metrics_of("sim", s.get("sim_run", {})), "fpga": metrics_of("fpga", s.get("fpga", {})),
            "asic": metrics_of("asic", s.get("asic", {}))}


ROWS = {
    "sim": [("Functional coverage (bins)", "fcov_hit"), ("Line (DUT)", "cov_line"), ("Toggle (DUT)", "cov_toggle"),
            ("Branch (DUT)", "cov_branch"), ("Checks", "checked"), ("Errors", "errors")],
    "fpga": [("Clock (MHz)", "clock_mhz"), ("Timing met", "timing_met"), ("Sign-off met", "signoff_met"),
             ("Methodology critical", "methodology_critical"), ("GLS", "gls_ok"), ("WNS (ns)", "wns_ns"),
             ("WHS (ns)", "whs_ns"), ("Fmax est. (MHz)", "fmax_est_mhz"), ("LUT", "lut"), ("FF", "ff"), ("BUFG", "bufg"),
             ("Dynamic power SAIF (W)", "power_dynamic_w"), ("Instance power SAIF (W)", "power_inst_w"),
             ("Total power SAIF (W)", "power_total_w"), ("Dynamic power vector-less (W)", "power_dynamic_vl_w"),
             ("Warnings", "warnings")],
    "asic": [("Cell area (µm²)", "area_um2"), ("Die area (µm²)", "die_area_um2"), ("Util (%)", "util_pct"),
             ("Cells", "n_logic_cells"), ("ICG", "n_icg"), ("Clock buffers", "n_clkbuf"),
             ("Setup WS (ns)", "setup_ws_ns"), ("Hold WS (ns)", "hold_ws_ns"), ("Power (W)", "power_total_w"),
             ("DRC router", "drc_errors"), ("DRC KLayout", "drc_klayout"), ("LVS", "lvs"),
             ("Antenna (nets)", "antenna_nets"), ("STA setup WS min (ns)", "sta_setup_ws_min_ns"),
             ("STA hold WS min (ns)", "sta_hold_ws_min_ns"),
             ("STA setup WS report-only (ns)", "sta_setup_ws_report_min_ns"), ("GLS", "gls_result")],
}
ROWS["integrate"] = [("IP attached", "ip"), ("IP line coverage", "ip_line")] + ROWS["fpga"] + [
    ("ASIC area after place (um2)", "qa_area_um2"), ("ASIC power after place (W)", "qa_power_w"),
    ("ASIC setup WS after place (ns)", "qa_setup_ws_ns")]


def compare_md(report: dict) -> str:
    out = [f"# {report['project']}: baseline / agent\n", f"Baseline: `{report['baseline']}`  \nAgent: `{report['run_dir']}`\n"]
    for step in report["steps"]:
        st = report["result"][step]
        b, a = st["baseline"], st["best"]
        out.append(f"\n## {step.upper()}\n\n| | Baseline | Agent | Change |\n|---|---|---|---|")
        extra = [(m.get("label") or m["key"], f"x_{m['key']}") for m in
                 ((report.get("cfg") or {}).get("sim", {}).get("metrics") or [])] if step in ("sim", "integrate") else []
        for name, k in ROWS[step] + extra:
            x, y = b.get(k), a.get(k)
            if isinstance(x, (int, float)) and isinstance(y, (int, float)) and not isinstance(x, bool) and x:
                ch = f"{(y - x) / abs(x) * 100:+.1f} %" if step != "fpga" or not k.endswith("_ns") else f"{y - x:+.3f}"
            else:
                ch = ""
            def cell(v, m):
                if v is None:
                    return "-"
                if k == "ip_line" and m.get("ip_line_total"):
                    return f"{v}/{m['ip_line_total']}"
                return f"{v:.6g}" if isinstance(v, float) else str(v)   # bỏ đuôi số thực kiểu 0.026077000000000003
            out.append(f"| {name} | {cell(x, b)} | {cell(y, a)} | {ch} |")
        out.append("")
        for r in [r for r in report["rounds"] if r["step"] == step]:
            mark = "REFERENCE" if r.get("reference") else ("ACCEPTED" if r.get("accepted") else "REJECTED")
            out.append(f"- **{r['round']}** {mark}: {r.get('verdict', '')}  ")
            if r.get("changed"):
                out.append(f"  changed: {', '.join(r['changed'])}  ")
            if r.get("summary"):
                out.append("  > " + r["summary"].replace("\n", "\n  > "))
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True, help="thư mục project (có project.yaml), tính từ gốc repo")
    ap.add_argument("--work-dir", default=os.path.realpath(os.path.expanduser("~/chia_demo")))
    ap.add_argument("--baseline", help="thư mục lần chạy baseline (mặc định: bản OK mới nhất)")
    ap.add_argument("--run-id", default=time.strftime("agent-%Y%m%d-%H%M%S"))
    ap.add_argument("--steps", help="mặc định: steps của project")
    ap.add_argument("--rounds", type=int, default=2, help="số vòng tối đa mỗi bước (mặc định 2)")
    ap.add_argument("--agent", choices=sorted(AGENTS), default="claude",
                    help="AI agent: claude (Claude Code, khối claude) hoặc antigravity (Gemini qua CLI agy, khối antigravity)")
    ap.add_argument("--model", default=None, help="model của agent (claude: mặc định opus; antigravity: mặc định của agy)")
    ap.add_argument("--effort", default="", help="--effort của Claude Code (để trống: mặc định; antigravity bỏ qua)")
    ap.add_argument("--max-turns", type=int, default=40)
    ap.add_argument("--agent-timeout", type=int, default=1200, help="giây mỗi phiên agent (mặc định 1200)")
    args = ap.parse_args()
    ag = AGENTS[args.agent]
    args.model = args.model or ag["model"]
    from flow import orchestrate as _orc               # timeline, nhãn task "agent" theo agent đã chọn
    _orc.BLOCK["agent"], _orc.LABEL["agent"] = ag["block"], ag["label"]

    prj = Project(args.project)
    soc = bool(prj.cfg["soc"]["framework"])
    cfg, scope, tag = prj.cfg, Scope(prj), f"[agent {prj.name}]"
    work = Path(args.work_dir)
    base_dir = Path(args.baseline) if args.baseline else latest_baseline(prj, work)
    if not base_dir or not (base_dir / "results" / "baseline.json").is_file():
        raise SystemExit("LỖI: không thấy baseline OK: chạy baseline trước hoặc chỉ --baseline")
    base_rep = json.loads((base_dir / "results" / "baseline.json").read_text())
    if base_rep.get("cfg") is None:
        raise SystemExit(f"LỖI: {base_dir} là baseline của bản flow cũ (trước flow/): chạy lại baseline")
    integ = cfg["agent"]["integrate"] if soc else None
    # Đo ASIC nhanh trong bước integrate (17/12/2026): synth → place + quick.tcl, khi project có bước asic.
    quick = bool(integ) and integ.get("asic_quick", True) and "asic" in prj.steps
    default = (["integrate"] if integ else []) + [x for x in prj.steps if x != "gen"]
    steps = [s.strip() for s in (args.steps or ",".join(default)).split(",") if s.strip()]
    if any(s not in ("sim", "fpga", "asic", "integrate") or (s != "integrate" and s not in prj.steps) for s in steps):
        raise SystemExit(f"LỖI: --steps {steps}: agent chạy integrate, sim, fpga, asic trong các bước của project "
                         f"({prj.steps})")
    if "integrate" in steps and (not integ or steps[0] != "integrate" or "fpga" not in prj.steps):
        raise SystemExit("LỖI: bước integrate cần agent.integrate, bước fpga trong steps của project, và phải chạy đầu tiên")
    if soc:
        # RTL do gen sinh: cfg của các task lấy danh sách RTL của baseline. Khai báo SoC/Sim/FPGA/ASIC phải như lúc chạy
        # baseline (cây nguồn của agent là cây baseline, nên config.mk, testbench... là bản của baseline).
        cur = json.loads(json.dumps({k: cfg[k] for k in ("dut", "clocks", "soc", "sim", "fpga", "asic")}, default=str))
        old = {k: base_rep["cfg"].get(k) for k in cur}
        # Khoá flow thêm sau lần baseline (baseline cũ không ghi) mà project để mặc định thì không phải thay đổi thật
        # (09/12/2026: fpga.board_dir làm agent đòi chạy lại baseline litex-soc-mini dù thiết kế không đổi).
        defaults = json.loads(json.dumps(DEFAULTS, default=str))
        for k in cur:
            if isinstance(cur[k], dict) and isinstance(old[k], dict):
                cur[k] = {kk: v for kk, v in cur[k].items()
                          if kk in old[k] or v != (defaults.get(k) or {}).get(kk, object())}
        # Khoá giới hạn thời gian (*timeout_s) không đổi kết quả của lần đã xong, chỉ đổi lúc dừng: không bắt chạy lại
        # baseline (10/12/2026: litex-soc-mini nâng sim.gls_timeout_s vì GLS FPGA của firmware agent quá 600 s).
        for k in cur:
            for d in (cur[k], old[k]):
                if isinstance(d, dict):
                    for kk in [kk for kk in d if kk.endswith("timeout_s")]:
                        del d[kk]
        diff_keys = [k for k in cur if cur[k] != old[k]]
        if diff_keys:
            raise SystemExit(f"LỖI: project.yaml khác lúc chạy baseline {base_dir} ở mục {diff_keys}: chạy lại baseline")
        cfg = {**cfg, "rtl": list(base_rep["cfg"]["rtl"]), "include_dirs": list(base_rep["cfg"].get("include_dirs", []))}
        if cfg["agent"]["integrate"] and cfg["soc"]["ext"]:
            # Project đã gắn IP (lần 4): cây baseline phải chạy đúng các file cố định hiện tại (harness, vector, RTL IP).
            stale = [rel for rel, src in prj.integrate_files().items()
                     if not (base_dir / rel).is_file() or (base_dir / rel).read_bytes() != src.read_bytes()]
            if stale:
                raise SystemExit(f"LỖI: baseline {base_dir} chạy bản khác của {', '.join(stale)} (soc/integrate/): chạy "
                                 "lại baseline")
    run_dir = prj.run_root(work) / args.run_id
    if run_dir.exists():
        raise SystemExit(f"LỖI: {run_dir} đã có, chọn --run-id khác")
    (run_dir / "results").mkdir(parents=True)

    ray.init(address="auto", ignore_reinit_error=True)
    check_cluster([x for x in steps if x != "integrate"] + (["gen"] if soc else [])
                  + (["sim", "fpga"] if "integrate" in steps else [])
                  + (["asic"] if quick and "integrate" in steps else []), [(ag["res"], ag["block"])])
    start_collector(log_dir=str(run_dir / "profile"))

    base_m = base_metrics(base_rep)
    params = dict(base_rep["params"])
    if soc:
        params["gen"] = base_rep["steps"].get("gen_soc", {})
        params["cycles"] = base_rep["steps"].get("sim_run", {}).get("cycles")
    pf, priority = cfg["agent"].get("perf"), cfg["agent"].get("priority")
    params["perf_ref"] = base_m["sim"].get(f"x_{pf['metric']}") if pf else None
    if integ:
        # Mốc của bước integrate: số FPGA của baseline + số liệu riêng của Sim; ip: baseline đã gắn IP chưa (soc.ext).
        base_m["integrate"] = {**base_m["fpga"], **{k: v for k, v in base_m["sim"].items() if k.startswith("x_")},
                               "ip": bool((base_rep["cfg"].get("soc") or {}).get("ext"))}
    report = {"project": prj.name, "group": prj.group, "demo": prj.name, "dut": prj.dut, "phase": "agent",
              "run_id": args.run_id, "run_dir": str(run_dir), "cfg": cfg, "baseline": str(base_dir), "steps": steps,
              "agent": args.agent, "agent_label": ag["label"], "agent_block": ag["block"],
              "model": args.model, "effort": args.effort, "priority": priority, "perf": pf, "rounds": [], "result": {},
              "base_metrics": base_m,
              "stopped": None, "t0": time.time()}
    write = lambda final=False: ST.write(report, final)
    R = Runner(report, write, task_logger(tag))
    print(f"{tag} run_dir = {run_dir}\n{tag} baseline = {base_dir}", flush=True)
    write()
    print(f"{tag} trạng thái: {run_dir / 'status.html'}", flush=True)

    # Nguồn của vòng đầu: cây của project (cùng RTL với baseline, kiểm bằng sha256), chuẩn bị như baseline (clock.xdc,
    # sources.f, synth_opts.tcl theo params["fpga"]; cây project để clock mặc định nên không dùng thẳng được).
    best_src = run_dir / "source"
    if soc:
        # Project SoC: cây của baseline (rtl/ do gen sinh, file flow sinh, clock.xdc/synth_opts.tcl đã chuẩn bị).
        scope.copy_tree(base_dir, best_src)
        if scope.knobs and not (best_src / KNOBS).is_file():
            (best_src / KNOBS).write_text(json.dumps({k: cfg["soc"][k] for k in scope.knobs}, indent=2) + "\n")
    else:
        if sha256(sorted((prj.dir / "rtl").glob("*.v"))) != base_rep.get("rtl_sha256"):
            raise SystemExit(f"LỖI: rtl/ của project khác rtl/ của baseline {base_dir}: chạy lại baseline")
        prj.copy_sources(best_src)
        if params.get("fpga"):
            f = params["fpga"]
            prj.prepare_fpga(best_src, f["period_ns"], f["variant"], f.get("opts"))
    best_cfg = cfg
    for step in steps:
        best_m = dict(base_m[step])
        step_best_src, step_best_dir, step_cfg = best_src, base_dir, best_cfg
        if step == "integrate":
            # soc.ext và mẫu pass của harness: các bước sau đo bản có IP với cùng cfg này.
            pats = list(step_cfg["sim"]["pass_patterns"] or [])
            step_cfg = {**step_cfg, "soc": {**step_cfg["soc"], "ext": integ["ext"]},
                        "sim": {**step_cfg["sim"], "pass_patterns": pats + [x for x in integ["pass_patterns"]
                                                                            if x not in pats]}}
        report["result"][step] = {"baseline": base_m[step], "best": best_m, "best_dir": str(step_best_dir)}
        if soc and step not in ("sim", "integrate") and hw_sha(best_src, step == "fpga") != hw_sha(base_dir, step == "fpga"):
            # Firmware/knobs đã nhận ở bước trước: ROM/RTL khác baseline, đo lại bản tốt nhất làm mốc của bước này.
            name = f"{step}-r0"
            cand = run_dir / name
            scope.copy_tree(best_src, cand)
            rnd = {"step": step, "round": name, "dir": str(cand), "state": "measure", "accepted": False,
                   "reference": True, "changed": []}
            report["rounds"].append(rnd)
            print(f"{tag} {name}: RTL/ROM khác baseline (đã nhận ở bước trước), đo lại làm mốc ...", flush=True)
            m = measure(R, step, cand, step_cfg, prj, params, name)
            rnd.update(measure=m, state="done")
            if not m["ok"]:
                rnd["verdict"] = f"reference: gate failed at {m['failed_at']}"
                rnd["gate_fail_tail"] = m["sub"].get(m["failed_at"], {}).get("log_tail", "")[-1500:]
                report["stopped"] = f"{name}: {rnd['verdict']}"
                print(f"{tag} {name}: DỪNG ({rnd['verdict']})", flush=True)
                write()
                break
            best_m, step_best_dir = m["metrics"], cand
            why = "new ROM/RTL" if hw_sha(best_src) != hw_sha(base_dir) else "new firmware: SAIF power depends on it"
            rnd["verdict"] = f"reference: the best version so far, re-measured ({why}); later rounds must beat it"
            report["result"][step] = {"baseline": base_m[step], "best": best_m, "best_dir": str(step_best_dir)}
            slim(cand, prj, keep_outputs=True)
            write()
        if step == "integrate" and quick and best_m.get("ip"):
            # Bản tốt nhất đã có IP (lần 4): đo ASIC nhanh của nó làm mốc cho các vòng integrate (baseline chỉ có số sau
            # finish, không so được với số sau place).
            name = "integrate-r0"
            cand = run_dir / name
            scope.copy_tree(step_best_src, cand)
            rnd = {"step": step, "round": name, "dir": str(cand), "state": "measure", "accepted": False,
                   "reference": True, "changed": []}
            report["rounds"].append(rnd)
            print(f"{tag} {name}: đo ASIC nhanh (sau place) của bản tốt nhất làm mốc ...", flush=True)
            q = asic_quick(R, cand, step_cfg, name)
            rnd.update(measure={"ok": q.get("ok"), "failed_at": None if q.get("ok") else "asic_quick",
                                "metrics": {k: q.get(k) for k in QA_KEYS}, "sub": {"asic_quick": q}}, state="done")
            if not q.get("ok"):
                rnd["verdict"] = "reference: gate failed at asic_quick"
                rnd["gate_fail_tail"] = (q.get("log_tail") or "")[-1500:]
                report["stopped"] = f"{name}: {rnd['verdict']}"
                print(f"{tag} {name}: DỪNG ({rnd['verdict']})", flush=True)
                write()
                break
            best_m.update({k: q.get(k) for k in QA_KEYS})
            if step_best_dir == base_dir:              # mốc là chính cây baseline: cột Baseline cũng có số sau place
                base_m[step].update({k: q.get(k) for k in QA_KEYS})
            rnd["verdict"] = ("reference: ASIC area and power after place of the best version; later rounds are judged "
                              "on them too")
            report["result"][step] = {"baseline": base_m[step], "best": best_m, "best_dir": str(step_best_dir)}
            slim(cand, prj, keep_outputs=False)
            write()
        for k in range(1, args.rounds + 1):
            name = f"{step}-r{k}"
            cand = run_dir / name
            scope.copy_tree(step_best_src, cand)
            if step == "integrate":
                scope.put_fixed(cand)
            before = scope.snapshot(cand)
            write_context(step, prj, cand, step_best_dir, best_m, base_m[step],
                          [r for r in report["rounds"] if r["step"] == step])
            prompt = build_prompt(step, prj, params)
            (cand / "agent" / "TASK.md").write_text(prompt)
            rnd = {"step": step, "round": name, "dir": str(cand), "state": "agent", "accepted": False}
            report["rounds"].append(rnd)
            print(f"{tag} {name}: agent đang đánh giá ...", flush=True)
            if args.agent == "antigravity":
                ref = agent_session_agy.chia_remote(str(cand), prompt, args.model, args.agent_timeout, prj.name)
            else:
                ref = agent_session.chia_remote(str(cand), prompt, args.model, args.effort, args.max_turns,
                                                args.agent_timeout, prj.name)
            s = R.run("agent", ref, name)
            (cand / "agent" / "summary.md").write_text(s.get("summary", ""))
            kept, dropped = scope.enforce(step, cand, before)
            rnd.update({"agent_seconds": s.get("seconds"), "agent_error": s.get("error"),
                        "summary": s.get("summary", ""), "changed": kept, "reverted": dropped})
            print(f"{tag} {name}: agent {s.get('seconds') or 0:.0f}s @ {s.get('host')}, đổi {kept or 'không'}"
                  + (f", hoàn lại {dropped}" if dropped else "") + (f", LỖI {s['error']}" if s.get("error") else ""),
                  flush=True)
            if (s.get("error") or "").startswith(("rate_limit", "auth", "setup")):
                report["stopped"] = f"{name}: {s['error']}"
                rnd["state"] = "done"
                break
            if not kept:
                rnd.update(verdict=NO_CHANGE, state="done")
                slim(cand, prj, keep_outputs=False)
                write()
                print(f"{tag} {name}: agent không đổi gì, xong bước {step}", flush=True)
                break
            (cand / "agent" / "changes.diff").write_text(diff(cand, before, kept))
            bad = scope.violations(step, cand, before)
            if bad:
                rnd.update(verdict="rule violation: " + "; ".join(bad), state="done")
                print(f"{tag} {name}: LOẠI ({rnd['verdict']})", flush=True)
                slim(cand, prj, keep_outputs=False)
                write()
                continue
            rnd["state"] = "measure"
            if step == "integrate":
                # Công suất SAIF của bước integrate chạy chính firmware của vòng (driver là một phần của thiết kế); từ đó
                # bản được nhận giữ soc/power_fw này làm tải cố định cho các bước sau.
                fwd = cand / scope.fw
                shutil.rmtree(cand / "soc" / "power_fw", ignore_errors=True)
                shutil.copytree(fwd, cand / "soc" / "power_fw", ignore=shutil.ignore_patterns(*BUILD_NAMES))
            regen = soc and (step in ("sim", "integrate") or KNOBS in kept)
            m = measure(R, "fpga" if step == "integrate" else step, cand, step_cfg, prj, params, name, regen)
            rnd["measure"] = m
            run = m["sub"].get("sim_run") or {}
            if step == "integrate":
                m["metrics"].update({k: v for k, v in run.items() if k.startswith("x_")})
                hit, tot = ip_line_cov(cand, integ["ip_rtl"])
                m["metrics"].update(ip=True, ip_line=hit, ip_line_total=tot)
                need = float(integ.get("ip_min_line_pct", 80))
                if run.get("ok") and (not tot or 100 * hit / tot < need):
                    m["ok"], m["failed_at"] = False, "sim_run"
                    run["log_tail"] = (f"IP RTL not exercised: line coverage of {', '.join(integ['ip_rtl'])} {hit}/{tot}"
                                       f" < {need:g} % (agent.integrate.ip_min_line_pct)\n" + run.get("log_tail", ""))
            why_perf = perf_gate(prj.cfg, m, params.get("perf_ref")) if m["ok"] else None
            if why_perf:
                m["ok"], m["failed_at"] = False, "sim_run"
                run["log_tail"] = why_perf + "\n" + run.get("log_tail", "")
            if step == "integrate" and quick and m["ok"]:
                q = asic_quick(R, cand, {**step_cfg, "rtl": m["rtl"], "include_dirs": m["include_dirs"]}, name)
                m["sub"]["asic_quick"] = {kk: vv for kk, vv in q.items() if kk != "metrics_json"}
                m["metrics"].update({kk: q.get(kk) for kk in QA_KEYS})
                if not q.get("ok"):
                    m["ok"], m["failed_at"] = False, "asic_quick"
            lim = fw_cycle_limit(prj.cfg, params) if step == "sim" else None
            cyc = _int(m["sub"].get("sim_run", {}).get("cycles"))
            if m["ok"] and lim and cyc and cyc > lim:      # firmware dài: GLS FPGA/ASIC chậm theo
                m["ok"], m["failed_at"] = False, "sim_run"
                m["sub"]["sim_run"]["log_tail"] = (
                    f"firmware too long: {cyc} cycles > limit {lim} (agent.fw_cycles_ratio x baseline "
                    f"{params.get('cycles')}); remove bus-timeout waits and long loops\n"
                    + m["sub"]["sim_run"].get("log_tail", ""))
            if not m["ok"]:
                rnd["verdict"] = f"gate failed at {m['failed_at']}"
                tail = m["sub"].get(m["failed_at"], {}).get("log_tail", "")
                (cand / "agent" / "gate_fail.txt").write_text(tail)
                rnd["gate_fail_tail"] = fail_excerpt(tail)
            else:
                if step == "integrate" and not best_m.get("ip"):
                    ok, why = True, ("first working integration of the IP (gate passed: firmware check, IP line coverage "
                                     f"{m['metrics']['ip_line']}/{m['metrics']['ip_line_total']}, FPGA sign-off, GLS)")
                else:
                    ok, why = judge(step, best_m, m["metrics"], prj.cfg["agent"]["tradeoff"],
                                    priority if step != "sim" else None)
                rnd["accepted"], rnd["verdict"] = ok, why
                if ok:
                    best_m, step_best_src, step_best_dir = m["metrics"], cand, cand
                    step_cfg = {**step_cfg, "rtl": m["rtl"], "include_dirs": m["include_dirs"]}
                    if step == "integrate" and _int(run.get("cycles")):
                        params["cycles"] = _int(run.get("cycles"))   # mốc fw_cycles_ratio của vòng Sim sau: bản có IP
                    if pf and params.get("perf_ref") is None and run.get(f"x_{pf['metric']}") is not None:
                        params["perf_ref"] = run[f"x_{pf['metric']}"]      # mốc hiệu năng: bản ghép đầu tiên
                    report["result"][step] = {"baseline": base_m[step], "best": best_m, "best_dir": str(step_best_dir)}
            rnd["state"] = "done"
            print(f"{tag} {name}: {'NHẬN' if rnd['accepted'] else 'LOẠI'} ({rnd['verdict']})", flush=True)
            write()
            slim(cand, prj, keep_outputs=rnd["accepted"])
        report["result"][step] = {"baseline": base_m[step], "best": best_m, "best_dir": str(step_best_dir)}
        report.setdefault("done_steps", []).append(step)
        write()
        best_src, best_cfg = step_best_src, step_cfg
        if report["stopped"]:
            break

    finish_profile(run_dir, report)
    (run_dir / "results" / "agent.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str))
    (run_dir / "results" / "compare.md").write_text(compare_md(report))
    write(True)
    print(f"{tag} so sánh: {run_dir / 'results' / 'compare.md'}", flush=True)
    if report.get("profile"):
        print(f"{tag} timeline CHIA: {report['profile']}", flush=True)
    acc = [r["round"] for r in report["rounds"] if r["accepted"]]
    print(f"KẾT QUẢ: {'DỪNG ' + report['stopped'] if report['stopped'] else 'OK'}; vòng được nhận: {acc or 'không có'}",
          flush=True)
    raise SystemExit(1 if report["stopped"] else 0)


if __name__ == "__main__":
    main()
