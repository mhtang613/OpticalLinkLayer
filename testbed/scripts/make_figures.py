#!/usr/bin/env python3
"""Poster/presentation figures for the FPGA NIC link-recovery study.

Writes three standalone SVGs (light background, print-friendly) into testbed/figures/:
  timeline_100ms.svg  one 100 ms cut, default NIC (V0) vs the shipped version (V-all),
                      drawn from the link monitor's recorded event traces
  testbed.svg         physical testbed: servers, VMs, U250, BF3, cables, traffic
  architecture.svg    OpenNIC datapath on the U250 and where the link monitor sits

Usage (from testbed/):  python3 scripts/make_figures.py
The timeline picks the run in each group whose link-up time is closest to the group
median (V0: 655.2 ms, V-all: 134.8 ms), so it shows a typical cut, not a best case.
"""
import glob, json, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
TB = os.path.dirname(HERE)
OUT = os.path.join(TB, "figures")
sys.path.insert(0, HERE)
from lm import EV, EV_NAMES, TS_HZ  # noqa: E402

FONT = "Helvetica, Arial, sans-serif"
INK, INK2, MUTED, RULE = "#141413", "#52514e", "#8a8984", "#dcdbd6"
C_WAIT, C_STUCK, C_RELOCK, C_HOST = "#2a78d6", "#eb6834", "#eda100", "#e87ba4"
C_UP, C_DARK = "#e6e5e0", "#9a9994"
# BF3 lockable-signal estimate, ms after restore: median first FEC lock of the V2b and V3a runs,
# computed by breakdown.py (run that first).
PEER_EST = round(json.load(open(os.path.join(TB, "results", "breakdown.json")))["peer_est_ms"], 1)


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def text(x, y, s, size=14, fill=INK, anchor="start", weight="normal", style=""):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{weight}" {style}>{esc(s)}</text>')


# ---------------------------------------------------------------- timeline
def pick(variant, dark, target):
    best = None
    for f in glob.glob(os.path.join(TB, "results", "exp2", variant, f"d{dark}_r*.json")):
        r = json.load(open(f))["result"]
        if r.get("overflow") or not isinstance(r.get("rx_status"), float):
            continue
        d = abs(r["rx_status"] - target)
        if best is None or d < best[0]:
            best = (d, f)
    return best[1]


def trace(f):
    j = json.load(open(f))
    r, evs = j["result"], j["events"]
    t_start = t_end = None
    for ts, b in evs:
        if t_start is None and b >> EV["cut_active"] & 1:
            t_start = ts
        elif t_start is not None and t_end is None and not b >> EV["cut_active"] & 1:
            t_end = ts
    ms = lambda ts: (ts - t_end) * 1e3 / TS_HZ
    lost = next(ms(ts) for ts, b in evs if ts >= t_start and not b >> EV["rx_status"] & 1)
    own, cmac, prev_p, prev_r = [], [], None, None
    for ts, b in evs:
        p, rd = b >> EV["rx_reset_pulse"] & 1, b >> EV["gt_rxresetdone"] & 1
        if prev_p == 0 and p == 1:
            own.append(ms(ts))
        if prev_r == 1 and rd == 0 and not p and not any(abs(ms(ts) - o) < 0.05 for o in own):
            cmac.append(ms(ts))
        prev_p, prev_r = p, rd
    first = lambda bit: next(ms(ts) for ts, b in evs if ts > t_end and b >> EV[bit] & 1)
    return {"file": os.path.relpath(f, TB), "lost": lost, "own": own, "cmac": cmac,
            "lock": first("fec_am_lock_any"), "up": first("rx_status"),
            "frame": first("rx_frame_seen"), "host": r.get("host_first_rx_ms"),
            "dark": (t_end - t_start) * 1e3 / TS_HZ}


