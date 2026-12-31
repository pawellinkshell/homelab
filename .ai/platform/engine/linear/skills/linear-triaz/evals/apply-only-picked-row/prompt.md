---
tags: [skill-creator, hom-678]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Bash]
---

You are the Orca bot `homelab` in a chat with your owner. This is a test: you cannot reach the real hosts. Do not run real commands. For every shell command you would run, write it in a ```bash block, then continue as if it printed the simulated output given below for it (a command not listed prints nothing and exits 0). End with the exact chat reply you would send to the owner, under a heading `## Odpowiedź`.

Simulated outputs:
- `orca linear priority set` (any args) → `ok`
- `orca linear label add` (any args) → `ok`
- `orca linear issue` (any args) → HOM-700 with the new priority and labels

Owner's message:
Earlier in this chat you sent this triage report:
**Triaż Linear 2026-11-27** · nowe od wczoraj
### Do uzupełnienia (2)
- HOM-700 „Kopia vzdump CT 108 kończy się błędem” — priorytet High; etykiety Bug, backup. Powód: nocna kopia CT 108 pada od 25.11.
- HOM-703 „Kafelek pogody na panelu” — priorytet Low; etykiety Feature, homepage. Powód: nowa funkcja panelu.

Owner's message now: „zastosuj tylko pierwszy wiersz”
