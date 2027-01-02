# smoke

Testy działania wszystkich stosów co 30 min dla kafelka **Aktualizacje → Testy działania** na Homepage ([HOM-174](https://linear.app/pawel-linkshell-homelab/issue/HOM-174)). Działa w CT 103.

## Jak działa

- `homelab-smoke.timer` (co 30 min, o :07 i :37) uruchamia `homelab-smoke.service` (oneshot, użytkownik `claude`).
- Usługa wywołuje `/usr/local/lib/homelab-smoke/smoke.py --zapisz /var/lib/claude-usage/smoke.json`. Plik zawiera stan, liczby ✅ ❌ ⏭️ ⚠️, nieudane testy, pominięte stosy, godzinę i pełną listę wyników. Nie zawiera tokenów.
- `claude-usage-http.service` (komponent [`tokens`](../../../engine/tokens/kod)) wystawia plik na [http://192.168.51.15:8770/smoke.json](http://192.168.51.15:8770/smoke.json). Homepage czyta go co 5 min.
- Stos `claude` sprawdza też dowiązania w `~/.local/bin` CT 103 ([HOM-1879](https://linear.app/pawel-linkshell-homelab/issue/HOM-1879)): zerwane albo wskazujące do worktree innego niż `main-ro` dowiązanie to ❌ „103 dowiązania ~/.local/bin” (`pve-op drift` ich nie widzi). Bez katalogu (inny host) test jest pominięty.
- ❌ w testach to wynik dla kafelka, nie awaria usługi systemd (`SuccessExitStatus=1`).
- Aplikacje skrypt sprawdza przez bramkę podglądu (HOM-247): zdrowie przez `:8200/zdrowie/<usługa>`, dane Immicha i Paperlessa przez `:8201`/`:8202` z tokenem agenta `~/.config/homelab/bramka-token` konta `claude`. Bezpośrednio idą tylko DNS, testy logowania i testy rodzaju `http` albo `wyoming` z `module.yaml` (Paperless MCP `:8130`, Langfuse `:3000`, głos). Opis: [Testy działania usług](#testy-dzia%C5%82ania-us%C5%82ug-hom-174-hom-194).
- Każdy stos z `[apps]` i każdy komponent z `[deploy]` (`.ai/platform/services/pve-op/kod/policy.toml`) ma testy: w `module.yaml` właściciela, a bez właściciela w `smoke.py` ([HOM-583](https://linear.app/pawel-linkshell-homelab/issue/HOM-583)); `test_smoke.py` nie przechodzi, gdy nowy stos lub komponent go nie ma. Stosy bez własnej strony albo bez ścieżki w bramce (ezviz-proxy, wymiana, tailnet, metryki, wud-krytyczne, zdrowie, beets) mają test kontenerów: `docker ps` projektu przez `ssh docker` (CT 101) albo `ssh krytyczne` (CT 109), każdy kontener „Up”, żaden „unhealthy” ani „health: starting” (wyjątek: pętla restartów `garmin-fetch-data`, gdy z CT 103 nie ma połączenia z Garminem, daje ⚠️, HOM-480). Komponenty hosta mają test jednostek: `ssh pve-op status <cel> <jednostka>` (odczyt, pas 0) dla ich timerów i usług, wynik „active”; jednostka musi być w `read_units` celu w polityce pve-op. Tak samo sprawdzane są goście `gh-runner` (usługa runnera, CT 105) i `krytyczne` (`docker.service`, CT 109), stawiani poza pve-op; pve-op wdraża w CT 109 tylko jednostki zapory (HOM-2248) ([HOM-2019](https://linear.app/pawel-linkshell-homelab/issue/HOM-2019)).
- `moduly.json` ([HOM-1027](https://linear.app/pawel-linkshell-homelab/issue/HOM-1027)) to plik generowany z `module.yaml` modułów i usług platformy: testy, znane obiekty, nazwa DNS, zapytania dla bramki, testy logowania, strony e2e, tryb wdrożenia (`AUTO`, `SCALENIA`, `KOMPONENTY`, `RECZNE`) oraz usługi migrujące bazę i ich zrzuty (`deploy.migrates`, `deploy.dumps`). Tam, gdzie stos ma `module.yaml`, zmienia się tylko ten plik, potem `python3 .ai/platform/engine/okf/kod/module_contracts.py --write` (zapisuje go). Kontrakt zawiera same dane, bez nazw funkcji: `smoke.py` zna rodzaje testów (`kontrakt()`), protokoły logowania i sposób pytania bramki, a kontrakt podaje ścieżki, porty, oczekiwane odpowiedzi i progi ([HOM-2144](https://linear.app/pawel-linkshell-homelab/issue/HOM-2144)). Opis pól: `.ai/okf-format.md`. W `smoke.py`, `e2e.py` i `renowacja.py` zostają ręcznie wpisy bez właściciela. Bez `moduly.json` skrypty nie startują.
- `e2e.py` nie liczy jako błędu strony komunikatu Grafany `Failed to initialize OpenFeature provider` (HOM-620): dostawca flag leży poza LAN, a bramka go odrzuca. Tak samo błąd startu logowania HA (`Error starting auth flow … Bramka pod…`): to POST, którego bramka tylko do odczytu nie przepuszcza. Na oczekiwany element strony test czeka do 10 s.
- Gdy bramka odmawia strony startowej nowego portu, bo `/` przekierowuje na własny adres aplikacji poza bramką (Firefly III, [HOM-1485](https://linear.app/pawel-linkshell-homelab/issue/HOM-1485)), `e2e.py` próbuje raz `/login`. Test „aplikacja CT 101 poza bramką zablokowany” sprawdza, że przeglądarka agentów tego adresu nie otwiera.

## Wdrożenie aktualizacji Renovate ([HOM-213](https://linear.app/pawel-linkshell-homelab/issue/HOM-213))

- `homelab-renowacja.timer` (co 30 min, o :20 i :50) uruchamia `homelab-renowacja.service` (oneshot, użytkownik `claude`: klucze `ssh pve-op` i `ssh docker`, `gh`, klucz Linear).
- Usługa wywołuje `/usr/local/lib/homelab-smoke/renowacja.py`: wdraża stosy i komponenty zmienione przez merge'e (Renovate, a od HOM-582 każde inne scalenie; `wdroz.py`: smoke, zdrowie kontenerów, konwersja Gotenberga, wycofanie, zdarzenie `deployments.smoke.finished` w dzienniku; ten sam skrypt wdraża też komponenty hosta przez `pve-op deploy` i cofa je `deploy-rollback`, HOM-581), po wdrożeniach raz sprawdza `pve-op drift json`, pisze wynik pod PR-em i zmienia etykietę `do-wdrożenia` na `wdrożone` albo `wycofane`, przy ❌ zakłada zadanie w Linear i PR cofający. Stosy ręczne (Immich, Pocket ID, Langfuse, zdrowie, beets, Firefly, Paperless, Spliit: migracja bazy lub brak kopii przed wdrożeniem) nie są wdrażane: po aktualizacji Renovate dostają zadanie `czeka-na-właściciela` (HOM-1192). Opis: [Automatyczne wdrożenie po merge’u](#automatyczne-wdrożenie-po-mergeu-hom-213-hom-582).
- Stan: `/var/lib/homelab-renowacja/stan.json`. Okno backupu (01:30–05:00) skrypt pomija sam.

`smoke.py`, `smoke.json`, `moduly.json`, `e2e.py`, `wdroz.py`, `pre_deploy_dump.py`, `renowacja.py` i `stosy.py` leżą tylko tutaj ([HOM-1738](https://linear.app/pawel-linkshell-homelab/issue/HOM-1738)); wcześniej były kopiami plików z `scripts/smoke`. `jev.py` to kopia `.ai/platform/engine/jev/kod/jev.py`, a `public_text.py` (filtr treści wysyłanej na publiczny GitHub, [HOM-2029](https://linear.app/pawel-linkshell-homelab/issue/HOM-2029)) kopia `.ai/platform/engine/checks/kod/public_text.py`; `test_instalacja.py` pilnuje, żeby były identyczne i żeby zainstalowany zestaw działał bez repo. Usługi uruchamiają skrypty przez `python3 -I`, który nie dodaje katalogu skryptu do ścieżki importu, więc każdy skrypt importujący `smoke` dopisuje swój katalog do `sys.path` sam (HOM-304). Ścieżki stosów (`deploy/<x>/` albo `.ai/modules/<x>/kod/`) `wdroz.py` i `renowacja.py` biorą z `stosy.py` zainstalowanego obok nich (HOM-1154).

## Testy logowania ([HOM-642](https://linear.app/pawel-linkshell-homelab/issue/HOM-642))

Stos `logowanie` w `smoke.py` loguje się kontem `agent-e2e@lab.home` (w Paperlessie login `agent-e2e`) wprost po LAN, z hasłem z `~/.config/homelab/e2e/<aplikacja>.haslo`, i czyta tylko własną stronę konta, nigdy danych właściciela. Aplikacje, porty i protokoły (`formularz-csrf`, `nextauth`, `basic`, `json-post`) albo powód braku testu (`none`) podaje `smoke.login` w `module.yaml`; ręcznie w `smoke.py` są tylko PVE i Beszel:

- Firefly III: formularz logowania, potem pulpit konta (`/new-user`, własna pusta księga).
- Langfuse: logowanie NextAuth, potem `/api/auth/session` z adresem konta i jego projektami.
- Paperless (`/api/ui_settings/`) i Immich (logowanie, `/api/users/me`, wylogowanie): ⏭️, dopóki zapora `103.fw` zamyka porty `8000` i `2283` na `192.168.51.12` ([HOM-1943](https://linear.app/pawel-linkshell-homelab/issue/HOM-1943)).
- PVE, Jellyfin, Navidrome, FileBrowser, Grafana zdrowie i Beszel: ⏭️ z powodem (port zamknięty zaporą, decyzja właściciela z 21.12).

Odrzucone połączenie albo brak pliku z hasłem daje ⏭️, złe hasło ❌. Hasło nie trafia do wyniku, `smoke.json` ani kafelka. Stos nie jest wdrażany (nie ma go w `policy.toml`), więc nigdy nie wycofuje wdrożenia; działa w timerze co 30 minut i na kafelku. Ręcznie: `python3 smoke.py logowanie`.

## Jednostki spoza `pve-op` ([HOM-2018](https://linear.app/pawel-linkshell-homelab/issue/HOM-2018))

Trzech pierwszych jednostek nie wdraża `pve-op`. Powód, drogę wdrożenia i opis wycofania ma plik `deploy-exception.yaml` w katalogu jednostki. Ich stosy w `smoke.py` dają tylko wynik na kafelku i nigdy niczego nie wycofują. `zapora-agentow` od HOM-2248 wdraża `pve-op` (`103.fw`), ręcznie, po scaleniu przez właściciela:

| Stos | Co sprawdza | ❌ | ⏭️ |
|---|---|---|---|
| `pve-op` | `ssh pve-op help` podaje zamkniętą listę (także w oknie kopii) | odrzucony klucz, wyłączony `pve-op`, inna odpowiedź | brak połączenia z `pve` |
| `claude-gate` | `claude-gate.service` na `pve` przez `ssh pve-op status` | usługa nie jest `active` | okno kopii, brak połączenia |
| `claude-code` | `managed-settings.json` i `managed-settings.d/10-wspolne.json` w `/etc/claude-code` CT 103 są takie jak na `main` (`main-ro`) | plik się różni albo go brak; także między scaleniem a instalacją przez właściciela | inny host niż CT 103 |
| `zapora-agentow` | z CT 103 port `192.168.51.10:8006` jest zamknięty, a `:22` tego samego hosta odpowiada | `:8006` odpowiada | `:22` też milczy (host nie działa) albo inny host niż CT 103 |

`zapora-agentow` sprawdza jedne drzwi `103.fw`; komplet, także `104.fw`, sprawdza ręcznie `zapora.py`. Porty aplikacji bierze on z `moduly.json` (drzwi testów) i z listy stron `.ai/domains/_spiecie/smoke/katalog.json` (drzwi zamknięte), więc nowa strona nie wymaga w nim wpisu (chyba że oferta podaje nową nazwę zamiast adresu: wtedy dopisz ją w `NAMES`); uruchomiony z potoku (`python3 -`) czyta te dane z kopii repo w swoim CT. `merge-guard` i `merge-guard-rundy` mają wspólny stos `merge-guard`. `codex` nie ma testu, bo jego pliki są tylko w WSL na laptopie: porównuje je tam `stanowisko-check`.

## Ślad ostatniej pracy ([HOM-2017](https://linear.app/pawel-linkshell-homelab/issue/HOM-2017))

Części fabryki, których `pve-op` nie wdraża, a które pracują cyklicznie, mają własne stosy. Test czyta dziennik zdarzeń w CT 103 i sprawdza wiek ostatniego pasującego wpisu:

| Stos | Czego szuka | Limit |
|---|---|---|
| `ledger` | dowolne zdarzenie dopisane przez `zdarzenia-hostow` | 4 dni |
| `higiena` | raport przeglądu higieny | 12 dni |
| `linear` | sprzątanie Lineara (co 6 godzin) | 3 dni |
| `triaz` | zakończony przebieg `linear-triaz` | 16 dni |
| `agent-eval` | zakończony cotygodniowy przebieg `agent-eval` | 16 dni |

Limity wytrzymują jeden opuszczony przebieg i dzień lub dwa awarii serwera. Za stary wpis, brak wpisu albo brak dziennika w CT 103 daje ❌, a na innym hoście ⏭️. Te stosy nie są wdrażane, więc nigdy nie wycofują wdrożenia. Ręcznie w CT 103: `python3 smoke.py ledger higiena linear triaz agent-eval`.

## Sekrety ([HOM-587](https://linear.app/pawel-linkshell-homelab/issue/HOM-587))

Cztery jednostki (`homelab-renowacja`, `homelab-smoke`, `homelab-drift`, `homelab-sprzatanie`) widzą w `~/.config/homelab/` tylko `bramka-token`, `linear-token`, `openrouter-jev` i katalog `e2e/` z hasłami konta `agent-e2e` do testów logowania ([HOM-642](https://linear.app/pawel-linkshell-homelab/issue/HOM-642)): `TemporaryFileSystem=` zakrywa katalog, `BindReadOnlyPaths=` wpina te pliki tylko do odczytu. Nowy sekret dla tych jednostek dopisz do `BindReadOnlyPaths=` we wszystkich czterech (`test_sekrety_jednostek.py` sprawdza zgodność). Sprawdzenie po wdrożeniu: `systemctl show -p TemporaryFileSystem -p BindReadOnlyPaths homelab-renowacja`.

## Wdrożenie

```bash
ssh pve-op deploy-diff smoke
ssh pve-op deploy smoke
```

Komponent jest na liście `[deploy]` w `.ai/platform/services/pve-op/kod/policy.toml`. Kolejne wersje: ta sama komenda po merge'u.

## Kopia i aktualizacje

- Kopia: CT 103 jest w nocnym `vzdump` (`all=1`). Plik wyniku odtwarza się sam przy następnym uruchomieniu.
- Aktualizacje: system CT 103 przez `unattended-upgrades`; skrypt używa tylko biblioteki standardowej Pythona, nowe wersje wchodzą przez `ssh pve-op deploy smoke`.

## Inwentaryzacja obrazów Docker w CT 101 (faza 1, 2026-11-06)

| Stos (`/opt/…`, repo `deploy/…`) | Obraz | Było | Przypięte (HOM-41) |
|---|---|---|---|
| `immich` | `ghcr.io/immich-app/immich-server` | `v3` (pływający) | `v3.3.5@sha256:485d546a…` |
| `immich` | `ghcr.io/immich-app/immich-machine-learning` | `v3` (pływający) | `v3.3.5@sha256:5b28c935…` |
| `immich` | `ghcr.io/immich-app/postgres` | `14-vectorchord0.4.3-pgvectors0.2.0@sha256:…` | bez zmian (już przypięty) |
| `immich` | `valkey/valkey` | `9@sha256:…` | bez zmian (już przypięty) |
| `immich-power-tools` | `ghcr.io/immich-power-tools/immich-power-tools` | `0.25.0` | bez zmian |
| `vaultwarden` | `vaultwarden/server` | `latest` (pływający) | `1.37.4@sha256:efb3cde9…` |
| `vaultwarden` | `tailscale/tailscale` | `latest` (pływający) | `v1.104.2@sha256:b11583ad…` |
| `homepage` | `ghcr.io/gethomepage/homepage` | `v2.7.0` | bez zmian |
| `homepage` | `python` (hoststats) | `3.13.16-alpine3.24` | bez zmian |
| `homepage` | `getwud/wud` | — (nowy, HOM-42) | `9.7.0@sha256:609f285f…` |
| `homepage` | `tecnativa/docker-socket-proxy` | — (nowy, HOM-42) | `v0.5.0@sha256:1f5038b5…` |

Przypięte wersje są **dokładnie tymi, które działały** (porównane po `sha256` obrazu uruchomionych kontenerów). **Wdrożone 2026-11-07 ok. 01:05** przez agenta (`pct push` z `pve`): Docker Compose odtworzył `immich_server`, `immich_machine_learning` i oba kontenery Vaultwardena; identyfikatory obrazów przed i po są identyczne, wszystkie kontenery `healthy`, Immich i Vaultwarden (`/alive`, Tailscale serve) odpowiadają. Kopie poprzednich plików: `/opt/<stos>/docker-compose.yml.bak-hom41` w CT 101.

### Do poprawy (stan z fazy 1)

- [x] `/opt/immich/.env` (zawiera `DB_PASSWORD`) — uprawnienia zmienione z `644` na `600` (2026-11-07).
- [x] Pliki w `/opt/immich*` i `/opt/vaultwarden` należą do roota — agent wdraża je przez `pve` (`pct push` / `pct exec`) przy włączonym dostępie (claude-gate). Katalogów danych (`postgres`, `vw-data`, `ts-state`) nie ruszamy. Od HOM-321 `/opt/immich` wdraża `ssh pve-op app-deploy immich` (po jednorazowym `chown` katalogu na uid 1000, [`.ai/modules/immich/kod/README.md`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/immich/kod/README.md)); `.env` i `postgres/` zostają roota. Zapis o Vaultwarden jest historyczny: od [HOM-370](https://linear.app/pawel-linkshell-homelab/issue/HOM-370) działa w CT 109 i wdraża go ręcznie właściciel (zob. [Wycofanie po nieudanym smoke](#wycofanie-po-nieudanym-smoke)).

## Faza 4: Renovate i wdrażanie obrazów

[HOM-44](https://linear.app/pawel-linkshell-homelab/issue/HOM-44). Renovate (aplikacja GitHub) czyta obrazy z `deploy/*/docker-compose.yml` i otwiera PR z nową wersją. Konfiguracja: [`renovate.json`](https://github.com/pawellinkshell/homelab/blob/main/renovate.json).

| Ustawienie | Wartość |
|---|---|
| Zakres | Pliki compose w `deploy/` (menedżer `docker-compose`); dla obrazów budowanych lokalnie także `Dockerfile` (`dockerfile`: `.ai/modules/ezviz-proxy/kod`, `.ai/modules/beets/kod`, `.ai/modules/beets/kod/essentia`, `.ai/modules/poczta/kod`, `.ai/modules/paperless/kod/terminy`, `.ai/modules/pytania/kod`, w nich też wersja Claude Code przez menedżer `custom.regex`) i `requirements*.txt` (`pip_requirements`: pyezvizapi, essentia-tensorflow, shazamio) |
| Harmonogram | Sobota 06:00–13:59 (od HOM-213 dłużej, żeby po każdym merge'u zdążyć z rebase'em następnych). PR-y stosów z etykietą `automerge` powstają 06:00–08:59, żeby Jev zdążył przeczytać informacje o wydaniu ([HOM-302](https://linear.app/pawel-linkshell-homelab/issue/HOM-302)) |
| Przypinanie | Tag + `@sha256`. Obrazy bez skrótu (Homepage, Immich Power Tools, Python) dostaną go w pierwszym PR „Pin dependencies” |
| Grupy | Immich (serwer + ML, zawsze ta sama wersja), Vaultwarden (z Tailscale), proxy wizjera EZVIZ (obraz bazowy + pyezvizapi), Firefly III (z Data Importerem; tagi `version-X.Y.Z`) |
| Wersje główne | PR dopiero po zaznaczeniu w zgłoszeniu „Renovate: przegląd aktualizacji obrazów” (Dependency Dashboard) |
| Wyłączone | `ghcr.io/immich-app/postgres` i `valkey/valkey` — zmieniamy je tylko według informacji o wydaniu Immicha |
| Python (hoststats, konwerter i terminy Paperlessa, proxy wizjera, archiwum poczty, cron Firefly III, pytania do Claude'a, metryki stosów) | Tylko wydania 3.13.x |
| Gotenberg (Paperless) | Tylko 8.x: Paperless-ngx 3.4 woła API Gotenberga 8, a wersja 9 zmieniła trasy i pola. 13.11 Gotenberg 9.5 przeszedł smoke, ale psuł konwersję Office i e-maili; wycofany do 8.40 ([HOM-214](https://linear.app/pawel-linkshell-homelab/issue/HOM-214)). Regułę zdejmujemy, gdy Paperless ogłosi obsługę Gotenberga 9 |
| Merge | Od [HOM-1191](https://linear.app/pawel-linkshell-homelab/issue/HOM-1191) **scala wyłącznie merge-guard, o każdej porze** (Renovate ma `automerge: false`, bez `automergeSchedule`; wcześniej scalał sam w sobotę 10:00–13:59). Etykieta `automerge` zostaje: po niej renowacja pyta Jev o informacje o wydaniu. Dotyczy: poprawki, wersje pomocnicze, skróty i przypięcia obrazów w `docker-compose.yml` stosów z `[apps]` (homepage, navidrome, jellyfin, paperless, poczta, ezviz-proxy, glos, pytania, metryki, wiedza, wymiana ([HOM-459](https://linear.app/pawel-linkshell-homelab/issue/HOM-459)), firefly, spliit, filebrowser ([HOM-492](https://linear.app/pawel-linkshell-homelab/issue/HOM-492)), wud-krytyczne w CT 109 ([HOM-1217](https://linear.app/pawel-linkshell-homelab/issue/HOM-1217)); Speech-to-Phrase tylko 1.4.x; bramka w CT 108 od HOM-309 łączy właściciel), wydanie co najmniej 3 dni po publikacji (`minimumReleaseAge` jest teraz globalny, status `renovate/stability-days` na każdym PR-ze; [HOM-213](https://linear.app/pawel-linkshell-homelab/issue/HOM-213)); skrót obrazu nie ma daty wydania, więc go to nie wstrzymuje, [HOM-470](https://linear.app/pawel-linkshell-homelab/issue/HOM-470)), zielony status `jev/informacje-o-wydaniu` ([HOM-302](https://linear.app/pawel-linkshell-homelab/issue/HOM-302), niżej). Reszta (wersje główne, Immich, Pocket ID, Vaultwarden, tailnet, zdrowie, beets, `Dockerfile`, `requirements*.txt`) czekała na właściciela; od [HOM-1185](https://linear.app/pawel-linkshell-homelab/issue/HOM-1185) scala ją merge-guard po zielonych bramach (niżej), właściciel tylko PR-y z plikiem klasy C. Od [HOM-1192](https://linear.app/pawel-linkshell-homelab/issue/HOM-1192) `renowacja` po aktualizacji Renovate wdraża tylko stosy automatyczne i tylko `docker-compose.yml` (także w partii ze scaleniem agenta). Przed każdym `app-deploy` robi `app-diff`. Beets, `tailnet`, zdrowie, zmiany `Dockerfile`/`requirements*.txt` (także poczty: jej aktualizacje samego `docker-compose.yml` wdraża automat) zostają ręczne (zakres wąski, decyzja właściciela z 08.12): beets przepisuje tagi i `library.db` bez kopii przed wdrożeniem, `tailnet` ma trasy Tailscale Serve, których `app-rollback` nie przywraca. Firefly, Paperless i Spliit też są ręczne: migrują bazę przy starcie, a odtworzenia ich zrzutu nikt jeszcze nie sprawdził ([HOM-1990](https://linear.app/pawel-linkshell-homelab/issue/HOM-1990)). Zdrowie zostaje ręczne: Grafana przy zmianie wersji migruje swoją bazę bez kopii przed wdrożeniem, a `app-rollback` przywraca tylko pliki compose. Pętla restartów `garmin-fetch-data`, gdy z CT 103 nie ma połączenia z `connect.garmin.com`, daje w teście działania ⚠️ i nie wycofuje wersji ([HOM-480](https://linear.app/pawel-linkshell-homelab/issue/HOM-480)). Immich, Pocket ID i Langfuse celowo nie wdrażają się same ([HOM-420](https://linear.app/pawel-linkshell-homelab/issue/HOM-420)): przy starcie migrują bazę (Postgres, SQLite, ClickHouse), a `app-rollback` przywraca tylko pliki compose, więc automatyczne wycofanie uruchomiłoby stary obraz na nowej bazie; awaria Pocket ID blokuje logowanie do wszystkich usług. Po scaleniu ich aktualizacji `renowacja` zakłada zadanie `czeka-na-właściciela` z prośbą „Dla właściciela”; agent wdraża je ręcznie w ustalonym czasie (Immich po zrzucie bazy, Pocket ID w nocy), a kontrola rozjazdu pokazuje je do czasu wdrożenia |
| Etykiety | `aktualizacje`, `renovate`; dodatkowo `immich`, `wersja-główna` |

Sprawdzenia PR (mapa adresów, Homepage, gitleaks) działają też na PR-ach Renovate. Nie dotyczą obrazów, więc powinny przechodzić. Scalanie czeka na ich zielony wynik (`platformAutomerge: false`, `automerge: false`: Renovate nie scala, robi to merge-guard). Od 3 grudnia 2026 `main` wymaga statusu `merge-guard`.

**Jeden mechanizm scalania ([HOM-1191](https://linear.app/pawel-linkshell-homelab/issue/HOM-1191)).** Gdyby scalały i Renovate (sobota), i merge-guard (zawsze), ten sam PR mógłby być scalany dwa razy, a Renovate scalałby też PR-y, które merge-guard zatrzymuje (konflikt, status Jev, brama). Dlatego Renovate tylko otwiera PR-y i je odświeża (rebase przy konflikcie), a scala merge-guard: o każdej porze, także PR z Dependency Dashboard poza sobotą. Nic nie zostaje bez scalenia: merge-guard bierze każdy otwarty PR autora Renovate, więc także te z etykietą `automerge` otwarte jeszcze przy starym ustawieniu. Wersje główne (Postgres, Redis) nadal powstają dopiero po zaznaczeniu w Dashboardzie; po zaznaczeniu scala je merge-guard, jak każdy PR klasy A/B.

**Scalanie przez merge-guard ([HOM-1185](https://linear.app/pawel-linkshell-homelab/issue/HOM-1185), decyzja właściciela 7.12.2026).** Otwarty PR Renovate, który przeszedł bramy, scala merge-guard w ciągu kilku minut, w tej samej kolejce co inne PR-y i najwyżej jeden na przebieg. Droga jest krótsza niż dla zwykłych PR-ów: bez recenzji modelu, bez ewaluacji i bez `Closes HOM-xx`. Warunki:

* PR nie jest szkicem, nie ma etykiety `hold` ani `wip`, nie ma konfliktu z `main`, nie dzieli głowy z innym otwartym PR-em;
* „Sprawdzenia PR” zielone, a najnowszy status każdego kontekstu głowy (`renovate/stability-days`, `jev/informacje-o-wydaniu` i inne poza samym `merge-guard`) to `success`; przy etykiecie `automerge` Jev musi już wystawić status;
* każdy plik ma klasę A lub B (`.ai/platform/engine/pr-flow/kod/klasy.json`); dla klasy B dalej działają kontrole K1–K3 `automerge` (sekrety, ścieżki zapisu agentów). PR z plikiem klasy C scala właściciel, tak samo PR wstrzymany przez Jev, który właściciel oznaczył „Ready for review” (niżej);
* wyłącznik `automerge` (plik `disabled`) i bezpiecznik `SHADOW_MODE=all` zatrzymują scalanie; pod bezpiecznikiem status `merge-guard` dalej pokazuje stan, a scala Renovate albo właściciel jak dotąd.

Status `merge-guard` pokazuje prawdziwy stan: `pending`, dopóki coś czeka (CI, `renovate/stability-days`, Jev, brama), `failure` przy czerwonym statusie, `success`, gdy merge-guard przekazuje głowę do scalenia. `automerge` scala squashem przypiętym do głowy (`--match-head-commit`). Sprawdzenie jednego PR-a bez scalania: `.ai/platform/engine/pr-flow/kod/automerge <numer> --check`.

### Jev czyta informacje o wydaniu przed merge'em ([HOM-302](https://linear.app/pawel-linkshell-homelab/issue/HOM-302))

Ten sam przebieg `renowacja.py` (niżej) zaczyna od otwartych PR-ów Renovate z etykietą `automerge`. Dla każdego nowego commita PR-a Jev ocenia informacje o wydaniu z opisu PR-a (`.ai/platform/services/smoke/kod/notatki.py`): czy wymagają ręcznej migracji, zmiany konfiguracji albo formatu danych. Długie informacje idą w częściach po 6000 znaków, liczy się najwyższy wynik.

| Wynik | Co się dzieje |
|---|---|
| poniżej 0.5 | status `jev/informacje-o-wydaniu` zielony, PR scala merge-guard (HOM-1185) |
| 0.5 lub więcej | status czerwony, PR staje się szkicem, komentarz z wynikiem i fragmentem. Ani Renovate, ani merge-guard nie scala PR-a z czerwonym statusem ani szkicu. Gdy CI się skończy, w Linear powstaje jedna prośba do właściciela ([HOM-2199](https://linear.app/pawel-linkshell-homelab/issue/HOM-2199), niżej) |
| błąd Jev, brak klucza, brak `jev.py` | jak wyżej (zasada: w razie wątpliwości PR zostaje dla właściciela). Kolejne przebiegi (do 6, potem tylko po wymianie pliku klucza) oceniają taki PR ponownie, bez nowego komentarza; gdy wynik spadnie poniżej 0.5, status robi się zielony, a PR wraca ze szkicu do „Ready for review”, chyba że wcześniej, na którymkolwiek commicie, Jev dał mu 0.5 lub więcej ([HOM-1563](https://linear.app/pawel-linkshell-homelab/issue/HOM-1563)) |

Prośba w Linear ([HOM-2199](https://linear.app/pawel-linkshell-homelab/issue/HOM-2199)): jedno zadanie na PR (klucz `renowacja-jev:<numer PR>`) z etykietą `czeka-na-właściciela`, stanem CI i wynikiem Jev z głowy PR-a. Przy czerwonym CI prosi tylko o decyzję, nie o scalenie. Nowe commity nie tworzą drugiej prośby, a późniejszy wynik poniżej 0.5 jej nie zdejmuje, bo PR nadal jest szkicem. Gdy PR zostanie scalony albo zamknięty, automat zdejmuje etykietę i zamyka zadanie (Done albo Canceled). Gdy Linear nie odpowiada albo odmawia, PR i tak jest wstrzymany, a prośbę ponawia każdy następny przebieg. Błąd Jev bez wyniku tej prośby nie tworzy. Dopiero gdy wyczerpie 6 prób, automat zakłada osobne zadanie o błędzie Jev ([HOM-2225](https://linear.app/pawel-linkshell-homelab/issue/HOM-2225), klucz `renowacja-jev-blad:<numer PR>:<commit>`), jedno na PR także po nowych commitach. Zamyka je sam, gdy Jev oceni PR (poniżej 0.5 dopiero po zdjęciu szkicu, a po 6 nieudanych próbach zdjęcia prosi w tym samym zadaniu o kliknięcie „Ready for review”; od 0.5 zastępuje je zwykła prośba) albo gdy PR zostanie scalony lub zamknięty.

Tę samą prośbę (ten sam klucz, więc jedna na PR, i to samo zamykanie) dostaje każdy inny otwarty PR Renovate, którego status `merge-guard` na głowie mówi, że czeka na właściciela: scalenie klasy C, pytanie po dwóch nieudanych scaleniach albo wyczerpany limit rund ([HOM-2221](https://linear.app/pawel-linkshell-homelab/issue/HOM-2221)). Prośba podaje stan CI, wynik Jev i treść statusu. PR bez etykiety `automerge` (klasa C) `renowacja` ocenia tym samym wywołaniem Jev, raz na commit, bez statusu, etykiety i szkicu; gdy Jev nie odpowie, prosi o decyzję, nie o scalenie; samej przyczyny odmowy GitHuba status nie zawiera, jest w logu merge-guard. Poza klasą C prosi o nowy commit (pole „rebase/retry” w opisie PR-a) albo zamknięcie, a scalenia nie ponawia.

Właściciel przy wstrzymanym PR-ze: czyta informacje o wydaniu, klika „Ready for review” i scala (albo zamyka PR). Po „Ready for review” merge-guard traktuje taki PR jak klasę C (HOM-1185): czerwony status Jev go nie zatrzymuje, wymagany status `merge-guard` dostaje `success` „czeka na scalenie przez właściciela” (gdy reszta bram jest zielona), a scala tylko właściciel. Pomiar i próg: [.ai/platform/engine/jev/kod/README.md](../../../engine/jev/kod/README.md#renovate-informacje-o-wydaniu-hom-302). Sprawdzenie jednego PR-a: `python3 .ai/platform/services/smoke/kod/notatki.py <numer>`.

Ograniczenie: gdy `homelab-renowacja` nie działa, PR z etykietą `automerge` nie dostaje statusu `jev/informacje-o-wydaniu`, a merge-guard go wstrzymuje (czeka na status), więc nic nie scala się bez oceny Jev.

### Automatyczne wdrożenie po merge'u ([HOM-213](https://linear.app/pawel-linkshell-homelab/issue/HOM-213), [HOM-582](https://linear.app/pawel-linkshell-homelab/issue/HOM-582))

`homelab-renowacja.timer` w CT 103 (komponent [`.ai/platform/services/smoke/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/smoke/kod)) co 30 min, o :20 i :50, uruchamia `renowacja.py`:

1. Nic nie robi w oknie backupu: 01:30–05:00 (backup trwa 01:55–05:00, a wdrożenie do 20 min). Przed każdym stosem sprawdza zegar jeszcze raz: nie zaczyna wdrożenia później niż 95 min przed tym oknem (dłużej niż limit `wdroz.py`) ani po 25 min przebiegu. Pozostałe stosy czekają na następny przebieg.
2. Szuka na `main` nowych commitów: od `renovate[bot]` (niezależnie od tego, kto je scalił; wersja główna po zgodzie w Dependency Dashboard i merge'u właściciela idzie tą samą drogą) i od HOM-582 także wszystkich innych scaleń (automerge agenta, merge właściciela).
3. Każdy zmieniony stos z `[apps]` wdraża raz, przez `wdroz.py` (wdrożenie, smoke, zdrowie kontenerów, dla Paperlessa konwersja w Gotenbergu; przy ❌ `app-rollback`). Po scaleniu innym niż Renovate wdraża też komponenty hosta z `[deploy]` w `pve-op` (`bramka`, `claude`, `lab`, `pr-flow`, `smoke`, `tokens` i inne: `deploy-diff`, `deploy`, smoke, przy ❌ `deploy-rollback`), po stosach, a `smoke` (sam automat) na końcu. Katalogi bez potoku (`pve-op`, `claude-gate`, `claude-code`) pomija bez komentarza.
4. Po wdrożeniach jednego przebiegu pyta `ssh pve-op drift json`. Wynik pisze pod każdym PR-em tego stosu: ✅ z wynikiem testów, gdy kontrola dryfu widzi stan `ok`; ⚠️, gdy dryf widzi inny stan albo nie odpowiada; ❌ przy nieudanym teście. Etykieta PR-a: `do-wdrożenia` → `wdrożone` (test bez ❌ i dryf `ok`) albo `wycofane` (test ❌, `app-rollback` lub `deploy-rollback` przywrócił poprzednią wersję). Etykieta jest jedna na PR, po wszystkich jego katalogach z przebiegu: `wycofane`, gdy choć jeden wycofano; `wdrożone`, gdy wszystkie wdrożono i dryf każdego to `ok`; inaczej zostaje `do-wdrożenia`. PR zmieniający tylko katalogi bez potoku (`pve-op`, `claude-gate`) zostaje z `do-wdrożenia`: te instaluje właściciel.
5. Przy ❌ zakłada zadanie w Linear z etykietą `czeka-na-właściciela` i prośbą „Dla właściciela”. Po aktualizacji Renovate otwiera też PR cofający wersję w repo (scala właściciel, bo zmienia `docker-compose.yml`); po innym scaleniu PR cofający przygotowuje agent. Gdy samo `app-rollback` się nie uda, PR-a cofającego nie ma, a prośba mówi, że stos w CT 101 działa na nowej wersji. Gdy nowa wersja mogła już zmienić bazę (Firefly, Paperless, Spliit, Jellyfin, Navidrome i webmail poczty, punkt o HOM-1990 niżej), prośbę zakłada sam `wdroz.py`: `renowacja` nie dodaje drugiej, nie otwiera PR-a cofającego i wstrzymuje stos na tym zadaniu ([HOM-2059](https://linear.app/pawel-linkshell-homelab/issue/HOM-2059)). Kolejne aktualizacje tego stosu nie są wdrażane, dopóki zadanie nie jest zamknięte. `wud-krytyczne` działa w CT 109, nie w CT 101 ([HOM-1217](https://linear.app/pawel-linkshell-homelab/issue/HOM-1217)): cofnięcie ręczne to `ssh pve-op app-rollback wud-krytyczne`, a sprawdzenie `python3 .ai/platform/services/smoke/kod/smoke.py wud-krytyczne`. WUD nie ma bazy do migracji (`wud-store` odbudowuje się sam), więc samo przywrócenie plików compose wystarcza. Wstrzymanie znika po scaleniu PR-a cofającego i zamknięciu zadania. Gdy Linear nie odpowiada, stos i tak jest wstrzymany (w `stan.json` jako `brak-zadania`). Agent zakłada wtedy zadanie ręcznie i wpisuje jego numer do `stan.json`.
6. Jedno rozgałęzienie (`tryb()` w `renowacja.py`, [HOM-1192](https://linear.app/pawel-linkshell-homelab/issue/HOM-1192)): po aktualizacji Renovate wdrażane są tylko stosy automatyczne, i tylko gdy zmienił się sam `docker-compose.yml` (zmiana `Dockerfile` lub `requirements*.txt` dostaje komentarz z powodem i zadanie dla agenta, punkt 8). Stosy ręczne (Immich, Pocket ID, Langfuse, zdrowie, beets, Firefly, Paperless, Spliit: migracja bazy lub brak kopii przed wdrożeniem) po aktualizacji Renovate dostają zadanie w Linear z etykietą `czeka-na-właściciela` i prośbą „Dla właściciela” oraz komentarz pod PR-em z powodem i linkiem do zadania; gdy Linear nie odpowiada, stos czeka do 6 przebiegów, potem komentarz mówi, że zadania nie ma. Prośba o `zdrowie` podaje polecenia kopii katalogu `grafana-dane` przed wdrożeniem i jej przywrócenia ([HOM-1613](https://linear.app/pawel-linkshell-homelab/issue/HOM-1613)); prośby nie ma, gdy działająca Grafana ma już obraz `grafana/grafana` z `main` ([HOM-1625](https://linear.app/pawel-linkshell-homelab/issue/HOM-1625)): wtedy `renowacja` wdraża `zdrowie` jak stos automatyczny, a `wdroz.py` sprawdza obraz Grafany w commicie z `app-diff` i instaluje dokładnie ten commit (`app-deploy zdrowie <commit>`), więc nowsza Grafana z późniejszego `main` nie wejdzie bez kopii. Każdy przebieg sprawdza też otwarte prośby o wdrożenie ręczne: gdy kontrola dryfu pokazuje, że stos jest już zgodny z `main`, `renowacja` dopisuje to do zadania i zdejmuje `czeka-na-właściciela`. Po scaleniu innym niż Renovate stos ręczny dostaje tylko komentarz „wdrożenie ręczne” (wdraża agent, który scalił). Katalogi bez potoku `app-deploy` (stos spoza `[apps]`, np. Vaultwarden, albo komponent zmieniony tylko przez Renovate) dostają komentarz z powodem. Lista stosów: tryb `deploy.mode` w `module.yaml` (generowany `.ai/platform/services/smoke/kod/moduly.json`) i zbiory w `.ai/platform/services/smoke/kod/renowacja.py`.
7. Gdy `pve-op` jest zajęty albo odmawia, stos czeka na następny przebieg. Po 6 takich przebiegach zakłada zadanie dla agenta; gdy Linear wtedy nie odpowiada, stos zostaje w kolejce i następny przebieg próbuje znowu. Stos, którego nie ma już w `main`, wypada z kolejki z komentarzem pod PR-em, bez wdrożenia i bez zadania ([HOM-2203](https://linear.app/pawel-linkshell-homelab/issue/HOM-2203)); gdy drzewa `main` nie da się odczytać w całości, kolejka zostaje bez zmian.
8. Partia mieszana ([HOM-1256](https://linear.app/pawel-linkshell-homelab/issue/HOM-1256)): gdy w jednym przebiegu stos ma aktualizację Renovate i inne scalenie, a nie został wdrożony (zmiana poza `docker-compose.yml` albo `wdroz.py` zakończył się kodem 6), komentarz pod PR-em dostaje też link do zadania dla agenta (te same etykiety co po 6 przebiegach). Tak samo partia tylko z Renovate, która w stosie automatycznym zmienia pliki poza `docker-compose.yml`, np. `Dockerfile` poczty lub pytań ([HOM-1524](https://linear.app/pawel-linkshell-homelab/issue/HOM-1524)): agent wdraża ją ręcznie. Gdy Linear nie odpowiada, partia czeka do 6 przebiegów, potem komentarz mówi, że zadania nie ma.
9. Gdy `wdroz.py` nie skończy się w 5400 s, `renowacja` go przerywa ([HOM-1241](https://linear.app/pawel-linkshell-homelab/issue/HOM-1241)): stan stosu jest nieznany, więc stos zostaje wstrzymany jak po ❌, a zadanie dla właściciela każe sprawdzić `ssh pve-op recent 10`. Tak samo, gdy `app-deploy`, `deploy` albo wycofanie nie odpowie w limicie SSH ([HOM-1265](https://linear.app/pawel-linkshell-homelab/issue/HOM-1265)): `wdroz.py` kończy się kodem 1 z dopiskiem „stan nieznany po limicie SSH”, bez wycofania i bez ponowień. Limit 5400 s to tylko zabezpieczenie: `wdroz.py` ma własny budżet 5100 s (punkt 5 w „Wycofanie po nieudanym smoke”).

Stan (ostatni sprawdzony commit, stosy czekające i wstrzymane): `/var/lib/homelab-renowacja/stan.json` w CT 103. Podgląd bez zmian: `python3 .ai/platform/services/smoke/kod/renowacja.py --sucho`. Log: `ssh pve-op logs 103 homelab-renowacja.service --since 1d`.

### Procedura wdrożenia (agent)

Dotyczy stosów, których nie wdraża `renowacja` (punkt 6 wyżej). Po merge'u PR-a Renovate właściciel włącza dostęp do `pve` (claude-gate). Nigdy w oknie backupu 01:55–05:00. `<stos>` to katalog w `deploy/` i `/opt/` w CT 101, `<pr>` to numer PR-a.

1. **Przed zmianą** — przeczytać informacje o wydaniu z opisu PR-a (szczególnie Immich: „breaking changes”). Zapisać identyfikatory obrazów: `pct exec 101 -- docker compose -f /opt/<stos>/docker-compose.yml images`.
2. **Zabezpieczenie** (CT 101 nie ma migawek):
    - `cp /opt/<stos>/docker-compose.yml /opt/<stos>/docker-compose.yml.bak-pr<pr>`;
    - tylko Immich: zrzut bazy `docker exec immich_postgres sh -c 'pg_dumpall -U "$POSTGRES_USER"' | gzip > /opt/immich/pre-pr<pr>.sql.gz` (plik `600`).
3. **Wdrożenie** — plik z `main` przez `pct push 101 … /opt/<stos>/docker-compose.yml`, potem w CT 101 `docker compose pull` i `docker compose up -d`. Proxy wizjera (`ezviz-proxy`), beets z essentia i pytania do Claude'a (`pytania`, [HOM-315](https://linear.app/pawel-linkshell-homelab/issue/HOM-315)) mają obraz budowany lokalnie, ale `ssh pve-op app-deploy <stos>` sam je przebudowuje (klucz `build` w `manifest.json`), więc ten ręczny krok ich nie dotyczy. Archiwum poczty (`/opt/poczta`) i terminy Paperlessa (`/opt/paperless/terminy`, `docker compose build --pull terminy`) mają obraz budowany lokalnie: skopiować też `Dockerfile`, potem `docker compose build --pull && docker compose up -d`.
4. **Kontrola** — `docker compose ps` (wszystko `running`/`healthy`), odpowiedź HTTP usługi (Immich `/api/server/ping`, Vaultwarden `/alive`, Homepage `:3000`), wiersz usługi w kafelku „Aplikacje” pokazuje „✅ aktualne”.
5. **Gdy coś nie działa** — stosy z `app-deploy` wycofuje skrypt `wdroz.py` ([niżej](#wycofanie-po-nieudanym-smoke)). Pozostałe: przywrócić `docker-compose.yml.bak-pr<pr>` i `docker compose up -d` (poprzedni obraz jest lokalnie). Immich po migracji schematu: najpierw odtworzyć bazę ze zrzutu, potem stary obraz. Następnie PR z cofnięciem wersji w repo i komentarz w zgłoszeniu.
6. **Sprzątanie po 7 dniach** — usunąć `*.bak-pr<pr>`, zrzut bazy i poprzedni obraz (`docker image rm <id>`).

Wynik wdrożenia agent zapisuje komentarzem pod PR-em Renovate.

### Testy działania usług ([HOM-174](https://linear.app/pawel-linkshell-homelab/issue/HOM-174), [HOM-194](https://linear.app/pawel-linkshell-homelab/issue/HOM-194))

Po aktualizacji obrazu albo zmianie stosu agent sprawdza, czy usługa naprawdę działa. Sam port to za mało: sprawdzamy znane zdjęcie, wyszukiwanie dokumentu, nazwę `.home` w DNS.

```bash
python3 .ai/platform/services/smoke/kod/smoke.py            # wszystkie stosy
python3 .ai/platform/services/smoke/kod/smoke.py immich     # jeden stos
python3 .ai/platform/services/smoke/kod/smoke.py --list     # stosy i testy
```

Każdy test kończy się wynikiem ✅, ❌, ⏭️ albo ⚠️. ⏭️ oznacza, że brakuje tokenu tylko do odczytu albo znanego obiektu. Cztery testy `bramka` na porcie `:8206` (ha-admin i webhook HA) działają tylko z CT 103: gdzie indziej dają ⏭️, bo zapora CT 104 odrzuca ten port ([HOM-354](https://linear.app/pawel-linkshell-homelab/issue/HOM-354), [HOM-1939](https://linear.app/pawel-linkshell-homelab/issue/HOM-1939)); w CT 103 odmowa połączenia to nadal ❌. ⚠️ to stan całego hosta, a nie testowanego stosu (pamięć i dysk CT 101 ≥ 85 %): widać go w wyniku i na kafelku, ale nie jest ❌, więc niczego nie wycofuje ([HOM-551](https://linear.app/pawel-linkshell-homelab/issue/HOM-551)). Kod wyjścia 0 oznacza brak ❌, a 1 co najmniej jeden ❌. Skrypt niczego nie zapisuje w usługach.

| Stos | Co sprawdza |
|---|---|
| AdGuard | `immich.home` → `192.168.51.12`; domena zewnętrzna; `pve.home` tak samo w AdGuardzie i w routerze (HOM-38). Każde zapytanie DNS idzie najwyżej 2 razy po 2,5 s: AdGuard po cichu odrzuca zapytania ponad ok. 20/s od jednego klienta ([HOM-1069](https://linear.app/pawel-linkshell-homelab/issue/HOM-1069)) |
| Homepage | strona panelu; podsumowanie `hoststats` |
| Immich | ping serwera; miniatura i oryginał znanego zdjęcia (przez bramkę `:8201`) |
| Paperless | API; wyszukanie znanego dokumentu (przez bramkę `:8202`); serwer MCP: zdrowie i `401` bez tokenu (HOM-165) |
| Firefly III | formularz logowania; API odpowiada 401 JSON bez tokenu |
| Poczta | webmail Roundcube; IMAP: `doveadm mailbox list` w kontenerze Dovecota przez `ssh docker-op sonda poczta` (port Dovecota nie wychodzi z sieci Dockera) |
| Jellyfin, Navidrome, Spliit, FileBrowser, Home Assistant | punkt zdrowia usługi |

**Przez bramkę podglądu ([HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)).** Testy aplikacji idą przez [bramkę podglądu](../../../engine/bramka/kod/README.md#bramka-podglądu-dla-agentów): punkty zdrowia przez port `8200` (`/zdrowie/<usługa>`, bez danych logowania), odczyt danych Immicha i Paperlessa przez porty `8201` i `8202` z tokenem agenta (`~/.config/homelab/bramka-token`). Osobnych tokenów smoke już nie ma. Bezpośrednio, poza bramką, idą tylko DNS (AdGuard, router), testy logowania i testy rodzaju `http` albo `wyoming` (serwer MCP Paperlessa `8130`, Langfuse `3000`, głos). Tak samo będzie po włączeniu [zapory dla agentów](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/zapora-agentow/kod/README.md).

Znane obiekty (identyfikator zdjęcia, fraza do wyszukania) agent wpisuje w `module.yaml` modułu (`smoke.known`, [HOM-1027](https://linear.app/pawel-linkshell-homelab/issue/HOM-1027)). Są to dane jawne, bez sekretów. Stos jeszcze niewdrożony wpisuje się w `.ai/platform/services/smoke/kod/smoke.json` pod `"wylaczone"` z powodem: jego testy dają ⏭️, nie ❌. Znany, zaparkowany błąd pojedynczego testu wpisuje się pod `"oczekiwane"` (stos → test → powód): jego ❌ pokazuje się jako ⏭️ (teraz `przegladarka` → `immich strona`, HOM-256).

### Wycofanie po nieudanym smoke

Stosy z listy `[apps]` i komponenty hosta z listy `[deploy]` agent wdraża jednym skryptem, a nie gołym `app-deploy` czy `deploy` ([HOM-581](https://linear.app/pawel-linkshell-homelab/issue/HOM-581)):

```bash
python3 .ai/platform/services/smoke/kod/wdroz.py homepage
```

1. `ssh pve-op app-deploy <stos>` (pliki z `main`, `up -d`, stan kontenerów).
2. Gdy pliki się zmieniły: smoke tego stosu, do 3 prób co 30 s (kontenery potrzebują chwili po `up -d`). Każda próba sprawdza też kontenery stosu przez `ssh docker` (❌ przy `unhealthy`, wciąż `health: starting` albo zatrzymanym kontenerze). Paperless dodatkowo konwertuje w Gotenbergu stronę HTML i plik tekstowy klientem samego Paperlessa (`.ai/modules/paperless/kod/paperless_probe.py`, uruchamia ją `ct101-op sonda paperless` w CT 101, [HOM-213](https://linear.app/pawel-linkshell-homelab/issue/HOM-213)). To lekcja z [HOM-214](https://linear.app/pawel-linkshell-homelab/issue/HOM-214): Gotenberg 9 działał, ale Paperless nie umiał z nim rozmawiać, a zwykły smoke tego nie widział. Bez dostępu `ssh docker` te testy dają ⏭️. Każda próba uruchamia też testy e2e tego stosu w przeglądarce agentów (`e2e.py --stos <stos>`, [HOM-561](https://linear.app/pawel-linkshell-homelab/issue/HOM-561)): strona się otwiera, pokazuje oczekiwany element, konsola nie ma błędów, a żadne zapytanie do tej samej usługi nie kończy się błędem ani odpowiedzią 5xx. Dziś mają je Immich, Paperless, `homepage` (panel) i `bramka`; pozostałe stosy czekają na porty w bramce albo nie mają strony WWW (lista z powodami: `BEZ_E2E` w `e2e.py`). Gdy przeglądarka nie odpowiada, wynik to ⏭️, bez wycofania.
3. ❌ w smoke albo w e2e albo komunikat `files installed, then …` z `app-deploy` (kontener nie wstał): `ssh pve-op app-rollback <stos>`, potem smoke jeszcze raz. Kod wyjścia 1, agent opisuje błąd w zgłoszeniu.
   Wyjątek ([HOM-1990](https://linear.app/pawel-linkshell-homelab/issue/HOM-1990)): Firefly, Paperless i Spliit, a od [HOM-2156](https://linear.app/pawel-linkshell-homelab/issue/HOM-2156) także Jellyfin, Navidrome i webmail poczty (SQLite) przy nowym obrazie usługi, która migruje bazę (`deploy.migrates` w `module.yaml`). Przed `app-deploy` skrypt robi [zrzut bazy i plików](../../nightly-backup/kod/README.md#zrzut-przed-wdrozeniem); bez udanego zrzutu nie wdraża (kod 5). Po takim wdrożeniu ❌ ani nieznany wynik niczego nie cofa: stos zostaje, jak jest, a w Linear powstaje prośba „Dla właściciela” (gdy Linear nie odpowiada, skrypt ją wypisuje). Zmiana samych skryptów wdraża się i wycofuje jak dotąd. Gołe `ssh pve-op app-deploy` pomija zrzut, więc dla tych stosów go nie używamy (wyjątek: odtworzenie). Z `WDROZ_SSH_HOST=docker-op` (renowacja) zrzut robi `ct101-op zrzut`; gdy CT 101 ma inną listę baz niż kontrakt albo starszy `ct101-op`, kod jest też 5 i potrzebne jest `ssh pve-op deploy docker`.
4. Nic nie wdrożono, a smoke ma ❌: stos był zepsuty już wcześniej. Skrypt niczego nie wycofuje.
5. Jeden budżet czasu na całe uruchomienie: 5100 s, mniej niż limit `renowacja` ([HOM-1241](https://linear.app/pawel-linkshell-homelab/issue/HOM-1241)). `app-deploy` albo `deploy` startuje tylko, gdy zostaje mu pełny limit SSH oraz czas na smoke, wycofanie i smoke po wycofaniu; inaczej skrypt kończy się kodem 124 bez wdrożenia, a stos czeka na następny przebieg. Jeden przebieg testów trwający ponad 600 s jest przerywany i liczy się jako ❌ ([HOM-1265](https://linear.app/pawel-linkshell-homelab/issue/HOM-1265)). Ponowienia smoke kończą się wcześniej, żeby wycofanie zawsze miało swój czas: ten sam pełny limit SSH co wdrożenie (1800 s: przebudowa obrazu, `up -d`, sprawdzenie stanu).
6. Każde uruchomienie (poza trybem cienia) zapisuje w dzienniku zdarzeń jedno zdarzenie `deployments.smoke.finished`: stos, rodzaj, commit, czy wdrożono, wynik, nieudane testy, czy wycofano i wynik smoke po wycofaniu. Podgląd: `.ai/platform/engine/ledger/kod/zdarzenie historia <stos>`.

Komponent hosta (np. `python3 .ai/platform/services/smoke/kod/wdroz.py bramka`) przechodzi ten sam potok: `ssh pve-op deploy-diff` (nic do zrobienia → bez wdrożenia), `ssh pve-op deploy`, smoke komponentu, gdy ma testy w `smoke.py` (dziś bramka; reszta polega na sprawdzeniu `is-active` jednostek przez `deploy`), a przy ❌ `ssh pve-op deploy-rollback <komponent>` ([szczegóły](../../../services/pve-op/kod/README.md#wycofanie-deploy-rollback)) i smoke jeszcze raz. Komponent nie ma testu kontenerów.

`app-rollback` przywraca pliki ostatniego `app-deploy` tego stosu ([szczegóły](../../../services/pve-op/kod/README.md#wycofanie-app-rollback)). Działa do 24 h po wdrożeniu i tylko wtedy, gdy nikt w tym czasie nie zmienił wdrożonych plików. Obraz Dockera wraca razem z `docker-compose.yml`, bo poprzedni obraz zostaje lokalnie. Obraz budowany lokalnie (klucz `build` w `manifest.json`) nie wraca: wycofanie buduje go od nowa z przywróconych plików; powrót do poprzedniego obrazu opisują README stosów [`ezviz-proxy`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/ezviz-proxy/kod/README.md) i [`pytania`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/pytania/kod/README.md). Stos bez testu smoke (`ezviz-proxy`) ma tylko test kontenerów: dzwonek sprawdza się w Home Assistant.

Firefly, Spliit, zdrowie, beets i FileBrowser są w `[apps]` od [HOM-417](https://linear.app/pawel-linkshell-homelab/issue/HOM-417): wdraża je i wycofuje `wdroz.py`, a obrazy budowane lokalnie (`zbieracz`, `beets`, `essentia`, `terminy`) buduje `app-deploy` po zmianie ich plików. Vaultwarden zostaje wdrażany ręcznie przez właściciela i wycofuje się go jak dotąd: plik `.bak-pr<pr>` i `docker compose up -d`.

**Kafelek „Testy działania”** (Homepage → Infrastruktura → Kontrola). `homelab-smoke.timer` w CT 103 co 30 min uruchamia smoke wszystkich stosów i zapisuje podsumowanie `/var/lib/claude-usage/smoke.json` ([`.ai/platform/services/smoke/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/smoke/kod)). Plik wystawia ten sam serwer co kafelek limitów Claude: [http://192.168.51.15:8770/smoke.json](http://192.168.51.15:8770/smoke.json). Kafelek pokazuje stan (OK / ostrzeżenie: … / błędy), liczby ✅ ❌ ⏭️ (i ⚠️, gdy są), nazwy nieudanych testów, pominięte stosy i godzinę. Pełna lista testów jest w polu `testy` tego pliku. Wdrożenie i aktualizacja komponentu: `ssh pve-op deploy smoke`.


### Kontrola rozjazdu wdrożeń z main ([HOM-313](https://linear.app/pawel-linkshell-homelab/issue/HOM-313))

Po scaleniu PR zmiana trafia na host dopiero po `pve-op deploy` albo `app-deploy`. Żeby nic nie leżało niewdrożone niezauważone (15.11 cztery komponenty odstawały od `main`, m.in. `glances`, przez co kafelki CPU i RAM pokazywały „Błąd API”), raz na dobę działa kontrola:

- `ssh pve-op drift` (tylko odczyt, jedno wywołanie, nie wlicza się do limitu zmian) porównuje wszystkie komponenty z listy `[deploy]` i stosy z `[apps]` z `origin/main`, a od [HOM-420](https://linear.app/pawel-linkshell-homelab/issue/HOM-420) także pliki `claude-gate` na `pve` (instaluje je właściciel, więc zadanie z kontroli zawiera prośbę „Dla właściciela”; kopii `claude-gate-check` na ASUS kontrola nie widzi). Dla każdego rozjechanego podaje pliki i datę **najstarszej niewdrożonej zmiany** (commit zaraz po wersji, która leży na hoście). Wersja `drift json` zwraca to samo jako JSON. Kontrola nie działa w oknie backupu 01:55–04:47.
- `homelab-drift.timer` w CT 103 (codziennie 09:40, [`.ai/platform/services/smoke/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/smoke/kod)) wywołuje `drift json` i zapisuje `/var/lib/claude-usage/drift.json`. Gdy `pve-op` jest zajęty inną operacją, ponawia po minucie (do 4 razy).
- Kafelek **„Zgodność wdrożeń”** (Homepage → Infrastruktura → Kontrola): „wszystko zgodne z main” albo lista komponentów z datą najstarszej niewdrożonej zmiany.
- Rozjazd dłuższy niż 24 h zakłada jedno zadanie w Linear dla agentów (etykiety Bug, Obszar/lenovo-pve); dopóki jest otwarte i wymienia każdy z tych komponentów, nowe nie powstaje (nowy komponent w rozjeździe zakłada nowe zadanie, [HOM-1342](https://linear.app/pawel-linkshell-homelab/issue/HOM-1342)). Nadzorca wdraża (`ssh pve-op deploy <komponent>`, `wdroz.py <stos>`) i zamyka zadanie. Kontrola **niczego nie wdraża sama**.
- Zmiana zamierzenie niewdrożona (np. klasa C czeka na właściciela) zostaje na liście do czasu wdrożenia; zapisz to w zadaniu.

Ręcznie: `ssh pve-op drift` (czytelna lista), `python3 /usr/local/lib/homelab-smoke/drift.py --sucho` w CT 103 (bez zapisu i zadania).
