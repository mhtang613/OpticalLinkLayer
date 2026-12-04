# Plan: profiling and speeding up link recovery on the FPGA NIC

Written 2026-12-03. Machine and access details are in `SETUP.md` (kept out of git).

## Context

The proposal (`Michigan_ReconfigurationAwareLink.pdf`) splits end-host link recovery
after an optical circuit change into three areas:

| Area | In scope? |
|---|---|
| Transceiver (pluggable optics) | **No.** We don't have the hardware. |
| RDMA layer (suspend/resume) | **Optional.** Already tested in simulation; skip in hardware if it takes too long. |
| **NIC** | **Yes. This plan.** |

For the NIC we want to:

1. **Profile** how long link recovery takes on the FPGA NIC, broken down by stage.
2. **Speed up** recovery with schedule-aware changes to the NIC.

The FPGA NIC is an Alveo U250 running OpenNIC: AMD's 100G Ethernet MAC (CMAC) on the
FPGA's GTY transceivers. Unlike a commodity NIC, every recovery stage (SerDes, PCS,
RS-FEC, MAC, resets) is our own logic. Each stage can be timestamped and changed; there's
no opaque firmware.

## Testbed constraints

- **The only link is FPGA ↔ BF3.** There's no FPGA ↔ FPGA link. U250 port 0 connects to BF3 port 0,
  and port 1 to port 1. Experiments use link 0.
- **Cables:** 2 m passive copper DAC (FS QSFP-100G-PC015, 100GBASE-CR4). There's no laser, so
  QSFP TX-disable can't emulate a cut.
- **BF3 (peer):** auto-negotiation on, FEC auto, RS-FEC active.
- **OpenNIC CMAC (cmac_usplus v3.1):** no auto-negotiation or link training, RS-FEC enabled,
  register (AXI-Lite) interface enabled. In `src/cmac_subsystem/cmac_subsystem_cmac_wrapper.sv`
  the transceiver controls (TX inhibit, CDR hold, DRP, loopback, RX/TX datapath
  resets) are all tied to 0. **The stock design resets nothing on link loss**: it waits for
  the signal to relock.
- **Registers:** shell registers are on BAR2 of the first function (CMAC0 at `0x8000`,
  CMAC1 at `0xC000`). `STAT_RX_STATUS` (`+0x204`) reads `0x3` (status and aligned) when the link is up.

## Experiment 1: default recovery, timed stage by stage

**Cut.** The FPGA turns off its own transmitter (GTY TX inhibit) for a dark time *D*, then
turns it back on. Re-enabling it is **t₀**, "circuit restored".
- The BF3 sees loss of signal and runs its normal recovery.
- The FPGA's receive side also goes down, because the BF3 sends auto-negotiation pages
  instead of data after it loses the link.

So both directions go dark, with the timing set by the FPGA.

**Link monitor (new RTL, CMAC clock domain, 322 MHz ≈ 3.1 ns resolution).** It timestamps
every transition after t₀:
- per-lane PCS block lock, then lane sync;
- RS-FEC alignment-marker lock and lane alignment;
- `stat_rx_aligned`, `stat_rx_status`;
- local fault, remote fault and received local fault;
- the first good frame received.

The host reads the event log over PCIe (AXI-Lite).

**Measuring the BF3 on the FPGA's clock.** No cross-host clock sync is needed:
- *BF3 link up:* the BF3 sends remote fault until its receiver is aligned, so the time
  `stat_rx_remote_fault` clears is when the BF3 has the link back.
- *Link usable:* the BF3 sends a continuous stream of small packets. The first one that
  arrives at the FPGA is the end-to-end "link usable" time, the same metric as Figure 1
  of the proposal.

**Runs:** 20 cuts per setting, dark times D = 10 ms, 100 ms, 1 s.

**Output:** per-stage time from t₀, per cut. The median and spread go into a breakdown in the
style of Figure 1.

## Experiment 2: the same cuts, with recovery speedups

Each speedup is switchable from a register, so one bitstream covers every variant.

