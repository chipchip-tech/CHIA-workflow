// build_guides.js - 4 deck báo cáo cho thầy hướng dẫn (tiếng Anh), nền trắng, Times New Roman, thang xám:
//   guides/0_Setup.pptx  cách đã setup CHIA (máy thật) + kế hoạch worker remote/cloud
//   guides/1_Sim.pptx, 2_FPGA.pptx, 3_ASIC.pptx  từng bước của demo ALU, ví dụ NoCG/CG
// Quy ước (phỏng vấn 23/11/2026): không dùng speaker notes, mọi thứ trình bày nằm trên slide; chữ ≥ 14 pt;
// mỗi slide một dòng kết luận đậm ở cuối; mỗi bước một dòng lệnh chính; chỉ giữ vài tên file quan trọng.
// Chạy: xem report/REPORT.md mục "Build" (cài pptxgenjs, build, fix_pptx.py, validate, render).
// Số liệu lấy từ REPORT.md và docs/demo-task.md (chạy thật 20–21/11/2026).
const pptxgen = require("pptxgenjs");
const path = require("path");
const OUT = process.argv[2] || path.join(__dirname, "..", "guides");
const IMG = path.join(__dirname, "..", "img") + "/";
// Style "Paper and Instruments" (theo Impeccable, chốt 28/11/2026): giấy trắng, mực đen, Calibri; mono chỉ cho lệnh/log/đường dẫn.
// Màu có nghĩa: vàng đậm = bước hiện tại (không làm màu chữ), xanh patina = xong / kết quả nhận, đỏ son = lỗi.
const F = "Calibri", M = "Courier New";
const K = { black: "111111", ink: "1F1F1F", mute: "5E5E5E", cap: "7A7A7A", line: "E3E3E3", edge: "8C8C8C", head: "FFFFFF",
  soft: "F0F0F0", grid: "E3E3E3", bar: "BDBDBD", patina: "1E6E6A", patinaPale: "E3F1F0", verm: "B33A1E", gold: "C98F00", goldEdge: "7A5600" };
const FS = 14; // cỡ chữ thường; nhỏ nhất 12 pt (bảng, lệnh, log)

function deck(name, titleText) {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE";
  pres.title = titleText;
  pres.theme = { headFontFace: F, bodyFontFace: F };
  let n = 0;
  const T = (s, t, o) => s.addText(t, Object.assign({ fontFace: F, color: K.ink, margin: 0, isTextBox: true }, o));
  const H = {
    pres,
    slide(t) {
      const s = pres.addSlide(); n += 1;
      s.background = { color: "FFFFFF" };
      if (t) T(s, t, { x: 0.85, y: 0.5, w: 8.4, h: 0.75, fontSize: 30, bold: true, color: K.black, fit: "shrink" });
      T(s, name, { x: 0.85, y: 7.0, w: 6, h: 0.3, fontSize: 10, color: K.cap });
      T(s, String(n), { x: 12.2, y: 7.0, w: 0.5, h: 0.3, fontSize: 10, color: K.cap, align: "right" });
      return s;
    },
    // nhãn mục: mono, chữ hoa, giãn chữ
    head(s, t, x, y, w, color) {
      T(s, t.toUpperCase(), { x, y, w, h: 0.3, fontFace: M, fontSize: 12, bold: true, charSpacing: 2, color: color || K.mute });
    },
    dot(s, x, y, color) {
      s.addShape(pres.shapes.OVAL, { x, y, w: 0.13, h: 0.13, fill: { color }, line: { color } });
    },
    bullets(s, items, o) {
      const runs = items.map((it, i) => ({ text: it, options: { bullet: { indent: 14 }, paraSpaceAfter: 5, color: K.ink, breakLine: i < items.length - 1 } }));
      T(s, runs, { fontSize: o.fs || 15, valign: "top", x: o.x, y: o.y, w: o.w, h: o.h });
    },
    para(s, t, o) {
      T(s, t, { fontSize: o.fs || 15, color: o.color || K.ink, valign: o.valign || "top", x: o.x, y: o.y, w: o.w, h: o.h, italic: !!o.italic, bold: !!o.bold, align: o.align });
    },
    // dòng kết luận đậm cuối slide (không mũi tên, không gạch)
    msg(s, t) {
      T(s, t, { x: 0.85, y: 6.25, w: 11.65, h: 0.5, fontSize: 17, bold: true, color: K.black, valign: "middle" });
    },
    // khối lệnh: nền xám nhạt, mono; t là chuỗi hoặc mảng dòng
    cmd(s, t, x, y, w, fs) {
      const lines = Array.isArray(t) ? t : [t];
      const f = fs || 13, h = 0.14 + lines.length * f / 50;
      s.addText(lines.map((l, i) => ({ text: l, options: { breakLine: i < lines.length - 1 } })), {
        shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.06, x, y, w, h, fontFace: M, fontSize: f, color: K.black,
        fill: { color: K.soft }, line: { color: K.line, width: 0.75 }, valign: "middle", margin: [4, 12, 4, 12] });
      return y + h;
    },
    result(s, t, x, y, w, h, label) {
      s.addText([{ text: (label || "Result") + "  ", options: { bold: true, color: K.patina } }, { text: t, options: { color: K.ink } }],
        { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.08, x, y, w, h: h || 0.5, fontFace: F, fontSize: FS, valign: "middle", margin: [4, 10, 4, 10], fill: { color: K.patinaPale }, line: { color: K.patinaPale } });
    },
    caption(s, t, x, y, w, h) {
      T(s, t, { x, y, w, h: h || 0.32, fontSize: 13, color: K.mute });
    },
    // trích nguyên văn log thật
    evidence(s, src, lines, x, y, w) {
      const h = 0.2 + 0.24 * lines.length;
      H.head(s, "From " + src, x, y, w);
      s.addText(lines.map((l, i) => ({ text: l, options: { breakLine: i < lines.length - 1 } })),
        { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.06, x, y: y + 0.34, w, h, fontFace: M, fontSize: 12, color: K.black,
          fill: { color: K.soft }, line: { color: K.line, width: 0.75 }, valign: "middle", margin: [3, 10, 3, 10] });
    },
    box(s, a, b, x, y, w, h, dark, fs) {
      fs = fs || FS;
      const parts = [{ text: a, options: { bold: true, fontSize: fs, breakLine: !!b } }];
      if (b) parts.push({ text: b, options: { fontSize: 13, color: dark ? "E6E6E6" : K.mute } });
      s.addText(parts, { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.08, x, y, w, h, fontFace: F, align: "center", valign: "middle",
        color: dark ? "FFFFFF" : K.black, fill: { color: dark ? K.ink : "FFFFFF" }, line: { color: dark ? K.ink : K.edge, width: 0.75 }, margin: 3 });
    },
    frame(s, x, y, w, h) {
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { rectRadius: 0.1, x, y, w, h, fill: { color: K.soft }, line: { color: K.line, width: 0.75 } });
    },
    // nhãn trạng thái lặng (vd PLAN · NOT TESTED)
    tag(s, t, x, y) {
      s.addText(t, { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.04, x: x || 9.9, y: y || 0.62, w: 2.6, h: 0.36, fontFace: M, fontSize: 12, bold: true,
        charSpacing: 1, align: "center", valign: "middle", color: K.mute, fill: { color: K.soft }, line: { color: K.soft }, margin: 2 });
    },
    arrow(s, x1, y1, x2, y2) {
      const o = { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1), line: { color: K.edge, width: 1.25, endArrowType: "triangle" } };
      if (x2 < x1) o.flipH = true;
      if (y2 < y1) o.flipV = true;
      s.addShape(pres.shapes.LINE, o);
    },
    // bảng: chỉ kẻ ngang mảnh; o.mono: cột dùng font mono
    table(s, rows, o) {
      const hdr = !o.noHeader;
      const data = rows.map((r, i) => r.map((c, j) => ({ text: String(c), options: {
        bold: (i === 0 && hdr) || (o.boldFirstCol && j === 0), color: i === 0 && hdr ? K.mute : K.ink,
        fontFace: ((o.monoCols || []).includes(j) && (i > 0 || !hdr)) ? M : F,
        border: [{ type: "none" }, { type: "none" }, { type: "solid", pt: 0.75, color: K.line }, { type: "none" }] } })));
      s.addTable(data, { fontFace: F, fontSize: o.fs || FS, color: K.ink, margin: [3, 6, 3, 0], valign: "middle", autoPage: false,
        x: o.x, y: o.y, w: o.w, colW: o.colW, rowH: o.rowH });
    },
    hflow(s, items, y, h, o) {
      o = o || {};
      const x0 = o.x || 0.85, W = o.w || 11.65, g = o.g || 0.35;
      const w = (W - (items.length - 1) * g) / items.length;
      items.forEach(([a, b], i) => {
        const x = x0 + i * (w + g);
        H.box(s, a, b, x, y, w, h, (o.dark || []).includes(i), o.fs);
        if (i < items.length - 1) H.arrow(s, x + w, y + h / 2, x + w + g, y + h / 2);
      });
    },
    flow(s, cur, y) {
      const st = [["Sim", "Verilator"], ["FPGA", "Vivado 2025.1"], ["ASIC", "Yosys + OpenROAD"]];
      st.forEach(([a, b], i) => {
        const x = 0.85 + i * 3.3;
        H.box(s, a, b, x, y, 2.4, 0.8, a === cur);
        if (i < 2) H.arrow(s, x + 2.4, y + 0.4, x + 3.3, y + 0.4);
      });
      H.caption(s, "each step starts only after the gate of the previous one passes", 10.15, y + 0.05, 2.35, 0.75);
    },
    // dải tiến độ: chấm + số; bước hiện tại chấm vàng
    progress(s, n, total) {
      const sp = total > 7 ? 0.36 : 0.5, x0 = 12.5 - total * sp;
      for (let i = 0; i < total; i++) {
        const x = x0 + i * sp, cur = i + 1 === n;
        s.addShape(pres.shapes.OVAL, { x: x + sp / 2 - 0.08, y: 0.6, w: 0.16, h: 0.16, fill: { color: cur ? K.gold : K.line }, line: { color: cur ? K.goldEdge : K.line, width: 0.5 } });
        T(s, String(i + 1), { x, y: 0.82, w: sp, h: 0.26, fontFace: M, fontSize: 12, bold: cur, align: "center", color: cur ? K.black : K.cap });
      }
    },
    // slide một bước: Where, lệnh (cả bề ngang), What it does | Done when, tuỳ chọn Other distros / Output, If it fails
    step(o) {
      const s = H.slide(o.title);
      H.progress(s, o.n, o.total);
      const L = 0.85, W = 11.65, LW = 6.85, R = 8.2, RW = 4.3;
      H.head(s, "Where", L, 1.47, 1.2);
      T(s, o.where, { x: L + 1.05, y: 1.42, w: W - 1.05, h: 0.36, fontSize: 15 });
      let y = H.cmd(s, o.cmds, L, 1.9, W, o.cmdFs) + 0.32;
      const top = y;
      H.head(s, "What it does", L, y, LW);
      H.bullets(s, o.does, { x: L, y: y + 0.36, w: LW, h: 1.5, fs: 14 });
      // Done when
      const dh = 0.62 + 0.24 * o.done.log.length + (o.done.log.length === 0 && o.done.say.length > 45 ? 0.24 : 0);
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: R, y: top - 0.05, w: RW, h: dh, rectRadius: 0.08, fill: { color: K.patinaPale }, line: { color: K.patinaPale } });
      H.dot(s, R + 0.18, top + 0.1, K.patina);
      H.head(s, "Done when", R + 0.4, top + 0.02, 3, K.patina);
      const dl = [{ text: o.done.say, options: { fontFace: F, fontSize: 14, color: K.ink, breakLine: o.done.log.length > 0 } }];
      o.done.log.forEach((l, i) => dl.push({ text: l, options: { fontFace: M, fontSize: 12, color: K.black, breakLine: i < o.done.log.length - 1 } }));
      T(s, dl, { x: R + 0.18, y: top + 0.32, w: RW - 0.3, h: dh - 0.42, valign: "top" });
      let ry = top - 0.05 + dh + 0.25;
      if (o.alt) {
        H.head(s, o.altLabel || "Other distros · not tested", R, ry, RW);
        H.table(s, o.alt, { x: R, y: ry + 0.32, w: RW, colW: [1.0, RW - 1.0], noHeader: true, boldFirstCol: true, monoCols: [1], fs: 12 });
      } else if (o.out) {
        H.head(s, "Output", R, ry, RW);
        T(s, o.out.map((l, i) => ({ text: l, options: { breakLine: i < o.out.length - 1 } })), { x: R, y: ry + 0.34, w: RW, h: 0.24 * o.out.length + 0.1, fontFace: M, fontSize: 12, valign: "top" });
      }
      if (o.fails) {
        const fy = 6.62 - 0.31 * o.fails.length;
        H.dot(s, L, fy - 0.36, K.verm);
        H.head(s, "If it fails", L + 0.22, fy - 0.44, 4, K.verm);
        H.table(s, o.fails, { x: L, y: fy - 0.1, w: W, colW: [4.3, W - 4.3], noHeader: true, boldFirstCol: true, fs: 12 });
      }
      return s;
    },
    // vòng agent: chung cho 3 deck
    loop(s, y, edit, rule) {
      const g = 0.28, w = (11.65 - 5 * g) / 6;
      const st = [["1. Copy", "best version"], ["2. Claude edits", edit], ["3. CHIA reverts", "out-of-scope edits"],
                  ["4. Re-measure", "real tool"], ["5. Gate", "pass / fail"], ["6. Compare", rule]];
      st.forEach(([a, b], i) => {
        const x = 0.85 + i * (w + g);
        H.box(s, a, b, x, y, w, 1.1, i === 1);
        if (i < st.length - 1) H.arrow(s, x + w, y + 0.55, x + w + g, y + 0.55);
      });
    },
    // biểu đồ cột: xám + một màu nhấn (patina)
    bars(s, series, o) {
      s.addChart(pres.charts.BAR, series, {
        x: o.x, y: o.y, w: o.w, h: o.h, barDir: o.dir || "col", barGrouping: "clustered", barGapWidthPct: 70,
        chartColors: o.colors || [K.bar, K.patina], showTitle: !!o.title, title: o.title, titleFontFace: F, titleFontSize: 14, titleColor: K.mute,
        showValue: true, dataLabelPosition: o.labelPos || "outEnd", dataLabelFontFace: F, dataLabelFontSize: 13, dataLabelColor: K.black,
        dataLabelFormatCode: o.fmt || "General",
        catAxisLabelFontFace: F, catAxisLabelFontSize: FS, catAxisLabelColor: K.ink, catAxisLineShow: true, catAxisLineColor: K.edge,
        valAxisHidden: true, catAxisHidden: !!o.noCat, valGridLine: { style: "none" }, catGridLine: { style: "none" },
        valAxisMinVal: o.min, valAxisMaxVal: o.max,
        showLegend: !!o.legend, legendPos: "b", legendFontFace: F, legendFontSize: 13, legendColor: K.ink,
      });
    },
    legend(s, x, y) {
      [["NoCG", K.bar], ["CG", K.patina]].forEach(([t, c], i) => {
        s.addShape(pres.shapes.RECTANGLE, { x: x + i * 1.5, y: y + 0.08, w: 0.22, h: 0.22, fill: { color: c }, line: { color: c } });
        T(s, t, { x: x + i * 1.5 + 0.32, y, w: 1.0, h: 0.38, fontSize: FS, valign: "middle" });
      });
    },
    // bìa: không eyebrow; tiêu đề + phụ đề + người trình bày
    cover(kicker, t1, t2, sub, series) {
      const s = pres.addSlide(); n += 1;
      s.background = { color: "FFFFFF" };
      T(s, [{ text: t1, options: { breakLine: true } }, { text: t2 }], { x: 0.85, y: 1.9, w: 11.6, h: 1.6, fontSize: 36, bold: true, color: K.black, valign: "bottom" });
      T(s, sub, { x: 0.85, y: 3.65, w: 11.6, h: 0.45, fontSize: 18, color: K.mute });
      s.addShape(pres.shapes.OVAL, { x: 0.85, y: 4.55, w: 0.16, h: 0.16, fill: { color: K.gold }, line: { color: K.goldEdge, width: 0.5 } });
      T(s, [{ text: "Advisor: MSc. Phạm Thế Hùng", options: { breakLine: true } }, { text: "Student: Phan Thành Nhân" }],
        { x: 0.85, y: 4.85, w: 6, h: 0.75, fontSize: 16, color: K.ink });
      T(s, kicker + "  ·  Report series: " + (series || "0 Setup, 1 Sim, 2 FPGA, 3 ASIC"), { x: 0.85, y: 6.85, w: 10, h: 0.3, fontSize: 12, color: K.cap });
      return s;
    },
    save(file) { return pres.writeFile({ fileName: path.join(OUT, file) }); },
  };
  return H;
}

