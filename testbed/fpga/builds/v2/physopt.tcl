open_checkpoint /shared/mhtang/build/opennic-lm/au250/open_nic_shell/open_nic_shell.runs/impl_1/open_nic_shell_routed.dcp
phys_opt_design -directive AggressiveExplore
report_timing_summary -max_paths 10 -file /shared/mhtang/build/opennic-lm/v2-artifacts/timing_physopt.rpt
set wns [get_property SLACK [get_timing_paths -max_paths 1 -nworst 1 -setup]]
set whs [get_property SLACK [get_timing_paths -max_paths 1 -nworst 1 -hold]]
puts "PHYSOPT_WNS=$wns WHS=$whs"
if {$wns >= 0 && $whs >= 0} {
  write_checkpoint -force /shared/mhtang/build/opennic-lm/v2-artifacts/open_nic_shell_physopt.dcp
  write_bitstream -force /shared/mhtang/build/opennic-lm/v2-artifacts/open_nic_shell.bit
  puts "BITSTREAM_WRITTEN"
} else {
  write_checkpoint -force /shared/mhtang/build/opennic-lm/v2-artifacts/open_nic_shell_physopt.dcp
  puts "TIMING_STILL_FAILS"
}