| # | Speedup | Implementation | Expected effect |
|---|---|---|---|
| 1 | **Planned cut** | Registers "cut at T" / "restore". During the dark time, hold the TX queues (backpressure instead of dropping), suppress fault signalling, and resume at once on restore | No loss or retransmission around the cut |
| 2 | **Reset less** | OpenNIC adds no reset of its own, but the CMAC IP has a hidden 750 ms watchdog that resets the RX datapath while the link isn't aligned (see findings). Compare stock against an RX datapath reset at restore (MODE bit 4), and measure how often the watchdog fires | Decided by experiment 1 |
| 3 | **Equalizer and CDR hold** | *Revised:* the U250's CMAC exposes no per-lane GT DRP port, so equalizer coefficients can't be read or restored. Instead: hold the CDR during the dark time (MODE bit 2), and compare LPM against stock DFE equalization (MODE bit 3) | Faster FPGA relock, if any |
| 4 | **Usable at alignment** | Accept and send data as soon as `rx_aligned` rises, with no settling time | Small, but cheap |
| 2b | **BF3 matched config** (peer-side) | BF3 auto-negotiation off, forced 100G + RS-FEC, matching the FPGA | Removes the BF3's failed auto-negotiation attempt |

**Expectation.** The FPGA's own stages will likely finish in well under 1 ms, while the BF3
takes about 1.4 s (proposal, Figure 1). So FPGA-side speedups will barely move the total.
The main result is likely "a NIC without opaque firmware recovers in X µs; the rest is
the commodity peer". Variant 2b is the one with a chance of shrinking the total.

*Update after experiment 1:* the BF3-side wait is about 135–156 ms, not 1.4 s. FPGA
speedups can remove the 655 ms "stuck until watchdog" runs and the ~50 ms of lane
flapping, which would give about 145–150 ms at every dark time. Below that, only peer-side changes (2b) can help.

### Experiment 2 plan: variants and cut configuration (decided 2026-12-04)

**One build, everything on the new bitstream.** All RTL changes go into a single
new bitstream, and every variant is run on it, including a fresh baseline, so all
comparisons come from the same hardware build. One load round: shut down max-fpga1, JTAG,
nga3 rescan, start max-fpga1.

