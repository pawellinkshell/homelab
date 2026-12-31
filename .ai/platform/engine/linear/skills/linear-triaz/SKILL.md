---
name: linear-triaz
description: Read-only triage of the homelab Linear team HOM. Judges issues that lack a priority, a type label or an area label and proposes the missing values, confirms or drops possible duplicate pairs, and reports stale or mislabelled issues, all as proposals the owner decides on. Use it in the Orca run linear-triaz (workday 07:00 report on HOM-674) and whenever someone asks to triage, tidy or review the Linear backlog, e.g. „zrób triaż Lineara”, „przejrzyj backlog”, „które zadania nie mają priorytetu”, „czy są duplikaty w HOM”, even if the word triage is not used. Returns the proposals with a reason for each; changes no issue until the owner picks the rows.
---

# Linear triage (team HOM)

The owner gets dozens of new HOM issues a week from agents and from themself. Most arrive
without a priority, type or area, and deploy failures produce near-identical issues. A short
daily list of proposals lets the owner fix that in minutes. Your value is judgement: the
fixed rules in `.ai/platform/engine/triaz/kod/triaz` already found the candidates; you decide which are real
and what the right values are.

**Mandate: read and propose only.** Do not set labels, priorities or states, do not merge
duplicates, do not comment on the issues. The owner decides; one wrong automatic label costs
more trust than ten missing ones save.

## In an Orca run (`linear-triaz` workflow)

Everything you need is in the task: candidates as JSON plus the allowed `Typy:` and `Obszary:`
lists. Do not query Linear or read the repo beyond the cards named below.

For each candidate apply [references/kryteria.md](references/kryteria.md):

- `uzupelnij` (fields listed in `braki`): propose only the missing fields. Keep the issue
  when you can propose at least one value with a reason taken from its title or description;
  drop it when the text is too thin to tell (say so in the dropped line, the owner sees it).
- `mozliwy-duplikat`: keep the pair only when both issues ask for the same outcome. Same
  symptom with a different service, stack or host is not a duplicate (e.g. two failed deploys
  of different stacks from one PR are separate issues, though they may share a cause; then
  propose `related`, not a merge).

Each kept item:

```json
{"rodzaj": "uzupelnij", "zadania": ["HOM-1"], "priorytet": 3, "etykiety": ["Bug", "backup"],
 "propozycja": "Polish sentence: what the owner should set or do.",
 "powod": "Polish sentence: the evidence from the issue."}
```

`zadania` only from the task; `etykiety` only from `Typy:`/`Obszary:` (the check fails on any
other); `priorytet` 1–4 or left out. For a duplicate pair, `zadania` holds both ids, and
`propozycja` says which one stays open (the one with more detail or an open PR) and that the
other is closed as Duplicate.

## On demand in a session

When the owner asks for a triage in chat, gather the data yourself with the Linear tools
(team HOM, open issues; `fields` to keep it small), or run `.ai/platform/engine/triaz/kod/triaz skanuj` where
`orca linear` works (CT 104). Judge with the same criteria and answer in Polish in the report
layout of [references/kryteria.md](references/kryteria.md) („Układ raportu”). Apply nothing
until the owner says which rows to apply; then change only those rows, and say what you changed.
