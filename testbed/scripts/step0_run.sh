#!/bin/bash
# Step 0 (rough baseline, stock bitstream): flap BF3 port 0 while polling the
# FPGA's CMAC0 status from max-fpga1 and blasting UDP from the BF3.
# Runs on the Mac. Sudo passwords are read from the environment
# (FPGA_PW, BF3_PW) and passed on stdin, never on a command line.
# Usage: FPGA_PW=... BF3_PW=... step0_run.sh <dark_seconds> <outdir> <tag>
set -eu
dark=$1 out=$2 tag=$3
settle=5
total=$(python3 -c "print(1 + $dark + $settle + 2)")
mkdir -p "$out"
ssh -o BatchMode=yes max-dev-4 "python3 testbed/udp_blast.py --dst 10.99.0.3 --seconds $((${total%.*} + 2))" > "$out/$tag.blast.txt" &
blast=$!
sleep 0.5
printf '%s\n' "$FPGA_PW" | ssh -o BatchMode=yes max-fpga1 \
    "sudo -S -p '' python3 testbed/cmac_poll.py --port 0 --seconds $total --netdev enp1s0f0" > "$out/$tag.fpga.txt" &
poll=$!
sleep 0.5
printf '%s\n' "$BF3_PW" | ssh -o BatchMode=yes max-dev-4 \
    "sudo -S -p '' bash testbed/bf3_flap.sh enp1s0f0np0 $dark $settle" > "$out/$tag.bf3.txt"
wait $poll $blast
echo "done: $out/$tag.{fpga,bf3,blast}.txt"
