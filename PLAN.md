# Implementation plan: link failure, NIC recovery, and RDMA recovery in the HPCC ns-3 simulator

## Status

Implemented and tested (steps 1-5, 7, and 8 below). Step 6, validation
against testbed data, is still open: the NIC timings in use are placeholders.
`README.md` section 8 has the run instructions.

Added on 2026-11-24 for the proposal's RDMA recovery: resident connections
(`RESIDENT_QP`), a connection setup cost (`RDMA_CONN_SETUP`), and two forms of
suspend/resume (`SUSPEND_MODE nic` for a per-QP suspend bit, `SUSPEND_MODE lib`
for a host library on a commodity NIC), and simulated connection management
(`RDMA_CM_SIM`: address resolution, handshake, and peer probe as messages,
with per-step host processing costs as inputs). See `LOG.md`, entry
`11-24-26_rdma_qp_resume`.

What was built differs from the plan below in these ways:

- **Two extra NIC states.** `TRANSCEIVER` precedes `PHY_LOCK`, matching the
  stages in Figure 1. `WAIT_PEER` holds an end that has finished until the
  other end has too, so a link comes up at both ends at the same moment.
  Without it, the faster end sends into a peer that is not ready and then
  waits out a full retransmission timeout.
- **How a surviving QP behaves across an outage.** A QP that had data
  outstanding when the link went down, or was given a message while it was
  down, sends nothing until its retransmission timer next expires with the
  link up. This is what produces the wait after link-up on NVIDIA-style NICs.
- **Connections on NICs that fail QPs on link down** are also set up after
  link-up for flows posted while the link was down, since no connection to the
  peer exists.
- **Connection rebuild uses an oracle.** It starts as soon as the link is up
  to the right peer and takes a fixed delay; failed connection attempts are
  not modelled.
- **Config key names** are `OCS_SWITCH_TIME_US` and `RDMA_RECONNECT_DELAY_US`,
  the per-host profile key is `NIC_PROFILE_HOST`, and the link-down policy is
  set in the NIC profile.
- **No per-QP event log file.** QP events go to the same file as link events.

## Goal

Model what happens at 2–4 RDMA hosts when an optical circuit is reconfigured (or
a link is cut and restored), at the level of detail in Figure 1 of the proposal:

1. **Link failure**: the circuit goes dark and later comes back, possibly to a
   different peer.
2. **NIC recovery**: the NIC's staged link bring-up (signal detect, PHY lock,
   auto-negotiation, link-training timeouts, firmware) before it declares the
   link usable.
3. **RDMA recovery**: retransmission timers, retry exhaustion, QP failure, and
   connection rebuild.

The first target is a **baseline** that reproduces the measured ~1.45 s recovery
of commodity NICs. The proposal's mechanisms (suspend/resume, per-peer link
state, fast relock) are then added as switchable modes on top of the same model,
so that every result is a baseline-versus-proposed comparison.

Out of scope: switches, PFC, multi-hop routing, and ML workload generation.
Congestion control stays in the code but is not exercised, since every link is
NIC to NIC.

## What the simulator does today

All paths are relative to `High-Precision-Congestion-Control/simulation/`.

| Area | Current behaviour | Where |
|---|---|---|
| Link down | `LINK_DOWN` schedules `TakeDownLink()`: marks the link down, recomputes routes, calls `TakeDown()` on both devices | `scratch/third.cc` |
| Device down | `TakeDown()` drops queued ACKs, calls the RDMA link-down callback, sets `m_linkUp = false`. Transmit and receive are both gated on `m_linkUp` | `src/point-to-point/model/qbb-net-device.cc` |
| Link up | Nothing. `m_linkUp` is set true once, when the device attaches to its channel | same |
| Host loses its only link | Crashes: `GetNicIdxOfQp()` asserts "We assume at least one NIC is alive" once the routing table is cleared | `src/point-to-point/model/rdma-hw.cc` |
| RDMA loss recovery | Receiver NACKs an out-of-order packet; sender rewinds `snd_nxt = snd_una` (go-back-N). No retransmission timer, no retry counter, no QP error state | `rdma-hw.cc`: `ReceiverCheckSeq`, `RecoverQueue` |
| RDMA on link down | `RdmaHw::SetLinkDown()` only prints a message | `rdma-hw.cc` |
| Receive check | `ReceiveUdp()` accepts any packet without checking it is addressed to this host | `rdma-hw.cc` |
| Channel | `QbbChannel` is a fixed two-ended wire; `TransmitStart()` is virtual | `src/point-to-point/model/qbb-channel.cc` |
| Workload | Each flow is one QP that sends `size` bytes once and is deleted on completion | `src/applications/model/rdma-client.cc` |

Two consequences drive the design:

- A packet lost at the tail of a burst is never retransmitted, because only a
  later packet can trigger a NACK. Any link cut can therefore hang a flow
  forever. A retransmission timer is required for correctness, not only for
  fidelity.
