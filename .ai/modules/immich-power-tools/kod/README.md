# Immich Power Tools (stos w CT 101)

Pomocnicza aplikacja webowa właściciela do zbiorczych prac w Immich (osoby, albumy, brakujące lokalizacje), port `8001` w CT 101. Agenci jej nie używają.

## Pliki

- `docker-compose.yml`: jedna usługa `power-tools`, obraz przypięty do digestu, dołącza do sieci `immich_default`.
- `manifest.json`: opis stosu dla pve-op `[apps]` (`"ct": "101"`, tylko compose).
- `power-tools.env.example`: wzór pliku sekretów; prawdziwy `power-tools.env` zostaje na hoście i nie trafia do repo.

## Wdrożenie

Przez pve-op `app-deploy` z smoke i rollbackiem (`wdroz.py immich-power-tools`); aktualizacje obrazu merguje Renovate, wdraża renowacja. Kroki, kolejność i sprawdzenia: [`../deploy/DEPLOY.md`](../deploy/DEPLOY.md).

## Gdzie dalej

- Karta modułu: [`../card.md`](../card.md).
- Host: CT 101, [`../../../infra/nodes/lenovo/kod/README.md`](../../../infra/nodes/lenovo/kod/README.md).
