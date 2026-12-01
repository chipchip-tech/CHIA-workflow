# litex-soc: SoC LiteX cấu hình mặc định qua flow

Project mẫu cho bước **gen** của `flow/`: thay vì RTL viết tay, LiteX sinh SoC rồi các bước sau dùng Verilog đó như một
khối RTL bình thường. Project chỉ có `project.yaml` (`soc.framework: litex`), không có RTL hay testbench.

## Mục tiêu

SoC mặc định (giống `litex_sim`): CPU VexRiscv (biến thể standard), ROM 128 KiB chứa BIOS, SRAM 8 KiB, UART 115200
baud, timer, clock 100 MHz. Đạt khi BIOS boot trong mô phỏng Verilator tới dấu nhắc `litex>` qua UART.

## Pha

| Bước | Khối | Việc | Gate |
|---|---|---|---|
| gen | litex | `soc/litex_gen.py` (kit): SoCCore trên platform chung (cổng `clk`, `rst`, `serial_tx`, `serial_rx`), BIOS biên dịch vào ROM, Verilog + `.init` chép vào `rtl/` | có Verilog, ROM có BIOS |
| sim | chipyard → verilator | lint `-Wall` (chế độ `errors`), Verilator build testbench UART do flow sinh, chạy tới `litex>` | `BIOS CRC passed` và `RESULT: PASS` |
| fpga, asic | | chưa làm (bộ nhớ ROM/SRAM cần macro hoặc thu nhỏ cho ASIC) | |

## Lệnh

Cluster cần khối litex (`docs/cluster-blocks.md` mục 6):

```bash
python scripts/chia-up-blocks.py --litex
```

```bash
python flow/run.py projects/litex-soc baseline
```

Kết quả: `~/chia_demo/litex-soc/<run_id>/`: `soc/` (log gen, build LiteX, `params.json`), `rtl/` (Verilog + `.init`),
`sim/` (testbench, `build/sim.log` có toàn bộ chữ BIOS in ra UART).

Đổi cấu hình trong `project.yaml`, ví dụ (cấu hình này chưa thử; mới thử cấu hình mặc định):

```yaml
soc:
  framework: litex
  cpu: picorv32
  sram_kib: 16
  uart_baud: 1000000
```

## Trạng thái

- 01/12/2026: thử trong sandbox (Ray cục bộ, LiteX 2026.08, Verilator 5.020, GCC RISC-V 13.2), `KẾT QUẢ: OK`: gen 3,7 s
  (BIOS 23 292 byte), sim_build 15 s, sim_run 47 s (BIOS CRC passed, `litex>` sau 30 906 370 chu kỳ, 824 ký tự UART;
  line 850/965, branch 1027/1190). Chưa chạy trên cluster.
