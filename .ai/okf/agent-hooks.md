---
type: Module
description: Claude Code session hooks (claude ps guard, PATH, work cursor, pr-watch cost), plugins and skills, OKF MCP search.
domain: agent-factory
code_refs: [.claude/hooks/claude-ps-guard.py, .claude/hooks/claude-path.py, .claude/hooks/kursor.py, .claude/hooks/macierz-akcji.py, .claude/hooks/powtorka-bledu.py, .claude/hooks/sekrety-wychodzace.py, .claude/hooks/straznik-odczytu.py, .claude/hooks/test_claude_ps_guard.py, .claude/hooks/test_kursor.py, .claude/hooks/test_macierz_akcji.py, .claude/hooks/test_powtorka_bledu.py, .claude/hooks/test_sekrety_wychodzace.py, .claude/hooks/test_straznik_odczytu.py, .claude/hooks/test_pr_watch.py, .claude/hooks/test_pr_etykiety_hook.py]
docs: [docs/agent-handoff.md]
generated: {by: claude-code/homelab, at: 2026-11-25T00:00:00Z}
stale_after: "2027-02-11"
---
# Session hooks, plugins, OKF search

Part of [token-economy](token-economy.md) (model, session length, cache).

## Facts
- HOM-346 hooks: PreToolUse Bash `.claude/hooks/claude-ps-guard.py` denies `claude ps` / `claude -p ps` (also path-prefixed, after `;`/`&&`/`|`/`$(`) with a pointer to `sesje-stan` / `claude agents`; SessionStart `claude-path.py` appends `~/.local/bin` to PATH via `$CLAUDE_ENV_FILE` when `claude` is not on PATH (background sessions from `handoff`). Tests: `test_claude_ps_guard.py`.
- Work cursor (`.claude/hooks/kursor.py`, HOM-219), PostToolUse + UserPromptSubmit: keyed by the Claude Code process (pid + start; survives `/clear`), state `~/.local/state/claude-kursor/`. A bare „kontynuuj”/„dalej”/„continue” (≤ 80 chars, optional HOM-xx) gets this window's issue, branch, dir and last agent sentence, plus other live windows; no cursor → list them and ask, never guess. Issue only from a Bash command (first match) or a Linear call's id fields, never from edited/read file text; else the branch issue, only on a branch change.
- PR watch hook (`.claude/hooks/pr-watch.py`, HOM-197, details in [owner-loop](owner-loop.md)): the hook itself has no network and costs a few ms; the scan runs detached at most every 90 s. Its context note is one short line unless the PR conflicts.
- Plugins and skills (HOM-372, 2026-11-18): project `enabledPlugins` in `.claude/settings.json` from `claude-plugins-official`: `session-report` (HTML token/cache report of past sessions), `claude-md-management` (audit CLAUDE.md and, by hand, OKF cards), `claude-code-setup` (one-off automation advice), `pyright-lsp` (needs the `pyright` binary on the host; not installed, plugin idle until then), `playground` (HOM-416: one-file interactive HTML explorers, e.g. the HOM-415 audit map; skill text loads only when invoked). Own copies in `.claude/skills/` of Superpowers `systematic-debugging`, `writing-plans`, `verification-before-completion` (MIT, commit pinned in `NOTICE-superpowers.md`); no other Superpowers part. Measured with `claude -p --model sonnet "/context"` in CT 103: Skills 309 → 807 tokens, deferred system tools 14.0k → 14.7k, total 18.2k both ways (Linear MCP count varies per connect, ignore); budget +2k met. claude-hud statusline: code read (no network, no runtime deps, own sandbox), pin `9d2b6fa4df43c8ced61c0c23956fd291551726ac`, but needs Node ≥ 22.18 and CT 103 has none: tracked in HOM-374.
- OKF pull search (HOM-452): MCP server `okf` (`.mcp.json`, project scope, enabled by `enabledMcpjsonServers` in `.claude/settings.json`) adds three deferred tools `okf_search`/`okf_show`/`okf_validate` (write tools denied); a card comes back only when asked, so read `index.md`, then `okf search --for-path <file> .ai` or `okf_search`, instead of opening many cards. CLI is cheaper than the MCP schema load for one-off lookups.
