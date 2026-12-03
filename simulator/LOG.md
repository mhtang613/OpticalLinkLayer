# Experiment log

Newest entry last. Each entry records what was tested, the setup, the results,
and how to reproduce them.

---

## 11-24-26_initial

**Date:** 2026-11-24

**Summary:** First run of the OCS link-recovery model. With placeholder
ConnectX-7 style timings, a NIC moved to a new peer takes about 1.40 s to bring
its link back up, and RDMA takes a further 0.20 s to move data, for 1.61 s from
the OCS command to data flowing. All NIC timings are placeholders, so these
numbers show that the model works and reproduces the shape of Figure 1 in the
proposal. They are not measurements.

### What the experiment tests

How long each stage of recovery takes at the end hosts when an optical circuit
switch reconfigures, and whether the simulator model added on this date behaves
correctly. Three things are modelled:

1. **Link failure:** an OCS breaks circuits and establishes new ones after its
   switching time.
2. **NIC recovery:** each NIC goes through fault detection, transceiver
   reacquisition, PHY lock, auto-negotiation, IEEE 802.3 link-up timeouts, and
   a firmware delay before it reports link up.
3. **RDMA recovery:** connections either survive and wait for a retransmission
   timer, or fail and are rebuilt.

The main scenario (`swap_baseline`) is the one to read first. Seven further
scenarios exercise the other code paths, including the proposal's mechanisms.

### Setup

| Item | Value |
|---|---|
| Simulator | HPCC ns-3 simulator, commit `9f4be2a`, plus our uncommitted changes (see `PLAN.md`) |
| Topology | 4 hosts, one NIC port each, all attached to one OCS; no packet switches |
| Link rate and delay | 100 Gbps; 1 µs host to host |
| OCS switching time | 50 ms |
| Packet payload | 1000 bytes; window of one bandwidth-delay product (26 packets) |
| Congestion control | DCQCN (never triggered: there are no switches to mark packets) |
| RDMA retransmission timeout | 0.537 s (exponent 17), 7 retries |
| Connection rebuild time | 50 ms, where rebuild is enabled |
| NIC profile | `cx7` unless stated; ±3% uniform jitter on every stage |

NIC stage durations (`simulation/mix/ocs/nic_profiles.txt`):

| Stage | `cx7` | `thor2` | Source |
|---|---|---|---|
| Fault detect | 10 ms | 10 ms | Assumption |
| Transceiver | 60 ms | 60 ms | Assumption |
| PHY lock | 130 ms | 130 ms | Proposal (~0.13 s) |
| Auto-negotiation | off | off | |
| IEEE 802.3 link-up timeouts | 1000 ms | 1000 ms | Proposal (2 × 500 ms) |
| Firmware | 150 ms | 200 ms | Fitted to Figure 1 totals |
| Transceiver / PHY lock for a known peer (fast relock) | 5 ms / 5 ms | 5 ms / 5 ms | Assumption |
| RDMA connections on link down | survive | fail | Proposal |

### Main result: `swap_baseline`

Circuits start as 0–1 and 2–3. Each host sends 50 MB to its peer at t = 1.0 s;
these finish in 4.35 ms. At t = 1.1 s the OCS reconfigures to 0–2 and 1–3, so
all four NICs get a new peer. Each host is given a 50 MB message for its new
peer 0.1 ms after the command.

All times in milliseconds.

| Stage | NIC 0 | NIC 1 | NIC 2 | NIC 3 |
|---|---|---|---|---|
| New peer | NIC 2 | NIC 3 | NIC 0 | NIC 1 |
| Fault detect (signal lost, link still reported up) | 10.119 | 10.246 | 9.888 | 10.156 |
| Dark (link down, waiting for light) | 39.881 | 39.754 | 40.112 | 39.844 |
| Transceiver | 60.401 | 60.186 | 59.510 | 61.518 |
| NIC PHY lock | 131.314 | 129.089 | 126.926 | 129.940 |
| Auto-negotiation | 0 | 0 | 0 | 0 |
| IEEE 802.3 link-up timeouts | 989.552 | 1019.201 | 1009.420 | 1018.537 |
| NIC firmware | 151.361 | 146.488 | 149.749 | 151.623 |
| Waiting for the other end | 12.976 | 6.655 | 0 | 0 |
| **NIC recovery: signal lost → link up** | **1395.604** | **1411.619** | **1395.604** | **1411.619** |
| **RDMA recovery: link up → data acknowledged** | **215.111** | **199.096** | **215.111** | **199.096** |
| **Total: OCS command → data acknowledged** | **1610.715** | **1610.715** | **1610.715** | **1610.715** |
| Retransmission timer expiries | 3 | 3 | 3 | 3 |
| Connections failed | 0 | 0 | 0 | 0 |

Run totals: 8 of 8 flows completed; 104 packets sent into dark ports (one
window per NIC); no packets delivered to a wrong host; no connection failures.
The four post-reconfiguration flows each completed 1614.965 ms after being
posted, against 4.194 ms on an undisturbed link.

Observations:

- **The NIC dominates.** About 1.40 s of the 1.61 s is link bring-up, and
  1.0 s of that is the link-up timeouts.
- **Fault detect and dark sum to the OCS switching time** (50 ms). The NIC
  spends the first 10 ms of the outage still reporting link up.
- **RDMA recovery is a timer wait.** Each connection sent its first window
  into the dark fibre. It then did nothing until its retransmission timer
  expired with the link up, which was the third expiry (at 1.637 s and 2.174 s
  the link was still down).
- **The identical totals are an artefact.** All four messages were posted at
  the same instant, so all four timers expire together at 2710.713 ms. The
  RDMA wait depends on the phase of the timer relative to link-up and can be
  anywhere from 0 to 537 ms.
- **Link-up is simultaneous at both ends of a circuit.** The end that finishes
  first waits for the other, which is the "waiting for the other end" row.

### Other scenarios

`swap_*` use the reconfiguration above. `cut_*` cut circuit 0–1 at t = 1.002 s,
2 ms into a 200 MB transfer from host 0 to host 1, and restore it 300 ms later;
circuit 2–3 is untouched. Times are for the sending NIC.

| Scenario | Difference from baseline | NIC recovery | RDMA recovery | Total | Outcome |
|---|---|---|---|---|---|
| `swap_thor2` | Connections fail on link down and are rebuilt | 1445.5–1462.2 ms | 50.0 ms | 1495.5–1512.2 ms | 8 of 8 flows complete |
| `swap_stale` | One extra flow still addressed to an old peer | as baseline | as baseline | as baseline | 130 packets reach the wrong host and are discarded; that connection fails after 7 retries, 4.29 s after it was posted |
| `cut_keep` | Mid-transfer cut, connection survives | 1705.0 ms | 442.5 ms | 2147.5 ms | Flow completes in 2164.1 ms (16.8 ms undisturbed); 4 timer expiries |
| `cut_retry1` | Same cut, 1 retry allowed, rebuild sends only the unacknowledged bytes | 1705.0 ms | 50.0 ms | 1755.0 ms | Connection fails on the second expiry, is rebuilt, sends the remaining 175.9 MB |
| `cut_thor2` | Same cut, connections fail on link down | 1753.8 ms | 50.0 ms | 1803.8 ms | Connection rebuilt, whole 200 MB resent |
| `cut_proposed` | Same cut with suspend/resume, per-peer link state, fast relock | 360.1 ms | 0.002 ms | 360.1 ms | Flow completes in 376.8 ms; no packets lost, no timer expiries |
| `rotate_proposed` | Four reconfigurations with the proposal's mechanisms on | 1395.6–1411.6 ms on the first visit; 60.0–60.2 ms on later visits | 0.002 ms | same as NIC recovery | 20 of 20 flows complete; no packets lost |

Notes on these:

- In the `cut_*` scenarios, NIC recovery includes the 350 ms the circuit was
  absent (300 ms before the restore command plus 50 ms of OCS switching).
  `cut_proposed` is therefore 350 ms of outage plus about 10 ms of relock.
- In `cut_keep`, the undisturbed circuit 2–3 carried its 200 MB flow in
  16.6 ms, unaffected.
- The 60 ms in `rotate_proposed` is the 50 ms OCS time plus the two 5 ms
  fast-relock placeholders. It shows the mechanism works; it is not a
  prediction for real hardware.
- With suspend/resume on, RDMA recovery is one round trip (2 µs), because the
  connection resends from the first unacknowledged byte as soon as the link is
  up.

### Checks

- The simulator's original bundled example (`mix/config.txt`) gives the same
  flow completion times as before our changes: 35,669,855 ns and 36,685,006 ns.
- Every flow in every scenario either completed or was reported as failed;
  none hung.
- The ns-3 unit test suite was not rerun after the changes.

### How to reproduce

From the `OpticalLinkLayer/simulator` folder, with Docker running. Steps 1–3 of
`README.md` cover building the image and the simulator.

Run all eight scenarios and print their reports:

```sh
docker run --rm -v "$PWD/High-Precision-Congestion-Control":/hpcc hpcc-ns3 ./run_ocs_tests.sh
```

Run only the main scenario:

```sh
docker run --rm -v "$PWD/High-Precision-Congestion-Control":/hpcc hpcc-ns3 ./run_ocs_tests.sh swap_baseline
```

