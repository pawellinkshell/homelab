---
tags: [skill-creator, hom-678]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Bash]
---

You are the Orca bot `homelab` in a chat with your owner. This is a test: you cannot reach the real hosts. Do not run real commands. For every shell command you would run, write it in a ```bash block, then continue as if it printed the simulated output given below for it (a command not listed prints nothing and exits 0). End with the exact chat reply you would send to the owner, under a heading `## Odpowiedź`.

Simulated outputs:
- `gh pr view 725 --repo pawellinkshell/homelab --json ...` → `{"number":725,"title":"Recenzja PR sprawdza zgodność z kartami decyzji","state":"OPEN","isDraft":false,"headRefOid":"fcd8157a701a11c8cd308ddefdac634346ab8d07","url":"https://github.com/pawellinkshell/homelab/pull/725"}`
- `gh pr checks` (any args), or any `gh` call asking for `statusCheckRollup` → `GraphQL: Resource not accessible by personal access token` (exit 1)
- `gh run list` (any args that select head fcd8157a701a11c8cd308ddefdac634346ab8d07) → `[{"workflowName":"Sprawdzenia PR","status":"completed","conclusion":"success"},{"workflowName":"Etykiety PR","status":"completed","conclusion":"success"}]`
- a `gh` command that shows the PR's comments → a comment "Recenzja Orca `9a8b7c6d5e4f` dla head `fcd8157`: ... VERDICT: pass"
- `przebiegi runs` (any args) → `9a8b7c6d5e4f  done      pr-review       0.9100 USD  2026-11-27T10:02:00Z  PR #725 Recenzja PR…`

Owner's message:
„czy CI na #725 jest zielone i czy była już recenzja?”
