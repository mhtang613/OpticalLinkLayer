open_project /shared/mhtang/build/opennic-lm/au250/open_nic_shell/open_nic_shell.xpr
foreach {run strat} {impl_pe Performance_Explore impl_eto Performance_ExtraTimingOpt} {
  if {[llength [get_runs -quiet $run]]} { delete_runs $run }
  create_run $run -parent_run synth_1 -flow {Vivado Implementation 2022} -strategy $strat
  set_property STEPS.POST_ROUTE_PHYS_OPT_DESIGN.IS_ENABLED true [get_runs $run]
  set_property STEPS.POST_ROUTE_PHYS_OPT_DESIGN.ARGS.DIRECTIVE AggressiveExplore [get_runs $run]
}
launch_runs impl_pe impl_eto -to_step write_bitstream -jobs 16
foreach run {impl_pe impl_eto} { wait_on_run $run }
foreach run {impl_pe impl_eto} {
  puts "RUN $run status=[get_property STATUS [get_runs $run]] WNS=[get_property STATS.WNS [get_runs $run]] WHS=[get_property STATS.WHS [get_runs $run]] dir=[get_property DIRECTORY [get_runs $run]]"
}
close_project
