# Starting runs: commands and their output

All commands run from the bot home; scripts come from the Orca server's clean `main` clone
`/home/dev/orca/homelab` (it is fast-forwarded by `wyzwalacz` and by deploys, never edited).

## `homelab-pr` for an issue

```
python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebieg start --workflow homelab-pr --issue HOM-686 --detach --source bot
```

- Reads the issue from Linear, creates an Orca worktree, runs implement → checks → PR → review.
  Takes 20–90 minutes and opens a PR; the PR then follows the normal review and merge path.
- Output: `run <id>  workflow homelab-pr  worktree <path>`, then `run <id> runs in Orca terminal
  …` or `… runs in the background, log <file>`. Exit 3 = started and detached (normal).
- Exit 2 = bad usage or unknown issue: pass on the message.
- `--source bot` marks the run as started from this chat in the registry.

## Review of a PR

```
python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/wyzwalacz cykl pr-review --tylko 725
```

This is the same cycle the `homelab/pr-review` automation runs, narrowed to one PR, so a review
the bot starts counts against the same rules.

Known limit (2026-11-27, until the Orca cutover HOM-662): this cycle gives the run the task line
`PR: #N <title>`, while `.ai/platform/engine/pr-flow/kod/automerge` and `.ai/platform/engine/pr-flow/kod/pr-review` only count runs
whose line is exactly `PR: #N`. So a review started here shows its verdict but does not unlock
`automerge`, nor count toward the 5-review limit there. Say so when the review passes, so the
owner does not wait for a merge that will not come on its own. It always exits 1 (by design: as an automation
precheck it must not start an agent); read its lines instead:

| Line | Meaning | Tell the owner |
|---|---|---|
| `pr-review: pr-review --pr 725 -> run <id> (rc 3)` | review started | run id |
| `pr-review: pr-review-b --pr 725 -> run <id> (rc 3)` | class B second review (Codex) started after a passing first one on this head | run id, that it is the second review |
| `#725: 5 review runs, limit 5: owner` | review limit reached | the owner decides what next (CLAUDE.md: a manual `pr-review` at most 5 per PR; merge-guard's runs follow its round budget) |
| `pr-review: nothing to do` | no review due | find out why (below) |
| `pr-review: another cycle is running` | the automation is in a cycle right now | try again in a minute |
| `pr-review: ERROR …` | the cycle failed | pass on the error |

`nothing to do` means one of: the PR is a draft, a Renovate PR or lacks `Closes HOM-` in its
body; its CI is not green yet (`gh run list --commit <head>`); or this head SHA already has a
review run (`przebiegi runs --workflow pr-review`, title `PR #725 …`). Check the cheapest first
and tell the owner which one; a new review needs a new commit, never a rerun of the same SHA.

## Following a run

`python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebiegi show <id>`: status, steps, a waiting gate
(`WAITING at gate …`, decided through skill `homelab-bramka`), `error:` on failure.
