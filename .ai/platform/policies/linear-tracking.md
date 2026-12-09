---
type: Policy
title: Everything is tracked in Linear
description: Every task, including follow-ups, is a HOM issue with project, labels and status, updated as work goes.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-07T00:30:00Z}
sources:
  - {id: CLAUDE.md, resource: "https://github.com/pawellinkshell/homelab/blob/main/CLAUDE.md"}
---
# Policy: Everything is tracked in Linear

## Rules
- Create (or find) the issue before work: project, `Obszar` label, type label (Feature/Improvement/Bug, Pomysł for ideas), status.
- Comment at each stage (claim, PR link, checkpoint with done/left/branch), set the status at the end.
- Free plan: at most 250 active issues; archive issues finished more than 24 h ago (owner 2026-12-06, HOM-1128; was 3 days, HOM-1003).
- Agent detail goes into the collapsible „Agent notes” section, in English.

## Why
The owner tracks everything in Linear and wants it current every time.

## Check
- The issue has a project, both labels and a comment with the PR link.
