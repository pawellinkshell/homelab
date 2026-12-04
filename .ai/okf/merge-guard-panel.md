---
type: Workflow
description: merge-guard read-only panel on CT 103 :8090 (merge-guard-ui.service) - /api/status fields (mode ACTIVE or SHADOW_MODE=all, fuse, merging, PR queue, decisions, timeline, upcoming, next tick, merges and deploys), the page, the Claude account and usage shown, and what it must never do.
domain: agent-factory
code_refs: [scripts/agent/merge_guard/web.py, scripts/agent/merge_guard/panel.html, scripts/agent/test_merge_guard_web.py, deploy/merge-guard/merge-guard-ui.service]
docs: [deploy/merge-guard/README.md]
generated: {by: claude-code/homelab, at: 2026-12-04T16:00:00Z}
stale_after: "2027-03-01"
---
# merge-guard panel (HOM-813, HOM-852, HOM-855, HOM-888)

Part of [merge-guard](merge-guard.md); keys and deploys it shows: [merge-guard-executor](merge-guard-executor.md); usage source: [ai-capacity](ai-capacity.md).

## Facts
- `merge_guard/web.py` + `panel.html`, unit `merge-guard-ui.service` (CT 103, `http://192.168.51.15:8090`, no login, LAN only, owner installs; `ProtectSystem=strict`, no StateDirectory). Standard library only; also `python3 -m scripts.agent.merge_guard.web` from the repo root. Env: `MERGE_GUARD_UI_PORT` (8090), `MERGE_GUARD_UI_HOST`, `MERGE_GUARD_UI_ENV_FILE`; exit 2 on bad settings, 0 on a code change (systemd restarts).
- `GET /` polls `GET /api/status` every 3 s; other paths 404, other methods 501. Missing, empty or cut files give fewer rows, never 500.
- `/api/status` (K7): `mode` = `ACTIVE` or `SHADOW_MODE=all`, `fuse` (bool), `classes`, `merging` (`["A","B"]` or `[]`), all from one read of the env file per request (`tryb.live_classes`), not the snapshot; `claude`; `prs` (snapshot rows with `gates`, `override`, `draft`, `mode`); `decisions` (newest 50 of the last 256 KiB of the log); `snapshot` (stale after 2 intervals + 60 s); `timeline` (newest `TIMELINE` 30 `executed: true` lines); `next_tick` (snapshot `ts` + `interval`, bad or over 1 d → 300 s `assumed`, `overdue` = now > `at` + 60 s, no snapshot → `available: false`); `upcoming`; `deploys` (newest 10 merges/deploys from `executor.json`, no comment ids). The K-stage counters and labels are gone. An old-shape `state.json` (before K7) still renders until the next tick rewrites it.
- `upcoming` (HOM-852): one item per live row: `pr`, `sha` (7), `klasa`, `kind`, `text`, `stages`, `at` (None = waits for a person), `until`, `since`; timed first. `MERGE` of A/B → `scalenie` next tick only when its key is in `executor.json` with outcome `automerge` and `report.json` holds this head's very `success` signature (`github_reporter.outcome` of the row), else `scalenie_czeka`; WAIT/RETRY on `scalenie`, and a MERGE row that already has its automerge key (the same-tick merge of HOM-861; before HOM-888 it was announced as `scalenie` after a failed merge), by key `mg:<pr>:<sha>:automerge[:retry]`: none → `scalenie`/`ponowienie`, `starting` → `sprawdzenie`, `nieudane` → `ponowienie` (after the retry `eskalacja`), `merged` → gone; under the fuse nothing is announced (no live row); C `ASK_OWNER_MERGE`/`WAIT_OWNER` → `wlasciciel_scala`. START/RETRY: per stage, a running key → WAIT, a stored result → the engine's transition (FAIL → `poprawka` or `eskalacja` when rounds run out, `nieznane` → `ponowienie` or `eskalacja` by `engine.after_unknown` (also a failed merge: `nieudane` without/with the retry key), LIMIT → `pauza`), no key → the row's action; Claude starts during the queue-wide pause → `pauza` until the later of `hold.until` and the account reset. `WAIT` → `w_toku`; `ESCALATE`/`WAIT_OWNER` → `eskalacja`; `RETURN_FOR_FIX`/`WAIT_PUSH` → `poprawka`; `HOLD_LIMIT` → `pauza`; `HOLD_GATE` → `brama`.
- `executor.json` is read only for its keys (`pr`, `sha`, `stage`, `action`, `outcome`, `ts`), stored result states and `wdrozenia`; `report.json` only for `checks` (sha, sig, fail_sig). Unreadable = empty, a date past year 9999 = no time.
- Page: mode banner (`ACTIVE` / `SHADOW_MODE=all`), account, „Najbliższe akcje” with the countdown above the PR table, one track per PR (parallel stages side by side, lit where passed; owner rows first, then fixes; Renovate and drafts collapsed), „Scalenia i wdrożenia”, „Oś zdarzeń” above „Ostatnie decyzje”. System fonts; redraws only changed parts; stacks under 1100 px.
- Stage labels: `panel.html` `STATUS` names every engine `Status` value and `nie_dotyczy` (test `PanelLabels`); `doradczo` (an advisory Codex FAIL, HOM-883) shows „FAIL doradczo” and lights the step like PASS.
- Account: `CLAUDE_CONFIG_DIR` re-read per request from the env file, else the process env, else claude-usage's default. Plan `Pro`/`Max`/`unknown` from `claudeAiOauth.subscriptionType`, else `.claude.json` `oauthAccount.organizationType`.
- Usage: `fetch_usage()` of `deploy/claude-usage/claude-usage` (module loaded, script not run), cached per login file (path, mtime, size) for `MERGE_GUARD_UI_USAGE_TTL` (60 s, min 10); errors cached too and shown as `nieznane`; `LIMIT` = a window fully used. The dispatcher pauses on `usage.json` of the default account only.

## Do
- Check: `curl -s http://192.168.51.15:8090/api/status | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["mode"], d["merging"])'`; logs `journalctl -u merge-guard-ui.service`; tests `python3 scripts/agent/test_merge_guard_web.py`.

## Don't
- The panel stays read-only: no GitHub or Linear call, no process, no file write; no token or file text in any reply or log (errors name only type or HTTP code).
