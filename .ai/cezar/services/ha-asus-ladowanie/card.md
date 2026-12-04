---
type: Module
description: Proposed Home Assistant package (deploy/ha-asus-ladowanie) that powers the ASUS charger through an Aqara plug around the backup window; not deployed.
service: ha-asus-ladowanie
domain: home
code_refs: [deploy/ha-asus-ladowanie/**, .ai/cezar/services/ha-asus-ladowanie/events.yaml, .ai/cezar/services/ha-asus-ladowanie/invariants.yaml, .ai/cezar/services/ha-asus-ladowanie/agent.yaml]
docs: [docs/asus-ladowanie-gniazdko.md]
generated: {by: claude-code/homelab, at: 2026-12-04T20:30:38Z}
stale_after: "2027-02-18"
---
# ASUS charging (service card)

Moved: module [ha-asus-ladowanie](okf:modules/ha-asus-ladowanie) (HOM-867 T6.10) now holds the contract, events, agent and deploy knowledge; this folder stays until T7.

Context „Automatyka” (`automation`) of domain home (HOM-20). Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`. HA-side facts stay in card [smart-home](../../../okf/smart-home.md).

## Facts
- Status: proposal only. Nothing is installed in Home Assistant and the plug is not wired (`docs/asus-ladowanie-gniazdko.md`); so no event has a carrier yet (`status: proposed`).
- One file `asus_ladowanie.yaml`: an HA package (top-level `input_boolean` + `automation`), meant for `/config/packages/`, not `automations.yaml`.
- Logic by time and host state, not battery %: plug on at 01:20 (35 min before WoL 01:55), after an HA restart and after a manual or power-loss off; off only after `binary_sensor.asus_ping` has been off for 15 min.
- Manual brake `input_boolean.asus_zasilacz_wstrzymaj`: ON blocks only switching off; switching on always works.
- HOM-602 (2026-11-24): the real plug is `switch.aqara_power_plug_h2_eu_2` and it feeds the whole strip incl. WD12, so the doc's precondition fails: no auto-off without a new owner decision. HOM-20 (2026-11-24): owner approved; auto-off is driven by Lenovo (`listwa-asus-wylacz`, card [backup](../../../okf/backup.md)), this HA package stays an unused proposal. HOM-421 (2026-11-25): decision recorded in the doc header: archived proposal, not to be deployed.
- Placeholders to replace: `switch.asus_zasilacz` (plug with only the ASUS charger), `binary_sensor.asus_ping` (Ping 192.168.51.14), optional `binary_sensor.pbs_8007`.
- Backup: the source is this repo folder; once installed it would live in the HA VM, covered by nightly vzdump (card [backup](../../../okf/backup.md)).

## Do
1. Change the proposal in `deploy/ha-asus-ladowanie/` and the doc in the same PR; check the YAML with `python3 scripts/checks/check_syntax.py`.

## Don't
- Never install the package without the owner's approval in HOM-20.
- Never switch the plug off while the ASUS host is up.

## Check
- Not deployed: nothing to check on a host. After install: HA trace of both automations on the first night.

## Glossary
- **Package**: HA config file with several top-level keys, loaded from `/config/packages/`.
- **Brake** („wstrzymaj”): the input_boolean that stops automatic switching off.
