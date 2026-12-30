---
type: host
node: okf:infra/nodes/lenovo
ip: 192.168.51.10
description: Compute unit pve-control - the Proxmox control plane, not a guest - PVE on `pve`, PBS on `pbs` and the root lanes pve-op and claude-gate.
domain: platform
code_refs: [.ai/platform/services/pve-op/kod/README.md, .ai/platform/engine/claude-gate/kod/README.md, .ai/orca/host-op/hostop.py]
docs: [.ai/infra/nodes/lenovo/kod/README.md, .ai/platform/services/pve-op/kod/README.md, .ai/platform/engine/claude-gate/kod/README.md, .ai/infra/nodes/asus/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-30T16:35:39Z}
stale_after: "2027-03-04"
---
# Compute `pve-control`: Proxmox control plane

Tier 0 compute unit of [infra](okf:infra): what runs as root on the hypervisors themselves, not inside a guest. It has `type: host` and no `vmid` (compute contract in `.ai/okf-format.md`), so no stack points at it and `service_facts.py` writes no Runtime section from it. Nodes: [lenovo](okf:infra/nodes/lenovo) (`pve`), [asus](okf:infra/nodes/asus) (`pbs`). `.ai/platform/services/pve-op/kod/**`, `.ai/platform/engine/claude-gate/kod/**` and `.ai/orca/host-op/**` are class C (owner merges): this card only points at them. Host agent folders: [pve](../../../platform/services/pve/agent/card.md), [pbs](../../../platform/services/pbs/agent/card.md), [pve-op](../../../platform/services/pve-op/agent/card.md). Sources in brackets.

## Facts
- Proxmox VE on `pve` (`192.168.51.10`): GUI `https://pve.home:8006`, `root@pam` with TOTP; agents never use the GUI. [`.ai/infra/nodes/lenovo/kod/README.md` „Dostęp i bezpieczeństwo hosta”]
- Proxmox VE + PBS on `pbs` (`192.168.51.14`, PBS GUI `:8007`), on only in the nightly window; no pve-op there. [`.ai/infra/nodes/asus/kod/README.md`; node [asus](okf:infra/nodes/asus)]
- Lane 1 `pve-op`: `/usr/local/sbin/pve-op` runs as root only the ops of `/etc/pve-op/policy.toml`, called from CT 103 and CT 104 with a forced-command key (account `pve-agent`); `enforce` since 2026-11-11, daily limit, log `/var/log/pve-op.jsonl`; `deploy` installs from `origin/main` only. [`.ai/infra/nodes/lenovo/kod/README.md` „pve-op (host `pve`)”; `.ai/platform/services/pve-op/kod/README.md`]
- Lane 2/3 `claude-gate` (`192.168.51.10:8765`): judges the agent's root commands on `pve` and `pbs` while the owner's panel toggle is on; decisions in `/var/lib/claude-gate/decisions.jsonl`. [`.ai/infra/nodes/lenovo/kod/README.md` „claude-gate (host `pve`)”; `.ai/platform/engine/claude-gate/kod/README.md`]
- Host-op (`.ai/orca/host-op/hostop.py`, Orca workflow `host-op`): checks a plan of pve-op ops, requires a review pinned to its hash that passes `werdykt` (matrix rows; root-owned copy next to the installed `hostop.py`, missing = refusal, HOM-2138), then runs each op via `ssh pve-op` from CT 104; agents there cannot run ssh themselves. [`.ai/orca/host-op/hostop.py` docstring]
- Guest lifecycle (create, resize, network, delete) is not in any pipeline: owner over lane 3, with `deploy/<x>/utworz-ct.sh` where one exists. [card [host-access](../../../okf/host-access.md)]

## Do
1. Read-only first: `ssh pve-op help`, `ssh pve-op can-i <op>`, `ssh pve-op diag pve config`.

## Don't
- Never edit `.ai/platform/services/pve-op/kod/`, `.ai/platform/engine/claude-gate/kod/` or `.ai/orca/host-op/` in an agent PR without the owner merge (class C).

## Check
- `ssh pve-op recent 20`.
