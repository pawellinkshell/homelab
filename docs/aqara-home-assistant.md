# Aqara M3 i Home Assistant: jak połączyć bez utraty scen

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-11](https://linear.app/pawel-linkshell-homelab/issue/HOM-11). Analiza i rekomendacja; pilot z 15 listopada opisano niżej („Wynik pilota”). Agent nie ma dostępu do aplikacji Aqara Home, Apple Home ani do API Home Assistanta (token dla agentów czeka na [HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)), więc punkty „do sprawdzenia” wykonuje właściciel w pilocie (niżej).

## Warunek twardy

W Aqara Home są setki scen i automatyzacji. **Żadna ścieżka nie może wymagać usunięcia urządzeń z huba M3, resetu huba ani przepinania czujników.** Sceny i automatyzacje Aqara odwołują się do urządzeń zapisanych w hubie: urządzenie usunięte z M3 i sparowane gdzie indziej to w Aqara nowe urządzenie, a każda scena, która go używała, traci wyzwalacz albo akcję.

## Stan dziś

- Hub **Aqara M3**: koordynator Zigbee wszystkich czujników i przełączników Aqara, router brzegowy Thread, kontroler i most Matter, nadajnik IR. Automatyzacje Aqara wykonuje lokalnie sam hub, jeśli ich wyzwalacze i akcje są lokalne.
- Hub jest też w **Apple Home** (przez HomeKit, potwierdzone 14.11 z sieci).
- **Home Assistant** (VM 100, `192.168.51.11`, [katalog usług](service-addresses.md)) nie ma dziś żadnej integracji Aqara. Ma tylko webhooki i czujniki z innych usług (raport poczty, terminy z dokumentów, wizjer EZVIZ). Czy jest zainstalowana aplikacja Matter Server: do sprawdzenia.

## Porównanie ścieżek

| Ścieżka | Sceny Aqara | Apple Home | Lokalnie (bez internetu) | Co widzi HA | Ocena |
|---|---|---|---|---|---|
| **A. Most Matter z M3** (Aqara: Hub M3 → Ustawienia → Ekosystemy Matter innych firm → kod parowania; HA: integracja Matter) | **zostają** — hub dalej jest koordynatorem, HA dostaje tylko dodatkowy dostęp | zostaje, jeśli M3 udostępnia most kilku kontrolerom naraz (Matter z założenia to umożliwia; dla M3 do potwierdzenia w pilocie) | tak | czujniki ruchu, kontaktronowe, temperatury i wilgotności, światła, gniazdka, klimatyzator przez IR jako termostat; wybrane sceny Aqara jako wirtualne gniazdko Matter | **rekomendowana** |
| B. HomeKit Controller (HA: integracja HomeKit Device, kod HomeKit huba) | zostają | **traci**: urządzenie HomeKit ma tylko jednego kontrolera, trzeba usunąć M3 z Apple Home, więc giną automatyzacje w Apple Home, które go używają | tak | najwięcej atrybutów czujników; przyciski jako wyzwalacze automatyzacji | tylko gdy Apple Home przestaje być potrzebny |
| C. Chmura Aqara (dodatek HACS „Aqara Devices” + Aqara Open API, konto deweloperskie) | zostają | zostaje | **nie**: wszystko przez serwery Aqara, limity zapytań API | dużo typów urządzeń, kamery i FP2 | zapas, gdy A nie pokaże jakiegoś urządzenia |
| D. Zigbee od nowa (własny koordynator USB, ZHA lub Zigbee2MQTT) | **giną**: każde urządzenie trzeba usunąć z M3 i sparować w HA | traci urządzenia Aqara | tak | pełna kontrola | **odrzucona** — łamie warunek twardy |
| E. Modyfikacja oprogramowania huba (np. AqaraGateway, XiaomiGateway3) | ryzyko utraty | ryzyko | tak | zależnie od projektu | **odrzucona** — M3 nie jest wspierany, zmiana na urządzeniu, utrata gwarancji |

Ścieżki A i B można łączyć (społeczność tak robi), ale B nadal wymaga usunięcia huba z Apple Home, więc łączenie ma sens dopiero, gdy Apple Home nie jest potrzebny.

## Ryzyka ścieżki A

| Ryzyko | Skutek | Jak ograniczyć |
|---|---|---|
| M3 nie pozwala udostępnić mostu drugiemu kontrolerowi albo dodanie do HA odpina Apple Home | automatyzacje Apple Home przestają działać | pilot krok 1: zapisać, jak hub jest w Apple Home; po dodaniu do HA sprawdzić Apple Home; cofnięcie niżej |
| Most Matter nie pokazuje części urządzeń lub atrybutów (bateria, czułość ruchu, zdarzenia przycisków, FP2, kamery) | HA widzi mniej niż Aqara | lista braków z pilota; dla brakujących: ścieżka C tylko do odczytu albo zostawić je w Aqara |
| Matter wymaga IPv6 (multicast) w sieci domowej i aplikacji Matter Server w HA | parowanie się nie udaje | HA OS ma IPv6 włączone domyślnie; sprawdzić w HA: Ustawienia → System → Sieć |
| Automatyzacje w HA zaczynają sterować tymi samymi urządzeniami co sceny Aqara | dwie automatyki walczą o jedno światło | zasada: **sceny i automatyzacje zostają w Aqara**; w HA na start tylko odczyt i powiadomienia, nowe automatyzacje HA tylko dla urządzeń, których Aqara nie steruje |
| Firmware M3 starszy niż 4.3.4 | brak rozszerzonego mostu Matter (scen i IR) | aktualizacja huba w Aqara Home (sceny zostają, ale przed aktualizacją zrobić krok „kopia” niżej) |
| Hub M3 padnie | ani Aqara, ani HA nie sterują urządzeniami | bez zmian względem dziś: to ryzyko istnieje już teraz |

Kopia: Aqara nie ma eksportu scen do pliku. Przed pilotem warto zrobić zrzuty ekranu listy scen i automatyzacji (Aqara Home → Automatyzacje) i sprawdzić, że konto Aqara ma włączoną kopię w chmurze huba (Hub M3 → Ustawienia → kopia i przywracanie, jeśli jest dostępna w danej wersji aplikacji). Pilot sceny nie dotyka, więc to tylko zabezpieczenie na wszelki wypadek.

## Rekomendacja

**Ścieżka A: most Matter z M3 do Home Assistanta jako dodatkowy kontroler.** Hub M3 zostaje jedynym koordynatorem Zigbee i jedynym miejscem scen; HA dostaje dostęp do tych samych urządzeń przez sieć lokalną. Apple Home zostaje bez zmian, jeśli pilot potwierdzi współdzielenie mostu. Ścieżki B i C to zapas: B dopiero po rezygnacji z Apple Home, C tylko dla urządzeń, których A nie pokaże. D i E odrzucone.

## Pilot (właściciel, ok. 30 min, [HOM-258](https://linear.app/pawel-linkshell-homelab/issue/HOM-258))

1. **Przed:** w Apple Home zapisać, czy M3 jest jako „Hub M3” (HomeKit) czy jako most Matter, i zrobić zrzut ekranu listy automatyzacji Apple Home. W Aqara Home zapisać wersję firmware M3 (wymagane co najmniej 4.3.4) i zrobić zrzuty listy scen.
2. W HA: Ustawienia → Urządzenia i usługi → Dodaj integrację → **Matter** (doinstaluje aplikację Matter Server, jeśli jej nie ma).
3. W Aqara Home: Hub M3 → Ustawienia → **Ekosystemy Matter innych firm** → wygenerować kod parowania. W aplikacji Home Assistant na iPhonie (z Bluetoothem): Ustawienia → Urządzenia i usługi → Dodaj urządzenie → Matter → wpisać kod.
4. **Po:** w Aqara Home sceny i automatyzacje są na miejscu i działają (wyzwolić 2–3 ręcznie); w Apple Home urządzenia Aqara odpowiadają i automatyzacje są na liście; w HA pojawił się most z urządzeniami. Zapisać, których urządzeń lub atrybutów brakuje.

## Wynik pilota (15.11.2026, [HOM-258](https://linear.app/pawel-linkshell-homelab/issue/HOM-258))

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

## Aqara w Apple Home przez Home Assistanta ([HOM-289](https://linear.app/pawel-linkshell-homelab/issue/HOM-289))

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

## Światła pomieszczeń z odcinaniem zasilania ([HOM-357](https://linear.app/pawel-linkshell-homelab/issue/HOM-357))

Lampy Hue są zasilane przez przekaźniki Aqara. Gdy światło jest wyłączone, przekaźnik też ma być wyłączony (lampy nie pobierają prądu w czuwaniu). W każdym pomieszczeniu jest jedno światło „Światło <pokój>” (pomocnik szablonu, opis w [bramka-podgladu.md](bramka-podgladu.md)). Assist widzi tylko te światła; same przekaźniki Aqara (wszystkie, także te od wentylatorów i grzałki), lampy Hue z tabeli i grupy pomieszczeń Hue są przed nim ukryte.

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

## Sceny Hue i nastroje w Assist ([HOM-503](https://linear.app/pawel-linkshell-homelab/issue/HOM-503))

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

## Gniazdka w Assist ([HOM-503](https://linear.app/pawel-linkshell-homelab/issue/HOM-503))

Każde gniazdko Aqara było w HA dwa razy: przez most Matter (z nazwą i pomieszczeniem) i przez Tuya (`switch.aqara_wall_outlet_h2_eu_socket_N`, nazwa „Socket”, bez pomieszczenia). Od 24.11.2026 Assist widzi tylko wersję z Matter. 36 encji Tuya jest ukrytych przed Assist, ale nadal działa w HA.

Ukryte są też gniazdka, których nie wolno wyłączyć przypadkiem głosem: lodówka (`switch.aqara_wall_outlet_h2_eu_8`), Lenovo (`switch.aqara_power_plug_h2_eu`) i ASUS (`switch.aqara_power_plug_h2_eu_2`). Lenovo i ASUS dalej sterują skrypty przez API HA, a ukrycie przed Assist w tym nie przeszkadza.

Pozostałe 24 gniazdka mają polskie nazwy encji (`ha-admin nazwa-encji`), np. „Gniazdko zmywarki”, „Czajnik”, „Gniazdko kawa lewe”, „Gniazdko wyspa narożne prawe”. Pomieszczenie pochodzi z urządzenia. Assist widział 157 encji, a teraz widzi 118. Przełączników było 76, a jest 37.

## Cofnięcie

- **Ścieżka A:** w HA usunąć urządzenie mostu (Ustawienia → Urządzenia → most Aqara → Usuń) albo w Aqara Home: Hub M3 → Ekosystemy Matter innych firm → usunąć Home Assistant z listy. Hub i sceny Aqara nie zmieniają się w żadnym kroku; Apple Home zostaje, jak było.
- **HomeKit Bridge (HOM-289):** opis w sekcji wyżej.
- **Ścieżka B (gdyby kiedyś):** usunąć hub w HA, dodać go ponownie w Apple Home kodem HomeKit; automatyzacje Apple Home trzeba odtworzyć ze zrzutów ekranu.
- **Ścieżka C:** usunąć dodatek w HA i aplikację na koncie deweloperskim Aqara.

## Źródła

- Home Assistant: [integracja Matter](https://www.home-assistant.io/integrations/matter/) (wymaga aplikacji Matter Server na HA OS, IPv6 w sieci lokalnej, współdzielenie urządzeń między kontrolerami) i [HomeKit Device](https://www.home-assistant.io/integrations/homekit_controller/) („urządzenia HomeKit można sparować tylko z jednym kontrolerem naraz”).
- Home Assistant: [Aqara w programie Works with Home Assistant](https://community.home-assistant.io/t/aqara-joins-works-with-home-assistant/766931) (M3 certyfikowany jako most Matter dla urządzeń Zigbee Aqara).
- Przewodnik [Aqara Hub M3 jako most Matter w Home Assistant](https://privatehomelab.com/aqara-hub-m3-matter-bridge-home-assistant-local/) (firmware 4.3.4, sceny jako wirtualne gniazdko, braki atrybutów; źródło niezależne, do potwierdzenia w pilocie).
- Dodatek społeczności [ha-aqara-devices](https://github.com/Darkdragon14/ha-aqara-devices) (ścieżka C, Aqara Open API).
