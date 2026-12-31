---
name: linear-triaz
description: Read-only triage of the homelab Linear team HOM. Judges issues that lack a priority, a type label or an area label and proposes the missing values, confirms or drops possible duplicate pairs, and reports stale or mislabelled issues, all as proposals the owner decides on. Use it whenever someone asks to triage, tidy or review the Linear backlog, e.g. „zrób triaż Lineara”, „przejrzyj backlog”, „które zadania nie mają priorytetu”, „czy są duplikaty w HOM”, even if the word triage is not used. Returns the proposals with a reason for each; changes no issue until the owner picks the rows.
---

# Linear triage (team HOM), bot entry point

The skill lives in the module `linear` of the homelab repo. This folder is copied into the bot home, so the paths are absolute: read `/home/dev/orca/homelab/.ai/platform/engine/linear/skills/linear-triaz/SKILL.md` and follow its section „On demand in a session”, with the criteria in `/home/dev/orca/homelab/.ai/platform/engine/linear/skills/linear-triaz/references/kryteria.md`.

If you cannot read these files, say so and stop: do not triage from memory. Nothing changes in Linear until the owner names the rows.
