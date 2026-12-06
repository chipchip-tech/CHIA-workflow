# program_flash.tcl - nạp out/fpga_top.mcs vào SPI flash của Arty A7-100T qua cáp USB của board (chạy trên máy cắm board):
#   vivado -mode batch -nojournal -source program_flash.tcl -tclargs <fpga_top.mcs> [<flash part>]
# <flash part> mặc định s25fl128sxxxxxx0-spi-x1_x2_x4 (Arty Rev D/E ghi Spansion S25FL128S); board dùng chip khác thì
# xem tên in trên chip, tra `get_cfgmem_parts *128*` rồi truyền vào. Sau khi nạp xong, FPGA tự cấu hình lại từ flash.
set mcs  [lindex $argv 0]
set part [expr {[llength $argv] > 1 ? [lindex $argv 1] : "s25fl128sxxxxxx0-spi-x1_x2_x4"}]
open_hw_manager
connect_hw_server
open_hw_target
set dev [lindex [get_hw_devices xc7a100t_0] 0]
current_hw_device $dev
refresh_hw_device -update_hw_probes false $dev
create_hw_cfgmem -hw_device $dev [lindex [get_cfgmem_parts $part] 0]
set mem [get_property PROGRAM.HW_CFGMEM $dev]
set_property PROGRAM.ADDRESS_RANGE  {use_file} $mem
set_property PROGRAM.FILES          [list $mcs] $mem
set_property PROGRAM.UNUSED_PIN_TERMINATION {pull-none} $mem
set_property PROGRAM.BLANK_CHECK  0 $mem
set_property PROGRAM.ERASE        1 $mem
set_property PROGRAM.CFG_PROGRAM  1 $mem
set_property PROGRAM.VERIFY       1 $mem
set_property PROGRAM.CHECKSUM     0 $mem
create_hw_bitstream -hw_device $dev [get_property PROGRAM.HW_CFGMEM_BITFILE $dev]
program_hw_devices $dev
refresh_hw_device $dev
program_hw_cfgmem -hw_cfgmem $mem
# Cấu hình lại FPGA từ flash (như bấm nút PROG).
boot_hw_device $dev
puts "PROGRAM_DONE"
close_hw_manager
