# HTTPS w domu: CT 107 `lab` i własne CA (`lab.home`)

Jedno wejście HTTPS do usług homelabu bez kupowania domeny ([HOM-230](https://linear.app/pawel-linkshell-homelab/issue/HOM-230)). Decyzja właściciela z 15.11.2026: bez publicznych certyfikatów, wystarczy własny urząd certyfikacji (CA), zainstalowany raz na naszych urządzeniach.

## Jak to działa

- Mały kontener **CT 107 `lab`**, adres **`192.168.51.24`**, nazwa **`lab.home`** z rezerwacji na routerze. Nazwa działa w AdGuardzie i w routerze, więc także wtedy, gdy AdGuard nie działa ([zasada nazw `.home`](../../../nodes/network/kod/README.md#dns-i-aliasy-home)).
- W kontenerze działa **Caddy** (reverse proxy). Każda usługa ma **ten sam numer portu co dotąd**, zmienia się tylko początek adresu: `http://192.168.51.12:8000` → `https://lab.home:8000`.
- **Własne CA:** certyfikat główny „Homelab CA (lab.home)” tworzy [`ct/setup.sh`](ct/setup.sh) (openssl, ważny 10 lat). Caddy podpisuje nim certyfikat pośredni (7 dni) i certyfikaty usług (12 godzin) i sam je odnawia.
- **Ograniczenie nazw:** certyfikat główny może podpisać tylko nazwy w domenie `home` i adresy `192.168.51.0/24`. Nawet ktoś, kto ukradłby klucz, nie podrobi strony banku ani Google na urządzeniach, które ufają naszemu CA.
- **Stare adresy działają dalej.** Caddy tylko dodaje drugą drogę; porty w CT 101, aliasy `*.home` i adresy Tailscale (`*.tail5ef6d5.ts.net`) zostają bez zmian.
- **Poza domem:** przez Tailscale ten sam adres `https://lab.home:<port>`. Tailscale wysyła nazwy `home` do AdGuarda i routera i prowadzi ruch do `192.168.51.0/24` przez `pve`. iPhone w domu ma Tailscale wyłączony (On Demand), ale wtedy `lab.home` działa zwyczajnie przez Wi-Fi.

## Adresy

| Usługa | Nowy adres (HTTPS) | Stary adres (działa dalej) | Uwagi |
|---|---|---|---|
| Spis adresów | [https://lab.home](https://lab.home) | — | Strona ze spisem; otwiera się bez ostrzeżenia = certyfikat działa |
| Certyfikat główny | [http://lab.home/homelab-ca.crt](http://lab.home/homelab-ca.crt) | — | Publiczny plik, nie sekret |
| Immich | `https://lab.home:2283` | `http://immich.home:2283` | Aplikacja na iPhonie zostaje na starym adresie do testu |
| Paperless-ngx | `https://lab.home:8000` | `http://192.168.51.12:8000` | Nowa nazwa dopisana w `PAPERLESS_ALLOWED_HOSTS` i `PAPERLESS_CSRF_TRUSTED_ORIGINS` |
| Immich Power Tools | `https://lab.home:8001` | — | Jedno logowanie (grupa `admin`); stary adres zamknięty (HOM-2040) |
| FileBrowser (wgrywanie mediów) | `https://lab.home:8090` | `http://192.168.51.12:8090` | |
| Jellyfin | `https://lab.home:8096` | `http://192.168.51.12:8096` | Telewizor zostaje na starym adresie |
| Navidrome | `https://lab.home:4533` | `http://192.168.51.12:4533` | Klienci Subsonic zostają na starym adresie |
| Firefly III | `https://lab.home:8100` | `http://192.168.51.12:8100` | |
| Webmail | `https://lab.home:8110` | `http://192.168.51.12:8110` | |
| Spliit | `https://lab.home:8120` | brak: port zamknięty ([HOM-1940](https://linear.app/pawel-linkshell-homelab/issue/HOM-1940)) | Jedno logowanie (grupy `admin`, `rodzina`, [HOM-317](https://linear.app/pawel-linkshell-homelab/issue/HOM-317)) |
| Zdrowie (Grafana) | `https://lab.home:8150` | `http://192.168.51.12:8150` | |
| Logowanie (Pocket ID) | `https://lab.home:1411` | — | Passkeye działają tylko pod tym adresem (RP ID `lab.home`); `192.168.51.26:1411` tylko dla Caddy ([HOM-231](https://linear.app/pawel-linkshell-homelab/issue/HOM-231)) |
| Jedno logowanie (forward auth) | `https://lab.home:4180` | — | Strona testowa „Zalogowano: …” i powrót z Pocket ID ([HOM-232](https://linear.app/pawel-linkshell-homelab/issue/HOM-232), [opis](../../../../../.ai/modules/pocket-id/kod/README.md#jedno-logowanie-forward-auth)) |
| Wizjer (odtwarzacz go2rtc) | `https://lab.home:1984` | brak: port zamknięty ([HOM-1940](https://linear.app/pawel-linkshell-homelab/issue/HOM-1940)) | Jedno logowanie (grupy `admin`, `rodzina`) i hasło odtwarzacza bez zmian ([HOM-317](https://linear.app/pawel-linkshell-homelab/issue/HOM-317)) |
| Wiedza agentów | `https://lab.home:8175` | brak: port zamknięty ([HOM-1940](https://linear.app/pawel-linkshell-homelab/issue/HOM-1940)) | Karty OKF jako graf; jedno logowanie (grupa `admin`) ([HOM-453](https://linear.app/pawel-linkshell-homelab/issue/HOM-453)) |
| Panel „Dom” (Homepage rodziny) | `https://lab.home:3001` | brak: port zamknięty ([HOM-1940](https://linear.app/pawel-linkshell-homelab/issue/HOM-1940)) | Same skróty do aplikacji; po HOM-317 logowanie grupą `admin` lub `rodzina` ([HOM-245](https://linear.app/pawel-linkshell-homelab/issue/HOM-245)) |
| Panel admina (Homepage) | `https://lab.home:3000` | brak: `192.168.51.26:3000` odpowiada tylko Caddy i bramce ([HOM-621](https://linear.app/pawel-linkshell-homelab/issue/HOM-621)) | Jedno logowanie, tylko grupa `admin`; ścieżkę `/audyt/` Caddy podaje sam z plików komponentu [`audit`](../../../../platform/services/audit/kod/README.md); `custom.js` pod https woła hoststats i claude-gate przez `lab.home:8080` i `lab.home:8765` ([HOM-337](https://linear.app/pawel-linkshell-homelab/issue/HOM-337)) |
| hoststats (dla panelu admina) | `https://lab.home:8080` | `http://192.168.51.26:8080` | Bez logowania, jak port w LAN; CORS i osadzanie wykresów tylko dla obu adresów panelu ([HOM-337](https://linear.app/pawel-linkshell-homelab/issue/HOM-337)) |
| claude-gate (przyciski Claude'a i ASUS-a) | `https://lab.home:8765` | `http://192.168.51.10:8765` | Tylko ścieżki panelu; CORS dla `https://lab.home:3000` dokłada Caddy; włączanie i wyłączanie dalej z hasłem właściciela ([HOM-337](https://linear.app/pawel-linkshell-homelab/issue/HOM-337)) |
| Home Assistant | `https://lab.home:8123` | `http://ha.home` | Caddy nie wysyła nagłówka `X-Forwarded-For` (niżej) |

Bez zmian, z własnym HTTPS albo tylko przez Tailscale: Vaultwarden, Proxmox VE, PBS, wymiana plików. Panel admina Homepage działa pod `https://lab.home:3000` (grupa `admin`): `custom.js` wybiera adresy API według protokołu strony, a ramki wykresów mają w `services.yaml` od razu `https://lab.home:8080` ([HOM-337](https://linear.app/pawel-linkshell-homelab/issue/HOM-337), [HOM-621](https://linear.app/pawel-linkshell-homelab/issue/HOM-621)). Stary `http://192.168.51.26:3000` odpowiada już tylko Caddy i bramce.

## Pliki

| Plik | Gdzie trafia | Rola |
|---|---|---|
| [`utworz-ct.sh`](utworz-ct.sh) | uruchamiany na `pve` jako root | Tworzy CT 107 (stały MAC `BC:24:11:6C:07:24`), wgrywa pliki, uruchamia `ct/setup.sh` i instaluje `unattended-upgrades`; można go uruchomić ponownie, CA zostaje |
| [`ct/setup.sh`](ct/setup.sh) | w CT 107 | Caddy z oficjalnego repozytorium, certyfikat główny (tylko gdy go nie ma), pliki, `caddy validate`, restart i sprawdzenie |
| [`Caddyfile`](Caddyfile) | `/etc/caddy/Caddyfile` | Adresy i porty, CA |
| [`strona/index.html`](strona/index.html) | `/etc/caddy/lab/index.html` | Spis adresów na `https://lab.home` |
| [`53lab-caddy`](53lab-caddy) | `/etc/apt/apt.conf.d/53lab-caddy` | `unattended-upgrades` aktualizuje też Caddy |
| [`manifest.json`](manifest.json) | — | Późniejsze zmiany: `ssh pve-op deploy lab` |

W kontenerze: klucz i certyfikat główny w `/etc/caddy/ca/` (`root.key` 0640 `root:caddy`), kopia publicznego certyfikatu w `/etc/caddy/lab/homelab-ca.crt`, certyfikaty pośrednie i usług w `/var/lib/caddy/.local/share/caddy/`.

## Instalacja (właściciel, raz)

1. Rezerwacja na routerze: MAC `BC:24:11:6C:07:24` → `192.168.51.24`, nazwa `lab`.
2. **Kontener** (agent z CT 103, pas 3 `ssh pve-ask`, zatwierdza właściciel), z plików z `origin/main`:

   ```bash
   cd ~/homelab && git fetch -q origin && git archive origin/main .ai/infra/compute/lab/kod .ai/infra/updates/unattended-upgrades/kod | ssh pve-ask 'set -e; rm -rf /tmp/hom230; mkdir /tmp/hom230; tar -C /tmp/hom230 -xf -; sudo bash /tmp/hom230/.ai/infra/compute/lab/kod/utworz-ct.sh; rm -rf /tmp/hom230 # HOM-230'
   ```

   Skrypt kończy się słowem `done`; wcześniej pokazuje odcisk `SHA256 Fingerprint=…` certyfikatu głównego. Agent wpisuje odcisk do HOM-230.
3. Kopia klucza głównego w Vaultwardenie (tylko właściciel): `pct exec 107 -- cat /etc/caddy/ca/root.key`, skopiuj cały tekst razem z liniami `-----BEGIN/END PRIVATE KEY-----` do nowej notatki bezpiecznej „Homelab CA — klucz główny”, potem `clear`.

## Certyfikat na urządzeniach

Odcisk SHA-256 certyfikatu jest w komentarzu agenta w HOM-230. Porównaj go przed włączeniem zaufania.

**iPhone / iPad** (oba telefony):

1. W **Safari** (nie w Chrome) otwórz `http://lab.home/homelab-ca.crt` → „Zezwól”. Pojawi się „Pobrano profil”.
2. Ustawienia → **Pobrano profil** (na górze listy; albo Ogólne → VPN i urządzenia zarządzane) → „Homelab CA (lab.home)” → **Zainstaluj** → kod telefonu → Zainstaluj.
3. Ustawienia → Ogólne → To urządzenie → na samym dole **Ustawienia zaufania certyfikatów** → włącz **Homelab CA (lab.home)** → Kontynuuj. Bez tego kroku Safari odrzuca strony bez ostrzeżenia.
4. Sprawdzenie: Safari → `https://lab.home` pokazuje zielone zdanie „certyfikat „Homelab CA” działa”.

**macOS:** pobierz plik, potem w Terminalu:

```bash
curl -o ~/Downloads/homelab-ca.crt http://lab.home/homelab-ca.crt
sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain ~/Downloads/homelab-ca.crt
```

**Windows:** PowerShell jako administrator:

```powershell
curl.exe -o "$env:USERPROFILE\Downloads\homelab-ca.crt" http://lab.home/homelab-ca.crt
Import-Certificate -FilePath "$env:USERPROFILE\Downloads\homelab-ca.crt" -CertStoreLocation Cert:\LocalMachine\Root
```

Edge i Chrome korzystają z magazynu systemu. Firefox: Ustawienia → Prywatność i bezpieczeństwo → Certyfikaty → „Wyświetl certyfikaty” → Organy certyfikacji → Importuj → zaznacz „Zaufaj temu CA przy identyfikacji witryn”.

**Android:** pobierz `http://lab.home/homelab-ca.crt`, potem Ustawienia → Bezpieczeństwo → Więcej ustawień → Szyfrowanie i dane logowania → Zainstaluj certyfikat → **Certyfikat CA**. Chrome zaufa stronom; większość aplikacji (Android 7+) ignoruje certyfikaty dodane przez użytkownika, więc aplikacje zostają na starych adresach.

**Telewizor:** nie da się dodać własnego CA. Jellyfin na telewizorze zostaje na `http://192.168.51.12:8096`.

## Aplikacje na iPhonie

Stan wiedzy przed testem na naszych telefonach; zmieniamy adres w aplikacji dopiero po udanym teście, stary adres zostaje zapisany.

| Aplikacja | Własne CA | Uwagi |
|---|---|---|
| Safari | ✅ po włączeniu pełnego zaufania | |
| Bitwarden (Vaultwarden) | ✅ z zaufanym CA | Vaultwarden zostaje przy Tailscale, bez zmian |
| Home Assistant | do sprawdzenia | Korzysta z zaufania systemu; zgłaszane bywały problemy z łańcuchem certyfikatów. HA potrzebuje wpisu niżej |
| Immich | do sprawdzenia | Część osób musiała włączyć w aplikacji „Allow self-signed SSL certificates”, mimo zaufanego CA |
| Klienci Subsonic, Jellyfin | zostają na HTTP | |

**Home Assistant za Caddy** (HOM-230) — Caddy nie wysyła do HA nagłówka `X-Forwarded-For` (`header_up -X-Forwarded-For` w `Caddyfile`). Działający HA odrzucał ten nagłówek („not set-up for reverse proxies”, odpowiedź 400) mimo wpisu w `configuration.yaml` (sprawdzone 17.11; od HA 2026.11 pomijanego). Skutek: HA widzi każde zapytanie przez `https://lab.home:8123` jako pochodzące z `192.168.51.24`, także w dzienniku logowań. Zaufane proxy HA ustawia się w interfejsie (Ustawienia → System → Sieć → Serwer HTTP → Odwrotne proxy; od HA 2026.11 `configuration.yaml` tego nie czyta), wpisy mogą zostać; `https://ha.tail5ef6d5.ts.net` korzysta z wpisu `192.168.51.12` ([tailnet](../../../../../.ai/modules/tailnet/kod/README.md)). `http://ha.home` działa bez zmian.

## Passkeys (HOM-231)

Passkeys wymagają HTTPS bez błędów certyfikatu. Strona z certyfikatem od zaufanego własnego CA powinna to spełniać, ale nie ma oficjalnego potwierdzenia dla iOS bez publicznej domeny. W HOM-231 pierwszym krokiem jest test passkeya na `https://lab.home:<port>` na iPhonie i na Windowsie. Gdy się nie uda: logowanie kodem jednorazowym w Pocket ID albo powrót do decyzji o domenie.

## Jedno logowanie (HOM-232)

W `Caddyfile` jest fragment `(sso)`: Caddy pyta oauth2-proxy (stos `pocket-id`), czy przeglądarka ma sesję; bez sesji odsyła do logowania Pocket ID i z powrotem. Usługę zasłania się, dopisując `import sso <grupy>` w jej bloku przed `reverse_proxy`: `import sso admin` (tylko właściciel) albo `import sso admin,rodzina` (cała rodzina); oauth2-proxy sprawdza grupę z Pocket ID i bez niej odpowiada „Brak dostępu” (403) ([HOM-245](https://linear.app/pawel-linkshell-homelab/issue/HOM-245)). Używają go Spliit (`8120`), wizjer (`1984`), panel „Dom” (`3001`), Wiedza (`8175`), Immich Power Tools (`8001`, [HOM-2040](https://linear.app/pawel-linkshell-homelab/issue/HOM-2040)) i panel admina (`3000`, [HOM-337](https://linear.app/pawel-linkshell-homelab/issue/HOM-337)) ([HOM-317](https://linear.app/pawel-linkshell-homelab/issue/HOM-317)). Bez sesji Caddy sam pyta oauth2-proxy o `/oauth2/start` i podaje adres powrotu w nagłówku `X-Auth-Request-Redirect` (cały adres, także z `&`). Opis i kolejność: [`.ai/modules/pocket-id/kod`](../../../../../.ai/modules/pocket-id/kod/README.md#jedno-logowanie-forward-auth).

## Kopia i przywracanie

- CT 107 jest w nocnym `vzdump` (`all=1`): klucz główny, konfiguracja i certyfikaty. Druga kopia klucza: notatka w Vaultwardenie (krok 3 instalacji).
- Przywracanie: odtwórz CT 107 z kopii w PBS; urządzenia dalej ufają temu samemu CA.
- Gdy klucz przepadnie: `utworz-ct.sh` na nowym CT tworzy nowe CA, a certyfikat trzeba zainstalować ponownie na wszystkich urządzeniach (stary usuń: iPhone → Ogólne → VPN i urządzenia zarządzane).
- Certyfikat główny wygasa w 2036 r. (data w wyniku `utworz-ct.sh`); wymiana = jak przy utracie klucza.

## Aktualizacje

- Debian: `unattended-upgrades` (poprawki bezpieczeństwa, ok. 05:30), wiersz „CT 107” w kafelku „Systemy”.
- Caddy: z oficjalnego repozytorium `dl.cloudsmith.io`, instalowany przez `unattended-upgrades` dzięki [`53lab-caddy`](53lab-caddy). Nowa wersja pojawia się też w wierszu „CT 107”.
- Certyfikaty pośrednie i usług Caddy odnawia sam.

## Zmiany i sprawdzenie

- Nowa usługa: blok w [`Caddyfile`](Caddyfile) z portem usługi, wiersz w tabeli wyżej i w [`strona/index.html`](strona/index.html); po scaleniu `ssh pve-op deploy-diff lab`, potem `ssh pve-op deploy lab`.
- Gdy aplikacja odrzuca logowanie przez nową nazwę (błąd CSRF, „Host not allowed”), dopisz `lab.home` albo `https://lab.home:<port>` do jej listy dozwolonych adresów.
- Stan: `ssh pve-op status 107 caddy.service`, `ssh pve-op logs 107 caddy.service`.
- Z CT 103: `curl --cacert <(curl -s http://lab.home/homelab-ca.crt) -sI https://lab.home:2283 | head -1`.
