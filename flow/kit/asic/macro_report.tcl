# macro_report.tcl - in vị trí macro (block) trong một .odb của ORFS: die/core, toạ độ, hướng, khoảng cách tới mép core,
# cạnh có chân tín hiệu quay về đâu, chân nguồn nối net nào, số via PDN của VDD/VSS rơi trên macro.
# Chạy (trong container asic):
#   ODB=<results>/3_place.odb /OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad -no_init -exit macro_report.tcl
read_db $::env(ODB)
set block [ord::get_db_block]
set dbu [$block getDefUnits]
proc um {v} { return [format %.2f [expr {double($v) / $::dbu}]] }
set die [$block getDieArea]
set core [$block getCoreArea]
puts "MACRO_REPORT die  [um [$die xMin]] [um [$die yMin]] [um [$die xMax]] [um [$die yMax]]"
puts "MACRO_REPORT core [um [$core xMin]] [um [$core yMin]] [um [$core xMax]] [um [$core yMax]]"
set cx [expr {([$core xMin] + [$core xMax]) / 2.0}]
set cy [expr {([$core yMin] + [$core yMax]) / 2.0}]

proc report_macro {inst} {
  global block dbu core cx cy
  set bb [$inst getBBox]
  puts "MACRO_REPORT inst [$inst getName] master [[$inst getMaster] getName] orient [$inst getOrient]\
 status [$inst getPlacementStatus]"
  puts "MACRO_REPORT bbox [um [$bb xMin]] [um [$bb yMin]] [um [$bb xMax]] [um [$bb yMax]]"
  puts "MACRO_REPORT gap_to_core left [um [expr {[$bb xMin] - [$core xMin]}]] right [um [expr {[$core xMax] - [$bb xMax]}]]\
 bottom [um [expr {[$bb yMin] - [$core yMin]}]] top [um [expr {[$core yMax] - [$bb yMax]}]]"
  # Cạnh của từng nhóm chân trong toạ độ die
  array unset side
  foreach it [$inst getITerms] {
    set mt [$it getMTerm]
    set name [$mt getName]
    set net [$it getNet]
    set netname [expr {$net eq "NULL" ? "-" : [$net getName]}]
    if {[$mt getSigType] in {POWER GROUND}} {
      puts "MACRO_REPORT power_pin $name -> $netname"
      continue
    }
    set r [$it getBBox]
    set s in
    if {[$r xMin] - [$bb xMin] < $dbu} { set s left } elseif {[$bb xMax] - [$r xMax] < $dbu} { set s right } \
      elseif {[$r yMin] - [$bb yMin] < $dbu} { set s bottom } elseif {[$bb yMax] - [$r yMax] < $dbu} { set s top }
    regsub {\[.*} $name "" grp
    set key "$grp:$s:[expr {$netname eq "-" ? "open" : "net"}]"
    if {[info exists side($key)]} { incr side($key) } else { set side($key) 1 }
  }
  foreach k [lsort [array names side]] { puts "MACRO_REPORT pins $k $side($k)" }
  # Hướng từ macro tới tâm core
  set mx [expr {([$bb xMin] + [$bb xMax]) / 2.0}]
  set my [expr {([$bb yMin] + [$bb yMax]) / 2.0}]
  puts "MACRO_REPORT core_center_from_macro dx [um [expr {$cx - $mx}]] dy [um [expr {$cy - $my}]]"
  # Via PDN của VDD/VSS nằm trong khung macro
  foreach nn {VDD VSS} {
    set net [$block findNet $nn]
    if {$net eq "NULL"} { puts "MACRO_REPORT pdn $nn: không có net"; continue }
    array unset vc
    foreach sw [$net getSWires] {
      foreach b [$sw getWires] {
        if {![$b isVia]} { continue }
        if {[$b xMax] < [$bb xMin] || [$b xMin] > [$bb xMax] || [$b yMax] < [$bb yMin] || [$b yMin] > [$bb yMax]} { continue }
        set tv [$b getTechVia]
        if {$tv ne "NULL"} { set vn [[$tv getBottomLayer] getName] } else { set vn [[[$b getBlockVia] getBottomLayer] getName] }
        if {[info exists vc($vn)]} { incr vc($vn) } else { set vc($vn) 1 }
      }
    }
    set txt ""
    foreach k [lsort [array names vc]] { append txt " $k->:$vc($k)" }
    puts "MACRO_REPORT pdn $nn vias_on_macro (lớp dưới):$txt"
  }
}

proc is_block {inst} {
  set m [$inst getMaster]
  if {![catch {$m getType} ty]} { return [string match "BLOCK*" $ty] }
  return [$m isBlock]
}
set n_block 0
foreach inst [$block getInsts] {
  if {[catch {is_block $inst} isb]} { puts "MACRO_REPORT ERR is_block: $isb"; break }
  if {!$isb} { continue }
  incr n_block
  if {[catch {report_macro $inst} err]} { puts "MACRO_REPORT ERR [$inst getName]: $err" }
}
puts "MACRO_REPORT blocks $n_block"
puts "MACRO_REPORT done"
