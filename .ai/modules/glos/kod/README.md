# Asystent głosowy po polsku (Piper + Speech-to-Phrase)

Lokalny polski asystent w Home Assistancie ([HOM-259](https://linear.app/pawel-linkshell-homelab/issue/HOM-259), rekomendacja: [Rekomendacja i pilot](#rekomendacja-i-pilot-hom-13)). Dwie usługi Wyoming w CT 101, z którymi łączy się HA (VM 100). Nagrania i odpowiedzi nie wychodzą z domu.

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/glos` |
| Tekst na mowę | Piper `rhasspy/wyoming-piper`, `192.168.51.12:10200` (Wyoming, tylko LAN) |
| Tempo mowy | `--length-scale` = `PIPER_TEMPO` w `/opt/glos/.env`, domyślnie `0.8` (1 = naturalne, mniej = szybciej; HOM-355) |
| Mowa na tekst | Speech-to-Phrase `rhasspy/wyoming-speech-to-phrase` **1.4.x**, `192.168.51.12:10300` (Wyoming, tylko LAN) |
| Dane | `piper-data/` (głosy), `s2p-models/` (polski model Coqui STT), `s2p-train/` (wytrenowane zdania); w `vzdump` CT 101, a po stracie pobierają się i trenują same |
| Sekret | `/opt/glos/.env` (600): `HA_TOKEN`, token długoterminowy HA „speech-to-phrase (CT 101)”, wpis w sejfie „Home Assistant — speech-to-phrase”; bez niego compose nie uruchomi stosu |
| Powiązania | adres HA, token, dziennik przejęć i skrypty repo to `needs` w [`module.yaml`](../module.yaml); ich wartości są w wygenerowanym katalogu `.ai/domains/_spiecie/glos/` (HOM-2144) |
| Strony WWW | brak (protokół Wyoming); kafelek „Asystent głosowy” na stronie Smart home prowadzi tutaj |

## Jak to działa

1. Mówisz polecenie w aplikacji Home Assistant na iPhonie (Assist: przycisk w aplikacji, widżet, skrót na ekranie blokady albo przycisk czynności).
2. HA wysyła nagranie do **Speech-to-Phrase** (`:10300`). Ten rozpoznaje tylko zdania z szablonów, ale szybko (poniżej 1 s) i dokładnie.
3. Tekst trafia do wbudowanego agenta HA (polskie intencje): włącza światło, podaje temperaturę, nastawia minutnik.
4. Odpowiedź czyta **Piper** (`:10200`) polskim głosem: na iPhonie albo, w automatyzacji, na HomePodzie mini (AirPlay, integracja Apple TV).

HomePod nie służy jako mikrofon: jego mikrofon obsługuje tylko Siri, a Siri nie mówi po polsku.

## Zdania, które rozumie Speech-to-Phrase

Speech-to-Phrase nie rozumie dowolnej mowy. Zna zdania z szablonów, w które wstawia nazwy z HA: encje **udostępnione dla Assist**, obszary, piętra i ich aliasy. Model trenuje się przy starcie i co godzinę, jeśli w HA coś się zmieniło.

Wbudowany polski zestaw wersji 1.4.3 jest ubogi: „anuluj”, „jaką mamy godzinę”, „jaka jest dzisiejsza data” i „włącz / wyłącz {nazwa}”. Dlatego stos ma własny plik [`zdania/pl/homelab.yaml`](zdania/pl/homelab.yaml): światła w pokoju, wszystkie światła, jasność i barwa, gniazdka i inne urządzenia po nazwie, rolety, pralka i inne AGD, temperatura i wilgotność, okna, muzyka i głośność, minutniki, godzina, data i pogoda. Sceny i wentylatory wypadły ([HOM-1482](https://linear.app/pawel-linkshell-homelab/issue/HOM-1482)): HA nie udostępnia dla Assist żadnej sceny (HOM-503) ani wentylatora, więc takie zdania idą do Claude'a. Wszystkie zdania powstają ze słownika (niżej) i są sprawdzane testem, więc wbudowany agent HA je rozumie.

### Słownik: jedno źródło (HOM-375)

Zdanie działa tylko wtedy, gdy znają je oba elementy: Speech-to-Phrase i agent HA. Dlatego pliki zdań nie są edytowane ręcznie. Jedyne źródło to [`slownik/pl.yaml`](slownik/pl.yaml): synonimy czasowników, pokoje z miejscownikiem, nazwy urządzeń, AGD i kategorie poleceń, każda z zdaniami przykładowymi. Generator `python3 .ai/modules/glos/kod/generuj.py` tworzy z niego:

- `zdania/pl/homelab.yaml`: Speech-to-Phrase (montowany do kontenera);
- `ha-zdania/pl/homelab.yaml`: własne zdania agenta HA, tylko to, czego wbudowany agent nie zna (zgaś / zapal, wilgotność, AGD, pytanie o barwę i jasność światła, nastrój, zmiana jasności, światło adaptacyjne);
- `ha-zdania/intent_script.yaml`: odpowiedzi własnych intencji (pytanie o pokój, AGD, wilgotność, barwa i jasność światła, nastrój, zmiana jasności, światło adaptacyjne);

Test `test_slownik.py` (`python3 .ai/modules/glos/kod/test_slownik.py`, w `run_checks.py`; sam tworzy venv z `hassil`, `home-assistant-intents`, `pyyaml`, `jinja2`) sprawdza, że pliki zgadzają się ze słownikiem i że **każde zdanie przykładowe** trafia w oczekiwaną intencję: w wbudowanych polskich intencjach HA plus `ha-zdania`, oraz w szablonach Speech-to-Phrase. Zdanie spoza przykładów nie wchodzi.

Nowe zdanie: dopisz szablon i przykład w `slownik/pl.yaml` (składnia [hassil](https://www.home-assistant.io/voice_control/custom_sentences_yaml/): `(a|b)` wybór, `[x]` opcja, `{area}` lista, `<wlacz>` synonimy czasownika), uruchom generator i test, PR. Po merge'u `app-deploy glos` restartuje Speech-to-Phrase, który trenuje model od nowa (1–3 min); pliki `ha-zdania/` trzeba wgrać do HA (niżej). Własną intencję HA dodawaj w `ha:` tylko, gdy wbudowana nie istnieje.

### Co tydzień: zdania z dziennika przejęć (HOM-378)

Polecenia, których Assist nie znał i które wykonał Claude (asystent „Polski (Claude)”), trafiają do dziennika przejęć ([HOM-376](https://linear.app/pawel-linkshell-homelab/issue/HOM-376)). W poniedziałek o 6:40 skrypt [`przejecia.py`](przejecia.py) w CT 103 (uruchamia go [`ct103-weekly`](ct103-weekly), a ten startuje z timera `ct103-przejecia`; zadanie opisuje [`module.yaml`](../module.yaml), timer wdraża komponent `claude`, HOM-2006) czyta ten dziennik (ścieżkę bierze z powiązania `takeover-log`) przez `ssh docker-op czytaj` (`PRZEJECIA_SSH_HOST` ustawia `ct103-weekly`, HOM-1933), bierze ostatnie 7 dni i grupuje polecenia po tekście.

- Polecenie powtórzone **co najmniej 2 razy**, wykonane jednym narzędziem HA (odczyty `GetLiveContext` się nie liczą, ale polecenie z czynnością **i** odczytem, np. „włącz światło i sprawdź barwę”, idzie do poleceń do decyzji, HOM-1891), którego intencję słownik już zna (np. `HassTurnOn`, `HassLightSet`), dostaje szablon i przykład w kategorii `przejecia` w `slownik/pl.yaml`. Pokój zamienia się na `{area}`, urządzenie ze słownika na `{name}`, reszta argumentów idzie do `sloty`. Wpis wchodzi tylko, gdy hassil potwierdzi: HA daje tę intencję, Speech-to-Phrase zna zdanie, a wszystkie inne przykłady dalej przechodzą. Wbudowana intencja bez domyślnej odpowiedzi HA (np. `HassLightSet`) dostaje `odpowiedz` z jedynego pasującego argumentu (`brightness`, `color`, `temperature`); bez jednego pasującego klucza polecenie idzie do decyzji (HOM-2134).
- Pozostałe powtórzone polecenia (nowa intencja, kilka narzędzi naraz, błąd HA, zdanie już w słowniku) trafiają do komentarza z listą. Pojedyncze są pomijane.
- Gdy jest coś nowego: jedno zadanie HOM na tydzień, PR `Closes HOM-n` (bez stopki „Generated with Claude Code”, HOM-613) ze słownikiem i plikami z `generuj.py` oraz linią „Ostatnie uzupełnienie” w tym README (bez niej `run_checks` oblewa `deploy-docs`, HOM-1548), komentarz z listą, a PR przejmuje sesja Sonnet (CI, przegląd, scalenie, `app-deploy glos`, prośba o wgranie `ha-zdania/` do HA, jeśli się zmieniły). Gdy przekazanie sesji zostanie odmówione, skrypt zapisuje to komentarzem w zadaniu z kodem odmowy. Brak nowych pozycji: nic się nie dzieje.
- Każde polecenie jest zgłaszane raz (pamięć 90 dni w `~/.local/state/glos-przejecia/stan.json` w CT 103). W dzienniku `journalctl -u ct103-zadanie@przejecia` są tylko liczby, bez treści poleceń.

Ostatnie uzupełnienie słownika z dziennika przejęć: tydzień 2026-W50, 2 zdania ([HOM-1539](https://linear.app/pawel-linkshell-homelab/issue/HOM-1539)).

Ręcznie: `python3 .ai/modules/glos/kod/przejecia.py --proba` (plan bez zmian, z treścią na ekranie; `--plik F` zamiast `ssh docker`). Timer uruchamia `przejecia.py --cron` z worktree na `origin/main`, a skrypt pracuje w świeżym worktree. Testy: `test_przejecia.py`, uruchamiane przez `test_slownik.py`. Temat commita i opis PR, które składa skrypt, mają formę wymaganą przez `check_forma.py` (HOM-1542).

### Obszary i aliasy

HA porównuje nazwy dosłownie. Obszar „Salon” pasuje do „włącz światła w salon”, ale nie do „w salonie”. Dlatego każdy obszar dostaje alias w miejscowniku: Ustawienia → Obszary, etykiety i strefy → obszar → ⚙️ → Aliasy, np. „salonie”, „kuchni”, „sypialni”, „łazience”. To samo dla nazw urządzeń, jeśli brzmią nienaturalnie („lampa przy kanapie”).

### Zgaś i zapal światło (HOM-371)

Wbudowany polski agent HA zna „włącz / wyłącz”, ale nie „zgaś / zapal”. Takie zdanie trafiało wtedy do Claude'a (`pytania`). Plik [`ha-zdania/pl/homelab.yaml`](ha-zdania/pl/homelab.yaml) uczy agenta HA tych słów (intencje `HassTurnOff` / `HassTurnOn`, domena `light`); te same zdania są w `zdania/pl/homelab.yaml`, żeby Speech-to-Phrase ich nie odrzucił.

- „Zgaś / zapal światło w kuchni” działa jak „wyłącz / włącz”.
- „Zgaś / zapal światło” bez pokoju: jeśli urządzenie (satelita) ma obszar, HA go wstawia; telefon nie ma obszaru, więc HA odpowiada pytaniem „W którym pokoju?” (intencja `HomelabPytajOPokoj`, nie zgaduje).

Wdrożenie w HA po scaleniu PR: `ssh pve-op ha-zdania` ([HOM-617](https://linear.app/pawel-linkshell-homelab/issue/HOM-617)). Operacja bierze oba pliki z `origin/main` i przez agenta QEMU zapisuje tylko `ha-zdania/pl/homelab.yaml` do `/config/custom_sentences/pl/homelab.yaml` i `ha-zdania/intent_script.yaml` do `/config/intent_script.yaml` (w `configuration.yaml` linia `intent_script: !include intent_script.yaml`). Potem sprawdza sumy sha256 i uruchamia HA ponownie; gdy oba pliki już są aktualne, nic nie robi. Innych plików w VM 100 agent nie zapisuje (HA nie ma API do zapisu plików konfiguracji, [HOM-421](https://linear.app/pawel-linkshell-homelab/issue/HOM-421)). Składnię YAML sprawdza `test_slownik.py` w CI przed scaleniem. W `slownik/pl.yaml` (`agd`) pole `encja` wskazuje encję stanu AGD (pralka i suszarka: `stan_urzadzenia` Samsunga, zmywarka i piekarnik: `appliancestate` Electroluxa). Gdy encja jest niedostępna, odpowiedź to „Nie znam stanu”. Stanów na żywo agent nie odczyta (brama `ha-admin` zwraca tylko światła): pierwszy test głosowy robi właściciel.

Test: Ustawienia → Asystenci głosowi → ⋮ → Debuguj, albo Assist (ikona czatu), tekst „Zgaś światło w kuchni” i „Zgaś światło”. Składnię sprawdza `test_slownik.py`.

Pytanie o barwę światła w pokoju (HOM-1552) czyta czujnik „Barwa <pokój>” (HOM-651) i podaje barwę (ciepła, neutralna, zimna) z kelwinami; gdy światło jest wyłączone albo świeci kolorem, mówi to zamiast liczby. Pytanie „jaka jest jasność [światła] w salonie” (HOM-1479) podaje w procentach jasność „Światło <pokój>” (średnia zapalonych lamp) albo mówi, że światło jest wyłączone.

„Ustaw w salonie ciepłe światło” i „ustaw zimne światło w pracowni” (HOM-1478) ustawiają światło intencją `HassLightSet` ze stałą temperaturą barwową (ciepłe 2700 K, zimne 6535 K) i pokojem, bez Claude'a; bez pokoju działają tylko na satelicie z obszarem. Pliki `ha-zdania/` wgrywa do HA `ssh pve-op ha-zdania`.

Kategoria `swiatlo-wiecej` ([HOM-1475](https://linear.app/pawel-linkshell-homelab/issue/HOM-1475), [HOM-1477](https://linear.app/pawel-linkshell-homelab/issue/HOM-1477), [HOM-1480](https://linear.app/pawel-linkshell-homelab/issue/HOM-1480), [HOM-1476](https://linear.app/pawel-linkshell-homelab/issue/HOM-1476)) dodaje do agenta HA:

- „Ustaw nastrój relaks w salonie” (`HomelabNastroj`): uruchamia `script.nastroj` z pokojem i nastrojem (relaks, czytanie, lampka nocna);
- „Przyciemnij / rozjaśnij światło w kuchni” (`HomelabJasnoscWzgledna`): zmienia jasność o 20 punktów procentowych, najmniej 10 %, najwyżej 100 %; wyłączonego światła nie włącza, tylko to mówi;
- „Włącz / wyłącz światło adaptacyjne w salonie” (`HomelabSwiatloAdaptacyjne`): przełącza `switch.swiatlo_adaptacyjne_<pokój>`;
- „Jakie światła są włączone” (`HassGetState`, odpowiedź lokalna). Pytanie o „urządzenia” (włączone, pracujące) zostaje dla Claude'a (decyzja A1 w HOM-1476).

Przykłady tych zdań mają w słowniku `tylko_ha: true`: Speech-to-Phrase jeszcze ich nie zna, więc do czasu `ssh pve-op ha-zdania` trafiają do Claude'a jak dotąd. Test sprawdza, że Speech-to-Phrase ich nie rozpoznaje. Szablony dla Speech-to-Phrase dochodzą osobnym PR po kroku właściciela. Wbudowana intencja HA w kategorii `ha` dostaje `odpowiedz` (klucz `response`), gdy domyślna odpowiedź HA nie pasuje: „jakie światła są włączone” → `which` (wymienia światła), ciepłe i zimne światło → `temperature`; test sprawdza, że taki klucz istnieje w odpowiedziach HA.

## Wdrożenie (agent)

1. Token, przed scaleniem i wdrożeniem: `.ai/platform/services/vaultwarden/kod/sekret pobierz "Home Assistant — speech-to-phrase" /opt/glos/.env --host docker --zmienna HA_TOKEN`. Bez `HA_TOKEN` w `/opt/glos/.env` compose odmówi uruchomienia stosu, a renowacja wdraża go sama po scaleniu.
2. Merge PR (właściciel: compose i lista stosów w pve-op), potem `ssh pve-op self-update` (nowa lista stosów) i `ssh pve-op app-deploy glos`. Po samej zmianie tokena, bez wdrożenia: w CT 101 `cd /opt/glos && docker compose up -d speech-to-phrase`.
3. Sprawdzenie: `python3 .ai/platform/services/smoke/kod/smoke.py glos` (odpowiedź Wyoming „info” i polski głos / model), `ssh pve-op diag 101 docker` (oba kontenery `healthy`). Pierwszy start Speech-to-Phrase pobiera model i trenuje zdania (kilka minut, `start_period` 15 min).
4. Usunąć `glos` z `"wylaczone"` w `.ai/platform/services/smoke/kod/smoke.json`, żeby test działał w timerze.

## Konfiguracja w Home Assistancie (Ty)

1. **Integracje Wyoming:** Ustawienia → Urządzenia i usługi → Dodaj integrację → „Wyoming Protocol”: host `192.168.51.12`, port `10200` (Piper). Drugi raz: port `10300` (Speech-to-Phrase).
2. **Udostępnienie encji:** Ustawienia → Asystenci głosowi → zakładka „Udostępnij”: światła, przełączniki, rolety, czujniki temperatury, odtwarzacze (scen nie udostępniamy, HOM-503). Tylko udostępnione encje trafią do zdań.
3. **Potok Assist:** Ustawienia → Asystenci głosowi → Dodaj asystenta: nazwa „Polski (lokalnie)”, język polski, agent rozmowy „Home Assistant”, mowa na tekst „speech-to-phrase”, tekst na mowę „piper”, głos do wyboru po odsłuchu (przycisk ▶ przy głosie): `gosia`, `darkman`, `mc_speech`, `bass` (wysoka jakość). Ustaw jako preferowany.
4. **HomePod mini jako głośnik:** w aplikacji Dom → ustawienia domu → „Dostęp do głośników i telewizorów” → „Każdy w tej samej sieci”. W HA: Dodaj integrację → „Apple TV” → HomePod „Kitchen”. Test: Narzędzia deweloperskie → Akcje → `tts.speak` (encja `tts.piper`, odtwarzacz HomePoda, wiadomość „Dzień dobry”).

## Test pilota

Lista 20 poleceń (w nawiasach przykładowe nazwy: zamień na swoje obszary i urządzenia). Dla każdego zapisz: trafione (tak / nie) i czas od końca mówienia do odpowiedzi. Wynik trafia do [rozdziału „Wyniki pilota”](#wyniki-pilota).

1. Jaką mamy godzinę
2. Jaka jest dzisiejsza data
3. Włącz światła w (salonie)
4. Zgaś światło w (kuchni)
5. Wyłącz wszystkie światła
6. Ustaw jasność w (sypialni) na 30 procent
7. Włącz (lampę stojącą) — nazwa urządzenia
8. Wyłącz (lampę stojącą)
9. Czy pralka pracuje
10. Czy jest otwarte okno
11. Jaka jest temperatura w (sypialni)
12. Ile jest stopni
13. Jaka jest pogoda
14. Uruchom minutnik na 5 minut
15. Ile czasu zostało na minutniku
16. Anuluj minutnik
17. Ustaw minutnik na 30 sekund
18. Jaka jest wilgotność w (łazience)
19. Zatrzymaj muzykę
20. Anuluj

Próg z rekomendacji: co najmniej 80% trafień. Mniej → dodajemy faster-whisper `small` (rozumie dowolne zdania, 2–4 s) i mierzymy ponownie.

## Aktualizacje i kopia

- Obrazy przypięte tagiem i `@sha256`. Renovate (sobota) i WUD. Speech-to-Phrase tylko **1.4.x** (`renovate.json` `allowedVersions`, WUD `wud.tag.include`): nowsza linia nie ma jeszcze polskiego. Zdjąć blokadę, gdy nowa wersja doda `pl`.
- Piper i Speech-to-Phrase w automerge Renovate i w `homelab-renowacja` (wdrożenie, test, wycofanie).
- Kopia: `vzdump` CT 101 (cały `/opt/glos` poza `.env`, który też jest w `vzdump`). Token odtwarzalny: nowy token w HA.

## Claude dla pytań spoza poleceń

Projekt i warunki: [rozdział „Claude dla pytań”](#claude-dla-pytan) i [HOM-315](https://linear.app/pawel-linkshell-homelab/issue/HOM-315). Ten stos go nie zawiera: wymaga nowego sekretu (token subskrypcji Claude).

## Rekomendacja i pilot (HOM-13)

> **Stan:** 16 listopada 2026 r. Analiza i rekomendacja: [HOM-13](https://linear.app/pawel-linkshell-homelab/issue/HOM-13). Pilot wariantu A: [HOM-259](https://linear.app/pawel-linkshell-homelab/issue/HOM-259), ten stos (`.ai/modules/glos/kod`) (Piper i Speech-to-Phrase w CT 101) wdrożony 16.11.2026: Piper (`:10200`) i Speech-to-Phrase (`:10300`, polskie zdania wytrenowane z encji HA) działają, `smoke glos` zielony; czekają kliknięcia w HA i test 20 zdań. Fakty o produktach sprawdzone w sieci 14.11.2026 (źródła na końcu). Czasy odpowiedzi i zużycie RAM to szacunki: pilot je zmierzy.

### Stan w dniu analizy (16.11.2026)

- **Home Assistant** działa w VM 100 (`192.168.51.11`, 2 rdzenie, 4 GB RAM, zajęte ok. 2,4 GB). Jest prawie pusty: urządzenia i sceny żyją w Aqara Home (hub M3) i Apple HomeKit. Sposób połączenia Aqara z HA jest już wybrany: hub M3 przez Matter ([rekomendacja HOM-11](../../homeassistant/kod/README.md#aqara-home-assistant)); pilot to [HOM-258](https://linear.app/pawel-linkshell-homelab/issue/HOM-258).
- **Lenovo PVE:** i7-8550U (4 rdzenie, 8 wątków, bez GPU do AI), 32 GB RAM, zajęte ok. 12,5 GB. Zapas jest, ale procesor jest wolny jak na rozpoznawanie mowy.
- **HomePod mini:** Siri nadal nie mówi po polsku. Apple nie podał daty, a w październiku 2026 r. zapowiedział inne języki. HomePod nie może służyć HA jako mikrofon. Może za to odtwarzać odpowiedzi HA jako głośnik AirPlay.

Wniosek: polski asystent musi być osobnym torem przez **Assist** w Home Assistancie. Siri i HomePod zostają, jak są.

### Jak działa Assist

Każde polecenie przechodzi przez cztery kroki. Każdy krok można wybrać osobno.

1. **Mikrofon (satelita):** urządzenie w pokoju nasłuchuje słowa budzącego (np. „Okay Nabu”) i wysyła nagranie do HA.
2. **Mowa na tekst (STT):** zamienia nagranie na tekst.
3. **Agent rozmowy:** rozumie tekst i wykonuje polecenie („zapal światło w salonie”) albo odpowiada na pytanie.
4. **Tekst na mowę (TTS):** czyta odpowiedź przez głośnik satelity albo przez HomePoda.

Usługi STT i TTS mogą działać jako dodatki w VM 100 albo jako kontenery Docker w CT 101. HA łączy się z nimi protokołem Wyoming.

### Opcje dla każdego kroku

#### 1. Mikrofon

| Opcja | Cena | Polski | Uwagi |
|---|---|---|---|
| **Home Assistant Voice Preview Edition** (Nabu Casa) | ok. 59 € | słowo budzące jest angielskie („Okay Nabu”, „Hey Jarvis”), reszta po polsku | Gotowe urządzenie: dobre mikrofony, przycisk wyciszenia, głośnik słaby (do muzyki podłączyć zewnętrzny). Nazwa nadal „Preview”, ale oprogramowanie jest stabilne |
| ESP32-S3-BOX-3 | ok. 45–55 € | jak wyżej | Ekran dotykowy; mikrofony słabsze od Voice PE |
| M5Stack Atom Echo | ok. 15 € | jak wyżej | Tylko na próbę: słaby mikrofon i głośnik |
| **iPhone z aplikacją Home Assistant** | 0 zł | tak | Assist w aplikacji, skrót w Skrótach, przycisk czynności albo widżet. Bez słowa budzącego |

#### 2. Mowa na tekst (STT)

| Opcja | Gdzie liczy | Polski | Czas (szacunek, i7-8550U) | RAM | Prywatność |
|---|---|---|---|---|---|
| **Speech-to-Phrase** | lokalnie | rozpoznaje tylko gotowe zdania („włącz …”, „jaka temperatura …”) i nazwy z HA. Polski jest w wersji 1.4 (model Coqui STT `pl_PL-coqui`). Nowa wersja na razie go nie obsługuje. Wbudowanych polskich zdań jest mało, więc stos ma własne (`.ai/modules/glos/kod/zdania`) | poniżej 1 s | ok. 0,3 GB | nagranie nie wychodzi z domu |
| **faster-whisper `small` (int8)** | lokalnie | rozumie dowolne zdania, ale myli odmiany i nazwy | 2–4 s | ok. 1 GB | nie wychodzi z domu |
| faster-whisper `large-v3-turbo` (int8) | lokalnie | najlepszy lokalnie, dobrze radzi sobie z polskim | 6–12 s | ok. 2,5 GB | nie wychodzi z domu |
| **Parakeet TDT 0.6B v3** (NVIDIA, int8, sherpa-onnx) | lokalnie | dowolne zdania, 25 języków europejskich, w tym polski; drobne literówki | 0,5–1 s | ok. 1,3 GB | nie wychodzi z domu |
| **Home Assistant Cloud** (Nabu Casa, Microsoft Azure) | chmura | bardzo dobry polski | 1–2 s | 0 | nagranie idzie do Azure przez Nabu Casa (bez zapisu według Nabu Casa) |

Whisper zajmuje 2–4 rdzenie na czas rozpoznawania. To samo CPU obsługuje Immicha, beets i essentię. Model `large-v3-turbo` jest dla tego procesora za wolny: 10 s czekania na zapalenie światła zniechęca.

**Pomiar 23.11.2026 ([HOM-505](https://linear.app/pawel-linkshell-homelab/issue/HOM-505)):** CT 101, i7-8550U bez GPU, 22 zdania po polsku (głos Piper), przez Wyoming tak jak z HA. Czas od końca mowy do tekstu:

| Model | Krótkie polecenie | Długie pytanie | Błędne słowa (krótkie / długie) |
|---|---|---|---|
| Parakeet v3 int8 (sherpa) | 0,5 s | 0,8 s | 5,8% / 4,7% |
| Parakeet v3 pełny (onnx-asr) | 1,3 s | 1,6 s | 5,8% / 0,8% |
| Whisper `medium-int8` | 7,8 s | 8,5 s | 9,6% / 1,6% |
| Whisper `small-int8` | 2,7 s | 2,9 s | 26,9% / 2,4% |
| Whisper `large-v3-turbo` int8 | ok. 13–14 s | ok. 13–14 s | nie dokończony (brak pamięci) |

Whisper zawsze liczy okno 30 s, więc krótkie polecenie trwa prawie tyle co długie. Od [HOM-506](https://linear.app/pawel-linkshell-homelab/issue/HOM-506) potok „Polski (Claude)” używa Parakeeta v3 int8. Pełna wersja jest dokładniejsza, ale w czasie testu obraz `wyoming-whisper` zgłaszał dla niej HA tylko język rosyjski (w 3.12.0 już nie), więc została wersja int8. Gdy Parakeet zapisze polecenie cyrylicą, powtarza je model Canary ([HOM-1962](https://linear.app/pawel-linkshell-homelab/issue/HOM-1962), opis w [README pytań](../../pytania/kod/README.md)).

#### 3. Agent rozmowy

| Opcja | Co umie | Polski | Koszt | Uwagi |
|---|---|---|---|---|
| **Wbudowany agent HA (intencje)** | sterowanie urządzeniami, timery, pytania o stan („ile stopni w sypialni”) | gotowe polskie zdania od społeczności HA | 0 zł | Działa lokalnie i od razu. Nie prowadzi rozmowy |
| **Claude z subskrypcji** | swobodne pytania, polecenia opisane własnymi słowami | bardzo dobry | 0 zł ponad subskrypcję, ale zjada limity agentów | Oficjalna integracja Anthropic w HA wymaga klucza API (płatność za użycie), więc **odpada** (zasada: AI tylko z subskrypcji). Możliwa własna mała usługa z programem `claude -p`, tak jak czytnik paragonów. Odpowiedź trwa 5–15 s. Wtyczki społeczności logujące się kontem Claude Pro/Max są nieoficjalne i mogą łamać warunki Anthropic: odrzucam |
| Lokalny model (Ollama, np. polski Bielik 4.5B) | rozmowa offline | dobry (Bielik) | 0 zł | Na i7-8550U ok. 3–6 słów na sekundę i 4–6 GB RAM: kilkanaście sekund na odpowiedź. Za wolne |
| Google Gemini (darmowy klucz) | rozmowa | dobry | 0 zł | Darmowy poziom może używać rozmów do trenowania modeli. Odrzucam ze względu na prywatność |

HA ma opcję „Preferuj obsługę poleceń lokalnie”: najpierw próbuje wbudowanych intencji, a model językowy dostaje tylko to, czego intencje nie zrozumiały. Dzięki temu sterowanie światłem zawsze jest szybkie i lokalne.

#### 4. Tekst na mowę (TTS)

| Opcja | Polski | Czas | RAM | Prywatność |
|---|---|---|---|---|
| **Piper** (lokalnie) | kilka polskich głosów (`pl_PL`: np. `gosia`, `darkman`, `mc_speech`; dodatkowe głosy społeczności). Brzmi poprawnie, ale sztucznie. Głosy do odsłuchania przed wyborem | poniżej 1 s | ok. 0,1–0,2 GB | nie wychodzi z domu |
| Home Assistant Cloud (Azure, np. głosy „Zofia”, „Marek”) | bardzo naturalny | ok. 1 s | 0 | tekst odpowiedzi idzie do Azure |

### Koszt i zasoby

| Wariant | Sprzęt | Abonament | RAM na Lenovo | CPU |
|---|---|---|---|---|
| **A. Lokalny:** Speech-to-Phrase + intencje HA + Piper | Voice PE 59 € za pokój (lub iPhone za 0 zł) | 0 zł | ok. 0,5 GB | chwilowe skoki, pomijalne |
| B. Lokalny z Whisperem: faster-whisper `small` + intencje + Piper | jak A | 0 zł | ok. 1,3 GB | 2–4 rdzenie przez 2–4 s na polecenie |
| C. Chmura Nabu Casa: STT i TTS Azure + intencje HA | jak A | ok. 7,50 € miesięcznie (cena do sprawdzenia przy zakupie; daje też zdalny dostęp do HA) | 0 | 0 |
| D. Do każdego wariantu: Claude jako drugi agent dla pytań spoza intencji | 0 | 0 zł (subskrypcja Claude) | ok. 0,1 GB (usługa pośrednia) | pomijalne; limit zapytań na dobę |

Wariant C to abonament za usługę, nie płatność za każde użycie AI. Mimo to wysyła nagrania z domu, więc zostaje jako zapas, gdy lokalne rozpoznawanie zawiedzie.

### Prywatność

- **A i B:** nagranie, tekst i odpowiedź zostają w domu. Satelita wysyła dźwięk do HA dopiero po słowie budzącym. Słowo budzące rozpoznaje sama satelita.
- **C:** nagranie i odpowiedź idą przez Nabu Casa do Microsoft Azure.
- **D:** do Anthropic trafia tylko tekst pytania, którego nie zrozumiały intencje. Tak wyglądał projekt. Od [HOM-376](https://linear.app/pawel-linkshell-homelab/issue/HOM-376) Claude przejmuje też polecenia, których HA nie zna: dostaje opis domu i listę narzędzi, a wykonuje je Home Assistant ([szczegóły](#claude-dla-pytan)).

### Rekomendacja

1. **Wariant A** (Speech-to-Phrase + intencje HA + Piper), w pełni lokalny, jako podstawa. Usługi STT i TTS jako kontenery w CT 101 zamiast dodatków w VM 100: obejmie je Renovate, WUD i nocny `vzdump`, a VM 100 nie trzeba powiększać.
2. **Najpierw iPhone, potem sprzęt:** pilot na aplikacji HA w iPhonie (0 zł). Jedno urządzenie **Home Assistant Voice PE** (ok. 59 €) kupić dopiero, gdy HA będzie miał co sterować.
3. **Whisper `small` (wariant B)** tylko jako zapas, jeśli polskie zdania Speech-to-Phrase okażą się za ubogie.
4. **Claude (D)** dopiero w trzecim kroku, jako odpowiedź na pytania, bez sterowania domem i z dziennym limitem.
5. **Warunek:** asystent steruje tylko urządzeniami, które są w HA. Dopóki pilot Aqara przez Matter ([HOM-258](https://linear.app/pawel-linkshell-homelab/issue/HOM-258)) nie wprowadzi urządzeń do HA, asystent nie ma czym sterować. Kolejność: najpierw HOM-258, potem pilot asystenta ([HOM-259](https://linear.app/pawel-linkshell-homelab/issue/HOM-259)).

### Plan pilota (po decyzji i po HOM-258)

Każdy krok to osobne zadanie HOM z PR. Wdrożenie w CT 101 według zasad repo: kafelek Homepage, backup, aktualizacje.

1. **Usługi lokalne:** kontenery `wyoming-piper` i `speech-to-phrase` w CT 101 (porty Wyoming tylko w LAN, wpis w [katalogu adresów](../../../infra/nodes/network/kod/README.md)). W HA: integracja Wyoming i potok Assist „Polski (lokalnie)”, język polski. Obraz `speech-to-phrase` przypięty do wersji 1.4.x: Renovate (`allowedVersions`) i WUD proponują tylko poprawki 1.4.x, dopóki nowsza wersja nie obsłuży polskiego (inaczej aktualizacja wyłączy polski).
2. **Test na iPhonie (tydzień):** 20 typowych poleceń po polsku (światła, rolety, temperatura, timer, „dobranoc”). Mierzymy odsetek trafień i czas odpowiedzi. Wybór głosu Piper po odsłuchu 2–3 głosów.
3. **Ocena:** jeśli trafień jest mniej niż 80%, dodajemy faster-whisper `small` i mierzymy ponownie; jeśli dalej słabo, właściciel decyduje o miesiącu próbnym Nabu Casa.
4. **Satelita:** zakup Voice PE do jednego pokoju, odpowiedzi przez jego głośnik albo przez HomePod mini (AirPlay).
5. **Claude:** projekt niżej, w sekcji „Claude dla pytań”; wdrożenie w [HOM-315](https://linear.app/pawel-linkshell-homelab/issue/HOM-315).

### Decyzje właściciela

Odpowiedzi z 15.11.2026 (komentarz w HOM-259):

1. Wariant A (lokalny): Speech-to-Phrase, intencje HA i Piper w CT 101. Pilot Aqara (HOM-258) jest zakończony.
2. Bez Voice PE. Odpowiedzi przez HomePod mini (AirPlay), mikrofonem jest iPhone z aplikacją HA.
3. Claude z subskrypcji odpowiada tylko na pytania, bez sterowania domem, domyślnie 30 pytań na dobę.

### Wyniki pilota

Uzupełnimy po teście 20 poleceń z [rozdziału README](#test-pilota): odsetek trafień, czas odpowiedzi, wybrany głos Piper i zdania, których brakowało. Próg: 80% trafień.

<a id="claude-dla-pytan"></a>

### Claude dla pytań

Projekt dla [HOM-315](https://linear.app/pawel-linkshell-homelab/issue/HOM-315). Nie jest w stosie `glos`, bo wymaga nowego sekretu: tokenu subskrypcji Claude (`claude setup-token`).

1. **Usługa pośrednia** w CT 101: kontener z Claude Code, który udaje API Ollamy. HA ma wbudowaną integrację Ollama jako agenta rozmowy, więc nie trzeba dodatków z HACS.
2. **Sterowanie** (od [HOM-376](https://linear.app/pawel-linkshell-homelab/issue/HOM-376)): w opcjach agenta „Kontroluj Home Assistant” = **Assist**. Claude dostaje tekst, opis domu i listę narzędzi HA, zwraca wywołanie narzędzia, a **wykonuje je Home Assistant**. Claude nie ma tokenu HA.
3. **Kolejność:** w potoku „Polski (Claude)” agentem jest Claude z opcją „Preferuj obsługę poleceń lokalnie”. Polecenia, które zna HA, wykonuje HA; do Claude'a trafia tylko to, czego intencje nie zrozumiały.
4. **Limit:** licznik w usłudze, domyślnie 30 pytań lub poleceń na dobę. Potem odpowiedź „Dzienny limit pytań wyczerpany” bez wywołania Claude'a.
5. **Odpowiedź:** po polsku, 1–3 zdania, bez formatowania, bo czyta ją Piper.
6. **Przyciemnianie** ([HOM-477](https://linear.app/pawel-linkshell-homelab/issue/HOM-477)): 22.11 „przyciemnij trochę światło w salonie” przez Claude'a (`HassLightSet`, obszar salon, jasność 60%) ściemniło tylko lampy Tento, a 5 Centris nie. Przyczyna: „Światło salon” (i pozostałe „Światło <pokój>”, HOM-357) były pomocnikami bez akcji jasności, więc HA uznawał je za światła tylko wł./wył. i odrzucał jasność. Od HOM-477 bramka buduje je z jasnością (opis w [README bramki](../../../platform/engine/bramka/kod/README.md#bramka-podglądu-dla-agentów)); lampy ukryte przed Assist dostają jasność przez światło pomieszczenia.
7. **Barwa** ([HOM-651](https://linear.app/pawel-linkshell-homelab/issue/HOM-651)): 26.11 „ustaw barwę światła na najwyższą w salonie” przez Claude'a (`HassLightSet`, `temperature` 6500) dało „Ustawiono”, a barwa się nie zmieniła. Przyczyna: „Światło <pokój>” nie miało akcji barwy, więc HA pomijał ją bez błędu, a `GetLiveContext` pokazuje u świateł tylko jasność, więc Claude nie mógł sprawdzić wyniku. Od HOM-651 światło pomieszczenia ma barwę, czujnik „Barwa <pokój>” (K) podaje ją asystentowi, a prompt usługi `pytania` każe po zmianie odczytać stan i mówić „zrobione” tylko, gdy odczyt to potwierdza (zakres 2000–6535 K). Czujnik barwy odświeża się z opóźnieniem do kilku sekund, więc od [HOM-1262](https://linear.app/pawel-linkshell-homelab/issue/HOM-1262) usługa `pytania` czyta stan w osobnym kroku, czeka 5 s po zmianie barwy i nie zgłasza porażki po jednym starym odczycie. Od [HOM-1464](https://linear.app/pawel-linkshell-homelab/issue/HOM-1464) odczyt po zmianie barwy zawsze obejmuje czujnik „Barwa <pokój>”, nawet gdy Claude prosi tylko o lampę. Puste rozpoznania „No text recognized” z tej rozmowy: osobne zadanie.
8. **Światło adaptacyjne** ([HOM-652](https://linear.app/pawel-linkshell-homelab/issue/HOM-652)): przełącznik „Światło adaptacyjne <pokój>” (opis w [README bramki](../../../platform/engine/bramka/kod/README.md#bramka-podglądu-dla-agentów)) włącza tryb adaptacyjny; wyłączenie go zatrzymuje lampy na bieżącej barwie. Ręczna zmiana barwy lub jasności wyłącza tryb, a asystent o tym mówi. Głosem dziś obsługuje to Claude: zdanie „włącz światło adaptacyjne w salonie” miało działać lokalnie, ale trafia do niego ([HOM-1480](https://linear.app/pawel-linkshell-homelab/issue/HOM-1480)).
9. **Ograniczenie:** Speech-to-Phrase rozpoznaje tylko zdania z szablonów, więc swobodnego pytania nie zrozumie. Głosem pytania i polecenia do Claude'a działają w potoku „Polski (Claude)” z Parakeetem (od [HOM-506](https://linear.app/pawel-linkshell-homelab/issue/HOM-506), [wyżej](#claude-dla-pytan)).

### Źródła

- [Home Assistant: Voice control](https://www.home-assistant.io/voice_control/) (polski na liście języków Assist)
- [Home Assistant Voice Preview Edition](https://www.home-assistant.io/voice-pe/) (cena 59 €, polski na liście języków)
- [Speech-to-Phrase](https://github.com/OHF-Voice/speech-to-phrase) (lista języków wersji 1.4, stan nowej wersji)
- [Piper: lista głosów](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/VOICES.md) i [próbki](https://rhasspy.github.io/piper-samples)
- [Integracja Anthropic w HA](https://www.home-assistant.io/integrations/anthropic) (wymaga klucza API)
- [MacRumors, 26.10.2026: nowe języki Siri](https://macrumors.com/2026/10/26/siri-ai-even-more-languages-later-this-year/) (bez polskiego)
