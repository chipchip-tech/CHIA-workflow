#!/usr/bin/env python3
"""gen_vectors.py - sinh vector kiểm tra Ascon-AEAD128 (NIST SP 800-232) cho testbench IP và firmware SoC.

Mô hình tham chiếu viết lại theo SP 800-232 (độc lập với lõi RTL), đối chiếu với KAT chính thức
LWC_AEAD_KAT_128_128.txt của ascon-c (crypto_aead/asconaead128) bằng --kat. Vector chọn từ chính file KAT đó (phủ các
nhánh của lõi: AD/message rỗng, đúng 16 byte, nhiều block, lẻ byte), cộng vector cũ của testbench và các ca tag sai.

    python3 gen_vectors.py --kat LWC_AEAD_KAT_128_128.txt [--svh ascon_vectors.svh] [--h ascon_vectors.h]

Không có --kat thì dùng bảng KAT_PICK chép sẵn bên dưới (đã đối chiếu), vẫn kiểm lại bằng mô hình.
"""
import argparse
import hashlib
import sys

M = (1 << 64) - 1
IV = 0x00001000808C0001          # Ascon-AEAD128, SP 800-232


def _ror(x, n):
    return ((x >> n) | (x << (64 - n))) & M


def _p(s, rounds):
    for i in range(12 - rounds, 12):
        s[2] ^= ((0xF - i) << 4) | i
        s[0] ^= s[4]; s[4] ^= s[3]; s[2] ^= s[1]
        t = [(~s[j] & M) & s[(j + 1) % 5] for j in range(5)]
        for j in range(5):
            s[j] ^= t[(j + 1) % 5]
        s[1] ^= s[0]; s[0] ^= s[4]; s[3] ^= s[2]; s[2] = ~s[2] & M
        for j, (a, b) in enumerate(((19, 28), (61, 39), (1, 6), (10, 17), (7, 41))):
            s[j] ^= _ror(s[j], a) ^ _ror(s[j], b)


def _le(b):
    return int.from_bytes(b, "little")


def _pad(b):
    """Khối 16 byte: dữ liệu + 0x01 + 0."""
    return b + b"\x01" + b"\0" * (15 - len(b))


def encrypt(key, nonce, ad, pt):
    """Trả (ciphertext, tag) theo Ascon-AEAD128."""
    k0, k1 = _le(key[:8]), _le(key[8:])
    s = [IV, k0, k1, _le(nonce[:8]), _le(nonce[8:])]
    _p(s, 12)
    s[3] ^= k0; s[4] ^= k1
    if ad:
        for i in range(0, len(ad) + 1, 16):
            blk = ad[i:i + 16]
            if len(blk) == 16:
                s[0] ^= _le(blk[:8]); s[1] ^= _le(blk[8:])
                _p(s, 8)
            else:
                blk = _pad(blk)
                s[0] ^= _le(blk[:8]); s[1] ^= _le(blk[8:])
                _p(s, 8)
                break
    s[4] ^= 1 << 63
    ct = b""
    full = len(pt) // 16 * 16
    for i in range(0, full, 16):
        s[0] ^= _le(pt[i:i + 8]); s[1] ^= _le(pt[i + 8:i + 16])
        ct += s[0].to_bytes(8, "little") + s[1].to_bytes(8, "little")
        _p(s, 8)
    last = pt[full:]
    blk = _pad(last)
    s[0] ^= _le(blk[:8]); s[1] ^= _le(blk[8:])
    ct += (s[0].to_bytes(8, "little") + s[1].to_bytes(8, "little"))[:len(last)]
    s[2] ^= k0; s[3] ^= k1
    _p(s, 12)
    s[3] ^= k0; s[4] ^= k1
    return ct, s[3].to_bytes(8, "little") + s[4].to_bytes(8, "little")


def read_kat(path):
    kat, cur = [], {}
    for ln in open(path):
        ln = ln.strip()
        if not ln:
            if cur:
                kat.append(cur)
            cur = {}
            continue
        k, _, v = ln.partition("=")
        cur[k.strip()] = v.strip()
    if cur:
        kat.append(cur)
    return kat


