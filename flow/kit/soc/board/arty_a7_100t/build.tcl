# build.tcl - vỏ board Arty A7-100T (kit flow/kit/soc/board/arty_a7_100t), chạy trong <run_dir>/board/:
#   vivado -mode batch -nojournal -log out/vivado.log -source build.tcl -tclargs <flash_offset> [<firmware.bin>]
# Dùng chung cho SoC LiteX (vỏ của kit) và project RTL (vỏ của project, fpga.board_dir). Ra: out/fpga_top.bit,
# out/post_route.dcp, out/funcsim.v (GLS), reports/*.rpt, out/fpga_top.mcs để nạp SPI flash: bitstream ở 0x0, thêm ảnh
# firmware ở flash_offset nếu có firmware.bin (SoC boot spiflash; boot sdcard: chỉ bitstream, firmware nằm trên thẻ). synth_opts.tcl (nếu có, project RTL) đặt synth_args.
set part  xc7a100tcsg324-1
set top   fpga_top
set flash_off [lindex $argv 0]
set fw_bin    [lindex $argv 1]
file mkdir out reports
# $readmemh của ROM/SRAM đọc file .init theo thư mục chạy.
foreach f [glob -nocomplain ../rtl/*.init] { file copy -force $f . }
set fh [open sources.f]
set srcs {}
foreach ln [split [read $fh] "\n"] { set ln [string trim $ln]; if {$ln ne "" && [string index $ln 0] ne "#"} { lappend srcs $ln } }
close $fh
read_verilog -sv $srcs
read_xdc board.xdc
set synth_args {}
if {[file exists synth_opts.tcl]} { source synth_opts.tcl }
synth_design -top $top -part $part {*}$synth_args
report_utilization -file reports/post_synth_util.rpt
opt_design
place_design
route_design
report_utilization       -file reports/util.rpt
report_utilization       -hierarchical -file reports/util_hier.rpt
report_timing_summary    -max_paths 10 -file reports/timing.rpt
if {[llength [get_ports -quiet qspi_cs]]} {
    report_timing -from [all_registers] -to [get_ports {qspi_cs qspi_dq0}] -max_paths 4 -file reports/spi_out.rpt
    report_timing -from [get_ports qspi_dq1] -max_paths 4 -file reports/spi_in.rpt
} elseif {[llength [get_ports -quiet sd_cs_n]]} {
    report_timing -from [all_registers] -to [get_ports {sd_cs_n sd_mosi sd_sck}] -max_paths 4 -file reports/spi_out.rpt
    report_timing -from [get_ports sd_miso] -max_paths 4 -file reports/spi_in.rpt
}
report_io                -file reports/io.rpt
report_clock_utilization -file reports/clock_util.rpt
report_power             -file reports/power.rpt
report_methodology       -file reports/methodology.rpt
report_drc               -file reports/drc.rpt
write_checkpoint -force out/post_route.dcp
write_verilog -force -mode funcsim out/funcsim.v
write_bitstream -force out/$top.bit
# SPI x4, 16 MiB (128 Mbit): bitstream từ 0x0, firmware từ flash_offset. write_cfgmem báo lỗi nếu hai vùng chồng nhau.
if {$fw_bin ne ""} {
    write_cfgmem -force -format mcs -size 16 -interface SPIx4 \
        -loadbit "up 0x0 out/$top.bit" -loaddata [list up [format 0x%08x $flash_off] $fw_bin] \
        -file out/$top.mcs
} else {
    write_cfgmem -force -format mcs -size 16 -interface SPIx4 -loadbit "up 0x0 out/$top.bit" -file out/$top.mcs
}
puts "BUILD_DONE"
