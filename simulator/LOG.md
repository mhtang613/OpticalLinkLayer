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
