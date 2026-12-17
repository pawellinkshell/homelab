# Deploy of service `smoke`

Deploy knowledge for the smoke and deploy timers. Code lives in `.ai/platform/services/smoke/kod/` (HOM-1737) with its copy in `scripts/smoke/`; this file only routes. Card: [smoke](../card.md).

- Pipeline: host component in pve-op `[deploy]` (target `103`, files from `manifest.json`); `ssh pve-op deploy-diff smoke` shows the drift, `ssh pve-op deploy smoke` installs and enables the four timers. [`.ai/platform/services/smoke/kod/manifest.json`; `deploy/pve-op/policy.toml` `[deploy]`; `.ai/platform/services/smoke/kod/README.md` „Wdrożenie”]
- After a merge renowacja deploys it itself (set `KOMPONENTY`), last in its pass, because the new files replace the running script. [`.ai/platform/services/smoke/kod/renowacja.py` `KOMPONENTY`]
- Before the PR: change `scripts/smoke/`, copy the files to `.ai/platform/services/smoke/kod/`, run `python3 .ai/platform/services/smoke/kod/test_smoke_copy.py` and `python3 .ai/platform/services/smoke/kod/test_sekrety_jednostek.py`. [`.ai/platform/services/smoke/kod/README.md`]
- The units run the scripts with `python3 -I`, so each script that imports `smoke` adds its own directory to `sys.path`. [`.ai/platform/services/smoke/kod/README.md`]
- No state to back up: CT 103 is in the nightly vzdump and the result files rebuild on the next run; updates: CT 103 system through unattended-upgrades, scripts are stdlib only. [`.ai/platform/services/smoke/kod/README.md` „Kopia i aktualizacje”]
- Check after deploy: `systemctl show -p TemporaryFileSystem -p BindReadOnlyPaths homelab-renowacja`; `curl -s http://192.168.51.15:8770/smoke.json`. [`.ai/platform/services/smoke/kod/README.md` „Sekrety”]