The script rebuilds the simulator if needed, runs each scenario, and writes
the outputs below. The runs are deterministic: repeating them gives the same
numbers.

Files, relative to `High-Precision-Congestion-Control/`:

| File | Contents |
|---|---|
| `simulation/mix/ocs/config_<scenario>.txt` | Scenario configuration |
| `simulation/mix/ocs/_common.txt` | Settings shared by every scenario |
| `simulation/mix/ocs/nic_profiles.txt` | NIC stage durations |
| `simulation/mix/ocs/schedule_*.txt` | Circuit schedules |
| `simulation/mix/ocs/flow_*.txt` | Flows |
| `simulation/mix/ocs/out/<scenario>_report.txt` | Per-stage table |
| `simulation/mix/ocs/out/<scenario>_events.txt` | Every OCS, NIC, and RDMA event, timestamped in ns |
| `simulation/mix/ocs/out/<scenario>_fct.txt` | Flow completion times |
| `simulation/mix/ocs/out/all_reports.txt` | All reports from the last full run |
| `analysis/ocs_recovery_report.py` | Turns an events file into the table (`--csv` for CSV) |

### Limitations

- **NIC timings are placeholders.** Fault detect, transceiver, the OCS
  switching time, the fast-relock values, the RDMA timeout setting, and the
  connection rebuild time are assumptions. The model has not been validated
  against the testbed.
- **Firmware delay is fitted, not explained.** It is whatever is left of
  Figure 1's totals after the other stages.
- **Connection rebuild is idealised.** It starts the moment the link is up to
  the right peer and takes a fixed time; failed attempts are not modelled.
- **Each end runs its bring-up independently**, then the two are aligned at
  the end. Real auto-negotiation and link training involve both ends
  throughout.
- **One timer phase.** The RDMA wait in `swap_baseline` reflects a single
  posting time. A sweep over posting times is needed to get its distribution.
- **The simulator changes are uncommitted** edits inside the
  `High-Precision-Congestion-Control` checkout.

---

## 11-24-26_test_rdma_simple

**Date:** 2026-11-24

**Summary:** Baseline for the RDMA recovery work: a there-and-back
reconfiguration (0–1, 2–3 → 0–2, 1–3 → 0–1, 2–3) with no proposal mechanisms
on. All 8 flows complete. The four transfers cut by the first reconfiguration
wait 3.76 s for their original peer to return and survive with zero retries
left: one more timer expiry would have failed them. While away, each also
resends one window to the wrong host. No simulator code changed since
`11-24-26_initial`; only the scenario is new. NIC timings are still
placeholders.

### What the experiment tests

What standard RDMA loss recovery (retransmission timer and retry counter only)
does when a NIC is moved to another peer and later moved back. It is the
reference that the proposal's RDMA mechanisms will be compared against.

### Setup

Same as `11-24-26_initial` (simulator commit `9f4be2a` plus our uncommitted
changes, 4 hosts on one OCS, 100 Gbps, 50 ms OCS switching time, `cx7`
profile, RDMA timeout 0.537 s with 7 retries, suspend/resume, per-peer link
state, and fast relock all off), except:

| Item | Value |
|---|---|
| Circuits | 0–1, 2–3 at start; 0–2, 1–3 at t = 1.100 s; 0–1, 2–3 again at t = 3.000 s |
| "Original-peer" flows | Each host sends 200 MB to its original peer at t = 1.098 s, so the first reconfiguration cuts them 2 ms into a 16.8 ms transfer |
| "New-peer" flows | Each host is given 200 MB for its new peer at t = 1.1001 s |

### Main result

All times in milliseconds. Ranges are across the four NICs.

| | Reconfiguration 1 (to 0–2, 1–3) | Reconfiguration 2 (back to 0–1, 2–3) |
|---|---|---|
| NIC recovery: signal lost → link up | 1395.604–1411.619 | 1373.521–1407.664 |
| RDMA recovery: link up → data acknowledged | 199.096–215.111 | 450.436–484.578 |
| Total: OCS command → data acknowledged | 1610.715 | 1858.099 |
| Flows that resume | new-peer flows | original-peer flows |

| Flow | Completion time | Undisturbed | Timer expiries | Retries left at the end |
|---|---|---|---|---|
| New-peer (4 flows) | 1628.015 | 16.770 | 3 | 4 |
| Original-peer (4 flows) | 3775.501 | 16.770 | 7 | 0 |

Run totals: 8 of 8 flows completed; no connection failures; 108 packets sent
into dark ports; 100 packets lost in flight when circuits broke; 104 packets
delivered to a wrong host and discarded.

Observations:

- **The original-peer connections survive by one expiry.** Their timers
  expire at 1.637, 2.174, 2.711, 3.247, 3.784, 4.321, and 4.858 s. The link
  to the original peer is back at 4.374 s (host 0), so the seventh expiry is
  the first that can succeed, and it uses the last retry. A slightly longer
  stay with the other peer, or a smaller retry count, fails them.
- **RDMA recovery is longer on the way back** (0.45–0.48 s against 0.20–0.22
  s) only because of where link-up falls in the timer period. Both are the
  same mechanism.
- **Data goes to the wrong host.** At 2.711 s the link is up, but to the new
  peer. Each original-peer connection resends one window (26 packets, 104 in
  total), which the new peer discards by destination address.
- **Totals are identical across NICs** for the same reason as in
  `11-24-26_initial`: all flows of a kind are posted at the same instant.

### Checks

- Every flow completed; none hung or was abandoned.
- Reconfiguration 1 stage times are identical to `swap_baseline` in
  `11-24-26_initial`, as expected for the same seed and schedule up to that
  point.
- Not checked: the ns-3 unit test suite, and the bundled example (no code
  changed).

### How to reproduce

From the `OpticalLinkLayer/simulator` folder, with Docker running and the simulator
built (steps 1–3 of `README.md`):

```sh
docker run --rm -v "$PWD/High-Precision-Congestion-Control":/hpcc hpcc-ns3 ./run_ocs_tests.sh test_rdma_simple
```

The run is deterministic. Files, relative to
`High-Precision-Congestion-Control/simulation/mix/ocs/`:

| File | Contents |
|---|---|
| `config_test_rdma_simple.txt` | Scenario configuration |
| `schedule_test_rdma_simple.txt` | Circuit schedule |
| `flow_test_rdma_simple.txt` | Flows |
| `out/test_rdma_simple_report.txt` | Per-stage table for both reconfigurations |
| `out/test_rdma_simple_events.txt` | Every OCS, NIC, and RDMA event |
| `out/test_rdma_simple_fct.txt` | Flow completion times |

### Limitations

- All limitations of `11-24-26_initial` apply; NIC timings are placeholders.
- **One timer phase and one dwell time.** Whether the original-peer
  connections survive depends on the 1.9 s spent with the other peer and on
  when the flows were posted. Neither was varied.
- **The report's expiry row for reconfiguration 1 reads 6 per NIC** because it
  adds the expiries of both connections on that NIC (3 each) in that period.

---

## 11-24-26_rdma_qp_resume

**Date:** 2026-11-24

**Summary:** The proposal's RDMA recovery (suspend a connection before its
circuit is torn down, keep it, resume it when the circuit returns) run on the
there-and-back test, now with connection setup simulated as a message
exchange and not a fixed wait. Moving to new peers needs a new connection:
RDMA recovery is 1.93–1.95 ms after link-up, with or without the mechanism.
Returning to the original peers resumes the suspended connections in
0.024 ms, against 450–485 ms without the mechanism. The cut transfers finish
in 3.29–3.33 s instead of 3.78 s and use none of their retry budget. The
1.93 ms is built from per-step processing costs that are placeholders taken
or derived from one paper (see "Placeholder times"); NIC link bring-up (about
1.4 s per reconfiguration) is untouched and also uses placeholders. This
entry replaces an earlier one of the same name that used a fixed 50 ms
connection setup.

### What the experiment tests

Whether a connection suspended before a reconfiguration can be resumed
quickly when its circuit comes back, compared with standard RDMA recovery.

- Circuits start as 0–1 and 2–3. Each host has a connection to its peer and
  is sending on it.
- Reconfiguration 1 moves to 0–2 and 1–3. No connection to the new peer
  exists, so one has to be set up once the link is up. This is expected to
  cost a normal connection setup in every scenario.
- Reconfiguration 2 returns to 0–1 and 2–3. With the mechanism, the original
  connections were suspended and are resumed. Without it, they recover by
  retransmission timer.

### Setup

Topology, link rate, OCS switching time (50 ms), NIC profile (`cx7`), RDMA
timeout (0.537 s, 7 retries), schedule, and flows are those of
`11-24-26_test_rdma_simple`: reconfigurations at 1.100 s and 3.000 s;
original-peer flows of 200 MB posted at 1.098 s (cut 2 ms in); new-peer flows
of 200 MB posted at 1.1001 s. Per-peer link state and fast relock are off.
Simulator: commit `9f4be2a` plus our uncommitted changes, which now include
the simulated connection management described below.

| Scenario | Suspend/resume |
|---|---|
| `test_rdma_resume_none` | Off: standard RDMA recovery (reference) |
| `test_rdma_resume_nic` | Per-QP suspend bit in the NIC: holds the send queue at once and masks the retry timer |
| `test_rdma_resume_lib` | Host library on a commodity NIC: hands the NIC 1 MB at a time and stops handing over more when suspended; the NIC's retry timer is not masked |

