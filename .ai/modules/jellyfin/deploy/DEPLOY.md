# Deploy of module `jellyfin`

Deploy knowledge for the Jellyfin stack. Code lives in `.ai/modules/jellyfin/kod/` (moved from `deploy/jellyfin/` in T8, D12); this file only routes. Card: [jellyfin](@/card.md); host: [CT 101](okf:infra/compute/docker).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "101"`): `docker-compose.yml` and `ts-config/serve.json` (a change restarts `tailscale`). Preview `ssh pve-op app-diff jellyfin`; install with smoke and rollback: `python3 .ai/platform/services/smoke/kod/wdroz.py jellyfin`, or `ssh pve-op app-deploy jellyfin` and then the smoke. [`.ai/modules/jellyfin/kod/manifest.json`; `.ai/platform/services/pve-op/kod/policy.toml`; `.ai/okf/updates-deploy.md`]
- A `.ai/modules/jellyfin/kod/` change is class B (stack in `.ai/platform/engine/pr-flow/kod/klasy.json` `stosy`): merge, then deploy and verify. [`.ai/platform/engine/pr-flow/kod/klasy.json`]
- Automatic: Renovate merges non-major image bumps and renowacja deploys them (`AUTO`); majors are the owner's. [`.ai/platform/services/smoke/kod/renowacja.py` `AUTO`; `.ai/platform/standards/updates/kod/README.md`]
- Not in the manifest, never touched by a deploy: `.env` (`TS_AUTHKEY`), `config/` (database, users, settings) and `ts-state/`. [`.ai/modules/jellyfin/kod/manifest.json` description]
- Host preconditions on a fresh CT: directory `/opt/jellyfin` (created by the owner, owned by `claude`) with `config` and `ts-state`, cache directory `/mnt/crucial/cache/jellyfin`, and the render device of CT 101 ([hw-transcoding](@/skills/hw-transcoding/SKILL.md)). [`.ai/modules/jellyfin/kod/README.md` „Wdrożenie”; compose `volumes`, `devices`]
- The deploy does not log the sidecar into the tailnet: on a fresh CT or a lost `ts-state` the owner does it once ([movies-node-login](@/skills/movies-node-login/SKILL.md)); the LAN address works without it. [`.ai/modules/jellyfin/kod/README.md` „Tailscale”; compose comment]
- The manual copy in README „Wdrożenie (CT 101, `ssh docker`)” is the first install; later changes go through pve-op. [`.ai/modules/jellyfin/kod/manifest.json` description (HOM-130)]
- Timing: `app-deploy` of one stack is allowed in CT 101 by day; never in the backup window 01:55–05:00. [`.ai/infra/compute/docker/card.md`; `.ai/platform/standards/updates/kod/README.md`]
- Check after deploy: `python3 .ai/platform/services/smoke/kod/smoke.py jellyfin` (`Healthy` through the gate); Gatus „Jellyfin”. [`.ai/platform/services/smoke/kod/smoke.py`; Gatus config of the start panel]
