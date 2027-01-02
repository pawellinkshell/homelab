---
name: rule-review
description: Runs or repairs the weekly rule review in odsiew.py, where claude -p on the owner's subscription reads rule-noise subjects and new bulk sender domains and posts proposals as a Linear comment on HOM-203; renews its Claude token or Linear key through the owner; run when the review comment is missing, the summary 🌳 line reports a failure, or the review prompt or limits change.
---

# Procedure: weekly rule review

Unit of work: `przeglad` in `.ai/modules/poczta/kod/odsiew.py` (constants `PRZEGLAD_*`; state `stan/przeglad-regul.json`). Module card: [card.md](@/card.md); detail facts: [mail-odsiew](../../../../okf/mail-odsiew.md); host: [CT 101](okf:infra/compute/docker). Commands run as `docker exec poczta-odsiew python /app/odsiew.py …`.

## When
- No new comment `odsiew:<ISO week>` on HOM-203 after the summary day, or the 🌳 line of the weekly summary reports an error. [`.ai/modules/poczta/kod/README.md` „Przegląd reguł”]
- The owner wants another model (`ODSIEW_PRZEGLAD_MODEL`, default `sonnet`), sample sizes or prompt.

## Steps
1. Preview, no Linear write: `przeglad` (one real Claude call on the owner's subscription). With `--wyslij` it also comments on HOM-203 and writes the state file. [`odsiew.py` docstring]
2. Failures: no token, subscription limit, a bad answer or a Linear error count as failed attempts, at most 3 per ISO week (meta `przeglad_proby`); a missing Linear key is not an error (result stays in the file). A retry that finds the week's marker writes nothing. [`odsiew.py` `przeglad_tygodniowy`, `czas_na_przeglad`, `do_linear`; mail-odsiew]
3. Token or key: owner step (park it as „Dla właściciela” in Linear): `claude setup-token` on a computer with a browser, then the value into the password of vault item „Token Claude — odsiew”; job `ct103-zadanie@tokeny-claude` in CT 103 writes the file and restarts `odsiew` within 30 min (HOM-1964). The Linear key `odsiew-przeglad` (Read + Create comments, team HOM only): in CT 101 `read -rs H && printf '%s' "$H" > /opt/poczta/sekrety/odsiew/linear; unset H`, `chmod 600`, `chown 1000:1000`. Never OpenRouter or a pay-per-use API key (owner decision 2026-11-13, HOM-224). [`.ai/modules/poczta/kod/README.md` „Kroki właściciela” 10]
4. Keep the limits: only domain plus a redacted subject (≤150 chars) inside `<data>`, no addresses or bodies; the answer is ids and fixed labels only, validated; the review never edits the tree (a change goes through [rule-tree](@/skills/rule-tree/SKILL.md)). [`.ai/modules/poczta/kod/README.md`]
5. A code change: tests, PR, deploy per [DEPLOY.md](@/deploy/DEPLOY.md).

## Check
- `python3 .ai/modules/poczta/kod/test_odsiew.py` (class `RuleReview`, Claude faked).
- `przeglad --wyslij` exits 0 and HOM-203 has the week's comment with domains, labels and counts only.
