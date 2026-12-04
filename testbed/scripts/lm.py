#!/usr/bin/env python3
"""Host tool for link_monitor (testbed/fpga/src/cmac_subsystem/link_monitor.sv).

Runs on max-fpga1 as root. Talks to the U250 over BAR2 of its first PCIe
function. Each CMAC port has its own monitor: port 0 at 0xA000, port 1 at
0xE000 (CMAC subsystem base + 0x2000).

  lm.py info  [--port P]                  ID, mode, live vector, FIFO state
  lm.py mode  [--port P] MODE             set MODE bits (see MODE_BITS)
  lm.py run   [--port P] --dark-ms D [--wait-s W] [--mode M] [--out FILE]
              [--cdr-hold-ms H] [--wd-ms W]
              flush, timed cut of D ms, wait W s, drain events, print stage
              times (ms after the cut ends) and save the raw trace as JSON.
              --cdr-hold-ms / --wd-ms set CDR_HOLD_CYCLES / WD_CYCLES (ID 0002)

Event bits and MODE bits are documented in link_monitor.sv.
"""
import argparse, json, mmap, os, struct, sys, time

BAR2 = "/sys/bus/pci/devices/0000:01:00.0/resource2"
NETDEV = {0: "enp1s0f0", 1: "enp1s0f1"}   # onic netdevs on max-fpga1
BASE = {0: 0xA000, 1: 0xE000}
TS_HZ = 322_265_625

ID, CTRL, MODE, CUT_CYCLES, CMD, EV_MASK, LIVE, FIFO_STATUS, EV_TS_LO, EV_TS_HI, EV_BITS, R_TS_HZ = \
    0x000, 0x004, 0x008, 0x00C, 0x010, 0x014, 0x018, 0x01C, 0x020, 0x024, 0x028, 0x02C
CDR_HOLD, WD_CYCLES = 0x030, 0x034          # ID 0x4C4D0002 only
CMD_START_CUT, CMD_FLUSH, CMD_RX_RESET, CMD_DFE_RESET = 1, 2, 4, 8

EV_NAMES = ["rx_status", "rx_aligned", "block_lock_all", "block_lock_any", "synced_all",
            "fec_am_lock_all", "fec_am_lock_any", "fec_lane_align", "local_fault", "remote_fault",
            "internal_local_fault", "received_local_fault", "gt_rxresetdone", "gt_txresetdone",
            "rx_frame_seen", "cut_active", "tx_hold", "rsfec_hi_ser", "rx_aligned_err", "rx_hi_ber",
            "gt_powergood", "rx_reset_pulse", "tx_frame_seen", "cdr_hold"]
EV = {n: i for i, n in enumerate(EV_NAMES)}
MODE_BITS = {"hold_tx_during_cut": 0, "hold_tx_until_rx_up": 1, "cdr_hold_during_cut": 2,
             "lpm_en": 3, "rx_reset_on_restore": 4, "cdr_hold_until_lock": 5, "fast_watchdog": 6}

# Stages reported after the cut ends: (name, bit, edge) -- first such edge after restore
STAGES = [
    ("fec_am_lock_any", "fec_am_lock_any", 1),
    ("fec_am_lock_all", "fec_am_lock_all", 1),
    ("fec_lane_align", "fec_lane_align", 1),
    ("block_lock_any", "block_lock_any", 1),
    ("block_lock_all", "block_lock_all", 1),
    ("synced_all", "synced_all", 1),
    ("rx_aligned", "rx_aligned", 1),
    ("rx_status", "rx_status", 1),
    ("local_fault_clear", "local_fault", 0),
    ("remote_fault_clear", "remote_fault", 0),
    ("first_rx_frame", "rx_frame_seen", 1),
    ("first_tx_frame", "tx_frame_seen", 1),
    ("cdr_hold_release", "cdr_hold", 0),
]


