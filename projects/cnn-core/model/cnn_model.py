#!/usr/bin/env python3
"""cnn_model.py - mô hình chuẩn của lõi cnn_core (rtl/cnn_core.v) và bộ sinh vector cho testbench.

Đặc tả (người dùng duyệt 19/12/2026, theo README của github.com/Senthil7271/CNN_Accelarator):
  out(y, x) = min((relu(sum_{i,j} w[i*3+j] * in(y+i, x+j)) * scale) >> shift, 127)
  pixel và trọng số INT8 có dấu, cộng dồn 32 bit, scale 16 bit không dấu, shift 0..31, tích chập "valid" (không đệm
  viền): ảnh W x H cho (W-2) x (H-2) kết quả theo thứ tự quét hàng. Mỗi lượt quét ra một kênh. Ảnh bỏ dở giữa hàng
  (start mới) vẫn có kết quả cho các cửa sổ đã đủ pixel.
Mô hình viết thẳng từ công thức (không theo cấu trúc line buffer của RTL), để làm chuẩn độc lập.

  python3 projects/cnn-core/model/cnn_model.py --svh projects/cnn-core/sim/cnn_vectors.svh
  python3 projects/cnn-core/model/cnn_model.py --soc-h projects/cnn-soc/soc/integrate/fw/cnn_vectors.h
  (--soc-h: phép kiểm cố định trong SoC, lần 2-4: ảnh 32x32, 2 kênh; header chép sang cnn-soc-int)
"""
from __future__ import annotations

import argparse
import random

IMG_WIDTH = 128
OUT_CHANNELS = 8


def conv(img: list[list[int]], w: list[int], scale: int, shift: int) -> list[int]:
    """Kết quả một kênh của ảnh img (H hàng x W cột, giá trị -128..127), theo thứ tự quét hàng. Hàng cuối có thể thiếu
    (ảnh bỏ dở bằng start mới giữa hàng): lõi streaming vẫn ra kết quả cho các cửa sổ đã đủ pixel ở hàng đó."""
    h = len(img)
    out = []
    for y in range(h - 2):
        for x in range(len(img[y + 2]) - 2):
            acc = sum(w[i * 3 + j] * img[y + i][x + j] for i in range(3) for j in range(3))
            acc = ((acc + 2**31) % 2**32) - 2**31          # cộng dồn 32 bit có dấu (không tràn với INT8 x 9)
            q = (max(acc, 0) * scale) >> shift
            out.append(min(q, 127))
    return out


