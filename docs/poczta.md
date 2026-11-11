# Poczta: archiwum prywatnych skrzynek

Etap 1 planu [HOM-122](https://linear.app/pawel-linkshell-homelab/issue/HOM-122), zadanie [HOM-123](https://linear.app/pawel-linkshell-homelab/issue/HOM-123). Poczta z czterech prywatnych skrzynek (WP, Gmail, Outlook, Hotmail) sama trafia do lokalnego archiwum na dysku Crucial. Synchronizacja jest jednokierunkowa i tylko do odczytu: na kontach źródłowych nic się nie zmienia. Skrzynki służbowe są pominięte (decyzja właściciela).

Kolejne etapy: webmail i wyszukiwanie (2), odsiew przez Jev i Claude z raportem na iPhone (3).

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/poczta` |
| Program | [mbsync (isync)](https://isync.sourceforge.io) 1.5, obraz lokalny `homelab/poczta:local` z [`deploy/poczta/Dockerfile`](https://github.com/pawellinkshell/homelab/blob/main/deploy/poczta/Dockerfile) (Python 3.13 na Debianie trixie + isync + wtyczka SASL XOAUTH2) |
| Pętla i logowanie Microsoft | [`deploy/poczta/poczta.py`](https://github.com/pawellinkshell/homelab/blob/main/deploy/poczta/poczta.py), konfiguracja kont [`deploy/poczta/mbsyncrc`](https://github.com/pawellinkshell/homelab/blob/main/deploy/poczta/mbsyncrc) |
| Poczta | `/mnt/crucial/poczta/<konto>/`, format Maildir (jedna wiadomość = jeden plik) |
| Sekrety | `/opt/poczta/sekrety/` (prawa `700`, właściciel `1000:1000`): `wp.haslo`, `gmail.haslo`, `outlook.oauth.json`, `hotmail.oauth.json` |
| Loginy i ID aplikacji Microsoft | `/opt/poczta/.env` (`600`), wzór [`deploy/poczta/.env.example`](https://github.com/pawellinkshell/homelab/blob/main/deploy/poczta/.env.example) |
| Stan | `/opt/poczta/stan/<konto>.json` i `zyje.json`; czyta je hoststats (`GET /api/poczta`) |
| WWW | brak; kafelek Homepage „Poczta (archiwum)” w sekcji Aplikacje |
| Backup | nocny, grupa PBS `host/mail-auto`, `keep-daily=14`, `keep-monthly=12` |

## Jak działa

- Kontener `poczta` dla każdego konta osobno uruchamia `mbsync` co 5 minut (`POCZTA_CO_ILE`).
- Pierwsza synchronizacja pobiera całą historię i może trwać godziny (limit jednego przebiegu: 12 h). Gmail wysyła przez IMAP najwyżej ok. 2,5 GB dziennie, więc duża skrzynka może dociągać się kilka dni. Przerwany przebieg kontynuuje od miejsca, w którym skończył.
- Po błędzie przerwa rośnie: 5, 10, 20 min… do 6 h. Wiele nieudanych logowań z rzędu mogłoby zablokować konto u dostawcy.
- Wynik każdego przebiegu trafia do pliku stanu. Kafelek pokazuje go dla każdego konta, więc błąd nie ginie w logu.

### Które foldery

| Konto | Foldery |
|---|---|
| WP, Outlook, Hotmail | wszystkie (z Koszem i Spamem) |
| Gmail | tylko „Wszystkie” (`[Gmail]/All Mail` albo `[Gmail]/Wszystkie`, zależnie od języka Gmaila). Są tam wszystkie wiadomości poza Spamem i Koszem, każda raz. Etykiety Gmaila to w IMAP osobne foldery z tymi samymi wiadomościami, więc ich nie pobieramy. Przy innym języku Gmaila folder nie zostanie znaleziony i kafelek pokaże ✅ z 0 wiadomości: wtedy dopisz jego nazwę w `Patterns` |

### Tylko odczyt

Każdy kanał w `mbsyncrc` ma `Sync PullNew PullFlags`, `Create Near`, `Remove None`, `Expunge None`. mbsync pobiera tylko nowe wiadomości i ich flagi z serwera do archiwum. Niczego nie wysyła na serwer: nie zmienia flag (np. „przeczytana”), nie tworzy ani nie usuwa folderów, nie kasuje wiadomości. Wiadomość usunięta u dostawcy zostaje w archiwum. Test [`test_poczta.py`](https://github.com/pawellinkshell/homelab/blob/main/deploy/poczta/test_poczta.py) pilnuje tych ustawień.

Treść wiadomości to dane z zewnątrz. W etapie 3 krok AI dostanie je bez narzędzi.

## Wdrożenie

Kroki agenta (przez `ssh docker`, konto `claude`, uid 1000 w CT 101):

```bash
mkdir -p /mnt/crucial/poczta /opt/poczta/sekrety /opt/poczta/stan && chmod 700 /opt/poczta/sekrety
# z repo do /opt/poczta: docker-compose.yml, Dockerfile, mbsyncrc, poczta.py, .env.example
cd /opt/poczta && docker compose build --pull && docker compose up -d
```

Katalog `/opt/poczta` i skrypt konfiguracji zakłada root: `/opt` w CT 101 należy do roota. Skrypt uruchamia właściciel jako root, więc leży w katalogu roota (`/usr/local/sbin/poczta-konfiguruj`), a nie w `/opt/poczta`, gdzie agent (uid 1000) mógłby go podmienić. Agent robi to z hosta `pve` (przełącznik `claude-gate`):

```bash
pct exec 101 -- install -d -o 1000 -g 1000 -m 755 /opt/poczta
pct push 101 konfiguruj.sh /usr/local/sbin/poczta-konfiguruj --perms 0755 --user 0 --group 0
```

Bez przełącznika robi to właściciel tymi samymi poleceniami.

Homepage: `docker-compose.yml`, `services.yaml` i `hoststats.py` z repo do `/opt/homepage`, potem `docker compose up -d` (nowe montowanie `/opt/poczta/stan` w hoststats). Nocny backup: `pve-op deploy nightly-backup`.

Bez sekretów konta pokazują na kafelku „czeka na hasło lub logowanie”. To normalne do czasu kroków właściciela.

## Kroki właściciela

### Najprościej: skrypt `poczta-konfiguruj`

Najpierw przygotuj w przeglądarce: włączony IMAP w WP, hasło aplikacji Gmail i identyfikator aplikacji Microsoft (punkty 2–4 poniżej, tylko część „w przeglądarce”). Potem:

1. Otwórz panel Proxmoxa <https://pve.home:8006>, po lewej kliknij węzeł `pve`, potem „Shell”.
2. Wpisz `pct enter 101`, a potem `/usr/local/sbin/poczta-konfiguruj`.
3. Skrypt pyta po kolei: adresy czterech kont, hasło WP, hasło aplikacji Gmail, identyfikator aplikacji Microsoft. Hasła wpisujesz (albo wklejasz prawym przyciskiem) bez podglądu. Enter zostawia poprzednią wartość, więc skrypt można uruchamiać wiele razy, np. najpierw tylko dla WP i Gmaila.
4. Na pytanie „Zalogować konto outlook teraz?” odpowiedz `t`: pojawi się adres i kod do wpisania na telefonie (opis w punkcie 4). Potem to samo dla Hotmaila.
5. Na końcu skrypt pokaże stan każdego konta. Wyjście z CT 101: `exit`.

Skrypt należy do roota; po starcie przechodzi na konto `claude` (uid 1000), więc nie działa na plikach z uprawnieniami roota ([`deploy/poczta/konfiguruj.sh`](https://github.com/pawellinkshell/homelab/blob/main/deploy/poczta/konfiguruj.sh)). Poniżej te same kroki ręcznie.

### Ręcznie

Polecenia wpisujesz w konsoli CT 101 jako root (`pct enter 101` na `pve` albo konsola CT 101 w panelu PVE). Hasło wpisujesz po `read -rs`: nie widać go na ekranie ani w historii poleceń. Nie wklejaj haseł do czatu.

### 1. Loginy

```bash
cp /opt/poczta/.env.example /opt/poczta/.env && chmod 600 /opt/poczta/.env && chown 1000:1000 /opt/poczta/.env
nano /opt/poczta/.env
```

Wpisz adresy e-mail czterech kont (`POCZTA_WP_LOGIN` itd.). `POCZTA_MS_CLIENT_ID` uzupełnisz w kroku 4. Kontener czyta `.env` tylko przy tworzeniu, więc po każdej zmianie tego pliku:

```bash
cd /opt/poczta && docker compose up -d --force-recreate
```

### 2. WP

1. W przeglądarce: zaloguj się do poczty WP, wejdź w Opcje → zakładka „IMAP/POP” i włącz dostęp przez IMAP.
2. W CT 101:

```bash
read -rs -p 'Hasło WP: ' H && printf '%s' "$H" > /opt/poczta/sekrety/wp.haslo; unset H; echo
chmod 600 /opt/poczta/sekrety/wp.haslo && chown 1000:1000 /opt/poczta/sekrety/wp.haslo
```

### 3. Gmail (hasło aplikacji)

1. Konto Google musi mieć włączoną weryfikację dwuetapową.
2. Otwórz <https://myaccount.google.com/apppasswords>, utwórz hasło aplikacji o nazwie `homelab-poczta`. Google pokaże 16 znaków.
3. W CT 101 wpisz je bez spacji:

```bash
read -rs -p 'Hasło aplikacji Gmail: ' H && printf '%s' "${H// /}" > /opt/poczta/sekrety/gmail.haslo; unset H; echo
chmod 600 /opt/poczta/sekrety/gmail.haslo && chown 1000:1000 /opt/poczta/sekrety/gmail.haslo
```

Hasło aplikacji działa tylko do poczty i można je w każdej chwili odwołać na tej samej stronie.

### 4. Outlook i Hotmail (OAuth2)

Microsoft nie wpuszcza już do IMAP kont osobistych na hasło. Potrzebna jest własna rejestracja aplikacji (raz, wspólna dla obu kont) i jednorazowa zgoda na każdym koncie.

**Rejestracja aplikacji** (bez sekretu klienta: to aplikacja publiczna):

1. Otwórz <https://entra.microsoft.com> i zaloguj się kontem Microsoft. Gdy portal poprosi o utworzenie katalogu lub darmowego konta Azure, zgódź się (bez płatnych usług).
2. Aplikacje → Rejestracje aplikacji → Nowa rejestracja:
    - Nazwa: `homelab-poczta`.
    - Obsługiwane typy kont: „Konta w dowolnym katalogu organizacyjnym i osobiste konta Microsoft”.
    - Identyfikator URI przekierowania: zostaw pusty.
3. W nowej aplikacji: Uwierzytelnianie → „Zezwalaj na przepływy klientów publicznych” → Tak → Zapisz.
4. Skopiuj „Identyfikator aplikacji (klienta)” do `POCZTA_MS_CLIENT_ID` w `/opt/poczta/.env`. To nie jest sekret. Potem w CT 101: `cd /opt/poczta && docker compose up -d --force-recreate`.

Gdy portal nie pozwala utworzyć rejestracji, napisz o tym w [HOM-123](https://linear.app/pawel-linkshell-homelab/issue/HOM-123): agent przygotuje inne wyjście.

**Zgoda na każdym koncie** (logowanie kodem z urządzenia):

```bash
cd /opt/poczta && docker compose run --rm poczta login outlook
```

Polecenie pokaże adres (`https://microsoft.com/devicelogin`) i kod. Otwórz adres na telefonie albo komputerze, wpisz kod, zaloguj się na konto **Outlook** i zgódź się na dostęp do poczty. Polecenie samo zapisze token do `/opt/poczta/sekrety/outlook.oauth.json` i się zakończy. Potem to samo dla Hotmaila (`login hotmail`); zaloguj się w oknie prywatnym, żeby nie trafić na konto Outlook.

Token odświeża się sam przy każdej synchronizacji. Gdy kafelek pokaże `invalid_grant` (np. po zmianie hasła konta albo odwołaniu zgody), powtórz `login` dla tego konta.

### 5. Sprawdzenie

Hasła z kroków 2 i 3 kontener podchwyci sam przy następnym przebiegu. Po kilku błędach z rzędu (np. złe hasło) przerwa rośnie do 6 h; po poprawieniu hasła lub tokenu zrestartuj kontener, żeby spróbował od razu: `docker restart poczta`.

W ciągu 5 minut kafelek „Poczta (archiwum)” pokaże przy każdym koncie 🔄 (pierwsza synchronizacja) albo ✅ z liczbą wiadomości. Szczegóły: `docker compose -f /opt/poczta/docker-compose.yml run --rm poczta status` albo `docker logs poczta`.

## Kafelek

| Znak | Znaczenie |
|---|---|
| ✅ | ostatni przebieg udany; liczba wiadomości w archiwum i czas ostatniego sukcesu |
| 🔄 | trwa pierwsza synchronizacja (cała historia) |
| ⚪ | brak hasła lub tokenu (kroki właściciela) albo konto jeszcze niesprawdzone |
| ⚠️ | brak udanej synchronizacji od ponad 2 h albo przebieg trwa ponad 2 h (poza pierwszą synchronizacją) |
| ❌ | błąd ostatniego przebiegu (komunikat mbsync lub Microsoftu) albo kontener nie działa (brak bicia serca od 10 min) |

## Jak dodać konto

Tylko prywatne skrzynki; służbowych nie dodajemy (HOM-122). W jednym PR:

1. Blok `IMAPAccount`, `IMAPStore`, `MaildirStore`, `Channel` w [`mbsyncrc`](https://github.com/pawellinkshell/homelab/blob/main/deploy/poczta/mbsyncrc), z tymi samymi ustawieniami `Sync`/`Create`/`Remove`/`Expunge` co pozostałe.
2. Konto w `ACCOUNTS` w [`poczta.py`](https://github.com/pawellinkshell/homelab/blob/main/deploy/poczta/poczta.py) (`haslo` albo `oauth`; dla innego dostawcy OAuth2 niż Microsoft trzeba rozszerzyć `token`/`login`).
3. Login w `.env.example`, konto w `MAIL_ACCOUNTS` w [`hoststats.py`](https://github.com/pawellinkshell/homelab/blob/main/deploy/homepage/hoststats/hoststats.py) i wiersz na kafelku w [`services.yaml`](https://github.com/pawellinkshell/homelab/blob/main/deploy/homepage/config/services.yaml).
4. Ten dokument; potem hasło lub `login` według kroków właściciela.

## Backup i aktualizacje

- Backup: `/mnt/crucial/poczta` jest w nocnym skrypcie [`immich-pbs-backup`](https://github.com/pawellinkshell/homelab/blob/main/deploy/nightly-backup/immich-pbs-backup), po dokumentach, przed mediami: grupa `host/mail-auto` na PBS (`wd12`). Pusty folder jest pomijany. Sekrety, `.env` i pliki stanu w `/opt/poczta` są w nocnym `vzdump` CT 101.
- Aktualizacje: Renovate otwiera PR dla obrazu bazowego w `Dockerfile` (tylko Python 3.13.x). WUD pomija obraz lokalny (`wud.watch=false`). isync i moduły SASL z Debiana odświeżają się przy każdym przebudowaniu. Nie ma pakietów pip ani npm. Wdrożenie: [Aktualizacje, „Faza 4”](aktualizacje.md), dla tego stosu `docker compose build --pull && docker compose up -d`. System CT 101: `unattended-upgrades`.
