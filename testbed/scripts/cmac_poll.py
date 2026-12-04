#!/usr/bin/env python3
"""Poll OpenNIC CMAC status registers from the host and log every change.

Runs on max-fpga1 as root. Reads BAR2 of the U250's first function (shell
register space) in a tight loop and prints one line per change, timestamped
with CLOCK_REALTIME in ns (so it can be lined up with events on other hosts,
to NTP accuracy) and with the poll-loop count.

Registers (PG203, CMAC UltraScale+; offsets relative to the CMAC base):
  0x0204 STAT_RX_STATUS   bit0 rx_status (LL), bit1 rx_aligned (LL),
                          bit2 misaligned, bit3 aligned_err, bit4 hi_ber,
                          bit5 remote_fault, bit6 local_fault,
                          bit7 internal_local_fault, bit8 received_local_fault
  0x020C STAT_RX_BLOCK_LOCK  per PCS lane (LL)
  0x0210 STAT_RX_LANE_SYNC   per PCS lane (LL)
  0x1004 STAT_RX_RSFEC_STATUS (raw)
LL = latched low, LH = latched high: a read returns the latched value and
clears the latch, so continuous polling sees every excursion.

Also tracks the netdev's rx_packets counter (sysfs). A gap longer than
200 us is reported when traffic resumes ("resumed gap_us=..."), so the
first packet received after a cut shows up as an event. The driver updates
the counter in batches, so this is accurate to ~0.1 ms, not to the poll period.

Usage: cmac_poll.py --port 0 --seconds 10 [--netdev enp1s0f0] > log.txt
"""
import argparse, mmap, os, struct, sys, time

BAR2 = "/sys/bus/pci/devices/0000:01:00.0/resource2"
CMAC_BASE = {0: 0x8000, 1: 0xC000}
REGS = [("rx_status", 0x0204), ("block_lock", 0x020C), ("lane_sync", 0x0210), ("rsfec", 0x1004)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=0, choices=(0, 1))
    ap.add_argument("--seconds", type=float, default=10.0)
    ap.add_argument("--netdev", default=None, help="netdev whose rx_packets to track")
    ap.add_argument("--gt-reset-at", type=float, default=None,
                    help="seconds after start: write GT_RESET_REG (CMAC+0x0) = 1, the crude cut available in the stock design")
    a = ap.parse_args()

    base = CMAC_BASE[a.port]
    fd = os.open(BAR2, os.O_RDWR | os.O_SYNC)
    prot = mmap.PROT_READ | (mmap.PROT_WRITE if a.gt_reset_at is not None else 0)
    m = mmap.mmap(fd, 0x20000, mmap.MAP_SHARED, prot)
    addrs = [base + off for _, off in REGS]
    unpack = struct.Struct("<I").unpack_from
    rxf = open(f"/sys/class/net/{a.netdev}/statistics/rx_packets", "rb", buffering=0) if a.netdev else None

    def rx_packets():
        rxf.seek(0)
        return int(rxf.read())

    now = time.clock_gettime_ns
    RT = time.CLOCK_REALTIME
    last = [None] * len(REGS)
    last_rx = rx_packets() if rxf else None
    last_move = None  # time rx_packets last changed
    GAP_NS = 200_000  # the driver updates stats in batches; only gaps longer than this count
    print(f"# cmac_poll port={a.port} base=0x{base:x} start_ns={now(RT)}", flush=True)
    t0 = now(RT)
    end = t0 + int(a.seconds * 1e9)
    reset_at = None if a.gt_reset_at is None else t0 + int(a.gt_reset_at * 1e9)
    n = 0
    while True:
        t = now(RT)
        if t >= end:
            break
        n += 1
        if reset_at is not None and t >= reset_at:
            struct.pack_into("<I", m, base + 0x0, 1)
            t1 = now(RT)
            print(t, n, f"ACTION gt_reset write=1 done_ns={t1} readback=0x{unpack(m, base)[0]:08x}", flush=True)
            reset_at = None
        vals = [unpack(m, ad)[0] for ad in addrs]
        if vals != last:
            print(t, n, " ".join(f"{name}=0x{v:08x}" for (name, _), v in zip(REGS, vals)), flush=True)
            last = vals
        if rxf and (n & 7) == 0:  # sysfs read is slower; sample every 8th loop
            r = rx_packets()
            if r != last_rx:
                if last_move is None or t - last_move > GAP_NS:
                    gap = "" if last_move is None else f" gap_us={(t - last_move) / 1e3:.1f} last_before_gap_ns={last_move}"
                    print(t, n, f"rx_packets={r} resumed{gap}", flush=True)
                last_move = t
                last_rx = r
    dt = (now(RT) - t0) / 1e9
    print(f"# done loops={n} seconds={dt:.3f} mean_period_us={dt / max(n, 1) * 1e6:.2f}", flush=True)


if __name__ == "__main__":
    main()
