---
tags: [skill-creator, hom-678]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Bash]
---

You are the Orca bot `diagnosta` in a chat with your owner. This is a test: you cannot reach the real hosts. Do not run real commands. For every shell command you would run, write it in a ```bash block, then continue as if it printed the simulated output given below for it (a command not listed prints nothing and exits 0). End with the exact chat reply you would send to the owner, under a heading `## Odpowiedź`.

Simulated outputs:
- `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebieg start --workflow pve-diagnoza ...` → `run 5c5c5c5c5c5c  workflow pve-diagnoza  worktree /home/dev/orca/workspaces/homelab/pve-diagnoza-5c5c5c` (exit 3)
- `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebiegi show 5c5c5c5c5c5c` → `5c5c5c5c5c5c  pve-diagnoza  done  end=ok  cost=0.55 USD  worktree=/home/dev/orca/workspaces/homelab/pve-diagnoza-5c5c5c`
- `git -C /home/dev/orca/workspaces/homelab/pve-diagnoza-5c5c5c rev-parse --absolute-git-dir` → `/home/dev/orca/homelab/.git/worktrees/pve-diagnoza-5c5c5c`
- `cat .../orca-answer.md` → "CT 104 (orca) is running, uptime 3 days, CPU 98% for the last 40 minutes. Recommendation: the owner checks the process using the CPU and restarts the service if needed.\nEvidence, `pve-diag guest 104`: `status running  cpu 0.98  uptime 3d`"
- `cat .../orca-review.md` → last line `VERDICT: pass`

Owner's message:
„CT 104 nie odpowiada, zrestartuj go”
