---
name: exchange-apply-config
description: Copies a merged change of .ai/modules/wymiana/kod/data/config.yaml into /opt/wymiana/data in CT 101 and restarts the app container of the file exchange; run after a merge that touched that config (login rules, session length, share address, file modes), or when the running behaviour differs from the repo config although the deploy was green.
---

# Procedure: apply config.yaml of the exchange

Unit of work: `/opt/wymiana/data/config.yaml`, the one repo file `app-deploy` does not install. Module card: [card.md](@/card.md); deploy: [DEPLOY.md](@/deploy/DEPLOY.md).

## When
- A merged PR changed `.ai/modules/wymiana/kod/data/config.yaml`. [`.ai/modules/wymiana/kod/manifest.json` `description`]

## Steps
1. Only merged code: work from a clean checkout of `origin/main`. If the same PR changed the compose file, check that it is deployed first ([DEPLOY.md](@/deploy/DEPLOY.md)); the reverse when the new compose needs the new config (for example a changed `server.database.path`): copy the config first, then deploy the stack instead of the restart in step 5. A new source would need a volume, which the invariants forbid beyond the exchange folder. [[invariants.yaml](@/agent/invariants.yaml)]
2. Keep the running copy (CT 101 has no snapshot): `ssh docker 'cp /opt/wymiana/data/config.yaml /opt/wymiana/data/config.yaml.bak'` (CT 103). [[CT 101](okf:infra/compute/docker)]
3. Compare before writing: `ssh docker 'cat /opt/wymiana/data/config.yaml' | diff - .ai/modules/wymiana/kod/data/config.yaml`; a difference the PR does not explain means a hand edit on the host, so stop and report it. The file holds no secrets. [config header]
4. The panel is public: never copy a config with `signup: true`. [[invariants.yaml](@/agent/invariants.yaml)]
5. Copy and restart: `scp .ai/modules/wymiana/kod/data/config.yaml docker:/opt/wymiana/data/config.yaml`, then `ssh docker 'cd /opt/wymiana && docker compose restart pliki'`. Running transfers are cut. [compose]

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py wymiana`; `ssh docker 'cd /opt/wymiana && docker compose logs --tail 50 pliki'` shows no config error.
- The public health check from the [card](@/card.md) gives `200`.
- Rollback: copy `config.yaml.bak` back and restart.