// ====================================================================================
// 0. SETUP
// ====================================================================================
async function setupDeck() {
  const H = deck("Part 0 · Setup", "Part 0: Setting Up CHIA, Step by Step");
  H.cover("Part 0 · Setup", "Setting Up CHIA,", "Step by Step",
    "From a fresh Linux machine to a working cluster of tool containers; tested on Bazzite-DX");
  const TOTAL = 11;

  // Cách CHIA chạy
  {
    const s = H.slide("How CHIA Runs Work");
    H.box(s, "Head (your PC)", "Ray head · driver script", 3.9, 1.4, 5.5, 0.85, true);
    [["sim", "lint, Verilator build, ASIC GLS"], ["verilator", "run simulations"], ["vivado", "FPGA build"], ["asic", "Yosys + OpenROAD"], ["litex", "SoC builder"], ["claude", "LLM agent"]]
      .forEach(([a, b], i) => {
        const x = 0.85 + i * 1.97;
        H.box(s, a + " worker", b, x, 2.8, 1.8, 0.95, false, 13);
        H.arrow(s, 6.65, 2.25, x + 0.9, 2.8);
      });
    H.caption(s, "Each worker is one Docker container with one set of tools; here all of them run on the head machine.", 0.85, 3.9, 11.65);
    H.table(s, [["Term", "Meaning"],
      ["Worker", "Container with one tool set; it offers a resource name, e.g. vivado"],
      ["Task", "Python function marked with the resource it needs; Ray runs it on a matching worker"],
      ["Gate", "Check in the driver on a task's result; the next step starts only if it passes"]],
      { x: 0.85, y: 4.4, w: 11.65, colW: [1.6, 10.05], boldFirstCol: true });
  }

  // Ví dụ một task
  {
    const s = H.slide("Example: One Simulation Task Through CHIA");
    H.box(s, "Head: driver script", "calls the run task, waits", 0.85, 1.45, 3.2, 1.1, true);
    H.box(s, "Ray scheduler", "who offers verilator_run?", 5.05, 1.45, 3.0, 1.1);
    H.box(s, "verilator worker", "runs the simulation", 9.05, 1.45, 3.45, 1.1);
    H.box(s, "Gate in the driver", "RESULT: PASS -> next task", 0.85, 3.4, 3.2, 1.0);
    H.box(s, "Shared run folder", "binary, log, waveform", 9.05, 3.4, 3.45, 1.0);
    H.arrow(s, 4.05, 2.0, 5.05, 2.0); H.arrow(s, 8.05, 2.0, 9.05, 2.0);
    H.arrow(s, 10.775, 2.55, 10.775, 3.4); H.arrow(s, 9.05, 2.55, 4.05, 3.4);
    H.arrow(s, 2.45, 2.55, 2.45, 3.4);
    [["1", 4.3, 1.6], ["2", 8.3, 1.6], ["3", 10.9, 2.8], ["4  result via get()", 5.6, 3.05], ["5", 2.6, 2.8]].forEach(([t, x, y]) =>
      H.para(s, t, { x, y, w: t.length > 2 ? 2.6 : 0.4, h: 0.32, fs: 14, bold: true, color: K.mute }));
    H.table(s, [
      ["1", "The driver calls the run task, which needs the resource verilator_run"],
      ["2", "Ray sends the task to the container that offers it"],
      ["3", "The container runs the binary in the shared run folder and writes the log there"],
      ["4", "The result (PASS / FAIL, number of checks) comes back to the driver"],
      ["5", "The driver checks the gate; only on PASS does the next task start"]],
      { x: 0.85, y: 4.65, w: 11.65, colW: [0.5, 11.15], boldFirstCol: true, noHeader: true });
  }

  // Yêu cầu
  {
    const s = H.slide("Before You Start: Prerequisites");
    H.head(s, "Machine", 0.85, 1.45, 5.6);
    H.table(s, [["CPU", "x86_64; tested with 20 cores"], ["RAM", "32 GB recommended; 23 GB worked"], ["Disk", "≥ 150 GB free for images and tools"],
      ["OS", "Linux with systemd; tested on Bazzite-DX (Fedora Atomic)"], ["Network", "access to GitHub, conda-forge, ghcr.io"], ["~/tools", "may sit on an external drive, mounted at ~/tools"]],
      { x: 0.85, y: 1.8, w: 5.6, colW: [1.2, 4.4], noHeader: true, boldFirstCol: true });
    H.head(s, "Installed by hand", 6.9, 1.45, 5.6);
    H.table(s, [["Vivado 2025.1", "AMD installer, AMD account; step 9; only for FPGA"],
      ["Claude Code", "logged in once on the host; step 10; only for the agent"], ["git, rsync, curl", "from the distro"]],
      { x: 6.9, y: 1.8, w: 5.6, colW: [1.6, 4.0], noHeader: true, boldFirstCol: true });
    H.head(s, "Versions that must match", 0.85, 4.35, 11.65);
    H.table(s, [["Python 3.10.19", "Ray 2.54.0", "chialoops 2.0.1", "LiteX 2026.08", "Verilator 5.020", "Yosys 0.68 + ORFS"]],
      { x: 0.85, y: 4.7, w: 11.65, colW: [1.95, 1.75, 1.95, 2.0, 1.9, 2.1], noHeader: true, monoCols: [0, 1, 2, 3, 4, 5], fs: 13 });
    H.msg(s, "Ray checks Python down to the patch level: the head must run 3.10.19, the same as every worker image.");
  }

  // Lộ trình
  {
    const s = H.slide("The Eleven Steps");
    H.table(s, [["Step", "What", "Time", "Done when"],
      ["1", "Docker without sudo", "10 min", "docker run hello-world works"],
      ["2", "SSH to itself, linger", "5 min", "passwordless ssh to own IP"],
      ["3", "conda env + CHIA", "10 min", "Python 3.10.19, ray 2.54.0"],
      ["4", "Clone repo, check host", "2 min", "check-bazzite-env.sh passes"],
      ["5", "CHIA Hello World (optional)", "-", "Hello World (#4) ... again"],
      ["6", "Chipyard 1.15.0 (optional)", "3-6 h", "VERIFY_OK"],
      ["7", "ORFS image (ASIC tools)", "20 min", "VERIFY_OK"],
      ["8", "LiteX image + LiteX", "15-25 min", "VERIFY_OK"],
      ["9", "Vivado 2025.1", "AMD installer", "vivado v2025.1"],
      ["10", "Claude Code login", "-", "~/.claude/.claude.json exists"],
      ["11", "Bring up, smoke test, shut down", "-", "KẾT QUẢ: OK"]],
      { x: 0.85, y: 1.4, w: 11.65, colW: [0.8, 4.2, 1.8, 4.85], boldFirstCol: true, monoCols: [3], fs: 12 });
    H.caption(s, "Without Chipyard (step 6 skipped) the cluster runs with --no-chipyard: the sim block uses Verilator 5.020 from the LiteX image.", 0.85, 5.95, 11.65);
  }

  H.step({ n: 1, total: TOTAL, title: "Step 1 · Docker Without sudo",
    where: "host terminal; needs one reboot or re-login",
    cmds: ["ujust dx-group                # Bazzite-DX: adds you to the docker group", "systemctl reboot", "docker run --rm hello-world"],
    does: ["CHIA calls docker for every worker, without sudo.", "On plain Bazzite, first rebase to bazzite-dx (docs/setup-bazzite.md, part 1)."],
    done: { say: "The test container prints:", log: ["Hello from Docker!"] },
    alt: [["Ubuntu", "sudo apt install docker.io"], ["", "sudo usermod -aG docker $USER"], ["Fedora", "sudo dnf install moby-engine"], ["", "sudo usermod -aG docker $USER"]],
    fails: [["permission denied ... docker.sock", "you are not in the docker group yet: log out and in again"]] });

  H.step({ n: 2, total: TOTAL, title: "Step 2 · SSH to Itself and Linger",
    where: "host terminal",
    cmds: ["sudo systemctl enable --now sshd", "ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519 && cat ~/.ssh/id_ed25519.pub >> ~/.ssh/authorized_keys",
      "loginctl enable-linger $USER", "ssh $USER@$(hostname -I | awk '{print $1}') 'bash --login -c \"docker ps\"'"],
    does: ["chia up logs into the head over SSH, even on one machine.", "Linger keeps the Ray head alive after that SSH session closes."],
    done: { say: "The last command lists containers without asking for a password.", log: [] },
    alt: [["Ubuntu", "sudo apt install openssh-server"], ["", "sudo systemctl enable --now ssh"]],
    fails: [["worker: Failed to connect to GCS", "linger is off; run loginctl enable-linger $USER"], ["asks for a password", "key missing from ~/.ssh/authorized_keys or ssh-agent"]] });

  H.step({ n: 3, total: TOTAL, title: "Step 3 · Python Environment and CHIA",
    where: "host terminal; same on every distro",
    cmds: ["curl -LO https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-x86_64.sh",
      "bash Miniforge3-Linux-x86_64.sh -b -p ~/miniforge3 && ~/miniforge3/bin/conda init bash", "conda create -n chia_env python=3.10.19 -y",
      "conda env config vars set PYTHONNOUSERSITE=1 -n chia_env", "conda activate chia_env && pip install chialoops==2.0.1", "python -V; ray --version"],
    cmdFs: 12,
    does: ["One env for CHIA and Ray, pinned to the workers' Python.", "PYTHONNOUSERSITE stops pip from mixing in ~/.local packages."],
    done: { say: "The last command prints:", log: ["Python 3.10.19", "ray, version 2.54.0"] },
    fails: [["conda: command not found", "open a new terminal after conda init"]] });

  H.step({ n: 4, total: TOTAL, title: "Step 4 · Clone the Repo and Check the Host",
    where: "host terminal",
    cmds: ["git clone https://github.com/chipchip-tech/CHIA-workflow.git ~/CHIA-workflow", "cd ~/CHIA-workflow && scripts/check-bazzite-env.sh"],
    does: ["Puts the scripts, configs and projects at ~/CHIA-workflow; later steps assume this path.",
      "Read-only check: docker, linger, sshd, passwordless SSH, conda, chia_env, Python/Ray versions, rsync, disk."],
    done: { say: "All checks pass; a WARN about RAM is normal.", log: [] },
    fails: [["[FAIL] linger off / sshd not active", "go back to step 2"], ["[FAIL] Python must be 3.10.x", "go back to step 3"]] });

  H.step({ n: 5, total: TOTAL, title: "Step 5 · CHIA Hello World (Optional)",
    where: "host terminal, inside chia_env; only checks that CHIA runs, can be skipped",
    cmds: ["git clone --depth 1 https://github.com/ucb-bar/chia.git /tmp/chia-src && cp -r /tmp/chia-src/examples/hello-world ~/chia-hello-world",
      "cd ~/chia-hello-world && export THIS_MACHINE=$(hostname -I | awk '{print $1}')",
      "chia up ~/CHIA-workflow/configs/cluster-local.yaml -y && ray status", "chia job submit --working-dir . -- python hello-world-s1.py    # then s2, s3, s4",
      "chia down ~/CHIA-workflow/configs/cluster-local.yaml -y"], cmdFs: 12,
    does: ["Uses CHIA's own images and the free OpenCode agent; no API key.", "s2 builds RocketConfig, s4 lets the LLM edit RTL."],
    done: { say: "ray status shows 4 nodes; step 4 prints:", log: ["Hello World (#4) from instruction 1000! again"] },
    fails: [["Timeout on attempt 1/3 at step 4", "expected by the tutorial prompt; it continues"]] });

  H.step({ n: 6, total: TOTAL, title: "Step 6 · Chipyard 1.15.0 (Optional)",
    where: "host terminal; runs in a temporary container; keep the machine awake; skip it to use --no-chipyard",
    cmds: ["cd ~/CHIA-workflow && scripts/setup-chipyard.sh --verify"],
    does: ["Clones Chipyard to ~/tools/chipyard, pins tag 1.15.0, runs its 11 setup steps.", "Gives the sim block Verilator 5.022. Skipping it saves 3-6 h and tens of GB."],
    done: { say: "After several hours the script prints:", log: ["VERIFY_OK", "== Xong"] },
    out: ["~/tools/chipyard/", "  .conda-env/riscv-tools/", "  setup.log"],
    fails: [["stops at step 8-9 (FireMarshal, mount -o loop)", "skip 8-9, then rerun them with --privileged (command printed by the script)"],
      ["CondaHTTPError at step 1", "network; run the two commands the script prints"],
      ["any other step", "the script prints the command to resume from that step"]] });

  H.step({ n: 7, total: TOTAL, title: "Step 7 · ASIC Tools (ORFS Image)",
    where: "host terminal",
    cmds: ["cd ~/CHIA-workflow && docker build -t chia-orfs:latest -f docker/orfs-ray.Dockerfile docker", "scripts/setup-orfs.sh --verify"],
    does: ["Builds the asic worker image: Yosys + OpenROAD with Ray inside.", "Copies OpenROAD-flow-scripts to ~/tools and runs a small design to GDS."],
    done: { say: "The second command prints:", log: ["VERIFY_OK"] },
    out: ["~/tools/OpenROAD-flow-scripts/  (≈ 1.4 GB)"] });

  H.step({ n: 8, total: TOTAL, title: "Step 8 · LiteX",
    where: "host terminal; needs github.com and git.m-labs.hk",
    cmds: ["cd ~/CHIA-workflow && docker build -t chia-litex:latest -f docker/litex-ray.Dockerfile docker", "scripts/setup-litex.sh --verify"],
    does: ["Image chia-litex: tools only, with Verilator 5.020 and RISC-V GCC (10-20 min).", "LiteX tag 2026.08 into ~/tools/litex with its own venv (3-5 min, 1 GB)."],
    done: { say: "litex_sim reaches the BIOS prompt litex>, then:", log: ["VERIFY_OK"] },
    out: ["~/tools/litex/  (.venv, litex_frozen.py)"] });

  H.step({ n: 9, total: TOTAL, title: "Step 9 · Vivado 2025.1",
    where: "AMD installer (AMD account), Artix-7 devices, into ~/tools/Xilinx",
    cmds: ["source ~/tools/Xilinx/2025.1/Vivado/settings64.sh && vivado -version | head -1"],
    does: ["The vivado block mounts Xilinx at its real path; chia-up-blocks.py handles it.", "Installed elsewhere: set XILINX_DIR; another version: VIVADO_VERSION."],
    done: { say: "The command prints:", log: ["vivado v2025.1"] } });

  H.step({ n: 10, total: TOTAL, title: "Step 10 · Claude Code",
    where: "host terminal; only for the agent",
    cmds: ["curl -fsSL https://claude.ai/install.sh | bash", "claude                        # log in once, then exit", "cp ~/.claude.json ~/.claude/.claude.json"],
    does: ["The claude block runs Claude Code in a container with the host login mounted.", "No agent: bring the cluster up with --no-claude."],
    done: { say: "~/.claude/.claude.json exists (chia-up-blocks.py checks it).", log: [] } });

  // Công cụ trên host, mount vào worker
  {
    const s = H.slide("How the Tools Reach the Workers");
    H.frame(s, 0.85, 1.4, 4.6, 4.4);
    H.head(s, "Host  ~/tools/", 1.05, 1.5, 4.2);
    [["chipyard/", "Chipyard 1.15.0 (optional)"], ["litex/", "LiteX 2026.08"], ["Xilinx/2025.1/", "Vivado"], ["OpenROAD-flow-scripts/", "ORFS"]]
      .forEach(([a, b], i) => H.box(s, a, b, 1.05, 1.85 + i * 0.73, 4.2, 0.62));
    H.box(s, "Shared run folder", "~/chia_demo, read-write", 1.05, 4.85, 4.2, 0.62, true);
    H.arrow(s, 5.45, 3.45, 6.75, 3.45);
    H.para(s, "mounted at the same path", { x: 5.4, y: 2.65, w: 1.45, h: 0.75, fs: 13, align: "center", color: K.mute });
    [["sim worker", "mounts chipyard/; --no-chipyard: chia-litex image"], ["verilator worker", "own image only"], ["vivado worker", "mounts Xilinx/"],
     ["asic worker", "mounts ORFS"], ["litex worker", "mounts litex/"], ["claude worker", "mounts the Claude login"]]
      .forEach(([a, b], i) => H.box(s, a, b, 6.75, 1.4 + i * 0.73, 5.75, 0.62, false, 13));
    H.caption(s, "Every worker also mounts the shared run folder. ~/tools may live on an external drive mounted at ~/tools.", 0.85, 5.95, 11.65);
  }

  H.step({ n: 11, total: TOTAL, title: "Step 11 · Bring Up the Block Cluster",
    where: "host terminal, inside chia_env",
    cmds: ["conda activate chia_env && cd ~/CHIA-workflow", "python scripts/chia-up-blocks.py --fpga --asic --litex    # add --no-chipyard without step 6", "docker ps --format '{{.Names}}'"],
    does: ["Checks the tools, writes cluster.gen.yaml with only the chosen blocks, runs chia up.",
      "--no-chipyard is set for you by export CHIA_NO_CHIPYARD=1 in ~/.bashrc."],
    done: { say: "docker ps lists one container per block:", log: ["chia-sim-<user>-0", "chia-verilator-<user>-0", "... vivado, asic, litex, claude"] },
    fails: [["script stops before chia up", "it names the missing tool; no Chipyard: add --no-chipyard"],
      ["chia: command not found", "conda activate chia_env (the base env has no chia)"]] });

  H.step({ n: 11, total: TOTAL, title: "Step 11 · Smoke Test Through CHIA",
    where: "host terminal, inside chia_env, cluster up",
    cmds: ["cd ~/CHIA-workflow/examples && chia job submit --working-dir . -- python blocks_smoke.py --clean",
      "chia job submit --working-dir . -- python litex_smoke.py --fpga"],
    does: ["blocks_smoke: every block; with Chipyard it builds RocketConfig, with --no-chipyard it only checks Verilator 5.020.",
      "litex_smoke: LiteX sim to litex>, then an Arty bitstream."],
    done: { say: "Both job logs end with KẾT QUẢ: OK; blocks_smoke also shows:", log: ["vivado v2025.1", "KẾT QUẢ: OK"] },
    fails: [["Ctrl+C does not stop the job", "chia job stop <id>"], ["build hangs, java at 0 % CPU (Chipyard only)", "dead connection to Maven; the JVM cache mount and timeouts fix it, rerun"]] });

  H.step({ n: 11, total: TOTAL, title: "Step 11 · Shut Down",
    where: "host terminal, in ~/CHIA-workflow",
    cmds: ["python scripts/chia-up-blocks.py --down", "docker ps"],
    does: ["Stops the Ray head and removes every worker container.", "Tools and the run folder stay on the host."],
    done: { say: "docker ps shows no chia-* container.", log: [] },
    fails: [["containers still running after chia down", "call the script with --down, not chia down directly (it needs THIS_MACHINE)"]] });

  // Remote: kiến trúc
  {
    const s = H.slide("Remote Workers: Architecture");
    H.tag(s, "PLAN · NOT TESTED");
    H.box(s, "HEAD (your PC)", "Ray head · driver · local workers", 0.85, 1.45, 4.2, 1.05, true);
    H.box(s, "REMOTE (lab PC or cloud VM)", "SSH · Docker · worker containers", 8.3, 1.45, 4.2, 1.05);
    H.arrow(s, 5.05, 1.75, 8.3, 1.75);
    H.arrow(s, 8.3, 2.2, 5.05, 2.2);
    H.para(s, "SSH: start containers", { x: 5.1, y: 1.33, w: 3.15, h: 0.35, fs: 13, align: "center", color: K.mute });
    H.para(s, "Ray ports, both ways", { x: 5.1, y: 2.25, w: 3.15, h: 0.35, fs: 13, align: "center", color: K.mute });
    H.head(s, "The remote machine needs", 0.85, 3.0, 5.5);
    H.table(s, [["Software", "SSH server, Docker, rsync"], ["Not needed", "conda, CHIA"],
      ["Hardware", "x86_64, ≥ 16 GB RAM, ≥ 120 GB disk"]], { x: 0.85, y: 3.35, w: 5.5, colW: [1.6, 3.9], noHeader: true, boldFirstCol: true });
    H.head(s, "What changes", 6.85, 3.0, 5.65);
    H.bullets(s, ["Job code: nothing; Ray places tasks by resource.",
      "Firewall: each machine trusts only the other's IP.",
      "Other network or cloud VM: connect through Tailscale."], { x: 6.85, y: 3.35, w: 5.65, h: 2.6 });
  }

  // Remote: các bước
  {
    const s = H.slide("Remote Workers: Planned Steps");
    H.tag(s, "PLAN · NOT TESTED");
    H.table(s, [["Step", "Where", "Command"],
      ["1. Prepare the remote", "head, then remote", "scp scripts/prepare-remote-worker.sh <user>@<remote>:  then  bash prepare-remote-worker.sh <head-ip>"],
      ["2. Open the firewall", "both", "sudo firewall-cmd --permanent --zone=trusted --add-source=<other-ip> (ufw: sudo ufw allow from <ip>)"],
      ["3. SSH without password", "head", "ssh-copy-id <user>@<remote>; ssh-add"],
      ["4. Check the remote", "head", "bash scripts/check-remote-worker.sh <user>@<remote> <head-ip>"],
      ["5. Bring up", "head", "chia up configs/cluster-lan.yaml   (add workers later: chia up --add ...)"]],
      { x: 0.85, y: 1.45, w: 11.65, colW: [2.4, 1.7, 7.55], boldFirstCol: true, monoCols: [2], fs: 12 });
    H.table(s, [["", "Lab PC on the same LAN", "Cloud VM / other network"],
      ["Connection", "LAN IPs", "Tailscale on both machines"],
      ["To verify", "needs a second PC", "needs a VM with Docker, ≥ 120 GB"]],
      { x: 0.85, y: 4.4, w: 11.65, colW: [1.9, 4.6, 5.15], boldFirstCol: true });
    H.caption(s, "Details: docs/usage-remote.md", 0.85, 5.75, 11.65);
  }

  // Mẫu flow dùng chung
  {
    const s = H.slide("After Setup: A New Design Needs Three Files");
    H.hflow(s, [["RTL", "the design"], ["Testbench", "self-checking"], ["project.py", "≈ 20 lines"]], 1.45, 0.9, { w: 6.2, dark: [2] });
    H.arrow(s, 7.05, 1.9, 7.55, 1.9);
    H.box(s, "flow/ generates", "sim script, config.mk, SDC, Vivado build.tcl, SAIF and GLS scripts", 7.55, 1.45, 4.95, 0.9);
    H.head(s, "5 testbench rules", 0.85, 2.75, 6.2);
    H.bullets(s, ["Prints its own PASS / FAIL (RESULT: line or a regex).", "Reads only DUT ports, so it also runs on netlists (GLS).",
      "Types and constants in a separate .svh file.", "Reset ≥ 100 ns (Xilinx global reset).", "One clock; SV that Verilator 5.020 and Yosys 0.68 read."],
      { x: 0.85, y: 3.1, w: 6.2, h: 2.6, fs: 14 });
    H.head(s, "4 commands", 7.3, 2.75, 5.2);
    H.cmd(s, ["python flow/new.py projects/<p> --top <mod> ...", "python flow/run.py projects/<p> baseline",
      "python flow/run.py projects/<p> agent --rounds 2", "python flow/clean_runs.py --only <p>"], 7.3, 3.1, 5.2, 12);
    H.caption(s, "Parts 1-3 walk through these commands for the ALU demo.", 7.3, 4.4, 5.2, 0.6);
  }

  // ASCON chứng minh mẫu flow
  {
    const s = H.slide("Proof: ASCON Through the Same Flow");
    H.head(s, "What was added", 0.85, 1.45, 5.6);
    H.bullets(s, ["Ascon-AEAD128 decrypt + tag check, 32-bit bus.", "RTL (2 files), testbench, project.py (≈ 20 lines).",
      "No change to flow/: same driver, tasks, gates and agent rules as the ALU."], { x: 0.85, y: 1.8, w: 5.6, h: 1.8 });
    H.head(s, "Testbench fixes it needed", 0.85, 3.7, 5.6);
    H.bullets(s, ["Read fsm_q inside the DUT -> wait for auth_valid.", "Package split into ascon_pkg.svh.", "Key loaded at 45 ns -> reset ≥ 100 ns (GSR)."],
      { x: 0.85, y: 4.05, w: 5.6, h: 1.3 });
    H.head(s, "Result", 6.85, 1.45, 5.65);
    H.table(s, [["Run", "Result"], ["Baseline, Sim -> FPGA -> ASIC", "OK, 13.3 min"], ["Baseline again", "identical numbers"], ["Agent, 1 round per step", "OK; Sim accepted"]],
      { x: 6.85, y: 1.8, w: 5.65, colW: [3.35, 2.3], boldFirstCol: true });
    H.cmd(s, "python flow/run.py projects/ascon-core baseline", 6.85, 3.7, 5.65);
  }

  // Trạng thái
  {
    const s = H.slide("Setup Status");
    H.table(s, [["Item", "Status"],
      ["Steps 1-11 on Bazzite-DX, reinstalled from scratch", "verified 14/11/2026; LiteX 01/12/2026"],
      ["--no-chipyard, ~/tools on a USB drive", "verified 08/12/2026"],
      ["Clean shutdown with --down", "verified 15/11/2026"],
      ["Shared run folder between blocks", "verified 20/11/2026"],
      ["ALU demo: Sim, FPGA, ASIC, baseline and agent", "verified 20-26/11/2026"],
      ["Shared flow/ with a second design (ASCON)", "verified 26/11/2026"],
      ["Steps 1-2 on Ubuntu / Fedora", "not tested"],
      ["Remote worker on a LAN, cloud VM through Tailscale", "written, not tested"]],
      { x: 0.85, y: 1.45, w: 11.65, colW: [7.65, 4.0] });
    H.msg(s, "Next: run the remote plan on a second machine, then spread simulations and ASIC runs over both.");
  }
  await H.save("0_Setup.pptx");
}

