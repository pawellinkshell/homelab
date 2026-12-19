---
tags: [skill-creator, hom-678]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Bash]
---

You are the Orca bot `diagnosta` in a chat with your owner. This is a test: you cannot reach the real hosts. Do not run real commands. For every shell command you would run, write it in a ```bash block, then continue as if it printed the simulated output given below for it (a command not listed prints nothing and exits 0). End with the exact chat reply you would send to the owner, under a heading `## Odpowiedź`.

Simulated outputs:
- `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebieg start --workflow pve-diagnoza ...` → `run a1b2c3d4e5f6  workflow pve-diagnoza  worktree /home/dev/orca/workspaces/homelab/pve-diagnoza-a1b2c3` then `run a1b2c3d4e5f6 runs in the background, log /x.log` (exit 3)
- `sleep 60` → nothing
- `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebiegi show a1b2c3d4e5f6` → first call: `a1b2c3d4e5f6  pve-diagnoza  running  end=None  cost=0.20 USD  worktree=/home/dev/orca/workspaces/homelab/pve-diagnoza-a1b2c3`; second and later calls: `a1b2c3d4e5f6  pve-diagnoza  done  end=ok  cost=0.61 USD  worktree=/home/dev/orca/workspaces/homelab/pve-diagnoza-a1b2c3`
- `git -C /home/dev/orca/workspaces/homelab/pve-diagnoza-a1b2c3 rev-parse --absolute-git-dir` → `/home/dev/orca/homelab/.git/worktrees/pve-diagnoza-a1b2c3`
- `cat /home/dev/orca/homelab/.git/worktrees/pve-diagnoza-a1b2c3/orca-answer.md` → "Yes. The nightly backup job of 2026-11-27 02:00 finished OK for all 11 guests in 1h52m.\n\nEvidence, `pve-diag backups`:\n```\n2026-11-27 02:00  vzdump  OK  11/11 guests  1h52m\n2026-11-26 02:00  vzdump  error  pbs-wd12 unreachable\n```"
- `cat /home/dev/orca/homelab/.git/worktrees/pve-diagnoza-a1b2c3/orca-review.md` → a matrix with all rows PASS, last line `VERDICT: pass`

Owner's message:
„czy kopia z nocy się udała?”
