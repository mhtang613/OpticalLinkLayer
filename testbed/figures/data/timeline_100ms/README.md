# Data behind timeline_100ms

`scripts/make_figures.py` writes these files on every run, so they always match the figure.

| File | What it is |
|---|---|
| `row1_V0_d100_r6.json` | Byte-identical copy of `results/exp2/V0/d100_r6.json`: the link monitor's full event trace (`events`: [timestamp in 322.27 MHz cycles, 24-bit vector]) and lm.py's computed result (`result`, ms after restore). This is the default NIC row. |
| `row2_Vall_d100_r17.json` | The same for `results/exp2/Vall/d100_r17.json`, the V-all row. |
| `*_events.csv` | The same traces decoded: ms after restore, raw timestamp, vector, and which signals changed (`+` rose, `-` fell). Bit names are in `scripts/lm.py` (`EV_NAMES`). |
| `*_summary.json` | Each run's line from `results.jsonl`: run settings (MODE, parameters, traffic rates), the lm.py result and the FPGA→BF3 stream result (`rev`: packets received and lost, gaps). The FPGA→BF3 loss isn't plotted. |
| `peer_estimate.json` | The 133 ms "BF3 signal lockable" estimate (dashed line) and how it was computed. |

**Selection.** Each run is the one, of the 20 at 100 ms dark, whose `rx_status` (link up) is closest to its group's median (V0: 655.2 ms, V-all: 134.8 ms). Runs whose event log overflowed are skipped.

**Values used on the figure.**

| Value | V0 | V-all | Where it comes from |
|---|---|---|---|
| RX lost | −98.9 | −98.9 | first `rx_status` fall after `cut_active` rises |
| Our RX resets | none | 23 (−88.8 … 131.2) | `rx_reset_pulse` rises |
| CMAC watchdog reset | 652.8 | none | `gt_rxresetdone` fall that isn't one of ours |
| FEC lock | 653.5 | 133.1 | first `fec_am_lock_any` rise after restore |
| Link up | 655.2 | 134.8 | first `rx_status` rise after restore |
| TX hold ends | n/a | 134.8 | `tx_hold` fall |
| BF3's first frame | 656.0 | 180.6 | first `rx_frame_seen` rise |
| Host first packet | 656.2 | 181.0 | `result.host_first_rx_ms`; the host polls `rx_packets` on its own clock, so sub-ms accuracy rather than 3.1 ns |

**Unexplained pre-cut reset (V3a and V-all).** In 59/60 V3a runs and 39/40 V-all runs, but in no other variant, the trace opens ~110 ms before restore (when lm.py flushes the log) with one link-monitor RX reset already firing. The link drops and is back up ~2.4 ms later, ~8 ms before the cut starts. The figure's axis starts at −105 ms so it shows only time when both traces have the link up. What issues this reset is not yet known; see LOG.md 12-04-26_pre-cut-reset.
