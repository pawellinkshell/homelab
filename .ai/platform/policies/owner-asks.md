---
type: Policy
title: Talking to the owner
description: How to report to and ask the owner: Polish, full commands, full links, never ask for a go-ahead.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2027-01-01T02:19:32Z}
sources:
  - {id: HOM-220, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-220"}
  - {id: HOM-564, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-564"}
  - {id: HOM-1694, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-1694"}
  - {id: CLAUDE.md, resource: "https://github.com/pawellinkshell/homelab/blob/main/CLAUDE.md"}
---
# Policy: Talking to the owner

## Rules
- Never ask „may I start / do X”: decide, act, report afterwards; note defaults taken in Linear. Ask only for real blockers (merge of class C, toggle, router, secret, account, decision).
- A merge ask (class C) only after the review `VERDICT: pass` and green CI of the PR head, and the ask states both (e.g. „Recenzja PASS, CI zielone (commit abc1234)”); never „scal po zielonym CI” (HOM-564, PR #602). `owner-inbox check` enforces it.
- Exception: a Renovate PR (author `renovate[bot]`, or a `renovate/` branch of this repo) gets no review; its merge ask names green head CI and the Jev gate result instead (e.g. „CI zielone, bramka Jev czerwona (wynik 0.76)”), and links only Renovate PRs (HOM-1361, HOM-1378; `owner-inbox check` enforces it).
- When the owner has to create the PR (e.g. `.github/workflows/`), the ask carries the ready commit subject, PR title and PR description, inside full commands ending in `gh pr create` (HOM-1694, PR #1369). Before posting, the agent commits the same change locally and passes `python3 .ai/platform/engine/checks/kod/check_forma.py commit <msg-file>` and `python3 .ai/platform/engine/checks/kod/check_forma.py pr --body-file <body-file> --title '<title>' --issue-file <issue-file>`.
- The merge step of that ask waits for a green `merge-guard` on the PR: „Poczekaj na zielony `merge-guard`, dopiero wtedy scal; czerwony lub w toku: nie scalaj”. This replaces the PASS and CI statement above, as the PR does not exist yet; `owner-inbox check` accepts it only with `gh pr create` and no PR link or number.
- Every ask: one Linear comment „**Dla właściciela**” (shape in CLAUDE.md), checked with `.ai/platform/engine/pr-flow/kod/owner-inbox check -`, label `czeka-na-właściciela`.
- Never ask the owner to run what an agent can: `ssh pve-op …`, or a command on the account `claude` (CT 103) or `dev` (CT 104), unless it needs a secret or an interactive login; `owner-inbox check` enforces it (HOM-2247).
- Walkthroughs: every command in full, in order, one code block per step (`pct enter`, `su -`, `exit` too); never „the command from HOM-xx”. One `read -rs` per secret, no loops. Full paths for `/usr/local/sbin` scripts inside `pct enter`.
- Any HOM issue the owner must act on: full Linear link (`https://linear.app/pawel-linkshell-homelab/issue/HOM-xx`).
- Visual checks (screenshots, layout, 1440/390 px) are the agent's: agent browser via the gate ([agent-browser](../../okf/agent-browser.md)); never ask the owner (owner 2026-11-24, HOM-554). Out of the browser's reach → issue to add the page to the gate, not an owner ask.
- Fetch run results yourself (`python3 .ai/platform/engine/orca/kod/rejestr.py runs`, `… get <id>`); never ask the owner to paste them.
- An instruction that failed in practice is fixed in docs, scripts and the Linear comment in the same PR, not promised.
- Linear comments from a file: `.ai/platform/engine/pr-flow/kod/linear comment HOM-xx -f <file>` (without `-f` the path itself is posted); a unique temp file per comment.

## Why
The owner does not want to click, paste or decode references; they got lost on reused commands and secret loops (HOM-134), and bare paths were posted as comments (11-16).

## Check
- `.ai/platform/engine/pr-flow/kod/owner-inbox check -` passes on the draft.
