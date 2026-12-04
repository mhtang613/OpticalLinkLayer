#!/bin/bash
# Run timed FPGA-side cuts on link 0 and collect link_monitor traces, with
# traffic in both directions. Runs on the Mac.
#
# Usage: FPGA_PW=... [VARIANT=V0] [LM_ARGS="--cdr-hold-ms 300"] \
#        [BLAST_PPS=100000] [REV_PPS=2000] exp_run.sh <outdir> <mode> <reps> <dark_ms>...
#   mode       link_monitor MODE value (0 = stock behavior)
#   LM_ARGS    extra lm.py run arguments (--cdr-hold-ms, --wd-ms)
#   BLAST_PPS  BF3 -> FPGA 64-byte UDP rate (0 = unlimited, as in experiment 1)
#   REV_PPS    FPGA -> BF3 sequence-numbered UDP rate (0 = off); seq_rx.py on
#              the BF3 counts losses and the receive gap
# Each run: <outdir>/d<dark>_r<rep>.json (lm.py result + trace), and one line
# in <outdir>/results.jsonl with the lm.py result and the seq_rx.py summary.
# Runs that already have a JSON file are skipped, so a batch can be resumed.
set -eu
out=$1 mode=$2 reps=$3; shift 3
VARIANT=${VARIANT:-mode$mode} LM_ARGS=${LM_ARGS:-} BLAST_PPS=${BLAST_PPS:-100000} REV_PPS=${REV_PPS:-2000}
mkdir -p "$out"
# One multiplexed connection per host: ngas resets ssh when many new sessions
# come through the jump chain in a short time.
SSHO=(-o BatchMode=yes -o ControlMaster=auto -o "ControlPath=$HOME/.ssh/cm-%r@%h:%p" -o ControlPersist=15m)
retry() { for i in 1 2 3; do "$@" && return 0; sleep 5; done; return 1; }
for dark in "$@"; do
  for r in $(seq 1 "$reps"); do
    wait_s=3
    secs=$(python3 -c "print(int($dark/1000 + $wait_s + 3))")
    f="d${dark}_r${r}.json"
    [ -s "$out/$f" ] && { echo "skip $f"; continue; }
    rev=/tmp/rev_$$.json; : > "$rev"
    if [ "$REV_PPS" != 0 ]; then
      ssh "${SSHO[@]}" max-dev-4 "python3 testbed/seq_rx.py --bind 10.99.0.4 --port 9999 --gap-ms 5 --seconds $((secs + 3))" > "$rev" &
      rx_pid=$!
      sleep 1.5   # let seq_rx bind before the sender starts
      ssh "${SSHO[@]}" max-fpga1 "python3 testbed/udp_blast.py --dst 10.99.0.4 --port 9999 --seq --pps $REV_PPS --seconds $secs" > /dev/null &
      rev_tx=$!
    fi
    ssh "${SSHO[@]}" max-dev-4 "python3 testbed/udp_blast.py --dst 10.99.0.3 --pps $BLAST_PPS --seconds $secs" > /dev/null &
    blast=$!
    sleep 0.5
    line=$(printf '%s\n' "$FPGA_PW" | ssh "${SSHO[@]}" max-fpga1 \
      "sudo -S -p '' python3 testbed/lm.py --port 0 run --dark-ms $dark --wait-s $wait_s --mode $mode $LM_ARGS --out /tmp/$f" | tail -1)
    retry scp -q "${SSHO[@]}" "max-fpga1:/tmp/$f" "$out/$f"
    wait $blast || true
    if [ "$REV_PPS" != 0 ]; then wait $rev_tx || true; wait $rx_pid || true; fi
    revj=$(tail -1 "$rev"); [ -n "$revj" ] || revj=null
    echo "{\"variant\": \"$VARIANT\", \"dark_ms\": $dark, \"rep\": $r, \"mode\": $((mode)), \"lm_args\": \"$LM_ARGS\", \"blast_pps\": $BLAST_PPS, \"rev_pps\": $REV_PPS, \"res\": $line, \"rev\": $revj}" >> "$out/results.jsonl"
    echo "dark=$dark rep=$r: $(echo "$line" | cut -c1-160) rev=$(echo "$revj" | cut -c1-120)"
    rm -f "$rev"
    sleep 1
  done
done
