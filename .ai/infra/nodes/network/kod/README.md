# Switch multi-gig z uplinkiem SFP+ do skrzynki teletechnicznej

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-14](https://linear.app/pawel-linkshell-homelab/issue/HOM-14), projekt „Multi-gig, SFP+ i szybki dysk sieciowy”. To badanie i rekomendacja, nie zakup. Ceny są orientacyjne (z ofert polskich sklepów, m.in. [cdr.pl](https://en.cdr.pl/p10075,tp-link-sg3210x-m2-omada-switch-l2-8x-2-5ge-2x-sfp.html), [Bechtle](https://www.bechtle.com/pl-en/shop/tp-link-omada-sg3210x-m2-managed-switch--4852942--p), [MediaMarkt](https://mediamarkt.pl/pl/product/_switch-tp-link-omada-sg3210x-m2-czarny-137328681.html), [x-kom](https://www.x-kom.pl/p/1587689-switche-mikrotik-crs310-1g-5s-4sin.html)). Parametry modeli (porty, chłodzenie) pochodzą z kart producentów i wymagają potwierdzenia na stronie sklepu przed zakupem.

## Wymagania

- Uplink do routera RT-AX89X przez SFP+ (router ma 2 porty 10G: RJ45 i SFP+, oraz 8 × 1 GbE).
- Porty multi-gig (2,5 GbE wystarcza dla Cat6 w ścianach) na gniazda w pokojach.
- Skrzynka teletechniczna: cisza, najlepiej bez wentylatorów, mało miejsca, jedno gniazdo zasilania.
- VLAN przydałby się (goście, kamery), ale nie jest wymogiem.

## Porównanie

| | **TP-Link TL-SG3210X-M2** | **TP-Link TL-SG3210XHP-M2** | **Zyxel XMG1915-10E** | **MikroTik CRS310-1G-5S-4S+IN** |
|---|---|---|---|---|
| Porty | 8 × 2,5 GbE + 2 × SFP+ | 8 × 2,5 GbE PoE+ + 2 × SFP+ | 8 × 2,5 GbE + 2 × SFP+ | 1 × 1 GbE + 5 × SFP + 4 × SFP+ (brak RJ45 multi-gig) |
| Zarządzanie, VLAN | L2+ zarządzalny (Omada lub lokalny panel), VLAN 802.1Q | to samo | „smart” zarządzalny (Nebula lub lokalny panel), VLAN | RouterOS/SwOS, VLAN, najwięcej opcji |
| Chłodzenie, hałas | według karty producenta bez wentylatora (do potwierdzenia) | wentylatory (budżet PoE 240 W) | bez wentylatora | bez wentylatora |
| PoE | brak | tak, 8 portów (kamery, punkty dostępowe) | brak | brak |
| Cena (orient.) | ok. 880–1130 zł | ok. 1600–2200 zł (do sprawdzenia) | brak oferty z polskiego sklepu; jedyna znaleziona to 2283 zł na marketplace (do sprawdzenia) | ok. 740–930 zł, ale 2,5 GbE wymaga modułów SFP+ RJ45 |
| Uwagi | najlepszy stosunek ceny do wymagań | zbędny bez urządzeń PoE | cichy i prosty, droższy | 2,5 GbE na Cat6 tylko przez moduły RJ45 w portach SFP+ (ok. 150–300 zł za sztukę, grzeją się); po zajęciu jednego na uplink zostają 3 takie porty |

Odrzucone: tanie niezarządzalne switche 8 × 2,5 GbE bez portu SFP+ (np. seria TL-SG108-M2). Uplink do routera byłby ograniczony do 2,5 Gb/s, a SFP+ był celem zadania.

## Rekomendacja

**TP-Link TL-SG3210X-M2** (ok. 880–1130 zł): 8 portów 2,5 GbE na kable ze ścian, 2 × SFP+ (jeden na uplink, drugi zapas), VLAN, najniższa cena wśród modeli z RJ45 multi-gig. Wariant z PoE (XHP) tylko, gdy właściciel planuje kamery lub punkty dostępowe zasilane ze switcha. Zyxel XMG1915-10E to równorzędna alternatywa, jeśli ważniejsze są ciągła cisza i prostota niż cena.

## Okablowanie

- **Uplink router ↔ switch:** kabel DAC SFP+ (pasywny, 1–3 m, ok. 40–80 zł) lub moduły światłowodowe. Unikaj modułów SFP+ RJ45 (10GBASE-T): mocno się grzeją w ciasnej skrzynce. Przed zakupem sprawdź zgodność DAC lub modułu z portem SFP+ routera.
- **Kable w ścianach (Cat6):** 2,5 i 5 GbE działają na Cat6 do 100 m. 10GBASE-T na Cat6 do ok. 37–55 m (zależnie od zakłóceń), na Cat6A do 100 m. W domu zwykle wystarcza, ale 10 Gb/s trzeba zmierzyć. Sprawdź nadruk na kablu (Cat6) i jakość zarobienia gniazd (uszkodzona para obniża łącze do 1 Gb/s).
- Kable krosowe od gniazda do urządzenia: Cat6 lub lepsze, krótkie.

## Które hosty skorzystają

| Host | Dziś | Po zakupie |
|---|---|---|
| Lenovo (`pve`, 192.168.51.10) | przejściówka USB 2,5 GbE w porcie 10G routera | to samo 2,5 GbE w porcie switcha, **bez zysku prędkości**. 10 GbE wymaga adaptera Thunderbolt 3 → 10 GbE (ok. 500–900 zł) i portu SFP+ lub 10G; ma sens dopiero z szybkim dyskiem NVMe, zob. [szybki dysk sieciowy](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/compute/nas/kod/README.md#szybki-dysk-sieciowy-badanie-i-decyzja) |
| ASUS (`pbs`, 192.168.51.14) | wbudowane 1 GbE | bez zysku (karta 1 GbE); nocny backup ogranicza dysk, nie sieć |
| Komputery w pokojach | 1 GbE lub Wi-Fi | do ok. 280 MB/s po Cat6 w ścianach, jeśli mają kartę 2,5 GbE |
| Router RT-AX89X | porty 1 GbE (część zajęta, do sprawdzenia) | zwolnione porty 1 GbE; port 10G RJ45 wolny po przeniesieniu Lenovo |

Wniosek: obecne serwery nie zyskają prędkości. Switch ma sens głównie dla gniazd w ścianach (2,5 GbE) i jako baza pod przyszły 10 GbE na Lenovo. Bez takiej potrzeby zakup nie jest pilny.

## Zakres wdrożenia (po decyzji właściciela, nowe zadanie)

1. Właściciel kupuje switch i kabel DAC; agent przygotowuje rezerwację adresu (mapa w [service-addresses.md](../../../../../docs/service-addresses.md)), kafelek Homepage, kopię konfiguracji switcha i aktualizacje firmware.
2. Przepięcie Lenovo i kabli ze ścian w oknie serwisowym (krótka przerwa łączności), test `iperf3`.
