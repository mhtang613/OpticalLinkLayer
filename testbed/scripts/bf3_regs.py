#!/usr/bin/env python3
"""Read every BF3 port register we know how to decode, read-only. Runs on
max-dev-4 as root. Generalises pddr_poll.py to all the reads in
bf3_layouts.json (PDDR pages, 14 PPCNT counter groups, PTYS, PAOS, PPLM,
PMLP, SLRG and SLTP per lane).

Two modes:
  snapshot  read every entry once (or --reads a,b,c). 29 reads, ~0.2 s.
            (SLRG per lane and the per-TC congestion group are refused by
            the card from the host, so "all" skips them.)
            Run before and after a cut: the difference of the counters says
            what the port counted during the event.
  poll      repeat a schedule for --seconds: the --fast reads every cycle,
            and one --slow read every --every cycles, round-robin, so the
            state machine is sampled often and everything else sometimes.

Output CSV, one row per read (same as pddr_poll.py, plus the read name):
  t0_ns, t1_ns   CLOCK_REALTIME just before / after the access
  name           entry in bf3_layouts.json (PDDR0, PPCNT_Physical_Layer_Counters, ...)
  status         maccess_reg return code / register status (0/0 = ok)
  data           the raw register, hex; decode with merge_rec.py / bf3_decode()

Safety: only the GET method (1) is used. Every request is checked before it is
sent: for PPCNT the clr bit (byte 4, bit 31) must be 0, so a read never
clears a counter. The script cannot change the card.

Usage:
  bf3_regs.py snapshot --out before.csv [--reads PDDR0,PAOS]
  bf3_regs.py poll --seconds 15 --out poll.csv [--fast PDDR0,PDDR2] [--slow all] [--every 1]
Options: --layouts bf3_layouts.json (default: next to this script), --dev 01:00.0, --lib cmtcr.so
"""
import argparse, ctypes, glob, json, os, time

METHOD_GET = 1          # MACCESS_REG_METHOD_GET; SET (2) is never used
REG_ID_PPCNT = 0x5008
LIBS = ["/usr/lib/mstflint/python_tools/cmtcr.so", "/usr/lib64/mstflint/python_tools/cmtcr.so",
        "/usr/lib/x86_64-linux-gnu/mstflint/python_tools/cmtcr.so"]
DEFAULT_SLOW = ("PDDR6,PDDR8,PDDR1,PDDRb,PDDRf,PAOS,PTYS,PPLM,"
                "PPCNT_Physical_Layer_Counters,PPCNT_Physical_Layer_Statistical_Counters,"
                "PPCNT_physical_layer_recovery_counters,PPCNT_RS_FEC_Histogram_group,PPCNT_PLR_counters_group,"
                "PPCNT_IEEE_802_3_Counters,PPCNT_RFC_2863_Counters,PPCNT_Ethernet_Extended_Counters,"
                "PPCNT_Ethernet_Discard_Counters,SLTP0,SLTP1,SLTP2,SLTP3")
# Refused by the BF3 from the host (tested 2026-12-08 on max-dev-4, firmware 32.43.2402, DPU mode):
# register status 4 = "register not supported". Left out of "all"; name them explicitly to retry.
REFUSED = {"SLRG0", "SLRG1", "SLRG2", "SLRG3", "PPCNT_Per_Traffic_Class_Congestion_Counters"}


def load_lib(path):
    cands = [path] if path else LIBS + glob.glob("/usr/**/cmtcr.so", recursive=True)
    for p in cands:
        try:
            lib = ctypes.CDLL(p)
        except OSError:
            continue
        lib.mopen.restype = ctypes.c_void_p
        lib.mopen.argtypes = [ctypes.c_char_p]
        lib.mclose.argtypes = [ctypes.c_void_p]
        lib.maccess_reg.restype = ctypes.c_int
        lib.maccess_reg.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_int, ctypes.c_void_p,
                                    ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
                                    ctypes.POINTER(ctypes.c_int)]
        return lib, p
    raise SystemExit("cmtcr.so not found; run: dpkg -L mstflint | grep cmtcr  and pass --lib")


