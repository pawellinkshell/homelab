# Pocket ID: logowanie passkeyami

[Pocket ID](https://pocket-id.org) to dostawca tożsamości (OIDC), który loguje **tylko passkeyami** (Face ID, Touch ID, Windows Hello). Usługi domu, które umieją OIDC, będą logować przez niego ([HOM-231](https://linear.app/pawel-linkshell-homelab/issue/HOM-231), plan: [Jedno logowanie](../../docs/logowanie.md)). Na razie działa sam Pocket ID: żadna usługa nie jest jeszcze do niego podpięta.

| Pole | Wartość |
|---|---|
| Adres | **`https://lab.home:1411`** (Caddy w CT 107, własne CA, [`deploy/lab`](../lab/README.md)) |
| Host | CT 101 `docker`, katalog `/opt/pocket-id` |
| Port w LAN | `192.168.51.12:1411`, tylko dla Caddy i testu zdrowia (`/healthz`); przez `http://` passkeye nie działają |
| Obraz | `ghcr.io/pocket-id/pocket-id` (wersja przypięta z digestem; Renovate + WUD) |
| Kontener | uid 1000, `cap_drop: ALL`, `no-new-privileges` |
| Dane | `/opt/pocket-id/data` (baza SQLite `pocket-id.db`, wgrane pliki) |
| Sekret | `/opt/pocket-id/.env` (600): `POCKET_ID_ENCRYPTION_KEY`, wzór [`.env.example`](.env.example) |
| Kopia | nocny `vzdump` CT 101 (`all=1`) obejmuje `data/` i `.env` razem |
| Aktualizacje | Renovate (PR do zatwierdzenia przez właściciela, bez automatycznego merge'a) i WUD (tagi `vX.Y.Z`) |

## Czy passkeye działają bez publicznej domeny (badanie 15.11.2026)

Wniosek: **powinny działać, ale potwierdzi to dopiero test na iPhonie.**

- WebAuthn wymaga „bezpiecznego kontekstu”: HTTPS z certyfikatem, któremu urządzenie ufa. Certyfikat z naszego CA jest ważny na urządzeniu, na którym certyfikat główny „Homelab CA” jest zainstalowany **i** włączony w *Ustawienia → Ogólne → To urządzenie → Ustawienia zaufania certyfikatów* ([Apple](https://support.apple.com/en-us/102390)). Na iPhonie Pawła to już jest (HOM-230).
- RP ID passkeya to sama nazwa hosta z `APP_URL`, bez portu: `lab.home`. Port (`:1411`) jest tylko w „origin”. Specyfikacja WebAuthn nie wymaga domeny publicznej; `home` nie jest na liście sufiksów publicznych, więc `lab.home` jest poprawną „domeną rejestrowalną”. Adres IP jako RP ID nie przejdzie, dlatego tylko `https://lab.home:1411`, nigdy `https://192.168.51.24:1411`.
- Passkey jest przypisany do nazwy `lab.home` ([Pocket ID: typowe problemy](https://pocket-id.org/docs/troubleshooting/common-issues)). Zmiana nazwy później = nowe passkeye na wszystkich urządzeniach.
- Strony WWW (w przeciwieństwie do aplikacji) nie potrzebują pliku `apple-app-site-association`; ten wymóg dotyczy tylko aplikacji natywnych.
- Nie znalazłem źródła, które potwierdza albo wyklucza `.home` na iOS. Jeśli test się nie uda: logowanie kodem jednorazowym (niżej) zostaje, a decyzja o domenie wraca do właściciela.

## Pierwsze uruchomienie (raz)

Agent przygotował katalog, `data/` i `.env` w CT 101; po merge'u PR robi `ssh pve-op app-deploy pocket-id` i `ssh pve-op deploy lab`.

1. Na iPhonie (certyfikat CA zaufany) otwórz w Safari `https://lab.home:1411/setup`. Strona `/setup` działa tylko do założenia pierwszego konta.
2. Wpisz nazwę użytkownika (np. `pawel`), imię i adres e-mail, **Sign Up**.
3. **Add Passkey** → Face ID. Passkey trafia do pęku kluczy iCloud.
4. Wyloguj się i zaloguj ponownie: **Sign In** → Face ID. Działa = test passkeya zaliczony.
5. Na komputerze: zaloguj się kodem jednorazowym (niżej) i dodaj drugi passkey (*My Account → Passkeys → Add Passkey*). Kryterium: co najmniej dwa passkeye (telefon + komputer).

## Nowe urządzenie, zgubione urządzenie, odzyskanie

- **Nowe urządzenie:** na zaufanym urządzeniu *Administration → Users → ⋯ → Login Code* (albo *My Account → Login Code*), na nowym urządzeniu *Alternative Sign In Methods → Login Code*, potem *Add Passkey*.
- **Zgubione urządzenie:** *My Account → Passkeys* → usuń passkey tego urządzenia; w *Administration → Users* zakończ sesje. Passkey z iCloud usuwasz też z pęku kluczy Apple.
- **Brak żadnego passkeya (odzyskanie):** w CT 101 jednorazowy link logowania, ważny 1 godzinę:

  ```bash
  cd /opt/pocket-id
  docker compose exec pocket-id /app/pocket-id one-time-access-token pawel
  ```

  Ten link to jedyny „kod odzyskiwania”: Pocket ID nie ma kodów do wydrukowania. W sejfie zapisz notatkę „Pocket ID — odzyskanie” z tym poleceniem (bez wartości).

## Kopia i odtwarzanie

`vzdump` CT 101 zawiera `/opt/pocket-id` (baza w trybie WAL, kopia ze snapshotu jest spójna jak po wyłączeniu prądu). Odtworzenie pojedynczego stosu: zatrzymaj `docker compose down`, podmień `data/` i `.env` z kopii, `docker compose up -d`. `data/` bez pasującego `.env` jest bezużyteczne.

## Sprawdzenie

```bash
curl -s http://192.168.51.12:1411/healthz
curl --cacert <(curl -s http://lab.home/homelab-ca.crt) -sI https://lab.home:1411 | head -1
```
