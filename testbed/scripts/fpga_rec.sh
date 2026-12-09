#!/bin/bash
# Record the FPGA side of one link cut. Runs on max-fpga1 as root; start it
# within ~3 s after bf3_rec.sh on max-dev-4 (which records for 15 s).
#
# Writes into ~/fpga_rec/<label>/:
#   fpga_ethtool_before.txt / _after.txt  onic netdev counters and `ip -s link` (before the
#                                    poller starts / after it stops: ethtool -S writes the
#                                    CMAC TICK, so it must not run during the poll)
#   cmac.csv      every CMAC status register and statistics counter, once per 1 ms
#                 (cmac_stats_poll.py; per-1-ms counts, latched status bits)
#   rec_<label>.json  link_monitor trace of the cut (lm.py run, MODE 0)
#   fpga_blast.txt  FPGA->BF3 sequence stream (udp_blast.py, 10 kpps, 1 packet every 100 us), timed by rx.csv on max-dev-4
#
# Needs in ~/testbed on max-fpga1: lm.py, udp_blast.py (with --tick), cmac_stats_poll.py.
# Usage: sudo ~/testbed/fpga_rec.sh <label> [dark_ms=1000]
set -u
L=${1:?give a label}; DARK=${2:-1000}
H=$(getent passwd "${SUDO_USER:-$USER}" | cut -d: -f6); T=$H/testbed; D=$H/fpga_rec/$L; mkdir -p "$D"
N=enp1s0f0

{ ethtool -S $N; ip -s -s link show $N; } > "$D/fpga_ethtool_before.txt" 2>&1
python3 "$T/cmac_stats_poll.py" --seconds 11 --out "$D/cmac.csv" > "$D/cmac_poll.txt" 2>&1 &
P=$!
python3 "$T/udp_blast.py" --dst 10.99.0.4 --port 9999 --seq --pps 10000 --tick 0.0001 --seconds 10 > "$D/fpga_blast.txt" 2>&1 &
sleep 2
python3 "$T/lm.py" --port 0 run --dark-ms "$DARK" --mode 0 --out "$D/rec_$L.json"
wait $P
wait
{ ethtool -S $N; ip -s -s link show $N; } > "$D/fpga_ethtool_after.txt" 2>&1
cat "$D/cmac_poll.txt"
chown -R "${SUDO_USER:-$USER}": "$H/fpga_rec"
echo "done: $D"