- The existing `TakeDownLink()` path is built around rerouting in a switched
  fabric. We do not extend it. The new model leaves routing tables untouched,
  which also avoids the assertion crash.

## Design

### Topology: one port per host, one OCS in the middle

Each host keeps a single `QbbNetDevice`, as a real NIC port would. All hosts
attach to one new channel object, `OcsChannel`, which stands in for the optical
circuit switch:

```
host 0 ──┐
host 1 ──┤  OcsChannel: port map {0↔1, 2↔3}, changed by scheduled events
host 2 ──┤
host 3 ──┘
```

- `OcsChannel` subclasses `QbbChannel` and overrides `TransmitStart()`. It holds
  a port-to-port map. A packet from port *i* is delivered to the mapped port
  after the propagation delay, or dropped if port *i* is dark.
- A reconfiguration removes the affected ports from the map, waits the OCS
  switching time (10–100 ms, configurable), then installs the new mapping.
- The channel tells each device when its received light appears or disappears
  (`SignalDetect` / `SignalLoss`). These two notifications are the only inputs
  to the NIC state machine.
- A plain cut-and-restore of the same link, as on the all-electrical testbed, is
  the special case where the new mapping equals the old one.

We chose this over a full mesh with one device per peer because it keeps one
link state per host, and because it reproduces a real failure mode for free:
a host that keeps sending to its old peer after a reconfiguration delivers those
packets to the new peer, which must discard them. `ReceiveUdp()` gets a
destination-address check for this.

### NIC link state machine

Added to `QbbNetDevice`. The existing `m_linkUp` flag stays as the gate on
transmit and receive, and is true only in the `UP` state.

```
            SignalLoss                    SignalDetect
   UP ──────────────────► FAULT_DETECT ─► DARK ─────────► PHY_LOCK
   ▲                                                         │
   │                                                         ▼
   └── FIRMWARE ◄── LINK_TRAINING ◄── AUTONEG (if enabled) ◄─┘
```

| State | Models | Initial duration |
|---|---|---|
| `FAULT_DETECT` | Time from loss of light until the NIC declares link down. The NIC still transmits into the dark fibre during this window | To be measured; small |
| `DARK` | Waiting for light. Lasts as long as the OCS takes | Set by the OCS |
| `PHY_LOCK` | Transceiver and receiver reacquire the signal | ~0.13 s (measured) |
| `AUTONEG` | Auto-negotiation; skipped when disabled | 0, or ~3.0 s (Opus, autoneg on) |
| `LINK_TRAINING` | IEEE 802.3 link-up timeouts | 2 × 500 ms |
| `FIRMWARE` | Opaque firmware delay before link-up is reported | Remainder of the measured total, per NIC |

Rules:

- Each stage is a timer. Losing the signal in any state cancels the timer and
  returns to `DARK`.
- Durations come from a **NIC profile** (ConnectX-7, BlueField-3, Thor2,
  ConnectX-6 Dx) selected per host in the config, each stage being a fixed value
  or a mean with jitter.
- On entering `DARK` the device runs today's `TakeDown()` cleanup and notifies
  `RdmaHw` (link down). On entering `UP` it notifies `RdmaHw` (link up) and
  restarts transmission.
- Every transition is written to a link-event log with a timestamp, so a run can
  be turned directly into a Figure 1 style stage breakdown.
- Simplification: each end runs its machine independently. In reality
  auto-negotiation and training need both ends to take part; coupling the two
  machines is a later refinement if the per-stage numbers do not match.

### RDMA recovery

Added to `RdmaHw` and `RdmaQueuePair`, following the InfiniBand requester rules.

**Retransmission timer and retry counter (per QP)**

- Armed whenever the QP has unacknowledged data; restarted when an ACK advances
  `snd_una`; cancelled when nothing is outstanding.
- On expiry: decrement the retry counter. If retries remain, rewind with the
  existing `RecoverQueue()` and trigger a transmit. If exhausted, move the QP to
  the error state.
- The timer runs and consumes retries even while the link is down. This is what
  produces the measured behaviour on NVIDIA NICs, where a connection survives
  the outage but then waits up to 0.5 s for the next timer expiry after the link
  returns.
- Config: `RDMA_TIMEOUT` (the 4.096 µs × 2^n encoding used by real NICs) and
  `RDMA_RETRY_CNT` (0–7). The retry counter resets on forward progress.

**QP states**

`ACTIVE`, `ERROR`, and (for the proposal) `SUSPENDED`. A QP in `ERROR` stops
sending and is reported in the output.

**Link-down policy (per NIC profile)**

- `keep`: QPs stay active and rely on the timer (NVIDIA behaviour).
- `error`: QPs go straight to `ERROR` when the NIC reports link down (the
  Broadcom Thor2 behaviour, where connections fail on every cut).

**Connection rebuild**

After `ERROR`, the application re-establishes the connection: wait for link up,
then a configurable reconnect delay standing in for connection setup, then a new
QP carrying the unfinished bytes. Whether the interrupted message restarts from
zero or from the last acknowledged byte is a config choice; restarting from zero
is the conservative default.