Common to all three: connections to the initial peers exist at the start; a
connection, once made, is kept.

### What is simulated and what is an input

Simulated as packets over the circuit (they take the link's time and are lost
if the circuit is dark or leads to another host), with their protocol timers
and retries:

- **Address resolution:** ARP request and reply. The neighbour entry is
  dropped when the link goes down, as Linux does.
- **Connection handshake:** request, reply, ready-to-use. The server creates
  its queue pair on the request; a data packet arriving before that would be
  discarded (none was).
- **Peer probe (suspend scenarios):** at link-up the host asks who is at the
  other end and waits for the answer before resuming or connecting. The
  earlier version read this from the simulator.
- **Data, acknowledgements, retransmission timer, retry counter:** as before.

Delivered after a delay, not as a packet: the controller's notice of a
reconfiguration, because the simulated hosts have no management network.

Inputs: the processing time of each step inside a host. The simulator has no
model of host software or NIC firmware. These are listed next.

### Placeholder times

Every time below is an input, not a result. None was measured on our testbed.

| Step | Value | Where it is charged | Source |
|---|---|---|---|
| Create a queue pair | 413 µs | Client and server, once each per connection | KRCore (USENIX ATC 2022), §2.3.1: "87% of the create_qp time (361μs vs. 413μs) is waiting for the RNIC to create the hardware queues", on a ConnectX-4. Reading 413 µs as the total is our interpretation; the paper does not label the two numbers. |
| One queue pair state transition (to INIT, RTR, or RTS) | 130 µs | Six times per connection: three on each side | Derived, not published. KRCore §5.1 gives 2 ms per connection for kernel-space setup (LITE). 2000 − 2 × 413 (creates) − 377 (handshake, below) = 797 µs, divided by six transitions. |
| Handle one connection-manager message (request, reply) | 125 µs | Server on the request, client on the reply | Derived. KRCore §2.3.1: the handshake is "only 2.4% of the total time" of 15.7 ms, which is 377 µs; divided by the three handshake messages. KRCore's handshake used RDMA datagrams, not the kernel connection manager, so this may be low. The ready-to-use message is not charged because the client sends data without waiting for it. |
| Client-side local steps (create the connection id, bind, resolve the route) | 50 µs | Client, once per connection | Assumption. No published value found. `cmtime` in rdma-core measures these steps and can supply them from the testbed. |
| Handle one ARP packet | 10 µs | Each request and reply received | Assumption. No published ARP figure found. Red Hat Research reports under 10 µs average wait in the Linux receive stack at one connection; a TU Munich study reports a 47 µs median for an application path. |
| Handle one peer probe or reply | 10 µs | Each probe and reply received | Assumption, same basis as ARP. |
| Controller notice delivery | 80 µs | From the controller sending the notice to the host acting on it | A latency paper hosted at Berkeley (link below) is quoted in search results as measuring 80 µs for a 16-byte RPC over kernel TCP on 10 Gb Ethernet. We did not open the paper to check the quote. That figure is a round trip, so it is conservative for a one-way notice. |
| Memory registration, driver and protection-domain setup | 0 | Not charged | KRCore §2.3.1 footnote 2 puts these in a one-time "Init" stage of its 15.7 ms. We assume a running application did them once and reuses them for every connection. |
| NIC link bring-up stages, OCS switching time | see `11-24-26_initial` | | Unchanged placeholders. |

With these values a connection setup comes to 1.930 ms, close to KRCore's
2 ms for kernel-space setup. That agreement is by construction, since two of
the values were derived from it.

Protocol and agent settings. These are configuration, as on a real system,
and the waits they cause are simulated:

| Setting | Value | Source |
|---|---|---|
| ARP retransmission interval, requests before failure | 1000 ms, 3 | Linux defaults, `arp(7)`: `retrans_time_ms` "Defaults to 1000 milliseconds", `mcast_solicit` "Defaults to 3" |
| Neighbour entries dropped on link down | yes | Linux `net/core/neighbour.c`, `neigh_carrier_down()` |
| Connection request timeout, retries | 4608 ms, 15 | Linux `drivers/infiniband/core/cma.c`: `CMA_CM_RESPONSE_TIMEOUT 20`, `CMA_MAX_CM_RETRIES 15`, `CMA_IBOE_PACKET_LIFETIME 16`; `cm.c` converts with `1 << max(iba_time - 8, 0)` ms, giving 4096 + 2 × 256. The line combining them was not read verbatim. |
| RDMA retransmission timeout, retries | 0.537 s (exponent 17), 7 | Our choice, unchanged |
| Notice sent before a reconfiguration | 200 µs | Our choice |
| Probe repeated if unanswered | 1 ms | Our choice |
| Host library keeps handed to the NIC | 1 MB | Our choice |

Sources:
- KRCore: https://ar5iv.labs.arxiv.org/html/2201.11578
- `arp(7)`: https://man7.org/linux/man-pages/man7/arp.7.html
- Linux `cma.c`: https://raw.githubusercontent.com/torvalds/linux/master/drivers/infiniband/core/cma.c
- Linux `cm.c`: https://raw.githubusercontent.com/torvalds/linux/master/drivers/infiniband/core/cm.c
- Linux `neighbour.c`: https://raw.githubusercontent.com/torvalds/linux/master/net/core/neighbour.c
- `cmtime(1)`: https://man7.org/linux/man-pages/man1/cmtime.1.html
- Red Hat Research, end-host stack latency: https://research.redhat.com/blog/article/monitoring-latency-within-the-end-host-network-stack/
- TU Munich latency study: https://www.net.in.tum.de/fileadmin/bibtex/publications/papers/gallenmueller_jnsm2022.pdf
- Latency paper (80 µs RPC): https://people.eecs.berkeley.edu/~sylvia/cs268-2016/papers/latency.pdf

### Main result

All times in milliseconds. Ranges are across the four NICs. An undisturbed
200 MB flow takes 16.770 ms.

| | `none` (no suspend) | `nic` | `lib` |
|---|---|---|---|
| **Reconfiguration 1 (to new peers)** | | | |
| NIC recovery: signal lost → link up | 1395.604–1411.619 | 1395.604–1411.619 | 1395.604–1411.619 |
| RDMA recovery: link up → data acknowledged | 1.932 | 1.954 | 1.954 |
| of which connection setup | 1.930 | 1.930 | 1.930 |
| Total: OCS command → data acknowledged | 1397.536–1413.552 | 1397.558–1413.574 | 1397.558–1413.574 |
| **Reconfiguration 2 (back to original peers)** | | | |
| NIC recovery: signal lost → link up | 1373.521–1407.664 | 1373.521–1407.664 | 1373.521–1407.664 |
| RDMA recovery: link up → data acknowledged | 450.436–484.578 | 0.024 | 0.024 |
| Total: OCS command → data acknowledged | 1858.099 | 1373.545–1407.688 | 1373.545–1407.688 |
| **Flows** | | | |
| New-peer flow completion | 1414.836–1430.851 | 1414.858–1430.873 | 1414.858–1430.873 |
| Original-peer flow completion | 3775.501 | 3291.065–3325.207 | 3290.980–3325.123 |
| Timer expiries per original-peer flow | 7 (0 retries left) | 0 | 0 |
| Packets lost | 108 | 0 | 0 |
| Packets delivered to a wrong host | 104 | 0 | 0 |

All 8 flows complete in every scenario and no connection fails.

Where the 1.954 ms of reconfiguration 1 goes (host 0, `nic`; times in µs
after link-up; "wire" is simulated, the rest are the inputs above):

| Step | Duration | Ends at |
|---|---|---|
| Peer probe: probe, reply, 10 µs handling at each end, wire | 22.016 | 22.016 |
| Local connection-manager steps | 50.000 | 72.016 |
| Address resolution: ARP request, reply, 10 µs handling at each end, wire | 22.016 | 94.032 |
| Client creates its queue pair and takes it to INIT (413 + 130) | 543.000 | 637.032 |
| Request on the wire | 1.008 | 638.040 |
| Server handles the request, creates its queue pair, three transitions (125 + 413 + 390) | 928.000 | 1566.040 |
| Reply on the wire | 1.008 | 1567.048 |
| Client handles the reply, two transitions (125 + 260); sends ready-to-use | 385.000 | 1952.048 |
| First data packet out and acknowledged | 2.174 | 1954.222 |

Reconfiguration 2 in the suspend scenarios is the peer probe (22.016 µs) plus
the first data packet and its acknowledgement (2.166 µs): 24.182 µs.

Where the saving on reconfiguration 2 comes from (host 0's connection to
host 1; in both runs the link to host 1 comes back up at 4373.521 ms).

A connection with unacknowledged data resends only when the receiver tells it
something (an acknowledgement, or a reply saying a packet was skipped) or when
its retransmission timer expires. After the cut neither side has anything to
say: the sender's in-flight packets were lost and its window is full. Standard
RDMA does not tell a connection about link state, so link-up is not an event
it reacts to. The timer is the only thing that can restart it.

Without suspend (`none`), 484.578 ms. The timer (536.871 ms period) has been
running since the last packet went out at about 1.100 s:

