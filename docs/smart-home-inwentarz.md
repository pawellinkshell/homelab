# Smart home: pełny inwentarz i raport

Jeden skrypt pobiera z każdego systemu wszystko, co jego API udostępnia: urządzenia, pokoje, sceny, automatyzacje (z warunkami i urządzeniami, których dotyczą), stan połączenia, baterie i firmware. Z tego powstaje raport po polsku: co działa, co nie, które automatyzacje opierają się na martwych urządzeniach, jakie obszary założyć w Home Assistancie. Zadanie: HOM-267, plan całości: HOM-261 (`docs/smart-home-plan.md`, PR #265).

Skrypt: `.ai/modules/homeassistant/kod/inwentarz.py`. Huby i chmury obsługuje biblioteką standardową Pythona; Roomba i Garmin potrzebują dwóch przypiętych bibliotek (`.ai/modules/homeassistant/kod/requirements.txt`, sekcja „Zależności”). Agent instaluje skrypt w CT 103 jako `~/.local/bin/smart-home-inwentarz`.

## Skąd dane

| System | Źródło | Na czym wzorowane (GitHub/PyPI) | Co daje |
|---|---|---|---|
| Philips Hue | mostek lokalnie, `GET /clip/v2/resource` | `aiohue`, specyfikacja openhue | urządzenia, pokoje, strefy, sceny, automatyzacje (`behavior_instance`), łączność Zigbee, baterie, aktualizacje |
| IKEA DIRIGERA | hub lokalnie, `:8443/v1` | `Leggin/dirigera`, `lpgera/dirigera` | urządzenia, pokoje, sceny i harmonogramy (wyzwalacze, akcje), zestawy urządzeń, stan huba |
| Aqara (M3) | chmura Aqara Open API v3 (`open-ger`) | `Darkdragon14/ha-aqara-devices`, `aqara/aqara-mcp-server` | pozycje (dom → pokoje), urządzenia online/offline, sceny z listą sterowanych urządzeń, automatyzacje z warunkami |
| SmartGateway (Tuya) | chmura Tuya IoT, projekt połączony z aplikacją Smart Life | `jasonacox/tinytuya` | urządzenia (też podurządzenia bramki), pokoje, sceny, automatyzacje; klucze lokalne są usuwane |
| LG ThinQ | chmura ThinQ Connect z tokenem PAT | `thinq-connect/pythinqconnect` (oficjalna) | urządzenia, profil (co potrafią), stan |
| Electrolux | Electrolux Group Developer API | `electrolux-group-developer-sdk` (oficjalna) | urządzenia, informacje, możliwości, stan i połączenie |
| iRobot (Roomba, Braava) | robot lokalnie, MQTT po TLS na porcie 8883 | `pschmitt/roombapy` (używana, przypięta) | model, SKU, firmware, bateria, pojemnik, faza i czas ostatniej misji |
| Withings | Withings Public API, OAuth2, zakres `user.info` | dokumentacja Withings | urządzenia: model, firmware, bateria, ostatnia synchronizacja; **bez pomiarów** |
| Garmin | Garmin Connect (brak publicznego API dla osób prywatnych) | `cyberjunky/python-garminconnect` (używana, przypięta) | urządzenia: model, firmware, ostatnia synchronizacja; **bez danych o zdrowiu i aktywności** |

Samsung SmartThings nie jest w skrypcie: decyzja w HOM-264 (płatny plan od 15.12). Tanita RD-545 (waga Bluetooth, aplikacja My Tanita) nie ma publicznego API: jest w raporcie jako wpis ręczny (`reczne-dodaj`, niżej).

Wartości pomiarów zdrowotnych (ciśnienie, waga, tętno, sen, aktywność) nie są pobierane: Withings dostaje tylko zakres `user.info`, a z Garmina skrypt czyta wyłącznie listę urządzeń. Import historii pomiarów to osobna decyzja właściciela.

Huby lokalne mają certyfikaty z własnym podpisem. Skrypt zapamiętuje skrót certyfikatu przy parowaniu i przed każdym zapytaniem sprawdza, czy to ten sam hub; inny certyfikat = koniec, klucz nie wychodzi.

## Co musisz zrobić (raz na system)

Klucze leżą w CT 103 w `~/.config/homelab/smart-home/` (katalog 700, pliki 600). Polecenia uruchamiasz w CT 103 jako `claude` (`pct enter 103`, potem `su - claude`). Na początek:

```bash
install -d -m 700 ~/.config/homelab/smart-home
cd ~/.config/homelab/smart-home
```

**Philips Hue** (2 minuty): uruchom, potem naciśnij okrągły przycisk na mostku.

```bash
smart-home-inwentarz hue-paruj --ip ADRES_MOSTKA
```

**IKEA DIRIGERA** (2 minuty): uruchom, potem naciśnij przycisk akcji na spodzie huba.

```bash
smart-home-inwentarz dirigera-paruj --ip ADRES_HUBA
```

**LG ThinQ**: [https://connect-pat.lgthinq.com](https://connect-pat.lgthinq.com) → zaloguj kontem LG → „Create token” → zaznacz tylko odczyt (lista urządzeń, profil, stan) → skopiuj token.

```bash
read -rs t && printf %s "$t" > lg-pat && chmod 600 lg-pat && unset t
```

**Electrolux**: [https://developer.electrolux.one](https://developer.electrolux.one) → zaloguj kontem z aplikacji Electrolux → „Dashboard” → klucz API i „Generate token” → skopiuj klucz API i refresh token (skrypt sam odnawia token).

```bash
read -rs t && printf %s "$t" > electrolux-api-key && unset t
read -rs t && printf %s "$t" > electrolux-refresh-token && unset t
chmod 600 electrolux-*
```

**Aqara**: [https://developer.aqara.com](https://developer.aqara.com) → konto deweloperskie (tym samym e-mailem co aplikacja Aqara Home) → nowy projekt, serwer Europa → skopiuj App ID, Key ID, App Key. Potem kod przyjdzie e-mailem; skrypt pyta o niego bez wyświetlania.

```bash
read -rs t && printf %s "$t" > aqara-app-id && unset t
read -rs t && printf %s "$t" > aqara-key-id && unset t
read -rs t && printf %s "$t" > aqara-app-key && unset t
chmod 600 aqara-*
smart-home-inwentarz aqara-paruj --konto TWOJ_EMAIL_AQARA
```

**SmartGateway (Tuya)**, tylko jeśli bramka jest w aplikacji Smart Life / Tuya Smart: [https://platform.tuya.com](https://platform.tuya.com) → Cloud → Development → Create Cloud Project (Smart Home, Central Europe) → Devices → Link App Account → zeskanuj kod aplikacją → Overview: Access ID i Access Secret.

```bash
read -rs t && printf %s "$t" > tuya-api-key && unset t
read -rs t && printf %s "$t" > tuya-api-secret && unset t
chmod 600 tuya-*
```

**iRobot (Roomba, Braava)**: robot stoi na stacji i jest w tej samej sieci co CT 103. Uruchom polecenie, a gdy skrypt poprosi, przytrzymaj przycisk HOME na robocie ok. 2 s, aż zagra sygnał. Nazwa to krótka etykieta pliku (małe litery, cyfry, myślniki). Adres IP robota: aplikacja iRobot Home → robot → Ustawienia → Informacje o robocie (albo lista klientów w routerze).

```bash
smart-home-inwentarz roomba-paruj --ip ADRES_ROBOTA --nazwa s9
smart-home-inwentarz roomba-paruj --ip ADRES_ROBOTA --nazwa braava
```

Gdy robot jest w innej sieci Wi-Fi i CT 103 go nie widzi, zapisz go ręcznie (model, SKU i firmware z aplikacji), żeby był w raporcie:

```bash
smart-home-inwentarz roomba-dodaj --nazwa s9 --model "Roomba s9+" --sku s955840 --firmware 22.29.10
```

Roboty iRobot mają stare certyfikaty TLS, więc skrypt łączy się z nimi z obniżonym poziomem OpenSSL (`@SECLEVEL=0`). Połączenie jest tylko w sieci domowej.

**Urządzenia bez API** (np. waga Tanita RD-545): wpis ręczny, który trafia tylko do raportu.

```bash
smart-home-inwentarz reczne-dodaj --nazwa tanita --producent Tanita --model RD-545 --aplikacja "My Tanita" --polaczenie "BLE → telefon → chmura My Tanita"
```

**Withings**: [https://developer.withings.com](https://developer.withings.com) → Dashboard → „Create an application” (Public API integration, nazwa np. `homelab-inwentarz`, adres zwrotny (callback URL) dokładnie `http://localhost:8765/withings`) → skopiuj Client ID i Secret i wklej po kolei. Ostatnie polecenie wypisze link: otwórz go, zaloguj się, kliknij „Allow”. Przeglądarka przejdzie na `http://localhost:8765/withings?...` i pokaże błąd, to normalne: skopiuj cały adres z paska i wklej do skryptu.

```bash
read -rs t && printf %s "$t" > withings-client-id && unset t
read -rs t && printf %s "$t" > withings-client-secret && unset t
chmod 600 withings-*
smart-home-inwentarz withings-paruj
```

Jeśli portal nie przyjmie adresu `http://`, wpisz w nim `https://localhost/withings` i uruchom `smart-home-inwentarz withings-paruj --callback https://localhost/withings`.

Refresh token Withingsa zmienia się przy każdym użyciu; skrypt zapisuje nowy (`withings-refresh`).

**Garmin**: jedno logowanie. Skrypt pyta o e-mail, hasło i kod MFA (hasło nie jest widoczne ani zapisywane). Zostają tylko tokeny w `garmin-tokeny/` (katalog 700); gdy wygasną, eksport zgłosi błąd logowania: wtedy uruchom `garmin-paruj` ponownie.

```bash
smart-home-inwentarz garmin-paruj
```

Adresy mostka i huba: aplikacja Hue (Ustawienia → Mostki → ⓘ) i aplikacja IKEA Home smart (Hub → Informacje); w prośbie w Linear agent podaje aktualne. Skrypt zapisuje adres przy parowaniu (`hue-ip`, `dirigera-ip`); gdy router da hubowi inny adres, sparuj ponownie z nowym `--ip`.

Sprawdzenie, które systemy są gotowe (pokazuje tylko nazwy plików): `smart-home-inwentarz stan`.

## Zależności

Roomba i Garmin potrzebują bibliotek `roombapy` i `garminconnect` w wersjach z `.ai/modules/homeassistant/kod/requirements.txt`. Leżą w osobnym środowisku `~/.local/share/smart-home-inwentarz/venv`; gdy ono istnieje, `smart-home-inwentarz` sam uruchamia się jego Pythonem. Bez niego pozostałe systemy działają, a Roomba i Garmin kończą się jednym komunikatem „brak modułu”.

CT 103 potrzebuje raz pakietu `python3-venv` (root, właściciel). Potem agent instaluje albo aktualizuje biblioteki tymi samymi poleceniami (także po aktualizacji pinów przez Renovate):

```bash
cd ~/homelab && git fetch -q origin main
python3 -m venv ~/.local/share/smart-home-inwentarz/venv
git show origin/main:.ai/modules/homeassistant/kod/requirements.txt > ~/.local/share/smart-home-inwentarz/requirements.txt
~/.local/share/smart-home-inwentarz/venv/bin/pip install -q -r ~/.local/share/smart-home-inwentarz/requirements.txt
git show origin/main:.ai/modules/homeassistant/kod/inwentarz.py > ~/.local/bin/smart-home-inwentarz && chmod 755 ~/.local/bin/smart-home-inwentarz
```

`smart-home-inwentarz stan` pokazuje wiersz „zależności”, gdy środowiska brakuje.

## Eksport i raport

```bash
smart-home-inwentarz eksport          # wszystkie gotowe systemy; albo np. eksport hue dirigera
smart-home-inwentarz raport --wyjscie ~/smart-home-inwentarz/raport.md
```

Zrzuty: `~/smart-home-inwentarz/<data>/<system>.json` (katalog 700). Nie trafiają do repo: to pełna mapa domu.

Aqara ma limit zapytań: przy setkach scen i automatyzacji odpowiada kodem 429. Skrypt czeka wtedy coraz dłużej (2, 5, 10, 20, 40 s) i ponawia, więc eksport Aqary trwa kilka do kilkunastu minut. Gdy 5 zapytań z rzędu nadal dostaje 429, skrypt przerywa pobieranie szczegółów i zapisuje to jako błąd częściowy. Po pełnym przebiegu limit bywa wyczerpany na jakiś czas (nawet odświeżenie tokenu dostaje 429): kolejny eksport Aqary uruchom dopiero po godzinie.

Raport ma części:

- podsumowanie: liczba urządzeń, online/offline, pokoje, sceny, automatyzacje i droga do HA dla każdego systemu,
- co nie działa: urządzenia offline lub z problemem łączności, baterie ≤ 20 %, czekające aktualizacje,
- automatyzacje do sprawdzenia: wyłączone albo oparte na urządzeniu offline lub nieistniejącym,
- urządzenia sterowane scenami Aqara: tych Home Assistant nie automatyzuje (zasada z HOM-11),
- urządzenia bez pokoju, ta sama nazwa w kilku systemach (dubel przez Matter albo kolizja nazw),
- propozycja obszarów w HA: pokoje ze wszystkich systemów scalone po nazwie,
- pełna lista urządzeń, scen i automatyzacji każdego systemu.

## Co dalej

- Pierwszy raport i wnioski: komentarz w HOM-267.
- Obszary, nazwy i automatyzacje między systemami w Home Assistancie: HOM-265, gdy agenci dostaną dostęp do API HA (HOM-247).
- Huby do HA: HOM-262 (Hue, LG), HOM-258 (Aqara), HOM-263 (IKEA, SmartGateway), HOM-264 (Electrolux).
- Roomba do HA: lokalna integracja iRobot Roomba potrzebuje stałego adresu robota: `roomba-s9.home` (`.19`) i `braava-m6.home` (`.20`), rezerwacje na routerze.
- Historia pomiarów (Tanita, Withings, Garmin): osobne zadanie, wnioski w HOM-267.
