---
type: Guide
description: Flow from an unrecognised voice command in Home Assistant through Claude takeover and cost tracking to a weekly dictionary PR and glos redeploy.
domain: home
code_refs: []
docs: [.ai/domains/README.md]
generated: {by: gemini/homelab, at: 2026-12-20T17:36:32Z}
stale_after: "2027-03-06"
---
# Flow: voice → dictionary PR

Crosses `home` (`homeassistant`, `pytania`, `glos`), `platform/engine` (`tokens`, `pr-flow`) and `platform/services` (`smoke`). Part of [flows](okf:platform/flows). Domain wiring stays in [home](okf:domains/home).

## Facts
- 1. **Assist & takeover:** when `homeassistant` Assist fails to match a command (or receives a free question), `pytania` answers via Claude, records `voice.takeover.recorded` and logs token usage (`voice.question.answered`) — [homeassistant](okf:modules/homeassistant), [pytania](okf:modules/pytania), [home](okf:domains/home).
- 2. **Usage tracking:** `claude-usage` sums `voice.question.answered` costs on CT 103 — [tokens](okf:platform/engine/tokens), [claude](okf:infra/compute/claude).
- 3. **Weekly dictionary PR:** `glos` (`przejecia.py` cron) turns the week's takeovers into a HOM issue and dictionary PR (`voice.dictionary.extended`) — [glos](okf:modules/glos), [home](okf:domains/home).
- 4. **CI, review, merge & retrain:** the dictionary PR passes `test_slownik.py`, review and merge (`integration.pr.merged`), then `app-deploy glos` restarts `glos` so Speech-to-Phrase retrains — [pr-to-deploy](okf:platform/flows/pr-to-deploy), [smoke](okf:platform/services/smoke).

## Do
- Add new Polish voice phrases only through a PR validated by the dictionary test (`dictionary-through-pr` invariant) — [home](okf:domains/home), [glos](okf:modules/glos).

## Don't
- Never wire `pytania` or `glos` directly in module files; cross-module edges live in [home](okf:domains/home) `wiring.yaml`.

## Check
- `python3 .ai/platform/engine/checks/kod/check_okf.py` and `glos` dictionary/smoke tests via [smoke](okf:platform/services/smoke).
