---
type: Decision
title: Prefer ripgrep over grep
description: Agents and scripts search with ripgrep (rg) instead of grep; grep only where rg is not installed yet.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-05T11:09:00Z}
sources:
  - {id: HOM-640, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-640"}
  - {id: rg-vs-grep, resource: "https://dev.to/rahulxsingh/ripgrep-vs-grep-performance-benchmarks-and-why-ai-agents-use-rg-1716"}
---
# Decision: Prefer ripgrep over grep
Copy that applies (HOM-1025): [platform/decisions/ripgrep](../../platform/decisions/ripgrep.md); a decision change goes there and the same PR mirrors it here.

Owner decision 2026-11-25 (HOM-640).

## Context
Claude Code's Grep tool already runs ripgrep. Shell commands and scripts still call `grep` (about 60 files in `scripts/`, `deploy/`, `.ai/` on 2026-11-25), and `rg` was not installed in CT 103.

## Decision
Always prefer `rg` to `grep` and `git grep`:
- Agents search with the Grep tool, or `rg` in Bash; not `grep -r`, `git grep` or `find | xargs grep`.
- New or changed scripts use `rg` (also for filtering a pipe, e.g. `| rg -q`) when the target host has it.
- `grep` is allowed only where `rg` is not installed yet; say so in a comment and install `rg` there (package `ripgrep`, covered by unattended-upgrades).

## Consequences
- Install `ripgrep` in CT 103 first, then on other hosts where agents or scripts search (HOM-640 follow-up).
- Existing `grep` calls are not rewritten in bulk; switch them when a script is touched anyway.
- `rg` differs from `grep`: it skips `.gitignore`d and hidden files by default (use `-uu` to include them) and uses Rust regex (no backreferences; `-P` for PCRE2).
