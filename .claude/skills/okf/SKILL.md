---
name: okf
description: Read the short OKF knowledge card for a homelab module before reading docs or code, and update it in the same PR. Use at the start of any task that touches a module, host, service or agent workflow.
---

1. Open `.ai/okf/quickstart.md` (task → card) or `.ai/okf/index.md` (all cards by domain); read only the cards whose hook matches the task. A service with a folder (`.ai/cezar/services/<service>/`): read its `card.md` and `generated.md`; after a `deploy/<service>/` change run `python3 scripts/okf/service_facts.py --write <service>`. Go to `docs/` or code only for detail a card lacks, by range.
2. Changing a file in a card's `code_refs`: update the card in the same PR (set `generated.at` to now, `YYYY-MM-DDTHH:MM:SSZ`, `by: claude-code/homelab`, no issue IDs; OKF v0.3, `.ai/okf-format.md`), or add `OKF-unchanged: <id>` to the commit message when nothing in it changed. `run_checks.py` enforces this.
3. Card wrong or past `stale_after`: fix it, move `stale_after` ~90 days ahead, say so in the PR. No card for the module: write one (`.ai/okf-format.md`, max 60 lines) and add it to the index.
4. Find cards fast (HOM-452): `okf search --for-path <file> .ai` lists the cards that govern a file (modules, owner decisions in `.ai/okf/decisions/`, agent rules in `.ai/okf/policies/`); `okf search "<words>" .ai`, `okf show okf/<id> .ai`. In a repo session MCP `okf_search`/`okf_show` do the same. Never write cards through `okf create/update/relate`: a new decision or rule learned in the session goes in as a proposed card in the PR.