**What is possible** (from experiment 1 and the generated CMAC IP's port list):

| Idea | Status |
|---|---|
| 1. Planned cut | Possible; TX hold logic already exists (MODE bits 0, 1). Needs an FPGA→BF3 traffic stream to measure loss |
| 2. Reset less | Possible, but in reversed form: the IP's 750 ms watchdog *rescues* stuck runs and can't be disabled, so the test is "reset earlier" |
| 3. Equalizer and CDR hold | LPM/DFE select possible (MODE bit 3). CDR hold possible, but must be extended to last until the signal returns. **Equalizer freeze/restore is not possible**: the IP exposes no DRP and no adaptation-hold ports |
| 4. Usable at alignment | OpenNIC already adds no settling time. Becomes a per-run measurement (link-up to first frame on the FPGA), not a variant |

**RTL changes for the build** (`link_monitor.sv`, branch `link-monitor`):
1. **`rx_frame_seen` fix:** clear while `cut_active || !rx_status`, so the first frame after
   recovery is timed on the FPGA (idea 4). Done in source; testbench passes.
2. **Extended CDR hold:** a new MODE bit holds `gt_rxcdrhold` from RX link loss
   until the signal returns (first RS-FEC AM lock, or a timeout), instead of only
   during our cut.
3. **Fast watchdog:** a new MODE bit and a period register. While the RX link isn't
   aligned, pulse the RX datapath reset every N ms (default 10–20 ms) instead of
   waiting for the IP's 750 ms watchdog.
4. Testbench cases for each of the above, including frames in flight just after a cut starts.

**Variants.** Each one is a link_monitor MODE setting; switched in software, no reload.

| Variant | Idea | Recovery behavior |
|---|---|---|
| **V0 baseline** | none | Stock (MODE 0); repeats experiment 1 on the new bitstream |
| **V1 planned cut** | 1 | Hold FPGA TX at a frame boundary during the cut and until `rx_status` (MODE bits 0+1) |
| **V2a reset at restore** | 2 | One RX datapath reset when our TX comes back (MODE bit 4) |
| **V2b fast watchdog** | 2 | RX datapath reset every N ms while not aligned (new bit) |
| **V3a LPM** | 3 | LPM equalization instead of stock DFE (MODE bit 3, with an equalizer reset on change) |
| **V3b CDR hold** | 3 | CDR held from RX loss until the signal returns (new bit) |
| **V-all combined** | 1–3 | Best compatible combination, chosen after the single variants |
| *(optional) 2b* | peer | BF3 auto-negotiation off, forced 100G + RS-FEC; run last |

Resets (V2a, V2b) throw away the CDR state that V3b keeps, so V-all is picked from the single-variant
results (for example, V3b replacing V2b if it prevents stuck runs).

**Cut configuration** (same for every variant):

| Item | Value |
|---|---|
| Cut | FPGA-side `gt_txinhibit` on link 0 for the dark time, then restore |
| Dark times | 10, 100, 1000 ms |
| Repetitions | 20 per dark time (60 cuts, ~10 min per variant; ~1–1.5 h for all) |
| BF3→FPGA traffic | `udp_blast.py`, 64-byte UDP, **rate-limited** (well below the ~600 kpps where the onic RX path stalled in experiment 1) |
| FPGA→BF3 traffic | new: sequence-numbered UDP stream from max-fpga1; loss and gap counted on max-dev-4 (needed for V1, recorded in all variants) |
| Order | V0, V1, V2a, V2b, V3a, V3b, then V-all, then optional 2b |
| Safety | never `rmmod onic` while RX is stalled (it hung max-fpga1); check host RX before each variant |

**Measured in every run:**
- All link_monitor stages, in ms after restore.
- RX resets: the watchdog's and our own.
- Link-up to first frame on the FPGA (idea 4, from `rx_frame_seen`), plus the host-side first packet.
- FPGA→BF3 frames lost and the gap length.

### Draft: v3, auto-negotiation and link training on the FPGA NIC (pending license)

**Status:** draft, 2026-12-04. Blocked on the `cmac_an_lt` license (asked ajamian on
2026-12-04). Today the server has it only as Design_Linking, which synthesizes but won't
write a bitstream. Implement and run once the license arrives.

**Goal.** Make the FPGA NIC go through the same IEEE 802.3 bring-up as a commodity NIC
(Clause 73 auto-negotiation + Clause 92 link training, with their real timers) against
the BF3, which has auto-negotiation on. Every stage is then timed on the FPGA. Experiment 1
showed the FPGA without AN/LT recovers in a few ms once the BF3's signal returns. v3 adds
back the stages that make commodity NICs take ~1.45 s (proposal, Figure 1), so the
reconfiguration-aware fast path can be shown removing them on the same hardware.

**Changes for the v3 build:**

| Area | Change |
|---|---|
| CMAC IP | `CONFIG.INCLUDE_AUTO_NEG_LT_LOGIC {1}` on both ports (needs `cmac_an_lt`); keep RS-FEC and the GT control ports |
| CMAC configuration | Use the AN/LT control registers (AXI-Lite) to advertise 100GBASE-CR4 with RS-FEC, and turn AN and LT on or off at run time |
| link_monitor | Widen the event vector from 24 to 32 bits; add AN/LT status (AN complete, the parallel-detection/link-control state, LT signal detect, frame lock, training done) so each bring-up phase gets a timestamp |
| Recovery modes | New MODE bit: "AN/LT on" (commodity-like baseline) vs "forced, known peer" (skip AN/LT and reuse the agreed mode and TX equalizer settings: proposal idea (b), "caching link state") |
| Driver | onic reports link down/up to Linux (carrier), like a commodity driver; measure the host-side delay too |
| Tools | `lm.py` stage list extended with the AN/LT phases; `exp_run.sh` unchanged |

**Variants** (same cut configuration as experiment 2):

| Variant | Behavior |
|---|---|
| V3-AN | AN + LT on at both ends: full standard bring-up after every cut |
| V3-forced | AN/LT off on the FPGA (as today), with the BF3 AN on and then off |
| V3-cached | AN/LT on by default, but after a planned cut, skip straight to the cached mode and TX settings for the known peer |
| combined | V3-cached + the best experiment-2 PHY speedups |

**Risks:**
- Timing: v1 met timing by only 1 ps, and AN/LT adds logic on both ports.
- Interoperability: getting the BF3 and the FPGA through AN/LT together may take debugging.
- An evaluation license makes bitstreams that stop working after a few hours on the card, so experiments must fit inside that window (reload as needed).
- With an evaluation license, results are fine for research, but the bitstream can't be kept running.

## Steps

| # | Step | Where | Notes |
|---|---|---|---|
| 0 | Rough baseline with the current bitstream: flap BF3 port 0 (`ip link set down/up`) while polling CMAC0's status registers every few µs from the host | max-dev-4, max-fpga1 | No build. Shows whether the stock design recovers without a reset. Briefly takes down link 0 |
| 1 | Build stock OpenNIC (`940907f`, au250, 2 ports, 2 PFs), ~90 min | max-dev-5, tmux | Checks the toolchain and the CMAC license (`write_bitstream`) |
| 2 | RTL: link monitor, cut/restore control (GT TX inhibit), speedup switches; testbench for the monitor | max-dev-5, `~/projects/open-nic-shell` (branch) | Build, then load over JTAG (never flash) |
| 3 | Host tools: cut control and log readout (Python, BAR2), BF3 packet stream | `testbed/` in this repo | |
| 4 | Experiment 1 | | 20 cuts × 3 dark times |
| 5 | Experiment 2: one rebuild with all RTL changes, then V0–V3b, V-all, optional 2b (see the experiment 2 plan) | max-dev-5, max-fpga1, max-dev-4 | One variant at a time, then the best combination |
| 6 | Results and plots in `testbed/`; entries in the experiment log | | |

**Loading a new bitstream** (from `SETUP.md`): shut down max-fpga1 → program over JTAG through
max-hw-server1 → remove and rescan `b8:00.0`/`.1` on nga3 → start max-fpga1 → `insmod`.

## Open questions and risks

- **Does stock OpenNIC recover on its own after a cut?** With no reset logic, the RX side
  may stay misaligned. Step 0 answers this. If it doesn't recover, "default
  behavior" needs a defined reset policy before experiment 1.
- **Can the onic driver handle link loss?** It doesn't track link changes. Host-side
  behavior during a cut (queues, carrier) needs checking.
- **Item 3 (equalizer):** which GTY adaptation hold controls and DRP registers the CMAC IP can
  expose, possibly through its option to expose more GT control and status ports. This needs reading
  UG578 (GTY) and PG203 (CMAC).
- **The BF3's auto-negotiation fallback:** how the BF3 falls back from auto-negotiation to forced mode against a
  peer that doesn't negotiate, and how long that takes. Experiment 1 measures it.
- **Timing closure:** the monitor runs at 322 MHz next to the CMAC; keep it small and
  registered.

## Progress and findings

### 2026-12-04: step 0 (stock bitstream, host polling)

- **A host-side link down on the BF3 doesn't cut the link.** `ip link set down` on BF3
  port 0 left the FPGA's `rx_status` aligned throughout. The BF3 is presumably in DPU
  mode, where its Arm side owns the physical port. Cuts must come from the FPGA.
- **FPGA transceiver reset as a crude cut** (`GT_RESET`, 10 runs; `results/step0/`), in ms
  after the reset:

  | Stage | median | min | max |
  |---|---|---|---|
  | link lost at the FPGA | 1.05 | 1.04 | 1.08 |
  | first RS-FEC lane locks | 145.1 | 144.8 | 145.5 |
  | all FEC lanes + alignment, PCS block lock | 147.4 | 147.0 | 148.4 |
  | FPGA `rx_aligned` + `rx_status` | 149.1 | 148.6 | 150.1 |
  | first BF3 packet received | 175.9 | 149.3 | 189.7 |

  About 97% of the FPGA-side time comes before any lane locks; the link monitor is built
  to explain that period.

### 2026-12-04: steps 1–3

- **Stock OpenNIC build** started on max-dev-5 (`/shared/mhtang/build/opennic/build-stock.log`).
- **Link monitor RTL**: branch `link-monitor` in `~/projects/open-nic-shell-lm` on max-dev-5
  (commit 5b708c1); copies in `fpga/`. It is described in the header of
  `fpga/src/cmac_subsystem/link_monitor.sv`.
  - The U250 CMAC IPs are now generated with `ADD_GT_CNRL_STS_PORTS {1}`. Every unused GT
    input is tied to the stock IP's internal value (TX swing `20'hC6318`, `txpippmsel 4'hF`,
    DFE, the rest 0), checked against the generated RTL. With all MODE bits at 0 the design
    behaves like stock.
  - Self-checking xsim testbench (`fpga/sim/`): **passes**. It checks the exact cut length,
    the reset pulse, TX-hold release, timestamp ordering and stage timings.
- **The CMAC IP's hidden watchdog:** the generated IP wrapper resets the GT RX datapath
  every 750 ms while `stat_rx_aligned` is low. It's the FPGA counterpart of the commodity
  NICs' link-up timeouts. Expect it to fire during 1 s dark times; the monitor sees each
  firing as a `gt_rxresetdone` drop.
- **Host tools** (`scripts/`): `lm.py` (cut control, trace readout, per-stage analysis),
  `exp_run.sh` (repeated cuts with BF3 traffic), `summarize.py`.
