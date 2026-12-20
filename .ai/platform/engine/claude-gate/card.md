---
type: Guide
description: Engine part claude-gate - the owner's lane 2 toggle and judge for `ssh pve|asus` and lane 3 owner approval; routed to the gate folder and standard host-access.
domain: agent-factory
code_refs: [.ai/platform/engine/claude-gate/kod/**]
docs: [.ai/platform/engine/claude-gate/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T21:30:34Z}
stale_after: "2027-03-04"
---
# Engine part: claude-gate

Part of [engine](../card.md). Listed in `.ai/domains/platform/domena.yaml` (context `host-access`); the engine depends on it for host commands. Runs on the [pve-control](okf:infra/compute/pve-control) plane and ASUS. Detail stays in the gate folder [claude-gate](../../services/claude-gate/agent/card.md); lane rules in standard [host-access](../../standards/host-access/card.md). Sources in brackets.

## Facts
- Account `claude` on `pve` and ASUS; lane 2 is open only while the owner's Homepage toggle is on (off by default, expiring). [gate folder claude-gate]
- Lane 2 `ssh pve|asus <cmd>`: hard rules → read list → Jev judge; logged; snapshot before the first change; `lane2-mode` `shadow` runs nothing. [gate folder claude-gate]
- Lane 3 `ssh pve-ask|asus-ask`: a separate key and an owner click. [gate folder claude-gate]
- `.ai/platform/engine/claude-gate/kod/**` is class C; the owner installs and restarts the gate. [gate folder claude-gate; `CLAUDE.md` „Changes to the repo”]
- Lane 1 `ssh pve-op <op>` needs no toggle and comes first. [standard host-access]

## Do
- Add `# HOM-xx` to lane 2 and 3 commands; combine lane 3 steps into one call with checks before and after. [`CLAUDE.md` „Host access”]

## Don't
- Never rephrase a command lane 2 stopped; never bypass the toggle. [gate folder claude-gate]
- Never install or restart claude-gate yourself. [gate folder claude-gate]

## Check
- `python3 .ai/platform/engine/claude-gate/kod/test_claude_gate.py`; `ssh pve-op drift` row `claude-gate`. [gate folder claude-gate]
