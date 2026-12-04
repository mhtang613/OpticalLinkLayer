---
name: notify-email
description: Email Max (mhtang@umich.edu) when a long-running task finishes (builds, experiments, simulations, anything that ran in the background or took more than a few minutes) or when Claude needs Max to do something (a command needing his password, a Proxmox GUI action, a decision). Use every time either happens in the OpticalLinkLayer work, without being asked again.
---

# Email notifications for Max

Max asked (2026-12-04) to be emailed whenever a long-running task finishes or
when Claude needs him to act, so he doesn't have to watch the terminal.

## When to send

- **A long-running task finished**, successfully or not: a Vivado build, a
  bitstream load, an experiment batch, a simulation sweep, a background job,
  or anything else that ran for more than a few minutes. Send one email per
  task outcome, not one per step inside it.
- **Claude needs Max**: a command that needs his password or console access
  (Proxmox GUI, a node's root shell, `sudo` on a VM whose password Claude
  doesn't have), a decision only he can make, or a question blocking progress.
  Send it at the moment Claude stops to wait, alongside the question in the
  terminal.

Don't email for routine progress, for short tasks Max is watching, or twice
for the same event.

## How to send

Use the Gmail connector's `send_message` tool (`mcp__claude_ai_Gmail__send_message`;
load it with ToolSearch first if it is deferred):

- `to`: `["mhtang@umich.edu"]`. Only this address; never CC anyone else.
- `subject`: starts with `[OLL]`, then the outcome in a few words, for example
  `[OLL] link-monitor build finished: timing met` or
  `[OLL] Action needed: shut down max-fpga1`.
- `body`: plain text, no Markdown. Keep it short and self-contained, since he may
  read it on his phone without the terminal:
  1. What finished or what is needed, in one or two sentences.
  2. For a finished task: the result and key numbers (pass/fail, timing, headline
     measurements), and where the outputs are (paths).
  3. For an action: the exact steps or commands, where to run each one
     (which machine or GUI), and what Claude will do once it is done.
  4. What Claude will do next, or that it is waiting.

## Rules

- **Never put passwords, keys, or license contents in an email**, even ones Max
  shared in the conversation. Refer to them ("your max-fpga1 sudo password").
- Don't include other people's data (other users' VMs, names beyond what's
  needed).
- If sending fails (the connector isn't authorized or the tool errors), say so
  in the terminal once and continue; don't retry in a loop.
- Mention in the terminal reply that an email was sent.
