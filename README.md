# OpticalLinkLayer

| Folder | Contents |
|---|---|
| `simulator/` | ns-3 (HPCC) model of OCS reconfiguration, NIC link recovery, and RDMA recovery. Setup details in `simulator/README.md`; results in `simulator/LOG.md` |
| `testbed/` | Hardware testbed work |

## Simulation

### Rerunning the main experiments

There are four runs: default RDMA and RDMA with the proposal's suspend/resume,
each with two retransmission timeouts.

| Scenario | RDMA recovery | Retransmission timeout |
|---|---|---|
| `test_rdma_resume_none` | Default (no suspend) | 537 ms (4.096 µs × 2^17) |
| `test_rdma_resume_nic` | Suspend/resume (NIC suspend bit) | 537 ms |
| `test_rdma_t20_none` | Default (no suspend) | 4.3 s (4.096 µs × 2^20, NCCL's default) |
| `test_rdma_t20_nic` | Suspend/resume (NIC suspend bit) | 4.3 s |

All four use the same test: 4 hosts on one optical circuit switch, with
circuits 0–1 and 2–3, then 0–2 and 1–3 at 1.1 s, then back to 0–1 and 2–3 at
3.0 s.

#### 1. Prerequisites

Docker must be running. On macOS, start Docker Desktop with `open -a Docker`.
`docker info` should print server details. All commands below are run from
the `simulator/` folder:

```sh
cd simulator
```

#### 2. Build the image and the simulator (first time only)

```sh
docker build -t hpcc-ns3 .
docker run --rm -v "$PWD/High-Precision-Congestion-Control":/hpcc hpcc-ns3 \
  sh -c './waf configure && ./waf build -j12'
```

The build ends with `'build' finished successfully`.

#### 3. Run the four experiments

```sh
docker run --rm -v "$PWD/High-Precision-Congestion-Control":/hpcc hpcc-ns3 \
  ./run_ocs_tests.sh test_rdma_resume_none test_rdma_resume_nic \
                     test_rdma_t20_none test_rdma_t20_nic
```

The script rebuilds if needed, runs each scenario, and prints a recovery
report for each reconfiguration.

#### 4. Read the results

Outputs are in
`High-Precision-Congestion-Control/simulation/mix/ocs/out/`:

| File | Contents |
|---|---|
| `<scenario>_report.txt` | Per-reconfiguration stage table and run totals |
| `<scenario>_events.txt` | Event log (link state, timer expiries, suspend/resume, handshakes) |
| `<scenario>_fct.txt` | Flow completion times |

To print the key line, RDMA recovery after the link comes back up, run:

```sh
grep "RDMA recovery" High-Precision-Congestion-Control/simulation/mix/ocs/out/test_rdma_{resume,t20}_{none,nic}_report.txt
```

Each file prints two lines: reconfiguration 1, then reconfiguration 2.

## Hardware emulation

# WARNING FOR CSE589 GRADING: This runs on the NextGArch cluster and requires a lot of setup, assumes the cluster has not been reconfigured, and needs some VM user passwords. 

The testbed cuts a real 100 Gb/s link and times how long recovery takes,
stage by stage. One end of the link is an FPGA NIC (Alveo U250 running
OpenNIC with our `link_monitor` block added). The other is a BlueField-3
(BF3). The FPGA switches its own transmitter off for 10, 100 or 1000 ms and
records every link-state change with a 3.1 ns timestamp. Each experiment
repeats this cut with a different set of NIC recovery features turned on.

Everything for the testbed is in `testbed/`:

| Path | Contents |
|---|---|
| `testbed/SETUP.md` | The machines, how they are connected, and the cluster rules. Read this first. |
| `testbed/LOG.md` | A dated record of every build and experiment, each with its own reproduction steps |
| `testbed/fpga/` | The link-monitor RTL (`opennic_link_monitor.patch`, `src/`), its testbench, and the build and JTAG programming scripts |
| `testbed/scripts/` | The experiment scripts (run from your laptop) and the analysis scripts |
| `testbed/results/` | Raw traces and results from every run |
| `testbed/figures/` | Presentation and poster figures, and the data behind them |

### Rerunning the main experiments

| Experiment | What changes | Link-monitor MODE |
|---|---|---|
| Experiment 1 | Default NIC, on the v1 bitstream | `0x0` |
| V0 | Default NIC, on the v2 bitstream | `0x0` |
| V1 | TX hold: queue transmit traffic during the cut | `0x3` |
| V2a | Reset the receiver when the cut ends | `0x10` |
| V2b | Fast watchdog: reset the receiver every 10 ms while the link is down | `0x40` |
| V3a | LPM equalizer instead of DFE | `0x8` |
| V3b | Hold the receiver's clock recovery (CDR) for 300 ms | `0x20` |
| V-all | V1 + V2b + V3a combined (the "shipped" version) | `0x4B` |

The full description of each variant is in `testbed/LOG.md`, entry
`12-04-26_variant-reference`.

#### 1. Prerequisites

- **Cluster access.** The testbed runs on the NGA cluster at Michigan. You
  need an account on `ngas` and four machines like those in the
  `testbed/SETUP.md` machine table: a build VM with Vivado 2022.1, the U250
  host VM, the BF3 host VM, and the JTAG server container. Ask the cluster
  admin (ajamian) for access.
- **Cluster rules.** Read and follow the "Rules" section of `testbed/SETUP.md`.
  It's a shared cluster: never reboot a node, never touch other users' VMs, and
  program the U250 over JTAG only (never write its flash).
- **SSH config.** The scripts run on your laptop and reach the VMs over SSH
  by alias. Set up passwordless key login and these aliases in
  `~/.ssh/config`:

  | Alias | Machine | Used for |
  |---|---|---|
  | `max-fpga1` | U250 host VM (nga3, VM 210) | Runs `lm.py`, which drives the cuts |
  | `max-dev-4` | BF3 host VM (nga4) | Traffic generator and receiver |
  | `max-dev-5` | Build VM (nga5) | Vivado builds and JTAG programming |
  | `max-hw-server1` | JTAG container (nga1, CT 218) | Runs `hw_server` |

  All four reach the cluster through `ngas` → `ngas-jumphost` →
  `max-mgmt-1`, using `ProxyJump`. The aliases are hardcoded in the
  scripts, so if your machines have other names, either use these aliases
  or edit the `ssh` lines in `testbed/scripts/exp_run.sh` and
  `exp2_batch.sh`.

  Check that each alias works (each should print the host's name):

  ```sh
  for h in max-fpga1 max-dev-4 max-dev-5; do ssh $h hostname; done
  ```

- **Laptop.** You need Python 3 (standard library only) and bash.

#### 2. Get the FPGA bitstream (on max-dev-5)

There are two options.

**Option A: reuse the existing build.** The v2 bitstream, used for every
experiment 2 variant, is at
`/shared/mhtang/build/opennic-lm/v2-artifacts/open_nic_shell.bit`. Check
it before using it:

```sh
md5sum /shared/mhtang/build/opennic-lm/v2-artifacts/open_nic_shell.bit
# expect 7b891d3b54f1ce92776bc5c543d5af9d
```

The v1 bitstream, used for experiment 1, is listed in
`testbed/fpga/builds/README.md`.

**Option B: build from source.** This takes about 2 hours, so run it
inside `tmux`. Copy `testbed/fpga/` from your clone to max-dev-5, then:

```sh
git clone https://github.com/Xilinx/open-nic-shell.git ~/projects/open-nic-shell-lm
cd ~/projects/open-nic-shell-lm
git checkout 940907f
git apply ~/fpga/opennic_link_monitor.patch     # adjust to where you copied testbed/fpga/
bash sim/run_sim.sh $PWD/src $PWD/sim           # optional: link-monitor testbench, no license needed

source /shared/tools/Xilinx/Vivado/2022.1/settings64.sh
export XILINXD_LICENSE_FILE=2100@192.168.111.28
mkdir -p /shared/$USER/build/opennic-lm && ln -sfn /shared/$USER/build/opennic-lm build
cd script
vivado -mode batch -source build.tcl -tclargs -board au250 -num_cmac_port 2 \
  -num_phys_func 2 -synth_ip 1 -impl 1 -post_impl 1 -jobs 16
```

The default implementation strategy misses timing on this design, by about
0.1 ns in the QDMA logic, not the link monitor. Rerun implementation with
`Performance_ExtraTimingOpt`:

```sh
# Edit the open_project path in this script to your build directory first
vivado -mode batch -source ~/fpga/builds/v2/impl_strategies.tcl
```

Use the bitstream from the `impl_eto` run. It is in
`build/au250/open_nic_shell/open_nic_shell.runs/impl_eto/`.
`testbed/fpga/build_lm.sh` is the script we actually used. It saves time by
reusing the IP cache from an earlier stock build, but its paths are specific
to our machines.

#### 3. Load the bitstream onto the U250

The bitstream is volatile: it's lost if nga3 loses power, and then has to be
loaded again. Each step below needs a different person or machine.

1. **Shut down the U250 host VM (VM 210) in Proxmox.** The PCIe device
   disappears while the FPGA is reprogrammed, and the VM must not be running
   when that happens.
2. **Program over JTAG, from max-dev-5:**

   ```sh
   ssh max-hw-server1 'pgrep -a hw_server || LD_LIBRARY_PATH=/opt/hw_server /opt/hw_server/hw_server -d'
   source /shared/tools/Xilinx/Vivado/2022.1/settings64.sh
   vivado -mode batch -nojournal -nolog -source ~/fpga/program.tcl \
     -tclargs /shared/mhtang/build/opennic-lm/v2-artifacts/open_nic_shell.bit
   ```

   It should print `End of startup status: HIGH` and `PROGRAMMED: ...`.
3. **Rescan PCIe on nga3, as root (needs a cluster admin):**

   ```sh
   echo 1 > /sys/bus/pci/devices/0000:b8:00.0/remove
   echo 1 > /sys/bus/pci/devices/0000:b8:00.1/remove
   echo 1 > /sys/bus/pci/rescan
   lspci -nn -s b8:00      # expect 10ee:903f and 10ee:913f
   ```

4. **Start VM 210 again.**

#### 4. Bring up the link

None of this survives a reboot, so redo it after every bitstream load or VM
restart.

**On max-fpga1:**

```sh
# The card must answer register reads before you load the driver.
# Expect 0x1fd30001. If it prints 0xffffffff, stop: loading the driver would crash the kernel.
sudo python3 -c "import mmap,struct;f=open('/sys/bus/pci/devices/0000:01:00.0/resource0','rb');m=mmap.mmap(f.fileno(),4096,prot=mmap.PROT_READ);print(hex(struct.unpack('<I',m[0:4])[0]))"

sudo insmod ~/open-nic-driver/onic.ko        # driver: open-nic-driver commit 3de2269, built with make
sudo ip link set enp1s0f0 up; sudo ip link set enp1s0f1 up
sudo ip addr add 10.99.0.3/24 dev enp1s0f0; sudo ip addr add 10.99.1.3/24 dev enp1s0f1
sudo ip neigh replace 10.99.0.4 lladdr e8:9e:49:c8:dc:20 dev enp1s0f0 nud permanent
ip link show enp1s0f0 | grep ether           # note the MAC: it changes on every driver load
```

**On max-dev-4:**

```sh
sudo ip link set enp1s0f0np0 up; sudo ip link set enp1s0f1np1 up
sudo ip addr add 10.99.0.4/24 dev enp1s0f0np0; sudo ip addr add 10.99.1.4/24 dev enp1s0f1np1
sudo ip neigh replace 10.99.0.3 lladdr <U250 port-0 MAC from above> dev enp1s0f0np0 nud permanent
ping -c 5 10.99.0.3                          # expect 0% loss
```

The static neighbour entries keep ARP traffic from interfering with the
timing during a cut.

#### 5. Copy the scripts to the VMs (from your laptop)

```sh
cd testbed/scripts
ssh max-fpga1 'mkdir -p testbed' && scp lm.py cmac_poll.py udp_blast.py max-fpga1:testbed/
ssh max-dev-4 'mkdir -p testbed' && scp udp_blast.py seq_rx.py bf3_flap.sh max-dev-4:testbed/
ssh -t max-fpga1 'sudo python3 testbed/lm.py --port 0 info'
```

The `info` command should print ID `0x4c4d0002` for the v2 bitstream, or
`0x4c4d0001` for v1, and a LIVE value with the link-up bits set.

#### 6. Run the experiments (from your laptop, in `testbed/scripts/`)

Each run makes one cut while the BF3 sends 100k packets/s to the FPGA and
the FPGA sends 2k numbered packets/s back. It saves the full event trace and
then moves on to the next run. A variant is 20 repeats at each of 10, 100 and
1000 ms and takes about 11 minutes.

The scripts need max-fpga1's sudo password in `FPGA_PW`. Write to a new
results folder, not `testbed/results/`: a run that already has a result
file is skipped, so writing into the committed results would skip
everything.

```sh
export FPGA_PW='<max-fpga1 sudo password>'
OUT=../results_rerun

# V0 and V1. The batch script below only runs V2a–V3b, so run these two directly.
# Usage: exp_run.sh <outdir> <MODE> <repeats> <dark ms>...
VARIANT=V0 ./exp_run.sh $OUT/exp2/V0 0x0 20 10 100 1000
VARIANT=V1 ./exp_run.sh $OUT/exp2/V1 0x3 20 10 100      # see the warning below about 1000 ms

# V2a, V2b, V3a, V3b. The script checks that the link still passes traffic before each variant.
./exp2_batch.sh $OUT/exp2 2>&1 | tee $OUT/exp2_batch.log

# V-all
VARIANT=Vall LM_ARGS="--wd-ms 10" ./exp_run.sh $OUT/exp2/Vall 0x4B 20 10 100
```

To repeat experiment 1 exactly, load the v1 bitstream (steps 3–5), then
run:

```sh
./exp_run.sh $OUT/exp1 0 20 10 100 1000
```

On the v2 bitstream, V0 is the same measurement.

**Warning about TX hold with long cuts.** A V1 run with a 1000 ms cut
stalled the FPGA host's receive path. The suspected trigger is the long TX
hold. The stall needs a VM 210 reset, and possibly a bitstream reload, to
recover, so V-all is run at 10 and 100 ms only. If `exp2_batch.sh` prints
`STOP: host datapath stalled`:

- Don't unload the driver (`rmmod onic`) while the datapath is stalled.
- Restart VM 210, then redo steps 4 and 5.
- Rerun the same command. Finished runs are skipped.

#### 7. Analyze

```sh
# Per-variant summary tables
python3 summarize.py $OUT/exp2/*/results.jsonl

# Stage-by-stage recovery breakdown. Expects <dir>/exp1/ and <dir>/exp2/<variant>/.
# Writes breakdown.json and breakdown.md in that folder.
python3 breakdown.py $OUT

# Interactive breakdown page: insert the JSON into the page template
python3 -c "import sys;t=open('breakdown_page.html').read();open(sys.argv[2],'w').write(t.replace('__DATA__',open(sys.argv[1]).read()))" \
  $OUT/breakdown.json $OUT/breakdown.html
```

To check your results against ours, run `python3 breakdown.py ../results`
and compare the two `breakdown.md` files. Our medians, in ms from the end
of the cut to link-up:

| Variant | 10 ms cut | 100 ms cut | 1000 ms cut |
|---|---|---|---|
| V0 (default) | 156.0 | 655.2 | 147.3 |
| V2b | 134.4 | 134.8 | 134.8 |
| V3a | 134.1 | 134.8 | 134.6 |
| V-all | 134.3 | 134.8 | not run |

About 133 ms of every result is the BF3 coming back, which the FPGA can't
shorten. With a 100 ms cut, the default NIC's receiver usually gets stuck
until a built-in 750 ms watchdog resets it, hence 655 ms.

#### 8. Regenerate the figures (from `testbed/`)

```sh
python3 scripts/make_figures.py
```

This writes the SVGs and their data to `testbed/figures/`. It reads the
committed traces in `testbed/results/`, not your rerun. To make the PNGs,
see `testbed/figures/README.md`.

### BF3-side register recordings

Later experiments record the BF3's own link-state registers during a cut,
using `bf3_rec.sh`, `fpga_rec.sh` and `merge_rec.py`. They need `mstflint`
on max-dev-4 and are still in progress. Their steps are in the `12-07-26_*`
and `12-08-26_*` entries of `testbed/LOG.md`.
