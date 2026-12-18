---
name: apply-config
description: Copies a merged change of .ai/modules/filebrowser/kod/data/config.yaml into /opt/filebrowser/data in CT 101 and restarts the container; run after a merge that touched the config (sources, login methods, file modes, logging), or when the running behaviour differs from the repo config although app-deploy was green.
---

# Procedure: apply config.yaml

Unit of work: `/opt/filebrowser/data/config.yaml`, the one repo file `app-deploy` does not install. Module card: [card.md](@/card.md); deploy: [DEPLOY.md](@/deploy/DEPLOY.md).

## When
- A merged PR changed `.ai/modules/filebrowser/kod/data/config.yaml`. [`.ai/modules/filebrowser/kod/manifest.json` `description`]

## Steps
1. Only merged code: work from a clean checkout of `origin/main`. If the same PR changed the compose file, deploy it first ([DEPLOY.md](@/deploy/DEPLOY.md)). A new source needs its volume in compose too. [compose; config `server.sources`]
2. Keep the running copy (CT 101 has no snapshot): `ssh docker 'cp /opt/filebrowser/data/config.yaml /opt/filebrowser/data/config.yaml.bak'` (CT 103). [[CT 101](okf:infra/compute/docker)]
3. Compare before writing: `ssh docker 'cat /opt/filebrowser/data/config.yaml' | diff - .ai/modules/filebrowser/kod/data/config.yaml`; a difference the PR does not explain means a hand edit on the host, so stop and report it. The file holds no secrets. [config header]
4. Copy and restart: `scp .ai/modules/filebrowser/kod/data/config.yaml docker:/opt/filebrowser/data/config.yaml`, then `ssh docker 'cd /opt/filebrowser && docker compose restart filebrowser'`. A running upload is cut and can be resumed. [README „Kopia i aktualizacje”, „Jak wgrywać”]
5. Never remove the password method. [[invariants.yaml](@/agent/invariants.yaml)]

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py filebrowser`; `ssh docker 'docker logs --tail 50 filebrowser'` shows no config error.
- Rollback: copy `config.yaml.bak` back and restart.
