# merge-guard-rundy: dodawanie rund z panelu (HOM-1011)

Gdy PR wyczerpie rundy poprawek, merge-guard czeka na właściciela. Dotąd trzeba było wejść do
CT 103 z Proxmoxa i dopisać linię `<PR> <N> HOM-xx` do `/etc/homelab/merge-guard-rundy`. Teraz
robi to przycisk „Dodaj rundy” w [panelu merge-guard](../merge-guard/README.md#panel-www), w widoku
przebiegu PR-a (`#pr=N`). Wybierasz, ile rund dodać, i wpisujesz kod z aplikacji TOTP.

## Dlaczego osobna usługa i kod TOTP

Plik rund należy do roota celowo (HOM-865): agent nie może sam dodać sobie rund. Panel :8090 i
wszyscy agenci w CT 103 działają jako `claude`, w LAN-ie bez logowania, więc samo kliknięcie
niczego nie dowodzi. Dowodzi tylko kod z Twojego telefonu. Sekret TOTP leży w
`/etc/homelab/merge-guard-rundy.totp` (root, 0600) i żaden agent go nie odczyta.

* `merge-guard-rundy.service` (root, port **8091**) ma jedno działanie: dopisuje jedną linię
  `<PR> <N> HOM-xx panel <czas UTC>` do pliku rund. merge-guard bierze największe `N` danego PR-a.
* Panel niczego nie zapisuje: przeglądarka wysyła formularz prosto do usługi na :8091.
* Usługa odrzuca: zły kod, kod już użyty (każdy 30-sekundowy krok tylko raz), `N` nie większe od
  obecnego przydziału, `N` > 9, zły numer PR-a albo zadania. Po 5 złych kodach w 15 min odrzuca
  wszystko przez 15 min (także Twoje kody: wtedy odczekaj).
* Usługa działa jako root bez żadnych uprawnień ponad właściciela plików (`CapabilityBoundingSet=`),
  a zapisać może tylko plik rund i swój stan w `/var/lib/merge-guard-rundy/`.
* Kod usługi root pobiera z `origin/main` na GitHubie (HTTPS), nigdy z kopii repo użytkownika
  `claude`. Ścieżka `deploy/merge-guard-rundy/` ma klasę C: scala tylko właściciel.

## Instalacja (właściciel, raz)

W konsoli Proxmoxa:

```sh
pct enter 103
apt install -y qrencode   # opcjonalnie: kod QR w terminalu
curl -fsS --proto =https -o /root/merge-guard-rundy-zainstaluj \
  https://raw.githubusercontent.com/pawellinkshell/homelab/main/deploy/merge-guard-rundy/zainstaluj
sh /root/merge-guard-rundy-zainstaluj
```

Skrypt instaluje kod i jednostki, tworzy plik rund, jeśli go nie ma, i za pierwszym razem tworzy
sekret TOTP. Pokazuje wtedy kod QR (albo adres `otpauth://`) do zeskanowania w aplikacji (Authy,
Google Authenticator, 1Password). Potem wyczyść ekran (`clear`). Na końcu sprawdza, że usługa
odpowiada na `:8091`.

Nowy sekret (zgubiony telefon): `python3 -I /usr/local/lib/merge-guard-rundy/merge-guard-rundy.py --nowy-sekret --nadpisz`.

## Aktualizacje

`merge-guard-rundy-sync.timer` codziennie o 05:40 uruchamia `merge-guard-rundy-zainstaluj --kod`.
Skrypt pobiera kod i jednostki z `origin/main` i restartuje usługę tylko po zmianie. Sekretu ani
pliku rund nie rusza. Kod to sama biblioteka standardowa Pythona, więc nie ma innych zależności.
System aktualizuje `unattended-upgrades` CT 103.

## Kopia zapasowa

Sekret, plik rund i stan leżą w systemie plików CT 103, który obejmuje nocny `vzdump` (`all=1`).

## Sprawdzenie

```sh
systemctl status merge-guard-rundy merge-guard-rundy-sync.timer
curl -s http://192.168.51.15:8091/zdrowie        # {"ok": true}
journalctl -u merge-guard-rundy -n 30            # dopisane linie i odmowy (bez kodów i sekretu)
cat /etc/homelab/merge-guard-rundy
```

## Wycofanie

```sh
systemctl disable --now merge-guard-rundy merge-guard-rundy-sync.timer
```

Formularz w panelu pokaże wtedy „Usługa merge-guard-rundy nie odpowiada”. Ręczny wpis do pliku
rund działa jak dawniej.

## Testy

`python3 deploy/merge-guard-rundy/test_merge_guard_rundy.py` (w CT 104 albo CT 103, nie na
Windowsie).
