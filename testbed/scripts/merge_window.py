#!/usr/bin/env python3
"""Stack many cut recordings on one timeline (ms after the FPGA restores its TX).

Made for bf3_window_loop.sh / fpga_window_loop.sh: each cut read one BF3
register back to back (~6.7 ms apart). Works on any merge_rec.py-style folder.

    merge_window.py <dir> [<dir> ...] [--from MS] [--to MS] [--max-window MS]

Each <dir> is one run folder (BF3 + FPGA files copied together), or a parent
folder holding run folders.

Prints
  1. one line per run: register read, FPGA lock / link up, first packet each way,
     and the data gate: first BF3 frame at the FPGA minus FPGA link up;
  2. how repeatable the recovery is (spread of the FPGA lock time);
  3. every BF3 field change in [--from, --to], all registers on one timeline.
     A change seen in one run is known to lie in [previous read of that register,
     end of this read]. The same change seen in several runs (same field, same
     old -> new, same occurrence) is narrowed to the overlap of those windows,
     which is only meaningful down to the run-to-run spread in (2).
     Changes whose window is wider than --max-window (default 60 ms: registers
     read only now and then) are counted but not listed.
"""
import argparse, csv, glob, json, os, statistics, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from merge_rec import TRAFFIC, bf3_decode, fmt, load_layouts, read_regs_csv  # noqa: E402

TS_HZ = 322_265_625


def run_dirs(paths):
    out = []
    for p in paths:
        if glob.glob(os.path.join(p, "rec*.json")):
            out.append(p)
        else:
            out += sorted(d for d in glob.glob(os.path.join(p, "*")) if glob.glob(os.path.join(d, "rec*.json")))
    return out


def first_after_gap(path, t_restore):
    """BF3 host: arrival (ms) of the first FPGA packet after the outage."""
    if not os.path.exists(path):
        return None
    rows = [(int(a), int(c)) for a, _, c in list(csv.reader(open(path)))[1:]]
    for i in range(1, len(rows)):
        if rows[i][0] - rows[i - 1][0] > 5e6 and rows[i][0] > t_restore - 50e6:
            return (rows[i][0] - t_restore) / 1e6
    return None


def changes(rows, L, t_restore, lo, hi):
    """[(reg, field, text, win_lo_ms, win_hi_ms)] for one run."""
    ms = lambda ns: (ns - t_restore) / 1e6
    last, moving, prev_t0, out = {}, {}, {}, []
    for t0, t1, nm, st, raw in rows:
        if st != "0/0" or nm not in L:
            continue
        tp = prev_t0.get(nm, t0)
        prev_t0[nm] = t0
        vals, enums = bf3_decode(L[nm], raw)
        for k, v in vals.items():
            key = (nm, k)
            if key not in last:
                last[key] = v
                continue
            txt = None
            if nm.startswith("PPCNT") and TRAFFIC.search(k):
                m = v != last[key]
                if moving.get(key, m) != m:
                    txt = "STARTS moving" if m else "STOPS"
                moving[key] = m
            elif v != last[key]:
                txt = (f"+{v - last[key]}" if nm.startswith("PPCNT")
                       else f"{fmt(last[key], enums.get(k))} -> {fmt(v, enums.get(k))}")
            last[key] = v
            if txt and ms(t1) >= lo and ms(tp) <= hi:
                out.append((nm, k, txt, ms(tp), ms(t1)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--from", dest="lo", type=float, default=-20.0)
    ap.add_argument("--to", dest="hi", type=float, default=250.0)
    ap.add_argument("--max-window", type=float, default=60.0)
    a = ap.parse_args()
    L = load_layouts()
    runs = run_dirs(a.dirs)
    if not runs:
        sys.exit("no run folders with rec*.json")

    print(f"{len(runs)} runs; t = 0: FPGA TX restored. ms.\n")
    print(f"{'run':<22}{'BF3 register(s) read':<42}{'reads':>6}{'step':>6}"
          f"{'FPGA lock':>10}{'FPGA up':>9}{'BF3 host 1st':>13}{'FPGA 1st':>9}{'gate':>7}")
    per_change, locks, gates = {}, [], []
    for d in runs:
        r = json.load(open(sorted(glob.glob(os.path.join(d, "rec*.json")))[0]))["result"]
        tr = r["wall_start_ns"] + round(r["cut_cycles"] * 1e9 / TS_HZ)
        host = first_after_gap(os.path.join(d, "rx.csv"), tr)
        poll = os.path.join(d, "regs_poll.csv")
        rows = read_regs_csv(poll) if os.path.exists(poll) else []
        regs = sorted({x[2] for x in rows})
        near = [x for x in rows if -200 <= (x[0] - tr) / 1e6 <= 300]
        step = (statistics.median(b[0] - a_[0] for a_, b in zip(near, near[1:])) / 1e6) if len(near) > 1 else 0
        lock, up, f1 = r.get("fec_am_lock_any"), r.get("rx_status"), r.get("first_rx_frame")
        gate = f1 - up if up and f1 else None
        if lock:
            locks.append(lock)
        if gate is not None:
            gates.append(gate)
        g = lambda v: f"{v:.1f}" if isinstance(v, (int, float)) else "-"
        name = ",".join(regs) if len(regs) <= 2 else f"{len(regs)} registers"
        print(f"{os.path.basename(d.rstrip('/')):<22}{name[:41]:<42}{len(rows):>6}{g(step):>6}"
              f"{g(lock):>10}{g(up):>9}{g(host):>13}{g(f1):>9}{g(gate):>7}")
        occ = {}
        for nm, k, txt, w0, w1 in changes(rows, L, tr, a.lo, a.hi):
            n = occ[(nm, k, txt)] = occ.get((nm, k, txt), 0) + 1
            per_change.setdefault((nm, k, txt, n), []).append((w0, w1, os.path.basename(d.rstrip("/"))))

    if locks:
        print(f"\nFPGA first FEC lock (= BF3 sends a valid 100G signal again): median {statistics.median(locks):.2f}, "
              f"min {min(locks):.2f}, max {max(locks):.2f} ms, n = {len(locks)}")
    if gates:
        print(f"Data gate (first BF3 frame at the FPGA minus FPGA link up): median {statistics.median(gates):.1f}, "
              f"min {min(gates):.1f}, max {max(gates):.1f} ms, n = {len(gates)}")

    print(f"\nBF3 field changes in [{a.lo:.0f}, {a.hi:.0f}] ms, all runs, ordered by window start")
    print("  [lo, hi] = overlap of the windows from all runs that saw it; n = runs")
    lines, wide = [], 0
    for (nm, k, txt, n), ws in per_change.items():
        lo, hi = max(w[0] for w in ws), min(w[1] for w in ws)
        if min(w[1] - w[0] for w in ws) > a.max_window:
            wide += 1
            continue
        tag = f"#{n} " if n > 1 else ""
        if lo <= hi:
            lines.append((lo, f"  [{lo:8.1f}, {hi:8.1f}] n={len(ws):<2} {nm} {k} {tag}{txt}"))
        else:
            spread = ", ".join(f"{w[0]:.0f}..{w[1]:.0f}" for w in sorted(ws))
            lines.append((min(w[0] for w in ws), f"  [runs disagree: {spread}] {nm} {k} {tag}{txt}"))
    for _, s in sorted(lines):
        print(s)
    if wide:
        print(f"  ({wide} more changes located only to windows wider than {a.max_window:.0f} ms; --max-window 5000 lists them)")


if __name__ == "__main__":
    main()
