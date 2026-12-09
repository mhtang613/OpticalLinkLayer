#!/usr/bin/env python3
"""Record every CMAC status register and statistics counter of the U250
(OpenNIC, CMAC UltraScale+ PG203) once per --period-ms, for one link cut.
Runs on max-fpga1 as root, in parallel with lm.py.

Each cycle:
  1. write TICK (CMAC+0x2B0) = 1. This is the CMAC's pm_tick: it copies the
     internal statistics counters into the readable STAT_* registers. The
     counters then hold the counts since the previous tick (STAT_CYCLE_COUNT
     = the length of that interval in core-clock cycles), so each row is the
     count for one ~1 ms slice. The onic driver writes the same bit when you
     run `ethtool -S`, so do not run `ethtool -S` on the onic netdev while this
     runs: it would steal a slice.
  2. read all status registers. Most are latched (PG203): LL bits read 0 if
     the condition dropped at any moment since the last read; LH error bits
     read 1 if the error happened at any moment since the last read. So a
     1 ms poll still sees sub-ms excursions. link_monitor (lm.py) is not
     affected: it watches the CMAC's output wires, not these registers.
  3. read all 64-bit counters (low word at the offset, high word at +4).

Names and offsets: open-nic-driver onic_register.h (CMAC_OFFSET_*). Port 0
base 0x8000, port 1 0xC000, in BAR2 of function 0.

Output: CSV with one row per cycle: t0_ns, t1_ns (CLOCK_REALTIME around the
cycle), then one column per register (decimal). Header row has the names.
A first comment line holds the configuration registers read once at start.

The only write is TICK, which only refreshes the statistics registers; with
--no-tick nothing is written and only the status registers mean anything.

Usage: cmac_stats_poll.py --seconds 15 --out cmac.csv [--port 0] [--period-ms 1] [--no-tick]
"""
import argparse, mmap, os, struct, time

BAR2 = "/sys/bus/pci/devices/0000:01:00.0/resource2"
CMAC_BASE = {0: 0x8000, 1: 0xC000}
TICK = 0x2B0

CONF = [("GT_RESET", 0x0000), ("RESET", 0x0004), ("SWITCH_CORE_MODE", 0x0008), ("CONF_TX_1", 0x000C),
        ("CONF_RX_1", 0x0014), ("CORE_MODE", 0x0020), ("CORE_VERSION", 0x0024), ("CONF_TX_FC_CTRL_1", 0x0030),
        ("CONF_RX_FC_CTRL_1", 0x0084), ("CONF_RX_FC_CTRL_2", 0x0088), ("GT_LOOPBACK", 0x0090),
        ("CONF_AN_CTRL_1", 0x00A0), ("CONF_AN_CTRL_2", 0x00A4), ("CONF_AN_ABILITY", 0x00A8),
        ("CONF_LT_CTRL_1", 0x00AC), ("CONF_LT_TRAINED", 0x00B0), ("CONF_LT_PRESET", 0x00B4),
        ("CONF_LT_INIT", 0x00B8), ("USER_0", 0x00CC), ("RSFEC_CONF_IND_CORRECTION", 0x1000),
        ("RSFEC_CONF_ENABLE", 0x107C)]

