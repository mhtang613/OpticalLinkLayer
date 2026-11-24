---
name: experiment-log
description: Record an experiment as a new entry in simulator/LOG.md in the OpticalLinkLayer folder. Use after every simulation or testbed experiment is run, or when the user asks to log, record, or write up results.
---

# Experiment log entry

Every experiment gets one entry in `simulator/LOG.md`. The reader
is the user or a collaborator months later, without the conversation: they must
be able to tell what was run, what came out, how far to trust it, and how to
run it again.

## Before writing

1. **Re-read the outputs.** Take every number from the files the run produced
   (for the OCS scenarios: `simulator/High-Precision-Congestion-Control/simulation/mix/ocs/out/<scenario>_report.txt`,
   `_events.txt`, `_fct.txt`). Do not write numbers from memory or from an
   earlier run. If the outputs are stale or missing, rerun first.
2. **Read the inputs that define the setup** (config, profile, schedule, and
   flow files) so the setup table states what was actually used.
3. **Record the code version:** this repository's commit (`git rev-parse
   --short HEAD`, run in the OpticalLinkLayer folder) and whether there are
   uncommitted changes under `simulator/` (`git status --short`). The
   simulator is a copy of upstream HPCC commit `9f4be2a` plus our changes and
   has no git history of its own.
4. **Read the existing `LOG.md`** to match its format and to see which earlier
   entry this one should be compared with.

## Naming and placement

- Entry heading: `## MM-DD-YY_<label>`, for example `## 11-24-26_initial`.
  Use the name the user gives. If they give none, use the run date and a
  short lowercase label for what changed, and say which name you chose.
- Append at the end; newest entry last, separated by `---`.
- Do not change earlier entries. If a new run shows an old entry was wrong,
  say so in the new entry and add a one-line pointer under the old one.

## Entry structure

Use these sections in this order. Drop one only if it has nothing to say.

1. **Date** (full, `YYYY-MM-DD`) and **Summary**: three or four sentences with
   the headline numbers and how far they can be trusted. A reader who stops
   here should have the result.
2. **What the experiment tests:** the question, what is modelled, and which
   scenario to read first.
3. **Setup:** a table of every parameter that affects the result (code
   version, topology, rates, switching time, timeouts, profiles). For each
   timing value, give its source: testbed measurement, proposal, fitted, or
   assumption.
4. **Main result:** one table for the main scenario, one column per NIC or
   host, one row per stage, with subtotal and total rows in bold. State the
   unit once above the table. Follow it with run totals (flows completed,
   drops, failures) and then observations.
5. **Other scenarios:** one row each: what differs from the main scenario,
   the key times, the outcome. Notes below the table for anything that needs
   a sentence.
6. **Checks:** what was verified (regression against the bundled example, no
   hung flows) and what was not (for example, unit tests not rerun).
7. **How to reproduce:** the exact commands, from which folder, and a table of
   input and output files. Say whether the run is deterministic.
8. **Limitations:** what is a placeholder, fitted, idealised, or covered by a
   single sample.

For any entry after the first, add what changed since the previous entry
(code, parameters, scenarios) to the summary, and compare headline numbers
with that entry where they are comparable.

## Rules for the content

- **Separate measurement from placeholder.** If timings are assumptions, say
  so in the summary and in the limitations, and say what the numbers do show.
- **Explain, do not only report.** Observations say why a number is what it
  is (which stage dominates, which sums equal a configured value).
- **Flag artefacts.** If a result follows from how the test was set up rather
  than from the system (identical totals because all flows were posted at the
  same instant), say so and give the real range.
- **Check the arithmetic.** Stage rows must add up to the subtotals, and
  subtotals to the total. Explain any difference.
- **Claim only what was observed.** No run times, pass counts, or behaviour
  that was not seen in this run. State what was skipped.
- **Define terms and units.** Name stages in words on first use and give
  units for every number.
- **Give baselines.** Put a recovery time next to the undisturbed value so
  the size of the effect is visible.

## After writing

Tell the user the entry name, link `LOG.md`, and give the headline result and
its main caveat in two or three sentences.
