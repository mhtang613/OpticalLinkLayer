#!/usr/bin/env python3
"""Merge one two-sided cut recording onto a single timeline: ms after the
FPGA restores its TX (t = 0; the cut started at -dark_ms).

Copy the BF3 folder (max-dev-4 ~/bf3_pddr/<label>/) and the FPGA folder
(max-fpga1 ~/fpga_rec/<label>/) into one local folder, then:
    merge_rec.py <dir> [--traffic] [--series NAME[,NAME]] [--from MS] [--to MS]

Reads whatever is there:
  rec*.json         lm.py: link_monitor events on the FPGA (needed: defines t = 0)
  regs_poll.csv     bf3_regs.py poll: every change of every decoded BF3 field
    (older runs: pddr.csv from pddr_poll.py, or fsm.log from the mstreg loop)
  regs_before.csv / regs_after.csv   bf3_regs.py snapshots: every field that differs
  cmac.csv          cmac_stats_poll.py: FPGA status-register changes and the counters
                    per phase; --series prints chosen counters per 1 ms slice
  rx.csv            rx_log.py: gaps in the FPGA->BF3 sequence stream at the BF3
  ethtool_before/after.txt (both sides): counters that changed

--traffic also prints packet/byte counters in the BF3 poll (off: they change every read).
"""
import argparse, csv, glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
TRAFFIC = re.compile(r"octets|pkts|packets|frames|bytes|_bufs|time_since_last_clear|_ticks$|timestamp", re.I)


def load_layouts():
    p = os.path.join(HERE, "bf3_layouts.json")
    return json.load(open(p))["reads"] if os.path.exists(p) else {}


def bf3_decode(entry, raw):
    """{field: int} for one register reply; _high/_low pairs joined into one 64-bit value."""
    flds = entry["fields"]
    if "variants" in entry:
        b, bit, size = entry["version_field"]
        ver = (int.from_bytes(raw[b:b + 4], "big") >> bit) & ((1 << size) - 1)
        flds = entry["variants"].get(str(ver), flds)
    out, enums = {}, {}
    for name, byte, bit, size, enum in flds:
        if byte + 4 > len(raw):
            continue
        out[name] = (int.from_bytes(raw[byte:byte + 4], "big") >> bit) & ((1 << size) - 1)
        if enum:
            enums[name] = enum
    for name, byte, n in entry.get("strings", []):
        out[name] = raw[byte:byte + n].split(b"\0")[0].decode("ascii", "replace")
    for k in [k for k in out if k.endswith("_high")]:
        lo = k[:-5] + "_low"
        if lo in out:
            out[k[:-5]] = (out.pop(k) << 32) | out.pop(lo)
    return out, enums


def fmt(v, enum=None):
    if isinstance(v, str):
        return repr(v)
    s = f"{v:#x}" if v > 9 else str(v)
    return s + (f"({enum[str(v)]})" if enum and str(v) in enum else "")


