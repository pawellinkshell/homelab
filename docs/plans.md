# Plany i otwarte wątki

> **Stan:** 6 listopada 2026 r.  
> Zebrane z rozmów. To lista zamiarów i niedokończonych spraw, nie opis działającej konfiguracji. Gdy coś zostanie wdrożone, przenieś opis do dokumentu właściwego hosta i usuń wpis stąd.

## W toku

### Dashboard Homepage

Stawiany jest dashboard [Homepage (gethomepage)](https://gethomepage.dev) jako spis usług labu z opisem, co do czego służy.

- [ ] Gdzie działa (CT 101 jako kolejny compose czy osobny kontener) i pod jakim adresem — uzupełnij w [katalogu adresów](service-addresses.md#uslugi-homelabu).
- [ ] Czy Homepage ma dublować [panel tej dokumentacji](index.md), czy tylko linkować do niej przy każdej usłudze.

### Porządkowanie zdjęć w Immichu

Cel: jedna spójna biblioteka w Immichu zamiast rozproszonych źródeł.

| Źródło | Stan |
|---|---|
| iPhone | Kopia na bieżąco przez aplikację Immich |
| Google Takeout | Zipy w `I:\Takeout` (Windows) — import przez `immich-go` |
| Foldery `s20plus` i `Jan_Devices` | Zawartość nieznana do przejrzenia |
| Zdjęcia dawniej trzymane na Crucialu | Przeniesione na dysk `I:` laptopa z Windowsem; nie wiadomo, czy trafiły do Immicha |
| iCloud | Plan wykupiony i zapełniony |

- [ ] Sprawdzić duplikaty i braki (pomocne: Immich Power Tools).
- [ ] Zdecydować, co dalej z iCloud po zakończeniu migracji.

## Zaplanowane

### Home Assistant i Aqara { #home-assistant-i-aqara }

- VM 100 z Home Assistant istnieje, ale jest pusta.
- Obecna automatyka: hub Aqara M3, setki scen i automatyzacji w Aqara Home, do tego Apple HomeKit. **Tych scen nie wolno stracić** przy przejściu na HA.
- Pomysły: sterowanie gniazdkiem Aqara tagiem NFC z iPhone'a; asystent głosowy odpowiadający po polsku (jest HomePod mini).
- [ ] Wybrać ścieżkę integracji (np. Aqara przez HomeKit Controller lub Matter) tak, żeby sceny w Aqara Home zostały nietknięte.

### Gniazdko Aqara dla zasilacza ASUS-a

Cel: nie trzymać baterii ASUS-a stale na 100% (brak `charge_control_end_threshold`). **Ryzyko:** bez zasilacza ASUS nie budzi się z WoL — szczegóły w [ASUS — bateria](asus-pve-pbs.md#bateria).

### Sieć multi-gig i szybki dysk sieciowy { #sieć-multi-gig-i-szybki-dysk-sieciowy }

- Wykorzystać port SFP+ routera: switch multi-gig połączony z routerem przez SFP+, żeby podnieść prędkości na kablach Cat6 w ścianach.
- Szybki dysk udostępniany w sieci domowej (marzenie o NAS-ie lub czymś podobnym); rozważany zakup dodatkowego dysku, np. do Lenovo, albo użycie istniejącego.
- Docelowo bezpieczne wystawienie go znajomym do szybkiej, bezpośredniej wymiany plików.
- [ ] Wybrać sposób udostępniania na zewnątrz (np. Tailscale share zamiast otwierania portów).

### Kopia poza domem

Wszystkie kopie (PBS na WD12) leżą w tym samym mieszkaniu co oryginały. Dostępne są dwa konta Google z 2 TB każde — jedno może posłużyć jako miejsce na kopię.

- [ ] Co ma trafiać poza dom (np. biblioteka Immicha, eksport Vaultwardena) i czy szyfrować przed wysyłką.

### Test odtwarzania

ASUS służy też do testów przywracania backupów z Lenovo.

- [ ] Przeprowadzić i opisać test odtworzenia VM 100, CT 101, CT 102 oraz plików Immicha z `wd12`.

## Do rozstrzygnięcia

- [ ] **Forgejo:** wcześniej planowany był Forgejo na Proxmoxie do synchronizacji domowego vaulta Obsidiana „Dom” (`C:\Users\pawel\Vaults\Dom`). Czy to repozytorium na GitHubie zastępuje ten plan, czy Forgejo nadal ma powstać?
- [ ] Czy PBS działa bezpośrednio na hoście ASUS PVE, czy jako gość — patrz [spis automatyzacji](automation-inventory.md#punkty-do-potwierdzenia).