### The proposal's mechanisms, as modes

Each is a config switch, off in the baseline.

| Mode | Change |
|---|---|
| Schedule-driven suspend/resume (proposal a) | The reconfiguration schedule is given to the hosts. Shortly before a circuit goes dark, QPs on it move to `SUSPENDED`: they stop sending, and the retransmission timer and retry counter are frozen. On link up, QPs for the new peer resume immediately and retransmit from `snd_una` without waiting for a timer |
| Per-peer link state (proposal b) | The NIC keeps a cache keyed by peer. If the arriving peer is cached, `AUTONEG`, `LINK_TRAINING`, and `FIRMWARE` are skipped and the link is declared up at the end of `PHY_LOCK` |
| Fast relock (proposal c) | For a cached peer, `PHY_LOCK` uses a separate, shorter duration |

### Configuration and inputs

New keys in the existing config file, all optional so current configs still run:

- `OCS_ENABLE`, `OCS_SWITCH_TIME`, and `OCS_SCHEDULE_FILE`
- `NIC_PROFILE_FILE` and a per-host profile assignment
- `RDMA_TIMEOUT`, `RDMA_RETRY_CNT`, `RDMA_RECONNECT_DELAY`, `RDMA_RESTART_MODE`
- `SUSPEND_RESUME`, `PEER_LINK_CACHE`, `FAST_RELOCK`
- `LINK_EVENT_FILE`

The schedule file is a list of timed circuit sets, one per line:

```
<time_us>  <a>-<b> [<c>-<d> ...]
```

Ports not named in a line go dark. The existing flow file format is reused for
the workload. The topology file lists hosts only, with zero switches.

### Outputs

- **Link-event log**: one line per state transition (time, node, old state, new
  state, peer).
- **QP event log**: timer expiries, retries left, error transitions, suspends,
  resumes, reconnects.
- **Per-reconfiguration summary**: time from the OCS command to link up at each
  host, time to the first newly acknowledged byte (the "RDMA resumed" point in
  Figure 1), and bytes retransmitted.
- The existing flow-completion file, unchanged.

## Implementation steps

Each step ends with something runnable.

1. **Two-host baseline, no failure.** Topology with two hosts and no switch;
   confirm a flow completes at line rate. This checks the driver accepts a
   switchless topology and exposes any hard-coded assumptions in `third.cc`.
2. **`OcsChannel`.** Port map, dark-port drops, scheduled reconfiguration,
   signal notifications. Test: packets sent during a dark interval are counted
   as drops and nothing else changes.
3. **NIC state machine.** States, timers, profiles, link-event log, and the
   link-up path. Test: a cut and restore produces the expected transition times,
   and the device transmits again once `UP`.
4. **Retransmission timer and retry counter.** Test: a flow cut mid-transfer now
   completes after the link returns, where today it hangs; with a low retry
   count it ends in `ERROR` instead.
5. **Link-down policy and connection rebuild.** Test: the `error` policy fails
   the QP on every cut and the flow still completes through a rebuilt
   connection.
6. **Baseline validation.** Reproduce the top panel of Figure 1 for each NIC
   profile (see below).
7. **Proposal modes.** Suspend/resume, then per-peer link state, then fast
   relock, each compared against the validated baseline.
8. **Three and four hosts.** Circuit patterns that rotate peers, so the per-peer
   cache and the wrong-peer delivery path are exercised.

Steps 1–6 are the baseline model. Step 7 is where the research questions start.

## Validation

- **Regression**: with the new keys absent, the bundled example
  (`mix/config.txt`) must produce the same `fct.txt` as before the changes.
- **Stage breakdown**: for each commodity NIC profile, simulated per-stage times
  and total recovery (~1.45–1.50 s on the all-electrical testbed) match the
  testbed medians behind Figure 1.
- **RDMA behaviour**: with NVIDIA-style settings, connections survive a ~1.5 s
  outage and the wait after link-up falls between zero and one timer period;
  with the Thor2 profile, every cut fails the connection.
- **Sanity**: no packet is delivered while either end is not `UP`; every flow
  either completes or ends in a reported error, never a silent hang.

## Risks and open questions

- **Profile parameters we do not have yet.** `FAULT_DETECT` duration, the exact
  retransmission timeout each NIC actually uses, and the connection-rebuild time
  need to come from the testbed. Until then they are placeholders.
- **Firmware is a fitted residual.** The `FIRMWARE` stage is whatever time is
  left after the stages we can attribute, so the model reproduces it but does
  not explain it.
- **Sequence numbers are 32-bit** in the packet header and receive path, so a
  single flow must stay under 4 GB. Workloads use repeated smaller messages
  rather than one long flow.
- **Switchless topologies are untested** in this codebase. `third.cc` has
  host-specific assumptions (for example, a fixed interface index when
  assigning addresses) that step 1 is meant to flush out.
- **Workload shape.** One-shot flows are enough for recovery-time measurements.
  If we need repeating message exchanges tied to the circuit schedule, the
  client application needs a small extension.
