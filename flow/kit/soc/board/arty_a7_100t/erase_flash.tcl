# erase_flash.tcl - xoá sạch SPI flash của Arty A7-100T (chạy trên máy cắm board):
#   vivado -mode batch -nojournal -source erase_flash.tcl [-tclargs <flash part>]
# Sau khi xoá, bật nguồn FPGA không có gì để nạp (LED DONE tắt): mỗi lần dùng board thì nạp bitstream qua JTAG
# (program_jtag.tcl, mất khi tắt nguồn). <flash part> như program_flash.tcl. Xoá 16 MiB mất khoảng 1-2 phút.
set part [expr {[llength $argv] > 0 ? [lindex $argv 0] : "s25fl128sxxxxxx0-spi-x1_x2_x4"}]
open_hw_manager
connect_hw_server
open_hw_target
set dev [lindex [get_hw_devices xc7a100t_0] 0]
current_hw_device $dev
refresh_hw_device -update_hw_probes false $dev
create_hw_cfgmem -hw_device $dev [lindex [get_cfgmem_parts $part] 0]
set mem [get_property PROGRAM.HW_CFGMEM $dev]
set_property PROGRAM.ADDRESS_RANGE  {entire_device} $mem
set_property PROGRAM.FILES          {} $mem
set_property PROGRAM.BLANK_CHECK  0 $mem
set_property PROGRAM.ERASE        1 $mem
set_property PROGRAM.CFG_PROGRAM  0 $mem
set_property PROGRAM.VERIFY       0 $mem
set_property PROGRAM.CHECKSUM     0 $mem
# Nạp bitstream trung gian của Vivado để FPGA nói chuyện được với flash (FPGA mất cấu hình hiện tại).
create_hw_bitstream -hw_device $dev [get_property PROGRAM.HW_CFGMEM_BITFILE $dev]
program_hw_devices $dev
refresh_hw_device $dev
program_hw_cfgmem -hw_cfgmem $mem
puts "ERASE_DONE"
close_hw_manager
