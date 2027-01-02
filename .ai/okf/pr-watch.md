---
type: Module
description: PR watch session hook: heartbeat, detached scan, merge/conflict/red-CI context notes, handoff of abandoned conflicting PRs.
domain: agent-factory
code_refs: [.claude/hooks/pr-watch.py]
docs: [.ai/platform/standards/handoff/README.md]
generated: {by: claude-code/homelab, at: 2026-12-31T20:21:10Z}
stale_after: "2027-02-21"
---
# PR watch hook

Part of [owner-loop](owner-loop.md) (what runs around the owner without a session). Hook cost and wiring: [agent-hooks](agent-hooks.md).

## Facts
- PR watch (`.claude/hooks/pr-watch.py`, HOM-197), PostToolUse + UserPromptSubmit: every hook call writes a heartbeat for the session's branch (hook `cwd`) and, at most every 90 s, starts a detached scan (`git ls-remote` main; on a move seq+1, the last merged PR, and a fast-forward of the worktree that has `main` checked out (any scanning worktree, also detached `main-ro`, HOM-647) when clean; a checkout whose `main` ref moved without its files (index = tree of an earlier `main` in the reflog, no unstaged edits) is first repaired with `git read-tree -m -u <old> HEAD`, sync `repaired` (HOM-720); when it stays behind (`dirty`, `not fast-forward`) a session on main gets one note per main SHA; `gh pr list` open PRs with `mergeable`, UNKNOWN polled again). A session whose branch has an open PR gets one context note per merge (clean / CONFLICTS + what to do); red CI on its PR → one note per head SHA with the trimmed failed log (HOM-397, `ci-notes.json` written by the PR timer), silent on its first look unless conflicting. A CONFLICTING PR with no heartbeat on its branch for 30 min → `handoff --model sonnet` to resolve it, once per main SHA, a refusal retried after 15 min (the PR list is read again first); Renovate and PRs labelled `hold` skipped (HOM-2207). Its prompt: non-merge commits get an English Conventional Commits subject, push only as `check_forma.py commits && git push` after the last commit (HOM-1884); no owner merge ask unless „Orca review” is PASS on the current head SHA (HOM-2207). State `~/.cache/claude-pr-watch/state.json`, log `~/.local/state/claude-pr-watch/log.jsonl`.
- Each session runs the hook copy of its own checkout: a worktree without a merged hook change (e.g. the `hold` skip) keeps the old behaviour until it merges main (HOM-2207).
- Where `fcntl` is missing (owner's Windows laptop, HOM-672) the hook and `scan` exit 0 at once and do nothing.
- A push, `gh pr create`/`gh pr ready` or `pr-utworz` starts nothing (HOM-856, after K7): the HOM-604 `pr-powiadomienia po-ci` spawn is gone; drafts become ready via the [pr-timer](pr-timer.md) draft sweep, reviews via [merge-guard](merge-guard.md). The `pr-etykiety` hook still labels a `pr-utworz` PR (not with `--dry-run` or `--edytuj`).