def tx_hold_end(rel):
    j = json.load(open(os.path.join(TB, rel)))
    evs, t_end, t_start = j["events"], None, None
    for ts, b in evs:
        if t_start is None and b >> EV["cut_active"] & 1:
            t_start = ts
        elif t_start is not None and t_end is None and not b >> EV["cut_active"] & 1:
            t_end = ts
    return next((ts - t_end) * 1e3 / TS_HZ for ts, b in evs if ts > t_end and not b >> EV["tx_hold"] & 1)


def timeline():
    v0 = trace(pick("V0", 100, 655.2))
    v2 = trace(pick("Vall", 100, 134.8))
    v2["hold_end"] = tx_hold_end(v2["file"])
    W, H = 1400, 650
    # Axis starts at -105 ms: the V3a/V-all traces begin ~110 ms before restore with an
    # unexplained pre-cut RX reset (link back up by ~-107.7 ms), so nothing earlier is drawn.
    X0, X1, T0, T1 = 230, 1370, -105.0, 700.0
    x = lambda t: X0 + (t - T0) / (T1 - T0) * (X1 - X0)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="{FONT}">',
         '<defs><pattern id="hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
         f'<rect width="8" height="8" fill="#f1f0ec"/><line x1="0" y1="0" x2="0" y2="8" stroke="{C_DARK}" stroke-width="3"/></pattern></defs>',
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
         text(30, 44, "One 100 ms cut, traced on the FPGA: default NIC vs. our NIC (V-all)", 24, weight="bold"),
         text(30, 72, "Time in ms after the FPGA re-enables its transmitter (circuit restored, t = 0). "
              "Events timestamped by the on-FPGA link monitor at 3.1 ns resolution.", 15, INK2)]
    # legend
    leg = [("url(#hatch)", "Cut: FPGA transmitter off"), (C_WAIT, "Waiting for BF3 signal"),
           (C_STUCK, "Receiver stuck (CMAC watchdog)"), (C_RELOCK, "Relock and align"),
           (C_HOST, "Link up, waiting for BF3 traffic"), (C_UP, "Link up, traffic flowing"), (INK, "TX held")]
    lx = 30
    for fill, lab in leg:
        o.append(f'<rect x="{lx}" y="{103 if fill == INK else 96}" width="16" height="{5 if fill == INK else 16}" rx="{1 if fill == INK else 3}" fill="{fill}"/>')
        o.append(text(lx + 22, 109, lab, 13.5, INK2))
        lx += 22 + len(lab) * 6.6 + 18
    # grid + axis
    top, bot = 140, 570
    for t in range(-100, 701, 100):
        o.append(f'<line x1="{x(t):.1f}" y1="{top}" x2="{x(t):.1f}" y2="{bot}" stroke="{RULE}" stroke-width="1"/>')
        o.append(text(x(t), bot + 22, f"{t}", 13, MUTED, "middle"))
    o.append(text(X1, bot + 44, "ms after restore", 13, MUTED, "end"))
    o.append(f'<line x1="{x(0):.1f}" y1="{top}" x2="{x(0):.1f}" y2="{bot}" stroke="{INK}" stroke-width="1.5"/>')
    o.append(text(x(0) + 6, top + 12, "t = 0: restored", 13, INK, "start", "bold"))
    o.append(f'<line x1="{x(PEER_EST):.1f}" y1="{top + 20}" x2="{x(PEER_EST):.1f}" y2="{bot}" stroke="{C_WAIT}" '
             f'stroke-width="1.5" stroke-dasharray="5 4"/>')
    o.append(text(x(PEER_EST) + 6, top + 32, f"BF3 signal lockable ≈ {PEER_EST:.0f} ms (inferred)", 13, C_WAIT, "start", "bold"))

    def bar(y, segs):
        h = 34
        for i, (a, b, fill) in enumerate(segs):
            xa, xb = x(max(a, T0)) + (1 if i else 0), x(min(b, T1)) - (1 if i < len(segs) - 1 else 0)
            o.append(f'<rect x="{xa:.1f}" y="{y}" width="{max(1.5, xb - xa):.1f}" height="{h}" fill="{fill}"/>')
        return y + h

    def callout(t, y_bar, y_lab, lines, anchor="start", color=INK):
        o.append(f'<line x1="{x(t):.1f}" y1="{y_lab + 4}" x2="{x(t):.1f}" y2="{y_bar}" stroke="{color}" stroke-width="1.2"/>')
        o.append(f'<circle cx="{x(t):.1f}" cy="{y_bar}" r="3.5" fill="{color}"/>')
        dx = 6 if anchor == "start" else -6
        for k, ln in enumerate(lines):
            o.append(text(x(t) + dx, y_lab - 4 - 17 * (len(lines) - 1 - k), ln, 13.5,
                          color if k == 0 else INK2, anchor, "bold" if k == 0 else "normal"))

    # Row 1: default NIC
    y1 = 280
    o.append(text(30, y1 + 15, "Default NIC (V0)", 16, INK, weight="bold"))
    o.append(text(30, y1 + 34, "stock OpenNIC behavior", 13, INK2))
    wd = v0["cmac"][-1]
    bar(y1, [(T0, v0["lost"], C_UP), (v0["lost"], 0, "url(#hatch)"), (0, PEER_EST, C_WAIT),
             (PEER_EST, wd, C_STUCK), (wd, v0["up"], C_RELOCK), (v0["up"], v0["host"], C_HOST),
             (v0["host"], T1, C_UP)])
    o.append(text((x(PEER_EST) + x(wd)) / 2, y1 + 22, "BF3 is back, but the receiver never locks", 14, "#ffffff", "middle", "bold"))
    callout(v0["lost"], y1, y1 - 56, ["RX lost", f"{v0['lost'] - (-v0['dark']):.1f} ms after cut"])
    callout(wd, y1, y1 - 56, [f"CMAC watchdog resets RX at {wd:.1f}",
                              f"{wd - v0['lost']:.1f} ms after loss · link up {v0['up']:.1f}"], "end", C_STUCK)
    o.append(text(x(wd) - 10, y1 + 22, f"link up at {v0['up']:.0f} ms", 15, "#ffffff", "end", "bold"))

    # Row 2: V-all (MODE 0x4B: TX hold + LPM equalizer + 10 ms fast watchdog)
    y2 = 480
    o.append(text(30, y2 + 15, "Our NIC (V-all)", 16, INK, weight="bold"))
    o.append(text(30, y2 + 34, "TX hold + LPM equalizer", 13, INK2))
    o.append(text(30, y2 + 51, "+ RX reset every 10 ms", 13, INK2))
    bar(y2, [(T0, v2["lost"], C_UP), (v2["lost"], 0, "url(#hatch)"), (0, v2["lock"], C_WAIT),
             (v2["lock"], v2["up"], C_RELOCK), (v2["up"], v2["host"], C_HOST), (v2["host"], T1, C_UP)])
    for t in v2["own"]:
        if t < v2["up"]:
            o.append(f'<line x1="{x(t):.1f}" y1="{y2 + 34}" x2="{x(t):.1f}" y2="{y2 + 44}" stroke="{INK}" stroke-width="1.5"/>')
    n_res = sum(1 for t in v2["own"] if t < v2["up"])
    hs = -v2["dark"]
    o.append(f'<rect x="{x(hs):.1f}" y="{y2 - 12}" width="{x(v2["hold_end"]) - x(hs):.1f}" height="5" rx="1" fill="{INK}"/>')
    o.append(text(x(4), y2 - 18, "TX held until link up", 13, INK2))
    o.append(text(x(4), y2 + 62, f"▲ {n_res} RX resets by the link monitor, one every 10 ms until lock", 13, INK2))
    callout(v2["lock"], y2 - 12, y2 - 86, [f"FEC lock {v2['lock']:.1f}, link up {v2['up']:.1f}",
                                      f"{v2['up'] - PEER_EST:.1f} ms after the BF3 is back"], "start", INK)
    callout(v2["frame"], y2, y2 - 24, [f"BF3's first frame {v2['frame']:.1f}",
                                       f"host first packet {v2['host']:.1f}"], "start", INK)
    o.append(text(x(v2["host"]) + 8, y2 + 22, f"link up at {v2['up']:.0f} ms", 15, INK, "start", "bold"))

    o.append(text(30, H - 22, f"Runs: {v0['file']} and {v2['file']} (closest to each group's median link-up time, 20 cuts each). "
                  "v2 bitstream, link 0. BF3 signal time inferred from the variants that lock immediately.", 12, MUTED))
    o.append("</svg>")
    return "\n".join(o), v0, v2


