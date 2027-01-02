---
type: Module
description: .ai/platform/services/smoke/kod in CT 103: smoke every 30 min, renowacja (deploy after every merge + rollback + drift), drift check, image cleanup.
code_refs: [.ai/platform/services/smoke/kod/**, .ai/platform/services/smoke/agent/events.yaml, .ai/platform/services/smoke/agent/invariants.yaml, .ai/platform/services/smoke/agent/agent.yaml]
docs: [.ai/platform/services/smoke/kod/README.md, .ai/platform/standards/updates/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T03:34:43Z}
stale_after: "2027-02-18"
---
# Smoke and deployments (service card)
Platform service (tier 0): [platform/services/smoke](../card.md).

Context „Wdrożenia” (`deployments`) of domain platform. Renowacja and Jev scoring stay in card [updates-deploy](../../../../okf/updates-deploy.md); smoke, cleanup and drift timers and the known-object list in [updates-checks](../../../../okf/updates-checks.md). Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- Host stack in CT 103 (`/usr/local/lib/homelab-smoke`, `ssh pve-op deploy smoke`); `.ai/platform/services/smoke/kod/` is the only copy of the scripts (HOM-1738); `test_instalacja.py` checks the installed set.
- `homelab-smoke.timer` (`*:7/30`): `smoke.py` all stacks → `/var/lib/claude-usage/smoke.json` (served on `192.168.51.15:8770`) → tile „Testy działania”.
- `homelab-renowacja.timer` (`*:20/30`, skips 01:30–05:00): new commits on main → `wdroz.py <name>` (renovate[bot]: AUTO stacks, `docker-compose.yml` only, HOM-1192; `wud-krytyczne` too since HOM-1217; HOM-582 any other merge: `SCALENIA` stacks and `KOMPONENTY` = pve-op `[deploy]`, components after stacks, `smoke` last; one `pve-op drift json` after the pass → PR label `wdrożone` on `ok`, `wycofane` after a rolled-back ❌) (app-deploy + smoke, rollback on ❌ only, never on ⚠️ WARN = CT 101 memory/disk, HOM-551; PR comment; ❌ = Linear issue + revert PR + stack held; Linear writes keyed `renowacja[-proby]:<stack>:<sha>`, HOM-548: no duplicate after a timeout). Immich, Pocket ID, langfuse, zdrowie, Firefly, Paperless and Spliit (HOM-1985, HOM-1990) are `RECZNE` (HOM-420; zdrowie: Grafana migrates its DB on a version change): they migrate the DB on start, so never auto-deployed or rolled back; their Renovate updates get a Linear issue `czeka-na-właściciela` with a „Dla właściciela” ask (HOM-1192). beets and tailnet stay manual (HOM-1192 narrow scope); `app-diff` runs before every `app-deploy`; spliit, filebrowser joined `AUTO` (HOM-492; firefly left it in HOM-1985, exceptions and notice gaps: [card](../card.md)). HOM-1613: the zdrowie ask carries the `grafana-dane` backup and restore; HOM-1625: no ask while the running Grafana has main's image (`grafana_bez_zmian`): a Renovate compose update of zdrowie deploys like AUTO, pinned to the `app-diff` commit only when its Grafana image is the running one (`wdroz.py` `grafana_blocks`, else exit 124); each pass drops `czeka-na-właściciela` (with a note) from a `renowacja-reczne:` ask whose stack drift shows `ok`; a `garmin-fetch-data` restart loop with no route to Garmin is a smoke WARN.
- HOM-1027: checks, known objects, e2e pages and the `AUTO`/`SCALENIA`/`KOMPONENTY`/`RECZNE` members of an owner with `module.yaml` come from the generated `moduly.json` (`python3 .ai/platform/engine/okf/kod/module_contracts.py --write`); the runner files list by hand only the rest and fail without the file.
- `homelab-drift.timer` (09:40): one `ssh pve-op drift json` → `drift.json` → tile „Zgodność wdrożeń”.
- `homelab-sprzatanie.timer` (hourly :10, HOM-1584; was Sun 07:10): removes images unused ≥7 days over `ssh docker-op` (`SPRZATANIE_SSH_HOST` in drop-in `homelab-sprzatanie-docker-op.conf`, HOM-1929); the rollback image per repository also goes after 7 days unused (HOM-599). At `df /` ≥ 85 % the run drops the 7-day wait and prunes all build cache, rollback image kept (HOM-1584).
- Coverage (HOM-583): every `[apps]` stack and `[deploy]` component in `.ai/platform/services/pve-op/kod/policy.toml` has a `smoke.STACKS` entry; `test_smoke.py` (`Coverage`) fails on a new one without it. Stacks with no page or gate path get `kontenery(stack, host)` (`docker ps` of the compose project over `ssh docker`/`ssh krytyczne`, same rule as wdroz `health()`, which then is not repeated); components get `jednostki(target, units)` (`ssh pve-op status`, `Active: active` passes; units must be in the target's `read_units`, tested); `jednostka(target, unit, oneshot=True)` for a oneshot service passes `inactive` too and fails only `failed` (`homelab-tmp-clean.service`, HOM-848; `homelab-repo-sync.service`, HOM-1523). `NO_SMOKE` in wdroz.py is empty. The units of stack `merge-guard` in CT 103 (`merge-guard` and its panel by `pve-op deploy merge-guard` after the owner's class C merge, HOM-2248; `merge-guard-rundy` by the owner) use `usluga_lokalna`: local `systemctl is-active`, no unit file = SKIP.
- Units outside pve-op (HOM-2018): stacks `pve-op` (`ssh pve-op help`; a refused key is a FAIL), `claude-gate` (unit through `pve-op status`), `claude-code` (two managed settings files of CT 103 = `main-ro`; red between a merge and the owner's install). `zapora-agentow` (`192.168.51.10:8006` closed while `:22` answers, else SKIP) is a pve-op component since HOM-2248. Stacks `ledger`, `higiena`, `linear`, `triaz` and `agent-eval` (HOM-2017, HOM-2192) check the age of the newest matching event in the CT 103 ledger. They are never deployed, so they roll nothing back; each unit's `deploy-exception.yaml` names its stack, or the reason for none (`codex`, `checks`, `okf`, `raport`, `triage`).
- HOM-1146 (T8.0c of HOM-1117): `.ai/platform/services/smoke/kod/stosy.py` resolves a stack's directory, `<x>/kod/` under `.ai/modules`, `.ai/platform/engine`, `.ai/platform/services`, `.ai/infra/updates`, `.ai/infra/compute`, `.ai/domains` before `deploy/<x>/` (D12, HOM-1670, HOM-2146), and lists `[apps]`/`[deploy]` names from pve-op `policy.toml`; `wdroz.py` and `renowacja.py` import it (HOM-1154) from their own directory, so its copy is in `.ai/platform/services/smoke/kod/manifest.json`; the installed copy passes `root` explicitly.
- HOM-1939: the four `:8206` checks of `bramka` (ha-admin, HA webhook) run only from CT 103 (`own_ip`); elsewhere ⏭️, since `104.fw` refuses the port (HOM-354).
- App checks go through the gate [bramka](../../../engine/bramka/card.md); `test_smoke.py` fails on a direct app port.
- `langfuse` (HOM-519) is the one direct check outside the gate: `GET 192.168.51.27:3000/api/public/health` wants `"OK"` (`langfuse_health`, named in `.ai/modules/langfuse/module.yaml` since HOM-1370); CT 103 has its own `103.fw` rule for it (the importer sends traces there too).

- HOM-625 `docker-op`: each CT 101 caller has its own host variable (`WDROZ_SSH_HOST`, `SMOKE_SSH_HOST`, `SPRZATANIE_SSH_HOST`, default `docker`); a value ending in `-op` sends `ct101-op` words (`ps`, `sonda`, `obrazy`, `usun-obraz`, `cache-prune`, `df`) instead of shell text; a drop-in sets `docker-op` for `homelab-renowacja` (HOM-1927). Component `ct101-op` is in `KOMPONENTY` and `RECZNE` (CT 101 changes only at night, renowacja runs by day); its smoke = `ssh docker-op help`.
## Do
1. Change: edit `.ai/platform/services/smoke/kod/`, run its `test_*.py`, PR, `ssh pve-op deploy smoke`.
2. Deploy any `[apps]` stack or `[deploy]` component: `python3 .ai/platform/services/smoke/kod/wdroz.py <name>` (HOM-581: components get deploy-diff → deploy → smoke when `smoke.STACKS` has them → `deploy-rollback` on ❌; no container check; every run but shadow writes one ledger `deployments.smoke.finished`). Since HOM-583 every stack and component has smoke checks (container-only stacks: zdrowie, beets, ezviz-proxy, wymiana, tailnet, metryki, wud-krytyczne). Every attempt also runs the stack's browser e2e (`e2e.py` `STOSY`, HOM-561: immich, paperless, homepage, bramka; HOM-620 added the web stacks on gate ports 8208–8218, 10 of them now: 8217 is the Power Tools start page, without an e2e of its own; a port the deployed gate does not know yet = SKIP; ❌ = rollback, browser down = SKIP; one stack by hand: `e2e.py --stos <x>`).

## Don't
- Never point a check at an app port; never deploy a stack held by an open renowacja issue.

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py <stack>`; `curl -s http://192.168.51.15:8770/smoke.json`.

## Glossary
- **renowacja**: the Renovate deploy loop (HOM-213).
- **wdroż**: one deploy with smoke and rollback (`wdroz.py`).
- **dryf**: a component on a host older than `main` (drift).

Secrets: the units see only their own files in `~/.config/homelab/` (HOM-587, details in [updates-checks](../../../../okf/updates-checks.md)).
