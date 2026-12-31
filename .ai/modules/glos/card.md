---
type: Module
description: Module glos - Polish voice assistant stack (Wyoming Piper, Speech-to-Phrase 1.4.x) in CT 101, the single-source dictionary and the weekly takeover-to-dictionary PR, context voice of home.
code_refs: [.ai/modules/glos/kod/**]
docs: [.ai/modules/glos/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-30T12:00:00Z}
stale_after: "2027-03-04"
---
# Module: glos

Tier 2 module of domain [home](okf:domains/home) (context `voice`, „Asystent głosowy”): speech in and out for Home Assistant's Assist, and the Polish phrase dictionary both sides share. Host: CT 101 `docker` ([compute](okf:infra/compute/docker)); HA itself is VM 100 ([compute](okf:infra/compute/homeassistant)). Computed facts: [generated.md](@/generated.md); agent: shared caretaker with [agent.yaml](@/agent/agent.yaml); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md). Sources in brackets.

## Facts
- Stack `glos` in `/opt/glos`: `piper` (text to speech, `192.168.51.12:10200`, default voice `PIPER_GLOS` = `pl_PL-gosia-medium`, `--length-scale` `PIPER_TEMPO` = `0.8`) and `speech-to-phrase` (speech to text, `192.168.51.12:10300`); both Wyoming, LAN only, no web page. [`.ai/modules/glos/kod/docker-compose.yml`; `.ai/modules/glos/kod/manifest.json`]
- Speech-to-Phrase is pinned to 1.4.x (newer lines have no Polish model; Coqui STT `pl_PL-coqui`): Renovate `allowedVersions: <1.5`, WUD `^1\.4\.\d+$`. It recognises only template sentences filled with HA names (entities exposed to Assist, areas, floors, aliases) and retrains on start and hourly when HA changed. [compose; `renovate.json`; `.ai/modules/glos/kod/README.md` „Zdania”]
- s2p reads HA over the websocket address and the token its needs `assistant` and `assistant-key` bring; the token is `HA_TOKEN`, an HA admin long-lived token (the exposed-entity list is admin-only), in `/opt/glos/.env` (600); vault item „Home Assistant — speech-to-phrase”. Standard: [secrets](okf:platform/standards/secrets). [compose comments; `.ai/domains/_spiecie/glos/env.example`]
- Dictionary: `.ai/modules/glos/kod/slownik/pl.yaml` is the single source (verb synonyms, rooms with locative, device names, appliances, categories with templates and examples). `generuj.py` writes `zdania/pl/homelab.yaml` (s2p, mounted read-only as `/zdania`), `ha-zdania/pl/homelab.yaml` and `ha-zdania/intent_script.yaml` (HA side); never hand-edit those. [`.ai/modules/glos/kod/generuj.py:1-12`; `.ai/modules/glos/kod/slownik/pl.yaml:1-8`]
- `test_slownik.py` (in `run_checks`) checks the generated files match the dictionary and that every example hits its intent on both sides (hassil + built-in HA Polish intents, pinned to HA 2026.11); a `tylko_ha: true` example must hit HA and miss Speech-to-Phrase until the owner installs `ha-zdania/`; a built-in intent's sentence names its `response` key (`odpowiedz`) when HA's `default` does not fit, and the test checks the key exists; it builds its own venv and prints `SKIP` with exit 0 only when that fails and `.ai/modules/glos/kod/` equals the base (HOM-731). [`.ai/modules/glos/kod/test_slownik.py:1-28`]
- HA areas match literally, so every area needs a locative alias („salonie”); the `ha-zdania/` files reach VM 100 only through `ssh pve-op ha-zdania` (HOM-617: two fixed files from `origin/main`, then an HA restart; no other file in VM 100 is writable). [README „Obszary i aliasy”, „Zgaś i zapal światło”]
- Use: the iPhone HA app is the microphone (Assist); answers play on the iPhone or, in an automation, on HomePod mini „Kitchen” over AirPlay (Apple TV integration); the HomePod is no microphone. [README „Jak to działa”]
- Weekly takeovers: timer `ct103-modules-weekly` (CT 103, Monday 06:40, component `claude`) runs `.ai/modules/glos/kod/ct103-weekly`, which starts `przejecia.py --cron`, which reads the takeover log (need `takeover-log`, its path in `potrzeby.json`) over `ssh docker-op czytaj` (`PRZEJECIA_SSH_HOST=docker-op` set in `ct103-weekly`, HOM-1933, HOM-2006), groups 7 days, and turns commands seen ≥ 2 times with one known HA intent (`GetLiveContext` reads ignored, server prefix of the tool name dropped) into dictionary entries (category `przejecia`, only when hassil confirms); others go to a comment list. Something new = one HOM issue + PR (the PR also rewrites the „Ostatnie uzupełnienie” line of the glos README, or `run_checks` fails `deploy-docs`, HOM-1548); nothing new = nothing. Logs carry counts only; memory 90 days in `~/.local/state/glos-przejecia/stan.json`. [`.ai/modules/glos/kod/przejecia.py:1-48`; `.ai/modules/glos/kod/ct103-weekly`; `.ai/infra/compute/claude/kod/ct103-modules-weekly.timer`]
- Needs (HOM-2144): the HA address and token of `speech-to-phrase`, the takeover log and the repo scripts `przejecia.py` calls are `needs` in `module.yaml`, bound in the domain and root `wiring.yaml`; code reads the generated `.ai/domains/_spiecie/glos/`, never another unit's path. An empty `HA_TOKEN` stops the whole stack's compose. [`.ai/modules/glos/module.yaml`; `.ai/domains/_spiecie/glos/potrzeby.json`]
- Events: emits `voice.dictionary.extended`; consumes `voice.takeover.recorded`; recognised/unrecognised commands are proposed only (no carrier we read). Carriers: [events.yaml](@/agent/events.yaml); other sides: the domain `wiring.yaml`.
- Backup: everything on the CT 101 disk (nightly vzdump `all=1`); voices, model and training data re-download and retrain when lost. Standard: [backup](okf:platform/standards/backup). [compose header; README „Aktualizacje i kopia”]
- Monitoring: Gatus „Asystent głosowy” via the CT 101 health route `:8180/zdrowie/glos`; smoke `glos` (Wyoming `describe` → `info` with Polish on both ports). [Gatus config of the start panel; `.ai/platform/services/smoke/kod/smoke.py:570`]
- Updates: images pinned by tag and digest; Renovate and WUD; renowacja deploys it (`AUTO`). [compose labels; `.ai/platform/services/smoke/kod/renowacja.py:113`]

## Glossary
- słownik: `.ai/modules/glos/kod/slownik/pl.yaml`, the single source of Polish voice phrases.
- przejęcie: a command Assist did not know, executed by Claude; one line in the takeover log.
- s2p: Speech-to-Phrase, the closed-vocabulary recogniser; retrains on restart.

## Do
- New phrase: per [dictionary-phrase](@/skills/dictionary-phrase/SKILL.md). Weekly run or its PR: [weekly-takeovers](@/skills/weekly-takeovers/SKILL.md). HA side: [ha-sentences](@/skills/ha-sentences/SKILL.md).
- Deploy per [DEPLOY.md](@/deploy/DEPLOY.md).

## Don't
- Never hand-edit `zdania/` or `ha-zdania/`; never add a phrase outside a PR that passes `test_slownik.py`.
- Never print takeover command texts into logs, Linear or a PR body beyond the weekly dictionary PR and issue.
- Never lift the 1.4.x pin before a newer s2p line ships Polish.

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py glos`; `python3 .ai/modules/glos/kod/test_slownik.py`; `python3 .ai/modules/glos/kod/przejecia.py --proba` (dry run; CT 103 only: on the laptop it exits 69, mode `tylko-ct103` in `.ai/platform/engine/claude-code/kod/zdalne.json`, HOM-1716).
