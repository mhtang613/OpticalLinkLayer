#!/bin/bash
# Take a BF3 port down for a dark time, bring it back, and log timestamps.
# Runs on max-dev-4 as root. Prints CLOCK_REALTIME ns for each action and
# every kernel link event (ip monitor), to line up with cmac_poll.py.
# Usage: bf3_flap.sh <iface> <dark_seconds> <settle_seconds>
set -u
ifc=$1 dark=$2 settle=$3
ip -ts monitor link dev "$ifc" | while read -r l; do echo "$(date +%s%N) monitor $l"; done &
mon=$!
sleep 1
echo "$(date +%s%N) cmd down"
ip link set "$ifc" down
sleep "$dark"
echo "$(date +%s%N) cmd up"
ip link set "$ifc" up
for _ in $(seq $((settle * 1000))); do
    [ "$(cat /sys/class/net/$ifc/carrier 2>/dev/null)" = 1 ] && { echo "$(date +%s%N) carrier 1"; break; }
    sleep 0.001
done
sleep "$settle"
kill $mon 2>/dev/null; pkill -f "ip -ts monitor link dev $ifc" 2>/dev/null
wait 2>/dev/null
