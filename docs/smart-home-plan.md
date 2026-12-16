# Smart home: co jest w sieci i jak spiąć wszystko w Home Assistancie

> **Stan:** 14 listopada 2026 r., poprawiony 15 listopada o ustalenia z aplikacji i z etapu 1 ([HOM-262](https://linear.app/pawel-linkshell-homelab/issue/HOM-262)), 16 listopada o kanały radiowe i plan etapu 5 ([HOM-266](https://linear.app/pawel-linkshell-homelab/issue/HOM-266)). Zadanie: [HOM-261](https://linear.app/pawel-linkshell-homelab/issue/HOM-261). To przegląd i plan: agent niczego nie zmieniał na hubach, w aplikacjach ani w Home Assistancie. Zmiany w HA zrobił właściciel 15.11 (etap 1: Hue i Matter). Agent nie ma dostępu do aplikacji producentów ani do API Home Assistanta (token czeka na [HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)). Inwentaryzacja pochodzi z nasłuchu sieci domowej (mDNS: ogłoszenia urządzeń Matter, HomeKit, Thread) i z nazw urządzeń na routerze.

## W skrócie

- **Home Assistant 14.11 nie sterował żadnym urządzeniem domowym.** Nie było go w żadnej sieci Matter, a z rzeczy domowych miał tylko podgląd wizjera EZVIZ. Od 15.11 ma integrację Philips Hue (45 urządzeń) i integrację Matter z Matter Serverem (etap 1). Huba Aqara M3 i SmartGateway nikt jeszcze do niego nie dodał; same się nie pojawią.
- **Huby są w porządku i zostają** (Hue Bridge Pro, Aqara M3, IKEA DIRIGERA, HomePod mini). Każdy z nich umie udostępnić swoje urządzenia przez **Matter** kolejnemu „kontrolerowi”, czyli Home Assistantowi, bez odbierania ich aplikacji producenta i Apple Home. To główna droga.
- **Hub z AliExpressu („SmartGateway”, aplikacja Smart Life / Tuya) zostaje.** Działają na nim wentylatory sufitowe, pilot IR i naciskacze oczyszczacza Sharp (szczegóły niżej). Jego kanał Zigbee 11 zostaje: od 17.11 Wi-Fi stoi na kanale 6, więc 11 jest wolny (sekcja „Etap 5: kanały radiowe i sieci Thread”, decyzja 19.11).
- **Jedyny zewnętrzny kontroler to Apple Home.** Nie ma żadnego obcego systemu (Alexa, Google, SmartThings są niepołączone).
- **Zasada podziału pracy:** sceny i automatyzacje wewnątrz jednego systemu zostają tam, gdzie są (zwłaszcza ~300 w Aqara). Home Assistant robi to, czego żaden hub sam nie zrobi: automatyzacje między systemami, powiadomienia o sprzętach AGD, jeden panel z kafelkami dla całego domu. Każde urządzenie ma jednego właściciela automatyzacji.
- **Panel „Dom” w HA (etap 4, 19.11):** obszary jak w Aqara, kafelki per pomieszczenie, widok AGD; ściemniacze Hue sterują światłami pomieszczeń z HA (sekcja „Wynik etapu 4”).
- **Pralka i suszarka Samsung są w Home Assistancie lokalnie (16.11, LocalThings),** bez chmury i bez płatnego planu SmartThings, który Samsung wprowadza 15 grudnia 2026. HA wysyła na iPhone'a „Pranie skończone” i „Suszenie skończone” (sekcja „Wynik etapu 3”).
- **Zmywarka Electrolux jest w Home Assistancie przez chmurę producenta (16.11, Electrolux Status).** HA wysyła „Zmywanie skończone”. Od 17.11 w HA jest też piekarnik: push „Piekarnik nagrzany”, „Pieczenie skończone”, „Potrawa gotowa”. Żeby piekarnik nie gubił Wi-Fi, trzeba było zmienić ustawienia 2,4 GHz na routerze (sekcja „Piekarnik Electrolux”).

## Co jest w sieci (14.11.2026)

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

## Etap 5: kanały radiowe i sieci Thread

Stan 16.11.2026 ([HOM-266](https://linear.app/pawel-linkshell-homelab/issue/HOM-266)), dane ze zrzutów aplikacji od właściciela. Wi-Fi 2,4 GHz, Zigbee i Thread dzielą to samo pasmo. Nasza sieć Wi-Fi `pajaczek` (router ASUS) stoi na **kanale 1, 20 MHz**, czyli 2401–2423 MHz. To zasłania kanały Zigbee/Thread **11–14**. Sąsiedzi są słabi (−75…−95 dBm) i siedzą na kanałach Wi-Fi 4, 7–9 i 11.

| Sieć | Zigbee teraz | Thread teraz | Decyzja |
|---|---|---|---|
| Hue Bridge Pro | 25 ✅ | — | zostaje |
| Aqara M3 | 15 ✅ | 11 ✅ od 17.11 (AqaraHome-7d25, 3 urządzenia: 2× czujnik P2, zamek) | Zigbee i Thread zostają |
| SmartGateway | 11 ✅ od 17.11 | osobna sieć TMSthread_9c6f, kanał nieznany; urządzenia huba to Zigbee i IR, więc najpewniej pusta | **Zigbee zostaje na 11** (decyzja 19.11, było 11 → 20); sieć Thread zostaje, nie łączymy |
| IKEA DIRIGERA | nieznany (aplikacja nie pokazuje) | wspólna z Apple: MyHome1622209271, kanał nieznany | zostaje, nic nie zmieniamy |
| HomePod mini | — | MyHome1622209271 (sieć Apple) | zostaje; to docelowa wspólna sieć Thread |

**Decyzja 19.11.2026: Wi-Fi 2,4 GHz zostaje na kanale 6, kanały Zigbee się nie zmieniają: 11 (SmartGateway), 15 (Aqara), 25 (Hue).** Plan z 16.11 (Wi-Fi na kanale 1, SmartGateway 11 → 20) jest nieaktualny. Wi-Fi przeszło 17.11 na kanał 6 ([HOM-334](https://linear.app/pawel-linkshell-homelab/issue/HOM-334)). Kanał 6 to 2427–2447 MHz i zasłania Zigbee/Thread 16–19. Wszystkie nasze kanały 802.15.4 leżą poza nim: Zigbee 11, 15 i 25 oraz Aqara Thread 11, którego nie da się zmienić. Kanał 20 byłby gorszy, bo nakłada się na sąsiadów na kanałach Wi-Fi 7–9. Powrót Wi-Fi na kanał 1 zasłoniłby znowu 11–14, czyli SmartGateway i Aqara Thread. **Nie zmieniać kanału Wi-Fi 2,4 GHz z 6** bez nowego planu kanałów. DIRIGERA sama wybiera kanał, a aplikacja IKEA go nie pokazuje ani nie pozwala zmienić. Nie ruszamy jej; jeśli urządzenia IKEA zaczną gubić połączenie, wrócimy do tematu.

### Dlaczego tak

- **SmartGateway Zigbee 11 zostaje** (19.11). Przy Wi-Fi na kanale 6 kanał 11 jest wolny, więc zmiana nic nie daje, a niesie ryzyko: urządzenia na baterie mogą przegapić ogłoszenie nowego kanału i trzeba je budzić albo parować od nowa, a to psuje automatyzacje Tuya. Zmiana kanału w aplikacji (Smart Life → hub → „Modyfikuj”) zostaje w zapasie, gdyby Wi-Fi kiedyś musiało wrócić na kanał 1.
- **Aqara Zigbee 15 zostaje.** Kanał jest dobry. Aplikacja Aqara nie ma zmiany kanału (tylko przez zgłoszenie do pomocy technicznej Aqara), a użytkownicy forum piszą, że po zmianie trzeba parować urządzenia od nowa. Przy ~300 scenach to zakazane (zasada HOM-11).
- **Aqara Thread 11 zostaje.** Przy Wi-Fi na kanale 1 był to zły kanał, przy kanale 6 jest wolny. Zmiany nie da się zrobić w aplikacji; zmiana przez pomoc techniczną Aqara grozi ponownym parowaniem czujników P2 i zamka, a sceny Aqara z nich korzystają. Wracamy do tematu tylko, gdy te urządzenia zaczną gubić połączenie.
- **Nie łączymy M3 z siecią Apple.** Aqara nie daje opcji „dołącz do innej sieci Thread” po pierwszej konfiguracji. Dane sieci Apple M3 pobiera z pęku kluczy iOS tylko przy dodawaniu huba. Jedyne opisane sposoby to usunąć hub i dodać go od nowa (wszystkie sceny i urządzenia M3 do odtworzenia) albo przenosić urządzenia ręcznie. Recenzja z kwietnia 2026 r. (firmware 4.2.18) opisuje, że M3 nie dołączył do sieci HomePoda i trzeba było go konfigurować od nowa. Thread 1.4 w M3 nie jest potwierdzony przez Aqarę (tylko pojedyncze relacje z forum). Ryzyko dla Apple Home jest realne, a korzyść (3 urządzenia w jednej siatce) mała.
- **Nie łączymy SmartGateway z siecią Apple.** Smart Life nie ma takiej opcji, a urządzenia huba to Zigbee i IR, więc sieć TMSthread jest najpewniej pusta i połączenie nic nie da. Pusta sieć Thread prawie nie przeszkadza.
- **Sieć Apple zostaje, jak jest.** HomePod sam wybiera kanał i nie da się go zmienić. DIRIGERA już w niej jest.
- **Preferowana sieć Thread w HA: MyHome1622209271.** Ustawienie jej w HA nic nie zmienia po stronie Apple (aplikacja HA na iPhonie kopiuje dane sieci z pęku kluczy do HA). Dzięki temu nowe urządzenia Thread dodawane przez HA trafią do sieci Apple i nie powstanie czwarta sieć. Dane sieci (klucz) zostają w HA i w iOS; nigdzie ich nie wklejamy.
- **Nowe urządzenia Thread** dodawać przez Apple Home albo HA (sieć MyHome), nie przez aplikację Aqara ani Smart Life.
- **Hue Bridge Pro** ma adres `.127` z puli DHCP. Rezerwacja nie jest potrzebna: integracja Hue w HA znajduje mostek przez mDNS i sama poprawia adres, gdy się zmieni.

### Kroki dla właściciela: etap 5 (od najmniej ryzykownych)

Pełne kroki są w komentarzu „Dla właściciela” w [HOM-266](https://linear.app/pawel-linkshell-homelab/issue/HOM-266). Kolejność:

1. **HA: preferowana sieć Thread = MyHome1622209271** (bez ryzyka; Apple Home niczego nie widzi). **Zrobione 19.11:** dane sieci zaimportowane z iPhone'a, MyHome w „Moja sieć” z 2 routerami granicznymi (DIRIGERA, HomePod Kitchen).
2. ~~SmartGateway: kanał Zigbee 11 → 20~~ **odwołane 19.11**: Wi-Fi zostaje na kanale 6, kanał 11 jest wolny.
3. **Aqara Thread:** nic nie robić. Wrócić do tematu tylko, gdy czujniki P2 albo zamek będą gubić połączenie.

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
| **Philips Hue** (Bridge Pro) | wbudowana integracja **Philips Hue** (HA wykrył mostek; zatwierdzenie przyciskiem na mostku). **Zrobione 15.11: 45 urządzeń.** W ustawieniach mostka nie ma pozycji Matter; połączenia z Apple Home, Alexą i Google są w aplikacji Hue: Ustawienia → Inteligentny dom | tak | **zostaje** | pełne wsparcie: światła, sceny Hue, czujniki ruchu, przyciski jako wyzwalacze. Lepsza niż Matter (więcej funkcji) |
| **Aqara** (M3, 100+ urządzeń) | **Matter** z mostu M3 jako dodatkowy kontroler ([analiza HOM-11](aqara-home-assistant.md), pilot [HOM-258](https://linear.app/pawel-linkshell-homelab/issue/HOM-258)) | tak | **zostaje** | sceny Aqara nietknięte. Firmware 4.5.90 spełnia wymóg (≥ 4.3.4). M3 jest w Apple Home przez HomeKit, a Matter to osobna droga, więc dodanie HA nie rusza Apple Home |
| **IKEA** (DIRIGERA, kuchnia) | **Matter**: w IKEA Home „most Matter”, kod parowania, w HA „Dodaj urządzenie → Matter” | tak | **zostaje** | urządzenia Thread za DIRIGERĄ mogą się nie pokazać (zgłoszenie z 2025 r.), Zigbee się pokazują. Przenoszenie kuchni na inny hub nic nie daje |
| **Hub z AliExpressu** (SmartGateway = „Matter ZigBee Hub HALL” w aplikacji **Smart Life**) | **Tuya** (wbudowana integracja jest chmurowa, lokalnie wymaga dodatku społeczności; wybór w etapie 2): potrzebna, bo Matter w Smart Life nie obejmuje urządzeń Zigbee ani IR | chmura | **zostaje** | urządzenia Tuya **działają**: pilot IR TV (zasilany z USB telewizora, offline przy wyłączonym TV: tak ma być), 2 wentylatory sufitowe (w aplikacji „Hue Tento”; steruje nimi włącznik Aqara „Light Switch Point Living Room” przez automatyzacje w chmurze) i naciskacze przycisków przy oczyszczaczu Sharp KC-D50EU-W. Po migracji powiązanie włącznik Aqara → wentylator ma działać w HA lokalnie. Kanał Zigbee 11 zostaje, bo Wi-Fi jest na kanale 6 ([HOM-266](https://linear.app/pawel-linkshell-homelab/issue/HOM-266)) |
| **Apple Home** (HomePod mini) | nic nie przenosimy; integracja **HomeKit Bridge** wystawia do Apple Home urządzenia Aqara z HA (most „HA Aqara”, decyzja 16.11, [HOM-289](aqara-home-assistant.md#aqara-w-apple-home-przez-home-assistanta-hom-289)); Hue i DIRIGERA zostają natywnie; później ewentualnie inne encje (np. stan pralki, lodówki) | tak | **zostaje** | HomePod to też router brzegowy Thread i dostęp do domu poza domem. Do Apple Home wystawiać tylko to, czego tam jeszcze nie ma, inaczej pojawią się duplikaty |
| **EZVIZ** (wizjer) | obraz tylko na Homepage, bez HA ([HOM-1422](https://linear.app/pawel-linkshell-homelab/issue/HOM-1422)); opcjonalnie wbudowana integracja **EZVIZ** dla zdarzenia „dzwonek” | chmura | — | zdarzenie dzwonka w HA = powiadomienie z obrazem z kamery |
| **LG** (lodówka) | wbudowana integracja **LG ThinQ** (od HA 2024.11), osobisty token z `connect-pat.lgthinq.com`. Przeniesione do [HOM-288](https://linear.app/pawel-linkshell-homelab/issue/HOM-288) | chmura (powiadomienia push) | brak huba | drzwi otwarte, temperatury, tryby |
| **Samsung** (pralka, suszarka) | dodatek z HACS **LocalThings** (lokalnie, po adresie IP); wbudowana integracja SmartThings odpada (płatna od 15.12.2026) | sieć domowa | brak huba | stan, postęp, czas do końca, drzwi; powiadomienia o końcu prania i suszenia (16.11) |
| **Electrolux** (zmywarka, piekarnik) | dodatek społeczności z HACS „Electrolux Status” (albaintor), **zmywarka dodana 16.11, piekarnik 17.11** | chmura | brak huba | nieoficjalny, zakres zależy od modelu. Na start tylko odczyt: stan, czas do końca, powiadomienie o końcu |

### SmartThings: decyzja przed 15 grudnia 2026

Samsung ogłosił (4.11.2026), że po **15 grudnia 2026** obecna integracja przestaje działać, a nowa wymaga płatnego planu deweloperskiego. Dokumentacja HA podaje „Personal Plan” za 4,99 USD miesięcznie. Plany są dostępne tylko w części krajów; czy w Polsce i za ile, trzeba sprawdzić w aplikacji SmartThings. Wydanie HA z 2 grudnia przestaje pozwalać na konfigurację starej integracji.

| Wariant | Koszt | Co daje |
|---|---|---|
| **1. Gniazdka z pomiarem mocy** (Aqara, już są w domu) pod pralką i suszarką | 0 zł | HA wykrywa koniec prania po spadku poboru mocy i wysyła powiadomienie. Bez zdalnego startu i bez programu |
| 2. Płatny plan Samsunga + integracja SmartThings | ok. 5 USD/mies. | stan, program, postęp, czas do końca |
| 3. Bez integracji | 0 zł | powiadomienia tylko z aplikacji SmartThings |

Pierwotna rekomendacja to wariant 1. Okazało się jednak, że pralka i suszarka są na jednym gniazdku, więc z pomiaru mocy nie da się rozróżnić, które urządzenie skończyło.

**Decyzja (16.11.2026): żaden z trzech wariantów, tylko LocalThings.** Dodatek z HACS rozmawia z pralką i suszarką bezpośrednio w sieci domowej, bez konta i bez chmury Samsunga, za 0 zł. Daje więcej niż wariant 1 (program, czas do końca, drzwi). Płatny plan Samsunga nie jest potrzebny; integrację SmartThings w HA można usunąć, gdy przestanie działać.

## Plan etapami

| Etap | Co | Kto | Czas | Zadanie |
|---|---|---|---|---|
| 0 | Ten przegląd; poprawka mapy adresów (hub M3 na `.62`) | agent | — | [HOM-261](https://linear.app/pawel-linkshell-homelab/issue/HOM-261) |
| 1 | **Szybkie i bez ryzyka:** Hue (**zrobione 15.11**, 45 urządzeń), integracja Matter w HA (**zrobione 15.11**, Matter Server), LG ThinQ (przeniesione do [HOM-288](https://linear.app/pawel-linkshell-homelab/issue/HOM-288)) | właściciel | — | [HOM-262](https://linear.app/pawel-linkshell-homelab/issue/HOM-262) |
| 2 | **Matter z hubów:** Aqara M3 (pilot HOM-258, **zrobione 15.11**), DIRIGERA (**zrobione 16.11**), SmartGateway (urządzenia Tuya przez integrację Tuya, **zrobione 16.11**); po każdym sprawdzony Apple Home i aplikacja producenta. Wynik: sekcja „Wynik etapu 2: DIRIGERA i Tuya” | właściciel, ok. 15 min na hub | zrobione | [HOM-258](https://linear.app/pawel-linkshell-homelab/issue/HOM-258), [HOM-263](https://linear.app/pawel-linkshell-homelab/issue/HOM-263) |
| 3 | **AGD:** pralka i suszarka Samsung lokalnie przez LocalThings (**zrobione 16.11**, bez planu SmartThings), zmywarka (**zrobione 16.11**) i piekarnik (**zrobione 17.11**) Electrolux przez Electrolux Status | właściciel + agent | zrobione | [HOM-264](https://linear.app/pawel-linkshell-homelab/issue/HOM-264) |
| 4 | **HA jako mózg domu:** pomieszczenia (te same nazwy co w Aqara), panel „Dom” z kafelkami per pomieszczenie, powiadomienia (pranie, zmywarka, drzwi lodówki, dzwonek), pierwsze automatyzacje między systemami, opcjonalnie HomeKit Bridge. **19.11:** obszary i panel przygotowane, automatyzacja ściemniaczy Hue i decyzja o HomeKit Bridge spisane (sekcja „Wynik etapu 4”) | agent + właściciel | — | [HOM-265](https://linear.app/pawel-linkshell-homelab/issue/HOM-265); łączy się z panelem „Dom” dla rodziny ([HOM-245](https://linear.app/pawel-linkshell-homelab/issue/HOM-245)) |
| 5 | **Porządki (zrobione 19.11):** kanały spisane 16.11; Wi-Fi zostaje na kanale 6, kanały Zigbee bez zmian (SmartGateway 11), preferowana sieć Thread w HA = MyHome; sieci Thread nie łączymy (sekcja „Etap 5”) | właściciel + agent | — | [HOM-266](https://linear.app/pawel-linkshell-homelab/issue/HOM-266) |

Agent zmienia HA tylko przez bramkę `ha-admin` i tylko operacjami z jej listy ([HOM-354](https://linear.app/pawel-linkshell-homelab/issue/HOM-354), obszary i panel „Dom” od [HOM-265](https://linear.app/pawel-linkshell-homelab/issue/HOM-265)). Każde poszerzenie tej listy to decyzja właściciela (scalenie PR). Automatyzacje wkleja właściciel.

## Ryzyka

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

## Kroki dla właściciela: etap 1 (Hue i Matter wykonane 15.11, LG w HOM-288)

0. **Sprawdzić kontrolery Matter** (2 min, do tabeli wyżej): w aplikacji Hue: Ustawienia → Inteligentny dom (połączenia z Apple Home, Alexą i Google; w Ustawienia → Hue Bridges → [mostek] nie ma pozycji Matter); w IKEA Home: Integracje → „Produkty Zigbee — Połączenie z systemami Matter”; w Aqara Home: Hub M3 → Ekosystemy Matter innych firm. Zapisać nazwy połączonych ekosystemów. Hub z AliExpressu jest w aplikacji Smart Life.
1. **Hue:** HA → Ustawienia → Urządzenia i usługi. Na górze „Wykryto: Philips Hue” → Skonfiguruj → nacisnąć przycisk na mostku → przypisać urządzenia do pomieszczeń.
2. **Matter:** HA → Ustawienia → Urządzenia i usługi → Dodaj integrację → **Matter** → zgodzić się na instalację Matter Server.
3. **LG ThinQ** (przeniesione do [HOM-288](https://linear.app/pawel-linkshell-homelab/issue/HOM-288)): w przeglądarce `https://connect-pat.lgthinq.com` → zalogować się kontem LG → utworzyć token (wszystkie uprawnienia odczytu i sterowania lodówką). HA → Dodaj integrację → **LG ThinQ** → wkleić token. Token nie trafia do repo ani na czat.

Etap 2 (Aqara) opisuje [pilot HOM-258](aqara-home-assistant.md); DIRIGERA tak samo: kod parowania Matter z aplikacji IKEA, w aplikacji Home Assistant na iPhonie „Dodaj urządzenie → Matter”. Urządzenia SmartGateway idą przez integrację Tuya (Matter w Smart Life nie obejmuje Zigbee ani IR).

## Wynik etapu 2: DIRIGERA i Tuya (HOM-263, 16.11.2026)

Właściciel dodał 16.11 hub IKEA DIRIGERA do Home Assistanta przez Matter i konto Smart Life (SmartGateway) przez wbudowaną integrację Tuya. IKEA Home smart, aplikacja Dom (urządzenia IKEA) i Smart Life działają po zmianie jak przedtem.

| Sprawdzenie | Wynik |
|---|---|
| Fabric HA `523FC0F81E11FC07` na DIRIGERZE `.251` (mDNS, 16.11) | **jest** (węzeł 2; na M3 `.62` węzeł 1). DIRIGERA ma teraz trzech kontrolerów: Apple Home `5ECD28FFAF1A960F`, systemowy iOS `5142C51E5CEFF72F` i HA |
| SmartGateway `.240` w Matter | nadal tylko Smart Life (`AADC8211D3FF1B01`); tak ma być, bo HA bierze jego urządzenia z chmury Tuya, nie przez Matter |
| Urządzenia w HA → Matter | 84 → **106** (+22), 717 encji |
| IKEA według inwentarza ([HOM-267](https://linear.app/pawel-linkshell-homelab/issue/HOM-267)) | 23 wpisy, ale to hub i 21 urządzeń: czujnik ruchu VALLHORN jest w eksporcie DIRIGERY dwa razy (czujnik ruchu i czujnik światła, ten sam numer seryjny). W HA → Matter jest **komplet** (sprawdzone 25.11, [HOM-483](https://linear.app/pawel-linkshell-homelab/issue/HOM-483)): most DIRIGERA i 21 urządzeń, numery seryjne zgodne z inwentarzem, wszystkie włączone i w obszarze Kitchen. Nic nie brakuje |
| Tuya w HA (16.11, dane od właściciela) | 54 urządzenia = 42 wyłączone duchy Aqara + 12 włączonych (w inwentarzu 11 prawdziwych urządzeń; dodatkowy wpis to scena „Tap-to-Run”). Encje mają: hub „Matter ZigBee Hub HALL” (1), 3 naciskacze „Sharp” (po 1 encji: oczyszczanie i nawilżanie auto, tylko oczyszczanie, wyłącz) i scena „włącz światło Pro” (Tuya Scene). **Bez encji** (nie są wystawiane): pilot IR Pro i Remote Controller IR+RF w salonie, wentylator „Hue Tento Color Right Liv” (Fan Light), „Light ON/OFF/Fan OFF Left” oraz „Speed 1/2, 3/4, 5/6 – Left Fan”: to znany limit, że integracja Tuya nie wystawia pilotów IR i urządzeń uczonych przez IR. Obejście: sceny „Tap-to-Run” w Smart Life pojawiają się w HA jako encje Tuya Scene |

### Porównanie HA z inwentarzem (HOM-483, 25.11.2026)

Agent odczytał rejestr urządzeń HA przez bramkę `ha-admin` ([HOM-354](https://linear.app/pawel-linkshell-homelab/issue/HOM-354)) i zestawił go z eksportami inwentarza z 14–15.11.

| System | Inwentarz | HA | Różnice |
|---|---|---|---|
| IKEA (DIRIGERA, Matter) | 21 urządzeń + hub (23 wpisy, VALLHORN liczony dwa razy) | most „DIRIGERA” + 21 urządzeń: 8 zasilaczy TRADFRI (6 × 10 W, 2 × 30 W), 8 ściemniaczy RODRET, 4 czujniki drzwi PARASOLL, czujnik ruchu VALLHORN | **brak**; numery seryjne i nazwy zgodne, wszystkie włączone |
| IKEA poza DIRIGERĄ | — | „IKEA Tradfri Working Room” przez most **Hue** (integracja Hue) | nie jest błędem: ta żarówka jest sparowana z Hue Bridge, więc liczy się w Hue, nie w DIRIGERZE |
| Tuya (SmartGateway, chmura) | 53 wpisy = 11 urządzeń + 42 duchy Aqara | 54 urządzenia = 11 urządzeń + scena „włącz światło Pro” (Tap-to-Run) + 42 duchy Aqara | tylko scena (w HA jako urządzenie typu usługa); 11 urządzeń zgodnych z nazwami z inwentarza |
| Duchy Aqara pod Tuya | 36 × Wall Outlet H2 EU, 2 × Light Switch H2, 2 × Wireless Remote Switch, 2 × Temp/Humidity Sensor | te same 42 urządzenia, **wszystkie wyłączone** (całe urządzenie, `disabled_by: user`) | brak; nie trafią do mostka „HA Aqara” ani do Apple Home |

Encje mają tylko 4 z 11 urządzeń Tuya (hub, 3 naciskacze Sharp) i scena; piloty IR i wentylatory uczone przez IR nie mają encji (limit integracji Tuya, opisany wyżej). Porównanie powtórzyć po porządkach Tuya ([HOM-266](https://linear.app/pawel-linkshell-homelab/issue/HOM-266)) i po każdym nowym urządzeniu IKEA lub Tuya.

**Uwaga: duchy Aqara pod Tuya.** Konto Smart Life ma 53 wpisy: 11 prawdziwych urządzeń Tuya i 42 stare wpisy urządzeń Aqara (głównie Wall Outlet H2 EU, do tego Wireless Remote Switch, Light Switch H2 EU i czujniki temperatury i wilgotności; wszystkie offline), kiedyś sparowanych z SmartGateway. Aplikacja Smart Life ich nie pokazuje („Urządzenie zostało usunięte”), ale chmura Tuya je wciąż zwraca, a integracja Tuya w HA kopiuje całe konto. HA pozwala je tylko **wyłączyć**, nie usunąć, więc właściciel wyłączył te encje zbiorczo (HA → Encje → filtr integracji Tuya); 25.11 rejestr HA pokazuje wszystkie 42 urządzenia jako wyłączone przez użytkownika (całe urządzenie, nie tylko encje, [HOM-483](https://linear.app/pawel-linkshell-homelab/issue/HOM-483)). Wpisy zostaną w HA jako wyłączone, dopóki chmura Tuya je zwraca. Po usunięciu duchów w chmurze (porządki Tuya w [HOM-266](https://linear.app/pawel-linkshell-homelab/issue/HOM-266)) można je usunąć w HA.

**Uwaga: mostek HomeKit „HA Aqara”.** Lista encji mostka powstaje z szablonu po `integration_entities('matter')` ([HOM-289](aqara-home-assistant.md#aqara-w-apple-home-przez-home-assistanta-hom-289)). Od 16.11 w Matter są też encje IKEA, więc szablon bierze tylko urządzenia, których producent to Aqara ([HOM-325](https://linear.app/pawel-linkshell-homelab/issue/HOM-325)); inaczej IKEA pojawiłaby się w Apple Home dwa razy: natywnie i przez mostek. Kopie Aqara pod Tuya muszą zostać wyłączone z tego samego powodu.

## Wynik etapu 3: pralka, suszarka i zmywarka (HOM-264, 16.11.2026)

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

### Zmywarka Electrolux (HOM-333)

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

### Piekarnik Electrolux (HOM-334)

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

> Automatyzacje poniżej (pranie, suszenie, zmywanie, piekarnik, ściemniacze) zapisuje agent z `deploy/bramka/automatyki/*.json` poleceniem `ha-admin automatyka <nazwa>` ([HOM-421](https://linear.app/pawel-linkshell-homelab/issue/HOM-421)); plik JSON w repozytorium jest źródłem, YAML w tym dokumencie to opis.

## Wynik etapu 4: pomieszczenia, panel „Dom” i pierwsza automatyzacja ([HOM-265](https://linear.app/pawel-linkshell-homelab/issue/HOM-265), 19.11.2026)

Agent zmienia HA przez bramkę `ha-admin` (port 8206, [bramka-podgladu.md](bramka-podgladu.md)). HOM-265 dodaje do niej wąskie operacje: nowy obszar, obszar i nazwa urządzenia oraz zapis jednego panelu `dashboard-dom`. Automatyzacji agent nie zapisuje; YAML wkleja właściciel. Skrypt: `.ai/modules/homeassistant/kod/dom.py` (`plan`, `obszary --zapisz`, `panel --zapisz`).

### Pomieszczenia

Obszary w HA mają te same nazwy co pokoje w Aqara („My Home Aqara”): Living room, Kitchen, Dining room, Hall, Working room, Bedroom, Bathroom, Balcony, a do tego nowy **Outdoor** (2 czujniki temperatury na zewnątrz).

Skąd obszar:

- **Aqara:** numer seryjny urządzenia w HA to identyfikator z Aqara bez `lumi.`, więc pokój pochodzi z inwentarza Aqara. Pokój „Mobile” w Aqara nie jest miejscem; wtedy pokój wynika z końcówki nazwy („… Kitchen”). Urządzenia Aqara bez własnej nazwy w HA dostają nazwę z Aqara.
- **IKEA (DIRIGERA):** lampy pod szafkami → Kitchen; Tradfri w pokoju do pracy zostaje w Working room.
- **AGD:** pralka i suszarka → Hall (tam stoją, gniazdko „Wall Outlet Washing Machine Hall”), zmywarka i piekarnik → Kitchen.
- **Hue i Tuya** miały obszary już wcześniej.

Wynik planu 19.11: 108 zmian. Bez obszaru zostają tylko usługi (HA, Matter Server, LocalThings, Electrolux Status, strefy Hue itp.), telefony i scena Aqara „Włącz gniazdka”. Wyłączone duchy Tuya (42) pomija.

### Panel „Dom”

Adres: `http://192.168.51.11/dashboard-dom` (pozycja „Dom” w menu bocznym HA i w aplikacji Home Assistant na iPhonie). Tylko wbudowane karty (widok „sekcje”, nagłówek, kafelek), bez dodatków z HACS.

- **Widok „Dom”:** po jednej sekcji na pomieszczenie. Nagłówek z temperaturą i wilgotnością; kafelki „Światło” (światło pomieszczenia z [HOM-357](https://linear.app/pawel-linkshell-homelab/issue/HOM-357), razem z przekaźnikiem), rolety i ogrzewanie. Dotknięcie nagłówka otwiera pokój.
- **Widok pokoju:** Światła (pojedyncze lampy z jasnością), Rolety i urządzenia, Gniazdka, Czujniki (drzwi, zalanie, ruch, temperatura).
- **Widok „AGD”:** postęp i koniec pralki, suszarki, zmywarki i piekarnika.
- **Pomijane:** przekaźniki Aqara (zasilają lampy Hue albo Roombę, suszarkę do butów, wentylatory; kafelek obok światła pomieszczenia tylko by mylił), grupy pomieszczeń Hue i encje diagnostyczne.

Panel jest w HA pod tym samym adresem, więc nie dostaje osobnego kafelka w Homepage; kafelek Home Assistant już jest. Panel dla rodziny z innymi usługami to [HOM-245](https://linear.app/pawel-linkshell-homelab/issue/HOM-245).

Odtworzenie po zmianach w domu (nowe urządzenie, nowy pokój): `python3 .ai/modules/homeassistant/kod/dom.py plan`, potem `obszary --zapisz` i `panel --zapisz`. Ręczne zmiany panelu w HA skrypt nadpisuje.

### Jeden właściciel automatyzacji na urządzenie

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

### HomeKit Bridge: decyzja

Zostaje wariant B z [HOM-289](https://linear.app/pawel-linkshell-homelab/issue/HOM-289) i szablon z [HOM-325](https://linear.app/pawel-linkshell-homelab/issue/HOM-325) ([aqara-home-assistant.md](aqara-home-assistant.md)): przez most „HA Aqara” do Apple Home idą tylko urządzenia Aqara. Hue i IKEA są w Apple Home natywnie przez swoje huby.

- **Światła pomieszczeń HA („Światło <pokój>”) nie idą do Apple Home.** Lampy Hue i przekaźniki Aqara już tam są; trzecia kopia tego samego światła dawałaby duplikaty w Siri i w pokojach Dom.
- **Panel „Dom” i automatyzacje HA nie potrzebują mostu:** działają w HA i w aplikacji Home Assistant.
- **Nowe urządzenia Aqara:** po dodaniu urządzenia ponownie wygenerować listę encji szablonem z HOM-325 (lista jest statyczna).
- Pełny most (wszystkie encje HA) odrzucony: limit 150 encji na most, duplikaty Hue/IKEA i drugi właściciel tych samych urządzeń w Apple Home.

## Źródła

- Nasłuch mDNS z CT 103 (`_matter._tcp`, `_hap._tcp`, `_meshcop._udp`, `_hue._tcp`, `_ihsp._tcp`, `_aqara._tcp`) i nazwy z routera, 14.11.2026.
- Home Assistant: [Matter](https://www.home-assistant.io/integrations/matter/), [Philips Hue](https://www.home-assistant.io/integrations/hue/), [LG ThinQ](https://www.home-assistant.io/integrations/lg_thinq/), [SmartThings](https://www.home-assistant.io/integrations/smartthings) (ostrzeżenie o planie płatnym), [HomeKit Bridge](https://www.home-assistant.io/integrations/homekit/), [Tuya](https://www.home-assistant.io/integrations/tuya/).
- SmartThings: [zmiany integracji z Home Assistantem](https://community.smartthings.com/t/changes-to-the-smartthings-integration-for-home-assistant-what-s-happening-and-what-you-need-to-do/311942) (4.11.2026; daty 2.12 i 15.12.2026).
- IKEA: [DIRIGERA jako most Matter](https://www.ikea.com/gb/en/customer-service/knowledge/articles/2eg36928-3bd6-41b0-gd1d-2eg1c8d3g8e9.html); zgłoszenie o urządzeniach Thread za DIRIGERĄ: [home-assistant/core#160196](https://github.com/home-assistant/core/issues/160196).
- Hue Bridge Pro w HA: [poprawka wykrywania BSB003](https://github.com/home-assistant/core/pull/151411) (wrzesień 2025).
- Kanały i sieci Thread (etap 5): forum Aqara: [dołączanie M3 do sieci Thread Apple](https://forum.aqara.com/t/join-m3-to-apple-thread/1070), [Thread 1.4 w hubach](https://forum.aqara.com/t/updating-hubs-to-support-thread-1-4/225527), [zmiana kanału Zigbee w M3](https://forum.aqara.com/t/changing-zigbee-channel-on-m3/208012); [recenzja M3 (The Review Bench, kwiecień 2026)](https://thereviewbench.com/reviews/aqara-m3-hub-review/); Tuya: [kiedy bramka zmienia kanał Zigbee](https://support.tuya.com/en/help/_detail/K9i6bvsgi445r).
- Samsung lokalnie: [LocalThings](https://github.com/mbillow/localthings) (OCF, CoAP po DTLS; w domyślnej liście HACS).
- Electrolux: [Electrolux Status (albaintor)](https://github.com/albaintor/homeassistant_electrolux_status).
