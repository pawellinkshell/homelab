# Pocket ID: logowanie passkeyami

[Pocket ID](https://pocket-id.org) to dostawca tożsamości (OIDC), który loguje **tylko passkeyami** (Face ID, Touch ID, Windows Hello). Usługi domu, które umieją OIDC, będą logować przez niego ([HOM-231](https://linear.app/pawel-linkshell-homelab/issue/HOM-231), plan: [Jedno logowanie](README.md#jedno-logowanie-i-podgląd-dla-agentów)). Na razie działa sam Pocket ID: żadna usługa nie jest jeszcze do niego podpięta. Jedno logowanie dla usług bez własnego logowania (forward auth, [HOM-232](https://linear.app/pawel-linkshell-homelab/issue/HOM-232)) działa w tym stosie po włączeniu ([HOM-317](https://linear.app/pawel-linkshell-homelab/issue/HOM-317)) — sekcja [niżej](#jedno-logowanie-forward-auth).

| Pole | Wartość |
|---|---|
| Adres | **`https://lab.home:1411`** (Caddy w CT 107, własne CA, [`.ai/infra/compute/lab/kod`](../../../../.ai/infra/compute/lab/kod/README.md)) |
| Host | CT 109 `krytyczne` (od [HOM-370](https://linear.app/pawel-linkshell-homelab/issue/HOM-370), wcześniej CT 101), katalog `/opt/pocket-id` |
| Port w LAN | `192.168.51.26:1411`, tylko dla Caddy i testu zdrowia (`/healthz`); przez `http://` passkeye nie działają. `192.168.51.26:4180`: oauth2-proxy (forward auth), tylko dla Caddy, po włączeniu profilu `sso` |
| Obraz | `ghcr.io/pocket-id/pocket-id` i `quay.io/oauth2-proxy/oauth2-proxy` (wersje przypięte z digestem; Renovate + WUD) |
| Kontener | `pocket-id` jako uid 1000, `oauth2-proxy` jako uid 65532 z `read_only`; oba z `cap_drop: ALL` i `no-new-privileges` |
| Dane | `/opt/pocket-id/data` (baza SQLite `pocket-id.db`, wgrane pliki) |
| Sekret | `/opt/pocket-id/.env` (600): `POCKET_ID_ENCRYPTION_KEY`; po włączeniu forward auth też `SSO_CLIENT_ID`, `SSO_CLIENT_SECRET`, `SSO_COOKIE_SECRET`; wzór [`.env.example`](.env.example) |
| Kopia | nocny `vzdump` CT 109 (`all=1`) obejmuje `data/` i `.env` razem |
| Aktualizacje | Renovate (PR do zatwierdzenia przez właściciela, bez automatycznego merge'a) i WUD (tagi `vX.Y.Z`) |

## Czy passkeye działają bez publicznej domeny (badanie 15.11.2026)

Wniosek: **powinny działać, ale potwierdzi to dopiero test na iPhonie.**

- WebAuthn wymaga „bezpiecznego kontekstu”: HTTPS z certyfikatem, któremu urządzenie ufa. Certyfikat z naszego CA jest ważny na urządzeniu, na którym certyfikat główny „Homelab CA” jest zainstalowany **i** włączony w *Ustawienia → Ogólne → To urządzenie → Ustawienia zaufania certyfikatów* ([Apple](https://support.apple.com/en-us/102390)). Na iPhonie Pawła to już jest (HOM-230).
- RP ID passkeya to sama nazwa hosta z `APP_URL`, bez portu: `lab.home`. Port (`:1411`) jest tylko w „origin”. Specyfikacja WebAuthn nie wymaga domeny publicznej; `home` nie jest na liście sufiksów publicznych, więc `lab.home` jest poprawną „domeną rejestrowalną”. Adres IP jako RP ID nie przejdzie, dlatego tylko `https://lab.home:1411`, nigdy `https://192.168.51.24:1411`.
- Passkey jest przypisany do nazwy `lab.home` ([Pocket ID: typowe problemy](https://pocket-id.org/docs/troubleshooting/common-issues)). Zmiana nazwy później = nowe passkeye na wszystkich urządzeniach.
- Strony WWW (w przeciwieństwie do aplikacji) nie potrzebują pliku `apple-app-site-association`; ten wymóg dotyczy tylko aplikacji natywnych.
- Nie znalazłem źródła, które potwierdza albo wyklucza `.home` na iOS. Jeśli test się nie uda: logowanie kodem jednorazowym (niżej) zostaje, a decyzja o domenie wraca do właściciela.

## Pierwsze uruchomienie (raz)

Agent przygotował katalog, `data/` i `.env` w CT 101; po merge'u PR robi `ssh pve-op app-deploy pocket-id` i `ssh pve-op deploy lab`.

1. Na iPhonie (certyfikat CA zaufany) otwórz w Safari `https://lab.home:1411/setup`. Strona `/setup` działa tylko do założenia pierwszego konta.
2. Wpisz nazwę użytkownika (np. `pawel`), imię i adres e-mail, **Sign Up**.
3. **Add Passkey** → Face ID. Passkey trafia do pęku kluczy iCloud.
4. Wyloguj się i zaloguj ponownie: **Sign In** → Face ID. Działa = test passkeya zaliczony.
5. Na komputerze: zaloguj się kodem jednorazowym (niżej) i dodaj drugi passkey (*My Account → Passkeys → Add Passkey*). Kryterium: co najmniej dwa passkeye (telefon + komputer).

## Nowe urządzenie, zgubione urządzenie, odzyskanie

- **Nowe urządzenie:** na zaufanym urządzeniu *Administration → Users → ⋯ → Login Code* (albo *My Account → Login Code*), na nowym urządzeniu *Alternative Sign In Methods → Login Code*, potem *Add Passkey*.
- **Zgubione urządzenie:** *My Account → Passkeys* → usuń passkey tego urządzenia; w *Administration → Users* zakończ sesje. Passkey z iCloud usuwasz też z pęku kluczy Apple.
- **Brak żadnego passkeya (odzyskanie):** w CT 109 (`ssh krytyczne`) jednorazowy link logowania, ważny 1 godzinę:

  ```bash
  cd /opt/pocket-id
  docker compose exec pocket-id /app/pocket-id one-time-access-token pawel
  ```

  Ten link to jedyny „kod odzyskiwania”: Pocket ID nie ma kodów do wydrukowania. W sejfie zapisz notatkę „Pocket ID — odzyskanie” z tym poleceniem (bez wartości).

## Jedno logowanie (forward auth)

Usługi bez własnego logowania (Spliit, odtwarzacz wizjera, panel „Dom”, Wiedza agentów, panel admina Homepage) oraz Immich Power Tools (ma logowanie kontem Immicha, ale też trasy API bez sesji) zasłania jedno logowanie przez Pocket ID ([HOM-232](https://linear.app/pawel-linkshell-homelab/issue/HOM-232)). Stan ([HOM-317](https://linear.app/pawel-linkshell-homelab/issue/HOM-317)): Caddy zasłania Spliit, odtwarzacz wizjera, panel „Dom”, Wiedzę agentów, panel admina Homepage i Immich Power Tools, gdy tylko działa profil `sso`; kolejność włączenia niżej. Bezpośrednie porty tych aplikacji (`8120`, `1984`, `8175`, `8001`, `3001`, `3000`) zamyka zapora w CT 101 i CT 109 ([HOM-1940](https://linear.app/pawel-linkshell-homelab/issue/HOM-1940)).

**Jak działa:** przeglądarka otwiera `https://lab.home:8120` → Caddy w CT 107 pyta **oauth2-proxy** (ten stos, port `4180`), czy jest sesja → brak sesji: Caddy pobiera od oauth2-proxy przekierowanie do Pocket ID (Face ID), adres powrotu przekazuje w nagłówku `X-Auth-Request-Redirect` (Caddy nie umie zakodować adresu w `?rd=`, który gubił wszystko po pierwszym `&`) → powrót przez `https://lab.home:4180/oauth2/callback` na `https://lab.home:8120`. Sesja to zaszyfrowane ciasteczko dla nazwy `lab.home`; przeglądarka wysyła je na każdy port, więc jedno logowanie wystarcza dla wszystkich usług pod `lab.home` (30 dni).

**Dlaczego oauth2-proxy, a nie TinyAuth:** TinyAuth wylicza domenę ciasteczka, obcinając pierwszy człon nazwy, i zakłada osobne subdomeny usług; u nas wszystko jest pod jedną nazwą `lab.home` z różnymi portami, więc wyszłoby ciasteczko dla całej domeny `home`. oauth2-proxy ma wprost ustawianą domenę ciasteczka (`lab.home`), listę dozwolonych powrotów (`lab.home:*`), jeden adres powrotu z Pocket ID, PKCE i dojrzałą obsługę `forward_auth` w Caddy. Jeden mały kontener bez bazy.

| Usługa | Po włączeniu | Wyjątki (bez logowania) | Obejście do zamknięcia |
|---|---|---|---|
| Spliit | `import sso admin,rodzina` w bloku `lab.home:8120` | brak | port `192.168.51.12:8120` zamknięty zaporą CT 101; sidecar Tailscale `rozliczenia` zostaje świadomie (tylko tailnet, jedyna droga partnerki bez passkeya) |
| Odtwarzacz wizjera (go2rtc) | `import sso admin,rodzina` w bloku `lab.home:1984`; hasło `wizjer` zostaje jako druga warstwa | — | port `192.168.51.12:1984` zamknięty zaporą CT 101 |
| Panel „Dom” (Homepage rodziny) | `import sso admin,rodzina` w bloku `lab.home:3001` ([HOM-245](https://linear.app/pawel-linkshell-homelab/issue/HOM-245)) | brak | port `192.168.51.26:3001` zamknięty zaporą CT 109 |
| Homepage (panel admina) | `import sso admin` w bloku `lab.home:3000` ([HOM-337](https://linear.app/pawel-linkshell-homelab/issue/HOM-337)) | Caddy i bramka | port `3000` zamknięty zaporą CT 109 ([HOM-621](https://linear.app/pawel-linkshell-homelab/issue/HOM-621)) |
| Immich Power Tools | `import sso admin` w bloku `lab.home:8001`, potem logowanie kontem Immicha ([HOM-2040](https://linear.app/pawel-linkshell-homelab/issue/HOM-2040)) | brak | port `192.168.51.12:8001` zamknięty zaporą CT 101 |

Wyjątek dla API maszynowego w bloku usługi: `@maszyna remote_ip 192.168.51.10` + `handle @maszyna { reverse_proxy … }`, reszta w `handle { import sso … }` (wzór w [`.ai/infra/compute/lab/kod/Caddyfile`](../../../../.ai/infra/compute/lab/kod/Caddyfile)). Port opublikowany na adresie CT widzi cała sieć, więc ograniczają go reguły `DOCKER-USER` w CT 101 i CT 109 ([HOM-1940](https://linear.app/pawel-linkshell-homelab/issue/HOM-1940)).

### Włączenie

1. Właściciel w Pocket ID: *Administration → OIDC Clients → Add OIDC Client*, nazwa `Jedno logowanie (forward auth)`, *Callback URLs* `https://lab.home:4180/oauth2/callback`, *PKCE* włączone; *Allowed User Groups*: `admin` i `rodzina` (grupy z `.ai/modules/pocket-id/kod/README.md`, „Grupy i panele”; kto nie jest w żadnej, nie zaloguje się wcale). Client ID i Client Secret zapisuje w `/opt/pocket-id/.env` (`SSO_CLIENT_ID`, `SSO_CLIENT_SECRET`) przez `read -rs`. Pocket ID nie weryfikuje adresów e-mail (nie wysyła poczty), więc oauth2-proxy ma `OAUTH2_PROXY_INSECURE_OIDC_ALLOW_UNVERIFIED_EMAIL`; bez tego każde logowanie kończy się „403 Forbidden” z `email … isn't verified` w logu. O dostępie decyduje grupa, nie adres.
2. Agent w CT 101 (zrobione 19.11.2026): `SSO_COOKIE_SECRET` (`openssl rand -base64 32 | tr -- '+/' '-_'`) w `.env`, certyfikat główny w `/opt/pocket-id/homelab-ca.crt` (`curl -s http://lab.home/homelab-ca.crt`, odcisk SHA-256 porównany z HOM-230: `6A:3B:BD:53:…:09:05`). Po kroku 1: `COMPOSE_PROFILES=sso`, `ssh pve-op app-deploy pocket-id`, `curl -s http://192.168.51.26:4180/ping` = `OK`.
3. Test: `https://lab.home:4180` → Face ID → strona „Zalogowano: <e-mail>”. Potem drugie urządzenie.
4. Usługi ([HOM-317](https://linear.app/pawel-linkshell-homelab/issue/HOM-317), jeden PR): `import sso admin,rodzina` dla Spliit (`8120`), wizjera (`1984`) i panelu „Dom” (`3001`); Gatus „Jedno logowanie (oauth2-proxy)”, kafelek i smoke (`/zdrowie/sso` w bramce) na `/ping`. Merge PR dopiero po kroku 3, potem `ssh pve-op deploy lab` i `ssh pve-op deploy bramka`.
5. Po tygodniu: zamknięcie starych portów (niżej).

**Awaria Pocket ID albo oauth2-proxy:** usługi z `import sso` pod `lab.home` przestają się otwierać (502 albo pętla logowania). Do czasu zamknięcia portów działają stare adresy `http://192.168.51.12:<port>`; potem wyłączenie: usunąć `import sso` z bloku i `ssh pve-op deploy lab`.

## Przeniesienie do CT 109 (HOM-370, 22.11.2026)

Stos działał w CT 101; od [HOM-370](https://linear.app/pawel-linkshell-homelab/issue/HOM-370) jest w CT 109 `krytyczne` (`192.168.51.26`), żeby logowanie przeżyło awarię pamięci CT 101 ([HOM-359](https://linear.app/pawel-linkshell-homelab/issue/HOM-359)). Przeniesione razem: `data/`, `.env` i `homelab-ca.crt`. Adres dla ludzi się nie zmienił (`https://lab.home:1411`), więc passkeye działają dalej; zmienił się tylko cel Caddy. Stara kopia w CT 101 `/opt/pocket-id` jest zatrzymana (nie usunięta) do potwierdzenia przez właściciela.

## Aktualizacje

Obrazy (`pocket-id`, `oauth2-proxy`) śledzą Renovate i WUD, ale aktualizacja **nie wdraża się sama** (stos nie jest w `AUTO` w `.ai/platform/services/smoke/kod/renowacja.py`, powód w `RECZNE`, [HOM-420](https://linear.app/pawel-linkshell-homelab/issue/HOM-420)): Pocket ID przy starcie migruje bazę SQLite, a `app-rollback` przywraca tylko pliki compose, więc automatyczne wycofanie uruchomiłoby stary obraz na nowej bazie; awaria blokuje logowanie do wszystkich usług za `import sso`. PR Renovate scala właściciel. Potem agent w nocy (CT 109, 23:00–06:00 poza oknem backupu): `python3 .ai/platform/services/smoke/kod/wdroz.py pocket-id`, potem logowanie passkeyem. Gdy migracja bazy się nie uda, bazę przywraca się z nocnej kopii CT 109 (sekcja niżej). Do czasu wdrożenia stos jest na liście kafelka „Zgodność wdrożeń”. System CT 109: unattended-upgrades (`.ai/infra/updates/unattended-upgrades/kod`).

## Kopia i odtwarzanie

`vzdump` CT 109 zawiera `/opt/pocket-id` (baza w trybie WAL, kopia ze snapshotu jest spójna jak po wyłączeniu prądu). Odtworzenie pojedynczego stosu: zatrzymaj `docker compose down`, podmień `data/` i `.env` z kopii, `docker compose up -d`. `data/` bez pasującego `.env` jest bezużyteczne.

## Sprawdzenie

```bash
curl -s http://192.168.51.26:1411/healthz
curl --cacert <(curl -s http://lab.home/homelab-ca.crt) -sI https://lab.home:1411 | head -1
```


## Jedno logowanie i podgląd dla agentów

> **Stan:** 13 listopada 2026 r. — dokument powstał jako projekt; później wdrożono Pocket ID, forward auth; logowanie Pocket ID w FileBrowserze jest przygotowane w repo, niewdrożone ([HOM-319](https://linear.app/pawel-linkshell-homelab/issue/HOM-319)). Zadanie: [HOM-229](https://linear.app/pawel-linkshell-homelab/issue/HOM-229); projekt w Linear: „Jedno logowanie i podgląd dla agentów”.

> **Zmiana 15 listopada 2026 r.:** właściciel zdecydował: **bez kupowania domeny i bez publicznych certyfikatów**. HTTPS daje własne CA w CT 107 `lab` (`https://lab.home:<port>`), certyfikat główny instalowany raz na naszych urządzeniach ([HOM-230](https://linear.app/pawel-linkshell-homelab/issue/HOM-230), [opis](https://github.com/pawellinkshell/homelab/tree/main/.ai/infra/compute/lab/kod)). Poniższy wariant A z domeną i Cloudflare jest nieaktualny. Passkeys bez publicznej domeny trzeba najpierw sprawdzić na iPhonie (pierwszy krok [HOM-231](https://linear.app/pawel-linkshell-homelab/issue/HOM-231)).

> **Pocket ID, 15 listopada 2026 r.:** stos [`.ai/modules/pocket-id/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/pocket-id/kod) pod adresem `https://lab.home:1411` ([HOM-231](https://linear.app/pawel-linkshell-homelab/issue/HOM-231)). Logowanie FileBrowsera przez Pocket ID (OIDC) jest przygotowane w repo, niewdrożone ([HOM-319](https://linear.app/pawel-linkshell-homelab/issue/HOM-319)), a forward auth opisuje następny akapit. Sekcja [Pocket ID: passkeye bez domeny](#pocket-id-passkeye-bez-domeny) niżej.

> **Forward auth:** przygotowane 15 listopada 2026 r. ([HOM-232](https://linear.app/pawel-linkshell-homelab/issue/HOM-232)), włączane w [HOM-317](https://linear.app/pawel-linkshell-homelab/issue/HOM-317) dla Spliit, wizjera i panelu „Dom”. Caddy w CT 107 pyta **oauth2-proxy** (stos `pocket-id`, profil `sso`) o sesję Pocket ID; jedno logowanie obejmuje wszystkie adresy `https://lab.home:<port>`. Wybór oauth2-proxy zamiast TinyAuth, plan dla Spliit, wizjera i Homepage, wyjątki dla API i włączenie: [`.ai/modules/pocket-id/kod/README.md`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/pocket-id/kod/README.md#jedno-logowanie-forward-auth).

### Problem

Każda usługa ma własny login i hasło. W domu wpisujesz je osobno w Immichu, Paperlessie, Firefly, Jellyfinie, Proxmoxie, webmailu i kilku panelach. Adresy to `192.168.51.12:8000`, bez HTTPS. Do tego agenci AI nie mają bezpiecznego sposobu, żeby obejrzeć usługę jak człowiek — tylko klucze API do pojedynczych testów.

Cel:

1. **Zaufane urządzenie loguje się raz** — passkey (Face ID, Windows Hello), długa sesja; potem usługi otwierają się same.
2. **HTTPS i czytelne nazwy** — `zdjecia.lab.<domena>` zamiast adresu z portem.
3. **Agenci tylko oglądają** — osobna bramka, przez którą agent widzi usługi, ale nie może niczego zmienić ani usunąć.

### Słowniczek

| Pojęcie | Co to jest | Po co nam |
|---|---|---|
| **Reverse proxy** | Jeden serwer WWW „przed” usługami. Przyjmuje wszystkie połączenia HTTPS i przekazuje je do właściwej usługi po nazwie. | Jedno miejsce na HTTPS, nazwy i sprawdzenie, kto wchodzi. Sam nie loguje — tylko pyta dostawcę tożsamości. |
| **Dostawca tożsamości (IdP)** | Usługa, która wie, kim jesteś (Pocket ID, Authelia, Authentik). | Logujesz się tylko tam; usługi mu ufają. |
| **SSO / OIDC** | Standard „zaloguj przez…”. Usługa przekierowuje do IdP, IdP odsyła potwierdzenie. | Immich, Paperless, Proxmox, PBS, File Browser mają to wbudowane. |
| **Forward auth** | Proxy pyta IdP przed wpuszczeniem do usługi, która sama logowania nie ma. | Homepage, Spliit, odtwarzacz wizjera. |
| **Passkey** | Klucz zapisany w telefonie lub komputerze, odblokowany Face ID / odciskiem. Nie da się go wyłudzić stroną-podróbką. | Logowanie jednym dotknięciem, bez hasła. |
| **Certyfikat wildcard** | Jeden certyfikat HTTPS na `*.lab.<domena>`. | Działa dla każdej nowej usługi bez dodatkowej pracy. Passkeye wymagają HTTPS. |

### Rekomendacja

**Caddy (reverse proxy) + Pocket ID (logowanie tylko passkeyami) + własna domena z certyfikatem wildcard.**

```mermaid
flowchart LR
  T[Telefon / laptop<br>w domu lub przez Tailscale] -->|HTTPS *.lab.domena| C[Caddy<br>CT 101 :443]
  C -->|OIDC| P[Pocket ID<br>passkeys]
  C --> I[Immich, Paperless,<br>PVE, PBS, File Browser]
  C -->|forward auth| F[Homepage,<br>Spliit, wizjer]
  C -->|nagłówek| H[Firefly III, Navidrome]
  A[Agenci CT 103/104] --> G[Bramka podglądu<br>tylko odczyt]
  G --> I
  G --> F
  G --> H
```

Dlaczego tak:

- **Pocket ID** to najprostszy dostawca: jeden mały kontener, tylko passkeye (nie ma haseł do wycieku), OIDC dla wszystkich usług z listy. Authelia i Authentik umieją więcej (reguły, grupy, LDAP), ale to dużo konfiguracji jak na jednego użytkownika i partnerkę.
- **Caddy** już działa u nas (Orca), sam odnawia certyfikaty, konfiguracja w jednym pliku w repo.
- **Własna domena** to jedyna droga do prawdziwego HTTPS w LAN bez instalowania własnego certyfikatu na każdym telefonie. Nazwy `.home` się nie nadają: router daje jedną nazwę na adres IP, a certyfikatów dla `.home` nikt nie wystawi.

#### Nazwy i certyfikaty — porównanie

| Wariant | HTTPS | W domu bez Tailscale (iPhone) | Poza domem | Koszt / praca |
|---|---|---|---|---|
| **A. Własna domena, `*.lab.<domena>` → `192.168.51.12`** (rekomendacja) | ✅ prawdziwy, wildcard (DNS-01) | ✅ | ✅ przez Tailscale (subnet router `pve` już kieruje `192.168.51.0/24`) | domena: kilkadziesiąt zł rocznie; token DNS tylko do jednej strefy |
| B. Nazwy Tailscale `*.tail5ef6d5.ts.net` | ✅ | ❌ trzeba ręcznie włączać Tailscale (On Demand wyłącza go w domu, [HOM-38](https://linear.app/pawel-linkshell-homelab/issue/HOM-38)) | ✅ | osobny sidecar na każdą usługę (tak jest dziś) |
| C. Nazwy `.home` | ❌ własny certyfikat na każdym urządzeniu | ✅ | ✅ | jedna nazwa na IP; passkeye nie zadziałają bez zaufanego HTTPS |

W wariancie A rekord DNS jest publiczny, ale wskazuje adres prywatny `192.168.51.12` — z internetu nic się nie otworzy, nie otwieramy żadnego portu na routerze. Działa tak samo w AdGuardzie i w routerze (oba pytają publiczny DNS), więc spełnia zasadę „nazwa działa w obu serwerach DNS”. Do sprawdzenia przy wdrożeniu: ochrona przed „DNS rebinding” na routerze i w AdGuardzie (blokuje odpowiedzi z adresem prywatnym) — jeśli jest włączona, wyjątek dla `lab.<domena>`.

Sidecary Tailscale (`docs`, `finanse`, `poczta`, …) zostają do czasu przełączenia; potem można je wyłączać, bo przez Tailscale wejdzie się tą samą nazwą co w domu.

### Usługi — co obsługują

| Usługa | Jak podpiąć | Aplikacja na telefonie | Uwagi |
|---|---|---|---|
| Immich | OIDC wbudowane | ✅ aplikacja Immich obsługuje logowanie OIDC | konto lokalne zostaje jako awaryjne |
| Paperless-ngx | OIDC (django-allauth) | aplikacje firm trzecich — token API | |
| Proxmox VE, PBS | realm OpenID obok `root@pam` | — | `root@pam` z 2FA zostaje jako awaryjne |
| File Browser Quantum | OIDC wbudowane | — | |
| Jellyfin | wtyczka SSO (społeczność) | ❌ aplikacje TV/telefon — Quick Connect | do sprawdzenia przy wdrożeniu; można zostawić własne logowanie |
| Firefly III | nagłówek z proxy (`remote_user_guard`) | — | tylko jeśli proxy jest jedyną drogą; port `8100` w LAN trzeba wtedy zamknąć |
| Navidrome | nagłówek z proxy | ❌ klienci Subsonic — własne hasło | |
| Homepage, Spliit, odtwarzacz go2rtc | forward auth | — | dziś bez logowania albo basic auth |
| Immich Power Tools | forward auth, potem konto Immicha | — | logowanie kontem Immicha (sprawdzone 25.12.2026, HOM-2040) |
| Webmail (Roundcube) | zostaje własne logowanie | — | logowanie jest do Dovecota; SSO tu kosztuje więcej niż daje |
| Home Assistant | zostaje własne logowanie | ✅ aplikacja HA i tak trzyma sesję | brak OIDC w standardzie |
| AdGuard Home | forward auth albo bez zmian | — | |
| **Vaultwarden** | **zostaje poza SSO** | ✅ | sejf przechowuje dane do naprawy SSO; nie może od niego zależeć. Hasło główne i tak jest potrzebne do odszyfrowania |
| API maszynowe (hoststats, Paperless MCP, claude-usage) | bez zmian | — | tokeny, nie przeglądarka |

### Gdzie jaki login

> **Stan:** 23 listopada 2026 r. ([HOM-407](https://linear.app/pawel-linkshell-homelab/issue/HOM-407)). Tylko loginy, **nigdy hasła**. Źródło prawdy dla dopisków „· login: …” na kafelkach panelu admina Homepage (`https://lab.home:3000`); panel „Dom” (rodzina) loginów właściciela nie pokazuje. Loginy sprawdzone w repo i konfiguracji (kolumna „Źródło”); gdzie się nie dało, potwierdził właściciel (HOM-407). Nazwy wpisów w sejfie: [rejestr sekretów](../../../platform/services/vaultwarden/kod/README.md#rejestr-sekretów-homelabu).

| Usługa | Adres | Login właściciela | Wpis w Vaultwardenie | Za Pocket ID? | Źródło |
|---|---|---|---|---|---|
| Proxmox VE (Lenovo) | `https://pve.home:8006` | `root@pam` (z TOTP) | `Proxmox Lenovo — root@pam` | nie (realm OpenID później) | rejestr sekretów |
| Proxmox VE (ASUS) | `https://192.168.51.14:8006` | `root@pam` | `Proxmox ASUS — root@pam` | nie | rejestr sekretów |
| Proxmox Backup Server | `https://192.168.51.14:8007` | `root@pam` | `PBS — root@pam` | nie | rejestr sekretów |
| Orca (rejestr przebiegów) | `http://orca.home/orca/` | basic auth `pawel` | wpis panelu Orca (przemianowany przez właściciela 15.12.2026) | nie, tylko hasło Caddy | `.ai/platform/engine/orca/kod/orca-set-password`; potwierdzone przez właściciela |
| Immich | `http://192.168.51.12:2283` | `pawel.linkshell@gmail.com` (Immich loguje e-mailem) | `Immich — admin` | nie (OIDC następny, HOM-321) | rejestr sekretów |
| Jellyfin | `http://192.168.51.12:8096` | `admin` | `Jellyfin — admin` | nie | `.ai/modules/jellyfin/kod/README.md` |
| Navidrome | `http://192.168.51.12:4533` | `admin` | `Navidrome — admin` | nie | `.ai/modules/navidrome/kod/README.md` |
| Paperless-ngx | `http://192.168.51.12:8000` | `admin` | `Paperless — admin` | nie | `.ai/modules/paperless/kod/README.md` |
| Firefly III | `http://192.168.51.12:8100` | e-mail właściciela | `Firefly — admin` | nie | `.ai/modules/firefly/kod/README.md` |
| Vaultwarden | `https://vault.tail5ef6d5.ts.net` | `pawel.linkshell@gmail.com` | — (hasło główne tylko w głowie i na papierze) | nie, celowo | `.ai/platform/services/vaultwarden/kod/README.md` |
| Home Assistant | `http://192.168.51.11` | `pawel.linkshell` | `Home Assistant — pawel.linkshell` | nie | rejestr sekretów |
| FileBrowser Quantum | `http://192.168.51.12:8090` | `admin` | `File Browser — admin` | przygotowane, niewdrożone (OIDC pod `https://lab.home:8090`, HOM-319) | `.ai/modules/filebrowser/kod/README.md` |
| Wymiana plików (Funnel) | `https://wymiana.tail5ef6d5.ts.net` | `admin` | `Wymiana plików — admin` | nie | `.ai/modules/wymiana/kod/README.md` |
| Wizjer EZVIZ | `https://lab.home:1984` | `wizjer`; najpierw Pocket ID | `Wizjer — odtwarzacz` | tak (grupy `admin`, `rodzina`) + hasło odtwarzacza | `.ai/modules/ezviz-proxy/kod/README.md` |
| Spliit | `https://lab.home:8120` | Pocket ID; partnerka przez Tailscale bez logowania | — | tak (HOM-317) | Caddyfile `.ai/infra/compute/lab/kod` |
| Panel „Dom” | `https://lab.home:3001` | Pocket ID | — | tak (HOM-317, HOM-245) | `.ai/modules/pocket-id/kod/README.md` |
| Pocket ID | `https://lab.home:1411` | `pawel` (passkey) | `Pocket ID — odzyskanie` (notatka) | to jest logowanie | sekcja „Urządzenia” wyżej |
| AdGuard Home | `http://192.168.51.13` | `pawel.linkshell` | `AdGuard — admin` | nie | rejestr sekretów |
| Router ASUS | `http://192.168.51.1` | `admin` | `Router ASUS — admin` | nie | rejestr sekretów |
| Webmail (archiwum poczty) | `http://192.168.51.12:8110` | `poczta` | `Webmail — poczta` | nie | rejestr sekretów |
| Grafana — zdrowie | `http://192.168.51.12:8150` | `admin` | `Zdrowie — Grafana` | nie | `.ai/modules/zdrowie/kod` |
| Beszel | `http://192.168.51.26:8160` | `admin@homelab.home` | `Beszel — …` | nie | rejestr sekretów |
| WUD | CT 101 / CT 109 | `admin` | `WUD — admin` | nie | `wud.env.example` |

#### Propozycja ujednolicenia (bez zmiany kont)

Dziś loginy to `root@pam`, `admin`, `pawel`, e-mail i `wizjer`. Propozycja do decyzji właściciela, niczego nie zmieniamy:

1. **Tam, gdzie jest OIDC lub forward auth, loguj się Pocket ID** (`pawel`, passkey); lokalne konto `admin` zostaje awaryjne. Kolejność: Immich (HOM-321), FileBrowser, Paperless, Jellyfin, Proxmox/PBS.
2. **Nowe konta własne właściciela nazywać `pawel`** (Jellyfin, Navidrome, Paperless, FileBrowser mają dziś `admin`); `admin` zostaje konto awaryjne z hasłem w sejfie. Aplikacje wymagające e-maila (Immich, Firefly, Vaultwarden): ten sam adres wszędzie.
3. **Nie zmieniać** `root@pam` (Proxmox, PBS) ani hasła odtwarzacza `wizjer` (drugi poziom po Pocket ID).

### Konta osób

> **Stan:** 15 listopada 2026 r. Decyzja właściciela ([HOM-280](https://linear.app/pawel-linkshell-homelab/issue/HOM-280)): w domu są dwie osoby. Właściciel ma konta administratora, domownik ma osobne konto zwykłego użytkownika w każdej aplikacji, która to umożliwia. Konta domownika zakłada właściciel; kroki są w HOM-280.

Zasady:

- **Hasła startowe tylko w Vaultwardenie**, w osobnej kolekcji domownika w organizacji `Homelab`: jeden wpis na aplikację, nazwany od aplikacji. Nigdy w repo, Linear, czacie ani logach. Domownik widzi tę kolekcję w swoim sejfie i zmienia hasło po pierwszym logowaniu tam, gdzie aplikacja na to pozwala.
- **Agent nie zakłada kont sam.** Klucze agentów są tylko do odczytu, a sejf agentów nie ma jeszcze kolekcji z prawem zapisu (`Agenci — wygenerowane`, [HOM-228](https://linear.app/pawel-linkshell-homelab/issue/HOM-228)). Bez niej agent nie miałby gdzie bezpiecznie zapisać hasła.
- **Login:** własny login domownika (nazwa w sejfie, poza repo); tam, gdzie aplikacja wymaga adresu e-mail (Immich, Firefly III, Vaultwarden), adres e-mail domownika, ten sam wszędzie. Serwery nie wysyłają poczty, więc adres służy tylko do logowania.
- **Dostęp spoza domu** idzie przez Tailscale. Vaultwarden działa wyłącznie przez Tailscale, więc iPhone domownika musi być w tailnecie (zaproszenie w panelu Tailscale, tylko właściciel).
- Po wdrożeniu jednego logowania ([HOM-231](https://linear.app/pawel-linkshell-homelab/issue/HOM-231), [HOM-232](https://linear.app/pawel-linkshell-homelab/issue/HOM-232)) te konta zostaną podpięte do konta domownika w Pocket ID.

#### Aplikacje z kontami

| Aplikacja | Konto właściciela | Konto domownika | Uprawnienia domownika | Dane wspólne czy osobne | Jak założyć |
|---|---|---|---|---|---|
| Vaultwarden (sejf) | właściciel, administrator organizacji `Homelab` | e-mail domownika; własne hasło główne, którego nikt poza domownikiem nie zna | członek organizacji `Homelab` z rolą „Użytkownik”, tylko kolekcja domownika | osobne: sejf domownika jest prywatny; wspólna tylko ta kolekcja | zaproszenie do organizacji, domownik sam zakłada konto, właściciel zatwierdza; tylko przez Tailscale |
| Immich (zdjęcia) | administrator | e-mail domownika | użytkownik (bez administratora); wymuszona zmiana hasła przy pierwszym logowaniu | osobne biblioteki; wspólne przez „Udostępnianie partnerowi” (w obie strony, wybór każdej osoby) i wspólne albumy | panel administracyjny → Użytkownicy; aplikacja Immich na iPhonie robi kopię zdjęć domownika |
| Jellyfin (filmy) | administrator | własny login domownika (nazwa w sejfie, poza repo) | użytkownik bez administratora, bez usuwania plików; wszystkie biblioteki | wspólne biblioteki; osobna historia oglądania i „Ulubione” | Panel sterowania → Użytkownicy; na telewizorze Quick Connect |
| Navidrome (muzyka) | administrator | własny login domownika (nazwa w sejfie, poza repo) | użytkownik bez „Is admin” | wspólna biblioteka; osobne playlisty, ulubione i historia | Ustawienia → Użytkownicy; klienci Subsonic na iPhonie (np. play:Sub, Amperfy) logują się tym samym hasłem |
| Home Assistant (dom) | administrator | własny login domownika (nazwa w sejfie, poza repo) i osoba domownika | użytkownik bez „Administrator” | wspólny dom: te same urządzenia i sceny; osobne panele i powiadomienia | Ustawienia → Osoby; aplikacja Home Assistant na iPhonie (obecność, powiadomienia z wizjera) |
| Paperless-ngx (dokumenty) | superużytkownik | własny login domownika (nazwa w sejfie, poza repo) | użytkownik bez „Superuser”; dokumenty, tagi, korespondenci, typy, ścieżki, widoki: widok, dodawanie, zmiana (bez usuwania) | osobne: dokumenty bez właściciela widzi każdy użytkownik, więc przed założeniem konta wszystkie dokumenty (15.11: 425 z 430 bez właściciela) dostają właściciela; wspólne udostępnia się pojedynczo („Uprawnienia” dokumentu) | Ustawienia → Użytkownicy i grupy |
| Firefly III (finanse) | administrator, księga domowa | e-mail domownika | zwykły użytkownik | osobne: Firefly III daje każdemu użytkownikowi osobną, pustą księgę; wspólne wydatki zostają w Spliit i tagu `wspólne z partnerką` | Opcje → Administracja → Zarządzanie użytkownikami → zaproszenie (link pokazuje się na ekranie) |
| FileBrowser Quantum (wgrywanie mediów) | administrator | własny login domownika (nazwa w sejfie, poza repo) | użytkownik bez administratora; tylko wgrywanie i podgląd, bez usuwania | wspólne: ten sam katalog `/mnt/crucial/media` (filmy i muzyka trafiają do Jellyfina i Navidrome) | Ustawienia → Zarządzanie użytkownikami |

#### Aplikacje bez konta domownika

| Aplikacja | Dlaczego bez konta | Jak jest chroniona |
|---|---|---|
| Homepage (panel) | nie ma kont | tylko sieć domowa i Tailscale; później forward auth ([HOM-232](https://linear.app/pawel-linkshell-homelab/issue/HOM-232)); panel „Dom” dla domownika: [HOM-245](https://linear.app/pawel-linkshell-homelab/issue/HOM-245) |
| Spliit (rozliczenia) | nie ma kont: grupę otwiera, kto zna jej adres | sieć domowa i Tailscale; adres grupy ma też domownik |
| Wizjer EZVIZ (odtwarzacz go2rtc) | jedno wspólne hasło (`wizjer`), bez ról | sieć domowa; wizjer tylko z kafelka Homepage, nie w Home Assistant |
| Zdrowie (Grafana) | da się założyć konto „Viewer”, ale panel pokazuje tylko dane zdrowotne właściciela | sieć domowa i Tailscale, logowanie `admin`; konto dla domownika tylko na życzenie właściciela |
| Webmail (archiwum poczty) | skrzynki należą do właściciela | własne logowanie, sieć domowa i Tailscale |
| Wymiana plików (Funnel) | publiczna w internecie; każde konto to dodatkowy cel ataku | właściciel tworzy link z hasłem i terminem, domownik go dostaje |
| Proxmox VE, PBS, AdGuard Home, Orca, router | administracja domu | tylko właściciel (Proxmox `root@pam` z 2FA, Orca z hasłem w Caddy) |

### Zaufane urządzenia

- Zaufane urządzenie = takie, na którym zapisałeś passkey w Pocket ID (telefon, laptop). Sesja Pocket ID i sesje usług trwają długo (np. 30 dni), więc logujesz się rzadko i zawsze jednym dotknięciem.
- Nowe urządzenie: jednorazowy link logowania z Pocket ID na zaufanym urządzeniu → dodanie passkeya.
- Zgubione urządzenie: usunięcie jego passkeya i sesji w Pocket ID.
- Domownik: osobne konto w Pocket ID, podpięte do kont domownika w aplikacjach (sekcja „Konta osób”).
- Później (opcjonalnie): rozpoznawanie urządzeń z Tailscale (`tsidp`) — urządzenie w tailnecie jest zalogowane bez dotyku. Nie działa w domu przy wyłączonym Tailscale, więc nie zastępuje passkeyów.

#### Pocket ID: passkeye bez domeny

- Adres: **tylko** `https://lab.home:1411`. Passkey jest przypisany do nazwy `lab.home` (RP ID, bez portu); pod adresem IP albo przez `http://` przeglądarka passkeya nie użyje.
- Warunek na każdym urządzeniu: certyfikat główny „Homelab CA” zainstalowany i włączony jako zaufany ([`.ai/infra/compute/lab/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/infra/compute/lab/kod)). Bez tego Safari nie uzna strony za bezpieczną i passkey się nie zapisze.
- Badanie (15.11.2026): specyfikacja WebAuthn nie wymaga publicznej domeny, a `lab.home` jest poprawną nazwą dla passkeya; nie znalazłem źródła, które potwierdza albo wyklucza to na iOS. Rozstrzyga test na iPhonie: pierwsze konto przez `https://lab.home:1411/setup`, passkey, wylogowanie i ponowne logowanie Face ID.
- Jeśli passkey nie zadziała: logowanie kodem jednorazowym zostaje, a wybór domeny wraca do właściciela.
- Wynik testu 16.11.2026: **działa** na iPhonie. Dodanie urządzenia, odcięcie zgubionego: sekcja [Urządzenia](#urządzenia-dodanie-nowego-odcięcie-zgubionego) niżej; odzyskanie konta bez passkeya: [`.ai/modules/pocket-id/kod/README.md`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/pocket-id/kod/README.md).

### Urządzenia: dodanie nowego, odcięcie zgubionego

Test 16.11.2026: passkey na iPhonie działa pod `https://lab.home:1411` (Face ID, konto `pawel`). Konto powinno mieć **co najmniej dwa passkeye** (telefon + komputer), żeby utrata jednego urządzenia nie zamykała drogi do usług.

Warunek na każdym nowym urządzeniu: certyfikat główny „Homelab CA” zainstalowany i zaufany (pobranie: `http://lab.home/homelab-ca.crt`, kroki dla iPhone'a, Maca i Windows: [`.ai/infra/compute/lab/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/infra/compute/lab/kod)).

**Dodanie urządzenia (np. komputer):**

1. Na zaufanym urządzeniu (iPhone) otwórz `https://lab.home:1411`, **My Account** → **Login Code** (utwórz kod). Kod działa krótko i tylko raz.
2. Na nowym urządzeniu otwórz `https://lab.home:1411`, **Sign In** → **Alternative Sign In Methods** → **Login Code**, wpisz kod.
3. **My Account** → **Passkeys** → **Add Passkey**, potwierdź Touch ID / Windows Hello. Nadaj passkeyowi nazwę urządzenia (ołówek przy passkeyu), np. „MacBook”.
4. Wyloguj się i zaloguj ponownie samym passkeyem.

**Odcięcie zgubionego albo sprzedanego urządzenia:**

1. Na innym zaufanym urządzeniu: **My Account** → **Passkeys** → usuń passkey tego urządzenia (stąd nazwy passkeyów).
2. Usuń z tego urządzenia otwarte sesje usług tam, gdzie to możliwe (Immich: **Ustawienia konta → Urządzenia** → wyloguj). Bez passkeya urządzenie nie zaloguje się ponownie, gdy sesja wygaśnie.
3. Passkey z iCloud (iPhone, Mac) jest też w pęku kluczy Apple: na innym urządzeniu Apple **Ustawienia → Hasła** → `lab.home` → usuń passkey; zgubiony iPhone dodatkowo wyrzuć z konta Apple (**Znajdź**).
4. Usługi z lokalną sesją (np. aplikacja Immich) wyloguj w ich ustawieniach albo zmień hasło lokalnego konta.

**Brak jakiegokolwiek passkeya:** jednorazowy link logowania z CT 109 — polecenie w notatce sejfu „Pocket ID — odzyskanie” i w [`.ai/modules/pocket-id/kod/README.md`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/pocket-id/kod/README.md#nowe-urządzenie-zgubione-urządzenie-odzyskanie).

### OIDC w usługach: stan

Każda usługa zachowuje **lokalne konto awaryjne** (hasło w sejfie). Logowanie przez Pocket ID działa tylko pod adresem `https://lab.home:<port>`; stare adresy `http://192.168.51.12:<port>` logują dalej hasłem. Klient OIDC dla każdej usługi zakłada właściciel w Pocket ID (*Administration → OIDC Clients*), Client ID i sekret trafiają do `.env` stosu, nigdy do repo.

| Usługa | Stan | Adres powrotu (callback) w Pocket ID | Konto awaryjne |
|---|---|---|---|
| FileBrowser | przygotowane w repo, niewdrożone ([HOM-319](https://linear.app/pawel-linkshell-homelab/issue/HOM-319)); potrzebny klient `FileBrowser` w Pocket ID ([sekrety](../../../platform/services/vaultwarden/kod/README.md#sekrety-i-sejf-bitwarden)) | `https://lab.home:8090/api/auth/oidc/callback` | `admin` (sejf: `File Browser — admin`) |
| Immich | następne | — | admin Immicha |
| Paperless-ngx | następne | — | `admin` Paperlessa |
| Jellyfin (wtyczka SSO) | później | — | konto lokalne Jellyfina |
| Proxmox VE, PBS | później (realm OpenID obok `root@pam`) | — | `root@pam` z 2FA |

### Grupy i panele

Homepage nie ma własnych kont, więc „konta” w panelu to dwa osobne panele i grupy w Pocket ID ([HOM-245](https://linear.app/pawel-linkshell-homelab/issue/HOM-245)). Grupę sprawdza oauth2-proxy przy jednym logowaniu: blok usługi w [`.ai/infra/compute/lab/kod/Caddyfile`](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/compute/lab/kod/Caddyfile) ma `import sso admin` albo `import sso admin,rodzina`. Kto jest zalogowany, ale nie ma grupy, dostaje „Brak dostępu”.

| Grupa w Pocket ID | Kto | Panel admina `https://lab.home:3000` | Panel „Dom” `https://lab.home:3001` | Usługi bez logowania (Spliit, wizjer) |
|---|---|---|---|---|
| `admin` | właściciel | tak | tak | tak |
| `rodzina` | domownik | nie | tak | tak |

Co jest na panelu „Dom”: skróty do aplikacji dla rodziny (Immich, Jellyfin, Navidrome, Home Assistant, wizjer, Spliit, Firefly III, Paperless-ngx, FileBrowser, dysk sieciowy, Vaultwarden, Pocket ID) i jedna linia „wszystko działa / coś nie działa”. Bez stanu hostów, agentów, kopii, aktualizacji i bez danych z aplikacji; to, co domownik widzi w środku aplikacji, zależy od konta domownika (sekcja „Konta osób” wyżej). Opis panelu: [`.ai/modules/homepage/kod/README.md`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/homepage/kod/README.md#panel-dom).

Stan 17.11.2026:

- Panel „Dom” pod `https://lab.home:3001` wymaga jednego logowania z grupą `admin` albo `rodzina` ([HOM-317](https://linear.app/pawel-linkshell-homelab/issue/HOM-317)); port `192.168.51.26:3001` w LAN jest zamknięty ([HOM-1940](https://linear.app/pawel-linkshell-homelab/issue/HOM-1940)).
- Panel admina pod `https://lab.home:3000` wymaga jednego logowania z grupą `admin`; konto z grupy `rodzina` dostaje „Brak dostępu” ([HOM-337](https://linear.app/pawel-linkshell-homelab/issue/HOM-337)). Liczniki menu, przyciski Claude'a i ASUS-a oraz wykresy idą wtedy przez `https://lab.home:8080` (hoststats) i `https://lab.home:8765` (claude-gate). Port `3000` w LAN jest zamknięty ([HOM-621](https://linear.app/pawel-linkshell-homelab/issue/HOM-621)).
- Grupy i konto domownika w Pocket ID zakłada właściciel (*Administration → User Groups* i *Users*); passkey domownika zapisuje się na iPhonie domownika pod `https://lab.home:1411`.

### Bramka podglądu dla agentów

Agenci (sesje w CT 103, Orca w CT 104) mają widzieć usługi jak człowiek, ale **nie mogą niczego zmienić**. Dwie warstwy, niezależne od SSO — można je wdrożyć wcześniej:

1. **Konto tylko do odczytu w aplikacji**, tam gdzie aplikacja to umie: Immich — klucz API z samymi uprawnieniami `*.read`; Paperless — użytkownik z uprawnieniem „widok”; Proxmox — `PVEAuditor`, PBS — `Audit`; Home Assistant — użytkownik bez admina.
2. **Bramka (osobny Caddy)**, która przepuszcza tylko odczyt: `GET` i `HEAD`, plus wpisane na listę odczyty przez `POST` (np. wyszukiwanie w Immichu). Każda inna próba (`PUT`, `PATCH`, `DELETE`, zwykły `POST`) dostaje `403` i trafia do logu. Bramka sama wstawia klucz lub sesję — **narzędzia agenta nie dostają żadnego hasła** (agent z `ssh docker` wciąż może odczytać dane bramki, odcięcie: [HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247); szczegóły w [Bramka podglądu](../../../platform/engine/bramka/kod/README.md#ograniczenia)). Wpuszcza tylko CT 103 i CT 104.

Druga warstwa chroni też tam, gdzie aplikacja nie ma ról (Firefly III, Spliit, Homepage).

Przeglądanie: Playwright (Chromium) w kontenerze, sterowany przez MCP. Agent czyta stronę jako drzewo dostępności — tekst, przyciski, tabele — zamiast zrzutów ekranu; zrzut tylko na żądanie. Z tego samego wyrosną testy E2E na kafelku „Testy działania”. Wdrożenie bramki: [Bramka podglądu dla agentów](../../../platform/engine/bramka/kod/README.md#bramka-podglądu-dla-agentów). Zadania: [HOM-233](https://linear.app/pawel-linkshell-homelab/issue/HOM-233), [HOM-234](https://linear.app/pawel-linkshell-homelab/issue/HOM-234).

### Kolejność wdrożenia

| Krok | Zadanie | Zależy od |
|---|---|---|
| 1 | Bramka podglądu dla agentów (obecne adresy) | — |
| 2 | Przeglądarka dla agentów i testy E2E | 1 |
| 3 | Reverse proxy Caddy z HTTPS i własnym CA (`lab.home`) | — |
| 4 | Pocket ID i OIDC w usługach | 3 |
| 5 | Forward auth dla usług bez logowania | 4 |
| 6 | Wyłączenie zbędnych sidecarów Tailscale i portów w LAN | 5, po tygodniu działania |

Zadania w Linear: [HOM-230](https://linear.app/pawel-linkshell-homelab/issue/HOM-230) (proxy), [HOM-231](https://linear.app/pawel-linkshell-homelab/issue/HOM-231) (Pocket ID), [HOM-232](https://linear.app/pawel-linkshell-homelab/issue/HOM-232) (forward auth).

### Ryzyka i zasady

- **Lenovo padnie → logowanie też.** Usługi i tak są wtedy na Lenovo, więc nic nie tracimy; konta lokalne (`root@pam`, admin Immicha) zostają jako awaryjne, hasła w sejfie.
- **Jedna brama = jeden cel ataku.** Pocket ID tylko w LAN i tailnecie, bez otwartych portów; aktualizacje przez Renovate + WUD; kopia bazy w nocnym `vzdump`.
- **Nagłówki z proxy** (Firefly, Navidrome) są bezpieczne tylko, gdy do usługi nie da się wejść z pominięciem proxy — port w LAN zamykamy w tym samym PR.
- Każdy nowy element (Caddy, Pocket ID, bramka) dostaje kafelek, kopię i aktualizacje w tym samym PR — zasada z `CLAUDE.md`.

### Decyzje właściciela

1. **Certyfikaty** — decyzja 15.11.2026: bez domeny, własne CA w CT 107 `lab` (`lab.home`), certyfikat główny na urządzeniach ([HOM-230](https://linear.app/pawel-linkshell-homelab/issue/HOM-230)). Wcześniejsza prośba o domenę i Cloudflare jest nieaktualna.
2. Vaultwarden, Home Assistant i webmail zostają z własnym logowaniem (rekomendacja; zmiana później jest możliwa).
