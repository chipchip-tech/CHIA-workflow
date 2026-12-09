# program_jtag.tcl - nạp out/fpga_top.bit thẳng vào FPGA qua JTAG (mất khi tắt nguồn; nhanh, không đụng SPI flash).
# Chạy trên máy cắm board:
#   vivado -mode batch -nojournal -source program_jtag.tcl -tclargs out/fpga_top.bit
# Nạp lâu dài (tự chạy khi bật nguồn, jumper MODE JP1 cắm): program_flash.tcl với out/fpga_top.mcs.
set bit [lindex $argv 0]
open_hw_manager
connect_hw_server
open_hw_target
set dev [lindex [get_hw_devices xc7a100t_0] 0]
current_hw_device $dev
set_property PROGRAM.FILE $bit $dev
program_hw_devices $dev
puts "PROGRAM_DONE"
close_hw_manager
