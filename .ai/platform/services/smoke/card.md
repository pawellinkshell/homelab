---
type: Module
description: Platform service smoke - smoke checks of every stack and component every 30 min, renowacja (deploy after merge with rollback), daily drift check and weekly image cleanup, timers in CT 103.
domain: foundations
code_refs: [.ai/platform/services/smoke/kod/**]
docs: [.ai/platform/services/smoke/kod/README.md, .ai/platform/standards/updates/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-21T16:00:00Z}
stale_after: "2027-03-04"
---
# Service: smoke

Shared platform service (tier 0, [platform](../../card.md)): it proves that what is deployed works and deploys what was merged. Runs on [claude](okf:infra/compute/claude) (CT 103). Stack lists, Jev scoring and the per-stack history stay in cards [updates-deploy](../../../okf/updates-deploy.md) and [updates-checks](../../../okf/updates-checks.md); agent folder [smoke](agent/card.md). Deploy: [DEPLOY.md](deploy/DEPLOY.md). Sources in brackets.

## Facts
- Host component in CT 103: scripts in `/usr/local/lib/homelab-smoke/`, four oneshot units with timers, run as user `claude`. [`.ai/platform/services/smoke/kod/manifest.json`]
- `.ai/platform/services/smoke/kod/` holds the only copy of the scripts (HOM-1738); `jev.py` is a copy of `.ai/platform/engine/jev/kod/jev.py`, `test_instalacja.py` keeps it identical. [`.ai/platform/services/smoke/kod/README.md`]
- `moduly.json` is generated from every `module.yaml` (checks, known objects, e2e pages, deploy mode; HOM-1027); `smoke.py`, `e2e.py` and `renowacja.py` list by hand only what has no owner, and fail without the file. [`.ai/platform/engine/okf/kod/module_contracts.py` `smoke_data`; `.ai/platform/services/smoke/kod/test_smoke.py` `Contracts`]
- `.ai/platform/services/smoke/kod/stosy.py` resolves a stack's directory, `<x>/kod/` under `.ai/modules`, `.ai/platform/engine`, `.ai/platform/services`, `.ai/infra/updates`, `.ai/infra/compute` (this order, HOM-1670) before `deploy/<x>/` (D12 of HOM-867; a symlink on that path is not the new place, as in pve-op's git tree lookup, HOM-1214), and lists `[apps]`/`[deploy]` names from pve-op `policy.toml`; `wdroz.py` and `renowacja.py` import it from their install directory (HOM-1154), so `.ai/platform/services/smoke/kod/manifest.json` installs it with them. [`.ai/platform/services/smoke/kod/stosy.py`; `.ai/platform/services/smoke/kod/test_stosy.py`; `.ai/platform/services/smoke/kod/test_instalacja.py`]
- `homelab-smoke.timer` (`*:7/30`): `smoke.py` checks all stacks and writes `/var/lib/claude-usage/smoke.json`, served on `192.168.51.15:8770` for the tile „Testy działania”; a failed check is a tile result, not a failed unit (`SuccessExitStatus=1`). [`.ai/platform/services/smoke/kod/homelab-smoke.timer`; `.ai/platform/services/smoke/kod/README.md` „Jak działa”]
- App checks go through the read-only gate (`:8200/zdrowie/<x>` and the data ports), never to an app port. [`.ai/platform/services/smoke/kod/README.md` „Jak działa”]
- DNS checks (AdGuard, router) go direct, not through the gate; `dns_query` sends a query at most twice (2.5 s each, same qid), because AdGuard silently drops queries above ~20/s per client (HOM-1069). [`.ai/platform/services/smoke/kod/smoke.py` `dns_query`; `.ai/platform/services/smoke/kod/test_smoke.py` `DnsResend`]
- Coverage: every `[apps]` stack and `[deploy]` component in `.ai/platform/services/pve-op/kod/policy.toml` has smoke checks (`module.yaml`, or `smoke.py` without an owner); a stack without a page gets a container check (`docker ps` of the compose project over ssh), a host component gets a unit check (`ssh pve-op status`, `active`). [`.ai/platform/services/smoke/kod/README.md` „Jak działa”]
- Stack `claude` also checks the symlinks in `~/.local/bin` of CT 103 (HOM-1879): a broken one, or one pointing into a worktree other than `main-ro`, is a FAIL (`pve-op drift` does not see them); no such directory = SKIP. [`.ai/platform/services/smoke/kod/smoke.py` `dowiazania_local_bin`; `.ai/platform/services/smoke/kod/test_smoke.py` `LocalBinLinks`]
- `homelab-renowacja.timer` (`*:20/30`, the script skips 01:30–05:00): deploys stacks and components changed by merges through `wdroz.py` (deploy, smoke, rollback on ❌), then one `pve-op drift json`, a PR comment and label `wdrożone` or `wycofane`; ❌ also opens a Linear issue and a revert PR. State `/var/lib/homelab-renowacja/stan.json`. [`.ai/platform/services/smoke/kod/homelab-renowacja.timer`; `.ai/platform/services/smoke/kod/README.md` „Wdrożenie aktualizacji Renovate”]
- `wdroz.py` limits (HOM-1265): one smoke pass is cut after `PASS_MAX` (600 s) as ❌; an `app-deploy`/`deploy`/rollback SSH call with no answer ends with exit 1 and `UNKNOWN_STATE`, so renowacja holds the stack (no rollback, no retry). `SSH_TIMEOUT` (1800 s) covers the longest pve-op `compose_up` (build 900 + up 600 + one restart step 120 + state 60 s); a test sums the pve-op limits (HOM-1448). [`.ai/platform/services/smoke/kod/wdroz.py` `run_pass`, `pve_op`; `.ai/platform/services/smoke/kod/test_wdroz.py`]
- Set `RECZNE` holds stacks and components deployed by hand on purpose (database migration on start or no backup before deploy that `app-rollback` cannot undo: immich, pocket-id, langfuse, zdrowie, beets; a CT 101 component pve-op changes only at night): renowacja never deploys or rolls them back, a Renovate update of such a stack opens a Linear issue `czeka-na-właściciela` with a „Dla właściciela” ask, the drift check reports them until someone deploys. A Renovate update deploys only AUTO stacks, and only when `docker-compose.yml` alone changed (otherwise a PR comment); `app-diff` runs before every `app-deploy`; `tryb()` is the one branching. [`.ai/platform/services/smoke/kod/renowacja.py` `RECZNE`; modules (langfuse too since HOM-1370): `deploy.mode: manual` in `module.yaml`] HOM-1613: the zdrowie ask carries the `grafana-dane` backup and restore; HOM-1625: no ask while the running Grafana has main's image: a Renovate compose update of zdrowie then deploys like AUTO, `wdroz.py --renovate zdrowie` checks the Grafana image of the `app-diff` commit and runs `app-deploy zdrowie <that commit>` (other image or unreadable = exit 124, nothing deployed); each pass drops `czeka-na-właściciela` (with a note) from a `renowacja-reczne:` ask whose stack drift shows `ok`; a `garmin-fetch-data` restart loop with no route to Garmin is a smoke WARN.
- `homelab-drift.timer` (09:40): one read-only `ssh pve-op drift json` → `:8770/drift.json` for the tile, one agent issue when something drifted longer than 24 h. [`.ai/platform/services/smoke/kod/homelab-drift.timer`; `.ai/platform/services/smoke/kod/manifest.json` description]
- `homelab-sprzatanie.timer` (hourly :10, HOM-1584; full reclaim without the 7-day wait at df ≥ 85 %): Docker image and build-cache cleanup in CT 101 over ssh; each repository's rollback image stays 7 days after it is replaced. [`.ai/platform/services/smoke/kod/homelab-sprzatanie.timer`; `.ai/platform/services/smoke/kod/manifest.json` description]
- Secrets: the four units see in `~/.config/homelab/` only `bramka-token`, `linear-token`, `openrouter-jev` and `e2e/` (agent-e2e passwords of stack `logowanie`, HOM-642; `TemporaryFileSystem=` + `BindReadOnlyPaths=`; `test_sekrety_jednostek.py`). [`.ai/platform/services/smoke/kod/README.md` „Sekrety”]

## Do
- Change a check of a stack with `module.yaml`: edit that file, then `python3 .ai/platform/engine/okf/kod/module_contracts.py --write`. Any other: edit `.ai/platform/services/smoke/kod/` and run its `test_*.py`.
- A new stack or component gets its checks (`module.yaml`, else `smoke.py`) in the same PR (the coverage test fails otherwise).

## Don't
- Never point a check at an app port; never deploy a stack held by an open renowacja issue. [agent folder smoke]
- Never give these units a secret outside the bind list in all four unit files.

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py <stack>`; `curl -s http://192.168.51.15:8770/smoke.json`.
