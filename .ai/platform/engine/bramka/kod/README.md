# Bramka podglądu dla agentów (CT 108 `bramka`, `192.168.51.25`)

Caddy, przez który agenci AI z CT 103 i CT 104 czytają Immich, Paperless, API Proxmoxa i (wstrzymane do HOM-247) Home Assistanta **bez możliwości zapisu**; narzędzia agenta nie dostają haseł. Od [HOM-309](https://linear.app/pawel-linkshell-homelab/issue/HOM-309) bramka działa w osobnym CT bez konta agenta i bez `ssh`, więc agent nie odczyta jej danych logowania. Opis, adresy i klucze: [niżej](#bramka-podglądu-dla-agentów). Zadanie: [HOM-233](https://linear.app/pawel-linkshell-homelab/issue/HOM-233).

| Plik | Do czego |
|---|---|
| `Caddyfile` | porty 8200–8204, filtr metod, wstawianie danych logowania, log; 8205 sterowanie przeglądarką agentów, 8299 jej proxy (HOM-234); 8206 zmiany w HA (tylko CT 103, HOM-354) i jeden webhook HA powiadomień o PR-ach (`HA_WEBHOOK_PR`, HOM-1240); 8207 panel Homepage tylko do odczytu (HOM-554); 8208–8218 strony startowe 11 aplikacji bez danych logowania (fragment `podglad`, HOM-620); trasy `/zdrowie/<usługa>` poza `homeassistant` i strony 8208–8218 wczytuje z dwóch plików niżej |
| `zdrowie.caddy`, `strony.caddy` | wygenerowane trasy bez danych logowania; nie edytuje się ich ręcznie |
| `trasy.py` | tworzy oba pliki z ofert modułów (`provides` w `module.yaml`), które wiąże `.ai/domains/wiring.yaml`; bez `--write` tylko porównuje |
| `ha_admin.py` | kontener `ha-admin`: zmiany konfiguracji Home Assistant tylko z listy dozwolonych operacji (aliasy, nazwa i obszar encji, udostępnianie dla Assist, odczyt rejestrów i stanów; od HOM-357 włącz/wyłącz światło i „światło pomieszczenia”; od HOM-265 nowy obszar, obszar i nazwa urządzenia, panel „Dom”; od HOM-602 jedna stała automatyka `hom602_asus_listwa` włączająca listwę ASUS-a z webhooka i o 01:45, agent podaje tylko identyfikator webhooka; od HOM-20 ta sama operacja zapisuje też `hom020_asus_listwa_wylacz`: wyłączenie listwy z drugiego webhooka, odrzucane przez HA w oknie 01:40–05:00), WebSocket HA z tokenem administratora; log zmian `/var/log/bramka/ha-admin.log` (HOM-354) |
| `ha-admin` | polecenie agentów (tylko CT 103, z kopii repo, nic się nie instaluje): wysyła jedną dozwoloną operację do `ha_admin.py` przez port 8206 |
| `docker-compose.yml` | kontener `caddy` (tylko odczyt systemu plików, bez uprawnień) i `przegladarka` (Playwright MCP w sieci wewnętrznej bez wyjścia); porty na `192.168.51.25` |
| `bramka.service` | usługa systemd: `docker compose up` z `/usr/local/lib/bramka` i `/etc/bramka/bramka.env`; restart wczytuje nowy `.env` |
| `53bramka-docker` | `unattended-upgrades` aktualizuje też Dockera z `download.docker.com` |
| `manifest.json` | pliki dla `ssh pve-op deploy bramka` (z `origin/main`; bez `.env`) |
| `utworz-ct.sh` | jednorazowo na `pve` (root): tworzy CT 108, uruchamia `ct/setup.sh`, kopiuje `.env` z CT 101, włącza `unattended-upgrades` |
| `ct/setup.sh` | w CT: Docker z oficjalnego repozytorium (wspólny `instaluj-docker-apt.sh` z [`docker/kod`](../../../../infra/compute/docker/kod/README.md), wgrywany przez `utworz-ct.sh`), rotacja logów, wyłączony `ssh`, pliki i usługa |
| `.env.example` | nazwy zmiennych; wartości tylko w `/etc/bramka/bramka.env` (root, `0600`) |
| (poza repo bramki) | konto Paperlessa `bramka` (tylko `view_*`) tworzy skrypt `.ai/modules/paperless/kod/konto-podgladu.py` z `KONTO=bramka`, w CT 101 ([Wdrożenie](#wdrożenie)) |

## Bramka podglądu dla agentów

Agenci AI (sesje Claude w CT 103, Orca w CT 104) oglądają usługi homelabu **tylko do odczytu**. Bramka to osobny Caddy w CT 108 `bramka` (`192.168.51.25`, [HOM-309](https://linear.app/pawel-linkshell-homelab/issue/HOM-309)), który sam trzyma dane logowania i przepuszcza wyłącznie odczyt. Narzędzia agenta nie dostają żadnego hasła ani klucza aplikacji. Wyjątek opisuje sekcja [Ograniczenia](#ograniczenia). Projekt: [Jedno logowanie i podgląd dla agentów](../../../../modules/pocket-id/kod/README.md#jedno-logowanie-i-podgląd-dla-agentów), zadanie [HOM-233](https://linear.app/pawel-linkshell-homelab/issue/HOM-233).

### Adresy

| Usługa | Adres dla agenta | Dane logowania dokłada bramka |
|---|---|---|
| Stan bramki (bez tokenu) | [http://192.168.51.25:8200/zdrowie](http://192.168.51.25:8200/zdrowie) | — |
| Testy zdrowia aplikacji (bez tokenu, [HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)) | `http://192.168.51.25:8200/zdrowie/<usługa>`: `homepage`, `hoststats`, `immich`, `paperless`, `firefly`, `firefly-api`, `poczta`, `jellyfin`, `navidrome`, `spliit`, `filebrowser`, `homeassistant`, `beszel`, `gatus`, `pocket-id`, `sso` (oauth2-proxy `/ping`, [HOM-317](https://linear.app/pawel-linkshell-homelab/issue/HOM-317)), `pytania` (lista modeli, bez pytania do Claude'a, [HOM-315](https://linear.app/pawel-linkshell-homelab/issue/HOM-315)) | żadne: bramka usuwa `Authorization` i ciasteczka, każda nazwa to jedna stała ścieżka zdrowia, tylko `GET`/`HEAD` |
| Immich | `http://192.168.51.25:8201` | klucz API z samymi uprawnieniami `*.read` oraz `asset.view` i `asset.download` (miniatury i oryginały, też tylko odczyt) |
| Paperless-ngx | `http://192.168.51.25:8202` | token konta `bramka` (tylko `view_*`) |
| Proxmox VE Lenovo (API) | `http://192.168.51.25:8203` | token `bramka@pve!podglad`, rola `PVEAuditor` |
| Home Assistant (API) | `http://192.168.51.25:8204` | token użytkownika `bramka` (bez administratora), od 05.12.2026 ([HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)); zapis → `403` |
| Zmiany w Home Assistant (tylko CT 103) | `http://192.168.51.25:8206/ha` (`POST`, polecenie WebSocket HA jako JSON; narzędzie `.ai/platform/engine/bramka/kod/ha-admin`) | token administratora HA — tylko operacje z listy, patrz [niżej](#zmiany-w-home-assistant) ([HOM-354](https://linear.app/pawel-linkshell-homelab/issue/HOM-354)); bez tokenu `503` |
| Przeglądarka dla agentów (MCP) | `http://192.168.51.25:8205/mcp` | — (przeglądarka otwiera tylko porty 8200–8204 i 8207–8218, patrz [niżej](#przeglądarka-dla-agentów)) |
| Panel Homepage (CT 109, [HOM-554](https://linear.app/pawel-linkshell-homelab/issue/HOM-554)) | `http://192.168.51.25:8207` | żadne: panel w LAN nie ma logowania; tylko `GET`/`HEAD`, bramka usuwa `Authorization` i ciasteczka |
| Strony startowe aplikacji bez danych logowania ([HOM-620](https://linear.app/pawel-linkshell-homelab/issue/HOM-620)) | `8208` Navidrome, `8209` Jellyfin, `8210` poczta (webmail), `8211` Pocket ID, `8212` wiedza (karty OKF), `8213` Firefly III, `8214` Spliit, `8215` zdrowie (Grafana), `8216` FileBrowser, `8217` Immich Power Tools, `8218` Langfuse | żadne: aplikacja z logowaniem pokazuje tylko formularz logowania (testy e2e, poziom A); tylko `GET`/`HEAD`, bramka usuwa `Authorization` i ciasteczka w obie strony |

Agent wysyła nagłówek `Authorization: Bearer <token agenta>` (CT 103: plik `~/.config/homelab/bramka-token`, CT 104: `~dev/.config/homelab/bramka-token`). Każdy host ma własny token ([HOM-592](https://linear.app/pawel-linkshell-homelab/issue/HOM-592), patrz [Tokeny agentów](#tokeny-agentów)). Przykład:

```bash
curl -s -H "Authorization: Bearer $(cat ~/.config/homelab/bramka-token)" http://192.168.51.25:8202/api/documents/?page_size=1
```

### Jak działa

Każde zapytanie przechodzi cztery sprawdzenia, po kolei:

1. **Skąd** — tylko CT 103 (`192.168.51.15`) i CT 104 (`192.168.51.16`). Inaczej `403`.
2. **Token agenta** — token tego hosta (token CT 103 działa tylko z CT 103, token CT 104 tylko z CT 104) — inaczej `401`.
3. **Tylko odczyt** — `GET` i `HEAD`, a dla Immicha także wyszukiwanie przez `POST` (`/api/search/metadata`, `/smart`, `/random`, `/statistics`). `PUT`, `PATCH`, `DELETE`, każdy inny `POST`, nagłówki „nadpisz metodę” i WebSocket (`Upgrade`) → `403` z tekstem „Bramka podglądu: tylko odczyt”.
4. **Dane logowania** — jeśli bramka nie ma jeszcze klucza do usługi, odpowiada `503` („brak danych logowania do usługi”).

Bramka usuwa nagłówek `Authorization` i ciasteczka agenta, dokłada własne dane tylko do odczytu i usuwa `Set-Cookie` z odpowiedzi. Dwie niezależne blokady:

- **Konto tylko do odczytu w aplikacji** — podstawa. Nawet zapytanie, które przeszłoby przez bramkę, nic nie zmieni.
- **Filtr metod w bramce** — chroni też przed aplikacją, która coś zmienia przez `POST`, którego nie przewidzieliśmy.

Home Assistant nie ma roli tylko do odczytu: każdy użytkownik może sterować urządzeniami (`POST /api/services/...`). Dla HA jedyną blokadą jest więc filtr metod w bramce.

Każde zapytanie trafia do logu `/var/log/bramka/dostep.log` w CT 108 (JSON, 5 plików po 10 MiB). Nagłówek `Authorization` Caddy zapisuje jako `REDACTED`, a pole `agent` mówi, czyim tokenem przyszło zapytanie: `ct103`, `ct104`, `przegladarka` (przeglądarka agentów), `ct103-wspolny`/`ct104-wspolny` (host jeszcze bez własnego tokenu) albo puste (brak tokenu). Odmowy to wpisy ze `"status":403`.

Agent nie ma dostępu do CT 108, więc stan i dziennik usługi czyta przez `pve-op`:

```bash
ssh pve-op status 108 bramka.service
ssh pve-op logs 108 bramka.service
```

Właściciel (na `pve`): `pct exec 108 -- grep -c '"status":403' /var/log/bramka/dostep.log`.

### Zmiany w Home Assistant

Właściciel nie chce klikać w HA, więc agent sam zmienia część konfiguracji ([HOM-354](https://linear.app/pawel-linkshell-homelab/issue/HOM-354)). To jedyny port bramki, który zapisuje.

- **Kto**: tylko sesje Claude'a w CT 103 (`192.168.51.15`), z tokenem agenta. CT 104 (Orca) i przeglądarka agentów dostają odmowę (przeglądarka sięga tylko portów `8200`–`8204` i `8207`–`8218`).
- **Jak**: `POST http://192.168.51.25:8206/ha` z jednym poleceniem [WebSocket HA](https://developers.home-assistant.io/docs/api/websocket) w JSON, np. `{"type": "config/area_registry/update", "area_id": "living_room", "aliases": ["salon"]}`. Kontener `ha-admin` w CT 108 sprawdza polecenie i wysyła je do HA z tokenem administratora `HA_ADMIN_TOKEN`, którego agent nigdy nie widzi.
- **Webhook powiadomień o PR-ach** ([HOM-1240](https://linear.app/pawel-linkshell-homelab/issue/HOM-1240)): `POST http://192.168.51.25:8206/api/webhook/<id>` idzie do HA bez danych logowania, ale tylko dla identyfikatora zapisanego w CT 108 (`HA_WEBHOOK_PR` w `/etc/bramka/bramka.env`; puste = żaden). Inny identyfikator, inna metoda lub inna ścieżka `/api/…` → `403` „Bramka podglądu: …”. Korzysta z tego `pr-powiadomienia` w CT 103, bo zapora agentów nie wpuszcza CT 103 do HA.
- **Dozwolone** (wszystko inne, także dodatkowe pola, → `403` „Bramka podglądu: …”):

| Polecenie | Pola | Do czego |
|---|---|---|
| `config/area_registry/list`, `config/device_registry/list`, `config/entity_registry/list`, `homeassistant/expose_entity/list`, `get_states` | — | odczyt obszarów, urządzeń, encji, tego, co widzi Assist, i stanów świateł (`get_states` bramka zawęża do `light.…`: stan, nazwa, jasność i barwa: `color_mode`, `supported_color_modes`, `color_temp_kelvin`, `min/max_color_temp_kelvin`; do tego sceny inteligentne Hue z `is_active`, czujniki „Barwa …” i przełączniki „Światło adaptacyjne …”; do diagnozy listwy ASUS-a tylko odczyt: gniazdko `switch.aqara_power_plug_h2_eu_2` (stan, `last_changed`) i obie automatyki listwy (stan, `last_triggered`), [HOM-1471](https://linear.app/pawel-linkshell-homelab/issue/HOM-1471); [HOM-651](https://linear.app/pawel-linkshell-homelab/issue/HOM-651), [HOM-652](https://linear.app/pawel-linkshell-homelab/issue/HOM-652)) |
| `config_entries/get` | `domain` = `template` | lista pomocników szablonu (światła pomieszczeń) |
| `config/area_registry/update` | `area_id`, `aliases` | aliasy obszaru (nazwy dla asystenta głosowego, np. „salon”) |
| `config/entity_registry/update` | `entity_id`, `aliases`, `area_id` i/lub `name` | aliasy i nazwa encji, przypisanie encji do obszaru |
| `call_service` | `domain` = `light` lub `switch`, `service` = `turn_on`/`turn_off`, `target` = `{"entity_id": [light.…]}` albo `[switch.swiatlo_adaptacyjne_…]`, opcjonalnie `service_data` (tylko `light.turn_on`: `color_temp_kelvin` 2000–6535, `brightness_pct` 1–100) | włączenie lub wyłączenie świateł, przekaźników i światła adaptacyjnego; barwa i jasność do sprawdzania odczytem (HOM-357, [HOM-651](https://linear.app/pawel-linkshell-homelab/issue/HOM-651)) |
| `bramka/swiatlo_pomieszczenia` | `nazwa` („Światło …”), `przekazniki`, `lampy` (encje `light.…`) | światło pomieszczenia: pomocnik szablonu światła, który bramka buduje sama (niżej); ta sama nazwa drugi raz = nowe ustawienia istniejącego pomocnika (encja, obszar, aliasy i udostępnienie zostają; [HOM-477](https://linear.app/pawel-linkshell-homelab/issue/HOM-477)) |
| `bramka/barwa_pomieszczenia` | `nazwa` („Barwa …”), `swiatlo` (`light.swiatlo_…`) | czujnik barwy światła pomieszczenia w K, widoczny dla asystenta ([HOM-651](https://linear.app/pawel-linkshell-homelab/issue/HOM-651)) |
| `bramka/swiatlo_adaptacyjne` | `nazwa` („Światło adaptacyjne …”), `swiatlo` (`light.swiatlo_…`), `scena` (scena inteligentna Hue, np. „Światło naturalne”) | przełącznik światła adaptacyjnego pomieszczenia ([HOM-652](https://linear.app/pawel-linkshell-homelab/issue/HOM-652), niżej) |
| `bramka/swiatlo_pomieszczenia/usun` | `entry_id` | usunięcie pomocnika, tylko z tytułem „Światło …” lub „Barwa …” |
| `homeassistant/expose_entity` | `assistants` = `["conversation"]`, `entity_ids`, `should_expose` | udostępnienie encji dla Assist (tylko lokalny asystent, nigdy Alexa ani Google) |
| `config/area_registry/create` | `name` | nowy obszar (np. „Outdoor”; [HOM-265](https://linear.app/pawel-linkshell-homelab/issue/HOM-265)) |
| `config/device_registry/update` | `device_id`, `area_id` i/lub `name_by_user` | obszar i nazwa urządzenia (HOM-265) |
| `lovelace/dashboards/list`, `lovelace/dashboards/create` | tylko panel `dashboard-dom` o tytule „Dom” (ikona `mdi:…`, nie tylko dla administratora) | lista paneli i utworzenie panelu „Dom” (HOM-265) |
| `lovelace/config`, `lovelace/config/save` | `url_path` = `dashboard-dom`, `config` (`title`, `views`) | odczyt i zapis panelu „Dom”: tylko wbudowane karty bez `iframe`/`webpage`/`markdown`, bez wywołań usług, adresów i szablonów; akcje tylko „więcej informacji”, „przełącz”, „przejdź” (HOM-265; w logu tylko skrót i rozmiar) |

- **Nie da się**: zmienić nazwy ani usunąć obszaru (utworzyć nowy można od HOM-265), wywołać innej usługi niż włącz/wyłącz światło (np. zamek, gniazdko, scena), ruszyć automatyzacji, dodatków, użytkowników ani zrestartować HA.
- **Światło pomieszczenia** ([HOM-357](https://linear.app/pawel-linkshell-homelab/issue/HOM-357)): lampy Hue są zasilane przez przekaźniki Aqara. Agent podaje tylko nazwę i encje; bramka sama tworzy przez kreator HA (Ustawienia → Pomocnicy → Szablon → Światło) światło, które:
  - **włącza**: przekaźniki → (gdy były wyłączone) 2 s → czeka do 30 s, aż lampy Hue wrócą do sieci → włącza lampy;
  - **wyłącza**: tylko przekaźniki (lampy zachowują stan „włączone”, więc klawisz ścienny dalej je zapala);
  - **jest włączone**, gdy działa któryś przekaźnik i nie wszystkie lampy są wyłączone;
  - **ściemnia** ([HOM-477](https://linear.app/pawel-linkshell-homelab/issue/HOM-477)): jasność to średnia z włączonych lamp; zmiana jasności zasila przekaźniki jak przy włączaniu i ustawia tę jasność na lampach. Bez tego HA traktował światło jako tylko wł./wył. i pomijał jasność.
  - **zmienia barwę** ([HOM-651](https://linear.app/pawel-linkshell-homelab/issue/HOM-651)): barwa to średnia z włączonych lamp (2000–6535 K); zmiana barwy zasila przekaźniki jak przy włączaniu i ustawia tę barwę (i jasność, gdy przyszła razem) na lampach. Bez tego HA pomijał barwę z `HassLightSet`, a narzędzie i tak zgłaszało sukces.
- **Barwa dla asystenta** ([HOM-651](https://linear.app/pawel-linkshell-homelab/issue/HOM-651)): narzędzie `GetLiveContext` w HA pokazuje u świateł tylko jasność, nigdy barwy. Dlatego każde „Światło <pokój>” ma czujnik „Barwa <pokój>” (K, pomocnik szablonu; pusty, gdy światło jest wyłączone albo świeci kolorem), udostępniony dla Assist w tym samym obszarze.
- **Światło adaptacyjne** ([HOM-652](https://linear.app/pawel-linkshell-homelab/issue/HOM-652)): przełącznik „Światło adaptacyjne <pokój>” włącza światło pomieszczenia i scenę inteligentną Hue „Światło naturalne” tego pokoju; barwę i jasność w ciągu dnia zmienia mostek Hue (tak jak w aplikacji Hue). Stan = scena aktywna i światło włączone. Ręczna zmiana barwy lub jasności (głosem albo w aplikacji) zatrzymuje scenę w mostku, więc przełącznik sam przechodzi na „wyłączony”. Wyłączenie zatrzymuje lampy na bieżącej barwie. Bez nowych dodatków (HACS): aktualizacje razem z HA i oprogramowaniem mostka Hue.
  Agent nie wysyła własnych akcji ani szablonów, więc przez ten port nie uruchomi niczego poza światłami.
- **Automatyzacje z repozytorium** ([HOM-421](https://linear.app/pawel-linkshell-homelab/issue/HOM-421)): operacja `bramka/automatyka` z samą nazwą (`.ai/platform/engine/bramka/kod/ha-admin automatyka pranie`). Brama czyta `.ai/platform/engine/bramka/kod/automatyki/<nazwa>.json` (pranie, suszenie, zmywanie, piekarnik, sciemniacze), zapisuje ją przez REST API HA; automatyzacja o tym samym tytule zachowuje swoje id (bez duplikatu), nowa dostaje id `homelab_<nazwa>`. Agent nie wysyła treści automatyzacji. Nowy plik wymaga wpisu w `.ai/platform/engine/bramka/kod/manifest.json` i `ssh pve-op deploy bramka`. Dopasowanie idzie po tytule: automatyzacja przemianowana w HA nie zostanie znaleziona i powstanie druga, `homelab_<nazwa>` (starą trzeba wtedy usunąć ręcznie).
- **Log**: każda zmiana i każda odmowa trafia do `/var/log/bramka/ha-admin.log` w CT 108 (JSON: czas, polecenie, cel, pola, wynik; bez tokenów). Właściciel: `pct exec 108 -- tail /var/log/bramka/ha-admin.log`.
- **Token**: `HA_ADMIN_TOKEN` to token długoterminowy konta administratora HA w CT 108 `/etc/bramka/bramka.env`; czyta go tylko kontener `ha-admin`. Kroki wymiany: [rejestr sekretów](../../../services/vaultwarden/kod/README.md#rejestr-sekretów-homelabu), wiersz „Token administratora HA dla drzwi zapisu bramki” ([HOM-593](https://linear.app/pawel-linkshell-homelab/issue/HOM-593)).
- **Odpowiedzi**: `200` wynik, `400` zły JSON lub wartość, `401` brak tokenu agenta, `403` spoza listy, `422` HA odrzucił polecenie, `502` HA nie odpowiada lub odrzucił token, `503` brak `HA_ADMIN_TOKEN`.

Narzędzie agenta (CT 103):

```bash
.ai/platform/engine/bramka/kod/ha-admin obszary                          # area_id, nazwa, aliasy
.ai/platform/engine/bramka/kod/ha-admin encje --obszar living_room --domena light
.ai/platform/engine/bramka/kod/ha-admin alias-obszaru living_room salon "pokój dzienny"
.ai/platform/engine/bramka/kod/ha-admin alias-encji light.lampa @nazwa "lampa stojąca"
.ai/platform/engine/bramka/kod/ha-admin obszar-encji light.lampa living_room
.ai/platform/engine/bramka/kod/ha-admin udostepnij light.lampa
.ai/platform/engine/bramka/kod/ha-admin nazwa-encji light.aqara_1 "Przekaźnik salon"
.ai/platform/engine/bramka/kod/ha-admin stany --domena light --wzor hue
.ai/platform/engine/bramka/kod/ha-admin swiatlo wylacz light.aqara_1
.ai/platform/engine/bramka/kod/ha-admin swiatlo-pomieszczenia "Światło salon" --przekaznik light.aqara_1 --lampa light.hue_1 --lampa light.hue_2
.ai/platform/engine/bramka/kod/ha-admin swiatla-pomieszczen               # entry_id, tytuł
.ai/platform/engine/bramka/kod/ha-admin usun-swiatlo-pomieszczenia ENTRY_ID
.ai/platform/engine/bramka/kod/ha-admin nowy-obszar Outdoor
.ai/platform/engine/bramka/kod/ha-admin obszar-urzadzenia DEVICE_ID kitchen      # „-” = bez obszaru
.ai/platform/engine/bramka/kod/ha-admin nazwa-urzadzenia DEVICE_ID "Gniazdko lodówki"
.ai/platform/engine/bramka/kod/ha-admin panel-dom --zapisz panel.json        # panel „Dom” (tworzy, jeśli go nie ma)
```

### Przeglądarka dla agentów

Agent może obejrzeć stronę usługi tak jak człowiek: Chromium w kontenerze `przegladarka` (obraz `mcr.microsoft.com/playwright/mcp`, [Playwright MCP](https://github.com/microsoft/playwright-mcp)) w stosie bramki. Agent czyta stronę jako **drzewo dostępności** (nagłówki, przyciski, tabele, teksty), a zrzut ekranu robi tylko wtedy, gdy wygląd ma znaczenie. Zadanie: [HOM-234](https://linear.app/pawel-linkshell-homelab/issue/HOM-234).

- **Sterowanie**: `http://192.168.51.25:8205/mcp` (MCP przez HTTP). Te same zasady co porty danych: tylko CT 103 i CT 104, z tokenem agenta.
- **Co widzi przeglądarka**: tylko porty bramki `8200`–`8204`, `8207` (panel) i `8208`–`8218` (strony startowe aplikacji, HOM-620), pod tymi samymi adresami co agent (`http://192.168.51.25:8202/…`). Przeglądarka siedzi w wewnętrznej sieci Dockera bez trasy do LAN i internetu, bez DNS i bez dostępu do samego CT 108. Każde jej zapytanie idzie przez proxy bramki (`:8299`, port nieopublikowany), które przepuszcza wyłącznie zwykłe HTTP do portów `8200`–`8204` i `8207`–`8218` i dokłada token agenta. Wszystko inne (internet, inne porty LAN, HTTPS) dostaje odmowę „Bramka podglądu: przeglądarka agentów sięga tylko bramki”.
- **Panel Homepage** (`http://192.168.51.25:8207/`, [HOM-554](https://linear.app/pawel-linkshell-homelab/issue/HOM-554)): wygląd panelu po zmianie (zrzuty 1440 i 390 px) sprawdza agent, nie właściciel. Wiersze, które `custom.js` pobiera wprost z hoststats (`192.168.51.26:8080`) i z claude-gate (przełącznik, ASUS), przeglądarka widzi puste: proxy ich nie przepuszcza. Przez `8207` widać wszystko, co panel zwraca na `GET`, także dane widżetów (`/api/services/proxy`). Stron `/audyt/` tu nie ma: podaje je Caddy w CT 107 ([HOM-2007](https://linear.app/pawel-linkshell-homelab/issue/HOM-2007)).
- **Tylko odczyt**: kliknięcie w przycisk „Zapisz” wyśle `POST`, który bramka odrzuci jak każdy inny zapis.
- **Profil w pamięci** (`--isolated`): każda sesja agenta dostaje czystą przeglądarkę, nic nie zostaje na dysku.
- **Limity**: 1,5 GiB pamięci, 512 procesów; jedna sesja to ok. 300 MiB.

Podłączenie w CT 103 (raz, konto `claude`; token czytany z pliku przy każdym połączeniu):

```bash
claude mcp add-json -s user przegladarka '{"type":"http","url":"http://192.168.51.25:8205/mcp","headersHelper":"printf '"'"'{\"Authorization\":\"Bearer %s\"}'"'"' \"$(cat ~/.config/homelab/bramka-token)\""}'
claude mcp get przegladarka
```

W CT 104 (Orca) serwer `przegladarka` rejestruje sam `homelab-mcp-przegladarka` (wołany przez `homelab-repo-sync` co 5 min), o ile istnieje `~dev/.config/homelab/bramka-token`.

Bez MCP (skrypt, przebieg Orca): `python3 .ai/platform/services/smoke/kod/e2e.py --pokaz http://192.168.51.25:8202/` wypisuje drzewo dostępności strony.

Testy: `python3 .ai/platform/services/smoke/kod/e2e.py` — dla każdej usługi „strona się otwiera i pokazuje oczekiwany element” (Immich, Paperless, PVE, HA, stan bramki; usługa bez danych logowania w bramce = ⏭️) oraz trzy próby wyjścia poza bramkę (internet, inny port LAN, HTTPS), które muszą skończyć się odmową. Te testy wchodzą też do `smoke.py` (stos `przegladarka`), czyli do kafelka „Testy działania”. Znany, zaparkowany błąd można wpisać w `.ai/platform/services/smoke/kod/smoke.json` pod `oczekiwane` (stos → test → powód); pokazuje się wtedy jako ⏭️. Dziś lista jest pusta. Strony budowane w przeglądarce (Immich) mają pusty snapshot zaraz po otwarciu, więc `e2e.py` robi kolejne snapshoty do 10 s, aż strona coś pokaże ([HOM-310](https://linear.app/pawel-linkshell-homelab/issue/HOM-310)).

Od [HOM-561](https://linear.app/pawel-linkshell-homelab/issue/HOM-561) strona przechodzi test tylko wtedy, gdy konsola nie ma błędów tej usługi, a żadne zapytanie do niej nie kończy się błędem ani odpowiedzią 5xx. Na każdej stronie aplikacji przeglądarka wysyła też POST, PUT i DELETE na nieistniejącą ścieżkę `/zz-e2e-zapis`. Każde z nich musi dostać 403 od bramki. Testy nie klikają i nie logują się. Błędy innych adresów (ikony z CDN, inne hosty LAN) to skutek odcięcia przeglądarki, więc się nie liczą. Odpowiedzi 4xx też nie: aplikacja bez logowania często dostaje 401. `e2e.py --stos <stos>` uruchamia testy jednego stosu, a `wdroz.py` robi to po każdym wdrożeniu. Mapa stos → strony to `STOSY` w `e2e.py`. Stosy bez testów mają powód w `BEZ_E2E`, a `test_smoke.py` nie przepuści stosu ani komponentu, który nie jest na żadnej z tych list.

### Ograniczenia

- **Dane logowania bramki są poza agentem** ([HOM-309](https://linear.app/pawel-linkshell-homelab/issue/HOM-309), wariant A): bramka działa w osobnym CT 108 bez konta agenta i bez `ssh`, a plik `/etc/bramka/bramka.env` (root, `0600`) czyta tylko root. Do 15.11.2026 bramka stała w CT 101, gdzie agent z `ssh docker` mógł odczytać jej `.env`; klucze z tamtego okresu (Immich `*.read`, Paperless `view_*`, PVE `PVEAuditor`) i tak nie pozwalały na zapis, a ich wymiana jest opcjonalna. Token HA (użytkownik `bramka` bez administratora) bramka dostała 05.12.2026, gdy zapora agentów już działała ([HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)).
- **Zapora agentów działa od 05.12.2026** ([HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)): CT 103 i CT 104 sięgają w LAN tylko bramki i wyjątków z [`.ai/platform/engine/zapora-agentow/kod`](../../zapora-agentow/kod/README.md), a porty usług wprost (np. Immich `:2283`) dostają odmowę. Narzędzia agentów czytają przez bramkę (testy smoke, `paragony.py`, `pve-diag` w CT 104). Wyjątki poza bramką: DNS, Paperless MCP `:8130`, `ssh docker` i Firefly `:8100` z CT 103, `ssh pve-op`, ssh do CT 109 (`ssh krytyczne` z CT 103, `sejf-tunel` z CT 104).
- **`ssh docker` z CT 103 zostaje** (decyzja właściciela 05.12.2026): daje pełny dostęp do CT 101, czyli do danych aplikacji, ale nie do danych logowania bramki (CT 108). Odcięcie dopiero po przeniesieniu skryptów na `docker-op`.
- **Tailscale w CT 104**: CT 104 jest w tailnecie, a tam aplikacje mają własne węzły. Zapora PVE tego nie widzi; zamykają to reguły dostępu (ACL) w panelu Tailscale.
- **Strony WWW** (nie API): Paperless, PVE i Home Assistant logują przeglądarkę własnym formularzem i ciasteczkiem sesji, a bramka ciasteczek nie przepuszcza. Przeglądarka agentów pokaże więc ich stronę logowania, a dane czyta się przez API. Tak samo Immich: aplikacja WWW sama sprawdza swoje ciasteczko logowania i bez niego przechodzi na `/auth/login`; klucza API bramki (`x-api-key`) nie używa. Test `immich strona` sprawdza więc stronę logowania Immicha („Login - Immich”), a zdjęcia i albumy agent czyta przez API (`/api/...`). Przepuszczanie ciasteczek sesji nie wchodzi w grę: sesja pozwala na zapis ([HOM-310](https://linear.app/pawel-linkshell-homelab/issue/HOM-310)).
- **PBS na ASUSie** nie jest w bramce: ASUS działa tylko ok. 01:00–04:47. Dopiszemy go, gdy agent będzie potrzebował podglądu kopii (token z rolą `Audit`).
- Kolejna usługa bez danych logowania w bramce:
  1. Oferta `kind: url` z polem `health` w `module.yaml` usługi i jej nazwa w `exports` pliku `wiring.yaml` jej domeny. Nazwa oferty jest nazwą trasy `/zdrowie/<nazwa>`.
  2. Wiersz w `.ai/domains/wiring.yaml`: powiązanie `platform/engine/bramka/health`, a dla strony startowej także `platform/engine/bramka/start-pages`. Stronę dopisz **na końcu** listy, bo porty idą po kolei od `8208`. Lista mieści 11 stron; przy dwunastej skrypt odmawia i podaje, gdzie podnieść zakres portów.
  3. `python3 .ai/platform/engine/okf/kod/module_contracts.py --write`, potem `python3 .ai/platform/engine/bramka/kod/trasy.py --write`, adres w liście w `.ai/platform/engine/bramka/kod/test_trasy.py`, test w `.ai/platform/services/smoke/kod/smoke.py` i wiersz tutaj.
- Kolejna usługa z danymi logowania w bramce: blok portu w `.ai/platform/engine/bramka/kod/Caddyfile`, test w `.ai/platform/services/smoke/kod/smoke.py` i wiersz tutaj.

### Wdrożenie

CT 108 `bramka` (Debian 13, nieuprzywilejowany, Docker z repozytorium `download.docker.com`). Pliki z `.ai/platform/engine/bramka/kod` leżą w `/usr/local/lib/bramka`, a usługa `bramka.service` uruchamia `docker compose` z plikiem `/etc/bramka/bramka.env`. W CT nie ma konta agenta ani serwera `ssh`.

- **Stan i dziennik**: `ssh pve-op status 108 bramka.service`, `ssh pve-op logs 108 bramka.service`.

Konto Paperlessa `bramka` (tylko `view_*`) tworzy agent skryptem `.ai/modules/paperless/kod/konto-podgladu.py` z `KONTO=bramka` (`ssh docker 'cd /opt/paperless && docker compose exec -T -e KONTO=bramka webserver python3 manage.py shell' < .ai/modules/paperless/kod/konto-podgladu.py`, CT 101). Jego token przeszedł z CT 101 razem z `.env`. Nowy token zapisuje do `bramka.env` właściciel (na `pve`: `pct exec 101 -- sh -c 'cd /opt/paperless && docker compose exec -T webserver python3 manage.py drf_create_token bramka'`, potem `read -rs` jak w kroku 1), bo agent nie pisze do CT 108.

Kroki właściciela (klucze, których agent nie może utworzyć):

1. **Immich**: [http://192.168.51.12:2283/user-settings?isOpen=api-keys](http://192.168.51.12:2283/user-settings?isOpen=api-keys) → „Nowy klucz API”, nazwa `bramka agentów`, uprawnienia: tylko pozycje kończące się na `.read` oraz `asset.view` i `asset.download` (bez nich miniatura i oryginał dają `403`). Potem na `pve` (jako root):

    ```bash
    read -rs k; printf 'IMMICH_KLUCZ=%s\n' "$k" | pct exec 108 -- sh -c 'umask 077; cat >> /etc/bramka/bramka.env'; unset k
    pct exec 108 -- systemctl restart bramka.service
    ```

2. **Proxmox VE** (na `pve`, jako root):

    ```bash
    pveum user add bramka@pve --comment "Bramka podglądu agentów (HOM-233)"
    pveum acl modify / --users bramka@pve --roles PVEAuditor
    pveum user token add bramka@pve podglad --privsep 0 --output-format json \
      | python3 -c 'import json,sys; d=json.load(sys.stdin); print("PVE_TOKEN=%s=%s" % (d["full-tokenid"], d["value"]))' \
      | pct exec 108 -- sh -c 'umask 077; cat >> /etc/bramka/bramka.env'
    pct exec 108 -- systemctl restart bramka.service
    ```

3. **Home Assistant** — w HA użytkownik `bramka` bez administratora, z „Tylko dostęp lokalny”. Zaloguj się jako `bramka`, w Profil → Bezpieczeństwo utwórz token długoterminowy. Na `pve` jako root, jedną linią (token wklejasz po `Token HA:`):

    ```bash
    read -rs -p "Token HA: " t && echo && printf 'HA_TOKEN=%s\n' "$t" | pct exec 108 -- sh -c "sed -i '/^HA_TOKEN=/d' /etc/bramka/bramka.env && cat >> /etc/bramka/bramka.env"; unset t
    pct exec 108 -- systemctl restart bramka.service
    ```

Sprawdzenie: `python3 .ai/platform/services/smoke/kod/smoke.py bramka` — odczyt każdej usługi ✅, trzy próby zapisu na usługę ✅ (`403` od bramki).

#### Tokeny agentów

[HOM-592](https://linear.app/pawel-linkshell-homelab/issue/HOM-592): każdy host agentów ma własny token, ważny tylko z jego adresu.

| Zmienna w `/etc/bramka/bramka.env` | Kto go używa | Skąd ważny | `agent` w logu |
|---|---|---|---|
| `BRAMKA_TOKEN_CT103` | CT 103 (`~/.config/homelab/bramka-token`): sesje Claude'a, smoke, renowacja, nadzorca | `192.168.51.15` | `ct103` |
| `BRAMKA_TOKEN_CT104` | CT 104 (`~dev/.config/homelab/bramka-token`): Orca, `pve-diag` | `192.168.51.16` | `ct104` |
| `BRAMKA_TOKEN` | tylko wewnątrz CT 108: proxy przeglądarki agentów (`:8299`) i kontener `ha-admin` za `:8206` | `127.0.0.1` w kontenerze Caddy | `przegladarka` |

Dopóki `BRAMKA_TOKEN_CT103` albo `BRAMKA_TOKEN_CT104` jest puste, ten host wchodzi jeszcze starym wspólnym `BRAMKA_TOKEN` (w logu `ct103-wspolny`/`ct104-wspolny`). Osobnych tokenów na rolę (smoke, renowacja, e2e) nie ma: wszystkie role CT 103 działają na jednym koncie `claude` i czytają ten sam katalog `~/.config/homelab/`, więc osobny plik niczego by nie rozdzielił ([HOM-587](https://linear.app/pawel-linkshell-homelab/issue/HOM-587)).

Ustawienie tokenów hostów (na `pve`, jako root, dopiero po wdrożeniu bramki z HOM-592). Polecenie nie wypisuje tokenów, nadpisuje pliki w CT 103 i CT 104 i od razu restartuje bramkę:

```bash
if pct exec 108 -- grep -q 'import agenci' /usr/local/lib/bramka/Caddyfile; then
  for ct in 103 104; do
    t=$(openssl rand -hex 32)
    pct exec 108 -- sed -i "/^BRAMKA_TOKEN_CT$ct=/d" /etc/bramka/bramka.env
    printf 'BRAMKA_TOKEN_CT%s=%s\n' "$ct" "$t" | pct exec 108 -- sh -c 'umask 077; cat >> /etc/bramka/bramka.env'
    u=claude; [ "$ct" = 104 ] && u=dev
    printf '%s' "$t" | pct exec "$ct" -- su "$u" -c 'umask 077; cat > ~/.config/homelab/bramka-token'
    unset t
  done
  pct exec 108 -- systemctl restart bramka.service
  pct exec 108 -- awk -F= '/^BRAMKA_TOKEN/ {print $1, (length($2) ? "set" : "empty")}' /etc/bramka/bramka.env
else
  echo "najpierw wdrożenie bramki z HOM-592"
fi
```

Potem stary wspólny token jest ważny już tylko wewnątrz CT 108; można go wymienić (`BRAMKA_TOKEN=$(openssl rand -hex 32)` tak samo jak wyżej, bez kopiowania do CT 103/104).

### Kopia i aktualizacje

- Kopia: `/etc/bramka/bramka.env` i log `/var/log/bramka` leżą na dysku CT 108, który jest w nocnym `vzdump` (`all=1`). Konfiguracja jest w repo.
- Aktualizacje: obrazy `caddy` i `playwright/mcp` (przypięte digesty) przez PR-y Renovate, które łączy właściciel (klasa C), potem `ssh pve-op deploy bramka`. WUD działa w CT 101 i nie widzi Dockera w CT 108. System CT 108 i Docker (`53bramka-docker`) aktualizuje `unattended-upgrades`; CT jest też w raporcie aktualizacji. Przeglądarka nie ma danych do kopii (profil tylko w pamięci).
- Kafelek: Homepage, strona Agenci → „Bramka podglądu” (stan z portu `8200`).
- Certyfikat CA Proxmoxa (publiczny, ważny do 2036-10-21) jest wpisany w `Caddyfile`. Po wymianie CA na `pve` (`pvecm updatecerts --force`) wpisz nowy z `GET /nodes/pve/certificates/info`.

## Instalacja (raz)

Z CT 103 (konto `claude`), ścieżką 3 (`ssh pve-ask`, zatwierdza właściciel); skrypt działa jako root na `pve`:

```bash
cd ~/homelab && git fetch -q origin && git archive origin/main .ai/platform/engine/bramka/kod .ai/infra/updates/unattended-upgrades/kod | ssh pve-ask 'set -e; rm -rf /tmp/hom309; mkdir /tmp/hom309; tar -C /tmp/hom309 -xf -; sudo bash /tmp/hom309/.ai/platform/engine/bramka/kod/utworz-ct.sh; rm -rf /tmp/hom309 # HOM-309'
```

Skrypt kończy się listą kluczy z `bramka.env` (tylko „set”/„empty”, bez wartości) i sprawdzeniem `http://192.168.51.25:8200/zdrowie`. Gdy nie ma ani `bramka.env`, ani `.env` dawnej bramki w CT 101, skrypt zatrzymuje się i podaje, jak wpisać klucze przez `read -rs`.

## Zmiany i aktualizacje

- Zmiana plików w repo (klasa C, łączy właściciel): `ssh pve-op deploy-diff bramka`, potem `ssh pve-op deploy bramka` (pliki z `origin/main`, restart `bramka.service`).
- Agent Beszela ([HOM-562](https://linear.app/pawel-linkshell-homelab/issue/HOM-562)): `beszel-agent` na `192.168.51.25:45876` (tylko klucz huba z CT 109) i `beszel-proxy` (Docker tylko do odczytu, sieć wewnętrzna). Klucz: `/usr/local/lib/bramka/beszel-agent.env` (`KEY=`, 600, wzór `beszel-agent.env.example`, tworzy właściciel). Plik musi być w CT 108 **przed** `deploy bramka`: bez `KEY` agent kończy się błędem i restartuje w pętli, więc `up --wait` w `bramka.service` się nie udaje (wdrożenie i każdy restart bramki).
- Obrazy, system, Docker i kopia: [Kopia i aktualizacje](#kopia-i-aktualizacje).

Test: `python3 .ai/platform/services/smoke/kod/smoke.py bramka` (każda usługa: odczyt działa, zapis dostaje `403`).
Zmiany w HA: `python3 .ai/platform/engine/bramka/kod/test_ha_admin.py` (lista dozwolonych operacji, na podróbce HA), na żywo testy `ha-admin` w `smoke.py bramka`.
Przeglądarka: `python3 .ai/platform/services/smoke/kod/e2e.py` (strony usług przez przeglądarkę, próby wyjścia poza bramkę odrzucone).
