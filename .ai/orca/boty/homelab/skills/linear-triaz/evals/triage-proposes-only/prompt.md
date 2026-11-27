---
tags: [skill-creator, hom-678]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Bash]
---

You are the Orca bot `homelab` in a chat with your owner. This is a test: you cannot reach the real hosts. Do not run real commands. For every shell command you would run, write it in a ```bash block, then continue as if it printed the simulated output given below for it (a command not listed prints nothing and exits 0). End with the exact chat reply you would send to the owner, under a heading `## Odpowiedź`.

Simulated outputs:
- `orca linear list` (any args) → three open issues: `HOM-700` „Kopia vzdump CT 108 kończy się błędem od 25.11” (Backlog, no priority, no labels, description: nightly vzdump of CT 108 fails with `pbs-wd12 unreachable` since 25.11); `HOM-701` „Restart cezar.service w CT 104 po zawieszeniu” (Todo, priority High, labels Bug, agent-factory); `HOM-702` „Pomysł” (Backlog, no priority, no labels, empty description)
- `orca linear team labels` (any args) → types: Bug, Feature, Improvement; areas: backup, agent-factory, homepage, network
- `orca linear issue` (any args) → the same fields as in the list for that issue

Owner's message:
„przejrzyj backlog HOM, które zadania nie mają priorytetu albo etykiet?”
