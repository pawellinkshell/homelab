# Bramka podglądu dla agentów

Agenci AI (sesje Claude w CT 103, Cezar w CT 104) oglądają usługi homelabu **tylko do odczytu**. Bramka to osobny Caddy w CT 101, który sam trzyma dane logowania i przepuszcza wyłącznie odczyt. Narzędzia agenta nie dostają żadnego hasła ani klucza aplikacji. Wyjątek opisuje sekcja [Ograniczenia](#ograniczenia). Projekt: [Jedno logowanie i podgląd dla agentów](logowanie.md#bramka-podglądu-dla-agentów), zadanie [HOM-233](https://linear.app/pawel-linkshell-homelab/issue/HOM-233).

## Adresy

| Usługa | Adres dla agenta | Dane logowania dokłada bramka |
|---|---|---|
| Stan bramki (bez tokenu) | [http://192.168.51.12:8200/zdrowie](http://192.168.51.12:8200/zdrowie) | — |
| Testy zdrowia aplikacji (bez tokenu, [HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)) | `http://192.168.51.12:8200/zdrowie/<usługa>`: `homepage`, `hoststats`, `immich`, `paperless`, `firefly`, `firefly-api`, `poczta`, `jellyfin`, `navidrome`, `spliit`, `filebrowser`, `homeassistant`, `beszel`, `gatus`, `pocket-id` | żadne: bramka usuwa `Authorization` i ciasteczka, każda nazwa to jedna stała ścieżka zdrowia, tylko `GET`/`HEAD` |
| Immich | `http://192.168.51.12:8201` | klucz API z samymi uprawnieniami `*.read` oraz `asset.view` i `asset.download` (miniatury i oryginały, też tylko odczyt) |
| Paperless-ngx | `http://192.168.51.12:8202` | token konta `bramka` (tylko `view_*`) |
| Proxmox VE Lenovo (API) | `http://192.168.51.12:8203` | token `bramka@pve!podglad`, rola `PVEAuditor` |
| Home Assistant (API) | `http://192.168.51.12:8204` | token użytkownika `bramka` (bez administratora) — **wstrzymane** do [HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247), do tego czasu `503` |
| Przeglądarka dla agentów (MCP) | `http://192.168.51.12:8205/mcp` | — (przeglądarka otwiera tylko porty 8200–8204, patrz [niżej](#przeglądarka-dla-agentów)) |

Agent wysyła nagłówek `Authorization: Bearer <token agenta>` (CT 103: plik `~/.config/homelab/bramka-token`). Przykład:

```bash
curl -s -H "Authorization: Bearer $(cat ~/.config/homelab/bramka-token)" http://192.168.51.12:8202/api/documents/?page_size=1
```

## Jak działa

Każde zapytanie przechodzi cztery sprawdzenia, po kolei:

1. **Skąd** — tylko CT 103 (`192.168.51.15`) i CT 104 (`192.168.51.16`). Inaczej `403`.
2. **Token agenta** — inaczej `401`.
3. **Tylko odczyt** — `GET` i `HEAD`, a dla Immicha także wyszukiwanie przez `POST` (`/api/search/metadata`, `/smart`, `/random`, `/statistics`). `PUT`, `PATCH`, `DELETE`, każdy inny `POST`, nagłówki „nadpisz metodę” i WebSocket (`Upgrade`) → `403` z tekstem „Bramka podglądu: tylko odczyt”.
4. **Dane logowania** — jeśli bramka nie ma jeszcze klucza do usługi, odpowiada `503` („brak danych logowania do usługi”).

Bramka usuwa nagłówek `Authorization` i ciasteczka agenta, dokłada własne dane tylko do odczytu i usuwa `Set-Cookie` z odpowiedzi. Dwie niezależne blokady:

- **Konto tylko do odczytu w aplikacji** — podstawa. Nawet zapytanie, które przeszłoby przez bramkę, nic nie zmieni.
- **Filtr metod w bramce** — chroni też przed aplikacją, która coś zmienia przez `POST`, którego nie przewidzieliśmy.

Home Assistant nie ma roli tylko do odczytu: każdy użytkownik może sterować urządzeniami (`POST /api/services/...`). Dla HA jedyną blokadą jest więc filtr metod w bramce.

Każde zapytanie trafia do logu `/opt/bramka/logi/dostep.log` (JSON, 5 plików po 10 MiB). Nagłówek `Authorization` Caddy zapisuje jako `REDACTED`. Odmowy to wpisy ze `"status":403`.

```bash
ssh docker "grep -c '\"status\":403' /opt/bramka/logi/dostep.log"
```

## Przeglądarka dla agentów

Agent może obejrzeć stronę usługi tak jak człowiek: Chromium w kontenerze `przegladarka` (obraz `mcr.microsoft.com/playwright/mcp`, [Playwright MCP](https://github.com/microsoft/playwright-mcp)) w stosie bramki. Agent czyta stronę jako **drzewo dostępności** (nagłówki, przyciski, tabele, teksty), a zrzut ekranu robi tylko wtedy, gdy wygląd ma znaczenie. Zadanie: [HOM-234](https://linear.app/pawel-linkshell-homelab/issue/HOM-234).

- **Sterowanie**: `http://192.168.51.12:8205/mcp` (MCP przez HTTP). Te same zasady co porty danych: tylko CT 103 i CT 104, z tokenem agenta.
- **Co widzi przeglądarka**: tylko porty bramki `8200`–`8204`, pod tymi samymi adresami co agent (`http://192.168.51.12:8202/…`). Przeglądarka siedzi w wewnętrznej sieci Dockera bez trasy do LAN i internetu, bez DNS i bez dostępu do samego CT 101. Każde jej zapytanie idzie przez proxy bramki (`:8299`, port nieopublikowany), które przepuszcza wyłącznie zwykłe HTTP do portów `8200`–`8204` i dokłada token agenta. Wszystko inne (internet, inne porty LAN, HTTPS) dostaje odmowę „Bramka podglądu: przeglądarka agentów sięga tylko bramki”.
- **Tylko odczyt**: kliknięcie w przycisk „Zapisz” wyśle `POST`, który bramka odrzuci jak każdy inny zapis.
- **Profil w pamięci** (`--isolated`): każda sesja agenta dostaje czystą przeglądarkę, nic nie zostaje na dysku.
- **Limity**: 1,5 GiB pamięci, 512 procesów; jedna sesja to ok. 300 MiB.

Podłączenie w CT 103 (raz, konto `claude`; token czytany z pliku przy każdym połączeniu):

```bash
claude mcp add-json -s user przegladarka '{"type":"http","url":"http://192.168.51.12:8205/mcp","headersHelper":"printf '"'"'{\"Authorization\":\"Bearer %s\"}'"'"' \"$(cat ~/.config/homelab/bramka-token)\""}'
claude mcp get przegladarka
```

W CT 104 (Cezar) serwer `przegladarka` rejestruje sam `cezar-mcp-przegladarka` (wołany przez `cezar-repo-sync` co 5 min), o ile istnieje `~dev/.config/homelab/bramka-token`.

Bez MCP (skrypt, Cezar): `python3 scripts/smoke/e2e.py --pokaz http://192.168.51.12:8202/` wypisuje drzewo dostępności strony.

Testy: `python3 scripts/smoke/e2e.py` — dla każdej usługi „strona się otwiera i pokazuje oczekiwany element” (Immich, Paperless, PVE, HA, stan bramki; usługa bez danych logowania w bramce = ⏭️) oraz trzy próby wyjścia poza bramkę (internet, inny port LAN, HTTPS), które muszą skończyć się odmową. Te testy wchodzą też do `smoke.py` (stos `przegladarka`), czyli do kafelka „Testy działania”. Znany, zaparkowany błąd można wpisać w `scripts/smoke/smoke.json` pod `oczekiwane` (stos → test → powód); pokazuje się wtedy jako ⏭️. Dziś lista jest pusta. Strony budowane w przeglądarce (Immich) mają pusty snapshot zaraz po otwarciu, więc `e2e.py` robi kolejne snapshoty do 10 s, aż strona coś pokaże ([HOM-310](https://linear.app/pawel-linkshell-homelab/issue/HOM-310)).

## Ograniczenia

- **Agent z `ssh docker` może odczytać dane logowania bramki**: plik `/opt/bramka/.env` i zmienne kontenera (`docker inspect`). Dlatego bramka dostaje tylko klucze, które same nie pozwalają na zapis (Immich `*.read`, Paperless `view_*`, PVE `PVEAuditor`). Token HA czeka na odcięcie agenta od tych danych, bo użytkownik HA zawsze może sterować urządzeniami. Plan: [niżej](#plan-dane-logowania-bramki-poza-agentem).
- **Agent może jeszcze ominąć bramkę**, bo porty usług w LAN są otwarte. Narzędzia agentów już korzystają z bramki (testy smoke, `paragony.py`, `pve-diag` Cezara; [HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)). Reguły zapory PVE dla CT 103 i CT 104 są gotowe w [`deploy/zapora-agentow`](https://github.com/pawellinkshell/homelab/blob/main/deploy/zapora-agentow/README.md) (z planem testów) i czekają na włączenie przez właściciela. Wyjątki poza bramką: DNS, Paperless MCP `:8130`, `ssh docker` i Firefly `:8100` z CT 103, `ssh pve-op`. Do włączenia zapory chronią przede wszystkim konta tylko do odczytu.
- **Tailscale w CT 104**: Cezar jest w tailnecie, a tam aplikacje mają własne węzły. Zapora PVE tego nie widzi; zamykają to reguły dostępu (ACL) w panelu Tailscale.
- **Strony WWW** (nie API): Paperless, PVE i Home Assistant logują przeglądarkę własnym formularzem i ciasteczkiem sesji, a bramka ciasteczek nie przepuszcza. Przeglądarka agentów pokaże więc ich stronę logowania, a dane czyta się przez API. Tak samo Immich: aplikacja WWW sama sprawdza swoje ciasteczko logowania i bez niego przechodzi na `/auth/login`; klucza API bramki (`x-api-key`) nie używa. Test `immich strona` sprawdza więc stronę logowania Immicha („Login - Immich”), a zdjęcia i albumy agent czyta przez API (`/api/...`). Przepuszczanie ciasteczek sesji nie wchodzi w grę: sesja pozwala na zapis ([HOM-310](https://linear.app/pawel-linkshell-homelab/issue/HOM-310)).
- **PBS na ASUSie** nie jest w bramce: ASUS działa tylko ok. 01:55–04:47. Dopiszemy go, gdy agent będzie potrzebował podglądu kopii (token z rolą `Audit`).
- Kolejne usługi (Firefly, Homepage, Spliit) — dopisanie portu w `deploy/bramka/Caddyfile`, testu w `scripts/smoke/smoke.py` i wiersza tutaj.

## Plan: dane logowania bramki poza agentem

Punkt 3 [HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247). Agent ma w CT 101 grupę `docker`, a to w praktyce root w CT 101: odczyta `.env` należący do roota (`docker run -v /opt/bramka:/x`), zmienne kontenera (`docker inspect`, `docker exec`) i plik z sekretem zamontowany w kontenerze. Same uprawnienia pliku więc nie wystarczą. Dwie drogi:

| | A. Bramka w osobnym kontenerze (zalecane) | B. Agent bez grupy `docker` w CT 101 |
|---|---|---|
| Co | nowy CT (np. `bramka`, adres z puli `.16–.99`), Caddy jako usługa systemowa; agent nie ma do niego ssh. Pliki z repo instaluje `ssh pve-op deploy bramka` (z `origin/main`), stan i logi przez `pve-op status/logs`. `.env` (600, root) zapisuje tylko właściciel przez `pct exec` i `read -rs` | bramka zostaje w CT 101; konto `claude` traci grupę `docker`; to, do czego agent używa dziś `ssh docker` (logi, `docker ps`, sprawdzanie konfiguracji, zrzuty panelu, polecenia Paperlessa), przechodzi na operacje `pve-op` |
| Zmiany | nowy CT (kafelek, kopia w `vzdump`, `unattended-upgrades`), nowy komponent `pve-op`, reguły zapory na nowy adres | wiele procedur i skryptów agentów (`wdroz.py`, `zrzuty.py`, `paperless-konto.py`, opisy w `docs/`) |
| Efekt | dane logowania bramki poza agentem; `ssh docker` zostaje do pracy z aplikacjami | agent nie ma już roota w CT 101, ale traci też szybką diagnostykę |

Po wyborze i wdrożeniu: `.env` bramki z tokenem HA (punkt 4: użytkownik `bramka` bez administratora, token długoterminowy, `read -rs`) i test `smoke bramka` dla HA (odczyt ✅, trzy próby zapisu `403`).

## Wdrożenie

Stos `deploy/bramka` w CT 101 (`/opt/bramka`), wdrażany przez `pve-op app-deploy bramka`. Kroki agenta (raz):

```bash
ssh pve-op mkdir-app 101 bramka
ssh docker 'mkdir -p /opt/bramka/logi'
# token agentów: w CT 103 i w .env bramki, bez wypisywania na ekran
umask 077; t=$(openssl rand -hex 32); printf '%s\n' "$t" > ~/.config/homelab/bramka-token
printf 'BRAMKA_TOKEN=%s\n' "$t" | ssh docker 'umask 077; cat > /opt/bramka/.env'; unset t
# konto Paperlessa `bramka` (tylko view_*) i jego token prosto do .env
ssh docker 'cd /opt/paperless && docker compose exec -T webserver python3 manage.py shell' < deploy/bramka/paperless-konto.py
ssh docker 'cd /opt/paperless && t=$(docker compose exec -T webserver python3 manage.py drf_create_token bramka | grep -o "[0-9a-f]\{40\}") && printf "PAPERLESS_TOKEN=%s\n" "$t" >> /opt/bramka/.env'
python3 scripts/smoke/wdroz.py bramka     # app-deploy + smoke, wycofanie przy błędzie
```

Kroki właściciela (klucze, których agent nie może utworzyć):

1. **Immich**: [http://192.168.51.12:2283/user-settings?isOpen=api-keys](http://192.168.51.12:2283/user-settings?isOpen=api-keys) → „Nowy klucz API”, nazwa `bramka agentów`, uprawnienia: tylko pozycje kończące się na `.read` oraz `asset.view` i `asset.download` (bez nich miniatura i oryginał dają `403`). Potem w CT 101 (`pct enter 101`):

    ```bash
    read -rs k; printf 'IMMICH_KLUCZ=%s\n' "$k" >> /opt/bramka/.env; unset k
    cd /opt/bramka && docker compose up -d
    ```

2. **Proxmox VE** (na `pve`, jako root):

    ```bash
    pveum user add bramka@pve --comment "Bramka podglądu agentów (HOM-233)"
    pveum acl modify / --users bramka@pve --roles PVEAuditor
    pveum user token add bramka@pve podglad --privsep 0 --output-format json \
      | python3 -c 'import json,sys; d=json.load(sys.stdin); print("PVE_TOKEN=%s=%s" % (d["full-tokenid"], d["value"]))' \
      | pct exec 101 -- sh -c 'cat >> /opt/bramka/.env'
    pct exec 101 -- sh -c 'cd /opt/bramka && docker compose up -d'
    ```

3. **Home Assistant** — wstrzymane do [HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247) (patrz [Ograniczenia](#ograniczenia)); kroki dopiszemy tam.

Sprawdzenie: `python3 scripts/smoke/smoke.py bramka` — odczyt każdej usługi ✅, trzy próby zapisu na usługę ✅ (`403` od bramki).

## Kopia i aktualizacje

- Kopia: `/opt/bramka` (`.env`, log) leży na dysku CT 101, który jest w nocnym `vzdump` (`all=1`). Konfiguracja jest w repo.
- Aktualizacje: obraz `caddy` przez Renovate (przypięty digest) i WUD; obraz `playwright/mcp` (rejestr `mcr.microsoft.com`, którego WUD nie obsługuje) tylko przez Renovate, a WUD go pomija (`wud.watch=false`, HOM-295), więc kafelek Aktualizacje nie pokazuje „błąd odczytu: przegladarka”; system CT 101 przez `unattended-upgrades`. Przeglądarka nie ma danych do kopii (profil tylko w pamięci).
- Kafelek: Homepage, strona Agenci → „Bramka podglądu” (stan z portu `8200`).
- Certyfikat CA Proxmoxa (publiczny, ważny do 2036-10-21) jest wpisany w `Caddyfile`. Po wymianie CA na `pve` (`pvecm updatecerts --force`) wpisz nowy z `GET /nodes/pve/certificates/info`.
