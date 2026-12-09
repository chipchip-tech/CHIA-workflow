## board_sdcard.xdc - Arty A7-100T (Rev D/E) với thẻ microSD qua Pmod MicroSD ở cổng JD (soc.boot: sdcard).
## Chân lấy từ master XDC của Digilent (Arty-A7-100-Master.xdc, cổng JD) và litex-boards (sdcard_pmod_io("pmodd")).
## flow/board.py chép file này thành <run_dir>/board/board.xdc.

## Clock 100 MHz, nút reset
set_property -dict {PACKAGE_PIN E3 IOSTANDARD LVCMOS33} [get_ports CLK100MHZ]
create_clock -name sys_clk -period 10.000 -waveform {0 5} [get_ports CLK100MHZ]
set_property -dict {PACKAGE_PIN C2 IOSTANDARD LVCMOS33} [get_ports ck_rst]

## UART qua FTDI (tên theo phía FTDI: uart_rxd_out là ngõ ra của FPGA)
set_property -dict {PACKAGE_PIN D10 IOSTANDARD LVCMOS33} [get_ports uart_rxd_out]
set_property -dict {PACKAGE_PIN A9  IOSTANDARD LVCMOS33} [get_ports uart_txd_in]

## Thẻ SD (SPI) ở JD1..JD4. Kéo lên CS#, MOSI, MISO: thẻ cần DI/CS# ở mức 1 lúc cấp clock khởi động,
## DO thả nổi khi thẻ chưa nói (SD Physical Layer Simplified Spec, chế độ SPI).
set_property -dict {PACKAGE_PIN D4 IOSTANDARD LVCMOS33 PULLUP TRUE} [get_ports sd_cs_n]
set_property -dict {PACKAGE_PIN D3 IOSTANDARD LVCMOS33 PULLUP TRUE} [get_ports sd_mosi]
set_property -dict {PACKAGE_PIN F4 IOSTANDARD LVCMOS33 PULLUP TRUE} [get_ports sd_miso]
set_property -dict {PACKAGE_PIN F3 IOSTANDARD LVCMOS33} [get_ports sd_sck]

## LED
set_property -dict {PACKAGE_PIN H5 IOSTANDARD LVCMOS33} [get_ports {led[0]}]
set_property -dict {PACKAGE_PIN J5 IOSTANDARD LVCMOS33} [get_ports {led[1]}]

## Cấu hình: bank 0 3,3 V, bitstream nạp từ SPI flash x4 của board (flash chỉ chứa bitstream)
set_property CFGBVS VCCO [current_design]
set_property CONFIG_VOLTAGE 3.3 [current_design]
set_property CONFIG_MODE SPIx4 [current_design]
set_property BITSTREAM.CONFIG.SPI_BUSWIDTH 4 [current_design]
set_property BITSTREAM.CONFIG.CONFIGRATE 33 [current_design]
set_property BITSTREAM.GENERAL.COMPRESS TRUE [current_design]

## I/O không đồng bộ: nút reset (SoC đồng bộ 2 flop), UART (1 Mbaud = 100 chu kỳ/bit, lấy mẫu giữa bit), LED.
set_false_path -from [get_ports {ck_rst uart_txd_in}]
set_false_path -to   [get_ports {uart_rxd_out led[*]}]

## Thẻ SD: SCK, CS#, MOSI đều do flop của SoC tạo (SPIMaster của LiteX, clock sys chia chẵn), ra chân thường.
## Ở 12,5 MHz mỗi nửa chu kỳ SCK là 4 chu kỳ sys = 40 ns; thẻ đổi DO sau cạnh xuống SCK (tODLY <= 14 ns), SoC lấy mẫu
## MISO ở cạnh lên kế tiếp. Ràng buộc chặn phần trễ TRONG FPGA; phần ngoài (Pmod + thẻ) lấy từ datasheet:
##   MISO: flop -> pad SCK <= 8 + dây Pmod ~1 + tODLY 14 + dây ~1 + pad -> flop <= 6 = 30 < 40 ns
##   CS/MOSI: flop -> pad <= 8 cùng đường với SCK (lệch nhau vài ns), thẻ tISU 5 ns, so với 40 ns.
set_max_delay -datapath_only -from [all_registers] -to [get_ports {sd_cs_n sd_mosi sd_sck}] 8.000
set_max_delay -datapath_only -from [get_ports sd_miso] -to [all_registers] 6.000