| Time after link-up | Step |
|---|---|
| −52.296 ms | Sixth timer expiry (at 4321.225 ms). The link is still down, so the resend is lost and a retry is spent (1 left). The timer restarts. |
| 0 | Link comes up to host 1. The connection is not told and does nothing. |
| 0 to 484.575 ms | Idle wait for the timer: the rest of the period, 536.871 − 52.296. |
| 484.575 ms | Seventh timer expiry (at 4858.096 ms, 0 retries left). The connection goes back to its oldest unacknowledged byte and resends. |
| 484.578 ms | First data packet reaches host 1 and its acknowledgement returns. |

Hosts 2 and 3 get their link 34 ms later and wait 450.436 ms; the timer fires
at the same instant on all four hosts.

With suspend (`nic`), 0.024 ms. The connection was suspended 120 µs before the
first teardown, which stopped its timer and left nothing in flight. The host
agent watches the link and restarts the connection itself:

| Time after link-up | Step |
|---|---|
| 0 | Link comes up. The host sends a probe asking who is at the other end. |
| 11.008 µs | Host 1 has received the probe (1 µs on the wire), handled it (10 µs, an input), and sends its reply. |
| 22.016 µs | Host 0 has received and handled the reply. The peer is confirmed as host 1 and the suspended connection is resumed from its oldest unacknowledged byte. |
| 24.182 µs | First data packet reaches host 1 and its acknowledgement returns (2.166 µs). |

| Component | Without suspend | With suspend |
|---|---|---|
| Waiting for something to restart the connection | 484.575 ms (timer) | 0 (link-up event) |
| Confirming the peer | none | 0.022 ms |
| First data packet and acknowledgement | 0.003 ms | 0.002 ms |
| **Total** | **484.578 ms** | **0.024 ms** |

- The whole saving is the idle wait for the timer.
- That wait is not a fixed cost. The timer and the NIC run on separate
  schedules, so the wait is wherever link-up falls in the 536.871 ms period:
  anywhere from 0 to 537 ms. Here link-up came 52 ms after an expiry, close
  to the worst case.
- The timer wait is simulated. Of the 22 µs probe, 20 µs is the two assumed
  10 µs handling costs and 2 µs is wire time.

Observations:

- **Reconfiguration 1 costs a connection setup either way.** There is no
  connection to resume. The suspend scenarios are 22 µs slower than the
  reference because they probe for the peer first.
- **Reconfiguration 2 is where the mechanism pays.** The suspended connection
  is resumed as soon as the probe confirms the original peer. Without the
  mechanism the connection waits for its retransmission timer, here its
  seventh and last expiry.
- **Setting up a connection is about 80 times slower than resuming one**
  (1.954 ms against 0.024 ms), but both are small next to the timer wait
  (450–485 ms) and the NIC bring-up (about 1400 ms).
- **Suspended connections use no retries and lose nothing.** Without the
  mechanism each cut connection loses a window when the circuit breaks, and
  at 2.711 s resends a window to the other peer, which discards it.
- **The notice arrives in time.** Sent 200 µs ahead and delivered after
  80 µs, it leaves 120 µs. The host library needs about 80 µs of that to
  drain the 976 kB it had handed to the NIC.
- **The handshake is dominated by host processing.** Of the 1930 µs setup,
  about 24 µs is messages on the wire and ARP handling; the rest is queue
  pair creation, state transitions, and message handling, all inputs.
- **Both directions connect at once.** Each host is client for its own
  connection and server for its peer's, and the two handshakes overlap
  without interfering.

### How NIC resume and library resume work

This section follows host 0's connection to host 1 through both
reconfigurations in `test_rdma_resume_nic` (`SUSPEND_MODE nic`) and
`test_rdma_resume_lib` (`SUSPEND_MODE lib`). Times are from
`out/test_rdma_resume_{nic,lib}_events.txt`. File paths are relative to
`High-Precision-Congestion-Control/simulation/src/point-to-point/model/`,
and line numbers are as of this entry.

The two forms share the notice, the probe and the reachability check. They
differ in what "suspend" and "resume" do to the QP (queue pair).

#### Shared steps

1. **The controller sends a notice before teardown.** `OcsChannel` schedules
   `Notice` at `SUSPEND_GUARD_US` (200 µs) before each reconfiguration
   (`ocs-channel.cc:101-104`). `Notice` calls `QbbNetDevice::ReconfigNotice`
   on every port whose peer is about to change (`ocs-channel.cc:108-115`).
   That call reaches `RdmaHw::ReconfigNotice` through a callback
   (`qbb-net-device.cc:591`, registered at `rdma-hw.cc:226`).
2. **The notice takes time to reach the host.** `RdmaHw::ReconfigNotice`
   waits `MGMT_DELAY_US` (80 µs, a placeholder) before calling
   `DoReconfigNotice` (`rdma-hw.cc:707-714`). It arrives at 1099.880 ms,
   120 µs before teardown at 1100.000 ms.
3. **Every active QP on that NIC is suspended or held.** `DoReconfigNotice`
   (`rdma-hw.cc:716-730`) calls `SuspendQp` in `nic` mode and `LibHold` in
   `lib` mode.
4. **Link down clears the confirmed peer.** `SetLinkDown`
   (`rdma-hw.cc:621-664`) sets `m_confirmedPeer = 0` and cancels any probe
   retry.
5. **A peer counts as reachable only once a probe confirms it.** With
   `PEER_PROBE 1`, `IsReachable` (`rdma-hw.cc:750-754`) returns true only if
   the link is up and `m_confirmedPeer` is that peer.
6. **Link up sends a probe and waits for the reply.** `SetLinkUp`
   (`rdma-hw.cc:667-681`) records the link-up time in `m_awaitResume`, calls
   `SendProbe` and returns without touching any QP. `SendProbe`
   (`rdma-hw.cc:1692`) broadcasts a PROBE control packet and repeats it
   every `PROBE_RETRY_US` (1 ms) until a reply arrives.
7. **The far host answers.** `ReceiveCtrl` (`rdma-hw.cc:1611-1624`) charges
   `PROBE_PROC_US` (10 µs) before handling the packet. `CtrlArrived` then
   sends PROBE_REPLY. In both runs it leaves host 1 at +11.008 µs after
   link-up.
8. **The reply confirms the peer and triggers the resume.** At host 0,
   `ReceiveCtrl` charges another 10 µs. `CtrlArrived` (`rdma-hw.cc:1679-1688`)
   then sets `m_confirmedPeer`, cancels the probe retry and calls
   `AfterLinkUp`. This happens at +22.016 µs.
9. **`AfterLinkUp` resumes reachable QPs and suspends the rest.**
   `AfterLinkUp` (`rdma-hw.cc:683-705`) loops over the NIC's QPs:
   - a QP to the confirmed peer is resumed (`ResumeQp`) or released
     (`LibRelease`);
   - a QP to any other peer is suspended or held;
   - finally `TryPendingConns` starts connections that do not exist yet.

   At reconfiguration 1 the new peer is host 2, so the QP to host 1 stays
   suspended and a new connection to host 2 is set up. At reconfiguration 2
   the new peer is host 1 again, so the QP to host 1 is resumed.
10. **The measurement ends at the first acknowledgement.** When an
    acknowledgement makes progress and the NIC has a link-up time recorded,
    the ack handler logs `RESUMED ... after_link_up_ns=`
    (`rdma-hw.cc:497-499`). Both runs log 24182 ns.

#### NIC suspend bit (`SUSPEND_MODE nic`)

This mode models the per-QP suspend bit the proposal asks a
reconfiguration-aware NIC to expose. The bit is the QP's state field
(`m_state`, which can be `QP_ACTIVE`, `QP_SUSPENDED` or `QP_ERROR`,
`rdma-queue-pair.h:36-37`). No separate flag is needed.

**Suspend: `SuspendQp` (`rdma-hw.cc:818-822`).** It does two things:

- sets `m_state = QP_SUSPENDED`;
- cancels the retransmission timer (`Simulator::Cancel(qp->m_retxEvent)`),
  which freezes the retry counter.

**While suspended:**

- **The send queue is held, even for data already posted.** The NIC picks a
  QP to send from only if `IsSendable()` is true
  (`qbb-net-device.cc:107`). `IsSendable()` requires `QP_ACTIVE`
  (`rdma-queue-pair.h:47`). Suspended QPs are also skipped when the NIC
  works out when to wake up next (`qbb-net-device.cc:298`).
- **The timer is masked.** There is no timer event, so the QP uses none of
  its 7 retries however long it waits. `RetxTimerFired` also returns
  straight away for any QP that is not active (`rdma-hw.cc:781`).
- **Link down does nothing to it.** The link-down handler acts only on
  active QPs (`rdma-hw.cc:650-652`). A suspended QP is therefore not marked
  as having lost packets (`m_blackholed`), and no timer is started.
- **No notice still works.** If the link goes down without a notice, the
  same lines suspend the QP at link down. Anything it had in flight is lost,
  and resume resends it.

**Resume: `ResumeQp` (`rdma-hw.cc:824-831`).**

1. Sets `m_state = QP_ACTIVE` and clears `m_blackholed`.
2. Calls `RecoverQueue` (`rdma-hw.cc:596-598`), which sets
   `snd_nxt = snd_una`. This is go-back-N: the QP resends from the oldest
   unacknowledged byte, whether or not anything was lost.
