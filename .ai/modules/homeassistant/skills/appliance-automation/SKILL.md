---
name: appliance-automation
description: Changes or adds a repo-held HA automation (washer, dryer, dishwasher, oven, Hue dimmers, doorbell alerts) in .ai/platform/engine/bramka/kod/automatyki and saves it with ha-admin automatyka; run when an end-of-cycle notification is missing, doubled or fires wrongly, or a new cross-system automation is needed. Returns the edited automation file, its class C PR and the deploy and save commands for after the merge.
---

# Procedure: repo-held appliance automation

Unit of work: `.ai/platform/engine/bramka/kod/automatyki/<nazwa>.json` (`pranie`, `suszenie`, `zmywanie`, `piekarnik`, `sciemniacze`, `wizjer_siec`, `wizjer_bateria`) and `.ai/platform/engine/bramka/kod/ha-admin automatyka <nazwa>`. Module card: [card.md](@/card.md); detail: [smart-home-appliances](../../../../okf/smart-home-appliances.md); deploy: [DEPLOY.md](@/deploy/DEPLOY.md).

## When
- „Pranie/Suszenie/Zmywanie skończone” or „Piekarnik” does not notify, notifies twice, or at the wrong time.
- The dimmer automation „Ściemniacze Hue → światła pomieszczeń” needs another room, or a new cross-system automation (HA owns those; in-hub scenes stay in the hub).

## Steps
1. Read the current file and the triggers in the appliances card: washer/dryer `postep`→finish and `stan_urzadzenia` active→idle 1 min (dryer also `bez_zagniecen_aktywne`); dishwasher `totalcyclecounter` increase; oven template triggers (fire only false→true); all with a 30 min dedup via `this.attributes.last_triggered`, notify `notify.mobile_app_iphonejan`. [`.ai/okf/smart-home-appliances.md`]
2. Check the entities still exist: `ha-admin encje --domena sensor` (`--wszystkie` adds disabled and hidden ones). Read a state with `GET http://192.168.51.25:8204/api/states/<entity_id>` (agent token, 404 = no such entity); `ha-admin stany` leaves these entities out, so its empty list proves nothing. `unavailable` is not a reason to edit the automation: Samsung needs Remote Control on at the appliance; Electrolux re-added in the app stays stale until the integration is reloaded (owner).
3. Edit the JSON. `.ai/platform/engine/bramka/kod/**` is class C: the PR is merged by the owner; a new file also needs an entry in `.ai/platform/engine/bramka/kod/manifest.json`. After the merge: `ssh pve-op deploy bramka`. [`.ai/platform/engine/bramka/kod/README.md` „Zmiany w Home Assistant”]
4. Save into HA: `.ai/platform/engine/bramka/kod/ha-admin automatyka <nazwa>`; the gate reads the file and matches by title (same title keeps its id, else `homelab_<nazwa>`; a title renamed in HA makes a duplicate the owner removes). The agent never sends automation text itself.
5. Never automate a device an Aqara scene drives (HOM-11); one automation owner per device.

## Check
- `ha-admin encje --domena automation` lists the automation, `GET http://192.168.51.25:8204/api/states/automation.<slug>` shows `on`; the gate log has the save.
- A real cycle test is the owner's (no live device tests by agents); record the result in the appliances card.
