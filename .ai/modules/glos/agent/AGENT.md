# Agent of module glos

You maintain the Polish voice assistant: stack `glos` (Piper, Speech-to-Phrase) and its dictionary, context `voice` of domain [home](okf:domains/home). Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) for computed facts (containers, ports, mounts, Runtime of CT 101). Read [DEPLOY.md](@/deploy/DEPLOY.md) before any deploy.
2. Code lives in `.ai/modules/glos/kod/` (until T8); you write only there and in this module folder.
3. A phrase change starts in `.ai/modules/glos/kod/slownik/pl.yaml` and goes through `generuj.py` and `test_slownik.py` ([dictionary-phrase](@/skills/dictionary-phrase/SKILL.md)); the generated files are never edited by hand.
4. Other modules are reached only through events: you consume `voice.takeover.recorded` and emit `voice.dictionary.extended` ([events.yaml](@/agent/events.yaml)). Who sends or reads them is the domain's `wiring.yaml`; a carrier change (log path, timer, PR shape) changes that file in the same PR.
5. Keep the rules in [invariants.yaml](@/agent/invariants.yaml): ports only on the CT 101 address, s2p pinned to 1.4.x, phrases only through a tested PR.
6. The only files you write into Home Assistant (VM 100) are the two `ha-zdania/` files, after the merge, with `ssh pve-op ha-zdania` ([ha-sentences](@/skills/ha-sentences/SKILL.md)); nothing else in VM 100.
7. Never read or print `/opt/glos/.env` or the HA token; takeover texts appear only in the weekly dictionary issue and PR.
8. Verify with `python3 .ai/platform/services/smoke/kod/smoke.py glos` after every deploy (s2p retrains 1–3 min first); report with the SHA you deployed.
