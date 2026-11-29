---
name: linear-triaz
description: Read-only triage of the homelab Linear team HOM. Judges issues that lack a priority, a type label or an area label and proposes the missing values, confirms or drops possible duplicate pairs, and reports stale or mislabelled issues, all as proposals the owner decides on. Use it whenever someone asks to triage, tidy or review the Linear backlog, e.g. „zrób triaż Lineara”, „przejrzyj backlog”, „które zadania nie mają priorytetu”, „czy są duplikaty w HOM”, even if the word triage is not used. Never changes Linear issues until the owner picks rows to apply.
---

# Linear triage (team HOM), session entry point

The skill itself lives with the Orca bot `homelab`, so the scheduled run and a session use one
text. Read `.ai/orca/boty/homelab/skills/linear-triaz/SKILL.md` and follow its section
„On demand in a session”, with the criteria in
`.ai/orca/boty/homelab/skills/linear-triaz/references/kryteria.md`.

Output: a Polish report in the layout „Układ raportu” of that criteria file: one table of
proposals (issue, field, proposed value, why), then the duplicate pairs and the stale or
mislabelled issues. Short sentences, one term for one thing. Nothing changes in Linear until
the owner names the rows; after that, a list of the rows applied.
