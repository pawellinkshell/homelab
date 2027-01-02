# Deploy of module `wiedza`

Deploy knowledge for the knowledge page. Code lives in `kod/` of this module (`.ai/modules/wiedza/kod/`, HOM-1375) and in `.ai/modules/wiedza/kod/budowa/`; this file only routes. Card: [wiedza](@/card.md).

- Serve stack: pve-op `[apps]` with `manifest.json` (`"ct": "101"`: `docker-compose.yml` and `nginx.conf`, which restarts `wiedza`); `python3 .ai/platform/services/smoke/kod/wdroz.py wiedza` (deploy, smoke, rollback on failure). [`.ai/modules/wiedza/kod/manifest.json`; `.ai/modules/wiedza/kod/README.md` „Pierwsza instalacja”]
- Image updates: Renovate merges non-major nginx updates itself (set `AUTO`), renowacja deploys and smokes them; WUD shows new versions. [`.ai/platform/services/smoke/kod/renowacja.py` `AUTO`; `.ai/modules/wiedza/kod/README.md` „Kopia zapasowa i aktualizacje”]
- Build side: the timer of job `strona-okf` ships with component `claude` (`ssh pve-op deploy claude`); a change of `.ai/modules/wiedza/kod/budowa/strona-okf` or of the builder needs no deploy, the next run reads them from `origin/main`. [`.ai/modules/wiedza/kod/README.md` „Jak to działa”]
- First install order matters: `ssh pve-op mkdir-app 101 wiedza`, `.ai/modules/wiedza/kod/budowa/strona-okf --force` from the root of main-ro (creates `strona/` owned by the build user), `deploy bramka` and `deploy smoke` (smoke reads the page through the gate; without the route it gets 404 and rolls back), then `wdroz.py wiedza`. [`.ai/modules/wiedza/kod/README.md` „Pierwsza instalacja”]
- Not in the manifest: `strona/` (rebuilt on the next build, `strona-okf --force` by hand). [`.ai/modules/wiedza/kod/manifest.json` description]
- Check after deploy: `curl -s http://192.168.51.25:8200/zdrowie/wiedza`; `python3 .ai/platform/services/smoke/kod/smoke.py wiedza`. [`.ai/platform/services/smoke/kod/smoke.py` `STACKS`]
