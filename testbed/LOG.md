# Testbed log

Append-only record of every implementation step and experiment on the
U250 (OpenNIC) ↔ BlueField-3 testbed: what was built or run, the results, and
how to reproduce them. The plan and a running summary are in `PLAN.md`;
machine details are in `SETUP.md` (not in git). Dates and times are UTC.
Newest entry last.

---

## 12-03-26_link-bringup

**Type:** implementation

**Date:** 2026-12-03

**Summary.** The BF3 and the U250 (running ajamian's prebuilt OpenNIC) talk over both
100G DAC links. Ping works both ways with 0% loss at ~0.3 ms RTT. An untuned
iperf3 TCP run from the BF3 to the U250 reaches 10.0 Gb/s with one stream and
11.1 Gb/s with eight, with many retransmits. The throughput is a baseline only.

**Goal.** Get a working data path from the BF3 NIC to the FPGA NIC (Max's goal 1)
before the link-recovery experiments in `PLAN.md`.

**Setup.**

| Item | Value |
|---|---|
| FPGA NIC | Alveo U250 in nga3, VM max-fpga1; prebuilt OpenNIC (2 CMAC ports, 2 PFs), loaded by ajamian over JTAG |
| Driver | open-nic-driver `3de2269`, kernel 5.15.0-204-generic |
| BF3 | Whole BlueField-3 (host `0000:16:00`, all functions) in VM max-dev-4 on nga4; inbox `mlx5_core` |
| Cables | 2 × 2 m passive copper DAC (FS QSFP-100G-PC015, 100GBASE-CR4) |
| Mapping | U250 port 0 ↔ BF3 port 0, U250 port 1 ↔ BF3 port 1 (found by capturing the BF3's MACs on each U250 port) |
| Addresses | link 0: 10.99.0.3 (U250) / 10.99.0.4 (BF3); link 1: 10.99.1.3 / 10.99.1.4; MTU 1500 |
| BF3 link settings | auto-negotiation on, FEC auto → RS-FEC active |

**What was done.** Built and loaded `onic.ko`, then brought up both U250 ports. Brought up
the BF3 ports and captured their IPv6 neighbour discovery on the U250 side to
map the cables. Assigned addresses, then ran ping and iperf3 (server on the U250).

**Results.**

| Test | Result |
|---|---|
| Ping, both links, both directions | 3/3, 0% loss, RTT ≈ 0.3 ms (first ping includes ARP) |
| iperf3 TCP, BF3 → U250, link 0, 10 s, 1 stream | 10.0 Gb/s, 51,764 retransmits |
| iperf3 TCP, BF3 → U250, link 0, 10 s, 8 streams | 11.1 Gb/s (receiver), 101,275 retransmits |

**Checks.** Carrier 1 at 100 Gb/s on all four ports. The OpenNIC sanity register
(BAR0 offset 0) read `0x1fd30001` before `insmod`.

**How to reproduce.**
```bash
# max-fpga1
sudo insmod ~/open-nic-driver/onic.ko
sudo ip link set enp1s0f0 up; sudo ip link set enp1s0f1 up
sudo ip addr add 10.99.0.3/24 dev enp1s0f0; sudo ip addr add 10.99.1.3/24 dev enp1s0f1
iperf3 -s -D -B 10.99.0.3
# max-dev-4
sudo ip link set enp1s0f0np0 up; sudo ip link set enp1s0f1np1 up
sudo ip addr add 10.99.0.4/24 dev enp1s0f0np0; sudo ip addr add 10.99.1.4/24 dev enp1s0f1np1
iperf3 -c 10.99.0.3 -t 10 [-P 8]
```

**Limitations.** Throughput is untuned (MTU 1500, default queues, inside VMs) and
is probably limited by the OpenNIC driver and host side. None of this survives a reboot.

---

## 12-04-26_step0-baseline

**Type:** experiment

**Date:** 2026-12-04 (runs at 02:38–02:47 UTC)

**Summary.** A rough link-recovery baseline with the stock (prebuilt) OpenNIC
bitstream, measured by polling CMAC registers from the host every ~4.5 µs.
Two findings:
- `ip link set down/up` on the BF3 host does **not** take the physical link
  down. The FPGA stayed aligned throughout.
- A FPGA transceiver reset (`GT_RESET`), used as a crude cut, recovers to
  FPGA `rx_status` up in **149.1 ms** (median of 10, range 148.6–150.1), and
  the first BF3 packet is received at **175.9 ms** (149.3–189.7).

About 145 ms passes before any FEC lane locks, and register polling can't say why.

**Goal.** PLAN.md step 0: check that the stock design recovers by itself, and
get first numbers before building the link monitor.

**Setup.**

| Item | Value |
|---|---|
| Bitstream | ajamian's prebuilt OpenNIC (stock CMAC, no link monitor) |
| Link | link 0 (U250 port 0 ↔ BF3 port 0), as in 12-03-26_link-bringup |
| Observation | `scripts/cmac_poll.py` on max-fpga1: polls CMAC0 `STAT_RX_STATUS` (0x8204), `STAT_RX_BLOCK_LOCK` (0x820C), `STAT_RX_LANE_SYNC` (0x8210), `STAT_RX_RSFEC_STATUS` (0x9004) on BAR2; mean period 4.5 µs; plus the netdev's `rx_packets` (gaps > 200 µs reported) |
| Traffic | `scripts/udp_blast.py` on max-dev-4: 64-byte UDP to 10.99.0.3:9, ~820 kpps, static ARP entry |
| Cut A | `scripts/bf3_flap.sh`: `ip link set enp1s0f0np0 down`, 100 ms, `up` (1 run) |
| Cut B | `cmac_poll.py --gt-reset-at`: write 1 to CMAC0 `GT_RESET_REG` (self-clearing) (11 runs: 1 long + 10 short) |

**Results.**

*Cut A (BF3 host link down/up, 100 ms):* FPGA `rx_status` stayed `0x3` (status + aligned),
with block lock, lane sync and FEC lock all set, through the whole run. Packets at
the FPGA stopped for 232.8 ms and resumed ~86 ms after the `up` command. That was
before the BF3 host reported the link UP (+0.91 s after `up`).

*Cut B (FPGA GT reset), ms after the reset write, 11 runs:*

| Stage | median | min | max |
|---|---|---|---|
| rx lost (status bit 0 clear) | 1.048 | 1.037 | 1.081 |
| first RS-FEC lane AM lock | 145.121 | 144.785 | 145.509 |
| all 4 RS-FEC lanes locked | 147.390 | 146.947 | 148.390 |
| RS-FEC lane alignment | 147.390 | 146.955 | 148.400 |
| PCS block lock (all 20 lanes) | 147.398 | 146.955 | 148.409 |
| PCS lane sync (all 20 lanes) | 147.811 | 147.366 | 148.811 |
| `rx_status` + `rx_aligned` | 149.067 | 148.629 | 150.073 |
| first packet (rx_packets resumes) | 175.874 | 149.253 | 189.739 |

Observations:
- Once the first lane locks, the rest is quick: all FEC lanes + PCS lock within
  ~2.3 ms, and link up ~4 ms after the first lock. About 97% of the FPGA-side time
  (~145 ms) comes before any lane locks. That is either the FPGA's own GT reset
  sequence or the BF3 not yet sending valid data; polling can't tell which.
- No remote-fault bit was seen in any run, and the BF3 host logged no link event.
- The first packet arrives 0–40 ms after FPGA link-up. The likely cause is the BF3
  finishing its side, but it may include the driver updating its counters in batches.

**Checks.** The poll loop period was measured at 4.5 µs. With the link healthy, the
registers read `rx_status=0x3`, `block_lock=0xfffff`, `lane_sync=0xfffff`,
`rsfec=0x4f00`, consistent with PG203. The stock design recovered on its own every time.

**How to reproduce.** From `testbed/scripts/` on the Mac (scripts already copied
to `~/testbed/` on max-fpga1 and max-dev-4; static ARP entry on max-dev-4:
`sudo ip neigh replace 10.99.0.3 lladdr <U250 port-0 MAC> dev enp1s0f0np0 nud permanent`):
```bash
# Cut A
FPGA_PW=... BF3_PW=... ./step0_run.sh 0.1 ../results/step0 d100ms_r1
# Cut B, one run (repeat for more)
ssh max-dev-4 'python3 testbed/udp_blast.py --dst 10.99.0.3 --seconds 5' &
ssh max-fpga1 'sudo python3 testbed/cmac_poll.py --port 0 --seconds 3.5 --netdev enp1s0f0 --gt-reset-at 1' > ../results/step0/gtreset_rN.fpga.txt
python3 parse_poll.py ../results/step0/gtreset_r*.fpga.txt
```

| File | Content |
|---|---|
| `results/step0/d100ms_r1.{fpga,bf3,blast}.txt` | Cut A |
| `results/step0/gtreset_r{1..11}.fpga.txt` | Cut B poll logs |

**Limitations.**
- A GT reset is not a clean dark period: it resets the FPGA's own transceiver,
  so its recovery includes the FPGA's reset sequence.
- The registers are latched and read over PCIe, so resolution is ~5 µs.
- Packet timing is limited by driver counter batching (~0.1–0.3 ms).
- The BF3's view is only inferred.

---

## 12-04-26_link-monitor-rtl

**Type:** implementation

**Date:** 2026-12-04

**Summary.** Added `link_monitor` to OpenNIC's CMAC subsystem: a 322 MHz (3.1 ns)
timestamped event log of CMAC and GT status, timed GT TX-inhibit cuts, and the
experiment-2 recovery knobs. The self-checking xsim testbench passes. Not yet
built or run on hardware.

**Goal.** PLAN.md step 2: the instrument for experiments 1 and 2.

**Setup.**

| Item | Value |
|---|---|
| Base | Xilinx/open-nic-shell `940907f` |
| Branch | `link-monitor`, commit `5b708c1`, worktree `~/projects/open-nic-shell-lm` on max-dev-5 |
| Copies in this repo | `fpga/src/cmac_subsystem/` (changed and new files), `fpga/sim/` |
| Tools | Vivado/xsim 2022.1 |

**What was done.**
- `link_monitor.sv` (new), in the CMAC subsystem's former placeholder QSFP register
  window (CMAC base + 0x2000; system 0xA000 for port 0, 0xE000 for port 1).
  Register map and event bits are in its header.
  - A 48-bit cmac_clk timestamp is logged on every change of a 24-bit event vector
    (PCS/FEC lock, alignment, faults, GT reset-done, first RX/TX frame, cut, knobs)
    into a 4096-entry async FIFO, which the host drains over AXI-Lite.
  - Timed cut: GT TX inhibit for `CUT_CYCLES` cmac_clk cycles.
  - MODE knobs (all 0 = stock): TX hold during the cut, TX hold until `rx_status`,
    CDR hold during the cut, LPM equalization, RX datapath reset on restore.
- `cmac_subsystem_cmac_wrapper.sv`:
  - Monitor taps and control ports.
  - The U250 GT control/status ports are hooked up (`ifdef __au250__`). Unused inputs
    carry the stock IP's internal tie-offs, checked against the generated RTL:
    `txdiffctrl 20'hC6318`, `txpippmsel 4'hF`, `rxlpmen 0` (DFE), everything else 0,
    GT DRP clock 0.
  - `gtwiz_reset_rx_datapath` is driven by the monitor (stock: 0).
- `cmac_subsystem.sv`: the monitor replaces the placeholder `axi_lite_slave`. The TX
  stream is gated between packets when `tx_hold` is set.
- `vivado_ip/cmac_usplus_{0,1}_au250.tcl`: `CONFIG.ADD_GT_CNRL_STS_PORTS {1}`.

Found while doing this:
- The CMAC IP's generated wrapper contains a **750 ms watchdog** that pulses the GT
  RX datapath reset while `stat_rx_aligned` stays low.
- The U250 (GTY) CMAC has **no per-lane GT DRP port**, so PLAN item 3 was changed to
  CDR hold plus LPM/DFE selection.

**Results.**

| Check | Result |
|---|---|
| xsim testbench `fpga/sim/tb_link_monitor.sv` | **TEST PASSED** (14 checks) |
| Cut length (CUT_CYCLES = 2000) | 2000 cycles, both measured at the pin and from the timestamps |
| RX datapath reset pulse on restore | 1024 cycles |
| Modelled link-up 425 cycles after restore | measured 427 (2-cycle register pipeline) |
| First RX frame 200 cycles after link-up | measured 201 |
| `tx_hold` release after `rx_status` | ≤ 3 cycles |
| `xvlog` parse of edited OpenNIC files, with and without `__synthesis__ __au250__` | clean |

Two testbench issues were fixed on the way:
- The command pulses were X in simulation: `xpm_cdc_*` with no reset needs
  `INIT_SYNC_FF=1`, now set.
- The testbench's TX-hold check was one cycle too strict.

**How to reproduce** (max-dev-5):
```bash
cd ~/projects/open-nic-shell-lm && bash sim/run_sim.sh $PWD/src $PWD/sim
```

**Limitations.**
- Not yet synthesized: timing at 322 MHz and the CMAC IP regenerated with GT ports
  are untested.
- The testbench models the CMAC status signals; it doesn't simulate the CMAC itself.

---

## 12-04-26_stock-build

**Type:** implementation

**Date:** 2026-12-04

**Summary.** The unmodified OpenNIC shell (commit 940907f) was built for the U250 with
2 CMAC ports and 2 PCIe functions. Bitstream generation succeeded, timing was met
(WNS +0.066 ns, WHS +0.009 ns), and the build took about 95 min. This bitstream
is the baseline for comparing the link-monitor build's timing and resource use.
It has not been loaded on the card; the card still runs the image that was on it
before.

**Goal.** PLAN step 2 prerequisite: confirm that the toolchain and license server
can build OpenNIC end to end, and produce the IP cache that `build_lm.sh` reuses.

**Setup.**

| Item | Value |
|---|---|
| Build machine | max-dev-5, tmux `opennic` |
| Source | `~/projects/open-nic-shell`, branch `stock`, commit 940907f |
| Tool | Vivado 2022.1, license 2100@192.168.111.28 |
| Options | `-board au250 -num_cmac_port 2 -num_phys_func 2 -synth_ip 1 -impl 1 -post_impl 1 -jobs 16` |
| Build dir | `/shared/mhtang/build/opennic` |

**Results.**

| Metric | Value |
|---|---|
| BUILD_EXIT | 0 |
| WNS / TNS | +0.066 ns / 0.000 ns (0 failing of 498,896 endpoints) |
| WHS / THS | +0.009 ns / 0.000 ns |
| CLB LUTs | 116,887 (6.76%) |
| CLB registers | 187,670 (5.43%) |
| Block RAM tiles | 163 (6.06%) |
| Wall time | about 95 min (tmux started 02:36, log ends 04:11 UTC) |

The only license message was the usual CMAC "Evaluation License Warning"
(CRITICAL WARNING 12-1790). It is generic and doesn't block write_bitstream.

**Checks.** Bitstream written (47,452,387 bytes). The routed timing report was read.
Not done: loading it on the card.

**How to reproduce** (max-dev-5):
```bash
source /shared/tools/Xilinx/Vivado/2022.1/settings64.sh
export XILINXD_LICENSE_FILE=2100@192.168.111.28
cd ~/projects/open-nic-shell/script
vivado -mode batch -source build.tcl -tclargs -board au250 -num_cmac_port 2 \
  -num_phys_func 2 -synth_ip 1 -impl 1 -post_impl 1 -jobs 16
```

| Output | Path (max-dev-5) |
|---|---|
| Log | `/shared/mhtang/build/opennic/build-stock.log` |
| Bitstream and reports (saved copy) | `/shared/mhtang/build/opennic/stock-artifacts/` |

**Limitations.** The WNS margin is small (66 ps); added logic in the CMAC clock
domain could push the link-monitor build close to the limit.

---

## 12-04-26_link-monitor-build

**Type:** implementation

**Date:** 2026-12-04

**Summary.** The link-monitor OpenNIC (branch `link-monitor`, commit 5b708c1) was
built for the U250. Timing was met, with WNS +0.001 ns and WHS +0.007 ns; the build
took about 52 min. The two CMAC IPs were regenerated with
`ADD_GT_CNRL_STS_PORTS=1`, and the design uses 2,122 more LUTs and 2,651 more FFs
than stock. It has not yet been loaded on the card.

**Goal.** PLAN step 2: a bitstream with `link_monitor` (see
12-04-26_link-monitor-rtl) for experiment 1.

**Setup.**

| Item | Value |
|---|---|
| Build machine | max-dev-5, tmux `lmbuild` |
| Source | `~/projects/open-nic-shell-lm` (worktree), branch `link-monitor`, commit 5b708c1 |
| Script | `testbed/fpga/build_lm.sh` (copy at `~/projects/open-nic-shell-lm/lm/`) |
| IP cache | copied from the stock build; cmac_usplus_0/1 removed and regenerated |
| Tool | Vivado 2022.1 |
| Options | as stock, plus `-rebuild 1` |

**Results.** Times are in ns.

| Metric | Stock (12-04-26_stock-build) | Link monitor |
|---|---|---|
| BUILD_EXIT | 0 | 0 |
| WNS (design) | +0.066 | +0.001 |
| WHS (design) | +0.009 | +0.007 |
| Slack, `axis_aclk_0` (QDMA 250 MHz) | +0.081 | **+0.001** (worst) |
| Slack, CMAC `txoutclk_out[0]` / `_1` / `_2` | +0.084 / +0.083 / +0.066 | +0.016 / +0.024 / +0.051 |
| CLB LUTs | 116,887 | 119,009 (+2,122) |
| CLB registers | 187,670 | 190,321 (+2,651) |
| Wall time | about 95 min | about 52 min (04:12 to 05:04 UTC) |

The worst path is in `axis_aclk`, a clock domain the link monitor doesn't use (it
runs on the CMAC clock and AXI-Lite). So the slack loss is most likely different
placement caused by the added logic, not a critical path inside the new RTL. The
CMAC clock domains, which contain the monitor and the TX gate, kept 16 ps or more.
The critical warnings are the same two `system_management_wiz.xdc` IOSTANDARD
warnings that the stock build has.

**Checks.**
- The regenerated `cmac_usplus_0/1.xci` has `ADD_GT_CNRL_STS_PORTS=1`, and the
  stub has the GT control ports.
- `link_monitor_inst` cells appear in the routed timing report.
- Not done: loading it, or a hardware check of the registers (`lm.py info`).

**How to reproduce** (max-dev-5):
```bash
cd ~/projects/open-nic-shell-lm && tmux new -s lmbuild 'bash lm/build_lm.sh'
```

| Output | Path (max-dev-5) |
|---|---|
| Log | `/shared/mhtang/build/opennic-lm/build-lm.log` |
| Bitstream | `/shared/mhtang/build/opennic-lm/au250/open_nic_shell/open_nic_shell.runs/impl_1/open_nic_shell.bit` |

**Limitations.**
- The 1 ps margin means any further RTL change may need a new seed or a
  placement directive to close timing.
- `build.tcl` also writes an `.mcs`; it is not used, since the card is
  programmed over JTAG only.

---

## 12-04-26_link-monitor-load

**Type:** implementation

**Date:** 2026-12-04

**Summary.** The link-monitor bitstream (12-04-26_link-monitor-build) was loaded on
the U250 over JTAG, and the card was re-enumerated on nga3. Both links came back
with 0% ping loss, and both port monitors read ID `0x4c4d0001` with a healthy live
vector. One RTL bug showed up on hardware: `rx_frame_seen` can't time the first
frame after recovery. It is fixed in the source, not yet rebuilt; until then a
host-side substitute is used.

**What was done.**
1. Max shut down VM 210 (max-fpga1).
2. JTAG program from max-dev-5: `vivado -mode batch -source lm/program.tcl -tclargs <bit>`.
   Vivado reported "End of startup status: HIGH". The script's last line read a
   property this device doesn't have (`REGISTER.CONFIG_STATUS.BIT14_DONE_PIN`) and
   errored; that line is removed from `testbed/fpga/program.tcl`.
3. Max, on nga3 as root: remove `0000:b8:00.0` and `.1`, `pci/rescan`. `lspci -nn -s b8:00`
   showed `10ee:903f` and `10ee:913f`. Max then started VM 210.
4. On max-fpga1: BAR0[0] = `0x1fd30001`. Then `insmod onic.ko`, links up, and the
   IPs 10.99.0.3/24 and 10.99.1.3/24 added. The new MACs are random on each
   driver load: port 0 `00:0a:35:a5:47:b8`, port 1 `00:0a:35:a0:3e:cd`.
5. On max-dev-4: static neighbour entries for 10.99.0.3 and 10.99.1.3 set to the new MACs.

**Results.**

| Check | Result |
|---|---|
| `lm.py info`, port 0 / port 1 | ID `0x4c4d0001`, TS_HZ 322265625, LIVE `0x5070ff` / `0x1070ff`: status, aligned, all lanes locked, FEC aligned, reset-done, powergood |
| Ping BF3 to U250, link 0 / link 1 | 5/5, 5/5 (min RTT 0.31 ms) |
| Trial cut (100 ms dark, mode 0) | link up 153.8 ms after the cut ends; the trace looks reasonable |

**Bug found:** `rx_frame_seen` was cleared only at cut start. Frames still in flight
in the ~1.1 ms before the RX link drops set it again, so the "first RX frame"
stage always read "already". The fix is to clear it while `cut_active || !rx_status`
(`link_monitor.sv`). It is copied to the max-dev-5 worktree, where the testbench
passes, and is uncommitted and not built. As a substitute, `lm.py run` now
polls the driver's `rx_packets` counter after the cut ends and reports
`host_first_rx_ms`, with resolution of about 0.1 ms plus driver batching.

**Limitations.** The fixed RTL is not on hardware. The testbench does not cover the
in-flight-frame case.

---

## 12-04-26_exp1-baseline

**Type:** experiment

**Date:** 2026-12-04

**Summary.** These are 60 FPGA-side link cuts in stock recovery mode (MODE 0), 20 each
at 10, 100 and 1000 ms of dark time, timed by the on-FPGA link monitor
(3.1 ns resolution). In every case about 133–156 ms passes after the cut ends
before the FPGA sees any FEC lock. Once a freshly reset receiver sees that
signal, it reaches link-up within 2–9 ms. After 100 ms of dark time,
half the runs never locked until the CMAC's hidden 750 ms watchdog reset the RX
datapath, so recovery took 655 ms instead of about 186 ms. The PHY timings are solid
(n = 20 each, small spread). The host-side first-frame time is available for only 8
runs, because the host RX path stalled partway through the batch.

**Goal.** PLAN experiment 1: stock link recovery between the U250 and the BF3, with
each stage timed by `link_monitor`.

**Setup.**

| Item | Value |
|---|---|
| FPGA | U250 on max-fpga1, link-monitor bitstream (open-nic-shell `link-monitor` 5b708c1), onic driver 3de2269 |
| Peer | BF3 port 0 on max-dev-4 (`enp1s0f0np0`), mlx5_core inbox, autoneg on, RS-FEC |
| Link | link 0, 2 m passive DAC, 100GBASE-CR4, RS-FEC |
| Cut | `lm.py run`: `gt_txinhibit` on the FPGA TX for CUT_CYCLES (the FPGA TX goes dark), then restore; MODE 0 = no speedups |
| Dark times | 10, 100, 1000 ms; 20 reps each, run in that order |
| Traffic | `udp_blast.py` on max-dev-4: 64-byte UDP to 10.99.0.3:9 at about 730–820 kpps, static ARP entry |
| Wait after the cut | 3 s |
| Repository | 908afd0 plus uncommitted `testbed/` |

**What was done.** `exp_run.sh` (on the Mac) starts the blast on max-dev-4, then runs
`lm.py --port 0 run --dark-ms D --mode 0` on max-fpga1. That command flushes the
event FIFO, starts the timed cut, polls host `rx_packets` after the cut ends, then
drains and analyses the event trace. Each run's JSON is copied back.

The batch stopped after 3 runs because ngas reset the incoming ssh connections.
`exp_run.sh` now reuses one multiplexed ssh connection per host
(ControlMaster), skips runs that already have output, and retries scp. It was
resumed for the remaining 57 runs.

**Results.** All times are in ms after the cut ends (FPGA TX restored), except where
noted. "Link up" = CMAC `stat_rx_status`.

| Dark | Group | n | First FEC AM lock, median (min–max) | Link up, median (min–max) | AM lock to link up, median |
|---|---|---|---|---|---|
| 10 | all | 20 | 147.1 (132.3–155.9) | **155.3** (136.4–188.0) | 8.0 |
| 100 | locked without a reset | 10 | 134.7 (132.7–145.8) | **185.9** (148.6–191.6) | 49.2 |
| 100 | stuck until the watchdog | 10 | 653.6 (653.5–653.8) | **655.3** (655.1–655.5) | 1.7 |
| 1000 | all (watchdog fired during the dark period) | 20 | 143.5 (142.8–143.8) | **147.3** (146.6–152.1) | 3.8 |

| Other measurements | Value |
|---|---|
| RX link lost after the cut starts | 1.09–1.30 ms (all 60) |
| Watchdog RX reset (`gt_rxresetdone` falls) after the RX link is lost | 751.7 ms (751.7–751.8; all 30 runs with a reset) |
| Stuck runs: watchdog reset to link up | 2.4 ms (2.3–2.5) |
| Host first RX packet after link up (8 runs, 10 ms dark) | median 16.5 ms (0.0–37.3) |
| FIFO overflow | 1 run (1000 ms, rep 18: 4,195 events from flapping); its stage times are still in range |

Observations:
- **The first FEC lock comes 133–156 ms after restore, whatever the dark time.** Once a
  freshly reset FPGA receiver has a valid signal, it locks within about 2 ms (stuck
  runs) or about 4 ms (1000 ms runs). So most of the ~145 ms is most likely time
  before the BF3 sends valid 100G data again after it sees our signal return
  (for example, its link state machine or AN fallback with AN on and the FPGA
  without AN). This is inferred, not measured on the BF3 side.
- **The 750 ms CMAC watchdog decides the 100 ms case.** It fires 751.7 ms after RX
  loss whether or not the link is coming back. With 1000 ms dark, it fires during
  the dark period and leaves a freshly reset receiver, so recovery is tight
  (147.3 ms). With 100 ms dark, it fires about 653 ms after restore, roughly 500 ms after the BF3 signal returns. In half the runs
  the receiver locked before then, after about 50 ms of lanes locking and unlocking
  (200–330 events). In the other half it showed no lock activity at all until the watchdog
  reset, then came up 2.4 ms later.
- With 10 ms dark, the receiver hasn't been dark long, and it locks without a reset in
  all 20 runs (8 ms median from AM lock to link up; 3 runs flapped up to 51 ms).
- Implication for experiment 2: resetting the RX datapath on restore (MODE bit 4),
  or a shorter watchdog, should remove the 655 ms runs and the ~50 ms flapping.
  That would give about 145–150 ms at every dark time. The remaining ~140 ms
  appears to be on the BF3 side and can't be fixed from the FPGA.

**Checks.**
- All 60 runs produced complete traces (`overflow` = 0 in 59).
- The watchdog interval (751.7 ms) matches the IP's 750 ms master watchdog.
- Not verified: BF3-side timing; host-side first-frame time after run 8.

**Host RX stall (incident).** After about 51 M received packets (the trials plus 8 runs),
host `rx_packets` on max-fpga1 stopped increasing. Meanwhile the link was up,
the monitor still saw good RX frames at the CMAC, and the BF3 was sending
(2.2 M packets in 3 s, 0 errors). So the QDMA C2H / onic RX path stalled. `rmmod onic`
then hung max-fpga1, which stopped answering ping. Max was asked to restart VM 210. The
cause is unknown, but it is most likely a sustained full-rate 64-byte flood through onic.

**How to reproduce** (Mac, `testbed/scripts/`):
```bash
FPGA_PW=<max-fpga1 sudo password> ./exp_run.sh ../results/exp1 0 20 10 100 1000
python3 summarize.py ../results/exp1/results.jsonl
```
Requires the link-monitor bitstream, onic loaded with IPs, `lm.py` in `~/testbed/` on
max-fpga1, `udp_blast.py` in `~/testbed/` on max-dev-4, and the static ARP entry.

| File | Content |
|---|---|
| `testbed/results/exp1/d<dark>_r<rep>.json` | per-run result and full event trace |
| `testbed/results/exp1/results.jsonl` | one line per run |
| `testbed/results/exp1_run.log` | batch output, including the ssh failure |

**Limitations and open questions.**
- The BF3's ~140 ms is inferred. Confirming it needs BF3-side timing, for example
  `ethtool --show-link-ext-state` or mlx5 link-up events with timestamps.
- Only one cut type: the FPGA silences its own TX. A real fibre cut would also
  silence the BF3's TX at the same instant. Here the BF3 stops sending about 1.2 ms later.
- The dark times were run in blocks, not interleaved, so a slow drift would be confounded
  with dark time. The 100 ms split, though, is interleaved within the block (reps 2, 6–8, 15–20 stuck).
- Host first-frame data: n = 8, 10 ms dark only.

---

## 12-04-26_fpga1-recovery

**Type:** implementation

**Date:** 2026-12-04

**Summary.** max-fpga1 recovered after the hang during `rmmod onic`
(see 12-04-26_exp1-baseline). Max hard-reset VM 210. The card did not need
reprogramming: BAR0[0] = `0x1fd30001`, link-monitor ID `0x4c4d0001`. The previous
boot's kernel log ends with no panic or hung-task message, so the hang left no record.

**What was done.** `insmod onic.ko`, links up, IPs re-added. New MACs: port 0
`00:0a:35:d5:5a:11`, port 1 `00:0a:35:78:9d:79`. The static neighbour entries on
max-dev-4 were updated.

**Results.**
- Before `insmod`, the link was up without RS-FEC (LIVE `0x10301f`). After `insmod` it
  was up with FEC lock (LIVE `0x5070ff`) on both ports.
- Ping: 5/5 on both links.
- Host RX under `udp_blast.py`: 607–609 kpps.

**Lesson.** Don't `rmmod onic` while the RX path is stalled; it hangs the VM.
Keep the receive load low enough that it doesn't stall in the first place.

---

## 12-04-26_link-monitor-v2-rtl

**Type:** implementation

**Date:** 2026-12-04

**Summary.** `link_monitor` v2 (ID `0x4C4D0002`) adds the RTL that experiment 2 needs
(PLAN.md, "Experiment 2 plan"):
- the `rx_frame_seen` fix;
- a CDR hold that lasts until the signal returns (MODE bit 5);
- a fast RX watchdog (MODE bit 6).

The extended testbench passes all 34 checks in xsim. It has not been synthesized yet.

**What was done** (`testbed/fpga/src/cmac_subsystem/link_monitor.sv`, copied to
`~/projects/open-nic-shell-lm` on max-dev-5, uncommitted on branch `link-monitor`):

| Change | Detail |
|---|---|
| `rx_frame_seen` | cleared while `cut_active \|\| !rx_status`, not only at cut start. Frames in flight just after a cut began set it again on hardware (12-04-26_link-monitor-load) |
| MODE bit 5 `cdr_hold_until_lock` | `gt_rxcdrhold` from cut start or `rx_status` falling, until the first RS-FEC AM-lock rising edge after the cut ends, or a timeout of `CDR_HOLD_CYCLES` (0x030) counted from the cut end (or from hold start if there was no cut). The timeout prevents a deadlock if a held CDR can't lock |
| MODE bit 6 `fast_watchdog` | while `rx_aligned` is low, pulse `gtwiz_reset_rx_datapath` (1024 cycles) `WD_CYCLES` (0x034) after the link drops and again `WD_CYCLES` after each pulse ends. The CMAC IP's own ~750 ms watchdog is unchanged |
| ID | `0x4C4D0002`; MODE register now 7 bits |

The MODE bit 2 (`cdr_hold_during_cut`) and bit 4 (`rx_reset_on_restore`) behavior is unchanged.

`testbed/scripts/lm.py`:
- accepts both IDs;
- takes `--cdr-hold-ms` and `--wd-ms`;
- reports `own_rx_resets_ms` (our pulses, separate from all GT RX resets) and `cdr_hold_release`.

**Results** (xsim, `testbed/fpga/sim/tb_link_monitor.sv`). The link model drops the link 100 cycles
into a cut, with a frame still in flight at +50, and recovers in stages after the cut ends.

| Scenario | Checked | Result |
|---|---|---|
| A: MODE 0x13 | cut 2000 cycles, RX reset 1024 cycles, tx_hold release, event trace; first RX frame 201 cycles after `rx_status` despite the in-flight frame | pass |
| B: bit 5, released by lock | hold starts 1 cycle after TX inhibit; released 3 cycles after the first AM lock; outlasts the cut; no resets | pass |
| C: bit 5, timeout 100 | released 101 cycles after restore, before AM lock | pass |
| D: bit 5, unplanned loss | hold starts 4 cycles after the link drops; lasts 201 cycles (timeout 200); no new hold during recovery | pass |
| E: bit 6, WD 300 | no resets while aligned; 2 resets during the 2325-cycle outage, as modelled; 1024-cycle pulses; quiet after recovery | pass |

`xvlog` parse of `src/cmac_subsystem/*.sv` with and without `__synthesis__ __au250__`: clean.

One design fix came out of the testbench. In the first version, a watchdog period
shorter than the reset pulse merged the pulses into one long reset. The countdown now starts
when each pulse ends.

**How to reproduce** (max-dev-5):
```bash
cd ~/projects/open-nic-shell-lm && bash sim/run_sim.sh $PWD/src $PWD/sim
```

**Limitations.**
- The CMAC is modelled, not simulated.
- Whether a GTY CDR held for ~145 ms locks quickly on release, or at all, can only be
  answered on hardware.
- Not yet built; the v1 build met timing by only 1 ps.

---

## 12-04-26_link-monitor-v2-build

**Type:** implementation

**Date:** 2026-12-04

**Summary.** The link-monitor v2 (12-04-26_link-monitor-v2-rtl) bitstream was built
for the U250. The default implementation failed timing by 0.110 ns, all in the QDMA's
250 MHz clock and not in the new logic. A post-route `phys_opt_design` improved it to −0.050 ns.
Re-implementing with the `Performance_ExtraTimingOpt` strategy, plus post-route phys_opt,
met all constraints: WNS +0.060 ns, WHS +0.009 ns. That bitstream is the one to load.

**Setup.**

| Item | Value |
|---|---|
| Source | `~/projects/open-nic-shell-lm`, branch `link-monitor` at 5b708c1 **plus uncommitted v2 changes** (`link_monitor.sv` md5 `f17473759a889022d23e080d8b1c534b`, same as `testbed/fpga/src/cmac_subsystem/link_monitor.sv`) |
| Build | `lm/build_lm.sh` (tmux `lmbuild2`), the IP cache reused from v1 (CMAC IPs already have the GT ports) |
| Tool | Vivado 2022.1 |

**Results.** All times in ns.

| Implementation | WNS | WHS | Failing endpoints | Worst clock |
|---|---|---|---|---|
| Default (build.tcl) | −0.110 | +0.008 | 80 | `axis_aclk_0` −0.110 |
| Default + post-route `phys_opt_design -directive AggressiveExplore` | −0.050 | +0.002 | 60 | `axis_aclk_0` −0.050 |
| `Performance_Explore` + post-route phys_opt (`impl_pe`) | +0.020 | +0.000 | 0 | — |
| **`Performance_ExtraTimingOpt` + post-route phys_opt (`impl_eto`)** | **+0.060** | **+0.009** | **0** | — |

Per clock for `impl_eto`:

| Clock | Setup slack (ns) |
|---|---|
| `axis_aclk_0` | +0.091 |
| CMAC `txoutclk_out[0]` | +0.075 |
| CMAC `txoutclk_out[0]_1` | +0.174 |
| CMAC `txoutclk_out[0]_2` | +0.110 |

The report states "All user specified timing constraints are met".

| Resource | v1 | v2 (`impl_eto`) |
|---|---|---|
| CLB LUTs | 119,009 | 118,222 |
| CLB registers | 190,321 | 190,666 |

The failing paths in the default run were all inside the QDMA IP, in the H2C data aligner
(`h2c_data_aligner/in_axis_tuser_reg` → `u_st_shifter`), with 7 LUT levels and 83% routing delay.
That is a placement effect of the changed design, not a path through the new logic.

**How to reproduce** (max-dev-5):
```bash
cd ~/projects/open-nic-shell-lm && tmux new -s lmbuild2 'bash lm/build_lm.sh'      # default run
cd /shared/mhtang/build/opennic-lm/v2-artifacts
vivado -mode batch -source physopt.tcl            # post-route phys_opt on the default run
vivado -mode batch -source impl_strategies.tcl    # impl_pe and impl_eto from synth_1
```

| Output | Path (max-dev-5) |
|---|---|
| Bitstream to load | `/shared/mhtang/build/opennic-lm/v2-artifacts/open_nic_shell.bit` (md5 `7b891d3b54f1ce92776bc5c543d5af9d`, from `impl_eto`) |
| Timing report | `v2-artifacts/timing_final.rpt` |
| Failing default-run report | `v2-artifacts/timing_routed_FAILED.rpt` |
| v1 bitstream (fallback) | `/shared/mhtang/build/opennic-lm/v1-artifacts/open_nic_shell.bit` |

**Limitations.**
- The v2 RTL is not committed on max-dev-5. Commit it before building v3 so the bitstream can be traced to a commit.
- `build.tcl`'s default strategy no longer closes timing for this design. Future builds should use `Performance_ExtraTimingOpt`.

---

## 12-04-26_v2-load-and-trials

**Type:** experiment

**Date:** 2026-12-04

**Summary.** The v2 bitstream (12-04-26_link-monitor-v2-build, `impl_eto`) is loaded and
working: the monitor ID is `0x4c4d0002`, both links have FEC lock, ping is 5/5 on both, and the
FPGA→BF3 sequence-numbered stream delivered 6,000/6,000 packets with no gaps. One trial cut
each of the new behaviors showed:
- the fast watchdog (V2b) brings the link up 134.8 ms after restore, 1.7 ms after the BF3's signal returns;
- the planned cut (V1) releases the TX queue exactly at link-up;
- the CDR hold until signal (V3b) makes recovery worse: 654 ms.

These are single trials; the full batch is in 12-04-26_exp2.

**Load procedure.**
1. Max shut down VM 210.
2. JTAG program from max-dev-5 ("End of startup status: HIGH").
3. nga3 rescan: `10ee:903f` / `10ee:913f`.
4. Max started VM 210.
5. BAR0[0] = `0x1fd30001`, then `insmod`, IPs, and static neighbours both ways.

New MACs: port 0 `00:0a:35:fa:dc:bb`, port 1 `00:0a:35:7c:56:ea`. The BF3's MACs are fixed:
`e8:9e:49:c8:dc:20` / `:21`.

**Trial results.** One cut each. Times are in ms after restore. Traffic: BF3→FPGA 100 kpps; FPGA→BF3 2 kpps, sequence-numbered.

| Variant | Dark | Link lost after cut start | Watchdog/own RX resets | First FEC lock | Link up | First RX frame | FPGA→BF3 lost / max gap |
|---|---|---|---|---|---|---|---|
| V3b (MODE 0x20, hold timeout 300 ms) | 100 | **0.0** | IP watchdog at +651.7 | 652.5 | **654.1** | 654.1 | 498 / 249.9 ms |
| V2b (MODE 0x40, WD 10 ms) | 100 | 1.22 | 23 own resets, every ~10 ms from −88.8 to +131.3 | 133.2 | **134.8** | 146.8 | 482 / 241.9 ms |
| V1 (MODE 0x3) | 1000 | 1.17 | IP watchdog at −247.2 (during dark) | 143.1 | **147.1** | 183.9 | **317** / 1184.6 ms |

Observations:
- **V3b:** holding the CDR from cut start means the FPGA receiver can no longer follow the BF3's
  signal, which is still present for the first ~1.2 ms, so the RX link drops immediately (0.0 ms).
  No AM lock happens while the hold is on. After the 300 ms timeout releases it, the receiver stays
  stuck until the CMAC's 750 ms watchdog, like the stuck runs in experiment 1. A held CDR appears
  to need a reset after release; holding it doesn't preserve useful state across ~250 ms.
- **V2b:** periodic resets keep the receiver fresh, so it locks 1.7 ms after the BF3's signal returns.
  There was no stuck period and no flapping in this trial.
- **V1:** the FPGA's first TX frame is at the same timestamp as `rx_status`, so the hold works.
  Of the roughly 2,370 FPGA→BF3 packets sent during the outage, all but 317 were delivered after
  link-up. The 317 lost are the *oldest* held packets: the sequence numbers jump across the gap.
  Without the hold (the V2b and V3b trials), every packet sent during the outage was lost, 482–498 at 2 kpps.
  Where the 317 are dropped (FPGA pipeline, driver, or the BF3 before it declares its own link
  up) is open. The host showed `tx_dropped` = 0 and the netdev stayed up.

**Fix.** `exp_run.sh` wrote the MODE argument verbatim (for example `0x20`) into results.jsonl, which made
it invalid JSON. It now writes `$((mode))` in decimal. The trial files were converted.

**Files.** `testbed/results/exp2_trials/{v1,v2b,v3b}/` (per-run JSON + results.jsonl).

## 12-04-26_exp2-batch-stall
**Type:** experiment (partial), incident

### Summary
The experiment 2 batch (`exp2_batch.sh`, v2 bitstream) completed V0 (60/60 cuts) and V1 for 57/60 cuts. During V1 (MODE 0x3), 1000 ms dark, rep 16 (about 08:49 UTC), the FPGA NIC datapath wedged on both ports, and the batch hung until Claude stopped it at 14:55 UTC. V2a, V2b, V3a, V3b and V-all have not run.

### Goal
Run all experiment 2 variants (20 reps × dark 10/100/1000 ms), then V-all and the per-stage breakdown.

### Setup
v2 bitstream (md5 7b891d3b…), loaded as in 12-04-26_v2-load-and-trials. Traffic: BF3→FPGA 100 kpps, FPGA→BF3 2 kpps with sequence numbers.

### What was done
- Batch started 08:29 UTC. The health check passed before V0 and before V1 (host rx 50100 pkt/s).
- Reverse stream (FPGA→BF3) in V1, 1000 ms dark: reps 1–15 received 13683 or 14000 packets; rep 16 received 1098 and rep 17 received 654. Rep 18 never finished.
- State found at 14:52 UTC on max-fpga1:
  - VM up 6:26; both netdevs UP.
  - Three `udp_blast.py` senders stuck in D/S state in `sock_alloc_send_pskb` for up to 6 h. The socket send buffer never drains, so TX completions have stopped.
  - Pings to 10.99.0.4 and 10.99.1.4 get 100% loss on both ports. `tx_packets` increments, but `rx_packets` is frozen at 67095605.
  - Link monitor port 0: MODE=0x3, LIVE=0x5070ff (rx_status, aligned, all locks, tx_frame_seen), FIFO empty, no cut active. The MAC/PHY link is healthy, so the wedge is above the CMAC (QDMA or driver).
- Stopped locally: exp2_batch.sh, exp_run.sh and the local ssh senders. I did **not** rmmod onic (that hung the VM last time). The stuck senders on max-fpga1 were left in place.

### Results
Times are medians in ms after restore (n = 20, except V1 1000 ms where n = 17).

| Variant | Dark | First FEC AM lock | Link up (rx_status) | Host first RX | Runs stuck until CMAC watchdog | FPGA→BF3 lost (median) |
|---|---|---|---|---|---|---|
| V0 (0x0) | 10 | 152.2 | 156.0 | 181.6 | 0/20 | 332 |
| V0 (0x0) | 100 | 653.6 | 655.2 | 655.6 | 18/20 | 545 |
| V0 (0x0) | 1000 | 143.4 | 147.3 | 168.7 | 0/20 (watchdog fired during dark) | 2324 |
| V1 (0x3) | 10 | 152.8 | 168.9 | 183.0 | 3/20 | 0 |
| V1 (0x3) | 100 | 653.5 | 655.2 | 655.7 | 15/20 | 0 |
| V1 (0x3) | 1000 | 143.6 | 147.3 | 166.2 | 0/17 | 317 |

- V1's TX hold removes the reverse-stream loss for 10 and 100 ms cuts. At 1000 ms it loses exactly 317 packets every time, which looks like a fixed queue capacity limit.
- With 100 ms dark, the receiver is stuck until the CMAC watchdog in most runs (V0 18/20, compared with 10/20 in experiment 1). V2b, the fast watchdog, targets this.
- The stall happened under V1 with a ~1.15 s TX hold. Likely cause: holding TX backpressures the QDMA H2C path long enough to wedge it, or the driver's TX completion handling. This is unconfirmed.

### Checks
overflow=0 in all groups. Health checks passed before each variant. The link monitor registers read normally after the stall.

### How to reproduce
`FPGA_PW=… ./exp2_batch.sh ../results/exp2` from testbed/scripts; summarize with `python3 scripts/summarize.py results/exp2/*/results.jsonl`.

### Limitations
- Recovery needs a VM 210 reset by Max, plus bitstream reload/rescan if the NIC doesn't come back.
- V1 at 1000 ms may be unsafe to repeat as-is. Proposal: run the remaining variants first, then V1/V-all with dark ≤ 100 ms, or cap the TX hold.
- Files: `results/exp2/V0/`, `results/exp2/V1/`, `results/exp2_batch.log`.

## 12-04-26_exp2
**Type:** experiment

### Summary
Experiment 2 is complete on the v2 bitstream. Two changes remove the default NIC's 100 ms "stuck receiver" case and bring FPGA link-up down to about 134.5 ms at every dark time, which is about 1.5 ms after the BF3 resumes its signal (estimated at 133 ms):
- the 10 ms fast watchdog (V2b, MODE 0x40)
- the LPM equalizer (V3a, MODE 0x8)

The TX hold (V1) delivers every FPGA→BF3 packet across 10 and 100 ms cuts. The CDR hold (V3b) makes recovery worse.

### Goal
Run every speedup variant from PLAN.md (V1, V2a, V2b, V3a, V3b) against the V0 default on the same bitstream, then the combined variant V-all.

### Setup
- v2 bitstream (md5 7b891d3b…), port 0. BF3→FPGA traffic at 100 kpps; FPGA→BF3 at 2 kpps with sequence numbers.
- 20 reps per (variant, dark).
- After the VM 210 reset at 14:57 UTC: onic reloaded, new MACs `00:0a:35:47:b7:23` (port 0) and `00:0a:35:a9:0c:00` (port 1), neighbours set both ways.
- `exp2_batch.sh` changes: the health check now also pings the BF3 (TX), V0 and V1 are removed, and the remaining V1 1000 ms reps are skipped on purpose.

### What was done
- V0 and V1 (before the stall, see 12-04-26_exp2-batch-stall).
- V2a, V2b, V3a and V3b: 14:58–15:42 UTC. Every health check passed. At the end, 2 of 3 pings came back once; a recheck got 10 of 10 on both ports.
- V-all, MODE 0x4B (TX hold + LPM + fast watchdog 10 ms): run with `--wd-ms 10` at 10 and 100 ms dark only, 15:43–15:50 UTC. All 40 cuts finished.
- Breakdown with `scripts/breakdown.py`; see 12-04-26_exp2-breakdown.

### Results
Stage medians in ms after restore. "Link up" is `rx_status`; "host" is the first packet counted by the FPGA host.

PEER (BF3 signal return, est.) = 133.0 ms

| Variant | Dark | n | Wait for BF3 | Stuck (watchdog) | CDR hold | Relock+align | Link up→host | **Link up** median (min–max) | Host first RX median | Stuck runs | FPGA→BF3 lost |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Exp 1 default (v1 bitstream) | 10 | 20 | 133.0 | 0.0 | 0.0 | 22.3 | 16.5 | **155.3** (136.4–188.0) | 166.3 (n=8) | 0/20 | – |
| Exp 1 default (v1 bitstream) | 100 | 20 | 133.0 | 259.9 | 0.0 | 9.1 | – | **423.4** (148.6–655.5) | – (n=0) | 10/20 | – |
| Exp 1 default (v1 bitstream) | 1000 | 20 | 133.0 | 0.0 | 0.0 | 14.3 | – | **147.3** (146.6–152.1) | – (n=0) | 0/20 | – |
| V0 default (v2 bitstream) | 10 | 20 | 133.0 | 0.0 | 0.0 | 23.0 | 2.6 | **156.0** (136.2–193.4) | 181.6 (n=20) | 0/20 | 332 |
| V0 default (v2 bitstream) | 100 | 20 | 133.0 | 519.8 | 0.0 | 2.4 | 0.6 | **655.2** (148.2–655.5) | 655.7 (n=16) | 18/20 | 545 |
| V0 default (v2 bitstream) | 1000 | 20 | 133.0 | 0.0 | 0.0 | 14.2 | 21.2 | **147.3** (146.2–147.6) | 168.7 (n=20) | 0/20 | 2324 |
| V1 TX hold during cut | 10 | 20 | 133.0 | 0.0 | 0.0 | 22.4 | 3.1 | **168.9** (154.0–745.3) | 182.8 (n=19) | 3/20 | 0 |
| V1 TX hold during cut | 100 | 20 | 133.0 | 519.8 | 0.0 | 2.5 | 0.8 | **655.2** (152.6–655.5) | 655.8 (n=16) | 15/20 | 0 |
| V1 TX hold during cut | 1000 | 17 | 133.0 | 0.0 | 0.0 | 14.1 | 18.1 | **147.3** (146.3–507.0) | 166.2 (n=15) | 1/17 | 317 |
| V2a RX reset on restore | 10 | 20 | 133.0 | 0.0 | 0.0 | 13.6 | 22.2 | **146.7** (146.4–147.4) | 169.4 (n=19) | 0/20 | 346 |
| V2a RX reset on restore | 100 | 20 | 133.0 | 0.0 | 0.0 | 14.2 | 17.6 | **147.3** (146.0–147.7) | 164.6 (n=18) | 0/20 | 517 |
| V2a RX reset on restore | 1000 | 19 | 133.0 | 0.0 | 0.0 | 14.1 | 26.4 | **147.2** (146.5–148.0) | 173.5 (n=19) | 0/19 | 2336 |
| V2b 10 ms fast watchdog | 10 | 20 | 132.5 | 0.0 | 0.0 | 1.8 | 27.1 | **134.4** (134.0–135.0) | 161.8 (n=19) | 0/20 | 334 |
| V2b 10 ms fast watchdog | 100 | 20 | 133.0 | 0.0 | 0.0 | 1.8 | 34.2 | **134.8** (134.0–136.5) | 169.1 (n=20) | 0/20 | 525 |
| V2b 10 ms fast watchdog | 1000 | 20 | 133.0 | 0.0 | 0.0 | 1.7 | 25.5 | **134.8** (134.6–135.4) | 160.3 (n=20) | 0/20 | 2308 |
| V3a LPM equalizer | 10 | 20 | 132.4 | 0.0 | 0.0 | 1.7 | 32.0 | **134.1** (133.9–745.4) | 167.3 (n=20) | 1/20 | 342 |
| V3a LPM equalizer | 100 | 20 | 133.0 | 0.0 | 0.0 | 1.7 | 35.0 | **134.8** (133.8–136.5) | 169.9 (n=20) | 0/20 | 528 |
| V3a LPM equalizer | 1000 | 20 | 132.9 | 0.0 | 0.0 | 1.7 | 36.9 | **134.6** (133.9–134.9) | 171.1 (n=20) | 0/20 | 2330 |
| V3b CDR hold (300 ms) | 10 | 20 | 133.0 | 0.0 | 167.0 | 2.2 | 0.5 | **302.2** (302.1–302.3) | 302.7 (n=20) | 0/20 | 348 |
| V3b CDR hold (300 ms) | 100 | 20 | 133.0 | 518.6 | 0.0 | 2.4 | 0.7 | **654.1** (302.1–654.2) | 654.8 (n=20) | 17/20 | 532 |
| V3b CDR hold (300 ms) | 1000 | 20 | 133.0 | 0.0 | 167.0 | 2.2 | 0.4 | **302.2** (302.1–302.3) | 302.7 (n=20) | 0/20 | 2320 |
| V-all: TX hold + LPM + fast watchdog | 10 | 20 | 132.6 | 0.0 | 0.0 | 1.7 | 46.6 | **134.3** (133.8–134.9) | 180.6 (n=20) | 0/20 | 369 |
| V-all: TX hold + LPM + fast watchdog | 100 | 20 | 133.0 | 0.0 | 0.0 | 1.7 | 41.3 | **134.8** (134.0–135.1) | 175.4 (n=20) | 0/20 | 317 |

Key points:
- **100 ms cut:** link up drops from 655.2 (V0; 18 of 20 runs stuck until the CMAC watchdog) to 147.3 (V2a), 134.8 (V2b), 134.8 (V3a) and 134.8 (V-all), with 0 stuck runs in each.
- **10 ms cut:** relock time drops from ~23 ms (V0) to 1.7–1.8 ms (V2b, V3a, V-all).
- **What's left is the BF3:** the FPGA comes up ~1.5 ms after the BF3's signal returns. The host's first packet still arrives around 160–180 ms in every variant, because the BF3 brings up its own link and resumes sending only then. That is now the dominant remaining stage on the FPGA side.
- **TX hold:**
  - V1 loses 0 FPGA→BF3 packets at 10 and 100 ms (V0 loses 332 and 545).
  - V-all loses 304–396 at 10 ms and exactly 317 at 100 ms. It releases the hold at the FPGA's link-up (~134 ms), before the BF3 is ready: the loss in each 10 ms run equals the packets sent before the BF3's first frame arrived. The 317 cap at 100 ms (also seen in V1 at 1000 ms) looks like a fixed queue limit.
- **V3b (CDR hold 300 ms):** 302 ms at 10 and 1000 ms, and 17 of 20 stuck at 100 ms. Holding the CDR wastes time and doesn't preserve useful state.
- **V2a (RX reset on restore):** fixes the stuck case but relocks in ~14 ms, slower than V2b and V3a.

### Checks
- Overflow = 0 in all groups except 1 run in V2a at 1000 ms, which is excluded (n=19).
- Host first-RX values earlier than `rx_status` (a counter-polling artifact, a few runs) are excluded from the "→ host" stage.
- Stuck runs are counted as CMAC RX resets after restore, excluding link-monitor (own) resets.

### How to reproduce
From testbed/scripts:
```
FPGA_PW=... ./exp2_batch.sh ../results/exp2
FPGA_PW=... VARIANT=Vall LM_ARGS="--wd-ms 10" ./exp_run.sh ../results/exp2/Vall 0x4B 20 10 100
python3 breakdown.py ../results
```

### Limitations
- The BF3's own link-up and RDMA port state were not measured directly; they are inferred from when its first frame arrives.
- V1 is missing 3 reps at 1000 ms, and V-all was not run at 1000 ms (the TX-hold wedge risk).
- One port, one peer.

## 12-04-26_exp2-breakdown
**Type:** analysis

### Summary
Per-stage recovery breakdown (stacked bars plus a table) comparing the default NIC (experiment 1 and V0) with every experiment 2 variant and V-all. Published as a private artifact: https://claude.ai/artifact/Pjf7AFrBw9EE8eJheAJ1Bd

### Goal
The final deliverable: time spent in each recovery stage, default NIC vs modified NIC.

### What was done
`scripts/breakdown.py` splits each run into consecutive stages:
1. wait for the BF3 signal, min(first FEC lock, 133 ms)
2. stuck until the CMAC watchdog
3. CDR hold (V3b only)
4. relock and align, up to `rx_status`
5. link up → host first packet

Per-stage medians are plotted, as in the proposal's Figure 1. The 133 ms BF3 estimate is the median first FEC lock of V2b and V3a. The script writes `results/breakdown.json` and `results/breakdown.md`. The page template `scripts/breakdown_page.html` is filled into `results/breakdown.html`.

### Results
- **Default NIC:** 156 ms (10 ms cut), 655 ms (100 ms cut, receiver usually stuck), 147 ms (1000 ms cut).
- **Best variants (V2b, V3a, V-all):** 134–135 ms at every dark time, of which 133 ms is waiting for the BF3.
- **Compared with commodity NICs:** they take ~1,450 ms (proposal Figure 1). The FPGA NIC has no AN/LT, link-up timers or firmware, so the next speedups must come from the BF3 side, or from the planned v3 (AN/LT) that adds those stages back for a like-for-like comparison.

### Checks
For bimodal groups (exp1 at 100 ms, 10 of 20 stuck), the stage medians don't sum to the median total. Use the table's stuck-run counts alongside the bars.

### How to reproduce
`python3 scripts/breakdown.py results`, then substitute `results/breakdown.json` for `__DATA__` in `scripts/breakdown_page.html`.

### Limitations
- The BF3 signal return is an estimate, not a measurement.
- Experiment 1's host first-RX was mostly unmeasured (n=8, 10 ms only).

### Next steps
- New MODE bit: release the TX hold on the peer's first frame (`rx_frame_seen`) instead of `rx_status`. This needs a rebuild and can go in with v3.
- Measure the BF3's own link-up and RDMA port timing.

## 12-04-26_figures
**Type:** analysis (presentation and poster figures)

### Summary
Added three figures in `testbed/figures/`, each as SVG plus a 2x PNG: a single-cut timeline (V0 vs V2b, 100 ms cut), a testbed diagram and an FPGA NIC architecture diagram. They are generated by `scripts/make_figures.py`.

### What was done
- **Timeline:** decoded from the recorded event traces of `results/exp2/V0/d100_r6.json` and `results/exp2/V2b/d100_r1.json`, the runs closest to each group's median link-up time.
  - **V0:** RX lost 1.1 ms after the cut. The receiver never locks after the BF3 returns (~133 ms, inferred). The CMAC watchdog resets RX at 652.8 ms (751.7 ms after the loss), and the link is up at 655.2.
  - **V2b:** 23 link-monitor RX resets, one every 10 ms. FEC lock at 133.1 and link up at 134.8. The BF3's first frame arrives at 192.9 and the host's first packet at 193.1.
- **Testbed and architecture diagrams:** drawn from PLAN.md, the link_monitor.sv header and the setup notes.

### How to reproduce
See `figures/README.md`.

### Limitations
- The BF3 signal time (133 ms) is an estimate.
- Both diagrams show only the parts relevant to the study (one port, no management network).

## 12-04-26_archive
**Type:** housekeeping

### Summary
Copied everything from max-dev-5 that `testbed/` was missing, so the folder alone covers the code, the data and the build provenance. Bitstreams stay on the shared storage and are identified by md5.

### What was done
- **`fpga/opennic_link_monitor.patch`:** `git diff 940907f` of the OpenNIC worktree on max-dev-5, including the uncommitted v2 edits (7 files, +1223/−27).
- **`fpga/builds/`:** build logs, utilization reports, the v2 timing-closure scripts and their logs, the timing summary of each routed report, and a README with bitstream paths and md5s.

### Checks
- The local `fpga/src`, `fpga/sim`, `build_lm.sh` and `program.tcl` are byte-identical to max-dev-5.
- `lm.py`, `udp_blast.py`, `seq_rx.py` and `cmac_poll.py` are identical to the copies on max-fpga1 and max-dev-4.
- The copied logs contain no license file contents, server addresses or passwords; they only name the license features.

### Limitations
- Bitstreams (~50 MB each), the full ~10 MB timing reports and the physopt checkpoint (134 MB) are not copied.

## 12-04-26_variant-reference
**Type:** reference

### Summary
What each tested version of the FPGA NIC contains: bitstream, MODE register value, which recovery mechanisms are on, and their parameters. Every value below is taken from the recorded results (`results/exp*/`), not from the plan.

### MODE bits (link monitor v2, register 0x008)

| Bit | Name | What it does in hardware |
|---|---|---|
| 0 | `hold_tx_during_cut` | TX gate blocks new packets from the host (between packets, never mid-frame) while the cut is active. |
| 1 | `hold_tx_until_rx_up` | Keeps that TX hold on after the cut ends, until the CMAC's `stat_rx_status` (link up) rises. |
| 2 | `cdr_hold_during_cut` | GT `RXCDRHOLD` while the cut is active. *Not used by any variant.* |
| 3 | `lpm_en` | GT receive equalizer in LPM mode instead of the stock DFE. lm.py pulses `rxdfelpmreset` (CMD bit 3) whenever this bit changes. |
| 4 | `rx_reset_on_restore` | One `gtwiz_reset_rx_datapath` pulse (1024 cycles) when the cut ends. |
| 5 | `cdr_hold_until_lock` | GT `RXCDRHOLD` from RX link loss (or cut start). Released on the first RS-FEC AM lock after the cut, or `CDR_HOLD_CYCLES` after the cut ends, whichever comes first. |
| 6 | `fast_watchdog` | While `rx_aligned` is low: `gtwiz_reset_rx_datapath` pulse `WD_CYCLES` after link loss, then again `WD_CYCLES` after each pulse ends. The CMAC IP's own watchdog waits ~750 ms. |

`WD_CYCLES` (0x034) and `CDR_HOLD_CYCLES` (0x030) only take effect when bit 6 or bit 5, respectively, is set. Some runs show leftover values from an earlier variant; these had no effect.

### Versions

| Version | Bitstream | MODE | Bit 0 TX hold in cut | Bit 1 TX hold until link up | Bit 3 LPM | Bit 4 RX reset at restore | Bit 5 CDR hold | Bit 6 fast watchdog | Parameters | Dark times (runs) |
|---|---|---|---|---|---|---|---|---|---|---|
| Exp 1 default | v1 (`0x4C4D0001`, md5 `b20cba95…`) | 0x00 | – | – | – | – | – | – | none (v1 has no bit 5/6) | 10, 100, 1000 ms (20 each) |
| V0 default | v2 (`0x4C4D0002`, md5 `7b891d3b…`) | 0x00 | – | – | – | – | – | – | none | 10, 100, 1000 ms (20 each) |
| V1 | v2 | 0x03 | ✓ | ✓ | – | – | – | – | none | 10, 100 ms (20 each), 1000 ms (17) |
| V2a | v2 | 0x10 | – | – | – | ✓ | – | – | none | 10, 100, 1000 ms (20 each) |
| V2b | v2 | 0x40 | – | – | – | – | – | ✓ | `WD_CYCLES` = 3,222,656 (10 ms) | 10, 100, 1000 ms (20 each) |
| V3a | v2 | 0x08 | – | – | ✓ | – | – | – | none | 10, 100, 1000 ms (20 each) |
| V3b | v2 | 0x20 | – | – | – | – | ✓ | – | `CDR_HOLD_CYCLES` = 96,679,688 (300 ms) | 10, 100, 1000 ms (20 each) |
| V-all | v2 | 0x4B | ✓ | ✓ | ✓ | – | – | ✓ | `WD_CYCLES` = 10 ms | 10, 100 ms (20 each) |

### Common to every version
- Stock OpenNIC datapath: QDMA, CMAC UltraScale+ 100G with RS-FEC, no auto-negotiation or link training, onic driver.
- The cut is a GT TX inhibit for an exact number of 322.27 MHz cycles. The link monitor timestamps 24 link-state signals at 3.1 ns.
- Port 0 ↔ BF3 port 0 over a 2 m passive copper DAC. The BF3 runs stock firmware, auto-negotiation on, RS-FEC.
- Traffic:
  - Exp 2: BF3→FPGA 100 kpps UDP, FPGA→BF3 2 kpps sequence-numbered UDP.
  - Exp 1: BF3→FPGA traffic only, no reverse stream, and the host's first packet was measured in only 8 runs.
- v1 differences from v2:
  - v1 lacks MODE bits 5–6 and `CDR_HOLD_CYCLES`/`WD_CYCLES`.
  - v1's `rx_frame_seen` could be set by a frame already in flight when the cut started. v2 fixes this; on v1, host polling stands in.

### What each version showed (100 ms cut, median link up)
- **Default (exp 1 / V0):** 423 / 655 ms. The receiver is stuck until the CMAC watchdog in 10 of 20 runs (exp 1) and 18 of 20 (V0).
- **V1:** 655 ms, no faster, but 0 FPGA→BF3 packets lost.
- **V2a:** 147 ms.
- **V2b:** 135 ms.
- **V3a:** 135 ms.
- **V3b:** 654 ms (17 of 20 stuck).
- **V-all:** 135 ms, but 317 packets lost, because the TX hold releases before the BF3 is ready.

Full per-stage numbers are in 12-04-26_exp2.

## 12-04-26_figures-vall
**Type:** analysis (figure update)

### Summary
In `figures/timeline_100ms`, the second row is now V-all, the version we present as our NIC (Max's choice), instead of V2b. The run shown is `results/exp2/Vall/d100_r17.json`, the one closest to V-all's median link-up time at 100 ms.

### Results (this run, ms after restore)
- 23 link-monitor RX resets, 10 ms apart.
- FEC lock at 133.1, link up at 134.8.
- TX held from cut start (−100.0) until link up (134.8). A new strip on the figure shows this.
- BF3's first frame at 180.6, host's first packet at 181.0.
- FPGA→BF3 packets lost in this run: 317. The hold releases about 46 ms before the BF3 sends its first frame, so the BF3 drops the released packets (see 12-04-26_exp2).

### How to reproduce
`python3 scripts/make_figures.py`, then render as in `figures/README.md`.

## 12-04-26_pre-cut-reset
**Type:** finding (data check), figure update

### Summary
While copying the timeline's input data into `figures/data/timeline_100ms/`, I found an unexplained link-monitor RX reset just before each cut, in the V3a and V-all runs only. It doesn't change any reported recovery time, but it is a possible confound for those two variants and should be explained before the V3a result is presented as caused by LPM alone.

### What was seen
- In 59/60 V3a runs and 39/40 V-all runs, the first logged entry (the flush snapshot, ~110 ms before restore, i.e. ~10 ms before the cut) shows:
  - `rx_reset_pulse` active
  - the link down
- `gt_rxresetdone` then falls, the receiver relocks, and `rx_status` is back up at about −107.7 ms, so the cut starts from a fully up link.
- 0 of 60 runs in V0, V2a, V2b and V3b show this; 0 of 58 in V1. V3a and V-all are the only variants with the LPM bit (MODE bit 3) set.
- In the RTL, event bit 21 is `rx_rst_cnt != 0`, which only `cmd_rx_reset` (CMD bit 2), `cut_restore && mode[4]` or `wd_fire` can set. None of these should fire for V3a (MODE 0x08) before a cut. lm.py sends only `CMD_FLUSH` (0x2) at that point; it sends `CMD_DFE_RESET` (0x8) only when the LPM bit changes, and then sleeps 0.5 s before the flush.

### Possible impact
- **Recovery times:** none directly. The cut always starts with the link up, and every stage is timed from restore.
- **Confound:** in these two variants, the receiver's equalizer and CDR start each cut ~8 ms after a fresh reset. Part of V3a's "no stuck runs" result could come from this, rather than from LPM alone. V2a and V2b, which have no pre-cut reset, also show no stuck runs, so the mechanism differs.

### Changes
- `figures/timeline_100ms`: the axis now starts at −105 ms instead of −120 ms, so neither row draws "link up" over time before the trace starts or during the blip.
- `figures/data/timeline_100ms/`: byte-identical copies of both runs, decoded event CSVs, the matching `results.jsonl` lines, the peer estimate, and a README. `make_figures.py` writes them on every run.
- `make_figures.py` now reads the 133 ms estimate from `results/breakdown.json` instead of a hard-coded value.

### Next steps
- Find the reset's source. For example: read the trace of one V3a run with lm.py's verbose decode, simulate MODE 0x08 with the testbench, and check whether MODE or CMD writes can glitch the CDC pulse for bit 2.
- If time allows, rerun V3a with the reset removed.
