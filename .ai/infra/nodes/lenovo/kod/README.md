# Lenovo ThinkPad L480 — Proxmox VE `pve`

> **Zakres:** główny host aplikacji i usług.  
> **Adres hosta:** `192.168.51.10`  
> **Panel PVE:** [`https://pve.home:8006`](https://pve.home:8006)  
> **Wersja zaobserwowana:** Proxmox VE `9.2.21`; przed serwisem sprawdź stan bieżący.

## Sprzęt i sieć

| Pole | Wartość |
|---|---|
| Model | Lenovo ThinkPad L480 (laptop z poprzedniej pracy) |
| CPU / RAM | Intel i7-8550U / 32 GB |
| Dysk wewnętrzny | SSD 512 GB |
| Dysk zewnętrzny | Crucial X9 Pro USB, 2 TB — dane Immicha |
| Sieć | Przejściówka USB 2,5 GbE UGREEN wpięta w port 10G routera ASUS RT-AX89X |
| Bateria | Ładowanie ograniczone do 60% (laptop pracuje stale na zasilaczu) |

Konfiguracja `vmbr0` korzysta z fizycznego interfejsu USB Ethernet `enx6c1ff7d340ad`; wpis `iface nic0 inet manual` jest nieaktywny, bo urządzenie `nic0` nie istnieje. Przy kontroli po restarcie adapter negocjował 2500 Mb/s full duplex (`r8152`, firmware `rtl8156b-2 v3 10/20/23`, link wykryty). Liczniki RX/TX nie wykazywały błędów; zanotowane dropy RX/TX były bieżącymi licznikami po restarcie, nie dowodem przyczyny incydentu.

Przy diagnozie transferu sprawdź wynegocjowaną prędkość interfejsu USB (2,5 Gb/s) i to, czy kabel jest w porcie 10G, a nie w porcie 1G routera.

Karta USB potrafi zawisnąć po cichu: nie zgłasza utraty nośnej, a ruch nie przechodzi ([incydent 22.11](#incydent-utraty-lacza-2026-11-22)). Pilnuje jej [`straznik-lacza`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/straznik-lacza/kod) (timer co minutę): ping routera przez `vmbr0`, po ok. 3 min bez odpowiedzi diagnostyka w dzienniku i naprawa krokami (`ip link` down/up, ponowne podpięcie sterownika `r8152`, ponowne wykrycie USB), bez restartu hosta. Gdy łącze nie wróci w ok. 10 min, Gatus wysyła alert „Lenovo bez łącza do routera” ([HOM-475](https://linear.app/pawel-linkshell-homelab/issue/HOM-475)). Od 24.11.2026 wbudowana karta Intel `nic1` (`e1000e`, 1 Gb/s) też ma kabel do routera: to łącze zapasowe ([HOM-478](https://linear.app/pawel-linkshell-homelab/issue/HOM-478)), opis niżej.

### Łącze zapasowe: bond karty USB i `nic1` (HOM-478)

Obie karty tworzą `bond0` w trybie **active-backup**; `vmbr0` stoi na `bond0`, adres `192.168.51.10` i MAC mostka się nie zmieniają.

- Ruch idzie kartą USB 2,5 Gb/s (`bond-primary`). Karta Intel 1 Gb/s czeka.
- Bond co sekundę wysyła zapytanie ARP do routera (`bond-arp-ip-target 192.168.51.1`, `arp_validate all`). Gdy karta USB przestaje przepuszczać ruch, także przy cichym zawieszeniu bez utraty nośnej, bond po ok. 2–3 s przełącza ruch na `nic1`.
- **Bond nie wraca sam na kartę USB** (`primary_reselect failure`, [HOM-649](https://linear.app/pawel-linkshell-homelab/issue/HOM-649)). 25.11.2026 przejściówka USB sypała `Tx status -71`, a przy `primary_reselect always` bond co chwilę wracał na nią i przy przełączaniu gubił obie karty: łącze zrywało się co kilka sekund, 60% strat pingu z LAN-u.
- Decyzja właściciela (25.11): po wykryciu problemu z kartą USB ruch zostaje na `nic1` 1 Gb/s. `straznik-lacza` wyjmuje wtedy kartę USB z bonda, zapisuje stan „USB wyłączona” i raz wysyła alert. Szczegóły i ręczny powrót: [`.ai/platform/services/straznik-lacza/kod/README.md`](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/straznik-lacza/kod/README.md).

Fragment `/etc/network/interfaces`, działa od 24.11.2026 (zmienia tylko właściciel, z konsoli lub z zabezpieczeniem przez automatyczny powrót; kroki w HOM-478). ifupdown2 3.3 w Proxmoksie po cichu pomija opcje `bond-arp-*` w trybie active-backup (zapisuje to tylko na poziomie info), dlatego monitor ARP ustawiają wiersze `post-up` bezpośrednio w jądrze:

```
auto nic1
iface nic1 inet manual

iface enx6c1ff7d340ad inet manual

auto bond0
iface bond0 inet manual
	bond-slaves enx6c1ff7d340ad nic1
	bond-mode active-backup
	bond-primary enx6c1ff7d340ad
	bond-primary-reselect failure
	# ifupdown2 pomija bond-arp-* w active-backup, więc ustawiamy je w jądrze (HOM-478)
	post-up echo +192.168.51.1 > /sys/class/net/bond0/bonding/arp_ip_target || true
	post-up echo all > /sys/class/net/bond0/bonding/arp_validate
	post-up echo 1000 > /sys/class/net/bond0/bonding/arp_interval

auto vmbr0
iface vmbr0 inet static
	address 192.168.51.10/24
	gateway 192.168.51.1
	hwaddress 6c:1f:f7:d3:40:ad
	bridge-ports bond0
	bridge-stp off
	bridge-fd 0
```

Przed zastosowaniem próba bez zmian: `ifquery -a -i <nowy plik>` (sama składnia). Próba nie wykryje pominiętych opcji bonda, więc po zastosowaniu zawsze sprawdź `/proc/net/bonding/bond0`.

Sprawdzenie: `cat /proc/net/bonding/bond0` (`Currently Active Slave: enx6c1ff7d340ad`, `ARP Polling Interval (ms): 1000`, `ARP IP target/s (n.n.n.n form): 192.168.51.1`, obie karty `MII Status: up`). Po wyłączeniu karty USB przez strażnika (HOM-649) w `/proc/net/bonding/bond0` jest tylko `nic1` i `Currently Active Slave: nic1`; to stan zamierzony. `Primary Reselect Policy: failure`. `ARP Polling Interval (ms): 0` oznacza, że bond nie sprawdza łącza i nie przełączy ruchu.

## Dostęp i bezpieczeństwo hosta

| Element | Ustawienie |
|---|---|
| Logowanie do GUI | `root@pam` z 2FA (TOTP; kody w aplikacji Hasła na iPhonie) |
| Panel | [`https://pve.home:8006`](https://pve.home:8006) lub `https://192.168.51.10:8006` |
| Tailscale na hoście | Subnet router dla `192.168.51.0/24`, uruchomiony z `--ssh` i `--accept-dns=false`; pozwala wejść do całej sieci domowej spoza domu (np. z biura) |

Trasa subnetu musi być zatwierdzona w konsoli administracyjnej Tailscale; po reinstalacji hosta zatwierdź ją ponownie. Szczegóły dostępu: [Dostęp zdalny](../../network/kod/README.md#dostęp-zdalny-tailscale).

## Maszyny i aplikacje

| ID | Typ | Nazwa | Zawartość / funkcja |
|---:|---|---|---|
| 100 | VM | `homeassistant` | Home Assistant |
| 101 | CT | `docker` | Docker, Immich, Vaultwarden, Tailscale sidecar i inne aplikacje |
| 102 | CT | `adguard` | AdGuard |
| 103 | CT | `claude` | Agent Claude Code (Remote Control), `192.168.51.15` |
| 104 | CT | `orca` | Orca (zadania agentów), `192.168.51.16` |
| 105 | CT | `gh-runner` | Runner GitHub Actions (CI pull requestów), `192.168.51.17` |
| 106 | CT | `nas` | Dysk sieciowy (Samba) na dysku HDD 750 GB `/mnt/szybki`, `192.168.51.23` |
| 107 | CT | `lab` | HTTPS w domu: reverse proxy Caddy z własnym CA, `192.168.51.24`, `https://lab.home`; opis: [`.ai/infra/compute/lab/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/infra/compute/lab/kod) ([HOM-230](https://linear.app/pawel-linkshell-homelab/issue/HOM-230)) |
| 108 | CT | `bramka` | Bramka podglądu dla agentów (Caddy + przeglądarka agentów, tylko odczyt), `192.168.51.25`; opis: [Bramka podglądu](../../../../platform/engine/bramka/kod/README.md#bramka-podglądu-dla-agentów) ([HOM-309](https://linear.app/pawel-linkshell-homelab/issue/HOM-309)) |
| 109 | CT | `krytyczne` | Usługi krytyczne niezależne od CT 101 (panel od HOM-367; logowanie Pocket ID i sejf Vaultwarden od HOM-370), `192.168.51.26`, Docker; opis: [`.ai/infra/compute/krytyczne/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/infra/compute/krytyczne/kod) ([HOM-359](https://linear.app/pawel-linkshell-homelab/issue/HOM-359)) |
| 110 | CT | `langfuse` | Langfuse: ślady pracy agentów LLM, tylko LAN, `192.168.51.27`, Docker; opis: [Langfuse](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/langfuse/kod/README.md#langfuse-agenci) ([HOM-519](https://linear.app/pawel-linkshell-homelab/issue/HOM-519)) |

Szybkie przejścia: [VM 100](https://pve.home:8006/#v1:0:=qemu%2F100) · [CT 101](https://pve.home:8006/#v1:0:=lxc%2F101) · [CT 102](https://pve.home:8006/#v1:0:=lxc%2F102) · [CT 103](https://pve.home:8006/#v1:0:=lxc%2F103) · [CT 104](https://pve.home:8006/#v1:0:=lxc%2F104) · [CT 105](https://pve.home:8006/#v1:0:=lxc%2F105) · [CT 107](https://pve.home:8006/#v1:0:=lxc%2F107) · [CT 108](https://pve.home:8006/#v1:0:=lxc%2F108) · [CT 109](https://pve.home:8006/#v1:0:=lxc%2F109) · [CT 110](https://pve.home:8006/#v1:0:=lxc%2F110).

CT 101 ma adres `192.168.51.12` z rezerwacji DHCP na routerze (MAC `BC:24:11:D0:93:04`; w PVE `net0` ma `ip=dhcp`). Docker publikował `2283/tcp` dla Immicha i `8001/tcp` dla Immich Power Tools. Vaultwarden działa przez osobny kontener Tailscale; zaobserwowany IPv4 sidecara: `100.85.228.12`. Dysk systemowy CT 101 (`local-lvm:vm-101-disk-0`) ma 60 GB; powiększony z 40 GB 2026-11-11, gdy po wdrożeniu Firefly III zajętość doszła do 93% ([HOM-128](https://linear.app/pawel-linkshell-homelab/issue/HOM-128)).

### Stosy Docker Compose w CT 101

| Katalog | Usługa | Dostęp | Uwagi |
|---|---|---|---|
| `/opt/immich` | Immich v3 | [http://192.168.51.12:2283](http://192.168.51.12:2283), alias `http://immich.home:2283` | Biblioteka w `/mnt/crucial/immich` (bind mount z hosta) |
| `/opt/immich-power-tools` | Immich Power Tools | [https://lab.home:8001](https://lab.home:8001) | Osobny compose dołączony do sieci `immich_default`; jedno logowanie, potem logowanie kontem Immicha ([HOM-2040](https://linear.app/pawel-linkshell-homelab/issue/HOM-2040)); plik sekretów `power-tools.env` ([sekrety](../../../../platform/services/vaultwarden/kod/README.md#sekrety-i-sejf-bitwarden)); **bez `IMMICH_API_KEY`**: z kluczem aplikacja działa bez logowania na jego koncie |
| `/opt/vaultwarden` (od 22.11.2026 w CT 109, [HOM-370](https://linear.app/pawel-linkshell-homelab/issue/HOM-370); tu zatrzymana stara kopia) | Vaultwarden + sidecar Tailscale | [https://vault.tail5ef6d5.ts.net](https://vault.tail5ef6d5.ts.net) | Wyłącznie przez Tailscale; w CT 109 także `127.0.0.1:8222` tylko dla tunelu SSH kont agentów ([HOM-134](https://linear.app/pawel-linkshell-homelab/issue/HOM-134), [sejf dla agentów](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/vaultwarden/kod/README.md#sejf-agenci)); konta: właściciel i konta agentów |
| `/opt/navidrome` | Navidrome 0.64 + sidecar Tailscale `music` (serwer muzyki) | [http://192.168.51.12:4533](http://192.168.51.12:4533) · [https://music.tail5ef6d5.ts.net](https://music.tail5ef6d5.ts.net) | Muzyka tylko do odczytu z `/mnt/crucial/media/muzyka`; aplikacje Subsonic na iPhonie; opis: [`.ai/modules/navidrome/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/navidrome/kod) ([HOM-98](https://linear.app/pawel-linkshell-homelab/issue/HOM-98)) |
| `/opt/jellyfin` | Jellyfin 12.4 + sidecar Tailscale `movies` (filmy) | [http://192.168.51.12:8096](http://192.168.51.12:8096) · [https://movies.tail5ef6d5.ts.net](https://movies.tail5ef6d5.ts.net) | Filmy tylko do odczytu z `/mnt/crucial/media/filmy`; cache w `/mnt/crucial/cache/jellyfin` (bez kopii); przekodowanie sprzętowe przez `dev0` (`/dev/dri/renderD128`); opis: [`.ai/modules/jellyfin/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/jellyfin/kod) ([HOM-99](https://linear.app/pawel-linkshell-homelab/issue/HOM-99)) |
| `/opt/paperless` | Paperless-ngx 3.4 + Postgres, Redis, Tika, Gotenberg, konwerter `do-konwersji` ([HOM-109](https://linear.app/pawel-linkshell-homelab/issue/HOM-109)), kody QR i naklejki ASN ([HOM-162](https://linear.app/pawel-linkshell-homelab/issue/HOM-162)), terminy z dokumentów (`terminy`, stan: kafelek „Stan modułów”, [HOM-163](https://linear.app/pawel-linkshell-homelab/issue/HOM-163)) + sidecar Tailscale `docs` (dokumenty) | [http://192.168.51.12:8000](http://192.168.51.12:8000) · [https://docs.tail5ef6d5.ts.net](https://docs.tail5ef6d5.ts.net) | Dokumenty w `/mnt/crucial/dokumenty` (`media`, `consume`, `eksport`); baza i indeks w `/opt/paperless` (vzdump); OCR `pol+eng`; opis: [`.ai/modules/paperless/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/paperless/kod) ([HOM-105](https://linear.app/pawel-linkshell-homelab/issue/HOM-105)) |
| `/opt/firefly` | Firefly III 6.7 + Data Importer, Postgres, dzienny cron, dzienne pobieranie z banków (`bank-sync`, stan: kafelek „Stan modułów”) + sidecar Tailscale `finanse` (finanse domowe) | [http://192.168.51.12:8100](http://192.168.51.12:8100) · import tylko przez Tailscale: `https://finanse.tail5ef6d5.ts.net:8443` | Baza, załączniki i konfiguracje importu na dysku CT (vzdump); opis: [`.ai/modules/firefly/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/firefly/kod) ([HOM-124](https://linear.app/pawel-linkshell-homelab/issue/HOM-124)) |
| `/opt/zdrowie` | Zbieracz danych zdrowia (Garmin, Withings, Tanita) + InfluxDB 1.11 + Grafana 13.2 + garmin-grafana + SmartScaleConnect + sidecar Tailscale `zdrowie` | [http://192.168.51.12:8150](http://192.168.51.12:8150) · `https://zdrowie.tail5ef6d5.ts.net` | Surowe archiwum na `/mnt/crucial/zdrowie/surowe` (PBS `host/zdrowie-auto` + kopia poza domem), bazy wykresów na dysku CT (vzdump); opis: [Zdrowie](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/zdrowie/kod/README.md) ([HOM-278](https://linear.app/pawel-linkshell-homelab/issue/HOM-278)) |
| `/opt/spliit` | Spliit 1.30 + Postgres + `nakladka` (nginx, zdjęcia paragonów) + sidecar Tailscale `rozliczenia` (rozliczenia wspólnych wydatków) | [https://lab.home:8120](https://lab.home:8120) · [https://rozliczenia.tail5ef6d5.ts.net](https://rozliczenia.tail5ef6d5.ts.net) | Baza i `paragony` (zdjęcia paragonów) na dysku CT (vzdump); w domu za jednym logowaniem (`lab.home`), w tailnecie bez logowania; opis: [`.ai/modules/spliit/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/spliit/kod) ([HOM-155](https://linear.app/pawel-linkshell-homelab/issue/HOM-155)) |
| `/opt/pocket-id` | Pocket ID 2.19 (passkeye, dostawca OIDC) + oauth2-proxy 7.15 (forward auth, profil `sso`, wyłączony, [HOM-232](https://linear.app/pawel-linkshell-homelab/issue/HOM-232)) | `https://lab.home:1411` (przez Caddy w CT 107) | Baza SQLite w `data/`, klucz szyfrujący w `.env` (oba w `vzdump`); port `1411` w LAN tylko dla Caddy ([HOM-231](https://linear.app/pawel-linkshell-homelab/issue/HOM-231)) |
| `/opt/poczta` | mbsync (isync 1.5), obraz lokalny `homelab/poczta:local` z `python:3.13-slim-trixie` | webmail `192.168.51.12:8110` (stan: kafelek „Stan modułów”) | Co 5 min pobiera tylko do odczytu prywatne skrzynki (WP, Gmail, Outlook, Hotmail oraz opcjonalnie Gmail 2 i Gmail 3, HOM-139) do Maildir w `/mnt/crucial/poczta/<konto>/`; sekrety w `/opt/poczta/sekrety` (700); drugi kontener `poczta-odsiew` etykietuje nową pocztę przez Jev i wysyła raport dzienny webhookiem do Home Assistanta ([HOM-135](https://linear.app/pawel-linkshell-homelab/issue/HOM-135)); webmail (Dovecot tylko do odczytu + Roundcube, wyszukiwanie w treści) na porcie `8110` i przez Tailscale `poczta` ([HOM-136](https://linear.app/pawel-linkshell-homelab/issue/HOM-136)); opis: [Poczta](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/poczta/kod/README.md#opis-dla-wlasciciela-hom-123) ([HOM-123](https://linear.app/pawel-linkshell-homelab/issue/HOM-123)) |
| `/opt/ezviz-proxy` | Podgląd wizjera EZVIZ DP2C: proxy pyezvizapi (chmura EZVIZ → MPEG-TS) + go2rtc (odtwarzacz WWW dla kafelka Homepage) | [odtwarzacz](https://lab.home:1984/stream.html?src=drzwi_web) (za jednym logowaniem; potem użytkownik `wizjer`); hasło w `.env` | Dla kafelka Homepage (Home Assistant bez dostępu, [HOM-1422](https://linear.app/pawel-linkshell-homelab/issue/HOM-1422)), tylko na żądanie (wybudza wizjer na baterii); proxy bez portu na zewnątrz; opis: [`.ai/modules/ezviz-proxy/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/ezviz-proxy/kod) ([HOM-114](https://linear.app/pawel-linkshell-homelab/issue/HOM-114)) |
| `/opt/glos` | Asystent głosowy: Piper 2.5.3 (tekst na mowę, polskie głosy) + Speech-to-Phrase 1.4.x (mowa na tekst, polski model Coqui STT) | `192.168.51.12:10200` (Piper) · `192.168.51.12:10300` (Speech-to-Phrase), protokół Wyoming, bez WWW | Tylko LAN, łączy się z nimi Home Assistant (VM 100); token HA w `/opt/glos/.env`; własne polskie zdania w `zdania/pl/`; opis: [.ai/modules/glos/kod](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/glos/kod/README.md) ([HOM-259](https://linear.app/pawel-linkshell-homelab/issue/HOM-259)) |
| `/opt/pytania` | Pytania do Claude'a: obraz lokalny `homelab/pytania:local` (Python 3.13 + Claude Code) udający API Ollamy + `wyoming-whisper` z modelem Parakeet TDT 0.6B v3 int8 (sherpa-onnx, polski, 4 wątki; HOM-506) | `192.168.51.12:11434` (API Ollamy) · `192.168.51.12:10301` (Whisper, Wyoming), bez WWW (stan: kafelek „Stan modułów”) | Pytania, których Home Assistant nie zna, idą do `claude -p` bez narzędzi z subskrypcji właściciela, limit 30 na dobę (`stan/licznik.json`); token w `sekrety/claude`; bez tokenu HA; opis: [.ai/modules/pytania/kod](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/pytania/kod/README.md) ([HOM-315](https://linear.app/pawel-linkshell-homelab/issue/HOM-315)) |
| `/opt/homepage` (CT 109 `krytyczne`, od HOM-367) | Homepage v2.8 (panel startowy), panel „Dom”, `hoststats`, Gatus, hub Beszela | [https://lab.home:3000](https://lab.home:3000) | Konfiguracja wersjonowana w `.ai/modules/homepage/kod/`; kafelki hostów (temp. CPU, dyski) i kopii zapasowych; sekrety tylko w `/opt/homepage/.env` |
| `/opt/filebrowser` | FileBrowser Quantum (wgrywanie mediów) | [http://192.168.51.12:8090](http://192.168.51.12:8090) · [https://pliki.tail5ef6d5.ts.net](https://pliki.tail5ef6d5.ts.net) | LAN i Tailscale (węzeł `pliki`, [`.ai/modules/tailnet/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/tailnet/kod)); `/mnt/crucial/media` jako `/srv`, kontener jako `1000:1000`, cache w `/mnt/crucial/cache/filebrowser`; opis: [`.ai/modules/filebrowser/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/filebrowser/kod) ([HOM-97](https://linear.app/pawel-linkshell-homelab/issue/HOM-97), [HOM-100](https://linear.app/pawel-linkshell-homelab/issue/HOM-100)) |
| `/opt/wymiana` | FileBrowser Quantum „wymiana” + sidecar Tailscale `wymiana` z **Funnel** (pliki dla znajomych) | [https://wymiana.tail5ef6d5.ts.net](https://wymiana.tail5ef6d5.ts.net) | Publiczna przez Tailscale Funnel (jedyny wyjątek, zgoda właściciela 2026-11-14); w CT 101 tylko `127.0.0.1:8140`, bez portu w LAN; widzi tylko `/mnt/crucial/wymiana`; linki z hasłem i terminem; kontener `sprzatanie` kasuje pliki starsze niż 30 dni; opis: [`.ai/modules/wymiana/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/wymiana/kod) ([HOM-257](https://linear.app/pawel-linkshell-homelab/issue/HOM-257)) |
| `/opt/tailnet` | Pięć węzłów Tailscale Serve (`immich`, `ha`, `pliki`, `status`, `kontenery`) dla aplikacji bez własnego sidecara | [https://immich.tail5ef6d5.ts.net](https://immich.tail5ef6d5.ts.net) · [https://ha.tail5ef6d5.ts.net](https://ha.tail5ef6d5.ts.net) · [https://pliki.tail5ef6d5.ts.net](https://pliki.tail5ef6d5.ts.net) · [https://status.tail5ef6d5.ts.net](https://status.tail5ef6d5.ts.net) · [https://kontenery.tail5ef6d5.ts.net](https://kontenery.tail5ef6d5.ts.net) | Tylko tailnet, bez Funnel; każdy węzeł kieruje na adres LAN aplikacji (Immich, Home Assistant, FileBrowser, Gatus, Beszel), aplikacje bez zmian; stan w `ts-state` na dysku CT (vzdump); jeden tagowany klucz `tag:usluga`; opis: [`.ai/modules/tailnet/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/tailnet/kod) ([HOM-296](https://linear.app/pawel-linkshell-homelab/issue/HOM-296)) |
| `/opt/beets` | beets 2.14, obraz lokalny (porządek w tagach, okładki, teksty, składanki, ReplayGain, BPM, tonacja) + kontener `essentia` (analiza dźwięku: nastrój, style Discogs; Python 3.14 + essentia-tensorflow, limit 2 CPU i 2 GB RAM) | brak WWW (essentia tylko w sieci stosu, `http://essentia:8000`) | Co godzinę importuje `/mnt/crucial/media/muzyka-do-importu` (`albumy/`, `single/`, archiwa) do `muzyka/`; MusicBrainz + AcoustID + Deezer, teksty LRCLIB, rok i gatunki, składanki, dzwonki do `/mnt/crucial/media/dzwonki` ([HOM-115](https://linear.app/pawel-linkshell-homelab/issue/HOM-115)); iTunes (gatunek, rok, okładki), ReplayGain, BPM i tonacja ([HOM-116](https://linear.app/pawel-linkshell-homelab/issue/HOM-116)); nastrój, style Discogs, gatunek dla utworów bez niego, inteligentne playlisty i raport jakości ([HOM-117](https://linear.app/pawel-linkshell-homelab/issue/HOM-117)); rok, styl, wytwórnia i okładka z Discogs ([HOM-118](https://linear.app/pawel-linkshell-homelab/issue/HOM-118)); rozpoznawanie utworów bez wykonawcy w katalogach i przez Shazam (kontener `essentia`, wychodzi do internetu) ([HOM-127](https://linear.app/pawel-linkshell-homelab/issue/HOM-127)); opis: [`.ai/modules/beets/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/beets/kod) ([HOM-104](https://linear.app/pawel-linkshell-homelab/issue/HOM-104)) |
| `/opt/wiedza` | Wiedza agentów: nginx 1.31 (tylko odczyt) ze stroną kart OKF, budowaną w CT 103 przez `wiedza-budowa` co 30 min ([HOM-453](https://linear.app/pawel-linkshell-homelab/issue/HOM-453)) | [https://lab.home:8175](https://lab.home:8175) | Tylko LAN przez `lab.home` (Pocket ID, grupa `admin`); bez danych do kopii, strona odtwarza się przy budowaniu |

Po aktualizacji Immicha sprawdź, czy Power Tools nadal widzi sieć `immich_default` — jeśli stos Immicha zmieni nazwę projektu, nazwa sieci też się zmieni.

### Klienci Immicha

- iPhone: aplikacja Immich robi kopię zdjęć ([HOM-121](https://linear.app/pawel-linkshell-homelab/issue/HOM-121)). Bez sidecara Tailscale: poza domem ruch idzie przez Tailscale i subnet router `pve` na zwykły adres LAN. Tailscale ma tryb On Demand (sieć komórkowa: zawsze; domowe Wi-Fi: wyłączony, „Except On”; [Dostęp zdalny](../../network/kod/README.md#dostęp-zdalny-tailscale)). Sprawdzone 2026-11-15 na LTE: tunel włącza się sam, `http://192.168.51.12:2283` odpowiada.
    - Adres serwera: w aplikacji włączone „Automatic URL switching”; w domowym Wi-Fi adres lokalny `http://immich.home:2283`, na liście adresów zewnętrznych ten sam adres LAN (przez tunel).
    - „Opcje kopii zapasowej”: **„Zdjęcia: używaj danych komórkowych” włączone** (przy wyłączonym wysyłka poza domem stoi; po włączeniu doszło 44 zdjęć). **Filmy przez dane komórkowe: wyłączone** (decyzja właściciela, filmy czekają na Wi-Fi). Synchronizacja albumów wyłączona.
- Masowy import z komputera: oficjalny Immich CLI; archiwa Google Takeout były importowane narzędziem `immich-go`.

### claude-gate (host `pve`)

Usługa `claude-gate` (`192.168.51.10:8765`) decyduje, kiedy agent z CT 103 ma dostęp SSH do `pve` i ASUS-a; sterowana przełącznikami z Homepage. Przy włączonym przełączniku ocenia polecenia root agenta ([Bramka pasa 2](../../../../platform/engine/claude-gate/kod/README.md#bramka-pasa-2-polecenia-root-agenta-bez-kliknięcia): twarde reguły, lista odczytu, Jev; zapis w `/var/lib/claude-gate/decisions.jsonl`). Opis i procedury awaryjne: [`.ai/platform/engine/claude-gate/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/engine/claude-gate/kod).

### pve-op (host `pve`)

Program `/usr/local/sbin/pve-op` wykonuje jako root tylko operacje z zamkniętej listy (status, logi, start i restart wybranych usług, snapshot, `apt-upgrade` w CT), wywoływany przez agentów z CT 103 i CT 104 osobnym kluczem SSH z wymuszonym poleceniem (konto `pve-agent`). Od 2026-11-11 tryb `enforce`: operacje z listy wykonują się naprawdę, z limitem dziennym i logiem. Operacja `deploy <komponent>` instaluje pliki z `origin/main` według `deploy/<komponent>/manifest.json` (lustro repo `/var/lib/pve-op/repo.git`, klucz wdrożeniowy GitHuba tylko do odczytu `/etc/pve-op/deploy_key`, kopie w `/var/lib/pve-op/backup/`). Kafelek **pve-op** w grupie AI na Homepage. Opis i model zagrożeń: [pve-op](../../../../platform/services/pve-op/kod/README.md#pve-op-operacje-root-dla-agentów) ([HOM-82](https://linear.app/pawel-linkshell-homelab/issue/HOM-82)).

### Glances (host `pve`)

Usługa `glances-api@192.168.51.10` udostępnia Homepage temperaturę CPU i zajętość `/` oraz `/mnt/crucial` przez REST API na porcie `61208` (Basic auth, tylko wtyczki `sensors` i `fs`, bez interfejsu WWW). Konfiguracja i instalacja: [`.ai/platform/services/glances/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/glances/kod).

### Agent Claude Code (CT 103)

Stały agent homelabu: Claude Code w trybie Remote Control. Prace planuje w Linear (zespół HOM), a zmiany w tym repo wprowadza wyłącznie przez PR.

| Pole | Wartość |
|---|---|
| Kontener | CT 103 `claude`, Debian 13, unprivileged, `nesting=1`, `onboot=1` |
| Zasoby | 4 rdzenie, 8 GB RAM, swap 2 GB, 16 GB na `local-lvm` (stan 24.11.2026, [HOM-544](https://linear.app/pawel-linkshell-homelab/issue/HOM-544)) |
| Sieć | `192.168.51.15/24` statycznie w PVE, brama `192.168.51.1`. Na routerze ten sam adres jest zarezerwowany dla MAC `BC:24:11:57:72:A8` |
| DNS | `192.168.51.13` (AdGuard) ustawiony w PVE (`nameserver`), domena `home`, `options single-request-reopen`. Do 2026-11-06 obejście `1.1.1.1`/`9.9.9.9` z czasu konfliktu IP ([HOM-30](https://linear.app/pawel-linkshell-homelab/issue/HOM-30)); pozostałe obejścia (IPv6 wyłączone w `/etc/sysctl.d/99-noipv6.conf`, IPv4 preferowane w `/etc/gai.conf`) zostały — są nieszkodliwe |
| Usługa | `claude-rc.service`: tmux z `claude remote-control --name homelab --spawn=same-dir --permission-mode auto`, katalog roboczy `/home/claude/homelab`. `--spawn=same-dir` jest wymagane: `/home/claude/homelab` to repo git, więc bez tej flagi Remote Control po restarcie czeka na ręczny wybór trybu spawn i agent jest niedostępny |
| Przekazanie pracy | Po skończonym etapie agent sam startuje nową sesję w tle (`.ai/platform/engine/handoff/kod/handoff`, Remote Control), zamiast prosić o `/clear`. Wyłącznik `~/.config/homelab/handoff-disabled`, limit 6 na dobę. Opis: [Przekazanie pracy agenta](../../../../platform/standards/handoff/README.md) |
| Zużycie Claude | `claude-usage.timer` co 5 min zapisuje `/var/lib/claude-usage/usage.json` (limity 5 h i tygodniowy, kredyty, tokeny CT 103 i przebiegów CT 104); `claude-usage-http.service` wystawia go na `192.168.51.15:8770` dla Homepage. Obok `zasoby.json` (co 5 min, `pojemnosc zasoby`): obciążenie, PSI i swap CT 103 dla kafelka „CT 103 — obciążenie” i alertu Gatusa; ten sam odczyt hamuje liczbę równoległych sesji agentów ([HOM-544](https://linear.app/pawel-linkshell-homelab/issue/HOM-544)). Co noc o 05:05 `ct103-macierz-replay.timer` zapisuje `macierz-replay.json`: podsumowanie powtórki macierzy wykonalności z 14 dni dla kafelka „Powtórka macierzy” ([HOM-873](https://linear.app/pawel-linkshell-homelab/issue/HOM-873)). `task-cost.timer` codziennie o 06:40 zapisuje obok `tasks.json`: koszt zadań HOM zamkniętych z PASS ([HOM-175](https://linear.app/pawel-linkshell-homelab/issue/HOM-175)). Opis: [`.ai/platform/engine/tokens/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/engine/tokens/kod) ([HOM-94](https://linear.app/pawel-linkshell-homelab/issue/HOM-94)) |
| Dyspozytor recenzji PR (cień) | `merge-guard.service` ([HOM-811](https://linear.app/pawel-linkshell-homelab/issue/HOM-811)): co 5 min czyta otwarte PR-y i dopisuje decyzje do `/var/lib/merge-guard/decisions.jsonl`, niczego nie zmienia; logi `journalctl -u merge-guard.service`. Po scaleniu instaluje ją właściciel: [`.ai/platform/engine/merge-guard/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/engine/merge-guard/kod) |
| Panel `merge-guard` | `merge-guard-ui.service` ([HOM-813](https://linear.app/pawel-linkshell-homelab/issue/HOM-813)): [http://192.168.51.15:8090](http://192.168.51.15:8090), tylko odczyt: tabela otwartych PR-ów i ostatnie decyzje z plików w `/var/lib/merge-guard/` oraz plan i limit aktywnego konta Claude (`CLAUDE_CONFIG_DIR` z `/etc/default/merge-guard`). Po scaleniu instaluje ją właściciel: [`.ai/platform/engine/merge-guard/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/engine/merge-guard/kod) |
| Rundy `merge-guard` | `merge-guard-rundy.service` (root, port `8091`, [HOM-1011](https://linear.app/pawel-linkshell-homelab/issue/HOM-1011)): własna strona „Dodaj rundy” (panel do niej linkuje): po kodzie TOTP dopisuje jedną linię do `/etc/homelab/merge-guard-rundy`. Sekret TOTP w `/etc/homelab/merge-guard-rundy.totp` (root, 0600), stan w `/var/lib/merge-guard-rundy/`. Kod z `origin/main` instaluje właściciel skryptem `zainstaluj`, potem codziennie `merge-guard-rundy-sync.timer`: [`.ai/platform/engine/merge-guard-rundy/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/engine/merge-guard-rundy/kod) |
| Testy działania stosów | `homelab-smoke.timer` co 30 min uruchamia smoke wszystkich stosów i zapisuje `/var/lib/claude-usage/smoke.json`; ten sam serwer `:8770` wystawia go dla kafelka „Testy działania”. Opis: [`.ai/platform/services/smoke/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/smoke/kod) ([HOM-174](https://linear.app/pawel-linkshell-homelab/issue/HOM-174)) |
| Kontrola rozjazdu wdrożeń | `homelab-drift.timer` codziennie o 09:40 wywołuje `ssh pve-op drift json` (komponenty `deploy` i stosy `app-deploy` kontra `origin/main`, tylko odczyt) i zapisuje `/var/lib/claude-usage/drift.json` dla kafelka „Zgodność wdrożeń”; rozjazd >24 h zakłada zadanie dla agentów. Opis: [Aktualizacje](../../../../platform/services/smoke/kod/README.md#kontrola-rozjazdu-wdrożeń-z-main-hom-313) ([HOM-313](https://linear.app/pawel-linkshell-homelab/issue/HOM-313)) |
| Wdrażanie aktualizacji Renovate | `homelab-renowacja.timer` co 30 min (:20 i :50, nigdy w oknie backupu 01:30–05:00) wdraża w CT 101 aktualizacje obrazów, które Renovate scalił do `main`, dla stosów z `[apps]`: `app-deploy`, test działania, przy ❌ `app-rollback`. Wynik trafia do komentarza pod PR-em Renovate; przy ❌ powstaje zadanie w Linear, a stos czeka na jego zamknięcie. Stan: `/var/lib/homelab-renowacja/stan.json`. Opis: [`.ai/platform/services/smoke/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/smoke/kod) ([HOM-213](https://linear.app/pawel-linkshell-homelab/issue/HOM-213)) |
| Użytkownik | `claude`, bez sudo; Claude Code w `~/.local/bin/claude`, `gh` w `~/.local/bin/gh` |
| Reguły uprawnień | `/etc/claude-code/managed-settings.json` (`root`, agent nie ma zapisu): `ask` dla `ssh pve`, `ssh asus` i `scp` do hostów, `allow` dla `ssh pve-op`, opis środowiska dla trybu auto. Źródło i instalacja: [`.ai/platform/engine/claude-code/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/engine/claude-code/kod). Ustawienia wspólne z CT 104 i laptopem (effort, autokompakcja, limity wyjścia, wyłączone konektory): `/etc/claude-code/managed-settings.d/10-wspolne.json` ([HOM-718](https://linear.app/pawel-linkshell-homelab/issue/HOM-718)) |

Uprawnienia agenta są celowo wąskie:

| Dostęp | Zakres | Gdzie leży poświadczenie |
|---|---|---|
| GitHub | Fine-grained PAT tylko dla `pawellinkshell/homelab`: Contents i Pull requests (zapis), Actions i Metadata (odczyt) | `~/.config/gh/hosts.yml` w CT 103 |
| Linear | MCP przez konektor claude.ai; gdy claude.ai ma awarię: skrypt `.ai/platform/engine/pr-flow/kod/linear` z własnym kluczem API `claude-ct103` (Read + Write, tylko zespół HOM) prosto do `api.linear.app` ([HOM-210](https://linear.app/pawel-linkshell-homelab/issue/HOM-210)) | Konektor: poza kontenerem (konto claude.ai); klucz: `~/.config/homelab/linear-token` (600) w CT 103 |
| SSH do CT 101 i CT 109 | `claude` (grupa `docker`, czyli w praktyce root w CT 101 i CT 109); osobny klucz na kontener, oba tylko z `192.168.51.15`: `claude@ct103-docker-ct101` (`ssh docker`) i `claude@ct103-docker-ct109` (`ssh krytyczne`, przekierowanie tylko do sejfu). Opis: [klucze SSH agenta](../../../compute/claude/kod/README.md#klucze-ssh-agenta-ct-103-osobny-klucz-na-drogę) | `~/.ssh/id_ed25519_ct101` i `~/.ssh/id_ed25519_ct109` w CT 103 |
| SSH do hostów `pve` i ASUS | Konto `claude` z `sudo`, klucz `claude@ct103-hosts` tylko z `192.168.51.15`; **dostęp domyślnie wyłączony**, włączany przełącznikiem na Homepage (Agenci → Claude) na 1 h / 4 h / do końca dnia przez [`claude-gate`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/engine/claude-gate/kod); `ssh pve`/`ssh asus` ocenia [bramka pasa 2](../../../../platform/engine/claude-gate/kod/README.md#bramka-pasa-2-polecenia-root-agenta-bez-kliknięcia), a `ssh pve-ask`/`ssh asus-ask` (klucz `claude@ct103-hosts-ask`) zatwierdza właściciel w Claude Code | `~/.ssh/id_ed25519_hosts` i `~/.ssh/id_ed25519_hosts_ask` w CT 103 |
| `ct101-op` w CT 101 (HOM-625) | Konto `claude`, klucz `claude@ct103-ct101-op` tylko z `192.168.51.15`, wymuszone polecenie [`ct101-op`](https://github.com/pawellinkshell/homelab/tree/main/.ai/infra/compute/docker/kod) (komponent pve-op `docker`) z `restrict` (bez powłoki): odczyt stałych dzienników, `ps`, `inspect`, `logs`, testy działania stosów, sprzątanie obrazów; alias `ssh docker-op`, dla timerów CT 103 | `~/.ssh/id_ed25519_ct101_op` w CT 103 |
| `pve-op` na `pve` | Konto `pve-agent`, klucz `pve-op@ct103` tylko z `192.168.51.15`, wymuszone polecenie `pve-op` (bez powłoki); operacje z zamkniętej listy **bez przełącznika i bez zatwierdzania** (reguła `allow` dla `ssh pve-op`). Opis: [pve-op](../../../../platform/services/pve-op/kod/README.md#pve-op-operacje-root-dla-agentów) | `~/.ssh/id_ed25519_pve_op` w CT 103 |
| API PVE | Token `claude-agent@pve!ro`, rola `PVEAuditor` na `/`, privsep; tylko odczyt. Połączenie przypina klucz publiczny certyfikatu `pve.home` | `~/.config/homelab/pve-token` (600) w CT 103 |
| Rejestr przebiegów Orki (CT 104) | Login `claude-ct103` w Caddy, tylko API (`/orca/api/v1/*`; interfejs → 403). Odczyt i uruchamianie przebiegów, bez dostępu do powłoki CT 104 ([HOM-69](https://linear.app/pawel-linkshell-homelab/issue/HOM-69)) | `~/.config/homelab/orca-rejestr` (600) w CT 103; w CT 104 tylko hash bcrypt |

Odebranie dostępu: unieważnij PAT na GitHubie; `pveum user token remove claude-agent@pve ro` na `pve`; usuń linie `ORCA_AGENT_*` z `/etc/caddy/orca-auth.env` w CT 104 i `systemctl restart caddy` (Caddy nie wystartuje z Caddyfile wymagającym tych zmiennych — wtedy przywróć `Caddyfile` sprzed HOM-69); usuń klucz z `/home/claude/.ssh/authorized_keys` w CT 101 i CT 109. Dostęp do hostów: wyłącz przełącznik na Homepage albo `systemctl stop claude-gate` na `pve`; całkowicie — `rm /etc/sudoers.d/claude-agent /home/claude/.ssh/authorized_keys` na każdym hoście.

### Orca (CT 104)

Zadanie z Lineara → osobny git worktree → agent → testy → diff → PR. Projekt [Lokalne AI i agenci](https://linear.app/pawel-linkshell-homelab/project/lokalne-ai-i-agenci-5ef8844ad16b), wdrożenie [HOM-52](https://linear.app/pawel-linkshell-homelab/issue/HOM-52).

Osobny kontener, a nie CT 103, bo agenci Orca mają pełną powłokę w worktree i nie pytają o zgodę na polecenia. Granicą bezpieczeństwa jest ten kontener.

| Pole | Wartość |
|---|---|
| Kontener | CT 104 `orca`, Debian 13, unprivileged, `nesting=1`, `onboot=1`, strefa `Europe/Warsaw` (bez niej kontener działa w UTC i timery ruszają godzinę później, [HOM-67](https://linear.app/pawel-linkshell-homelab/issue/HOM-67)) |
| Zasoby | 4 rdzenie, 6 GiB RAM (+2 GiB swap), `cpuunits 50`, 32 GB na `local-lvm`; usługa ma `MemoryMax=6G`. Limit 3 GiB (+1 GiB swap) z [HOM-542](https://linear.app/pawel-linkshell-homelab/issue/HOM-542) okazał się za mały: 1.12 CT dławił się ([HOM-793](https://linear.app/pawel-linkshell-homelab/issue/HOM-793)) |
| Sieć | `192.168.51.16/24` statycznie w PVE, brama `192.168.51.1`, DNS `192.168.51.13` i `192.168.51.1`. Na routerze rezerwacja dla MAC `BC:24:11:96:C5:98` |
| Serwer Orca | `orcad.service` (użytkownik `dev`), nasłuch tylko `127.0.0.1` (zwykle port `6800`), start z kontenerem bez laptopa. Opis: [niżej](#serwer-orca-orcad), [HOM-1186](https://linear.app/pawel-linkshell-homelab/issue/HOM-1186) |
| Rejestr przebiegów Orca | `orca-rejestr.service` (użytkownik `dev`), nasłuch tylko `127.0.0.1:4322`, za Caddy pod `http://orca.home/orca/api/v1/` dla skryptów w CT 103 (login `claude-ct103`). Dane: `~dev/.local/state/homelab/orca-runs/` (w nocnym `vzdump`). Opis: [`.ai/platform/engine/orca/kod`](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/orca/kod/README.md#rejestr-przebiegów-orca-dla-ct-103-hom-659), [HOM-659](https://linear.app/pawel-linkshell-homelab/issue/HOM-659) |
| Agenci | Claude Code w `~/.npm-global/bin` użytkownika `dev`, jedyny runner. Model lokalny (OpenCode + Ollama) przetestowany i odrzucony — [wyniki pilota](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/orca/kod/README.md#wyniki-pilota-tylko-runner-claude), [HOM-68](https://linear.app/pawel-linkshell-homelab/issue/HOM-68) |
| Bramka poleceń | Hook `PreToolUse` w `/etc/claude-code/managed-settings.json`: twarde reguły, lista dozwolonych, potem ocena ryzyka przez Jev; błąd oznacza blokadę ([HOM-74](https://linear.app/pawel-linkshell-homelab/issue/HOM-74), [opis](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/jev/kod/README.md#bramka-poleceń-w-ct-104-hom-74)). Obok leży plik wspólny `managed-settings.d/10-wspolne.json` z `.ai/platform/engine/claude-code/kod` ([HOM-718](https://linear.app/pawel-linkshell-homelab/issue/HOM-718)), bez hooków |
| Dostęp do panelu | [http://orca.home](http://orca.home): Caddy na `:80` z basic auth ([HOM-60](https://linear.app/pawel-linkshell-homelab/issue/HOM-60)); od [HOM-1275](https://linear.app/pawel-linkshell-homelab/issue/HOM-1275) tylko rejestr Orca `/orca/*`. Drugi login `claude-ct103` (agent w CT 103) ma tylko rejestr Orca `/orca/api/v1/*` ([HOM-659](https://linear.app/pawel-linkshell-homelab/issue/HOM-659)). Hash hasła w `/etc/caddy/orca-auth.env` (600, poza repo), zmiana: na `pve` `pct enter 104`, potem `/usr/local/sbin/orca-set-password` (sesja `pct enter` nie ma `/usr/local/sbin` w PATH); bez pliku Caddy nie startuje. Tailscale: węzeł `orca` (userspace), `tailscale serve` → Caddy, [https://orca.tail5ef6d5.ts.net](https://orca.tail5ef6d5.ts.net), tylko tailnet, bez Funnela ([HOM-58](https://linear.app/pawel-linkshell-homelab/issue/HOM-58)) |
| Backup | Nocny `vzdump` (`all=1`, tryb snapshot) obejmuje cały CT 104: repo, worktree, stan Tailscale (`/var/lib/tailscale`), konfiguracja Caddy (`/etc/caddy`) i logowania. Brak bind mountów |
| Aktualizacje | Debian: `unattended-upgrades` (security, ok. 05:30; obejmuje też Caddy z Debiana); w CT 104 także repozytoria Tailscale (`/etc/apt/apt.conf.d/53orca-tailscale`) i GitHub CLI (`53orca-gh`, HOM-660). Narzędzia npm (Claude Code, Codex): `homelab-npm-update.timer` codziennie ok. 05:45, `npm update -g`; po zmianie wersji Claude Code start [testów regresji agentów](../../../../platform/engine/agent-eval/kod/README.md) w Orce, gdy automatyzacja `homelab/agent-eval` jest włączona (HOM-75, HOM-1036). Sprzątanie `/tmp` (tmpfs): `homelab-tmp-clean.timer` co godzinę usuwa katalogi tymczasowe `dev` starsze niż doba i zgłasza błąd przy zajętości i-węzłów powyżej 80% (HOM-848). Repo i workflow: `homelab-repo-sync.timer` co 5 min, `git pull` `main` (HOM-80). Ten sam timer instaluje z `origin/main` bramkę poleceń Jev (HOM-74) |

Rejestr Orca **nie ma własnego logowania**, dlatego każda droga do niego (LAN i Tailscale) przechodzi przez Caddy z hasłem. Nie wystawiaj portu `4322` i nie włączaj Funnela.

Uprawnienia:

| Dostęp | Zakres | Gdzie leży poświadczenie |
|---|---|---|
| GitHub | Fine-grained PAT tylko dla `pawellinkshell/homelab`: Contents, Pull requests i Commit statuses (zapis; statusy od HOM-660 dla `pr-review` z CT 104), Actions i Metadata (odczyt); bez Workflows. Odczytu „check runs” token fine-grained nie dostaje (GitHub zawsze zwraca 403), CI czyta się przez `gh run list`. Osobny od PAT-a CT 103. Bez odczytu Actions i Commit statuses węzeł `github.wait-ci` nie widzi wyniku CI i czeka do limitu czasu ([HOM-490](https://linear.app/pawel-linkshell-homelab/issue/HOM-490)) | `~dev/.config/gh/hosts.yml` w CT 104 |
| API PVE | Bez własnego tokenu PVE (dawny token diagnostyczny CT 104 usunął właściciel 15.12.2026, HOM-1620). Narzędzie [`pve-diag`](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/orca/kod/README.md#diagnostyka-proxmoxa-pve-diag-hom-54) czyta API przez bramkę podglądu (CT 108, jej token `PVEAuditor`, HOM-247) | `~dev/.config/homelab/bramka-token` (600) w CT 104 |
| SSH do hostów i CT 101 | Powłoki **brak**. Na `pve` tylko [`pve-op`](../../../../platform/services/pve-op/kod/README.md#pve-op-operacje-root-dla-agentów) (konto `pve-agent`, klucz `pve-op@ct104` tylko z `192.168.51.16`, zamknięta lista operacji); reszta działań na hostach idzie przez CT 103 i claude-gate | `~dev/.ssh/id_ed25519_pve_op` w CT 104 |
| Docker | Brak | — |

Odebranie dostępu: unieważnij PAT na GitHubie; usuń `~dev/.config/homelab/bramka-token` w CT 104; `systemctl stop caddy` i `tailscale serve --https=443 off` w CT 104 (lub usuń węzeł `orca` w panelu Tailscale); `systemctl disable --now orcad` w CT 104 albo `pct stop 104`.

#### Serwer Orca (`orcad`)

`orcad` prowadzi harmonogramy, boty i terminale agentów w CT 104. Instaluje i aktualizuje go aplikacja Orca z laptopa (`~dev/.orca-remote`), a [`orcad.service`](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/orca/kod/orcad.service) uruchamia zainstalowaną wersję przy starcie kontenera ([HOM-1186](https://linear.app/pawel-linkshell-homelab/issue/HOM-1186)). Skrypt [`orcad-start`](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/orca/kod/orcad-start) zostawia te same pliki stanu co laptop, więc laptop po połączeniu używa działającego serwera zamiast uruchamiać drugi.

- **Start:** usługa rusza przed `ssh.service`, żeby laptop nie zdążył uruchomić własnego serwera. Gdy start się nie uda, SSH czeka najwyżej 90 s. Gdy serwer już działa albo Orca właśnie zmienia wersję, usługa pomija start bez błędu (`inactive`).
- **Awaria:** ponowny start po 10 s, najwyżej 5 prób w 15 minut. Potem, po usunięciu przyczyny, root w CT 104: `systemctl reset-failed orcad.service && systemctl start orcad.service`.
- **Sprawdzenie:** Gatus „Orca (serwer i rejestr)” i kafelek „Orca (CT 104)” pytają `http://192.168.51.16/orca/zdrowie`, tak samo smoke `orca` („serwer Orca (orcad)”); `503` oznacza, że `orcad` nie działa. W CT 104: `systemctl status orcad.service`, `python3 -I /usr/local/lib/orca-rejestr/orcad-start health; echo $?` (0 = działa) jako `dev`, log `~dev/.orca-remote/orcad-<wersja>/orcad.log`. Nie wypisuj pliku `.orcad-readiness`: zawiera dane parowania.
- **Wdrożenie:** `ssh pve-op deploy orca` włącza usługę, ale nie restartuje działającego serwera. Zmiana w usłudze lub skrypcie działa od następnego startu.
- **Wycofanie:** root w CT 104: `systemctl disable orcad.service` (bez `--now`, działający serwer zostaje). Od następnego startu kontenera serwer znów uruchamia laptop. `ssh pve-op deploy-rollback` wdrożenia, które dodało usługę, robi `disable --now`: jeśli serwer wystartował z usługi, zatrzyma go.

Ograniczenia: serwer uruchomiony przez laptop (na przykład po aktualizacji Orca) działa poza usługą do następnego startu kontenera. Jego awarię pokaże Gatus, ale systemd go nie podniesie. Bez włączonych automatyzacji `orcad` może sam się zakończyć po 15 minutach bezczynności i usługa go wtedy nie wznawia.

### Runner GitHub Actions (CT 105)

Sprawdzenia PR (`.github/workflows/pr-checks.yml`) działają na własnym runnerze zamiast na serwerach GitHuba, bo repo jest prywatne, a darmowy limit 2000 minut miesięcznie skończył się 2026-11-13 ([HOM-211](https://linear.app/pawel-linkshell-homelab/issue/HOM-211), ([HOM-212](https://linear.app/pawel-linkshell-homelab/issue/HOM-212))). Minuty własnego runnera nie są liczone do limitu.

| Element | Ustawienie |
|---|---|
| Kontener | CT 105 `gh-runner`, Debian 13, unprivileged, `nesting=1`, `onboot=1`, 2 rdzenie, 2 GB RAM, dysk 12 GB, `192.168.51.17` |
| Runner | `/home/runner/actions-runner`, usługa systemd `actions.runner.pawellinkshell-homelab.gh-runner.service`, konto `runner` bez sudo; etykiety `self-hosted`, `homelab`. Instalacja: [`.ai/platform/engine/gh-runner/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/engine/gh-runner/kod) |
| Sieć | Runner sam łączy się z GitHubem (HTTPS, wychodząco); nic nie jest wystawione, Tailscale niepotrzebny. nftables w CT: wyjście do internetu i DNS (AdGuard, router), sieć domowa, Tailscale i IPv6 zablokowane, ruch przychodzący odrzucany; SSH wyłączone (dostęp: `pct enter 105`) |
| Backup | Nocny `vzdump` (`all=1`). W CT nie ma danych, tylko instalacja runnera i jego rejestracja; odtworzenie od zera: [`.ai/platform/engine/gh-runner/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/engine/gh-runner/kod) |
| Aktualizacje | Debian: `unattended-upgrades` (security, ok. 05:30). Runner aktualizuje się sam (GitHub wymaga aktualnej wersji) |

Odebranie dostępu: GitHub → repo → Settings → Actions → Runners → usuń `gh-runner`; `pct stop 105`.

### Dysk sieciowy (CT 106)

Szybki dysk sieciowy dla domu według [badania HOM-15](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/compute/nas/kod/README.md#szybki-dysk-sieciowy-badanie-i-decyzja), na dysku właściciela zamiast zakupu ([HOM-281](https://linear.app/pawel-linkshell-homelab/issue/HOM-281)).

| Element | Ustawienie |
|---|---|
| Dysk | HDD 2,5" 750 GB, 7200 obr./min; ext4 z etykietą `szybki`, `/mnt/szybki` w `/etc/fstab` po UUID z `nofail`. Przygotowanie: `nas-dysk` (wybór dysku tylko po numerze seryjnym, odmawia dla NVMe i Crucial) |
| Kontener | CT 106 `nas`, Debian 13, unprivileged, `onboot=1`, 2 rdzenie, 1 GB RAM, dysk 4 GB, `192.168.51.23` (MAC `BC:24:11:4E:A5:06`), `nas.home`; dysk jako `mp0` → `/srv/szybki` z `backup=0` |
| Samba | Tylko SMB3, podpisywanie obowiązkowe, bez gościa i NetBIOS, port 445 tylko z `192.168.51.0/24` (nftables); udziały `wspolne` (grupa `rodzina`), `prywatne-pawel`, `prywatne-domownik`; hasła tylko w sejfie |
| Backup | System CT: nocny `vzdump`. Dane: krok `host/nas-auto` w `immich-pbs-backup` (rok wstecz). Zajętość > 85 % i błędy SMART zgłasza `vzdump-check` |
| Aktualizacje | `unattended-upgrades` (security, ok. 05:30); Samba z repozytorium Debiana |

Instalacja i hasła: [`.ai/infra/compute/nas/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/infra/compute/nas/kod).

### Bramka podglądu (CT 108)

Bramka, przez którą agenci czytają usługi tylko do odczytu ([Bramka podglądu](../../../../platform/engine/bramka/kod/README.md#bramka-podglądu-dla-agentów)). Osobny CT, żeby agent z `ssh docker` (CT 101) nie mógł odczytać jej danych logowania ([HOM-309](https://linear.app/pawel-linkshell-homelab/issue/HOM-309)).

| Element | Ustawienie |
|---|---|
| Kontener | CT 108 `bramka`, Debian 13, unprivileged, `nesting=1`, `keyctl=1`, `onboot=1`, 2 rdzenie, 2 GB RAM, swap 512 MB, dysk 16 GB, `192.168.51.25` (MAC `BC:24:11:6C:08:25`), `bramka.home` |
| Usługa | Docker z `download.docker.com`; `bramka.service` uruchamia `docker compose` z `/usr/local/lib/bramka` (pliki z repo przez `ssh pve-op deploy bramka`) i `/etc/bramka/bramka.env` (root, `0600`) |
| Dostęp | Brak konta agenta i serwera `ssh` (zamaskowany). Agent: tylko porty `8200`–`8205` z tokenem oraz `ssh pve-op status/logs 108 bramka.service`. Właściciel: `pct enter 108` |
| Backup | Nocny `vzdump` (`all=1`): `bramka.env` i log `/var/log/bramka`. Reszta jest w repo; odtworzenie: `.ai/platform/engine/bramka/kod/utworz-ct.sh` |
| Aktualizacje | Debian i Docker: `unattended-upgrades` (security + `download.docker.com`). Obrazy: PR-y Renovate (łączy właściciel), potem `ssh pve-op deploy bramka` |

Instalacja: [`.ai/platform/engine/bramka/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/engine/bramka/kod).

### Home Assistant (VM 100)

Instancja ma wdrożone integracje (Hue, Matter, Tuya, Samsung, Electrolux; szczegóły w [planie smart home](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/homeassistant/kod/README.md#smart-home-plan)). Automatyka domu żyje też w Aqara Home (hub Aqara M3, setki scen i automatyzacji) i w Apple HomeKit. Przenosin do HA nie robić kosztem utraty scen Aqara — patrz projekt [Home Assistant i Aqara](https://linear.app/pawel-linkshell-homelab/project/home-assistant-i-aqara-deeb745b9a16) w Linear i [rekomendacja integracji](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/homeassistant/kod/README.md#aqara-home-assistant) (HOM-11).

Linki usług: [Immich](http://192.168.51.12:2283) · [Immich Power Tools](https://lab.home:8001) · [Vaultwarden](https://vault.tail5ef6d5.ts.net). Adresy Home Assistant i AdGuard są w [katalogu usług](../../network/kod/README.md) i wymagają uzupełnienia.

## Crucial X9 Pro: dane Immicha, dokumenty, poczta, filmy i muzyka

| Ustawienie | Wartość |
|---|---|
| Montowanie dysku na hoście | `/mnt/crucial` |
| Bind mount CT 101 | `mp0: /mnt/crucial,mp=/mnt/crucial` |
| Urządzenie CT 101 | `dev0: /dev/dri/renderD128,gid=992,mode=0660` (Intel UHD 620 dla Jellyfina, 992 = grupa `render` w CT 101), [HOM-99](https://linear.app/pawel-linkshell-homelab/issue/HOM-99) |
| `UPLOAD_LOCATION` | `/mnt/crucial/immich` |
| Rozmiar biblioteki zaobserwowany | około `837 GiB` |
| Filmy i muzyka | `/mnt/crucial/media/filmy`, `/mnt/crucial/media/muzyka` (w CT 101 właściciel `1000:1000`, prawa `2775`; na hoście `101000`), [HOM-96](https://linear.app/pawel-linkshell-homelab/issue/HOM-96) |
| Dokumenty (Paperless-ngx) | `/mnt/crucial/dokumenty/{media,consume,eksport,do-konwersji,oryginaly,do-druku}` (w CT 101 właściciel `1000:1000`), [HOM-105](https://linear.app/pawel-linkshell-homelab/issue/HOM-105) |
| Poczta (archiwum, Maildir) | `/mnt/crucial/poczta/{wp,gmail,gmail2,gmail3,outlook,hotmail}` (w CT 101 właściciel `1000:1000`), [HOM-123](https://linear.app/pawel-linkshell-homelab/issue/HOM-123) |
| Poczta: indeksy webmaila | `/mnt/crucial/poczta-indeks` (Dovecot: indeksy, listy UID, indeks pełnotekstowy); poza backupem, odtwarza się sam, [HOM-136](https://linear.app/pawel-linkshell-homelab/issue/HOM-136) |
| Cache Jellyfina | `/mnt/crucial/cache/jellyfin` (obrazki i przekodowania; celowo bez kopii) |
| Zrzuty baz (sejf, Firefly, Spliit) | `/mnt/crucial/zrzuty` (root hosta, `700`; w CT 101 nieczytelne) i stan `/mnt/crucial/zrzuty-stan/stan.json`; skrypt `zrzuty-baz`, materiał do kopii poza domem, [HOM-250](https://linear.app/pawel-linkshell-homelab/issue/HOM-250); w tym katalogu stanu także `poza-domem.json` kopii poza domem ([HOM-251](https://linear.app/pawel-linkshell-homelab/issue/HOM-251)) |
| Wymiana plików | `/mnt/crucial/wymiana` (pliki dla znajomych, tymczasowe: kasowane po 30 dniach; celowo bez kopii), [HOM-257](https://linear.app/pawel-linkshell-homelab/issue/HOM-257) |
| Cache wymiany | `/mnt/crucial/cache/wymiana` (podglądy FileBrowsera „wymiana”; bez kopii) |

**Istotne przy backupie:** standardowy vzdump nie obejmuje danych bind mountu CT 101. Pliki Immicha, dokumenty (`/mnt/crucial/dokumenty`), poczta (`/mnt/crucial/poczta`) oraz filmy i muzyka (`/mnt/crucial/media`) są kopiowane oddzielnym zadaniem `proxmox-backup-client`. Nie usuwaj ani nie odmontowuj `/mnt/crucial` w ramach porządkowania dawnego backupu lokalnego.

## Kopie zapasowe

| Zadanie | Harmonogram | Cel | Retencja |
|---|---:|---|---|
| `vzdump` | Codziennie 02:00, wszystkie VM/CT (`all=1`) | Storage PVE `pbs-wd12`, połączenie z PBS `192.168.51.14:8007`, datastore `wd12` | `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` ([HOM-26](https://linear.app/pawel-linkshell-homelab/issue/HOM-26), ustawione w zadaniu PVE) |
| Kopia bazy Vaultwardena | Na `job-start` zadania `vzdump` na `pbs-wd12` (hook), przed kopią CT 109 | `/opt/vaultwarden/vw-data/kopie/` w CT 109 (do 22.11.2026 CT 101), dalej w `vzdump` | 7 plików na dysku, starsze w PBS ([HOM-227](https://linear.app/pawel-linkshell-homelab/issue/HOM-227), [opis](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/vaultwarden/kod/README.md#sejf-awaryjnie)) |
| Backup plików Immicha | Po `job-end` zadania `vzdump` na `pbs-wd12` | PBS datastore `wd12`; grupa `host/immich-library-auto` | `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12`, wykonywane przez `prune` w skrypcie ([HOM-26](https://linear.app/pawel-linkshell-homelab/issue/HOM-26)) |
| Backup dokumentów | W tym samym skrypcie, po Immichu, przed mediami; najpierw eksport Paperlessa (`document_exporter`) do `dokumenty/eksport` przez `pct exec 101` | PBS datastore `wd12`; grupa `host/documents-auto` | `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` ([HOM-105](https://linear.app/pawel-linkshell-homelab/issue/HOM-105)) |
| Backup poczty | W tym samym skrypcie, po dokumentach, przed mediami; pusty folder jest pomijany | PBS datastore `wd12`; grupa `host/mail-auto` | `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` ([HOM-123](https://linear.app/pawel-linkshell-homelab/issue/HOM-123)) |
| Backup archiwum zdrowia | W tym samym skrypcie, po poczcie, przed mediami; tylko `/mnt/crucial/zdrowie/surowe`; pusty folder jest pomijany | PBS datastore `wd12`; grupa `host/zdrowie-auto` | `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` ([HOM-278](https://linear.app/pawel-linkshell-homelab/issue/HOM-278)) |
| Backup dysku sieciowego | W tym samym skrypcie, po archiwum zdrowia, przed mediami; `/mnt/szybki` (CT 106 `nas`) bez `lost+found`; brak wpisu w fstab = pominięty, dysk odłączony = błąd | PBS datastore `wd12`; grupa `host/nas-auto` | `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` ([HOM-281](https://linear.app/pawel-linkshell-homelab/issue/HOM-281)) |
| Backup filmów i muzyki | W tym samym skrypcie, po Immichu; pusty folder jest pomijany | PBS datastore `wd12`; grupa `host/media-library-auto` | `keep-daily=7`, `keep-weekly=4` ([HOM-96](https://linear.app/pawel-linkshell-homelab/issue/HOM-96)) |

Ostatni potwierdzony `vzdump` z 2026-11-06 zakończył się `OK` około 02:01 dla VM 100, CT 101 i CT 102. CT 103 powstał później tego dnia; zadanie ma `all=1`, więc obejmie go od przebiegu w nocy z 6 na 7.11 — do potwierdzenia w historii zadań. Backup Immicha z 2026-11-06 zakończył się około 04:47: przetworzył `836,555 GiB`, ponownie wykorzystał `836,364 GiB`, a do backupu miał `195,47 MiB`; skan trwał około 46 min 52 s. Po wdrożeniu hooka Immich nie ma stałej godziny startu. Szczegóły znajdują się w [spisie automatyzacji](../../../../platform/services/nightly-backup/kod/README.md#spis-automatyzacji-homelabu).

<a id="incydent-lenovo-link-2026-11-06"></a>

## Incydent utraty łączności 2026-11-06

Lenovo PVE `pve` (`192.168.51.10`) nie odpowiadało na ping ani GUI; użytkownik ręcznie wyłączył i ponownie uruchomił laptop. Log potwierdza nowy start o 13:38:43.

Fragment logu z 13:34–13:35 pokazuje szerszy problem sieci Lenovo: `tailscaled` nie mógł zestawić HTTPS do wielu adresów Tailscale (`No route to host` / `network is unreachable`), połączenie DERP w Warszawie nie działało, a DNS do bramy `192.168.51.1:53` timeoutował. Równocześnie `pvestatd` zgłaszał `No route to host` do ASUS/PBS `192.168.51.14:8007`. To potwierdza utratę lub poważne zakłócenie łączności sieciowej Lenovo. Konfiguracja pokazuje, że fizycznym portem `vmbr0` jest USB Ethernet `enx6c1ff7d340ad`; `nic0` nie istnieje jako urządzenie i nie jest portem bridge. W logach udostępnionych dotąd nie ma jednoznacznego komunikatu o utracie linku `enx6c1ff7d340ad`.

ASUS/PBS był automatycznie wyłączany po backupie około 04:47; jeśli był wyłączony o 13:29, niedostępność storage `pbs-wd12` jest spodziewana, ale nie tłumaczy timeoutów DNS i błędów połączeń Lenovo z adresami Tailscale.

Błąd `termproxy` (`client connection: 127.0.0.1:44436`, `error reading from pty: Input/output error (os error 5)`) dotyczy sesji konsoli webowej i nie jest przyczyną awarii sieci. Użytkownik potwierdził ręczne wyłączenie Lenovo; zamykanie usług, VM/CT i interfejsów w logach 13:36–13:38 jest skutkiem tej czynności.

Wpis jądra z 02:00 `EXT4-fs (dm-10): write access unavailable, skipping orphan cleanup` wskazuje na brak zapisu podczas czyszczenia orphanów na ext4 woluminu `dm-10`. Nie wiadomo, jaki to wolumin ani czy ma związek z popołudniowym incydentem. Sprawdź `lsblk -f` i `dmsetup ls --tree`; nie uruchamiaj `fsck` na zamontowanym systemie plików.

Jeśli poprzedni dziennik rozruchu zachował się, wykonaj na **Lenovo PVE `pve` (`192.168.51.10`)**:

```bash
journalctl --list-boots
journalctl -b -1 --since "2026-11-06 13:20" --until "2026-11-06 13:40" --no-pager
journalctl -k -b -1 --since "2026-11-06 13:20" --until "2026-11-06 13:40" --no-pager
```

Jeśli poprzedni boot nie jest dostępny, przyczyna pozostaje nieustalona. Zobacz [pełny opis i dalsze kroki](../../../../platform/services/nightly-backup/kod/README.md#incydent-lenovo-pbs-2026-11-06).

<a id="incydent-utraty-lacza-2026-11-22"></a>

## Incydent utraty łącza 2026-11-22

Od ok. 11:05 do restartu o 14:34 Lenovo nie widziało routera (`no route to host` do `192.168.51.1`), a wszystko na hoście działało: Homepage, CT, AdGuard dla nazw lokalnych. Z telefonu i laptopa nic nie było widać. Karta USB `enx6c1ff7d340ad` (RTL8156B, `r8152`) zawisła po cichu: jądro nie zapisało utraty nośnej ani resetu USB. Wcześniej ta karta gubiła nośną 17.11 (00:11–00:22, 3 razy) i 18.11 (16:01). Incydent z 06.11 (wyżej) miał te same objawy.

Decyzja właściciela (wariant B): karta USB zostaje, dochodzi strażnik łącza i alert Gatusa ([HOM-475](https://linear.app/pawel-linkshell-homelab/issue/HOM-475), [opis strażnika](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/straznik-lacza/kod)). Drugi kabel do wbudowanej karty Intel jako łącze zapasowe: [HOM-478](https://linear.app/pawel-linkshell-homelab/issue/HOM-478).

Przy następnej przerwie: `journalctl -u straznik-lacza` pokazuje stan karty przed naprawą i wykonane kroki (ostatni zwykle pomógł) (`łącze wróciło po … ; kroki: …`).

## Automatyczne zasilanie hosta kopii

Lenovo wysyła WoL do ASUS-a (MAC `10:c3:7b:1b:fa:6a`, broadcast `192.168.51.255`, UDP `9`) i czeka na usługę PBS pod `192.168.51.14:8007`. Timer uruchamia się codziennie o `01:00` (potwierdzone 2026-11-06). Po backupie Immicha `pbs-poweroff` czeka na koniec zadań `vzdump`, a następnie używa ograniczonego klucza SSH do wyłączenia ASUS-a. Robi to także wtedy, gdy backup Immicha się nie udał albo w ogóle nie wystartował ([HOM-92](https://linear.app/pawel-linkshell-homelab/issue/HOM-92)).

Skrypty i jednostki są w repo: [`.ai/platform/services/nightly-backup/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/nightly-backup/kod). Instaluje je `pve-op deploy nightly-backup`, zgodność z hostem pokazuje `ssh pve-op deploy-diff nightly-backup`. Na hoście zostają tylko sekrety (`immich-backup.env`, klucz `pbs-poweroff-auto`) i linia `script:` w `/etc/vzdump.conf`.

| Plik / jednostka na Lenovo | Funkcja |
|---|---|
| `/usr/local/sbin/wake-pbs-for-backup` | WoL i oczekiwanie na port PBS |
| `wake-pbs-for-backup.service` / `wake-pbs-for-backup.timer` | Wywołanie skryptu wybudzania |
| `/usr/local/sbin/immich-after-vzdump` (hook, `script:` w `/etc/vzdump.conf`) | Po `job-end` albo `job-abort` zadania do `pbs-wd12` uruchamia backup Immicha |
| `/usr/local/sbin/immich-pbs-backup` | Backup Immicha, potem filmów i muzyki (`/mnt/crucial/media`), prune obu grup |
| `immich-library-backup.service` | Usługa uruchamiana hookiem; `ExecStopPost` = `pbs-poweroff` (dawny timer 04:00 usunięty 2026-11-08, HOM-92) |
| `/usr/local/sbin/zrzuty-baz` | W hooku `job-start`, po kopii bazy Vaultwardena: zrzuty sejfu, Firefly i Spliit do `/mnt/crucial/zrzuty` ([Kopia poza domem](../../../../platform/services/nightly-backup/kod/README.md#zrzuty-baz), HOM-250) |
| `/usr/local/sbin/kopia-poza-domem`, `kopia-poza-domem.timer` (05:00), `kopia-poza-domem-narzedzia.timer` (sobota 10:30) | Kopia Cruciala poza dom: restic przez rclone na Google Drive, z limitem wysyłania; restic i rclone w `/usr/local/bin`, sekrety w `/etc/kopia-poza-domem/` (tylko właściciel) ([Kopia poza domem](../../../../platform/services/nightly-backup/kod/README.md#wysyłka-poza-dom), HOM-251) |
| `/usr/local/sbin/pbs-poweroff` | Czeka na koniec `vzdump` (maks. 2 h) i wyłącza ASUS-a, niezależnie od wyniku backupu Immicha |
| `/etc/proxmox-backup/immich-backup.env` | Dane repozytorium i uwierzytelnianie — plik poufny |
| Nakładka `immich-library-backup.service.d/vzdump-order.conf` → `/usr/local/sbin/wait-for-vzdump` | Przed backupem Immicha czeka na koniec zadania `vzdump` (maks. 10 min; po limicie backup Immicha jest pomijany, ASUS i tak się wyłącza) |
| `/usr/local/sbin/straznik-lacza`, `straznik-lacza.timer` (co minutę) | Strażnik łącza do routera: ping przez `vmbr0`, diagnostyka i naprawa karty USB, nigdy restart hosta ([`.ai/platform/services/straznik-lacza/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/straznik-lacza/kod), HOM-475) |
| `/usr/local/sbin/slad-kernela`, `slad-kernela.service`, `nvme-bez-oszczedzania.service` | Systemowy NVMe bez APST i ASPM L1; dziennik kernela kopiowany na dysk Crucial na USB, `/mnt/crucial/.slad-kernela` ([`.ai/platform/services/nvme-lenovo/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/nvme-lenovo/kod), HOM-2082) |
| `/usr/local/sbin/vzdump-check`, `vzdump-check.timer`, nakładka `immich-library-backup.service.d/vzdump-check.conf` | Wynik ostatniego zadania `vzdump` w dzienniku: po backupie Immicha i o 06:00 (HOM-21); także zrzuty baz z tej nocy (HOM-250) i stan kopii poza domem (HOM-251) |

Raport aktualizacji dla Homepage: `/usr/local/sbin/update-report` z `update-report.timer` (co godzinę, root). Zbiera pakiety hosta i kontenerów LXC oraz wersje AdGuarda i HA OS. Opis: [`.ai/infra/updates/update-report/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/infra/updates/update-report/kod).

Kontenery CT 101, 102, 103, 104 i 105 same instalują poprawki bezpieczeństwa Debiana (`unattended-upgrades`, codziennie ok. 05:30, po oknie backupu, bez restartu). Opis: [`.ai/infra/updates/unattended-upgrades/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/infra/updates/unattended-upgrades/kod).

### Kolejność codziennych zadań

```mermaid
flowchart TD
    A[Timer WoL na Lenovo] --> B[Wybudź ASUS i czekaj na PBS :8007]
    B --> C[02:00 vzdump: wszystkie VM/CT, all=1]
    C --> D[Po job-end albo job-abort hook uruchamia backup biblioteki Immich jako pxar]
    D --> E[Prune: 14 dni, 8 tygodni, 12 miesięcy]
    D -. błąd albo backup pominięty .-> F
    E --> F[pbs-poweroff: czekaj na zakończenie vzdump, maks. 2 h]
    F --> G{vzdump skończony w limicie?}
    G -- tak --> H[Ograniczone SSH zleca poweroff ASUS-a]
    G -- nie --> I[Błąd, ASUS zostaje włączony; trwający vzdump nie jest przerywany]
    H --> J[vzdump-check: wynik ostatniego zadania vzdump w dzienniku]
    I --> J
```

Kolejność ręczna do sprawdzenia następnego dnia: najpierw log WoL, potem historia `vzdump` w PVE, następnie log usługi Immich, a na końcu stan ASUS/PBS. Szczegóły i ASCII przebieg znajdują się w [spisie automatyzacji](../../../../platform/services/nightly-backup/kod/README.md#kolejność-przebiegu-i-warunki-zakończenia).

**Wynik `vzdump`:** skrypty czekają tylko na koniec zadania `vzdump`. Wynik zadania sprawdza osobno [`vzdump-check`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/vzdump-check/kod) ([HOM-21](https://linear.app/pawel-linkshell-homelab/issue/HOM-21)): po backupie Immicha (wpis w dzienniku `immich-library-backup.service`) i codziennie o 06:00 (`vzdump-check.timer`; przy błędzie usługa ma stan `failed`). Nieudany `vzdump` nie zatrzymuje wyłączenia ASUS-a. Na Homepage wynik pokazuje kafelek „Ostatni vzdump”.

Nie pokazuj ani nie zapisuj w dokumentacji zawartości pliku env, sekretów tokenu ani prywatnego klucza `/root/.ssh/pbs-poweroff-auto`.

## Usunięty backup lokalny

Użytkownik usunął zadanie `crucial-backup`, jego widoczne archiwa oraz wpis storage w PVE. Aktywnym celem backupu jest PBS `pbs-wd12`. Usunięcie tych wpisów nie zwalnia z obowiązku pozostawienia Cruciala zamontowanego dla Immicha.

## Weryfikacja operacyjna

1. Na Lenovo sprawdź timery `wake-pbs-for-backup.timer` i `vzdump-check.timer` oraz ich faktyczne godziny; z CT 103 `ssh pve-op deploy-diff nightly-backup` (pliki zgodne z repo).
2. W historii zadań PVE potwierdź `TASK OK` dla VM 100 i CT 101–103.
3. W PBS pod `192.168.51.14:8007` sprawdź snapshoty datastore `wd12`, w tym `host/immich-library-auto`, `host/documents-auto` i `host/media-library-auto`.
4. Przed traktowaniem kopii jako ochrony produkcyjnej wykonaj test odtwarzania.

Gotowe notatki w GUI: [Centrum danych Lenovo](README.md#notatka-do-wklejenia-centrum-danych-lenovo) i [węzeł Lenovo `pve`](README.md#notatka-do-wklejenia-węzeł-pve).


## Notatka do wklejenia: węzeł pve

> **Gdzie wkleić:** Lenovo PVE `pve` (`192.168.51.10`) → węzeł **pve** → **Notatki**.  
> **Rola:** główny host usług homelabu.

### Szybkie przejścia

| Zasób | Link |
|---|---|
| Węzeł Lenovo PVE `pve` | [Otwórz panel PVE](https://pve.home:8006/#v1:0:=node%2Fpve) |
| VM 100 — Home Assistant | [Otwórz VM 100](https://pve.home:8006/#v1:0:=qemu%2F100) |
| CT 101 — Docker / Immich | [Otwórz CT 101](https://pve.home:8006/#v1:0:=lxc%2F101) |
| CT 102 — AdGuard | [Otwórz CT 102](https://pve.home:8006/#v1:0:=lxc%2F102) |
| CT 103 — Claude (agent) | [Otwórz CT 103](https://pve.home:8006/#v1:0:=lxc%2F103) |
| CT 104 — Orca (agenci) | [Otwórz CT 104](https://pve.home:8006/#v1:0:=lxc%2F104) |
| CT 107 — lab (HTTPS, własne CA) | [Otwórz CT 107](https://pve.home:8006/#v1:0:=lxc%2F107) |
| PBS na ASUS-ie | [Panel PBS](https://192.168.51.14:8007) |
| Immich | [http://192.168.51.12:2283](http://192.168.51.12:2283) |
| Immich Power Tools | [https://lab.home:8001](https://lab.home:8001) |

### Host i maszyny

| Element | Wartość |
|---|---|
| Sprzęt | Lenovo ThinkPad L480 |
| Węzeł / adres hosta | `pve` / `192.168.51.10` |
| Panel PVE | `https://pve.home:8006` |
| PVE | `9.2.21` — ostatnia zaobserwowana wersja |
| CPU / RAM / SSD | i7-8550U / 32 GB / 512 GB |
| Sieć | USB Ethernet 2,5 GbE (UGREEN) do portu 10G routera ASUS RT-AX89X |
| Tailscale | Subnet router `192.168.51.0/24`, `--ssh`, `--accept-dns=false` |
| Bateria | Limit ładowania 60% |
| VM 100 | Home Assistant; objęta `vzdump` |
| CT 101 | Docker; Immich i aplikacje (Vaultwarden i Pocket ID od HOM-370 w CT 109) |
| CT 102 | AdGuard; objęty `vzdump` |
| CT 103 | Agent Claude Code, `192.168.51.15`; objęty `vzdump` (`all=1`) |
| CT 104 | Orca + agenci CLI, `192.168.51.16`; objęty `vzdump` (`all=1`) |
| CT 107 | `lab`: Caddy z własnym CA, `192.168.51.24`, `https://lab.home`; objęty `vzdump` (`all=1`) |

`vmbr0` używa fizycznego interfejsu USB Ethernet `enx6c1ff7d340ad` (MAC `6c:1f:f7:d3:40:ad`); `nic0` nie istnieje jako urządzenie i nie jest portem bridge. Ostatnia kontrola po restarcie: link 2,5 Gb/s full duplex, driver `r8152`, link wykryty, RX/TX errors `0`; log poprzedniego rozruchu nie zawierał pasujących wpisów o zaniku linku lub resecie tego adaptera.

CT 101 ma adres `192.168.51.12`. Stosy compose: `/opt/immich`, `/opt/immich-power-tools`, `/opt/paperless` (dokumenty, HOM-105), `/opt/firefly` (finanse, HOM-124), `/opt/spliit` (rozliczenia, HOM-155), `/opt/zdrowie` (Garmin, Withings, Tanita, HOM-278), `/opt/wymiana` (pliki dla znajomych przez Tailscale Funnel, HOM-257), `/opt/glos` (asystent głosowy: Piper i Speech-to-Phrase, HOM-259), `/opt/ezviz-proxy` (podgląd wizjera dla Home Assistanta, HOM-114), `/opt/tailnet` (adresy `*.ts.net` dla Immicha, HA, FileBrowsera, Gatusa i Beszela, HOM-296) i inne z [opisu Lenovo PVE](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md). Vaultwarden działa tylko przez Tailscale: [https://vault.tail5ef6d5.ts.net](https://vault.tail5ef6d5.ts.net) (sidecar `100.85.228.12`).

### Crucial i Immich

| Ustawienie | Wartość |
|---|---|
| Dysk | Crucial X9 Pro USB |
| Montowanie na hoście | `/mnt/crucial` |
| Bind mount CT 101 | `mp0: /mnt/crucial,mp=/mnt/crucial` |
| `UPLOAD_LOCATION` Immicha | `/mnt/crucial/immich` |
| Ostatni znany rozmiar | około 837 GiB |

```text
Lenovo L480 — PVE pve
├── VM 100: Home Assistant
├── CT 101: Docker
│   ├── Immich
│   └── Vaultwarden (Tailscale)
├── CT 102: AdGuard
├── CT 103: Claude Code (agent)
└── CT 104: Orca (agenci CLI)
        │
        ├── vzdump VM/CT ───────────────────────┐
        │                                        v
        └── /mnt/crucial/immich ── pxar ──> ASUS PBS: wd12
```

**Ważne:** bind mount Cruciala nie jest częścią `vzdump` CT 101. Bibliotekę Immicha kopiuje osobny skrypt. Nie usuwać ani nie odmontowywać `/mnt/crucial` — to aktywne źródło danych Immicha.

### Harmonogram i automatyzacja

| Zadanie | Godzina | Cel | Retencja |
|---|---:|---|---|
| WoL ASUS-a | Codziennie 01:00 (potwierdzone 2026-11-06) | MAC `10:c3:7b:1b:fa:6a`, broadcast `192.168.51.255:9` | — |
| `vzdump` VM/CT | Codziennie 02:00 | PBS `wd12` (`192.168.51.14:8007`) | `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` (HOM-26) |
| Backup biblioteki Immicha | Po `job-end` (albo `job-abort`) `vzdump` | `host/immich-library-auto` na PBS `wd12` | `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` (HOM-26) |
| Backup dokumentów (`/mnt/crucial/dokumenty`) | Po backupie Immicha, przed mediami; najpierw eksport Paperlessa | `host/documents-auto` na PBS `wd12` | `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` (HOM-105) |
| Backup filmów i muzyki (`/mnt/crucial/media`) | Po backupie Immicha, w tym samym skrypcie; pusty folder pominięty | `host/media-library-auto` na PBS `wd12` | `keep-daily=7`, `keep-weekly=4` (HOM-96) |

| Plik | Funkcja |
|---|---|
| `/usr/local/sbin/wake-pbs-for-backup` | Wysyła WoL i czeka na PBS `192.168.51.14:8007` |
| `/etc/systemd/system/wake-pbs-for-backup.timer` | Timer WoL ASUS-a |
| `/usr/local/sbin/immich-after-vzdump` | Hook `vzdump` (`script:` w `/etc/vzdump.conf`): uruchamia backup Immicha |
| `/usr/local/sbin/immich-pbs-backup` | Backup pxar i prune |
| `/usr/local/sbin/pbs-poweroff` | `ExecStopPost` usługi Immicha: czeka na koniec `vzdump` (maks. 2 h) i wyłącza ASUS-a, także po błędzie backupu |
| `/etc/systemd/system/immich-library-backup.timer` | Dawny timer 04:00; usunięty 2026-11-08 ([HOM-92](https://linear.app/pawel-linkshell-homelab/issue/HOM-92)) |
| `/etc/proxmox-backup/immich-backup.env` | Konfiguracja repozytorium; zawiera sekret — nie kopiować do dokumentacji |
| `/usr/local/sbin/wait-for-vzdump` (nakładka `immich-library-backup.service.d/vzdump-order.conf`) | Przed backupem Immicha czeka na koniec zadania `vzdump`, maks. 10 min |
| Pliki powyżej (bez env, klucza i `vzdump-check`) | W repo: [`.ai/platform/services/nightly-backup/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/nightly-backup/kod); `ssh pve-op deploy-diff nightly-backup` |
| `/usr/local/sbin/vzdump-check`, `/etc/systemd/system/vzdump-check.timer` | Wynik ostatniego zadania `vzdump` w dzienniku, o 06:00 i po backupie Immicha (nakładka `immich-library-backup.service.d/vzdump-check.conf`); niczego nie zmienia (HOM-21) |
| `/usr/local/sbin/straznik-lacza`, `/etc/systemd/system/straznik-lacza.timer` | Co minutę ping routera przez `vmbr0`; po ok. 3 min bez odpowiedzi diagnostyka karty USB w dzienniku i naprawa krokami (`ip link`, sterownik `r8152`, ponowne wykrycie USB), z przerwami i limitem 6 akcji na dobę; nigdy restart hosta ([HOM-475](https://linear.app/pawel-linkshell-homelab/issue/HOM-475), [`.ai/platform/services/straznik-lacza/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/straznik-lacza/kod)) |
| `/usr/local/sbin/slad-kernela`, `slad-kernela.service`, `nvme-bez-oszczedzania.service` | Systemowy NVMe bez APST i ASPM L1; dziennik kernela kopiowany na dysk Crucial na USB, `/mnt/crucial/.slad-kernela` ([`.ai/platform/services/nvme-lenovo/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/nvme-lenovo/kod), HOM-2082) |
| `/usr/local/sbin/update-report`, `/etc/systemd/system/update-report.timer` | Raport oczekujących aktualizacji (host, LXC, AdGuard, HA OS) do Homepage, co godzinę; niczego nie instaluje (HOM-42) |
| CT 101–104: `unattended-upgrades` | Poprawki bezpieczeństwa Debiana codziennie ok. 05:30, tylko repozytorium security, bez restartu (HOM-43) |

#### Kolejność

```text
Lenovo PVE pve                         ASUS PVE pbs / PBS wd12
      │                                           │
01:00 ├──────────── WoL UDP 9 ──────────────────>│ start
02:00 ├──────────── vzdump VM/CT ───────────────>│
po job-end ├──────── Immich pxar + prune ────────>│
      └──── SSH poweroff (zawsze, po końcu vzdump) >│ wyłączenie
```

**Kontrola:** sprawdź `TASK OK` dla `vzdump` w Historii zadań Lenovo PVE. Skrypty czekają na koniec zadania `vzdump`, ale nie weryfikują jego statusu przed wyłączeniem ASUS-a; wynik sprawdza `vzdump-check` o 06:00.

Incydent niedostępności Lenovo z 2026-11-06 zakończył się ręcznym restartem. Fragment logu z 13:34–13:35 potwierdza szerszą utratę łączności: oprócz PBS `192.168.51.14:8007` zawiodły połączenia Tailscale do wielu adresów oraz DNS do bramy `192.168.51.1`. Uplink `vmbr0` to USB Ethernet `enx6c1ff7d340ad`; `nic0` nie jest urządzeniem. Przyczyna sprzętowa lub konfiguracyjna pozostaje nieustalona, a w przekazanym fragmencie brak potwierdzenia zaniku linku uplinku. Błąd `termproxy` był skutkiem przerwanej sesji konsoli. [Opis i logi diagnostyczne](../../../../platform/services/nightly-backup/kod/README.md#incydent-lenovo-pbs-2026-11-06).

Szczegóły: [dokumentacja Lenovo](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md) · [spis automatyzacji](../../../../platform/services/nightly-backup/kod/README.md#spis-automatyzacji-homelabu).


## Notatka do wklejenia: Centrum danych Lenovo

> **Gdzie wkleić:** Lenovo PVE `pve` (`192.168.51.10`) → **Centrum danych** → **Notatki**.  
> **Rola:** główny host usług homelabu.

### Panele i usługi

| Urządzenie / usługa | Węzeł / ID | Adres / przejście |
|---|---|---|
| Lenovo PVE | `pve` | [https://pve.home:8006](https://pve.home:8006) |
| Lenovo — adres hosta | `pve` | `192.168.51.10` |
| Home Assistant | VM 100 | [http://192.168.51.11](http://192.168.51.11) |
| Docker / Immich / Vaultwarden | CT 101 | `192.168.51.12` |
| Immich | CT 101 | [http://192.168.51.12:2283](http://192.168.51.12:2283) |
| Immich Power Tools | CT 101 | [https://lab.home:8001](https://lab.home:8001) |
| Vaultwarden | CT 101 / Tailscale | [https://vault.tail5ef6d5.ts.net](https://vault.tail5ef6d5.ts.net) — tylko przez Tailscale |
| Homepage | CT 109 | [https://lab.home:3000](https://lab.home:3000) |
| AdGuard | CT 102 | [http://192.168.51.13](http://192.168.51.13) |
| Agent Claude Code | CT 103 | `192.168.51.15`; panel `merge-guard` (tylko odczyt) [http://192.168.51.15:8090](http://192.168.51.15:8090) |
| Orca (agenci) | CT 104 | `192.168.51.16` |
| ASUS PVE | `pbs` | [https://192.168.51.14:8006](https://192.168.51.14:8006) |
| PBS ASUS | usługa PBS | [https://192.168.51.14:8007](https://192.168.51.14:8007) |

### Topologia hostów i kopii

```text
 LENOVO L480 — PVE pve — 192.168.51.10
 ┌────────────────────────────────────────────────────┐
 │ VM 100: Home Assistant     CT 102: AdGuard         │
 │ CT 101: Docker                                     │
 │   ├── Immich                                       │
 │   └── Vaultwarden (Tailscale)                      │
 │ CT 103: Claude Code (agent)                        │
 │ CT 104: Orca (agenci CLI)                          │
 └───────────────────────────┬────────────────────────┘
                             │
                  Crucial X9 Pro USB
                  /mnt/crucial/immich
                             │ osobny backup plikowy pxar
                             ▼
 ASUS N550JK — PVE pbs / PBS 192.168.51.14:8007
                  datastore wd12 — WD USB 12 TB

 VM/CT ── vzdump codziennie 02:00 ──> PBS wd12
```

### Sprzęt, magazyny i harmonogram

| Element | Rola / ustawienie |
|---|---|
| Lenovo L480 | Główny PVE; i7-8550U, 32 GB RAM; USB Ethernet 2,5 GbE do portu 10G routera ASUS RT-AX89X; Tailscale subnet router `192.168.51.0/24` |
| Crucial X9 Pro USB | Aktywne dane Immicha pod `/mnt/crucial/immich`; nie jest celem backupu |
| ASUS N550JK | Host kopii; Ethernet 1 Gb/s; WoL MAC `10:c3:7b:1b:fa:6a` |
| WD USB 12 TB | PBS datastore `wd12` na ASUS-ie |
| WoL ASUS-a | Codziennie 01:00 (potwierdzone 2026-11-06) |
| `vzdump` | Codziennie 02:00; wszystkie VM/CT (`all=1`): VM 100, CT 101–104; `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` (HOM-26). Kopia definicji w repo: `.ai/platform/services/audit/kod/vzdump.json`, zgodność z hostem: `python3 .ai/platform/services/audit/kod/vzdump.py` (HOM-468) |
| Backup biblioteki Immicha | Po zakończeniu `vzdump` przez hook; `host/immich-library-auto`; `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` (HOM-26) |
| Backup dokumentów | Po backupie Immicha, przed mediami; eksport Paperlessa, potem `/mnt/crucial/dokumenty` → `host/documents-auto`; `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` (HOM-105) |
| Backup filmów i muzyki | Po backupie Immicha; `/mnt/crucial/media` → `host/media-library-auto`; `keep-daily=7`, `keep-weekly=4` (HOM-96) |

### Zasady operacyjne

- Dane bind mountu Cruciala **nie wchodzą** do `vzdump` CT 101. Bibliotekę kopiuje osobny skrypt na Lenovo.
- Stary magazyn i job `crucial-backup` oraz jego archiwa zostały usunięte 2026-11-05. Aktywny montaż `/mnt/crucial` nadal jest wymagany przez Immich.
- Po wykonaniu backupu Immicha i prune Lenovo wysyła ASUS-owi ograniczone polecenie poweroff. Potwierdź `TASK OK` dla `vzdump` osobno w Historii zadań Lenovo — skrypt nie weryfikuje wyniku zakończonego zadania.
- Nie przechowuj w notatkach haseł, sekretu tokenu PBS ani prywatnych kluczy SSH.

### Incydent z 2026-11-06

Lenovo PVE `pve` (`192.168.51.10`) nie odpowiadało na ping ani GUI; laptop został ręcznie wyłączony i ponownie uruchomiony. Logi pokazały, że od 13:29 storage `pbs-wd12` nie mógł połączyć się z PBS `192.168.51.14:8007`. ASUS/PBS był automatycznie wyłączony po backupie około 04:47, więc niedostępność `pbs-wd12` o 13:29 może być oczekiwana i sama nie tłumaczy niedostępności Lenovo. Błąd `termproxy` dotyczył sesji konsoli PTY. Przyczyna utraty pinga pozostaje nieustalona. Szczegóły: [incydent i dalsze kroki](../../../../platform/services/nightly-backup/kod/README.md#incydent-lenovo-pbs-2026-11-06).

### Szybkie przejścia do maszyn

| Gość | Panel |
|---|---|
| VM 100 — Home Assistant | [Otwórz VM 100](https://pve.home:8006/#v1:0:=qemu%2F100) |
| CT 101 — Docker | [Otwórz CT 101](https://pve.home:8006/#v1:0:=lxc%2F101) |
| CT 102 — AdGuard | [Otwórz CT 102](https://pve.home:8006/#v1:0:=lxc%2F102) |
| CT 103 — Claude (agent) | [Otwórz CT 103](https://pve.home:8006/#v1:0:=lxc%2F103) |
| CT 104 — Orca (agenci) | [Otwórz CT 104](https://pve.home:8006/#v1:0:=lxc%2F104) |

Więcej: [dokumentacja Lenovo](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md) · [spis automatyzacji](../../../../platform/services/nightly-backup/kod/README.md#spis-automatyzacji-homelabu).