class Monitor:
    def __init__(self, port):
        fd = os.open(BAR2, os.O_RDWR | os.O_SYNC)
        self.m = mmap.mmap(fd, 0x20000, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
        self.base = BASE[port]

    def rd(self, off):
        return struct.unpack_from("<I", self.m, self.base + off)[0]

    def wr(self, off, val):
        struct.pack_into("<I", self.m, self.base + off, val & 0xFFFFFFFF)

    def check_id(self):
        v = self.rd(ID)
        if v not in (0x4C4D0001, 0x4C4D0002):
            sys.exit(f"link_monitor not found at 0x{self.base:x} (ID=0x{v:08x}); is the link-monitor bitstream loaded?")
        self.version = v & 0xFFFF

    def drain(self, limit=100_000):
        evs = []
        for _ in range(limit):
            hi = self.rd(EV_TS_HI)
            if not hi >> 31:
                break
            lo = self.rd(EV_TS_LO)
            bits = self.rd(EV_BITS) & 0xFFFFFF  # pops
            evs.append(((hi & 0xFFFF) << 32 | lo, bits))
        return evs


def decode(bits):
    return [n for n, i in EV.items() if bits >> i & 1]


def analyze(evs):
    """Times in ms relative to the end of the cut (restore), plus cut info."""
    res = {}
    t_start = t_end = None
    for ts, b in evs:
        if t_start is None and b >> EV["cut_active"] & 1:
            t_start = ts
        elif t_start is not None and t_end is None and not b >> EV["cut_active"] & 1:
            t_end = ts
    if t_start is None or t_end is None:
        return {"error": "no complete cut in trace"}
    ms = lambda ts: (ts - t_end) * 1e3 / TS_HZ
    res["dark_ms"] = (t_end - t_start) * 1e3 / TS_HZ
    # Link loss: first rx_status fall after the cut starts
    for ts, b in evs:
        if ts >= t_start and not b >> EV["rx_status"] & 1:
            res["rx_lost_after_cut_start_ms"] = (ts - t_start) * 1e3 / TS_HZ
            break
    # Watchdog (or other) RX resets: gt_rxresetdone falling edges
    resets, prev = [], None
    for ts, b in evs:
        cur = b >> EV["gt_rxresetdone"] & 1
        if prev == 1 and cur == 0:
            resets.append(round((ts - t_end) * 1e3 / TS_HZ, 3))
        prev = cur
    res["rx_resets_ms"] = resets
    # Our own RX reset pulses (MODE bit4 / bit6 / CMD): rx_reset_pulse rising edges
    ours, prev = [], None
    for ts, b in evs:
        cur = b >> EV["rx_reset_pulse"] & 1
        if prev == 0 and cur == 1:
            ours.append(round((ts - t_end) * 1e3 / TS_HZ, 3))
        prev = cur
    res["own_rx_resets_ms"] = ours
    # Stages: first edge after restore. For "rise" stages the bit must be 0 at
    # restore or go to 0 after it; a bit that never dropped counts as "already up".
    after = [(ts, b) for ts, b in evs if ts >= t_end]
    before = [b for ts, b in evs if ts < t_end]
    state_at_restore = before[-1] if before else 0
    for name, bit, edge in STAGES:
        i = EV[bit]
        prev = state_at_restore >> i & 1
        t = None
        for ts, b in after:
            cur = b >> i & 1
            if cur == edge and prev != edge:
                t = ms(ts)
            prev = cur
            if t is not None:
                break
        # Final value must be the target, otherwise use the LAST edge (it may flap)
        if t is not None:
            last = None
            prev = state_at_restore >> i & 1
            for ts, b in after:
                cur = b >> i & 1
                if cur == edge and prev != edge:
                    last = ms(ts)
                prev = cur
            res[name] = t
            if last != t:
                res[name + "_last"] = last
        elif (state_at_restore >> i & 1) == edge:
            res[name] = "already"
    return res


def cmd_info(mon, a):
    print(f"ID=0x{mon.rd(ID):08x} TS_HZ={mon.rd(R_TS_HZ)} CTRL=0x{mon.rd(CTRL):x} MODE=0x{mon.rd(MODE):x} "
          f"CUT_CYCLES={mon.rd(CUT_CYCLES)} EV_MASK=0x{mon.rd(EV_MASK):06x}")
    live = mon.rd(LIVE)
    st = mon.rd(FIFO_STATUS)
    print(f"LIVE=0x{live:06x} {decode(live)}")
    print(f"FIFO entries={st & 0x1FFF} overflow={st >> 31}")
    if mon.version >= 2:
        print(f"CDR_HOLD_CYCLES={mon.rd(CDR_HOLD)} WD_CYCLES={mon.rd(WD_CYCLES)}")


def cmd_mode(mon, a):
    mon.wr(MODE, int(a.mode, 0))
    if a.dfe_reset:
        mon.wr(CMD, CMD_DFE_RESET)
    print(f"MODE=0x{mon.rd(MODE):x}")


def cmd_run(mon, a):
    if a.mode is not None:
        old = mon.rd(MODE)
        mon.wr(MODE, int(a.mode, 0))
        if (old ^ int(a.mode, 0)) >> MODE_BITS["lpm_en"] & 1:
            mon.wr(CMD, CMD_DFE_RESET)   # equalizer mode changed: reset adaptation
            time.sleep(0.5)
    if a.cdr_hold_ms is not None or a.wd_ms is not None:
        if mon.version < 2:
            sys.exit("--cdr-hold-ms / --wd-ms need link_monitor ID 0x4C4D0002")
        if a.cdr_hold_ms is not None:
            mon.wr(CDR_HOLD, round(a.cdr_hold_ms * 1e-3 * TS_HZ))
        if a.wd_ms is not None:
            mon.wr(WD_CYCLES, round(a.wd_ms * 1e-3 * TS_HZ))
    cycles = round(a.dark_ms * 1e-3 * TS_HZ)
    mon.wr(CUT_CYCLES, cycles)
    mon.wr(CMD, CMD_FLUSH)
    time.sleep(0.01)
    t_wall = time.clock_gettime_ns(time.CLOCK_REALTIME)
    mon.wr(CMD, CMD_START_CUT)
    # Host-side first-frame timing: the RTL rx_frame_seen bit is re-set by frames
    # still in flight just after the cut starts, so it can't time the first frame
    # after recovery. Poll the driver's rx_packets counter instead (CLOCK_REALTIME;
    # the cut starts within a few us of t_wall).
    t_cut_end = t_wall + round(cycles * 1e9 / TS_HZ)
    t_stop = t_cut_end + round(a.wait_s * 1e9)
    stat = f"/sys/class/net/{NETDEV[a.port]}/statistics/rx_packets"
    host_first_rx = None
    base = None
    with open(stat) as fs:
        while True:
            now = time.clock_gettime_ns(time.CLOCK_REALTIME)
            if now >= t_stop:
                break
            if now < t_cut_end:
                time.sleep(min(0.001, (t_cut_end - now) / 1e9))
                continue
            fs.seek(0)
            n = int(fs.read())
            if base is None:
                base = n
            elif host_first_rx is None and n > base:
                host_first_rx = now
            time.sleep(0.0001 if host_first_rx is None else 0.01)
    st = mon.rd(FIFO_STATUS)
    evs = mon.drain()
    res = analyze(evs)
    res.update({"port": a.port, "mode": mon.rd(MODE), "cut_cycles": cycles, "overflow": st >> 31,
                "n_events": len(evs), "wall_start_ns": t_wall, "lm_version": mon.version,
                "cdr_hold_cycles": mon.rd(CDR_HOLD) if mon.version >= 2 else None,
                "wd_cycles": mon.rd(WD_CYCLES) if mon.version >= 2 else None,
                "host_first_rx_ms": None if host_first_rx is None else (host_first_rx - t_cut_end) / 1e6})
    if a.out:
        with open(a.out, "w") as f:
            json.dump({"result": res, "events": [[ts, b] for ts, b in evs]}, f)
    if a.trace:
        t0 = evs[0][0] if evs else 0
        for ts, b in evs:
            print(f"  {(ts - t0) * 1e3 / TS_HZ:12.6f} ms  0x{b:06x}  {' '.join(decode(b))}")
    print(json.dumps(res))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=0, choices=(0, 1))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("info")
    p = sub.add_parser("mode"); p.add_argument("mode"); p.add_argument("--dfe-reset", action="store_true")
    p = sub.add_parser("run")
    p.add_argument("--dark-ms", type=float, required=True)
    p.add_argument("--wait-s", type=float, default=3.0)
    p.add_argument("--mode", default=None)
    p.add_argument("--out", default=None)
    p.add_argument("--trace", action="store_true")
    p.add_argument("--cdr-hold-ms", type=float, default=None)
    p.add_argument("--wd-ms", type=float, default=None)
    a = ap.parse_args()
    mon = Monitor(a.port)
    mon.check_id()
    {"info": cmd_info, "mode": cmd_mode, "run": cmd_run}[a.cmd](mon, a)


if __name__ == "__main__":
    main()
