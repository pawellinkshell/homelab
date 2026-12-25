---
type: Guide
description: Engine part handoff - the scripts that start the next agent session, give it its context, read session state and clean up after a finished task; flags and exit codes stay in card handoff.
domain: agent-factory
code_refs: [.ai/platform/engine/handoff/kod/**]
docs: [.ai/platform/engine/handoff/kod/README.md, .ai/platform/standards/handoff/README.md]
generated: {by: claude-code/homelab, at: 2026-12-25T14:46:05Z}
stale_after: "2027-03-20"
---
# Engine part: handoff (sessions)

Part of [engine](../card.md). Rules: standard [handoff](../../standards/handoff/card.md); flags, exit codes and the prompt: card [handoff](../../../okf/handoff.md). Sources in brackets.

## Facts
- `handoff` starts the next background session; it loads `kontekst` and runs `sprzataj` from its own folder. [`handoff` `HERE`]
- `handoff-par` is the owner's override (up to `HANDOFF_PARALLEL` sessions). CT 103 calls it through the symlink `~/.local/bin/handoff-par` into worktree `main-ro`; `nadzorca` uses that link, so a move of the file needs a new link. [docstring]
- `kontekst` builds the Bounded Context of a task; the Orca workflow `homelab-pr` runs it with `--orca`. A module block holds the files of `context:` (own `AGENT.md` or the shared `CARETAKER.md` of `.ai/platform/standards/agent-factory/` (HOM-2003), `card.md`, `deploy/DEPLOY.md`), no domain file (HOM-1988), and only names the files of `reference:`; a domain block holds the domain's `card.md` and `domena.yaml` (HOM-1989) and takes its modules from `modules:` of `wiring.yaml` (HOM-2008). [docstring; `test_kontekst.py`]
- `sesje-stan` prints one line per background session for the supervisor; `sprzataj` removes worktrees and branches of finished work (timer `ct103-sprzatanie`). [docstrings]
- Nothing is installed: callers run the files from a checkout of `main`, from this folder. [their `_kod`]
- The resource brake and the pace of sessions (`pojemnosc`) are in part [tokens](../tokens/card.md).

## Do
- On the laptop run `handoff` as usual: it runs in CT 103 through `zdalnie.py`. [card handoff]

## Don't
- Never start a session past exit 8 (another live session has the issue). [standard handoff]

## Check
- `python3 -m unittest discover -s .ai/platform/engine/handoff/kod`.
- CT 103: `.ai/platform/engine/handoff/kod/handoff --check`; `readlink -e ~/.local/bin/handoff-par`.
