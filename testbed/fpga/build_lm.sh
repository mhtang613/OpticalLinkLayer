#!/bin/bash
# Build the link-monitor OpenNIC on max-dev-5, reusing the stock build's IPs.
#
# 1. Save the stock bitstream and reports to $STOCK_SAVE.
# 2. Copy the stock IP cache to the link-monitor build dir, and remove the two
#    CMAC IPs from it (their configuration changed: ADD_GT_CNRL_STS_PORTS).
# 3. Run build.tcl in the link-monitor worktree with -rebuild 1, so only the
#    CMAC IPs are regenerated and the design is re-synthesized/implemented.
#
# Run inside tmux. Log: $LM_BUILD/build-lm.log
set -euo pipefail
STOCK_BUILD=/shared/mhtang/build/opennic
LM_BUILD=/shared/mhtang/build/opennic-lm
STOCK_SAVE=$STOCK_BUILD/stock-artifacts
WT=~/projects/open-nic-shell-lm
IMPL=au250/open_nic_shell/open_nic_shell.runs/impl_1

source /shared/tools/Xilinx/Vivado/2022.1/settings64.sh
export XILINXD_LICENSE_FILE=2100@192.168.111.28

# 1. Stock artifacts
mkdir -p "$STOCK_SAVE"
cp -v "$STOCK_BUILD/$IMPL/open_nic_shell.bit" "$STOCK_SAVE/"
cp -v "$STOCK_BUILD/$IMPL/"*timing_summary_routed.rpt "$STOCK_BUILD/$IMPL/"*utilization_placed.rpt "$STOCK_SAVE/" 2>/dev/null || true

# 2. IP cache
if [ ! -d "$LM_BUILD/au250/vivado_ip" ]; then
  mkdir -p "$LM_BUILD/au250"
  cp -a "$STOCK_BUILD/au250/vivado_ip" "$LM_BUILD/au250/"
  cp -a "$STOCK_BUILD/au250/DESIGN_PARAMETERS" "$LM_BUILD/au250/" 2>/dev/null || true
  cat > /tmp/rm_cmac_ips.tcl <<EOF
open_project $LM_BUILD/au250/vivado_ip/manage_ip/manage_ip.xpr
foreach ip {cmac_usplus_0 cmac_usplus_1} {
  set f [get_files -quiet $LM_BUILD/au250/vivado_ip/\$ip/\$ip.xci]
  if {[llength \$f]} {
    export_ip_user_files -of_objects \$f -no_script -reset -force -quiet
    remove_files \$f
  }
  catch {delete_ip_run [get_ips -quiet \$ip]}
  file delete -force $LM_BUILD/au250/vivado_ip/\$ip
  puts "removed \$ip"
}
close_project
EOF
  vivado -mode batch -nojournal -nolog -source /tmp/rm_cmac_ips.tcl
fi

# 3. Build
cd "$WT"
ln -sfn "$LM_BUILD" build
cd script
vivado -mode batch -source build.tcl -tclargs -board au250 -num_cmac_port 2 -num_phys_func 2 \
  -synth_ip 1 -impl 1 -post_impl 1 -jobs 16 -rebuild 1 2>&1 | tee "$LM_BUILD/build-lm.log"
echo "BUILD_EXIT=${PIPESTATUS[0]}" | tee -a "$LM_BUILD/build-lm.log"
