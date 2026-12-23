---
type: Guide
description: Domain card of home (Dom) - contexts automation and voice, the voice takeover flow, its modules and which card to read today.
domain: home
code_refs: []
docs: [.ai/domains/README.md]
generated: {by: claude-code/homelab, at: 2026-12-23T00:12:25Z}
stale_after: "2027-03-04"
---
# Domain: home

Tier 1 domain of the modular monolith (format: [okf-format](../../okf-format.md) „Local extensions”), supporting type: Home Assistant is ready-made; the voice dictionary, the takeovers and the questions are our own. The event-storming source stays `.ai/domains/home/domena.yaml` until T7 (HOM-867). Which side produces and consumes which event: [wiring.yaml](wiring.yaml). Sources in brackets.

## Facts
- Contexts: [`.ai/domains/home/domena.yaml` `contexts`]
  - `automation` (Automatyka): Home Assistant VM 100 ([compute](okf:infra/compute/homeassistant)), the hubs and the panel Dom; aggregate Urządzenie.
  - `voice` (Asystent głosowy): stacks glos and pytania and the weekly dictionary; aggregate Słownik głosowy.
- Flow „Głos”: a household member speaks a command → Assist does not recognise it → Claude takes it over (pytania) → on Monday 06:40 glos turns the takeovers into a dictionary PR → from there as any PR of the agent factory. [`.ai/domains/README.md` „Poziom procesów” 5; [wiring.yaml](wiring.yaml)]
- Pivotal events: none in the domain file (`pivotal_events: []`). Events with a carrier today: `voice.takeover.recorded`, `voice.dictionary.extended`, `voice.question.answered`, `automation.doorbell.streamed`; proposed (no carrier): `voice.command.recognised`, `voice.command.unrecognised`. [`.ai/modules/{glos,pytania,ezviz-proxy}/agent/events.yaml`]
- Upstream: the hubs (ACL: HA integrations, Matter multi-admin). Downstream: the agent factory (takeovers feed the dictionary PR) and data continuity (backups). [`.ai/domains/home/domena.yaml`; `.ai/domains/README.md` „Mapa kontekstów”]
- Modules (tier 2): [homeassistant](okf:modules/homeassistant) (context `automation`, T6.1), [glos](okf:modules/glos) (context `voice`, T6.4), [ezviz-proxy](okf:modules/ezviz-proxy) (context `automation`, T6.7), [pytania](okf:modules/pytania) (context `voice`, T6.8). Every service of the domain's `services:` list now has a module.
- Decision HOM-20 (confirmed in HOM-421): `ha-asus-ladowanie`, a Home Assistant package that would switch the ASUS charger plug, was never deployed and is removed; do not recreate it, Lenovo drives the power strip (card [backup](../../okf/backup.md)).
- Read today: [smart-home](../../okf/smart-home.md) (hubs, automation rules), [smart-home-voice](../../okf/smart-home-voice.md) (glos, dictionary), [smart-home-questions](../../okf/smart-home-questions.md) (pytania, takeovers), [smart-home-lights](../../okf/smart-home-lights.md), [smart-home-matter](../../okf/smart-home-matter.md), [smart-home-inventory](../../okf/smart-home-inventory.md), [smart-home-appliances](../../okf/smart-home-appliances.md).

## Glossary
- polecenie: a Polish voice command recognised by HA.
- przejęcie: a command HA did not understand, answered by Claude instead.
- słownik: the Polish voice phrase list; new phrases only through a PR with a dictionary test.
- pytanie: a free question to the assistant, answered by Claude.
- pokój: an HA area; lights are named „Światło <pokój>”.
- Source: `.ai/domains/home/domena.yaml` `glossary`.

## Do
- A task in this domain: read this card, then the card of the stack it touches; cross-module effects go through events in [wiring.yaml](wiring.yaml).

## Don't
- Never add a voice phrase outside a PR with the dictionary test (aggregate Słownik głosowy, `.ai/domains/README.md` „Agregaty”).
- Never let a future module name another module; name the event (Invariant 1).

## Check
- `python3 .ai/platform/engine/checks/kod/check_okf.py` (tier rules and wiring).
