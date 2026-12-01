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
| asic | asic (GLS ở chipyard) | ORFS sky130hd, ROM/SRAM thành logic/flip-flop (`SYNTH_MEMORY_MAX_BITS = 65536`), DRC ‖ LVS ‖ STA ‖ GLS |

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
  `CHIA FW DONE` sau 121 111 chu kỳ, 69 ký tự UART, 10,7 s cả build. FPGA, ASIC chưa chạy.
