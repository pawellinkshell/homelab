---
type: Module
description: claude-gate on pve and ASUS: owner toggle for lane 2 `ssh pve|asus`, hard rules, read list, Jev judge, log and snapshot; owner installs.
code_refs: [.ai/platform/engine/claude-gate/kod/**, .ai/platform/services/claude-gate/agent/events.yaml, .ai/platform/services/claude-gate/agent/invariants.yaml, .ai/platform/services/claude-gate/agent/agent.yaml]
docs: [.ai/platform/engine/claude-gate/kod/README.md, docs/claude-gate.md]
generated: {by: claude-code/homelab, at: 2026-12-18T14:50:04Z}
stale_after: "2027-02-22"
---
# claude-gate (lane 2 toggle and judge on pve and ASUS) (gate agent card)

Narrow gate agent (HOM-516). Rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`. Services on this host keep their own folders.

## Facts
- Account `claude` on pve and ASUS with sudo; use is decided by the owner's Homepage toggle (AI → Claude), off by default, expiring (1 h, 4 h, ...).
- Lane 2 `ssh pve|asus <cmd>`: hard rules → read list → Jev; logged; snapshot before the first change; `/etc/claude-gate/lane2-mode` = `shadow` runs nothing.
- Lane 3 `ssh pve-ask|asus-ask`: a separate key, owner click in Claude Code.
- `claude-gate.py` + `claude-gate.service`; also writes owner ASUS button requests (HOM-272). `pve-op drift` compares its pve files (kind owner).
- `.ai/platform/engine/claude-gate/kod/**` is class C; the owner installs and restarts it.
- Key lines on the hosts (HOM-714): CT 103 `from="192.168.51.15"`; the owner's laptop WSL has its own lane 2/3 lines with `from="192.168.51.28"` on `pve` and, since 2026-12-12, on ASUS (HOM-1516). The tile names only CT 103/104 callers (`claude-gate.py`), laptop calls show the address.

## Do
1. Change rules in `claude-gate.py` with tests (`test_claude_gate.py`) in a PR; the owner merges and installs.

## Don't
- Never rephrase a command lane 2 stopped; never bypass the toggle.
- Never install or restart claude-gate yourself.

## Check
- `python3 .ai/platform/engine/claude-gate/kod/test_claude_gate.py`; `ssh pve-op drift` row `claude-gate`.

## Glossary
- pas 2/3: lane 2 (toggle + judge) / lane 3 (owner click).
- shadow: lane 2 logs but runs nothing.
- Jev: the second-opinion judge model.
