---
type: Guide
description: Engine part codex - managed requirements and the SSH guard hook that keep Codex on the owner's laptop on lane 1 (ssh pve-op); installed by the owner.
domain: agent-factory
code_refs: [.ai/platform/engine/codex/kod/**]
docs: [.ai/infra/compute/claude/kod/README.md, .ai/platform/engine/claude-gate/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T21:30:34Z}
stale_after: "2027-03-18"
---
# Engine part: codex (laptop rules of Codex)

Part of [engine](../card.md). Detail stays in cards [agent-hooks](../../../okf/agent-hooks.md) and [host-access](../../../okf/host-access.md); this card only routes. Sources in brackets.

## Facts
- `kod/requirements.toml` holds static `forbidden` prefixes and registers the `PreToolUse` hook `kod/ssh-straznik.py`; together they leave Codex only `ssh pve-op <op>` for `pve` and ASUS, and no login to CT 103. [`kod/requirements.toml`; `kod/ssh-straznik.py` docstring]
- It is a guardrail against mistakes, not a security boundary: Codex runs as the same user as Claude Code. [`kod/README.md` „Granice”]
- The hosts read installed root-owned copies in `/etc/codex`, never the repo path; the owner installs them in WSL. [`kod/README.md` „Instalacja”]
- `.ai/platform/engine/claude-code/kod/stanowisko-check` (role `wsl`) compares the installed copies with `origin/main`. [`.ai/platform/engine/claude-code/kod/stanowisko-check` `MANAGED`]

## Do
- After a content change of either file, ask the owner to repeat the install; a path change alone needs none.

## Don't
- Never loosen a rule without the owner: the folder is class C. [`.ai/platform/engine/pr-flow/kod/klasy.json`]

## Check
- `python3 .ai/platform/engine/codex/kod/test_ssh_straznik.py` (oracle `stos:codex`).
