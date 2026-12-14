---
type: Module
description: deploy/smoke in CT 103: smoke every 30 min, renowacja (deploy after every merge + rollback + drift), drift check, image cleanup.
code_refs: [deploy/smoke/**, scripts/smoke/**, .ai/platform/services/smoke/agent/events.yaml, .ai/platform/services/smoke/agent/invariants.yaml, .ai/platform/services/smoke/agent/agent.yaml]
docs: [deploy/smoke/README.md, docs/aktualizacje.md]
generated: {by: claude-code/homelab, at: 2026-12-14T20:51:46Z}
stale_after: "2027-02-18"
---
# Smoke and deployments (service card)
Platform service (tier 0): [platform/services/smoke](../card.md).

Context „Wdrożenia” (`deployments`) of domain platform. Renowacja and Jev scoring stay in card [updates-deploy](../../../../okf/updates-deploy.md); smoke, cleanup and drift timers and the known-object list in [updates-checks](../../../../okf/updates-checks.md). Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- Host stack in CT 103 (`/usr/local/lib/homelab-smoke`, `ssh pve-op deploy smoke`); `deploy/smoke/*.py` are copies of `scripts/smoke/*` kept identical by `test_smoke_copy.py`.
- `homelab-smoke.timer` (`*:7/30`): `smoke.py` all stacks → `/var/lib/claude-usage/smoke.json` (served on `192.168.51.15:8770`) → tile „Testy działania”.
- `homelab-renowacja.timer` (`*:20/30`, skips 01:30–05:00): new commits on main → `wdroz.py <name>` (renovate[bot]: AUTO stacks, `docker-compose.yml` only, HOM-1192; `wud-krytyczne` too since HOM-1217; HOM-582 any other merge: `SCALENIA` stacks and `KOMPONENTY` = pve-op `[deploy]`, components after stacks, `smoke` last; one `pve-op drift json` after the pass → PR label `wdrożone` on `ok`, `wycofane` after a rolled-back ❌) (app-deploy + smoke, rollback on ❌ only, never on ⚠️ WARN = CT 101 memory/disk, HOM-551; PR comment; ❌ = Linear issue + revert PR + stack held; Linear writes keyed `renowacja[-proby]:<stack>:<sha>`, HOM-548: no duplicate after a timeout). Immich, Pocket ID and langfuse are `RECZNE` (HOM-420): they migrate the DB on start, so never auto-deployed or rolled back; zdrowie is manual only for Grafana (HOM-1613): while the running Grafana has main's image a Renovate compose update deploys like AUTO (rollback on ❌), else the ask carries the `grafana-dane` backup and restore; `wdroz.py` also reads the image at the `app-diff` commit and installs nothing when it differs; a Grafana image that still moves during `app-deploy` (seconds) is not rolled back (`wdroz.py` `GRAFANA_MOVED`, stack held); an open `renowacja-reczne` ask whose stack `drift` shows equal to main gets a note and loses `czeka-na-właściciela`; their Renovate updates get a Linear issue `czeka-na-właściciela` with a „Dla właściciela” ask (HOM-1192). beets and tailnet stay manual (HOM-1192 narrow scope); `app-diff` runs before every `app-deploy`; firefly, spliit, filebrowser, immich-power-tools joined `AUTO` (HOM-492).
- HOM-1027: checks, known objects, e2e pages and the `AUTO`/`SCALENIA`/`KOMPONENTY`/`RECZNE` members of an owner with `module.yaml` come from the generated `moduly.json` (`python3 scripts/okf/module_contracts.py --write`); the runner files list by hand only the rest and fail without the file.
- `homelab-drift.timer` (09:40): one `ssh pve-op drift json` → `drift.json` → tile „Zgodność wdrożeń”.
- `homelab-sprzatanie.timer` (hourly :10, HOM-1584; was Sun 07:10): removes images unused ≥7 days over `ssh docker`; the rollback image per repository also goes after 7 days unused (HOM-599). At `df /` ≥ 85 % the run drops the 7-day wait and prunes all build cache, rollback image kept (HOM-1584).
- Coverage (HOM-583): every `[apps]` stack and `[deploy]` component in `deploy/pve-op/policy.toml` has a `smoke.STACKS` entry; `test_smoke.py` (`Coverage`) fails on a new one without it. Stacks with no page or gate path get `kontenery(stack, host)` (`docker ps` of the compose project over `ssh docker`/`ssh krytyczne`, same rule as wdroz `health()`, which then is not repeated); components get `jednostki(target, units)` (`ssh pve-op status`, `Active: active` passes; units must be in the target's `read_units`, tested); `jednostka(target, unit, oneshot=True)` for a oneshot service passes `inactive` too and fails only `failed` (`homelab-tmp-clean.service`, HOM-848; `homelab-repo-sync.service`, HOM-1523). Component `orca` (was `cezar`, renamed in HOM-1275) does not check `cezar.service` (HOM-1032, Cezar stopped in HOM-662). `NO_SMOKE` in wdroz.py is empty. A unit the owner installs by hand in CT 103 (`merge-guard`, HOM-811) uses `usluga_lokalna`: local `systemctl is-active`, no unit file = SKIP.
- HOM-1146 (T8.0c of HOM-1117): `scripts/smoke/stosy.py` resolves a stack's directory, `.ai/modules/<x>/kod/` before `deploy/<x>/` (D12), and lists `[apps]`/`[deploy]` names from pve-op `policy.toml`; `wdroz.py` and `renowacja.py` import it (HOM-1154) from their own directory, so its copy is in `deploy/smoke/manifest.json`; the installed copy passes `root` explicitly.
- App checks go through the gate [bramka](../../bramka/agent/card.md); `test_smoke.py` fails on a direct app port.
- `langfuse` (HOM-519) is the one direct check outside the gate: `GET 192.168.51.27:3000/api/public/health` wants `"OK"` (`langfuse_health`, named in `.ai/modules/langfuse/module.yaml` since HOM-1370); CT 103 has its own `103.fw` rule for it (the importer sends traces there too).

- HOM-625 `docker-op`: each CT 101 caller has its own host variable (`WDROZ_SSH_HOST`, `SMOKE_SSH_HOST`, `SPRZATANIE_SSH_HOST`, default `docker`); a value ending in `-op` sends `ct101-op` words (`ps`, `sonda`, `obrazy`, `usun-obraz`, `cache-prune`, `df`) instead of shell text. Component `ct101-op` is in `KOMPONENTY` and `RECZNE` (CT 101 changes only at night, renowacja runs by day); its smoke = `ssh docker-op help`.
## Do
1. Change: edit `scripts/smoke/` first, copy to `deploy/smoke/`, run `python3 deploy/smoke/test_smoke_copy.py`, PR, `ssh pve-op deploy smoke`.
2. Deploy any `[apps]` stack or `[deploy]` component: `python3 scripts/smoke/wdroz.py <name>` (HOM-581: components get deploy-diff → deploy → smoke when `smoke.STACKS` has them → `deploy-rollback` on ❌; no container check; every run but shadow writes one ledger `deployments.smoke.finished`). Since HOM-583 every stack and component has smoke checks (container-only stacks: zdrowie, beets, immich-power-tools, ezviz-proxy, wymiana, tailnet, metryki, wud-krytyczne). Every attempt also runs the stack's browser e2e (`e2e.py` `STOSY`, HOM-561: immich, paperless, homepage, bramka; HOM-620 added the 11 web stacks on gate ports 8208–8218, a port the deployed gate does not know yet = SKIP; ❌ = rollback, browser down = SKIP; one stack by hand: `e2e.py --stos <x>`).

## Don't
- Never point a check at an app port; never deploy a stack held by an open renowacja issue.

## Check
- `python3 scripts/smoke/smoke.py <stack>`; `curl -s http://192.168.51.15:8770/smoke.json`.

## Glossary
- **renowacja**: the Renovate deploy loop (HOM-213).
- **wdroż**: one deploy with smoke and rollback (`wdroz.py`).
- **dryf**: a component on a host older than `main` (drift).

Secrets: the units see only their own files in `~/.config/homelab/` (HOM-587, details in [updates-checks](../../../../okf/updates-checks.md)).
