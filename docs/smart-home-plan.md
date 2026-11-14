# Smart home: co jest w sieci i jak spiąć wszystko w Home Assistancie

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-261](https://linear.app/pawel-linkshell-homelab/issue/HOM-261). To przegląd i plan, nie wdrożenie: na hubach, w aplikacjach i w Home Assistancie niczego nie zmieniano. Agent nie ma dostępu do aplikacji producentów ani do API Home Assistanta (token czeka na [HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)). Inwentaryzacja pochodzi z nasłuchu sieci domowej (mDNS: ogłoszenia urządzeń Matter, HomeKit, Thread) i z nazw urządzeń na routerze.

## W skrócie

- **Home Assistant dziś nie steruje żadnym urządzeniem domowym.** Nie ma go w żadnej sieci Matter (żadne urządzenie nie ogłasza jego „fabric”), a z rzeczy domowych ma tylko podgląd wizjera EZVIZ. Podejrzenie było trafne: HA nie widzi huba Aqara M3 ani huba z AliExpressu. Nie widzi ich, bo nikt ich do niego nie dodał. Same się nie pojawią.
- **Huby są w porządku i zostają** (Hue Bridge Pro, Aqara M3, IKEA DIRIGERA, HomePod mini). Każdy z nich umie udostępnić swoje urządzenia przez **Matter** kolejnemu „kontrolerowi”, czyli Home Assistantowi, bez odbierania ich aplikacji producenta i Apple Home. To główna droga.
- **Jedyny kandydat do usunięcia: hub z AliExpressu** („SmartGateway”, najpewniej Tuya). Decyzja po sprawdzeniu, jakie urządzenia na nim są.
- **Zasada podziału pracy:** sceny i automatyzacje wewnątrz jednego systemu zostają tam, gdzie są (zwłaszcza ~300 w Aqara). Home Assistant robi to, czego żaden hub sam nie zrobi: automatyzacje między systemami, powiadomienia o sprzętach AGD, jeden panel z kafelkami dla całego domu.
- **Pilne do 15 grudnia 2026:** Samsung zmienia zasady integracji SmartThings z Home Assistantem; po tej dacie potrzebny będzie płatny plan Samsunga. Decyzja niżej, w sekcji SmartThings.

## Co jest w sieci (14.11.2026)

| Urządzenie | Adres | Co ogłasza w sieci | Wniosek |
|---|---|---|---|
| Home Assistant 2026.11.0 (VM 100) | `192.168.51.11` | usługa HA | brak w sieciach Matter, więc brak urządzeń Matter |
| **Aqara Hub M3** (firmware 4.5.90) | `192.168.51.62` | HomeKit (sparowany), Matter (kontroler i most), router brzegowy Thread „AqaraHome” | w Apple Home przez **HomeKit**; most Matter M3 ma dziś **jednego** kontrolera, nie jest nim HA |
| **Philips Hue Bridge Pro** (BSB003) | pula DHCP | API Hue, Matter | w Apple Home przez Matter i u jeszcze jednego kontrolera Matter; HA wykrywa go automatycznie |
| **IKEA DIRIGERA** (oprogramowanie 2.975.4) | pula DHCP | API IKEA, Matter, router brzegowy Thread | w Apple Home przez Matter i u tego samego drugiego kontrolera co Hue |
| **Hub z AliExpressu/Temu** („SmartGateway”) | pula DHCP | tylko Matter i router brzegowy Thread „TMSthread” | **nie ma go w Apple Home**; w Matter u jednego kontrolera (tego samego, który ma też M3); producent najpewniej Tuya |
| **HomePod mini** („Kitchen”) | pula DHCP | AirPlay, HomeKit (czujnik temperatury i wilgotności), Matter, router brzegowy Thread Apple | centrum Apple Home |
| Lodówka LG | w puli DHCP | — (tylko chmura LG) | integracja przez chmurę LG |
| Pralka i suszarka Samsung, zmywarka i piekarnik Electrolux | w puli DHCP | — (tylko chmura producenta) | integracja przez chmurę producenta |
| Wizjer EZVIZ DP2C | chmura EZVIZ | — | już w HA jako kamera ([HOM-114](https://linear.app/pawel-linkshell-homelab/issue/HOM-114)) |

Adresy z puli DHCP mogą się zmieniać i to nie przeszkadza: Home Assistant znajduje huby po nazwie w sieci lokalnej (mDNS), nie po adresie. Hub M3 ma adres `.62` spoza puli (w mapie adresów).

Kontrolery Matter rozpoznane po identyfikatorach (każdy kontroler ma swój):

| Kontroler | Urządzenia u niego | Kto to |
|---|---|---|
| A | Hue, DIRIGERA, HomePod | **Apple Home** (HomePod jest w nim sam) |
| B | Hue, DIRIGERA | nieznany: Aqara, Alexa (router ogłasza usługę Alexa) albo SmartThings; do sprawdzenia w aplikacjach (pilot, krok 0) |
| C | hub M3, SmartGateway | nieznany: najpewniej aplikacja huba z AliExpressu albo Aqara |
| D | most Matter M3 i 2 urządzenia Thread w sieci Aqara | nieznany: najpewniej Aqara Home albo Alexa |

Urządzenia Matter mogą mieć co najmniej 5 kontrolerów naraz, więc dodanie Home Assistanta nikomu niczego nie odbiera.

**Cztery osobne sieci Thread** (Apple, Aqara, IKEA, SmartGateway) i **cztery sieci Zigbee** (Hue, Aqara, IKEA, najpewniej SmartGateway). To nie jest błąd: każdy hub trzyma swoje urządzenia. Ale sieci nie pomagają sobie nawzajem (urządzenie Thread z jednej sieci nie przekaże sygnału urządzeniu z drugiej), a cztery sieci Zigbee na 2,4 GHz obok Wi-Fi mogą sobie przeszkadzać. Porządki: etap 5.

**Czy Zigbee to był dobry wybór?** Tak. Zigbee jest lokalne, oszczędza baterie czujników i ma najwięcej tanich urządzeń. Nic nie trzeba wymieniać. Nowe urządzenia warto kupować z Matter (po Thread albo z hubem, który mostkuje je do Matter), bo wtedy od razu trafiają do Apple Home i do Home Assistanta.

## Zasada podziału pracy

| Gdzie | Co tam jest | Dlaczego |
|---|---|---|
| **Aplikacja i hub producenta** (Aqara, Hue, IKEA) | parowanie urządzeń, aktualizacje firmware, sceny i automatyzacje w obrębie jednego systemu | działają lokalnie na hubie, nawet gdy Lenovo z Home Assistantem leży |
| **Home Assistant** | jeden obraz całego domu: pomieszczenia, panel z kafelkami, historia czujników, powiadomienia, automatyzacje **między** systemami (np. czujnik Aqara włącza światło Hue, koniec zmywania wysyła powiadomienie) | jedyne miejsce, które widzi wszystkie systemy naraz |
| **Apple Home** | Siri, sterowanie z iPhone'a i zegarka, dostęp poza domem przez HomePoda | wygoda; sceny dla domowników |

Reguła na konflikty: jedno urządzenie, jeden „właściciel” automatyzacji. Jeśli światło steruje scena Aqara, HA go nie automatyzuje, tylko pokazuje. Nowe automatyzacje między systemami powstają w HA.

## Każdy system: jak do Home Assistanta i czy zostaje

| System | Droga do HA | Lokalnie? | Hub | Uwagi |
|---|---|---|---|---|
| **Philips Hue** (Bridge Pro) | wbudowana integracja **Philips Hue** (HA sam wykrywa mostek; zatwierdzenie przyciskiem na mostku) | tak | **zostaje** | pełne wsparcie: światła, sceny Hue, czujniki ruchu, przyciski jako wyzwalacze. Lepsza niż Matter (więcej funkcji) |
| **Aqara** (M3, 100+ urządzeń) | **Matter** z mostu M3 jako dodatkowy kontroler ([analiza HOM-11](aqara-home-assistant.md), pilot [HOM-258](https://linear.app/pawel-linkshell-homelab/issue/HOM-258)) | tak | **zostaje** | sceny Aqara nietknięte. Firmware 4.5.90 spełnia wymóg (≥ 4.3.4). M3 jest w Apple Home przez HomeKit, a Matter to osobna droga, więc dodanie HA nie rusza Apple Home |
| **IKEA** (DIRIGERA, kuchnia) | **Matter**: w IKEA Home „most Matter”, kod parowania, w HA „Dodaj urządzenie → Matter” | tak | **zostaje** | urządzenia Thread za DIRIGERĄ mogą się nie pokazać (zgłoszenie z 2025 r.), Zigbee się pokazują. Przenoszenie kuchni na inny hub nic nie daje |
| **Hub z AliExpressu** (SmartGateway) | **Matter**: kod parowania z jego aplikacji (Tuya Smart / Smart Life → urządzenie → Matter → udostępnij). Zapas: wbudowana integracja **Tuya** (chmura) | Matter: tak | **do decyzji** | jeśli jest na nim tylko kilka urządzeń, które M3 lub Hue też obsłużą, można je przenieść i hub wyłączyć: jeden hub i jedna sieć mniej |
| **Apple Home** (HomePod mini) | nic nie przenosimy; opcjonalnie integracja **HomeKit Bridge** wystawia do Apple Home wybrane encje z HA (np. stan pralki, lodówki) | tak | **zostaje** | HomePod to też router brzegowy Thread i dostęp do domu poza domem. Do Apple Home wystawiać tylko to, czego tam jeszcze nie ma, inaczej pojawią się duplikaty |
| **EZVIZ** (wizjer) | już jest (go2rtc, [HOM-114](https://linear.app/pawel-linkshell-homelab/issue/HOM-114)); opcjonalnie wbudowana integracja **EZVIZ** dla zdarzenia „dzwonek” | chmura | — | zdarzenie dzwonka w HA = powiadomienie z obrazem z kamery |
| **LG** (lodówka) | wbudowana integracja **LG ThinQ** (od HA 2024.11), osobisty token z `connect-pat.lgthinq.com` | chmura (powiadomienia push) | brak huba | drzwi otwarte, temperatury, tryby |
| **Samsung** (pralka, suszarka) | wbudowana integracja **SmartThings**; od 15.12.2026 tylko z płatnym planem Samsunga (niżej) | chmura | brak huba | HA 2026.11 pokazuje stan i postęp prania i suszenia |
| **Electrolux** (zmywarka, piekarnik) | dodatek społeczności z HACS „Electrolux Care Integration V2 (Not Official)” | chmura | brak huba | nieoficjalny, zakres zależy od modelu. Na start tylko odczyt: stan, czas do końca, powiadomienie o końcu |

### SmartThings: decyzja przed 15 grudnia 2026

Samsung ogłosił (4.11.2026), że po **15 grudnia 2026** obecna integracja przestaje działać, a nowa wymaga płatnego planu deweloperskiego. Dokumentacja HA podaje „Personal Plan” za 4,99 USD miesięcznie. Plany są dostępne tylko w części krajów; czy w Polsce i za ile, trzeba sprawdzić w aplikacji SmartThings. Wydanie HA z 2 grudnia przestaje pozwalać na konfigurację starej integracji.

| Wariant | Koszt | Co daje |
|---|---|---|
| **1. Gniazdka z pomiarem mocy** (Aqara, już są w domu) pod pralką i suszarką | 0 zł | HA wykrywa koniec prania po spadku poboru mocy i wysyła powiadomienie. Bez zdalnego startu i bez programu |
| 2. Płatny plan Samsunga + integracja SmartThings | ok. 5 USD/mies. | stan, program, postęp, czas do końca |
| 3. Bez integracji | 0 zł | powiadomienia tylko z aplikacji SmartThings |

**Rekomendacja: wariant 1.** Jest darmowy, lokalny i wystarcza do najczęstszego celu („pranie skończone”). Wymaga gniazdka do 16 A z pomiarem mocy przy pralce i przy suszarce (grzałka pobiera ok. 2 kW). Do wariantu 2 można wrócić później.

## Plan etapami

| Etap | Co | Kto | Czas | Zadanie |
|---|---|---|---|---|
| 0 | Ten przegląd; poprawka mapy adresów (hub M3 na `.62`) | agent | — | [HOM-261](https://linear.app/pawel-linkshell-homelab/issue/HOM-261) |
| 1 | **Szybkie i bez ryzyka:** Hue (wykryty), integracja Matter w HA (instaluje Matter Server), LG ThinQ | właściciel, ok. 20 min | — | [HOM-262](https://linear.app/pawel-linkshell-homelab/issue/HOM-262) |
| 2 | **Matter z hubów:** Aqara M3 (pilot HOM-258), potem DIRIGERA, potem SmartGateway; po każdym sprawdzić Apple Home i aplikację producenta | właściciel, ok. 15 min na hub | — | [HOM-258](https://linear.app/pawel-linkshell-homelab/issue/HOM-258), [HOM-263](https://linear.app/pawel-linkshell-homelab/issue/HOM-263) |
| 3 | **AGD z chmury:** Electrolux (HACS), decyzja SmartThings, gniazdka pod pralką i suszarką | właściciel + agent | przed 15.12 | [HOM-264](https://linear.app/pawel-linkshell-homelab/issue/HOM-264) |
| 4 | **HA jako mózg domu:** pomieszczenia (te same nazwy co w Aqara), panel „Dom” z kafelkami per pomieszczenie, powiadomienia (pranie, zmywarka, drzwi lodówki, dzwonek), pierwsze automatyzacje między systemami, opcjonalnie HomeKit Bridge | agent (po dostępie do HA) + właściciel | — | [HOM-265](https://linear.app/pawel-linkshell-homelab/issue/HOM-265); łączy się z panelem „Dom” dla rodziny ([HOM-245](https://linear.app/pawel-linkshell-homelab/issue/HOM-245)) |
| 5 | **Porządki:** kanały Zigbee (Hue, Aqara, IKEA) z dala od kanałów Wi-Fi, decyzja o SmartGateway, ewentualne połączenie sieci Thread | właściciel + agent | — | [HOM-266](https://linear.app/pawel-linkshell-homelab/issue/HOM-266) |

Agent może przejąć większość etapu 4 (pomieszczenia, panel, automatyzacje w YAML w repo), gdy dostanie dostęp do HA: token tylko do odczytu przez bramkę ([HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)) albo przeglądarkę agentów ([HOM-234](https://linear.app/pawel-linkshell-homelab/issue/HOM-234)). Zmiany w HA (zapis) wymagają osobnej decyzji właściciela, bo HA nie ma roli „tylko odczyt”.

## Ryzyka

| Ryzyko | Skutek | Jak ograniczyć |
|---|---|---|
| Dodanie HA jako kontrolera Matter odpina urządzenie od Apple Home | Siri i automatyzacje Apple przestają działać | Matter pozwala na kilku kontrolerów; po każdym hubie sprawdzić Apple Home; cofnięcie: usunąć HA z listy „ekosystemów” w aplikacji huba |
| Most Matter pokazuje mniej niż aplikacja (bateria, zdarzenia przycisków, FP2) | HA widzi część urządzeń | lista braków z pilota; braki zostają w aplikacji producenta albo idą przez integrację chmurową tylko do odczytu |
| Dwie automatyki sterują jednym urządzeniem | światła „walczą” | reguła „jeden właściciel automatyzacji” (wyżej) |
| Integracje chmurowe (LG, Electrolux, SmartThings) bez internetu | brak stanu AGD | to tylko powiadomienia; nic krytycznego nie zależy od chmury |
| Dodatek Electrolux jest nieoficjalny | może przestać działać po zmianie API | tylko odczyt; zapas: gniazdko z pomiarem mocy |
| Lenovo (HA) leży | brak panelu i automatyzacji między systemami | sceny w hubach i Apple Home działają dalej; HA w nocnym `vzdump` |

## Kroki dla właściciela: etap 1 (ok. 20 min)

0. **Sprawdzić kontrolery Matter** (2 min, do tabeli wyżej): w aplikacji Hue: Ustawienia → Mostek → Matter; w IKEA Home: Hub → Matter; w Aqara Home: Hub M3 → Ekosystemy Matter innych firm. Zapisać nazwy połączonych ekosystemów. W aplikacji huba z AliExpressu zapisać nazwę aplikacji i listę urządzeń.
1. **Hue:** HA → Ustawienia → Urządzenia i usługi. Na górze „Wykryto: Philips Hue” → Skonfiguruj → nacisnąć przycisk na mostku → przypisać urządzenia do pomieszczeń.
2. **Matter:** HA → Ustawienia → Urządzenia i usługi → Dodaj integrację → **Matter** → zgodzić się na instalację Matter Server.
3. **LG ThinQ:** w przeglądarce `https://connect-pat.lgthinq.com` → zalogować się kontem LG → utworzyć token (wszystkie uprawnienia odczytu i sterowania lodówką). HA → Dodaj integrację → **LG ThinQ** → wkleić token. Token nie trafia do repo ani na czat.

Etap 2 (Aqara) opisuje [pilot HOM-258](aqara-home-assistant.md); DIRIGERA i SmartGateway tak samo: kod parowania Matter z aplikacji huba, w aplikacji Home Assistant na iPhonie „Dodaj urządzenie → Matter”.

## Źródła

- Nasłuch mDNS z CT 103 (`_matter._tcp`, `_hap._tcp`, `_meshcop._udp`, `_hue._tcp`, `_ihsp._tcp`, `_aqara._tcp`) i nazwy z routera, 14.11.2026.
- Home Assistant: [Matter](https://www.home-assistant.io/integrations/matter/), [Philips Hue](https://www.home-assistant.io/integrations/hue/), [LG ThinQ](https://www.home-assistant.io/integrations/lg_thinq/), [SmartThings](https://www.home-assistant.io/integrations/smartthings) (ostrzeżenie o planie płatnym), [HomeKit Bridge](https://www.home-assistant.io/integrations/homekit/), [Tuya](https://www.home-assistant.io/integrations/tuya/).
- SmartThings: [zmiany integracji z Home Assistantem](https://community.smartthings.com/t/changes-to-the-smartthings-integration-for-home-assistant-what-s-happening-and-what-you-need-to-do/311942) (4.11.2026; daty 2.12 i 15.12.2026).
- IKEA: [DIRIGERA jako most Matter](https://www.ikea.com/gb/en/customer-service/knowledge/articles/2eg36928-3bd6-41b0-gd1d-2eg1c8d3g8e9.html); zgłoszenie o urządzeniach Thread za DIRIGERĄ: [home-assistant/core#160196](https://github.com/home-assistant/core/issues/160196).
- Hue Bridge Pro w HA: [poprawka wykrywania BSB003](https://github.com/home-assistant/core/pull/151411) (wrzesień 2025).
- Electrolux: [Electrolux Care Integration V2 (Not Official)](https://github.com/albaintor/homeassistant_electrolux_status).
