# OpticalLinkLayer

Simulation work for the proposal *Reconfiguration-Aware Link Layer for Optically
Switched Data Center Networks* (`../Michigan_ReconfigurationAwareLink.pdf`).

We use the [HPCC ns-3 RDMA simulator](https://github.com/alibaba-edu/High-Precision-Congestion-Control)
as the base. It is built on ns-3.17, which needs GCC 5 and Python 2, so everything
is built and run inside Docker. The steps below take a fresh clone of this
repository to a working build and a verified example run.

## Simulation environment

**Simulator.** HPCC, Alibaba's ns-3 RDMA simulator from the HPCC paper
(SIGCOMM 2019; upstream commit `9f4be2a`, ns-3.17), run in a Docker container
(`hpcc-ns3`). It models RoCE RDMA NICs with packet-level queues, PFC, and
congestion control. Our runs use DCQCN (`CC_MODE 1`) and 1000-byte packets.

**Network under test.** Four hosts, each with one 100 Gb/s NIC port, connected
to a single optical circuit switch (OCS) with 1 µs of delay per OCS port. The
OCS pairs hosts up:

- it starts as 0–1 and 2–3;
- it moves to 0–2 and 1–3 at 1.1 s;
- it returns to 0–1 and 2–3 later (3.0 s in the main runs).

Each reconfiguration takes 50 ms of switching time. Each host sends 200 MB
flows to its current peer.

**What we added to HPCC.** Section 8 has the details.

- **OCS model.** Circuits are torn down and rebuilt on a schedule. Light is
  lost during switching, and packets in flight or sent into a dark circuit are
  dropped.
- **NIC link recovery.** Each NIC runs a state machine through fault
  detection, transceiver, PHY lock, link training, and firmware before
  declaring the link up. Stage times come from a NIC profile (`cx7`). They are
  placeholders, not testbed measurements.
- **RDMA loss recovery.** Each queue pair (QP) has a retransmission timer
  (4.096 µs × 2^timeout), 7 retries, and go-back-N resend. A QP that runs out
  of retries goes to error.
- **Connection setup.** The address-resolution and connection-manager
  handshake is simulated as control packets on the circuit. Per-step host
  processing times, such as creating a QP, are placeholders taken from
  published measurements.
- **The proposal's suspend/resume.**
  1. The controller warns hosts 200 µs before teardown, and the hosts suspend
     their QPs.
  2. At link-up, a host probes to confirm who its new peer is.
  3. It then resumes the QPs to that peer.

  There are two forms: a per-QP suspend bit in the NIC, and a host library on
  a commodity NIC.

**What we measure.** For each reconfiguration, we measure two times:

- **NIC recovery:** from the circuit being lost to the link being up.
- **RDMA recovery:** from the link being up to the first data being
  acknowledged.

We compare runs with and without suspend/resume at two retransmission
timeouts: 537 ms (the fast one) and 4.3 s (NCCL's default). Results are in
`LOG.md`, in entries `11-24-26_rdma_qp_resume` (fast timeout) and
`12-03-26_rdma_timeout20` (NCCL timeout).

## Prerequisites

- Git
- Docker (Docker Desktop on macOS). The daemon must be running: `docker info`
  should print server details rather than a connection error. On macOS, start it
  with `open -a Docker`.

All commands below are run from this folder (`OpticalLinkLayer/simulator/`) unless stated
otherwise.

## 1. Get the simulator

Nothing to do: the simulator is part of this repository, in
`High-Precision-Congestion-Control/`, with our changes applied. Do not clone
the upstream repository over it, or those changes are lost.

It is a copy of upstream commit `9f4be2a9ead8a90e8bf732c66bd758c00e58e5be`
(2021-03-11) plus our changes. It is not a git submodule, so the upstream
history is not included.

## 2. Build the Docker image

```sh
docker build -t hpcc-ns3 .
```

The `Dockerfile` in this folder produces an Ubuntu 16.04 image with GCC 5.4 and
Python 2.7, and sets `CC=gcc-5 CXX=g++-5`. Check it:

```sh
docker run --rm hpcc-ns3 sh -c 'gcc-5 --version | head -1; python --version'
```

The simulator source is not copied into the image. It is bind-mounted at `/hpcc`
on every run, so edits on the host are picked up by the next build and build
output persists in `High-Precision-Congestion-Control/simulation/build/`.

## 3. Configure and compile ns-3

```sh
docker run --rm -v "$PWD/High-Precision-Congestion-Control":/hpcc hpcc-ns3 \
  sh -c './waf configure && ./waf build -j12'
```

The container's working directory is `/hpcc/simulation`. A full build compiles
1425 targets and took about 45 s on a 14-core Apple Silicon Mac. It ends with
`'build' finished successfully`.

For an interactive shell in the same environment:

```sh
docker run --rm -it -v "$PWD/High-Precision-Congestion-Control":/hpcc hpcc-ns3 bash
```

## 4. Run the bundled example

```sh
docker run --rm -v "$PWD/High-Precision-Congestion-Control":/hpcc hpcc-ns3 \
  ./waf --run "scratch/third mix/config.txt"
```

This takes about 17 s. The scenario is 65 hosts on one switch with two 200 MB
flows (hosts 2 and 3 sending to host 1) over 100G links. Results are written to
`High-Precision-Congestion-Control/simulation/mix/`:

| File | Contents |
|---|---|
| `fct.txt` | One line per completed flow |
| `mix.tr` | Packet-level trace (about 240 MB) |
| `qlen.txt` | Queue-length monitor output |
| `pfc.txt` | PFC pause events (empty for this run) |

Expected `fct.txt`:

```
0b000301 0b000101 10000 100 200000000 2000000000 35669855 16772160
0b000201 0b000101 10000 100 200000000 2000000000 36685006 16772160
```

The last two columns are the flow completion time and the standalone (ideal)
completion time, in nanoseconds: about 35.7 ms and 36.7 ms against 16.8 ms,
which is what two flows sharing one 100G link should give.

`mix/config_doc.txt` explains every key in the config file.

## 5. Run the `run.py` example

`run.py` generates a config file and runs it. This is the example from the
simulator's README (HPCC congestion control, 100G):

```sh
docker run --rm -v "$PWD/High-Precision-Congestion-Control":/hpcc hpcc-ns3 \
  python run.py --cc hp --trace flow --bw 100 --topo topology --hpai 50
```

It writes `mix/config_topology_flow_hp95ai50.txt` and
`mix/fct_topology_flow_hp95ai50.txt`. Expected flow completion times are about
32.6 ms and 36.7 ms. See `python run.py -h` for the options.

## 6. Link-down run (known to crash)

The simulator has a built-in link-down event, `LINK_DOWN <time_us> <nodeA> <nodeB>`,
which fires at 2 s plus the given time. `run.py` exposes it as `--down`:

```sh
docker run --rm -v "$PWD/High-Precision-Congestion-Control":/hpcc hpcc-ns3 \
  python run.py --cc hp --trace flow --bw 100 --topo topology --hpai 50 --down "10000 0 2"
```

This cuts the link between the switch (node 0) and host 2, 10 ms into the flows.
On the unmodified simulator it aborts with:

```
assert failed. cond="false", msg="We assume at least one NIC is alive",
file=../src/point-to-point/model/rdma-hw.cc, line=210
```

The simulator assumes a host always has at least one live link. A host that
loses its only link is exactly the case this project studies, so this is the
first thing our changes have to fix. Other gaps in the unmodified code:

- There is no link-up path: nothing sets a link back to up after `TakeDown()`.
- RDMA loss recovery is NACK-driven go-back-N only, with no retransmission
  timeout, retry counter, or QP error state.

## 7. ns-3 unit tests (optional)

These are the stock ns-3 tests. None of them cover the RDMA code, so they are
only a check on the base ns-3 build. The tests do not compile with the default
flags and need `-fpermissive`:

```sh
docker run --rm -v "$PWD/High-Precision-Congestion-Control":/hpcc hpcc-ns3 \
  sh -c 'CXXFLAGS_EXTRA="-fpermissive" ./waf configure --enable-tests \
         && ./waf build -j12 && python test.py --nowaf'
```

The run takes a few minutes. Result on the verified commit (arm64): 120 pass,
15 fail, 1 crash, 3 skipped. The failing suites are `drop-tail-queue`, `udp`,
`udp-client-server`, `ipv6-fragmentation`, `ns3-tcp-no-delay`, `ns3-tcp-socket`,
`ns3-tcp-state`, `routing-olsr-regression`, `routing-aodv-regression`,
`devices-mesh-dot11s-regression`, `devices-mesh-flame-regression`,
`epc-s1u-uplink`, `epc-s1u-downlink`, `lte-epc-e2e-data`, and
`animation-interface`; `time` crashes. The cause has not been investigated.

**Restore the normal configuration afterwards**, otherwise later builds keep the
test configuration:

```sh
docker run --rm -v "$PWD/High-Precision-Congestion-Control":/hpcc hpcc-ns3 \
  sh -c './waf configure && ./waf build -j12'
```

## 8. OCS link-recovery model and tests

Our changes to the simulator add an optical circuit switch, a NIC link state
machine, and RDMA loss recovery (see `PLAN.md`). They are committed in this
repository, inside `High-Precision-Congestion-Control/`. With none of
the new config keys set, the simulator behaves as before.

Run every scenario and print its per-stage recovery report:

```sh
docker run --rm -v "$PWD/High-Precision-Congestion-Control":/hpcc hpcc-ns3 ./run_ocs_tests.sh
```

Or one scenario by name:

```sh
docker run --rm -v "$PWD/High-Precision-Congestion-Control":/hpcc hpcc-ns3 ./run_ocs_tests.sh swap_baseline
```

Scenarios are in `simulation/mix/ocs/`, one `config_<name>.txt` each. All use
four hosts on one OCS at 100G.

| Scenario | What it does |
|---|---|
| `swap_baseline` | Circuits 0-1, 2-3 become 0-2, 1-3, so all four NICs get a new peer. ConnectX-7 style NICs |
| `swap_thor2` | Same, with NICs whose RDMA connections fail on link down and are rebuilt |
| `swap_stale` | Same as the baseline, plus one flow still addressed to an old peer |
| `cut_keep` | Circuit 0-1 is cut mid-transfer and restored 300 ms later |
| `cut_retry1` | Same cut with one retry allowed, so the connection fails and is rebuilt |
| `cut_thor2` | Same cut with NICs whose connections fail on link down |
| `cut_proposed` | Same cut with suspend/resume, per-peer link state, and fast relock on |
| `rotate_proposed` | Four reconfigurations with the proposal's mechanisms on; the first visit to a peer is slow, later ones reuse cached state |
| `test_rdma_simple` | There and back: 0-1, 2-3 become 0-2, 1-3, then return. Standard RDMA recovery (timer and retries only) |
| `test_rdma_simple_cold` | Same, and a message to a peer never connected to waits for connection setup |
| `test_rdma_simple_lib` | Same with the proposal's RDMA recovery as a host library: resident QPs, suspend 200 µs before each reconfiguration, resume on link up |
| `test_rdma_simple_nic` | Same with the proposal's RDMA recovery as a per-QP suspend bit in the NIC |
| `test_rdma_simple_lib_shortguard`, `test_rdma_simple_nic_shortguard` | The two above with only 20 µs of notice |
| `test_rdma_simple_lib_firstvisit`, `test_rdma_simple_nic_firstvisit` | The two forms without connections made ahead of time: a connection to a new peer is set up on the first visit and kept, and a suspended connection is resumed on return |
| `test_rdma_resume_none`, `test_rdma_resume_nic`, `test_rdma_resume_lib` | The there-and-back test with connection setup simulated as messages (address resolution, handshake, peer probe): no suspend, NIC suspend bit, and host library. These are the current RDMA recovery scenarios; the `test_rdma_simple_*` variants above use a fixed setup wait |

Inputs and outputs:

- `mix/ocs/nic_profiles.txt`: per-stage NIC timings. **These are placeholders**
  chosen to match Figure 1 of the proposal, not testbed measurements.
- `mix/ocs/schedule_*.txt`: the circuit schedule, `<time_us> <a>-<b> ...` per line.
- `mix/ocs/_common.txt`: the settings shared by every scenario config.
- `mix/ocs/out/<name>_events.txt`: every OCS, NIC, and RDMA event with a
  nanosecond timestamp.
- `mix/ocs/out/<name>_report.txt`: the per-stage table, produced by
  `analysis/ocs_recovery_report.py <events file>` (add `--csv` for CSV).

New config keys: `OCS_ENABLE`, `OCS_SWITCH_TIME_US`, `OCS_SCHEDULE_FILE`,
`OCS_PORT_RATE`, `OCS_PORT_DELAY`, `NIC_PROFILE_FILE`, `NIC_PROFILE`,
`NIC_PROFILE_HOST <host> <profile>`, `RDMA_TIMEOUT`, `RDMA_RETRY_CNT`,
`RDMA_RECONNECT_DELAY_US`, `RDMA_RESTART_MODE`, `SUSPEND_RESUME`,
`SUSPEND_GUARD_US`, `SUSPEND_MODE nic|lib`, `SUSPEND_LIB_CHUNK`,
`RDMA_CONN_SETUP`, `RESIDENT_QP`, `PEER_LINK_CACHE`, `FAST_RELOCK`,
`LINK_EVENT_FILE`.

The RDMA recovery keys:

- `SUSPEND_RESUME 1`: hosts are told `SUSPEND_GUARD_US` before each
  reconfiguration, suspend the connections on that circuit, and resume the
  ones whose peer is reachable when the link comes up.
- `SUSPEND_MODE nic` (default): a per-QP suspend bit in the NIC. It holds the
  send queue at once and masks the retry timer.
- `SUSPEND_MODE lib`: a host library on a commodity NIC. It keeps
  `SUSPEND_LIB_CHUNK` bytes (default 1 MB) handed to the NIC and stops handing
  over more when suspended. What the NIC already has is still sent and its
  retry timer still runs.
- `RDMA_CONN_SETUP 1`: a message to a peer the host has no connection to waits
  for one to be set up, which needs the circuit and takes
  `RDMA_RECONNECT_DELAY_US`. Connections to the peers on the initial circuits
  exist at the start.
- `RESIDENT_QP 1`: connections to every peer in the schedule exist at the
  start and are kept.
- `RDMA_CM_SIM 1`: connection setup is a message exchange over the circuit
  (ARP, then request, reply, ready-to-use) with the Linux retry timers. The
  per-step host processing costs are inputs: `CM_LOCAL_US`,
  `CM_ARP_PROC_US`, `CM_CREATE_QP_US`, `CM_MODIFY_QP_US`, `CM_MSG_PROC_US`.
  Protocol settings: `CM_ARP_RETRANS_MS`, `CM_ARP_SOLICIT`,
  `CM_REQ_TIMEOUT_MS`, `CM_REQ_RETRIES`. `LOG.md`, entry
  `11-24-26_rdma_qp_resume`, lists the values and their sources.
- `PEER_PROBE 1` (with `RDMA_CM_SIM`): at link-up a host asks who is at the
  other end and waits for the answer (`PROBE_PROC_US`, `PROBE_RETRY_US`).
- `MGMT_DELAY_US`: time for the controller's reconfiguration notice to reach
  a host.

## Notes

- **Generated files.** Builds and runs leave files inside the simulator
  folder: `simulation/build/` (about 750 MB), `simulation/mix/mix.tr`
  (about 240 MB per traced run), the generated `config_*`, `fct_*`, `pfc_*`,
  and `qlen_*` files in `simulation/mix/`, and stats files from the unit tests.
  All of it can be regenerated. The build folder and `mix.tr` are ignored by
  git (`../.gitignore`); the scenario outputs in `simulation/mix/ocs/out/` are
  tracked, so rerunning a scenario shows up as a change.
- **File ownership.** The container runs as root. On Linux hosts the generated
  files will be owned by root; on Docker Desktop for macOS they are owned by
  your user.
- **Trace output.** Set `ENABLE_TRACE 0` in the config to skip the large `.tr`
  file. Configs generated by `run.py` already do this.
