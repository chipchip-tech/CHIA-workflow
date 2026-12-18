# periph-soc: SoC LiteX mẫu cho khoá `soc.blocks`

Mục tiêu: một SoC dùng đủ 6 loại ngoại vi mà `flow/` gắn được từ `project.yaml` (khoá `soc.blocks`, 18/12/2026), làm mẫu
cho project khác. Phần lõi như `litex-soc-mini`: VexRiscv minimal, ROM 1 KiB chỉ chứa boot ROM, SRAM 8 KiB (ASIC: 4 macro
2 KiB), boot từ thẻ SD, UART 1 Mbaud, firmware của kit.

## Khối thêm

| Khối | Khai báo | Cổng top | Testbench kiểm thế nào |
|---|---|---|---|
| `gpio` | `{type: gpio, width: 8}` | `gpio_o[7:0]`, `gpio_i[7:0]` | nối ra → vào; firmware ghi 3 mẫu rồi đọc lại |
| `spi0` | `{type: spi, freq_mhz: 10}` | `spi0_clk`, `spi0_cs_n`, `spi0_mosi`, `spi0_miso` | model slave trả 0xa5, rồi đảo bit byte trước |
| `i2c0` | `{type: i2c}` | `i2c0_scl`, `i2c0_sda_o`, `i2c0_sda_i` | model EEPROM ở 0x50: ghi 2 byte, đọc lại, 0x51 phải NACK |
| `pwm0` | `{type: pwm}` | `pwm0` | testbench đo duty: firmware đặt 25/100, phải được 250 ± 2 trên 1 000 chu kỳ |
| `timer1` | `{type: timer}` | không | firmware đếm lùi như `timer_test` |
| `uart1` | `{type: uart, baud: 1000000}` | `uart1_tx`, `uart1_rx` | nối tx → rx; firmware gửi 2 byte rồi đọc lại |

Bảng đầy đủ các loại, khoá và giới hạn: `flow/README.md`, mục "Khối thêm theo danh sách".

## Lệnh

```bash
python flow/run.py projects/periph-soc baseline
```

```bash
python flow/run.py projects/periph-soc agent --rounds 2
```

Lệnh `board` chưa chạy được với project này: vỏ `fpga_top` của kit chưa gán chân cho các khối thêm.

## Trạng thái

- 18/12/2026, sandbox (LiteX trong scratchpad, Verilator 5.020, GCC RISC-V 13.2): gen + Sim PASS sau 2 372 917 chu kỳ,
  firmware 3 280 byte, cả 5 dòng `<tên> test: ok` và `TB: pwm0 duty 250/1000 ok`; lint RTL (`verilator --lint-only
  -Wall`) 0 lỗi. Thử ngược từng khối, mỗi lần làm hỏng một model trong testbench: GPIO đảo 1 bit, SPI đổi byte đầu,
  I2C đổi địa chỉ, UART cắt vòng thì đúng khối đó in `test: FAIL`; PWM đổi mức chuẩn thì testbench in `RESULT: FAIL
  pwm0 duty` và không in PASS.
- Chưa chạy trên cluster: FPGA (Vivado), ASIC (ORFS, 4 macro SRAM, thêm 22 chân), GLS trên netlist chưa kiểm.
