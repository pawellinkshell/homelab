# Deploy of service `audit`

Deploy knowledge for the audit pages. Code lives in `kod/`; card: [audit](../card.md).

- Pipeline: component in pve-op `[deploy]`, target CT 107, 17 static files to `/etc/caddy/audit/`, no restart (Caddy reads files on request): `ssh pve-op deploy-diff audit`, then `ssh pve-op deploy audit`. [`.ai/platform/services/audit/kod/manifest.json`]
- After a merge renowacja deploys it by itself (`deploy: {mode: auto}`). [`.ai/platform/services/audit/module.yaml`]
- Order: the route `/audyt/*` belongs to component `lab`; deploy `audit` before a `lab` change that points at new files. [`.ai/infra/compute/lab/kod/Caddyfile`]
- Rollback: `ssh pve-op deploy-rollback audit`. [`.ai/platform/services/pve-op/kod/README.md`]
- Backup: none of its own; the files come from the repo and CT 107 is in the nightly vzdump. [standard [backup](okf:platform/standards/backup)]
- Check after deploy: `ssh pve-op deploy-diff audit` shows no change; the owner opens `https://lab.home:3000/audyt/index.html`. [`.ai/platform/services/audit/kod/README.md`]
