# ascon-soc: gắn lõi Ascon vào SoC LiteX, ưu tiên diện tích và công suất

Đề xuất 15/12/2026: SoC VexRiscv `minimal`, ROM 1 KiB, SRAM 8 KiB, boot thẻ SD, gắn lõi `projects/ascon-core` (chỉ giải
mã và kiểm tag), tối ưu theo diện tích và công suất. Làm theo 4 lần chạy:

| Lần | Nội dung | Trạng thái |
|---|---|---|
| 1 | Baseline IP `ascon-core` | Đã chạy 26/11/2026 (`projects/ascon-core/README.md`). Còn thiếu: xuất vector (mục Chuẩn bị A) |
| 2 | Baseline SoC chưa gắn Ascon (`project.yaml` hiện tại) | Sandbox gen + Sim PASS; chưa chạy cluster |
| 3 | Agent ghép Ascon vào SoC (wrapper, firmware, testbench) | Flow chưa hỗ trợ; trước đó ghép tay làm mẫu (mục Chuẩn bị B) |
| 4 | Agent tối ưu, judge ưu tiên diện tích và công suất | Flow chưa hỗ trợ judge theo ưu tiên (mục Chuẩn bị C) |

## Cấu hình (lần 2)

Như `litex-soc-mini`, chỉ đổi SRAM 4 → 8 KiB.

| Thành phần | Giá trị |
|---|---|
| CPU | VexRiscv `minimal` (RV32I) |
| ROM | 1 KiB, chỉ chứa boot ROM thẻ SD (`flow/kit/soc/boot/boot_sd.S`, 848 byte) |
| SRAM | 8 KiB ở `0x10000000`; ASIC: 4 macro `sky130_sram_2kbyte_1rw1r_32x512_8` |
| Ngoại vi, boot, firmware | UART 1 Mbaud, timer0, ctrl, SPIMaster thẻ SD; ảnh từ sector 64; firmware kit (4 phép kiểm) |

Ước lượng tỉ lệ (từ số của `litex-soc-mini` và `ascon-core`, chưa đo trên SoC này): 4 macro khoảng 1,14 mm² cell, logic
SoC khoảng 0,17 mm², Ascon 0,049 mm² và 9,96 mW. Macro chiếm khoảng 84 % diện tích cell và cố định theo spec, nên phần
giảm được nằm ở die, wrapper và lõi Ascon.

## Lệnh lần 2

```bash
python scripts/chia-up-blocks.py --fpga --asic --litex
```

```bash
python flow/run.py projects/ascon-soc baseline
```

Kết quả: `~/chia_demo/ascon-soc/<run_id>/`. Chạy thử nhanh: thêm `--stages gen,sim`. Ước khoảng 1–1,5 giờ (chưa kiểm
chứng: soc-mini 2 macro 55 phút, picorv32-soc 8 macro có LVS 2 giờ).

## Chuẩn bị (người dùng tự làm)

### A. Vector từ lần 1

Mục đích: gate đúng/sai của lần 3 và lần 4 lấy từ IP đã kiểm, agent không tự viết.

1. Vector hiện nằm cứng trong `projects/ascon-core/sim/tb_ascon_core.sv` (khoảng dòng 242: key, nonce, AD 8 byte, PT 8
   byte, CT và tag mong đợi). Chỉ có 1 bộ.
2. Thêm vài bộ phủ các nhánh của lõi: không AD, AD nhiều block, message đúng 16 byte, message lẻ (không chia hết 4),
   tag sai (auth phải ra 0). Giá trị mong đợi lấy từ mô hình tham chiếu Ascon-AEAD128 (ví dụ gói `pyascon`, hoặc
   KAT chính thức của NIST SP 800-232), không lấy từ lõi.
3. Cho testbench IP chạy hết các bộ đó và PASS (chạy lại baseline `ascon-core`, hoặc `--stages sim`).
4. Xuất cùng các bộ đó thành header C, ví dụ `projects/ascon-soc/soc/fw/ascon_vectors.h` (mảng byte + độ dài + cờ
   tag đúng/sai). Ghi sha256 của file vào README để sau này biết agent không sửa.

### B. Ghép tay Ascon vào SoC (mẫu cho lần 3)

1. **Chép IP**: `ascon_core.sv` và `ascon_pkg.svh` vào `projects/ascon-soc/soc/ip/`. Để trong `soc/` vì flow chỉ chép các
   thư mục `rtl sim fpga asic soc` vào thư mục chạy, và `litex_gen.py` chạy với thư mục hiện tại là `soc/`. Không để
   trong `rtl/`: bước gen chép nguồn vào `rtl/` của lần chạy, trùng đường dẫn sẽ lỗi. Ghi sha256 để so với `ascon-core`.
