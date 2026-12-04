# Program the U250 over JTAG through hw_server on max-hw-server1 (volatile;
# never touches flash). Usage on max-dev-5:
#   vivado -mode batch -nojournal -nolog -source program.tcl -tclargs <bitfile>
set bit [lindex $argv 0]
if {![file exists $bit]} { error "no such bitstream: $bit" }
open_hw_manager
connect_hw_server -url 192.168.56.59:3121
open_hw_target
set dev [lindex [get_hw_devices xcu250*] 0]
current_hw_device $dev
refresh_hw_device -update_hw_probes false $dev
set_property PROGRAM.FILE $bit $dev
set_property PROBES.FILE {} $dev
program_hw_devices $dev
refresh_hw_device -update_hw_probes false $dev
puts "PROGRAMMED: [get_property PROGRAM.FILE $dev]"
close_hw_manager