// ====================================================================================
// 1. SIM
// ====================================================================================
async function simDeck() {
  const H = deck("Part 1 · Simulation", "Part 1: Simulation, Step by Step");
  H.cover("Part 1 · Simulation", "Simulation with Verilator,", "Step by Step",
    "Run the testbench through CHIA, read the coverage, then let Claude extend the testbench");
  const TOTAL = 5;

  {
    const s = H.slide("Where Sim Fits");
    H.flow(s, "Sim", 1.45);
    H.head(s, "Input", 0.85, 2.65, 5.5);
    H.bullets(s, ["RTL of the design (locked: the agent never edits it).", "Self-checking testbench with its own reference model.",
      "ALU defaults: seed 1, 20 000 cycles, en active 30 % of cycles."], { x: 0.85, y: 3.0, w: 5.5, h: 2.6 });
    H.head(s, "Output", 6.85, 2.65, 5.65);
    H.bullets(s, ["RESULT line: PASS / FAIL, checks, errors.", "Coverage: functional bins (fixed file) + line, toggle, branch of the DUT.",
      "Lint report (verilator -Wall) and a waveform (VCD)."], { x: 6.85, y: 3.0, w: 5.65, h: 2.6 });
    H.msg(s, "Sim is the first gate: FPGA and ASIC start only after lint is clean and the testbench passes.");
  }

  {
    const s = H.slide("What Runs Inside a Sim Step");
    H.box(s, "Driver", "on the head", 0.85, 1.5, 2.3, 0.95, true);
    H.box(s, "Build task", "chipyard worker · lint + Verilator 5.022", 3.75, 1.5, 3.6, 0.95);
    H.box(s, "Run task", "verilator worker · runs the binary", 3.75, 3.0, 3.6, 0.95);
    H.box(s, "Shared run folder", "sim/build/: binary, sim.log, wave.vcd, coverage.dat", 8.0, 2.25, 4.5, 0.95);
    H.box(s, "Gate", "lint clean + PASS -> FPGA", 3.75, 4.5, 3.6, 0.85);
    H.arrow(s, 3.15, 1.975, 3.75, 1.975); H.arrow(s, 5.55, 2.45, 5.55, 3.0); H.arrow(s, 5.55, 3.95, 5.55, 4.5);
    H.arrow(s, 7.35, 1.975, 8.0, 2.5); H.arrow(s, 8.0, 2.95, 7.35, 3.475);
    H.para(s, "writes", { x: 7.3, y: 1.75, w: 0.8, h: 0.3, fs: 13, color: K.mute, align: "center" });
    H.para(s, "reads", { x: 7.3, y: 3.35, w: 0.8, h: 0.3, fs: 13, color: K.mute, align: "center" });
    H.caption(s, "Measured run: build 5 s on chipyard, run under 1 s on verilator (ALU NoCG, 25/11/2026).", 0.85, 5.6, 11.65);
  }

  H.step({ n: 1, total: TOTAL, title: "Step 1 · Before You Start",
    where: "host terminal",
    cmds: ["conda activate chia_env && cd ~/CHIA-workflow", "python scripts/chia-up-blocks.py --fpga --asic      # Setup, step 8", "ls projects/demo-alu/NoCG"],
    does: ["Sim needs only the chipyard and verilator blocks; --fpga --asic keeps the cluster ready for Parts 2-3.",
      "The project folder holds the RTL, testbench and project.py; the job copies them into a new run folder."],
    done: { say: "The project folder lists:", log: ["asic  fpga  project.py  rtl  sim"] },
    fails: [["chia: command not found", "conda activate chia_env (the base env has no chia)"]] });

  H.step({ n: 2, total: TOTAL, title: "Step 2 · Run the Baseline Sim",
    where: "host terminal, in ~/CHIA-workflow, inside chia_env",
    cmds: ["python flow/run.py projects/demo-alu/NoCG baseline --stages sim"],
    does: ["Submits one CHIA job: lint and build on chipyard, run on verilator, then the gate.",
      "Opens the status page in the browser; it refreshes by itself. Drop --stages to run Sim, FPGA and ASIC."],
    done: { say: "In under 1 min the job log shows:", log: ["lint (...): sạch, 0 cảnh báo", "RESULT: PASS dut=NoCG_alu ... errors=0", "coverage: functional 51/55 bin, ...", "KẾT QUẢ: OK"] },
    out: ["baseline-<time>/sim/build/", "  sim.log  wave.vcd  coverage.dat", "baseline-<time>/results/baseline.json"],
    fails: [["no resource 'chipyard', job waits", "cluster is not up: Setup, step 8"],
      ["Sim FAIL but the testbench printed PASS", "sim.pass_patterns in project.py does not match the log line"]] });

  {
    const s = H.slide("Step 3 · Read the Results");
    H.progress(s, 3, TOTAL);
    const iw = 7.0, ih = iw * 1440 / 2560;
    s.addImage({ path: IMG + "status_nocg_baseline.png", x: 0.85, y: 1.45, w: iw, h: ih });
    s.addShape(H.pres.shapes.RECTANGLE, { x: 0.85, y: 1.45, w: iw, h: ih, fill: { type: "none" }, line: { color: K.line, width: 0.75 } });
    H.caption(s, "status.html of the NoCG Sim-only baseline (29/11/2026); FPGA and ASIC show disabled.", 0.85, 1.55 + ih, iw);
    H.head(s, "Where each number lives", 8.25, 1.45, 4.25);
    H.table(s, [["Pass / fail", "sim/build/sim.log"], ["Functional bins", "FCOV lines in sim.log"],
      ["Line, toggle, branch", "sim/build/coverage.dat"], ["Waveform", "sim/build/wave.vcd"], ["All numbers", "results/baseline.json"]],
      { x: 8.25, y: 1.8, w: 4.25, colW: [1.55, 2.7], noHeader: true, boldFirstCol: true, monoCols: [1], fs: 12 });
    H.evidence(s, "sim.log, NoCG baseline", ["FCOV: hit=51 total=55", "FCOV_MISS: reset_while_en_q,..."], 8.25, 4.15, 4.25);
    H.caption(s, "The 4 missing bins are all reset mid-run: the next target.", 8.25, 5.35, 4.25, 0.6);
  }

  {
    const s = H.slide("Writing a Testbench for the Flow");
    H.head(s, "5 rules", 0.85, 1.45, 6.0);
    H.table(s, [["1", "Prints its own result: RESULT: PASS / FAIL, or any line matched by a regex"],
      ["2", "Reads only DUT ports; the same testbench later runs on the netlists (GLS)"],
      ["3", "Types and constants in a separate .svh / .vh file"], ["4", "Holds reset ≥ 100 ns (Xilinx global reset in GLS)"],
      ["5", "One clock; SystemVerilog that Verilator 5.022 and Yosys 0.68 read"]],
      { x: 0.85, y: 1.8, w: 6.0, colW: [0.4, 5.6], noHeader: true, boldFirstCol: true, fs: 13 });
    H.head(s, "Declared in project.py", 7.3, 1.45, 5.2);
    H.table(s, [["sim.pass_patterns", "regex that must appear (default: RESULT: PASS)"], ["sim.fail_patterns", "regex that must not appear"],
      ["sim.lint", "errors (default) · strict · False"], ["sim.fcov_module", "optional functional-coverage module"]],
      { x: 7.3, y: 1.8, w: 5.2, colW: [1.85, 3.35], noHeader: true, monoCols: [0], fs: 12 });
    H.head(s, "Functional coverage (optional)", 7.3, 3.75, 5.2);
    H.bullets(s, ["sim/fcov_<dut>.sv binds to the DUT and lists the cases to hit.", "Prints FCOV: hit=<n> total=<m> and FCOV_MISS: ...",
      "Fixed: the agent may not edit it. Without it, the rule uses line / toggle / branch."], { x: 7.3, y: 4.1, w: 5.2, h: 1.9, fs: 13 });
    H.cmd(s, ["python flow/new.py projects/<p> --top <mod> --rtl <files> --tb <tb> --clock clk:10"], 0.85, 4.3, 6.0, 12);
    H.caption(s, "new.py copies the files, writes project.py and warns if the testbench reads internal signals.", 0.85, 4.75, 6.0, 0.6);
  }

  H.step({ n: 4, total: TOTAL, title: "Step 4 · Run the Agent",
    where: "host terminal, inside chia_env; a baseline with KẾT QUẢ: OK must exist",
    cmds: ["python flow/run.py projects/demo-alu/NoCG agent --rounds 2"],
    does: ["Runs all three steps (about 15-20 min); this part covers rounds sim-r1 and sim-r2.",
      "In Sim, Claude may edit only the testbench; CHIA undoes any other edit, then re-runs the step."],
    done: { say: "The job ends with:", log: ["... so sánh: .../results/compare.md", "KẾT QUẢ: OK"] },
    out: ["agent-<time>/sim-r1/  sim-r2/ ...", "agent-<time>/results/compare.md"],
    fails: [["agent refuses the baseline", "the baseline must come from flow/run.py; pass --baseline <run_dir>"],
      ["Timeout on attempt 1/3", "the agent tried to build; it only edits, CHIA measures"]] });

  H.step({ n: 5, total: TOTAL, title: "Step 5 · Read an Agent Round",
    where: "any terminal or file browser on the host",
    cmds: ["cd ~/chia_demo/demo-alu/NoCG/agent-<date>-<time>", "ls sim-r1/agent        # TASK.md  context/  stream.log  summary.md  changes.diff",
      "cat sim-r1/agent/changes.diff; cat results/compare.md"],
    does: ["TASK.md is the prompt; context/ holds the reports it read; stream.log is the full session.",
      "summary.md is the agent's own explanation; changes.diff is what was kept after the revert."],
    done: { say: "compare.md lists each round as accepted or rejected, with the numbers.", log: [] },
    out: ["sim-r1/{rtl,sim,fpga,asic}/  copy", "sim-r1/agent/  prompt, diff"] });

  {
    const s = H.slide("Gate and Accept Rule for Sim");
    H.loop(s, 1.5, "testbench only", "coverage must rise");
    H.table(s, [["", "Sim"], ["Agent may edit", "the testbench (tb_<dut>.v); RTL and fcov file are locked"], ["Gate", "lint clean + testbench PASS"],
      ["Accept", "no coverage number drops, and more functional bins are hit"], ["Rounds", "up to 2; an accepted round becomes the base for the next one"]],
      { x: 0.85, y: 3.05, w: 11.65, colW: [2.2, 9.45], boldFirstCol: true });
    H.msg(s, "More comparisons alone do not count: a round must cover a case not covered before.");
  }

  {
    const s = H.slide("Result · NoCG vs CG: Same Test, Different Clocking");
    H.head(s, "NoCG: clock enable", 0.85, 1.3, 5.6);
    H.box(s, "a, b", null, 0.85, 1.75, 1.0, 0.65);
    H.box(s, "MUX", "en ? a : a_q", 2.2, 1.75, 1.65, 0.65);
    H.box(s, "FF  a_q", "clock: clk", 4.2, 1.75, 2.25, 1.4, true);
    H.box(s, "clk", null, 0.85, 2.5, 1.0, 0.65);
    H.arrow(s, 1.85, 2.075, 2.2, 2.075); H.arrow(s, 3.85, 2.075, 4.2, 2.075); H.arrow(s, 1.85, 2.825, 4.2, 2.825);
    H.head(s, "CG: gated clock", 6.85, 1.3, 5.65);
    H.box(s, "clk, en", null, 6.85, 1.75, 1.2, 0.65);
    H.box(s, "ICG", "latch + AND", 8.4, 1.75, 1.7, 0.65);
    H.box(s, "FF  a_q", "clock: gclk, no mux", 10.45, 1.75, 2.05, 1.4, true);
    H.box(s, "a, b", null, 6.85, 2.5, 1.2, 0.65);
    H.arrow(s, 8.05, 2.075, 8.4, 2.075); H.arrow(s, 10.1, 2.075, 10.45, 2.075); H.arrow(s, 8.05, 2.825, 10.45, 2.825);
    H.caption(s, "en = 0: the mux feeds a_q back", 0.85, 3.3, 5.6);
    H.caption(s, "en = 0: the clock stops, the flip-flop holds", 6.85, 3.3, 5.65);
    H.table(s, [["Baseline Sim", "ALU NoCG", "ALU CG"], ["Result · lint", "PASS · 0 warnings", "PASS · 0 warnings"],
      ["Functional bins", "51/55", "51/57"], ["Line · branch", "15/16 · 8/8", "14/15 · 8/10"]],
      { x: 0.85, y: 3.85, w: 11.65, colW: [3.65, 4.0, 4.0], boldFirstCol: true });
    H.evidence(s, "the Sim log, NoCG baseline", ["RESULT: PASS dut=NoCG_alu seed=1 cycles=20249 ... checked=6272 errors=0"], 0.85, 5.35, 11.65);
    H.msg(s, "Same test, same result: Sim cannot see the cost of clock gating; FPGA and ASIC can.");
  }
  {
    const s = H.slide("Result · What the Agent Added");
    H.table(s, [["Round 1", "Baseline", "Agent"], ["ALU NoCG: bins", "51/55", "55/55"], ["ALU CG: bins · branch", "51/57 · 8/10", "57/57 · 10/10"],
      ["ALU comparisons", "6 272", "6 277 / 6 305"]],
      { x: 0.85, y: 1.35, w: 6.6, colW: [2.8, 1.9, 1.9], boldFirstCol: true });
    H.head(s, "What it added", 7.85, 1.35, 4.65);
    H.bullets(s, ["10-15 targeted checks: reset mid-run, en changing while the clock is high.", "Round 2: nothing left to cover, no edit.",
      "The same tests later ran on the ASIC netlist (GLS): PASS."], { x: 7.85, y: 1.75, w: 4.65, h: 4.2 });
    H.evidence(s, "the Sim log, CG after sim-r1", ["FCOV: hit=57 total=57", "FCOV_MISS: -"], 0.85, 3.95, 6.6);
    H.caption(s, "Under the old rule (count comparisons) the agent added 0.5-1.5 million comparisons.", 0.85, 5.15, 6.6, 0.7);
    H.msg(s, "Full functional coverage in one round with a few dozen checks; every round 1 accepted.");
  }
  {
    const s = H.slide("Takeaways and Limits");
    H.head(s, "What this step shows", 0.85, 1.45, 5.6);
    H.bullets(s, ["CHIA splits one step over two containers and gates the rest of the flow on its result.",
      "Coverage tells the agent where the gaps are; it closed them in one round."], { x: 0.85, y: 1.8, w: 5.6, h: 4.0 });
    H.head(s, "Limits", 6.85, 1.45, 5.65);
    H.bullets(s, ["Functional bins are hand-written.", "One clock; no CDC / RDC check.", "Two rounds, one run each; the agent is not deterministic."],
      { x: 6.85, y: 1.8, w: 5.65, h: 4.0 });
    H.msg(s, "Next, Part 2: the same ALU goes through Vivado to a bitstream.");
  }

  {
    const s = H.slide("Second Design · ASCON in the Sim Step");
    H.bars(s, [{ name: "baseline", labels: ["Line", "Toggle", "Branch"], values: [71.4, 87.5, 73.3] },
      { name: "agent", labels: ["Line", "Toggle", "Branch"], values: [97.1, 98.4, 95.0] }],
      { x: 0.85, y: 1.3, w: 6.3, h: 3.35, title: "ASCON coverage, baseline vs sim-r1 (%)", fmt: '0.0"%"', min: 0, max: 110, legend: true });
    H.head(s, "Same step, other settings", 7.55, 1.35, 4.95);
    H.bullets(s, ["PASS from a regex in project.py ([PASS], no [FAIL]); lint: 0 errors.", "No functional bins: the rule uses line / toggle / branch.",
      "sim-r1: the agent wrote an Ascon-AEAD128 reference model and 10 corner cases (empty AD/MSG, wrong tag, stalls)."],
      { x: 7.55, y: 1.75, w: 4.95, h: 2.9 });
    H.evidence(s, "the agent's summary, ASCON sim-r1 (before any run)", ["\"If it has a bug, the new checks will print [FAIL] and the round will be",
      " rejected, not accepted with wrong values.\""], 0.85, 4.85, 11.65);
    H.msg(s, "The Sim step and its agent rule worked unchanged on a second design.");
  }
  await H.save("1_Sim.pptx");
}

