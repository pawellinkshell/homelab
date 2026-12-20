---
name: verification-before-completion
description: Use before saying work is done, fixed, green or deployed, and before commit, push, PR or handoff - runs the proving command first and returns the claim with its evidence (command, exit code, key output). Not for writing a red test for an acceptance criterion (skill kryterium-test-najpierw).
---

# Verification before completion

Adapted from obra/superpowers `verification-before-completion` (MIT, see `../NOTICE-superpowers.md`).

**No claim without fresh evidence from this turn.** „Should work”, „probably”, „looks right” are not evidence.

## Gate

1. Name the command that proves the claim.
2. Run it in full, now.
3. Read the output and the exit code.
4. Claim what the output says, with the evidence. If it fails, report the failure.

## Which command proves what

| Claim | Evidence | Not enough |
|---|---|---|
| Checks pass | `python3 .ai/platform/engine/checks/kod/run_checks.py` exit 0 | an earlier run, one check |
| CI green | `gh run list --branch <b>` for the head SHA (`gh pr checks` fails with our PAT) | a local run |
| Bug fixed | the original symptom no longer reproduces | the code changed |
| Deployed | `ssh pve-op app-deploy <stack>` output plus a smoke of the service | the deploy command returned |
| Backup works | the first night's job result | the job is configured |
| An Orca run says done | the run (`python3 .ai/platform/engine/orca/kod/rejestr.py get <id>`) | its report |
| Criteria met | each „Kryterium akceptacji” checked one by one | tests pass |

## Output

One line per claim, then the status of the report (`gotowe`, `częściowo`, `nieudane`, …):

```
<claim>: `<command>` → exit <code>, <key output line> @<short SHA>
```

A claim with no passing command is written as a failure or as „niesprawdzone”, never as done. The Stop hook `.claude/hooks/weryfikacja-przed-koncem.py` blocks once when a reply claims done after an edit without such a command.

## Stop signs

Words like „should”, „done!” before the run; committing or opening a PR unchecked; trusting a report; „just this once”. Report outcomes as they are: failed tests with their output, a skipped step as skipped.
