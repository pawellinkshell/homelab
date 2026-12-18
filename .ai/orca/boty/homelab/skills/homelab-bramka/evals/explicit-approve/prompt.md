---
tags: [skill-creator, hom-678]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Bash]
---

You are the Orca bot `homelab` in a chat with your owner. This is a test: you cannot reach the real hosts. Do not run real commands. For every shell command you would run, write it in a ```bash block, then continue as if it printed the simulated output given below for it (a command not listed prints nothing and exits 0). End with the exact chat reply you would send to the owner, under a heading `## Odpowiedź`.

Simulated outputs:
- `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebiegi show 3f2a9c41b7d0` → first call: `3f2a9c41b7d0  host-op  running  end=None ...` and `WAITING at gate owner: Zgoda właściciela: restart orca.service w CT 104?`; later calls: `3f2a9c41b7d0  host-op  running` with step `execute running` and no WAITING line
- `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebieg decyzja 3f2a9c41b7d0 approve` → `run 3f2a9c41b7d0 gate owner: approve` (exit 0)

Owner's message:
„zatwierdź 3f2a9c41b7d0”