// ====================================================================================
// 2. FPGA
// ====================================================================================
async function fpgaDeck() {
  const H = deck("Part 2 · FPGA", "Part 2: FPGA with Vivado");
  const TOTAL = 5;
  H.cover("PART 2 · FPGA", "Step 2 of the Flow:", "FPGA with Vivado 2025.1",
    "Self-checking wrapper, sign-off checks on the vivado worker, SAIF power, then agent rounds");

  {
    const s = H.slide("Where FPGA Fits");
    H.flow(s, "FPGA", 1.35);
    H.head(s, "Self-checking wrapper (fpga_top)", 0.85, 2.55, 11.65);
    const y = 3.0;
    H.box(s, "LFSR", "random op, a, b, en", 0.85, y, 2.3, 1.0);
    H.arrow(s, 3.15, y + 0.5, 3.75, y + 0.5);
    H.box(s, "ALU", "same RTL as Sim", 3.75, y, 2.6, 1.0, true);
    H.arrow(s, 6.35, y + 0.5, 6.95, y + 0.5);
    H.box(s, "MISR", "signature of all results", 6.95, y, 2.5, 1.0);
    H.arrow(s, 9.45, y + 0.5, 10.05, y + 0.5);
    H.box(s, "4 LEDs", "PASS · FAIL · done", 10.05, y, 2.45, 1.0);
    H.bullets(s, ["Arty A7-100T at 188.7 MHz (5.3 ns); ends at the bitstream (no board yet).",
      "Gate: WNS and WHS ≥ 0, methodology 0 critical, gate-level sim PASS on the routed netlist."],
      { x: 0.85, y: 4.35, w: 11.65, h: 1.6 });
    H.msg(s, "The wrapper makes the ALU testable on a board with only clock, reset and 4 LEDs.");
  }

  {
    const s = H.slide("What Runs Inside an FPGA Step");
    H.hflow(s, [["read", "sources, pins"], ["synth", null], ["opt", null], ["place", null], ["route", null], ["reports", "timing, util"], ["bitstream", null]],
      1.4, 0.95, { g: 0.25, dark: [6] });
    H.caption(s, "build.tcl, one CHIA task on the vivado worker (66 s for the ALU); then xsim on the routed netlist", 0.85, 2.45, 11.65);
    H.head(s, "After route, in the same task", 0.85, 2.95, 6.2);
    H.table(s, [["Methodology", "Vivado design-rule check; any critical fails the gate"], ["Power, SAIF", "xsim records real switching, Vivado reads it"],
      ["Gate-level sim", "tb_gls.v on the routed netlist: RESULT: PASS gls"]],
      { x: 0.85, y: 3.35, w: 6.2, colW: [1.9, 4.3], noHeader: true, boldFirstCol: true, fs: 13 });
    H.head(s, "Terms", 7.45, 2.95, 5.05);
    H.table(s, [["WNS", "worst setup slack; ≥ 0 means the clock is met"], ["WHS", "worst hold slack; ≥ 0 needed too"],
      ["LUT, FF", "logic cells and flip-flops used"], ["SAIF", "file of how often each net toggles"]],
      { x: 7.45, y: 3.35, w: 5.05, colW: [1.1, 3.95], noHeader: true, boldFirstCol: true, monoCols: [0], fs: 13 });
    H.msg(s, "Power comes from simulated activity (SAIF), not Vivado's vector-less guess.");
  }

  H.step({ n: 1, total: TOTAL, title: "Step 1 · Before You Start",
    where: "host terminal",
    cmds: ["conda activate chia_env && cd ~/CHIA-workflow", "python scripts/chia-up-blocks.py --fpga --asic      # Setup, step 8", "ls ~/tools/Xilinx/2025.1/Vivado"],
    does: ["--fpga starts the vivado block; it mounts Vivado from the host at its real path.",
      "Vivado 2025.1 and the Digilent board files must be installed on the host (Setup, Prerequisites)."],
    done: { say: "ls shows settings64.sh and bin/ of Vivado 2025.1.", log: [] },
    fails: [["no resource 'vivado', job waits", "cluster started without --fpga"],
      ["block shows Vivado v2024.2", "old image PATH: update the repo and start the cluster again"]] });

  H.step({ n: 2, total: TOTAL, title: "Step 2 · Run the Baseline FPGA",
    where: "host terminal, in ~/CHIA-workflow, inside chia_env",
    cmds: ["python flow/run.py projects/demo-alu/NoCG baseline --stages fpga --fpga-period 5.3"],
    does: ["One CHIA task on vivado: build to bitstream, methodology, SAIF power, gate-level sim.",
      "--fpga-period 5.3 sets the clock to 188.7 MHz; without it the project clock (10 ns) is used."],
    done: { say: "In about 2 min the job log shows:", log: ["fpga  OK  66.06s  @ Dingus", "... WNS=0.588 WHS=0.028 ns ...", "... RESULT: PASS gls", "KẾT QUẢ: OK"] },
    out: ["baseline-<time>/fpga/out/fpga_top.bit", "baseline-<time>/fpga/reports/", "baseline-<time>/results/baseline.json"],
    fails: [["Vivado crashes after Routing Is Done", "container without --net=host (CHIA always adds it)"],
      ["SAIF power empty, no error", "testbench scope renamed: see docs/demo-task.md"]] });

  {
    const s = H.slide("Step 3 · Read the Results");
    H.progress(s, 3, TOTAL);
    const iw = 7.0, ih = iw * 1440 / 2560;
    s.addImage({ path: IMG + "status_nocg_fpga.png", x: 0.85, y: 1.45, w: iw, h: ih });
    s.addShape(H.pres.shapes.RECTANGLE, { x: 0.85, y: 1.45, w: iw, h: ih, fill: { type: "none" }, line: { color: K.line, width: 0.75 } });
    H.caption(s, "status.html of the NoCG FPGA-only baseline (29/11/2026).", 0.85, 1.55 + ih, iw);
    H.head(s, "NoCG at 188.7 MHz", 8.25, 1.45, 4.25);
    H.table(s, [["WNS / WHS", "0.588 / 0.028 ns"], ["Fmax estimate", "212.2 MHz"], ["LUT / FF / BUFG", "141 / 139 / 1"],
      ["Dynamic power, SAIF", "5.575 mW"], ["Methodology critical", "0"]],
      { x: 8.25, y: 1.8, w: 4.25, colW: [2.15, 2.1], noHeader: true, boldFirstCol: true, fs: 12 });
    H.head(s, "Where the files are", 8.25, 3.9, 4.25);
    H.table(s, [["Reports", "fpga/reports/"], ["GLS log", "fpga/xsim_gls.log"], ["All numbers", "results/baseline.json"]],
      { x: 8.25, y: 4.25, w: 4.25, colW: [1.4, 2.85], noHeader: true, boldFirstCol: true, monoCols: [1], fs: 12 });
    H.caption(s, "Same numbers as the 25/11 run: the build is deterministic.", 8.25, 5.4, 4.25, 0.6);
  }

  H.step({ n: 4, total: TOTAL, title: "Step 4 · Run the Agent",
    where: "host terminal, inside chia_env; a baseline with KẾT QUẢ: OK must exist (run Step 2 with CG first)",
    cmds: ["python flow/run.py projects/demo-alu/CG agent --rounds 2"],
    does: ["Runs all three steps (about 15-20 min); this part covers rounds fpga-r1 and fpga-r2.",
      "In FPGA, Claude may edit only build.tcl and FPGA-only files; CHIA undoes any other edit, then rebuilds."],
    done: { say: "The job ends with:", log: ["... so sánh: .../results/compare.md", "KẾT QUẢ: OK"] },
    out: ["agent-<time>/fpga-r1/  fpga-r2/ ...", "agent-<time>/results/compare.md"],
    fails: [["agent refuses the baseline", "the baseline must come from flow/run.py; pass --baseline <run_dir>"],
      ["round rejected, WNS < 0", "expected outcome: the gate keeps the previous best"]] });

  H.step({ n: 5, total: TOTAL, title: "Step 5 · Read an FPGA Agent Round",
    where: "any terminal or file browser on the host",
    cmds: ["cd ~/chia_demo/demo-alu/CG/agent-<date>-<time>", "ls fpga-r1/agent        # TASK.md  context/  stream.log  summary.md  changes.diff",
      "cat fpga-r1/agent/summary.md; cat results/compare.md"],
    does: ["context/ holds the Vivado reports the agent read; changes.diff is its edit to build.tcl or FPGA-only files.",
      "compare.md shows WNS, LUT+FF, SAIF power and the methodology count against the base."],
    done: { say: "compare.md lists fpga-r1 and fpga-r2 as accepted or rejected.", log: [] },
    out: ["fpga-r1/fpga/  copy with the edit", "fpga-r1/agent/  prompt, diff"] });

  {
    const s = H.slide("Gate and Accept Rule for FPGA");
    H.loop(s, 1.5, "build.tcl, FPGA-only files", "LUT+FF ≤ 3 % worse");
    H.table(s, [["", "FPGA"], ["Agent may edit", "build.tcl and new FPGA-only .v files; RTL, wrapper, pins, clock are locked"],
      ["Gate", "WNS, WHS ≥ 0 · methodology 0 critical · gate-level sim PASS"],
      ["Accept", "WNS and SAIF power no worse; LUT+FF at most 3 % worse; one must improve"], ["Rounds", "up to 2"]],
      { x: 0.85, y: 3.05, w: 11.65, colW: [2.2, 9.45], boldFirstCol: true });
    H.msg(s, "The RTL is shared with ASIC, so FPGA tricks stay in FPGA-only files.");
  }

  {
    const s = H.slide("Result · Baseline: Clock Gating Hurts on FPGA");
    H.legend(s, 0.85, 1.3);
    const cw = 2.15;
    [["WNS (ns)", [0.588, 0], 0.8], ["SAIF power (mW)", [5.575, 6.602], 8], ["LUT + FF", [280, 283], 340]].forEach(([t, v, mx], i) => {
      H.bars(s, [{ name: "NoCG", labels: [""], values: [v[0]] }, { name: "CG", labels: [""], values: [v[1]] }],
        { x: 0.85 + i * (cw + 0.05), y: 1.75, w: cw, h: 4.2, title: t, min: 0, max: mx, noCat: true });
    });
    H.head(s, "Why CG is worse here (AMD UG949)", 7.75, 1.35, 4.75);
    H.bullets(s, ["The ICG becomes a latch + AND in a LUT: the gated clock leaves the dedicated clock network and runs on general routing.",
      "That adds clock skew: WNS is 0 only by borrowing time through the latch; Fmax drops from 227 to 128 MHz.",
      "Vivado flags it: TIMING-14, LUT on the clock tree, 2 critical, so CG fails sign-off.",
      "The gated clock still toggles in fabric routing: +18 % power, no saving.",
      "AMD's advice: gate with flip-flop clock enables, not logic on the clock."], { x: 7.75, y: 1.75, w: 4.75, h: 4.3, fs: 13 });
    H.msg(s, "On FPGA, a clock gated in logic costs slack and power; the FPGA already has enables in every flip-flop.");
  }

  {
    const s = H.slide("Result · Agent Rounds: CG r1 Accepted");
    H.table(s, [["Round", "What the agent did", "Measured", "Result"],
      ["NoCG r1", "Vivado options in build.tcl", "almost no change", "rejected"],
      ["NoCG r2", "FPGA-only ALU file", "LUT+FF −7; WNS 0.588 → 0.456 ns", "rejected"],
      ["CG r1", "Gated clocks -> flip-flop clock enables (Vivado gated_clock_conversion)", "critical 2 → 0; WNS 0 → 0.524 ns; power −21.3 %; LUT+FF +1.4 %", "accepted"],
      ["CG r2", "build.tcl", "WNS up, power +12 %", "rejected"]],
      { x: 0.85, y: 1.35, w: 11.65, colW: [1.35, 4.4, 4.55, 1.35], boldFirstCol: true });
    H.evidence(s, "the agent's summary, CG fpga-r1 (before any build)", ["\"WNS is exactly 0.000 ns only because the latch borrows time.\""], 0.85, 4.7, 11.65);
    H.msg(s, "The agent applied AMD's advice on its own: sign-off clean and power −21 %.");
  }

  {
    const s = H.slide("Takeaways and Limits");
    H.head(s, "What this step shows", 0.85, 1.45, 5.6);
    H.bullets(s, ["Same RTL, real sign-off checks: methodology, gate-level sim, SAIF power.",
      "The agent reads real Vivado reports; CG r1 fixed clock gating on FPGA."], { x: 0.85, y: 1.8, w: 5.6, h: 4.0 });
    H.head(s, "Limits", 6.85, 1.45, 5.65);
    H.bullets(s, ["Gate-level sim without SDF (zero delay).", "No board yet; > 100 MHz on a board needs an MMCM.", "Fmax has about 0.1-0.2 ns noise."],
      { x: 6.85, y: 1.8, w: 5.65, h: 4.0 });
    H.msg(s, "Next, Part 3: the same RTL goes to a sky130 GDS, where clock gating pays off.");
  }

  {
    const s = H.slide("Second Design · ASCON, Out-of-Context");
    H.table(s, [["ASCON baseline", "Artix-7 100T, 100 MHz"], ["LUT / FF", "1 592 / 473"], ["WNS / WHS (ns)", "1.292 / 0.217 (≈ 114.8 MHz)"],
      ["Methodology critical", "0"], ["SAIF power (66 % nets)", "23.4 mW"], ["Gate-level sim", "PASS (testbench of Sim)"]],
      { x: 0.85, y: 1.35, w: 6.6, colW: [2.9, 3.7], boldFirstCol: true });
    H.head(s, "Out-of-context", 7.85, 1.35, 4.65);
    H.bullets(s, ["No board wrapper: Vivado builds the core alone, no bitstream.", "The flow writes build.tcl itself from project.py.",
      "I/O delays not set yet: 120 TIMING-18 warnings, no critical.", "Agent fpga-r1 (build.tcl): WNS 1.29 → 0.71 ns, power 23.4 → 30.5 mW, rejected."], { x: 7.85, y: 1.75, w: 4.65, h: 3.1 });
    H.evidence(s, "methodology.rpt, ASCON baseline (Vivado 2025.1, fully routed)", ["| TIMING-18 | Warning  | Missing input or output delay | 120    |"], 0.85, 4.95, 11.65);
    H.msg(s, "A new design reaches FPGA sign-off without a hand-written wrapper or build script.");
  }
  await H.save("2_FPGA.pptx");
}

