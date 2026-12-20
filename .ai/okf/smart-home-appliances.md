---
type: Module
description: Samsung washer/dryer, Electrolux dishwasher and oven in HA: entities, end-of-cycle automations, 2.4 GHz router settings.
domain: home
code_refs: [.ai/modules/homeassistant/kod/README.md]
docs: [.ai/modules/homeassistant/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T11:27:59Z}
stale_after: "2027-02-22"
---
# Smart home: appliances (AGD)

Part of [smart-home](smart-home.md) (hubs, HA, automation split).
Procedures (module homeassistant): [appliance-automation](../modules/homeassistant/skills/appliance-automation/SKILL.md).

## Facts
- Samsung washer/dryer (HOM-264, 2026-11-16): LocalThings 0.39.0, model `DA_WM_TP2_20_COMMON` both; entities `sensor.hall_samsung_washer_da_wm_tp2_20_common_*` (44) and `sensor.samsung_dryer_da_wm_tp2_20_common_*` (28), Polish slugs (`postep` = job state idle/wash/rinse/spin/finish/drying…, `stan_urzadzenia` = idle/active/pause). Automations „Pranie skończone” / „Suszenie skończone” (UI, YAML in `.ai/modules/homeassistant/kod/README.md`) notify `notify.mobile_app_iphonejan`; triggers postep→finish, stan_urzadzenia active→idle 1 min, dryer also `bez_zagniecen_aktywne` on; 30 min dedup via `this.attributes.last_triggered`. Remote Control must be on at the appliance (off after power loss); never remove them from SmartThings (they drop Wi-Fi).
- Electrolux dishwasher (HOM-333, 2026-11-16): Electrolux Status 2.3.6, ComfortLift, 31 entities `*.electrolux_zmywarka_*`. No end-of-program state; `cyclephase` is `Unavailable` and `connectivitystate` `Disconnected` when idle. Automation „Zmywanie skończone” triggers on `sensor.electrolux_zmywarka_totalcyclecounter` increasing (it stays flat during the wash and rises at the end; Quick30 test OK), same 30 min dedup and notify service. YAML in `.ai/modules/homeassistant/kod/README.md`.
- Electrolux oven (HOM-334, 2026-11-17): EOA9S31CX, 32 entities `*.electrolux_piekarnik_*` (`connectivitystate`, `displaytemperaturec`, `number.…_targettemperaturec`, `timetoend`, food probe sensors, `remotecontrol`). After re-adding a device in the app, HA stays stale until the integration is reloaded from the account (e-mail) row ⋮. Automation „Piekarnik” (template triggers fire only on false→true): preheated (t ≥ target − 3, target ≥ 50), cook time end (`timetoend` >0 → 0), probe reached target; YAML in `.ai/modules/homeassistant/kod/README.md`; preheat test OK, end and probe untested.
- Automations (HOM-421): the repo source of „Pranie/Suszenie/Zmywanie skończone”, oven and dimmers is `.ai/platform/engine/bramka/kod/automatyki/<nazwa>.json` (YAML in `.ai/modules/homeassistant/kod/README.md` only describes them). Save with `.ai/platform/engine/bramka/kod/ha-admin automatyka <nazwa>` (gate :8206); same alias keeps its HA id, else `homelab_<nazwa>`. A new file: PR, then `ssh pve-op deploy bramka`.
- Doorbell alerts (HOM-1421): `automatyki/wizjer_siec.json` (`sensor.hall_bialowieska_bateria` `unavailable` > 1 h, and recovery) and `wizjer_bateria.json` (below 20 %). The EZVIZ integration marks entities `unavailable` when the doorbell is offline (history 12-05..12-09); a broken integration login looks the same.
- Router 2.4 GHz (`pajaczek`, ASUS RT-AX89X, owner 2026-11-17): the oven kept dropping until 802.11ax mode and OFDMA/802.11ax MU-MIMO were turned off on 2.4 GHz (HOM-335; never turn them back on). Also changed but not what helped: Roaming assistant off, channel fixed 6, explicit beamforming off; already WPA2 AES, PMF off, TWT off, 20 MHz, Smart Connect off. If the oven drops again, the fix is coverage (AiMesh node), not settings. Router is owner-only.
