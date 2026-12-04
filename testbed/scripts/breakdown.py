#!/usr/bin/env python3
"""Per-stage link-recovery breakdown, experiment 1 vs experiment 2 variants.

All times are ms after the link is restored (cut end). Each run is split into
consecutive stages that sum to the time the host sees its first packet:

  peer_wait   waiting for the BF3 to resume its signal: min(first FEC AM lock, PEER),
              where PEER is the BF3's signal-return time estimated as the median first
              lock of the variants that lock immediately (V2b, V3a). The FPGA can't
              shorten this stage.
  stuck       receiver stuck until the CMAC's hidden 750 ms watchdog resets it: from PEER
              to the last CMAC (not link-monitor) RX reset after restore, if any.
  cdr_hold    V3b only: CDR held by the link monitor past PEER, until release.
  relock      FPGA receiver lock and lane alignment, up to rx_status (link up).
  to_host     link up -> first packet counted by the host's rx_packets (only where the
              host poll is valid, i.e. not before rx_status).

Stage bars use per-stage medians (as in the proposal's Figure 1); the table also
gives the median link-up and host-first-RX totals, stuck-run counts and FPGA->BF3 loss.

Usage: breakdown.py <testbed/results dir>  -> prints a markdown table, writes breakdown.json
"""
import glob, json, os, statistics as st, sys

ROOT = sys.argv[1]
VARIANTS = [  # key, label, mode
    ("exp1", "Exp 1 default (v1 bitstream)", "0x0"),
    ("V0", "V0 default (v2 bitstream)", "0x0"),
    ("V1", "V1 TX hold during cut", "0x3"),
    ("V2a", "V2a RX reset on restore", "0x10"),
    ("V2b", "V2b 10 ms fast watchdog", "0x40"),
    ("V3a", "V3a LPM equalizer", "0x8"),
    ("V3b", "V3b CDR hold (300 ms)", "0x20"),
    ("Vall", "V-all: TX hold + LPM + fast watchdog", "0x4B"),
]
STAGES = ["peer_wait", "stuck", "cdr_hold", "relock", "to_host"]


def num(x):
    return x if isinstance(x, (int, float)) else None


def load():
    runs = {}
    for f in glob.glob(os.path.join(ROOT, "exp1", "d*_r*.json")):
        r = json.load(open(f))["result"]
        runs.setdefault("exp1", []).append({"res": r, "rev": None})
    for f in glob.glob(os.path.join(ROOT, "exp2", "*", "results.jsonl")):
        for line in open(f):
            j = json.loads(line)
            runs.setdefault(j["variant"], []).append({"res": j["res"], "rev": j.get("rev")})
    return runs


def main():
    runs = load()
    fast = [num(r["res"].get("fec_am_lock_any")) for v in ("V2b", "V3a") for r in runs.get(v, [])]
    PEER = st.median([x for x in fast if x is not None])
    out = {"peer_est_ms": PEER, "groups": []}
    for key, label, mode in VARIANTS:
        for dark in (10, 100, 1000):
            rs = [r for r in runs.get(key, []) if round(r["res"]["dark_ms"]) == dark]
            if not rs:
                continue
            per = {s: [] for s in STAGES}
            link_up, host, stuck_n, lost = [], [], 0, []
            for r in rs:
                x = r["res"]
                lock, up = num(x.get("fec_am_lock_any")), num(x.get("rx_status"))
                if lock is None or up is None:
                    continue
                own = x.get("own_rx_resets_ms") or []
                cmac = [t for t in (x.get("rx_resets_ms") or [])
                        if t > 0 and t < up and not any(abs(t - o) < 0.05 for o in own)]
                wait = min(lock, PEER)
                stuck = max(0.0, cmac[-1] - PEER) if cmac else 0.0
                stuck_n += bool(cmac)
                rel = num(x.get("cdr_hold_release"))
                hold = max(0.0, rel - PEER - stuck) if (rel is not None and rel > PEER) else 0.0
                relock = up - wait - stuck - hold
                per["peer_wait"].append(wait); per["stuck"].append(stuck)
                per["cdr_hold"].append(hold); per["relock"].append(relock)
                link_up.append(up)
                h = num(x.get("host_first_rx_ms"))
                if h is not None and h >= up:
                    per["to_host"].append(h - up); host.append(h)
                if r["rev"]:
                    lost.append(r["rev"]["lost"])
            g = {"key": key, "label": label, "mode": mode, "dark": dark, "n": len(link_up),
                 "stuck_runs": stuck_n,
                 "stages": {s: round(st.median(v), 1) if v else None for s, v in per.items()},
                 "link_up_med": round(st.median(link_up), 1),
                 "link_up_min": round(min(link_up), 1), "link_up_max": round(max(link_up), 1),
                 "host_med": round(st.median(host), 1) if host else None, "host_n": len(host),
                 "rev_lost_med": st.median(lost) if lost else None}
            out["groups"].append(g)
    json.dump(out, open(os.path.join(ROOT, "breakdown.json"), "w"), indent=1)
    print(f"PEER (BF3 signal return, est.) = {PEER:.1f} ms\n")
    print("| Variant | Dark | n | Wait for BF3 | Stuck (watchdog) | CDR hold | Relock+align | Link up→host | **Link up** median (min–max) | Host first RX median | Stuck runs | FPGA→BF3 lost |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for g in out["groups"]:
        s = g["stages"]
        f = lambda v: "–" if v is None else f"{v:.1f}"
        print(f"| {g['label']} | {g['dark']} | {g['n']} | {f(s['peer_wait'])} | {f(s['stuck'])} | {f(s['cdr_hold'])} | "
              f"{f(s['relock'])} | {f(s['to_host'])} | **{g['link_up_med']:.1f}** ({g['link_up_min']:.1f}–{g['link_up_max']:.1f}) | "
              f"{f(g['host_med'])} (n={g['host_n']}) | {g['stuck_runs']}/{g['n']} | "
              f"{'–' if g['rev_lost_med'] is None else int(g['rev_lost_med'])} |")


if __name__ == "__main__":
    main()
