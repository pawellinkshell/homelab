# okf: narzędzia kart wiedzy

Skrypty, które czytają, generują i sprawdzają karty OKF. Format kart opisuje [okf-format.md](../../../../okf-format.md), a fakty dla agentów są w [karcie okf](../card.md). Wystarczy Python, bez dodatkowych pakietów.

| Skrypt | Co robi |
|---|---|
| `indeks.py` | spis kart `.ai/okf/index.md` |
| `service_facts.py` | pliki `generated.md` i sprawdzenie `invariants.yaml` |
| `module_contracts.py` | sprawdza pliki `module.yaml` (też stan, przyjęte ryzyko, publikację i potrzebne komendy) i tworzy z nich dane dla smoke, kopii nocnej, Homepage i listy `ct101-op` |
| `jednostki.py` | mapa folderów `deploy/` i `scripts/` (`jednostki.json`) |
| `warstwy.py` | karta o aktualizacjach dotyczy jednej warstwy |
| `claims.py` | fakty w kartach związane z kodem skrótem |
| `refs.py`, `miniyaml.py` | biblioteki: odnośniki `@/` i `okf:`, czytnik YAML |

Pierwsze trzy bez opcji tylko sprawdzają, a z `--write` zapisują wynik:

```
python3 .ai/platform/engine/okf/kod/indeks.py --write
python3 .ai/platform/engine/okf/kod/service_facts.py --write paperless
python3 .ai/platform/engine/okf/kod/module_contracts.py --write
```

Testy: `python3 -m unittest discover -s .ai/platform/engine/okf/kod`.

## Wycofanie

`git revert` commita w nowym PR. Po scaleniu CI i sesje biorą poprzednią wersję ze swojego checkoutu. Jeśli zmiana przebudowała pliki generowane (`generated.md`, `moduly.json`), revert cofa je razem ze skryptem, a dane na hoście wraca do poprzednich wdrożenie komponentu, który je instaluje (`smoke`, `homepage`, `nightly-backup`, `docker`). Powód braku wdrożenia przez `pve-op`: [`deploy-exception.yaml`](../deploy-exception.yaml).
