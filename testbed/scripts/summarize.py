#!/usr/bin/env python3
"""Summarize exp_run.sh results: per dark time, median/min/max of each stage
(ms after the cut ends), how many runs reached it, and RX resets seen.

Usage: summarize.py <outdir>/results.jsonl [...]
"""
import json, statistics, sys
from collections import defaultdict

ORDER = ["rx_lost_after_cut_start_ms", "fec_am_lock_any", "fec_am_lock_all", "fec_lane_align",
         "block_lock_any", "block_lock_all", "synced_all", "rx_aligned", "rx_status",
         "local_fault_clear", "remote_fault_clear", "first_rx_frame", "first_tx_frame",
         "host_first_rx_ms", "host_rx_after_status_ms", "cdr_hold_release",
         "rev_max_gap_ms", "rev_lost"]

rows = defaultdict(list)
for path in sys.argv[1:]:
    for line in open(path):
        d = json.loads(line)
        r = d["res"]
        rev = d.get("rev")
        if isinstance(rev, dict):
            r["rev_max_gap_ms"] = rev.get("max_gap_ms")
            r["rev_lost"] = rev.get("lost")
        if isinstance(r.get("host_first_rx_ms"), (int, float)) and isinstance(r.get("rx_status"), (int, float)):
            r["host_rx_after_status_ms"] = r["host_first_rx_ms"] - r["rx_status"]
        rows[(d.get("variant", f"mode{d['mode']}"), d["mode"], d["dark_ms"])].append(d["res"])

for (variant, mode, dark), rs in sorted(rows.items()):
    print(f"\n=== {variant} mode=0x{mode:x} dark={dark} ms  runs={len(rs)}  "
          f"overflow={sum(r.get('overflow', 0) for r in rs)}  "
          f"runs_with_rx_resets={sum(1 for r in rs if r.get('rx_resets_ms'))}")
    print(f"{'stage':<28}{'n':>4}{'median':>12}{'min':>12}{'max':>12}")
    for k in ORDER:
        v = [r[k] for r in rs if isinstance(r.get(k), (int, float))]
        already = sum(1 for r in rs if r.get(k) == "already")
        if v:
            print(f"{k:<28}{len(v):>4}{statistics.median(v):12.3f}{min(v):12.3f}{max(v):12.3f}"
                  + (f"   ({already} already up)" if already else ""))
        elif already:
            print(f"{k:<28}{0:>4}{'':>36}   ({already} already up)")
    for key, label in (("rx_resets_ms", "rx resets per run"), ("own_rx_resets_ms", "own resets per run")):
        n = [len(r.get(key) or []) for r in rs]
        print(f"{label:<28}{'':>4}{statistics.median(n):12.1f}{min(n):12d}{max(n):12d}")