# 32-bit status registers (latched where PG203 says so)
STATUS = [("STAT_TX_STATUS", 0x0200), ("STAT_RX_STATUS", 0x0204), ("STAT_STATUS_1", 0x0208),
          ("STAT_RX_BLOCK_LOCK", 0x020C), ("STAT_RX_LANE_SYNC", 0x0210), ("STAT_RX_LANE_SYNC_ERR", 0x0214),
          ("STAT_RX_AM_ERR", 0x0218), ("STAT_RX_AM_LEN_ERR", 0x021C), ("STAT_RX_AM_REPEAT_ERR", 0x0220),
          ("STAT_RX_PCSL_DEMUXED", 0x0224), ("STAT_RX_PCS_LANE_NUM_1", 0x0228), ("STAT_RX_PCS_LANE_NUM_2", 0x022C),
          ("STAT_RX_PCS_LANE_NUM_3", 0x0230), ("STAT_RX_PCS_LANE_NUM_4", 0x0234), ("STAT_RX_BIP_OVERRIDE", 0x0238),
          ("STAT_AN_STATUS", 0x0258), ("STAT_AN_ABILITY", 0x025C), ("STAT_AN_LINK_CTL_1", 0x0260),
          ("STAT_LT_STATUS_1", 0x0264), ("STAT_LT_STATUS_2", 0x0268), ("STAT_LT_STATUS_3", 0x026C),
          ("STAT_LT_STATUS_4", 0x0270), ("STAT_LT_COEF_0", 0x0274), ("STAT_LT_COEF_1", 0x0278),
          ("STAT_AN_LINK_CTL_2", 0x027C), ("STAT_RSFEC_STATUS", 0x1004), ("STAT_RSFEC_LANE_MAPPING", 0x1018)]

# 64-bit counters, refreshed by TICK
COUNTERS = ([("STAT_CYCLE_COUNT", 0x02B8)]
            + [(f"STAT_RX_BIP_ERR_{i}", 0x02C0 + 8 * i) for i in range(20)]
            + [(f"STAT_RX_FRAMING_ERR_{i}", 0x0360 + 8 * i) for i in range(20)]
            + [("STAT_RX_BAD_CODE", 0x0418), ("STAT_TX_FRAME_ERROR", 0x0458)]
            + [(n, 0x0500 + 8 * i) for i, n in enumerate(
                ["STAT_TX_TOTAL_PKTS", "STAT_TX_TOTAL_GOOD_PKTS", "STAT_TX_TOTAL_BYTES", "STAT_TX_TOTAL_GOOD_BYTES",
                 "STAT_TX_PKT_64_BYTES", "STAT_TX_PKT_65_127_BYTES", "STAT_TX_PKT_128_255_BYTES",
                 "STAT_TX_PKT_256_511_BYTES", "STAT_TX_PKT_512_1023_BYTES", "STAT_TX_PKT_1024_1518_BYTES",
                 "STAT_TX_PKT_1519_1522_BYTES", "STAT_TX_PKT_1523_1548_BYTES", "STAT_TX_PKT_1549_2047_BYTES",
                 "STAT_TX_PKT_2048_4095_BYTES", "STAT_TX_PKT_4096_8191_BYTES", "STAT_TX_PKT_8192_9215_BYTES",
                 "STAT_TX_PKT_LARGE", "STAT_TX_PKT_SMALL"])]
            + [("STAT_TX_BAD_FCS", 0x05B8), ("STAT_TX_UNICAST", 0x05D0), ("STAT_TX_MULTICAST", 0x05D8),
               ("STAT_TX_BROADCAST", 0x05E0), ("STAT_TX_VLAN", 0x05E8), ("STAT_TX_PAUSE", 0x05F0),
               ("STAT_TX_USER_PAUSE", 0x05F8)]
            + [(n, 0x0608 + 8 * i) for i, n in enumerate(
                ["STAT_RX_TOTAL_PKTS", "STAT_RX_TOTAL_GOOD_PKTS", "STAT_RX_TOTAL_BYTES", "STAT_RX_TOTAL_GOOD_BYTES",
                 "STAT_RX_PKT_64_BYTES", "STAT_RX_PKT_65_127_BYTES", "STAT_RX_PKT_128_255_BYTES",
                 "STAT_RX_PKT_256_511_BYTES", "STAT_RX_PKT_512_1023_BYTES", "STAT_RX_PKT_1024_1518_BYTES",
                 "STAT_RX_PKT_1519_1522_BYTES", "STAT_RX_PKT_1523_1548_BYTES", "STAT_RX_PKT_1549_2047_BYTES",
                 "STAT_RX_PKT_2048_4095_BYTES", "STAT_RX_PKT_4096_8191_BYTES", "STAT_RX_PKT_8192_9215_BYTES",
                 "STAT_RX_PKT_LARGE", "STAT_RX_PKT_SMALL", "STAT_RX_UNDERSIZE", "STAT_RX_FRAGMENT",
                 "STAT_RX_OVERSIZE", "STAT_RX_TOOLONG", "STAT_RX_JABBER", "STAT_RX_BAD_FCS", "STAT_RX_PKT_BAD_FCS",
                 "STAT_RX_STOMPED_FCS", "STAT_RX_UNICAST", "STAT_RX_MULTICAST", "STAT_RX_BROADCAST", "STAT_RX_VLAN",
                 "STAT_RX_PAUSE", "STAT_RX_USER_PAUSE", "STAT_RX_INRANGEERR", "STAT_RX_TRUNCATED"])]
            + [("STAT_RX_RSFEC_CORRECTED_CW_INC", 0x1008), ("STAT_RX_RSFEC_UNCORRECTED_CW_INC", 0x1010),
               ("STAT_RX_RSFEC_ERR_COUNT0_INC", 0x101C), ("STAT_RX_RSFEC_ERR_COUNT1_INC", 0x1024),
               ("STAT_RX_RSFEC_ERR_COUNT2_INC", 0x102C), ("STAT_RX_RSFEC_ERR_COUNT3_INC", 0x1034),
               ("STAT_RX_RSFEC_CW_INC", 0x103C)])

