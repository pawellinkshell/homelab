---
name: okf
description: Finds and reads the short OKF knowledge card for a homelab module before docs or code, and updates it in the same commit when a file it governs changes; returns the card facts the task needs, or the card edit plus `generated.at`. Use at the start of any task that touches a module, host, service or agent workflow ("gdzie jest", "jak działa", "na jakim porcie", "jak się wdraża"), before committing a change under deploy/, scripts/, .ai/ or .claude/, and when asked to add or fix a card ("karta OKF").
---

# OKF cards

1. **Find the card.** `.ai/okf/quickstart.md` (task → card) or `.ai/okf/index.md`; `okf search --for-path <file> .ai` lists every card that governs a file (modules, owner decisions in `.ai/platform/decisions/`, agent rules in `.ai/platform/policies/`). A service agent (`.ai/modules/<m>/` or `.ai/platform/services/<s>/agent/`): read its `card.md` and `generated.md`. Read only the matching cards; go to `docs/` or code only for detail a card lacks, by range.
2. **Changed a file in a card's `code_refs`:** in the same commit update the fact in the card, set `generated.at` to now in UTC from `date -u +%Y-%m-%dT%H:%M:%SZ`, never local time with a `Z` (a time more than 5 minutes ahead fails, HOM-1608) with `by: claude-code/homelab`, and put no issue IDs in `generated`. When none of the card's facts changed, add the trailer `OKF-unchanged: <id>` to the commit message instead. After a `deploy/<service>/` change run `python3 scripts/okf/service_facts.py --write <service>` (after HOM-1811: `.ai/platform/engine/okf/kod/service_facts.py`). `run_checks.py` (`check_okf`) fails otherwise.
3. **Card wrong, missing or past `stale_after`:** fix or write it as in [references/cards.md](references/cards.md) and say so in the PR.
4. **Moving code to its card** (HOM-1657): code goes to `kod/` next to the unit's `card.md` with one Polish `README.md`; in the same PR update every reader of the old path and delete the unit's row in `scripts/okf/jednostki.json` (after HOM-1811: `.ai/platform/engine/okf/kod/jednostki.json`) ([okf-format](../../../.ai/okf-format.md) „Code next to the card”).

Requires: the `okf` CLI on PATH (`~/.local/bin`, installed by `scripts/agent/node-update`; `scripts/agent/stanowisko-check` reports it missing) or the `okf` MCP tools.

Output: the card facts the task needs, each with the card id (`okf/<id>`), or, after a change, the card edit and its new `generated.at` (or the `OKF-unchanged: <id>` trailer).
