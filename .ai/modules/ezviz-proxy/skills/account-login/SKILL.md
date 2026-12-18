---
name: account-login
description: Gets a fresh EZVIZ account token (data/ezviz_token.json) or the doorbell media key into /opt/ezviz-proxy through an owner ask, since the EZVIZ password, MFA code and sticker code never reach an agent; run when the proxy exits with „No /data/ezviz_token.json”, the cloud refuses the token, or image encryption is turned on in the app.
---

# Procedure: account login

Unit of work: `/opt/ezviz-proxy/data/ezviz_token.json` and `EZVIZ_MEDIA_KEY`/`EZVIZ_DECRYPT` in `/opt/ezviz-proxy/.env` (never in the repo). Module card: [card.md](@/card.md).

## When
- `ezviz-proxy` restarts and logs „No /data/ezviz_token.json”. [`.ai/modules/ezviz-proxy/kod/entrypoint.sh:6-9`]
- The token stopped working (login error), or the owner turned on „Image encryption” in the EZVIZ app. [`entrypoint.sh:18-26`]

## Steps
1. Post a „Dla właściciela” ask (shape HOM-220) with the commands from README „3. Właściciel: logowanie i kod (raz)”: `read -r`/`read -rs` for login and password, `docker compose run --rm --entrypoint pyezvizapi ezviz-proxy … --save-token devices status`, then `chmod 600 data/ezviz_token.json`. [`.ai/modules/ezviz-proxy/kod/README.md:45-55`]
2. Media key only with encryption on: the owner writes `EZVIZ_MEDIA_KEY` via `read -rs` (no `sed`), and `EZVIZ_DECRYPT=1` goes into `.env`. With encryption off keep `EZVIZ_DECRYPT=0`: `--decrypt-video` corrupts a clear HEVC stream. [README:57-62, 75]
3. Error hints: `code=1226` = wrong login or password; `code=20002` = the cloud wants an MFA code because the media key is missing. [README:64, 75]
4. After the owner confirms: `cd /opt/ezviz-proxy && docker compose up -d`.

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py ezviz-proxy`; the owner opens the camera in HA once. Never print the token, the `.env` or the code length beyond what the README command prints.
