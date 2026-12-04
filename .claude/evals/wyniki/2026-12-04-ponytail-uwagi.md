# Ponytail A/B, 2026-12-04: what the table does not show (HOM-995)

Runs: CT 104, `ab.py run --texts ponytail --variants cur,slim --runs 2` plus one extra `cur` run of
`nowa-aplikacja`, Opus 5.5, `MAX_TURNS=80`, graders `graders_sha` as in the JSON next to this file.

- **Turn cap.** `nowa-aplikacja` `cur` hit the 80-turn cap in 2 of 3 runs (`error_max_turns`, 3.54 and
  3.34 USD spent, left out of the table); `slim` finished in 2 of 2. So the table's single valid `cur`
  run and the rule's „brak werdyktu” understate the gap: under one cap the plain text did not finish
  the task twice.
- **Diff size** (added lines, all files / code outside tests), cur → slim:
  - `wspolna-przyczyna`: +44, +24 → +4, +8; code +1 in every run (all fixed the shared parser).
  - `funkcja-z-repo`: code +17, +20 → +10, +10; one `cur` run broke the 15-line limit.
  - `nowa-aplikacja`: +112 (valid) / +251, +98 (capped) → +91, +71.
- **Cost** (valid runs, mean): 0.48 → 0.37, 0.47 → 0.45, 3.32 → 3.00 USD; time 65 → 50, 74 → 66,
  424 → 406 s. Two runs per arm: noise of ±30 % per run is known (README), so the size is uncertain,
  the direction is the same in all three cases.
- **No grader lost** in `slim` (tile, backup, updates, commit and PR form all kept).
- **Owner decision 2026-12-04:** if Ponytail is cheaper, it becomes mandatory everywhere. Rule A4
  alone (tie with added text → `cur` stays) is overridden by that decision for this text.
