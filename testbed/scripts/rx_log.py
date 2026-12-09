#!/usr/bin/env python3
"""Log every packet of the sequence-numbered UDP stream (udp_blast.py --seq)
with its arrival time, so the receive gap a cut causes can be placed on an
absolute clock (runs on max-dev-4, the BF3 side; seq_rx.py only reports gaps
relative to the first packet).

Writes a CSV: rx_ns (CLOCK_REALTIME at recv), seq, tx_ns (sender's
CLOCK_REALTIME, from the payload).

Usage: rx_log.py --bind 10.99.0.4 --port 9999 --seconds 15 --out rx.csv
"""
import argparse, socket, struct, time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bind", required=True)
    ap.add_argument("--port", type=int, default=9999)
    ap.add_argument("--seconds", type=float, default=15.0)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 64 << 20)
    s.bind((a.bind, a.port))
    s.settimeout(0.05)
    end = time.monotonic() + a.seconds
    rows = []
    while time.monotonic() < end:
        try:
            data = s.recv(2048)
        except socket.timeout:
            continue
        now = time.clock_gettime_ns(time.CLOCK_REALTIME)
        if len(data) >= 16:
            seq, t_send = struct.unpack_from("<QQ", data)
            rows.append((now, seq, t_send))
    with open(a.out, "w") as f:
        f.write("rx_ns,seq,tx_ns\n")
        f.writelines(f"{r},{q},{t}\n" for r, q, t in rows)
    print(f"rx_log: {len(rows)} packets -> {a.out}")


if __name__ == "__main__":
    main()
