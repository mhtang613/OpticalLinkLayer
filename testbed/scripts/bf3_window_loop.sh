#!/bin/bash
# Many cuts, one BF3 register per cut, to see inside the BF3's ~100-140 ms recovery.
# Runs on max-dev-4 as root, together with fpga_window_loop.sh on max-fpga1.
#
# A register read takes ~6.7 ms and reads cannot overlap, so reading many registers
# in one cut samples each of them only every ~30 ms. Here each cut reads ONE
# register back to back (bf3_rec.sh with FAST=<that register>, EVERY=0): a sample
# every ~6.7 ms. The recovery repeats to within ~1 ms from cut to cut, so the
# cuts line up on one timeline afterwards (merge_window.py).
#
# Slot i (i = 1..N) starts at START + (i-1)*PERIOD seconds (START = HH:MM in UTC,
# the same on both machines, clocks synced by chrony). In each slot this side runs
# bf3_rec.sh <prefix>_NN; the FPGA side starts its cut 2 s into the same slot.
# A slot that is already more than 1 s late is skipped (logged), so one slow slot
# never shifts the two sides out of step.
#
# Registers: REGS (comma list) or all 29 readable ones; REPS passes over the list.
# Writes ~/bf3_pddr/<prefix>_plan.txt: slot, label, register, pass.
# Usage: sudo ~/bf3_window_loop.sh <prefix> <HH:MM UTC> [period_s=45] [reps=2]
set -u
P=${1:?give a prefix}; START=${2:?give a start time HH:MM in UTC}; PERIOD=${3:-45}; REPS=${4:-2}
H=/home/mhtang
DEFAULT_REGS=PDDR2,PDDR0,PDDR1,PPCNT_IEEE_802_3_Counters,PTYS,PAOS,PPLM,SLTP0,SLTP1,SLTP2,SLTP3,PDDRb,PDDR3,PDDR6,PDDR8,PDDRf,PPCNT_Physical_Layer_Counters,PPCNT_physical_layer_recovery_counters,PPCNT_Physical_Layer_Statistical_Counters,PPCNT_PLR_counters_group,PPCNT_RS_FEC_Histogram_group,PPCNT_RFC_2863_Counters,PPCNT_Ethernet_Discard_Counters,PPCNT_Ethernet_Extended_Counters,PPCNT_RFC_2819_Counters,PPCNT_RFC_3635_Counters,PPCNT_Per_Priority_Counters,PPCNT_Per_Traffic_Class_Counters,PMLP
IFS=, read -ra R <<< "${REGS:-$DEFAULT_REGS}"
T0=$(date -u -d "today $START" +%s) || exit 1
N=$(( ${#R[@]} * REPS ))
[ "$T0" -gt "$(date +%s)" ] || { echo "start time $START UTC is in the past"; exit 1; }
mkdir -p "$H/bf3_pddr"; PLAN=$H/bf3_pddr/${P}_plan.txt
echo "# slot label register pass   (start $START UTC, period $PERIOD s)" > "$PLAN"
echo "$N slots of $PERIOD s from $START UTC; ends about $(date -u -d @$((T0 + N * PERIOD)) +%H:%M) UTC."
echo "On max-fpga1 run:  sudo ~/testbed/fpga_window_loop.sh $P $START $N $PERIOD"
i=0
for ((pass = 1; pass <= REPS; pass++)); do
  for reg in "${R[@]}"; do
    i=$((i + 1)); L=$(printf "%s_%02d" "$P" "$i"); t=$((T0 + (i - 1) * PERIOD))
    wait_ms=$(( (t * 1000000000 - $(date +%s%N)) / 1000000 ))
    if (( wait_ms < -1000 )); then
      echo "$i $L $reg $pass SKIPPED (late)" | tee -a "$PLAN"; continue
    fi
    (( wait_ms > 0 )) && sleep "$((wait_ms / 1000)).$(printf %03d $((wait_ms % 1000)))"
    echo "$i $L $reg $pass" | tee -a "$PLAN"
    FAST=$reg EVERY=0 "$H/bf3_rec.sh" "$L" 15 > "$H/bf3_pddr/${L}.log" 2>&1
    mv "$H/bf3_pddr/${L}.log" "$H/bf3_pddr/$L/bf3_rec.log" 2>/dev/null
  done
done
chown -R mhtang: "$H/bf3_pddr"
echo "done: $N slots, plan in $PLAN"
