# Deploy of module `glos`

Deploy knowledge for the voice stack. Code stays in `.ai/modules/glos/kod/` until T8 (HOM-867, D1); this file only routes. Card: [glos](@/card.md); host: [CT 101](okf:infra/compute/docker).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "101"`): `docker-compose.yml` and `zdania/pl/homelab.yaml` (restart `speech-to-phrase`, which retrains 1–3 min; healthcheck `start_period` 15 min). Preview `ssh pve-op app-diff glos`; install with smoke and rollback: `python3 scripts/smoke/wdroz.py glos`, or `ssh pve-op app-deploy glos`. [`.ai/modules/glos/kod/manifest.json`; compose `healthcheck`; `.ai/okf/updates-deploy.md`]
- A `.ai/modules/glos/kod/` change is class B (stack in `scripts/agent/klasy.json` `stosy`): merge, then deploy and verify. [`scripts/agent/klasy.json:79`]
- Automatic: Renovate merges image updates (s2p only within 1.4.x); renowacja deploys them (`AUTO`) and after other merges. [`renovate.json`; `.ai/platform/services/smoke/kod/renowacja.py:72`]
- Not in the manifest, never touched by a deploy: `.env`, `piper-data/`, `s2p-models/`, `s2p-train/`, and the HA files `ha-zdania/` (owner copy into VM 100, [ha-sentences](@/skills/ha-sentences/SKILL.md)). [`.ai/modules/glos/kod/manifest.json` description and `files`]
- Token: `scripts/agent/sekret pobierz "Home Assistant — speech-to-phrase" /opt/glos/.env --host docker --zmienna HA_TOKEN`, then in CT 101 `docker compose -f /opt/glos/docker-compose.yml up -d speech-to-phrase`. A lost token is replaced by a new HA token (owner). [`.ai/modules/glos/kod/.env.example`; README „Wdrożenie (agent)”]
- The weekly job is not part of this stack: timer `ct103-glos-przejecia` ships with `deploy/claude-usage` (`ssh pve-op deploy claude-usage`) and runs `przejecia.py` from a worktree at `origin/main`, so a merged script change is live on the next Monday. [`deploy/claude-usage/manifest.json`; `deploy/claude-usage/ct103-zadanie:36`]
- Check of a `przejecia.py` change: after the next Monday run, `journalctl -u ct103-zadanie@glos-przejecia` in CT 103 shows no `błąd:` line (the dry run `--proba` writes nothing to Linear, so only the real run proves the write path).
- Check after deploy: `python3 scripts/smoke/smoke.py glos`; `ssh pve-op diag 101 docker` (both containers `healthy`); Gatus „Asystent głosowy”. [`.ai/platform/services/smoke/kod/smoke.py:658`; README „Wdrożenie (agent)”]
