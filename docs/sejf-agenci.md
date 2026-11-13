# Sejf dla agentów: konto agenta i kolekcja „Agenci”

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-134](https://linear.app/pawel-linkshell-homelab/issue/HOM-134). Następne: [HOM-228](https://linear.app/pawel-linkshell-homelab/issue/HOM-228) (skrypt, który przenosi sekret z sejfu na host).

Agent dostaje sekrety usług (tokeny API, klucze) z sejfu, a nie z poleceń `read -rs`. Ty dodajesz wpis w aplikacji Bitwarden do kolekcji `Agenci`; agent go odczytuje. Reszty sejfu agent nie widzi.

## Jak to działa

| Element | Ustawienie |
|---|---|
| Konta agentów | Osobne konto Vaultwardena na każdy kontener: `agent-ct103@sejf.home.arpa` (CT 103) i `agent-ct104@sejf.home.arpa` (CT 104). Adresy są umowne, poczta nie jest potrzebna |
| Organizacja i kolekcja | Organizacja `Homelab`, rola **Użytkownik**, dostęp tylko do kolekcji `Agenci` z uprawnieniem **Może wyświetlać** (bez edycji, hasła widoczne) |
| Czego agent nie widzi | Twojego prywatnego sejfu i pozostałych kolekcji `Homelab` (Infrastruktura, Usługi — konta, Tokeny i klucze API) |
| Klucz agenta | W kontenerze agenta katalog `~/.config/homelab/sejf-agent/` (prawa `700`): `client_id`, `client_secret` (klucz API konta) i `haslo` (hasło główne konta agenta, potrzebne do odszyfrowania). Pliki `600` |
| Droga do sejfu | Sejf nadal nie ma portu w LAN. W CT 101 słucha tylko na `127.0.0.1:8222`; agent dochodzi tam tunelem SSH: z CT 103 przez `ssh docker`, z CT 104 osobnym kluczem, który pozwala wyłącznie na ten jeden tunel (`deploy/vaultwarden/tunel-ct104`) |
| Bramki | Twarde reguły bramki CT 104 i pasa 2 zatrzymują `bw`, katalog `sejf-agent`, dane `Bitwarden CLI`, zmienne `BW_SESSION`/`BW_CLIENTSECRET` i dane sejfu (`vw-data`). W CT 103 ustawienia zarządzane Claude Code zabraniają `bw` i odczytu klucza narzędziem Read (to dodatkowe utrudnienie, nie bramka: `cat` z powłoki nie jest tam blokowany, obowiązują zasady z `CLAUDE.md`). Agent używa sejfu tylko przez skrypt z [HOM-228](https://linear.app/pawel-linkshell-homelab/issue/HOM-228), który zapisuje wartość do pliku i nigdy jej nie wypisuje |
| Sprawdzenie | `scripts/sejf/sejf-dostep --tunel docker` (CT 103) albo `--tunel sejf-tunel` (CT 104; postać `--url` działa tylko w CT 103, bo bramka CT 104 zatrzymuje adres sejfu w poleceniu): loguje się kluczem API i liczy, co konto widzi. Nie wypisuje żadnej wartości |
| Kafelek i kopia | Bez zmian: Vaultwarden ma już kafelek, a konta agentów są w tej samej bazie, więc w nocnej kopii ([sejf: kopia i dostęp awaryjny](sejf-awaryjnie.md)) |

Klucz API omija dwuetapowe logowanie, dlatego konto agenta ma tylko prawo podglądu jednej kolekcji. Hasło główne konta agenta nie otwiera Twojego sejfu: odszyfrowuje tylko to, co jest w `Agenci`.

## Jak dodać sekret dla agenta

1. W aplikacji Bitwarden (albo na [https://vault.tail5ef6d5.ts.net](https://vault.tail5ef6d5.ts.net)) utwórz wpis w organizacji `Homelab`. Nazwa według rejestru: `<Usługa> — <konto lub rola>`, np. `Token Last.fm — Navidrome`.
2. W polu **Kolekcje** zaznacz `Agenci` (wpis może być jednocześnie w innej kolekcji, np. `Tokeny i klucze API`).
3. Wartość wpisz w polu **Hasło** albo w polu własnym typu **Ukryte**; nazwę pola podaje agent w prośbie.
4. Napisz agentowi nazwę wpisu. Agent sam przeniesie wartość na host i dopisze wiersz w [rejestrze sekretów](sekrety.md#rejestr-sekretow).

Do `Agenci` nie wkładaj niczego, co jest tylko dla Ciebie: wszystko z tej kolekcji może trafić na host agenta.

## Co zostaje poza sejfem agentów

Decyzja HOM-134: w `Agenci` są tylko sekrety, które agent ma położyć na hoście dla usługi. Nigdy nie trafia tam nic, co poszerza dostęp samego agenta albo odpowiada Twojemu logowaniu:

| Sekret | Gdzie zostaje | Dlaczego nie w `Agenci` |
|---|---|---|
| Hasło `claude-gate` (przełącznik dostępu agenta) | Twój sejf, kolekcja `Infrastruktura` | Agent z tym hasłem sam włączyłby sobie dostęp do hostów |
| Klucze SSH (agenta, `pve-op`, tunel CT 104) | Tylko na hoście, który ich używa | Klucz powstaje na miejscu i nie wychodzi z kontenera; nowy klucz zamiast kopii |
| Tokeny PVE i PBS (agenta, Homepage, bramki podglądu) | Plik na hoście; tokeny Homepage także w `Tokeny i klucze API` | Agent nie powinien móc wybrać sobie mocniejszego tokenu; nowy token tworzysz Ty |
| Klucz API i hasło konta agenta | Pliki `sejf-agent` na hoście agenta; kopia w Twoim sejfie, kolekcja `Infrastruktura` | Klucz do sejfu nie może leżeć w sejfie, który otwiera |
| Token GitHub agenta, logowanie Claude, klucze Tailscale | Host agenta / panel dostawcy | Dają agentowi nowe uprawnienia albo dostęp do sieci |
| Hasła Twoich kont (Proxmox, router, aplikacje) | Twój sejf | Logowanie człowieka |

## Jak odciąć agenta

Od najszybszego:

1. **Odbierz dostęp w organizacji** (działa od razu): sejf → organizacja `Homelab` → **Członkowie** → konto agenta → menu **⋮** → **Odbierz dostęp**. Przywrócenie: to samo menu → **Przywróć dostęp**.
2. **Wymień sekrety z `Agenci`**, których agent mógł użyć: odebranie dostępu nie cofa tego, co agent już odczytał.
3. **Unieważnij klucz API konta agenta**: zaloguj się jako agent (okno prywatne) → **Ustawienia → Bezpieczeństwo → Klucze → Zmień klucz API**. Stary klucz przestaje działać.
4. **Usuń pliki klucza** na hoście agenta: `rm -r ~/.config/homelab/sejf-agent` (CT 103: konto `claude`, CT 104: konto `dev`).
5. **CT 104: zamknij tunel**: w CT 101 usuń z `/home/claude/.ssh/authorized_keys` linię kończącą się na `dev@ct104-sejf`.
6. Na stałe: **Członkowie** → konto agenta → **Usuń**.

## Pierwsze uruchomienie

Kolejność (wykonuje agent, kroki właściciela są w prośbie „Dla właściciela” w HOM-134):

1. Po merge'u PR właściciela: w CT 101 `docker-compose.yml` sejfu dostaje port `127.0.0.1:8222` (ręczne wdrożenie z kopią `.bak-pr<n>`, jak każda zmiana sejfu, [aktualizacje](aktualizacje.md)); ustawienia zarządzane CT 103 i bramki według ich instrukcji.
2. Właściciel: zaproszenie kont agentów, rejestracja, klucze API do plików, potwierdzenie członków.
3. CT 104: `deploy/vaultwarden/tunel-ct104` na `pve` jako root (klucz tunelu, wpis z ograniczeniem w CT 101, test `/alive`).
4. Sprawdzenie: `scripts/sejf/sejf-dostep --tunel docker` w CT 103 kończy się „OK: dostęp agenta zgodny z projektem”.
