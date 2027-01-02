---
name: cost-log
description: Changes the shared Claude cost log writer claude_koszty.py of the engine unit tokens, regenerates the wiring files of the CT 101 stacks that run it, runs their tests and returns the changed fields with the list of stacks to deploy. Run when a field of claude-koszty.jsonl must change or the token sum rule changes. Not for prices or the tile (card task-cost).
---

# Procedure: cost log

Unit of work: `.ai/platform/engine/tokens/kod/claude_koszty.py` and its `test_claude_koszty.py`. Unit card: [card.md](../../card.md).

## Steps
1. Edit the file. It must never raise (a full disk must not fail the call). Tokens = input + cache writes + output; `tokens_by_model` keeps the raw kinds; a missing cost is `null`, no price is applied here (HOM-2010). [`zapisz_uzycie`, `tokens_by_model`, `known_cost`]
2. `python3 .ai/platform/engine/okf/kod/module_contracts.py --write` rewrites the file in `.ai/domains/_spiecie/<stack>/` of each stack bound to the offer `claude-koszty` in `.ai/domains/wiring.yaml`. Never edit those files by hand.
3. Run `test_claude_koszty.py` and the tests of each bound stack.
4. A changed field also changes the events carried by `claude-koszty.jsonl`: check their readers (`claude-usage`, the Langfuse import) and the `events.yaml` of the bound stacks, and update them in the same PR.
5. After the merge deploy each bound stack by its own `deploy/DEPLOY.md`: the file restarts only the services in `wiring_restart` of its manifest.

## Check
- The tests above and `python3 .ai/platform/engine/checks/kod/run_checks.py` are green.
