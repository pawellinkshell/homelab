# Asystent głosowy po polsku (Piper + Speech-to-Phrase)

Lokalny polski asystent w Home Assistancie ([HOM-259](https://linear.app/pawel-linkshell-homelab/issue/HOM-259), rekomendacja: [Asystent głosowy po polsku](../../../../docs/asystent-glosowy.md)). Dwie usługi Wyoming w CT 101, z którymi łączy się HA (VM 100). Nagrania i odpowiedzi nie wychodzą z domu.

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/glos` |
| Tekst na mowę | Piper `rhasspy/wyoming-piper`, `192.168.51.12:10200` (Wyoming, tylko LAN) |
| Tempo mowy | `--length-scale` = `PIPER_TEMPO` w `/opt/glos/.env`, domyślnie `0.8` (1 = naturalne, mniej = szybciej; HOM-355) |
| Mowa na tekst | Speech-to-Phrase `rhasspy/wyoming-speech-to-phrase` **1.4.x**, `192.168.51.12:10300` (Wyoming, tylko LAN) |
| Dane | `piper-data/` (głosy), `s2p-models/` (polski model Coqui STT), `s2p-train/` (wytrenowane zdania); w `vzdump` CT 101, a po stracie pobierają się i trenują same |
| Sekret | `/opt/glos/.env` (600): `HA_TOKEN`, token długoterminowy HA „speech-to-phrase (CT 101)”, wpis w sejfie „Home Assistant — speech-to-phrase” |
| Strony WWW | brak (protokół Wyoming); kafelek „Asystent głosowy” na stronie Smart home prowadzi tutaj |

## Jak to działa

1. Mówisz polecenie w aplikacji Home Assistant na iPhonie (Assist: przycisk w aplikacji, widżet, skrót na ekranie blokady albo przycisk czynności).
2. HA wysyła nagranie do **Speech-to-Phrase** (`:10300`). Ten rozpoznaje tylko zdania z szablonów, ale szybko (poniżej 1 s) i dokładnie.
3. Tekst trafia do wbudowanego agenta HA (polskie intencje): włącza światło, podaje temperaturę, nastawia minutnik.
4. Odpowiedź czyta **Piper** (`:10200`) polskim głosem: na iPhonie albo, w automatyzacji, na HomePodzie mini (AirPlay, integracja Apple TV).

HomePod nie służy jako mikrofon: jego mikrofon obsługuje tylko Siri, a Siri nie mówi po polsku.

## Zdania, które rozumie Speech-to-Phrase

Speech-to-Phrase nie rozumie dowolnej mowy. Zna zdania z szablonów, w które wstawia nazwy z HA: encje **udostępnione dla Assist**, obszary, piętra i ich aliasy. Model trenuje się przy starcie i co godzinę, jeśli w HA coś się zmieniło.

Wbudowany polski zestaw wersji 1.4.3 jest ubogi: „anuluj”, „jaką mamy godzinę”, „jaka jest dzisiejsza data” i „włącz / wyłącz {nazwa}”. Dlatego stos ma własny plik [`zdania/pl/homelab.yaml`](zdania/pl/homelab.yaml): światła w pokoju, wszystkie światła, jasność, rolety, sceny, skrypty, stan urządzenia, temperatura, pogoda, minutniki, muzyka i głośność. Wszystkie zdania powstają ze słownika (niżej) i są sprawdzane testem, więc wbudowany agent HA je rozumie.

### Słownik: jedno źródło (HOM-375)

Zdanie działa tylko wtedy, gdy znają je oba elementy: Speech-to-Phrase i agent HA. Dlatego pliki zdań nie są edytowane ręcznie. Jedyne źródło to [`slownik/pl.yaml`](slownik/pl.yaml): synonimy czasowników, pokoje z miejscownikiem, nazwy urządzeń, AGD i kategorie poleceń, każda z zdaniami przykładowymi. Generator `python3 .ai/modules/glos/kod/generuj.py` tworzy z niego:

- `zdania/pl/homelab.yaml`: Speech-to-Phrase (montowany do kontenera);
- `ha-zdania/pl/homelab.yaml`: własne zdania agenta HA, tylko to, czego wbudowany agent nie zna (zgaś / zapal, wilgotność, AGD, pytanie o barwę światła);
- `ha-zdania/intent_script.yaml`: odpowiedzi własnych intencji (pytanie o pokój, AGD, wilgotność, barwa światła);

Test `test_slownik.py` (`python3 .ai/modules/glos/kod/test_slownik.py`, w `run_checks.py`; sam tworzy venv z `hassil`, `home-assistant-intents`, `pyyaml`, `jinja2`) sprawdza, że pliki zgadzają się ze słownikiem i że **każde zdanie przykładowe** trafia w oczekiwaną intencję: w wbudowanych polskich intencjach HA plus `ha-zdania`, oraz w szablonach Speech-to-Phrase. Zdanie spoza przykładów nie wchodzi.

Nowe zdanie: dopisz szablon i przykład w `slownik/pl.yaml` (składnia [hassil](https://www.home-assistant.io/voice_control/custom_sentences_yaml/): `(a|b)` wybór, `[x]` opcja, `{area}` lista, `<wlacz>` synonimy czasownika), uruchom generator i test, PR. Po merge'u `app-deploy glos` restartuje Speech-to-Phrase, który trenuje model od nowa (1–3 min); pliki `ha-zdania/` trzeba wgrać do HA (niżej). Własną intencję HA dodawaj w `ha:` tylko, gdy wbudowana nie istnieje.

### Co tydzień: zdania z dziennika przejęć (HOM-378)

Polecenia, których Assist nie znał i które wykonał Claude (asystent „Polski (Claude)”), trafiają do dziennika `/opt/pytania/stan/przejecia.jsonl` ([HOM-376](https://linear.app/pawel-linkshell-homelab/issue/HOM-376)). W poniedziałek o 6:40 skrypt [`przejecia.py`](przejecia.py) w CT 103 (timer `ct103-glos-przejecia` z `deploy/claude-usage`, HOM-418) czyta ten dziennik przez `ssh docker`, bierze ostatnie 7 dni i grupuje polecenia po tekście.

- Polecenie powtórzone **co najmniej 2 razy**, wykonane jednym narzędziem HA (odczyty `GetLiveContext` się nie liczą), którego intencję słownik już zna (np. `HassTurnOn`, `HassLightSet`), dostaje szablon i przykład w kategorii `przejecia` w `slownik/pl.yaml`. Pokój zamienia się na `{area}`, urządzenie ze słownika na `{name}`, reszta argumentów idzie do `sloty`. Wpis wchodzi tylko, gdy hassil potwierdzi: HA daje tę intencję, Speech-to-Phrase zna zdanie, a wszystkie inne przykłady dalej przechodzą.
- Pozostałe powtórzone polecenia (nowa intencja, kilka narzędzi naraz, błąd HA, zdanie już w słowniku) trafiają do komentarza z listą. Pojedyncze są pomijane.
- Gdy jest coś nowego: jedno zadanie HOM na tydzień, PR `Closes HOM-n` (bez stopki „Generated with Claude Code”, HOM-613) ze słownikiem i plikami z `generuj.py` oraz linią „Ostatnie uzupełnienie” w tym README (bez niej `run_checks` oblewa `deploy-docs`, HOM-1548), komentarz z listą, a PR przejmuje sesja Sonnet (CI, przegląd, scalenie, `app-deploy glos`, prośba o wgranie `ha-zdania/` do HA, jeśli się zmieniły). Gdy przekazanie sesji zostanie odmówione, skrypt zapisuje to komentarzem w zadaniu z kodem odmowy. Brak nowych pozycji: nic się nie dzieje.
- Każde polecenie jest zgłaszane raz (pamięć 90 dni w `~/.local/state/glos-przejecia/stan.json` w CT 103). W dzienniku `journalctl -u ct103-zadanie@glos-przejecia` są tylko liczby, bez treści poleceń.

Ostatnie uzupełnienie słownika z dziennika przejęć: tydzień 2026-W50, 2 zdania ([HOM-1539](https://linear.app/pawel-linkshell-homelab/issue/HOM-1539)).

Ręcznie: `python3 .ai/modules/glos/kod/przejecia.py --proba` (plan bez zmian, z treścią na ekranie; `--plik F` zamiast `ssh docker`). Timer uruchamia `przejecia.py --cron` z worktree na `origin/main`, a skrypt pracuje w świeżym worktree. Testy: `test_przejecia.py`, uruchamiane przez `test_slownik.py`. Temat commita i opis PR, które składa skrypt, mają formę wymaganą przez `check_forma.py` (HOM-1542).

### Obszary i aliasy

HA porównuje nazwy dosłownie. Obszar „Salon” pasuje do „włącz światła w salon”, ale nie do „w salonie”. Dlatego każdy obszar dostaje alias w miejscowniku: Ustawienia → Obszary, etykiety i strefy → obszar → ⚙️ → Aliasy, np. „salonie”, „kuchni”, „sypialni”, „łazience”. To samo dla nazw urządzeń, jeśli brzmią nienaturalnie („lampa przy kanapie”).

### Zgaś i zapal światło (HOM-371)

Wbudowany polski agent HA zna „włącz / wyłącz”, ale nie „zgaś / zapal”. Takie zdanie trafiało do Claude'a (`pytania`), który nie steruje światłami. Plik [`ha-zdania/pl/homelab.yaml`](ha-zdania/pl/homelab.yaml) uczy agenta HA tych słów (intencje `HassTurnOff` / `HassTurnOn`, domena `light`); te same zdania są w `zdania/pl/homelab.yaml`, żeby Speech-to-Phrase ich nie odrzucił.

- „Zgaś / zapal światło w kuchni” działa jak „wyłącz / włącz”.
- „Zgaś / zapal światło” bez pokoju: jeśli urządzenie (satelita) ma obszar, HA go wstawia; telefon nie ma obszaru, więc HA odpowiada pytaniem „W którym pokoju?” (intencja `HomelabPytajOPokoj`, nie zgaduje).

Wdrożenie w HA to krok właściciela (agent nie zapisuje plików w VM 100; HA nie ma API do zapisu plików konfiguracji, [HOM-421](https://linear.app/pawel-linkshell-homelab/issue/HOM-421)): skopiuj `ha-zdania/pl/homelab.yaml` do `/config/custom_sentences/pl/homelab.yaml`, a `ha-zdania/intent_script.yaml` do `/config/intent_script.yaml` (w `configuration.yaml` linia `intent_script: !include intent_script.yaml`), potem szybkie ponowne uruchomienie HA. W `slownik/pl.yaml` (`agd`) pole `encja` wskazuje encję stanu AGD (pralka i suszarka: `stan_urzadzenia` Samsunga, zmywarka i piekarnik: `appliancestate` Electroluxa). Gdy encja jest niedostępna, odpowiedź to „Nie znam stanu”. Stanów na żywo agent nie odczyta (brama `ha-admin` zwraca tylko światła): pierwszy test głosowy robi właściciel.

Test: Ustawienia → Asystenci głosowi → ⋮ → Debuguj, albo Assist (ikona czatu), tekst „Zgaś światło w kuchni” i „Zgaś światło”. Składnię sprawdza `test_slownik.py`.

Pytanie o barwę światła w pokoju (HOM-1552) czyta czujnik „Barwa <pokój>” (HOM-651) i podaje barwę (ciepła, neutralna, zimna) z kelwinami; gdy światło jest wyłączone albo świeci kolorem, mówi to zamiast liczby.

## Wdrożenie (agent)

1. Merge PR (właściciel: compose i lista stosów w pve-op), potem `ssh pve-op self-update` (nowa lista stosów) i `ssh pve-op app-deploy glos`.
2. Token: `scripts/agent/sekret pobierz "Home Assistant — speech-to-phrase" /opt/glos/.env --host docker --zmienna HA_TOKEN`, potem w CT 101 `docker compose -f /opt/glos/docker-compose.yml up -d speech-to-phrase`.
3. Sprawdzenie: `python3 scripts/smoke/smoke.py glos` (odpowiedź Wyoming „info” i polski głos / model), `ssh pve-op diag 101 docker` (oba kontenery `healthy`). Pierwszy start Speech-to-Phrase pobiera model i trenuje zdania (kilka minut, `start_period` 15 min).
4. Usunąć `glos` z `"wylaczone"` w `scripts/smoke/smoke.json` (i kopii w `deploy/smoke/`), żeby test działał w timerze.

## Konfiguracja w Home Assistancie (Ty)

1. **Integracje Wyoming:** Ustawienia → Urządzenia i usługi → Dodaj integrację → „Wyoming Protocol”: host `192.168.51.12`, port `10200` (Piper). Drugi raz: port `10300` (Speech-to-Phrase).
2. **Udostępnienie encji:** Ustawienia → Asystenci głosowi → zakładka „Udostępnij”: światła, przełączniki, rolety, sceny, czujniki temperatury, odtwarzacze. Tylko udostępnione encje trafią do zdań.
3. **Potok Assist:** Ustawienia → Asystenci głosowi → Dodaj asystenta: nazwa „Polski (lokalnie)”, język polski, agent rozmowy „Home Assistant”, mowa na tekst „speech-to-phrase”, tekst na mowę „piper”, głos do wyboru po odsłuchu (przycisk ▶ przy głosie): `gosia`, `darkman`, `mc_speech`, `bass` (wysoka jakość). Ustaw jako preferowany.
4. **HomePod mini jako głośnik:** w aplikacji Dom → ustawienia domu → „Dostęp do głośników i telewizorów” → „Każdy w tej samej sieci”. W HA: Dodaj integrację → „Apple TV” → HomePod „Kitchen”. Test: Narzędzia deweloperskie → Akcje → `tts.speak` (encja `tts.piper`, odtwarzacz HomePoda, wiadomość „Dzień dobry”).

## Test pilota

Lista 20 poleceń (w nawiasach przykładowe nazwy: zamień na swoje obszary i urządzenia). Dla każdego zapisz: trafione (tak / nie) i czas od końca mówienia do odpowiedzi. Wynik trafia do [dokumentu](../../../../docs/asystent-glosowy.md#wyniki-pilota).

1. Jaką mamy godzinę
2. Jaka jest dzisiejsza data
3. Włącz światła w (salonie)
4. Zgaś światło w (kuchni)
5. Wyłącz wszystkie światła
6. Ustaw jasność w (sypialni) na 30 procent
7. Włącz (lampę stojącą) — nazwa urządzenia
8. Wyłącz (lampę stojącą)
9. Aktywuj scenę (nazwa sceny z HA)
10. Czy (nazwa czujnika drzwi) jest otwarte
11. Jaka jest temperatura w (sypialni)
12. Ile jest stopni
13. Jaka jest pogoda
14. Uruchom minutnik na 5 minut
15. Ile czasu zostało na minutniku
16. Anuluj minutnik
17. Ustaw minutnik na 30 sekund
18. Włącz wentylatory w (salonie)
19. Zatrzymaj muzykę
20. Anuluj

Próg z rekomendacji: co najmniej 80% trafień. Mniej → dodajemy faster-whisper `small` (rozumie dowolne zdania, 2–4 s) i mierzymy ponownie.

## Aktualizacje i kopia

- Obrazy przypięte tagiem i `@sha256`. Renovate (sobota) i WUD. Speech-to-Phrase tylko **1.4.x** (`renovate.json` `allowedVersions`, WUD `wud.tag.include`): nowsza linia nie ma jeszcze polskiego. Zdjąć blokadę, gdy nowa wersja doda `pl`.
- Piper i Speech-to-Phrase w automerge Renovate i w `homelab-renowacja` (wdrożenie, test, wycofanie).
- Kopia: `vzdump` CT 101 (cały `/opt/glos` poza `.env`, który też jest w `vzdump`). Token odtwarzalny: nowy token w HA.

## Claude dla pytań spoza poleceń

Projekt i warunki: [dokument](../../../../docs/asystent-glosowy.md#claude-dla-pytan) i [HOM-315](https://linear.app/pawel-linkshell-homelab/issue/HOM-315). Ten stos go nie zawiera: wymaga nowego sekretu (token subskrypcji Claude).
