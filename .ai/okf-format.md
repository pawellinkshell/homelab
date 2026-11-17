# OKF cards: format (HOM-179, HOM-185)

Minimal, agent-facing knowledge cards in `.ai/okf/`: one card per module, aspect or workflow. Goal: an agent reads one short card instead of exploring `docs/`, code and Linear history. Cards are English (agent-facing, HOM-76); `docs/` stays the owner-facing Polish source. The cards follow Google's Open Knowledge Format v0.2 (spec: https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md).

## Card format

File `.ai/okf/<id>.md`, at most 60 lines (about 1k tokens). `index.md` and `log.md` are reserved names.

```markdown
---
type: Module | Workflow | Policy      # OKF: the only required key
description: one sentence: what the card is for
code_refs: [paths or globs this card covers]
docs: [owner docs with the full story]
updated: YYYY-MM-DD                 # bare date, no issue list
stale_after: YYYY-MM-DDT00:00:00Z     # OKF lifecycle: re-check the card by then
---
# <Title>

## Facts        what is true now (hosts, ports, units, versions, limits)
## Do           commands and the order to run them
## Don't        rules and traps that cost a failure before
## Check        how to verify the result (one or two commands)
```

Rules:
- Facts, not history. No changelog, no issue narratives; Linear keeps those.
- One fact in one card. Link another card by id (`see agent-workflow`) instead of copying.
- A PR that changes a file in a card's `code_refs` updates the card in the same PR (set `updated` to today, a bare date: issue IDs live in git log; an issue list made every PR conflict on this line, HOM-351; `check_okf.py` rejects it). Merges resolve a clash of two dates with the `okf` merge driver (`.gitattributes`, newer date wins; see agent-workflow). Nothing in the card changed (pure refactor, test only): add the line `OKF-unchanged: <id>` to a commit message.
- After checking a card against the code, move `stale_after` about 90 days ahead.
- When a card grows past 60 lines, split it.
- Never secrets; names of tokens and paths only.

## Checks

`scripts/checks/check_okf.py` (run by `run_checks.py`) fails on: missing frontmatter keys above, a card over 60 lines, a card missing from `index.md`, a `code_refs` entry that matches no file, a changed file whose card did not change (no `OKF-unchanged`), a card past `stale_after` that the change touches. It warns when `stale_after` is within 14 days, or past on an untouched card.

## Use

- `.ai/okf/index.md` lists every card with a one-line hook. Read the index, then only the cards the task touches.
- Read `docs/` or code only for the detail a card does not give, and use ranges (`grep -n`, `sed -n a,bp`).
- Skill: `.claude/skills/okf/SKILL.md`.
