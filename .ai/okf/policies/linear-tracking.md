---
type: Policy
title: Everything is tracked in Linear
description: Every task, including follow-ups, is a HOM issue with project, labels and status, updated as work goes.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-04T23:25:00Z}
sources:
  - {id: CLAUDE.md, resource: "https://github.com/pawellinkshell/homelab/blob/main/CLAUDE.md"}
---
# Policy: Everything is tracked in Linear
Copy that applies (HOM-1014): [platform/policies/linear-tracking](../../platform/policies/linear-tracking.md); a rule change goes there and the same PR mirrors it here.

## Rules
- Create (or find) the issue before work: project, `Obszar` label, type label (Feature/Improvement/Bug, Pomysł for ideas), status.
- Comment at each stage (claim, PR link, checkpoint with done/left/branch), set the status at the end.
- Free plan: at most 250 active issues; archive issues finished more than 3 days ago.
- Agent detail goes into the collapsible „Agent notes” section, in English.

## Why
The owner tracks everything in Linear and wants it current every time.

## Check
- The issue has a project, both labels and a comment with the PR link.
