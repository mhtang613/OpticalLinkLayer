#!/bin/bash
# Experiment 2: run every single-change variant on the v2 bitstream (Mac).
# Usage: FPGA_PW=... exp2_batch.sh <outdir>
# Between variants, checks that the FPGA host still receives packets; stops
# (without touching the driver) if the onic RX path has stalled.
set -u
out=$1
O=(-o BatchMode=yes -o ControlMaster=auto -o "ControlPath=$HOME/.ssh/cm-%r@%h:%p" -o ControlPersist=15m)
rx_ok() {
  ssh "${O[@]}" max-dev-4 'python3 testbed/udp_blast.py --dst 10.99.0.3 --pps 50000 --seconds 3' >/dev/null &
  local b=$!
  local d
  d=$(ssh "${O[@]}" max-fpga1 'sleep 1; a=$(cat /sys/class/net/enp1s0f0/statistics/rx_packets); sleep 1; b=$(cat /sys/class/net/enp1s0f0/statistics/rx_packets); echo $((b-a))')
  wait $b
  local t
  t=$(ssh "${O[@]}" max-fpga1 'ping -c 3 -W 1 -q 10.99.0.4 | grep -o "[0-9]* received"')
  echo "health: host rx $d pkt/s, tx ping ${t:-none}"
  [ "${d:-0}" -gt 10000 ] && [ "${t%% *}" = 3 ]
}
run() {  # name mode lm_args
  echo "=== $1 mode=$2 args='$3' $(date -u +%H:%M:%S)"
  rx_ok || { echo "STOP: host datapath stalled before $1"; exit 2; }
  VARIANT=$1 LM_ARGS=$3 ./exp_run.sh "$out/$1" "$2" 20 10 100 1000 | grep -vE '^skip'
}
# V0 and V1 done before the 08:49 UTC datapath stall (see LOG 12-04-26_exp2-batch-stall);
# V1 1000 ms reps 18-20 are skipped on purpose (the long TX hold is the suspected trigger).
run V2a 0x10 ""
run V2b 0x40 "--wd-ms 10"
run V3a 0x8  ""
run V3b 0x20 "--cdr-hold-ms 300"
rx_ok || echo "WARN: host RX stalled at end"
echo "BATCH_DONE $(date -u +%H:%M:%S)"
