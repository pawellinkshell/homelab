# Pocket ID: logowanie passkeyami

[Pocket ID](https://pocket-id.org) to dostawca tożsamości (OIDC), który loguje **tylko passkeyami** (Face ID, Touch ID, Windows Hello). Usługi domu, które umieją OIDC, będą logować przez niego ([HOM-231](https://linear.app/pawel-linkshell-homelab/issue/HOM-231), plan: [Jedno logowanie](../../../../docs/logowanie.md)). Na razie działa sam Pocket ID: żadna usługa nie jest jeszcze do niego podpięta. Jedno logowanie dla usług bez własnego logowania (forward auth, [HOM-232](https://linear.app/pawel-linkshell-homelab/issue/HOM-232)) działa w tym stosie po włączeniu ([HOM-317](https://linear.app/pawel-linkshell-homelab/issue/HOM-317)) — sekcja [niżej](#jedno-logowanie-forward-auth).

| Pole | Wartość |
|---|---|
| Adres | **`https://lab.home:1411`** (Caddy w CT 107, własne CA, [`deploy/lab`](../../../../deploy/lab/README.md)) |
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

Usługi bez własnego logowania (Spliit, odtwarzacz wizjera, panel „Dom”, Wiedza agentów, panel admina Homepage; blok Cezara `lab.home:4321` usunięty w [HOM-1102](https://linear.app/pawel-linkshell-homelab/issue/HOM-1102)) zasłania jedno logowanie przez Pocket ID ([HOM-232](https://linear.app/pawel-linkshell-homelab/issue/HOM-232)). Stan ([HOM-317](https://linear.app/pawel-linkshell-homelab/issue/HOM-317)): Caddy zasłania Spliit, odtwarzacz wizjera, panel „Dom”, Wiedzę agentów i panel admina Homepage, gdy tylko działa profil `sso`; kolejność włączenia niżej. Stare adresy `http://192.168.51.12:<port>` działają bez logowania do zamknięcia portów (tydzień po włączeniu).

**Jak działa:** przeglądarka otwiera `https://lab.home:8120` → Caddy w CT 107 pyta **oauth2-proxy** (ten stos, port `4180`), czy jest sesja → brak sesji: Caddy pobiera od oauth2-proxy przekierowanie do Pocket ID (Face ID), adres powrotu przekazuje w nagłówku `X-Auth-Request-Redirect` (Caddy nie umie zakodować adresu w `?rd=`, który gubił wszystko po pierwszym `&`) → powrót przez `https://lab.home:4180/oauth2/callback` na `https://lab.home:8120`. Sesja to zaszyfrowane ciasteczko dla nazwy `lab.home`; przeglądarka wysyła je na każdy port, więc jedno logowanie wystarcza dla wszystkich usług pod `lab.home` (30 dni).

**Dlaczego oauth2-proxy, a nie TinyAuth:** TinyAuth wylicza domenę ciasteczka, obcinając pierwszy człon nazwy, i zakłada osobne subdomeny usług; u nas wszystko jest pod jedną nazwą `lab.home` z różnymi portami, więc wyszłoby ciasteczko dla całej domeny `home`. oauth2-proxy ma wprost ustawianą domenę ciasteczka (`lab.home`), listę dozwolonych powrotów (`lab.home:*`), jeden adres powrotu z Pocket ID, PKCE i dojrzałą obsługę `forward_auth` w Caddy. Jeden mały kontener bez bazy.

| Usługa | Po włączeniu | Wyjątki (bez logowania) | Obejście do zamknięcia |
|---|---|---|---|
| Spliit | `import sso admin,rodzina` w bloku `lab.home:8120` | brak | port `192.168.51.12:8120` i sidecar Tailscale `rozliczenia` omijają logowanie |
| Odtwarzacz wizjera (go2rtc) | `import sso admin,rodzina` w bloku `lab.home:1984`; hasło `wizjer` zostaje jako druga warstwa | RTSP `8554` dla Home Assistanta (nie przez Caddy) | port `192.168.51.12:1984` (Homepage osadza odtwarzacz) |
| Panel „Dom” (Homepage rodziny) | `import sso admin,rodzina` w bloku `lab.home:3001` ([HOM-245](https://linear.app/pawel-linkshell-homelab/issue/HOM-245)) | brak | port `192.168.51.26:3001` (pokazuje tylko skróty, bez danych) |
| Homepage (panel admina) | `import sso admin` po przeniesieniu na HTTPS: dziś woła `http://` API, które strona `https://` blokuje ([HOM-337](https://linear.app/pawel-linkshell-homelab/issue/HOM-337)) | `hoststats` i inne API wołane z serwera Homepage (`192.168.51.12`) i z `192.168.51.10` | port `3000` |
| Cezar | blok `https://lab.home:4321` usunięty przed wyłączeniem Cezara ([HOM-1102](https://linear.app/pawel-linkshell-homelab/issue/HOM-1102)) | — | — |

Wyjątek dla API maszynowego w bloku usługi: `@maszyna remote_ip 192.168.51.10` + `handle @maszyna { reverse_proxy … }`, reszta w `handle { import sso … }` (wzór w [`deploy/lab/Caddyfile`](../../../../deploy/lab/Caddyfile)). Porty w LAN zamykamy dopiero po tygodniu działania logowania; w Dockerze port opublikowany na `192.168.51.12` widzi cała sieć, więc ograniczenie do CT 107 wymaga reguły zapory (`DOCKER-USER`) albo zapory z [HOM-49](https://linear.app/pawel-linkshell-homelab/issue/HOM-49).

### Włączenie

1. Właściciel w Pocket ID: *Administration → OIDC Clients → Add OIDC Client*, nazwa `Jedno logowanie (forward auth)`, *Callback URLs* `https://lab.home:4180/oauth2/callback`, *PKCE* włączone; *Allowed User Groups*: `admin` i `rodzina` (grupy z `docs/logowanie.md`, „Grupy i panele”; kto nie jest w żadnej, nie zaloguje się wcale). Client ID i Client Secret zapisuje w `/opt/pocket-id/.env` (`SSO_CLIENT_ID`, `SSO_CLIENT_SECRET`) przez `read -rs`. Pocket ID nie weryfikuje adresów e-mail (nie wysyła poczty), więc oauth2-proxy ma `OAUTH2_PROXY_INSECURE_OIDC_ALLOW_UNVERIFIED_EMAIL`; bez tego każde logowanie kończy się „403 Forbidden” z `email … isn't verified` w logu. O dostępie decyduje grupa, nie adres.
2. Agent w CT 101 (zrobione 19.11.2026): `SSO_COOKIE_SECRET` (`openssl rand -base64 32 | tr -- '+/' '-_'`) w `.env`, certyfikat główny w `/opt/pocket-id/homelab-ca.crt` (`curl -s http://lab.home/homelab-ca.crt`, odcisk SHA-256 porównany z HOM-230: `6A:3B:BD:53:…:09:05`). Po kroku 1: `COMPOSE_PROFILES=sso`, `ssh pve-op app-deploy pocket-id`, `curl -s http://192.168.51.26:4180/ping` = `OK`.
3. Test: `https://lab.home:4180` → Face ID → strona „Zalogowano: <e-mail>”. Potem drugie urządzenie.
4. Usługi ([HOM-317](https://linear.app/pawel-linkshell-homelab/issue/HOM-317), jeden PR): `import sso admin,rodzina` dla Spliit (`8120`), wizjera (`1984`) i panelu „Dom” (`3001`), `import sso admin` dla Cezara (`4321`, blok usunięty w [HOM-1102](https://linear.app/pawel-linkshell-homelab/issue/HOM-1102)); Gatus „Jedno logowanie (oauth2-proxy)”, kafelek i smoke (`/zdrowie/sso` w bramce) na `/ping`. Merge PR dopiero po kroku 3, potem `ssh pve-op deploy lab` i `ssh pve-op deploy bramka`.
5. Po tygodniu: zamknięcie starych portów (niżej).

**Awaria Pocket ID albo oauth2-proxy:** usługi z `import sso` pod `lab.home` przestają się otwierać (502 albo pętla logowania). Do czasu zamknięcia portów działają stare adresy `http://192.168.51.12:<port>`; potem wyłączenie: usunąć `import sso` z bloku i `ssh pve-op deploy lab`.

## Przeniesienie do CT 109 (HOM-370, 22.11.2026)

Stos działał w CT 101; od [HOM-370](https://linear.app/pawel-linkshell-homelab/issue/HOM-370) jest w CT 109 `krytyczne` (`192.168.51.26`), żeby logowanie przeżyło awarię pamięci CT 101 ([HOM-359](https://linear.app/pawel-linkshell-homelab/issue/HOM-359)). Przeniesione razem: `data/`, `.env` i `homelab-ca.crt`. Adres dla ludzi się nie zmienił (`https://lab.home:1411`), więc passkeye działają dalej; zmienił się tylko cel Caddy. Stara kopia w CT 101 `/opt/pocket-id` jest zatrzymana (nie usunięta) do potwierdzenia przez właściciela.

## Aktualizacje

Obrazy (`pocket-id`, `oauth2-proxy`) śledzą Renovate i WUD, ale aktualizacja **nie wdraża się sama** (stos nie jest w `AUTO` w `scripts/smoke/renowacja.py`, powód w `RECZNE`, [HOM-420](https://linear.app/pawel-linkshell-homelab/issue/HOM-420)): Pocket ID przy starcie migruje bazę SQLite, a `app-rollback` przywraca tylko pliki compose, więc automatyczne wycofanie uruchomiłoby stary obraz na nowej bazie; awaria blokuje logowanie do wszystkich usług za `import sso`. PR Renovate scala właściciel. Potem agent w nocy (CT 109, 23:00–06:00 poza oknem backupu): `python3 scripts/smoke/wdroz.py pocket-id`, potem logowanie passkeyem. Gdy migracja bazy się nie uda, bazę przywraca się z nocnej kopii CT 109 (sekcja niżej). Do czasu wdrożenia stos jest na liście kafelka „Zgodność wdrożeń”. System CT 109: unattended-upgrades (`deploy/unattended-upgrades`).

## Kopia i odtwarzanie

`vzdump` CT 109 zawiera `/opt/pocket-id` (baza w trybie WAL, kopia ze snapshotu jest spójna jak po wyłączeniu prądu). Odtworzenie pojedynczego stosu: zatrzymaj `docker compose down`, podmień `data/` i `.env` z kopii, `docker compose up -d`. `data/` bez pasującego `.env` jest bezużyteczne.

## Sprawdzenie

```bash
curl -s http://192.168.51.26:1411/healthz
curl --cacert <(curl -s http://lab.home/homelab-ca.crt) -sI https://lab.home:1411 | head -1
```
