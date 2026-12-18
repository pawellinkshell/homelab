# Deploy of module `wiedza`

Deploy knowledge for the knowledge page. Code lives in `kod/` of this module (`.ai/modules/wiedza/kod/`, HOM-1375) and in `.ai/modules/wiedza/kod/budowa/`; this file only routes. Card: [wiedza](@/card.md).

- Serve stack: pve-op `[apps]` with `manifest.json` (`"ct": "101"`: `docker-compose.yml` and `nginx.conf`, which restarts `wiedza`); `python3 .ai/platform/services/smoke/kod/wdroz.py wiedza` (deploy, smoke, rollback on failure). [`.ai/modules/wiedza/kod/manifest.json`; `.ai/modules/wiedza/kod/README.md` „Pierwsza instalacja”]
- Image updates: Renovate merges non-major nginx updates itself (set `AUTO`), renowacja deploys and smokes them; WUD shows new versions. [`.ai/platform/services/smoke/kod/renowacja.py` `AUTO`; `.ai/modules/wiedza/kod/README.md` „Kopia zapasowa i aktualizacje”]
- Build side: `wiedza-budowa` ships with component `claude-usage` (`ssh pve-op deploy claude-usage`); a generator change in `.ai/modules/wiedza/kod/budowa/` needs no deploy, the next build reads it from `origin/main`. [`.ai/modules/wiedza/kod/README.md` „Jak to działa”]
- First install order matters: `ssh pve-op mkdir-app 101 wiedza`, `wiedza-budowa --force` (creates `strona/` owned by the build user), `deploy bramka` and `deploy smoke` (smoke reads the page through the gate; without the route it gets 404 and rolls back), then `wdroz.py wiedza`. [`.ai/modules/wiedza/kod/README.md` „Pierwsza instalacja”]
- Not in the manifest: `strona/` (rebuilt on the next build, `wiedza-budowa --force` by hand). [`.ai/modules/wiedza/kod/manifest.json` description]
- Check after deploy: `curl -s http://192.168.51.12:8175/zdrowie`; `python3 .ai/platform/services/smoke/kod/smoke.py wiedza`. [`.ai/platform/services/smoke/kod/smoke.py` `STACKS`]
