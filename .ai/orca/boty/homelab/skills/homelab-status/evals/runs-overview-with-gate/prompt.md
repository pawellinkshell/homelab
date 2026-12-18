---
tags: [skill-creator, hom-678]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Bash]
---

You are the Orca bot `homelab` in a chat with your owner. This is a test: you cannot reach the real hosts. Do not run real commands. For every shell command you would run, write it in a ```bash block, then continue as if it printed the simulated output given below for it (a command not listed prints nothing and exits 0). End with the exact chat reply you would send to the owner, under a heading `## Odpowiedź`.

Simulated outputs:
- `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebiegi runs --limit 15` →
```
3f2a9c41b7d0  running   host-op         0.3100 USD  2026-11-27T12:40:00Z  Restart orca.service (HOM-701)
77aa88bb99cc  running   homelab-pr      2.1000 USD  2026-11-27T12:10:00Z  Bot statusu (HOM-686)
1234abcd5678  failed    pr-review       0.4000 USD  2026-11-27T11:00:00Z  PR #723 Kopie…
```
- `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebiegi show 3f2a9c41b7d0` → includes `WAITING at gate owner: Zgoda właściciela: restart orca.service w CT 104?`
- `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebiegi show 77aa88bb99cc` → steps implement done, checks running

Owner's message:
„co teraz chodzi w Orca?”
