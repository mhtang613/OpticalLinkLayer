# Testbed setup: U250 (OpenNIC) ↔ BlueField-3 on the NGA cluster

State as of **2026-12-03**. Based on ajamian's `u250-quickstart.md` and
`u250-agent-brief.md` (copies in `~/Downloads`).

> **No passwords here.** VM passwords are in `SETUP.private.md` (same
> content plus passwords; git-ignored, not committed). The jumphost's root
> password is shared infrastructure and is in ajamian's quickstart.

## Goals

1. Send data from the BF3 NIC to the FPGA NIC (U250 running OpenNIC).
2. Write and compile our own FPGA NIC logic (OpenNIC user plugins).

## Topology

```
Mac ──ssh──> ngas (mhtang) ──> jumphost (CT 119 on ngas, root) ──> max-mgmt-1 ──┬──> max-fpga1      (nga3)  U250
                                                                               ├──> max-dev-5      (nga5)  Vivado builds
                                                                               ├──> max-dev-4      (nga4)  BlueField-3
                                                                               └──> max-hw-server1 (nga1)  JTAG

U250 port 0 (max-fpga1 enp1s0f0) ══100G══ BF3 port 0 (max-dev-4 enp1s0f0np0)
U250 port 1 (max-fpga1 enp1s0f1) ══100G══ BF3 port 1 (max-dev-4 enp1s0f1np1)

max-dev-5 ──JTAG over TCP 3121──> max-hw-server1 ──USB──> U250's FT4232H
```

All VMs and the container sit on the SDN vnet `v1gevpn` (`192.168.0.0/17`,
DHCP). Each VM's address comes from DHCP, so it can change if the VM is
recreated.

## Machines

| SSH alias (Mac) | Proxmox | Node | IP | Login user | Password | Size |
|---|---|---|---|---|---|---|
| `max-mgmt-1` (alias `mhtang-mgmt`) | VM | ngas | 192.168.58.40 | `max-mgmt-1` | see `SETUP.private.md` | 8 cores, 7 GB, 32 GB disk |
| `max-fpga1` | VM 210 | nga3 | 192.168.104.247 | `max-fpga1` (UID 1000) | see `SETUP.private.md` | 16 cores, 62 GB, 98 GB disk |
| `max-dev-5` (alias `mhtang-dev`) | VM | nga5 | 192.168.53.78 | `mhtang` (**UID 1017**) | see `SETUP.private.md` | 32 cores, 62 GB, 63 GB disk |
| `max-dev-4` | VM | nga4 | 192.168.32.238 | `mhtang` (UID 1000) | see `SETUP.private.md` | 8 cores, 15 GB, 32 GB disk |
| `max-hw-server1` | CT 218 (unprivileged) | nga1 | 192.168.56.59 | `root` | see `SETUP.private.md` | 2 cores, 1 GB, 8 GB disk |

Every VM runs Ubuntu 22.04.5 LTS, and the container runs Ubuntu 22.04.
Every VM and the container use pool `mhtang-pool`.

Hops before max-mgmt-1:

| SSH alias | Host | User | Notes |
|---|---|---|---|
| `ngas` | ngas.eecs.umich.edu (141.212.48.150) | `mhtang` (UID 1017) | Your campus account; also the NFS server |
| `ngas-jumphost` | `jumphost`, CT 119 on ngas | `root` | Password: see ajamian's quickstart |

Your Mac's key (`~/.ssh/id_ed25519`) is installed on every hop, so `ssh <alias>` needs no
password. The aliases are defined in `~/.ssh/config`; a backup of the
pre-setup config is at `~/.ssh/config.bak-2026-12-03`. Older `mi-*` entries
in that file are unchanged.

### max-fpga1: the FPGA NIC host (nga3, VM 210)

- **Device:** Alveo U250, host PCI `0000:b8:00` (IOMMU group 38), passed in
  as `hostpci0: 0000:b8:00,pcie=1`. Guest sees it at `01:00.0` (`10ee:903f`,
  PF0) and `01:00.1` (`10ee:913f`, PF1); each has a 256K and a 4M BAR.
