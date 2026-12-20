# smoke

Testy działania wszystkich stosów co 30 min dla kafelka **Aktualizacje → Testy działania** na Homepage ([HOM-174](https://linear.app/pawel-linkshell-homelab/issue/HOM-174)). Działa w CT 103.

## Jak działa

- `homelab-smoke.timer` (co 30 min, o :07 i :37) uruchamia `homelab-smoke.service` (oneshot, użytkownik `claude`).
- Usługa wywołuje `/usr/local/lib/homelab-smoke/smoke.py --zapisz /var/lib/claude-usage/smoke.json`. Plik zawiera stan, liczby ✅ ❌ ⏭️ ⚠️, nieudane testy, pominięte stosy, godzinę i pełną listę wyników. Nie zawiera tokenów.
- `claude-usage-http.service` (komponent [`tokens`](../../../engine/tokens/kod)) wystawia plik na [http://192.168.51.15:8770/smoke.json](http://192.168.51.15:8770/smoke.json). Homepage czyta go co 5 min.
- Stos `claude` sprawdza też dowiązania w `~/.local/bin` CT 103 ([HOM-1879](https://linear.app/pawel-linkshell-homelab/issue/HOM-1879)): zerwane albo wskazujące do worktree innego niż `main-ro` dowiązanie to ❌ „103 dowiązania ~/.local/bin” (`pve-op drift` ich nie widzi). Bez katalogu (inny host) test jest pominięty.
- ❌ w testach to wynik dla kafelka, nie awaria usługi systemd (`SuccessExitStatus=1`).
- Aplikacje skrypt sprawdza przez bramkę podglądu (HOM-247): zdrowie przez `:8200/zdrowie/<usługa>`, dane Immicha i Paperlessa przez `:8201`/`:8202` z tokenem agenta `~/.config/homelab/bramka-token` konta `claude`. Bezpośrednio tylko DNS i Paperless MCP `:8130`. Opis: [.ai/platform/standards/updates/kod/README.md](../../../standards/updates/kod/README.md#testy-dzia%C5%82ania-us%C5%82ug-hom-174-hom-194).
- Każdy stos z `[apps]` i każdy komponent z `[deploy]` (`.ai/platform/services/pve-op/kod/policy.toml`) ma testy: w `module.yaml` właściciela, a bez właściciela w `smoke.py` ([HOM-583](https://linear.app/pawel-linkshell-homelab/issue/HOM-583)); `test_smoke.py` nie przechodzi, gdy nowy stos lub komponent go nie ma. Stosy bez własnej strony albo bez ścieżki w bramce (ezviz-proxy, wymiana, tailnet, metryki, wud-krytyczne, zdrowie, beets, immich-power-tools) mają test kontenerów: `docker ps` projektu przez `ssh docker` (CT 101) albo `ssh krytyczne` (CT 109), każdy kontener „Up”, żaden „unhealthy” ani „health: starting” (wyjątek: pętla restartów `garmin-fetch-data`, gdy z CT 103 nie ma połączenia z Garminem, daje ⚠️, HOM-480). Komponenty hosta mają test jednostek: `ssh pve-op status <cel> <jednostka>` (odczyt, pas 0) dla ich timerów i usług, wynik „active”; jednostka musi być w `read_units` celu w polityce pve-op.
- `moduly.json` ([HOM-1027](https://linear.app/pawel-linkshell-homelab/issue/HOM-1027)) to plik generowany z `module.yaml` modułów i usług platformy: testy, znane obiekty, strony e2e i tryb wdrożenia (`AUTO`, `SCALENIA`, `KOMPONENTY`, `RECZNE`). Tam, gdzie stos ma `module.yaml`, zmienia się tylko ten plik, potem `python3 .ai/platform/engine/okf/kod/module_contracts.py --write` (zapisuje go). W `smoke.py`, `e2e.py` i `renowacja.py` zostają ręcznie wpisy bez właściciela. Bez `moduly.json` skrypty nie startują.
- `e2e.py` nie liczy jako błędu strony komunikatu Grafany `Failed to initialize OpenFeature provider` (HOM-620): dostawca flag leży poza LAN, a bramka go odrzuca. Tak samo błąd startu logowania HA (`Error starting auth flow … Bramka pod…`): to POST, którego bramka tylko do odczytu nie przepuszcza. Na oczekiwany element strony test czeka do 10 s.

## Wdrożenie aktualizacji Renovate ([HOM-213](https://linear.app/pawel-linkshell-homelab/issue/HOM-213))

- `homelab-renowacja.timer` (co 30 min, o :20 i :50) uruchamia `homelab-renowacja.service` (oneshot, użytkownik `claude`: klucze `ssh pve-op` i `ssh docker`, `gh`, klucz Linear).
- Usługa wywołuje `/usr/local/lib/homelab-smoke/renowacja.py`: wdraża stosy i komponenty zmienione przez merge'e (Renovate, a od HOM-582 każde inne scalenie; `wdroz.py`: smoke, zdrowie kontenerów, konwersja Gotenberga, wycofanie, zdarzenie `deployments.smoke.finished` w dzienniku; ten sam skrypt wdraża też komponenty hosta przez `pve-op deploy` i cofa je `deploy-rollback`, HOM-581), po wdrożeniach raz sprawdza `pve-op drift json`, pisze wynik pod PR-em i zmienia etykietę `do-wdrożenia` na `wdrożone` albo `wycofane`, przy ❌ zakłada zadanie w Linear i PR cofający. Stosy ręczne (Immich, Pocket ID, Langfuse, zdrowie, beets: migracja bazy lub brak kopii przed wdrożeniem) nie są wdrażane: po aktualizacji Renovate dostają zadanie `czeka-na-właściciela` (HOM-1192). Opis: [.ai/platform/standards/updates/kod/README.md](../../../standards/updates/kod/README.md#automatyczne-wdrożenie-po-mergeu-hom-213-hom-582).
- Stan: `/var/lib/homelab-renowacja/stan.json`. Okno backupu (01:30–05:00) skrypt pomija sam.

`smoke.py`, `smoke.json`, `moduly.json`, `e2e.py`, `wdroz.py`, `renowacja.py`, `stosy.py` i `sonda_paperless_gotenberg.py` leżą tylko tutaj ([HOM-1738](https://linear.app/pawel-linkshell-homelab/issue/HOM-1738)); wcześniej były kopiami plików z `scripts/smoke`. `jev.py` to kopia `.ai/platform/engine/jev/kod/jev.py`, `test_instalacja.py` pilnuje, żeby była identyczna i żeby zainstalowany zestaw działał bez repo. Usługi uruchamiają skrypty przez `python3 -I`, który nie dodaje katalogu skryptu do ścieżki importu, więc każdy skrypt importujący `smoke` dopisuje swój katalog do `sys.path` sam (HOM-304). Ścieżki stosów (`deploy/<x>/` albo `.ai/modules/<x>/kod/`) `wdroz.py` i `renowacja.py` biorą z `stosy.py` zainstalowanego obok nich (HOM-1154).

## Sekrety ([HOM-587](https://linear.app/pawel-linkshell-homelab/issue/HOM-587))

Cztery jednostki (`homelab-renowacja`, `homelab-smoke`, `homelab-drift`, `homelab-sprzatanie`) widzą w `~/.config/homelab/` tylko `bramka-token`, `linear-token` i `openrouter-jev`: `TemporaryFileSystem=` zakrywa katalog, `BindReadOnlyPaths=` wpina te trzy pliki. Nowy sekret dla tych jednostek dopisz do `BindReadOnlyPaths=` we wszystkich czterech (`test_sekrety_jednostek.py` sprawdza zgodność). Sprawdzenie po wdrożeniu: `systemctl show -p TemporaryFileSystem -p BindReadOnlyPaths homelab-renowacja`.

## Wdrożenie

```bash
ssh pve-op deploy-diff smoke
ssh pve-op deploy smoke
```

Komponent jest na liście `[deploy]` w `.ai/platform/services/pve-op/kod/policy.toml`. Kolejne wersje: ta sama komenda po merge'u.

## Kopia i aktualizacje

- Kopia: CT 103 jest w nocnym `vzdump` (`all=1`). Plik wyniku odtwarza się sam przy następnym uruchomieniu.
- Aktualizacje: system CT 103 przez `unattended-upgrades`; skrypt używa tylko biblioteki standardowej Pythona, nowe wersje wchodzą przez `ssh pve-op deploy smoke`.
