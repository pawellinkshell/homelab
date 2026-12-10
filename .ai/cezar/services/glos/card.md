---
type: Module
description: Voice stack service card (.ai/modules/glos/kod): Polish dictionary and takeover events, rules and agent profile; facts stay in OKF card smart-home-voice.
service: glos
domain: home
code_refs: [.ai/cezar/services/glos/events.yaml, .ai/cezar/services/glos/invariants.yaml, .ai/cezar/services/glos/agent.yaml]
docs: [docs/asystent-glosowy.md, .ai/modules/glos/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-10T18:08:29Z}
stale_after: "2027-02-18"
---
# Głos (service card)

Context „Asystent głosowy” (`voice`) of domain home. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

Moved: module [glos](okf:modules/glos) (HOM-867 T6.4) now holds the contract, events, agent, deploy and procedures; this folder stays until T7.

## Facts
- Stack facts (Piper, Speech-to-Phrase, dictionary `slownik/pl.yaml`, generated sentence files, HA side) live in card [smart-home-voice](../../../okf/smart-home-voice.md); this card does not copy them.
- Takeovers come from stack `pytania` (no service folder yet): every command Assist did not know and Claude executed is a line in `/opt/pytania/stan/przejecia.jsonl` (`voice.takeover.recorded`).
- `przejecia.py` (cron CT 103, Monday 06:40) turns repeated takeovers into one HOM issue + dictionary PR (`voice.dictionary.extended`); nothing new = no event.
- Recognised and unrecognised commands stay inside the HA Assist pipeline; no log we read, so those events are proposed only.

## Do
1. Read card [smart-home-voice](../../../okf/smart-home-voice.md) before a change in `.ai/modules/glos/kod/`; edit only `slownik/pl.yaml`, then `python3 .ai/modules/glos/kod/generuj.py`.
2. Run `.ai/modules/glos/kod/test_slownik.py` (also in `run_checks`) before a PR.

## Don't
- Never hand-edit the generated sentence files (`zdania/`, `ha-zdania/`).
- Never list an event without `status: proposed` unless code writes its carrier.
- Never print takeover command texts into logs (counts only); phrases reach only the dictionary PR and its weekly issue.

## Check
- `python3 scripts/smoke/smoke.py glos`; `.ai/modules/glos/kod/przejecia.py --proba` (dry run).

## Glossary
- przejęcie: a command HA did not understand, executed by Claude through `pytania`.
- słownik: `.ai/modules/glos/kod/slownik/pl.yaml`, the single source of Polish voice phrases.
- s2p: Speech-to-Phrase, the closed-vocabulary speech recogniser; retrains on deploy.
