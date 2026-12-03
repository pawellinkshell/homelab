---
type: Workflow
description: The read-only merge-guard panel on CT 103 :8090 (web.py + panel.html) - /api/status fields, the Claude account and limit, the countdown to the next tick, the upcoming actions per live PR and the timeline of executed actions (HOM-813, HOM-852).
domain: agent-factory
code_refs: [scripts/agent/merge_guard/web.py, scripts/agent/merge_guard/panel.html, scripts/agent/test_merge_guard_web.py]
docs: [deploy/merge-guard/README.md]
generated: {by: claude-code/homelab, at: 2026-12-03T18:00:00Z}
stale_after: "2027-03-01"
---
# merge-guard panel (HOM-813, HOM-852)

Part of [merge-guard](merge-guard.md); K5 merges and deploys: [merge-guard-k5](merge-guard-k5.md).

## Facts
- `merge_guard/web.py` + `panel.html`, unit `merge-guard-ui.service` (CT 103, `http://192.168.51.15:8090`, no login, LAN only, owner installs; `ProtectSystem=strict`, no StateDirectory). Standard library only; also `python3 -m scripts.agent.merge_guard.web` from the repo root.
- `GET /` polls `GET /api/status` every 3 s: `claude`, `prs`, `decisions` (newest 50 of the last 256 KiB; missing, empty or cut log = fewer lines, never 500), `snapshot` (stale after 2 intervals + 60 s; `github_report` says whether the report is on); every PR row has `gates`, `override`, `draft`, `mode` (`LIVE` only if the snapshot or log, else `SHADOW_MODE`, says so). Other paths 404, other methods 501.
- Page: one track per PR (parallel stages as a passing loop, lit where passed), owner rows first, then fixes; Renovate and drafts collapsed. System fonts only; redraws a part only when its data changed; stacks under 1100 px.
- Account: `CLAUDE_CONFIG_DIR` re-read per request from `/etc/default/merge-guard`, else the process env, else claude-usage's default. Plan `Pro`/`Max`/`unknown` from `claudeAiOauth.subscriptionType`, else `.claude.json` `oauthAccount.organizationType`.
- Usage: `fetch_usage()` of `deploy/claude-usage/claude-usage` (module loaded, script not run), cached per login file (path, mtime, size) for `MERGE_GUARD_UI_USAGE_TTL` (60 s, min 10); errors are cached too and show as `nieznane`. `LIMIT` = a window fully used (`sources.used_up`); errors name only type or HTTP code, never file text.
- The dispatcher reads `usage.json` anew on every tick (nothing kept), only the default account `~claude/.claude`: after a new login there it follows once claude-usage rewrites the file (timer every 5 min) and the next tick runs, no restart. A `CLAUDE_CONFIG_DIR` account of the panel is not seen by the dispatcher.
- Panel wording: the queue line speaks about the Claude stages only; the rest of the queue goes on.
- Env: `MERGE_GUARD_UI_PORT` (8090), `MERGE_GUARD_UI_HOST`, `MERGE_GUARD_UI_ENV_FILE`; exit 2 on bad settings; exits 0 on a code change (systemd restarts).

## Upcoming actions (HOM-852)
- A snapshot row says what the last tick **did** (decide → execute → snapshot), not what comes. `/api/status` adds `next_tick`, `upcoming`, `timeline`.
- `next_tick`: `at` = snapshot `ts` + `interval` (bad or missing interval: 300 s, `assumed`); `overdue` = now > `at` + `LATE` (60 s): service down, a long tick or an unread PR list. No snapshot: `available: false`. The page counts down itself on the server clock (no redraw every poll).
- `upcoming`: one item per `LIVE` row (shadow rows nothing): `pr`, `sha` (7), `klasa`, `kind`, `text`, `stages`, `at` (None: waits for a person), `until`, `since`; timed first. Rules: `MERGE` + `k5` → `scalenie` next tick; `WAIT`/`RETRY` on `scalenie` + `k5` read `mg:<pr>:<sha>:automerge[:retry]` in `executor.json`: none → `scalenie`/`ponowienie`, `starting` → `sprawdzenie`, `nieudane` → `ponowienie` (after the retry: `eskalacja`), `merged` → gone (timeline); without `k5` → `automerge` (old path, no time); C `ASK_OWNER_MERGE`/`WAIT_OWNER` on `scalenie` → `wlasciciel_scala`; `START`/`RETRY` whose row `keys` are all in `executor.json` → `w_toku` with `since`, else `start`/`ponowienie` next tick; `WAIT` → `w_toku`; `ESCALATE`/`WAIT_OWNER` → `eskalacja`; `RETURN_FOR_FIX`/`WAIT_PUSH` → `poprawka`; `HOLD_LIMIT` → `pauza` at the first tick ≥ `until` (latest; a free reading ends it sooner); `HOLD_GATE` → `brama`.
- `timeline`: the newest `TIMELINE` (30) `executed: true` lines of the same log tail, apart from the 50 decisions. `executor.json` is read only for its keys (`pr`, `sha`, `stage`, `action`, `outcome`, `ts`); unreadable = {} (never 500).
- Page: „Najbliższe akcje” (departure clock with a bar over the interval, then the list; owner items amber, fixes red, pauses violet) above the PR table, „Oś zdarzeń” above „Ostatnie decyzje”.
