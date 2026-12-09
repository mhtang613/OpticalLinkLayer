#!/usr/bin/env python3
"""Send small UDP packets, optionally rate-limited and sequence-numbered.

BF3 -> FPGA (max-dev-4): the first packet the FPGA side receives after a cut
marks "link usable". FPGA -> BF3 (max-fpga1): with --seq, each packet carries
a sequence number and send time, and seq_rx.py on the BF3 counts losses and
the gap a cut causes. Needs a static neighbor entry for --dst so no ARP is
needed after a cut.

Usage: udp_blast.py --dst 10.99.0.3 --seconds 10 [--pps 100000] [--seq] [--tick 0.0001]
  --pps 0 (default) sends as fast as one core allows. Experiment 1 used that
  (~600-800 kpps) and the onic RX path stalled after ~51 M packets, so
  experiment 2 uses a limit.
"""
import argparse, socket, struct, time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dst", required=True)
    ap.add_argument("--port", type=int, default=9)  # discard
    ap.add_argument("--seconds", type=float, default=10.0)
    ap.add_argument("--size", type=int, default=64)
    ap.add_argument("--pps", type=float, default=0, help="packets per second, 0 = unlimited")
    ap.add_argument("--seq", action="store_true", help="payload = u64 seq, u64 CLOCK_REALTIME ns")
    ap.add_argument("--tick", type=float, default=1e-3,
                    help="rate-limited: send pps*tick packets back to back every tick seconds (default 1 ms; "
                         "smaller = finer timing of the first packet after a cut)")
    a = ap.parse_args()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    pad = b"\0" * max(0, a.size - 16)
    fixed = b"\0" * a.size
    dst = (a.dst, a.port)
    sent = err = seq = 0
    tick = a.tick                                 # send in batches every tick when rate-limited
    batch = max(1, round(a.pps * tick)) if a.pps > 0 else 64
    t0 = time.monotonic()
    end = t0 + a.seconds
    t_next = t0
    while True:
        now = time.monotonic()
        if now >= end:
            break
        if a.pps > 0:
            if now < t_next:
                time.sleep(max(0.0, t_next - now - 50e-6))
                continue
            t_next += tick
        for _ in range(batch):
            payload = struct.pack("<QQ", seq, time.clock_gettime_ns(time.CLOCK_REALTIME)) + pad if a.seq else fixed
            try:
                s.sendto(payload, dst)
                sent += 1
            except OSError:
                err += 1
            seq += 1
    dt = time.monotonic() - t0
    print(f"# udp_blast sent={sent} errors={err} seq_last={seq - 1} seconds={dt:.3f} pps={sent / dt:.0f}")


if __name__ == "__main__":
    main()
