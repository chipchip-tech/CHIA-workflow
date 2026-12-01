# litex-soc-mini: SoC LiteX nhỏ, firmware trong ROM, đủ 4 bước

Bản thu nhỏ của `projects/litex-soc/` để chạy được đủ gen → Sim → FPGA → ASIC (GLS và ORFS trong thời gian hợp lý), và
làm nền cho agent SoC sau này (agent sửa firmware ở bước Sim, cấu hình SoC ở FPGA/ASIC; chưa làm).

## Cấu hình

| Thành phần | Giá trị |
|---|---|
| CPU | VexRiscv `minimal` (RV32I, không cache, không MUL/DIV) |
| ROM | 8 KiB ở `0x0`, chứa firmware (không BIOS) |
| SRAM | 1 KiB ở `0x10000000` (`.data`, `.bss`, stack) |
| Bus | Wishbone 32 bit (mặc định LiteX), CSR ở `0xf0000000` |
| Ngoại vi | ctrl, UART 1 Mbaud, timer0; không identifier, không DRAM |
| Cổng | `clk`, `rst`, `serial_tx`, `serial_rx`; clock 10 ns cho cả Sim, FPGA, ASIC |

Firmware: `flow/kit/soc/fw/` (`main.c`, `Makefile`, `linker.ld`; project tự đặt `soc/fw/` thì dùng bản đó). In
`cpu test: ok` (xorshift32 1000 bước), `sram test: ok` (ghi/đọc word và byte), `timer test: ok` (đếm lùi, cờ zero),
rồi `CHIA FW DONE`. Gate Sim: đủ 3 dòng kiểm + `RESULT: PASS`, không có `test: FAIL`, trong `max_cycles` 500 000.

## Pha

| Bước | Khối | Việc |
|---|---|---|
| gen | litex | LiteX dựng SoC, biên dịch thư viện phần mềm (không BIOS), make firmware → `fw.bin` nạp vào ROM, Verilog + `.init` vào `rtl/` |
| sim | chipyard → verilator | lint, Verilator, testbench UART tới `CHIA FW DONE`; coverage line/branch toàn SoC |
| fpga | vivado | out-of-context `xc7a100tcsg324-1`, 100 MHz, SAIF + GLS bằng testbench UART trên netlist |
| asic | asic (GLS ở chipyard) | ORFS sky130hd, ROM/SRAM thành logic/flip-flop (`SYNTH_MEMORY_MAX_BITS = 65536`), utilization 30 %, density 0,5, mỗi bước make tối đa 4 giờ; DRC ‖ LVS ‖ STA ‖ GLS |

## Lệnh

```bash
python scripts/chia-up-blocks.py --fpga --asic --litex
```

```bash
python flow/run.py projects/litex-soc-mini baseline
```

## Trạng thái

- 01/12/2026: thử gen + Sim trong sandbox (LiteX 2026.08, GCC RISC-V 13.2, Verilator 5.020, không qua Ray): firmware
  4 912 byte (ROM 2 048 từ, phần lớn là `isr` của libbase), RTL `litex_soc.v` + `VexRiscv_Min.v`; Sim PASS 4/4,
  `CHIA FW DONE` sau 121 111 chu kỳ, 69 ký tự UART, 10,7 s cả build.
- 01/12/2026 15:32, baseline trên cluster (`KẾT QUẢ: DỪNG ở asic_route`):
  - gen 2,2 s (GCC 10.2 của image: firmware 4 904 byte). Sim PASS 4/4, lint không lỗi (284 cảnh báo), coverage
    line 520/825, branch 517/738.
  - FPGA OOC 100 MHz 78 s: LUT 1 305, FF 1 190, WNS 0,617 / WHS 0,038 ns (Fmax ước lượng 106,6 MHz), P động SAIF
    23,97 mW (tổng 108,1 mW, net khớp 69 %), methodology critical 0, GLS PASS 4/4.
  - ASIC: synth 42 s, floorplan 40 s, place 58 s, CTS 18 s; route hết 3 600 s ở vòng detailed route thứ 3 (vi phạm
    37 045 → 33 693 → 12 903, phần lớn short và spacing trên met1). Đã nới `utilization` 40 → 30, `place_density`
    0,65 → 0,5 và thêm `asic.stage_timeout_s` 14 400; chưa chạy lại.
