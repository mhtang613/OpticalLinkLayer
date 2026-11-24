#!/usr/bin/env python
"""Per-stage recovery times from a LINK_EVENT_FILE written by the simulator.

For every OCS reconfiguration, and every NIC whose circuit changed, this prints
how long the NIC spent in each stage of bringing its link back up, and how long
RDMA then took to move data again.

Usage: python ocs_recovery_report.py <events file> [--csv]
Works with Python 2 and 3.
"""
from __future__ import print_function
import sys

# (state in the log, row label)
NIC_STAGES = [
    ("FAULT_DETECT", "Fault detect (signal lost, link still reported up)"),
    ("DARK", "Dark (link down, waiting for light)"),
    ("TRANSCEIVER", "Transceiver"),
    ("PHY_LOCK", "NIC PHY lock"),
    ("AUTONEG", "Auto-negotiation"),
    ("LINK_TRAINING", "IEEE 802.3 link-up timeouts"),
    ("FIRMWARE", "NIC firmware"),
    ("WAIT_PEER", "Waiting for the other end"),
]


def kv(fields):
    return dict(f.split("=", 1) for f in fields if "=" in f)


def parse(path):
    """Return (reconfigs, episodes, stats).

    reconfigs: list of {time, circuits, switch_time}
    episodes: list of per-NIC recoveries, each from signal loss to RDMA resuming
    """
    reconfigs, episodes, stats = [], [], {}
    open_ep = {}      # node -> episode still in progress
    last_change = {}  # node -> (state, time entered)
    for line in open(path):
        f = line.split()
        if len(f) < 2:
            continue
        t = int(f[0])
        if f[1] == "OCS" and f[2] == "CMD":
            a = kv(f[3:])
            reconfigs.append({"time": t, "circuits": a["circuits"], "switch_time": int(a["switch_time_ns"])})
        elif f[1] == "STATS":
            stats = kv(f[2:])
        elif f[1] == "NIC" and f[3] == "STATE":
            node, old, new = int(f[2]), f[4], f[5]
            a = kv(f[6:])
            if old == "UP":
                ep = {"node": node, "start": t, "stages": {}, "up": None, "peer": None, "cached": 0,
                      "resumed": None, "timeouts": 0, "qp_errors": 0, "suspends": 0,
                      "conn_start": None, "conn_done": None,
                      "reconfig": len(reconfigs) - 1 if reconfigs and reconfigs[-1]["time"] == t else None}
                open_ep[node] = ep
                episodes.append(ep)
            ep = open_ep.get(node)
            if ep is not None and ep["up"] is None:
                if node in last_change and last_change[node][0] == old:
                    ep["stages"][old] = ep["stages"].get(old, 0) + t - last_change[node][1]
                if new == "UP":
                    ep["up"] = t
                    ep["peer"] = int(a["peer"])
                    ep["cached"] = int(a["cached"])
            last_change[node] = (new, t)
        elif f[1] == "RDMA":
            node, ev = int(f[2]), f[3]
            ep = open_ep.get(node)
            if ep is None or ep["resumed"] is not None:
                continue
            if ev == "QP_TIMEOUT":
                ep["timeouts"] += 1
            elif ev == "QP_ERROR":
                ep["qp_errors"] += 1
            elif ev == "QP_SUSPEND":
                ep["suspends"] += 1
            elif ev == "CONN_START" and ep["up"] is not None and ep["conn_start"] is None:
                ep["conn_start"] = t
            elif ev == "CONN_DONE" and ep["conn_start"] is not None and ep["conn_done"] is None:
                ep["conn_done"] = t
            elif ev == "RESUMED" and ep["up"] is not None:
                ep["resumed"] = t
    return reconfigs, episodes, stats


def ms(ns):
    return "-" if ns is None else "%.3f" % (ns / 1e6)


def table(rows, header):
    widths = [max(len(str(r[i])) for r in [header] + rows) for i in range(len(header))]
    out = []
    for r in [header, ["-" * w for w in widths]] + rows:
        out.append("  ".join(str(c).ljust(widths[i]) if i == 0 else str(c).rjust(widths[i]) for i, c in enumerate(r)))
    return "\n".join(out)


def report(path, csv=False):
    reconfigs, episodes, stats = parse(path)
    if csv:
        print("reconfig,time_ms,node,new_peer,cached," + ",".join(s.lower() + "_ms" for s, _ in NIC_STAGES) +
              ",nic_total_ms,rdma_ms,total_ms,timer_expiries,qp_errors,conn_rebuild_ms")
    for ri, rc in enumerate(reconfigs):
        eps = sorted([e for e in episodes if e["reconfig"] == ri], key=lambda e: e["node"])
        if csv:
            for e in eps:
                nic = None if e["up"] is None else e["up"] - e["start"]
                rdma = None if e["resumed"] is None else e["resumed"] - e["up"]
                tot = None if e["resumed"] is None else e["resumed"] - e["start"]
                conn = None if e["conn_done"] is None else e["conn_done"] - e["conn_start"]
                print(",".join([str(ri + 1), ms(rc["time"]), str(e["node"]), str(e["peer"]), str(e["cached"])] +
                               [ms(e["stages"].get(s, 0)) for s, _ in NIC_STAGES] +
                               [ms(nic), ms(rdma), ms(tot), str(e["timeouts"]), str(e["qp_errors"]), ms(conn)]))
            continue
        print("=" * 78)
        print("Reconfiguration %d at t = %s ms -> circuits %s (OCS switching time %s ms)" %
              (ri + 1, ms(rc["time"]), rc["circuits"], ms(rc["switch_time"])))
        print("=" * 78)
        if not eps:
            print("no NIC lost its circuit\n")
            continue
        header = ["Stage (ms)"] + ["NIC %d" % e["node"] for e in eps]
        rows = [["New peer"] + [("NIC %d" % e["peer"]) if e["peer"] is not None else "-" for e in eps],
                ["Per-peer link state reused"] + ["yes" if e["cached"] else "no" for e in eps]]
        for s, label in NIC_STAGES:
            rows.append([label] + [ms(e["stages"].get(s, 0)) for e in eps])
        rows.append(["NIC recovery: signal lost -> link up"] + [ms(None if e["up"] is None else e["up"] - e["start"]) for e in eps])
        rows.append(["RDMA recovery: link up -> data acknowledged"] + [ms(None if e["resumed"] is None else e["resumed"] - e["up"]) for e in eps])
        if any(e["conn_done"] for e in eps):
            rows.append(["  of which connection setup or rebuild"] + [ms(None if e["conn_done"] is None else e["conn_done"] - e["conn_start"]) for e in eps])
        rows.append(["Total: OCS command -> data acknowledged"] + [ms(None if e["resumed"] is None else e["resumed"] - e["start"]) for e in eps])
        rows.append(["Retransmission timer expiries"] + [str(e["timeouts"]) for e in eps])
        rows.append(["Connections failed"] + [str(e["qp_errors"]) for e in eps])
        if any(e["suspends"] for e in eps):
            rows.append(["Connections suspended"] + [str(e["suspends"]) for e in eps])
        print(table(rows, header))
        print()
    if stats and not csv:
        print("Run totals: " + ", ".join("%s=%s" % (k, stats[k]) for k in sorted(stats)))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(__doc__)
    report(args[0], csv="--csv" in sys.argv)
