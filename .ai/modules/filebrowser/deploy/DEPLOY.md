# Deploy of module `filebrowser`

Deploy knowledge for the FileBrowser Quantum stack. Code lives in `.ai/modules/filebrowser/kod/` (moved from `deploy/filebrowser/` in T8.2, HOM-1258; D12); this file only routes. Card: [filebrowser](@/card.md); host: [CT 101](okf:infra/compute/docker).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "101"`), which installs only `docker-compose.yml`. Preview `ssh pve-op app-diff filebrowser`; install with smoke and rollback: `python3 scripts/smoke/wdroz.py filebrowser`, or `ssh pve-op app-deploy filebrowser` and then the smoke. [`.ai/modules/filebrowser/kod/manifest.json`; `deploy/pve-op/policy.toml`; `.ai/okf/updates-deploy.md`]
- A `.ai/modules/filebrowser/kod/` change is class B (module code keeps the class of its stack, `scripts/agent/klasy.json`): merge, then deploy and verify. [`scripts/agent/klasy.json`]
- `data/config.yaml` is not deployed by `app-deploy` (it sits in the app data directory, which `app-deploy` refuses): after a merge copy it by hand ([apply-config](@/skills/apply-config/SKILL.md)). A green deploy says nothing about the config. [`.ai/modules/filebrowser/kod/manifest.json`; README „Kopia i aktualizacje”]
- Not in the manifest, never touched by a deploy: `.env`, `admin-password`, `data/` and `homelab-ca.crt`. A change of `.env` therefore needs `docker compose up -d` in CT 101 ([oidc-client](@/skills/oidc-client/SKILL.md)). [manifest; README „Logowanie przez Pocket ID (HOM-231)”]
- `homelab-ca.crt` must exist in `/opt/filebrowser` before `up`, otherwise Docker creates a directory in its place. [compose `volumes`; README „Kopia i aktualizacje”]
- Automatic: Renovate merges non-major image bumps and renowacja deploys them (`AUTO`); majors are the owner's. [`.ai/platform/services/smoke/kod/renowacja.py` `AUTO`; `docs/aktualizacje.md`]
- First install on a fresh CT: the manual steps in README „Wdrożenie (CT 101)”: `data` and the cache directory, compose and `config.yaml`, the CA file, a generated `admin-password` set with `filebrowser user set`, then `up -d`; the first login forces a password change. [`.ai/modules/filebrowser/kod/README.md`]
- Timing: `app-deploy` of one stack is allowed in CT 101 by day; never in the backup window 01:55–05:00. A restart breaks a running upload; the client can resume it. [`.ai/infra/compute/docker/card.md`; `docs/aktualizacje.md`; README „Jak wgrywać”]
- Check after deploy: `python3 scripts/smoke/smoke.py filebrowser`; Gatus „FileBrowser Quantum”. [`.ai/platform/services/smoke/kod/smoke.py`; Gatus config of the start panel]
