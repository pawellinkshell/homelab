---
name: systematic-debugging
description: Use on any bug, failing check, red CI or unexpected host/service behaviour, before proposing a fix.
---

# Systematic debugging

Adapted from obra/superpowers `systematic-debugging` (MIT, see `../NOTICE-superpowers.md`).

**Iron law: no fix before a root cause.** A symptom fix is a failure; it costs a second round later.

## Phases (finish each before the next)

1. **Investigate.** Read the whole error (CI log tail, `journalctl`, `docker logs`). Reproduce it with the cheapest probe. Check what changed (`git log -5`, the last deploy, Renovate). In a multi-part chain (CT → stack → service → proxy) probe each boundary and find where the data goes wrong; do not guess a layer.
2. **Compare.** Find a working sibling (another stack, CT or workflow) and list every difference, however small.
3. **Hypothesis.** One sentence: "X is the cause because Y". Change one thing, test it, read the result. Wrong → new hypothesis, never stack a second change on the first.
4. **Fix.** Write a failing check first when one fits (`scripts/checks`, a unit test). One fix at the root. Run the check again, then the wider suite.

## Stop signs

- "Quick fix now, look later", "just try X", several changes at once, a fix that reveals a new problem elsewhere.
- Three failed fixes in a row: stop. The picture is wrong or the design is. Write what you know in Linear and ask, or hand off.
- Host work stays in the lanes (`pve-op` first, no workarounds: CLAUDE.md „Host access”). A command the gate stopped is not rephrased.

## No root cause found

Say so, with what was ruled out and the probe that would settle it. Add logging or a check at the boundary rather than a guess in the code.
