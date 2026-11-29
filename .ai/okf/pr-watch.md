---
type: Module
description: PR watch session hook: heartbeat, detached scan, merge/conflict/red-CI context notes, handoff of abandoned conflicting PRs.
domain: agent-factory
code_refs: [.claude/hooks/pr-watch.py]
docs: [docs/agent-handoff.md]
generated: {by: claude-code/homelab, at: 2026-11-29T00:31:31Z}
stale_after: "2027-02-21"
---
# PR watch hook

Part of [owner-loop](owner-loop.md) (what runs around the owner without a session). Hook cost and wiring: [agent-hooks](agent-hooks.md).

## Facts
- PR watch (`.claude/hooks/pr-watch.py`, HOM-197), PostToolUse + UserPromptSubmit: every hook call writes a heartbeat for the session's branch (hook `cwd`) and, at most every 90 s, starts a detached scan (`git ls-remote` main; on a move seq+1, the last merged PR, and a fast-forward of the worktree that has `main` checked out (any scanning worktree, also detached `main-ro`, HOM-647) when clean; a checkout whose `main` ref moved without its files (index = tree of an earlier `main` in the reflog, no unstaged edits) is first repaired with `git read-tree -m -u <old> HEAD`, sync `repaired` (HOM-720); when it stays behind (`dirty`, `not fast-forward`) a session on main gets one note per main SHA; `gh pr list` open PRs with `mergeable`, UNKNOWN polled again). A session whose branch has an open PR gets one context note per merge (clean / CONFLICTS + what to do); red CI on its PR → one note per head SHA with the trimmed failed log (HOM-397, `ci-notes.json` written by the PR timer), silent on its first look unless conflicting. A CONFLICTING PR with no heartbeat on its branch for 30 min → `handoff --model sonnet` to resolve it, once per main SHA, a refusal retried after 15 min; Renovate skipped. State `~/.cache/claude-pr-watch/state.json`, log `~/.local/state/claude-pr-watch/log.jsonl`.
- Where `fcntl` is missing (owner's Windows laptop, HOM-672) the hook and `scan` exit 0 at once and do nothing.
- `scripts/agent/pr-utworz` (HOM-645) counts as `gh pr create` for the CI-green waiter (not with `--dry-run`); the `pr-etykiety` hook labels its PR too (not with `--dry-run` or `--edytuj`).
