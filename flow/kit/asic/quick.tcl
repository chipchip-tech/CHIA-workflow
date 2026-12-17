# quick.tcl - đo ASIC nhanh sau place (bước agent integrate, 17/12/2026; cố định, agent không sửa). tasks_asic.asic_quick
# gọi qua ORFS: make ... run RUN_SCRIPT=<file này> RUN_LOG_NAME_STEM=quick
# Chưa có cây clock và dây thật: diện tích là diện tích instance sau place (gồm macro), công suất vector-less với RC ước
# lượng theo vị trí. Chỉ dùng để so hai bản với nhau, không thay số sign-off sau finish.
source $::env(SCRIPTS_DIR)/load.tcl
if {[llength [info args load_design]] >= 2} {
    load_design 3_place.odb 3_place.sdc
} else {
    load_design 3_place.odb
    if {[llength [all_clocks]] == 0} { read_sdc $::env(RESULTS_DIR)/3_place.sdc }
}
if {[info exists ::env(SET_RC_TCL)] && [file exists $::env(SET_RC_TCL)]} { catch { source $::env(SET_RC_TCL) } }
set par none
if {![catch { estimate_parasitics -placement }]} { set par placement }
proc val {cmd} { if {[catch {set v [uplevel 1 $cmd]}]} { return NA }; return $v }
set n NA
catch {
    set n 0
    foreach inst [[ord::get_db_block] getInsts] {
        if {![[$inst getMaster] isFiller] && [[$inst getMaster] getType] ne "CORE_WELLTAP"} { incr n }
    }
}
puts "QUICK parasitics=$par instances=$n setup_ws=[val {sta::worst_slack -max}]"
report_design_area
report_power
