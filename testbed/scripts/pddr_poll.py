#!/usr/bin/env python3
"""Poll the BF3's PDDR register (port diagnostics) in a tight loop from one
process, read-only. Runs on max-dev-4 as root.

mstreg costs ~44 ms per read, mostly its own start-up; parallel mstreg
processes only queue on the card's register mailbox and finish out of order
(tested 2026-12-07). This opens the device once through mstflint's own
library (libmtcr, bundled whole in mstflint's python_tools/cmtcr.so) and calls
maccess_reg(GET) back to back, so each read costs only the access itself.

Output CSV, one row per read:
  t0_ns, t1_ns   CLOCK_REALTIME just before / after the access
  page           PDDR page_select (0 operational, 2 phy info, 6 link down, 8 link up)
  status         maccess_reg return code and register status (0/0 = ok)
  data           the 256-byte register, hex (decoded later with pddr_fields.json)

Only the GET method (1) is ever used: this script cannot change the card.
Usage: pddr_poll.py --seconds 15 --out pddr.csv [--pages 0,2,0,2,0,6] [--dev 01:00.0]
"""
import argparse, ctypes, glob, time

REG_ID_PDDR = 0x5031
METHOD_GET = 1                      # MACCESS_REG_METHOD_GET; SET (2) is never used
REG_SIZE = 0x100
LIBS = ["/usr/lib/mstflint/python_tools/cmtcr.so", "/usr/lib64/mstflint/python_tools/cmtcr.so",
        "/usr/lib/x86_64-linux-gnu/mstflint/python_tools/cmtcr.so"]


def load_lib(path):
    cands = [path] if path else LIBS + glob.glob("/usr/**/cmtcr.so", recursive=True)
    for p in cands:
        try:
            lib = ctypes.CDLL(p)
            lib.mopen.restype = ctypes.c_void_p
            lib.mopen.argtypes = [ctypes.c_char_p]
            lib.mclose.argtypes = [ctypes.c_void_p]
            lib.maccess_reg.restype = ctypes.c_int
            lib.maccess_reg.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_int, ctypes.c_void_p,
                                        ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
                                        ctypes.POINTER(ctypes.c_int)]
            return lib, p
        except OSError:
            continue
    raise SystemExit("cmtcr.so not found; run: dpkg -L mstflint | grep cmtcr  and pass --lib")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=15.0)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pages", default="0,2")
    ap.add_argument("--dev", default="01:00.0")
    ap.add_argument("--lib", default=None)
    a = ap.parse_args()
    pages = [int(p, 0) for p in a.pages.split(",")]
    lib, libpath = load_lib(a.lib)
    mf = lib.mopen(a.dev.encode())
    if not mf:
        raise SystemExit(f"mopen({a.dev}) failed (run as root?)")
    buf = (ctypes.c_uint8 * REG_SIZE)()
    st = ctypes.c_int(0)
    n = bad = 0
    codes = {}
    end = time.monotonic() + a.seconds
    with open(a.out, "w") as f:
        f.write("t0_ns,t1_ns,page,status,data\n")
        try:
            while time.monotonic() < end:
                for p in pages:
                    ctypes.memset(buf, 0, REG_SIZE)
                    buf[1] = 0x01           # local_port = 1 (dword 0, bits 23:16 = byte 1, big-endian)
                    buf[7] = p              # page_select (dword 1, bits 7:0)
                    st.value = 0
                    t0 = time.clock_gettime_ns(time.CLOCK_REALTIME)
                    rc = lib.maccess_reg(mf, REG_ID_PDDR, METHOD_GET, buf, REG_SIZE, REG_SIZE, REG_SIZE,
                                         ctypes.byref(st))
                    t1 = time.clock_gettime_ns(time.CLOCK_REALTIME)
                    n += 1
                    if rc or st.value:
                        bad += 1
                        codes[f"{rc}/{st.value}"] = codes.get(f"{rc}/{st.value}", 0) + 1
                    f.write(f"{t0},{t1},{p},{rc}/{st.value},{bytes(buf).hex()}\n")
        finally:
            lib.mclose(mf)
    dt = a.seconds
    print(f"pddr_poll: {n} reads in {dt:.1f} s ({n / dt:.0f}/s, {1000 * dt / max(n, 1):.2f} ms each), "
          f"{bad} errors {codes or ''}, lib {libpath}")


if __name__ == "__main__":
    main()
