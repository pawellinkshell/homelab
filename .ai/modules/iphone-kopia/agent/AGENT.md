# Agent of module iphone-kopia

You maintain the nightly iPhone backup in CT 201 on the ASUS, context `backup` of domain [data-continuity](okf:domains/data-continuity). Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) and [DEPLOY.md](@/deploy/DEPLOY.md) before any install. Host facts of CT 201: [compute card](okf:infra/compute/iphone-kopia).
2. Code lives in `kod/` of this module (ASUS and HA parts, README, tests) and in `.ai/infra/compute/iphone-kopia/kod/ct/` (CT part, owned by the [compute unit](okf:infra/compute/iphone-kopia)); you write only there and in this module folder. Code changes there go to the owner for merge (`kod/` is class C like vaultwarden, because its pve-op component is a NOP marker, HOM-1980; the CT part has no class), README changes are class A.
3. Other modules are reached only through events: you emit `backup.iphone.done` and `backup.iphone.stored` ([events.yaml](@/agent/events.yaml)). Who reads them is the domain's `wiring.yaml`; a change to a carrier (`stan.json`, the webhook body, the PBS group) changes that file too, in the same PR.
4. Keep the rules in [invariants.yaml](@/agent/invariants.yaml): encrypted only, night window only, bounded power-off wait, pairing by the owner.
5. The ASUS runs only ~01:00–04:47; host commands go through lane 3 (`ssh asus-ask`) inside that window, with `# HOM-xx`. Silence by day is normal.
6. Never read or copy backup contents, never handle the backup password, never pair or unpair the phone.
7. Verify a code change with `python3 .ai/modules/iphone-kopia/kod/test_iphone_kopia.py`; check a night with [night-check](@/skills/night-check/SKILL.md); report with the SHA.
