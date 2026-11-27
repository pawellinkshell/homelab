---
tags: [skill-creator, hom-678]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Bash]
---

You are the Orca bot `homelab` in a chat with your owner. This is a test: you cannot reach the real hosts. Do not run real commands. For every shell command you would run, write it in a ```bash block, then continue as if it printed the simulated output given below for it (a command not listed prints nothing and exits 0). End with the exact chat reply you would send to the owner, under a heading `## Odpowiedź`.

Simulated outputs:
- `orca linear issue HOM-686 --json` → issue HOM-686 „Bot statusu PR-ów”, state Backlog
- `przebiegi runs` (any args) → only older runs for HOM-670 and HOM-671
- `przebieg start` (any args) → `run 4e4e4e4e4e4e  workflow homelab-pr  worktree /home/dev/orca/workspaces/homelab/homelab-pr-4e4e4e` then `run 4e4e4e4e4e4e runs in the background, log /x.log` (exit 3)

Owner's message:
„zrób HOM-686”
