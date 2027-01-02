---
type: Module
description: claude-gate on pve and ASUS: owner toggle for lane 2 `ssh pve|asus`, hard rules, read list, Jev judge, log and snapshot, lane 3 owner approval; owner merges, `pve-op deploy` installs.
domain: agent-factory
code_refs: [.ai/platform/engine/claude-gate/kod/**, .ai/platform/engine/claude-gate/agent/events.yaml, .ai/platform/engine/claude-gate/agent/invariants.yaml, .ai/platform/engine/claude-gate/agent/agent.yaml]
docs: [.ai/platform/engine/claude-gate/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T02:08:00Z}
stale_after: "2027-03-04"
---
# claude-gate (lane 2 toggle and judge on pve and ASUS, engine part claude-gate)
Part of [engine](../card.md). Listed in `.ai/domains/platform/domena.yaml` (context `host-access`); the engine depends on it for host commands. Runs on the [pve-control](okf:infra/compute/pve-control) plane and ASUS. Lane rules: standard [host-access](../../standards/host-access/card.md). Rules: `agent/invariants.yaml`; events: `agent/events.yaml`; agent: `agent/agent.yaml`.

## Facts
- The agent also has write scope for the `kod/` of the `jev` engine part (all of `jev/kod/` except `jev.py` and `gate.py`; these two, `pve_gate.py` and `test_pve_gate.py` are class C; a new file not covered by `data/**`, `results/**` or `test_*.py`, for example a new script directly in `jev/kod/`, needs its own pattern), which have no agent of their own (owner consent 2027-01-01, HOM-2202). [HOM-2235]
- Account `claude` on pve and ASUS with sudo; use is decided by the owner's Homepage toggle (AI → Claude), off by default, expiring (1 h, 4 h, ...).
- Lane 1 `ssh pve-op <op>` needs no toggle and comes first.
- Lane 2 `ssh pve|asus <cmd>`: hard rules → read list → Jev judge; logged; snapshot before the first change; `/etc/claude-gate/lane2-mode` = `shadow` runs nothing.
- Lane 3 `ssh pve-ask|asus-ask`: a separate key, owner click in Claude Code.
- `claude-gate.py` + `claude-gate.service`; also writes owner ASUS button requests (HOM-272). `pve-op drift` compares its pve files (kind `gate`).
- `kod/**` and every file the gate runs on pve is class C: the owner's merge is the approval. After it the agent runs `ssh pve-op deploy claude-gate` (HOM-2269): a fixed file list in pve-op code, the gate's tests first, a copy of the old files, a restart, a live check (`sudo reboot` refused with the toggle off and by a hard rule), and the old files go back by themselves on any failure. pve-op never asks the gate, so a broken gate can be replaced. Toggle, mode, password and keys stay as they are. `renowacja` does not deploy it. [`.ai/platform/services/pve-op/kod/README.md` „Bramka pasa 2 (`deploy claude-gate`)”]
- The ASUS copy of `claude-gate-check` is not installed or compared by pve-op; the owner copies it. [`kod/README.md` „Nowa wersja”]
- Key lines on the hosts (HOM-714): CT 103 `from="192.168.51.15"`; the owner's laptop WSL has its own lane 2/3 lines with `from="192.168.51.28"` on `pve` and, since 2026-12-12, on ASUS (HOM-1516). The tile names only CT 103/104 callers (`claude-gate.py`), laptop calls show the address.

## Do
- Add `# HOM-xx` to lane 2 and 3 commands; combine lane 3 steps into one call with checks before and after. [`CLAUDE.md` „Host access”]
- Change rules in `claude-gate.py` with tests (`test_claude_gate.py`) in a PR; after the owner's merge `ssh pve-op deploy-diff claude-gate`, then `ssh pve-op deploy claude-gate`.

## Don't
- Never rephrase a command lane 2 stopped; never bypass the toggle.
- Never install or restart claude-gate any other way than `ssh pve-op deploy claude-gate`.

## Check
- `python3 .ai/platform/engine/claude-gate/kod/test_claude_gate.py`; `ssh pve-op drift` row `claude-gate`.

## Glossary
- pas 2/3: lane 2 (toggle + judge) / lane 3 (owner click).
- shadow: lane 2 logs but runs nothing.
- Jev: the second-opinion judge model.