assert COUNTERS[[n for n, _ in COUNTERS].index("STAT_RX_TRUNCATED")][1] == 0x0710   # matches onic_register.h
assert COUNTERS[[n for n, _ in COUNTERS].index("STAT_TX_PKT_SMALL")][1] == 0x0588


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=15.0)
    ap.add_argument("--out", required=True)
    ap.add_argument("--port", type=int, default=0, choices=(0, 1))
    ap.add_argument("--period-ms", type=float, default=1.0)
    ap.add_argument("--no-tick", action="store_true", help="write nothing; counters then do not refresh")
    a = ap.parse_args()
    base = CMAC_BASE[a.port]
    fd = os.open(BAR2, os.O_RDWR | os.O_SYNC)
    prot = mmap.PROT_READ | (0 if a.no_tick else mmap.PROT_WRITE)
    m = mmap.mmap(fd, 0x20000, mmap.MAP_SHARED, prot)
    u32 = struct.Struct("<I").unpack_from
    rd = lambda off: u32(m, base + off)[0]
    now, RT = time.clock_gettime_ns, time.CLOCK_REALTIME
    period = int(a.period_ms * 1e6)
    st_addr = [off for _, off in STATUS]
    c_addr = [off for _, off in COUNTERS]
    n = 0
    with open(a.out, "w") as f:
        f.write("# conf " + " ".join(f"{k}=0x{rd(o):08x}" for k, o in CONF)
                + f" port={a.port} base=0x{base:x} tick={not a.no_tick}\n")
        f.write("t0_ns,t1_ns," + ",".join(n_ for n_, _ in STATUS + COUNTERS) + "\n")
        if not a.no_tick:
            struct.pack_into("<I", m, base + TICK, 1)        # start the first slice now
        t_next = now(RT) + period
        end = now(RT) + int(a.seconds * 1e9)
        while True:
            while now(RT) < t_next:                          # busy-wait: sleep() is too coarse at 1 ms
                pass
            t_next += period
            t0 = now(RT)
            if t0 >= end:
                break
            if not a.no_tick:
                struct.pack_into("<I", m, base + TICK, 1)
            sv = [rd(o) for o in st_addr]
            cv = [rd(o) | (rd(o + 4) << 32) for o in c_addr]
            t1 = now(RT)
            f.write(f"{t0},{t1}," + ",".join(map(str, sv + cv)) + "\n")
            n += 1
    print(f"cmac_stats_poll: {n} cycles of {len(STATUS)} status + {len(COUNTERS)} counters, "
          f"period {a.period_ms} ms, out {a.out}")


if __name__ == "__main__":
    main()
