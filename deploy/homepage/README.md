# Homepage — panel startowy homelabu

Konfiguracja [Homepage](https://gethomepage.dev) działającego w CT 101 `docker` w katalogu `/opt/homepage`.
Panel: <http://192.168.51.12:3000>.

## Zasady

- Homepage **linkuje** do dokumentacji (zakładki), nie dubluje jej treści.
- Sekrety nie trafiają do repo. Widget Proxmoxa czyta `HOMEPAGE_VAR_PVE_TOKEN_ID` i `HOMEPAGE_VAR_PVE_TOKEN_SECRET` z `/opt/homepage/.env` (chmod 600, wzór w `.env.example`).
- Token PVE dla Homepage jest osobny (`homepage@pve!homepage`, rola `PVEAuditor`, tylko odczyt) — nie używa tokenu agenta z CT 103.

## Wdrożenie zmian

```bash
scp docker-compose.yml .env.example docker:/opt/homepage/
scp config/*.yaml docker:/opt/homepage/config/
ssh docker 'cd /opt/homepage && docker compose config -q && docker compose up -d'
```

Pliki w `config/` Homepage przeładowuje bez restartu; zmiana `docker-compose.yml` lub `.env` wymaga `docker compose up -d`.

## Uwagi

- Port jest powiązany tylko z `192.168.51.12`; adres CT 101 trzyma rezerwacja DHCP na routerze.
- `docker.yaml`, `kubernetes.yaml`, `custom.css`, `custom.js` to puste pliki domyślne tworzone przez Homepage — nie są wersjonowane.