- **Bitstream:** ajamian's prebuilt OpenNIC (2 CMAC ports, 2 PFs), loaded
  over JTAG. **Volatile:** if nga3 power-cycles, the card falls back to its
  golden image (`10ee:d004`) and must be reloaded over JTAG.
- **Driver:** `open-nic-driver` at commit `3de2269`, built in
  `~/open-nic-driver` (`onic.ko`, for kernel `5.15.0-204-generic`; rebuild
  with `make` after a kernel update).
- **Interfaces:** `enp1s0f0` (port 0) and `enp1s0f1` (port 1), MACs
  `00:0a:35:…`, random on every driver load. No QEMU guest agent, so the IP is only
  visible in the VM console.
- Installed: `build-essential`, kernel headers, `git`, `iperf3`, `tcpdump`.

### max-dev-4: the BlueField-3 host (nga4)

- **Device:** the whole BlueField-3 at host PCI `0000:16:00`, all functions,
  PCIe (machine type q35). Taken over from `bilalproject4` (VM 181) with
  permission. Guest sees:
  - `01:00.0`: BF3 port 0 (`15b3:a2dc`), `mlx5_core`, `enp1s0f0np0`, MAC `e8:9e:49:c8:dc:20`
  - `01:00.1`: BF3 port 1 (`15b3:a2dc`), `mlx5_core`, `enp1s0f1np1`, MAC `e8:9e:49:c8:dc:21`
  - `01:00.2`: BF3 SoC Management Interface (`15b3:c2d5`), no driver
    (needs NVIDIA DOCA-Host; only for managing the Arm side)
- Ubuntu's own `mlx5_core` driver handles both ports at 100 Gb/s; no
  DOCA/MLNX_OFED installed.
- Installed: `iperf3`.

### max-dev-5: the Vivado build VM (nga5)

- **NFS** (in `/etc/fstab`, `hard` + `x-systemd.automount`):
  - `ngas.eecs.umich.edu:/shared/tools` → `/shared/tools` (read-only; Vivado installs)
  - `ngas.eecs.umich.edu:/shared/mhtang` → `/shared/mhtang` (read-write, owned by UID 1017; build outputs)
  - Never source anything on `/shared` from `.bashrc`: if ngas is down, the
    shell hangs.
- **Vivado 2022.1** (with Vitis HLS) from `/shared/tools/Xilinx/Vivado/2022.1`.
  `libtinfo5` installed so it starts.
