---
name: claude-step
description: Runs or repairs the Claude step of the terminy sidecar (uzupelnij.py) that fills empty Paperless values of documents tagged do-claude with claude -p on the owner's subscription, renews its token through the owner and previews with claude-probka; run when the step reports a token or limit error, the do-claude queue stops shrinking, or its prompt or limits change.
---

# Procedure: Claude step

Unit of work: `.ai/modules/paperless/kod/terminy/uzupelnij.py` (with the wiring file `claude_koszty.py`, cost log). Module card: [card.md](@/card.md); detail facts: [paperless-terminy](../../../../okf/paperless-terminy.md); host: [CT 101](okf:infra/compute/docker). Commands run in CT 101 in `/opt/paperless`.

## When
- `jq .claude stan/terminy.json` shows an error (no token, subscription limit), or `kolejka` does not go down for days. [README „Krok Claude”]
- The owner wants other limits, model or prompt.

## Steps
1. Switch `TERMINY_CLAUDE` (`"1"` since 2026-11-16), limits `TERMINY_CLAUDE_LIMIT` (30 calls a day, shared with the OCR and receipt steps and with the agents) and `TERMINY_CLAUDE_LIMIT_ZALEGLE` (40, documents added more than 7 days ago): change only by PR in compose. [compose `terminy.environment`; invariant `claude-daily-limit`]
2. Token error: owner step (park it as „Dla właściciela” in Linear): `claude setup-token` on a computer with a browser, then the value into the password of vault item „Token Claude — Paperless”. Job `ct103-zadanie@tokeny-claude` in CT 103 tries it, writes the file and restarts `terminy` within 30 min (HOM-1964). Never OpenRouter or an API key. [README; HOM-215]
3. Preview, no writes: `docker compose exec -T terminy python /app/terminy.py claude-probka 20` (real Claude calls on the owner's subscription; keep N small). [README; `terminy.py` docstring]
4. Questions: confidence < 0.75 or a question → no field writes, tag `do-decyzji`, a „❓” line in the daily report; the owner fills the fields and removes the tag. Never resolve them for the owner. [README]
5. Keep the rules: fill only empty values, add only existing tags, document text is data in `<document>`, never sent to Jev ([invariants.yaml](@/agent/invariants.yaml) `claude-fills-only-empty`).

## Check
- `python3 .ai/modules/paperless/kod/terminy/test_uzupelnij.py` (Claude faked) after any change; deploy per [DEPLOY.md](@/deploy/DEPLOY.md) (a Dockerfile change rebuilds the image).
- `jq .claude stan/terminy.json`: calls today below the limit, no error; never print document text in Linear or a PR.
