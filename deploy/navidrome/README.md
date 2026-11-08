# Navidrome

Serwer muzyki z `/mnt/crucial/media/muzyka` ([HOM-98](https://linear.app/pawel-linkshell-homelab/issue/HOM-98)). Gra w przeglądarce i w aplikacjach Subsonic na iPhonie (np. Amperfy, Substreamer). Muzykę wgrywasz przez [File Browser](../filebrowser/README.md) do `muzyka/`, najlepiej w układzie `Wykonawca/Album/utwór`.

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/navidrome` |
| W domu | [http://192.168.51.12:4533](http://192.168.51.12:4533) |
| Poza domem | [https://music.tail5ef6d5.ts.net](https://music.tail5ef6d5.ts.net) (Tailscale, sidecar `music`) |
| Muzyka | `/mnt/crucial/media/muzyka` → `/music`, tylko do odczytu |
| Dane | `/opt/navidrome/data` (baza, okładki), `ts-state` (Tailscale); oba w `vzdump` CT 101 |
| Konto | `admin`, hasło startowe w `/opt/navidrome/admin-password` (600) |

Nowe pliki Navidrome wykrywa sam (obserwowanie folderu), a dodatkowo skanuje co godzinę (`ND_SCANSCHEDULE=1h`).

## Pierwsze logowanie (Ty)

1. W CT 101: `cat /opt/navidrome/admin-password`, zaloguj się jako `admin` i zmień hasło (ikona użytkownika → Personal). Potem usuń plik: `rm /opt/navidrome/admin-password`.
2. Aplikacja na iPhonie: serwer `http://192.168.51.12:4533` w domu albo `https://music.tail5ef6d5.ts.net` poza domem, użytkownik i hasło jak wyżej.

Konto administratora agent założył przez API zaraz po starcie. Bez tego pierwsza osoba w LAN, która otworzy stronę, zostałaby administratorem.

## Tailscale

Sidecar Tailscale ma osobny kontener i sieć: `serve.json` kieruje `https://music…` na `http://navidrome:4533`, a Navidrome publikuje port `4533` w LAN sam. Dzięki temu dostęp w domu działa także wtedy, gdy węzeł Tailscale jest wylogowany albo się restartuje. W pierwszej wersji Navidrome dzielił sieć z sidecarem i przy niezalogowanym węźle tracił połączenie przy każdym restarcie (2026-11-08). Węzeł `music` trzeba raz zalogować do tailnetu (link z `docker compose logs tailscale`) i wyłączyć mu wygasanie klucza w panelu Tailscale.

iPhone w domu ma Tailscale wyłączony (On Demand), więc w domu używaj adresu LAN.

## Wdrożenie (CT 101, `ssh docker`)

```bash
cd /opt/navidrome                       # katalog założony przez właściciela, własność claude
# docker-compose.yml i ts-config/serve.json z repo
mkdir -p data ts-state
docker compose up -d
```

## Test (2026-11-08)

Krótki plik WAV w `muzyka/`: skan znalazł 1 utwór, `search3` go zwrócił, a `stream` przez API Subsonic (jak aplikacja) oddał cały plik (`200`, `audio/x-wav`). Plik testowy usunięty.

## Kopia i aktualizacje

- Kopia: `data` i `ts-state` w `vzdump` CT 101; muzyka w nocnym backupie mediów na PBS ([HOM-96](https://linear.app/pawel-linkshell-homelab/issue/HOM-96)).
- Aktualizacje: Renovate (`deploy/*/docker-compose.yml`) i WUD w CT 101. Wdrożenie nowej wersji: [Aktualizacje, „Faza 4”](../../docs/aktualizacje.md).