def read_regs_csv(path):
    rows = list(csv.reader(open(path)))[1:]
    return [(int(t0), int(t1), nm, st, bytes.fromhex(hx)) for t0, t1, nm, st, hx in rows]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--traffic", action="store_true")
    ap.add_argument("--series", default="")
    ap.add_argument("--from", dest="t_from", type=float, default=None)
    ap.add_argument("--to", dest="t_to", type=float, default=400.0)
    a = ap.parse_args()
    d = a.dir
    jf = sorted(glob.glob(os.path.join(d, "rec*.json")))
    if not jf:
        sys.exit("no rec*.json (lm.py output) in " + d)
    r = json.load(open(jf[0]))["result"]
    t_restore = r["wall_start_ns"] + round(r["cut_cycles"] * 1e9 / 322_265_625)
    dark = r["dark_ms"] if "dark_ms" in r else r["cut_cycles"] / 322_265.625
    ms = lambda ns: (ns - t_restore) / 1e6
    lo = -dark - 50 if a.t_from is None else a.t_from
    print(f"t=0: FPGA TX restored; cut started at {-dark:.0f} ms. Window for detail: [{lo:.0f}, {a.t_to:.0f}] ms\n")
    L = load_layouts()

    # ---------------- BF3 registers during the cut
    print("== BF3 registers during the cut: each change, with its window [start of the previous read of that register, end of this read]")
    last, moving_state, prev_t0 = {}, {}, {}
    poll = os.path.join(d, "regs_poll.csv")
    pddr = os.path.join(d, "pddr.csv")
    if os.path.exists(poll) or os.path.exists(pddr):
        if os.path.exists(poll):
            rows = read_regs_csv(poll)
        else:   # pddr_poll.py format: page number instead of name
            rows = [(t0, t1, f"PDDR{int(pg):x}", st, raw) for t0, t1, pg, st, raw in read_regs_csv(pddr)]
        errs = {}
        for _, _, nm, st, _ in rows:
            if st != "0/0":
                errs[f"{nm}:{st}"] = errs.get(f"{nm}:{st}", 0) + 1
        dts = sorted((t1 - t0) / 1e6 for t0, t1, *_ in rows)
        cnt = {}
        for _, _, nm, _, _ in rows:
            cnt[nm] = cnt.get(nm, 0) + 1
        print(f"  {len(rows)} reads, errors {errs or 0}, read time median {dts[len(dts) // 2]:.2f} ms, "
              f"max {dts[-1]:.2f} ms")
        print("  reads per register:", ", ".join(f"{k} {v}" for k, v in cnt.items()))
        for t0, t1, nm, st, raw in rows:
            if st != "0/0" or nm not in L:
                continue
            t_prev = prev_t0.get(nm, t0)
            prev_t0[nm] = t0
            vals, enums = bf3_decode(L[nm], raw)
            ch = []
            for k, v in vals.items():
                key = (nm, k)
                if key in last and nm.startswith("PPCNT") and TRAFFIC.search(k) and not a.traffic:
                    moving = v != last[key]           # traffic counter: report only stop / restart
                    if moving_state.get(key, moving) != moving:
                        ch.append(f"{k} {'STARTS moving' if moving else 'STOPS'} (+{v - last[key]} in this sample)")
                    moving_state[key] = moving
                elif key in last and last[key] != v:
                    if a.traffic or not TRAFFIC.search(k):
                        if nm.startswith("PPCNT"):
                            ch.append(f"{k} +{v - last[key]}")
                        else:
                            ch.append(f"{k}: {fmt(last[key], enums.get(k))} -> {fmt(v, enums.get(k))}")
                last[key] = v
            if ch and lo <= ms(t0) <= a.t_to:
                for c in ch:
                    print(f"  [{ms(t_prev):9.2f}, {ms(t1):9.2f}]  {nm} {c}")
    else:
        fsm = os.path.join(d, "fsm.log")
        for line in (open(fsm) if os.path.exists(fsm) else []):
            p = line.split()
            t0, t1, page, kv = int(p[0]), int(p[1]), p[2], dict(x.split("=") for x in p[3:])
            for k, v in kv.items():
                if last.get((page, k)) != v:
                    print(f"  [{ms(t0):9.1f}, {ms(t1):9.1f}]  {page} {k}: {last.get((page, k))} -> {v}")
                    last[(page, k)] = v

    # ---------------- BF3 snapshots: before vs after
    b, f_ = os.path.join(d, "regs_before.csv"), os.path.join(d, "regs_after.csv")
    if os.path.exists(b) and os.path.exists(f_):
        print("\n== BF3 snapshot before vs after the cut (every field that differs)")
        before = {nm: (st, raw) for _, _, nm, st, raw in read_regs_csv(b)}
        bad = {nm: st for nm, (st, _) in before.items() if st != "0/0"}
        if bad:
            print("  reads that failed (not supported or not allowed from the host):", bad)
        for _, _, nm, st, raw in read_regs_csv(f_):
            if st != "0/0" or nm not in before or before[nm][0] != "0/0" or nm not in L:
                continue
            v0, en = bf3_decode(L[nm], before[nm][1])
            v1, _ = bf3_decode(L[nm], raw)
            diffs = [(k, v0[k], v1[k]) for k in v1 if k in v0 and v0[k] != v1[k]]
            if diffs:
                print(f"  {nm}:")
                for k, x, y in diffs:
                    if nm.startswith("PPCNT"):
                        print(f"      {k:55s} +{y - x}")
                    else:
                        print(f"      {k:55s} {fmt(x, en.get(k))} -> {fmt(y, en.get(k))}")

    # ---------------- FPGA CMAC registers
    cm = os.path.join(d, "cmac.csv")
    if os.path.exists(cm):
        lines = open(cm).read().splitlines()
        conf = lines[0] if lines[0].startswith("#") else ""
        rows = list(csv.reader([x for x in lines if not x.startswith("#")]))
        hdr, rows = rows[0], [list(map(int, x)) for x in rows[1:] if x]
        idx = {h: i for i, h in enumerate(hdr)}
        n_status = idx["STAT_CYCLE_COUNT"] - 2
        status = hdr[2:2 + n_status]
        counters = hdr[2 + n_status:]
        per = [(rows[i][0] - rows[i - 1][0]) / 1e6 for i in range(1, len(rows))]
        print(f"\n== FPGA CMAC registers ({len(rows)} slices, period median {sorted(per)[len(per) // 2]:.3f} ms, "
              f"max {max(per):.3f} ms)")
        print("  " + conf)
        print("  status register changes (latched bits: LL = dropped at some moment in the slice, "
              "LH = error at some moment):")
        prev = None
        for row in rows:
            t = ms(row[0])
            if prev is not None and lo <= t <= a.t_to:
                for h in [x for x in status if x != "STAT_RX_BIP_OVERRIDE"]:   # BIP_OVERRIDE = last received BIP byte, changes every read
                    if row[idx[h]] != prev[idx[h]]:
                        print(f"    {t:9.3f}  {h:28s} 0x{prev[idx[h]]:08x} -> 0x{row[idx[h]]:08x}")
            prev = row
        t_lock = None
        res_lock = r.get("block_lock_all") or r.get("fec_am_lock_any")
        if isinstance(res_lock, (int, float)):
            t_lock = res_lock
        phases = [("before cut", -1e9, -dark), ("dark", -dark, 0), ("restore..lock", 0, t_lock or 0),
                  ("lock..+400", t_lock or 0, 400), ("after +400", 400, 1e9)]
        print(f"  counters summed per phase (each slice is the count since the previous TICK; "
              f"lock = FPGA block_lock_all at {t_lock} ms):")
        print("    " + f"{'counter':34s}" + "".join(f"{p[0]:>16s}" for p in phases))
        for h in counters:
            if h == "STAT_CYCLE_COUNT":
                continue
            sums = [sum(row[idx[h]] for row in rows if p0 <= ms(row[0]) < p1) for _, p0, p1 in phases]
            if any(sums):
                print("    " + f"{h:34s}" + "".join(f"{s:16d}" for s in sums))
        want = [x for x in a.series.split(",") if x]
        for h in want:
            if h not in idx:
                print(f"  (no column {h})")
                continue
            print(f"  series {h} (ms, count in slice), nonzero slices in the window:")
            for row in rows:
                if lo <= ms(row[0]) <= a.t_to and row[idx[h]]:
                    print(f"    {ms(row[0]):9.3f}  {row[idx[h]]}")

    # ---------------- packets at the BF3
    rx = os.path.join(d, "rx.csv")
    if os.path.exists(rx):
        print("\n== BF3 receive (FPGA->BF3 sequence stream)")
        rows = [(int(x), int(y)) for x, y, _ in list(csv.reader(open(rx)))[1:]]
        for i in range(1, len(rows)):
            (ta, sa), (tb, sb) = rows[i - 1], rows[i]
            if tb - ta > 5e6:
                print(f"  last packet before gap {ms(ta):9.1f} (seq {sa}), first after {ms(tb):9.1f} (seq {sb}), "
                      f"lost {sb - sa - 1}")

    # ---------------- host ethtool counters
    for side in ("", "fpga_", "bf3_"):
        e0, e1 = os.path.join(d, f"{side}ethtool_before.txt"), os.path.join(d, f"{side}ethtool_after.txt")
        if os.path.exists(e0) and os.path.exists(e1):
            kv = lambda p: dict(re.findall(r"^\s+([\w\[\]\.:-]+): (\d+)$", open(p).read(), re.M))
            x, y = kv(e0), kv(e1)
            ch = {k: int(y[k]) - int(x[k]) for k in y if k in x and x[k] != y[k]}
            print(f"\n== {side or ''}ethtool -S changes ({len(ch)} counters)")
            for k, v in ch.items():
                if a.traffic or not TRAFFIC.search(k):
                    print(f"  {k:45s} +{v}")

    print("\n== FPGA (lm.py, ms after restore)")
    for k in ("rx_lost_after_cut_start_ms", "rx_resets_ms", "fec_am_lock_any", "fec_am_lock_all", "block_lock_all",
              "synced_all", "rx_status", "first_rx_frame", "first_tx_frame", "host_first_rx_ms"):
        print(f"  {k:28s} {r.get(k)}")


if __name__ == "__main__":
    main()
