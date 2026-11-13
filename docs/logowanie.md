# Jedno logowanie i podgląd dla agentów

> **Stan:** 13 listopada 2026 r. — projekt, jeszcze nic nie jest wdrożone. Zadanie: [HOM-229](https://linear.app/pawel-linkshell-homelab/issue/HOM-229); projekt w Linear: „Jedno logowanie i podgląd dla agentów”.

## Problem

Każda usługa ma własny login i hasło. W domu wpisujesz je osobno w Immichu, Paperlessie, Firefly, Jellyfinie, Proxmoxie, webmailu i kilku panelach. Adresy to `192.168.51.12:8000`, bez HTTPS. Do tego agenci AI nie mają bezpiecznego sposobu, żeby obejrzeć usługę jak człowiek — tylko klucze API do pojedynczych testów.

Cel:

1. **Zaufane urządzenie loguje się raz** — passkey (Face ID, Windows Hello), długa sesja; potem usługi otwierają się same.
2. **HTTPS i czytelne nazwy** — `zdjecia.lab.<domena>` zamiast adresu z portem.
3. **Agenci tylko oglądają** — osobna bramka, przez którą agent widzi usługi, ale nie może niczego zmienić ani usunąć.

## Słowniczek

| Pojęcie | Co to jest | Po co nam |
|---|---|---|
| **Reverse proxy** | Jeden serwer WWW „przed” usługami. Przyjmuje wszystkie połączenia HTTPS i przekazuje je do właściwej usługi po nazwie. | Jedno miejsce na HTTPS, nazwy i sprawdzenie, kto wchodzi. Sam nie loguje — tylko pyta dostawcę tożsamości. |
| **Dostawca tożsamości (IdP)** | Usługa, która wie, kim jesteś (Pocket ID, Authelia, Authentik). | Logujesz się tylko tam; usługi mu ufają. |
| **SSO / OIDC** | Standard „zaloguj przez…”. Usługa przekierowuje do IdP, IdP odsyła potwierdzenie. | Immich, Paperless, Proxmox, PBS, File Browser mają to wbudowane. |
| **Forward auth** | Proxy pyta IdP przed wpuszczeniem do usługi, która sama logowania nie ma. | Homepage, Cezar, Spliit, odtwarzacz wizjera. |
| **Passkey** | Klucz zapisany w telefonie lub komputerze, odblokowany Face ID / odciskiem. Nie da się go wyłudzić stroną-podróbką. | Logowanie jednym dotknięciem, bez hasła. |
| **Certyfikat wildcard** | Jeden certyfikat HTTPS na `*.lab.<domena>`. | Działa dla każdej nowej usługi bez dodatkowej pracy. Passkeye wymagają HTTPS. |

## Rekomendacja

**Caddy (reverse proxy) + Pocket ID (logowanie tylko passkeyami) + własna domena z certyfikatem wildcard.**

```mermaid
flowchart LR
  T[Telefon / laptop<br>w domu lub przez Tailscale] -->|HTTPS *.lab.domena| C[Caddy<br>CT 101 :443]
  C -->|OIDC| P[Pocket ID<br>passkeys]
  C --> I[Immich, Paperless,<br>PVE, PBS, File Browser]
  C -->|forward auth| F[Homepage, Cezar,<br>Spliit, wizjer]
  C -->|nagłówek| H[Firefly III, Navidrome]
  A[Agenci CT 103/104] --> G[Bramka podglądu<br>tylko odczyt]
  G --> I
  G --> F
  G --> H
```

Dlaczego tak:

- **Pocket ID** to najprostszy dostawca: jeden mały kontener, tylko passkeye (nie ma haseł do wycieku), OIDC dla wszystkich usług z listy. Authelia i Authentik umieją więcej (reguły, grupy, LDAP), ale to dużo konfiguracji jak na jednego użytkownika i partnerkę.
- **Caddy** już działa u nas (Cezar), sam odnawia certyfikaty, konfiguracja w jednym pliku w repo.
- **Własna domena** to jedyna droga do prawdziwego HTTPS w LAN bez instalowania własnego certyfikatu na każdym telefonie. Nazwy `.home` się nie nadają: router daje jedną nazwę na adres IP, a certyfikatów dla `.home` nikt nie wystawi.

### Nazwy i certyfikaty — porównanie

| Wariant | HTTPS | W domu bez Tailscale (iPhone) | Poza domem | Koszt / praca |
|---|---|---|---|---|
| **A. Własna domena, `*.lab.<domena>` → `192.168.51.12`** (rekomendacja) | ✅ prawdziwy, wildcard (DNS-01) | ✅ | ✅ przez Tailscale (subnet router `pve` już kieruje `192.168.51.0/24`) | domena: kilkadziesiąt zł rocznie; token DNS tylko do jednej strefy |
| B. Nazwy Tailscale `*.tail5ef6d5.ts.net` | ✅ | ❌ trzeba ręcznie włączać Tailscale (On Demand wyłącza go w domu, [HOM-38](https://linear.app/pawel-linkshell-homelab/issue/HOM-38)) | ✅ | osobny sidecar na każdą usługę (tak jest dziś) |
| C. Nazwy `.home` | ❌ własny certyfikat na każdym urządzeniu | ✅ | ✅ | jedna nazwa na IP; passkeye nie zadziałają bez zaufanego HTTPS |

W wariancie A rekord DNS jest publiczny, ale wskazuje adres prywatny `192.168.51.12` — z internetu nic się nie otworzy, nie otwieramy żadnego portu na routerze. Działa tak samo w AdGuardzie i w routerze (oba pytają publiczny DNS), więc spełnia zasadę „nazwa działa w obu serwerach DNS”. Do sprawdzenia przy wdrożeniu: ochrona przed „DNS rebinding” na routerze i w AdGuardzie (blokuje odpowiedzi z adresem prywatnym) — jeśli jest włączona, wyjątek dla `lab.<domena>`.

Sidecary Tailscale (`docs`, `finanse`, `poczta`, …) zostają do czasu przełączenia; potem można je wyłączać, bo przez Tailscale wejdzie się tą samą nazwą co w domu.

## Usługi — co obsługują

| Usługa | Jak podpiąć | Aplikacja na telefonie | Uwagi |
|---|---|---|---|
| Immich | OIDC wbudowane | ✅ aplikacja Immich obsługuje logowanie OIDC | konto lokalne zostaje jako awaryjne |
| Paperless-ngx | OIDC (django-allauth) | aplikacje firm trzecich — token API | |
| Proxmox VE, PBS | realm OpenID obok `root@pam` | — | `root@pam` z 2FA zostaje jako awaryjne |
| File Browser Quantum | OIDC wbudowane | — | |
| Jellyfin | wtyczka SSO (społeczność) | ❌ aplikacje TV/telefon — Quick Connect | do sprawdzenia przy wdrożeniu; można zostawić własne logowanie |
| Firefly III | nagłówek z proxy (`remote_user_guard`) | — | tylko jeśli proxy jest jedyną drogą; port `8100` w LAN trzeba wtedy zamknąć |
| Navidrome | nagłówek z proxy | ❌ klienci Subsonic — własne hasło | |
| Homepage, Cezar, Spliit, Immich Power Tools, odtwarzacz go2rtc | forward auth | — | dziś bez logowania albo basic auth |
| Webmail (Roundcube) | zostaje własne logowanie | — | logowanie jest do Dovecota; SSO tu kosztuje więcej niż daje |
| Home Assistant | zostaje własne logowanie | ✅ aplikacja HA i tak trzyma sesję | brak OIDC w standardzie |
| AdGuard Home | forward auth albo bez zmian | — | |
| **Vaultwarden** | **zostaje poza SSO** | ✅ | sejf przechowuje dane do naprawy SSO; nie może od niego zależeć. Hasło główne i tak jest potrzebne do odszyfrowania |
| API maszynowe (hoststats, Paperless MCP, claude-usage) | bez zmian | — | tokeny, nie przeglądarka |

## Zaufane urządzenia

- Zaufane urządzenie = takie, na którym zapisałeś passkey w Pocket ID (telefon, laptop). Sesja Pocket ID i sesje usług trwają długo (np. 30 dni), więc logujesz się rzadko i zawsze jednym dotknięciem.
- Nowe urządzenie: jednorazowy link logowania z Pocket ID na zaufanym urządzeniu → dodanie passkeya.
- Zgubione urządzenie: usunięcie jego passkeya i sesji w Pocket ID.
- Partnerka: osobne konto w Pocket ID, tylko do usług, z których korzysta (np. Spliit).
- Później (opcjonalnie): rozpoznawanie urządzeń z Tailscale (`tsidp`) — urządzenie w tailnecie jest zalogowane bez dotyku. Nie działa w domu przy wyłączonym Tailscale, więc nie zastępuje passkeyów.

## Bramka podglądu dla agentów

Agenci (sesje w CT 103, Cezar w CT 104) mają widzieć usługi jak człowiek, ale **nie mogą niczego zmienić**. Dwie warstwy, niezależne od SSO — można je wdrożyć wcześniej:

1. **Konto tylko do odczytu w aplikacji**, tam gdzie aplikacja to umie: Immich — klucz API z samymi uprawnieniami `*.read`; Paperless — użytkownik z uprawnieniem „widok”; Proxmox — `PVEAuditor`, PBS — `Audit`; Home Assistant — użytkownik bez admina.
2. **Bramka (osobny Caddy)**, która przepuszcza tylko odczyt: `GET` i `HEAD`, plus wpisane na listę odczyty przez `POST` (np. wyszukiwanie w Immichu). Każda inna próba (`PUT`, `PATCH`, `DELETE`, zwykły `POST`) dostaje `403` i trafia do logu. Bramka sama wstawia klucz lub sesję — **narzędzia agenta nie dostają żadnego hasła** (agent z `ssh docker` wciąż może odczytać dane bramki, odcięcie: [HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247); szczegóły w [Bramka podglądu](bramka-podgladu.md#ograniczenia)). Wpuszcza tylko CT 103 i CT 104.

Druga warstwa chroni też tam, gdzie aplikacja nie ma ról (Firefly III, Spliit, Homepage).

Przeglądanie: Playwright (Chromium) w kontenerze, sterowany przez MCP. Agent czyta stronę jako drzewo dostępności — tekst, przyciski, tabele — zamiast zrzutów ekranu; zrzut tylko na żądanie. Z tego samego wyrosną testy E2E na kafelku „Testy działania”. Wdrożenie bramki: [Bramka podglądu dla agentów](bramka-podgladu.md). Zadania: [HOM-233](https://linear.app/pawel-linkshell-homelab/issue/HOM-233), [HOM-234](https://linear.app/pawel-linkshell-homelab/issue/HOM-234).

## Kolejność wdrożenia

| Krok | Zadanie | Zależy od |
|---|---|---|
| 1 | Bramka podglądu dla agentów (obecne adresy) | — |
| 2 | Przeglądarka dla agentów i testy E2E | 1 |
| 3 | Reverse proxy Caddy z HTTPS i nazwami | decyzja o domenie |
| 4 | Pocket ID i OIDC w usługach | 3 |
| 5 | Forward auth dla usług bez logowania | 4 |
| 6 | Wyłączenie zbędnych sidecarów Tailscale i portów w LAN | 5, po tygodniu działania |

Zadania w Linear: [HOM-230](https://linear.app/pawel-linkshell-homelab/issue/HOM-230) (proxy), [HOM-231](https://linear.app/pawel-linkshell-homelab/issue/HOM-231) (Pocket ID), [HOM-232](https://linear.app/pawel-linkshell-homelab/issue/HOM-232) (forward auth).

## Ryzyka i zasady

- **Lenovo padnie → logowanie też.** Usługi i tak są wtedy na Lenovo, więc nic nie tracimy; konta lokalne (`root@pam`, admin Immicha) zostają jako awaryjne, hasła w sejfie.
- **Jedna brama = jeden cel ataku.** Pocket ID tylko w LAN i tailnecie, bez otwartych portów; aktualizacje przez Renovate + WUD; kopia bazy w nocnym `vzdump`.
- **Nagłówki z proxy** (Firefly, Navidrome) są bezpieczne tylko, gdy do usługi nie da się wejść z pominięciem proxy — port w LAN zamykamy w tym samym PR.
- Każdy nowy element (Caddy, Pocket ID, bramka) dostaje kafelek, kopię i aktualizacje w tym samym PR — zasada z `CLAUDE.md`.

## Decyzje właściciela

1. **Domena** — kupno domeny (np. `.pl` lub `.eu`) i strefa DNS w Cloudflare (darmowa, ma API dla certyfikatu). Prośba z krokami w [HOM-229](https://linear.app/pawel-linkshell-homelab/issue/HOM-229).
2. Vaultwarden, Home Assistant i webmail zostają z własnym logowaniem (rekomendacja; zmiana później jest możliwa).
