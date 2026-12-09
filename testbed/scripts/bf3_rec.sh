#!/bin/bash
# Record the BF3 side of one link cut. Runs on max-dev-4 as root; start it
# first, then fpga_rec.sh on max-fpga1 within ~3 s.
#
# Writes into ~/bf3_pddr/<label>/:
#   regs_before.csv / regs_after.csv  every register in bf3_layouts.json, read once
#                    (bf3_regs.py snapshot): PDDR pages 0,1,2,3,6,8,b,f; 14 PPCNT
#                    counter groups; PTYS, PAOS, PPLM, PMLP; SLRG and SLTP per lane.
#                    after - before = what the port counted during the cut.
#   regs_poll.csv    the same registers during the cut (bf3_regs.py poll): FAST every
#                    cycle (default PDDR0,PDDR2: state machines and lock bits, and the
#                    IEEE frame counters: when the BF3 port itself sends/receives frames),
#                    one of SLOW every EVERY cycles, round-robin.
#                    Override, e.g.:  sudo FAST=PDDR0 SLOW=all EVERY=1 ~/bf3_rec.sh <label>
#   bf3_ethtool_before.txt / _after.txt   host netdev counters (mlx5 ethtool -S, ip -s link)
#   rx.csv           every FPGA->BF3 sequence packet with its arrival time (rx_log.py)
#   BF3->FPGA traffic at 100 kpps, 10 packets every 100 us (udp_blast.py), so the FPGA times first data
# then bf3_snap.sh (PDDR pages 0, 2, 6, 8 summary + link-down counter).
# All times are CLOCK_REALTIME ns, comparable with lm.py's wall_start_ns.
#
# Everything is read-only on the card (GET only; PPCNT clr bit checked to be 0).
# Needs in ~ on max-dev-4: bf3_regs.py, bf3_layouts.json, rx_log.py, bf3_snap.sh,
# testbed/udp_blast.py (with --tick); mstflint; a permanent neighbor entry for 10.99.0.3.
# Usage: sudo ~/bf3_rec.sh <label> [seconds=15]
set -u
L=${1:?give a label}; S=${2:-15}
H=/home/mhtang; D=$H/bf3_pddr/$L; mkdir -p "$D"
N=enp1s0f0np0
FAST=${FAST:-PDDR0,PDDR2,PPCNT_IEEE_802_3_Counters}; SLOW=${SLOW:-default}; EVERY=${EVERY:-3}
SLOWARG=(); [ "$SLOW" != default ] && SLOWARG=(--slow "$SLOW")

{ ethtool -S $N; ip -s -s link show $N; } > "$D/bf3_ethtool_before.txt" 2>&1
python3 "$H/bf3_regs.py" snapshot --out "$D/regs_before.csv" > "$D/snap_before.txt" 2>&1
python3 "$H/rx_log.py" --bind 10.99.0.4 --port 9999 --seconds "$S" --out "$D/rx.csv" > "$D/rx_log.txt" 2>&1 &
python3 "$H/testbed/udp_blast.py" --dst 10.99.0.3 --pps 100000 --tick 0.0001 --seconds "$S" > "$D/blast.txt" 2>&1 &
echo "recording $S s into $D; start fpga_rec.sh on max-fpga1 now"

python3 "$H/bf3_regs.py" poll --seconds "$S" --fast "$FAST" "${SLOWARG[@]}" --every "$EVERY" \
    --out "$D/regs_poll.csv" > "$D/poll.txt" 2>&1

wait
python3 "$H/bf3_regs.py" snapshot --out "$D/regs_after.csv" > "$D/snap_after.txt" 2>&1
{ ethtool -S $N; ip -s -s link show $N; } > "$D/bf3_ethtool_after.txt" 2>&1
cat "$D/rx_log.txt" "$D/blast.txt" "$D/snap_before.txt" "$D/poll.txt" "$D/snap_after.txt"
"$H/bf3_snap.sh" "$L"
chown -R mhtang: "$H/bf3_pddr"
