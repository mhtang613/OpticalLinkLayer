#!/bin/bash
# Run the link_monitor testbench in xsim (no license needed).
# Usage (on max-dev-5): run_sim.sh <open-nic-shell src dir> <this sim dir>
set -euo pipefail
SRC=$1 SIM=$2
source /shared/tools/Xilinx/Vivado/2022.1/settings64.sh >/dev/null
X=$XILINX_VIVADO/data/ip/xpm
W=$(mktemp -d)
cd "$W"
xvlog -sv $X/xpm_cdc/hdl/xpm_cdc.sv $X/xpm_memory/hdl/xpm_memory.sv $X/xpm_fifo/hdl/xpm_fifo.sv > xvlog_xpm.log
xvlog $XILINX_VIVADO/data/verilog/src/glbl.v > xvlog_glbl.log
xvlog -sv "$SRC/utility/axi_lite_register.sv" "$SRC/cmac_subsystem/link_monitor.sv" "$SIM/tb_link_monitor.sv" > xvlog_dut.log || { cat xvlog_dut.log; exit 1; }
xelab -debug off -timescale 1ns/1ps tb_link_monitor glbl -s tb > xelab.log || { tail -30 xelab.log; exit 1; }
xsim tb -R | grep -vE "^(INFO|#|\s*$|Vivado Simulator|Time resolution|source|run|exit|xsim|\*\*\*\*)"
