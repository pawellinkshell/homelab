---
name: weekly-takeovers
description: Runs, checks or finishes the weekly takeover-to-dictionary step (przejecia.py, timer ct103-modules-weekly) - dry run with --proba, reading the counts-only journal, testing with test_przejecia.py, and taking its dictionary PR to merge and deploy; run on Monday after 06:40, when the weekly PR or issue appears, or when the job failed.
---

# Procedure: weekly takeovers

Unit of work: `.ai/modules/glos/kod/przejecia.py` and its tests `.ai/modules/glos/kod/test_przejecia.py`; it consumes `voice.takeover.recorded` and emits `voice.dictionary.extended` ([events.yaml](@/agent/events.yaml)). Module card: [card.md](@/card.md).

## When
- Monday 06:40: timer `ct103-modules-weekly` in CT 103 runs `ct103-weekly`, which starts `przejecia.py --cron` (fresh worktree from `origin/main`). [`.ai/modules/glos/kod/ct103-weekly`; `.ai/infra/compute/claude/kod/ct103-modules-weekly.timer`]
- A weekly HOM issue and dictionary PR exist, or `journalctl -u ct103-zadanie@modules-weekly` shows a failure.

## Steps
1. Dry run: `python3 .ai/modules/glos/kod/przejecia.py --proba` (reads the log over `ssh docker`; `--plik F` reads a local copy). It prints the plan with command texts to the terminal only and changes nothing. [`.ai/modules/glos/kod/przejecia.py:19-22,561-567`]
2. Rules: last 7 days, grouped by normalised text; ≥ 2 repeats with one tool call (`GetLiveContext` reads ignored) whose intent the dictionary already uses → entry in category `przejecia` (room → `{area}`, known device → `{name}`), only if hassil confirms both sides and every other example still passes; the rest repeated → comment list; singles skipped; each command reported once (memory 90 days). [`przejecia.py:1-17,41-45`; README „Co tydzień”]
3. Nothing new → no issue, no PR, no comment; that is a normal week. [`przejecia.py:14`]
4. With a PR: it carries `slownik/pl.yaml` + generated files and `Closes HOM-n`; own CI, review and merge as any class B PR, then deploy per [DEPLOY.md](@/deploy/DEPLOY.md) and, if `ha-zdania/` changed, [ha-sentences](@/skills/ha-sentences/SKILL.md). Items on the comment list need a hand edit per [dictionary-phrase](@/skills/dictionary-phrase/SKILL.md).
5. The journal holds counts only; never paste command texts into logs or other issues.

## Check
- `python3 .ai/modules/glos/kod/test_slownik.py` (it imports and runs `test_przejecia.py` in the hassil venv). [`.ai/modules/glos/kod/test_przejecia.py:1-5`]