def pick_shift(rng: random.Random, w: list[int], scale: int) -> int:
    """shift để phần lớn kết quả dương rơi vào 0..127 (không bão hoà hết, không về 0 hết)."""
    accs = []
    for _ in range(400):
        acc = sum(wi * rng.randint(-128, 127) for wi in w)
        if acc > 0:
            accs.append(acc)
    accs.sort()
    med = accs[len(accs) // 2] if accs else 1
    s = 0
    while s < 31 and (med * scale) >> s > 64:
        s += 1
    return s


def channel_params(rng: random.Random) -> tuple[list[int], int, int]:
    w = [rng.randint(-128, 127) for _ in range(9)]
    scale = rng.randint(1, 65535)
    return w, scale, pick_shift(rng, w, scale)


def make_tests(seed: int = 20261219) -> dict:
    rng = random.Random(seed)
    # Hai bộ trọng số: A nạp lúc đầu, B ghi đè kênh 0 và 3 giữa chừng (thử nạp lại khi đang chạy).
    params_a = [channel_params(rng) for _ in range(OUT_CHANNELS)]
    params_b = {0: channel_params(rng), 3: ([-128, 127, -128, 127, -128, 127, -128, 127, -128], 65535, 0)}
    # Kênh 7 ở bộ A: shift 31 (gần như mọi kết quả về 0); kênh 6: shift 0, scale lớn (gần như mọi kết quả bão hoà).
    params_a[7] = (params_a[7][0], 65535, 31)
    params_a[6] = (params_a[6][0], 40000, 0)

    def rand_img(h, lo=-128, hi=127):
        return [[rng.randint(lo, hi) for _ in range(IMG_WIDTH)] for _ in range(h)]

    # (kênh, ảnh, bộ trọng số, có khoảng trống trong luồng vào, start ngay sau pixel cuối của ảnh trước)
    frames = [
        (0, rand_img(3), "A", False, False),       # ảnh tối thiểu 3 hàng
        (1, rand_img(2) + [[rng.randint(-128, 127) for _ in range(60)]], "A", False, False),  # bỏ dở ở hàng 3, cột 60:
                                                   # 58 kết quả của các cửa sổ đã đủ
        (1, rand_img(3), "A", False, True),        # ngay sau ảnh bỏ dở, start cùng pixel đầu: phải xoá bộ đếm cột
        (1, rand_img(5), "A", True, False),
        (2, rand_img(16), "A", True, False),       # ảnh lớn nhất trong bộ test
        (4, rand_img(4), "A", False, True),        # start sát ngay sau pixel cuối
        (5, rand_img(4), "A", True, True),
        (6, rand_img(3), "A", False, False),       # bão hoà
        (7, rand_img(3), "A", False, False),       # về 0
        (0, rand_img(6), "B", True, False),        # trọng số mới của kênh 0
        (3, [[(-128 if (x + y) % 2 else 127) for x in range(IMG_WIDTH)] for y in range(3)], "B", False, False),
        (3, rand_img(3, -128, -100), "B", False, False),   # cực trị
        (2, rand_img(3), "B", True, False),        # kênh không ghi lại giữ trọng số A
    ]
    out = []
    for ch, img, ws, gaps, b2b in frames:
        p = params_b.get(ch, params_a[ch]) if ws == "B" else params_a[ch]
        out.append({"ch": ch, "img": img, "set": ws, "gaps": gaps, "b2b": b2b, "exp": conv(img, *p)})
    return {"params_a": params_a, "params_b": params_b, "frames": out}


def w_words(params: dict[int, tuple]) -> list[tuple[int, int]]:
    """(w_addr, w_data) cho các kênh trong params."""
    words = []
    for ch, (w, scale, shift) in params.items():
        words += [(ch * 16 + k, w[k] & 0xff) for k in range(9)]
        words += [(ch * 16 + 9, scale), (ch * 16 + 10, shift)]
    return words


def write_svh(path: str, t: dict) -> None:
    wa = w_words(dict(enumerate(t["params_a"])))
    wb = w_words(t["params_b"])
    frames = t["frames"]
    pix = [v & 0xff for f in frames for row in f["img"] for v in row]
    exp = [v for f in frames for v in f["exp"]]
    lines = ["// cnn_vectors.svh - SINH BỞI model/cnn_model.py (đừng sửa tay). Vector cho tb_cnn_core.sv.",
             f"localparam int N_WA = {len(wa)};", f"localparam int N_WB = {len(wb)};",
             f"localparam int N_FRAMES = {len(frames)};", f"localparam int N_PIX = {len(pix)};",
             f"localparam int N_EXP = {len(exp)};",
             "logic [7:0]  WA_ADDR [0:N_WA-1];  logic [15:0] WA_DATA [0:N_WA-1];",
             "logic [7:0]  WB_ADDR [0:N_WB-1];  logic [15:0] WB_DATA [0:N_WB-1];",
             "int F_CH [0:N_FRAMES-1]; int F_H [0:N_FRAMES-1]; int F_SET [0:N_FRAMES-1];",
             "int F_GAPS [0:N_FRAMES-1]; int F_B2B [0:N_FRAMES-1]; int F_NEXP [0:N_FRAMES-1]; int F_NPIX [0:N_FRAMES-1];",
             "logic [7:0] PIX [0:N_PIX-1];", "logic [7:0] EXP [0:N_EXP-1];",
             "task automatic load_vectors();"]
    for i, (a, d) in enumerate(wa):
        lines.append(f"    WA_ADDR[{i}] = 8'h{a:02x}; WA_DATA[{i}] = 16'h{d:04x};")
    for i, (a, d) in enumerate(wb):
        lines.append(f"    WB_ADDR[{i}] = 8'h{a:02x}; WB_DATA[{i}] = 16'h{d:04x};")
    for i, f in enumerate(frames):
        lines.append(f"    F_CH[{i}] = {f['ch']}; F_H[{i}] = {len(f['img'])}; F_SET[{i}] = {1 if f['set'] == 'B' else 0}; "
                     f"F_GAPS[{i}] = {int(f['gaps'])}; F_B2B[{i}] = {int(f['b2b'])}; F_NEXP[{i}] = {len(f['exp'])}; "
                     f"F_NPIX[{i}] = {sum(len(r) for r in f['img'])};")
    for name, arr in (("PIX", pix), ("EXP", exp)):
        for i in range(0, len(arr), 8):
            lines.append("    " + " ".join(f"{name}[{i + j}] = 8'h{v:02x};" for j, v in enumerate(arr[i:i + 8])))
    lines.append("endtask")
    open(path, "w").write("\n".join(lines) + "\n")


# ---- Phép kiểm trong SoC (cnn-soc, cnn-soc-int; harness soc/integrate/fw/cnn_check.c) ----
SOC_W = SOC_H = 32
SOC_SEEDS = (0x1234abcd, 0x0badf00d)
SOC_RUNS = ((0, 0), (0, 1), (1, 0))        # (ảnh, kênh): ảnh A kênh 0, ảnh A kênh 1, ảnh B kênh 0


def xorshift_img(seed: int) -> list[list[int]]:
    """Ảnh SOC_H x SOC_W sinh bằng xorshift32 (CPU không cần MUL): pixel = byte thấp, có dấu. Trùng cnn_check.c."""
    x, img = seed, []
    for _ in range(SOC_H):
        row = []
        for _ in range(SOC_W):
            x ^= (x << 13) & 0xffffffff
            x ^= x >> 17
            x ^= (x << 5) & 0xffffffff
            b = x & 0xff
            row.append(b - 256 if b > 127 else b)
        img.append(row)
    return img


def checksum(out: list[int]) -> int:
    """h = rotl(h, 5) ^ b qua từng byte kết quả, rồi XOR số byte. Trùng cnn_check.c."""
    h = 0x811c9dc5
    for b in out:
        h = (((h << 5) | (h >> 27)) & 0xffffffff) ^ b
    return h ^ len(out)


def soc_tests(seed: int = 20261220) -> dict:
    rng = random.Random(seed)
    chans = [channel_params(rng) for _ in range(2)]
    imgs = [xorshift_img(s) for s in SOC_SEEDS]
    runs = []
    for im, ch in SOC_RUNS:
        out = conv(imgs[im], *chans[ch])
        runs.append({"img": im, "ch": ch, "sum": checksum(out), "out": out})
    return {"chans": chans, "runs": runs}


def write_soc_h(path: str, t: dict) -> None:
    L = ["/* cnn_vectors.h - SINH BỞI projects/cnn-core/model/cnn_model.py --soc-h, không sửa tay.",
         " * Phép kiểm cố định cnn_check.c của lõi CNN trong SoC: ảnh 32x32 sinh bằng xorshift32, 2 kênh, so checksum. */",
         "#ifndef CNN_VECTORS_H", "#define CNN_VECTORS_H", "#include <stdint.h>", "",
         f"#define CNN_W {SOC_W}", f"#define CNN_H {SOC_H}", "#define CNN_OUT ((CNN_W - 2) * (CNN_H - 2))", "",
         "/* Một kênh ra: 9 trọng số INT8 (hàng trên trước, trái sang phải), scale 16 bit, shift 0..31.",
         " * out(y, x) = min((relu(sum w[i*3+j] * img(y+i, x+j)) * scale) >> shift, 127). */",
         "struct cnn_chan {", "    int8_t w[9];", "    uint16_t scale;", "    uint8_t shift;", "};", "",
         "/* Driver của SoC hiện thực (harness cnn_check.c gọi):",
         " *   cnn_ip_load: nạp trọng số của kênh ch (0 hoặc 1) vào IP; trả 1 khi xong.",
         " *   cnn_ip_run: chạy ảnh img (CNN_H x CNN_W pixel INT8 có dấu, quét hàng) qua IP với kênh ch đã nạp, ghi CNN_OUT",
         " *   kết quả (0..127, quét hàng) vào out; trả 1 khi đủ kết quả, 0 khi treo hoặc thiếu/thừa kết quả.",
         " * Hai kênh được nạp một lần ở đầu; các lần chạy liền nhau, không reset giữa chừng. */",
         "int cnn_ip_load(uint32_t ch, const struct cnn_chan *c);",
         "int cnn_ip_run(uint32_t ch, const int8_t *img, uint8_t *out);", "",
         "/* Dữ liệu: chỉ file định nghĩa CNN_VECTORS_DATA (harness cnn_check.c) mới có. */",
         "#ifdef CNN_VECTORS_DATA", "static const struct cnn_chan cnn_chans[2] = {"]
    for w, sc, sh in t["chans"]:
        L.append("    {{" + ", ".join(str(v) for v in w) + f"}}, {sc}, {sh}}},")
    L += ["};", "static const uint32_t cnn_seeds[2] = {" + ", ".join(f"0x{s:08x}u" for s in SOC_SEEDS) + "};",
          "struct cnn_run {", "    uint8_t img, ch;", "    uint32_t sum;", "};",
          f"#define CNN_N_RUNS {len(t['runs'])}", "static const struct cnn_run cnn_runs[CNN_N_RUNS] = {"]
    for r in t["runs"]:
        L.append(f"    {{{r['img']}, {r['ch']}, 0x{r['sum']:08x}u}},")
    L += ["};", "#endif", "", "#endif", ""]
    open(path, "w").write("\n".join(L))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--svh")
    ap.add_argument("--soc-h")
    a = ap.parse_args()
    if a.soc_h:
        t = soc_tests()
        write_soc_h(a.soc_h, t)
        for r in t["runs"]:
            o = r["out"]
            print(f"SoC ảnh {r['img']} kênh {r['ch']}: {len(o)} kết quả, 0: {o.count(0)}, 127: {o.count(127)}, "
                  f"checksum 0x{r['sum']:08x}")
        if not a.svh:
            return
    t = make_tests()
    write_svh(a.svh, t)
    exp = [v for f in t["frames"] for v in f["exp"]]
    print(f"{len(t['frames'])} ảnh, {len(exp)} kết quả: 0 -> {exp.count(0)}, 127 -> {exp.count(127)}, "
          f"giữa -> {sum(1 for v in exp if 0 < v < 127)}")
    for f in t["frames"]:
        e = f["exp"]
        print(f"  kênh {f['ch']} bộ {f['set']} {len(f['img'])} hàng: {len(e)} kết quả, 0: {e.count(0)}, 127: {e.count(127)}")


if __name__ == "__main__":
    main()
