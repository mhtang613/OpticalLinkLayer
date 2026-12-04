# FPGA builds

Bitstreams are not copied here: each is about 50 MB, and they live on the shared build
storage. Check a copy's identity with `md5sum`.

| Build | Bitstream (on max-dev-5) | md5 | Used for |
|---|---|---|---|
| stock OpenNIC | `/shared/mhtang/build/opennic/stock-artifacts/open_nic_shell.bit` | `d1026468866692bccf0c8abdbeb58fbb` | baseline sanity check |
| v1 (link monitor, ID 0x4C4D0001) | `/shared/mhtang/build/opennic-lm/v1-artifacts/open_nic_shell.bit` | `b20cba953e2373bc41665aefa2b71a2b` | experiment 1 |
| v2 (ID 0x4C4D0002, MODE bits 0–6) | `/shared/mhtang/build/opennic-lm/v2-artifacts/open_nic_shell.bit` | `7b891d3b54f1ce92776bc5c543d5af9d` | experiment 2, V-all |

**Source.** `../opennic_link_monitor.patch` is the full change against upstream open-nic-shell
commit `940907f` (https://github.com/Xilinx/open-nic-shell), as of the v2 build:
`git diff 940907f` in `max-dev-5:~/projects/open-nic-shell-lm`, including the uncommitted v2 edits.
It touches 7 files, the same ones as `../src` and `../sim`.
Apply it with `git apply` on a checkout of `940907f`. Then build with `../build_lm.sh` and
program with `../program.tcl` over JTAG.

**Timing closure (v2).** The default strategy failed by WNS −0.110 ns (`timing_summaries.txt`).
The failing paths are in the QDMA h2c_data_aligner at 250 MHz, not in the link monitor.
`v2/physopt.tcl` (post-route phys_opt) reached −0.050. `v2/impl_strategies.tcl` reran
implementation with Performance_ExtraTimingOpt and passed (WNS +0.060); that run's bitstream
is the v2 one.

Contents:
- `timing_summaries.txt`: the Design Timing Summary section of each routed timing report
  (the full reports are ~10 MB each and stay on max-dev-5).
- `*/open_nic_shell_utilization_placed.rpt`: utilization for each build.
- `v1/`, `v2/build-lm.log`: build logs.
- `v2/impl_strategies.*`, `v2/physopt.*`: the timing-closure scripts and their logs.
