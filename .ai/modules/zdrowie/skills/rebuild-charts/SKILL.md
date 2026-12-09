---
name: rebuild-charts
description: Rebuilds the Zdrowie charts database of the health stack from the raw archive; run when charts show wrong, missing or doubled points, after a change in wykresy.py that renames or removes fields or tags, or after losing the InfluxDB data.
---

# Procedure: rebuild the charts

Unit of work: database `Zdrowie` in InfluxDB. It holds nothing the archive does not. Module card: [card.md](@/card.md).

## When
- Charts are wrong, the chart schema changed, or the state shows a `wykresy` error that a fixed `wykresy.py` should clear. A new measurement only needs `zaladuj`. [`.ai/modules/zdrowie/kod/zbieracz/wykresy.py`]

## Steps
Commands run in `/opt/zdrowie` in CT 101.
1. A code fix first: test (`python3 .ai/modules/zdrowie/kod/zbieracz/test_zbieracz.py`) and deploy per [DEPLOY.md](@/deploy/DEPLOY.md), so the image holds it.
2. Write again over the existing database (idempotent): `docker compose run --rm zbieracz zaladuj`. [`wykresy.py`]
3. From zero: `docker compose run --rm zbieracz odbuduj` drops `Zdrowie`, creates it and loads the whole archive; charts are incomplete until it ends. It does not touch the archive or the `GarminStats` database of `garmin-fetch-data`. [`zbieracz.py`; `wykresy.py`]

## Check
- The command prints the number of points; `docker compose run --rm zbieracz stan` shows no `wykresy` error after the next run.
- Do not query the database to quote values.