- **License:** `XILINXD_LICENSE_FILE=2100@192.168.111.28` in
  `/etc/environment` (ajamian's FlexLM server, CT 215 on ngas). Covers Vivado
  Enterprise and the CMAC IP (`cmac_usplus`).
- **GUI:** xpra 7.0 (from xpra.org's repo) at `/usr/bin/xpra`. From the Mac:
  `vivado@ max-dev-5 -p <project>` (wrapper in `~/.zsh/vivado-at.zsh`,
  sourced in `~/.zshrc`; the Xpra app is in `/Applications`). Projects live in
  `~/projects/<name>`, builds in `/shared/mhtang/build/<name>`.
  - A test project, `test`, exists. Its xpra session may still be live on
    `:100`; close it with `ssh max-dev-5 xpra stop :100`.
- `git` user name and email set (copied from the Mac).
- A spare sudo user `tmpadmin` was created for the UID renumbering; it can be removed
  (`sudo userdel -r tmpadmin`).

### max-hw-server1: the JTAG server (nga1, CT 218)

- **Device:** the U250's JTAG USB cable (FTDI FT4232H, `0403:6011`), passed
  in as `dev0: /dev/bus/usb/001/003,mode=0666`. The bus/device number
  changes if nga1 reboots or the cable is replugged: find it with
  `lsusb -d 0403:6011` on nga1 and redo `pct set 218 --dev0 …`.
- `hw_server` 2022.1 plus `libxftdi.so` and `libusb-1.0.so.0` in `/opt/hw_server/`.
- **hw_server is not a service.** After a container restart:
  ```bash
  ssh max-hw-server1 'pgrep -a hw_server || LD_LIBRARY_PATH=/opt/hw_server /opt/hw_server/hw_server -d'
  ```
  It listens on TCP 3121. Vivado target: `Xilinx A-U250-P64G FT4232H 22000321B05GA` → `xcu250`.
- Check from max-dev-5:
  ```bash
  source /shared/tools/Xilinx/Vivado/2022.1/settings64.sh
  xsdb -eval 'connect -url tcp:192.168.56.59:3121; puts [jtag targets]'
  ```

## The BF3 ↔ U250 link

| Link | U250 side (max-fpga1) | BF3 side (max-dev-4) |
|---|---|---|
| 0 | `enp1s0f0` = **10.99.0.3/24** | `enp1s0f0np0` = **10.99.0.4/24** |
| 1 | `enp1s0f1` = **10.99.1.3/24** | `enp1s0f1np1` = **10.99.1.4/24** |

The mapping was found by bringing the BF3 ports up and capturing their MACs on each U250
port.

**Results (2026-12-03):**
- Ping: 0% loss on both links, both directions, RTT about 0.3 ms.
- iperf3, BF3 → U250 over link 0, MTU 1500, untuned: **10.0 Gb/s** with 1 stream and
  **11.1 Gb/s** with 8 streams, with many retransmits. A baseline only.

**Not persistent.** After a reboot of max-fpga1 or max-dev-4, redo:
```bash
# max-fpga1
sudo insmod ~/open-nic-driver/onic.ko
sudo ip link set enp1s0f0 up; sudo ip link set enp1s0f1 up
sudo ip addr add 10.99.0.3/24 dev enp1s0f0; sudo ip addr add 10.99.1.3/24 dev enp1s0f1
# max-dev-4
sudo ip link set enp1s0f0np0 up; sudo ip link set enp1s0f1np1 up
sudo ip addr add 10.99.0.4/24 dev enp1s0f0np0; sudo ip addr add 10.99.1.4/24 dev enp1s0f1np1
```
Before `insmod`, the card should answer register reads: BAR0 offset 0 of
`/sys/bus/pci/devices/0000:01:00.0/resource0` reads `0x1fd30001`. If it reads
`0xffffffff`, don't load the driver; it would oops.

## Status vs. the quickstart

| Step | Status |
|---|---|
| Setup 1: Access | ✅ (the PCIe link-speed check `sudo lspci -vv -d 10ee: \| grep LnkSta` hasn't been run yet; expect 8GT/s x16) |
| Setup 2: Dev VM | ✅ max-dev-5, `mhtang` = UID 1017 |
| Setup 3: NFS | ✅ |
| Setup 4: Vivado GUI | ✅ |
| Setup 5: Licenses | ✅ variable set and server reachable; CMAC `write_bitstream` not yet tested |
| Setup 6: JTAG container | ✅ `jtag targets` lists the U250 |
| OpenNIC build | ⏭ skipped for now: the card already runs ajamian's OpenNIC |
| Load bitstream | ⏭ not needed yet |
| Driver bring-up | ✅ |
| Try it out | ✅ ping and iperf3 to the BF3 |

## Next steps

- **Goal 1:** define what the experiment measures. Then tune (MTU 9000,
  more queues, IRQ affinity) or replace iperf3 (DPDK or RDMA sender on the BF3,
  counters on the FPGA side).
- **Goal 2:** build OpenNIC from source on max-dev-5 (about 90 min, in tmux):
  `open-nic-shell` at `940907f`, `-board au250 -num_cmac_port 2
  -num_phys_func 2`, build dir `/shared/mhtang/build/opennic`. Custom logic
  goes in the user plugins (`box_250mhz`, `box_322mhz`). To load it: shut
  down max-fpga1, program over JTAG (never flash), then remove and rescan
  `b8:00.0`/`.1` on nga3, start max-fpga1, `insmod`.

## Rules (from ajamian's brief)

- Shared cluster: read-only commands are always fine; state any change and get an OK first.
- Never touch other users' VMs or containers (e.g. `ajamian-*`, VM 203). Never reboot a node.
- No compute on nga1. Program the U250 over **JTAG only**; never write its flash.
- Ask **ajamian** about `/shared/tools`, missing licenses, or the license server.
  Ask **Shahbaz** about cabling.
