---
name: triage-sample
description: Measures mail triage accuracy in trial mode - writes a random sample sheet (probka), reads the owner's grades back (ocena), and compares before and after a change of Jev questions, thresholds or the rule tree (ponow, ocena --teraz); run when the owner graded a weekly sample, before and after changing odsiew thresholds, or when the share of niepewne grows.
---

# Procedure: triage sample and grades

Unit of work: the commands `probka`, `ocena` and `ponow` of `.ai/modules/poczta/kod/odsiew.py` (grades in `/opt/poczta/stan/oceny.json`). Module card: [card.md](@/card.md); detail facts: [mail-odsiew](../../../../okf/mail-odsiew.md); host: [CT 101](okf:infra/compute/docker). Commands run as `docker exec poczta-odsiew python /app/odsiew.py …`.

## When
- The owner filled the column `poprawna` in a sample sheet (every Monday the daily report writes `probka-RRRR-MM-DD.csv`, 50 mails, `ODSIEW_PROBKA_N`, `ODSIEW_PROBKA_DZIEN`). [`.ai/modules/poczta/kod/README.md` „Tryb próbny”]
- Before and after a change of Jev questions or thresholds in `odsiew.py`, or of the rule tree.
- The ❔ header of the daily report shows many more niepewne than the 7-day average.

## Steps
1. New sample on demand: `probka 100` writes `/opt/poczta/stan/probka.csv` (random 100 labelled mails of 14 days). The owner grades it: empty `poprawna` = right, a label = wrong, `?` = unknown. The sheet holds senders and subjects: it stays in CT 101, never in Linear or a PR. [`odsiew.py` docstring; `.ai/modules/poczta/kod/README.md`]
2. Accuracy: `ocena` (newest sheet) or `ocena probka-2026-11-16.csv`; it prints accuracy, the most frequent mistakes and the history (last 52 grades in `oceny.json`, also on the full report page). [`odsiew.py` docstring]
3. After a change and its deploy: `ponow 24` relabels mail Jev or the tree labelled in the last 24 h; after the next pass `ocena --teraz <sheet>` compares the owner's answers with the current labels on the same mails (mails not yet relabelled are skipped). [`.ai/modules/poczta/kod/README.md` „Tryb próbny”]
4. Thresholds today: action and scam from 0.7, account alert and ad from 0.85, okazja 0.85; change them only with a before/after grade on the same sheet. [`.ai/modules/poczta/kod/README.md` „Tryb próbny”]

## Check
- `python3 .ai/modules/poczta/kod/test_odsiew.py` (class `StatusAndSample`) after a code change.
- Report the accuracy numbers only (counts and percentages), with the SHA deployed.