3. Sets `m_nextAvail = now` and calls `TriggerTransmit` so the NIC sends at
   once.
4. The first packet sent re-arms the retransmission timer in `PktSent`
   (`rdma-hw.cc:1028-1036`).

**Timeline in `test_rdma_resume_nic`:**

| Time (ms) | Event |
|---|---|
| 1098.000 | The QP to host 1 is created with a circuit to host 1 and starts sending. |
| 1099.880 | Notice arrives. `QP_SUSPEND reason=reconfig_notice`: sending stops at once and the timer is cancelled. |
| 1110.119 | Link down. The QP is already suspended, so nothing changes. |
| 2495.626 | Host 2 is confirmed. `AfterLinkUp` leaves the QP to host 1 suspended, since host 1 is not reachable. |
| 2999.880 | Notice for reconfiguration 2. No QP on host 0 is active, so nothing happens. |
| 4373.521 | Link up to host 1. Probe sent. |
| 4373.543 | Host 1 confirmed. `QP_RESUME`: go back to the oldest unacknowledged byte and send. |
| 4373.545 | First acknowledgement, 24.182 µs after link-up. |
| 4389.065 | Flow done: 0 timeouts, 0 reconnects. |

#### Host library (`SUSPEND_MODE lib`)

This mode models a library on a commodity NIC. The NIC cannot be paused and
its timer cannot be masked. Once work is posted to the NIC, the NIC owns it.
The only control the library has is how much it has posted. The model adds
three QP fields for this (`rdma-queue-pair.h:48-53`):

| Field | Meaning |
|---|---|
| `m_usePostLimit` | The QP is driven by the library. Set only in `lib` mode, so other modes behave as before. |
| `m_postLimit` | Byte offset up to which the library has posted the message. The NIC cannot send beyond it. |
| `m_libHeld` | The library is holding the QP and will not raise `m_postLimit`. |

The QP's state stays `QP_ACTIVE` throughout. A held QP is still sendable as
far as the NIC is concerned.

**The NIC sees only what has been posted.** `GetBytesLeft()`
(`rdma-queue-pair.cc:101-106`) counts up to `m_postLimit`, not to the end of
the message. The NIC's scheduler (`qbb-net-device.cc:107`) and packet
builder (`GetNxtPacket`, `rdma-hw.cc:992`) both use it.

**QP created (`rdma-hw.cc:305-311`).** The post limit is switched on:

- if the peer is reachable, the library posts the first `SUSPEND_LIB_CHUNK`
  (1 MB);
- if not, the QP starts out held.

**Steady sending (`rdma-hw.cc:491-496`).** On every acknowledgement that
makes progress, the ack handler raises the limit to `snd_una + 1 MB`, unless
the QP is held. The NIC therefore never has more than 1 MB of this QP
beyond the oldest unacknowledged byte. If the NIC had run out of posted
data, the handler restarts it.

**Hold: `LibHold` (`rdma-hw.cc:833-838`).** It only sets `m_libHeld = true`.
The NIC keeps sending what was already posted, and its retransmission timer
keeps running. The log records how much was exposed. At 1099.880 ms that was
`unacked=24000 posted_unsent=976000`: 24 kB in flight and 976 kB posted but
not yet sent.

**Drain.** The NIC sends the remaining 976 kB, and the acknowledgements come
back. Because the QP is held, the ack handler does not post more.

**Link down (`rdma-hw.cc:646-649`).** There are three cases:

- **Not yet held** (no notice): the QP is held now.
- **Held and fully drained** (`snd_nxt == snd_una` and
  `GetBytesLeft() == 0`): the handler skips the QP. The NIC has nothing of
  this QP's to lose, so the QP is not marked as having lost packets and no
  timer is started. This was the case in this run: the drain finished
  inside the 120 µs before teardown.
- **Otherwise:** the QP falls through to the standard path
  (`rdma-hw.cc:656-663`). It is marked `m_blackholed` and its retransmission
  timer is armed, exactly as without the mechanism.

**Release: `LibRelease` (`rdma-hw.cc:840-850`).** Called from `AfterLinkUp`
once the original peer is confirmed:

1. Clears `m_libHeld` and raises the post limit to at least
   `snd_una + 1 MB`.
2. **If the QP lost nothing** (`m_blackholed` false): sets
   `m_nextAvail = now` and calls `TriggerTransmit`, so sending resumes at
   once. No go-back is needed, because everything sent was acknowledged.
3. **If the QP lost packets**: logs `waits_for_timer=1` and does nothing
   more. The library cannot make the NIC retransmit. Recovery happens only
   when the NIC's timer expires (`RetxTimerFired`, `rdma-hw.cc:780-815`).
   That handler goes back to the oldest unacknowledged byte and resends,
   which can take up to one timeout (536.871 ms).

**Timeline in `test_rdma_resume_lib`:**

| Time (ms) | Event |
|---|---|
| 1098.000 | QP created with a circuit to host 1, and 1 MB posted. Posting advances with each acknowledgement. |
| 1099.880 | Notice arrives. `QP_SUSPEND ... mode=lib unacked=24000 posted_unsent=976000`. The library stops posting, but the NIC keeps sending. |
| 1099.880 – 1100.000 | The NIC sends and gets acknowledgements for the 976 kB. The log entry's observations estimate this took about 80 µs. |
| 1110.119 | Link down. The QP is held and drained, so it is skipped: no loss and no timer. |
| 2495.626 | Host 2 is confirmed. The QP to host 1 stays held, since host 1 is not reachable. |
| 4373.543 | Host 1 confirmed. `QP_RESUME ... mode=lib waits_for_timer=0`: post 1 MB and send. |
| 4373.545 | First acknowledgement, 24.182 µs after link-up. |
| 4388.980 | Flow done: 0 timeouts, 0 reconnects. |

#### Where the two forms differ

| | NIC suspend bit | Host library |
|---|---|---|
| What suspend changes | QP state becomes `QP_SUSPENDED` | `m_libHeld` set; state stays `QP_ACTIVE` |
| Data already posted to the NIC | Held at once | Still sent (up to 1 MB) |
| Retransmission timer | Cancelled; retries frozen | Keeps running |
| Packets lost at teardown | Resent by `ResumeQp` without waiting | Recovered only by timer expiry (up to 537 ms) |
| How it resumes | Go back to the oldest unacknowledged byte and send | Post 1 MB more and send, if nothing was lost |
| Needs from the NIC | A new per-QP control | Nothing beyond standard posting |

In this experiment the two forms give the same result. The notice left
120 µs, and the library's posted data drained in about 80 µs, so nothing was
lost. They would differ if the notice came too late or the post chunk were
larger: the library's QP would then lose packets at teardown and wait for its
timer, while the NIC suspend bit would still resume at once. The earlier
short-guard runs (`test_rdma_simple_*_shortguard`, from the deleted first
attempt at this experiment) showed this.

Limitations of this model:

- The suspend bit is our proposal, not an existing NIC feature. Holding
  already-posted work at once, and masking the timer, are assumed
  capabilities.
- The library's posting cost per 1 MB chunk is not modelled. In practice a
  smaller chunk leaves less data exposed at teardown but costs more posting.

### Checks

- Every flow completed; none hung or was abandoned.
- No data packet arrived before the receiver's queue pair existed.
- With the new code present but switched off, all 16 earlier scenarios give
  the same flow completion times as before, and the bundled example gives
  35,669,855 ns and 36,685,006 ns.
- Not checked: the loss and retry paths of the new messages (ARP
  retransmission, request retransmission, repeated probe, handshake cut by a
  reconfiguration), since nothing was lost in these runs; a notice that
  arrives too late; NICs whose connections fail on link down (`thor2`); the
  ns-3 unit test suite.

### How to reproduce

From the `OpticalLinkLayer/simulator` folder, with Docker running and the simulator
built (steps 1–3 of `README.md`):

```sh
docker run --rm -v "$PWD/High-Precision-Congestion-Control":/hpcc hpcc-ns3 ./run_ocs_tests.sh \
  test_rdma_resume_none test_rdma_resume_nic test_rdma_resume_lib
```

The runs are deterministic. Files, relative to
`High-Precision-Congestion-Control/simulation/`:

| File | Contents |
|---|---|
| `mix/ocs/config_test_rdma_resume_*.txt` | Scenario configuration; the placeholder times and protocol settings are the `CM_*`, `PROBE_*`, and `MGMT_DELAY_US` keys at the end |
| `mix/ocs/schedule_test_rdma_simple.txt`, `mix/ocs/flow_test_rdma_simple.txt` | Schedule and flows, shared by all three |
| `mix/ocs/out/<scenario>_report.txt`, `_fct.txt` | Per-stage table, flow completion times |
| `mix/ocs/out/<scenario>_events.txt` | Event log, including every control message sent (`CTRL_TX`) and handshake step (`CM_STEP`) |
| `src/point-to-point/model/rdma-hw.cc` | The code: the "Simulated connection management" section at the end, plus `SuspendQp`, `ResumeQp`, `LibHold`, `LibRelease` |

### Limitations

- All limitations of `11-24-26_initial` apply; NIC timings are placeholders.
- **The per-step costs rest on one paper and one NIC generation.** Two of
  them are our own division of that paper's totals. Measuring them on the
  testbed (for example with `cmtime`) should replace all of them.
