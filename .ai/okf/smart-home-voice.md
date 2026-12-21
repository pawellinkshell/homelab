---
type: Module
description: Voice assistant stack glos (Piper, Speech-to-Phrase), the Polish sentence dictionary and its generated files.
domain: home
code_refs: [.ai/modules/glos/kod/docker-compose.yml, .ai/modules/glos/kod/slownik/pl.yaml, .ai/modules/glos/kod/generuj.py, .ai/modules/glos/kod/test_slownik.py, .ai/modules/glos/kod/zdania/pl/homelab.yaml, .ai/modules/glos/kod/ha-zdania/pl/homelab.yaml]
docs: [.ai/modules/glos/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-21T17:12:12Z}
stale_after: "2027-02-22"
---
# Smart home: voice assistant (glos)

Part of [smart-home](smart-home.md) (hubs, HA, automation split). Home Assistant (Assist pipeline, areas and aliases) is module [homeassistant](okf:modules/homeassistant); this stack keeps its own card until its module exists (T6.x). Free questions and takeovers: [smart-home-questions](smart-home-questions.md). Service folder: [glos](../modules/glos/card.md).

## Facts
- Voice assistant (HOM-259, owner 2026-11-15: variant A, no Voice PE, iPhone HA app as mic, HomePod mini "Kitchen" as AirPlay speaker via the Apple TV integration): stack `glos` in CT 101 `/opt/glos`, Wyoming Piper `:10200` (Polish voices gosia, darkman, mc_speech, bass, mls_6892) and Speech-to-Phrase `:10300` pinned to 1.4.x (newer lines lack Polish; model `pl_PL-coqui`, Coqui STT, not Kaldi). Built-in Polish templates are tiny, so `.ai/modules/glos/kod/zdania/pl/homelab.yaml` adds sentences copied from home-assistant/intents `tests/pl` (validate with hassil before a PR). HA matches area names literally: areas need locative aliases ("salonie"). s2p needs an admin HA token (`homeassistant/expose_entity/list` is admin-only) in `/opt/glos/.env`, vault item `Home Assistant — speech-to-phrase`. HA's own agent lacks „zgaś/zapal” (HOM-371): `.ai/modules/glos/kod/ha-zdania/pl/homelab.yaml` (HassTurnOff/On, domain light; no-room variant needs satellite area, else custom intent `HomelabPytajOPokoj` + `intent_script` asking for the room) reaches `/config/custom_sentences/pl/` in VM 100 through `ssh pve-op ha-zdania` (HOM-617; no other HA file is writable; gate has no `conversation/process`). Light colour question per room (HOM-1552): custom intent `HomelabBarwaSwiatla`, `intent_script` answers from the room sensor „Barwa <pokój>” (HOM-651), never from the lamps. Warm/cold light (HOM-1478): custom `HassLightSet` sentences with fixed `temperature` 2700 / 6535 K and the area (deploy = `ssh pve-op ha-zdania` after the merge). Claude for free questions: HOM-315 (new secret; s2p cannot transcribe free speech).

## Do
1. Voice: `python3 .ai/platform/services/smoke/kod/smoke.py glos` (Wyoming `describe` → `info` with `pl`); new sentence → edit the single source `.ai/modules/glos/kod/slownik/pl.yaml` (HOM-375: examples + templates), run `python3 .ai/modules/glos/kod/generuj.py` (writes `zdania/pl/homelab.yaml` for s2p, `ha-zdania/pl/homelab.yaml` + `ha-zdania/intent_script.yaml` for HA; never hand-edit them); `.ai/modules/glos/kod/test_slownik.py` (hassil + built-in HA pl intents, auto-venv; in `run_checks`; no venv and `.ai/modules/glos/kod/` equal to `$HOMELAB_BASE` → `SKIP .ai/modules/glos/kod/test_slownik.py: …`, exit 0; changed or unreadable diff → error, HOM-731) requires every example to match an intent on both sides; `app-deploy glos` restarts s2p, which retrains (1–3 min). The HA files reach VM 100 with `ssh pve-op ha-zdania` after the merge (HOM-617: both files from `origin/main`, then an HA restart; `ha-admin` has no file copy).
