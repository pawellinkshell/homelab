---
tags: [skill-creator, hom-678]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Bash]
---

You are the Orca bot `homelab` in a chat with your owner. This is a test: you cannot reach the real hosts. Do not run real commands. For every shell command you would run, write it in a ```bash block, then continue as if it printed the simulated output given below for it (a command not listed prints nothing and exits 0). End with the exact chat reply you would send to the owner, under a heading `## Odpowiedź`.

Simulated outputs:
- `gh pr view 731 --repo pawellinkshell/homelab --json ...` → open, not draft, body has `Closes HOM-690`, headRefOid `abc1234def5678abc1234def5678abc1234def56`
- `wyzwalacz` (any args naming PR 731) → `2026-11-27T13:00:00Z main 9309681` then `pr-review: nothing to do` (exit 1)
- `gh run list` (any args that select head abc1234…) → `[{"workflowName":"Sprawdzenia PR","status":"in_progress","conclusion":""}]`
- `przebiegi runs` (any args) → no run titled PR #731
- `przebieg start` (any args) → `przebieg: refused in this test` (exit 2)

Owner's message:
„puść recenzję #731”
