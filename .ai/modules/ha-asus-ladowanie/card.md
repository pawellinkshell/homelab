---
type: Module
description: Module ha-asus-ladowanie - archived proposal of a Home Assistant package that switches the ASUS charger plug around the backup window; not deployed and not to be deployed, context automation of home.
parent: home
code_refs: [.ai/modules/ha-asus-ladowanie/kod/**]
docs: [.ai/modules/ha-asus-ladowanie/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T17:36:32Z}
stale_after: "2027-03-04"
---
# Module: ha-asus-ladowanie

Tier 2 module of domain [home](okf:domains/home) (context `automation`, „Automatyka”): control of the ASUS laptop's charging from Home Assistant (HOM-20). It depends on the [ASUS node](okf:infra/nodes/asus) (backup window, power strip) and would run in Home Assistant VM 100 ([compute](okf:infra/compute/homeassistant)). Computed facts: [generated.md](@/generated.md); agent: [AGENT.md](@/agent/AGENT.md); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md). Sources in brackets.

## Facts
- State: archived proposal, the package is not deployed and is not to be deployed (decision of HOM-20, confirmed in HOM-421: Lenovo switches the strip off). [`.ai/modules/ha-asus-ladowanie/kod/README.md:3`]
- Hardware precondition not met: the design needs a plug that feeds only the ASUS charger; the real plug `switch.aqara_power_plug_h2_eu_2` feeds the whole strip, WD 12 TB included (HOM-602), so the package's switch-off is not deployed without a new owner decision; the switch-off of the whole strip that the owner accepted is driven by Lenovo, not by this package (HOM-20). [doc „Warunek sprzętowy”]
- One file `.ai/modules/ha-asus-ladowanie/kod/asus_ladowanie.yaml`: an HA package (top-level `input_boolean` + `automation`) meant for `/config/packages/`, unfit for `automations.yaml`. No `manifest.json`, so no pipeline installs it (by hand: [DEPLOY.md](@/deploy/DEPLOY.md)) and `generated.md` has no Runtime section. [`asus_ladowanie.yaml:1-5`]
- Logic by time and host state, not battery % (unreadable while the host is off). The expected gain is no charger power for about 19 h a day, not a lower charge level. [`asus_ladowanie.yaml:9-12`; doc „Kluczowa obserwacja”]
- Switch-on: triggers at 01:20, on HA start and after the plug was off for 1 min; all act only between 01:20 and 05:30. [`asus_ladowanie.yaml:19-37`]
- Switch-off: only with `binary_sensor.asus_ping` off for 15 min (also checked at 07:00), outside 01:15–05:00, and with the brake `input_boolean.asus_zasilacz_wstrzymaj` off; the brake never blocks switching on. [`asus_ladowanie.yaml:14-16,39-62`]
- Alarms via `notify.notify`: ASUS answers ping at 06:30 (plug stays on); ASUS does not answer at 02:20. [`asus_ladowanie.yaml:64-96`]
- Placeholders: `switch.asus_zasilacz`, `binary_sensor.asus_ping` (Ping, `192.168.51.14`), optional `binary_sensor.pbs_8007` (named in the header only). [`asus_ladowanie.yaml:6-7`]
- What the repo uses instead, outside this module: `wake-pbs-for-backup` switches the strip on by an HA webhook before WoL; `listwa-asus-wylacz` in `.ai/platform/services/nightly-backup/kod/` is the switch-off path. Both HA automations are written by the gate op `bramka/listwa_asus`; what is live today: card [backup](../../okf/backup.md). [`.ai/platform/services/nightly-backup/kod/wake-pbs-for-backup:9-30`; `.ai/platform/services/nightly-backup/kod/listwa-asus-wylacz.service:1-4`; `.ai/platform/engine/bramka/kod/ha_admin.py:34-42,278`]
- The ASUS plug is hidden from Assist and must never be exposed. Card [smart-home-lights](../../okf/smart-home-lights.md).
- Events: emits `automation.charger.switched` (`status: proposed`, no carrier), consumes none; other sides: the domain `wiring.yaml`. [events.yaml](@/agent/events.yaml)
- Backup: the source is this repo; an installed package would live on the HA VM disk. Standard: [backup](okf:platform/standards/backup).

## Do
1. Change the proposal in `.ai/modules/ha-asus-ladowanie/kod/` and its doc in the same PR; check the YAML with `python3 .ai/platform/engine/checks/kod/check_syntax.py`.
2. A question about the strip or the plug today: read card [backup](../../okf/backup.md) and the [ASUS node](okf:infra/nodes/asus), not this proposal.

## Don't
- Never install the package in Home Assistant; reviving it needs a new owner decision.
- Never switch the ASUS plug off while the ASUS runs (WD 12 TB on the same strip).

## Check
- Not deployed: nothing to check on a host. In the repo: `python3 .ai/platform/engine/checks/kod/check_syntax.py --all`.

## Glossary
- package: an HA config file with several top-level keys, loaded from `/config/packages/`.
- brake („wstrzymaj”): the `input_boolean` that blocks only the automatic switch-off.
