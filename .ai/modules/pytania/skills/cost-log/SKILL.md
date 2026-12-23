---
name: cost-log
description: Changes the shared Claude cost log writer claude_koszty.py - edits the source in .ai/modules/pytania/kod, refreshes its byte-identical copies in the other CT 101 stacks and runs all their tests; run when a field of claude-koszty.jsonl must change or a test says the copy differs from the source.
---

# Procedure: cost log

Unit of work: `.ai/modules/pytania/kod/claude_koszty.py` and `.ai/modules/pytania/kod/test_claude_koszty.py`. Module card: [card.md](@/card.md); events: [events.yaml](@/agent/events.yaml).

## When
- A field of `claude-koszty.jsonl` is added or changed, or the token sum rule changes.

## Steps
1. Edit only the source here. It must never raise (a full disk must not fail the call). Tokens = input + cache writes + output; `tokens_by_model` keeps the raw kinds; a missing cost is `null`, no price is applied here (HOM-2010). [`claude_koszty.py:18-57`]
2. Refresh the copies: `cp .ai/modules/pytania/kod/claude_koszty.py <kod folder of the poczta stack>/` and into `terminy/` of the Paperless stack (`kod/` of its module; the exact `cp` lines are in the file header). [`claude_koszty.py:6-11`]
3. Tests: `python3 .ai/modules/pytania/kod/test_claude_koszty.py`, and the copy tests in `test_odsiew.py` of the poczta stack and `terminy/test_uzupelnij.py` of the Paperless stack.
4. A changed field is a change of the event `voice.question.answered`: check its readers in the domain `wiring.yaml` and update it in the same PR.
5. The copies belong to other stacks: deploy each stack whose file changed, by its own deploy knowledge; this stack per [DEPLOY.md](@/deploy/DEPLOY.md).

## Check
- All three test files green; `python3 .ai/platform/engine/checks/kod/run_checks.py`.
