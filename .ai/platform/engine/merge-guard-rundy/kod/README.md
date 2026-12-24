# merge-guard-rundy: dodawanie rund z panelu (HOM-1011)

Gdy PR wyczerpie rundy poprawek, merge-guard czeka na właściciela. Dotąd trzeba było wejść do
CT 103 z Proxmoxa i dopisać linię `<PR> <N> HOM-xx` do `/etc/homelab/merge-guard-rundy`. Teraz
w [panelu merge-guard](../../merge-guard/kod/README.md#panel-www) każdy PR z wyczerpanym limitem ma w
kolumnie „Rundy” lampki do nowego limitu (do 11). Klikasz lampkę, a przycisk „Dodaj N rund” otwiera
stronę tej usługi ([http://192.168.51.15:8091](http://192.168.51.15:8091)) z tym wyborem. Tam
widzisz te same lampki (szare: limit bazowy, białe: dodane wcześniej, bursztynowe: dodajesz teraz),
możesz zmienić wybór, wpisujesz kod z aplikacji TOTP i widzisz dopisaną linię.

## Odrzucenie uwag recenzji B (HOM-1251)

Gdy recenzja Codex (B) PR-a klasy B daje FAIL, a jej uwagi nie mają sensu, nie musisz wymuszać
poprawek. W panelu merge-guard wiersz takiego PR-a ma link „Odrzuć uwagi B”. Otwiera on stronę
`http://192.168.51.15:8091/b?pr=N&sha=…` z pełnym SHA commita. Wpisujesz kod TOTP, a usługa dopisuje
do pliku rund linię `<PR> B <sha> HOM-xx panel <czas UTC>`.

* Przed wpisaniem kodu porównaj SHA na stronie :8091 z SHA w komentarzu recenzji B z FAIL-em.
  Usługa nie sprawdza, czy ten commit naprawdę ma FAIL. Zmieniony link z panelu mógłby więc
  podsunąć nowszy commit, którego recenzja jeszcze nie przeszła.
* Odrzucenie dotyczy tylko tego jednego commita. Nowy commit dostaje nową recenzję B i, jeśli
  znów da FAIL, wymaga nowego odrzucenia.
* merge-guard pokazuje wtedy „Recenzja Codex: odrzucona przez właściciela”, uruchamia ewaluację
  i scala. Recenzja A, CI, `run_checks`, ewaluacja i K1–K3 dalej muszą przejść. Odrzucenie nie
  zużywa rundy i nie podnosi limitu rund.
* `automerge` czyta ten sam plik roota. Linia w pliku innego użytkownika niczego nie odrzuca.
* `automerge` przyjmuje odrzucenie tylko wtedy, gdy przebieg recenzji B ma stan `failed` wyłącznie
  przez werdykt: wszystkie wcześniejsze kroki zielone, zapisana recenzja dotyczy tego PR-a i tego
  commita, ma wiersz `B*` z FAIL i kończy się `VERDICT: fail`, bez wiersza `S*` (niepełna recenzja
  lub czerwone `run_checks`). Timeout, błąd kroku, brak albo ucięty werdykt nadal blokują
  ([HOM-2024](https://linear.app/pawel-linkshell-homelab/issue/HOM-2024)).
* Bez panelu: dopisz linię ręcznie w CT 103 (`echo "<PR> B <sha> HOM-xx powód" >> /etc/homelab/merge-guard-rundy`).
* Odrzucenie podlega tym samym zasadom co rundy: zły albo użyty kod nic nie zapisuje, 5 złych kodów
  blokuje obie strony na 15 min.

## Dlaczego osobna usługa i kod TOTP

Plik rund należy do roota celowo (HOM-865): agent nie może sam dodać sobie rund. Panel :8090 i
wszyscy agenci w CT 103 działają jako `claude`, w LAN-ie bez logowania, więc samo kliknięcie
niczego nie dowodzi. Dowodzi tylko kod z Twojego telefonu. Sekret TOTP leży w
`/etc/homelab/merge-guard-rundy.totp` (root, 0600) i żaden agent go nie odczyta.

* `merge-guard-rundy.service` (root, port **8091**) ma jedno działanie na żądanie: dopisuje jedną
  linię `<PR> <N> HOM-xx panel <czas UTC>` (rundy) albo `<PR> B <sha> HOM-xx panel <czas UTC>`
  (odrzucenie recenzji B) do pliku rund. merge-guard bierze największe `N` danego PR-a.
* Kod wpisujesz tylko na stronie usługi (port **8091**), nigdy w panelu. Panel serwuje użytkownik
  `claude`, więc agent mógłby zmienić jego stronę tak, żeby Twój kod poszedł na inny PR. Stronę
  :8091 serwuje root z plików, których agent nie zmieni. Sprawdź pasek adresu przed wpisaniem kodu.
  Zostaje jedno ryzyko: fałszywa strona na innym porcie albo na :8091, gdy usługa nie działa.
* Strona usługi nie ma skryptów, wysyła formularz tylko do siebie i nie da się jej osadzić w innej
  stronie (CSP `form-action 'self'`, `frame-ancestors 'none'`).
* Usługa odrzuca: zły kod, kod już użyty (każdy 30-sekundowy krok tylko raz), `N` nie większe od
  obecnego przydziału, `N` > 5 (razem z 6 bazowymi najwyżej 11 rund), zły numer PR-a albo zadania. Po 5 złych kodach w 15 min odrzuca
  wszystko przez 15 min, także Twoje kody. Agent może więc celowo zablokować przycisk. To
  świadomie przyjęte ryzyko: wtedy zostaje ręczny wpis z Proxmoxa.
* Jedno żądanie naraz. Połączenie trwa najwyżej 15 s, potem usługa je zamyka, więc wolny klient
  (także taki, który wysyła po bajcie) zajmie ją najwyżej na tyle.
* Usługa działa jako root bez żadnych uprawnień ponad właściciela plików (`CapabilityBoundingSet=`),
  a zapisać może tylko plik rund i swój stan w `/var/lib/merge-guard-rundy/`.
* Kod usługi root pobiera z `origin/main` na GitHubie (HTTPS), nigdy z kopii repo użytkownika
  `claude`. Ścieżka `.ai/platform/engine/merge-guard-rundy/kod/` ma klasę C: scala tylko właściciel.

## Instalacja (właściciel, raz)

W konsoli Proxmoxa:

```sh
pct enter 103
apt install -y qrencode   # opcjonalnie: kod QR w terminalu
curl -fsS --proto =https -o /root/merge-guard-rundy-zainstaluj \
  https://raw.githubusercontent.com/pawellinkshell/homelab/main/.ai/platform/engine/merge-guard-rundy/kod/zainstaluj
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

Pliki pochodzą z `.ai/platform/engine/merge-guard-rundy/kod/`. Bez pełnego zestawu skrypt kończy się
błędem i nic nie zmienia: usługa i plik rund zostają takie, jak były.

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

`python3 .ai/platform/engine/merge-guard-rundy/kod/test_merge_guard_rundy.py` (w CT 104 albo CT 103, nie na
Windowsie).
