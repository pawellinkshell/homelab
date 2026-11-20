# OKF cards

Format: [okf-format.md](../okf-format.md) (OKF v0.3, bundle root `.ai/`, see [.ai/index.md](../index.md)). Read this list, then only the cards the task touches.

* [agent-workflow](agent-workflow.md) - any change: PR, CI, Cezar review (max 5 runs), automerge, handoff
* [host-access](host-access.md) - anything on `pve`, ASUS, CT 101/103/104: pve-op, toggle, limits
* [token-economy](token-economy.md) - model/effort choice, long sessions, breaks, cache, Cezar cost
* [homepage](homepage.md) - dashboard tiles, tabs, hoststats, app-deploy homepage
* [backup](backup.md) - nightly vzdump, ASUS wake, pxar copies, vzdump-check
* [updates](updates.md) - unattended-upgrades, Renovate, WUD, deploy of image updates
* [network-ip](network-ip.md) - new static IP, DNS `*.home`, address map, ports
* [media](media.md) - Jellyfin, Navidrome, beets, music import, Spotify recordings (Resona)
* [documents](documents.md) - moved: Paperless is now a service folder (see below)
* [mail](mail.md) - mailbox archive, webmail, odsiew triage, daily report
* [finance](finance.md) - Firefly III, bank sync, Spliit, scripts/finanse
* [vaultwarden](vaultwarden.md) - vault in CT 101: nightly DB copy, restore, /admin, emergency access
* [secrets](secrets.md) - secret files, tokens, docs/sekrety.md registry, vault, check_secrets.py
* [agent-gate](agent-gate.md) - read-only gate for agents (Immich, Paperless, PVE API, HA), ports 8200–8204
* [lab-https](lab-https.md) - HTTPS via Caddy + own CA in CT 107 `lab.home`, ports per service, root cert on devices
* [agent-browser](agent-browser.md) - look at a service page as an agent: Playwright MCP behind the gate, snapshot not screenshots, e2e.py
* [cezar](cezar.md) - CT 104, workflows, cezar-api, Jev gate, pr-review runs
* [smart-home](smart-home.md) - hubs on the LAN (Aqara M3, Hue, DIRIGERA, Tuya, HomePod), Matter paths into HA, automation split
* [zdrowie](zdrowie.md) - health data: Garmin, Withings, Tanita raw archive, Grafana :8150, HOM-278
* [immich](immich.md) - Immich library in CT 101: storage, agent read access, duplicates (HOM-9)
* [tailscale](tailscale.md) - *.ts.net names for apps: sidecars, `tailnet` stack (immich, ha, pliki, status, kontenery), subnet route
* [monitoring](monitoring.md) - per-stack/per-container metrics of CT 101 (stack `metryki` :8180), Beszel/Gatus pointers, store in CT 109
* [nas](nas.md) - network disk: CT 106 Samba, /mnt/szybki HDD, nas-dysk, SMART/usage check, HOM-281

## Service folders

One folder per service in `.ai/cezar/services/<service>/` (HOM-380): read `card.md`; `generated.md` next to it holds the facts computed from `deploy/<service>/`. Domains: `.ai/cezar/domains/`.

* [paperless](../cezar/services/paperless/card.md) - Paperless-ngx, consume folders, ASN, terminy/Claude/receipt steps, MCP, document backup

Other modules (EZVIZ, AdGuard): no card yet; read `docs/` by range and add the card in the same PR.