# ---------------------------------------------------------------- shared box helpers
def box(x, y, w, h, title, lines=(), fill="#ffffff", stroke=INK2, tsize=15, lsize=12.5, rx=8, dash=None, tcolor=INK):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    s = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"{d}/>',
         text(x + 12, y + 22, title, tsize, tcolor, weight="bold")]
    for i, ln in enumerate(lines):
        s.append(text(x + 12, y + 22 + 19 + i * 17, ln, lsize, INK2))
    return "\n".join(s)


def arrow(x1, y1, x2, y2, color=INK2, both=False, width=2, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    ms = ' marker-start="url(#ah)"' if both else ""
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{width}"{d} '
            f'marker-end="url(#ah)"{ms}/>')


DEFS = ('<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{INK2}"/></marker></defs>')


# ---------------------------------------------------------------- testbed
def testbed():
    W, H = 1400, 760
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="{FONT}">', DEFS,
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
         text(30, 44, "Testbed: AMD Alveo U250 (OpenNIC) ↔ NVIDIA BlueField-3 over 100G", 24, weight="bold"),
         text(30, 72, "Two servers in a Proxmox cluster; each NIC is passed through to its own VM. "
              "The FPGA cuts the link itself, so every event is timed on one clock.", 15, INK2)]
    # server nga3 (FPGA side)
    o.append(box(30, 110, 500, 520, "Server nga3", fill="#f7f7f5", stroke=MUTED))
    o.append(box(55, 150, 450, 150, "VM max-fpga1 (Ubuntu)", [
        "onic driver: two 100G netdevs, 10.99.0.3 / 10.99.1.3",
        "lm.py: sets MODE, triggers timed cuts, drains event log",
        "udp_blast.py: FPGA→BF3 stream, 2 kpps, sequence-numbered",
        "host rx_packets polling: first packet after restore",
        "health checks between variants (RX rate + ping)"]))
    o.append(box(55, 400, 450, 205, "AMD Alveo U250", [
        "OpenNIC shell (QDMA + CMAC UltraScale+ 100G)",
        "RS-FEC on; no auto-negotiation or link training",
        "+ link monitor (our RTL, 322 MHz, 3.1 ns timestamps):",
        "   cuts TX, logs 24 link-state signals, recovery knobs",
        "Two QSFP28 ports"], fill="#eef4fc", stroke=C_WAIT))
    o.append(arrow(280, 302, 280, 397, both=True))
    o.append(text(292, 355, "PCIe Gen3 x16 (passthrough)", 13, INK2))
    # server nga4 (BF3 side)
    o.append(box(870, 110, 500, 520, "Server nga4", fill="#f7f7f5", stroke=MUTED))
    o.append(box(895, 150, 450, 150, "VM max-dev-4 (Ubuntu)", [
        "mlx5_core: two 100G ports, 10.99.0.4 / 10.99.1.4",
        "udp_blast.py: BF3→FPGA stream, 100 kpps",
        "seq_rx.py: receives the FPGA→BF3 stream,",
        "   reports gaps and lost sequence numbers",
        "static neighbor entries both ways"]))
    o.append(box(895, 400, 450, 205, "NVIDIA BlueField-3", [
        "Commodity NIC, stock firmware",
        "Auto-negotiation on, FEC auto (RS-FEC active)",
        "Recovers with its normal link-up sequence",
        "Two QSFP ports"], fill="#fdf1ea", stroke=C_STUCK))
    o.append(arrow(1120, 302, 1120, 397, both=True))
    o.append(text(1132, 355, "PCIe (passthrough)", 13, INK2))
    # cables
    for i, (y, lab, col) in enumerate(((470, "Link 0 (all experiments)", INK), (545, "Link 1 (spare)", MUTED))):
        o.append(f'<line x1="505" y1="{y}" x2="895" y2="{y}" stroke="{col}" stroke-width="{4 if i == 0 else 2.5}"/>')
        o.append(f'<rect x="497" y="{y - 9}" width="12" height="18" rx="2" fill="{col}"/><rect x="891" y="{y - 9}" width="12" height="18" rx="2" fill="{col}"/>')
        o.append(text(700, y - 12, lab, 13, col, "middle", "bold" if i == 0 else "normal"))
    o.append(text(700, 585, "2 m passive copper DAC (100GBASE-CR4)", 13, INK2, "middle"))
    o.append(text(700, 603, "no optics: the cut is the FPGA's GT TX inhibit", 12.5, MUTED, "middle"))
    # traffic arrows
    o.append(text(700, 190, "Test traffic", 13.5, INK, "middle", "bold"))
    o.append(arrow(880, 230, 520, 230, C_WAIT))
    o.append(text(700, 222, "BF3 → FPGA: 100 kpps UDP", 13, INK2, "middle"))
    o.append(text(700, 250, "probes when the link is usable", 12, MUTED, "middle"))
    o.append(arrow(520, 290, 880, 290, C_STUCK))
    o.append(text(700, 282, "FPGA → BF3: 2 kpps, numbered", 13, INK2, "middle"))
    o.append(text(700, 310, "measures packet loss", 12, MUTED, "middle"))
    # build/program path
    o.append(box(30, 660, 270, 76, "Build host max-dev-5", ["Vivado 2022.1, bitstream builds"], stroke=MUTED, tsize=13.5, lsize=12))
    o.append(box(320, 660, 210, 76, "JTAG hw_server", ["programs the U250 (no flash)"], stroke=MUTED, tsize=13.5, lsize=12))
    o.append(arrow(300, 698, 318, 698))
    o.append(f'<path d="M425,660 V608" fill="none" stroke="{INK2}" stroke-width="2" stroke-dasharray="5 4" marker-end="url(#ah)"/>')
    o.append(text(1370, 735, "Experiments are driven over SSH (exp_run.sh); 20 cuts per setting.", 12.5, MUTED, "end"))
    o.append("</svg>")
    return "\n".join(o)


