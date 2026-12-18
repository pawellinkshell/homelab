# Deploy of module `ezviz-proxy`

Deploy knowledge for the doorbell stack. Code lives in `.ai/modules/ezviz-proxy/kod/` (moved from `deploy/ezviz-proxy/` in T8, D12); this file only routes. Card: [ezviz-proxy](@/card.md); host: [CT 101](okf:infra/compute/docker).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "101"`): `docker-compose.yml`, `go2rtc.yaml` (restart `go2rtc`) and the three image files. Preview `ssh pve-op app-diff ezviz-proxy`; install with smoke and rollback: `python3 .ai/platform/services/smoke/kod/wdroz.py ezviz-proxy`, or `ssh pve-op app-deploy ezviz-proxy`. [`.ai/modules/ezviz-proxy/kod/manifest.json`]
- Local image `homelab/ezviz-proxy:local`: `Dockerfile`, `entrypoint.sh` and `requirements.txt` are in the manifest with `build`, so `app-deploy` rebuilds it when they change; renowacja skips the auto deploy of such a merge, follow [image-rebuild](@/skills/image-rebuild/SKILL.md). [`.ai/modules/ezviz-proxy/kod/manifest.json`; `.ai/platform/services/smoke/kod/renowacja.py:836-839`]
- Not in the manifest, never touched by a deploy: `.env` and `data/` (EZVIZ token). [manifest `description`]
- A `.ai/modules/ezviz-proxy/kod/` change is class B (stack in `scripts/agent/klasy.json` `stosy`): merge, then deploy and verify. [`scripts/agent/klasy.json:79`]
- Automatic: Renovate automerges compose-only go2rtc updates and renowacja deploys them (`AUTO`); a Renovate PR with image files stays with the owner and gets no auto deploy. [`renovate.json:51-77`; `.ai/platform/services/smoke/kod/renowacja.py:113,836-839`; `docs/aktualizacje.md:130`]
- Rollback: `app-rollback` restores the files of the last `app-deploy` (24 h), removes the ones it added, then rebuilds from that set; it does not restore the previous image, and a failed rollback build cannot be re-run. Tag the image `homelab/ezviz-proxy:pre-deploy` before a rebuilding deploy; recovery commands: README „Kopia i aktualizacje”. [`docs/aktualizacje.md:220`]
- First install (directory, `.env`, owner login): README „Wdrożenie” steps 1–4; the login is [account-login](@/skills/account-login/SKILL.md).
- Check after deploy: `python3 .ai/platform/services/smoke/kod/smoke.py ezviz-proxy` (container state); Gatus „Wizjer EZVIZ”; the start panel tile „Wizjer EZVIZ” (owner, wakes the doorbell). [`.ai/platform/services/smoke/kod/smoke.py:618`; Gatus config of the start panel]
