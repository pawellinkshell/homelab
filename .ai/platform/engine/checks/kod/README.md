# checks: kontrole repo

`run_checks.py` uruchamia kontrole i testy, które macierz (`.ai/verifiability-matrix.json`) przypisuje zmienionym plikom. Używają go CI, recenzja, hooki i agent przed PR.

```
python3 .ai/platform/engine/checks/kod/run_checks.py            # zmiany względem origin/main
python3 .ai/platform/engine/checks/kod/run_checks.py --all      # wszystko
```

| Plik | Co robi |
|---|---|
| `run_checks.py`, `matrix.py` | wybór i uruchomienie kontroli z macierzy |
| `check_*.py` | pojedyncze kontrole; opis na początku każdego pliku |
| `check_secrets.py` | każda ścieżka sekretu ma wiersz w rejestrze; żadna dodana linia nie zawiera wartości sekretu, a plik `*.example` prawdziwej wartości zmiennej o nazwie sekretu ([HOM-691](https://linear.app/pawel-linkshell-homelab/issue/HOM-691)); reguły wartości z bazy, nie z PR |
| `check_forma.py`, `forma.json` | forma commitów i opisu PR |
| `check_isolation.py`, `isolation_known.json` | izolacja modułów i lista znanych naruszeń |
| `leaf_known.json` | pliki `DEPLOY.md` modułów, które nie mają jeszcze nowej formy (dla `AGENT.md` lista jest pusta od [HOM-2003](https://linear.app/pawel-linkshell-homelab/issue/HOM-2003)) (sprawdza `check_okf.py`, [HOM-1989](https://linear.app/pawel-linkshell-homelab/issue/HOM-1989)); lista tylko się kurczy |
| `hooks/commit-msg` | ta sama kontrola formy przy każdym commicie |
| `public_text.py` | filtr treści wysyłanej na publiczny GitHub ([HOM-2029](https://linear.app/pawel-linkshell-homelab/issue/HOM-2029)) |

Cały katalog poza `test_*.py` ma klasę C: scala właściciel.

`--all` uruchamia każdą kontrolę, ale `deploy-docs` (zmiana bez dokumentacji) wymaga tego samego co zwykłe uruchomienie: gdy zwykły wybór jej nie obejmuje, `--all` też jej nie oblewa ([HOM-2133](https://linear.app/pawel-linkshell-homelab/issue/HOM-2133)).

`check_macierz_replay.py` (ręcznie w CT 103, `run_checks.py` go nie uruchamia) czeka na `macierz replay` najwyżej 1800 s; po tym czasie wypisuje `FAIL macierz replay: over the time limit…` i kończy się kodem 1. Replay 14 dni trwał 30.12.2026 ponad 8 minut, a pod skryptem ponad 600 s, więc w sesji agenta uruchom go w tle: polecenie w pierwszym planie ma limit 600 s ([HOM-2139](https://linear.app/pawel-linkshell-homelab/issue/HOM-2139)).

Wymagania: `python3`, `git` i `node` w `PATH`. Bez `node` (np. świeży Debian w WSL: `sudo apt install nodejs`) test panelu merge-guard (`test_merge_guard_web.py`) jest czerwony z komunikatem „node not found”. Tak ma być: pominięty test dałby zielony wynik bez sprawdzenia panelu ([HOM-1100](https://linear.app/pawel-linkshell-homelab/issue/HOM-1100)).

## Dane właściciela w treści na GitHubie (HOM-2029)

Repo jest publiczne, więc każdy skrypt, który wysyła tekst na GitHub, przepuszcza go przez `public_text.py`. Filtr szuka kwot, numerów rachunków (IBAN i NRB z poprawną sumą kontrolną) i numerów umów, a zwraca tylko rodzaj i numer wiersza, nigdy znaleziony tekst.

| Kto pisze | Co robi przy trafieniu |
|---|---|
| `pr-utworz` (nowy PR, `--edytuj`, `--dry-run`), węzeł `github.pr` w `silnik.py`, PR wycofania z `renowacja.py`, PR słownika z `przejecia.py` | odmawia, nic nie wysyła |
| `pr-review`, `merge-guard`, komentarze i statusy `renowacja.py` | zapisuje „Treść wstrzymana (HOM-2029): …” zamiast tekstu; nagłówek z wynikiem i znaczniki zostają, więc recenzja nie rusza drugi raz |
| hook `.claude/hooks/sekrety-wychodzace.py` | zatrzymuje polecenie `gh pr`, `gh issue` i `gh api` agenta |

Filtr nie obejmuje: kwot w USD (to koszty recenzji), liczb bez waluty, numeru umowy bez znanego sąsiedztwa (potrzebne jest „umowa”, „kontrakt” albo „polisa” razem z „nr” lub „numer”, a bez „nr”: takie słowo, „kredyt”, „pożyczka” albo nazwa banku z listy w pliku, najwyżej 4 słowa wcześniej w tym samym wierszu, i co najmniej 7 cyfr z rzędu), numeru, który bez „nr” wygląda jak data (`20261224`) albo stoi po `@` lub po słowie, które zapowiada przebieg albo commit („run”, „commit”, „main”), treści commitów i kodu, `gh` uruchomionego poza sesją agenta ani tekstów w Linear.

## Izolacja modułów (HOM-1987)

`check_isolation.py` działa przy każdej zmianie i pilnuje, żeby moduł nie sięgał do innego modułu. Czyta pliki w `kod/`. Pomija `*.md`, obrazy, `*.lock`, testy smoke i pliki `moduly.json`, które porównuje `module_contracts.py`; w testach modułów szuka tylko ścieżek w repo. Z `module.yaml` bierze tylko dane do reguł, więc cudzej nazwy w nim nie zgłosi. Reguły (od HOM-2147 wszystkie dla każdego modułu):

| Reguła | Co jest naruszeniem |
|---|---|
| `path` | katalog cudzego modułu w repo lub na hoście; w module także ścieżka `.ai/platform/…` albo `.ai/infra/…`, również w komentarzu i teście |
| `mount`, `env_file`, `file` | compose bierze plik lub folder z katalogu cudzego modułu albo spod `/opt` i `/mnt/crucial`, gdy nie należy on do tej jednostki (`/opt/<nazwa>` i `state.owns`) |
| `network`, `volume` | sieć `external`, sieć innego kontenera, wolumen `external` |
| `docker.sock` | gniazdo Dockera w compose modułu albo rodzica |
| `address` | adres i port innego modułu albo `<nazwa>.<tailnet>.ts.net` innej jednostki |
| `token` | nazwa zmiennej z sekretem innego modułu |
| `name` | nazwa innego modułu, także w identyfikatorze (`PAPERLESS_URL`, `spliit_rows`); nie jest nią etykieta z wielkiej litery („Paperless”), wiersz zaczęty od `#` lub `//` ani wartość `image:` z przestrzenią nazw rejestru (`gtstef/filebrowser@…`); obraz lokalny (`<moduł>-x:local`) jest |
| `host_op` | `host_ops` w `module.yaml` prosi o polecenie, którego nie zna `pve-op` lub `policy.toml` |

Reguła `name` i ścieżki do modułów obejmują też `.ai/infra/` i smoke. Kod rodzica (`.ai/domains/<domena>/kod/`) może wymieniać z nazwy tylko moduły ze swojego `wiring.yaml`, które mają `provides`; ich katalogi, adresy i sekrety są naruszeniem także tam. Compose jednostek platformy jest sprawdzany tylko pod kątem tego, co bierze z hosta oraz do jakich sieci i wolumenów się dołącza.

Naruszenia z dnia HOM-2147 są zamrożone w `isolation_known.json` (`plik → reguła → cel`). Potem lista tylko się kurczy:

- wpis zwalnia naruszenie tylko wtedy, gdy to samo (plik, reguła, cel) jest już w punkcie rozejścia gałęzi z `origin/main`. Dopisanie nowego wpisu niczego więc nie zwalnia: popraw kod;
- naprawione naruszenie: wpis zostaje, kontrola pokazuje ostrzeżenie (`WARN`) i kończy się kodem 0. Nie ruszaj listy w tym PR, bo to plik klasy C; martwe wpisy usuwa się w PR-ach, które i tak scala właściciel;
- przeniesienie pliku albo zmiana nazwy modułu daje nowe naruszenia, których lista nie zwolni. To samo dotyczy kafelka, Gatusa i smoke nowej aplikacji, dopóki wymieniają ją z nazwy.

Lista nie zwalnia z:

- zapisu w `/opt/pub` poza własnym podkatalogiem i dwóch modułów z tym samym `state.owns`;
- `metryki-rozmiary` bez `network_mode: none`, z `extends`, `volumes_from` lub zapisem poza własnym katalogiem;
- bloku `PUBLISHED` w `stan.py` modułu `metryki` innego niż wynik `published.py` (HOM-1996). Zgodny blok może wymieniać moduły, inny napraw przez `python3 .ai/modules/metryki/kod/published.py --write`;
- powiązań w `wiring.yaml`, które odrzuca `module_contracts.py`, i plików w `.ai/domains/_spiecie/` innych niż jego wynik. Komunikat podaje tylko miejsce; powód wypisze `python3 .ai/platform/engine/okf/kod/module_contracts.py`.

Strażnik widzi nazwy, adresy i ścieżki, a nie to, że kod zna model danych innego produktu. Tę granicę ocenia recenzja, zasada: [`okf-format.md`](../../../../okf-format.md) („Leaf or parent”).

## Hook commit-msg

Raz w każdym klonie:

```
git config core.hooksPath .ai/platform/engine/checks/kod/hooks
```

W CT 104 włącza go we wszystkich klonach `homelab-repo-sync` (HOM-790), gdzie indziej właściciel; bez tego hook nie działa. Git bez ostrzeżenia pomija hook, którego nie ma, a `core.hooksPath` jest wspólny dla wszystkich worktree klonu, więc najpierw każdy z nich musi mieć ten katalog.

## Stare ścieżki

Testy: `python3 .ai/platform/engine/checks/kod/test_run_checks.py` i pozostałe `test_*.py`.

## Wycofanie

`git revert` commita w nowym PR. Po scaleniu CI, recenzja i sesje biorą poprzednią wersję ze swojego checkoutu. Kopię `public_text.py` na hoście instaluje komponent `smoke`, więc cofa ją jego wdrożenie, nie ten katalog. Powód braku wdrożenia przez `pve-op`: [`deploy-exception.yaml`](../deploy-exception.yaml).
