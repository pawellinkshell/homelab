# Tag NFC i gniazdko Aqara: przyłożenie iPhone'a przełącza zasilanie

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-12](https://linear.app/pawel-linkshell-homelab/issue/HOM-12). To analiza i instrukcja, nie wdrożenie. Na urządzeniach, w Aqara, Apple Home i Home Assistancie niczego nie zmieniano. Opis działania iOS pochodzi z dokumentacji Apple i Home Assistanta; punkty oznaczone „do sprawdzenia” potwierdza właściciel na własnym iPhonie, bo zachowanie zależy od wersji iOS.

## Cel i założenia

Przyłożenie iPhone'a do naklejki (tagu) NFC włącza lub wyłącza gniazdko Aqara. Gniazdko jest podpięte do huba M3 ([HOM-11](aqara-home-assistant.md)). Projekt ładowania ASUS-a przez gniazdko Aqara ([HOM-20](https://linear.app/pawel-linkshell-homelab/issue/HOM-20)) zostaje bez zmian: tag to tylko dodatkowy sposób ręcznego przełączenia, nie nowa automatyka. Zasada z HOM-11 obowiązuje dalej: **żadnych zmian w hubie M3, scenach ani parowaniu**; wszystkie opcje poniżej tylko wywołują istniejące gniazdko.

## Porównanie opcji

| Opcja | Jak działa | Potwierdzenie na iPhonie | Wymaga | Ocena |
|---|---|---|---|---|
| **A. Skróty iOS (automatyzacja osobista „NFC”) → Apple Home** | Skróty → Automatyzacja → Utwórz automatyzację osobistą → **NFC** → skanuj tag → akcja „Steruj Domem” (gniazdko albo scena z Apple Home) | tag czytany w tle; automatyzację można ustawić na „Uruchom natychmiast” (do sprawdzenia w wersji iOS właściciela); baner z informacją o uruchomieniu zależy od ustawienia „Powiadom po uruchomieniu” (do sprawdzenia) | gniazdko widoczne w Apple Home (M3 jest tam dodany, sposób dodania do sprawdzenia, [HOM-11](aqara-home-assistant.md)), najlepiej centrala domowa (HomePod lub Apple TV), by sterowanie działało także poza domem | **rekomendowana**: bez Home Assistanta, lokalnie, najmniej elementów |
| B. Skróty iOS → akcja skrótu z aplikacji Aqara Home | jak A, ale akcja pochodzi z aplikacji Aqara (jeśli udostępnia akcje Skrótów) | jak A | aplikacja Aqara Home, internet (chmura Aqara) | zapas: tylko gdy gniazdka nie widać w Apple Home; zależność od chmury |
| C. Tag Home Assistanta (aplikacja Companion) | w aplikacji HA: Ustawienia → Aplikacja towarzysząca → **Tagi NFC** → Zapisz tag; w HA automatyzacja z wyzwalaczem „Tag” przełącza gniazdko (po mostku Matter z HOM-11, patrz [pilot HOM-258](https://linear.app/pawel-linkshell-homelab/issue/HOM-258)) | iOS pokazuje baner „Otwórz w Home Assistant” i trzeba w niego stuknąć; aplikacja się otwiera | pilot Matter z HOM-11 zakończony, HA osiągalny z telefonu (w domu lub przez Tailscale) | gdy tagów ma być wiele, z historią skanów, warunkami i powiadomieniami; **po pilocie HOM-258** |
| D. Skróty iOS → webhook HA | automatyzacja NFC z akcją „Pobierz zawartość URL” na webhook HA (jak istniejące webhooki w [Home Assistancie](aqara-home-assistant.md)) | jak A | HA osiągalny z telefonu, sekret w adresie webhooka | tylko gdyby A i C zawiodły; sekret w Skrótach to dodatkowe ryzyko |

Odrzucone: tagi, które same uruchamiają skrót przez adres `shortcuts://` zapisany w tagu: iOS zawsze prosi wtedy o stuknięcie w baner, a nie daje nic ponad opcją A.

## Co kupić

- **Tag NTAG213** (144 bajty, wystarczy): najtańszy, zgodny z iPhone'em XS i nowszymi (czytanie w tle bez otwierania aplikacji). NTAG215 lub 216 tylko jeśli sprzedawca ma je w tej samej cenie.
- **Naklejki** (okrągłe 25–30 mm) na ścianę, biurko, listwę. Na metalowej powierzchni (obudowa szafki, listwa) tag **na ferrycie / „anti-metal”**, bo zwykły przy metalu nie działa.
- Do wyboru wersja zapisywalna; unikać tagów z kodem QR, gdzie adres jest już zapisany i zablokowany.
- Liczba na start: **2–3 sztuki** (jedna docelowa, jedna zapasowa, jedna do prób). Cena rzędu kilku złotych za sztukę.
- Nic nie trzeba kupować do zapisu: iPhone zapisuje tagi sam (aplikacja HA, Skróty lub dowolna aplikacja do NFC).

## Instrukcja: opcja A (rekomendowana)

1. Sprawdzić w **Apple Home**, że gniazdko Aqara jest widoczne i przełącza się z aplikacji Dom.
2. Naklejić tag w docelowym miejscu.
3. **Skróty** → zakładka **Automatyzacja** → **+** → **Utwórz automatyzację osobistą** → **NFC** → **Skanuj** → przyłożyć iPhone'a do tagu → nazwać tag (np. „Gniazdko ASUS”) → **Dalej**.
4. **Dodaj akcję** → **Dom** → **Steruj Domem** → wybrać gniazdko i ustawić **Przełącz** (jeden tag działa w obie strony; dla gniazdka ładowania ASUS-a zrobić osobne tagi **Włącz** i **Wyłącz**, patrz „Ograniczenia”). Dalej.
5. Wyłączyć **Pytaj przed uruchomieniem**, jeśli iOS na to pozwala, i zostawić **Powiadom po uruchomieniu** wedle uznania → **Gotowe**.
6. Test: przyłożyć iPhone'a górną krawędzią do tagu przy odblokowanym ekranie, sprawdzić gniazdko w Aqara Home i Apple Home.

## Opcja C w skrócie (po pilocie HOM-258)

1. Aplikacja Home Assistant na iPhonie → Ustawienia → Aplikacja towarzysząca → **Tagi NFC** → **Zapisz nowy tag** → przyłożyć do naklejki.
2. W HA: Ustawienia → Automatyzacje → Utwórz → wyzwalacz **Tag** (wybrać ten tag) → akcja **Przełącz** na encji gniazdka z mostu Matter.
3. Zasada z HOM-11: nowa automatyka HA może sterować gniazdkiem tylko wtedy, gdy żadna scena Aqara nie steruje nim równolegle (jeśli gniazdko ASUS-a z HOM-20 jest sterowane sceną Aqara, zostać przy opcji A).

## Ograniczenia

- **Baner na iPhonie:** iOS nie pozwala w pełni cichego uruchomienia. Po przyłożeniu pojawia się baner (opcja A: informacja o uruchomieniu, opcje C i `shortcuts://`: baner do stuknięcia). To zabezpieczenie systemu, nie błąd konfiguracji.
- Ekran musi być włączony (iPhone XS i nowsze czytają tag w tle bez otwierania aplikacji); starszy iPhone wymaga otwarcia czytnika NFC w Centrum sterowania.
- Etui z metalową płytką do uchwytu magnetycznego zakłóca odczyt.
- Sterowanie poza domem przez Apple Home wymaga centrali domowej (HomePod lub Apple TV). Bez niej opcja A działa tylko w domowej sieci; opcja C tylko, gdy HA jest osiągalny (Tailscale).
- Tag jest publicznie odczytywalny i kopiowalny: nie zapisywać na nim sekretów (opcja A i C trzymają całą logikę w telefonie lub HA, nie w tagu).
- Przełączanie (toggle) może się rozjechać ze stanem, jeśli gniazdko zmieniła też scena Aqara: dla ładowania ASUS-a lepiej mieć osobne tagi **Włącz** i **Wyłącz** niż jeden przełącznik.

## Dla właściciela: zakup i konfiguracja

Po wejściu PR agent dodaje komentarz „Dla właściciela” w [HOM-12](https://linear.app/pawel-linkshell-homelab/issue/HOM-12): kupić 2–3 tagi NTAG213 (naklejki, w razie metalu wersja anti-metal), wykonać kroki opcji A, odpisać, czy iOS pozwala wyłączyć „Pytaj przed uruchomieniem” i czy baner się pojawia. Opcję C wykonać dopiero po pilocie [HOM-258](https://linear.app/pawel-linkshell-homelab/issue/HOM-258).

## Źródła

- Apple: [Skróty, automatyzacje osobiste](https://support.apple.com/guide/shortcuts/intro-to-personal-automation-apd690170742/ios) (wyzwalacz NFC, „Pytaj przed uruchomieniem”).
- Home Assistant: [Tagi NFC w aplikacji Companion](https://companion.home-assistant.io/docs/integrations/universal-links/) i [wyzwalacz Tag](https://www.home-assistant.io/integrations/tag/).
