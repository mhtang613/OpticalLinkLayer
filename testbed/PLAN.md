# Plan: profiling and speeding up link recovery on the FPGA NIC

Written 2026-12-03. Machine and access details are in `SETUP.md` (kept out of git).

## Context

The proposal (`Michigan_ReconfigurationAwareLink.pdf`) splits end-host link recovery
after an optical circuit change into three areas:

| Area | In scope? |
|---|---|
| Transceiver (pluggable optics) | **Not yet; now needed.** We have no optical modules. Q3 (see "Research questions") needs them: AN/LT findings on copper don't carry over to fibre |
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

### v3: auto-negotiation and link training on the FPGA NIC (pending license)

**Status:** plan updated 2026-12-09. Blocked on the full `cmac_an_lt` license (asked
ajamian on 2026-12-04; follow up). The build server has it only as Design_Linking:
designs synthesize and implement, but no bitstream is written.

**Why this matters now (findings of 12-08, LOG `12-08-26_rec3-all-counters` and
`12-08-26_rec4-rec5-forced-100g`).** Against our FPGA, which never negotiates:

| BF3 setting | BF3 sends valid 100G again | First data through | What the BF3 does |
|---|---|---|---|
| AN on (default) | 143 ms | 147–189 ms | tries Clause 73 AN, hears nothing for ~100 ms, then *parallel detect*: link up with **no link training** |
| AN off, forced 100G | 28.5 ms | 72 ms | no AN attempt; link up as soon as its lanes lock |

- The remaining 0–42 ms from link up to first data is inside the DPU (eswitch/Arm),
  in both modes.
- Link training never ran in any of our runs: the BF3 TX stays at default settings (SLTP
  presets invalid). The link is still error-free: 0 corrected FEC codewords on both sides.

The proposal's Figure 1(a) shows ~1.45 s for ConnectX-7, BF3 and Thor2 against an
electrical switch. **ConnectX-7 with AN off still took 1.50 s.** So the time depends on
the partner's behaviour, not only on the NIC's own setting.

Our FPGA, as built, is a partner that never answers AN. That puts the BF3 on a short
path a real NIC or switch would never trigger.

**Hypotheses v3 tests:**
- *H1.* The ~1 s appears only when the partner answers AN: AN completes, then Clause 92
  link training runs, under its 500 ms deadlines (the "2 × 500 ms" in Figure 1).
- *H2.* Forcing one end is not enough when the other end still negotiates. This would
  explain the ConnectX-7 AN-off result.
- *H3.* On a short DAC at 25G/lane, link training buys no signal quality over defaults.
  Measured as FEC corrected codewords and BER.

**Goal.** Make the FPGA a partner that can behave like a commodity NIC (AN + LT on,
real IEEE timers) or like today (forced), switchable at run time. Then time every
bring-up phase on the FPGA at 3.1 ns resolution, from the partner's side, which two
BF3s can never show us.

**Run matrix** (each cell: 20 cuts of 1000 ms, same cut and traffic as experiment 2,
BF3 recorder with PDDR0/1/2 fast):

| # | FPGA | BF3 | Stands for | Expected |
|---|---|---|---|---|
| M1 | forced (today) | AN on | NIC vs a partner that never negotiates | 143 ms (rec4, measured) |
| M2 | forced | forced | both ends pre-agreed: the crude fast path | 28.5 ms (rec5, measured) |
| M3 | AN + LT on | AN on | commodity NIC ↔ NIC/switch, Figure 1(a) | ~1 s if H1 |
| M4 | AN on, LT off | AN on | splits AN from LT | between M1 and M3 |
| M5 | AN + LT on | forced | Figure 1(a) "ConnectX-7, autoneg off" | ~1.5 s if H2 |
| M6 | forced, TX settings cached from an M3 training | forced | proposal idea (b): agree once, reuse on every planned cut | ≈ M2, with M3's signal quality |

M1 and M2 rerun on the v3 bitstream as baselines (same hardware build for every cell).

**Measured in every run:**
- link_monitor stages, plus the new AN/LT events;
- BF3 PDDR0/1/2 changes and the PDDR8 firmware timers;
- TX settings on both sides: BF3 SLTP, and the FPGA LT coefficients;
- FEC corrected/uncorrected codewords on both sides after recovery;
- first packet each way.

**Changes for the v3 build:**

| Area | Change |
|---|---|
| CMAC IP | `CONFIG.INCLUDE_AUTO_NEG_LT_LOGIC {1}` on port 0 (port 1 only if timing allows); keep RS-FEC and the GT control ports |
| CMAC configuration | AN/LT control registers (AXI-Lite; today they read `0xffffffff` because the logic is absent): advertise 100GBASE-CR4 + RS-FEC, AN and LT on/off at run time |
| link_monitor | Event vector 24 → 32 bits. New events: AN start, link partner pages received, AN complete, parallel-detection fault, LT signal detect, LT frame lock, LT training, LT training done/fail. Exact `stat_an_*` / `stat_lt_*` names to be taken from the generated IP |
| TX settings | Read the coefficients LT settled on; in forced mode, optionally drive the GT TX pre/post-cursor and swing ports with them (M6) |
| Tools | `lm.py` stage list and MODE bits; `fpga_rec.sh` sets the AN/LT mode per run; `merge_rec.py` prints the new events |