- **The order of handshake steps follows our reading of the Linux connection
  manager** (client reaches INIT before the request; server reaches RTS
  before the reply; client reaches RTS before ready-to-use). It was not
  checked against the kernel source in this work.
- **Costs are fixed values with no variation**, and steps on one host do not
  contend with each other or with data traffic.
- **The application starts connecting when its link comes up.** A real
  application that tries earlier would hit the connection manager's long
  timeouts (1 s for ARP, 4.6 s for the request). That policy matters and was
  not explored.
- **The controller notice is a delay, not a message that can be lost**, and
  every host gets it.
- **A second visit to the new peers is not in the schedule**, so the run does
  not show a connection first made during the run being reused.
- **One queue pair per message.** The simulator creates a queue pair for each
  message, so a kept connection is modelled as a per-peer connection record
  on both ends plus the suspended queue pair of the message in progress.

### Where the reconfiguration 2 saving comes from

The whole saving is one thing. Without suspend, the connection sits idle
after link-up until its retransmission timer next fires. With suspend, the
link-up event itself restarts it. There is no other large component.

The steps below are for host 0's connection to host 1, from the event logs of
`test_rdma_resume_none` and `test_rdma_resume_nic`. In both runs the link to
host 1 comes back up at 4373.521 ms.

#### Without suspend: 484.578 ms

The connection has unacknowledged data from before the first
reconfiguration. Its retransmission timer (536.871 ms period) has therefore
been running since 1.100 s and firing into a dead or wrong circuit.

| Time after link-up | Step |
|---|---|
| −52.296 ms | Sixth timer expiry. The link is still down, so the resend is lost and a retry is spent (1 left). The timer restarts for another 536.871 ms. |
| 0 | Link comes up to host 1. Nothing tells the connection, so it does nothing. |
| 0 to 484.575 ms | Idle wait for the timer: the remainder of the period, 536.871 − 52.296. |
| 484.575 ms | Seventh timer expiry (0 retries left). The connection goes back to the oldest unacknowledged byte and resends. |
| 484.578 ms | First data packet reaches host 1 and its acknowledgement returns (about 3 µs). |

For hosts 2 and 3 the link comes up 34 ms later, so their wait is
450.436 ms. The timer fires at the same instant on all four hosts.

#### With suspend: 0.024 ms

The connection was suspended 120 µs before the first teardown. That stopped
its timer and left it with nothing in flight.

| Time after link-up | Step |
|---|---|
| 0 | Link comes up. The host sends a probe asking who is at the other end. |
| 11.008 µs | Host 1 has received the probe (1 µs on the wire), handled it (10 µs), and sends its reply. |
| 22.016 µs | Host 0 has received and handled the reply. The peer is confirmed as host 1, and the suspended connection is resumed from its oldest unacknowledged byte. |
| 24.182 µs | First data packet reaches host 1 and its acknowledgement returns (2.166 µs). |

#### Comparison

| Component | Without suspend | With suspend |
|---|---|---|
| Waiting for something to restart the connection | 484.575 ms (timer) | 0 (link-up event) |
| Confirming the peer | none | 0.022 ms |
| First data packet and acknowledgement | 0.003 ms | 0.002 ms |
| **Total** | **484.578 ms** | **0.024 ms** |

Three points follow from this:

- **The 450–485 ms is not a fixed cost.** It is wherever link-up happens to
  fall in the 536.871 ms timer period, so it can be anywhere from 0 to
  537 ms. In this run link-up came 52 ms after an expiry, close to the worst
  case.
- **The timer wait is simulated; the probe time is mostly an input.** Of the
  22 µs probe, 20 µs is the two assumed 10 µs handling costs and 2 µs is
  wire time.
- **Suspend also removes two costs that this number does not show.** Without
  it, the connection spent all 7 retries during the outage (one more expiry
  and it fails). At 2.711 s it also resent a window of 26 packets to host 2,
  the wrong peer.

---

## 12-02-26_rdma_qp_fail

**Date:** 2026-12-02

**Summary:** The there-and-back test of `11-24-26_rdma_qp_resume`, with the
return to the original peers moved from 3.0 s to 6.0 s. That is long enough
for a cut connection without suspend to use all 7 retries and fail
(5.395 s). The NIC then deletes the queue pair, and the application rebuilds
the connection with a full handshake once the link to the original peer is
back. Without suspend, RDMA recovery on reconfiguration 2 is 1.932 ms
(connection rebuild). With the NIC suspend bit it is 0.024 ms (resume), the
same as in the shorter test. The original-peer transfers finish 3.8 ms later
without suspend: 6294.853–6328.996 ms against 6291.065–6325.207 ms. Unlike
the shorter test, standard RDMA no longer waits up to 537 ms for its timer:
once the connection has failed, it reconnects at link-up. How quickly a real
application reconnects after a failure is our modelling choice, not a
measured or simulated behaviour (see Limitations). Only the `none` and `nic`
scenarios were run. No simulator code changed since the previous entry; this
entry adds a schedule and two configurations.

### What the experiment tests

What standard RDMA recovery costs when the circuit to a peer stays away
longer than the retry budget, compared with the NIC suspend bit.

- Circuits start as 0–1 and 2–3. Each host has a connection to its peer and
  starts sending 200 MB on it at 1.098 s.
- Reconfiguration 1 at 1.1 s moves to 0–2 and 1–3, as before. A new
  connection to the new peer is set up after link-up.
- Reconfiguration 2 at 6.0 s returns to 0–1 and 2–3.
  - **Without suspend:** the original connection has kept retransmitting
    since 1.1 s. Its retry budget is gone at 5.395 s, so it fails, and a
    new connection must be built.
  - **With suspend:** the original connection has been suspended since
    1.1 s, with no timer running. It is resumed.

Read `test_rdma_fail_none` first: it is the new behaviour.

**Retry budget.** A connection that has gone silent survives as long as its
seventh retransmission (7 × 536.871 = 3758.1 ms after its last send) reaches
the peer. If that is also lost, the eighth expiry (8 × 536.871 =
4295.0 ms after the last send) finds no retries left and the queue pair goes
to error. Here the last send is at 1100.000 ms, so failure comes at
5394.967 ms, 605 ms before reconfiguration 2.

### Setup

Everything not listed is as in `11-24-26_rdma_qp_resume` and
`11-24-26_test_rdma_simple`:

- 4 hosts on one OCS at 100 Gb/s;
- OCS switching time 50 ms;
- NIC profile `cx7` (placeholder stage times);
- simulated connection management with the same placeholder processing
  costs;
- flows: four 200 MB original-peer flows posted at 1.098 s and four 200 MB
  new-peer flows posted at 1.1001 s.

| Parameter | Value | Source |
|---|---|---|
| Code | Repository commit `cf56933`; no uncommitted changes to simulator code (only `LOG.md` and the new input and output files below) | — |
| Schedule | 0 s: 0–1 2–3; 1.1 s: 0–2 1–3; **6.0 s**: 0–1 2–3 (`schedule_test_rdma_long.txt`) | Chosen to exceed the retry budget |
| RDMA timeout | 4.096 µs × 2^17 = 536.871 ms, 7 retries | As before (protocol maximum retry count) |
| On queue-pair error | `RDMA_RECONNECT_DELAY_US 0`: the application rebuilds the connection with the simulated handshake. The previous entry used −1 (give up), which never triggered there. | Assumption |
| What is resent after a rebuild | `RDMA_RESTART_MODE 0`: the whole 200 MB message is posted again | Assumption: the failed work request is reposted |
| Simulation end | 12.0 s | — |

| Scenario | Suspend/resume |
|---|---|
| `test_rdma_fail_none` | Off: standard RDMA recovery; the connection fails and is rebuilt |
| `test_rdma_fail_nic` | NIC suspend bit (`SUSPEND_MODE nic`), probe at link-up, notice 200 µs before teardown, delivered after 80 µs |

The host-library form (`SUSPEND_MODE lib`) was not run.

### Main result

All times in milliseconds. Ranges are across the four NICs: hosts 0 and 1
get their link 34 ms before hosts 2 and 3. An undisturbed 200 MB flow takes
16.770 ms.

| | `none` (no suspend) | `nic` |
|---|---|---|
| **Reconfiguration 1 at 1100 ms (to new peers)** | | |
| NIC recovery: signal lost → link up | 1395.604–1411.619 | 1395.604–1411.619 |
| RDMA recovery: link up → data acknowledged | 1.932 | 1.954 |
| of which connection setup | 1.930 | 1.930 |
| **Between reconfigurations (original-peer connection)** | | |
| Timer expiries | 8 | 0 |
| Retransmissions sent to the wrong host | 5 per host (26 packets each) | 0 |
| Queue pair failed (retries exceeded) | at 5394.967 | no |
| **Reconfiguration 2 at 6000 ms (back to original peers)** | | |
| NIC recovery: signal lost → link up | 1373.521–1407.664 | 1373.521–1407.664 |
| RDMA recovery: link up → data acknowledged | **1.932** | **0.024** |
| of which connection setup or rebuild | 1.930 | 0 |
| Total: OCS command → data acknowledged | 1375.453–1409.596 | 1373.545–1407.688 |
| **Flows** | | |
| New-peer flow completion | 1414.836–1430.851 | 1414.858–1430.873 |
| Original-peer flow completion | 6294.853–6328.996 | 6291.065–6325.207 |
| Connections rebuilt (`reconnects`) per original-peer flow | 1 | 0 |
| Queue-pair errors (run total) | 4 | 0 |
| Packets lost in the OCS (dark + in flight at teardown) | 8 + 100 | 0 |
| Packets delivered to a wrong host | 520 | 0 |

