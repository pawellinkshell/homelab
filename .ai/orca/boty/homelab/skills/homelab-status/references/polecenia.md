# Read-only commands (CT 104, bot home as cwd)

`R=/home/dev/orca/homelab` is the Orca server's clean `main` clone; write the full path in each
command (the Jev gate scores commands with variables higher). `orca` is the Orca CLI Orca's own
instructions name (`"${ORCA_CLI_COMMAND:-orca}"`).

## Linear (team HOM)

| Question | Command |
|---|---|
| one issue: title, state, labels, description | `orca linear issue HOM-678 --json` |
| open issues | `orca linear list --team HOM --filter open --limit 30 --json` |
| search by words | `orca linear search "<words>" --json` |

`issue` returns the fields (state, labels, assignee, description, url), not the comments; when
the answer is in a comment, give the issue link.

## GitHub (repo pawellinkshell/homelab)

| Question | Command |
|---|---|
| open PRs | `gh pr list --repo pawellinkshell/homelab --state open --json number,title,isDraft,headRefOid,author,labels` |
| one PR | `gh pr view 725 --repo pawellinkshell/homelab --json number,title,state,isDraft,headRefOid,mergeable,labels,body,url` |
| CI of a PR head | `gh run list --repo pawellinkshell/homelab --commit <headRefOid> --json workflowName,status,conclusion` |
| review verdicts | `gh pr view 725 --repo pawellinkshell/homelab --comments` (look for `VERDICT: pass|fail` and the head SHA it names) |

The CT 104 token cannot read single check runs: `gh pr checks` and `statusCheckRollup` fail
with „Resource not accessible”. Use `gh run list --commit` for CI. CI is green when every
workflow of the head SHA is `completed` with `success`.

Merge classes: A (docs, cards) and B (live with pipeline) merge through `automerge` after a
passing review; class C (permission files, `CLAUDE.md`, `.claude/**`, `.github/**`, the Jev
gate) only the owner merges.

## Orca runs (registry `~/.local/state/homelab/orca-runs`)

| Question | Command |
|---|---|
| newest runs | `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebiegi runs --limit 15` |
| runs of one workflow | `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebiegi runs --workflow pr-review --limit 10` |
| one run: steps, gate, error | `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebiegi show <id>` |
| one field | `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebiegi get <id> --field status` |

`show` prints `WAITING at gate <node>: <message>` for a run waiting for the owner. Judge a run
by `status` and `end`, never by a step being `done`. The text listing cuts titles at 60
characters; to find the runs of one issue or PR, add `--json` and match the `issue` or `pr`
field (the JSON also holds every step, so keep `--limit` small).