**This week, before the license (no cable change, no bitstream needed):**
1. Follow up the license request. Check whether AMD has an evaluation license for the
   CMAC AN/LT logic; one that writes time-limited bitstreams is enough for experiments.
2. Generate the CMAC IP with AN/LT under Design_Linking and run synthesis and
   implementation. This checks timing (v1 met it by 1 ps), and gives the exact status
   ports and register map for the link_monitor and tool changes.
3. Read PG203's AN/LT chapter: parallel detection support, timers, how to read the LT
   result, and whether LT can be skipped while AN stays on (needed for M4).
4. Write the RTL and testbench changes on a new branch; build as soon as the license arrives.
5. Restore the BF3 to its original speed list (`ext_eth_proto_admin` 0x3ff2) with `mstreg`.

**Next week (cable change): BF3 port 0 ↔ BF3 port 1 loop.** This is the commodity
reference with no FPGA: AN on both, forced both, and one of each. Cut by taking one port
down for 1 s. Timing comes from both ports' PDDR8 firmware timers and polled pages.
This gives H1/H2 a second, independent check and tells whether the FPGA in M3/M5
behaves like a real NIC.

**Later: optics.** Fibre links have no Clause 73 AN or LT; the speed follows from the
module type. So v3 explains the copper result of Figure 1(a), not the optical
3–6 s of Figure 1(b). That needs 100G optical modules and fibre (e.g. 100G-SR4) on
both FPGA ↔ BF3 and BF3 ↔ BF3.

**Risks:**
- Timing: v1 met timing by only 1 ps, and AN/LT adds logic. Port 0 only if needed.
- Interoperability: the BF3 and the Xilinx AN/LT logic may need debugging to agree
  (RS-FEC bits, LT presets).
- An evaluation license makes bitstreams that stop after a few hours on the card. Each
  session of the matrix must fit inside that window (reload as needed over JTAG only).
- If the BF3 against the FPGA in M3 does not take ~1 s, the switch in Figure 1 may be
  the slow side. The BF3 loop test then decides.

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
| 7 | v3: AN/LT on the FPGA, run matrix M1–M6 (see the v3 plan) | max-dev-5, max-fpga1, max-dev-4 | Blocked on the `cmac_an_lt` license; synthesis and RTL can start now |
| 8 | BF3 port-to-port loop (commodity reference) | max-dev-4 | Needs a cable change |
| 9 | Optics: 100G optical modules + fibre on FPGA ↔ BF3 and BF3 ↔ BF3; module flags timed during cuts (Q3) | max-fpga1, max-dev-4 | Needs modules and fibre; then a peer-changing cut (fibre switch or OCS) |

**Loading a new bitstream** (from `SETUP.md`): shut down max-fpga1 → program over JTAG through
max-hw-server1 → remove and rescan `b8:00.0`/`.1` on nga3 → start max-fpga1 → `insmod`.

## Research questions opened by the BF3 results (2026-12-09)

The 12-08 runs showed that the BF3's recovery time depends on what is at the other end
and on how both ends are set up. It ranges from 28.5 ms (both forced) to 143 ms (BF3
negotiates, partner never answers). The proposal's Figure 1 shows ~1.45 s (NIC against a
switch that negotiates). That raises three questions the plan must answer before we
claim anything about negotiation.

### Q1. Do AI clusters need auto-negotiation (AN) and link training (LT) at all?

What each one is for:
- **AN** agrees speed and FEC with a partner whose abilities are unknown.
- **LT** tunes each transmitter's equalization to the specific copper channel, by feedback
  from the receiver.

What we know:
- AI training and inference fabrics are uniform: one NIC model, one speed and FEC per
  tier, set by the operator. Under an OCS schedule the next peer is known in advance. So the
  *agreement* AN provides is already known (assumption; check against vendor deployment
  guides).
- On our link (25G NRZ per lane, short passive DAC FS QSFP-100G-PC015) LT is not needed. The BF3 never trained in any
  run (default TX settings, presets invalid) and the link had 0 corrected FEC codewords
  in every run.

What we don't know:
- Whether LT is needed at the lane rates AI clusters use: 50G and 100G PAM4 per lane, for
  400G/800G ports. Margins there are much smaller, and copper links at those rates are
  normally trained. If training is needed, the answer is "train once per peer, then reuse
  the result" (proposal idea (b)), not "skip it".