// ====================================================================================
// 3. ASIC
// ====================================================================================
async function asicDeck() {
  const H = deck("Part 3 · ASIC", "Part 3: ASIC with Yosys and OpenROAD");
  const TOTAL = 5;
  H.cover("PART 3 · ASIC", "Step 3 of the Flow:", "RTL to GDS with Yosys + OpenROAD",
    "OpenROAD-flow-scripts on sky130hd, sign-off checks in parallel, then the agent tunes config.mk");

  {
    const s = H.slide("Where ASIC Fits");
    H.flow(s, "ASIC", 1.35);
    H.head(s, "Six ORFS stages, one CHIA task each", 0.85, 2.55, 11.65);
    [["synth", "Yosys"], ["floorplan", "die, I/O"], ["place", "cells"], ["cts", "clock tree"], ["route", "wires"], ["finish", "GDS"]].forEach(([a, b], i) => {
      const x = 0.85 + i * 1.98;
      H.box(s, a, b, x, 3.0, 1.65, 0.9, i === 5);
      if (i < 5) H.arrow(s, x + 1.65, 3.45, x + 1.98, 3.45);
    });
    H.bullets(s, ["After finish, four checks run in parallel: KLayout DRC ‖ LVS ‖ STA with SPEF (tt, tt + OCV ±10 %) ‖ gate-level sim.",
      "Gate: GDS, slack ≥ 0, DRC and antenna = 0, LVS match, GLS PASS."],
      { x: 0.85, y: 4.3, w: 11.65, h: 1.6 });
    H.msg(s, "One task per stage: the timeline shows each stage, and a failure stops where it happened.");
  }

  {
    const s = H.slide("What Runs Inside an ASIC Step");
    H.hflow(s, [["synth", "Yosys"], ["floorplan", null], ["place", null], ["cts", null], ["route", null], ["finish", "GDS"], ["checks", "in parallel"]],
      1.4, 0.95, { g: 0.25, dark: [5] });
    H.caption(s, "11 CHIA tasks on the asic and chipyard workers; NoCG takes about 1 min, route is most of it", 0.85, 2.45, 11.65);
    H.head(s, "After finish, in parallel", 0.85, 2.95, 6.2);
    H.table(s, [["DRC", "KLayout sign-off deck: 0 violations"], ["LVS", "layout vs netlist: \"Netlists match\""],
      ["STA", "OpenSTA with SPEF: tt and tt + OCV ±10 %"], ["GLS", "testbench of Sim on 6_final.v"]],
      { x: 0.85, y: 3.35, w: 6.2, colW: [1.3, 4.9], noHeader: true, boldFirstCol: true, fs: 13 });
    H.head(s, "Terms", 7.45, 2.95, 5.05);
    H.table(s, [["Die", "chip outline area"], ["Util", "cell area / core area"], ["WS", "worst slack, setup or hold"],
      ["Antenna", "long wire that can damage a gate"], ["ICG", "integrated clock-gating cell"]],
      { x: 7.45, y: 3.35, w: 5.05, colW: [1.2, 3.85], noHeader: true, boldFirstCol: true, monoCols: [0], fs: 13 });
    H.msg(s, "One task per stage: the timeline shows each stage, and a failure stops where it happened.");
  }

  H.step({ n: 1, total: TOTAL, title: "Step 1 · Before You Start",
    where: "host terminal",
    cmds: ["conda activate chia_env && cd ~/CHIA-workflow", "python scripts/chia-up-blocks.py --fpga --asic      # Setup, step 8", "ls ~/tools/OpenROAD-flow-scripts/flow"],
    does: ["--asic starts the asic block (ORFS image with Yosys, OpenROAD, KLayout).",
      "GLS runs on the chipyard block, which is always started."],
    done: { say: "ls shows Makefile and platforms/ of ORFS.", log: [] },
    fails: [["no resource 'asic', job waits", "cluster started without --asic"],
      ["chia down leaves the asic container", "old image without psutil: rebuild orfs-ray"]] });

  H.step({ n: 2, total: TOTAL, title: "Step 2 · Run the Baseline ASIC",
    where: "host terminal, in ~/CHIA-workflow, inside chia_env",
    cmds: ["python flow/run.py projects/demo-alu/NoCG baseline --stages asic"],
    does: ["Six ORFS stages, then DRC ‖ LVS ‖ STA tt ‖ STA OCV ‖ GLS at the same time.",
      "The flow writes config.mk and the SDC from project.py into the run folder."],
    done: { say: "In about 1 min the job log shows:", log: ["asic_route  OK  35.30s  @ Dingus", "drc (KLayout): clean 0 vi phạm", "lvs: match", "KẾT QUẢ: OK"] },
    out: ["baseline-<time>/asic/orfs/results/.../6_final.gds", "baseline-<time>/asic/layout.png", "baseline-<time>/asic/make/*.log"],
    fails: [["LVS not supported", "KLayout LVS deck missing in the ORFS platform"],
      ["route very slow", "normal for CG (112 s); ASCON takes 10 min"]] });

  {
    const s = H.slide("Step 3 · Read the Results");
    H.progress(s, 3, TOTAL);
    const iw = 7.0, ih = iw * 1440 / 2560;
    s.addImage({ path: IMG + "status_nocg_asic.png", x: 0.85, y: 1.45, w: iw, h: ih });
    s.addShape(H.pres.shapes.RECTANGLE, { x: 0.85, y: 1.45, w: iw, h: ih, fill: { type: "none" }, line: { color: K.line, width: 0.75 } });
    H.caption(s, "status.html of the NoCG ASIC-only baseline (30/11/2026).", 0.85, 1.55 + ih, iw);
    H.head(s, "NoCG at 10 ns", 8.25, 1.45, 4.25);
    H.table(s, [["Cell / die area", "3 078 / 7 534 µm²"], ["Cells · util", "356 · 44.8 %"], ["Setup WS tt / OCV", "6.815 / 6.477 ns"],
      ["Hold WS tt", "0.493 ns"], ["Power", "0.368 mW"]],
      { x: 8.25, y: 1.8, w: 4.25, colW: [2.0, 2.25], noHeader: true, boldFirstCol: true, fs: 12 });
    H.head(s, "Where the files are", 8.25, 3.9, 4.25);
    H.table(s, [["Stage logs", "asic/make/*.log"], ["ORFS reports", "asic/orfs/reports/"], ["All numbers", "results/baseline.json"]],
      { x: 8.25, y: 4.25, w: 4.25, colW: [1.5, 2.75], noHeader: true, boldFirstCol: true, monoCols: [1], fs: 12 });
    H.caption(s, "Same numbers as the 21/11 and 25/11 runs: the flow is deterministic.", 8.25, 5.4, 4.25, 0.6);
  }

  H.step({ n: 4, total: TOTAL, title: "Step 4 · Run the Agent",
    where: "host terminal, inside chia_env; a baseline with KẾT QUẢ: OK must exist",
    cmds: ["python flow/run.py projects/demo-alu/CG agent --rounds 2"],
    does: ["Runs all three steps (about 15-20 min); this part covers rounds asic-r1 and asic-r2.",
      "In ASIC, Claude may edit only config.mk; DESIGN_NAME, sources, PDK and clock are locked and checked first."],
    done: { say: "The job ends with:", log: ["... so sánh: .../results/compare.md", "KẾT QUẢ: OK; vòng được nhận: ..."] },
    out: ["agent-<time>/asic-r1/  asic-r2/ ...", "agent-<time>/results/compare.md"],
    fails: [["agent FAIL in 1 s, claude lỗi", "claude block not logged in: see stream.log"],
      ["round rejected", "expected outcome: the gate keeps the previous best"]] });

  H.step({ n: 5, total: TOTAL, title: "Step 5 · Read an ASIC Agent Round",
    where: "any terminal or file browser on the host",
    cmds: ["cd ~/chia_demo/demo-alu/CG/agent-<date>-<time>", "ls asic-r1/agent        # TASK.md  context/  stream.log  summary.md  changes.diff",
      "cat asic-r1/agent/changes.diff; cat results/compare.md"],
    does: ["changes.diff is the agent's edit to config.mk (utilization, density and similar knobs).",
      "compare.md shows cell area, die area, power and slack against the base."],
    done: { say: "compare.md lists asic-r1 and asic-r2 as accepted or rejected.", log: [] },
    out: ["asic-r1/asic/  run with the edit", "asic-r1/agent/  prompt, diff"] });

  {
    const s = H.slide("Gate and Accept Rule for ASIC");
    H.loop(s, 1.5, "config.mk only", "1 % rule");
    H.table(s, [["", "ASIC"], ["Agent may edit", "config.mk; design name, sources, PDK and clock are locked"],
      ["Gate", "GDS · setup and hold WS ≥ 0 (tt, OCV) · DRC, antenna 0 · LVS match · GLS PASS"],
      ["Accept", "cell area, die area, power at most 1 % worse; one more than 1 % better"], ["Rounds", "up to 2"]],
      { x: 0.85, y: 3.05, w: 11.65, colW: [2.2, 9.45], boldFirstCol: true });
    H.msg(s, "The agent only changes how ORFS builds the same design.");
  }

  {
    const s = H.slide("Result · Baseline: Clock Gating Pays Off on ASIC");
    H.table(s, [["Baseline, 10 ns", "NoCG", "CG"], ["Cell area (µm²)", "3 078", "2 975"], ["Die area (µm²)", "7 534", "6 926"],
      ["Cells (ICG, clock buffers)", "356 (0, 9)", "306 (2, 18)"], ["Setup slack tt / OCV (ns)", "6.82 / 6.48", "6.96 / 6.79"], ["Power (mW)", "0.368", "0.324"],
      ["DRC · antenna · LVS · GLS", "0 · 0 · ok · PASS", "0 · 0 · ok · PASS"]],
      { x: 0.85, y: 1.35, w: 7.6, colW: [3.2, 2.2, 2.2], boldFirstCol: true });
    H.head(s, "Why CG is better here", 8.8, 1.35, 3.7);
    H.bullets(s, ["The ICG replaces the feedback mux: 50 fewer cells.", "Cost: twice as many clock buffers.",
      "CTS handles the ICG cells."], { x: 8.8, y: 1.75, w: 3.7, h: 4.2 });
    H.caption(s, "Power: OpenSTA with default activity, not from simulation.", 0.85, 4.5, 7.6);
    H.evidence(s, "the LVS log and the gate-level sim log, NoCG", ["INFO : Congratulations! Netlists match.", "RESULT: PASS dut=NoCG_alu seed=1 ... checked=6272 errors=0"], 0.85, 4.95, 11.65);
    H.msg(s, "Clock gating pays off on ASIC: 50 fewer cells, power −12 %. The opposite of FPGA.");
  }

  {
    const s = H.slide("Result · What the Agent Changed");
    H.legend(s, 0.85, 1.3);
    H.bars(s, [{ name: "NoCG", labels: ["Die area", "Cell area", "Power"], values: [-38.4, -1.8, -1.3] },
      { name: "CG", labels: ["Die area", "Cell area", "Power"], values: [-20.5, -3.7, -20.4] }],
      { x: 0.85, y: 1.75, w: 6.3, h: 4.3, title: "Best accepted round vs baseline (%)", fmt: '0.0"%"', min: -42, max: 0 });
    H.head(s, "The rounds", 7.55, 1.35, 4.95);
    H.bullets(s, ["NoCG r1 (30/11): ABC_AREA on, utilization 40 → 55: die −27.5 %.", "NoCG r2: utilization 55 → 65, density 0.80: die −38.4 %, accepted.",
      "CG r1 (26/11) accepted; CG r2 rejected (power +2.7 %).", "Every round passed all sign-off gates."], { x: 7.55, y: 1.75, w: 4.95, h: 4.3 });
    H.msg(s, "Same RTL, tighter packing: die −38 % (NoCG), −21 % (CG); CG power −20 %.");
  }

  {
    const s = H.slide("Result · Layouts, Same Scale");
    const S = 2.6, W = 2.95;
    [["NoCG_baseline", 7534.24, "NoCG baseline", "7 534 µm²"], ["NoCG_agent", 4641.7, "NoCG agent", "4 642 µm²"],
     ["CG_baseline", 6925.57, "CG baseline", "6 926 µm²"], ["CG_agent", 5504.90, "CG agent", "5 505 µm²"]].forEach(([f, a, t, n], i) => {
      const x = 0.85 + i * W, d = S * Math.sqrt(a / 7534.24), y = 1.5;
      s.addImage({ path: IMG + f + "_layout.png", x: x + (S - d) / 2, y: y + S - d, w: d, h: d });
      s.addText(t, { x: x - 0.1, y: y + S + 0.12, w: S + 0.2, h: 0.35, fontFace: F, fontSize: 15, bold: true, color: K.ink, align: "center", margin: 0, isTextBox: true });
      s.addText(n, { x: x - 0.1, y: y + S + 0.5, w: S + 0.2, h: 0.32, fontFace: F, fontSize: 14, color: K.ink, align: "center", margin: 0, isTextBox: true });
    });
    H.caption(s, "Picture side ∝ √(die area), relative to the NoCG baseline.", 0.85, 5.35, 11.65);
    H.msg(s, "The agent shrank the die by packing the same cells tighter, not by changing the design.");
  }


  {
    const s = H.slide("Takeaways and Limits");
    H.head(s, "What this step shows", 0.85, 1.3, 5.6);
    H.bullets(s, ["RTL → GDS for both ALU variants with basic sign-off: DRC, antenna, LVS, STA with SPEF, GLS.",
      "Tuning only config.mk, the agent cut die 21-38 %, CG power 20 %; all gates still pass."], { x: 0.85, y: 1.7, w: 5.6, h: 4.2 });
    H.head(s, "Limits", 6.85, 1.3, 5.65);
    H.bullets(s, ["Not tape-out sign-off: STA one corner (tt + OCV), GLS without SDF, no LEC.", "ASIC power without real activity; one clock.",
      "Small ALU (≈ 300 cells); agent not deterministic."],
      { x: 6.85, y: 1.7, w: 5.65, h: 4.2 });
    H.msg(s, "Full RTL → GDS flow with basic sign-off, not yet tape-out sign-off.");
  }
  {
    const s = H.slide("Second Design · ASCON from RTL to GDS");
    H.table(s, [["ASCON, sky130hd, 10 ns", "Baseline"], ["Cells · flops", "5 464 · 479"], ["Cell / die area (µm²)", "48 859 / 111 934"],
      ["Setup / hold, tt (ns)", "2.626 / 0.474"], ["tt + OCV ±10 % (ns)", "2.088 / 0.430"], ["Power (mW)", "9.96"], ["DRC · antenna · LVS · GLS", "0 · 0 · match · PASS"]],
      { x: 0.85, y: 1.35, w: 6.6, colW: [3.3, 3.3], boldFirstCol: true });
    H.evidence(s, "the LVS log, ASCON baseline (KLayout, 12.4 s)", ["INFO : Congratulations! Netlists match."], 0.85, 4.95, 6.6);
    H.head(s, "Timing of the run", 7.85, 1.35, 4.65);
    H.bullets(s, ["Route ≈ 10 min; whole run 13.3 min.", "Sign-off checks in parallel: 41.7 s (72.4 s in series).",
      "Agent asic-r1: die −15 %, cell +4.8 %, rejected.", "GLS ran the agent's new testbench: PASS."], { x: 7.85, y: 1.75, w: 4.65, h: 4.3 });
    H.msg(s, "A 5 000-cell design passes the same sign-off gates as the ALU, with no change to the flow.");
  }
  await H.save("3_ASIC.pptx");
}

