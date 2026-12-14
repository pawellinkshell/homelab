# Aktualizacje

> **Stan:** 7 listopada 2026 r. Projekt w Linear: [Automatyczne aktualizacje](https://linear.app/pawel-linkshell-homelab/project/automatyczne-aktualizacje-5c91e169215f) (fazy HOM-41…HOM-45).

## Model według ryzyka

| Warstwa | Sposób | Automatyzacja |
|---|---|---|
| Poprawki bezpieczeństwa Debiana w kontenerach LXC (CT 101, 102, 103) | `unattended-upgrades`, tylko repozytorium security — [faza 3](#faza-3-unattended-upgrades-w-kontenerach-lxc) | W pełni automatycznie, w nocy |
| Obrazy Docker w CT 101 | Renovate otwiera PR z nową wersją; merge-guard scala go po zielonych bramach (klasa C: właściciel); renowacja wdraża — [faza 4](#faza-4-renovate-i-wdrażanie-obrazów) | Scalenie i wdrożenie automatyczne |
| Hosty PVE i PBS (Lenovo, ASUS) | Raport oczekujących pakietów; aktualizacja w oknie serwisowym **sobota 10:00** — [faza 5](#faza-5-okno-serwisowe-hostów-pve-i-pbs) | Tylko powiadomienie; agent wykonuje po włączeniu dostępu ([claude-gate](https://github.com/pawellinkshell/homelab/tree/main/deploy/claude-gate)) |
| Home Assistant OS (VM 100), AdGuard Home (CT 102) | Własne aktualizatory (HA robi kopię przed aktualizacją) | Ręcznie, z powiadomieniem na Homepage |
| Claude Code (CT 103) | Aktualizuje się sam | Automatycznie |

**Widoczność (faza 2, działa od 2026-11-07):** kafelki „Systemy” i „Aplikacje” na Homepage (strona Kopie i aktualizacje) — wiersz dla każdego hosta, CT i aplikacji. Właściciel ma się dowiadywać o aktualizacji od razu z Homepage. Opis niżej w sekcji [Faza 2](#faza-2-sekcja-aktualizacje-na-homepage).

### Zasady wspólne

1. **Zabezpieczenie przed każdą zmianą:**
    - CT 102, CT 103, VM 100: migawka `pct snapshot` / `qm snapshot` na `local-lvm` (sekundy); powrót `pct rollback`; migawki starsze niż 7 dni są usuwane.
    - **CT 101 nie obsługuje migawek** — ma bind mount Cruciala (`mp0: /mnt/crucial`), PVE odpowiada „snapshot feature is not available” (sprawdzone 2026-11-07). Zamiast migawki: kopia plików compose (`*.bak-<zadanie>`), poprzedni obraz zostaje lokalnie (powrót bez pobierania), a przed aktualizacją Immicha zrzut bazy (`pg_dump`), bo tylko tam są migracje schematu. Pełną kopią CT 101 i biblioteki jest nocny backup do PBS.
2. **Nigdy w oknie backupu** 01:55–05:00.
3. **Kontrola po aktualizacji:** HTTP i healthcheck usługi, kafelki Homepage; gdy coś nie działa — przywrócenie migawki.
4. **Wersje obrazów przypięte** (tag + `@sha256`) w `deploy/*/docker-compose.yml` — żadnych `latest` ani tagów głównej wersji (`v3`), które zmieniają się przy każdym `pull`.

## Inwentaryzacja (faza 1, 2026-11-06)

### Hosty i kontenery

| Element | Wersja | Uwagi |
|---|---|---|
| Lenovo `pve` | Proxmox VE 9.2.21, jądro 7.0.14-25-pve, Debian 13 | Lista oczekujących pakietów wymaga `Sys.Modify` — token Homepage go nie ma (celowo); w fazie 2 zbiera ją `update-report` na hoście |
| ASUS `pbs` | Proxmox VE 9.2.25, PBS 4.2.8-1, jądro 7.0.14-28-pve | Włączany tylko nocą |
| CT 101 `docker` | Debian 13 | Docker; stosy compose niżej |
| CT 102 `adguard` | AdGuard Home 0.107.79 (odczyt 2026-11-07) | Własny aktualizator w panelu |
| CT 103 `claude` | Debian 13; Claude Code aktualizuje się sam | Agent homelabu |
| VM 100 Home Assistant OS | HA OS 18.3 (odczyt 2026-11-07 przez qemu-guest-agent) | Własny aktualizator |

### Obrazy Docker w CT 101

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

### Do poprawy

- [x] `/opt/immich/.env` (zawiera `DB_PASSWORD`) — uprawnienia zmienione z `644` na `600` (2026-11-07).
- [x] Pliki w `/opt/immich*` i `/opt/vaultwarden` należą do roota — agent wdraża je przez `pve` (`pct push` / `pct exec`) przy włączonym dostępie (claude-gate). Katalogów danych (`postgres`, `vw-data`, `ts-state`) nie ruszamy. Od HOM-321 `/opt/immich` wdraża `ssh pve-op app-deploy immich` (po jednorazowym `chown` katalogu na uid 1000, [`.ai/modules/immich/kod/README.md`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/immich/kod/README.md)); `.env` i `postgres/` zostają roota. Zapis o Vaultwarden jest historyczny: od [HOM-370](https://linear.app/pawel-linkshell-homelab/issue/HOM-370) działa w CT 109 i wdraża go ręcznie właściciel (zob. [Wycofanie po nieudanym smoke](#wycofanie-po-nieudanym-smoke)).

## Faza 2: sekcja „Aktualizacje” na Homepage

[HOM-42](https://linear.app/pawel-linkshell-homelab/issue/HOM-42), wdrożone 2026-11-07. Tylko widoczność: nic się samo nie aktualizuje.

| Kafelek | Skąd dane |
|---|---|
| Lenovo PVE, ASUS PVE/PBS | [`update-report`](https://github.com/pawellinkshell/homelab/tree/main/deploy/update-report) na hoście co godzinę: pakiety apt (z poprawkami bezpieczeństwa), wersje PVE/PBS, potrzeba restartu po nowym jądrze |
| Systemy CT 101, 102, 103 | `update-report` na `pve`: `apt list --upgradable` w każdym uruchomionym kontenerze |
| Aplikacje (jeden wiersz na stos w CT 101) | What's Up Docker w stosie Homepage: porównuje tagi działających obrazów z rejestrem |
| AdGuard Home, Home Assistant OS | Wersja z `update-report` (`pct exec 102`, `qm agent 100`) i najnowsze wydanie z GitHuba |

**Pomarańczowy wiersz w kafelku „Aplikacje”** ([HOM-248](https://linear.app/pawel-linkshell-homelab/issue/HOM-248)) ma trzy możliwe przyczyny:

1. Działający kontener ma starszy obraz niż `main`, czyli PR Renovate jest scalony, ale nie wdrożony. Sprawdzenie: `ssh pve-op diag 101 docker` i porównanie z `deploy/<stos>/docker-compose.yml`. Rozwiązanie: wdrożenie (procedura niżej).
2. Jest nowsze wydanie, a PR Renovate czeka (sobota 06:00–09:59) albo wymaga zgody w Dependency Dashboard (wersja główna).
3. Fałszywy alarm, gdy WUD proponuje inny wariant tagu niż ten w repo (np. `8.10.3-alpine3.23` zamiast `8.10.3-alpine`) albo wersję, którą `renovate.json` celowo blokuje (np. Gotenberg 9). Rozwiązanie: etykieta `wud.tag.include` w compose z tym samym wzorcem co w Renovate (`$$` to dosłowny `$`).

Raporty i opisy obsługuje `hoststats` w CT 101. Szczegóły techniczne: [`.ai/modules/homepage/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/homepage/kod#aktualizacje).

**Pierwszy odczyt (2026-11-07 13:28):**

| Kafelek | Stan |
|---|---|
| Lenovo PVE | 64 pakiety, w tym 6 poprawek bezpieczeństwa; PVE 9.2.21 → 9.2.26 |
| ASUS PVE/PBS | 28 pakietów, w tym 1 poprawka bezpieczeństwa; PVE 9.2.25 → 9.2.26, PBS 4.2.8-1 → 4.2.9-1 |
| CT 101 / 102 / 103 | 11 / 7 / 54 pakiety; w tym 6 / 6 / 31 poprawek bezpieczeństwa |
| Immich | v3.3.5 → v3.3.6 |
| Vaultwarden | 1.37.4 → 1.37.5; Tailscale v1.104.2 → v1.104.4 |
| Homepage | `python` dla hoststats 3.13 → 3.15 |
| AdGuard Home | 0.107.79 → 0.107.80 |
| Home Assistant OS | 18.3 → 18.5 |

Instalacją tych aktualizacji zajmą się następne fazy: 3 (LXC), 4 (obrazy Docker) i 5 (hosty).

## Faza 3: unattended-upgrades w kontenerach LXC

[HOM-43](https://linear.app/pawel-linkshell-homelab/issue/HOM-43). CT 101, 102 i 103 same instalują poprawki z repozytorium security Debiana przez `unattended-upgrades`.

| Ustawienie | Wartość |
|---|---|
| Źródła | Tylko `trixie-security`. Wydania punktowe i repozytoria zewnętrzne (np. Docker) bez zmian |
| Godzina | Listy apt o 05:15, instalacja o 05:30 (z losowym opóźnieniem do 15 min), czyli po oknie backupu 01:55–05:00 |
| Restart | Nigdy automatycznie. Kafelek pokazuje „🔄 restart kontenera zalecany”, gdy pakiet tego wymaga |
| Usuwanie pakietów | Wyłączone |
| Widoczność | Wiersze CT w kafelku „Systemy”: dopisek „auto-poprawki”, gdy przebieg ma ostrzeżenie; szczegóły (czas przebiegu, pakiety) pod `/api/updates/ct10x` |

Pliki i instalacja: [`deploy/unattended-upgrades`](https://github.com/pawellinkshell/homelab/tree/main/deploy/unattended-upgrades).

**Wdrożone 2026-11-07 ok. 14:17** przez agenta (`install.sh` na `pve`):

- Przed instalacją zrobiono migawki `pre-hom43` CT 102 i CT 103. CT 101 nie obsługuje migawek, ale pakiety Dockera (`docker-ce`, `containerd.io`) pochodzą z `download.docker.com`, więc poprawki security Debiana ich nie dotkną.
- Kopie poprzednich plików mają sufiks `.bak-hom43`: `/usr/local/sbin/update-report` na `pve` oraz `hoststats.py` i `services.yaml` w `/opt/homepage` w CT 101.
- Pierwszy przebieg odbędzie się 2026-11-08 ok. 05:30. Według odczytu z 7.11 zainstaluje 6 / 6 / 31 poprawek bezpieczeństwa w CT 101 / 102 / 103.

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
| Merge | Od [HOM-1191](https://linear.app/pawel-linkshell-homelab/issue/HOM-1191) **scala wyłącznie merge-guard, o każdej porze** (Renovate ma `automerge: false`, bez `automergeSchedule`; wcześniej scalał sam w sobotę 10:00–13:59). Etykieta `automerge` zostaje: po niej renowacja pyta Jev o informacje o wydaniu. Dotyczy: poprawki, wersje pomocnicze, skróty i przypięcia obrazów w `docker-compose.yml` stosów z `[apps]` (homepage, navidrome, jellyfin, paperless, poczta, ezviz-proxy, glos, pytania, metryki, wiedza, wymiana ([HOM-459](https://linear.app/pawel-linkshell-homelab/issue/HOM-459)), firefly, spliit, filebrowser, immich-power-tools ([HOM-492](https://linear.app/pawel-linkshell-homelab/issue/HOM-492)), wud-krytyczne w CT 109 ([HOM-1217](https://linear.app/pawel-linkshell-homelab/issue/HOM-1217)); Speech-to-Phrase tylko 1.4.x; bramka w CT 108 od HOM-309 łączy właściciel), wydanie co najmniej 3 dni po publikacji (`minimumReleaseAge` jest teraz globalny, status `renovate/stability-days` na każdym PR-ze; [HOM-213](https://linear.app/pawel-linkshell-homelab/issue/HOM-213)); skrót obrazu nie ma daty wydania, więc go to nie wstrzymuje, [HOM-470](https://linear.app/pawel-linkshell-homelab/issue/HOM-470)), zielony status `jev/informacje-o-wydaniu` ([HOM-302](https://linear.app/pawel-linkshell-homelab/issue/HOM-302), niżej). Reszta (wersje główne, Immich, Pocket ID, Vaultwarden, tailnet, zdrowie, beets, `Dockerfile`, `requirements*.txt`) czekała na właściciela; od [HOM-1185](https://linear.app/pawel-linkshell-homelab/issue/HOM-1185) scala ją merge-guard po zielonych bramach (niżej), właściciel tylko PR-y z plikiem klasy C. Od [HOM-1192](https://linear.app/pawel-linkshell-homelab/issue/HOM-1192) `renowacja` po aktualizacji Renovate wdraża tylko stosy automatyczne i tylko `docker-compose.yml` (także w partii ze scaleniem agenta). Przed każdym `app-deploy` robi `app-diff`. Beets, `tailnet`, zmiany `Dockerfile`/`requirements*.txt` (także poczty: jej aktualizacje samego `docker-compose.yml` wdraża automat) zostają ręczne (zakres wąski, decyzja właściciela z 08.12): beets przepisuje tagi i `library.db` bez kopii przed wdrożeniem, `tailnet` ma trasy Tailscale Serve, których `app-rollback` nie przywraca. Zdrowie (tryb `manual`) `renowacja` wdraża sama tylko wtedy, gdy działająca Grafana ma już obraz z `main` ([HOM-1613](https://linear.app/pawel-linkshell-homelab/issue/HOM-1613)): aktualizacja Grafany migruje jej bazę, a `app-rollback` przywraca tylko pliki compose. Zmiana obrazu Grafany (albo nieudany odczyt) daje zadanie dla właściciela z poleceniami kopii `grafana-dane` i przywrócenia. `wdroz.py` przed `app-deploy` czyta jeszcze raz obraz Grafany z commita, który pokazał `app-diff`: inny niż działający oznacza, że nic nie instaluje, a następny przebieg zakłada zadanie dla właściciela. Jeśli `main` ruszy w kilku sekundach między `app-diff` a `app-deploy` i działa już inny obraz Grafany, automat niczego nie cofa, wstrzymuje stos i zakłada zadanie. Zmiany poza `docker-compose.yml` i partie ze scaleniem agenta dostają zadanie dla agenta. Gdy `garmin-fetch-data` restartuje się w pętli, a z CT 103 nie ma łącza z `connect.garmin.com` ([HOM-480](https://linear.app/pawel-linkshell-homelab/issue/HOM-480)), test kontenerów daje ⚠️ zamiast ❌ i nie wycofuje wersji. Immich, Pocket ID i Langfuse celowo nie wdrażają się same ([HOM-420](https://linear.app/pawel-linkshell-homelab/issue/HOM-420)): przy starcie migrują bazę (Postgres, SQLite, ClickHouse), a `app-rollback` przywraca tylko pliki compose, więc automatyczne wycofanie uruchomiłoby stary obraz na nowej bazie; awaria Pocket ID blokuje logowanie do wszystkich usług. Po scaleniu ich aktualizacji `renowacja` zakłada zadanie `czeka-na-właściciela` z prośbą „Dla właściciela”; agent wdraża je ręcznie w ustalonym czasie (Immich po zrzucie bazy, Pocket ID w nocy), a kontrola rozjazdu pokazuje je do czasu wdrożenia |
| Etykiety | `aktualizacje`, `renovate`; dodatkowo `immich`, `wersja-główna` |

Sprawdzenia PR (mapa adresów, Homepage, gitleaks; MkDocs tylko przy zmianie dokumentacji lub `requirements.txt`) działają też na PR-ach Renovate. Nie dotyczą obrazów, więc powinny przechodzić. Scalanie czeka na ich zielony wynik (`platformAutomerge: false`, `automerge: false`: Renovate nie scala, robi to merge-guard). Od 3 grudnia 2026 `main` wymaga statusu `merge-guard`.

**Jeden mechanizm scalania ([HOM-1191](https://linear.app/pawel-linkshell-homelab/issue/HOM-1191)).** Gdyby scalały i Renovate (sobota), i merge-guard (zawsze), ten sam PR mógłby być scalany dwa razy, a Renovate scalałby też PR-y, które merge-guard zatrzymuje (konflikt, status Jev, brama). Dlatego Renovate tylko otwiera PR-y i je odświeża (rebase przy konflikcie), a scala merge-guard: o każdej porze, także PR z Dependency Dashboard poza sobotą. Nic nie zostaje bez scalenia: merge-guard bierze każdy otwarty PR autora Renovate, więc także te z etykietą `automerge` otwarte jeszcze przy starym ustawieniu. Wersje główne (Postgres, Redis) nadal powstają dopiero po zaznaczeniu w Dashboardzie; po zaznaczeniu scala je merge-guard, jak każdy PR klasy A/B.

**Scalanie przez merge-guard ([HOM-1185](https://linear.app/pawel-linkshell-homelab/issue/HOM-1185), decyzja właściciela 7.12.2026).** Otwarty PR Renovate, który przeszedł bramy, scala merge-guard w ciągu kilku minut, w tej samej kolejce co inne PR-y i najwyżej jeden na przebieg. Droga jest krótsza niż dla zwykłych PR-ów: bez recenzji modelu, bez ewaluacji i bez `Closes HOM-xx`. Warunki:

* PR nie jest szkicem, nie ma etykiety `hold` ani `wip`, nie ma konfliktu z `main`, nie dzieli głowy z innym otwartym PR-em;
* „Sprawdzenia PR” zielone, a najnowszy status każdego kontekstu głowy (`renovate/stability-days`, `jev/informacje-o-wydaniu` i inne poza samym `merge-guard`) to `success`; przy etykiecie `automerge` Jev musi już wystawić status;
* każdy plik ma klasę A lub B (`scripts/agent/klasy.json`); dla klasy B dalej działają kontrole K1–K3 `automerge` (sekrety, ścieżki zapisu agentów). PR z plikiem klasy C scala właściciel, tak samo PR wstrzymany przez Jev, który właściciel oznaczył „Ready for review” (niżej);
* wyłącznik `automerge` (plik `disabled`) i bezpiecznik `SHADOW_MODE=all` zatrzymują scalanie; pod bezpiecznikiem status `merge-guard` dalej pokazuje stan, a scala Renovate albo właściciel jak dotąd.

Status `merge-guard` pokazuje prawdziwy stan: `pending`, dopóki coś czeka (CI, `renovate/stability-days`, Jev, brama), `failure` przy czerwonym statusie, `success`, gdy merge-guard przekazuje głowę do scalenia. `automerge` scala squashem przypiętym do głowy (`--match-head-commit`). Sprawdzenie jednego PR-a bez scalania: `scripts/agent/automerge <numer> --check`.

### Jev czyta informacje o wydaniu przed merge'em ([HOM-302](https://linear.app/pawel-linkshell-homelab/issue/HOM-302))

Ten sam przebieg `renowacja.py` (niżej) zaczyna od otwartych PR-ów Renovate z etykietą `automerge`. Dla każdego nowego commita PR-a Jev ocenia informacje o wydaniu z opisu PR-a (`scripts/smoke/notatki.py`): czy wymagają ręcznej migracji, zmiany konfiguracji albo formatu danych. Długie informacje idą w częściach po 6000 znaków, liczy się najwyższy wynik.

| Wynik | Co się dzieje |
|---|---|
| poniżej 0.5 | status `jev/informacje-o-wydaniu` zielony, PR scala merge-guard (HOM-1185) |
| 0.5 lub więcej | status czerwony, PR staje się szkicem, komentarz z wynikiem i fragmentem. Ani Renovate, ani merge-guard nie scala PR-a z czerwonym statusem ani szkicu |
| błąd Jev, brak klucza, brak `jev.py` | jak wyżej (zasada: w razie wątpliwości PR zostaje dla właściciela). Kolejne przebiegi (do 6, potem tylko po wymianie pliku klucza) oceniają taki PR ponownie, bez nowego komentarza; gdy wynik spadnie poniżej 0.5, status robi się zielony, a PR wraca ze szkicu do „Ready for review”, chyba że wcześniej, na którymkolwiek commicie, Jev dał mu 0.5 lub więcej ([HOM-1563](https://linear.app/pawel-linkshell-homelab/issue/HOM-1563)) |

Właściciel przy wstrzymanym PR-ze: czyta informacje o wydaniu, klika „Ready for review” i scala (albo zamyka PR). Po „Ready for review” merge-guard traktuje taki PR jak klasę C (HOM-1185): czerwony status Jev go nie zatrzymuje, wymagany status `merge-guard` dostaje `success` „czeka na scalenie przez właściciela” (gdy reszta bram jest zielona), a scala tylko właściciel. Pomiar i próg: [docs/jev.md](jev.md#renovate-informacje-o-wydaniu-hom-302). Sprawdzenie jednego PR-a: `python3 scripts/smoke/notatki.py <numer>`.

Ograniczenie: gdy `homelab-renowacja` nie działa, PR z etykietą `automerge` nie dostaje statusu `jev/informacje-o-wydaniu`, a merge-guard go wstrzymuje (czeka na status), więc nic nie scala się bez oceny Jev.

### Automatyczne wdrożenie po merge'u ([HOM-213](https://linear.app/pawel-linkshell-homelab/issue/HOM-213), [HOM-582](https://linear.app/pawel-linkshell-homelab/issue/HOM-582))

`homelab-renowacja.timer` w CT 103 (komponent [`deploy/smoke`](https://github.com/pawellinkshell/homelab/tree/main/deploy/smoke)) co 30 min, o :20 i :50, uruchamia `renowacja.py`:

1. Nic nie robi w oknie backupu: 01:30–05:00 (backup trwa 01:55–05:00, a wdrożenie do 20 min). Przed każdym stosem sprawdza zegar jeszcze raz: nie zaczyna wdrożenia później niż 95 min przed tym oknem (dłużej niż limit `wdroz.py`) ani po 25 min przebiegu. Pozostałe stosy czekają na następny przebieg.
2. Szuka na `main` nowych commitów: od `renovate[bot]` (niezależnie od tego, kto je scalił; wersja główna po zgodzie w Dependency Dashboard i merge'u właściciela idzie tą samą drogą) i od HOM-582 także wszystkich innych scaleń (automerge agenta, merge właściciela).
3. Każdy zmieniony stos z `[apps]` wdraża raz, przez `wdroz.py` (wdrożenie, smoke, zdrowie kontenerów, dla Paperlessa konwersja w Gotenbergu; przy ❌ `app-rollback`). Po scaleniu innym niż Renovate wdraża też komponenty hosta z `[deploy]` w `pve-op` (`bramka`, `claude-usage`, `cezar`, `lab`, `smoke` i inne: `deploy-diff`, `deploy`, smoke, przy ❌ `deploy-rollback`), po stosach, a `smoke` (sam automat) na końcu. Katalogi bez potoku (`pve-op`, `claude-gate`, `claude-code`) pomija bez komentarza.
4. Po wdrożeniach jednego przebiegu raz pyta `ssh pve-op drift json`. Wynik pisze pod każdym PR-em tego stosu: ✅ z wynikiem testów, gdy kontrola dryfu widzi stan `ok`; ⚠️, gdy dryf widzi inny stan albo nie odpowiada; ❌ przy nieudanym teście. Etykieta PR-a: `do-wdrożenia` → `wdrożone` (test bez ❌ i dryf `ok`) albo `wycofane` (test ❌, `app-rollback` lub `deploy-rollback` przywrócił poprzednią wersję). Etykieta jest jedna na PR, po wszystkich jego katalogach z przebiegu: `wycofane`, gdy choć jeden wycofano; `wdrożone`, gdy wszystkie wdrożono i dryf każdego to `ok`; inaczej zostaje `do-wdrożenia`. PR zmieniający tylko katalogi bez potoku (`pve-op`, `claude-gate`) zostaje z `do-wdrożenia`: te instaluje właściciel.
5. Przy ❌ zakłada zadanie w Linear z etykietą `czeka-na-właściciela` i prośbą „Dla właściciela”. Po aktualizacji Renovate otwiera też PR cofający wersję w repo (scala właściciel, bo zmienia `docker-compose.yml`); po innym scaleniu PR cofający przygotowuje agent. Gdy samo `app-rollback` się nie uda, PR-a cofającego nie ma, a prośba mówi, że stos w CT 101 działa na nowej wersji. Kolejne aktualizacje tego stosu nie są wdrażane, dopóki zadanie nie jest zamknięte. `wud-krytyczne` działa w CT 109, nie w CT 101 ([HOM-1217](https://linear.app/pawel-linkshell-homelab/issue/HOM-1217)): cofnięcie ręczne to `ssh pve-op app-rollback wud-krytyczne`, a sprawdzenie `python3 scripts/smoke/smoke.py wud-krytyczne`. WUD nie ma bazy do migracji (`wud-store` odbudowuje się sam), więc samo przywrócenie plików compose wystarcza. Wstrzymanie znika po scaleniu PR-a cofającego i zamknięciu zadania. Gdy Linear nie odpowiada, stos i tak jest wstrzymany (w `stan.json` jako `brak-zadania`). Agent zakłada wtedy zadanie ręcznie i wpisuje jego numer do `stan.json`.
6. Jedno rozgałęzienie (`tryb()` w `renowacja.py`, [HOM-1192](https://linear.app/pawel-linkshell-homelab/issue/HOM-1192)): po aktualizacji Renovate wdrażane są tylko stosy automatyczne, i tylko gdy zmienił się sam `docker-compose.yml` (zmiana `Dockerfile` lub `requirements*.txt` dostaje komentarz z powodem i zadanie dla agenta, punkt 8). Stosy ręczne (Immich, Pocket ID, Langfuse, beets: migracja bazy lub brak kopii przed wdrożeniem; zdrowie tylko przy zmianie Grafany, patrz tabela wyżej) po aktualizacji Renovate dostają zadanie w Linear z etykietą `czeka-na-właściciela` i prośbą „Dla właściciela” oraz komentarz pod PR-em z powodem i linkiem do zadania; gdy Linear nie odpowiada, stos czeka do 6 przebiegów, potem komentarz mówi, że zadania nie ma. Po scaleniu innym niż Renovate stos ręczny dostaje tylko komentarz „wdrożenie ręczne” (wdraża agent, który scalił). Katalogi bez potoku `app-deploy` (stos spoza `[apps]`, np. Vaultwarden, albo komponent zmieniony tylko przez Renovate) dostają komentarz z powodem. Lista stosów: tryb `deploy.mode` w `module.yaml` (generowany `deploy/smoke/moduly.json`) i zbiory w `deploy/smoke/renowacja.py`.
7. Gdy `pve-op` jest zajęty albo odmawia, stos czeka na następny przebieg. Po 6 takich przebiegach zakłada zadanie dla agenta; gdy Linear wtedy nie odpowiada, stos zostaje w kolejce i następny przebieg próbuje znowu.
8. Partia mieszana ([HOM-1256](https://linear.app/pawel-linkshell-homelab/issue/HOM-1256)): gdy w jednym przebiegu stos ma aktualizację Renovate i inne scalenie, a nie został wdrożony (zmiana poza `docker-compose.yml` albo `wdroz.py` zakończył się kodem 6), komentarz pod PR-em dostaje też link do zadania dla agenta (te same etykiety co po 6 przebiegach). Tak samo partia tylko z Renovate, która w stosie automatycznym zmienia pliki poza `docker-compose.yml`, np. `Dockerfile` poczty lub pytań ([HOM-1524](https://linear.app/pawel-linkshell-homelab/issue/HOM-1524)): agent wdraża ją ręcznie. Gdy Linear nie odpowiada, partia czeka do 6 przebiegów, potem komentarz mówi, że zadania nie ma.
9. Gdy `wdroz.py` nie skończy się w 5400 s, `renowacja` go przerywa ([HOM-1241](https://linear.app/pawel-linkshell-homelab/issue/HOM-1241)): stan stosu jest nieznany, więc stos zostaje wstrzymany jak po ❌, a zadanie dla właściciela każe sprawdzić `ssh pve-op recent 10`. Tak samo, gdy `app-deploy`, `deploy` albo wycofanie nie odpowie w limicie SSH ([HOM-1265](https://linear.app/pawel-linkshell-homelab/issue/HOM-1265)): `wdroz.py` kończy się kodem 1 z dopiskiem „stan nieznany po limicie SSH”, bez wycofania i bez ponowień. Limit 5400 s to tylko zabezpieczenie: `wdroz.py` ma własny budżet 5100 s (punkt 5 w „Wycofanie po nieudanym smoke”).
10. W każdym przebiegu poza oknem backupu czyta otwarte prośby o ręczne wdrożenie (klucz `renowacja-reczne:`, [HOM-1613](https://linear.app/pawel-linkshell-homelab/issue/HOM-1613)). Gdy `pve-op drift` pokazuje stos jako zgodny z `main`, dopisuje w zadaniu notkę i zdejmuje etykietę `czeka-na-właściciela`. Zadania nie zamyka.

Stan (ostatni sprawdzony commit, stosy czekające i wstrzymane): `/var/lib/homelab-renowacja/stan.json` w CT 103. Podgląd bez zmian: `python3 scripts/smoke/renowacja.py --sucho`. Log: `ssh pve-op logs 103 homelab-renowacja.service --since 1d`.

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
python3 scripts/smoke/smoke.py            # wszystkie stosy
python3 scripts/smoke/smoke.py immich     # jeden stos
python3 scripts/smoke/smoke.py --list     # stosy i testy
```

Każdy test kończy się wynikiem ✅, ❌, ⏭️ albo ⚠️. ⏭️ oznacza, że brakuje tokenu tylko do odczytu albo znanego obiektu. ⚠️ to stan całego hosta, a nie testowanego stosu (pamięć i dysk CT 101 ≥ 85 %): widać go w wyniku i na kafelku, ale nie jest ❌, więc niczego nie wycofuje ([HOM-551](https://linear.app/pawel-linkshell-homelab/issue/HOM-551)). Kod wyjścia 0 oznacza brak ❌, a 1 co najmniej jeden ❌. Skrypt niczego nie zapisuje w usługach.

| Stos | Co sprawdza |
|---|---|
| AdGuard | `immich.home` → `192.168.51.12`; domena zewnętrzna; `pve.home` tak samo w AdGuardzie i w routerze (HOM-38). Każde zapytanie DNS idzie najwyżej 2 razy po 2,5 s: AdGuard po cichu odrzuca zapytania ponad ok. 20/s od jednego klienta ([HOM-1069](https://linear.app/pawel-linkshell-homelab/issue/HOM-1069)) |
| Homepage | strona panelu; podsumowanie `hoststats` |
| Immich | ping serwera; miniatura i oryginał znanego zdjęcia (przez bramkę `:8201`) |
| Paperless | API; wyszukanie znanego dokumentu (przez bramkę `:8202`); serwer MCP: zdrowie i `401` bez tokenu (HOM-165) |
| Firefly III | formularz logowania; API odpowiada 401 JSON bez tokenu |
| Poczta | webmail Roundcube; IMAP: `doveadm mailbox list` w kontenerze Dovecota przez `ssh docker` (port Dovecota nie wychodzi z sieci Dockera) |
| Jellyfin, Navidrome, Spliit, FileBrowser, Home Assistant | punkt zdrowia usługi |

**Przez bramkę podglądu ([HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)).** Testy aplikacji idą przez [bramkę podglądu](bramka-podgladu.md): punkty zdrowia przez port `8200` (`/zdrowie/<usługa>`, bez danych logowania), odczyt danych Immicha i Paperlessa przez porty `8201` i `8202` z tokenem agenta (`~/.config/homelab/bramka-token`). Osobnych tokenów smoke już nie ma. Bezpośrednio, poza bramką, idą tylko DNS (AdGuard, router) i serwer MCP Paperlessa (`8130`). Tak samo będzie po włączeniu [zapory dla agentów](https://github.com/pawellinkshell/homelab/blob/main/deploy/zapora-agentow/README.md).

Znane obiekty (identyfikator zdjęcia, fraza do wyszukania) agent wpisuje w `module.yaml` modułu (`smoke.known`, [HOM-1027](https://linear.app/pawel-linkshell-homelab/issue/HOM-1027)). Są to dane jawne, bez sekretów. Stos jeszcze niewdrożony wpisuje się w `scripts/smoke/smoke.json` pod `"wylaczone"` z powodem (teraz żaden; Spliit wdrożony 13.11, HOM-155): jego testy dają ⏭️, nie ❌. Znany, zaparkowany błąd pojedynczego testu wpisuje się pod `"oczekiwane"` (stos → test → powód): jego ❌ pokazuje się jako ⏭️ (teraz `przegladarka` → `immich strona`, HOM-256).

### Wycofanie po nieudanym smoke

Stosy z listy `[apps]` i komponenty hosta z listy `[deploy]` agent wdraża jednym skryptem, a nie gołym `app-deploy` czy `deploy` ([HOM-581](https://linear.app/pawel-linkshell-homelab/issue/HOM-581)):

```bash
python3 scripts/smoke/wdroz.py homepage
```

1. `ssh pve-op app-deploy <stos>` (pliki z `main`, `up -d`, stan kontenerów).
2. Gdy pliki się zmieniły: smoke tego stosu, do 3 prób co 30 s (kontenery potrzebują chwili po `up -d`). Każda próba sprawdza też kontenery stosu przez `ssh docker` (❌ przy `unhealthy`, wciąż `health: starting` albo zatrzymanym kontenerze). Paperless dodatkowo konwertuje w Gotenbergu stronę HTML i plik tekstowy klientem samego Paperlessa (`scripts/smoke/sonda_paperless_gotenberg.py`, [HOM-213](https://linear.app/pawel-linkshell-homelab/issue/HOM-213)). To lekcja z [HOM-214](https://linear.app/pawel-linkshell-homelab/issue/HOM-214): Gotenberg 9 działał, ale Paperless nie umiał z nim rozmawiać, a zwykły smoke tego nie widział. Bez dostępu `ssh docker` te testy dają ⏭️. Każda próba uruchamia też testy e2e tego stosu w przeglądarce agentów (`e2e.py --stos <stos>`, [HOM-561](https://linear.app/pawel-linkshell-homelab/issue/HOM-561)): strona się otwiera, pokazuje oczekiwany element, konsola nie ma błędów, a żadne zapytanie do tej samej usługi nie kończy się błędem ani odpowiedzią 5xx. Dziś mają je Immich, Paperless, `homepage` (panel) i `bramka`; pozostałe stosy czekają na porty w bramce albo nie mają strony WWW (lista z powodami: `BEZ_E2E` w `e2e.py`). Gdy przeglądarka nie odpowiada, wynik to ⏭️, bez wycofania.
3. ❌ w smoke albo w e2e albo komunikat `files installed, then …` z `app-deploy` (kontener nie wstał): `ssh pve-op app-rollback <stos>`, potem smoke jeszcze raz. Kod wyjścia 1, agent opisuje błąd w zgłoszeniu.
4. Nic nie wdrożono, a smoke ma ❌: stos był zepsuty już wcześniej. Skrypt niczego nie wycofuje.
5. Jeden budżet czasu na całe uruchomienie: 5100 s, mniej niż limit `renowacja` ([HOM-1241](https://linear.app/pawel-linkshell-homelab/issue/HOM-1241)). `app-deploy` albo `deploy` startuje tylko, gdy zostaje mu pełny limit SSH oraz czas na smoke, wycofanie i smoke po wycofaniu; inaczej skrypt kończy się kodem 124 bez wdrożenia, a stos czeka na następny przebieg. Jeden przebieg testów trwający ponad 600 s jest przerywany i liczy się jako ❌ ([HOM-1265](https://linear.app/pawel-linkshell-homelab/issue/HOM-1265)). Ponowienia smoke kończą się wcześniej, żeby wycofanie zawsze miało swój czas: ten sam pełny limit SSH co wdrożenie (1800 s: przebudowa obrazu, `up -d`, sprawdzenie stanu).
6. Każde uruchomienie (poza trybem cienia) zapisuje w dzienniku zdarzeń jedno zdarzenie `deployments.smoke.finished`: stos, rodzaj, commit, czy wdrożono, wynik, nieudane testy, czy wycofano i wynik smoke po wycofaniu. Podgląd: `scripts/agent/zdarzenie historia <stos>`.

Komponent hosta (np. `python3 scripts/smoke/wdroz.py bramka`) przechodzi ten sam potok: `ssh pve-op deploy-diff` (nic do zrobienia → bez wdrożenia), `ssh pve-op deploy`, smoke komponentu, gdy ma testy w `smoke.py` (dziś bramka; reszta polega na sprawdzeniu `is-active` jednostek przez `deploy`), a przy ❌ `ssh pve-op deploy-rollback <komponent>` ([szczegóły](pve-op.md#wycofanie-deploy-rollback)) i smoke jeszcze raz. Komponent nie ma testu kontenerów.

`app-rollback` przywraca pliki ostatniego `app-deploy` tego stosu ([szczegóły](pve-op.md#wycofanie-app-rollback)). Działa do 24 h po wdrożeniu i tylko wtedy, gdy nikt w tym czasie nie zmienił wdrożonych plików. Obraz Dockera wraca razem z `docker-compose.yml`, bo poprzedni obraz zostaje lokalnie. Obraz budowany lokalnie (klucz `build` w `manifest.json`) nie wraca: wycofanie buduje go od nowa z przywróconych plików; powrót do poprzedniego obrazu opisują README stosów [`ezviz-proxy`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/ezviz-proxy/kod/README.md) i [`pytania`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/pytania/kod/README.md). Stos bez testu smoke (`ezviz-proxy`) ma tylko test kontenerów: dzwonek sprawdza się w Home Assistant.

Firefly, Spliit, zdrowie, beets, FileBrowser i Immich Power Tools są w `[apps]` od [HOM-417](https://linear.app/pawel-linkshell-homelab/issue/HOM-417): wdraża je i wycofuje `wdroz.py`, a obrazy budowane lokalnie (`zbieracz`, `beets`, `essentia`, `terminy`) buduje `app-deploy` po zmianie ich plików. Vaultwarden zostaje wdrażany ręcznie przez właściciela i wycofuje się go jak dotąd: plik `.bak-pr<pr>` i `docker compose up -d`.

**Kafelek „Testy działania”** (Homepage → Infrastruktura → Kontrola). `homelab-smoke.timer` w CT 103 co 30 min uruchamia smoke wszystkich stosów i zapisuje podsumowanie `/var/lib/claude-usage/smoke.json` ([`deploy/smoke`](https://github.com/pawellinkshell/homelab/tree/main/deploy/smoke)). Plik wystawia ten sam serwer co kafelek limitów Claude: [http://192.168.51.15:8770/smoke.json](http://192.168.51.15:8770/smoke.json). Kafelek pokazuje stan (OK / ostrzeżenie: … / błędy), liczby ✅ ❌ ⏭️ (i ⚠️, gdy są), nazwy nieudanych testów, pominięte stosy i godzinę. Pełna lista testów jest w polu `testy` tego pliku. Wdrożenie i aktualizacja komponentu: `ssh pve-op deploy smoke`.


### Kontrola rozjazdu wdrożeń z main ([HOM-313](https://linear.app/pawel-linkshell-homelab/issue/HOM-313))

Po scaleniu PR zmiana trafia na host dopiero po `pve-op deploy` albo `app-deploy`. Żeby nic nie leżało niewdrożone niezauważone (15.11 cztery komponenty odstawały od `main`, m.in. `glances`, przez co kafelki CPU i RAM pokazywały „Błąd API”), raz na dobę działa kontrola:

- `ssh pve-op drift` (tylko odczyt, jedno wywołanie, nie wlicza się do limitu zmian) porównuje wszystkie komponenty z listy `[deploy]` i stosy z `[apps]` z `origin/main`, a od [HOM-420](https://linear.app/pawel-linkshell-homelab/issue/HOM-420) także pliki `claude-gate` na `pve` (instaluje je właściciel, więc zadanie z kontroli zawiera prośbę „Dla właściciela”; kopii `claude-gate-check` na ASUS kontrola nie widzi). Dla każdego rozjechanego podaje pliki i datę **najstarszej niewdrożonej zmiany** (commit zaraz po wersji, która leży na hoście). Wersja `drift json` zwraca to samo jako JSON. Kontrola nie działa w oknie backupu 01:55–04:47.
- `homelab-drift.timer` w CT 103 (codziennie 09:40, [`deploy/smoke`](https://github.com/pawellinkshell/homelab/tree/main/deploy/smoke)) wywołuje `drift json` i zapisuje `/var/lib/claude-usage/drift.json`. Gdy `pve-op` jest zajęty inną operacją, ponawia po minucie (do 4 razy).
- Kafelek **„Zgodność wdrożeń”** (Homepage → Infrastruktura → Kontrola): „wszystko zgodne z main” albo lista komponentów z datą najstarszej niewdrożonej zmiany.
- Rozjazd dłuższy niż 24 h zakłada jedno zadanie w Linear dla agentów (etykiety Bug, Obszar/lenovo-pve); dopóki jest otwarte i wymienia każdy z tych komponentów, nowe nie powstaje (nowy komponent w rozjeździe zakłada nowe zadanie, [HOM-1342](https://linear.app/pawel-linkshell-homelab/issue/HOM-1342)). Nadzorca wdraża (`ssh pve-op deploy <komponent>`, `wdroz.py <stos>`) i zamyka zadanie. Kontrola **niczego nie wdraża sama**.
- Zmiana zamierzenie niewdrożona (np. klasa C czeka na właściciela) zostaje na liście do czasu wdrożenia; zapisz to w zadaniu.

Ręcznie: `ssh pve-op drift` (czytelna lista), `python3 /usr/local/lib/homelab-smoke/drift.py --sucho` w CT 103 (bez zapisu i zadania).

## Node.js, pyright, claude-hud i okf w CT 103 (HOM-374, HOM-452)

Konto `claude` w CT 103 nie ma `sudo`, więc narzędzia stoją w `~/.local` i aktualizuje je skrypt [`scripts/agent/node-update`](https://github.com/pawellinkshell/homelab/blob/main/scripts/agent/node-update) (apt nie widzi tych plików). W CT 103 jest też `nodejs` 20 z Debiana (apt, `/usr/bin/node`; zainstalował go właściciel 06.12.2026, [HOM-1100](https://linear.app/pawel-linkshell-homelab/issue/HOM-1100)), który poprawki bezpieczeństwa dostaje przez [unattended-upgrades](https://github.com/pawellinkshell/homelab/blob/main/deploy/unattended-upgrades/README.md). Używa go powłoka `ssh` bez logowania; `merge-guard.service` ma `~/.local/bin` na początku `PATH`, więc etap `run_checks` bramki wykonuje testy panelu (`PanelBlocks`) tym Node 22. Gdy `node` nie ma wcale, testy panelu kończą się błędem zamiast pominięcia.

| Warstwa | Skąd | Aktualizacja |
|---|---|---|
| Node.js (LTS 22, wymóg claude-hud: ≥ 22.18) | `nodejs.org/dist`, suma SHA-256 z `SHASUMS256.txt` | codziennie 05:25, najnowsze 22.x LTS, stara wersja jest usuwana |
| `pyright` (wtyczka `pyright-lsp`) | npm, `~/.local/bin/pyright` | codziennie 05:25, `pyright@latest` |
| claude-hud (pasek stanu) | commit przypięty w skrypcie (`HUD_COMMIT`) | tylko przez PR, bez automatu |
| `okf` (okf-agent-memory: wyszukiwarka kart wiedzy agentów i serwer MCP) | wydanie GitHub przypięte w skrypcie (`OKF_VERSION`), suma SHA-256 z `checksums.txt` wydania | Renovate otwiera PR z nową wersją (klasa C, scala właściciel); po merge'u skrypt instaluje ją o 05:25 |
| `gh` (GitHub CLI; skrypty repo wołają `~/.local/bin/gh`, HOM-757) | wydanie GitHub przypięte w skrypcie (`GH_VERSION`), suma SHA-256 z listy wydania | Renovate otwiera PR z nową wersją (scala właściciel); w CT 103 instaluje ją skrypt o 05:25 |

- Harmonogram: timer `ct103-node-update` (05:25) z `deploy/claude-usage` (HOM-418), wcześniej wpis w crontabie konta `claude`. Skrypt można uruchomić ręcznie (`scripts/agent/node-update [all|node|pyright|hud|okf|gh]`). W WSL na laptopie robi to osobny timer (niżej); różnicę wersji pokazuje `stanowisko-check`.
- `statusLine` w `.claude/settings.json` uruchamia `~/.local/bin/node ~/.local/share/claude-hud/hud.mjs`. claude-hud nie ma zależności ani zapytań sieciowych. Ustawienie jest w repo, więc dotyczy też sesji poza CT 103 (np. Cezara w CT 104); bez `~/.local/bin/node` pasek stanu jest po prostu pusty. Na laptopie z natywnym Windows claude-hud nie jest instalowany (decyzja właściciela 2026-12-13, [HOM-1035](https://linear.app/pawel-linkshell-homelab/issue/HOM-1035)).
- Zmiana wersji claude-hud: nowy commit w `HUD_COMMIT` po przejrzeniu zmian (klasa C).
- Sprawdzenie: `~/.local/bin/node -v`, `~/.local/bin/pyright --version`, `~/.local/bin/okf version`, `~/.local/bin/gh --version`, `journalctl -u ct103-zadanie@node-update -n 30`.

## Narzędzia agenta w WSL na laptopie (HOM-1527)

Timer użytkownika `homelab-node-update` w WSL (Debian, konto `pawel`, bez `sudo`) codziennie doprowadza `node`, `pyright`, `okf` i `gh` w `~/.local` do wersji z `main`. claude-hud nie jest tu instalowany.

Pakiety apt w WSL aktualizuje osobno `unattended-upgrades` z tą samą konfiguracją co w kontenerach (tylko security, bez restartu; włączone przez właściciela, [HOM-1534](https://linear.app/pawel-linkshell-homelab/issue/HOM-1534)).

- **Co robi:** `git pull --ff-only` kopii `~/.local/share/homelab/langfuse-ro` (ta sama kopia co w [langfuse.md](langfuse.md), HOM-976), potem z niej `node-update pyright` (razem z `node`), `okf` i `gh`. Gdy `pull` się nie uda, działa starsza kopia.
- **Harmonogram:** raz na dobę (`OnCalendar=daily`, `Persistent=true`, losowe opóźnienie do 5 min). WSL działa tylko wtedy, gdy jest uruchomiony: pominięty termin rusza po najbliższym starcie. Po nieudanym przebiegu następna próba jest dopiero w kolejnym terminie.
- **Instalacja** (w WSL, w klonie repo): `scripts/agent/node-update instaluj-wsl`. Pliki timera i usługi nie aktualizują się same: po ich zmianie w skrypcie uruchom instalację ponownie.
- **Sprawdzenie:** `systemctl --user list-timers homelab-node-update.timer`, `journalctl --user -u homelab-node-update -n 30`, `scripts/agent/stanowisko-check` (brak wierszy `DIFF okf`, `DIFF gh`).
- **Wyłączenie:** `systemctl --user disable --now homelab-node-update.timer`.

## Faza 5: okno serwisowe hostów PVE i PBS

[HOM-45](https://linear.app/pawel-linkshell-homelab/issue/HOM-45). Hosty `pve` (Lenovo) i `pbs` (ASUS) aktualizujemy ręcznie, w **sobotę od 10:00**, po PR-ach Renovate z tego samego ranka. Liczbę oczekujących pakietów i stan jądra pokazują kafelki „Lenovo PVE” i „ASUS PVE/PBS” w sekcji Aktualizacje ([`update-report`](https://github.com/pawellinkshell/homelab/tree/main/deploy/update-report)). Każde okno ma zgłoszenie „Okno serwisowe RRRR-MM-DD” w projekcie Linear „Utrzymanie”. Pierwsze to [HOM-49](https://linear.app/pawel-linkshell-homelab/issue/HOM-49) (2026-11-14).

**Skutki restartu Lenovo** (ok. 5–10 min): nie działają Home Assistant, Immich, Vaultwarden, Homepage i AdGuard. DNS przejmuje router (zapasowy serwer z DHCP). Wyłącza się też agent w CT 103. Restart ASUS-a nie ma skutków dla domu.

### Warunki startu (właściciel)

- Właściciel jest przy Lenovo. Laptop może wymagać ręcznego włączenia.
- Nocny backup się udał: `vzdump` i biblioteka Immicha, ASUS wyłączony automatycznie.
- Dostęp agenta do `pve` i `asus` włączony na 4 h (claude-gate). Stan dostępu jest zapisany na dysku, więc przetrwa restart `pve`.

### Procedura (agent)

Najpierw ASUS, potem Lenovo. Agent działa na Lenovo, więc ASUS-a prowadzi od początku do końca, a restart Lenovo jest ostatnim krokiem.

1. **ASUS: włączenie.** WoL z CT 103 (MAC `10:c3:7b:1b:fa:6a`), czekamy na SSH.
2. **Zabezpieczenie** (oba hosty): `tar czf /root/etc-pre-<zadanie>.tgz /etc`. Na Lenovo dodatkowo migawki `pre-<zadanie>` dla CT 102, CT 103 i VM 100. CT 101 nie ma migawek, chroni go nocny backup PBS.
3. **Symulacja:** `apt-get update && apt-get -s dist-upgrade`. Przerwać, jeśli usuwa pakiet `proxmox-*` lub `pve-*`.
4. **Aktualizacja:** `apt-get dist-upgrade -y`. Zapisać wersje `pveversion` i `proxmox-backup-manager versions` przed i po.
5. **Restart tylko przy nowym jądrze:** porównać `uname -r` z najnowszym `/boot/vmlinuz-*`.
    - ASUS: `reboot`, potem kontrola PBS (`:8007`, `proxmox-backup-manager datastore list`, datastore `wd12`) i `systemctl poweroff`.
    - Lenovo: najpierw komentarz-checkpoint w zgłoszeniu okna, potem `systemd-run --on-active=60 systemctl reboot`. Po restarcie właściciel pisze w Claude Code „kontynuuj”. Usługa `claude-rc` startuje sama.
6. **Kontrola:** `systemctl --failed` na hoście, wszyscy goście działają (`onboot=1`), `claude-gate` i `update-report` działają, kafelki Homepage są zielone. Sprawdzić Immich (`/api/server/ping`), Vaultwarden (`/alive`), AdGuard (`:80`) i Home Assistant (`:8123`).
7. **Dziennik:** komentarz w zgłoszeniu okna z hostem, wersjami przed → po, informacją o restarcie, wynikiem kontroli i ewentualnym powrotem.

### Powrót

| Problem | Działanie |
|---|---|
| Gość nie działa po aktualizacji | `pct rollback <id> pre-<zadanie>` / `qm rollback` |
| Host nie startuje z nowym jądrem | Właściciel przy konsoli wybiera poprzednie jądro w GRUB. Potem `proxmox-boot-tool kernel pin <wersja>` do czasu poprawki |
| Pakiet psuje usługę | `apt install <pakiet>=<wersja>` z `/var/cache/apt/archives`, wpis w zgłoszeniu |

**Sprzątanie po 7 dniach:** migawki `pre-<zadanie>`, `/root/etc-pre-<zadanie>.tgz` i stare jądra (`apt autoremove`; zostają dwa ostatnie).