# Count trong LWC_AEAD_KAT_128_128.txt: Count = 1 + 33 * len(PT) + len(AD). Mỗi mục: (Count, ghi chú).
KAT_PICK = [
    (1, "PT 0, AD 0"),
    (6, "PT 0, AD 5 (partial)"),
    (17, "PT 0, AD 16 (exact rate)"),
    (265, "PT 8, AD 0 (no AD)"),
    (101, "PT 3, AD 1"),
    (545, "PT 16, AD 16 (both exact rate)"),
    (792, "PT 23, AD 32 (2 AD blocks, odd PT)"),
    (1074, "PT 32, AD 17 (2 MSG blocks exact, AD over a block)"),
]
# Vector làm tải chuẩn đo chu kỳ trong firmware SoC (nhiều nhánh nhất: AD 2 block, message 2 block đúng rate).
BENCH = "kat1074"
# Chép từ LWC_AEAD_KAT_128_128.txt (ascon-c, asconaead128) cho các Count trên, dùng khi không có --kat:
KAT_COPY = {
    1: {"Key": "000102030405060708090A0B0C0D0E0F", "Nonce": "101112131415161718191A1B1C1D1E1F", "PT": "", "AD": "", "CT": "4F9C278211BEC9316BF68F46EE8B2EC6"},
    6: {"Key": "000102030405060708090A0B0C0D0E0F", "Nonce": "101112131415161718191A1B1C1D1E1F", "PT": "", "AD": "3031323334", "CT": "F7CC167F8FED3AEEA99B385B8622157E"},
    17: {"Key": "000102030405060708090A0B0C0D0E0F", "Nonce": "101112131415161718191A1B1C1D1E1F", "PT": "", "AD": "303132333435363738393A3B3C3D3E3F", "CT": "E4230CDB8330EE9DC0CFD7C7B346E6DC"},
    265: {"Key": "000102030405060708090A0B0C0D0E0F", "Nonce": "101112131415161718191A1B1C1D1E1F", "PT": "2021222324252627", "AD": "", "CT": "E8C3DEEE246CC5EAE455EF6B33B782A3DD91ED6695373C27"},
    101: {"Key": "000102030405060708090A0B0C0D0E0F", "Nonce": "101112131415161718191A1B1C1D1E1F", "PT": "202122", "AD": "30", "CT": "96107DD3E1076A5E5666C5341E929FF172806D"},
    545: {"Key": "000102030405060708090A0B0C0D0E0F", "Nonce": "101112131415161718191A1B1C1D1E1F", "PT": "202122232425262728292A2B2C2D2E2F", "AD": "303132333435363738393A3B3C3D3E3F", "CT": "6373EBB28BE97C9BAC090CF399C13EF13ABFC0D209E8F4844C90814D13F32C59"},
    792: {"Key": "000102030405060708090A0B0C0D0E0F", "Nonce": "101112131415161718191A1B1C1D1E1F", "PT": "202122232425262728292A2B2C2D2E2F30313233343536", "AD": "303132333435363738393A3B3C3D3E3F404142434445464748494A4B4C4D4E4F", "CT": "CB34D04660A66DBFBE9C856601F5B8AA51A499B55AC8F78EB14253C9EFA3D5065C50BDF1803947"},
    1074: {"Key": "000102030405060708090A0B0C0D0E0F", "Nonce": "101112131415161718191A1B1C1D1E1F", "PT": "202122232425262728292A2B2C2D2E2F303132333435363738393A3B3C3D3E3F", "AD": "303132333435363738393A3B3C3D3E3F40", "CT": "BF77C71B3DE9F1C5B372EF273A08E89BE9675ADC5777342F1D1EF3C5D4BFC7AA055DD1908BB4C524BC967452FFDAA943"},
}