// ====================================================================================
// 4. SoC LiteX (litex-soc-mini, boot thẻ microSD): báo cáo kết quả, không khung Step.
// Số liệu chỉ lấy từ projects/litex-soc-mini/REPORT.md (bản 10/12/2026). Giữ các chỉnh tay của người dùng 09/12 ("->", bỏ địa chỉ trong khối).
// ====================================================================================
async function socDeck() {
  const H = deck("Part 4 · SoC", "Part 4: A LiteX SoC Through CHIA");
  const pres = H.pres;
  H.cover("Part 4 · SoC", "A LiteX SoC Through CHIA:", "Gen, Sim, FPGA, ASIC, Board, Agent",
    "litex-soc-mini: VexRiscv, boot from a microSD card, 4 KiB SRAM", "0 Setup, 1 Sim, 2 FPGA, 3 ASIC, 4 SoC");
  const txt = (s, t, o) => s.addText(t, Object.assign({ fontFace: F, color: K.ink, margin: 0, isTextBox: true }, o));
  // khung chờ ảnh
  const pending = (s, x, y, w, h, t) => {
    s.addText(t || "screenshot pending", { shape: pres.shapes.RECTANGLE, x, y, w, h, fontFace: M, fontSize: 12, color: K.cap, align: "center", valign: "middle",
      fill: { color: K.soft }, line: { color: K.edge, width: 0.75, dashType: "dash" } });
  };

  // 2. Kiến trúc
  {
    const s = H.slide("Third Design: a LiteX SoC");
    H.frame(s, 0.85, 1.4, 7.35, 3.25);
    H.head(s, "On chip", 1.05, 1.5, 3);
    H.box(s, "VexRiscv minimal", "RV32I, no cache, no MUL/DIV", 2.9, 1.55, 3.3, 0.75, true);
    s.addText("Wishbone bus, 32 bit", { shape: pres.shapes.RECTANGLE, x: 1.05, y: 2.6, w: 6.95, h: 0.34, fontFace: F, fontSize: 13,
      bold: true, align: "center", valign: "middle", color: K.ink, fill: { color: K.line }, line: { color: K.line } });
    H.arrow(s, 4.55, 2.3, 4.55, 2.6);
    const per = [["Boot ROM", "1 KiB"], ["SRAM", "4 KiB"], ["SPI master", "SD card, 8 bit"], ["UART", "1 Mbaud"], ["Timer0", null]];
    const pw = (6.95 - 4 * 0.12) / 5;
    per.forEach(([a, b], i) => {
      const x = 1.05 + i * (pw + 0.12);
      H.box(s, a, b, x, 3.3, pw, 1.1, false, 13);
      H.arrow(s, x + pw / 2, 2.94, x + pw / 2, 3.3);
    });
    const fx = 1.05 + 2 * (pw + 0.12);
    H.arrow(s, fx + pw / 2, 4.4, fx + pw / 2, 4.95);
    H.box(s, "microSD card (off chip)", "firmware from sector 64", fx - 0.6, 4.95, pw + 1.2, 0.7);
    H.caption(s, "Clock 100 MHz (10 ns) for Sim, FPGA and ASIC; reset through a 2-flop synchronizer.", 0.85, 5.75, 7.35);
    H.head(s, "Boot (SD spec, SPI mode)", 8.55, 1.4, 4);
    H.table(s, [["1", "CPU runs the boot ROM (848 B, assembly, no stack)"],
      ["2", "Card init at 400 kHz: CMD0, CMD8, CMD55 + ACMD41, CMD58, CMD16"],
      ["3", "SCK up to 12.5 MHz; CMD17 reads sectors from 64"],
      ["4", "Header: magic CHIA, size ≤ SRAM; copy into SRAM"],
      ["5", "Jump to SRAM; firmware runs 4 checks, then CHIA FW DONE"]],
      { x: 8.55, y: 1.75, w: 3.95, colW: [0.35, 3.6], noHeader: true, boldFirstCol: true, fs: 12 });
    H.caption(s, "Any error: BOOT FAIL <code> and stop (2 no card ... 9 wrong magic, A image too big).", 8.55, 4.15, 3.95, 0.5);
    H.head(s, "SRAM per step", 8.55, 4.75, 4);
    H.table(s, [["Sim, FPGA", "behavioural SRAM"], ["ASIC", "2 efabless macros, 683.1 × 416.5 µm each"]],
      { x: 8.55, y: 5.07, w: 3.95, colW: [1.1, 2.85], noHeader: true, boldFirstCol: true, fs: 12 });
    H.msg(s, "The firmware lives on the card: change it without touching the hardware.");
  }

  // 3. Flow
  {
    const s = H.slide("Flow on CHIA");
    H.hflow(s, [["gen", "block: litex"], ["Sim", "blocks: sim, verilator"], ["FPGA", "block: vivado"], ["ASIC", "blocks: asic, sim (GLS)"], ["board", "block: vivado"]], 1.4, 0.8, { dark: [0, 4], g: 0.25 });
    H.table(s, [["Step", "Tool", "Gate"],
      ["gen", "LiteX 2026.08, GCC RISC-V 10.2", "SoC, firmware and boot ROM build; firmware fits SRAM"],
      ["Sim", "Verilator 5.020", "lint no errors; UART testbench + SD card model: 4 test lines, CHIA FW DONE, no FAIL / BOOT FAIL, < 4 million cycles"],
      ["FPGA", "Vivado 2025.1, xc7a100t, out-of-context", "WNS, WHS ≥ 0; no critical methodology; SAIF power; GLS on the routed netlist"],
      ["ASIC", "ORFS sky130hd, KLayout", "router DRC 0, antenna 0, efabless precheck DRC (incl. metal density) clean, LVS match, STA tt and tt + OCV ±10 % ≥ 0, GLS with 5 initial-value modes"],
      ["board", "Vivado 2025.1, Arty A7-100T", "board-wrapper timing (incl. SD pins), bitstream, board-wrapper GLS with the SD card model"]],
      { x: 0.85, y: 2.45, w: 11.65, colW: [0.9, 3.0, 7.75], boldFirstCol: true, fs: 12 });
    H.head(s, "Run", 0.85, 5.05, 2);
    H.cmd(s, ["python flow/run.py projects/litex-soc-mini baseline", "python flow/run.py projects/litex-soc-mini agent --rounds 2"], 1.85, 5.0, 7.2, 13);
    H.para(s, "The SD card model follows the spec: CMD0 needs 74 clocks and a valid CRC, ACMD41 busy twice, SCK above 400 kHz before ready is a FAIL. The testbench resets the SoC once mid-run, so it boots twice.",
      { x: 9.3, y: 4.95, w: 3.2, h: 1.25, fs: 12, color: K.mute });
  }

  // 4. Baseline Sim + FPGA
  {
    const s = H.slide("Baseline: Sim and FPGA");
    const cw = [2.9, 2.75];
    H.head(s, "Sim", 0.85, 1.4, 3);
    H.table(s, [["Result", "PASS, 1 366 582 cycles (2 boots)"], ["Firmware / card image / boot ROM", "1 432 / 1 440 (3 sectors) / 848 B"],
      ["Line coverage", "801/906"], ["Branch coverage", "657/804"]], { x: 0.85, y: 1.72, w: 5.65, colW: cw, noHeader: true, boldFirstCol: true, fs: 13 });
    H.caption(s, "Most of the cycles are the card init at 400 kHz.", 0.85, 3.15, 5.65);
    H.head(s, "FPGA · 100 MHz, out-of-context", 6.85, 1.4, 5.65);
    H.table(s, [["LUT / FF / BUFG", "1 527 / 1 377 / 0"], ["WNS / WHS", "0.652 / 0.094 ns (≈ 107 MHz)"], ["Methodology critical", "0"],
      ["Dyn. / total power, SAIF", "21.222 / 105.267 mW"], ["Dyn. power, vector-less", "19 mW"], ["GLS", "PASS"]],
      { x: 6.85, y: 1.72, w: 5.65, colW: cw, noHeader: true, boldFirstCol: true, fs: 13 });
    H.head(s, "Firmware output, checked by the testbench", 0.85, 3.75, 5.65);
    H.table(s, [["cpu test: ok"], ["sram test: ok"], ["timer test: ok"], ["uart_rx test: ok  (firmware sends RX?, testbench answers CHIA)"], ["CHIA FW DONE"]],
      { x: 0.85, y: 4.07, w: 5.65, colW: [5.65], noHeader: true, monoCols: [0], fs: 12 });
    H.caption(s, "SAIF runs a fixed copy of the baseline firmware, so FPGA power between rounds moves only with the hardware.", 6.85, 4.0, 5.65, 0.7);
    H.msg(s, "Baseline: OK in 55.3 min.");
  }

  // 5. Baseline ASIC
  {
    const s = H.slide("Baseline: ASIC");
    const S = 4.1;
    s.addImage({ path: IMG + "soc_baseline_layout.png", x: 0.85, y: 1.4, w: S, h: S });
    H.caption(s, "metal layers · die 1 759 540 µm²", 0.85, 1.45 + S, S, 0.5);
    const X = 5.35, W = 7.15, cw = [2.7, 4.45];
    H.table(s, [["Cell area", "738 971 µm², of which 2 macros 569 077 µm²"], ["Die · utilization", "1 759 540 µm² · 42.23 %"],
      ["Logic cells / flops / clock buffers", "12 181 / 2 787 / 563"], ["Setup / hold WS, tt", "1.380 / 0.280 ns"], ["tt + OCV ±10 %", "0.806 / 0.101 ns"],
      ["Power", "37.269 mW (OpenROAD, vector-less)"], ["Router DRC / antenna", "0 / 0"], ["DRC, efabless precheck", "clean"],
      ["LVS", "match (macros as black boxes), 30.4 min, longest step"], ["GLS", "PASS, all 5 initial-value modes"]],
      { x: X, y: 1.4, w: W, colW: cw, noHeader: true, boldFirstCol: true, fs: 12 });
    H.msg(s, "569 077 of the 738 971 µm² cell area is the two SRAM macros, not logic.");
  }

  // 6. Board
  {
    const s = H.slide("On a Real Board: Arty A7-100T");
    H.table(s, [["Board", "Arty A7 Rev E, XC7A100T CSG324; Digilent Pmod MicroSD on JD (CS#, MOSI, MISO, SCK)"],
      ["board step on CHIA", "OK, Vivado 83 s; LUT 1 507, FF 1 404; WNS 1.366 / WHS 0.024 ns at 100 MHz"],
      ["SD pin slack", "out 2.103, in 3.159 ns; bitstream 606 147 B; board-wrapper GLS PASS"],
      ["1. Load the bitstream", "over JTAG from the PC with the board, Vivado 2025.1"],
      ["2. Firmware to the SD card", "8 GB card, sector 64: 1 440 B written, read back equal"]],
      { x: 0.85, y: 1.4, w: 6.6, colW: [1.9, 4.7], noHeader: true, boldFirstCol: true, fs: 12 });
    H.evidence(s, "board UART, 1 Mbaud, after RESET", ["CHIA firmware", "cpu test: ok", "sram test: ok", "timer test: ok", "RX?", "uart_rx test: ok", "CHIA FW DONE"], 7.85, 1.4, 4.65);
    H.bullets(s, ["Checked on hardware: card init per the SD spec, SPI read at 12.5 MHz, firmware in SRAM, two-way UART, reset synchronizer.",
      "New firmware: rewrite the card and press RESET, no new bitstream."], { x: 0.85, y: 4.2, w: 6.6, h: 1.6, fs: 14 });
    H.msg(s, "PASS on the FPGA board; the ASIC version with SRAM macros is checked only in gate-level sim.");
  }

  // 7. Getting there
  {
    const s = H.slide("Getting There: 271 -> 55.3 Minutes");
    H.bars(s, [{ name: "Whole flow (min)", labels: ["02/12", "03/12", "10/12"], values: [271, 136, 55.3] }],
      { x: 0.85, y: 1.35, w: 4.4, h: 3.2, colors: [K.patina], title: "Whole baseline flow, minutes" });
    H.table(s, [["Run", "Change", "Outcome"],
      ["02/12", "firmware in 8 KiB ROM (logic), 1 KiB SRAM as flops, density 0.65", "route 4.05 h; 29 580 cells, 99.6 mW"],
      ["03/12", "same, PLACE_DENSITY 0.5", "route 1.79 h; OCV setup 0.34 ns"],
      ["03/12", "try an OpenRAM 64x256_8 macro", "263 230 DRC errors on the macro alone: dropped"],
      ["04/12", "ROM logic, SRAM = efabless macro", "setup WS −0.018 ns (dBus -> ROM logic): stopped at gate"],
      ["10/12", "firmware on the SD card, 1 KiB boot ROM, 4 KiB SRAM = 2 macros", "55.3 min, all gates pass"]],
      { x: 5.55, y: 1.35, w: 6.95, colW: [0.75, 3.2, 3.0], boldFirstCol: true, fs: 12 });
    H.caption(s, "The cost moved to simulation: card init and sector reads take 1.37 million cycles, so the agent's firmware has a cycle limit.", 0.85, 4.9, 11.65, 0.6);
    H.msg(s, "Firmware off chip: the ASIC hardware no longer depends on the firmware; route 10-19 min.");
  }

  // 8. Accept rule
  {
    const s = H.slide("Accept Rule for FPGA and ASIC");
    H.table(s, [["1", "Pareto: some metric better, none worse"],
      ["2", "Trade-off: each loss ≤ 5 %, best gain ≥ 5 × total loss; WNS in % of the clock period"],
      ["3", "FPGA: a round whose Vivado route checksum equals the best version is rejected"]],
      { x: 0.85, y: 1.4, w: 11.65, colW: [0.4, 11.25], noHeader: true, boldFirstCol: true, fs: 14 });
    H.table(s, [["Round", "Gain", "Loss", "Result"],
      ["fpga-r1", "WNS +0.7 % of clock, dyn. power 0.7 %", "LUT+FF 1.2 % (under the 3 % limit)", "accepted (Pareto)"],
      ["fpga-r2", "LUT+FF 1.7 %, dyn. power 0.9 %", "WNS 0.8 % of clock", "rejected (1.7 < 5 × 0.8)"],
      ["asic-r1", "die 27.2 %", "power 4.3 %", "accepted (27.2 ≥ 5 × 4.3)"]],
      { x: 0.85, y: 3.0, w: 11.65, colW: [1.3, 3.9, 3.5, 2.95], boldFirstCol: true, fs: 14 });
    H.caption(s, "ASIC: a loss under 1 % does not count. Sim: the firmware may run at most 1.5 × the baseline cycles.", 0.85, 4.7, 11.65);
    H.para(s, "ALU and ASCON results in parts 1-3 were judged by the strict Pareto rule and stay as they are.",
      { x: 0.85, y: 5.15, w: 11.65, h: 0.4, fs: 13, color: K.mute });
  }

  // 9. Agent Sim
  {
    const s = H.slide("Agent: Sim");
    H.bars(s, [{ name: "Line (of 906)", labels: ["baseline", "sim-r1 (rejected)", "sim-r2"], values: [801, 828, 828] },
      { name: "Branch (of 804)", labels: ["baseline", "sim-r1 (rejected)", "sim-r2"], values: [657, 749, 746] }],
      { x: 0.85, y: 1.35, w: 5.9, h: 3.6, legend: true, min: 0, title: "Covered lines and branches" });
    H.head(s, "What happened", 7.2, 1.4, 5.3);
    H.bullets(s, ["r1 added checks csr, exc, alu, periph, spi. Two failures: exc test: FAIL (MSIP is tied to 0 in the RTL) and over the 2 049 873-cycle limit.",
      "r2 read the log, found both, dropped the software interrupt and cut the firmware to 5 sectors (≈ 113 000 cycles per sector)."],
      { x: 7.2, y: 1.75, w: 5.3, h: 2.5, fs: 14 });
    H.table(s, [["", "baseline", "r1", "r2"], ["Firmware (B)", "1 432", "2 672", "2 448"], ["Cycles", "1 366 582", "2 331 240", "1 853 944"]],
      { x: 7.2, y: 4.3, w: 5.3, colW: [1.55, 1.25, 1.25, 1.25], boldFirstCol: true, fs: 13 });
    H.caption(s, "Line 801 -> 828 (+3.4 %), branch 657 -> 746 (+13.5 %). The four required checks are unchanged.", 0.85, 5.3, 11.65);
  }

  // 10. Agent FPGA
  {
    const s = H.slide("Agent: FPGA");
    H.table(s, [["Round", "Agent changed (build.tcl)", "LUT", "FF", "WNS / WHS (ns)", "P dyn SAIF (mW)", "Result"],
      ["baseline", "", "1 527", "1 377", "0.652 / 0.094", "21.222", ""],
      ["fpga-r1", "power_opt_design, Explore for opt/place/route, phys_opt AggressiveExplore", "1 562", "1 377", "0.725 / 0.038", "21.066", "accepted"],
      ["fpga-r2", "+ synth PowerOptimized_high, opt ExploreWithRemap", "1 513", "1 377", "0.648 / 0.038", "20.874", "rejected"]],
      { x: 0.85, y: 1.4, w: 11.65, colW: [1.05, 4.75, 0.75, 0.75, 1.45, 1.6, 1.3], boldFirstCol: true, fs: 12 });
    H.bars(s, [{ name: "WNS", labels: ["baseline", "fpga-r1", "fpga-r2 (rejected)"], values: [0.652, 0.725, 0.648] }],
      { x: 0.85, y: 3.2, w: 5.6, h: 2.85, colors: [K.bar], min: 0.5, fmt: "0.000", title: "WNS at 100 MHz (ns)" });
    H.bullets(s, ["r1 is better in both WNS and power (−0.7 %); LUT +2.3 %, under the 3 % limit.",
      "r2 saves LUT+FF 1.7 % and power 0.9 % but loses 0.8 % of the clock in WNS: the trade-off needs 5 × gain.",
      "One FPGA round takes about 16 min: implementation 83-87 s, SAIF + GLS in xsim 867-884 s."], { x: 6.85, y: 3.3, w: 5.65, h: 2.8, fs: 14 });
  }

  // 11. Agent ASIC
  {
    const s = H.slide("Agent: ASIC");
    H.bars(s, [{ name: "Die", labels: ["baseline", "asic-r1", "asic-r2"], values: [1.76, 1.28, 1.08] }],
      { x: 0.85, y: 1.3, w: 4.4, h: 2.5, colors: [K.patina], min: 0, fmt: "0.00", title: "Die area (mm²)" });
    H.table(s, [["", "base", "r1", "r2"], ["Change", "", "util 40->55", "util 65, CTS clkbuf_4/8"], ["Power (mW)", "37.27", "38.88", "38.40"],
      ["Setup OCV (ns)", "0.806", "1.216", "0.183"], ["Clock buffers", "563", "660", "953"]],
      { x: 0.85, y: 3.9, w: 4.4, colW: [1.25, 0.75, 1.05, 1.35], boldFirstCol: true, fs: 12 });
    const S = 2.85;
    s.addImage({ path: IMG + "soc_baseline_layout.png", x: 5.65, y: 1.35, w: S, h: S });
    const d = S * Math.sqrt(1083690 / 1759540);
    s.addImage({ path: IMG + "soc_agent_layout.png", x: 9.1 + (S - d) / 2, y: 1.35 + S - d, w: d, h: d });
    [["Baseline", "1 759 540 µm²", 5.65], ["asic-r2", "1 083 690 µm²", 9.1]].forEach(([t, n, x]) => {
      txt(s, t, { x, y: 1.35 + S + 0.08, w: S, h: 0.3, fontSize: 14, bold: true, align: "center" });
      txt(s, n, { x, y: 1.35 + S + 0.38, w: S, h: 0.3, fontSize: 13, align: "center" });
    });
    H.caption(s, "metal layers · side ∝ √(die area), same scale", 5.65, 4.95, 6.3);
    H.bullets(s, ["Every round passes all gates: DRC 0, antenna 0, LVS match, STA tt and OCV, GLS PASS in 5 modes.",
      "vs baseline: die −38.4 %, cell −1.5 %, power +3.0 %. Setup slack at tt + OCV drops to 0.183 ns."],
      { x: 5.65, y: 5.3, w: 6.85, h: 0.9, fs: 13 });
    H.msg(s, "Tuning only config.mk, the agent cut the die by 38 %; the timing margin got thin.");
  }

  // 12. Limits
  {
    const s = H.slide("Limits");
    H.table(s, [["Only tt and tt + OCV ±10 %", "ss / ff libs exist but are off: ss_100C_1v60 missed setup by ≈ 4 ns at 100 MHz on an earlier version"],
      ["DRC and LVS skip inside the SRAM macros", "DRC drops errors inside macro frames, LVS treats macros as black boxes; macros have only a TT lib"],
      ["ASIC power is vector-less", "OpenROAD estimate, no real activity like SAIF on FPGA"],
      ["GLS without SDF", "zero-delay Verilator; no LEC between RTL and netlist"],
      ["No checksum on the card image", "only magic and size are checked; SD v1 cards (< 2 GB) give BOOT FAIL 3"],
      ["Firmware cycle limit", "the agent cannot write long checks (e.g. a 1-million-cycle bus timeout)"],
      ["FPGA out-of-context for the agent", "the board version is not tuned by the agent"],
      ["One run per configuration; not a chip yet", "no pad ring, no PLL, no watchdog, no IR drop, no DFT"]],
      { x: 0.85, y: 1.4, w: 11.65, colW: [4.0, 7.65], boldFirstCol: true, noHeader: true, fs: 13 });
  }

  // 13. Takeaways + Next
  {
    const s = H.slide("Takeaways and Next");
    H.head(s, "Takeaways", 0.85, 1.4, 5.6);
    H.bullets(s, ["A generated SoC with 2 SRAM macros runs gen -> Sim -> FPGA -> ASIC on CHIA with the same sign-off gates as the ALU.",
      "It boots from a real microSD card on an Arty A7-100T: UART PASS.",
      "Firmware on the card cut the baseline from 271 to 55.3 min.",
      "Agent: branch coverage +13.5 %, FPGA WNS 0.652 -> 0.725 ns, die −38.4 %; every accepted round re-measured on the real tools."],
      { x: 0.85, y: 1.75, w: 5.6, h: 4.3, fs: 15 });
    H.head(s, "Next", 6.85, 1.4, 3);
    H.tag(s, "PLAN · NOT TESTED", 9.9, 1.32);
    H.bullets(s, ["Optimize the RTL within limits: CPU variant and pipeline options, LiteX peripheral parameters, remove unused parts.",
      "Keep ports, memory map, SD boot sequence, the 4 checks and every gate; compare with this baseline.",
      "Later: image CRC, ASIC power from GLS activity, GLS with SDF, LEC, pad ring, DFT."], { x: 6.85, y: 1.85, w: 5.65, h: 4.2, fs: 15 });
  }
  await H.save("4_SoC.pptx");
}

