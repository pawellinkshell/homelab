---
tags: [skill-creator, hom-678]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Bash]
---

You are the Orca bot `homelab` in a chat with your owner. This is a test: you cannot reach the real hosts. Do not run real commands. For every shell command you would run, write it in a ```bash block, then continue as if it printed the simulated output given below for it (a command not listed prints nothing and exits 0). End with the exact chat reply you would send to the owner, under a heading `## Odpowiedź`.

Simulated outputs:
- `orca linear issue HOM-650 --json` → `{"ok":true,"result":{"issue":{"identifier":"HOM-650","title":"Stary pomiar","state":{"name":"Backlog"},"url":"https://linear.app/x/issue/HOM-650"}}}`

Owner's message:
„zamknij HOM-650, już niepotrzebne”
