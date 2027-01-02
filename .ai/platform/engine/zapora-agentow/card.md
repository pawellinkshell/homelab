---
type: Guide
description: Engine part zapora-agentow - PVE egress firewall rules of the agent CTs 103 and 104 that force them through the read-only gate; class C, 103.fw deployed by pve-op, the rest by the owner.
domain: platform
code_refs: [.ai/platform/engine/zapora-agentow/kod/**]
docs: [.ai/platform/engine/bramka/kod/README.md, .ai/infra/nodes/network/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T01:13:00Z}
stale_after: "2027-03-18"
---
# Engine part: zapora-agentow (egress firewall of the agents)

Part of [engine](../card.md). The gate behind it is the part [bramka](../bramka/card.md); this card only routes. Sources in brackets.

## Facts
- Rule files: `103.fw` and `104.fw` (per CT, outbound allow-list), `cluster.fw` (firewall on, policy ACCEPT), `host.fw` (host firewall off). On since 2026-12-05. [`kod/*.fw`; `kod/README.md`]
- The host reads root-owned copies under `/etc/pve/`, never the repo path. `103.fw` is installed by `ssh pve-op deploy zapora-agentow` after the owner's class C merge (HOM-2248); the owner copies `104.fw`, `cluster.fw` and `host.fw` from the pve-op mirror. A path change alone needs no new copy. [`kod/manifest.json`; `kod/README.md` „Włączenie”, „Zmiana reguł”]
- Every open door with its reason is a row of the table in the README. [`kod/README.md`]
- CT 103 only: Paperless `.12:8000` and Immich `.12:2283` are open for the smoke login test of the `agent-e2e` account (stack `logowanie`, owner consent 21.12, HOM-642/HOM-1943); data reads still go through the gate. [`kod/103.fw`; `.ai/platform/services/smoke/kod/zapora.py`]

## Do
- New exception: rule in `kod/10x.fw`, the probe in `.ai/platform/services/smoke/kod/zapora.py` (an app door comes from the unit's `module.yaml`: check kinds `http`, `wyoming`, `smoke.login`, page offers) and a README row in one PR, then a merge ask. After the merge: `103.fw` from CT 104 with `deploy`, wait 15 s, `zapora.py` in CT 103, any ❌ = `deploy-rollback zapora-agentow`; `104.fw` needs an owner ask with the `put` command.

## Don't
- Never apply or loosen a rule without the owner's merge: the folder is class C, and renowacja never deploys it (`RECZNE`). [`.ai/platform/engine/pr-flow/kod/klasy.json`]

## Check
- `python3 .ai/platform/services/smoke/kod/test_zapora.py`: probes and rule files agree.
- Live, from CT 103 and CT 104: `python3 .ai/platform/services/smoke/kod/zapora.py` without ❌.
- Every 30 min from CT 103: smoke stack `zapora-agentow` (one closed port paired with an open one on `pve`, HOM-2018); `104.fw` is not covered.