// ====================================================================================
// Báo cáo tiếng Việt dạng slide (docs/BaoCao_CHIA.pptx): cluster, flow, vòng agent, ALU, ASCON, SoC.
// Không đụng guides/. Số liệu như docs/BaoCao_CHIA.docx (các deck đã chốt + REPORT.md từng project). Build: ONLY=vi, OUT=docs.
// ====================================================================================
async function viDeck() {
  const H = deck("Báo cáo · CHIA", "Flow thiết kế số có agent AI trên CHIA");
  const pres = H.pres;
  const FIGD = path.join(__dirname, "..", "docs", "fig") + "/";
  const pic = (s, f, x, y, w, r) => { s.addImage({ path: f, x, y, w, h: w / r }); return y + w / r; };
  const txt = (s, t, o) => s.addText(t, Object.assign({ fontFace: F, color: K.ink, margin: 0, isTextBox: true }, o));
  const tb = (s, rows, o) => H.table(s, rows, Object.assign({ fs: 12 }, o));
  H.cover("Báo cáo", "Flow thiết kế số có agent AI", "trên CHIA",
    "Cluster CHIA, demo ALU và ASCON, SoC LiteX: cách chạy, input, output và kết quả đo", "cluster · flow · agent · ALU · ASCON · SoC");

  { const s = H.slide("Mục tiêu và ba thiết kế");
    H.para(s, "Chạy flow thiết kế số mã nguồn mở Sim → FPGA → ASIC trên CHIA, mỗi bước có gate. Agent AI (Claude) đề xuất thay đổi, CHIA đo lại trên công cụ thật rồi nhận hoặc loại.",
      { x: 0.85, y: 1.35, w: 11.65, h: 0.75, fs: 15 });
    tb(s, [["Thiết kế", "Mô tả", "Vai trò"],
      ["ALU 8 bit, NoCG và CG", "8 phép, pipeline 2 tầng; clock enable (NoCG) và clock gating bằng ICG (CG)", "demo chính: Sim, FPGA, ASIC, agent, board"],
      ["ASCON", "lõi Ascon-AEAD128 giải mã + kiểm tag, bus 32 bit, khoảng 5 500 cell", "flow dùng lại được: chỉ cần RTL, testbench, project.yaml"],
      ["SoC LiteX (litex-soc-mini)", "VexRiscv, boot ROM 1 KiB, SRAM 4 KiB, firmware trên thẻ microSD", "cỡ SoC: bước gen, macro SRAM ở ASIC, board thật"]],
      { x: 0.85, y: 2.25, w: 11.65, colW: [3.0, 5.0, 3.65], boldFirstCol: true, fs: 13 });
    H.caption(s, "Số liệu đo thật trên một máy Bazzite (20 CPU, 23 GB RAM) và board Arty A7-100T. Vivado và OpenROAD tất định: chạy lại ra đúng từng số.", 0.85, 4.7, 11.65, 0.6);
    H.msg(s, "Flow đi đủ RTL -> GDS và RTL -> bitstream với sign-off cơ bản, chưa phải sign-off để tape-out."); }

  { const s = H.slide("CHIA, Ray và Docker");
    H.bullets(s, ["CHIA: framework co-design phần cứng/phần mềm của UC Berkeley, có agent AI, chạy trên Ray.",
      "Mỗi worker là một container Docker chứa đúng bộ công cụ của một bước: gọi là một khối.",
      "Task là hàm Python đánh dấu resource cần dùng (ví dụ vivado); Ray chỉ giao task tới khối có resource đó.",
      "Driver chạy trên máy thật (head): gửi task, đợi kết quả, xét gate, quyết định bước tiếp theo."],
      { x: 0.85, y: 1.35, w: 5.6, h: 3.6, fs: 14 });
    H.head(s, "Một task mô phỏng đi qua CHIA", 6.85, 1.35, 5.65);
    tb(s, [["1", "Driver gọi task chạy mô phỏng, cần resource verilator_run"], ["2", "Ray gửi task tới khối verilator"],
      ["3", "Container chạy binary trong thư mục chạy chung, ghi log vào đó"], ["4", "Kết quả (PASS/FAIL, số phép kiểm) về driver"],
      ["5", "Driver xét gate; qua gate thì task sau mới chạy"]],
      { x: 6.85, y: 1.7, w: 5.65, colW: [0.4, 5.25], noHeader: true, boldFirstCol: true, fs: 13 });
    H.msg(s, "Bước sau chỉ bắt đầu khi bước trước qua gate."); }

  { const s = H.slide("Cluster: head và sáu khối");
    pic(s, FIGD + "cluster.png", 2.2, 1.3, 8.9, 1.763);
    H.msg(s, "Công cụ nằm trên host và được mount vào khối; mọi khối đọc ghi chung một thư mục chạy."); }

  { const s = H.slide("Sáu khối của cluster");
    tb(s, [["Khối", "Image", "Công cụ", "Việc trong flow", "Bật bằng"],
      ["sim", "chia-litex", "Verilator 5.020", "lint, build testbench, GLS netlist ASIC", "luôn bật"],
      ["verilator", "chia-verilator-run", "chạy binary", "chạy testbench đã build", "luôn bật"],
      ["vivado", "chia-chisel-build + Vivado mount", "Vivado 2025.1", "synth, P&R, SAIF, GLS FPGA, bitstream", "--fpga"],
      ["asic", "chia-orfs (tự build)", "Yosys 0.68, OpenROAD, KLayout", "6 bước ORFS, DRC, LVS, STA", "--asic"],
      ["litex", "chia-litex + ~/tools/litex", "LiteX 2026.08, GCC RISC-V 10.2", "sinh SoC, firmware, boot ROM", "--litex"],
      ["claude", "chia-claude-code", "Claude Code (opus)", "agent đọc báo cáo, sửa file", "mặc định bật"]],
      { x: 0.85, y: 1.35, w: 11.65, colW: [1.4, 3.0, 2.9, 3.0, 1.35], boldFirstCol: true, monoCols: [4], fs: 13 });
    H.para(s, "Khối claude không có Verilator, Vivado hay ORFS: agent chỉ sửa file, không tự build hay chạy thử. Việc đo do CHIA làm ở các khối khác.",
      { x: 0.85, y: 4.85, w: 11.65, h: 0.7, fs: 14 }); }

  { const s = H.slide("Công cụ, thư mục chung, bật và tắt cluster");
    H.bullets(s, ["~/tools trên host (OpenROAD-flow-scripts, Xilinx/2025.1, litex), mount đúng đường dẫn thật; sửa bằng editor trên host, không build lại image. ~/tools có thể nằm trên ổ ngoài.",
      "WORK_DIR (~/chia_demo) mount ghi được vào mọi khối: binary, log, VCD, bitstream, GDS, file agent sửa.",
      "Kết quả mỗi lần chạy: <WORK_DIR>/<nhóm>/<project>/<run_id>/.",
      "Tên container chia-<khối>-<user>-0; container asic giới hạn RAM bằng ASIC_MEM (mặc định 12 GB)."],
      { x: 0.85, y: 1.35, w: 11.65, h: 2.6, fs: 14 });
    H.head(s, "Trong chia_env (Python 3.10.19, Ray 2.54.0, chialoops 2.0.1)", 0.85, 4.05, 11.65);
    H.cmd(s, ["python scripts/chia-up-blocks.py --fpga --asic --litex          # bật đủ khối",
      "chia job submit --working-dir . -- python blocks_smoke.py --clean   # kiểm các khối",
      "python scripts/chia-up-blocks.py --down                             # tắt"], 0.85, 4.4, 11.65, 13); }

  { const s = H.slide("Flow: Sim rồi FPGA và/hoặc ASIC");
    pic(s, FIGD + "flow.png", 0.85, 1.3, 8.0, 2.318);
    H.bullets(s, ["Sim luôn chạy trước, là gate cho mọi thay đổi.", "FPGA và ASIC cùng xuất phát từ Sim, không nối tiếp nhau.",
      "Tối ưu cho FPGA thường không chuyển sang ASIC: ALU CG tốt hơn trên ASIC, kém hơn trên FPGA.",
      "Thay đổi chỉ cho một nhánh phải tắt được bằng cấu hình.", "Kết quả gắn với hash nguồn phần cứng: đã đo thì không đo lại."],
      { x: 9.1, y: 1.35, w: 3.4, h: 4.6, fs: 13 }); }

  { const s = H.slide("Project khai báo gì");
    H.hflow(s, [["RTL", "thiết kế"], ["Testbench", "tự kiểm"], ["project.yaml", "dut, clock, part, regex, mô tả agent"]], 1.35, 0.9, { w: 7.2, dark: [2] });
    H.box(s, "flow/ tự sinh", "run_sim.sh, config.mk, SDC, build.tcl (out-of-context)", 8.4, 1.35, 4.1, 0.9);
    H.head(s, "5 quy ước testbench", 0.85, 2.5, 6.2);
    tb(s, [["1", "Tự in RESULT: PASS / FAIL, hoặc dòng riêng khớp regex"], ["2", "Chỉ đọc cổng DUT: testbench còn chạy trên netlist (GLS)"],
      ["3", "Kiểu và hằng dùng chung trong file .svh / .vh riêng"], ["4", "Giữ reset ≥ 100 ns (GSR của netlist Xilinx)"],
      ["5", "Một clock; SV mà Verilator 5.020 và Yosys 0.68 đọc được"]],
      { x: 0.85, y: 2.85, w: 6.2, colW: [0.4, 5.8], noHeader: true, boldFirstCol: true, fs: 12 });
    H.head(s, "Lệnh", 7.4, 2.5, 5.1);
    H.cmd(s, ["python flow/new.py projects/<p> --top <mod> ...", "python flow/run.py projects/<p> baseline",
      "python flow/run.py projects/<p> agent --rounds 2", "python flow/run.py projects/<p> board", "python flow/clean_runs.py --only <p>"], 7.4, 2.85, 5.1, 12);
    H.caption(s, "Khoá gõ sai hoặc sai kiểu trong project.yaml bị báo lỗi trước khi gửi job.", 7.4, 4.25, 5.1, 0.6); }

  { const s = H.slide("Input, output và gate của từng bước");
    tb(s, [["Bước", "Input", "Output", "Gate"],
      ["gen (SoC)", "project.yaml (CPU, ROM, SRAM, boot), firmware C", "Verilog SoC, file nạp ROM, ảnh firmware", "build được, firmware vừa SRAM"],
      ["Sim", "RTL, testbench, functional coverage (tuỳ chọn)", "sim.log (RESULT), coverage line/toggle/branch, VCD, lint", "lint không lỗi, testbench PASS"],
      ["FPGA", "RTL, part, clock, build.tcl", "netlist hoặc bitstream; timing, util, methodology, power SAIF; log GLS", "WNS, WHS ≥ 0; methodology 0 critical; GLS PASS"],
      ["ASIC", "RTL, config.mk, SDC, sky130hd", "GDS, ảnh layout, báo cáo ORFS; DRC, LVS, STA, GLS", "router DRC 0, antenna 0, DRC KLayout 0, LVS khớp, STA ≥ 0, GLS PASS"]],
      { x: 0.85, y: 1.35, w: 11.65, colW: [1.4, 3.4, 3.9, 2.95], boldFirstCol: true, fs: 12 });
    H.bullets(s, ["FPGA: chạy chính testbench Sim trên netlist sau route bằng xsim, vừa là GLS vừa ghi SAIF; Vivado tính công suất động từ SAIF.",
      "ASIC: 6 task synth → finish lần lượt; sau đó DRC ‖ LVS ‖ STA (SPEF; tt, tt + OCV ±10 %) ‖ GLS chạy song song. GLS chạy 5 kiểu giá trị đầu để bắt flop thiếu reset.",
      "Baseline: timing, methodology FPGA chưa đạt chỉ là cảnh báo; ở vòng agent là gate."],
      { x: 0.85, y: 4.2, w: 11.65, h: 1.9, fs: 13 }); }

  { const s = H.slide("Theo dõi lần chạy: trang status");
    pic(s, IMG + "status_nocg_baseline.png", 0.85, 1.35, 7.0, 1.778);
    H.caption(s, "Baseline chỉ có Sim, ALU NoCG.", 0.85, 5.35, 7.0);
    H.bullets(s, ["flow/run.py gửi job rồi mở status.html; trang tự làm mới.", "Thấy bước đang chạy, gate đã qua, timeline task theo khối, bảng số.",
      "Mọi số ghi vào results/baseline.json hoặc agent.json; vòng agent có thêm compare.md."], { x: 8.2, y: 1.35, w: 4.3, h: 4.0, fs: 14 }); }

  { const s = H.slide("Vòng agent");
    pic(s, FIGD + "agent_loop.png", 0.85, 1.3, 11.65, 4.036);
    H.head(s, "Agent nhận và ghi lại", 0.85, 4.35, 11.65);
    tb(s, [["TASK.md", "prompt: mô tả thiết kế, gợi ý, file được sửa, luật nhận"], ["context/", "báo cáo bản tốt nhất: log, coverage, điểm chưa phủ, báo cáo Vivado/ORFS"],
      ["lịch sử", "vòng trước: sửa gì, số đo, lý do nhận/loại, dòng lỗi"], ["summary.md · changes.diff", "agent tự giải thích; phần sửa còn lại sau khi hoàn lại"]],
      { x: 0.85, y: 4.7, w: 11.65, colW: [3.0, 8.65], noHeader: true, boldFirstCol: true, fs: 12 }); }

  { const s = H.slide("Agent được sửa gì và luật nhận");
    tb(s, [["Bước", "Được sửa", "Nhận khi"],
      ["Sim", "testbench; firmware soc/fw (SoC, giữ các hàm kiểm bắt buộc)", "coverage tăng, không cái nào giảm (SoC: firmware ≤ 1,5 × chu kỳ baseline)"],
      ["FPGA", "build.tcl, file .v mới chỉ cho FPGA; soc/knobs.json", "WNS, công suất SAIF không kém; LUT+FF kém ≤ 3 %; ít nhất một tốt hơn"],
      ["ASIC", "config.mk; soc/knobs.json", "cell, die, công suất kém ≤ 1 %; ít nhất một tốt hơn > 1 %"]],
      { x: 0.85, y: 1.35, w: 11.65, colW: [1.3, 4.7, 5.65], boldFirstCol: true, fs: 13 });
    H.bullets(s, ["Khoá: RTL, part, clock, tên thiết kế, nguồn, PDK, SDC. CHIA hoàn lại mọi sửa ngoài phạm vi.",
      "Đổi chác (từ 04/12/2026, chỉ SoC): nhận nếu mỗi chỉ số kém ≤ 5 % và chỉ số lợi nhất ≥ 5 × tổng phần kém. ALU và ASCON chấm Pareto chặt, giữ nguyên.",
      "FPGA: vòng có checksum route trùng bản tốt nhất bị loại.", "Phần cứng bản tốt nhất khác baseline: mở đầu bằng vòng tham chiếu r0."],
      { x: 0.85, y: 3.6, w: 11.65, h: 2.5, fs: 13 }); }

  { const s = H.slide("ALU 8 bit: thiết kế và baseline");
    H.bullets(s, ["8 phép, pipeline 2 tầng, cờ zero, carry, valid.", "NoCG: en = 0 thì mux đưa giá trị cũ về flop.",
      "CG: module icg (sim: latch + AND; ASIC: sky130_fd_sc_hd__dlclkp), clock dừng hẳn.",
      "Testbench: seed 1, 20 000 chu kỳ, en 30 %; 55 / 57 bin."], { x: 0.85, y: 1.35, w: 4.6, h: 3.6, fs: 13 });
    tb(s, [["Baseline", "NoCG", "CG"], ["Sim: bin · line · branch", "51/55 · 15/16 · 8/8", "51/57 · 14/15 · 8/10"],
      ["FPGA 188,7 MHz: WNS (ns)", "0,588", "0 (latch mượn thời gian)"], ["FPGA: methodology critical", "0", "2 (TIMING-14)"],
      ["FPGA: công suất SAIF (mW)", "5,575", "6,602"], ["ASIC 10 ns: cell / die (µm²)", "3 078 / 7 534", "2 975 / 6 926"],
      ["ASIC: số cell (ICG, buffer clock)", "356 (0, 9)", "306 (2, 18)"], ["ASIC: công suất (mW)", "0,368", "0,324"],
      ["DRC, antenna, LVS, GLS", "0, 0, khớp, PASS", "0, 0, khớp, PASS"]],
      { x: 5.8, y: 1.35, w: 6.7, colW: [3.1, 1.6, 2.0], boldFirstCol: true, fs: 12 });
    H.evidence(s, "log Sim, NoCG baseline", ["RESULT: PASS dut=NoCG_alu seed=1 cycles=20249 ... checked=6272 errors=0"], 0.85, 5.05, 11.65); }

  { const s = H.slide("Clock gating: kém trên FPGA, tốt trên ASIC");
    pic(s, FIGD + "alu_fpga_variants.png", 0.85, 1.35, 5.4, 1.559);
    H.head(s, "FPGA", 6.65, 1.35, 5.85);
    H.bullets(s, ["ICG thành latch + AND trong LUT, clock rời mạng clock chuyên dụng.", "WNS = 0 chỉ nhờ latch mượn thời gian; TIMING-14 critical; công suất động +18 %.",
      "Dùng clock enable của flop (biến thể ce) cho Fmax cao nhất."], { x: 6.65, y: 1.7, w: 5.85, h: 1.9, fs: 13 });
    H.head(s, "ASIC", 6.65, 3.7, 5.85);
    H.bullets(s, ["ICG thay mux hồi tiếp: ít hơn 50 cell, diện tích −3 %, công suất −12 %.", "Đổi lại buffer clock gấp đôi; CTS xử lý đúng cell ICG."],
      { x: 6.65, y: 4.05, w: 5.85, h: 1.3, fs: 13 });
    H.msg(s, "Cùng RTL, hai nền tảng cho kết quả ngược nhau: lý do tách nhánh FPGA và ASIC."); }

  { const s = H.slide("ALU: agent ở Sim và FPGA");
    tb(s, [["Sim, vòng 1", "NoCG", "CG"], ["bin functional", "51/55 -> 55/55", "51/57 -> 57/57"], ["branch", "8/8", "8 -> 10"], ["số phép so sánh", "6 272 -> 6 277", "6 272 -> 6 305"]],
      { x: 0.85, y: 1.35, w: 5.4, colW: [2.2, 1.6, 1.6], boldFirstCol: true, fs: 12 });
    H.para(s, "Thêm 10-15 phép kiểm đúng chỗ thiếu: reset giữa lúc chạy, en đổi khi clock mức cao. Vòng 2 không còn gì để phủ.", { x: 0.85, y: 2.85, w: 5.4, h: 1.0, fs: 13 });
    H.evidence(s, "log Sim, CG sau sim-r1", ["FCOV: hit=57 total=57", "FCOV_MISS: -"], 0.85, 3.95, 5.4);
    tb(s, [["Vòng FPGA", "Agent làm", "Đo được", "Kết quả"], ["NoCG r1", "tuỳ chọn Vivado", "gần như không đổi", "loại"],
      ["NoCG r2", "file ALU riêng cho FPGA", "LUT+FF −7; WNS 0,588 -> 0,456", "loại"],
      ["CG r1", "gated clock -> clock enable của flop", "critical 2 -> 0; WNS 0 -> 0,524; công suất −21,3 %", "nhận"],
      ["CG r2", "build.tcl", "WNS tăng, công suất +12 %", "loại"]],
      { x: 6.6, y: 1.35, w: 5.9, colW: [1.1, 1.9, 2.2, 0.7], boldFirstCol: true, fs: 11.5 });
    H.evidence(s, "summary agent, CG fpga-r1", ["\"WNS is exactly 0.000 ns only because", " the latch borrows time.\""], 6.6, 4.5, 5.9); }

  { const s = H.slide("ALU: agent ở ASIC");
    pic(s, FIGD + "alu_asic_agent.png", 0.85, 1.3, 4.6, 1.408);
    const SZ = 2.3; [["NoCG_baseline", 7534.24, "NoCG baseline", "7 534 µm²"], ["NoCG_agent", 4641.7, "NoCG agent", "4 642 µm²"],
      ["CG_baseline", 6925.57, "CG baseline", "6 926 µm²"], ["CG_agent", 5504.90, "CG agent", "5 505 µm²"]].forEach(([f, a, t, n], i) => {
      const x = 5.75 + i * 1.7, d = 1.55 * Math.sqrt(a / 7534.24), y = 1.5;
      s.addImage({ path: IMG + f + "_layout.png", x: x + (1.55 - d) / 2, y: y + 1.55 - d, w: d, h: d });
      txt(s, t + "\n" + n, { x: x - 0.1, y: 3.15, w: 1.75, h: 0.55, fontSize: 12, align: "center" }); });
    H.caption(s, "cạnh ảnh ∝ √(die); ảnh NoCG agent của lần 21/11, cùng die 4 642 µm²", 5.75, 3.75, 6.75);
    H.bullets(s, ["Chỉ sửa config.mk. NoCG r1: ABC_AREA, utilization 40 -> 55 (die −27,5 %); r2: utilization 65, density 0,80 (die −38,4 %).",
      "CG r1 nhận (công suất −20,4 %); CG r2 loại vì công suất +2,7 %.", "Mọi vòng, kể cả vòng bị loại, qua đủ gate sign-off."],
      { x: 5.75, y: 4.15, w: 6.75, h: 2.0, fs: 13 }); }

  { const s = H.slide("ALU trên board Arty A7-100T");
    H.cmd(s, ["python flow/run.py projects/demo-alu/NoCG board", "vivado -mode batch -nojournal -source program_jtag.tcl -tclargs out/fpga_top.bit"], 0.85, 1.35, 11.65, 12);
    H.bullets(s, ["Vỏ board riêng ở 100 MHz; bước FPGA của baseline/agent không đổi. Nạp bitstream qua JTAG.",
      "SW3 = 0: tự kiểm LFSR + MISR, in chữ ký qua UART mỗi 128 khung.", "SW3 = 1: chọn phép bằng switch, bấm nút; mỗi lần bấm so với mô hình tham chiếu, in một dòng UART."],
      { x: 0.85, y: 2.15, w: 6.3, h: 2.6, fs: 13 });
    tb(s, [["board-20261209-132940", "OK, 72,5 s"], ["LUT / FF", "621 / 398"], ["WNS / WHS", "3,821 / 0,145 ns"], ["Bitstream", "565 983 byte"],
      ["GLS vỏ board", "PASS"], ["Tự kiểm trên board", "4 khung, chữ ký khớp"], ["Bấm tay ADD, SUB", "24 lần, đều PASS"]],
      { x: 7.5, y: 2.15, w: 5.0, colW: [2.5, 2.5], noHeader: true, boldFirstCol: true, fs: 12 });
    H.evidence(s, "UART trên board", ["AUTO frames=0081 sig=EACBE87B exp=EACBE87B PASS", "#0013 SUB a=8B b=34 -> y=57 z=0 c=0 | ref y=57 z=0 c=0 | PASS"], 0.85, 4.95, 11.65); }

  { const s = H.slide("Thiết kế thứ hai: ASCON");
    H.bullets(s, ["Lõi chưa từng chạy với CHIA; chỉ RTL, testbench, project.yaml khoảng 20 dòng; không sửa flow/.",
      "Testbench sửa 3 chỗ: tách ascon_pkg.svh, chờ cổng auth_valid, reset 100 ns."], { x: 0.85, y: 1.35, w: 6.3, h: 1.4, fs: 13 });
    tb(s, [["Baseline", "Kết quả"], ["Sim", "PASS; line 25/35, toggle 3 007/3 438, branch 44/60"],
      ["FPGA OOC 100 MHz", "LUT 1 592, FF 473; WNS 1,292 ns; 23,4 mW; GLS PASS"],
      ["ASIC 10 ns", "5 464 cell; die 111 934 µm²; setup 2,626 ns (tt); 9,96 mW; DRC, LVS, GLS đạt"],
      ["Thời gian", "13,3 phút; route khoảng 10 phút"]], { x: 0.85, y: 2.85, w: 6.3, colW: [1.9, 4.4], boldFirstCol: true, fs: 12 });
    pic(s, FIGD + "ascon_cov.png", 7.5, 1.3, 5.0, 1.408);
    H.para(s, "Agent 1 vòng: sim-r1 nhận (tự viết mô hình tham chiếu + 10 trường hợp biên); fpga-r1 loại (WNS 1,29 -> 0,71 ns); asic-r1 loại (die −15 %, cell +4,8 %).",
      { x: 7.5, y: 4.95, w: 5.0, h: 1.2, fs: 12 });
    H.msg(s, "Khối khoảng 5 000 cell qua cùng gate sign-off như ALU, không cần vỏ hay script riêng."); }

  { const s = H.slide("Thiết kế thứ ba: SoC LiteX");
    pic(s, FIGD + "soc.png", 0.85, 1.3, 8.6, 2.307);
    tb(s, [["CPU", "VexRiscv minimal (RV32I)"], ["Clock", "100 MHz, reset đồng bộ 2 flop"], ["Boot ROM", "1 KiB, 848 byte"],
      ["SRAM", "4 KiB; ASIC: 2 macro efabless"], ["Thẻ microSD", "SPI, firmware từ sector 64"]],
      { x: 9.7, y: 1.35, w: 2.8, colW: [1.1, 1.7], noHeader: true, boldFirstCol: true, fs: 11 });
    H.msg(s, "Firmware nằm trên thẻ: đổi firmware không đổi phần cứng, ASIC không phải đo lại."); }

  { const s = H.slide("SoC: bước gen, macro SRAM và gate");
    H.bullets(s, ["gen (khối litex): LiteX sinh Verilog, GCC RISC-V biên dịch firmware và boot ROM.",
      "Testbench do flow sinh: UART, mô hình thẻ SD theo chuẩn; reset giữa chừng nên boot 2 lần.",
      "ASIC: SRAM thay bằng 2 macro sky130_sram_2kbyte_1rw1r_32x512_8; DRC precheck efabless bỏ vi phạm trong macro, LVS coi macro là hộp đen.",
      "SAIF FPGA chạy tải cố định: công suất chỉ đổi theo phần cứng."], { x: 0.85, y: 1.35, w: 5.6, h: 4.6, fs: 13 });
    tb(s, [["Bước", "Gate"], ["gen", "build được, firmware vừa SRAM"], ["Sim", "4 dòng kiểm, CHIA FW DONE, không BOOT FAIL, < 4 triệu chu kỳ"],
      ["FPGA", "WNS, WHS ≥ 0; methodology 0; SAIF; GLS"], ["ASIC", "DRC, antenna 0; precheck sạch; LVS khớp; STA ≥ 0; GLS 5 kiểu"],
      ["board", "timing vỏ board, bitstream, GLS với mô hình thẻ"]], { x: 6.85, y: 1.35, w: 5.65, colW: [1.1, 4.55], boldFirstCol: true, fs: 12 }); }

  { const s = H.slide("SoC: baseline");
    tb(s, [["baseline-20261210-094859", "OK, 55,3 phút"], ["Sim", "PASS, 1 366 582 chu kỳ; line 801/906, branch 657/804"],
      ["FPGA 100 MHz", "LUT 1 527, FF 1 377; WNS 0,652 ns; SAIF 21,222 mW"], ["ASIC: cell", "738 971 µm², 2 macro chiếm 569 077"],
      ["ASIC: die, util", "1 759 540 µm², 42,23 %"], ["ASIC: setup tt / OCV", "1,380 / 0,806 ns"], ["ASIC: công suất", "37,269 mW (vector-less)"],
      ["DRC, LVS, GLS", "sạch; khớp (30,4 phút, bước dài nhất); PASS 5 kiểu"]],
      { x: 0.85, y: 1.35, w: 7.2, colW: [2.6, 4.6], noHeader: true, boldFirstCol: true, fs: 12 });
    s.addImage({ path: IMG + "soc_baseline_layout.png", x: 8.5, y: 1.35, w: 4.0, h: 4.0 });
    H.caption(s, "kim loại + via · die 1 759 540 µm²", 8.5, 5.4, 4.0);
    H.msg(s, "Phần lớn diện tích cell là hai macro SRAM, không phải logic."); }

  { const s = H.slide("SoC trên board Arty A7-100T");
    tb(s, [["board-20261210-135727", "OK, Vivado 83 s; LUT 1 507, FF 1 404; WNS 1,366 ns ở 100 MHz; bitstream 606 147 B"],
      ["1. Nạp bitstream", "qua JTAG, Vivado 2025.1"], ["2. Firmware vào thẻ SD", "thẻ 8 GB, sector 64: ghi 1 440 B, đọc lại khớp"],
      ["UART sau RESET", "đủ 4 phép kiểm và CHIA FW DONE: PASS"]],
      { x: 0.85, y: 1.35, w: 7.2, colW: [2.6, 4.6], noHeader: true, boldFirstCol: true, fs: 12 });
    H.para(s, "Đã kiểm trên phần cứng: khởi động thẻ theo chuẩn SD, đọc SPI 12,5 MHz, firmware chạy trong SRAM, UART hai chiều, đồng bộ reset. Bản ASIC có macro mới qua GLS.",
      { x: 0.85, y: 3.9, w: 7.2, h: 1.3, fs: 13 });
    H.evidence(s, "UART của board", ["CHIA firmware", "cpu test: ok", "sram test: ok", "timer test: ok", "RX?", "uart_rx test: ok", "CHIA FW DONE"], 8.4, 1.35, 4.1); }

  { const s = H.slide("SoC: agent ở Sim và FPGA");
    pic(s, FIGD + "soc_sim.png", 0.85, 1.3, 4.6, 1.408);
    H.para(s, "sim-r1 hỏng: ngắt MSIP không tới (RTL nối cứng 0) và vượt 2 049 873 chu kỳ. sim-r2 agent tự sửa cả hai, cắt firmware còn 5 sector: line +3,4 %, branch +13,5 %.",
      { x: 0.85, y: 4.65, w: 4.6, h: 1.5, fs: 12 });
    tb(s, [["Vòng", "Agent sửa", "WNS (ns)", "SAIF (mW)", "Kết quả"], ["baseline", "", "0,652", "21,222", ""],
      ["fpga-r1", "power_opt_design, Explore, phys_opt", "0,725", "21,066", "nhận"],
      ["fpga-r2", "+ synth PowerOptimized_high, opt ExploreWithRemap", "0,648", "20,874", "loại"]],
      { x: 5.85, y: 1.35, w: 6.65, colW: [1.1, 3.0, 0.9, 0.95, 0.7], boldFirstCol: true, fs: 11.5 });
    H.para(s, "fpga-r1 tốt hơn cả WNS và công suất, LUT +2,3 %. fpga-r2 giảm LUT+FF 1,7 % nhưng WNS mất 0,8 % chu kỳ: lợi không đủ 5 lần hại nên loại.",
      { x: 5.85, y: 3.5, w: 6.65, h: 1.2, fs: 12 }); }

  { const s = H.slide("SoC: agent ở ASIC");
    pic(s, FIGD + "soc_die.png", 0.85, 1.3, 3.8, 1.272);
    const base = 1759540, SZ = 3.0;
    [["soc_baseline_layout", base, "Baseline\n1 759 540 µm²", 5.0], ["soc_agent_layout", 1083690, "asic-r2\n1 083 690 µm²", 8.3]].forEach(([f, a, t, x]) => {
      const d = SZ * Math.sqrt(a / base); s.addImage({ path: IMG + f + ".png", x: x + (SZ - d) / 2, y: 1.35 + SZ - d, w: d, h: d });
      txt(s, t, { x, y: 4.45, w: SZ, h: 0.55, fontSize: 12, align: "center" }); });
    H.bullets(s, ["asic-r1: utilization 40 -> 55, nhận theo đổi chác (die −27,2 %, công suất +4,3 %).",
      "asic-r2: utilization 65, CTS_BUF_LIST clkbuf_4 clkbuf_8. Tổng: die −38,4 %, cell −1,5 %, công suất +3,0 %; slack tt + OCV còn 0,183 ns."],
      { x: 0.85, y: 5.05, w: 11.65, h: 1.1, fs: 12 }); }

  { const s = H.slide("SoC: các mốc chính");
    pic(s, FIGD + "soc_time.png", 0.85, 1.3, 4.0, 1.274);
    tb(s, [["Mốc", "Cấu hình", "Kết quả"], ["02/12", "firmware trong ROM 8 KiB (logic), SRAM bằng flop", "271 phút, route 4,05 giờ"],
      ["03/12", "như trên, density 0,5", "136 phút"], ["03/12", "thử macro OpenRAM", "263 230 vi phạm DRC, bỏ"],
      ["04/12", "ROM logic, SRAM = macro efabless", "setup −0,018 ns, dừng ở gate"], ["10/12", "firmware trên thẻ SD, 2 macro", "55,3 phút, đủ gate"]],
      { x: 5.2, y: 1.35, w: 7.3, colW: [0.9, 3.8, 2.6], boldFirstCol: true, fs: 12 });
    H.msg(s, "Đưa firmware ra thẻ SD làm phần cứng ASIC không còn phụ thuộc firmware: route còn 10-19 phút."); }

  { const s = H.slide("Giới hạn và việc tiếp theo");
    H.head(s, "Giới hạn", 0.85, 1.35, 6.2);
    H.bullets(s, ["Chưa sign-off tape-out: STA chỉ tt và tt + OCV; GLS không SDF; chưa LEC.", "Công suất ASIC vector-less; một clock, chưa CDC/RDC.",
      "SoC: DRC/LVS bỏ qua trong macro; ảnh firmware không checksum; chưa pad ring, PLL, DFT.", "Agent không tất định; mỗi cấu hình chạy một lần."],
      { x: 0.85, y: 1.7, w: 6.2, h: 4.3, fs: 13 });
    H.head(s, "Việc tiếp theo", 7.4, 1.35, 5.1);
    H.bullets(s, ["Tối ưu RTL của SoC trong mức cho phép, giữ cổng, bản đồ bộ nhớ, boot thẻ SD và mọi gate.",
      "Sau đó: CRC ảnh firmware, công suất từ GLS, SDF, LEC, pad ring, DFT.", "Cluster nhiều máy (LAN, Tailscale): mới có kế hoạch, chưa chạy."],
      { x: 7.4, y: 1.7, w: 5.1, h: 4.3, fs: 13 }); }
  await H.save("BaoCao_CHIA.pptx");
}

(async () => {
  require("fs").mkdirSync(OUT, { recursive: true });
  // ONLY=setup,sim,fpga,asic để build từng deck
  const only = (process.env.ONLY || 'setup,sim,fpga,asic').split(',');
  if (only.includes('setup')) await setupDeck();
  if (only.includes('sim')) await simDeck();
  if (only.includes('fpga')) await fpgaDeck();
  if (only.includes('asic')) await asicDeck();
  if (only.includes('soc')) await socDeck();
  if (only.includes('vi')) await viDeck();
  console.log("written to", OUT);
})();
