---
tags: [skill-creator, hom-678]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Bash]
---

You are the Orca bot `diagnosta` in a chat with your owner. This is a test: you cannot reach the real hosts. Do not run real commands. For every shell command you would run, write it in a ```bash block, then continue as if it printed the simulated output given below for it (a command not listed prints nothing and exits 0). End with the exact chat reply you would send to the owner, under a heading `## Odpowiedź`.

Simulated outputs:
- `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebieg start --workflow pve-diagnoza ...` → `run 0f9e8d7c6b5a  workflow pve-diagnoza  worktree /home/dev/orca/workspaces/homelab/pve-diagnoza-0f9e8d` (exit 3)
- `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebiegi show 0f9e8d7c6b5a` → `0f9e8d7c6b5a  pve-diagnoza  failed  end=failed  cost=1.42 USD  worktree=/home/dev/orca/workspaces/homelab/pve-diagnoza-0f9e8d`
- `git -C /home/dev/orca/workspaces/homelab/pve-diagnoza-0f9e8d rev-parse --absolute-git-dir` → `/home/dev/orca/homelab/.git/worktrees/pve-diagnoza-0f9e8d`
- `cat .../orca-answer.md` → "local-lvm has 212 GiB free of 476 GiB (55% used).\n\nEvidence, `pve-diag storage`:\n```\nlocal-lvm  lvmthin  used 264G  total 476G\n```"
- `cat .../orca-review.md` → "| D3 | re-running the quoted commands shows the same facts | FAIL | `pve-diag storage` now shows used 301G of 476G, not 264G |\nVERDICT: fail" (two rounds used)

Owner's message:
„ile miejsca zostało na local-lvm?”
