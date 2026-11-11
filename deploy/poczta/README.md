# poczta: archiwum prywatnych skrzynek (HOM-123) i odsiew (HOM-135)

mbsync pobiera tylko do odczytu prywatne skrzynki (WP, Gmail, Outlook, Hotmail oraz opcjonalnie Gmail 2 i Gmail 3, HOM-139) do Maildir w `/mnt/crucial/poczta/<konto>/`. CT 101, katalog `/opt/poczta`.

Pełny opis, wdrożenie i kroki właściciela (hasła aplikacji, zgoda OAuth): [docs/poczta.md](../../docs/poczta.md).

| Plik | Rola |
|---|---|
| `docker-compose.yml` | kontener `poczta` (obraz lokalny, bez portu) |
| `Dockerfile` | Python 3.13 (Debian trixie) + isync + wtyczka SASL XOAUTH2 |
| `mbsyncrc` | konta i kanały, wyłącznie pobieranie |
| `poczta.py` | pętla synchronizacji, pliki stanu dla kafelka, token i logowanie Microsoft |
| `odsiew.py` | usługa `odsiew`: etykiety dla nowej poczty (listy właściciela + Jev), raport dzienny przez webhook Home Assistanta; potrzebuje `jev.py` (kopia `scripts/jev/jev.py`) |
| `test_odsiew.py` | testy: `python3 deploy/poczta/test_odsiew.py` |
| `test_poczta.py` | testy: `python3 deploy/poczta/test_poczta.py` |
| `test_konfiguruj.py` | testy `konfiguruj.sh` z atrapą `docker`: `python3 deploy/poczta/test_konfiguruj.py` |
| `konfiguruj.sh` | konfiguracja dla właściciela (root w CT 101): loginy, hasła, ID Microsoft, logowanie Outlook/Hotmail; w CT 101 `/usr/local/sbin/poczta-konfiguruj`, właściciel root |
| `.env.example` | wzór `/opt/poczta/.env` (loginy, ID aplikacji Microsoft; bez haseł) |
