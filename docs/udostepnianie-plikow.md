# Udostępnianie plików znajomym bez otwierania portów

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-16](https://linear.app/pawel-linkshell-homelab/issue/HOM-16). Badanie i rekomendacja; wdrożenie opisuje [`.ai/modules/wymiana/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/wymiana/kod) (instrukcja „Jak wysłać plik znajomemu”). **Decyzja właściciela (14 listopada 2026 r.): tak, Funnel tylko dla tej jednej instancji.** Wdrożenie: [HOM-257](https://linear.app/pawel-linkshell-homelab/issue/HOM-257). Opis funkcji zewnętrznych narzędzi pochodzi z ich dokumentacji i trzeba go potwierdzić w próbie (PoC) przed wdrożeniem.

## Wymagania

- Zero przekierowań portów na routerze (brak dostępu do routera, a otwarty port to ryzyko).
- Znajomy to osoba nietechniczna, często z iPhonem: najlepiej klika link i pobiera plik, bez konta i bez instalowania VPN.
- Wymiana działa w obie strony (znajomy też może przesłać plik), ale przede wszystkim: ja wysyłam, on pobiera.
- Pasuje do tego, co już jest: FileBrowser Quantum w CT 101 (tylko LAN, [`.ai/modules/filebrowser/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/filebrowser/kod)) i wzorzec Tailscale Serve ([service-addresses.md](service-addresses.md)).

## Porównanie

| Opcja | Znajomy musi mieć | iPhone | Bezpieczeństwo | Ocena |
|---|---|---|---|---|
| **Tailscale node sharing** (udostępnienie węzła) | konto Tailscale i aplikację, włączoną w czasie pobierania | tak, ale wymaga aplikacji VPN | bardzo dobre (ACL, nic publicznego), ale przy kilku znajomych to ich konta i ich konfiguracja | dobre dla 1–2 stałych bliskich osób, za ciężkie na „wyślij plik” |
| **Taildrop** | aplikację Tailscale w tej samej sieci tailnet (lub udostępnione urządzenie) | tak | dobre, szyfrowane | tylko między moimi urządzeniami, nie rozwiązuje znajomych |
| **Tailscale Funnel + FileBrowser (linki udostępniania)** | tylko przeglądarkę | tak, link działa w Safari | średnie: usługa jest publiczna w internecie (bez otwarcia portu u mnie), ochrona = hasło + wygasanie linku + izolacja | **najlepszy kompromis** |
| FileBrowser przez Serve (tylko tailnet) | jak node sharing | tak, z aplikacją | bardzo dobre | to samo co node sharing, bez zysku dla znajomych |
| Syncthing | Syncthing na obu stronach | słaby (brak oficjalnej aplikacji iOS) | dobre | synchronizacja stałych folderów, nie jednorazowe pliki; odpada |
| PairDrop / LocalSend | to samo Wi-Fi albo ta sama chwila | tak (przeglądarka / aplikacja) | dobre, P2P | tylko gdy siedzimy obok siebie; nie na odległość (PairDrop przez serwer pośredniczy, ale wymaga obu stron online jednocześnie) |
| Send-style (np. własny Send/Gokapi/Pingvin Share) | tylko przeglądarkę | tak | dobre, wygasanie i limit pobrań z założenia | równie dobre jak FileBrowser z Funnel, ale to **nowa usługa** do utrzymania zamiast istniejącego FileBrowsera |

## Rekomendacja

**Osobna instancja FileBrowser Quantum „wymiana” z linkami udostępniania, wystawiona przez Tailscale Funnel.**

Dlaczego osobna, a nie obecny FileBrowser (`:8090`, gdzie leży `/mnt/crucial/media`):

- Funnel wystawia cały serwis do internetu. Obecna instancja ma dostęp do biblioteki mediów, więc nie wolno jej publikować.
- Nowa instancja widzi **tylko** katalog `/mnt/crucial/wymiana` (nic więcej nie jest zamontowane), działa jako `1000:1000`, nasłuchuje na `127.0.0.1`.
- Logowanie do panelu tylko dla mnie (silne hasło, brak rejestracji). Znajomi nie mają konta: dostają **link udostępniania** z hasłem, terminem ważności (np. 7 dni) i, jeśli wersja to wspiera, limitem pobrań. To do sprawdzenia w PoC.
- Funnel działa przez Tailscale (połączenie wychodzące), więc router nie zmienia się. Znajomy otwiera `https://wymiana.tail5ef6d5.ts.net/...` w Safari, bez aplikacji.

Zgodność ze wzorcem Tailscale: usługa na `127.0.0.1`, własny węzeł `wymiana` (sidecar Tailscale w Dockerze, obraz pod Renovate), kafelek Homepage, `/var/lib/tailscale` w backupie, wyłączone wygasanie klucza. **Odstępstwo od wzorca:** wzorzec mówi „never funnel”; tu Funnel jest celem i dotyczy wyłącznie tej jednej, odizolowanej instancji. Zgoda właściciela jest (14.11.2026, „tak, Funnel tylko dla tej instancji”). Zostaje włączenie Funnel w ACL tailnetu (`nodeAttrs` z `funnel`), czego agent nie zrobi sam.

### Ryzyka i środki zaradcze

- **Publiczny panel logowania** jest widoczny w internecie: silne unikalne hasło w sejfie, brak wykonywania poleceń/terminala, limit prób logowania (do sprawdzenia w PoC); sam adres `*.ts.net` nie jest indeksowany, ale jest ujawniany w publicznych logach certyfikatów, więc zakładamy, że zostanie znaleziony.
- **Pliki leżą na serwerze niezaszyfrowane, a usługa jest publiczna**: ruch jest szyfrowany TLS (przez infrastrukturę Tailscale, relay widzi tylko szyfrogram), ale każdy, kto zdobędzie link i hasło, pobierze plik. Wrażliwe pliki lepiej zaszyfrować (archiwum z hasłem) albo dać znajomemu node sharing.
- **Limit przepustowości**: Funnel ma limity po stronie Tailscale i idzie przez łącze domowe; dobre do plików rzędu GB, nie do hurtowego kopiowania.
- Automatyczne czyszczenie: cron/timer kasujący pliki starsze niż 30 dni z `wymiana`, żeby nic nie leżało publicznie bez końca.
- Dla jednej stałej, zaufanej osoby (rodzina) alternatywą jest node sharing: lepsze bezpieczeństwo, ale wymaga jej konta i aplikacji.

### iPhone

Link w Safari działa bez aplikacji. Własny iPhone: Tailscale na „On Demand” wyłącza się w domu (HOM-59), ale przy Funnel to bez znaczenia, bo link otwiera się przez publiczny adres. Wgrywanie przez znajomego (przycisk wysyłania w udostępnionym folderze) wymaga wsparcia w Quantum; do potwierdzenia w PoC, w razie braku znajomy odsyła pliki innym kanałem.

## Wdrożenie (HOM-257)

Stos [`.ai/modules/wymiana/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/wymiana/kod): FileBrowser Quantum (tylko `/mnt/crucial/wymiana`, port `8140` wyłącznie na `127.0.0.1`), kontener `sprzatanie` (kasuje pliki starsze niż 30 dni) i sidecar Tailscale `wymiana` z Funnel. Próba (PoC) potwierdziła w Quantum 2.0.2: hasło linku, termin ważności, limit pobrań, wgrywanie przez znajomego do udostępnionego folderu (opcja „allow create”) i odrzucanie ścieżek `../`. Szczegóły testu w README stosu. Do sprawdzenia po zalogowaniu węzła: link w Safari na iPhonie poza domem.

## Zakres wdrożenia (pierwotny plan)

1. `.ai/modules/wymiana/kod/` (compose: FileBrowser Quantum + sidecar Tailscale), katalog `/mnt/crucial/wymiana`, opis.
2. Kafelek Homepage, backup (konfiguracja i `/var/lib/tailscale`; sama zawartość `wymiana` jest tymczasowa i może być poza backupem), automatyczne aktualizacje (Renovate + WUD).
3. Timer czyszczący pliki starsze niż 30 dni.
4. Test: link z hasłem i terminem w Safari na iPhonie poza domem, wygasanie, brak dostępu do `/mnt/crucial/media`.
5. Aktualizacja `service-addresses.md` (sekcja Tailscale, z adnotacją o Funnel).
