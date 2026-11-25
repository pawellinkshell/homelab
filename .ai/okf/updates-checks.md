---
type: Module
description: Checks after updates: smoke of all stacks every 30 min, E2E via the agent browser, image cleanup, drift check.
domain: platform
code_refs: [scripts/smoke/smoke.py, scripts/smoke/e2e.py, scripts/smoke/smoke.json, scripts/smoke/sprzatanie.py, scripts/smoke/drift.py, scripts/smoke/test_smoke.py, scripts/smoke/test_e2e.py, scripts/smoke/test_sprzatanie.py, scripts/smoke/test_drift.py, deploy/smoke/smoke.py, deploy/smoke/e2e.py, deploy/smoke/smoke.json, deploy/smoke/sprzatanie.py, deploy/smoke/drift.py, deploy/smoke/homelab-smoke.*, deploy/smoke/homelab-sprzatanie.*, deploy/smoke/homelab-drift.*]
docs: [docs/aktualizacje.md, deploy/smoke/README.md]
generated: {by: claude-code/homelab, at: 2026-11-25T01:30:00Z}
stale_after: "2027-02-11"
---
# Update checks: smoke, E2E, image cleanup, drift

Part of [updates](updates.md) (who updates what, rules for Renovate PRs).

## Facts
- Smoke of all stacks every 30 min: `homelab-smoke.timer` in CT 103 (component `deploy/smoke`, copies of `scripts/smoke/smoke.py`+`e2e.py`+`smoke.json`, kept identical by a test) writes `/var/lib/claude-usage/smoke.json` → Homepage tile „Testy działania”. Stacks not deployed yet go under `"wylaczone"` in `smoke.json` (SKIP, not FAIL).
- Coverage (HOM-583): every `[apps]` stack and `[deploy]` component of `deploy/pve-op/policy.toml` has a `smoke.STACKS` entry (`test_smoke.py` `Coverage` fails otherwise). No page or gate path → `kontenery` (compose project `docker ps` over `ssh docker`/`ssh krytyczne`); host components → `jednostki` (`ssh pve-op status <target> <unit>`, `Active: active`; units only from the target's `read_units`, tested). About 23 extra lane-0 reads per run.
- Smoke known objects (HOM-316): `smoke.json` holds `immich.asset_id` (a favourite photo, safe from HOM-9 cleanup) and `paperless.query` (`umowa`, 72 docs); poczta IMAP runs `doveadm mailbox list` in `poczta-dovecot` over `ssh docker` (Dovecot port stays inside Docker, no password read). Only HA stays SKIP.
- `scripts/smoke/e2e.py` (HOM-234): E2E through the agent browser (see [agent-browser](agent-browser.md)); loaded by `smoke.py` as stack `przegladarka` (HOM-256), so it runs in the timer and tile. `smoke.json` key `oczekiwane` (stack → check → reason) turns a known FAIL into SKIP.
- `homelab-sprzatanie.timer` in CT 103 (`deploy/smoke`, Sun 07:10, skips 01:30–05:00, HOM-249) runs `sprzatanie.py` over `ssh docker`: removes images unused by any container for ≥7 days (own first-seen state `/var/lib/homelab-sprzatanie/stan.json`; `until` filter = image age, so not used) and build cache >7 days, but keeps per used repository the newest older image (rollback for `app-rollback`/`renowacja`) for 7 days after it was first seen unused (HOM-599; before: forever, ~16 GB on 11-24). 1 h slack so the next Sunday counts as 7 days. `--sucho` = plan only, `--teraz` = no 7-day wait.
- Drift check (HOM-313): `homelab-drift.timer` in CT 103 (`deploy/smoke`, daily 09:40) runs ONE `ssh pve-op drift json` (read only, not counted; retries after 60 s when pve-op is busy) → `/var/lib/claude-usage/drift.json` → tile „Zgodność wdrożeń” (Infrastruktura → Kontrola). A component older than 24 h undeployed opens one agent Linear issue (labels Bug, agent, Obszar/lenovo-pve; none while the previous one is open, state `/var/lib/homelab-drift/stan.json`). The check never deploys; the supervisor deploys (`pve-op deploy`, `wdroz.py`). Merged `deploy/**` is NOT live until deployed: a drift row is the signal. Row `claude-gate` (kind `owner`, HOM-420) compares the owner-installed gate files on pve (`GATE_FILES` in pve-op: `/usr/local/sbin/claude-gate{,-check}`, the unit, `/usr/local/lib/claude-gate/{pve_gate,gate,jev}.py`); the agent cannot deploy it, so the issue gets a „Dla właściciela” ask with the README install steps.
- Secrets (HOM-587): the four `deploy/smoke` units mount an empty `~/.config/homelab/` (`TemporaryFileSystem=`) and bind only `bramka-token`, `linear-token`, `openrouter-jev` (`BindReadOnlyPaths=`, allow list); gh and `~/.ssh` stay visible. A new secret for these units → add it to `BindReadOnlyPaths=` in all four (`test_sekrety_jednostek.py` checks they match).