def vectors(kat):
    vs = []
    by = {int(e["Count"]): e for e in kat} if kat else {}
    for cnt, note in KAT_PICK:
        e = by[cnt] if kat else KAT_COPY[cnt]
        k, n, pt, ad, ctt = (bytes.fromhex(e[x]) for x in ("Key", "Nonce", "PT", "AD", "CT"))
        ct, tag = encrypt(k, n, ad, pt)
        if ct + tag != ctt:
            sys.exit(f"mô hình sai với KAT Count {cnt}")
        vs.append(dict(name=f"kat{cnt}", note=note, key=k, nonce=n, ad=ad, pt=pt, ct=ct, tag=tag, auth=1))
    # Vector cũ của tb_ascon_core.sv (key = nonce = 00..0F, AD "ABCDEFGH", PT 11..88).
    k = bytes(range(16))
    pt = bytes.fromhex("1122334455667788")
    ct, tag = encrypt(k, k, b"ABCDEFGH", pt)
    if ct.hex() + tag.hex() != "2fde0a684fa6030f" + "362d892e8602f831fde88d49ddd7bfdc":
        sys.exit("mô hình không khớp vector cũ của testbench")
    vs.append(dict(name="tb_orig", note="old testbench vector", key=k, nonce=k, ad=b"ABCDEFGH", pt=pt, ct=ct, tag=tag,
                   auth=1))
    # Tag sai: lật bit cuối của tag (word cuối) và bit đầu (word đầu): auth phải ra 0, plaintext vẫn đúng.
    for src, bit, note in (("kat792", 127, "wrong tag (last word)"), ("kat545", 0, "wrong tag (first word)")):
        v = dict(next(x for x in vs if x["name"] == src))
        t = bytearray(v["tag"]); t[bit // 8] ^= 1 << (bit % 8)
        v.update(name=f"{src}_badtag", note=note, tag=bytes(t), auth=0)
        vs.append(v)
    return vs


def write_svh(vs, path, src_sha):
    """Byte dạng chuỗi hex (Verilator và xsim đều đọc được; mảng động rỗng '{} thì không chắc)."""
    out = [f"// ascon_vectors.svh - SINH BỞI gen_vectors.py (KAT {src_sha}), không sửa tay.",
           "// run_vector(tên, key, nonce, AD, CT, tag, PT mong đợi, auth mong đợi): byte dạng chuỗi hex.",
           f"localparam int N_VECTORS = {len(vs)};", "task automatic run_all_vectors();"]
    for v in vs:
        h = {f: f'"{v[f].hex()}"' for f in ("key", "nonce", "ad", "ct", "tag", "pt")}
        out.append(f"  // {v['name']}: {v['note']}")
        out.append(f"  run_vector(\"{v['name']}\", {h['key']}, {h['nonce']},")
        out.append(f"             {h['ad']},")
        out.append(f"             {h['ct']},")
        out.append(f"             {h['tag']}, {h['pt']}, 1'b{v['auth']});")
    out += ["endtask", ""]
    open(path, "w").write("\n".join(out))


def _c_bytes(b):
    return "{" + ", ".join(f"0x{x:02x}" for x in b) + "}" if b else "{0}"


def write_h(vs, path, src_sha):
    out = [f"/* ascon_vectors.h - SINH BỞI projects/ascon-core/sim/gen_vectors.py (KAT {src_sha}), không sửa tay.",
           " * Vector Ascon-AEAD128 cho phép kiểm cố định ascon_check.c: giải mã ct + tag, so pt và auth. */",
           "#ifndef ASCON_VECTORS_H", "#define ASCON_VECTORS_H", "#include <stdint.h>", "",
           "struct ascon_vec {", "    const char *name;", "    const uint8_t *key, *nonce, *ad, *ct, *tag, *pt;",
           "    uint32_t ad_len, ct_len;", "    int auth;", "};", "",
           "/* Driver của SoC hiện thực (harness ascon_check.c gọi): giải mã một vector bằng IP. */",
           "int ascon_ip_decrypt(const struct ascon_vec *v, uint8_t *pt, int *auth);", "",
           "/* Dữ liệu vector: chỉ file định nghĩa ASCON_VECTORS_DATA (harness ascon_check.c) mới có. */",
           "#ifdef ASCON_VECTORS_DATA"]
    for v in vs:
        n = v["name"]
        for f in ("key", "nonce", "ad", "ct", "tag", "pt"):
            out.append(f"static const uint8_t {n}_{f}[] = {_c_bytes(v[f])};")
    out += ["", "static const struct ascon_vec ascon_vectors[] = {"]
    for v in vs:
        n = v["name"]
        out.append(f"    {{\"{n}\", {n}_key, {n}_nonce, {n}_ad, {n}_ct, {n}_tag, {n}_pt, {len(v['ad'])}, "
                   f"{len(v['ct'])}, {v['auth']}}},   /* {v['note']} */")
    bench = next(i for i, v in enumerate(vs) if v["name"] == BENCH)
    out += ["};", f"#define ASCON_N_VECTORS {len(vs)}",
            f"/* Tải chuẩn đo chu kỳ (ascon cycles): {BENCH}, AD {len(vs[bench]['ad'])} byte, CT {len(vs[bench]['ct'])} byte. */",
            f"#define ASCON_BENCH_VECTOR {bench}", "#endif /* ASCON_VECTORS_DATA */", "#endif", ""]
    open(path, "w").write("\n".join(out))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kat", help="LWC_AEAD_KAT_128_128.txt (ascon-c, asconaead128): kiểm cả file rồi lấy vector")
    ap.add_argument("--svh", help="ghi vector cho testbench IP")
    ap.add_argument("--h", help="ghi vector cho firmware SoC")
    a = ap.parse_args()
    kat, sha = None, "copy"
    if a.kat:
        kat = read_kat(a.kat)
        sha = hashlib.sha256(open(a.kat, "rb").read()).hexdigest()[:16]
        bad = 0
        for e in kat:
            ct, tag = encrypt(*(bytes.fromhex(e[x]) for x in ("Key", "Nonce", "AD", "PT")))
            bad += (ct + tag).hex().upper() != e["CT"].upper()
        print(f"KAT {len(kat)} vector, sai {bad}")
        if bad:
            sys.exit(1)
    elif not KAT_COPY:
        sys.exit("cần --kat (KAT_COPY trống)")
    vs = vectors(kat)
    for v in vs:
        print(f"{v['name']:16s} AD {len(v['ad']):2d} CT {len(v['ct']):2d} auth {v['auth']}  {v['note']}")
    if a.svh:
        write_svh(vs, a.svh, sha)
    if a.h:
        write_h(vs, a.h, sha)


if __name__ == "__main__":
    main()
