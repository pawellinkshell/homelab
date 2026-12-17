---
name: vendor-login
description: Gets a health source logged in again (Withings consent, Garmin tokens, My TANITA login, Tailscale key) as an owner step; run when the state or the Homepage tile shows „czeka na konfigurację” or an authorisation error, or after rebuilding the stack without its secret folders.
---

# Procedure: vendor login

Unit of work: one source's credentials in `/opt/zdrowie`. Every step needs an owner secret. Module card: [card.md](@/card.md); secrets: [standard](okf:platform/standards/secrets).

## When
- `docker compose run --rm zbieracz stan` shows `czeka na konfigurację` or a login error for a source. A short network outage is no reason: the next run retries. [`.ai/modules/zdrowie/kod/zbieracz/zbieracz.py`]

## Steps
1. Park a „Dla właściciela” ask with the steps of `.ai/modules/zdrowie/kod/README.md` „Konfiguracja” (run in CT 101: `pct enter 101`, then `cd /opt/zdrowie`). Secrets are typed in the terminal or written with `read -rs`, never pasted into chat.
2. Withings: own developer application of this stack; client id and secret into `sekrety/withings-client-id` and `sekrety/withings-client-secret`, then `docker compose run --rm -it zbieracz withings-autoryzuj`. Do not reuse another application: its refresh token would be invalidated.
3. Garmin, two separate logins: `docker compose run --rm -it zbieracz garmin-loguj`, and `docker compose run --rm -it garmin-fetch-data` (stop with Ctrl+C once it fetches, then `docker compose up -d garmin-fetch-data`).
4. Tanita: My TANITA login in `tanita-konfig/scaleconnect.yaml` (mode 600, template `.ai/modules/zdrowie/kod/scaleconnect.yaml.example`; the password must have no spaces), then `docker compose up -d smartscaleconnect`.
5. Tailscale node `zdrowie`: one-time key into `.env` with `read -rs`, `docker compose up -d tailscale`, then disable key expiry in the Tailscale panel.

## Check
- After the owner's step: `docker compose run --rm zbieracz pobierz <garmin|withings|tanita>`, then `stan` shows a success time and no error for that source.
