# Deploy of service `glances`

Deploy knowledge for the Glances API unit. Code is in `.ai/platform/services/glances/kod/`; this file only routes. Card: [glances](../card.md).

- Pipeline: host component in pve-op `[deploy]` (target `pve`): only `glances-api@.service`; `ssh pve-op deploy-diff glances`, then `ssh pve-op deploy glances` (install, `daemon-reload`, restart `glances-api@192.168.51.10`). [`.ai/platform/services/glances/kod/manifest.json`; `.ai/platform/services/pve-op/kod/policy.toml` `[deploy]`, `restart_units`]
- After a merge renowacja deploys it itself (set `KOMPONENTY`). [`.ai/platform/services/smoke/kod/renowacja.py` `KOMPONENTY`]
- Owner only, by hand as root: the first install (`apt install glances python3-uvicorn`, disable the package's `glances.service`, set the password), the filters in `/etc/glances/glances.conf`, and the whole ASUS copy (`glances-api@192.168.51.14`). [`.ai/platform/services/glances/kod/README.md` „Instalacja”]
- Check after deploy: `ssh pve-op status pve glances-api@192.168.51.10.service`; smoke checks the unit. [`.ai/platform/services/pve-op/kod/policy.toml` `read_units`; `.ai/platform/services/smoke/kod/smoke.py` `STACKS`]