2. **Wrapper CSR** (khuyên viết bằng Migen ngay trong Python, kiểu LiteX): `CSRStorage` cho key, bdi, điều khiển (type,
   eot, eoi, valid byte), `CSRStatus` cho trạng thái (key_ready, bdi_ready, bdo_valid, auth_valid, auth) và bdo,
   `Instance("ascon_core", ...)`. Những chỗ dễ sai:
   - `rst` của lõi tích cực mức thấp, bất đồng bộ: nối `~ResetSignal("sys")`.
   - valid/ready: ghi CSR (`.re`) bật valid, giữ tới khi lõi báo ready thì hạ. CPU đọc trạng thái trước khi ghi tiếp.
   - bdo: chốt khi `bdo_valid`, `bdo_ready` chỉ lên khi chỗ chốt trống; CPU đọc xong ghi một CSR "pop" để giải phóng
     (`CSRStatus` không báo lúc bị đọc).
   - Ưu tiên diện tích và công suất: polling, không ngắt, không FIFO, không DMA; khi rảnh giữ đầu vào lõi đứng yên.
3. **Móc vào flow** (`flow/kit/soc/litex_gen.py`, `flow/project.py`): thêm khoá kiểu `soc.ip` (danh sách file, tên
   wrapper), mặc định rỗng để các project khác không đổi. Khi có thì `platform.add_source(...)` từng file và
   `self.add_module(...)`/`add_csr` cho wrapper. Kiểm:
   - `.svh` không phải nguồn biên dịch: `ascon_core.sv` có `` `include "ascon_pkg.svh" `` nên file này phải nằm cùng
     `rtl/` của lần chạy và có trong include path của Verilator, xsim, Vivado, Yosys. `litex_gen.py` hiện chỉ chép file
     `verilog`/`systemverilog` sang `rtl/`.
   - Tên module `register` trong `ascon_core.sv` khá chung, kiểm không trùng module nào LiteX sinh ra.
   - Sửa `flow/` là phần dùng chung: sửa trên `demo`, chạy lại `litex-soc-mini` `--stages gen,sim` để chắc không hỏng.
4. **Firmware**: chép `flow/kit/soc/fw/` sang `projects/ascon-soc/soc/fw/` (flow dùng bản của project khi có). Thêm
   `ascon_test()` dùng hàm CSR trong `generated/csr.h` (dạng `ascon_<tên>_write/_read`), chạy hết vector của mục A, in
   `ascon test: ok` hoặc `ascon test: FAIL`. Đo một tải chuẩn bằng timer0, in `ASCON CYCLES: <n>`. Giữ 4 phép kiểm cũ.
   Firmware + `.bss` + stack phải dưới 8 KiB.
5. **project.yaml**: thêm `"ascon test: ok"` vào `sim.pass_patterns`, `ascon_test` vào `agent.fw_keep`, sửa
   `agent.description` (có lõi Ascon, địa chỉ CSR).
6. **Chạy**: `--stages gen,sim` trước, rồi `--stages gen,sim,fpga`, cuối cùng baseline đủ. Số của lần này là mốc
   "ghép tay" để so với bản agent ở lần 3.

### C. Phần flow cho lần 3 và lần 4 (sau khi B chạy được)

- Chế độ agent ghép IP: agent chỉ được sửa wrapper và firmware; file trong `soc/ip/` và `ascon_vectors.h` kiểm sha256,
  khác thì loại vòng.
- Judge theo ưu tiên của project (ví dụ `agent.priority: [area, power]`): diện tích cell, die, công suất ASIC; LUT+FF và
  P động SAIF trên FPGA. WNS chỉ cần qua gate 100 MHz. `ASCON CYCLES` được chậm tối đa một hệ số chọn trước (ví dụ 2×).
- Lần 3 chấm bằng Sim + FPGA, ASIC chỉ chạy cho bản chọn (mỗi vòng ASIC có thể 1–2,5 giờ).
- Khối `claude` của cluster cần GCC RISC-V và Verilator để agent tự thử trước khi nộp.

## Trạng thái

- 15/12/2026: tạo project (lần 2). Sandbox (GCC RISC-V 13.2, Verilator): gen + Sim PASS 6/6, 1 368 294 chu kỳ,
  firmware kit 1 488 byte, boot ROM 848 byte, SRAM tách 4 macro (2048 word). Chưa chạy trên cluster.
