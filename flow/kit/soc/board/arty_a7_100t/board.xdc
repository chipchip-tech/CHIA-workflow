## board.xdc - Arty A7-100T (Rev D/E), chân lấy từ master XDC của Digilent (digilent-xdc, Arty-A7-100-Master.xdc).
## Kit flow/kit/soc/board/arty_a7_100t; chép nguyên vào <run_dir>/board/.

## Clock 100 MHz, nút reset
set_property -dict {PACKAGE_PIN E3 IOSTANDARD LVCMOS33} [get_ports CLK100MHZ]
create_clock -name sys_clk -period 10.000 -waveform {0 5} [get_ports CLK100MHZ]
set_property -dict {PACKAGE_PIN C2 IOSTANDARD LVCMOS33} [get_ports ck_rst]

## UART qua FTDI (tên theo phía FTDI: uart_rxd_out là ngõ ra của FPGA)
set_property -dict {PACKAGE_PIN D10 IOSTANDARD LVCMOS33} [get_ports uart_rxd_out]
set_property -dict {PACKAGE_PIN A9  IOSTANDARD LVCMOS33} [get_ports uart_txd_in]

## SPI flash cấu hình (SCK đi qua STARTUPE2 ra CCLK, không có ràng buộc chân)
set_property -dict {PACKAGE_PIN L13 IOSTANDARD LVCMOS33} [get_ports qspi_cs]
set_property -dict {PACKAGE_PIN K17 IOSTANDARD LVCMOS33} [get_ports qspi_dq0]
set_property -dict {PACKAGE_PIN K18 IOSTANDARD LVCMOS33} [get_ports qspi_dq1]
set_property -dict {PACKAGE_PIN L14 IOSTANDARD LVCMOS33} [get_ports qspi_dq2]
set_property -dict {PACKAGE_PIN M14 IOSTANDARD LVCMOS33} [get_ports qspi_dq3]

## LED
set_property -dict {PACKAGE_PIN H5 IOSTANDARD LVCMOS33} [get_ports {led[0]}]
set_property -dict {PACKAGE_PIN J5 IOSTANDARD LVCMOS33} [get_ports {led[1]}]

## Cấu hình: bank 0 3,3 V, nạp từ SPI flash x4
set_property CFGBVS VCCO [current_design]
set_property CONFIG_VOLTAGE 3.3 [current_design]
set_property CONFIG_MODE SPIx4 [current_design]
set_property BITSTREAM.CONFIG.SPI_BUSWIDTH 4 [current_design]
set_property BITSTREAM.CONFIG.CONFIGRATE 33 [current_design]
set_property BITSTREAM.GENERAL.COMPRESS TRUE [current_design]

## I/O không đồng bộ: nút reset (SoC đồng bộ 2 flop), UART (1 Mbaud = 100 chu kỳ/bit, lấy mẫu giữa bit), LED.
set_false_path -from [get_ports {ck_rst uart_txd_in}]
set_false_path -to   [get_ports {uart_rxd_out led[*]}]

## SPI flash: SCK do flop của SoC tạo (clock sys chia chẵn), CS/MOSI đổi ở cạnh xuống SCK, flash lấy mẫu ở cạnh lên;
## SoC lấy mẫu MISO trước cạnh xuống kế tiếp. Ở 12,5 MHz mỗi nửa chu kỳ SCK là 4 chu kỳ sys = 40 ns (đo trong sim:
## MISO phải đúng trong 2 chu kỳ sys = 20 ns sau cạnh xuống SCK ở 25 MHz, gấp đôi ở 12,5 MHz).
## Ràng buộc chặn phần trễ TRONG FPGA; phần ngoài lấy từ datasheet (README của kit):
##   MISO: route tới USRCCLKO ~3 + T_USRCCLKO 7,5 (DS181, -1) + bo mạch 0,6 + tV flash 8 + pad -> flop <= 6 = 25,1 < 40 ns
##   CS/MOSI: flop -> pad <= 8, flash tSU 2-3 ns, so với 40 ns.
set_max_delay -datapath_only -from [all_registers] -to [get_ports {qspi_cs qspi_dq0}] 8.000
set_max_delay -datapath_only -from [get_ports qspi_dq1] -to [all_registers] 6.000
