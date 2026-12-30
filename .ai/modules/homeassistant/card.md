---
type: Module
description: Module homeassistant - Home Assistant OS in VM 100 (hub integrations, room lights, dashboard Dom, appliance automations, Assist), context automation of home.
code_refs: [.ai/modules/homeassistant/kod/*, .ai/platform/engine/bramka/kod/automatyki/**]
docs: [.ai/modules/homeassistant/kod/README.md, .ai/platform/engine/bramka/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-30T22:58:29Z}
stale_after: "2027-03-04"
---
# Module: homeassistant

Tier 2 module of domain [home](okf:domains/home) (context `automation`, „Automatyka”): Home Assistant, the hubs behind it and our room lights, dashboard and automations. Host: VM 100 ([compute](okf:infra/compute/homeassistant)). Agent: [AGENT.md](@/agent/AGENT.md); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md). Sources in brackets.

No `generated.md`: `.ai/platform/engine/okf/kod/service_facts.py` computes facts only for a module whose `code_refs` hold `deploy/<x>/**`, and there is no `deploy/homeassistant/` (HA config lives in the VM). Runtime (VMID, node, IP, backup, updates): the [compute card](okf:infra/compute/homeassistant).

## Facts
- HA OS in VM 100 `192.168.51.11`, HTTP on 80 (8123 closed), `ha.home`; tailnet `https://ha.tail5ef6d5.ts.net`; version 2026.11.0 on 2026-11-14. [the start panel's services.yaml tile „Home Assistant”; Gatus config of the start panel; `.ai/okf/smart-home.md`]
- Integrations: Hue (local), Matter multi-admin (Aqara M3 and IKEA DIRIGERA, HA fabric `523FC0F81E11FC07`), Tuya (cloud, SmartGateway devices), Samsung washer/dryer (HACS LocalThings, local), Electrolux dishwasher/oven (HACS Electrolux Status, cloud), Thread, SmartThings; no EZVIZ doorbell picture (HOM-1422). Detail: [smart-home-matter](../../okf/smart-home-matter.md). [`.ai/okf/smart-home.md` „Path per system”]
- Split: in-system scenes stay in the vendor hub (~300 Aqara scenes on the M3); HA owns cross-system automations, notifications and the dashboard; one automation owner per device. [`.ai/okf/smart-home.md`]
- Room lights: one gate-built template light `light.swiatlo_<room>` per area (Aqara relays power the Hue bulbs), plus „Barwa <room>” sensors and „Światło adaptacyjne <room>” switches; Assist sees only the room lights. Detail: [smart-home-lights](../../okf/smart-home-lights.md). [`.ai/okf/smart-home-lights.md`]
- Areas and dashboard „Dom” (`dashboard-dom`): built by `.ai/modules/homeassistant/kod/dom.py` from the HA registry and the Aqara rooms of the newest inventory export; `panel --zapisz` overwrites manual edits. [`.ai/modules/homeassistant/kod/dom.py:1-22`]
- Repo-held automations: `.ai/platform/engine/bramka/kod/automatyki/{pranie,suszenie,zmywanie,piekarnik,sciemniacze,wizjer_siec,wizjer_bateria}.json`, saved into HA by `.ai/platform/engine/bramka/kod/ha-admin automatyka <nazwa>`; same title keeps the HA id, else `homelab_<nazwa>`. Other HA config (`configuration.yaml`: HomeKit Bridge, REST sensors, Gatus webhook; other custom sentences) lives only in the VM and is changed by the owner; the two voice files of module `glos` (`custom_sentences/pl/homelab.yaml`, `intent_script.yaml`) come from `origin/main` through `ssh pve-op ha-zdania` (HOM-617). [`.ai/platform/engine/bramka/kod/README.md` „Zmiany w Home Assistant”; `.ai/okf/smart-home.md`]
- Agent access: writes only through the gate `ha-admin` (`http://192.168.51.25:8206/ha`, CT 103 only), which holds the HA admin token and allows a fixed list (aliases, areas, names, Assist exposure, registry and state reads, `light.turn_on/off`, room-light helpers, dashboard, repo automations); every call is logged in CT 108 `/var/log/bramka/ha-admin.log`. Read port 8204: non-admin user `bramka`, writes 403 (since 2026-12-05, HOM-247). [`.ai/platform/engine/bramka/kod/ha-admin:1-35`; `.ai/platform/engine/bramka/kod/README.md` „Adresy”, „Zmiany w Home Assistant”]
- Repo code of other units: `dom.py` finds the gate client and `inwentarz.py` the CT 103 guard through the needs `ha-admin` and `remote` of `module.yaml`; the paths come from the generated `.ai/domains/_spiecie/homeassistant/potrzeby.json`. In a repo a missing entry stops the script; the installed copy of `inwentarz.py` has no repo and skips the guard. [`.ai/domains/wiring.yaml` `bindings`]
- Device inventory: `.ai/modules/homeassistant/kod/inwentarz.py` (`smart-home-inwentarz`) exports every hub and cloud to CT 103 `~/smart-home-inwentarz/` (never the repo or Linear); secrets in `~/.config/homelab/smart-home`. Detail: [smart-home-inventory](../../okf/smart-home-inventory.md). [`.ai/modules/homeassistant/kod/inwentarz.py:1-35`]
- Events: consumes `monitoring.summary.published` (REST sensors) and `monitoring.probe.failed` (Gatus webhook); emits none with a carrier. Carriers: [events.yaml](@/agent/events.yaml); the other side: the domain `wiring.yaml`.
- Backup: whole VM in nightly vzdump; no separate HA backup (restore = restore the VM). Updates: HA OS and Core through HA's own updater, manual (HA backs itself up first). Standards: [backup](okf:platform/standards/backup), [secrets](okf:platform/standards/secrets). [`.ai/okf/smart-home.md`; compute card]
- Monitoring: Gatus „Home Assistant” (`http://192.168.51.11`, group „Lenovo · VM 100 Home Assistant”); smoke `homeassistant` (gate health route). [Gatus config of the start panel; `.ai/platform/services/smoke/kod/smoke.py:756-761`]
- CT 103 smart-home inventory (HOM-267): `roombapy` and `garminconnect` pinned in `.ai/modules/homeassistant/kod/requirements.txt` (Renovate `pip_requirements`, owner merges); after merge the agent reinstalls the venv `~/.local/share/smart-home-inwentarz/venv` (`.ai/modules/homeassistant/kod/README.md`, „Zależności”).

## Procedures
Loaded by path, one unit of work each (not Claude Code skills):
- `.ai/modules/homeassistant/kod/dom.py`: `plan`/`obszary` [room-areas](@/skills/room-areas/SKILL.md), `panel` [dashboard-dom](@/skills/dashboard-dom/SKILL.md); `inwentarz.py` + `requirements.txt` (venv): [device-inventory](@/skills/device-inventory/SKILL.md), also the mDNS discovery of [smart-home-inventory](../../okf/smart-home-inventory.md).
- [smart-home-lights](../../okf/smart-home-lights.md): [room-light](@/skills/room-light/SKILL.md), [assist-exposure](@/skills/assist-exposure/SKILL.md); [smart-home-appliances](../../okf/smart-home-appliances.md): [appliance-automation](@/skills/appliance-automation/SKILL.md); [smart-home-matter](../../okf/smart-home-matter.md): [homekit-bridge](@/skills/homekit-bridge/SKILL.md).
- No procedure, on purpose: [smart-home](../../okf/smart-home.md) (overview: its facts are in this card); [smart-home-voice](../../okf/smart-home-voice.md) and [smart-home-questions](../../okf/smart-home-questions.md) (stacks of context `voice`, their own modules later, T6.x); `test_dom.py`, `test_inwentarz.py` (checks, not work).

## Glossary
- HA: Home Assistant. Assist: HA's voice pipeline. pokój: an HA area; lights are „Światło <pokój>”.
- przekaźnik: an Aqara relay that powers Hue bulbs; never "decoupled", off when the light is off.
- panel Dom: dashboard `dashboard-dom` built by `dom.py`.

## Do
- Change HA through `ha-admin`, a repo automation file or, for the two `glos` voice files, `ssh pve-op ha-zdania`; anything else (`configuration.yaml`, other custom sentences, integrations) is an owner step with exact text.
- A new automation file under `.ai/platform/engine/bramka/kod/automatyki/` is a class C PR (owner merges), then `ssh pve-op deploy bramka`; see [DEPLOY.md](@/deploy/DEPLOY.md).

## Don't
- Never toggle real devices or relays to test without the owner's warning (owner 2026-11-24, HOM-477); never toggle the relays the lights card lists as never-toggle.
- Never re-pair Aqara devices off the M3 or automate in HA a device an Aqara scene already drives (HOM-11).
- Never re-expose Hue scenes, the hidden sockets or the fridge/Lenovo/ASUS plugs to Assist (HOM-503).
- Never write Matter pairing codes, Thread datasets or the HomeKit setup code anywhere; never read or store the HA admin token.

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py homeassistant`; `.ai/platform/engine/bramka/kod/ha-admin stany --domena light`; tests `.ai/modules/homeassistant/kod/test_dom.py`, `.ai/modules/homeassistant/kod/test_inwentarz.py`.
