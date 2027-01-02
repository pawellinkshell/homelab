# Home Assistant: inteligentny dom

Home Assistant OS w VM 100 (`192.168.51.11`, [http://ha.home](http://ha.home)) spina huby i urządzenia domu: Hue, Aqara M3 i IKEA DIRIGERA przez Matter, Tuya, sprzęty AGD, Assist. Konfiguracja żyje w maszynie wirtualnej, nie w repo; tu leżą skrypty agenta: [`dom.py`](dom.py) (obszary w HA i panel „Dom”) i [`inwentarz.py`](inwentarz.py) (pełny inwentarz i raport). Testy: `python3 .ai/modules/homeassistant/kod/test_dom.py`, `python3 .ai/modules/homeassistant/kod/test_inwentarz.py`.

Rozdziały:

- [Plan: co jest w sieci i jak spiąć wszystko w Home Assistancie](#smart-home-plan)
- [Aqara M3 i Home Assistant: jak połączyć bez utraty scen](#aqara-home-assistant)
- [Pełny inwentarz i raport](#smart-home-inwentarz)
- [Tag NFC i gniazdko Aqara](#tag-nfc-gniazdko)

<a id="smart-home-plan"></a>

## Plan: co jest w sieci i jak spiąć wszystko w Home Assistancie

> **Stan:** 14 listopada 2026 r., poprawiony 15 listopada o ustalenia z aplikacji i z etapu 1 ([HOM-262](https://linear.app/pawel-linkshell-homelab/issue/HOM-262)), 16 listopada o kanały radiowe i plan etapu 5 ([HOM-266](https://linear.app/pawel-linkshell-homelab/issue/HOM-266)). Zadanie: [HOM-261](https://linear.app/pawel-linkshell-homelab/issue/HOM-261). To przegląd i plan: agent niczego nie zmieniał na hubach, w aplikacjach ani w Home Assistancie. Zmiany w HA zrobił właściciel 15.11 (etap 1: Hue i Matter). Agent nie ma dostępu do aplikacji producentów ani do API Home Assistanta (token czeka na [HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)). Inwentaryzacja pochodzi z nasłuchu sieci domowej (mDNS: ogłoszenia urządzeń Matter, HomeKit, Thread) i z nazw urządzeń na routerze.

### W skrócie

- **Home Assistant 14.11 nie sterował żadnym urządzeniem domowym.** Nie było go w żadnej sieci Matter, a z rzeczy domowych miał tylko podgląd wizjera EZVIZ. Od 15.11 ma integrację Philips Hue (45 urządzeń) i integrację Matter z Matter Serverem (etap 1). Huba Aqara M3 i SmartGateway nikt jeszcze do niego nie dodał; same się nie pojawią.
- **Huby są w porządku i zostają** (Hue Bridge Pro, Aqara M3, IKEA DIRIGERA, HomePod mini). Każdy z nich umie udostępnić swoje urządzenia przez **Matter** kolejnemu „kontrolerowi”, czyli Home Assistantowi, bez odbierania ich aplikacji producenta i Apple Home. To główna droga.
- **Hub z AliExpressu („SmartGateway”, aplikacja Smart Life / Tuya) zostaje.** Działają na nim wentylatory sufitowe, pilot IR i naciskacze oczyszczacza Sharp (szczegóły niżej). Jego kanał Zigbee 11 zostaje: od 17.11 Wi-Fi stoi na kanale 6, więc 11 jest wolny (sekcja „Etap 5: kanały radiowe i sieci Thread”, decyzja 19.11).
- **Jedyny zewnętrzny kontroler to Apple Home.** Nie ma żadnego obcego systemu (Alexa, Google, SmartThings są niepołączone).
- **Zasada podziału pracy:** sceny i automatyzacje wewnątrz jednego systemu zostają tam, gdzie są (zwłaszcza ~300 w Aqara). Home Assistant robi to, czego żaden hub sam nie zrobi: automatyzacje między systemami, powiadomienia o sprzętach AGD, jeden panel z kafelkami dla całego domu. Każde urządzenie ma jednego właściciela automatyzacji.
- **Panel „Dom” w HA (etap 4, 19.11):** obszary jak w Aqara, kafelki per pomieszczenie, widok AGD; ściemniacze Hue sterują światłami pomieszczeń z HA (sekcja „Wynik etapu 4”).
- **Pralka i suszarka Samsung są w Home Assistancie lokalnie (16.11, LocalThings),** bez chmury i bez płatnego planu SmartThings, który Samsung wprowadza 15 grudnia 2026. HA wysyła na iPhone'a „Pranie skończone” i „Suszenie skończone” (sekcja „Wynik etapu 3”).
- **Zmywarka Electrolux jest w Home Assistancie przez chmurę producenta (16.11, Electrolux Status).** HA wysyła „Zmywanie skończone”. Od 17.11 w HA jest też piekarnik: push „Piekarnik nagrzany”, „Pieczenie skończone”, „Potrawa gotowa”. Żeby piekarnik nie gubił Wi-Fi, trzeba było zmienić ustawienia 2,4 GHz na routerze (sekcja „Piekarnik Electrolux”).

### Co jest w sieci (14.11.2026)

| Urządzenie | Adres | Co ogłasza w sieci | Wniosek |
|---|---|---|---|
| Home Assistant 2026.11.0 (VM 100) | `192.168.51.11` | usługa HA | 14.11 brak w sieciach Matter; od 15.11 integracja Matter z Matter Serverem |
| **Aqara Hub M3** (firmware 4.5.90) | `192.168.51.62` | HomeKit (sparowany), Matter (kontroler i most), router brzegowy Thread „AqaraHome” | w Apple Home przez **HomeKit**; most Matter M3 nie jest udostępniony żadnemu systemowi (Aqara: „Połączone ekosystemy: 0”); w aplikacji Aqara 89 akcesoriów, 82 urządzenia podrzędne na hubie |
| **Philips Hue Bridge Pro** (BSB003) | pula DHCP | API Hue, Matter | w Apple Home („White home”) przez Matter; drugi kontroler to systemowy fabric iPhone'a (iOS tworzy go przy parowaniu przez Matter); HA ma go od 15.11 przez integrację Hue; adres `.127`, Zigbee kanał 25 |
| **IKEA DIRIGERA** (oprogramowanie 2.975.4) | pula DHCP | API IKEA, Matter, router brzegowy Thread | w Apple Home („White home”) przez Matter, tak samo jak Hue; Thread „MyHome1622209271” (z HomePodem) |
| **Hub z AliExpressu/Temu** („SmartGateway”) | pula DHCP | tylko Matter i router brzegowy Thread „TMSthread” | **nie jest mostkiem w Apple Home**; w Matter udostępniony tylko aplikacji Smart Life (Tuya); adres `.240`, Zigbee kanał 11 |
| **HomePod mini** („Kitchen”) | pula DHCP | AirPlay, HomeKit (czujnik temperatury i wilgotności), Matter, router brzegowy Thread Apple | centrum Apple Home |
| Lodówka LG | w puli DHCP | — (tylko chmura LG) | integracja przez chmurę LG |
| Pralka i suszarka Samsung | `.21` (`pralka.home`), `.22` (`suszarka.home`), rezerwacje od 16.11 | lokalnie OCF (CoAP po DTLS) | w HA przez LocalThings ([HOM-264](https://linear.app/pawel-linkshell-homelab/issue/HOM-264)) |
| Zmywarka i piekarnik Electrolux | w puli DHCP | — (tylko chmura producenta) | zmywarka ([HOM-333](https://linear.app/pawel-linkshell-homelab/issue/HOM-333)) i piekarnik ([HOM-334](https://linear.app/pawel-linkshell-homelab/issue/HOM-334)) w HA przez Electrolux Status |
| Wizjer EZVIZ DP2C | chmura EZVIZ | — | tylko podgląd na Homepage; kamera w HA wycofana ([HOM-1422](https://linear.app/pawel-linkshell-homelab/issue/HOM-1422)) |

Adresy z puli DHCP mogą się zmieniać i to nie przeszkadza: Home Assistant znajduje huby po nazwie w sieci lokalnej (mDNS), nie po adresie. Hub M3 ma adres `.62` spoza puli (w mapie adresów).

Kontrolery Matter (stan po przeglądzie aplikacji, 15.11): **Apple Home jest jedynym zewnętrznym kontrolerem.** Wcześniejsze hipotezy o nieznanych kontrolerach B–D odpadły:

| Kontroler | Urządzenia u niego | Kto to |
|---|---|---|
| A | Hue, DIRIGERA, HomePod | **Apple Home** („White home”; mostki: „Hall Hub M3”, „Hall Hue Bridge Pro”, „Kitchen IKEA Hub”) |
| B | Hue, DIRIGERA | **systemowy fabric iOS**, który iPhone tworzy przy parowaniu akcesoriów Matter (Ogólne → Akcesoria Matter); nie jest to obcy system |
| C | hub M3, SmartGateway | **własne aplikacje producentów:** Aqara Home dla M3, Smart Life dla SmartGateway; w iOS „Aqara Hub” stoi bez domu Apple (ten sam mechanizm) |
| D | most Matter M3 i 3 urządzenia Thread w sieci Aqara | **Aqara Home** (M3 jest kontrolerem Matter dla własnych urządzeń Thread: 2× Motion and Light Sensor P2 i Door Lock) |

Alexa, Google i SmartThings nie są połączone z żadnym hubem (sprawdzone w Hue, Aqara i Smart Life). Do sprawdzenia zostało tylko IKEA Home → Integracje → „Produkty Zigbee — Połączenie z systemami Matter”.

Urządzenia Matter mogą mieć co najmniej 5 kontrolerów naraz, więc dodanie Home Assistanta nikomu niczego nie odbiera.

**Trzy osobne sieci Thread, nie cztery** (HA widzi je w Ustawienia → Thread, 15.11; aplikacja IKEA pokazuje to samo 16.11) i **cztery sieci Zigbee** (Hue, Aqara, IKEA, SmartGateway; kanały w sekcji „Etap 5”):

- **MyHome1622209271:** DIRIGERA i HomePod mini „Kitchen” (dwa routery brzegowe). Sieć IKEA i sieć Apple to jedna sieć.
- **AqaraHome-7d25:** Aqara M3.
- **TMSthread_9c6f:** OpenThread na SmartGateway.

To nie jest błąd: każdy hub trzyma swoje urządzenia. Sieci nie pomagają sobie nawzajem, a cztery sieci Zigbee na 2,4 GHz obok Wi-Fi mogą sobie przeszkadzać. Decyzje o kanałach i o łączeniu sieci Thread: sekcja „Etap 5: kanały radiowe i sieci Thread”.

**Czy Zigbee to był dobry wybór?** Tak. Zigbee jest lokalne, oszczędza baterie czujników i ma najwięcej tanich urządzeń. Nic nie trzeba wymieniać. Nowe urządzenia warto kupować z Matter (po Thread albo z hubem, który mostkuje je do Matter), bo wtedy od razu trafiają do Apple Home i do Home Assistanta.

### Etap 5: kanały radiowe i sieci Thread

Stan 16.11.2026 ([HOM-266](https://linear.app/pawel-linkshell-homelab/issue/HOM-266)), dane ze zrzutów aplikacji od właściciela. Wi-Fi 2,4 GHz, Zigbee i Thread dzielą to samo pasmo. Nasza sieć Wi-Fi `pajaczek` (router ASUS) stoi na **kanale 1, 20 MHz**, czyli 2401–2423 MHz. To zasłania kanały Zigbee/Thread **11–14**. Sąsiedzi są słabi (−75…−95 dBm) i siedzą na kanałach Wi-Fi 4, 7–9 i 11.

| Sieć | Zigbee teraz | Thread teraz | Decyzja |
|---|---|---|---|
| Hue Bridge Pro | 25 ✅ | — | zostaje |
| Aqara M3 | 15 ✅ | 11 ✅ od 17.11 (AqaraHome-7d25, 3 urządzenia: 2× czujnik P2, zamek) | Zigbee i Thread zostają |
| SmartGateway | 11 ✅ od 17.11 | osobna sieć TMSthread_9c6f, kanał nieznany; urządzenia huba to Zigbee i IR, więc najpewniej pusta | **Zigbee zostaje na 11** (decyzja 19.11, było 11 → 20); sieć Thread zostaje, nie łączymy |
| IKEA DIRIGERA | nieznany (aplikacja nie pokazuje) | wspólna z Apple: MyHome1622209271, kanał nieznany | zostaje, nic nie zmieniamy |
| HomePod mini | — | MyHome1622209271 (sieć Apple) | zostaje; to docelowa wspólna sieć Thread |

**Decyzja 19.11.2026: Wi-Fi 2,4 GHz zostaje na kanale 6, kanały Zigbee się nie zmieniają: 11 (SmartGateway), 15 (Aqara), 25 (Hue).** Plan z 16.11 (Wi-Fi na kanale 1, SmartGateway 11 → 20) jest nieaktualny. Wi-Fi przeszło 17.11 na kanał 6 ([HOM-334](https://linear.app/pawel-linkshell-homelab/issue/HOM-334)). Kanał 6 to 2427–2447 MHz i zasłania Zigbee/Thread 16–19. Wszystkie nasze kanały 802.15.4 leżą poza nim: Zigbee 11, 15 i 25 oraz Aqara Thread 11, którego nie da się zmienić. Kanał 20 byłby gorszy, bo nakłada się na sąsiadów na kanałach Wi-Fi 7–9. Powrót Wi-Fi na kanał 1 zasłoniłby znowu 11–14, czyli SmartGateway i Aqara Thread. **Nie zmieniać kanału Wi-Fi 2,4 GHz z 6** bez nowego planu kanałów. DIRIGERA sama wybiera kanał, a aplikacja IKEA go nie pokazuje ani nie pozwala zmienić. Nie ruszamy jej; jeśli urządzenia IKEA zaczną gubić połączenie, wrócimy do tematu.

#### Dlaczego tak

- **SmartGateway Zigbee 11 zostaje** (19.11). Przy Wi-Fi na kanale 6 kanał 11 jest wolny, więc zmiana nic nie daje, a niesie ryzyko: urządzenia na baterie mogą przegapić ogłoszenie nowego kanału i trzeba je budzić albo parować od nowa, a to psuje automatyzacje Tuya. Zmiana kanału w aplikacji (Smart Life → hub → „Modyfikuj”) zostaje w zapasie, gdyby Wi-Fi kiedyś musiało wrócić na kanał 1.
- **Aqara Zigbee 15 zostaje.** Kanał jest dobry. Aplikacja Aqara nie ma zmiany kanału (tylko przez zgłoszenie do pomocy technicznej Aqara), a użytkownicy forum piszą, że po zmianie trzeba parować urządzenia od nowa. Przy ~300 scenach to zakazane (zasada HOM-11).
- **Aqara Thread 11 zostaje.** Przy Wi-Fi na kanale 1 był to zły kanał, przy kanale 6 jest wolny. Zmiany nie da się zrobić w aplikacji; zmiana przez pomoc techniczną Aqara grozi ponownym parowaniem czujników P2 i zamka, a sceny Aqara z nich korzystają. Wracamy do tematu tylko, gdy te urządzenia zaczną gubić połączenie.
- **Nie łączymy M3 z siecią Apple.** Aqara nie daje opcji „dołącz do innej sieci Thread” po pierwszej konfiguracji. Dane sieci Apple M3 pobiera z pęku kluczy iOS tylko przy dodawaniu huba. Jedyne opisane sposoby to usunąć hub i dodać go od nowa (wszystkie sceny i urządzenia M3 do odtworzenia) albo przenosić urządzenia ręcznie. Recenzja z kwietnia 2026 r. (firmware 4.2.18) opisuje, że M3 nie dołączył do sieci HomePoda i trzeba było go konfigurować od nowa. Thread 1.4 w M3 nie jest potwierdzony przez Aqarę (tylko pojedyncze relacje z forum). Ryzyko dla Apple Home jest realne, a korzyść (3 urządzenia w jednej siatce) mała.
- **Nie łączymy SmartGateway z siecią Apple.** Smart Life nie ma takiej opcji, a urządzenia huba to Zigbee i IR, więc sieć TMSthread jest najpewniej pusta i połączenie nic nie da. Pusta sieć Thread prawie nie przeszkadza.
- **Sieć Apple zostaje, jak jest.** HomePod sam wybiera kanał i nie da się go zmienić. DIRIGERA już w niej jest.
- **Preferowana sieć Thread w HA: MyHome1622209271.** Ustawienie jej w HA nic nie zmienia po stronie Apple (aplikacja HA na iPhonie kopiuje dane sieci z pęku kluczy do HA). Dzięki temu nowe urządzenia Thread dodawane przez HA trafią do sieci Apple i nie powstanie czwarta sieć. Dane sieci (klucz) zostają w HA i w iOS; nigdzie ich nie wklejamy.
- **Nowe urządzenia Thread** dodawać przez Apple Home albo HA (sieć MyHome), nie przez aplikację Aqara ani Smart Life.
- **Hue Bridge Pro** ma adres `.127` z puli DHCP. Rezerwacja nie jest potrzebna: integracja Hue w HA znajduje mostek przez mDNS i sama poprawia adres, gdy się zmieni.

#### Kroki dla właściciela: etap 5 (od najmniej ryzykownych)

Pełne kroki są w komentarzu „Dla właściciela” w [HOM-266](https://linear.app/pawel-linkshell-homelab/issue/HOM-266). Kolejność:

1. **HA: preferowana sieć Thread = MyHome1622209271** (bez ryzyka; Apple Home niczego nie widzi). **Zrobione 19.11:** dane sieci zaimportowane z iPhone'a, MyHome w „Moja sieć” z 2 routerami granicznymi (DIRIGERA, HomePod Kitchen).
2. ~~SmartGateway: kanał Zigbee 11 → 20~~ **odwołane 19.11**: Wi-Fi zostaje na kanale 6, kanał 11 jest wolny.
3. **Aqara Thread:** nic nie robić. Wrócić do tematu tylko, gdy czujniki P2 albo zamek będą gubić połączenie.

### Zasada podziału pracy

| Gdzie | Co tam jest | Dlaczego |
|---|---|---|
| **Aplikacja i hub producenta** (Aqara, Hue, IKEA) | parowanie urządzeń, aktualizacje firmware, sceny i automatyzacje w obrębie jednego systemu | działają lokalnie na hubie, nawet gdy Lenovo z Home Assistantem leży |
| **Home Assistant** | jeden obraz całego domu: pomieszczenia, panel z kafelkami, historia czujników, powiadomienia, automatyzacje **między** systemami (np. czujnik Aqara włącza światło Hue, koniec zmywania wysyła powiadomienie) | jedyne miejsce, które widzi wszystkie systemy naraz |
| **Apple Home** | Siri, sterowanie z iPhone'a i zegarka, dostęp poza domem przez HomePoda | wygoda; sceny dla domowników |

Reguła na konflikty: jedno urządzenie, jeden „właściciel” automatyzacji. Jeśli światło steruje scena Aqara, HA go nie automatyzuje, tylko pokazuje. Nowe automatyzacje między systemami powstają w HA.

### Każdy system: jak do Home Assistanta i czy zostaje

| System | Droga do HA | Lokalnie? | Hub | Uwagi |
|---|---|---|---|---|
| **Philips Hue** (Bridge Pro) | wbudowana integracja **Philips Hue** (HA wykrył mostek; zatwierdzenie przyciskiem na mostku). **Zrobione 15.11: 45 urządzeń.** W ustawieniach mostka nie ma pozycji Matter; połączenia z Apple Home, Alexą i Google są w aplikacji Hue: Ustawienia → Inteligentny dom | tak | **zostaje** | pełne wsparcie: światła, sceny Hue, czujniki ruchu, przyciski jako wyzwalacze. Lepsza niż Matter (więcej funkcji) |
| **Aqara** (M3, 100+ urządzeń) | **Matter** z mostu M3 jako dodatkowy kontroler ([analiza HOM-11](#aqara-home-assistant), pilot [HOM-258](https://linear.app/pawel-linkshell-homelab/issue/HOM-258)) | tak | **zostaje** | sceny Aqara nietknięte. Firmware 4.5.90 spełnia wymóg (≥ 4.3.4). M3 jest w Apple Home przez HomeKit, a Matter to osobna droga, więc dodanie HA nie rusza Apple Home |
| **IKEA** (DIRIGERA, kuchnia) | **Matter**: w IKEA Home „most Matter”, kod parowania, w HA „Dodaj urządzenie → Matter” | tak | **zostaje** | urządzenia Thread za DIRIGERĄ mogą się nie pokazać (zgłoszenie z 2025 r.), Zigbee się pokazują. Przenoszenie kuchni na inny hub nic nie daje |
| **Hub z AliExpressu** (SmartGateway = „Matter ZigBee Hub HALL” w aplikacji **Smart Life**) | **Tuya** (wbudowana integracja jest chmurowa, lokalnie wymaga dodatku społeczności; wybór w etapie 2): potrzebna, bo Matter w Smart Life nie obejmuje urządzeń Zigbee ani IR | chmura | **zostaje** | urządzenia Tuya **działają**: pilot IR TV (zasilany z USB telewizora, offline przy wyłączonym TV: tak ma być), 2 wentylatory sufitowe (w aplikacji „Hue Tento”; steruje nimi włącznik Aqara „Light Switch Point Living Room” przez automatyzacje w chmurze) i naciskacze przycisków przy oczyszczaczu Sharp KC-D50EU-W. Po migracji powiązanie włącznik Aqara → wentylator ma działać w HA lokalnie. Kanał Zigbee 11 zostaje, bo Wi-Fi jest na kanale 6 ([HOM-266](https://linear.app/pawel-linkshell-homelab/issue/HOM-266)) |
| **Apple Home** (HomePod mini) | nic nie przenosimy; integracja **HomeKit Bridge** wystawia do Apple Home urządzenia Aqara z HA (most „HA Aqara”, decyzja 16.11, [HOM-289](#aqara-w-apple-home-przez-home-assistanta-hom-289)); Hue i DIRIGERA zostają natywnie; później ewentualnie inne encje (np. stan pralki, lodówki) | tak | **zostaje** | HomePod to też router brzegowy Thread i dostęp do domu poza domem. Do Apple Home wystawiać tylko to, czego tam jeszcze nie ma, inaczej pojawią się duplikaty |
| **EZVIZ** (wizjer) | obraz tylko na Homepage, bez HA ([HOM-1422](https://linear.app/pawel-linkshell-homelab/issue/HOM-1422)); opcjonalnie wbudowana integracja **EZVIZ** dla zdarzenia „dzwonek” | chmura | — | zdarzenie dzwonka w HA = powiadomienie z obrazem z kamery |
| **LG** (lodówka) | wbudowana integracja **LG ThinQ** (od HA 2024.11), osobisty token z `connect-pat.lgthinq.com`. Przeniesione do [HOM-288](https://linear.app/pawel-linkshell-homelab/issue/HOM-288) | chmura (powiadomienia push) | brak huba | drzwi otwarte, temperatury, tryby |
| **Samsung** (pralka, suszarka) | dodatek z HACS **LocalThings** (lokalnie, po adresie IP); wbudowana integracja SmartThings odpada (płatna od 15.12.2026) | sieć domowa | brak huba | stan, postęp, czas do końca, drzwi; powiadomienia o końcu prania i suszenia (16.11) |
| **Electrolux** (zmywarka, piekarnik) | dodatek społeczności z HACS „Electrolux Status” (albaintor), **zmywarka dodana 16.11, piekarnik 17.11** | chmura | brak huba | nieoficjalny, zakres zależy od modelu. Na start tylko odczyt: stan, czas do końca, powiadomienie o końcu |

#### SmartThings: decyzja przed 15 grudnia 2026

Samsung ogłosił (4.11.2026), że po **15 grudnia 2026** obecna integracja przestaje działać, a nowa wymaga płatnego planu deweloperskiego. Dokumentacja HA podaje „Personal Plan” za 4,99 USD miesięcznie. Plany są dostępne tylko w części krajów; czy w Polsce i za ile, trzeba sprawdzić w aplikacji SmartThings. Wydanie HA z 2 grudnia przestaje pozwalać na konfigurację starej integracji.

| Wariant | Koszt | Co daje |
|---|---|---|
| **1. Gniazdka z pomiarem mocy** (Aqara, już są w domu) pod pralką i suszarką | 0 zł | HA wykrywa koniec prania po spadku poboru mocy i wysyła powiadomienie. Bez zdalnego startu i bez programu |
| 2. Płatny plan Samsunga + integracja SmartThings | ok. 5 USD/mies. | stan, program, postęp, czas do końca |
| 3. Bez integracji | 0 zł | powiadomienia tylko z aplikacji SmartThings |

Pierwotna rekomendacja to wariant 1. Okazało się jednak, że pralka i suszarka są na jednym gniazdku, więc z pomiaru mocy nie da się rozróżnić, które urządzenie skończyło.

**Decyzja (16.11.2026): żaden z trzech wariantów, tylko LocalThings.** Dodatek z HACS rozmawia z pralką i suszarką bezpośrednio w sieci domowej, bez konta i bez chmury Samsunga, za 0 zł. Daje więcej niż wariant 1 (program, czas do końca, drzwi). Płatny plan Samsunga nie jest potrzebny; integrację SmartThings w HA można usunąć, gdy przestanie działać.

### Plan etapami

| Etap | Co | Kto | Czas | Zadanie |
|---|---|---|---|---|
| 0 | Ten przegląd; poprawka mapy adresów (hub M3 na `.62`) | agent | — | [HOM-261](https://linear.app/pawel-linkshell-homelab/issue/HOM-261) |
| 1 | **Szybkie i bez ryzyka:** Hue (**zrobione 15.11**, 45 urządzeń), integracja Matter w HA (**zrobione 15.11**, Matter Server), LG ThinQ (przeniesione do [HOM-288](https://linear.app/pawel-linkshell-homelab/issue/HOM-288)) | właściciel | — | [HOM-262](https://linear.app/pawel-linkshell-homelab/issue/HOM-262) |
| 2 | **Matter z hubów:** Aqara M3 (pilot HOM-258, **zrobione 15.11**), DIRIGERA (**zrobione 16.11**), SmartGateway (urządzenia Tuya przez integrację Tuya, **zrobione 16.11**); po każdym sprawdzony Apple Home i aplikacja producenta. Wynik: sekcja „Wynik etapu 2: DIRIGERA i Tuya” | właściciel, ok. 15 min na hub | zrobione | [HOM-258](https://linear.app/pawel-linkshell-homelab/issue/HOM-258), [HOM-263](https://linear.app/pawel-linkshell-homelab/issue/HOM-263) |
| 3 | **AGD:** pralka i suszarka Samsung lokalnie przez LocalThings (**zrobione 16.11**, bez planu SmartThings), zmywarka (**zrobione 16.11**) i piekarnik (**zrobione 17.11**) Electrolux przez Electrolux Status | właściciel + agent | zrobione | [HOM-264](https://linear.app/pawel-linkshell-homelab/issue/HOM-264) |
| 4 | **HA jako mózg domu:** pomieszczenia (te same nazwy co w Aqara), panel „Dom” z kafelkami per pomieszczenie, powiadomienia (pranie, zmywarka, drzwi lodówki, dzwonek), pierwsze automatyzacje między systemami, opcjonalnie HomeKit Bridge. **19.11:** obszary i panel przygotowane, automatyzacja ściemniaczy Hue i decyzja o HomeKit Bridge spisane (sekcja „Wynik etapu 4”) | agent + właściciel | — | [HOM-265](https://linear.app/pawel-linkshell-homelab/issue/HOM-265); łączy się z panelem „Dom” dla rodziny ([HOM-245](https://linear.app/pawel-linkshell-homelab/issue/HOM-245)) |
| 5 | **Porządki (zrobione 19.11):** kanały spisane 16.11; Wi-Fi zostaje na kanale 6, kanały Zigbee bez zmian (SmartGateway 11), preferowana sieć Thread w HA = MyHome; sieci Thread nie łączymy (sekcja „Etap 5”) | właściciel + agent | — | [HOM-266](https://linear.app/pawel-linkshell-homelab/issue/HOM-266) |

Agent zmienia HA tylko przez bramkę `ha-admin` i tylko operacjami z jej listy ([HOM-354](https://linear.app/pawel-linkshell-homelab/issue/HOM-354), obszary i panel „Dom” od [HOM-265](https://linear.app/pawel-linkshell-homelab/issue/HOM-265)). Każde poszerzenie tej listy to decyzja właściciela (scalenie PR). Automatyzacje wkleja właściciel.

### Ryzyka

| Ryzyko | Skutek | Jak ograniczyć |
|---|---|---|
| Dodanie HA jako kontrolera Matter odpina urządzenie od Apple Home | Siri i automatyzacje Apple przestają działać | Matter pozwala na kilku kontrolerów; po każdym hubie sprawdzić Apple Home; cofnięcie: usunąć HA z listy „ekosystemów” w aplikacji huba |
| Most Matter pokazuje mniej niż aplikacja (bateria, zdarzenia przycisków, FP2) | HA widzi część urządzeń | lista braków z pilota; braki zostają w aplikacji producenta albo idą przez integrację chmurową tylko do odczytu |
| Dwie automatyki sterują jednym urządzeniem | światła „walczą” | reguła „jeden właściciel automatyzacji” (wyżej) |
| Integracje chmurowe (LG, Electrolux) bez internetu | brak stanu AGD | to tylko powiadomienia; nic krytycznego nie zależy od chmury |
| Dodatek Electrolux jest nieoficjalny | może przestać działać po zmianie API | tylko odczyt; zapas: gniazdko z pomiarem mocy |
| Zmiana kanału Zigbee SmartGateway | urządzenia na baterie zostają offline | zrzut listy przed zmianą; budzenie przyciskiem; w ostateczności ponowne parowanie w Smart Life; cofnięcie: kanał z powrotem na 11 |
| Łączenie sieci Thread Aqara z siecią Apple | ponowna konfiguracja M3, utrata scen, rozłączone urządzenia w Apple Home | nie łączymy (decyzja etapu 5) |
| Lenovo (HA) leży | brak panelu i automatyzacji między systemami | sceny w hubach i Apple Home działają dalej; HA w nocnym `vzdump` |

### Kroki dla właściciela: etap 1 (Hue i Matter wykonane 15.11, LG w HOM-288)

0. **Sprawdzić kontrolery Matter** (2 min, do tabeli wyżej): w aplikacji Hue: Ustawienia → Inteligentny dom (połączenia z Apple Home, Alexą i Google; w Ustawienia → Hue Bridges → [mostek] nie ma pozycji Matter); w IKEA Home: Integracje → „Produkty Zigbee — Połączenie z systemami Matter”; w Aqara Home: Hub M3 → Ekosystemy Matter innych firm. Zapisać nazwy połączonych ekosystemów. Hub z AliExpressu jest w aplikacji Smart Life.
1. **Hue:** HA → Ustawienia → Urządzenia i usługi. Na górze „Wykryto: Philips Hue” → Skonfiguruj → nacisnąć przycisk na mostku → przypisać urządzenia do pomieszczeń.
2. **Matter:** HA → Ustawienia → Urządzenia i usługi → Dodaj integrację → **Matter** → zgodzić się na instalację Matter Server.
3. **LG ThinQ** (przeniesione do [HOM-288](https://linear.app/pawel-linkshell-homelab/issue/HOM-288)): w przeglądarce `https://connect-pat.lgthinq.com` → zalogować się kontem LG → utworzyć token (wszystkie uprawnienia odczytu i sterowania lodówką). HA → Dodaj integrację → **LG ThinQ** → wkleić token. Token nie trafia do repo ani na czat.

Etap 2 (Aqara) opisuje [pilot HOM-258](#aqara-home-assistant); DIRIGERA tak samo: kod parowania Matter z aplikacji IKEA, w aplikacji Home Assistant na iPhonie „Dodaj urządzenie → Matter”. Urządzenia SmartGateway idą przez integrację Tuya (Matter w Smart Life nie obejmuje Zigbee ani IR).

### Wynik etapu 2: DIRIGERA i Tuya (HOM-263, 16.11.2026)

Właściciel dodał 16.11 hub IKEA DIRIGERA do Home Assistanta przez Matter i konto Smart Life (SmartGateway) przez wbudowaną integrację Tuya. IKEA Home smart, aplikacja Dom (urządzenia IKEA) i Smart Life działają po zmianie jak przedtem.

| Sprawdzenie | Wynik |
|---|---|
| Fabric HA `523FC0F81E11FC07` na DIRIGERZE `.251` (mDNS, 16.11) | **jest** (węzeł 2; na M3 `.62` węzeł 1). DIRIGERA ma teraz trzech kontrolerów: Apple Home `5ECD28FFAF1A960F`, systemowy iOS `5142C51E5CEFF72F` i HA |
| SmartGateway `.240` w Matter | nadal tylko Smart Life (`AADC8211D3FF1B01`); tak ma być, bo HA bierze jego urządzenia z chmury Tuya, nie przez Matter |
| Urządzenia w HA → Matter | 84 → **106** (+22), 717 encji |
| IKEA według inwentarza ([HOM-267](https://linear.app/pawel-linkshell-homelab/issue/HOM-267)) | 23 wpisy, ale to hub i 21 urządzeń: czujnik ruchu VALLHORN jest w eksporcie DIRIGERY dwa razy (czujnik ruchu i czujnik światła, ten sam numer seryjny). W HA → Matter jest **komplet** (sprawdzone 25.11, [HOM-483](https://linear.app/pawel-linkshell-homelab/issue/HOM-483)): most DIRIGERA i 21 urządzeń, numery seryjne zgodne z inwentarzem, wszystkie włączone i w obszarze Kitchen. Nic nie brakuje |
| Tuya w HA (16.11, dane od właściciela) | 54 urządzenia = 42 wyłączone duchy Aqara + 12 włączonych (w inwentarzu 11 prawdziwych urządzeń; dodatkowy wpis to scena „Tap-to-Run”). Encje mają: hub „Matter ZigBee Hub HALL” (1), 3 naciskacze „Sharp” (po 1 encji: oczyszczanie i nawilżanie auto, tylko oczyszczanie, wyłącz) i scena „włącz światło Pro” (Tuya Scene). **Bez encji** (nie są wystawiane): pilot IR Pro i Remote Controller IR+RF w salonie, wentylator „Hue Tento Color Right Liv” (Fan Light), „Light ON/OFF/Fan OFF Left” oraz „Speed 1/2, 3/4, 5/6 – Left Fan”: to znany limit, że integracja Tuya nie wystawia pilotów IR i urządzeń uczonych przez IR. Obejście: sceny „Tap-to-Run” w Smart Life pojawiają się w HA jako encje Tuya Scene |

#### Porównanie HA z inwentarzem (HOM-483, 25.11.2026)

Agent odczytał rejestr urządzeń HA przez bramkę `ha-admin` ([HOM-354](https://linear.app/pawel-linkshell-homelab/issue/HOM-354)) i zestawił go z eksportami inwentarza z 14–15.11.

| System | Inwentarz | HA | Różnice |
|---|---|---|---|
| IKEA (DIRIGERA, Matter) | 21 urządzeń + hub (23 wpisy, VALLHORN liczony dwa razy) | most „DIRIGERA” + 21 urządzeń: 8 zasilaczy TRADFRI (6 × 10 W, 2 × 30 W), 8 ściemniaczy RODRET, 4 czujniki drzwi PARASOLL, czujnik ruchu VALLHORN | **brak**; numery seryjne i nazwy zgodne, wszystkie włączone |
| IKEA poza DIRIGERĄ | — | „IKEA Tradfri Working Room” przez most **Hue** (integracja Hue) | nie jest błędem: ta żarówka jest sparowana z Hue Bridge, więc liczy się w Hue, nie w DIRIGERZE |
| Tuya (SmartGateway, chmura) | 53 wpisy = 11 urządzeń + 42 duchy Aqara | 54 urządzenia = 11 urządzeń + scena „włącz światło Pro” (Tap-to-Run) + 42 duchy Aqara | tylko scena (w HA jako urządzenie typu usługa); 11 urządzeń zgodnych z nazwami z inwentarza |
| Duchy Aqara pod Tuya | 36 × Wall Outlet H2 EU, 2 × Light Switch H2, 2 × Wireless Remote Switch, 2 × Temp/Humidity Sensor | te same 42 urządzenia, **wszystkie wyłączone** (całe urządzenie, `disabled_by: user`) | brak; nie trafią do mostka „HA Aqara” ani do Apple Home |

Encje mają tylko 4 z 11 urządzeń Tuya (hub, 3 naciskacze Sharp) i scena; piloty IR i wentylatory uczone przez IR nie mają encji (limit integracji Tuya, opisany wyżej). Porównanie powtórzyć po porządkach Tuya ([HOM-266](https://linear.app/pawel-linkshell-homelab/issue/HOM-266)) i po każdym nowym urządzeniu IKEA lub Tuya.

**Uwaga: duchy Aqara pod Tuya.** Konto Smart Life ma 53 wpisy: 11 prawdziwych urządzeń Tuya i 42 stare wpisy urządzeń Aqara (głównie Wall Outlet H2 EU, do tego Wireless Remote Switch, Light Switch H2 EU i czujniki temperatury i wilgotności; wszystkie offline), kiedyś sparowanych z SmartGateway. Aplikacja Smart Life ich nie pokazuje („Urządzenie zostało usunięte”), ale chmura Tuya je wciąż zwraca, a integracja Tuya w HA kopiuje całe konto. HA pozwala je tylko **wyłączyć**, nie usunąć, więc właściciel wyłączył te encje zbiorczo (HA → Encje → filtr integracji Tuya); 25.11 rejestr HA pokazuje wszystkie 42 urządzenia jako wyłączone przez użytkownika (całe urządzenie, nie tylko encje, [HOM-483](https://linear.app/pawel-linkshell-homelab/issue/HOM-483)). Wpisy zostaną w HA jako wyłączone, dopóki chmura Tuya je zwraca. Po usunięciu duchów w chmurze (porządki Tuya w [HOM-266](https://linear.app/pawel-linkshell-homelab/issue/HOM-266)) można je usunąć w HA.

**Uwaga: mostek HomeKit „HA Aqara”.** Lista encji mostka powstaje z szablonu po `integration_entities('matter')` ([HOM-289](#aqara-w-apple-home-przez-home-assistanta-hom-289)). Od 16.11 w Matter są też encje IKEA, więc szablon bierze tylko urządzenia, których producent to Aqara ([HOM-325](https://linear.app/pawel-linkshell-homelab/issue/HOM-325)); inaczej IKEA pojawiłaby się w Apple Home dwa razy: natywnie i przez mostek. Kopie Aqara pod Tuya muszą zostać wyłączone z tego samego powodu.

### Wynik etapu 3: pralka, suszarka i zmywarka (HOM-264, 16.11.2026)

Właściciel zarezerwował na routerze adresy `192.168.51.21` (pralka, `pralka.home`) i `192.168.51.22` (suszarka, `suszarka.home`), pobrał w HACS dodatek **LocalThings** 0.39.0 i dodał oba urządzenia po adresie IP („Ustawienia → Urządzenia i usługi → Dodaj integrację → LocalThings”). Automatyczny certyfikat zadziałał, klucz nie był potrzebny.

| Urządzenie | Model w HA | Encje | Najważniejsze |
|---|---|---|---|
| Pralka (obszar Hall) | `DA_WM_TP2_20_COMMON` | 44 | `sensor.hall_samsung_washer_da_wm_tp2_20_common_postep`, `…_stan_urzadzenia`, `…_czas_zakonczenia`, `binary_sensor.…_pracuje` |
| Suszarka | `DA_WM_TP2_20_COMMON` | 28 | `sensor.samsung_dryer_da_wm_tp2_20_common_postep`, `…_stan_urzadzenia`, `binary_sensor.…_bez_zagniecen_aktywne` |

Warunki działania:

- Na pralce i suszarce musi być włączone „Zdalne sterowanie” (Remote Control); po zaniku prądu wyłącza się samo.
- Pralki i suszarki nie wolno usuwać z aplikacji SmartThings: po usunięciu odłączają się od Wi-Fi.
- Zmiana adresu: LocalThings śledzi urządzenie po DHCP, ale adresy są zarezerwowane, więc nie powinny się zmieniać.

**Automatyzacje** (HA → Automatyzacje, wklejone przez „Edytuj w YAML”, test 16.11: oba powiadomienia doszły). Wyzwalacze: „Postęp” zmienia się na „Zakończono” albo „Stan urządzenia” przechodzi z „Aktywne” na „Bezczynny” na 1 minutę; suszarka także po włączeniu trybu „Bez zagnieceń”. Warunek blokuje drugie powiadomienie przez 30 minut, a `not_from` chroni przed fałszywym powiadomieniem po restarcie HA. Suszarka różni się tylko nazwą, encjami (`samsung_dryer_…`) i dodatkowym wyzwalaczem:

```yaml
alias: Pranie skończone
description: Powiadomienie na iPhone'a, gdy pralka skończy (LocalThings, HOM-264)
mode: single
max_exceeded: silent
triggers:
  - trigger: state
    entity_id: sensor.hall_samsung_washer_da_wm_tp2_20_common_postep
    to: finish
    not_from: [unavailable, unknown]
  - trigger: state
    entity_id: sensor.hall_samsung_washer_da_wm_tp2_20_common_stan_urzadzenia
    from: active
    to: idle
    for: "00:01:00"
conditions:
  - condition: template
    value_template: >-
      {{ this.attributes.last_triggered is none or
         (now() - this.attributes.last_triggered).total_seconds() > 1800 }}
actions:
  - action: notify.mobile_app_iphonejan
    data:
      title: Pranie skończone
      message: Pralka skończyła, można wyjąć pranie.
      data:
        push:
          interruption-level: time-sensitive
```

Dodatkowy wyzwalacz suszarki:

```yaml
  - trigger: state
    entity_id: binary_sensor.samsung_dryer_da_wm_tp2_20_common_bez_zagniecen_aktywne
    from: "off"
    to: "on"
```

#### Zmywarka Electrolux (HOM-333)

Właściciel pobrał w HACS **Electrolux Status** 2.3.6 („Homeassistant Electrolux Status”) i zalogował się kontem z aplikacji My Electrolux, kod kraju `pl`. Integracja widziała wtedy jedno urządzenie: zmywarkę ComfortLift (obszar Kitchen, 31 encji, prefiks `electrolux_zmywarka_`). Piekarnik doszedł 17.11 (sekcja niżej).

| Encja | W trakcie programu | Po programie / w spoczynku |
|---|---|---|
| `sensor.electrolux_zmywarka_cyclephase` | np. `Mainwash` | `Unavailable` |
| `sensor.electrolux_zmywarka_timetoend` | minuty do końca, np. `28.0` | `unknown` |
| `sensor.electrolux_zmywarka_connectivitystate` | `Connected` | `Disconnected` (zmywarka śpi) |
| `sensor.electrolux_zmywarka_totalcyclecounter` | bez zmian | +1 po każdym programie |
| `select.electrolux_zmywarka_userselections_programuid` | wybrany program, np. `Quick30` | ostatni program |

Integracja nie ma stanu „koniec programu”, a faza cyklu znika, gdy zmywarka przechodzi w tryb offline. Dlatego automatyzacja reaguje na wzrost licznika cykli: w trakcie mycia licznik stoi, a rośnie po zakończeniu. Test 16.11 (program Quick30): powiadomienie przyszło po końcu programu.

```yaml
alias: Zmywanie skończone
description: Powiadomienie na iPhone'a, gdy zmywarka skończy (Electrolux Status, HOM-264)
mode: single
max_exceeded: silent
triggers:
  - trigger: state
    entity_id: sensor.electrolux_zmywarka_totalcyclecounter
    not_from: [unavailable, unknown]
    not_to: [unavailable, unknown]
conditions:
  - condition: template
    value_template: >-
      {{ trigger.to_state.state | int(0) > trigger.from_state.state | int(0) }}
  - condition: template
    value_template: >-
      {{ this.attributes.last_triggered is none or
         (now() - this.attributes.last_triggered).total_seconds() > 1800 }}
actions:
  - action: notify.mobile_app_iphonejan
    data:
      title: Zmywanie skończone
      message: Zmywarka skończyła, można wyjąć naczynia.
      data:
        push:
          interruption-level: time-sensitive
```

Integracja działa przez chmurę Electrolux: bez internetu albo po zmianie API producenta powiadomienia nie przyjdą. Nic innego od niej nie zależy.

#### Piekarnik Electrolux (HOM-334)

Piekarnik EOA9S31CX (z kamerą i sondą) jest w aplikacji My Electrolux od 17.11 i w HA ma 32 encje z prefiksem `electrolux_piekarnik_`. Po ponownym dodaniu piekarnika w aplikacji HA pokazywał stary stan, dopóki właściciel nie przeładował integracji: wiersz konta (adres e-mail) przy Electrolux Status, „⋮ → Załaduj ponownie”. Wiersz urządzenia nie ma tej opcji.

| Encja | Co pokazuje |
|---|---|
| `sensor.electrolux_piekarnik_connectivitystate` | `Connected` / `Disconnected` |
| `sensor.electrolux_piekarnik_displaytemperaturec` | temperatura w komorze |
| `number.electrolux_piekarnik_targettemperaturec` | temperatura ustawiona |
| `sensor.electrolux_piekarnik_timetoend` | czas do końca pieczenia (gdy ustawiony) |
| `sensor.electrolux_piekarnik_foodprobeinsertionstate`, `…_displayfoodprobetemperaturec`, `number.…_targetfoodprobetemperaturec` | sonda: włożona, temperatura, cel |
| `select.electrolux_piekarnik_program`, `binary_sensor.…_doorstate`, `switch.…_cavitylight`, `sensor.…_remotecontrol` | program, drzwi, oświetlenie, zdalne sterowanie |

Zdalne uruchamianie z aplikacji działa tylko przy włączonym zdalnym sterowaniu na piekarniku (`remotecontrol` = `Enabled`). Automatyzacja tylko powiadamia, niczego nie włącza.

**Wi-Fi.** Piekarnik stoi w metalowej zabudowie i ma słaby sygnał (aplikacja pokazuje na zmianę „Dobry” i „Słaby”). Łączył się na chwilę i znikał. Właściciel zmienił 17.11 ustawienia sieci 2,4 GHz na routerze ASUS RT-AX89X (5 GHz bez zmian). Pomogło dopiero wyłączenie trybu **802.11ax / WiFi 6** i **OFDMA / 802.11ax MU-MIMO** ([HOM-335](https://linear.app/pawel-linkshell-homelab/issue/HOM-335)). Wcześniejsze wyłączenie „Pomocnika przesyłania” i stały kanał 6 same nie pomogły. Piekarnik najpewniej źle znosi Wi-Fi 6 na 2,4 GHz.

| Ustawienie (2,4 GHz) | Teraz |
|---|---|
| Profesjonalne → Pomocnik przesyłania | wyłączony (wcześniej włączony, próg -70 dBm) |
| Ogólne → kanał | 6 na stałe (wcześniej 1) |
| Ogólne → tryb 802.11ax / WiFi 6 | wyłączony |
| Profesjonalne → OFDMA / 802.11ax MU-MIMO | wyłączone |
| Profesjonalne → Wyraźne kształtowanie wiązki | wyłączone |

Bez zmian zostały: WPA2-Personal AES, PMF wyłączone, TWT wyłączone, szerokość 20 MHz, Smart Connect wyłączony. Od tej zmiany piekarnik trzyma połączenie, także przy słabym sygnale. Nie włączać z powrotem 802.11ax ani MU-MIMO na 2,4 GHz. Kanał 6 nie był potrzebny dla piekarnika, ale zostaje (decyzja 19.11, sekcja „Etap 5”): przy nim wszystkie kanały Zigbee i Thread w domu są wolne. Jeśli piekarnik znów zacznie się rozłączać, pomoże lepszy zasięg w kuchni (węzeł AiMesh albo punkt dostępowy).

Automatyzacja „Piekarnik” (zapisana przez właściciela 17.11) wysyła trzy powiadomienia: nagrzany (temperatura w komorze najwyżej 3°C poniżej ustawionej, cel co najmniej 50°C), koniec czasu pieczenia (`timetoend` spada do 0) i potrawa gotowa (sonda osiągnęła cel). Wyzwalacz szablonu działa tylko przy przejściu z fałszu na prawdę: jeśli warunek jest już spełniony przy zapisie, push nie przyjdzie, dopóki temperatura nie spadnie albo cel nie wzrośnie. Test 17.11 00:41: po podniesieniu celu do 200°C przyszło „Piekarnik nagrzany” przy 197°C.

```yaml
alias: Piekarnik
description: Nagrzany, koniec czasu pieczenia, sonda (Electrolux Status, HOM-264)
mode: queued
triggers:
  - trigger: template
    id: nagrzany
    value_template: >-
      {% set t = states('sensor.electrolux_piekarnik_displaytemperaturec') | float(0) %}
      {% set cel = states('number.electrolux_piekarnik_targettemperaturec') | float(0) %}
      {{ states('sensor.electrolux_piekarnik_connectivitystate') == 'Connected'
         and cel >= 50 and t >= cel - 3 }}
  - trigger: state
    id: koniec
    entity_id: sensor.electrolux_piekarnik_timetoend
  - trigger: template
    id: sonda
    value_template: >-
      {% set cel = states('number.electrolux_piekarnik_targetfoodprobetemperaturec') | float(0) %}
      {{ states('sensor.electrolux_piekarnik_foodprobeinsertionstate') not in ['Not Inserted', 'unknown', 'unavailable']
         and cel > 0
         and states('sensor.electrolux_piekarnik_displayfoodprobetemperaturec') | float(0) >= cel }}
conditions:
  - condition: template
    value_template: >-
      {{ trigger.id != 'koniec' or
         (trigger.from_state.state | float(0) > 0 and trigger.to_state.state | float(-1) == 0) }}
actions:
  - action: notify.mobile_app_iphonejan
    data:
      title: >-
        {{ {'nagrzany': 'Piekarnik nagrzany', 'koniec': 'Pieczenie skończone',
            'sonda': 'Potrawa gotowa'}[trigger.id] }}
      message: >-
        {% if trigger.id == 'nagrzany' %}Piekarnik ma {{ states('sensor.electrolux_piekarnik_displaytemperaturec') | int }}°C, można wkładać.
        {% elif trigger.id == 'koniec' %}Czas pieczenia minął.
        {% else %}Środek potrawy ma {{ states('sensor.electrolux_piekarnik_displayfoodprobetemperaturec') | int }}°C.{% endif %}
      data:
        push:
          interruption-level: time-sensitive
```

Koniec czasu pieczenia i sonda nie były jeszcze testowane na żywo.

**Alarm wizjera EZVIZ ([HOM-1421](https://linear.app/pawel-linkshell-homelab/issue/HOM-1421)):** Home Assistant czyta stan `sensor.hall_bialowieska_bateria` z integracji EZVIZ i wysyła push na telefon. Nie otwiera strumienia, więc nie budzi wizjera.

- „Wizjer EZVIZ offline”: encja jest `unavailable` ponad godzinę (wizjer offline albo nie działa integracja); drugi push po powrocie. Restart HA w trakcie przerwy zeruje licznik.
- „Wizjer EZVIZ słaba bateria”: poniżej 20%, jeden raz.

> Automatyzacje poniżej (pranie, suszenie, zmywanie, piekarnik, ściemniacze) zapisuje agent z `.ai/platform/engine/bramka/kod/automatyki/*.json` poleceniem `ha-admin automatyka <nazwa>` ([HOM-421](https://linear.app/pawel-linkshell-homelab/issue/HOM-421)); plik JSON w repozytorium jest źródłem, YAML w tym dokumencie to opis.

### Wynik etapu 4: pomieszczenia, panel „Dom” i pierwsza automatyzacja ([HOM-265](https://linear.app/pawel-linkshell-homelab/issue/HOM-265), 19.11.2026)

Agent zmienia HA przez bramkę `ha-admin` (port 8206, [README bramki](../../../platform/engine/bramka/kod/README.md#bramka-podglądu-dla-agentów)). HOM-265 dodaje do niej wąskie operacje: nowy obszar, obszar i nazwa urządzenia oraz zapis jednego panelu `dashboard-dom`. Automatyzacji agent nie zapisuje; YAML wkleja właściciel. Skrypt: `.ai/modules/homeassistant/kod/dom.py` (`plan`, `obszary --zapisz`, `panel --zapisz`).

#### Pomieszczenia

Obszary w HA mają te same nazwy co pokoje w Aqara („My Home Aqara”): Living room, Kitchen, Dining room, Hall, Working room, Bedroom, Bathroom, Balcony, a do tego nowy **Outdoor** (2 czujniki temperatury na zewnątrz).

Skąd obszar:

- **Aqara:** numer seryjny urządzenia w HA to identyfikator z Aqara bez `lumi.`, więc pokój pochodzi z inwentarza Aqara. Pokój „Mobile” w Aqara nie jest miejscem; wtedy pokój wynika z końcówki nazwy („… Kitchen”). Urządzenia Aqara bez własnej nazwy w HA dostają nazwę z Aqara.
- **IKEA (DIRIGERA):** lampy pod szafkami → Kitchen; Tradfri w pokoju do pracy zostaje w Working room.
- **AGD:** pralka i suszarka → Hall (tam stoją, gniazdko „Wall Outlet Washing Machine Hall”), zmywarka i piekarnik → Kitchen.
- **Hue i Tuya** miały obszary już wcześniej.

Wynik planu 19.11: 108 zmian. Bez obszaru zostają tylko usługi (HA, Matter Server, LocalThings, Electrolux Status, strefy Hue itp.), telefony i scena Aqara „Włącz gniazdka”. Wyłączone duchy Tuya (42) pomija.

#### Panel „Dom”

Adres: `http://192.168.51.11/dashboard-dom` (pozycja „Dom” w menu bocznym HA i w aplikacji Home Assistant na iPhonie). Tylko wbudowane karty (widok „sekcje”, nagłówek, kafelek), bez dodatków z HACS.

- **Widok „Dom”:** po jednej sekcji na pomieszczenie. Nagłówek z temperaturą i wilgotnością; kafelki „Światło” (światło pomieszczenia z [HOM-357](https://linear.app/pawel-linkshell-homelab/issue/HOM-357), razem z przekaźnikiem), rolety i ogrzewanie. Dotknięcie nagłówka otwiera pokój.
- **Widok pokoju:** Światła (pojedyncze lampy z jasnością), Rolety i urządzenia, Gniazdka, Czujniki (drzwi, zalanie, ruch, temperatura).
- **Widok „AGD”:** postęp i koniec pralki, suszarki, zmywarki i piekarnika.
- **Pomijane:** przekaźniki Aqara (zasilają lampy Hue albo Roombę, suszarkę do butów, wentylatory; kafelek obok światła pomieszczenia tylko by mylił), grupy pomieszczeń Hue i encje diagnostyczne.

Panel jest w HA pod tym samym adresem, więc nie dostaje osobnego kafelka w Homepage; kafelek Home Assistant już jest. Panel dla rodziny z innymi usługami to [HOM-245](https://linear.app/pawel-linkshell-homelab/issue/HOM-245).

Odtworzenie po zmianach w domu (nowe urządzenie, nowy pokój): `python3 .ai/modules/homeassistant/kod/dom.py plan`, potem `obszary --zapisz` i `panel --zapisz`. Ręczne zmiany panelu w HA skrypt nadpisuje.

#### Jeden właściciel automatyzacji na urządzenie

Każde urządzenie ma jeden system, który nim steruje automatycznie. Sceny i automatyzacje Aqara zostają w Aqara. HA dostaje tylko to, czego Aqara nie zrobi albo co przestało działać.

**Pierwsza automatyzacja między systemami: ściemniacze Hue → światła pomieszczeń.** W Aqara jest 8 automatyzacji „Włącz/Wyłącz przełącznik światła”: długie przytrzymanie przycisku 1 (wł.) albo 4 (wył.) ściemniacza Hue w przedpokoju, salonie, jadalni i kuchni uruchamia scenę z przekaźnikiem. Wyzwalaczem są kopie ściemniaczy Hue w Aqara przez Matter, które już nie odpowiadają, więc te automatyzacje nie działają. HA widzi ściemniacze przez integrację Hue i steruje „Światłem <pokój>” (lampy i przekaźnik razem), więc przejmuje tę rolę. Po wklejeniu automatyzacji w HA właściciel wyłącza te 8 automatyzacji w Aqara; właścicielem przekaźników zostaje HA.

Krótkie naciśnięcia zostają w Hue (jasność, sceny lamp). Automatyzacja reaguje tylko na `long_press`.

```yaml
alias: Ściemniacze Hue → światła pomieszczeń
description: >-
  Przytrzymanie przycisku 1 włącza, przycisku 4 wyłącza światło pomieszczenia
  (lampy Hue i przekaźnik Aqara). Zastępuje 8 automatyzacji Aqara (HOM-265).
mode: queued
triggers:
  - trigger: state
    entity_id: event.kitchen_hue_dimmer_switch_kitchen_przycisk_1
    not_from: [unavailable, unknown]
    id: on-light.swiatlo_kuchnia
  - trigger: state
    entity_id: event.kitchen_hue_dimmer_switch_kitchen_przycisk_4
    not_from: [unavailable, unknown]
    id: off-light.swiatlo_kuchnia
  - trigger: state
    entity_id: event.dining_room_hue_dimmer_switch_dining_room_przycisk_1
    not_from: [unavailable, unknown]
    id: on-light.swiatlo_jadalnia
  - trigger: state
    entity_id: event.dining_room_hue_dimmer_switch_dining_room_przycisk_4
    not_from: [unavailable, unknown]
    id: off-light.swiatlo_jadalnia
  - trigger: state
    entity_id: event.living_room_hue_dimmer_switch_living_room_przycisk_1
    not_from: [unavailable, unknown]
    id: on-light.swiatlo_salon
  - trigger: state
    entity_id: event.living_room_hue_dimmer_switch_living_room_przycisk_4
    not_from: [unavailable, unknown]
    id: off-light.swiatlo_salon
  - trigger: state
    entity_id: event.hall_hue_dimmer_switch_hall_przycisk_1
    not_from: [unavailable, unknown]
    id: on-light.swiatlo_przedpokoj
  - trigger: state
    entity_id: event.hall_hue_dimmer_switch_hall_przycisk_4
    not_from: [unavailable, unknown]
    id: off-light.swiatlo_przedpokoj
conditions:
  - condition: template
    value_template: "{{ trigger.to_state.attributes.event_type == 'long_press' }}"
actions:
  - action: "light.turn_{{ trigger.id.split('-')[0] }}"
    target:
      entity_id: "{{ trigger.id.split('-', 1)[1] }}"
```

Sprawdzenie: przytrzymać przycisk 1 ściemniacza w kuchni przez ~1 s; „Światło kuchnia” w panelu „Dom” zmienia się na włączone, lampy świecą. Przycisk 4 wyłącza. Ślad: HA → Automatyzacje → ta automatyzacja → Ślady.

Powiadomienia z planu etapu: pranie, suszenie, zmywanie i piekarnik działają od etapu 3. Drzwi lodówki i dzwonek nie mają jeszcze czujnika w HA; to osobne zadanie, gdy taki czujnik się pojawi.

#### HomeKit Bridge: decyzja

Zostaje wariant B z [HOM-289](https://linear.app/pawel-linkshell-homelab/issue/HOM-289) i szablon z [HOM-325](https://linear.app/pawel-linkshell-homelab/issue/HOM-325) ([aqara-home-assistant.md](#aqara-home-assistant)): przez most „HA Aqara” do Apple Home idą tylko urządzenia Aqara. Hue i IKEA są w Apple Home natywnie przez swoje huby.

- **Światła pomieszczeń HA („Światło <pokój>”) nie idą do Apple Home.** Lampy Hue i przekaźniki Aqara już tam są; trzecia kopia tego samego światła dawałaby duplikaty w Siri i w pokojach Dom.
- **Panel „Dom” i automatyzacje HA nie potrzebują mostu:** działają w HA i w aplikacji Home Assistant.
- **Nowe urządzenia Aqara:** po dodaniu urządzenia ponownie wygenerować listę encji szablonem z HOM-325 (lista jest statyczna).
- Pełny most (wszystkie encje HA) odrzucony: limit 150 encji na most, duplikaty Hue/IKEA i drugi właściciel tych samych urządzeń w Apple Home.

### Źródła planu

- Nasłuch mDNS z CT 103 (`_matter._tcp`, `_hap._tcp`, `_meshcop._udp`, `_hue._tcp`, `_ihsp._tcp`, `_aqara._tcp`) i nazwy z routera, 14.11.2026.
- Home Assistant: [Matter](https://www.home-assistant.io/integrations/matter/), [Philips Hue](https://www.home-assistant.io/integrations/hue/), [LG ThinQ](https://www.home-assistant.io/integrations/lg_thinq/), [SmartThings](https://www.home-assistant.io/integrations/smartthings) (ostrzeżenie o planie płatnym), [HomeKit Bridge](https://www.home-assistant.io/integrations/homekit/), [Tuya](https://www.home-assistant.io/integrations/tuya/).
- SmartThings: [zmiany integracji z Home Assistantem](https://community.smartthings.com/t/changes-to-the-smartthings-integration-for-home-assistant-what-s-happening-and-what-you-need-to-do/311942) (4.11.2026; daty 2.12 i 15.12.2026).
- IKEA: [DIRIGERA jako most Matter](https://www.ikea.com/gb/en/customer-service/knowledge/articles/2eg36928-3bd6-41b0-gd1d-2eg1c8d3g8e9.html); zgłoszenie o urządzeniach Thread za DIRIGERĄ: [home-assistant/core#160196](https://github.com/home-assistant/core/issues/160196).
- Hue Bridge Pro w HA: [poprawka wykrywania BSB003](https://github.com/home-assistant/core/pull/151411) (wrzesień 2025).
- Kanały i sieci Thread (etap 5): forum Aqara: [dołączanie M3 do sieci Thread Apple](https://forum.aqara.com/t/join-m3-to-apple-thread/1070), [Thread 1.4 w hubach](https://forum.aqara.com/t/updating-hubs-to-support-thread-1-4/225527), [zmiana kanału Zigbee w M3](https://forum.aqara.com/t/changing-zigbee-channel-on-m3/208012); [recenzja M3 (The Review Bench, kwiecień 2026)](https://thereviewbench.com/reviews/aqara-m3-hub-review/); Tuya: [kiedy bramka zmienia kanał Zigbee](https://support.tuya.com/en/help/_detail/K9i6bvsgi445r).
- Samsung lokalnie: [LocalThings](https://github.com/mbillow/localthings) (OCF, CoAP po DTLS; w domyślnej liście HACS).
- Electrolux: [Electrolux Status (albaintor)](https://github.com/albaintor/homeassistant_electrolux_status).

<a id="aqara-home-assistant"></a>

## Aqara M3 i Home Assistant: jak połączyć bez utraty scen

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-11](https://linear.app/pawel-linkshell-homelab/issue/HOM-11). Analiza i rekomendacja; pilot z 15 listopada opisano niżej („Wynik pilota”). Agent nie ma dostępu do aplikacji Aqara Home, Apple Home ani do API Home Assistanta (token dla agentów czeka na [HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)), więc punkty „do sprawdzenia” wykonuje właściciel w pilocie (niżej).

### Warunek twardy

W Aqara Home są setki scen i automatyzacji. **Żadna ścieżka nie może wymagać usunięcia urządzeń z huba M3, resetu huba ani przepinania czujników.** Sceny i automatyzacje Aqara odwołują się do urządzeń zapisanych w hubie: urządzenie usunięte z M3 i sparowane gdzie indziej to w Aqara nowe urządzenie, a każda scena, która go używała, traci wyzwalacz albo akcję.

### Stan dziś

- Hub **Aqara M3**: koordynator Zigbee wszystkich czujników i przełączników Aqara, router brzegowy Thread, kontroler i most Matter, nadajnik IR. Automatyzacje Aqara wykonuje lokalnie sam hub, jeśli ich wyzwalacze i akcje są lokalne.
- Hub jest też w **Apple Home** (przez HomeKit, potwierdzone 14.11 z sieci).
- **Home Assistant** (VM 100, `192.168.51.11`, [katalog usług](../../../infra/nodes/network/kod/README.md)) nie ma dziś żadnej integracji Aqara. Ma tylko webhooki i czujniki z innych usług (raport poczty, terminy z dokumentów). Czy jest zainstalowana aplikacja Matter Server: do sprawdzenia.

### Porównanie ścieżek

| Ścieżka | Sceny Aqara | Apple Home | Lokalnie (bez internetu) | Co widzi HA | Ocena |
|---|---|---|---|---|---|
| **A. Most Matter z M3** (Aqara: Hub M3 → Ustawienia → Ekosystemy Matter innych firm → kod parowania; HA: integracja Matter) | **zostają** — hub dalej jest koordynatorem, HA dostaje tylko dodatkowy dostęp | zostaje, jeśli M3 udostępnia most kilku kontrolerom naraz (Matter z założenia to umożliwia; dla M3 do potwierdzenia w pilocie) | tak | czujniki ruchu, kontaktronowe, temperatury i wilgotności, światła, gniazdka, klimatyzator przez IR jako termostat; wybrane sceny Aqara jako wirtualne gniazdko Matter | **rekomendowana** |
| B. HomeKit Controller (HA: integracja HomeKit Device, kod HomeKit huba) | zostają | **traci**: urządzenie HomeKit ma tylko jednego kontrolera, trzeba usunąć M3 z Apple Home, więc giną automatyzacje w Apple Home, które go używają | tak | najwięcej atrybutów czujników; przyciski jako wyzwalacze automatyzacji | tylko gdy Apple Home przestaje być potrzebny |
| C. Chmura Aqara (dodatek HACS „Aqara Devices” + Aqara Open API, konto deweloperskie) | zostają | zostaje | **nie**: wszystko przez serwery Aqara, limity zapytań API | dużo typów urządzeń, kamery i FP2 | zapas, gdy A nie pokaże jakiegoś urządzenia |
| D. Zigbee od nowa (własny koordynator USB, ZHA lub Zigbee2MQTT) | **giną**: każde urządzenie trzeba usunąć z M3 i sparować w HA | traci urządzenia Aqara | tak | pełna kontrola | **odrzucona** — łamie warunek twardy |
| E. Modyfikacja oprogramowania huba (np. AqaraGateway, XiaomiGateway3) | ryzyko utraty | ryzyko | tak | zależnie od projektu | **odrzucona** — M3 nie jest wspierany, zmiana na urządzeniu, utrata gwarancji |

Ścieżki A i B można łączyć (społeczność tak robi), ale B nadal wymaga usunięcia huba z Apple Home, więc łączenie ma sens dopiero, gdy Apple Home nie jest potrzebny.

### Ryzyka ścieżki A

| Ryzyko | Skutek | Jak ograniczyć |
|---|---|---|
| M3 nie pozwala udostępnić mostu drugiemu kontrolerowi albo dodanie do HA odpina Apple Home | automatyzacje Apple Home przestają działać | pilot krok 1: zapisać, jak hub jest w Apple Home; po dodaniu do HA sprawdzić Apple Home; cofnięcie niżej |
| Most Matter nie pokazuje części urządzeń lub atrybutów (bateria, czułość ruchu, zdarzenia przycisków, FP2, kamery) | HA widzi mniej niż Aqara | lista braków z pilota; dla brakujących: ścieżka C tylko do odczytu albo zostawić je w Aqara |
| Matter wymaga IPv6 (multicast) w sieci domowej i aplikacji Matter Server w HA | parowanie się nie udaje | HA OS ma IPv6 włączone domyślnie; sprawdzić w HA: Ustawienia → System → Sieć |
| Automatyzacje w HA zaczynają sterować tymi samymi urządzeniami co sceny Aqara | dwie automatyki walczą o jedno światło | zasada: **sceny i automatyzacje zostają w Aqara**; w HA na start tylko odczyt i powiadomienia, nowe automatyzacje HA tylko dla urządzeń, których Aqara nie steruje |
| Firmware M3 starszy niż 4.3.4 | brak rozszerzonego mostu Matter (scen i IR) | aktualizacja huba w Aqara Home (sceny zostają, ale przed aktualizacją zrobić krok „kopia” niżej) |
| Hub M3 padnie | ani Aqara, ani HA nie sterują urządzeniami | bez zmian względem dziś: to ryzyko istnieje już teraz |

Kopia: Aqara nie ma eksportu scen do pliku. Przed pilotem warto zrobić zrzuty ekranu listy scen i automatyzacji (Aqara Home → Automatyzacje) i sprawdzić, że konto Aqara ma włączoną kopię w chmurze huba (Hub M3 → Ustawienia → kopia i przywracanie, jeśli jest dostępna w danej wersji aplikacji). Pilot sceny nie dotyka, więc to tylko zabezpieczenie na wszelki wypadek.

### Rekomendacja

**Ścieżka A: most Matter z M3 do Home Assistanta jako dodatkowy kontroler.** Hub M3 zostaje jedynym koordynatorem Zigbee i jedynym miejscem scen; HA dostaje dostęp do tych samych urządzeń przez sieć lokalną. Apple Home zostaje bez zmian, jeśli pilot potwierdzi współdzielenie mostu. Ścieżki B i C to zapas: B dopiero po rezygnacji z Apple Home, C tylko dla urządzeń, których A nie pokaże. D i E odrzucone.

### Pilot (właściciel, ok. 30 min, [HOM-258](https://linear.app/pawel-linkshell-homelab/issue/HOM-258))

1. **Przed:** w Apple Home zapisać, czy M3 jest jako „Hub M3” (HomeKit) czy jako most Matter, i zrobić zrzut ekranu listy automatyzacji Apple Home. W Aqara Home zapisać wersję firmware M3 (wymagane co najmniej 4.3.4) i zrobić zrzuty listy scen.
2. W HA: Ustawienia → Urządzenia i usługi → Dodaj integrację → **Matter** (doinstaluje aplikację Matter Server, jeśli jej nie ma).
3. W Aqara Home: Hub M3 → Ustawienia → **Ekosystemy Matter innych firm** → wygenerować kod parowania. W aplikacji Home Assistant na iPhonie (z Bluetoothem): Ustawienia → Urządzenia i usługi → Dodaj urządzenie → Matter → wpisać kod.
4. **Po:** w Aqara Home sceny i automatyzacje są na miejscu i działają (wyzwolić 2–3 ręcznie); w Apple Home urządzenia Aqara odpowiadają i automatyzacje są na liście; w HA pojawił się most z urządzeniami. Zapisać, których urządzeń lub atrybutów brakuje.

### Wynik pilota (15.11.2026, [HOM-258](https://linear.app/pawel-linkshell-homelab/issue/HOM-258))

- **M3 jest w HA przez Matter.** Hub M3 (firmware 4.5.90) ma nowego kontrolera: fabric `523FC0F81E11FC07`, node 1 (python-matter-server w HA). Drugi fabric `05FAD6D3D04D72B9` (Aqara Home) zostaje. W Aqara Home „Połączone ekosystemy” = 1 (wpis HA).
- **Liczby:** integracja Matter w HA pokazuje 84 pozycje: most M3, 82 urządzenia i jedną scenę Aqara „Włącz gniazdka” (M3 wystawia ją jako przełącznik). Chmura Aqara (inwentarz z 14.11) ma 92 własne urządzenia, Aqara Home pokazuje 89 akcesoriów. W HA jest 83 z 92 (82 urządzenia + M3); porównanie modeli z listy HA (właściciel, 15.11) z eksportem chmury.
- **Sceny Aqara działają** po dodaniu HA (właściciel, 15.11). Hub zostaje w Apple Home przez HomeKit.
- **Nie klikać „Łączyć” przy Apple Home** w Ekosystemy Matter innych firm: M3 jest w Apple Home przez HomeKit, a drugie sparowanie mogłoby go zdublować.
- **Brakuje 9 urządzeń; żadne nie jest urządzeniem Zigbee podpiętym do M3** (wszystkie 82 takie są w HA):

  | Urządzenie (nazwa w Aqara) | Pomieszczenie | Dlaczego nie ma w HA |
  |---|---|---|
  | Hub M2 | Kuchnia | offline; most Matter wystawia tylko urządzenia M3 |
  | Inteligentna wtyczka EU Router | Salon | podpięta do Huba M2 (offline), nie do M3 |
  | Inteligentna wtyczka EU 2 Piwnica | Piwnica | podpięta do Huba M2 (offline), nie do M3 |
  | Presence Sensor FP2 Bathroom | Łazienka | Wi‑Fi, poza M3, offline w chmurze |
  | Door Lock | Hol | urządzenie Matter (nie Zigbee), offline w chmurze |
  | Aqara Motion and Light Sensor P2 (2 szt.) | Gabinet, Kuchnia | urządzenia Matter po Thread; M3 jest ich kontrolerem, a most Matter nie przekazuje dalej urządzeń Matter |
  | Sencor fan MOBILE, Fan | Mobile, Hol | wirtualne piloty IR, mostem Matter nie wychodzą |

- **Co z nimi:** czujniki P2 można dodać do HA osobno przez Matter (multi-admin, sieć Thread M3; decyzja o sieci Thread w HOM-266). Hub M2 z dwiema wtyczkami, FP2 i zamek są offline: najpierw sprawdzić, czy są jeszcze używane. Wentylatory IR zostają w Aqara Home. 26 kopii lamp Hue w chmurze Aqara (martwe połączenie Matter) pomijamy: Hue jest w HA bezpośrednio.
- Apple Home: urządzenia Aqara nie odpowiadały w aplikacji Dom już przed pilotem; rozwiązanie niżej („Aqara w Apple Home przez Home Assistanta”, HOM-289).
- Nie parować ponownie urządzeń Aqara; kodów parowania ani danych Thread nie zapisujemy.

### Aqara w Apple Home przez Home Assistanta ([HOM-289](https://linear.app/pawel-linkshell-homelab/issue/HOM-289))

**Stan 16.11.2026:** w aplikacji Dom jest jeden dom i jeden hub domowy („Kitchen HomePod”). Mostek „Hall Hub M3” (80 akcesoriów) jest sparowany w tym domu, ale urządzenia Aqara nie odpowiadają. Sieć jest w porządku (M3 ogłasza HomeKit jako sparowany, HomePod działa). **Decyzja właściciela 16.11: wariant B.** Apple Home dostaje urządzenia Aqara z Home Assistanta przez integrację **HomeKit Bridge**, żeby Siri na HomePodzie nimi sterowała. Hue i IKEA DIRIGERA zostają w Apple Home bez zmian (natywnie, przez Matter), więc do HomeKit Bridge trafia **tylko Aqara**: bez duplikatów.

Jak to działa:

- HA widzi Aqarę przez most Matter M3 (pilot wyżej). Od 16.11 integracja **Matter** w HA ma też urządzenia IKEA DIRIGERA ([HOM-263](https://linear.app/pawel-linkshell-homelab/issue/HOM-263)), a IKEA jest już w Apple Home natywnie. Dlatego szablon bierze z integracji Matter tylko encje urządzeń, których producent (pole „Producent” urządzenia w HA) zawiera „Aqara” albo „Lumi” (dawna nazwa firmy) ([HOM-325](https://linear.app/pawel-linkshell-homelab/issue/HOM-325)). Hue jest w HA przez integrację Hue, więc do filtra nie wpada.
- HomeKit Bridge nie umie filtrować po integracji ani po urządzeniu, tylko po liście encji. Listę robi szablon niżej: właściciel wkleja go w HA (Narzędzia deweloperskie → Szablon), a wynik (gotowy YAML) dopisuje na końcu `configuration.yaml`. Listy encji nie trzymamy w repo: agent nie ma dostępu do HA, a lista zmienia się z urządzeniami. Lista jest stała: nowe urządzenie Aqara trafi do Apple Home dopiero po ponownym uruchomieniu szablonu i podmianie bloku. Encji innych producentów (IKEA i kolejne huby w Matter) nie trzeba usuwać ręcznie: szablon je pomija i w drugiej linii wyniku podaje, ilu encji jakiego producenta nie wziął. Jeśli w tej linii jest producent urządzenia Aqara (np. scena „Włącz gniazdka” z innym wpisem), dopisać jego nazwę małymi literami do `producenci_aqara` i uruchomić szablon ponownie.
- Szablon bierze światła, przełączniki, rolety, wentylatory, termostaty, zamki, czujniki ruchu, otwarcia i zalania oraz czujniki temperatury, wilgotności, jasności i jakości powietrza. Pomija baterie, moc, napięcie i przyciski (Apple Home ich nie pokazuje albo by zaśmiecały). Pomija też przełączniki ustawień z listy `pomijane` (np. `reverse_motor_direction` rolet E1: kliknięcie w Dom odwróciłoby kierunek silnika). Jeśli w wyniku trafi się inny przełącznik ustawień (np. dioda, blokada dziecięca), dopisać fragment jego nazwy do `pomijane`. Przełącznik sceny Aqara „Włącz gniazdka” (M3 wystawia scenę jako przełącznik) zostaje celowo: Siri może ją uruchomić. Gdy szablon nie znajdzie żadnej encji, zamiast YAML-a wypisze błąd: pustego filtra nie wklejać, bo HomeKit Bridge wystawiłby wtedy wszystkie encje HA. Pierwsza linia wyniku podaje liczbę encji: jeden most HomeKit mieści **150** akcesoriów.
- Most nazywa się „HA Aqara”, działa w HA (VM 100, `192.168.51.11`) na porcie **21063** i ogłasza się przez mDNS w tej samej sieci co HomePod; HA OS nie ma zapory, więc nic nie trzeba otwierać. `advertise_ip` wymusza adres LAN (HA ma też wewnętrzne sieci Dockera).
- **Nazwy** akcesoriów w Apple Home to nazwy encji z HA (z mostu M3, czyli jak w aplikacji Aqara). **Pomieszczeń** HomeKit Bridge nie przenosi: przy parowaniu Dom pyta o pokój dla każdego akcesorium (można przypisać od razu albo później). Siri działa po nazwie także bez pokoju.
- Kod parowania pokazuje HA w powiadomieniu (kod QR). **Nie zapisujemy go nigdzie** (repo, Linear, czat).
- Po sparowaniu nowego mostu stary mostek „Hall Hub M3” usuwamy z aplikacji Dom (z jego 80 martwymi akcesoriami). Sam hub M3 i sceny Aqara nie zmieniają się; HomeKit na M3 zostaje tylko niesparowany. Automatyzacje Apple Home oparte o stare akcesoria Aqara przestaną istnieć (i tak nie działały); w razie potrzeby odtworzyć je na nowych akcesoriach.

Szablon (HA → Narzędzia deweloperskie → Szablon; wynik po prawej):

```jinja
{%- set domeny = ['light', 'switch', 'cover', 'fan', 'climate', 'lock', 'binary_sensor', 'sensor'] -%}
{%- set klasy_sensor = ['temperature', 'humidity', 'illuminance', 'carbon_dioxide', 'pm25', 'pm10'] -%}
{%- set klasy_binary = ['motion', 'occupancy', 'presence', 'door', 'window', 'opening', 'garage_door', 'moisture', 'smoke', 'gas', 'carbon_monoxide'] -%}
{%- set producenci_aqara = ['aqara', 'lumi'] -%}
{%- set pomijane = ['reverse_motor_direction'] -%}
{%- set ns = namespace(encje=[], pominieci=[], aqara=false, ustawienie=false) -%}
{%- for e in integration_entities('matter') | sort -%}
  {%- set d = e.split('.')[0] -%}
  {%- set k = state_attr(e, 'device_class') -%}
  {%- set p = (device_attr(e, 'manufacturer') or '-') | string -%}
  {%- set ns.aqara = false -%}
  {%- for a in producenci_aqara if a in p | lower -%}{%- set ns.aqara = true -%}{%- endfor -%}
  {%- set ns.ustawienie = false -%}
  {%- for x in pomijane if x in e -%}{%- set ns.ustawienie = true -%}{%- endfor -%}
  {%- if d in domeny and not ns.ustawienie and (d != 'sensor' or k in klasy_sensor) and (d != 'binary_sensor' or k in klasy_binary) -%}
    {%- if ns.aqara -%}
      {%- set ns.encje = ns.encje + [e] -%}
    {%- else -%}
      {%- set ns.pominieci = ns.pominieci + [p] -%}
    {%- endif -%}
  {%- endif -%}
{%- endfor -%}
{%- if ns.encje | count == 0 -%}
BŁĄD: 0 encji Aqara. NIE WKLEJAĆ (pusty filtr = HomeKit wystawi wszystko, z duplikatami Hue i IKEA).
{%- else -%}
# HOM-289, HOM-325: Aqara z HA do Apple Home. Encji: {{ ns.encje | count }} (limit HomeKit: 150 na most)
# Pominięte (inny producent): {% for p in ns.pominieci | unique | sort %}{{ p }} {{ ns.pominieci | select('eq', p) | list | count }}{{ ', ' if not loop.last }}{% else %}brak{% endfor %}
homekit:
  - name: HA Aqara
    port: 21063
    advertise_ip: 192.168.51.11
    filter:
      include_entities:
{%- for e in ns.encje %}
        - {{ e }}
{%- endfor %}
{%- endif %}
```

Sprawdzenie (agent, z CT 103): w mDNS pojawia się usługa `_hap._tcp` z adresu `192.168.51.11`, port 21063, po sparowaniu z flagą `sf=0`.

**Wynik 23.11.2026 (HOM-325):** szablon dał 103 encje; pominięte „IKEA of Sweden 14”. Właściciel wkleił blok bez 9 przełączników `…_reverse_motor_direction*` (94 encje; od tej wersji szablon pomija je sam), zrestartował HA, sparował most „HA Aqara” w aplikacji Dom i usunął stary mostek „Hall Hub M3”. Urządzenia Aqara odpowiadają, IKEA nie jest zdublowana. mDNS z CT 103: `_hap._tcp` „HA Aqara DD00D3” z `192.168.51.11`, port 21063, `sf=0` (sparowany).

Cofnięcie: usunąć blok `homekit:` z `configuration.yaml`, zrestartować HA, w aplikacji Dom usunąć mostek „HA Aqara”.

Uwaga poboczna (16.11): lampy Hue **Ensis** i **Aurelle** też pokazują w Dom „Brak odpowiedzi”. Najpewniej są wyłączone wyłącznikiem ściennym (lampa bez prądu nie odpowiada). Nie dotyczy Aqary i nie jest częścią HOM-289.

### Światła pomieszczeń z odcinaniem zasilania ([HOM-357](https://linear.app/pawel-linkshell-homelab/issue/HOM-357))

Lampy Hue są zasilane przez przekaźniki Aqara. Gdy światło jest wyłączone, przekaźnik też ma być wyłączony (lampy nie pobierają prądu w czuwaniu). W każdym pomieszczeniu jest jedno światło „Światło <pokój>” (pomocnik szablonu, opis w [README bramki](../../../platform/engine/bramka/kod/README.md#bramka-podglądu-dla-agentów)). Assist widzi tylko te światła; same przekaźniki Aqara (wszystkie, także te od wentylatorów i grzałki), lampy Hue z tabeli i grupy pomieszczeń Hue są przed nim ukryte.

Mapa (18.11.2026, sprawdzona włączaniem po jednym przekaźniku i obserwacją, które lampy wracają do sieci; przekaźniki potem wyłączone):

| Światło | Przekaźnik (encja `light.…`) | Lampy |
| --- | --- | --- |
| Światło jadalnia | `aqara_light_switch_h2_eu` (H2 „Kitchen”) | Hue Ensis górna i dolna |
| Światło kuchnia | `aqara_light_switch_h2_eu_2` (H2 „Kitchen”), `aqara_light_switch_h2_eu_10` (H2 „Cabinets Kitchen”) | 5 Hue (Color Spot 1 i prawy, Pillar Spot 2, 3 i lewy) + 8 IKEA pod szafkami |
| Światło łazienka | `aqara_light_switch_h2_eu_4` (H2 „Bathroom”) | Hue Struana |
| Światło salon | `aqara_light_switch_h2_eu_7` i `_8` (H2 „Main Living Room”), `_5` i `_6` (H2 „Point Living Room”) | 5 Hue Centris (środek + 4 spoty) na `_7`, Hue Color 1 na `_8`, Hue Tento Color lewa na `_5`, prawa na `_6` |
| Światło balkon | `aqara_light_switch_h2_eu_9` (H2 „Balcony”) | Hue Pillar Spot |
| Światło pracownia | `aqara_wall_switch_eu`, `aqara_wall_switch_eu_2` | Hue Tento Color, Hue Color 2 |
| Światło sypialnia | `aqara_wall_switch_eu_3`, `aqara_wall_switch_eu_4` | Hue Tento Color, Hue Color 3 |
| Światło przedpokój | `aqara_single_switch_module_t1_6` (T1 „Aurelle”) | Hue Aurelle duża i mała |

- Przekaźniki bez lamp Hue (zasilają coś innego): H2 `_3` (łazienka), T1 `_2` („TV Living Room”), T1 `_8` („Entry Door Hall”). T1 `_1`, `_3` (stoły w pokoju do pracy) i `_7` (lustro w łazience) były włączone i nie zostały przełączone.
- Jasność (HOM-477): „Światło <pokój>” ma suwak jasności i reaguje na „przyciemnij”/„rozjaśnij” (Assist i Claude ustawiają jasność wszystkim lampom pomieszczenia naraz).
- Barwa ([HOM-651](https://linear.app/pawel-linkshell-homelab/issue/HOM-651)): „Światło <pokój>” ma też barwę (2000–6535 K, średnia z włączonych lamp); czujnik „Barwa <pokój>” podaje ją asystentowi. Światło adaptacyjne ([HOM-652](https://linear.app/pawel-linkshell-homelab/issue/HOM-652)): przełącznik „Światło adaptacyjne <pokój>” uruchamia scenę Hue „Światło naturalne” danego pokoju (balkon: „Światło naturalne 2”).
- Lampy bez przekaźnika z mapy (zostają widoczne dla Assist): IKEA Tradfri w pokoju do pracy.
- Agent nigdy nie przełącza przekaźników, które nie zasilają świateł: Roomba, suszarka do butów, odkurzacz (przedpokój), wentylator i grzałka lustra (łazienka). „Point Living Room” (`_5`/`_6`) zasila też lewy i prawy wentylator sufitowy w salonie, na tej samej linii co Tento. Wentylatory nie włączają się same po podaniu zasilania: włącza się je pilotem albo pilotem IR w Tuya (HOM-477, właściciel 24.11.2026).
- Włączenie: przekaźnik od razu, lampy świecą ~1 s później (ustawienie Hue po włączeniu zasilania: ostatni stan, włączone); HA widzi lampy po ~15 s.

### Sceny Hue i nastroje w Assist ([HOM-503](https://linear.app/pawel-linkshell-homelab/issue/HOM-503))

Audyt z 24.11.2026: Assist widział 226 scen (225 Hue, 1 Tuya). To było ok. 57% tekstu, który asystent czyta przy każdym pytaniu o stan domu, i żadne polecenie ich nie użyło. Scena Hue nie włącza przekaźnika Aqara, więc przy zgaszonym świetle lampy są bez zasilania i scena nic nie robi. **Wszystkie sceny są ukryte przed Assist** (`ha-admin udostepnij --nie`). W aplikacji Hue i w Apple Home zostają bez zmian.

Nastroje głosem obsługuje jeden skrypt „Nastrój”. Najpierw włącza „Światło <pokój>” (przekaźnik). Potem czeka, aż lampa Hue wróci do sieci (najwyżej 30 s), i dopiero wtedy uruchamia scenę Hue. Assist widzi tylko ten skrypt. HA podaje go asystentowi jako narzędzie z dwoma polami: pomieszczenie i nastrój. Skryptów nie ma na bramce, więc wkleja je właściciel: Ustawienia → Automatyzacje i sceny → Skrypty → Utwórz skrypt → ⋮ → Edytuj w YAML. Po zapisaniu agent udostępnia `script.nastroj` dla Assist. Nowy nastrój to nowa opcja w `nastroj`. Scena Hue o tej nazwie musi istnieć w każdym pomieszczeniu: nazwa encji to `scene.<pokój Hue>_<nastrój>`, np. `scene.living_room_living_room_relaks`.

```yaml
alias: Nastrój
description: >-
  Ustawia nastrój światła (scenę Hue) w pomieszczeniu. Sam włącza światło pomieszczenia,
  więc nie trzeba go włączać wcześniej. Trwa do ok. 20 sekund.
icon: mdi:palette
mode: parallel
fields:
  pomieszczenie:
    name: Pomieszczenie
    description: Pomieszczenie, w którym ustawić nastrój
    required: true
    selector:
      select:
        options: [salon, jadalnia, kuchnia, przedpokój, łazienka, sypialnia, pracownia, balkon]
  nastroj:
    name: Nastrój
    description: relaks, czytanie albo lampka nocna
    required: true
    selector:
      select:
        options: [relaks, czytanie, lampka nocna]
sequence:
  - variables:
      pokoje:
        salon: [light.swiatlo_salon, living_room_living_room, light.living_room_hue_centris_center_living_room]
        jadalnia: [light.swiatlo_jadalnia, dining_room_dining_room, light.dining_room_hue_ensis_top_dining_room]
        kuchnia: [light.swiatlo_kuchnia, kitchen_kitchen, light.kitchen_hue_color_spot_1_kitchen]
        przedpokój: [light.swiatlo_przedpokoj, hall_hall, light.hall_hue_aurelle_big_hall]
        łazienka: [light.swiatlo_lazienka, bathroom_bathroom, light.bathroom_hue_struana_bathroom]
        sypialnia: [light.swiatlo_sypialnia, bedroom_bedroom, light.bedroom_hue_tento_color_bedroom]
        pracownia: [light.swiatlo_pokoj_pracy, working_room_working_room, light.working_room_hue_tento_color_working_room]
        balkon: [light.swiatlo_balkon, balcony_balcony, light.balcony_hue_pillar_spot_balcony]
      p: "{{ pokoje[pomieszczenie | lower | trim] }}"
      scena: "scene.{{ p[1] }}_{{ nastroj | lower | trim | replace(' ', '_') }}"
  - action: light.turn_on
    target:
      entity_id: "{{ p[0] }}"
  - wait_template: "{{ states(p[2]) not in ['unavailable', 'unknown'] }}"
    timeout: "00:00:30"
    continue_on_timeout: true
  - delay: 2
  - action: scene.turn_on
    target:
      entity_id: "{{ scena }}"
```

### Gniazdka w Assist ([HOM-503](https://linear.app/pawel-linkshell-homelab/issue/HOM-503))

Każde gniazdko Aqara było w HA dwa razy: przez most Matter (z nazwą i pomieszczeniem) i przez Tuya (`switch.aqara_wall_outlet_h2_eu_socket_N`, nazwa „Socket”, bez pomieszczenia). Od 24.11.2026 Assist widzi tylko wersję z Matter. 36 encji Tuya jest ukrytych przed Assist, ale nadal działa w HA.

Ukryte są też gniazdka, których nie wolno wyłączyć przypadkiem głosem: lodówka (`switch.aqara_wall_outlet_h2_eu_8`), Lenovo (`switch.aqara_power_plug_h2_eu`) i ASUS (`switch.aqara_power_plug_h2_eu_2`). Lenovo i ASUS dalej sterują skrypty przez API HA, a ukrycie przed Assist w tym nie przeszkadza.

Pozostałe 24 gniazdka mają polskie nazwy encji (`ha-admin nazwa-encji`), np. „Gniazdko zmywarki”, „Czajnik”, „Gniazdko kawa lewe”, „Gniazdko wyspa narożne prawe”. Pomieszczenie pochodzi z urządzenia. Assist widział 157 encji, a teraz widzi 118. Przełączników było 76, a jest 37.

### Cofnięcie

- **Ścieżka A:** w HA usunąć urządzenie mostu (Ustawienia → Urządzenia → most Aqara → Usuń) albo w Aqara Home: Hub M3 → Ekosystemy Matter innych firm → usunąć Home Assistant z listy. Hub i sceny Aqara nie zmieniają się w żadnym kroku; Apple Home zostaje, jak było.
- **HomeKit Bridge (HOM-289):** opis w sekcji wyżej.
- **Ścieżka B (gdyby kiedyś):** usunąć hub w HA, dodać go ponownie w Apple Home kodem HomeKit; automatyzacje Apple Home trzeba odtworzyć ze zrzutów ekranu.
- **Ścieżka C:** usunąć dodatek w HA i aplikację na koncie deweloperskim Aqara.

### Źródła: Aqara i Home Assistant

- Home Assistant: [integracja Matter](https://www.home-assistant.io/integrations/matter/) (wymaga aplikacji Matter Server na HA OS, IPv6 w sieci lokalnej, współdzielenie urządzeń między kontrolerami) i [HomeKit Device](https://www.home-assistant.io/integrations/homekit_controller/) („urządzenia HomeKit można sparować tylko z jednym kontrolerem naraz”).
- Home Assistant: [Aqara w programie Works with Home Assistant](https://community.home-assistant.io/t/aqara-joins-works-with-home-assistant/766931) (M3 certyfikowany jako most Matter dla urządzeń Zigbee Aqara).
- Przewodnik [Aqara Hub M3 jako most Matter w Home Assistant](https://privatehomelab.com/aqara-hub-m3-matter-bridge-home-assistant-local/) (firmware 4.3.4, sceny jako wirtualne gniazdko, braki atrybutów; źródło niezależne, do potwierdzenia w pilocie).
- Dodatek społeczności [ha-aqara-devices](https://github.com/Darkdragon14/ha-aqara-devices) (ścieżka C, Aqara Open API).

<a id="smart-home-inwentarz"></a>

## Pełny inwentarz i raport

Jeden skrypt pobiera z każdego systemu wszystko, co jego API udostępnia: urządzenia, pokoje, sceny, automatyzacje (z warunkami i urządzeniami, których dotyczą), stan połączenia, baterie i firmware. Z tego powstaje raport po polsku: co działa, co nie, które automatyzacje opierają się na martwych urządzeniach, jakie obszary założyć w Home Assistancie. Zadanie: HOM-267, plan całości: HOM-261 ([plan](#smart-home-plan), PR #265).

Skrypt: `.ai/modules/homeassistant/kod/inwentarz.py`. Huby i chmury obsługuje biblioteką standardową Pythona; Roomba i Garmin potrzebują dwóch przypiętych bibliotek (`.ai/modules/homeassistant/kod/requirements.txt`, sekcja „Zależności”). Agent instaluje skrypt w CT 103 jako `~/.local/bin/smart-home-inwentarz`.

### Skąd dane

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

**Systemy lokalne nie działają z CT 103 od 05.12.2026.** [Zapora agentów](../../../platform/engine/zapora-agentow/kod/README.md) celowo odrzuca z CT 103 połączenia z mostkiem Hue, DIRIGERĄ i robotami iRobot, więc ich eksport oraz parowanie Hue i DIRIGERY kończą się błędem `Connection refused`. `roomba-paruj` zaczyna od zapytania UDP i zgłasza „nie odpowiada na UDP 5678: śpi albo jest w innej sieci Wi-Fi”; z CT 103 ta podpowiedź myli, bo zapytanie odrzuca zapora. Systemy w chmurze działają dalej. Roboty ostatni raz odczytano 15.11.2026 ([HOM-2326](https://linear.app/pawel-linkshell-homelab/issue/HOM-2326)). Błąd `No route to host` znaczy co innego: urządzenia nie ma w sieci.

### Co musisz zrobić (raz na system)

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

**iRobot (Roomba, Braava)**: dziś blokuje to zapora (wyżej). Robot stoi na stacji i jest w tej samej sieci co CT 103. Uruchom polecenie, a gdy skrypt poprosi, przytrzymaj przycisk HOME na robocie ok. 2 s, aż zagra sygnał. Nazwa to krótka etykieta pliku (małe litery, cyfry, myślniki). Adres IP robota: aplikacja iRobot Home → robot → Ustawienia → Informacje o robocie (albo lista klientów w routerze).

```bash
smart-home-inwentarz roomba-paruj --ip ADRES_ROBOTA --nazwa s9
smart-home-inwentarz roomba-paruj --ip ADRES_ROBOTA --nazwa braava
```

Gdy CT 103 nie ma dostępu do robota, zapisz go ręcznie (model, SKU i firmware z aplikacji), żeby był w raporcie:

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

### Zależności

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

### Eksport i raport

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

### Co dalej

- Pierwszy raport i wnioski: komentarz w HOM-267.
- Obszary, nazwy i automatyzacje między systemami w Home Assistancie: HOM-265, gdy agenci dostaną dostęp do API HA (HOM-247).
- Huby do HA: HOM-262 (Hue, LG), HOM-258 (Aqara), HOM-263 (IKEA, SmartGateway), HOM-264 (Electrolux).
- Roomba do HA: lokalna integracja iRobot Roomba potrzebuje stałego adresu robota: `roomba-s9.home` (`.19`) i `braava-m6.home` (`.20`), rezerwacje na routerze.
- Historia pomiarów (Tanita, Withings, Garmin): osobne zadanie, wnioski w HOM-267.

<a id="tag-nfc-gniazdko"></a>

## Tag NFC i gniazdko Aqara: przyłożenie iPhone'a przełącza zasilanie

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-12](https://linear.app/pawel-linkshell-homelab/issue/HOM-12). To analiza i instrukcja, nie wdrożenie. Na urządzeniach, w Aqara, Apple Home i Home Assistancie niczego nie zmieniano. Opis działania iOS pochodzi z dokumentacji Apple i Home Assistanta; punkty oznaczone „do sprawdzenia” potwierdza właściciel na własnym iPhonie, bo zachowanie zależy od wersji iOS.

### Cel i założenia

Przyłożenie iPhone'a do naklejki (tagu) NFC włącza lub wyłącza gniazdko Aqara. Gniazdko jest podpięte do huba M3 ([HOM-11](#aqara-home-assistant)). Projekt ładowania ASUS-a przez gniazdko Aqara ([HOM-20](https://linear.app/pawel-linkshell-homelab/issue/HOM-20)) zostaje bez zmian: tag to tylko dodatkowy sposób ręcznego przełączenia, nie nowa automatyka. Zasada z HOM-11 obowiązuje dalej: **żadnych zmian w hubie M3, scenach ani parowaniu**; wszystkie opcje poniżej tylko wywołują istniejące gniazdko.

### Porównanie opcji

| Opcja | Jak działa | Potwierdzenie na iPhonie | Wymaga | Ocena |
|---|---|---|---|---|
| **A. Skróty iOS (automatyzacja osobista „NFC”) → Apple Home** | Skróty → Automatyzacja → Utwórz automatyzację osobistą → **NFC** → skanuj tag → akcja „Steruj Domem” (gniazdko albo scena z Apple Home) | tag czytany w tle; automatyzację można ustawić na „Uruchom natychmiast” (do sprawdzenia w wersji iOS właściciela); baner z informacją o uruchomieniu zależy od ustawienia „Powiadom po uruchomieniu” (do sprawdzenia) | gniazdko widoczne w Apple Home (M3 jest tam dodany, sposób dodania do sprawdzenia, [HOM-11](#aqara-home-assistant)), najlepiej centrala domowa (HomePod lub Apple TV), by sterowanie działało także poza domem | **rekomendowana**: bez Home Assistanta, lokalnie, najmniej elementów |
| B. Skróty iOS → akcja skrótu z aplikacji Aqara Home | jak A, ale akcja pochodzi z aplikacji Aqara (jeśli udostępnia akcje Skrótów) | jak A | aplikacja Aqara Home, internet (chmura Aqara) | zapas: tylko gdy gniazdka nie widać w Apple Home; zależność od chmury |
| C. Tag Home Assistanta (aplikacja Companion) | w aplikacji HA: Ustawienia → Aplikacja towarzysząca → **Tagi NFC** → Zapisz tag; w HA automatyzacja z wyzwalaczem „Tag” przełącza gniazdko (po mostku Matter z HOM-11, patrz [pilot HOM-258](https://linear.app/pawel-linkshell-homelab/issue/HOM-258)) | iOS pokazuje baner „Otwórz w Home Assistant” i trzeba w niego stuknąć; aplikacja się otwiera | pilot Matter z HOM-11 zakończony, HA osiągalny z telefonu (w domu lub przez Tailscale) | gdy tagów ma być wiele, z historią skanów, warunkami i powiadomieniami; **po pilocie HOM-258** |
| D. Skróty iOS → webhook HA | automatyzacja NFC z akcją „Pobierz zawartość URL” na webhook HA (jak istniejące webhooki w [Home Assistancie](#aqara-home-assistant)) | jak A | HA osiągalny z telefonu, sekret w adresie webhooka | tylko gdyby A i C zawiodły; sekret w Skrótach to dodatkowe ryzyko |

Odrzucone: tagi, które same uruchamiają skrót przez adres `shortcuts://` zapisany w tagu: iOS zawsze prosi wtedy o stuknięcie w baner, a nie daje nic ponad opcją A.

### Co kupić

- **Tag NTAG213** (144 bajty, wystarczy): najtańszy, zgodny z iPhone'em XS i nowszymi (czytanie w tle bez otwierania aplikacji). NTAG215 lub 216 tylko jeśli sprzedawca ma je w tej samej cenie.
- **Naklejki** (okrągłe 25–30 mm) na ścianę, biurko, listwę. Na metalowej powierzchni (obudowa szafki, listwa) tag **na ferrycie / „anti-metal”**, bo zwykły przy metalu nie działa.
- Do wyboru wersja zapisywalna; unikać tagów z kodem QR, gdzie adres jest już zapisany i zablokowany.
- Liczba na start: **2–3 sztuki** (jedna docelowa, jedna zapasowa, jedna do prób). Cena rzędu kilku złotych za sztukę.
- Nic nie trzeba kupować do zapisu: iPhone zapisuje tagi sam (aplikacja HA, Skróty lub dowolna aplikacja do NFC).

### Instrukcja: opcja A (rekomendowana)

1. Sprawdzić w **Apple Home**, że gniazdko Aqara jest widoczne i przełącza się z aplikacji Dom.
2. Naklejić tag w docelowym miejscu.
3. **Skróty** → zakładka **Automatyzacja** → **+** → **Utwórz automatyzację osobistą** → **NFC** → **Skanuj** → przyłożyć iPhone'a do tagu → nazwać tag (np. „Gniazdko ASUS”) → **Dalej**.
4. **Dodaj akcję** → **Dom** → **Steruj Domem** → wybrać gniazdko i ustawić **Przełącz** (jeden tag działa w obie strony; dla gniazdka ładowania ASUS-a zrobić osobne tagi **Włącz** i **Wyłącz**, patrz „Ograniczenia”). Dalej.
5. Wyłączyć **Pytaj przed uruchomieniem**, jeśli iOS na to pozwala, i zostawić **Powiadom po uruchomieniu** wedle uznania → **Gotowe**.
6. Test: przyłożyć iPhone'a górną krawędzią do tagu przy odblokowanym ekranie, sprawdzić gniazdko w Aqara Home i Apple Home.

### Opcja C w skrócie (po pilocie HOM-258)

1. Aplikacja Home Assistant na iPhonie → Ustawienia → Aplikacja towarzysząca → **Tagi NFC** → **Zapisz nowy tag** → przyłożyć do naklejki.
2. W HA: Ustawienia → Automatyzacje → Utwórz → wyzwalacz **Tag** (wybrać ten tag) → akcja **Przełącz** na encji gniazdka z mostu Matter.
3. Zasada z HOM-11: nowa automatyka HA może sterować gniazdkiem tylko wtedy, gdy żadna scena Aqara nie steruje nim równolegle (jeśli gniazdko ASUS-a z HOM-20 jest sterowane sceną Aqara, zostać przy opcji A).

### Ograniczenia

- **Baner na iPhonie:** iOS nie pozwala w pełni cichego uruchomienia. Po przyłożeniu pojawia się baner (opcja A: informacja o uruchomieniu, opcje C i `shortcuts://`: baner do stuknięcia). To zabezpieczenie systemu, nie błąd konfiguracji.
- Ekran musi być włączony (iPhone XS i nowsze czytają tag w tle bez otwierania aplikacji); starszy iPhone wymaga otwarcia czytnika NFC w Centrum sterowania.
- Etui z metalową płytką do uchwytu magnetycznego zakłóca odczyt.
- Sterowanie poza domem przez Apple Home wymaga centrali domowej (HomePod lub Apple TV). Bez niej opcja A działa tylko w domowej sieci; opcja C tylko, gdy HA jest osiągalny (Tailscale).
- Tag jest publicznie odczytywalny i kopiowalny: nie zapisywać na nim sekretów (opcja A i C trzymają całą logikę w telefonie lub HA, nie w tagu).
- Przełączanie (toggle) może się rozjechać ze stanem, jeśli gniazdko zmieniła też scena Aqara: dla ładowania ASUS-a lepiej mieć osobne tagi **Włącz** i **Wyłącz** niż jeden przełącznik.

### Dla właściciela: zakup i konfiguracja

Po wejściu PR agent dodaje komentarz „Dla właściciela” w [HOM-12](https://linear.app/pawel-linkshell-homelab/issue/HOM-12): kupić 2–3 tagi NTAG213 (naklejki, w razie metalu wersja anti-metal), wykonać kroki opcji A, odpisać, czy iOS pozwala wyłączyć „Pytaj przed uruchomieniem” i czy baner się pojawia. Opcję C wykonać dopiero po pilocie [HOM-258](https://linear.app/pawel-linkshell-homelab/issue/HOM-258).

### Źródła: tag NFC

- Apple: [Skróty, automatyzacje osobiste](https://support.apple.com/guide/shortcuts/intro-to-personal-automation-apd690170742/ios) (wyzwalacz NFC, „Pytaj przed uruchomieniem”).
- Home Assistant: [Tagi NFC w aplikacji Companion](https://companion.home-assistant.io/docs/integrations/universal-links/) i [wyzwalacz Tag](https://www.home-assistant.io/integrations/tag/).
