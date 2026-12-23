---
type: Module
description: Per-container and per-stack metrics of CT 101 (stack `metryki`), what each metric means, where storage and dashboard go.
domain: platform
code_refs: [.ai/modules/metryki/kod/**]
docs: [.ai/modules/metryki/kod/README.md, .ai/modules/homepage/kod/README.md, .ai/infra/compute/docker/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-23T11:18:49Z}
stale_after: "2027-02-16"
---
# Monitoring: metrics per stack and container in CT 101

## Facts
- Live views today: Beszel :8160 (agents in CT 101, 108, 109, 110 since HOM-562; CPU/RAM/net per container, no disk I/O, no stack sums) and Gatus :8170 (groups per host · guest, ASUS and CT 201 pushed only when awake, HOM-608/HOM-609; CT 105 by ICMP, CT 106 SMB, CT 110 HTTP), both in the homepage stack (card homepage). PVE itself only shows the whole CT.
- Stack `metryki` in CT 101 (`/opt/metryki`, `pve-op app-deploy metryki`): every container has `mem_limit`. Since HOM-367 it also holds the CT 101 side of the panel in CT 109 (card homepage): `metryki-stan` (`stan.py`, `:8185`, `GET /stan.json` only for `192.168.51.26`, whitelist `PLIKI` of state files, read-only mounts; dir `spliit` = `/opt/firefly/stan/paragony`, HOM-541; `finanse/kredyty.json` loans, HOM-540; `zrzuty/lacze.json` Lenovo NICs from straznik-lacza, HOM-649; key `modules` = state of the files modules publish in `/opt/pub`, HOM-1992), `wud` (`:8190`, `wud.env` 600, `wud-store`), its `docker-socket-proxy` (`CONTAINERS IMAGES INFO`, internal network `obrazy`) and `beszel-agent` (`:45876`, `beszel-agent.env` 600, `beszel-agent-data`). Tests: `python3 .ai/modules/metryki/kod/test_stan.py`.
  - `metryki-proxy`: own tecnativa docker-socket-proxy, `CONTAINERS SYSTEM INFO`, `POST=0`, only on internal network `wewnetrzna` (no port). Never publish it: `/containers/<id>/json` carries Env secrets.
  - `metryki`: `eksporter.py` (stdlib, python 3.13 alpine, uid 1000, read_only, cap_drop ALL), `GET /metrics` + `GET /zdrowie` on `192.168.51.12:8180`; `GET /zdrowie/<compose project>` (HOM-424) = 200 if all its containers run and none `unhealthy`, 503 if one is down or the list is >60 s old, 404 unknown; `?uslugi=a,b` also needs a container for each named compose service, else 503 `brakujace_uslugi` (siteMonitor for CT 101 stacks bound to 127.0.0.1, e.g. tile „Wymiana plików”; LAN DNS does not resolve `*.ts.net`). Stats every 15 s from `/containers/<id>/stats?one-shot=true` (~14 ms each, 70 containers < 1 s); `/system/df` every 30 min (~2 s). Never calls container inspect.
  - `metryki-rozmiary`: `rozmiary.py`, `network_mode: none`, root with only `DAC_READ_SEARCH`, `/opt` and `/mnt/crucial` mounted ro under `/host`; du-like totals (blocks, hard links once, one filesystem) of `/opt/<dir>` and `/mnt/crucial` dirs down to depth 4, every 6 h, skips 01:00–05:30; ~27 s per run. Output `./rozmiary/rozmiary.json` (not in manifest, rebuilt).
- Metrics (prefix `ct101_`, labels `kontener`, `stos` = `com.docker.compose.project`, `bez-stosu` if none): `kontener_dziala`, `kontener_pamiec_bajty` (usage − inactive_file = `docker stats`), `kontener_pamiec_rss_bajty`, `kontener_limit_pamieci_bajty` (only if below CT RAM), `kontener_cpu_sekundy_total`, `kontener_procesy`, `kontener_dysk_{odczyt,zapis}_bajty_total`, `kontener_siec_{odebrane,wyslane}_bajty_total` (absent for containers sharing another's netns, e.g. behind a Tailscale sidecar: traffic shows on the sidecar), `stos_dysk_bajty{rodzaj}`, `katalog_danych_bajty{sciezka,stosy,liczony}`, `zbieracz_ostatni_odczyt_sekundy{zrodlo}`, `zbieracz_bledy_total`.
- `stos_dysk_bajty` kinds: `opt` (/opt/<stack>), `dane` (bind dirs outside /opt used by that stack only), `dane_wspolne` (dirs shared by stacks, counted in each), `wolumeny`, `obrazy` (an image used by two stacks counts in both), `warstwy` (SizeRw). A bind source that is an ancestor of another stack's source (immich mounts all of `/mnt/crucial`, filebrowser `/mnt/crucial/media`) is never counted in a stack.
- Gatus alerts include „CT 103 przeciążony” (HOM-544, PSI CPU/swap of CT 103 from `zasoby.json`) and „CT 103 bez pomiaru” (HOM-547, `zasoby.json` older than 15 min) and „Dysk CT 110 (Langfuse) zajęty ≥ 70 %” (HOM-1006, hoststats `dysk_ct110`), all card [homepage-monitoring](homepage-monitoring.md), and „Lenovo bez łącza do routera” (HOM-475, card [homepage](../modules/homepage/card.md)); the guard behind it is [straznik-lacza](../platform/services/straznik-lacza/agent/card.md) on `pve` (card [network-ip](network-ip.md)).
- Memory policy (HOM-542, `.ai/infra/compute/docker/kod/README.md` „Pamięć CT 101” (HOM-1751)): every CT 101 compose service has `mem_limit` (blast radius, sum may exceed CT RAM); everyday services also have `mem_reservation` (= cgroup v2 `memory.low`, total ~3.1 GiB). Sizing rule for the CT: steady use + biggest single burst (~2 GiB) + 1 GiB headroom. Batch jobs avoid 01:30–05:00: beets `inbox-loop.sh` quiet hours (`BEETS_CISZA_OD/DO`, needs `/etc/localtime` mount), Paperless `PAPERLESS_*_TASK_CRON`; Immich nightly 00:00 is an Immich UI setting.
- No peak in the exporter: peak = `max_over_time` in the store.
- Host temperatures and disks come from [glances](../platform/services/glances/agent/card.md). Storage + Grafana dashboard: CT 109 [krytyczne](../platform/services/krytyczne/agent/card.md) (HOM-359), not built yet; plan VictoriaMetrics scraping `:8180` every 30 s, retention 1 year, `up == 0` = collector down.

## Do
- First deploy: `ssh pve-op mkdir-app 101 metryki`, then `python3 .ai/platform/services/smoke/kod/wdroz.py metryki` (or `ssh pve-op app-diff metryki` + `app-deploy metryki`).
- Code change: edit `.ai/modules/metryki/kod/*.py`, run `python3 .ai/modules/metryki/kod/test_metryki.py`.
- Manual run on the host (no proxy): `DOCKER_HOST=unix:///var/run/docker.sock PORT=19180 python3 -I eksporter.py`.

## Don't
- Don't give `metryki-rozmiary` a network or `metryki` the data mounts: the split keeps file access away from the port.
- Don't widen `metryki-stan` beyond its whitelist or client list: it is the only CT 101 file view CT 109 gets.
- Don't add container inspect calls or Env-derived labels.
- Don't run test containers without `--memory` (HOM-355).

## Check
- `curl -s http://192.168.51.12:8180/zdrowie` → 200 `{"stats_wiek_s": <60}`.
- `curl -s http://192.168.51.12:8180/metrics | grep -c '^ct101_kontener_pamiec_bajty'` ≈ number of running containers.
