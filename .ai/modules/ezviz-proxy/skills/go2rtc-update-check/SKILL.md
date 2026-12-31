---
name: go2rtc-update-check
description: Re-checks the go2rtc web player hardening (password, api.allow_paths, exec.allow_paths, rejected exec:/echo:/expr: sources) after a go2rtc version bump in .ai/modules/ezviz-proxy/kod/docker-compose.yml, and that RTSP stays closed to the LAN; run on every go2rtc Renovate PR or deploy, or when port 1984 answers on a path it should not.
---

# Procedure: go2rtc update check

Unit of work: the `go2rtc` service in `.ai/modules/ezviz-proxy/kod/docker-compose.yml:25-43` and `.ai/modules/ezviz-proxy/kod/go2rtc.yaml`. Module card: [card.md](@/card.md); deploy: [DEPLOY.md](@/deploy/DEPLOY.md).

## When
- A go2rtc tag or digest changed (Renovate, automerged for patch/minor/digest and deployed by renowacja). [`renovate.json:51-77`; `.ai/platform/services/smoke/kod/renowacja.py:113`]
- `go2rtc.yaml` changed (`api`, `exec`, `rtsp`, `streams`).

## Steps
1. Read the go2rtc release notes for changes to `api.allow_paths`, `exec.allow_paths` or `streams.Validate` (1.9.15 rejects `exec:`, `echo:`, `expr:` from `/api/ws?src=`). [`go2rtc.yaml:4-19`]
2. After the deploy, from CT 103:
   - `curl -m 5 http://192.168.51.12:1984/` → connection refused: the CT 101 firewall lets only `.24`, `.25`, `.26` in (HOM-1940).
   - the same URL from CT 109 (`ssh krytyczne`, `.26`), without auth and with a wrong password → `401`. [README „Test”]
3. From CT 101 (`ssh docker`), where `.env` lives and the firewall (LAN ingress only) does not apply, with the player password: `/api`, `/api/streams`, `/api/config`, `/api/frame.jpeg`, `/api/exit`, `/api/log` and `?src=exec:…` → `404`. Pass the password on stdin, never in argv or output: [README „Test”, „Ograniczenia”]
   `sed -n 's/^GO2RTC_WEB_PASSWORD=/user = "wizjer:/p' /opt/ezviz-proxy/.env | sed 's/$/"/' | curl -s -m 5 -K - -o /dev/null -w '%{http_code}\n' http://192.168.51.12:1984/api`
4. TCP connect to `192.168.51.12:8554` from CT 103 → connection refused (a plain connect; never request the stream, it wakes the doorbell). [`go2rtc.yaml` `rtsp.listen`]
5. Any other answer: roll back (`app-rollback ezviz-proxy` within 24 h) and open an issue; never widen `allow_paths`.

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py ezviz-proxy`; Gatus „Wizjer EZVIZ” green; the owner opens the tile once (wakes the doorbell).
