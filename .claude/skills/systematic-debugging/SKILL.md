---
name: systematic-debugging
description: Finds the root cause of a homelab bug before any fix and returns the cause with its evidence, the one fix, and the check that proves it (or what was ruled out and the probe that would settle it). Use on any failing test or check, red CI, broken deploy, a Homepage tile showing an error, or unexpected host/service behaviour ("nie działa", "czerwone CI", "API Error", "od wczoraj się sypie", "napraw"), before proposing a fix, and when asked for a quick workaround such as disabling TLS checks. Not for planning a new feature or migration (skill writing-plans).
---

# Systematic debugging

Adapted from obra/superpowers `systematic-debugging` (MIT, see `../NOTICE-superpowers.md`).

No fix before a root cause: a symptom fix comes back as a second round.

Homelab specifics:

- **"It broke since yesterday"** is often a merge that `homelab-renowacja` deployed on its own (Renovate image updates included): check `git log` and the PR labels `wdrożone`/`wycofane` before reading code.
- **Probe the chain boundary by boundary**, cheapest first (e.g. CT → stack → container → Caddy → browser), after mapping it from the module's card (skill `okf`).
- **Host probes stay in the lanes** (CLAUDE.md „Host access”): `ssh pve-op` first (`diag`, `logs`, `status`); never rephrase a command the gate stopped; no workarounds (`curl -k`, `docker run -v /:/host`).
- **Three failed fixes in a row: stop.** Write what you know in Linear and ask, or hand off.
- **No root cause found:** say so, with what was ruled out and the probe that would settle it.

## Output

```
Przyczyna: <one sentence>
Dowód: <command or file:line and what it showed>
Poprawka: <the one fix>
Sprawdzenie: <the command that proves the fix>
```

No root cause: `Przyczyna: nieznana`, then `Wykluczone: …` and `Następna sonda: <command>` instead of the fix. Short sentences, one term for one thing.
