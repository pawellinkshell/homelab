# poczta: archiwum prywatnych skrzynek (HOM-123), webmail (HOM-136) i odsiew (HOM-135)

mbsync pobiera tylko do odczytu prywatne skrzynki (WP, Gmail, Outlook, Hotmail oraz opcjonalnie Gmail 2 i Gmail 3, HOM-139) do Maildir w `/mnt/crucial/poczta/<konto>/`. CT 101, katalog `/opt/poczta`. Webmail (Roundcube nad Dovecotem, tylko do odczytu, wyszukiwanie w treści): http://192.168.51.12:8110 i https://poczta.tail5ef6d5.ts.net.

Pełny opis, wdrożenie i kroki właściciela (hasła aplikacji, zgoda OAuth): [docs/poczta.md](../../../../docs/poczta.md).

| Plik | Rola |
|---|---|
| `docker-compose.yml` | kontenery `poczta` i `poczta-odsiew` (obraz lokalny, bez portu) oraz webmail: `poczta-dovecot`, `poczta-webmail`, `poczta-webmail-www` (port 8110), `poczta-tailscale` |
| `dovecot.conf` | Dovecot 2.4: jeden użytkownik, konta jako drzewa folderów, Maildir tylko do odczytu, indeksy i wyszukiwanie pełnotekstowe (fts-flatcurve) w `/mnt/crucial/poczta-indeks` |
| `roundcube.php` | Roundcube: tylko przeglądanie (bez wysyłania i usuwania), wyszukiwanie w treści we wszystkich folderach, bez obrazków z sieci |
| `roundcube-plugin/wszystkie_foldery/` | wtyczka Roundcube: pokazuje wszystkie foldery, nie tylko subskrybowane |
| `roundcube-plugin/raport_poczty/` | wtyczka Roundcube: strona pełnego raportu odsiewu (`?_task=raport`) z `stan/raport/pelny.json` i link do wiadomości po `Message-ID` |
| `nginx.conf` | nginx przed Roundcube (php-fpm) |
| `ts-config/serve.json` | Tailscale Serve: `https://poczta.tail5ef6d5.ts.net` → nginx |
| `webmail-haslo` | skrypt właściciela: login i hasło do webmaila (skrót ARGON2ID w `webmail/sekrety/webmail.passwd`) |
| `Dockerfile` | Python 3.13 (Debian trixie) + isync + wtyczka SASL XOAUTH2 |
| `mbsyncrc` | konta i kanały, wyłącznie pobieranie |
| `poczta.py` | pętla synchronizacji, pliki stanu dla kafelka, token i logowanie Microsoft |
| `odsiew.py` | usługa `odsiew`: etykiety dla nowej poczty (listy właściciela + Jev), raport dzienny i zestawienie tygodniowe przez webhook Home Assistanta, lista subskrypcji z poczty, cotygodniowy przegląd drzewa reguł przez Claude (komentarz w Linear), pełny raport dla webmaila, cotygodniowa próbka i historia ocen; sekrety tylko z `sekrety/odsiew/` |
| (odsiew, HOM-171) | paragony i rachunki od znanych nadawców (oraz od HOM-108 PDF-y od firm wyglądające na dokument, podkatalog `zalaczniki`) do `/mnt/crucial/dokumenty/consume/poczta` (montowanie do zapisu, tylko ten katalog) i kolejka `stan/dokumenty/dokumenty.json` dla stosu Firefly; w raporcie liczba i lista dokumentów do decyzji z `/opt/firefly/stan` (tylko odczyt, HOM-217); opis: [Finanse: paragony z poczty](../../../../docs/finanse-dokumenty.md) |
| `jev.py` | klient Jev dla odsiewu: kopia `scripts/jev/jev.py` (test pilnuje zgodności), instalowana z manifestu |
| `claude_koszty.py` | dziennik kosztów Claude (`stan/claude-koszty.jsonl`): kopia `.ai/modules/pytania/kod/claude_koszty.py` (test pilnuje zgodności, HOM-630), instalowana z manifestu |
| `test_odsiew.py` | testy: `python3 .ai/modules/poczta/kod/test_odsiew.py` |
| `test_poczta.py` | testy: `python3 .ai/modules/poczta/kod/test_poczta.py` |
| `test_konfiguruj.py` | testy `konfiguruj.sh` z atrapą `docker`: `python3 .ai/modules/poczta/kod/test_konfiguruj.py` |
| `konfiguruj.sh` | konfiguracja dla właściciela (root w CT 101): loginy, hasła, ID Microsoft, logowanie Outlook/Hotmail; w CT 101 `/usr/local/sbin/poczta-konfiguruj`, właściciel root |
| `.env.example` | wzór `/opt/poczta/.env` (loginy, ID aplikacji Microsoft; bez haseł) |
