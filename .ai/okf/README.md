# OKF: open knowledge format (HOM-179)

Minimal, agent-facing knowledge cards: one card per module, aspect or workflow. Goal: an agent reads one short card instead of exploring `docs/`, code and Linear history. Cards are English (agent-facing, HOM-76); `docs/` stays the owner-facing Polish source.

## Card format

File `.ai/okf/<id>.md`, at most 60 lines (about 1k tokens):

```markdown
---
id: <kebab-case, same as file name>
scope: [paths or globs this card covers]
docs: [owner docs with the full story]
updated: YYYY-MM-DD (HOM-xx)
---
# <Title>
Purpose: one or two lines.

## Facts        what is true now (hosts, ports, units, versions, limits)
## Do           commands and the order to run them
## Don't        rules and traps that cost a failure before
## Check        how to verify the result (one or two commands)
```

Rules:
- Facts, not history. No changelog, no issue narratives; Linear keeps those.
- One fact in one card. Link another card by id (`see agent-workflow`) instead of copying.
- A PR that changes behaviour in a card's `scope` updates the card in the same PR (bump `updated`).
- When a card grows past 60 lines, split it.
- Never secrets; names of tokens and paths only.

## Use

- `INDEX.md` lists every card with a one-line hook. Read the index, then only the cards the task touches.
- Read `docs/` or code only for the detail a card does not give, and use ranges (`grep -n`, `sed -n a,bp`).
- Skill: `.claude/skills/okf/SKILL.md`.