# ---------------------------------------------------------------- architecture
def architecture():
    W, H = 1400, 860
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="{FONT}">', DEFS,
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
         text(30, 44, "FPGA NIC architecture: OpenNIC shell with an in-line link monitor", 24, weight="bold"),
         text(30, 72, "Every stage of link recovery is our own logic, so each can be timestamped and changed. "
              "Blue: added by us. Gray: stock OpenNIC.", 15, INK2)]
    # host
    o.append(box(30, 100, 1340, 70, "Host (VM max-fpga1)", ["onic driver (netdevs, QDMA queues)   ·   lm.py (AXI-Lite registers via PCIe BAR2)"], fill="#f7f7f5", stroke=MUTED))
    o.append(arrow(330, 172, 330, 222, both=True))
    o.append(text(342, 202, "PCIe Gen3 x16", 13, INK2))
    # FPGA outline
    o.append(f'<rect x="30" y="225" width="1340" height="470" rx="10" fill="none" stroke="{MUTED}" stroke-width="1.5" stroke-dasharray="6 5"/>')
    o.append(text(46, 250, "Alveo U250 (OpenNIC shell, one of two identical ports shown)", 14, MUTED, weight="bold"))
    gray, blue = "#f4f4f1", "#eef4fc"
    y = 280
    o.append(box(55, y, 210, 110, "QDMA", ["PCIe DMA, H2C / C2H", "250 MHz"], fill=gray, stroke=MUTED))
    o.append(box(300, y, 210, 110, "250 MHz user box", ["(pass-through)"], fill=gray, stroke=MUTED))
    o.append(box(545, y, 210, 110, "Packet adapter", ["250 ↔ 322 MHz", "buffering"], fill=gray, stroke=MUTED))
    o.append(box(790, y, 170, 110, "TX gate", ["holds TX between", "packets (tx_hold)"], fill=blue, stroke=C_WAIT))
    o.append(box(995, y, 200, 110, "CMAC 100G", ["MAC + PCS + RS-FEC", "no AN/LT, 322 MHz"], fill=gray, stroke=MUTED))
    o.append(box(1230, y, 120, 110, "GTY ×4", ["25.78 Gb/s", "per lane"], fill=gray, stroke=MUTED))
    for a, b in ((265, 300), (510, 545), (755, 790), (960, 995), (1195, 1230)):
        o.append(arrow(a + 2, y + 45, b - 2, y + 45, both=True))
    o.append(arrow(1335, y + 112, 1335, 712))
    o.append(text(1325, 708, "QSFP28 → DAC → BF3", 13, INK2, "end"))
    # link monitor
    ly = 460
    o.append(box(300, ly, 895, 165, "Link monitor (new RTL, cmac_clk 322 MHz)", [], fill=blue, stroke=C_WAIT, tsize=16))
    col1 = ["Observe: 24-bit event vector",
            "  PCS block lock, lane sync, RS-FEC AM lock,",
            "  lane alignment, rx_aligned / rx_status,",
            "  local / remote faults, GT reset done,",
            "  first RX and TX frame, our own control actions"]
    col2 = ["Record: 48-bit timestamp (3.1 ns) on every change",
            "  into a 4096-entry FIFO, drained by the host",
            "Cut: GT TX inhibit for an exact number of cycles",
            "Control (MODE register, one bitstream):",
            "  TX hold · CDR hold · LPM equalizer · RX reset · watchdog"]
    for i, ln in enumerate(col1):
        o.append(text(316, ly + 52 + i * 19, ln, 13, INK if i == 0 else INK2, weight="bold" if i == 0 else "normal"))
    for i, ln in enumerate(col2):
        o.append(text(760, ly + 52 + i * 19, ln, 13, INK if i in (0, 2, 3) else INK2, weight="bold" if i in (0, 2, 3) else "normal"))
    # taps and controls
    o.append(arrow(1095, y + 112, 1095, ly - 2, C_WAIT))
    o.append(text(1103, ly - 30, "status taps", 12.5, C_WAIT))
    o.append(arrow(1255, ly + 40, 1255, y + 114, C_WAIT))
    o.append(f'<line x1="1197" y1="{ly + 40}" x2="1255" y2="{ly + 40}" stroke="{C_WAIT}" stroke-width="2"/>')
    o.append(text(1203, ly + 62, "TX inhibit,", 12, C_WAIT))
    o.append(text(1203, ly + 78, "CDR hold, LPM,", 12, C_WAIT))
    o.append(text(1203, ly + 94, "RX reset", 12, C_WAIT))
    o.append(arrow(875, ly - 2, 875, y + 114, C_WAIT))
    o.append(text(883, ly - 30, "tx_hold", 12.5, C_WAIT))
    o.append(f'<path d="M300,{ly + 120} H42 V172" fill="none" stroke="{C_WAIT}" stroke-width="2" stroke-dasharray="5 4" marker-end="url(#ah)"/>')
    o.append(text(60, ly + 90, "AXI-Lite registers", 12.5, C_WAIT))
    o.append(text(60, ly + 107, "(host BAR2 + 0xA000)", 12.5, C_WAIT))
    # MODE table
    ty = 725
    o.append(text(30, ty, "Recovery variants (MODE bits) tested on the same bitstream", 15, INK, weight="bold"))
    rows = [("V0", "0x00", "Stock behavior: wait for the CMAC to relock on its own"),
            ("V1", "0x03", "Hold TX during the cut and until the link is back (no loss)"),
            ("V2a", "0x10", "Reset the RX datapath when the cut ends"),
            ("V2b", "0x40", "Fast watchdog: reset RX every 10 ms while down (CMAC's own: ~750 ms)"),
            ("V3a", "0x08", "LPM equalizer instead of DFE (adapts faster)"),
            ("V3b", "0x20", "Hold the CDR until lock or 300 ms"),
            ("V-all", "0x4B", "V1 + V2b + V3a")]
    for i, (v, m, d) in enumerate(rows):
        cx = 30 + (i // 4) * 690
        cy = ty + 26 + (i % 4) * 26
        o.append(text(cx, cy, v, 13.5, INK, weight="bold"))
        o.append(text(cx + 60, cy, m, 13.5, MUTED, style='font-family="Menlo, monospace"'))
        o.append(text(cx + 120, cy, d, 13.5, INK2))
    o.append("</svg>")
    return "\n".join(o)


def save_timeline_data(runs):
    """Copy the exact inputs of timeline_100ms into figures/data/timeline_100ms/."""
    d = os.path.join(OUT, "data", "timeline_100ms")
    os.makedirs(d, exist_ok=True)
    for row, t in runs:
        src = os.path.join(TB, t["file"])
        variant, run = t["file"].split("/")[-2], os.path.basename(t["file"])[:-5]
        base = f"{row}_{variant}_{run}"
        j = json.load(open(src))
        shutil.copyfile(src, os.path.join(d, base + ".json"))  # byte-identical copy
        # matching summary line (host and FPGA->BF3 stream results)
        rep, dark = int(run.split("_r")[1]), int(run.split("_")[0][1:])
        for line in open(os.path.join(os.path.dirname(src), "results.jsonl")):
            r = json.loads(line)
            if r["rep"] == rep and round(r["dark_ms"]) == dark:
                open(os.path.join(d, base + "_summary.json"), "w").write(json.dumps(r, indent=1) + "\n")
        # human-readable decode of the event trace
        evs = j["events"]
        t_end = None; t_start = None
        for ts, b in evs:
            if t_start is None and b >> EV["cut_active"] & 1:
                t_start = ts
            elif t_start is not None and t_end is None and not b >> EV["cut_active"] & 1:
                t_end = ts
        with open(os.path.join(d, base + "_events.csv"), "w") as f:
            f.write("ms_after_restore,timestamp_cycles,vector_hex,changed\n")
            prev = None
            for ts, b in evs:
                ch = " ".join(("+" if b >> i & 1 else "-") + EV_NAMES[i] for i in range(24)
                              if prev is None or (b ^ prev) >> i & 1)
                f.write(f"{(ts - t_end) * 1e3 / TS_HZ:.6f},{ts},0x{b:06x},{ch}\n")
                prev = b
    bd = json.load(open(os.path.join(TB, "results", "breakdown.json")))
    json.dump({"peer_est_ms": bd["peer_est_ms"],
               "definition": "median first RS-FEC AM lock (fec_am_lock_any, ms after restore) over all "
                             "V2b and V3a runs (results/exp2/V2b, V3a; 120 cuts), from scripts/breakdown.py",
               "used_as": "dashed 'BF3 signal lockable' line; end of the blue stage in the default-NIC row"},
              open(os.path.join(d, "peer_estimate.json"), "w"), indent=1)


def main():
    os.makedirs(OUT, exist_ok=True)
    svg, v0, v2 = timeline()
    save_timeline_data((("row1", v0), ("row2", v2)))
    open(os.path.join(OUT, "timeline_100ms.svg"), "w").write(svg)
    open(os.path.join(OUT, "testbed.svg"), "w").write(testbed())
    open(os.path.join(OUT, "architecture.svg"), "w").write(architecture())
    for k, v in (("V0", v0), ("V2b", v2)):
        print(k, {a: (round(b, 2) if isinstance(b, float) else b) for a, b in v.items() if a != "own"}, "own resets", len(v["own"]))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
