# Immich (CT 101, `/opt/immich`)

Biblioteka zdjęć. Opis biblioteki, kopii i dostępu agentów: karta OKF `immich` i rozdział „Duplikaty” niżej.

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/immich` |
| Adresy | `http://192.168.51.12:2283` (aplikacja na iPhonie, LAN i Tailscale); `https://lab.home:2283` (Caddy w CT 107, logowanie przez Pocket ID) |
| Wdrożenie | `ssh pve-op app-diff immich`, potem `python3 .ai/platform/services/smoke/kod/wdroz.py immich` (pliki z [`manifest.json`](manifest.json), od HOM-321) |
| Poza repo | `.env` (`DB_PASSWORD`, root `600`), `power-tools.env` (`600`, wzór [`power-tools.env.example`](power-tools.env.example)), `postgres/` (baza), `homelab-ca/homelab-ca.crt`, biblioteka `/mnt/crucial/immich` |

## Power Tools

Pomocnicza aplikacja webowa właściciela do zbiorczych prac w bibliotece (osoby, albumy, brakujące lokalizacje): serwis `power-tools` tego stosu, port `8001`, adres [https://lab.home:8001](https://lab.home:8001). Najpierw Pocket ID, potem konto Immicha ([HOM-2040](https://linear.app/pawel-linkshell-homelab/issue/HOM-2040)). Agenci jej nie używają.

- `IMMICH_API_KEY` w `power-tools.env` zostaje nieustawiony: z kluczem aplikacja działa bez logowania na jego koncie.
- Bez pliku `power-tools.env` w `/opt/immich` nie wstanie cały stos, także Immich.
- Aktualizacje wdraża się ręcznie razem z Immichem. Dane aplikacji są w wolumenie `immich-power-tools_data` (nazwa po dawnym osobnym stosie).

## Logowanie przez Pocket ID (HOM-321)

Pod adresem **`https://lab.home:2283`** strona logowania ma przycisk **„Zaloguj przez Pocket ID”** (passkey). Hasło działa dalej, pod oboma adresami. Aplikacja na iPhonie zostaje na `http://192.168.51.12:2283` i haśle; przełączenie jej na OIDC jest poza zakresem.

Jak Immich (v3.4.1, `server/src/services/auth.service.ts`) łączy konta: przy pierwszym logowaniu przez Pocket ID szuka konta po identyfikatorze OIDC (`sub`), a gdy go nie ma, po **adresie e-mail**, i zapisuje ten identyfikator w istniejącym koncie. Dlatego e-mail konta `pawel` w Pocket ID musi być **dokładnie taki sam** jak e-mail konta administratora Immicha. Inaczej Immich założy nowe, puste konto (gdy włączone jest „Auto register”). Logowanie hasłem (`passwordLogin`) jest niezależne od OAuth.

| Pole | Wartość |
|---|---|
| Klient w Pocket ID | nazwa `Immich`, *Callback URLs* `https://lab.home:2283/auth/login` i `https://lab.home:2283/user-settings`; PKCE może zostać włączone (Immich wysyła S256, gdy dostawca je obsługuje) |
| Ustawienia w Immichu | *Administration → Settings → Authentication Settings → OAuth*: włączone, *Issuer URL* `https://lab.home:1411`, Client ID, Client Secret, *Scope* `openid email profile`, *Signing algorithm* `RS256`, *Button text* `Zaloguj przez Pocket ID`, *Auto register* **wyłączone**, *Auto launch* wyłączone, *Mobile redirect URI override* wyłączone |
| Sekret | tylko w bazie Immicha (ustawienia systemu), wpisany w panelu administracji; nigdy w repo ani w `.env` |
| Certyfikat | `/opt/immich/homelab-ca/homelab-ca.crt` (z `http://lab.home/homelab-ca.crt`), w kontenerze `immich_server` przez `NODE_EXTRA_CA_CERTS`; bez niego Immich nie pobierze konfiguracji z `https://lab.home:1411` (`UNABLE_TO_GET_ISSUER_CERT_LOCALLY`) |

Test 16.11.2026 w CT 101 (kontener tymczasowy z obrazem `immich_server` v3.3.6, `openid-client` z obrazu): bez certyfikatu discovery Pocket ID kończy się `UNABLE_TO_GET_ISSUER_CERT_LOCALLY`, z `NODE_EXTRA_CA_CERTS` zwraca `issuer https://lab.home:1411`, PKCE `plain,S256`, podpis `RS256`.

Pod `http://192.168.51.12:2283` przycisk też się pokaże, ale logowanie nim się nie uda (ten adres powrotu nie jest zarejestrowany w Pocket ID). Tam loguj się hasłem.

Wyłączenie: w panelu Immicha wyłącz OAuth. Konto lokalne działa bez zmian.

## Wdrożenie przez pve-op (od HOM-321)

Jednorazowo właściciel oddaje katalog kontu aplikacji (uid 1000), jak przy innych stosach; `.env` i `postgres/` zostają bez zmian:

```bash
pct exec 101 -- chown 1000:1000 /opt/immich /opt/immich/docker-compose.yml
```

Potem agent (`ssh docker`) kładzie certyfikat, a `pve-op` wgrywa pliki z `main` i robi `docker compose up -d`:

```bash
ssh docker 'mkdir -p /opt/immich/homelab-ca && curl -fsS http://lab.home/homelab-ca.crt > /opt/immich/homelab-ca/homelab-ca.crt'
ssh pve-op app-diff immich
python3 .ai/platform/services/smoke/kod/wdroz.py immich   # app-deploy + smoke, app-rollback przy ❌
```

Przed zmianą wersji Immicha najpierw zrzut bazy (`pg_dumpall` do `/opt/immich/pre-pr<N>.sql.gz`, [`.ai/platform/services/smoke/kod/README.md`](../../../platform/services/smoke/kod/README.md#procedura-wdrożenia-agent)): `app-rollback` przywraca pliki, nie bazę po migracji.

Aktualizacje obrazów z Renovate nie wdrażają się same (Immich nie jest w `AUTO` w `.ai/platform/services/smoke/kod/renowacja.py`, powód w `RECZNE`, [HOM-420](https://linear.app/pawel-linkshell-homelab/issue/HOM-420)): Immich przy starcie migruje bazę Postgres, a `app-rollback` przywraca tylko pliki compose, więc automatyczne wycofanie uruchomiłoby stary obraz na nowej bazie. Po scaleniu PR Renovate agent czyta informacje o wydaniu, robi zrzut bazy (`.ai/platform/services/smoke/kod/README.md`, „Procedura wdrożenia (agent)”) i `python3 .ai/platform/services/smoke/kod/wdroz.py immich`. Do czasu wdrożenia stos jest na liście kafelka „Zgodność wdrożeń”.

## Duplikaty: ocena i bezpieczne sprzątanie (HOM-9)

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-9](https://linear.app/pawel-linkshell-homelab/issue/HOM-9). To ocena tylko do odczytu: nic nie zostało usunięte ani oznaczone. Liczby z wykrywania duplikatów Immicha zmierzono 14.11.2026 kluczem tylko do odczytu (sekcja „Wynik pomiaru”), decyzja właściciela jest na końcu. Ostateczne sprzątanie czeka na importy [HOM-6](https://linear.app/pawel-linkshell-homelab/issue/HOM-6), [HOM-7](https://linear.app/pawel-linkshell-homelab/issue/HOM-7) i [HOM-113](https://linear.app/pawel-linkshell-homelab/issue/HOM-113).

### Co już wiadomo

Pomiar z dysku (`/mnt/crucial/immich` w CT 101, tylko odczyt, 14.11.2026):

| Co | Wartość |
|---|---|
| Wersja Immicha | v3.3.6 |
| Oryginały (`library/admin`) | 697 GB, 163 987 plików (z plikami `.xmp`) |
| Filmy przekodowane / miniatury | 109 GB / 33 GB |
| Dysk Crucial | 947 GB z 1,8 TB zajęte (55%) |
| Lata z największą liczbą plików | 2023: 31 839 (128 GB), 2024: 34 294 (62 GB), 2025: 40 068 (79 GB), 2026: 16 751 (47 GB) |
| Pliki z dopiskiem `+1`, `+2` w nazwie (kolizja nazwy w tym samym dniu) | 2 631 plików zdjęć i filmów (4,1 GB), głównie z 2023 r. |

**Kolizje nazw to nie duplikaty.** Immich odrzuca identyczny plik (ta sama suma kontrolna) już przy wysyłce, więc dokładnych kopii w bibliotece nie ma. Plik `IMG_0324+1.png` oznacza tylko, że tego dnia był już inny `IMG_0324.png`. Porównanie rozmiarów: 2 521 z 2 631 par ma inny rozmiar (różne zdjęcia, np. licznik `IMG_xxxx` z dwóch telefonów), 83 różni się o mniej niż 5%, 20 ma ten sam rozmiar. Tylko te ~100 par to prawdopodobne duplikaty (ten sam obraz, inne metadane, np. kopia z Google Takeout).

**Prawdziwe duplikaty w Immichu to „prawie te same” zdjęcia:** to samo ujęcie jako HEIC z iPhone'a i JPG z Takeoutu, kopia pomniejszona, zrzut ekranu, wersja edytowana. Wykrywa je zadanie „Wykrywanie duplikatów” (podobieństwo obrazu z wyszukiwania inteligentnego). Wynik widać w Immichu: **Narzędzia → Przejrzyj duplikaty**, a przez API: `GET /api/duplicates`.

### Wynik pomiaru (14.11.2026)

Skrypt [`duplikaty.py`](duplikaty.py) wywołuje tylko `GET /api/duplicates` i `GET /api/server/statistics` i podał:

- liczbę grup duplikatów i zdjęć w grupach,
- ile zdjęć poszłoby do kosza według reguły „zostaw najlepszy” i ile miejsca to zwolni,
- skąd pochodzą kopie do kosza: urządzenie wysyłające (`deviceId`: aplikacja na iPhonie, `immich-go` z Takeoutu, Immich CLI ze starych folderów), format i rok,
- ile grup ma ulubione zdjęcie po stronie „do kosza” (te grupy trzeba przejrzeć ręcznie).

| Miara | Wynik |
|---|---|
| Biblioteka | 100 175 zdjęć i 13 040 filmów, 794,3 GB |
| Grupy duplikatów | 1 677 (1 503 po 2 zdjęcia, 104 po 3, 36 po 4, reszta 5–17; 8 grup ma 10 i więcej) |
| Zdjęcia w grupach | 3 760 |
| Do kosza / miejsce do odzyskania | 2 083 plików / ok. 5,8 GB (0,7% biblioteki) |
| Grupy z ulubionym po stronie „do kosza” | 0 |
| Źródła (iPhone / Takeout / stare foldery) | nie do ustalenia: odpowiedź `GET /api/duplicates` nie zawiera `deviceId`, więc podział wg urządzenia jest pusty |

Do kosza poszłyby według typu: JPG 615, PNG 590, HEIC 540, MP4 211, JPEG 52, AVI 39, DNG 24, WebP 10, MOV 1, GIF 1. Według roku zdjęcia: 2025 – 557, 2024 – 445, 2026 – 428, 2023 – 394, a łącznie 259 ze starszych lat (2007–2022, najwięcej 2011: 63).

Najczęstsze pary w grupie: HEIC+HEIC 430, PNG+PNG 324 (zrzuty ekranu), JPG+JPG 214, MP4+MP4 159, DNG+JPG 112 (RAW i jego podgląd: zostaje DNG), HEIC+JPG 86, JPEG+JPG 52, AVI+AVI 39.

**Wnioski:** zysk jest mały (5,8 GB), więc to porządki, nie odzyskiwanie miejsca. Grupy PNG+PNG, HEIC+HEIC i MP4+MP4 to często serie lub podobne ujęcia, nie kopie: przeglądać je uważniej. Grupy DNG+JPG i HEIC+JPG są najbezpieczniejsze (ta sama scena, inny format).

### Reguła „zostaw najlepszy”

W każdej grupie zostaje jedno zdjęcie, wybrane po kolei według:

1. **Twoje oznaczenia:** ulubione i ocena. Zdjęcie oznaczone przez Ciebie nigdy nie idzie do kosza automatycznie.
2. **Rozdzielczość:** większa wygrywa.
3. **Format bliższy oryginałowi:** DNG/RAW, potem HEIC i MOV, potem JPG, na końcu PNG (zrzuty).
4. **Metadane:** jest GPS, data wykonania, model aparatu.
5. **Większy plik:** mniej kompresji.
6. Przy remisie: starszy upload.

Przy rozwiązywaniu grupy Immich przenosi na zachowane zdjęcie albumy, ulubione, ocenę, opis i lokalizację z kopii. **Nie łącz automatycznie** serii zdjęć (burst) ani ujęć robionych celowo kilka razy: to podobne zdjęcia, nie kopie. Takie grupy oznacz „Zachowaj wszystkie”.

### Bezpieczna procedura

1. **Najpierw importy:** HOM-6 (`s20plus`, `Jan_Devices`), HOM-7 (dysk `I:`) i HOM-113 (Takeout drugiego konta). Każdy import doda nowe duplikaty, więc sprzątanie przed nimi trzeba by powtarzać.
2. **Ponowne wykrywanie:** Administracja → Zadania → „Wykrywanie duplikatów” → „Wszystkie”. Poczekać, aż kolejka będzie pusta.
3. **Pomiar:** agent uruchamia `python3 .ai/modules/immich/kod/duplikaty.py --json …` (w CT 103) i dopisuje liczby do tabeli wyżej.
4. **Kopia przed sprzątaniem:** sprawdzić, że ostatnia nocna kopia biblioteki do PBS (`host/immich-library-auto`, [opis](../../../infra/nodes/asus/kod/README.md)) skończyła się dobrze i jest z ostatniej nocy. Ta kopia trzyma 14 dziennych, 8 tygodniowych i 12 miesięcznych kopii (około roku), więc usunięte oryginały da się odtworzyć długo po opróżnieniu kosza.
5. **Kosz z 30 dniami:** Administracja → Ustawienia → Kosz: włączony, 30 dni. Duplikaty idą do kosza, nie są kasowane od razu.
6. **Próba na małej partii:** w „Przejrzyj duplikaty” rozwiązać ręcznie 20–30 grup, sprawdzić albumy i ulubione na zachowanych zdjęciach.
7. **Reszta:** grupami, z podglądem. Grupy z ulubionym po stronie kosza i serie: ręcznie.
8. **Sprawdzenie po 30 dniach:** przed automatycznym opróżnieniem kosza przejrzeć go jeszcze raz. Po opróżnieniu miejsce na Crucial zwalnia się od razu; w PBS dopiero po wygaśnięciu starych kopii i garbage collection.

### Decyzja właściciela

Decyzja z 14.11.2026 („ja”): **grupy rozwiązuje właściciel w Immichu** (Narzędzia → Przejrzyj duplikaty). Agent ma klucz tylko do odczytu (`~/.config/homelab/immich-duplikaty` w CT 103), tylko mierzy i nigdy nie usuwa. Klucz z prawem usuwania nie powstaje.

### Przy okazji

- 26 plików ma datę w roku 2036 (folder `library/admin/2036`): zła data w metadanych. Do poprawienia w Immichu przy przeglądzie, poza tym zadaniem.