- Why ConnectX-7 with AN off still took 1.50 s against a switch (Figure 1). Either the
  switch side still negotiated (H2), or something other than AN/LT dominates there.

How we answer it:
- v3 run matrix: M3 vs M6 measures the time LT costs, and the signal quality it buys over
  defaults and over cached settings (FEC corrected codewords, BER, both sides).
- BF3 port-to-port loop: AN on, AN off, one of each.
- Limitation: our hardware is 100G with 25G lanes. We can't measure PAM4 lanes; for those
  we can only cite vendor documentation and the standard.

### Q2. Which of our experiments need AN/LT, and which mode is the fair baseline?

So far the FPGA never negotiates, so every BF3 number we have is "a BF3 against a forced
partner". That is neither the commodity default (both ends negotiate, as shipped) nor
a planned fast path. Rules from now on:
- **Every result states both ends' modes** (FPGA: forced / AN / AN+LT; BF3: AN on / forced).
- **"Commodity baseline" claims use both ends negotiating** (v3 M3), or the BF3 loop with AN
  on. Experiments 1 and 2 are relabelled "BF3 vs a forced partner" in their summaries.
- **"Fast path" claims use both ends pre-agreed** (M2, M6), so the saving is measured
  against M3 on the same bitstream.
- **Not affected by the mode:**
  - the FPGA-side stages (PCS/FEC lock, resets, watchdog: experiments 1 and 2);
  - the DPU data gate (0–42 ms in both BF3 modes).
  These stand as measured.

Open:
- Is the DPU gate the same with a negotiating partner?
- Does the BF3's 143 ms parallel-detect path occur in practice at all? It does whenever one
  side is forced and the other is not: a half-configured fabric.

### Q3. What does an optical fabric change?

**Bring-up on fibre is different.**
- Optical Ethernet links have no AN or LT on the fibre. The speed follows from the
  module type.
- The NIC talks to the module over a short electrical link with preset settings, chosen
  through the module's management interface (CMIS).
- So the ~100 ms AN wait we measured is a copper effect and likely absent with optics.

**New stages appear in the module.** The module must:
- detect the loss of light (and usually squelch its outputs);
- re-acquire the new signal: clock recovery, and in DSP modules equalization;
- clear its loss-of-signal and loss-of-lock flags.

The NIC firmware then has to notice those flags, possibly by slow polling over the
module's management bus (hypothesis). Figure 1(b) reports 3–6 s for optical links even
with AN off, so the time there is spent in these stages, firmware, or RDMA, not in AN.

**An OCS adds what our DAC tests never had:**
- both ends go dark at the same moment;
- after every reconfiguration the receiver locks to a *different* transmitter, with
  different power, frequency offset and channel. All our cuts reconnect the same peer.

That is where per-peer state caching (proposal idea (c), equalizer and clock state)
matters, and where the 750 ms CMAC watchdog and our fast-watchdog variant may behave
differently.

**What carries over from the DAC tests:**
- the method: FPGA cut and ns timestamps, plus BF3 firmware registers read during the cut;
- the FPGA-side stage measurements;
- the DPU gate.

**What doesn't:** the AN wait and anything about LT.

How we answer it:
- 100G optical modules (e.g. 100G-SR4 pair and an MPO fibre) on FPGA ↔ BF3, then BF3 ↔ BF3.
- Cut by FPGA TX inhibit; the far module should squelch, to be checked.
- Read the module's status pages during the cut (PDDR page 3, `mlxlink -m`) to time its
  loss-of-signal and lock flags.
- Later: a cut that changes the peer (a fibre switch or the MEMS OCS testbed), to test
  relock to a new transmitter.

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
  *Answered 12-08:* ~100 ms of failed AN, then parallel detect with no link training; 143 ms in all
  (see 2026-12-08 findings).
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

### 2026-12-08: BF3 side, two-sided recordings (LOG 12-07-26_bf3-pddr-two-sided to 12-08-26_rec4-rec5-forced-100g)

- With AN on, the BF3 is ready to send valid 100G again **143 ms** after our signal returns
  (4 runs, 143.1–143.8). About 100 ms of that is a failed AN attempt (the firmware status
  reads "Negotiation failure"), then parallel detect. Link training never runs.
- **Variant 2b done (rec5): BF3 AN off, forced 100G → 28.5 ms.** The firmware's own timer
  "signal detect → PHY up" went from 132 to 27 ms. The link stayed error-free.
- **Data gate in the DPU:** link up → first data takes 0–42 ms (5 runs), in both
  modes. The BF3 port counts received frames before its host sees any, and it sends
  nothing until the gate opens. First packet: 147–189 ms (AN on), 72 ms (forced).
- These short times hold because our FPGA never negotiates (see v3). The proposal's
  ~1.45 s was BF3/ConnectX-7 against an electrical switch.

