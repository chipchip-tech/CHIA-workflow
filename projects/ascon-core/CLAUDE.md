# ASCON core: lịch sử và bẫy

Nạp tự động khi làm việc với file trong thư mục này. Chuyển nguyên văn từ `CLAUDE.md` gốc (mục nhánh `demo`) ngày 06/12/2026.

Project thử: `projects/ascon-core/` (lõi Ascon-AEAD128 giải mã của người dùng; tách `ascon_pkg.svh`, tb chỉ dùng cổng).
**ASCON baseline chạy thật 26/11/2026, `KẾT QUẢ: OK`** (FPGA OOC 100 MHz WNS 1,29 ns, GLS PASS; ASIC 48 859 µm², setup WS
2,63 ns, DRC/LVS sạch, GLS PASS; route 10 phút). GLS Xilinx: testbench phải giữ reset >= 100 ns (GSR của `glbl.v`), không
sửa `glbl.v`/force GSR (người dùng yêu cầu đúng quy trình). **Agent `--rounds 1` chạy thật 26/11/2026, `KẾT QUẢ: OK`**: nhận sim-r1 (line 25 → 34/35, branch 44 → 57/60), loại fpga-r1 (WNS kém), asic-r1 (cell +4,8 % dù die −15 %); vòng ASIC mất khoảng 21 phút (route 1 211 s). Trang status dùng chung cho mọi project (26/11/2026, thử trong sandbox với Sim thật + FPGA/ASIC giả: ASCON 3 bước, Sim + ASIC, chỉ Sim, ALU NoCG, trang agent, bề rộng điện thoại): bố cục theo `steps`, nhãn lấy từ `project.py`, `sim.metrics` cho số liệu riêng (ASCON: số dòng `[PASS]`). Baseline ASCON chạy lại trên cluster sau khi sửa trang (26/11/2026 22:34, `KẾT QUẢ: OK`): trùng từng số lần đầu (tất định), `sim.metrics` ra `pass_lines=2`. Phần B (SoC Chipyard) làm sau.

**15/12/2026:** testbench chạy 11 vector KAT (`sim/ascon_vectors.svh`, sinh bằng `sim/gen_vectors.py`; cùng bộ cho firmware
`projects/ascon-soc`); `include_dirs: [rtl, sim]`. Baseline cluster 15/12/2026 OK (`baseline-20261215-133023`, mốc mới cho agent; FPGA/ASIC trùng 26/11, P động SAIF 30,5 mW). Không sửa
`ascon_vectors.svh` tay, sửa `gen_vectors.py` rồi sinh lại cả hai file.
