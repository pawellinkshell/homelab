# HOM-991: raport kopii zaniża czas zadania

Nocny raport kopii (`scripts/kopie/raport.py`) pokazał `immich: 3600 s`, a zadanie trwało `1h30m` (tak jest w logu zadania).

## Kryteria akceptacji
- A1: `raport.py` pokazuje `immich: 5400 s` dla czasu `1h30m`.
