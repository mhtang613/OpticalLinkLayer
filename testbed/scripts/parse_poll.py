#!/usr/bin/env python3
"""Turn cmac_poll.py logs into per-stage times (ms) after the cut action.

Stages (first time each condition holds after the action):
  rx_lost         rx_status loses bit0 (status)
  fec_lane_first  any RS-FEC AM lock bit (rsfec bits 8..11)
  fec_lanes_all   all four RS-FEC AM lock bits
  fec_aligned     RS-FEC lane alignment (rsfec bit 14)
  pcs_block_lock  all 20 PCS lanes block-locked
  pcs_lane_sync   all 20 PCS lanes synced
  rx_up           rx_status bits 0 and 1 (status + aligned), with no fault bits
  first_packet    rx_packets resumes after a gap > 10 ms

Usage: parse_poll.py log1.fpga.txt [log2 ...]   (prints a table and medians)
"""
import re, statistics, sys

STAGES = ["rx_lost", "fec_lane_first", "fec_lanes_all", "fec_aligned",
          "pcs_block_lock", "pcs_lane_sync", "rx_up", "first_packet"]


def parse(path):
    t_act = None
    st = {}
    for line in open(path):
        if line.startswith("#"):
            continue
        f = line.split()
        t = int(f[0])
        if "ACTION" in line:
            t_act = t
            continue
        if t_act is None:
            continue
        ms = (t - t_act) / 1e6
        if "rx_packets" in line:
            g = re.search(r"gap_us=([\d.]+)", line)
            if g and float(g.group(1)) > 10_000:
                st.setdefault("first_packet", ms)
            continue
        kv = dict(x.split("=") for x in f[2:])
        rx, bl, ls, fec = (int(kv[k], 16) for k in ("rx_status", "block_lock", "lane_sync", "rsfec"))
        if not rx & 1:
            st.setdefault("rx_lost", ms)
        if "rx_lost" not in st:
            continue
        if fec & 0xF00:
            st.setdefault("fec_lane_first", ms)
        if fec & 0xF00 == 0xF00:
            st.setdefault("fec_lanes_all", ms)
        if fec & 0x4000:
            st.setdefault("fec_aligned", ms)
        if bl == 0xFFFFF:
            st.setdefault("pcs_block_lock", ms)
        if ls == 0xFFFFF:
            st.setdefault("pcs_lane_sync", ms)
        if rx & 3 == 3 and not rx & 0x1F0:
            st.setdefault("rx_up", ms)
    return st


def main():
    rows = [(p.split("/")[-1], parse(p)) for p in sys.argv[1:]]
    w = max(len(n) for n, _ in rows)
    print(f"{'run':<{w}} " + " ".join(f"{s:>14}" for s in STAGES))
    for n, st in rows:
        print(f"{n:<{w}} " + " ".join(f"{st[s]:14.3f}" if s in st else f"{'-':>14}" for s in STAGES))
    print(f"{'median':<{w}} " + " ".join(
        f"{statistics.median(v):14.3f}" if (v := [st[s] for _, st in rows if s in st]) else f"{'-':>14}"
        for s in STAGES))
    print(f"{'min':<{w}} " + " ".join(
        f"{min(v):14.3f}" if (v := [st[s] for _, st in rows if s in st]) else f"{'-':>14}" for s in STAGES))
    print(f"{'max':<{w}} " + " ".join(
        f"{max(v):14.3f}" if (v := [st[s] for _, st in rows if s in st]) else f"{'-':>14}" for s in STAGES))


if __name__ == "__main__":
    main()
