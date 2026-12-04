---
name: testbed-log
description: Record every testbed implementation and experiment (setup, test, results, reproduction steps) as an entry in testbed/LOG.md in the OpticalLinkLayer folder. Use after every hardware change (RTL, bitstream, driver, VM or cabling setup), every test or measurement run on the U250/BF3 testbed, and whenever the user asks to log or write up testbed work. For simulator experiments use experiment-log (simulator/LOG.md) instead.
---

# Testbed log entry

Every implementation step and every experiment on the hardware testbed
(U250 FPGA NIC on max-fpga1, BF3 on max-dev-4, builds on max-dev-5, JTAG on
max-hw-server1) gets one entry in `testbed/LOG.md`. The reader is Max or a
collaborator months later, without the conversation: they must be able to tell
what was built or run, what came out, how far to trust it, and how to redo it.

`testbed/PLAN.md` holds the plan and a running summary; `testbed/SETUP.md`
holds machine details and passwords (kept out of git). LOG.md is the
detailed, append-only record. Never copy passwords into LOG.md.

## When to write an entry

- **Implementation**: new or changed RTL, a bitstream build, a bitstream load,
  driver or tool changes, VM/container/cabling changes that affect experiments.
- **Experiment or test**: any measurement or check run on the testbed,
  including failed or aborted runs (say why they failed).

Write the entry as soon as the step is done, from the actual outputs, not
from memory. One entry per logical step; a batch of runs with one setup is one
entry.

## Before writing

1. **Re-read the outputs** (result files, logs, build reports). Take every
   number from them. If they are missing or stale, rerun first.
2. **Record versions**: the open-nic-shell branch and commit on max-dev-5
   (`git -C ~/projects/open-nic-shell-lm log --oneline -1`), the bitstream
   loaded on the card (path and build date), the onic driver commit, and this
   repository's commit plus whether `testbed/` has uncommitted changes.
3. **Read the existing LOG.md** to match its format and find the entry this
   one builds on or should be compared with.

## Naming and placement

- Heading: `## MM-DD-YY_<label>`, for example `## 12-04-26_exp1-baseline`.
  Use the name the user gives; otherwise the date and a short lowercase label,
  and tell the user which name you chose.
- Each entry starts with a type tag on the first line: `**Type:** implementation`
  or `**Type:** experiment`.
- Append at the end, newest last, separated by `---`. If LOG.md does not
  exist, create it with a one-paragraph header explaining what it is.
- Do not change earlier entries. If a new result shows an old entry was wrong,
  say so in the new entry and add a one-line pointer under the old one.

## Entry structure

Use these sections in this order; drop one only if it has nothing to say.

1. **Date** (`YYYY-MM-DD`) and **Summary**: three or four sentences with the
   outcome and headline numbers, and how far to trust them.
2. **Goal**: what the step implements or what the experiment tests, and how it
   relates to `testbed/PLAN.md` (which step or experiment).
3. **Setup**: a table of everything that affects the result: machines and
   bitstream/commit, link and cable, peer (BF3) settings, link_monitor MODE,
   dark times, repetitions, traffic, tools and their versions.
4. **What was done**: for implementations, the changes (files, modules, IP
   settings) and why; for experiments, the procedure.
5. **Results**: tables with units stated once above each table. For
   recovery measurements: one row per stage, median/min/max and n, times
   relative to a stated reference (for example "ms after the cut ends").
   For builds: pass/fail, timing (WNS/WHS), resource use, build time.
   Follow with observations that explain the numbers.
6. **Checks**: what was verified (testbench passed, timing met, link came
   back, driver loaded) and what was not.
7. **How to reproduce**: exact commands, the machine and folder for each, and
   a table of input and output files (paths in this repo and on the VMs).
8. **Limitations and open questions**: single samples, crude methods,
   confounds (for example, the BF3 dominating recovery), anything assumed.

## Rules for the content

- **Separate measurement from assumption.** Say which numbers were measured
  on hardware, which in simulation, and which are expectations.
- **Explain, don't only report**: which stage dominates and why.
- **Flag artefacts**: results that follow from how the test was set up (for
  example, a host-side link-down that never reached the physical link).
- **Check the arithmetic** of any stage sums or totals.
- **Claim only what was observed**; state what was skipped.
- **Give baselines**: compare with the previous comparable entry or the stock
  design.

## After writing

Tell the user the entry name, link `testbed/LOG.md`, and give the headline
and its main caveat in two or three sentences.
