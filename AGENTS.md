# AGENTS.md

The rules of this repository are in [CLAUDE.md](CLAUDE.md). Read the whole file before your first action: it binds every agent, Codex included. Do not copy its rules here.

Only what differs for Codex:

- Skills named there live in `.claude/skills/<name>/SKILL.md`: read the file and follow it.
- OKF cards: MCP server `okf`, or `okf search --for-path <file> .ai`.
- Claude Code hooks do not run for you, so run the checks they would remind you of yourself.
- Hosts `pve` and ASUS: only `ssh pve-op <op>`. Other routes are blocked on the owner's laptop ([.ai/platform/engine/codex/kod](.ai/platform/engine/codex/kod/README.md)).
