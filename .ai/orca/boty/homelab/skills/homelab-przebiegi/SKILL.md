---
name: homelab-przebiegi
description: Starts one Orca run for the homelab when the owner asks for it in chat - `homelab-pr` to implement a HOM Linear issue end to end (branch, checks, PR), or a `pr-review` of an open pull request of pawellinkshell/homelab - and reports the run id and how to follow it. Use it when the owner says e.g. „zrób HOM-686”, „weź HOM-690 do roboty”, „puść recenzję #725”, „zrób review PR 731”, „odpal homelab-pr dla …”. Not for status questions, gate decisions or anything the owner did not ask to start.
---

# Start a run on request

A run costs money and opens PRs, so it starts only when the owner asked for exactly that work,
once per request. The runs themselves do the work, the checks and the review; you only start
them with the commands below and tell the owner what happened.

## Which run

| Owner asks | Run | Command |
|---|---|---|
| implement / take / do issue HOM-x | `homelab-pr` | `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebieg start --workflow homelab-pr --issue HOM-x --detach --source bot` |
| review PR #N | `pr-review` (and `pr-review-b` for class B) | `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/wyzwalacz cykl pr-review --tylko N` |

Anything else (another workflow, a host operation, several issues at once): ask the owner what
exactly to start, or say it is not a bot request. Never chain a second run on your own.

## Before starting

Check with the read commands of skill `homelab-status` (one or two calls), because a wrong
start wastes a run:

- `homelab-pr`: the issue exists, is not Done or Canceled, and no `homelab-pr` run for it is
  running: `przebiegi runs --workflow homelab-pr --limit 15 --json` and match the `issue` field
  on runs whose `status` is not `done`, `failed` or `cancelled` (the text listing cuts titles at 60 characters, so the issue id may be
  missing there). If one runs, give its id instead of starting another.
- `pr-review`: the PR is open. Do not check the review limit or CI yourself: `wyzwalacz` keeps
  the rules (green CI of the head, at most 5 reviews per PR, one per head SHA, the class B
  second review). Its output says what it did.

Details and how to read the output: [references/przebiegi.md](references/przebiegi.md).

## After starting

Reply in Polish, two or three lines: what started (workflow, issue or PR), the run id, and how
to follow it („zapytaj mnie o status przebiegu <id>”). If `wyzwalacz` started nothing, pass on
its reason in plain words (e.g. CI not green yet, limit of 5 reviews reached: then the owner
decides). For a review, add that its verdict does not unlock `automerge` yet (the known limit in
the reference). If the command fails or the Jev gate denies it, say which and stop.
