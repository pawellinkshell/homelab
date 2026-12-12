# Asystent głosowy po polsku

> **Stan:** 16 listopada 2026 r. Analiza i rekomendacja: [HOM-13](https://linear.app/pawel-linkshell-homelab/issue/HOM-13). Pilot wariantu A: [HOM-259](https://linear.app/pawel-linkshell-homelab/issue/HOM-259), stos [`.ai/modules/glos/kod`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/glos/kod/README.md) (Piper i Speech-to-Phrase w CT 101) wdrożony 16.11.2026: Piper (`:10200`) i Speech-to-Phrase (`:10300`, polskie zdania wytrenowane z encji HA) działają, `smoke glos` zielony; czekają kliknięcia w HA i test 20 zdań. Fakty o produktach sprawdzone w sieci 14.11.2026 (źródła na końcu). Czasy odpowiedzi i zużycie RAM to szacunki: pilot je zmierzy.

## Stan w dniu analizy (16.11.2026)

- **Home Assistant** działa w VM 100 (`192.168.51.11`, 2 rdzenie, 4 GB RAM, zajęte ok. 2,4 GB). Jest prawie pusty: urządzenia i sceny żyją w Aqara Home (hub M3) i Apple HomeKit. Sposób połączenia Aqara z HA jest już wybrany: hub M3 przez Matter ([rekomendacja HOM-11](aqara-home-assistant.md)); pilot to [HOM-258](https://linear.app/pawel-linkshell-homelab/issue/HOM-258).
- **Lenovo PVE:** i7-8550U (4 rdzenie, 8 wątków, bez GPU do AI), 32 GB RAM, zajęte ok. 12,5 GB. Zapas jest, ale procesor jest wolny jak na rozpoznawanie mowy.
- **HomePod mini:** Siri nadal nie mówi po polsku. Apple nie podał daty, a w październiku 2026 r. zapowiedział inne języki. HomePod nie może służyć HA jako mikrofon. Może za to odtwarzać odpowiedzi HA jako głośnik AirPlay.

Wniosek: polski asystent musi być osobnym torem przez **Assist** w Home Assistancie. Siri i HomePod zostają, jak są.

## Jak działa Assist

Każde polecenie przechodzi przez cztery kroki. Każdy krok można wybrać osobno.

1. **Mikrofon (satelita):** urządzenie w pokoju nasłuchuje słowa budzącego (np. „Okay Nabu”) i wysyła nagranie do HA.
2. **Mowa na tekst (STT):** zamienia nagranie na tekst.
3. **Agent rozmowy:** rozumie tekst i wykonuje polecenie („zapal światło w salonie”) albo odpowiada na pytanie.
4. **Tekst na mowę (TTS):** czyta odpowiedź przez głośnik satelity albo przez HomePoda.

Usługi STT i TTS mogą działać jako dodatki w VM 100 albo jako kontenery Docker w CT 101. HA łączy się z nimi protokołem Wyoming.

## Opcje dla każdego kroku

### 1. Mikrofon

| Opcja | Cena | Polski | Uwagi |
|---|---|---|---|
| **Home Assistant Voice Preview Edition** (Nabu Casa) | ok. 59 € | słowo budzące jest angielskie („Okay Nabu”, „Hey Jarvis”), reszta po polsku | Gotowe urządzenie: dobre mikrofony, przycisk wyciszenia, głośnik słaby (do muzyki podłączyć zewnętrzny). Nazwa nadal „Preview”, ale oprogramowanie jest stabilne |
| ESP32-S3-BOX-3 | ok. 45–55 € | jak wyżej | Ekran dotykowy; mikrofony słabsze od Voice PE |
| M5Stack Atom Echo | ok. 15 € | jak wyżej | Tylko na próbę: słaby mikrofon i głośnik |
| **iPhone z aplikacją Home Assistant** | 0 zł | tak | Assist w aplikacji, skrót w Skrótach, przycisk czynności albo widżet. Bez słowa budzącego |

### 2. Mowa na tekst (STT)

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

Whisper zawsze liczy okno 30 s, więc krótkie polecenie trwa prawie tyle co długie. Od [HOM-506](https://linear.app/pawel-linkshell-homelab/issue/HOM-506) potok „Polski (Claude)” używa Parakeeta v3 int8. Pełna wersja jest dokładniejsza, ale obraz `wyoming-whisper` zgłasza dla niej HA tylko język rosyjski, więc nie da się jej wybrać w polskim potoku.

### 3. Agent rozmowy

| Opcja | Co umie | Polski | Koszt | Uwagi |
|---|---|---|---|---|
| **Wbudowany agent HA (intencje)** | sterowanie urządzeniami, timery, pytania o stan („ile stopni w sypialni”) | gotowe polskie zdania od społeczności HA | 0 zł | Działa lokalnie i od razu. Nie prowadzi rozmowy |
| **Claude z subskrypcji** | swobodne pytania, polecenia opisane własnymi słowami | bardzo dobry | 0 zł ponad subskrypcję, ale zjada limity agentów | Oficjalna integracja Anthropic w HA wymaga klucza API (płatność za użycie), więc **odpada** (zasada: AI tylko z subskrypcji). Możliwa własna mała usługa z programem `claude -p`, tak jak czytnik paragonów. Odpowiedź trwa 5–15 s. Wtyczki społeczności logujące się kontem Claude Pro/Max są nieoficjalne i mogą łamać warunki Anthropic: odrzucam |
| Lokalny model (Ollama, np. polski Bielik 4.5B) | rozmowa offline | dobry (Bielik) | 0 zł | Na i7-8550U ok. 3–6 słów na sekundę i 4–6 GB RAM: kilkanaście sekund na odpowiedź. Za wolne |
| Google Gemini (darmowy klucz) | rozmowa | dobry | 0 zł | Darmowy poziom może używać rozmów do trenowania modeli. Odrzucam ze względu na prywatność |

HA ma opcję „Preferuj obsługę poleceń lokalnie”: najpierw próbuje wbudowanych intencji, a model językowy dostaje tylko to, czego intencje nie zrozumiały. Dzięki temu sterowanie światłem zawsze jest szybkie i lokalne.

### 4. Tekst na mowę (TTS)

| Opcja | Polski | Czas | RAM | Prywatność |
|---|---|---|---|---|
| **Piper** (lokalnie) | kilka polskich głosów (`pl_PL`: np. `gosia`, `darkman`, `mc_speech`; dodatkowe głosy społeczności). Brzmi poprawnie, ale sztucznie. Głosy do odsłuchania przed wyborem | poniżej 1 s | ok. 0,1–0,2 GB | nie wychodzi z domu |
| Home Assistant Cloud (Azure, np. głosy „Zofia”, „Marek”) | bardzo naturalny | ok. 1 s | 0 | tekst odpowiedzi idzie do Azure |

## Koszt i zasoby

| Wariant | Sprzęt | Abonament | RAM na Lenovo | CPU |
|---|---|---|---|---|
| **A. Lokalny:** Speech-to-Phrase + intencje HA + Piper | Voice PE 59 € za pokój (lub iPhone za 0 zł) | 0 zł | ok. 0,5 GB | chwilowe skoki, pomijalne |
| B. Lokalny z Whisperem: faster-whisper `small` + intencje + Piper | jak A | 0 zł | ok. 1,3 GB | 2–4 rdzenie przez 2–4 s na polecenie |
| C. Chmura Nabu Casa: STT i TTS Azure + intencje HA | jak A | ok. 7,50 € miesięcznie (cena do sprawdzenia przy zakupie; daje też zdalny dostęp do HA) | 0 | 0 |
| D. Do każdego wariantu: Claude jako drugi agent dla pytań spoza intencji | 0 | 0 zł (subskrypcja Claude) | ok. 0,1 GB (usługa pośrednia) | pomijalne; limit zapytań na dobę |

Wariant C to abonament za usługę, nie płatność za każde użycie AI. Mimo to wysyła nagrania z domu, więc zostaje jako zapas, gdy lokalne rozpoznawanie zawiedzie.

## Prywatność

- **A i B:** nagranie, tekst i odpowiedź zostają w domu. Satelita wysyła dźwięk do HA dopiero po słowie budzącym. Słowo budzące rozpoznaje sama satelita.
- **C:** nagranie i odpowiedź idą przez Nabu Casa do Microsoft Azure.
- **D:** do Anthropic trafia tylko tekst pytania, którego nie zrozumiały intencje. Tak wyglądał projekt. Od [HOM-376](https://linear.app/pawel-linkshell-homelab/issue/HOM-376) Claude przejmuje też polecenia, których HA nie zna: dostaje opis domu i listę narzędzi, a wykonuje je Home Assistant ([szczegóły](#claude-dla-pytan)).

## Rekomendacja

1. **Wariant A** (Speech-to-Phrase + intencje HA + Piper), w pełni lokalny, jako podstawa. Usługi STT i TTS jako kontenery w CT 101 zamiast dodatków w VM 100: obejmie je Renovate, WUD i nocny `vzdump`, a VM 100 nie trzeba powiększać.
2. **Najpierw iPhone, potem sprzęt:** pilot na aplikacji HA w iPhonie (0 zł). Jedno urządzenie **Home Assistant Voice PE** (ok. 59 €) kupić dopiero, gdy HA będzie miał co sterować.
3. **Whisper `small` (wariant B)** tylko jako zapas, jeśli polskie zdania Speech-to-Phrase okażą się za ubogie.
4. **Claude (D)** dopiero w trzecim kroku, jako odpowiedź na pytania, bez sterowania domem i z dziennym limitem.
5. **Warunek:** asystent steruje tylko urządzeniami, które są w HA. Dopóki pilot Aqara przez Matter ([HOM-258](https://linear.app/pawel-linkshell-homelab/issue/HOM-258)) nie wprowadzi urządzeń do HA, asystent nie ma czym sterować. Kolejność: najpierw HOM-258, potem pilot asystenta ([HOM-259](https://linear.app/pawel-linkshell-homelab/issue/HOM-259)).

## Plan pilota (po decyzji i po HOM-258)

Każdy krok to osobne zadanie HOM z PR. Wdrożenie w CT 101 według zasad repo: kafelek Homepage, backup, aktualizacje.

1. **Usługi lokalne:** kontenery `wyoming-piper` i `speech-to-phrase` w CT 101 (porty Wyoming tylko w LAN, wpis w [katalogu adresów](service-addresses.md)). W HA: integracja Wyoming i potok Assist „Polski (lokalnie)”, język polski. Obraz `speech-to-phrase` przypięty do wersji 1.4.x: Renovate (`allowedVersions`) i WUD proponują tylko poprawki 1.4.x, dopóki nowsza wersja nie obsłuży polskiego (inaczej aktualizacja wyłączy polski).
2. **Test na iPhonie (tydzień):** 20 typowych poleceń po polsku (światła, rolety, temperatura, timer, „dobranoc”). Mierzymy odsetek trafień i czas odpowiedzi. Wybór głosu Piper po odsłuchu 2–3 głosów.
3. **Ocena:** jeśli trafień jest mniej niż 80%, dodajemy faster-whisper `small` i mierzymy ponownie; jeśli dalej słabo, właściciel decyduje o miesiącu próbnym Nabu Casa.
4. **Satelita:** zakup Voice PE do jednego pokoju, odpowiedzi przez jego głośnik albo przez HomePod mini (AirPlay).
5. **Claude:** projekt niżej, w sekcji „Claude dla pytań”; wdrożenie w [HOM-315](https://linear.app/pawel-linkshell-homelab/issue/HOM-315).

## Decyzje właściciela

Odpowiedzi z 15.11.2026 (komentarz w HOM-259):

1. Wariant A (lokalny): Speech-to-Phrase, intencje HA i Piper w CT 101. Pilot Aqara (HOM-258) jest zakończony.
2. Bez Voice PE. Odpowiedzi przez HomePod mini (AirPlay), mikrofonem jest iPhone z aplikacją HA.
3. Claude z subskrypcji odpowiada tylko na pytania, bez sterowania domem, domyślnie 30 pytań na dobę.

## Wyniki pilota

Uzupełnimy po teście 20 poleceń z [README stosu](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/glos/kod/README.md#test-pilota): odsetek trafień, czas odpowiedzi, wybrany głos Piper i zdania, których brakowało. Próg: 80% trafień.

## Claude dla pytań { #claude-dla-pytan }

Projekt dla [HOM-315](https://linear.app/pawel-linkshell-homelab/issue/HOM-315). Nie jest w stosie `glos`, bo wymaga nowego sekretu: tokenu subskrypcji Claude (`claude setup-token`).

1. **Usługa pośrednia** w CT 101: kontener z Claude Code, który udaje API Ollamy. HA ma wbudowaną integrację Ollama jako agenta rozmowy, więc nie trzeba dodatków z HACS.
2. **Sterowanie** (od [HOM-376](https://linear.app/pawel-linkshell-homelab/issue/HOM-376)): w opcjach agenta „Kontroluj Home Assistant” = **Assist**. Claude dostaje tekst, opis domu i listę narzędzi HA, zwraca wywołanie narzędzia, a **wykonuje je Home Assistant**. Claude nie ma tokenu HA.
3. **Kolejność:** w potoku „Polski (Claude)” agentem jest Claude z opcją „Preferuj obsługę poleceń lokalnie”. Polecenia, które zna HA, wykonuje HA; do Claude'a trafia tylko to, czego intencje nie zrozumiały.
4. **Limit:** licznik w usłudze, domyślnie 30 pytań lub poleceń na dobę. Potem odpowiedź „Dzienny limit pytań wyczerpany” bez wywołania Claude'a.
5. **Odpowiedź:** po polsku, 1–3 zdania, bez formatowania, bo czyta ją Piper.
6. **Przyciemnianie** ([HOM-477](https://linear.app/pawel-linkshell-homelab/issue/HOM-477)): 22.11 „przyciemnij trochę światło w salonie” przez Claude'a (`HassLightSet`, obszar salon, jasność 60%) ściemniło tylko lampy Tento, a 5 Centris nie. Przyczyna: „Światło salon” (i pozostałe „Światło <pokój>”, HOM-357) były pomocnikami bez akcji jasności, więc HA uznawał je za światła tylko wł./wył. i odrzucał jasność. Od HOM-477 bramka buduje je z jasnością (opis w [bramka-podgladu.md](bramka-podgladu.md)); lampy ukryte przed Assist dostają jasność przez światło pomieszczenia.
7. **Barwa** ([HOM-651](https://linear.app/pawel-linkshell-homelab/issue/HOM-651)): 26.11 „ustaw barwę światła na najwyższą w salonie” przez Claude'a (`HassLightSet`, `temperature` 6500) dało „Ustawiono”, a barwa się nie zmieniła. Przyczyna: „Światło <pokój>” nie miało akcji barwy, więc HA pomijał ją bez błędu, a `GetLiveContext` pokazuje u świateł tylko jasność, więc Claude nie mógł sprawdzić wyniku. Od HOM-651 światło pomieszczenia ma barwę, czujnik „Barwa <pokój>” (K) podaje ją asystentowi, a prompt usługi `pytania` każe po zmianie odczytać stan i mówić „zrobione” tylko, gdy odczyt to potwierdza (zakres 2000–6535 K). Czujnik barwy odświeża się z opóźnieniem do kilku sekund, więc od [HOM-1262](https://linear.app/pawel-linkshell-homelab/issue/HOM-1262) usługa `pytania` czyta stan w osobnym kroku, czeka 5 s po zmianie barwy i nie zgłasza porażki po jednym starym odczycie. Od [HOM-1464](https://linear.app/pawel-linkshell-homelab/issue/HOM-1464) odczyt po zmianie barwy zawsze obejmuje czujnik „Barwa <pokój>”, nawet gdy Claude prosi tylko o lampę. Puste rozpoznania „No text recognized” z tej rozmowy: osobne zadanie.
8. **Światło adaptacyjne** ([HOM-652](https://linear.app/pawel-linkshell-homelab/issue/HOM-652)): przełącznik „Światło adaptacyjne <pokój>” (opis w [bramka-podgladu.md](bramka-podgladu.md)) włącza tryb adaptacyjny; wyłączenie go zatrzymuje lampy na bieżącej barwie. Ręczna zmiana barwy lub jasności wyłącza tryb, a asystent o tym mówi. Głosem dziś obsługuje to Claude: zdanie „włącz światło adaptacyjne w salonie” miało działać lokalnie, ale trafia do niego ([HOM-1480](https://linear.app/pawel-linkshell-homelab/issue/HOM-1480)).
9. **Ograniczenie:** Speech-to-Phrase rozpoznaje tylko zdania z szablonów, więc swobodnego pytania nie zrozumie. Głosem pytania i polecenia do Claude'a działają w potoku „Polski (Claude)” z Parakeetem (od [HOM-506](https://linear.app/pawel-linkshell-homelab/issue/HOM-506), [wyżej](#claude-dla-pytan)).

## Źródła

- [Home Assistant: Voice control](https://www.home-assistant.io/voice_control/) (polski na liście języków Assist)
- [Home Assistant Voice Preview Edition](https://www.home-assistant.io/voice-pe/) (cena 59 €, polski na liście języków)
- [Speech-to-Phrase](https://github.com/OHF-Voice/speech-to-phrase) (lista języków wersji 1.4, stan nowej wersji)
- [Piper: lista głosów](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/VOICES.md) i [próbki](https://rhasspy.github.io/piper-samples)
- [Integracja Anthropic w HA](https://www.home-assistant.io/integrations/anthropic) (wymaga klucza API)
- [MacRumors, 26.10.2026: nowe języki Siri](https://macrumors.com/2026/10/26/siri-ai-even-more-languages-later-this-year/) (bez polskiego)
