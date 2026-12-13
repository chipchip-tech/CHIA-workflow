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
| fpga | vivado | out-of-context `xc7a100tcsg324-1` (flow sinh `build.tcl`, ROM vào BRAM), công suất SAIF + GLS bằng testbench UART trên netlist sau route | route xong, clock đúng, SAIF, GLS PASS |
| asic | asic (GLS ở chipyard) | ORFS sky130hd, `config.mk` tự sinh + `SYNTH_MEMORY_MAX_BITS` (ROM/SRAM thành logic/flip-flop), DRC (deck precheck efabless, cần `~/tools/sram_lib/decks/sky130A_mr.drc`) ‖ LVS ‖ STA ‖ GLS | như project RTL, DRC theo precheck |

Cấu hình mặc định chạy đủ 4 bước để lấy baseline; chưa chạy FPGA/ASIC lần nào. Dự đoán: GLS cần 30,9 triệu chu kỳ
nên có thể quá `sim.gls_timeout_s` (600 s); ASIC với ROM 128 KiB + SRAM 8 KiB có thể rất lâu hoặc hết RAM, và ở 10 ns
sky130 khó đạt setup. Nếu vậy sẽ thu nhỏ cấu hình (firmware ngắn thay BIOS, bộ nhớ nhỏ).

## Lệnh

Cluster cần khối litex, vivado, asic (`docs/cluster-blocks.md` mục 6):

```bash
python scripts/chia-up-blocks.py --fpga --asic --litex
```

```bash
python flow/run.py projects/litex-soc baseline
```

Kết quả: `~/chia_demo/litex-soc/<run_id>/`: `soc/` (log gen, build LiteX, `params.json`), `rtl/` (Verilog + `.init`),
`sim/` (testbench, `build/sim.log` có toàn bộ chữ BIOS in ra UART), `fpga/`, `asic/`. Chỉ một phần:
`--stages gen,sim`, `--stages gen,sim,asic` (gen luôn phải có).

Đổi cấu hình trong `project.yaml`, ví dụ (cấu hình này chưa thử; mới thử cấu hình mặc định):

```yaml
soc:
  framework: litex
  cpu_variant: lite
  sram_kib: 16
  uart_baud: 1000000
```

PicoRV32 không dùng được khi chưa cài thêm gói `pythondata-cpu-picorv32` (LiteX cấu hình `standard` không có; danh
sách CPU có sẵn: `flow/README.md`, mục SoC).

## Trạng thái

- 01/12/2026: thử trong sandbox (Ray cục bộ, LiteX 2026.08, Verilator 5.020, GCC RISC-V 13.2), `KẾT QUẢ: OK`: gen 3,7 s
  (BIOS 23 292 byte), sim_build 15 s, sim_run 47 s (BIOS CRC passed, `litex>` sau 30 906 370 chu kỳ, 824 ký tự UART;
  line 850/965, branch 1027/1190). Chưa chạy trên cluster.
- 01/12/2026 14:48, cluster thật, cấu hình mặc định đủ 4 bước: `DỪNG ở fpga`. gen 2,6 s (BIOS 24 428 byte, GCC RISC-V
  10.2 của apt), sim_build 7,8 s, sim_run 25 s PASS (Verilator 5.022: line 634/965, branch 953/1190). FPGA OOC
  `xc7a100tcsg324-1` 100 MHz: LUT 2 158, FF 1 704, WNS 1,163 / WHS 0,027 ns (Fmax ước lượng 113 MHz), methodology chỉ
  Warning (SYNTH-6, TIMING-18), công suất vector-less động 63 mW. GLS + SAIF trên netlist quá 600 s (mới in khoảng 60
  ký tự banner), nên FAIL. Đã tăng `sim.gls_timeout_s` lên 12 giờ (timeout của Vivado/Verilator trong task theo đó).
  ASIC chưa chạy.
