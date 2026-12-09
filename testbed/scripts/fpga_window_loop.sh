#!/bin/bash
# FPGA side of bf3_window_loop.sh: one 1000 ms cut per slot, 2 s into the slot,
# recorded by fpga_rec.sh as <prefix>_NN (same labels as the BF3 side).
# Runs on max-fpga1 as root. bf3_window_loop.sh prints the exact command to use.
# Slot i starts at START + (i-1)*PERIOD s (HH:MM in UTC); a slot more than 1 s
# late is skipped and logged.
# Usage: sudo ~/testbed/fpga_window_loop.sh <prefix> <HH:MM UTC> <slots> [period_s=45] [dark_ms=1000]
set -u
P=${1:?give the prefix}; START=${2:?give the start HH:MM UTC}; N=${3:?give the number of slots}
PERIOD=${4:-45}; DARK=${5:-1000}
H=$(getent passwd "${SUDO_USER:-$USER}" | cut -d: -f6)
T0=$(date -u -d "today $START" +%s) || exit 1
[ "$T0" -gt "$(date +%s)" ] || { echo "start time $START UTC is in the past"; exit 1; }
mkdir -p "$H/fpga_rec"; LOG=$H/fpga_rec/${P}_slots.txt
echo "# slot label  (start $START UTC, period $PERIOD s, cut 2 s into each slot)" > "$LOG"
for ((i = 1; i <= N; i++)); do
  L=$(printf "%s_%02d" "$P" "$i"); t=$((T0 + (i - 1) * PERIOD + 2))
  wait_ms=$(( (t * 1000000000 - $(date +%s%N)) / 1000000 ))
  if (( wait_ms < -1000 )); then
    echo "$i $L SKIPPED (late)" | tee -a "$LOG"; continue
  fi
  (( wait_ms > 0 )) && sleep "$((wait_ms / 1000)).$(printf %03d $((wait_ms % 1000)))"
  echo "$i $L" | tee -a "$LOG"
  "$H/testbed/fpga_rec.sh" "$L" "$DARK" > "$H/fpga_rec/${L}.log" 2>&1
  mv "$H/fpga_rec/${L}.log" "$H/fpga_rec/$L/fpga_rec.log" 2>/dev/null
done
chown -R "${SUDO_USER:-$USER}": "$H/fpga_rec"
echo "done: $N slots"
