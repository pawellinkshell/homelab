---
name: cost-log
description: Changes the shared Claude cost log writer claude_koszty.py - edits the source in deploy/pytania, refreshes its byte-identical copies in the other CT 101 stacks and runs all their tests; run when a field of claude-koszty.jsonl must change or a test says the copy differs from the source.
---

# Procedure: cost log

Unit of work: `deploy/pytania/claude_koszty.py` and `deploy/pytania/test_claude_koszty.py`. Module card: [card.md](@/card.md); events: [events.yaml](@/agent/events.yaml).

## When
- A field of `claude-koszty.jsonl` is added or changed, or the token sum rule changes.

## Steps
1. Edit only the source here. It must never raise (a full disk must not fail the call). Tokens = input + cache writes + output. [`claude_koszty.py:19-39`]
2. Refresh the copies: `cp deploy/pytania/claude_koszty.py deploy/poczta/` and `cp deploy/pytania/claude_koszty.py deploy/paperless/terminy/`. [`claude_koszty.py:6-11`]
3. Tests: `python3 -m unittest deploy/pytania/test_claude_koszty.py`, and the copy tests in `deploy/poczta/test_odsiew.py` and `deploy/paperless/terminy/test_uzupelnij.py`.
4. A changed field is a change of the event `voice.question.answered`: check its readers in the domain `wiring.yaml` and update it in the same PR.
5. The copies belong to other stacks: deploy each stack whose file changed, by its own deploy knowledge; this stack per [DEPLOY.md](@/deploy/DEPLOY.md).

## Check
- All three test files green; `python3 scripts/checks/run_checks.py`.
