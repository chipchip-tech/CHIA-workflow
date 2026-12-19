# power_saif.tcl (bản out-of-context của kit) - công suất theo hoạt động thật VÀ mô phỏng gate-level của khối đã route.
# Cố định, agent không sửa. flow (tasks_fpga.fpga_build) gọi sau build.tcl:
#   cd <run_dir>/fpga && vivado -mode batch -nojournal -log out/power.log -source power_saif.tcl -tclargs <chu kỳ ns> <số chu kỳ>
# 1. netlist chức năng sau route (out/funcsim.v);
# 2. xsim chạy CHÍNH testbench của bước Sim (sim_cfg.tcl: tb_top, dut_inst, tb_files, inc_dirs; define GLS) trên netlist
#    đó tới $finish, ghi SAIF của instance DUT (xsim_pw/act.saif) và log (xsim_pw/xsim.log: flow đọc PASS/FAIL làm GLS);
#    Có ảnh tải công suất (../rtl/*_flash_power.init, SoC LiteX từ 05/12/2026): chạy 2 lần, lần GLS với ảnh firmware test
#    (xsim_pw/xsim.log, không SAIF) và lần SAIF với +bootimg=<ảnh tải> (xsim_pw/xsim_power.log), để agent sửa firmware test
#    không làm đổi số công suất;
# 3. read_saif vào bản đã route, report_power (mW) -> reports/power_saif.rpt.
# Số chu kỳ không dùng (testbench tự quyết thời lượng); giữ tham số để cùng lời gọi với bản có vỏ board.
source sim_cfg.tcl
set here [pwd]

open_checkpoint out/post_route.dcp
write_verilog -mode funcsim -force out/funcsim.v

file delete -force xsim_pw
file mkdir xsim_pw
set fh [open xsim_pw/saif.tcl w]
puts $fh "open_saif act.saif"
puts $fh "set objs \[get_objects -quiet -r /$tb_top/$dut_inst/*\]"
puts $fh "if {\[llength \$objs\] == 0} { puts \"SAIF_SCOPE: không thấy /$tb_top/$dut_inst\"; set objs \[get_objects -quiet -r /*\] }"
puts $fh "puts \"SAIF_OBJECTS: \[llength \$objs\]\""
puts $fh "log_saif \$objs"
puts $fh "run -all"
puts $fh "close_saif"
puts $fh "quit"
close $fh

set incs {}
foreach d $inc_dirs { lappend incs -i $d }
if {![info exists sim_timeout]} { set sim_timeout 600 }
cd xsim_pw
# \$readmemh của testbench (ví dụ ảnh SPI flash rtl/<dut>_flash.init của SoC LiteX) đọc theo thư mục chạy xsim.
foreach f [glob -nocomplain ../../rtl/*.init] { file copy -force $f . }
exec xvlog -nolog -sv -d GLS {*}$incs ../out/funcsim.v {*}$tb_files $::env(XILINX_VIVADO)/data/verilog/src/glbl.v >& xvlog.log
exec xelab -nolog -debug typical --timescale 1ns/1ps -L unisims_ver -s tbp $tb_top glbl >& xelab.log
# -onfinish stop: $finish của testbench dừng mô phỏng nhưng vẫn chạy tiếp close_saif. timeout: testbench treo trên
# netlist thì dừng sau sim_timeout giây (thay vì giữ khối vivado tới khi job hết giờ).
proc run_xsim {log batch args} {
    global sim_timeout
    set rc [catch {exec timeout $sim_timeout xsim -nolog -onfinish stop tbp {*}$args -tclbatch $batch >& $log} msg]
    if {$rc && [string match "*CHILDSTATUS* 124*" $::errorCode]} {
        set fh [open $log a]; puts $fh "\nGLS_TIMEOUT: xsim chạy quá $sim_timeout s (testbench treo trên netlist?)"; close $fh
    }
}
set power_img [lsort [glob -nocomplain *_flash_power.init *_sdcard_power.init]]
if {[llength $power_img] == 1} {
    set fh [open run.tcl w]; puts $fh "run -all"; puts $fh "quit"; close $fh
    run_xsim xsim.log run.tcl
    run_xsim xsim_power.log saif.tcl -testplusarg bootimg=[lindex $power_img 0]
} else {
    run_xsim xsim.log saif.tcl
}
cd $here
set saif_ok 0
if {[file exists xsim_pw/act.saif]} {
    set fh [open xsim_pw/act.saif]; set saif [read $fh]; close $fh
    set saif_ok [expr {[regexp {\(DURATION\s+([0-9]+)\)} $saif -> dur] && $dur > 0}]
}
if {!$saif_ok} {
    set slog [expr {[file exists xsim_pw/xsim_power.log] ? "xsim_pw/xsim_power.log" : "xsim_pw/xsim.log"}]
    set fh [open $slog]; set log [read $fh]; close $fh
    puts "SAIF_MISSING: xsim không ghi được hoạt động vào xsim_pw/act.saif. Cuối xsim.log:\n[string range $log end-3000 end]"
    exit 1
}
# xsim ghi tên escaped identifier của netlist (ví dụ \prod[0][11]_i_17_n_0 trong funcsim.v) thành
# "\\prod\[0\]\[11\]_i_17_n_0\ " mà read_saif không ghép được, net bị gán toggle mặc định. Bỏ "\\" đầu và "\ " cuối
# trước khi đọc (19/12/2026, cnn-core chạy thật: 752 -> 2076 trên 2171 net khớp); bản gốc giữ ở xsim_pw/act.saif.
regsub -all {\\\\([^ ()]*)\\ } $saif {\1 } saif_fix
set fh [open xsim_pw/act_fix.saif w]; puts -nonewline $fh $saif_fix; close $fh
read_saif -strip_path $tb_top/$dut_inst xsim_pw/act_fix.saif
set_units -power mW
report_power -hierarchical_depth 3 -file reports/power_saif.rpt
puts "POWER_DONE"
