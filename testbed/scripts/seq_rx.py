#!/usr/bin/env python3
"""Receive the sequence-numbered UDP stream from udp_blast.py --seq and
report losses and gaps (runs on max-dev-4, the BF3 side).

Prints one JSON line:
  rx            packets received
  seq_first/last, expected = last - first + 1, lost = expected - rx
  dups, reordered
  gaps          every receive gap longer than --gap-ms: start (ms after the
                first packet), length in ms, sequence numbers missing across it,
                and the packets' age at arrival (receive time - send time;
                only meaningful as a difference, the hosts' clocks aren't synced)
  max_gap_ms    longest receive gap

Usage: seq_rx.py --bind 10.99.0.4 --port 9999 --seconds 8 [--gap-ms 5]
"""
import argparse, json, socket, struct, time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bind", required=True)
    ap.add_argument("--port", type=int, default=9999)
    ap.add_argument("--seconds", type=float, default=8.0)
    ap.add_argument("--gap-ms", type=float, default=5.0)  # sender batches every 1 ms
    a = ap.parse_args()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 64 << 20)
    s.bind((a.bind, a.port))
    s.settimeout(0.05)
    end = time.monotonic() + a.seconds
    rx = dups = reordered = 0
    seen_max = -1
    first = None
    t_first = t_prev = None
    seq_prev = None
    gaps = []
    gap_ns = a.gap_ms * 1e6
    while time.monotonic() < end:
        try:
            data = s.recv(2048)
        except socket.timeout:
            continue
        now = time.clock_gettime_ns(time.CLOCK_REALTIME)
        if len(data) < 16:
            continue
        seq, t_send = struct.unpack_from("<QQ", data)
        rx += 1
        if first is None:
            first, t_first = seq, now
        if seq <= seen_max:
            if seq == seq_prev:
                dups += 1
            else:
                reordered += 1
        if t_prev is not None and now - t_prev > gap_ns:
            gaps.append({"start_ms": round((t_prev - t_first) / 1e6, 3),
                         "len_ms": round((now - t_prev) / 1e6, 3),
                         "missing": int(seq - seq_prev - 1) if seq > seq_prev else 0,
                         "age_ms_after": round((now - t_send) / 1e6, 3)})
        seen_max = max(seen_max, seq)
        t_prev, seq_prev = now, seq
    out = {"rx": rx, "seq_first": first, "seq_last": seen_max,
           "expected": (seen_max - first + 1) if first is not None else 0,
           "dups": dups, "reordered": reordered, "gaps": gaps,
           "max_gap_ms": max((g["len_ms"] for g in gaps), default=0.0)}
    out["lost"] = out["expected"] - rx + dups
    print(json.dumps(out))


if __name__ == "__main__":
    main()
