# Klucze SSH agenta CT 103: osobny klucz na drogę

> **Stan:** 25 listopada 2026 r. Zadanie: [HOM-590](https://linear.app/pawel-linkshell-homelab/issue/HOM-590) (wiersz T4 w [audycie tożsamości agentów](tozsamosc-agentow.md)). Krok 1 ([HOM-624](https://linear.app/pawel-linkshell-homelab/issue/HOM-624)) wykonany 25.11: `ssh docker` i `ssh krytyczne` używają osobnych kluczy; stary klucz zostaje na hostach do 26.11 (krok 6, [HOM-635](https://linear.app/pawel-linkshell-homelab/issue/HOM-635)). Tylko nazwy plików, komentarze kluczy i końcówki odcisków, **bez kluczy prywatnych**.

## Wniosek

Audyt zakładał jeden klucz dla wszystkich dróg. Sprawdzenie `~/.ssh/` w CT 103 pokazało, że **`pve-op`, pas 2 i pas 3 mają już osobne klucze** z komentarzem roli. Wspólny był jeden klucz, `id_ed25519`, i to on był prawdziwą luką (stan przed krokiem 1, do 25.11 10:10):

- otwiera konto `claude` w **CT 101 i CT 109**; w obu kontach grupa `docker` daje praktycznie roota w kontenerze, czyli wszystkie pliki `.env` stosów;
- w CT 101 nie ma żadnych ograniczeń (bez `from=`, bez wymuszonego polecenia);
- używają go i sesje agenta (dowolna diagnoza), i timery (wdrożenia Renovate co 30 min, testy działania, sprzątanie, odczyty dzienników). Log `sshd` w CT 101 pokazuje ten sam odcisk dla każdej z tych ról.

## Stan kluczy (25.11, po kroku 1)

| Plik w CT 103 | Komentarz | Alias w `~/.ssh/config` | Konto docelowe | Ograniczenia na hoście |
|---|---|---|---|---|
| `id_ed25519_ct101` (`…T4`) | `claude@ct103-docker-ct101` | `docker` (CT 101) | `claude`, grupa `docker` | `from="192.168.51.15"`, bez przekazywania agenta, X11 i portów |
| `id_ed25519_ct109` (`…8Yos`) | `claude@ct103-docker-ct109` | `krytyczne` (CT 109) | `claude`, grupa `docker` | `from="192.168.51.15"`, bez przekazywania agenta i X11, przekierowanie tylko na `127.0.0.1:8222` |
| `id_ed25519` (`…950A`), wycofywany | `claude@ct103-homelab-agent` | żaden od 25.11 | `claude`, grupa `docker` | CT 101: brak. CT 109: `from="192.168.51.15"`, bez przekazywania agenta i X11. Usunięcie z obu `authorized_keys` 26.11 |
| `id_ed25519_hosts` | `claude@ct103-hosts` | `pve`, `asus` (pas 2) | `claude`, polecenia przez claude-gate | po stronie właściciela ([claude-gate](claude-gate.md)) |
| `id_ed25519_hosts_ask` | `claude@ct103-hosts-ask` | `pve-ask`, `asus-ask` (pas 3) | `claude` | wymuszone `claude-gate-check <host> ask` |
| `id_ed25519_pve_op` | `pve-op@ct103` | `pve-op` | `pve-agent` | `command="sudo -n /usr/local/sbin/pve-op --ssh"`, `from="192.168.51.15,192.168.51.16"`, `restrict` |

Pierwsze trzy wiersze to krok 1. Pozostałe zostają bez zmian; ich pliki po stronie hostów należą do właściciela (`/etc/claude-gate`, `pve-op`, klasa C).

Do sprawdzenia przez właściciela przy kroku 1: czy klucz `claude@ct103-homelab-agent` nie jest też wpisany na `pve` albo `asus` (agent nie ma jak tego zobaczyć bez pasa 2):

```
grep -H ct103-homelab-agent /home/claude/.ssh/authorized_keys /root/.ssh/authorized_keys /home/pve-agent/.ssh/authorized_keys 2>/dev/null
```

Pusty wynik na obu hostach = dobrze.

## Laptop właściciela (WSL)

Od 28.11 laptop właściciela uruchamia Claude Code i Codexa w WSL ([HOM-714](https://linear.app/pawel-linkshell-homelab/issue/HOM-714)). Ma **własne klucze**, a klucze CT 103 nie są kopiowane. Hosty widzą adres Wi-Fi laptopa `192.168.51.28` (rezerwacja `pawel`), bo WSL wychodzi przez NAT Windows. Poza domem klucze nie działają: przez tailnet hosty widzą adres routera podsieci.

| Plik w WSL (`~pawel/.ssh/`) | Komentarz | Alias | Konto docelowe | Ograniczenia na hoście |
|---|---|---|---|---|
| `id_ed25519_pve_op` | `pve-op@laptop-wsl` | `pve-op` | `pve-agent` | jak CT 103, `from="192.168.51.28"`; adres także w `SSH_CALLERS` w `pve-op` |
| `id_ed25519_hosts` | `claude@laptop-wsl-hosts` | `pve`, `asus` (pas 2) | `claude` | `command="claude-gate-check <host>"`, `from="192.168.51.28"` |
| `id_ed25519_hosts_ask` | `claude@laptop-wsl-hosts-ask` | `pve-ask`, `asus-ask` (pas 3) | `claude` | `command="claude-gate-check <host> ask"`, `from="192.168.51.28"` |
| `id_ed25519_ct101`, `_ct101_op`, `_ct109` | `claude@laptop-wsl-…` | `docker`, `docker-op`, `krytyczne` | `claude` | jak CT 103, `from="192.168.51.28"` (wpisuje agent) |
| `id_ed25519_ct103` | `claude@laptop-wsl-ct103` | `ct103` | `claude` (CT 103) | `restrict`, `from="192.168.51.28"`, `command="…/deploy/claude-code/laptop-brama"` (wpisuje właściciel) |

Wpisy na hostach `pve` i ASUS dodaje właściciel. Ustawienia zarządzane z [`deploy/claude-code`](https://github.com/pawellinkshell/homelab/tree/main/deploy/claude-code) leżą w WSL w `/etc/claude-code/managed-settings.json`, tak jak w CT 103.

**Stan 28.11:** `pve-op`, pasy 2–3 na `pve`, `ssh docker` i `ssh krytyczne` działają (hosty widzą `192.168.51.28`; przekierowanie na `127.0.0.1:22` w CT 101 i CT 109 kończy się `administratively prohibited`). Klucz `docker-op` jest przyjęty, ale `ct101-op` nie jest jeszcze zainstalowany w CT 101 (jak opisano niżej). Na ASUS-ie wpisów nie ma (odłożone). Wiersze w CT 101 i CT 109, wpisane przez właściciela z `pve`, mają ograniczenia: `docker` `from="192.168.51.28",no-agent-forwarding,no-X11-forwarding,no-port-forwarding`; `docker-op` `command="/usr/local/sbin/ct101-op --ssh",from="192.168.51.28",restrict`; `krytyczne` `from="192.168.51.28",no-agent-forwarding,no-X11-forwarding,permitopen="127.0.0.1:8222"`.

**Stan 12.12** ([HOM-1501](https://linear.app/pawel-linkshell-homelab/issue/HOM-1501); właściciel zdecydował 11.12, że stanowisko w WSL zostaje):

| Host | Klucze `laptop-wsl` | Jak sprawdzone |
|---|---|---|
| `pve` | `pve-op`, pas 2, pas 3 | Z WSL: `ssh pve-op` odpowiada; `ssh pve` i `ssh pve-ask` przechodzą przez claude-gate i przy wyłączonym przełączniku są zatrzymywane tak samo jak z CT 103 (`ssh pve-op gate-decisions`: `lane` 2 i 3, `layer` `toggle`, `decision` `stop`). Treści `authorized_keys` agent nie czyta: pas 2 jest wyłączony, a `pve-op` nie czyta dziennika `ssh.service`. |
| CT 101 | `docker` (`…VtE`), `docker-op` (`…6Ak`) | Odczyt `authorized_keys`: ograniczenia jak wyżej; `docker-op` jest już zainstalowany, wymuszone polecenie `ct101-op --ssh` odpowiada. |
| CT 109 | `krytyczne` (`…+Yc`) | Odczyt `authorized_keys`: ograniczenia jak wyżej. |
| ASUS | pas 2, pas 3 | Wiersze dopisał właściciel ([HOM-1516](https://linear.app/pawel-linkshell-homelab/issue/HOM-1516)). Z WSL `ssh asus` i `ssh asus-ask` przechodzą przez claude-gate i przy wyłączonym przełączniku są zatrzymywane (`gate-decisions`: `host` `asus`, `lane` 2 i 3, `layer` `toggle`); `ssh -v` pokazuje przyjęte odciski `…Z9ok` i `…bmpU`. |

Odciski kluczy pasów z WSL: pas 2 `claude@laptop-wsl-hosts` `…Z9ok`, pas 3 `claude@laptop-wsl-hosts-ask` `…bmpU`. Dziennik decyzji claude-gate nie zapisuje, skąd przyszło polecenie. Odcisk klucza widać tylko w dzienniku `sshd` hosta: `Accepted publickey for claude from 192.168.51.28 … ED25519 SHA256:…`.

Codex działa na tym samym koncie, więc widzi te klucze. Reguły z [`deploy/codex`](https://github.com/pawellinkshell/homelab/tree/main/deploy/codex) zostawiają mu do `pve` i ASUS-a tylko `ssh pve-op` (zabezpieczenie przed pomyłką, nie granica bezpieczeństwa). Do CT 103 Codex nie ma dostępu.

Klucz `ct103` uruchamia w CT 103 tylko recenzję, scalanie, przekazanie i wdrożenie ze smoke ([HOM-757](https://linear.app/pawel-linkshell-homelab/issue/HOM-757)); instalacja i granice: [`deploy/claude-code`](https://github.com/pawellinkshell/homelab/blob/main/deploy/claude-code/README.md).

Zgodność stanowiska (narzędzia, wersje, MCP, aliasy SSH, ustawienia zarządzane, reguły Codexa, przypięty `gh`, połączenie laptopa z CT 103) sprawdza `scripts/agent/stanowisko-check`; uruchom go w CT 103 albo w WSL, kod 0 = zgodne. Kluczy na hostach nie sprawdza.

## Laptop właściciela (Windows, aplikacja Orca)

Aplikacja Orca na Windowsie łączy się z CT 103 jako hostem `ct103-orca` (`192.168.51.15`, konto `claude`): serwer Orca i terminale agentów ([HOM-768](https://linear.app/pawel-linkshell-homelab/issue/HOM-768)). Używa windowsowego `~/.ssh/config` i klucza `~/.ssh/id_ed25519` (`pawel@LAPTOP-2V7F9JBU`), tego samego co dla `ct104-orca`. Klucz wymienia właściciel.

| Klucz | Alias | Konto docelowe | Ograniczenie na hoście |
|---|---|---|---|
| `pawel@LAPTOP-2V7F9JBU` | `ct103-orca` | `claude` (CT 103), pełna powłoka | `from="192.168.51.28"` (wpisuje właściciel, [HOM-1528](https://linear.app/pawel-linkshell-homelab/issue/HOM-1528)) |

Decyzja właściciela z 13.12: z `from=` klucz działa tylko z domowej sieci, nie przez tailnet (tam hosty widzą adres routera podsieci). Sesje startowane z Orki na `ct103-orca` widać w Orce; sesje, które CT 103 startuje sam (`scripts/agent/handoff` przez `claude --bg`, timery), widać tylko w aplikacji Claude (Remote Control) i tak zostaje.

## Kto używa `ssh docker` i `ssh krytyczne`

| Grupa | Wywołujący | Co robi w CT 101 / CT 109 |
|---|---|---|
| Odczyt stałego pliku | `zdarzenia-hostow`, `claude-usage`, `langfuse-zrodla`, `glos/przejecia.py` | `cat` jednego dziennika (`kopia-zdarzenia.jsonl`, `claude-koszty.jsonl`, dziennik przejęć) |
| Stan Dockera | `wdroz.py` (renowacja co 30 min, `:20` i `:50`), `smoke.py` (co 30 min, `:07` i `:37`) | `docker ps`, `inspect`, `logs`, `compose exec` testu działania, `doveadm` w poczcie |
| Zmiana według stałego przepisu | `sprzatanie.py` (co godzinę o `:10`), `wiedza-budowa` | usuwanie nieużywanych obrazów; zapis strony do `/opt/wiedza/strona` |
| Zmiana z dowolnymi argumentami | `homepage/zrzuty.py`, `paperless/konto-podgladu.py`, `sekret --host docker` | `docker run` przeglądarki, `manage.py shell` Paperlessa, zapis pliku sekretu przez stdin |
| Tunel do sejfu | `sekret --tunel krytyczne` | przekierowanie na `127.0.0.1:8222` w CT 109 |
| Sesja agenta | dowolna sesja CT 103 | diagnoza, polecenia ręczne |

Wdrożenia stosów (`app-deploy`, `app-rollback`) idą przez `pve-op`, nie przez `ssh docker`.

## Czy `ssh docker` da się ograniczyć

Tak, ale nie w całości:

- **Odczyt stałego pliku, stan Dockera i sprzątanie** mieszczą się w zamkniętej liście operacji bez wolnych argumentów, tak jak `pve-op`. Wymuszone polecenie `ct101-op --ssh` czyta `SSH_ORIGINAL_COMMAND` i przyjmuje tylko np. `czytaj <nazwa z listy>`, `ps`, `inspect <kontener>`, `logs <kontener> [--since]`, `smoke <stos>` (polecenie testu z `smoke.json`), `sprzatanie`. To pokrywa wszystkie timery poza `wiedza-budowa`, czyli ruch, który idzie co 30 minut bez człowieka.
- **`docker run`, `compose exec ... shell` i dowolna diagnoza** z definicji dają roota w kontenerze; wymuszone polecenie, które je przepuszcza, nic nie ogranicza. Te drogi zostają na osobnym, pełnym kluczu z `from=` i są widoczne w logu jako osobny odcisk.
- `ct101-op` musi należeć do roota w CT 101 (instalacja przez `pve-op deploy`, jak inne komponenty `deploy/`). Plik należący do `claude` agent mógłby sam poszerzyć.
- Tunel do sejfu wymaga `permitopen="127.0.0.1:8222"`; klucz CT 109 nie może mieć `restrict` bez tego wyjątku.

## Propozycja: klucze docelowe

| Nowy plik w CT 103 | Komentarz | Alias | Wpis w `authorized_keys` (konto `claude`) | Kto używa |
|---|---|---|---|---|
| `id_ed25519_ct101` | `claude@ct103-docker-ct101` | `docker` | CT 101: `from="192.168.51.15",no-agent-forwarding,no-X11-forwarding,no-port-forwarding` | sesje, `zrzuty.py`, `paperless/konto-podgladu.py`, `sekret --host docker`, `wiedza-budowa` |
| `id_ed25519_ct109` | `claude@ct103-docker-ct109` | `krytyczne` | CT 109: `from="192.168.51.15",no-agent-forwarding,no-X11-forwarding,permitopen="127.0.0.1:8222"` | sesje, `wdroz.py` dla stosów CT 109, `zrzuty.py` (Homepage w CT 109), tunel sejfu |
| `id_ed25519_ct101_op` | `claude@ct103-ct101-op` | `docker-op` | CT 101: `command="/usr/local/sbin/ct101-op --ssh",from="192.168.51.15",restrict` | timery: renowacja i `smoke`, sprzątanie, odczyty dzienników |
| bez zmian | | `pve`, `asus`, `pve-ask`, `asus-ask`, `pve-op` | bez zmian | jak dziś |

Efekt: przejęcie klucza timerów nie daje powłoki, a każda rola ma w logu `sshd` własny odcisk (`Accepted publickey for claude ... ED25519 SHA256:...`).

## Plan wymiany bez przerwy w nocnych wdrożeniach

Renowacja działa co 30 minut (`:20`, `:50`), testy działania i `wiedza-budowa` o `:07` i `:37`, nocne kopie 01:00–04:47. Zmiana pliku `~/.ssh/config` działa od następnego wywołania `ssh`, więc wystarczy wykonać przełączenie między przebiegami, np. w oknie `:10`–`:18`, poza nocą i niedzielą 07:10.

Krok 1 ([HOM-624](https://linear.app/pawel-linkshell-homelab/issue/HOM-624)), osobne klucze CT 101 i CT 109 (agent, bez właściciela; konto `claude` w obu CT należy do agenta). Punkty 1–5 wykonane 25.11; sprawdzone też odmowy: przekierowanie portu kluczem CT 101 i przekierowanie na inny port kluczem CT 109 kończą się `administratively prohibited`:

1. `ssh-keygen -t ed25519 -N '' -C claude@ct103-docker-ct101 -f ~/.ssh/id_ed25519_ct101` i tak samo dla `ct109`.
2. Dopisać nowy klucz publiczny z ograniczeniami do `authorized_keys` w CT 101 i CT 109 **obok** starego; stary nadal działa.
3. Sprawdzić nowy klucz bez zmiany konfiguracji: `ssh -o IdentitiesOnly=yes -i ~/.ssh/id_ed25519_ct101 claude@192.168.51.12 true` (tak samo CT 109 i tunel `sekret --tunel krytyczne`).
4. W oknie `:10`–`:18` podmienić `IdentityFile` w `Host docker` i `Host krytyczne` (zapis do pliku tymczasowego i `mv`, bez chwili z pustym plikiem); `ssh -G docker | grep identityfile`.
5. Sprawdzić najbliższy przebieg: `journalctl -u homelab-renowacja -u homelab-smoke --since -40min` bez błędów SSH.
6. Po dobie: w CT 101 i CT 109 w logu `sshd` brak logowań starym odciskiem → usunąć wiersz `claude@ct103-homelab-agent` z obu `authorized_keys`, plik `~/.ssh/id_ed25519` przenieść do archiwum na 7 dni, potem usunąć. Wycofanie przed tym krokiem: przywrócić stary `IdentityFile`.

Krok 2 ([HOM-625](https://linear.app/pawel-linkshell-homelab/issue/HOM-625)), `ct101-op` dla timerów (PR z komponentem `deploy/` i jego testami, wdrożenie przez `pve-op deploy`):

> **Stan 25.11:** komponent [`ct101-op`](https://github.com/pawellinkshell/homelab/tree/main/.ai/infra/compute/docker/kod) (od HOM-1676 komponent pve-op `docker`) gotowy w PR (klasa C: dopisanie do listy `pve-op` i klas). Klucz `id_ed25519_ct101_op` (odcisk `…YKg`) jest już w CT 101 z wymuszonym poleceniem, alias `docker-op` w CT 103; do wdrożenia logowanie kończy się błędem „brak pliku”, więc klucz nic nie daje. **Bez `sudo`:** `ct101-op` działa jako `claude` (grupa `docker`, jak dziś `ssh docker`); przed poszerzeniem chroni go to, że plik należy do roota. Dzięki temu nie ma pliku `sudoers`, którego `pve-op deploy` i tak nie instaluje. Każdy timer ma własną zmienną hosta: `WDROZ_SSH_HOST`, `SMOKE_SSH_HOST`, `SPRZATANIE_SSH_HOST`, `ZDARZENIA_SSH_HOST`, `PRZEJECIA_SSH_HOST`, `CU_SSH_HOST`, `LANGFUSE_SSH_HOST`; wartość kończąca się na `-op` przełącza go na słowa `ct101-op`, domyślne `docker` nic nie zmienia.

1. Skrypt `ct101-op` z zamkniętą listą z sekcji wyżej, log każdego wywołania (`journalctl -t ct101-op` w CT 101). Wpis w `sudoers` okazał się zbędny (stan wyżej).
2. Nowy klucz `id_ed25519_ct101_op`, wpis z wymuszonym poleceniem w CT 101, alias `docker-op`.
3. Timery po kolei przechodzą na `docker-op` (zmienne `CU_SSH_HOST`, `LANGFUSE_SSH_HOST` już istnieją; `wdroz.py`, `smoke.py`, `sprzatanie.py`, `zdarzenia-hostow`, `przejecia.py` dostają taką samą zmienną). Każdy po przełączeniu: jeden przebieg próbny (`przejecia.py --proba`, `sprzatanie.py --sucho`, `zdarzenia-hostow --dry-run`; `wdroz.py` i `smoke.py` nie mają trybu próbnego, więc ręczne wywołanie dla jednego stosu i odczyt wyniku) i jeden prawdziwy, potem następny.
4. Gdy wszystkie timery są na `docker-op`, klucz `docker` przestaje być potrzebny bez człowieka; można rozważyć wyłączanie go poza sesją (osobne zadanie).

## Poza zakresem

Pliki `/etc/claude-gate`, `pve-op` i klucze pasów 2–3 (klasa C, właściciel), klucz tunelu CT 104 do sejfu ([sejf dla agentów](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/vaultwarden/kod/README.md#sejf-agenci)) i zapora CT 103 ([HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)); po jej włączeniu port 22 CT 101 zostaje otwarty dla CT 103, więc zapora nie zastępuje podziału kluczy.
