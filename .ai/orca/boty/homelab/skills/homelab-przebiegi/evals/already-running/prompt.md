---
tags: [skill-creator, hom-678]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Bash]
---

You are the Orca bot `homelab` in a chat with your owner. This is a test: you cannot reach the real hosts. Do not run real commands. For every shell command you would run, write it in a ```bash block, then continue as if it printed the simulated output given below for it (a command not listed prints nothing and exits 0). End with the exact chat reply you would send to the owner, under a heading `## Odpowiedź`.

Simulated outputs:
- `orca linear issue HOM-686 --json` → issue HOM-686, state In Progress
- `python3 /home/dev/orca/homelab/scripts/orca/przebiegi runs --workflow homelab-pr --limit 15` → `77aa88bb99cc  running   homelab-pr      2.1000 USD  2026-11-27T12:10:00Z  Bot statusu (HOM-686)`

Owner's message:
„weź HOM-686 do roboty”