class Reader:
    def __init__(self, layouts, dev, lib):
        self.L = layouts
        self.lib, self.libpath = load_lib(lib)
        self.mf = self.lib.mopen(dev.encode())
        if not self.mf:
            raise SystemExit(f"mopen({dev}) failed (run as root?)")
        self.bufs, self.req = {}, {}
        for name, e in layouts.items():
            req = bytes.fromhex(e["request"])
            assert len(req) == e["size"], name
            if e["reg_id"] == REG_ID_PPCNT:
                assert not (req[4] & 0x80), f"{name}: PPCNT clr bit set in request"
            self.req[name] = req
            self.bufs[name] = (ctypes.c_uint8 * e["size"])()
        self.st = ctypes.c_int(0)

    def read(self, name):
        e, buf, req = self.L[name], self.bufs[name], self.req[name]
        ctypes.memmove(buf, req, len(req))          # fresh request each time (the reply overwrites it)
        self.st.value = 0
        t0 = time.clock_gettime_ns(time.CLOCK_REALTIME)
        rc = self.lib.maccess_reg(self.mf, e["reg_id"], METHOD_GET, buf, e["size"], e["size"], e["size"],
                                  ctypes.byref(self.st))
        t1 = time.clock_gettime_ns(time.CLOCK_REALTIME)
        return t0, t1, f"{rc}/{self.st.value}", bytes(buf).hex()

    def close(self):
        self.lib.mclose(self.mf)


def names(spec, L):
    if spec == "all":
        return [x for x in L if x not in REFUSED]
    out = [x for x in spec.split(",") if x]
    bad = [x for x in out if x not in L]
    if bad:
        raise SystemExit(f"unknown reads {bad}; known: {', '.join(L)}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("snapshot", "poll"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--reads", default="all", help="snapshot: which entries")
    ap.add_argument("--seconds", type=float, default=15.0)
    ap.add_argument("--fast", default="PDDR0,PDDR2", help="poll: read every cycle")
    ap.add_argument("--slow", default=DEFAULT_SLOW, help="poll: round-robin, one per --every cycles ('all' ok)")
    ap.add_argument("--every", type=int, default=1, help="poll: one slow read every N cycles (0 = none)")
    ap.add_argument("--layouts", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "bf3_layouts.json"))
    ap.add_argument("--dev", default="01:00.0")
    ap.add_argument("--lib", default=None)
    a = ap.parse_args()
    L = json.load(open(a.layouts))["reads"]
    r = Reader(L, a.dev, a.lib)
    n = bad = 0
    codes = {}
    t_start = time.monotonic()
    with open(a.out, "w") as f:
        f.write("t0_ns,t1_ns,name,status,data\n")

        def one(nm):
            nonlocal n, bad
            t0, t1, st, hx = r.read(nm)
            n += 1
            if st != "0/0":
                bad += 1
                codes[f"{nm}:{st}"] = codes.get(f"{nm}:{st}", 0) + 1
            f.write(f"{t0},{t1},{nm},{st},{hx}\n")

        try:
            if a.mode == "snapshot":
                for nm in names(a.reads, L):
                    one(nm)
            else:
                fast, slow = names(a.fast, L), names(a.slow, L)
                end, cyc, k = time.monotonic() + a.seconds, 0, 0
                while time.monotonic() < end:
                    for nm in fast:
                        one(nm)
                    cyc += 1
                    if a.every and slow and cyc % a.every == 0:
                        one(slow[k % len(slow)])
                        k += 1
        finally:
            r.close()
    dt = time.monotonic() - t_start
    print(f"bf3_regs {a.mode}: {n} reads in {dt:.2f} s ({1000 * dt / max(n, 1):.2f} ms each), "
          f"{bad} errors {codes or ''}, lib {r.libpath}")


if __name__ == "__main__":
    main()