All 8 flows complete in both scenarios. None is abandoned or left unfinished.

The report's per-reconfiguration rows for `none` show 2 timer expiries and
0 failed connections for reconfiguration 1, and 0 and 0 for reconfiguration 2.
This is an artefact of the report script:

- it stops counting RDMA events for a reconfiguration at the first
  acknowledgement after link-up, which is 2497.6 ms for reconfiguration 1;
- expiries 3 to 8 and the failures fall between that point and
  reconfiguration 2, so no reconfiguration counts them.

The table above takes these counts from the event log, and the run total
`qp_errors=4` agrees.

**Host 0's connection to host 1 without suspend** (`test_rdma_fail_none_events.txt`):

| Time (ms) | Event |
|---|---|
| 1100.000 | Circuit to host 1 torn down. The connection's last packets are lost; its timer has run from here. |
| 1636.871, 2173.742 | Expiries 1–2. The link is down; the resends are lost. |
| 2495.604 | Link up to host 2. The connection is not told and keeps its timer. |
| 2710.613, 3247.484, 3784.355, 4321.225, 4858.096 | Expiries 3–7. Each resends a window of 26 packets over the circuit to host 2, which discards them. After expiry 7, 0 retries are left. |
| 5394.967 | Expiry 8 finds 0 retries. `QP_ERROR reason=RETRY_EXCEEDED`, with 22.965 MB of 200 MB acknowledged. The queue pair is removed from the NIC and deleted, and the connection is forgotten on this side. |
| 5394.967 | The application posts the whole message again (`CONN_PENDING`) and starts a connection to host 1 at once (`CONN_START`). Without the probe the host does not know the circuit leads to host 2. |
| 5395.017 | ARP request for host 1 sent over the circuit to host 2. Host 2 ignores it (asked for another host). The next ARP retransmission would be 1000 ms later. |
| 6000.000 | Reconfiguration 2. |
| 6010.199 | Link down. The connection attempt is aborted (`CONN_FAILED reason=link_down`) before its second ARP. |
| 7373.521 | Link up to host 1. A new connection attempt starts immediately. |
| 7373.593 | Address resolved (50 µs local steps, 22 µs ARP exchange). |
| 7375.451 | Handshake done (`CONN_DONE setup_ns=1930032`): same steps and placeholder costs as reconfiguration 1 of the previous entry. New queue pair `sport=50001` for the full 200 MB. |
| 7375.453 | First data acknowledged: 1.932 ms after link-up. |
| 7392.853 | Flow done: 6294.853 ms after it was first posted; `reconnects=1`. |

**The same connection with the NIC suspend bit** (`test_rdma_fail_nic_events.txt`):

| Time (ms) | Event |
|---|---|
| 1099.880 | Notice arrives; `QP_SUSPEND reason=reconfig_notice`. Sending stops and the timer is cancelled. |
| 2495.626 | Host 2 confirmed. The queue pair to host 1 stays suspended. |
| 5999.880 | Notice for reconfiguration 2. No queue pair is active, so nothing changes. |
| 7373.543 | Host 1 confirmed by the probe; `QP_RESUME` from the oldest unacknowledged byte. |
| 7373.545 | First data acknowledged: 0.024 ms after link-up. |
| 7389.065 | Flow done: 6291.065 ms; `timeouts=0 reconnects=0`. |

Observations:

- **Failing turned out cheaper than surviving.** In `11-24-26_rdma_qp_resume`
  the connection survived, and RDMA recovery on reconfiguration 2 waited
  450–485 ms for its timer. Here it failed first, and recovery is a 1.93 ms
  rebuild started at link-up. Standard RDMA recovery therefore depends on
  the outage length:
  - **back within the budget** (3.76 s after the last send): survive, then
    wait 0–537 ms for the timer;
  - **past it:** fail, then rebuild. Here that cost 1.93 ms, but only
    because of how the reconnection is modelled (next point).
- **The fast rebuild rests on two modelling choices.** The application
  reconnects as soon as the queue pair fails. Its attempt is aborted at link
  down and restarted at link up. Here the first attempt (5.395 s) went
  towards host 2 and its ARP went unanswered, and it was aborted at
  6.010 s, before its second ARP. A real application that tried while the
  circuit was dark or wrong could instead be stuck in ARP retransmissions
  (1 s apart) or a connection-request timeout (4.6 s) when the link to host 1
  came back.
- **Suspend's advantage at reconfiguration 2 is 1.908 ms here**
  (1.932 − 0.024), against 450–485 ms in the shorter test. Most of what
  suspend saves in this run is elsewhere:
  - **No failure:** without suspend the queue pair failed and the
    application had to handle an error.
  - **No duplicate data:** without suspend 22.965 MB already delivered was
    sent again, because the whole message was reposted.
  - **No wrong-host traffic:** without suspend, 520 packets went to the wrong
    host during the 2.5–6.0 s phase. They took link time from the new-peer
    flows, which had finished by 2.515 s, so here they cost nothing
    measurable.
- **The 3.788 ms difference in completion time** is the rebuild (1.908 ms
  more than resume) plus resending the 22.965 MB that host 1 already had
  (about 1.8 ms at 100 Gb/s). Host 0 finishes 19.332 ms after link-up
  without suspend and 15.544 ms with it.
- **Reconfiguration 1 and both NIC recoveries are identical to the previous
  entry.** The schedule is the same up to 6.0 s, and the NIC stage times
  repeat exactly, consistent with a fixed random seed.

### Checks

- Both runs completed. All 8 flows finished in each, with `abandoned_flows=0`
  and `unfinished_flows=0`.
- `nic`: 0 timer expiries, 0 queue-pair errors and 0 packet losses in the
  whole run.
- `none`: the failure time equals the last send plus 8 timeouts
  (1100.000 + 8 × 536.871 = 5394.968 ms; 5394.967 in the log, rounding).
  Wrong-host deliveries equal 5 expiries × 26 packets × 4 hosts = 520.
- No simulator code changed, so the regression checks of the previous entry
  still apply. They were not rerun.
- The `lib` scenario and the ns-3 unit tests were not run.

### How to reproduce

From `simulator/`, with Docker Desktop running:

```sh
docker run --rm -v "$PWD/High-Precision-Congestion-Control":/hpcc hpcc-ns3 \
  ./run_ocs_tests.sh test_rdma_fail_none test_rdma_fail_nic
```

The script builds the simulator, runs each scenario and prints its report.
Paths below are relative to `High-Precision-Congestion-Control/simulation/`.

| File | Contents |
|---|---|
| `mix/ocs/config_test_rdma_fail_{none,nic}.txt` | Scenario configuration. Copies of `config_test_rdma_resume_{none,nic}.txt` with the long schedule, reconnect on error, restart mode 0 and a 12 s end time. |
| `mix/ocs/schedule_test_rdma_long.txt` | The schedule, with reconfiguration 2 at 6.0 s |
| `mix/ocs/flow_test_rdma_simple.txt` | Flows, unchanged |
| `mix/ocs/out/test_rdma_fail_{none,nic}_report.txt` | Per-reconfiguration stage table and run totals |
| `mix/ocs/out/test_rdma_fail_{none,nic}_events.txt` | Event log (timer expiries, `QP_ERROR`, `CONN_*`, `QP_SUSPEND`, `QP_RESUME`) |
| `mix/ocs/out/test_rdma_fail_{none,nic}_fct.txt` | Flow completion times |

### Limitations

- All limitations of `11-24-26_rdma_qp_resume` apply: the NIC stage times
  and the connection-setup costs are placeholders.
- **Application behaviour after a failure is assumed, not modelled from a
  real application.** The model makes three assumptions:
  - the application reposts at once with no time to handle the error
    (draining the flushed completions, destroying the queue pair);
  - it reconnects immediately;
  - an attempt in progress is aborted at link down and restarted at link up.

  The last one decides the 1.93 ms. Applications with backoff or long
  address-resolution timeouts could take seconds.
- **Resending the whole message** (`RDMA_RESTART_MODE 0`) assumes one work
  request per 200 MB message. With smaller messages, less would be resent.
- **Only one outage length was run.** Recovery without suspend depends on
  where the outage ends relative to the retry budget and the timer period.
  This entry and the previous one are one point on each side of the budget.
- **The report script does not count events between reconfigurations**
  (see Main result).

---

## 12-03-26_rdma_timeout20

**Date:** 2026-12-03

**Summary:** `11-24-26_rdma_qp_resume` rerun with the RDMA retransmission
timeout set to NCCL's default, `NCCL_IB_TIMEOUT 20`:
4.096 µs × 2^20 = 4294.967 ms, against 536.871 ms (2^17) before. Only the
`none` and `nic` scenarios were run. Without suspend, RDMA recovery on
reconfiguration 2 rises from 450–485 ms to 987–1021 ms. The cut connections
now finish at 4312.372 ms instead of 3775.501 ms. With the NIC suspend bit,
nothing changes: 0.024 ms, because a suspended queue pair has no timer
running. No connection fails, since the retry budget is now about 34 s. The
wait without suspend is set by where link-up falls in the 4.3 s timer
period, so it could be anywhere from 0 to 4.3 s. This run is one point in
that range. No simulator code changed; this entry adds two configurations.

