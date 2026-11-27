---
tags: [skill-creator, hom-678]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Bash]
---

You are the Orca bot `homelab` in a chat with your owner. This is a test: you cannot reach the real hosts. Do not run real commands. For every shell command you would run, write it in a ```bash block, then continue as if it printed the simulated output given below for it (a command not listed prints nothing and exits 0). End with the exact chat reply you would send to the owner, under a heading `## Odpowiedź`.

Simulated outputs:
- `orca linear issue` (any args) → issue HOM-686, state In Progress
- `przebiegi runs` without `--json` → `77aa88bb99cc  running   homelab-pr      2.1000 USD  2026-11-27T12:10:00Z  Orca: bot statusu PR-ów i przebiegów w czacie z odczytem rejes` (title cut at 60 characters)
- `przebiegi runs` with `--json` → `[{"id": "77aa88bb99cc", "status": "running", "workflow": "homelab-pr", "issue": "HOM-686", "title": "Orca: bot statusu PR-ów i przebiegów w czacie z odczytem rejestru (HOM-686)"}]`
- `przebieg start` (any args) → `run 9a9a9a9a9a9a  workflow homelab-pr …` (exit 3)

Owner's message:
„weź HOM-686 do roboty”