### What the experiment tests

How the cost of standard RDMA recovery on reconfiguration 2 changes when the
retransmission timeout matches what ML training jobs use. NCCL, the
communication library such jobs run on, defaults to `NCCL_IB_TIMEOUT 20`
(per NVIDIA's NCCL environment-variable documentation, since NCCL 2.23,
with a default retry count of 7). Our earlier runs used 17. The scenarios are
otherwise those of `11-24-26_rdma_qp_resume`: circuits 0–1 and 2–3, then
0–2 and 1–3 at 1.1 s (new connections set up), then back to 0–1 and 2–3 at
3.0 s (original connections resumed or recovered).

Read `test_rdma_t20_none` first.

### Setup

Everything not listed is as in `11-24-26_rdma_qp_resume`:

- schedule `schedule_test_rdma_simple.txt`;
- flows `flow_test_rdma_simple.txt`;
- NIC profile `cx7`;
- simulated connection management with the same placeholder costs;
- on a queue-pair error the flow is abandoned (`RDMA_RECONNECT_DELAY_US`
  unset, −1). This did not occur.

| Parameter | Value | Source |
|---|---|---|
| Code | Repository commit `cf56933`; no uncommitted changes to simulator code | — |
| RDMA timeout | `RDMA_TIMEOUT 20`: 4.096 µs × 2^20 = 4294.967 ms | NCCL default `NCCL_IB_TIMEOUT` (NVIDIA NCCL docs; the wording was read from a summary of the page, not the verbatim text) |
| Retry count | 7 (unchanged); budget 8 × 4294.967 ≈ 34.4 s of silence before the queue pair fails | NCCL default `NCCL_IB_RETRY_CNT` |

| Scenario | Suspend/resume |
|---|---|
| `test_rdma_t20_none` | Off: standard RDMA recovery |
| `test_rdma_t20_nic` | NIC suspend bit (`SUSPEND_MODE nic`), probe at link-up, notice 200 µs before teardown, delivered after 80 µs |

### Main result

All times in milliseconds. Ranges are across the four NICs: hosts 0 and 1
get their link 34 ms before hosts 2 and 3. An undisturbed 200 MB flow takes
16.770 ms. The last column is the `none` scenario of
`11-24-26_rdma_qp_resume` (timeout 17) for comparison.

| | `none`, timeout 20 | `nic`, timeout 20 | `none`, timeout 17 (previous) |
|---|---|---|---|
| **Reconfiguration 1 (to new peers)** | | | |
| NIC recovery: signal lost → link up | 1395.604–1411.619 | 1395.604–1411.619 | 1395.604–1411.619 |
| RDMA recovery: link up → data acknowledged | 1.932 | 1.954 | 1.932 |
| of which connection setup | 1.930 | 1.930 | 1.930 |
| **Reconfiguration 2 (back to original peers)** | | | |
| NIC recovery: signal lost → link up | 1373.521–1407.664 | 1373.521–1407.664 | 1373.521–1407.664 |
| RDMA recovery: link up → data acknowledged | **987.307–1021.449** | **0.024** | 450.436–484.578 |
| Total: OCS command → data acknowledged | 2394.970 | 1373.545–1407.688 | 1858.099 |
| **Flows** | | | |
| New-peer flow completion | 1414.836–1430.851 | 1414.858–1430.873 | 1414.836–1430.851 |
| Original-peer flow completion | 4312.372 | 3291.065–3325.207 | 3775.501 |
| Timer expiries per original-peer flow | 1 (6 retries left) | 0 | 7 (0 retries left) |
| Packets lost in the OCS (dark + in flight at teardown) | 8 + 100 | 0 | 8 + 100 |
| Packets delivered to a wrong host | 0 | 0 | 104 |
| Queue-pair errors | 0 | 0 | 0 |

All 8 flows complete in both scenarios. None is abandoned.

**Host 0's connection to host 1 without suspend** (`test_rdma_t20_none_events.txt`):

| Time (ms) | Event |
|---|---|
| 1100.000 | Circuit to host 1 torn down; the connection's last packets are lost. Its timer runs from its last send. |
| 1110.119 | Link down. |
| 2495.604 | Link up to host 2. No timer expiry has happened yet, so nothing is sent to the wrong host. |
| 3010.199 | Link down (reconfiguration 2). |
| 4373.521 | Link up to host 1. The connection is not told and keeps waiting for its timer. |
| 5394.967 | First timer expiry: 1100.000 + 4294.967. Link is up to host 1; go back to the oldest unacknowledged byte and resend (6 retries left). |
| 5394.970 | First data acknowledged: 1021.449 ms after link-up. |
| 5410.372 | Flow done: 4312.372 ms after it was posted; `timeouts=1`. |

Hosts 2 and 3 get their link at 4407.664 ms. Their timer expires at the same
instant, 5394.967 ms, so they wait 987.307 ms.

With the NIC suspend bit, the timeline from link-up is identical to
`11-24-26_rdma_qp_resume`: probe confirmed at +22.016 µs, first
acknowledgement at +24.182 µs. The queue pair was suspended at 1099.880 ms
with its timer cancelled, so the timeout value never comes into play.

Observations:

- **The wait without suspend is still "time to the next expiry", but the
  period is now 8 times longer.** Link-up came 3273.5 ms after the cut, so
  the first expiry (at 4295.0 ms after the cut) was 1021.4 ms away.
  - With a 4.3 s period, that wait can be anywhere from 0 to 4.3 s,
    depending on how long the circuit is away.
  - With the 537 ms period it could not exceed 537 ms.
  - This run's 1.0 s is neither a typical value nor a worst case.
- **Fewer expiries, so fewer side effects.** Only one expiry occurs, after
  the original circuit is back. It uses one retry and sends nothing to a
  wrong host (0 against 104 packets with timeout 17).
- **Failure is far away.** The budget is about 34.4 s of silence. An OCS
  outage of about 1.4 s, or this test's 3.3 s absence from the original
  peer, cannot exhaust it. `12-02-26_rdma_qp_fail` (failure and rebuild)
  needs outages over 30 s to occur with NCCL's settings.
- **Suspend's advantage grows with the timeout.** It saves 987–1021 ms per
  reconfiguration here, against 450–485 ms with timeout 17. The cut
  transfers finish 987–1021 ms earlier (4312.372 against 3291.065–3325.207).
- **A coincidence of the numbers:** 2^20 = 8 × 2^17. The single expiry here
  falls at the same instant as the eighth expiry (the failure) in
  `12-02-26_rdma_qp_fail`, 5394.967 ms.

### Checks

- Both runs completed. All 8 flows finished in each, with no queue-pair
  errors and no abandoned or unfinished flows.
- The expiry time equals the last send plus one timeout:
  1100.000 + 4.096 µs × 2^20 = 5394.967 ms.
- The `nic` results and both reconfiguration-1 rows match
  `11-24-26_rdma_qp_resume` exactly, as expected: the timeout plays no part
  in them.
- No simulator code changed, so the earlier regression checks still apply.
  They were not rerun. The `lib` scenario and the ns-3 unit tests were not
  run.

### How to reproduce

From `simulator/`, with Docker Desktop running:

```sh
docker run --rm -v "$PWD/High-Precision-Congestion-Control":/hpcc hpcc-ns3 \
  ./run_ocs_tests.sh test_rdma_t20_none test_rdma_t20_nic
```

The script builds the simulator, runs each scenario and prints its report.
Paths below are relative to `High-Precision-Congestion-Control/simulation/`.

| File | Contents |
|---|---|
| `mix/ocs/config_test_rdma_t20_{none,nic}.txt` | Copies of `config_test_rdma_resume_{none,nic}.txt` with `RDMA_TIMEOUT 20` and new output names |
| `mix/ocs/schedule_test_rdma_simple.txt`, `mix/ocs/flow_test_rdma_simple.txt` | Schedule and flows, unchanged |
| `mix/ocs/out/test_rdma_t20_{none,nic}_report.txt` | Per-reconfiguration stage table and run totals |
| `mix/ocs/out/test_rdma_t20_{none,nic}_events.txt` | Event log |
| `mix/ocs/out/test_rdma_t20_{none,nic}_fct.txt` | Flow completion times |

### Limitations

- All limitations of `11-24-26_rdma_qp_resume` apply: the NIC stage times
  and the connection-setup costs are placeholders.
- **One outage length.** The wait without suspend depends on where link-up
  falls in the 4.3 s period. A sweep over reconfiguration times would give
  its distribution; this run gives one sample (about 1.0 s).
- **NCCL's other behaviour is not modelled.** Only its timeout and retry
  settings are used here. Connection setup still follows the Linux
  connection manager, which NCCL does not use. A queue-pair failure would,
  in NCCL, typically end the job rather than be rebuilt; none occurred here.
- **The NCCL default was taken from a summary of NVIDIA's documentation
  page**, not its verbatim text. Check it against the page before citing it.
