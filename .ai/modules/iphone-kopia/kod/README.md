# Kopia iPhone'a na ASUS-ie (CT 201 `iphone-kopia`)

Pełna, zaszyfrowana kopia iPhone'a co wieczór, zamiast Kopii iCloud ([HOM-120](https://linear.app/pawel-linkshell-homelab/issue/HOM-120)). Zdjęcia i filmy są już w Immichu. Kopia zawiera resztę: ustawienia, wiadomości, dane aplikacji, hasła i Zdrowie (te dwa tylko w kopii zaszyfrowanej).

Bez płatnej chmury i bez kopii pośredniej na laptopie. Narzędzia są nieoficjalne (libimobiledevice, usbmuxd z Debiana). Po dużej aktualizacji iOS kopia może przestać działać do czasu poprawki. Dlatego Home Assistant powiadamia, gdy kopii brak dłużej niż 3 dni.

Kopia idzie **tylko przez kabel** ([HOM-1980](https://linear.app/pawel-linkshell-homelab/issue/HOM-1980)). iOS i tak prosi o kod przy każdej kopii, więc telefon jest pod ręką. Wi-Fi przez netmuxd zawiodło 20 i 21 grudnia 2026 r., a netmuxd psuł też połączenie kablem.

## Jak działa

| Godzina | Co się dzieje |
|---|---|
| ~20:40 | Lenovo budzi ASUS-a (listwa i WoL, [HOM-1967](https://linear.app/pawel-linkshell-homelab/issue/HOM-1967)); CT 201 startuje sam (`onboot`) |
| 3 min po starcie | `iphone-kopia-noc.timer` (`OnBootSec`, raz na start) uruchamia `iphone-kopia-noc`. Kopia jest tylko wtedy, gdy ASUS wystartował dziś między 20:30 a 23:00; start nocny (01:00) i dzienny kończą się bez kopii |
| zaraz potem | CT 201 wysyła do Home Assistanta zdarzenie `start`; na telefon przychodzi „podłącz, odblokuj, wpisz kod” |
| próba | W CT 201 `iphone-kopia` szuka telefonu na kablu (gdy go nie widać, restartuje `usbmuxd`) i robi kopię `idevicebackup2`; iOS prosi o kod telefonu |
| co 20 min do 22:30 | Gdy telefonu nie widać, kolejna próba |
| po kopii | Kopia katalogu do PBS na tym samym ASUS-ie: grupa `host/iphone-auto`, retencja 7 dziennych, 4 tygodniowe, 6 miesięcznych |
| zawsze | Poprawki bezpieczeństwa w CT 201 (`unattended-upgrade`); jego zwykłe timery 05:15/05:30 nie działają, bo ASUS jest wtedy wyłączony |
| na końcu | ASUS sam się wyłącza, jeśli jest przed 00:15, PBS nie ma uruchomionych zadań i w CT 201 nie trwa ręczna kopia. Inaczej zostaje włączony, a o ~04:47 wyłącza go nocny łańcuch (wyłączenie czeka na kopię iPhone'a najwyżej 90 min, także na kopię ręczną w CT 201) |

iOS przy każdej kopii prosi o kod telefonu, dlatego kopia nie może się robić w nocy bez człowieka. Wieczorem, po powiadomieniu, podłącz telefon kablem do ASUS-a, odblokuj go i wpisz kod. Ręczne `systemctl start iphone-kopia-noc.service` robi jedną próbę o dowolnej porze i nigdy nie wyłącza ASUS-a. Druga kopia w tym samym czasie kończy się od razu komunikatem „już trwa” (blokada `/run/iphone-kopia.lock`). Kopia, która przekroczy 150 min i nie reaguje na SIGTERM, dostaje SIGKILL minutę później.

Dane leżą na WD12 w `/mnt/datastore/wd12/iphone-kopia` (w CT: `/srv/iphone`). To katalog obok danych PBS, nie w datastore. PBS czyta tylko swoje katalogi (`.chunks`, `vm`, `ct`, `host`, `ns`), tak jak pomija `lost+found` na ext4.

| Katalog | Zawartość |
|---|---|
| `kopia/<UDID>/` | Kopia `idevicebackup2`, jeden aktualny stan (każdy plik zaszyfrowany przez iOS) |
| `lockdown/` | Rekord parowania (`<UDID>.plist`) i tożsamość hosta; bez niego trzeba parować od nowa |
| `stan.json` | Ostatnia próba i ostatnia udana kopia |

`idevicebackup2` trzyma tylko jeden stan, więc historię daje PBS. Zmienione pliki iOS szyfruje osobno, a reszta zostaje bez zmian, więc PBS deduplikuje kolejne wieczory. Tryb `--change-detection-mode metadata` czyta tylko pliki ze zmienionymi metadanymi.

To jest wersjonowanie na tym samym dysku, nie druga lokalizacja. Kopię poza domem opisuje [HOM-17](https://linear.app/pawel-linkshell-homelab/issue/HOM-17).

## Pliki

Część CT (`ct/`: `setup.sh`, `usbmuxd`, skrypty kopii, parowania i testu odczytu) i utworzenie kontenera opisuje [README CT 201](../../../infra/compute/iphone-kopia/kod/README.md).

| Plik w repo | Gdzie | Rola |
|---|---|---|
| [`asus/iphone-kopia-noc`](asus/iphone-kopia-noc) + `.service` + `.timer` | ASUS `pbs` | Wieczór: zdarzenie `start`, próby, kopia do PBS, poprawki w CT, wyłączenie ASUS-a |
| [`asus/asus-poweroff-po-iphone`](asus/asus-poweroff-po-iphone) | ASUS `pbs` | Wymuszone polecenie klucza wyłączania z Lenovo: czeka na kopię iPhone'a |
| [`asus/install.sh`](asus/install.sh) | ASUS `pbs`, root | Instaluje część na hoście i włącza timer |
| [`ha/iphone-kopia.yaml`](ha/iphone-kopia.yaml) | Home Assistant | Dwie automatyzacje: zapis ostatniej kopii, alarm po 3 dniach |
| [`test_iphone_kopia.py`](test_iphone_kopia.py) | repo | Testy skryptów na atrapach: `python3 .ai/modules/iphone-kopia/kod/test_iphone_kopia.py` |

## Instalacja

Pliki z tego katalogu i katalog `ct/` z `.ai/infra/compute/iphone-kopia/kod/ct/` trafiają na ASUS-a (np. do `/root/iphone-kopia`, z `ct/` jako podkatalogiem), potem jako root na ASUS-ie:

```bash
cd /root/iphone-kopia
pct exec 201 -- mkdir -p /root/iphone-kopia
for f in ct/*; do pct push 201 "$f" "/root/iphone-kopia/$(basename "$f")"; done
pct exec 201 -- bash /root/iphone-kopia/setup.sh
bash asus/install.sh
```

Szkielet wdrożenia (HOM-1980): pve-op nie sięga ASUS-a, więc komponent `iphone-kopia` w `policy.toml` instaluje tylko znacznik [`NOP`](NOP) na pve (`ssh pve-op deploy iphone-kopia`, [`manifest.json`](manifest.json)). Nie zmienia nic na ASUS-ie ani w CT 201: instalacja zostaje ręczna, jak wyżej. Smoke `NOP: kopia na ASUS-ie` zawsze daje SKIP, bo ASUS w dzień jest wyłączony, a kopia wymaga telefonu. Wycofanie: `git revert` zmiany, potem znowu `setup.sh` w CT 201 i `asus/install.sh` na ASUS-ie, tak jak wyżej. Prawdziwy cel ASUS w pve-op: HOM-1982.

Automatyczne poprawki w CT: [`.ai/infra/updates/unattended-upgrades/kod/install.sh 201`](../../../../.ai/infra/updates/unattended-upgrades/kod/README.md), uruchomione na ASUS-ie. Raport aktualizacji ASUS-a ([`.ai/infra/updates/update-report/kod`](../../../../.ai/infra/updates/update-report/kod/README.md)) w nowej wersji pokazuje CT 201 w kafelku „Systemy”; skopiuj go na ASUS-a tak jak wcześniej.

## Parowanie

Raz, przy włączonym ASUS-ie (włącz go ręcznie albo zrób to wieczorem, po wybudzeniu):

1. iPhone kablem USB-C do ASUS-a, telefon odblokowany.
2. Na ASUS-ie: `pct exec 201 -- /usr/local/sbin/iphone-kopia-paruj` (pełna ścieżka: `pct exec` nie szuka w `/usr/local/sbin`).
3. Na telefonie: „Zaufaj” i kod.
4. Skrypt pyta o **hasło kopii**. Najpierw zapisz je w sejfie (Vaultwarden, kolekcja `Infrastruktura`, wpis „iPhone — hasło kopii”). Bez hasła kopia jest bezużyteczna, a iOS nie pozwala go odzyskać; zmiana wymaga resetu ustawień telefonu.

Jeśli szyfrowanie było już włączone wcześniej (np. kopia na komputerze), skrypt nie pyta o hasło. Zmień wtedy stare hasło na nowe z sejfu, kablem i z odblokowanym telefonem. `changepw` bierze oba hasła jako argumenty, więc wczytaj je bez wyświetlania:

```bash
pct exec 201 -- systemctl restart usbmuxd && sleep 15
pct exec 201 -- bash -c 'read -rs -p "Stare hasło: " OLD; echo; read -rs -p "Nowe hasło: " NEW; echo; idevicebackup2 changepw "$OLD" "$NEW" /srv/iphone; rc=$?; unset OLD NEW; exit $rc'
```

Na telefonie potwierdź kodem. Kod 0 oznacza, że hasło jest zmienione. Gdy starego hasła nie znasz: iPhone → Ustawienia → Ogólne → Przenieś lub resetuj → Resetuj → Resetuj wszystkie ustawienia (dane zostają), potem parowanie od nowa.

Rekord parowania jest na WD12 (`/srv/iphone/lockdown`), więc przeżyje odtworzenie CT. Gdy iOS go unieważni (np. „Resetuj lokalizację i prywatność”), powtórz parowanie.

Po zmianie mostka (`netmuxd` → `usbmuxd`, [HOM-1980](https://linear.app/pawel-linkshell-homelab/issue/HOM-1980)) porównaj nazwy: `ls /srv/iphone/lockdown /srv/iphone/kopia` i `idevice_id -l`. `iphone-kopia` wymaga dokładnie jednego rekordu `<UDID>.plist` (poza `SystemConfiguration.plist`). Gdy UDID różni się zapisem (np. bez myślników), najpierw skopiuj `lockdown/` obok, zmień nazwę starego rekordu na UDID z `idevice_id -l` i sprawdź `idevicepair -u <UDID> validate`. Jeśli to nie działa, przenieś stary rekord poza `lockdown/` i uruchom `iphone-kopia-paruj`. Katalog `kopia/<UDID>` też zmień na nowy UDID, inaczej `idevicebackup2` zrobi pełną kopię od zera (ok. 97 GB).

## Pierwsza pełna kopia

Pierwsza kopia ma ok. 100–200 GB i nie zmieści się w wieczornym oknie. Zrób ją kablem przy włączonym ASUS-ie w dzień:

```bash
pct exec 201 -- env IK_BACKUP_TIMEOUT=8h /usr/local/sbin/iphone-kopia
systemctl start iphone-kopia-noc.service     # druga, mała kopia + pierwszy zapis do PBS
journalctl -u iphone-kopia-noc.service -n 30 --no-pager
```

Potem wyłącz ASUS-a (`ssh pve-op asus-poweroff` albo przycisk). Kolejne wieczory robią tylko przyrosty.

## Historia w PBS

Token tylko dla tej kopii, na ASUS-ie jako root:

```bash
proxmox-backup-manager user create iphone-kopia@pbs
proxmox-backup-manager user generate-token iphone-kopia@pbs asus      # pokazuje sekret raz
proxmox-backup-manager acl update /datastore/wd12 DatastorePowerUser --auth-id 'iphone-kopia@pbs'
proxmox-backup-manager acl update /datastore/wd12 DatastorePowerUser --auth-id 'iphone-kopia@pbs!asus'
FP=$(proxmox-backup-manager cert info | awk '/Fingerprint/ {print $NF}')
read -rs -p 'Sekret tokenu: ' S; echo
umask 077
printf 'PBS_REPOSITORY=iphone-kopia@pbs!asus@localhost:wd12\nPBS_PASSWORD=%s\nPBS_FINGERPRINT=%s\n' "$S" "$FP" \
  > /etc/proxmox-backup/iphone-kopia.env
unset S
```

`DatastorePowerUser` pozwala dodawać kopie i przycinać tylko własne grupy (jak token Immicha z Lenovo). Uprawnienie dostaje i użytkownik, i token: token ma tylko te prawa, które ma też jego użytkownik, więc samo ACL tokenu nie wystarczy.

## Wyłączanie ASUS-a

Lenovo (nocny `pbs-poweroff` i `ssh pve-op asus-poweroff`) wyłącza ASUS-a ograniczonym kluczem SSH ([ASUS PVE](../../../infra/nodes/asus/kod/README.md#wol-i-wyłączanie)). Przed wdrożeniem kopii iPhone'a wymuszonym poleceniem klucza było `systemctl poweroff --no-block`, a kopia mogła wtedy jeszcze trwać. W `/etc/pve/priv/authorized_keys` na ASUS-ie, w linii tego klucza (ograniczonej do `192.168.51.10`), wartość `command="…"` ma być taka:

```text
command="/usr/local/sbin/asus-poweroff-po-iphone"
```

Pozostałe opcje i sam klucz zostaw bez zmian. Zrób to dopiero po `asus/install.sh`, bo wcześniej skryptu nie ma i wyłączanie przestałoby działać.

Edytuj `/etc/pve/priv/authorized_keys`, nie `/root/.ssh/authorized_keys`: na Proxmoxie to drugie jest dowiązaniem do pierwszego. Narzędzie, które podmienia plik (np. `sed -i`), robi z dowiązania zwykły plik, a przy starcie PVE (`ssh_merge_keys`) dokleja go do starej wersji i nie usuwa powtórzonych wpisów ed25519. Wtedy pierwszy, stary wpis wyłącza ASUS-a bez czekania na kopię. Po zmianie sprawdź na ASUS-ie, że żaden wpis nie uruchamia `systemctl poweroff` (polecenie nie może nic wypisać):

```bash
grep -n 'systemctl poweroff' /etc/pve/priv/authorized_keys
```

Gdy `iphone-kopia-noc.service` nie działa, skrypt wyłącza ASUS-a od razu, tak jak dotąd. Gdy działa albo w CT 201 widać proces `iphone-kopia` lub `idevicebackup2` (ręczna kopia), czeka na ich koniec, najwyżej 90 minut.

Wieczorem ASUS wyłącza się sam: `iphone-kopia-noc` po kopii (albo po ostatniej próbie) robi `systemctl poweroff --no-block`, jeśli jest przed 00:15 i `proxmox-backup-manager task list` nie pokazuje uruchomionych zadań PBS, a w CT 201 nie trwa ręczna kopia. W innym wypadku ASUS zostaje włączony do nocnego łańcucha. Ręczne uruchomienie nigdy go nie wyłącza.

## Powiadomienie w HA

1. Ustawienia → Urządzenia i usługi → Pomocnicy → Utwórz pomocnika → „Data i/lub czas” → nazwa `iphone_kopia_ostatnia`, „Data i czas”.
2. Dwie automatyzacje z [`ha/iphone-kopia.yaml`](ha/iphone-kopia.yaml): każdą wklej osobno (Utwórz automatyzację → ⋮ → „Edytuj w YAML”). W pierwszej wpisz własny losowy `webhook_id` (`openssl rand -hex 24`). W obu podmień `notify.mobile_app_iphone` na akcję z automatyzacji „Poczta - raport dzienny”. Pierwsza obsługuje dwa zdarzenia z jednego webhooka (HA pozwala na jedną automatyzację na `webhook_id`): `start` wysyła prośbę o kod, a tylko `ok` ustawia pomocnika.
3. W CT 201 zapisz adres webhooka:

```bash
pct exec 201 -- bash -c 'read -rs -p "Losowy ciąg webhooka: " H && printf "http://192.168.51.11/api/webhook/%s\n" "$H" > /etc/iphone-kopia/ha.webhook; unset H; chmod 600 /etc/iphone-kopia/ha.webhook; echo'
```

Przy następnym wieczornym starcie przychodzi prośba o kod, a po udanej kopii pomocnik pokazuje jej czas. Alarm przychodzi o 09:00, gdy ostatnia kopia jest starsza niż 3 dni.

## Test odtwarzalności

Na ASUS-ie: `pct exec 201 -- /usr/local/sbin/iphone-kopia-sprawdz`. Skrypt pyta o hasło kopii, odszyfrowuje manifest do katalogu tymczasowego, pokazuje liczbę plików według domen i odszyfrowuje historię połączeń. Na końcu ma być `TEST ODCZYTU: OK`. Wszystko, co zapisał, usuwa.

Pełne odtworzenie na telefon: `idevicebackup2 restore --system --settings /srv/iphone/kopia` (kablem) albo skopiuj `kopia/<UDID>` z PBS na Maca i odtwórz w Finderze.

## Aktualizacje

| Warstwa | Jak |
|---|---|
| Debian w CT 201 (w tym libimobiledevice) | `unattended-upgrades` (tylko security), uruchamiane co wieczór przez `iphone-kopia-noc` |
| `iphone-backup-decrypt` | Renovate (`ct/requirements-narzedzia.txt`); używane tylko jednorazowo w tymczasowym venv |
| Host ASUS | Jak dotąd: raport aktualizacji, ręczne okno w sobotę |

## Sprawdzenie

- `journalctl -u iphone-kopia-noc.service --since today` na ASUS-ie: „Kopia gotowa” i „Kopia iPhone'a w PBS”.
- `pct exec 201 -- cat /srv/iphone/stan.json`: `wynik`, `ostatnia_udana`.
- Panel PBS → datastore `wd12` → grupa `host/iphone-auto`; kafelek PBS na Homepage pokazuje czas ostatniej kopii grupy, gdy ASUS działa.
- Kafelek „Kopia iPhone'a” (strona Kopie i aktualizacje) i wiersz „CT 201” w kafelku „Systemy”.

## Co dalej z iCloud po migracji do Immicha

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-10](https://linear.app/pawel-linkshell-homelab/issue/HOM-10). To analiza i rekomendacja, nie wdrożenie. Z repo i Linear sprawdzono tylko to, co tam jest zapisane. Ustawień iPhone'a i konta Apple agent nie widzi: punkty „do sprawdzenia na telefonie” wykonuje właściciel. Ceny planów iCloud trzeba sprawdzić w ustawieniach konta.

### Stan

- Immich ma 13 080 z 13 080 zdjęć i filmów. Biblioteka (848 GB, łącznie z innymi źródłami niż iPhone) leży na Crucial i trafia do nocnego backupu PBS (`host/immich-library-auto`).
- iPhone „iPhoneJan” (256 GB, zajęte ok. 205 GB) ma dziś włączone Zdjęcia iCloud i Kopię iCloud. Plan iCloud jest wykupiony i według zadania zapełniony (stan konta do sprawdzenia na telefonie).
- Kopia całego telefonu na ASUS-ie zamiast Kopii iCloud: [HOM-120](https://linear.app/pawel-linkshell-homelab/issue/HOM-120) (PR #242; CT 201 działa na ASUS-ie, odczyt 6 grudnia 2026 r., [HOM-1099](https://linear.app/pawel-linkshell-homelab/issue/HOM-1099); pierwsza pełna kopia jeszcze niezapisana w HOM-120).
- Kopia poza domem: [rekomendacja HOM-17](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/README.md#kopia-poza-domem-zakres-szyfrowanie-rekomendacja), jeszcze niewdrożona.

### Od czego dziś zależy iCloud

| Funkcja iCloud | Czy Immich ją zastępuje | Uwagi |
|---|---|---|
| **Zdjęcia iCloud** (biblioteka, synchronizacja między urządzeniami) | tak, dla archiwum | Immich ma kopię, ale nie ma synchronizacji z aplikacją Zdjęcia ani edycji „przy okazji”. Nowe zdjęcia muszą trafiać do Immicha aplikacją Immich (kopia w tle). |
| **Optymalizuj miejsce** | nie dotyczy | Jeśli jest włączone, na telefonie część oryginałów to miniatury. Wyłączenie Zdjęć iCloud bez pobrania oryginałów zostawia na telefonie tylko to, co jest lokalnie. |
| **Kopia iCloud** (aplikacje, ustawienia, wiadomości, układ ekranu) | nie, dopiero [HOM-120](https://linear.app/pawel-linkshell-homelab/issue/HOM-120) | Dziś jedyna kopia stanu telefonu poza zdjęciami. |
| **iCloud Drive** i dane aplikacji | nie | Do sprawdzenia na telefonie, ile zajmuje i czy coś na nim żyje (np. vault Obsidiana, [HOM-27](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/wiedza/kod/README.md#forgejo-czy-github-dla-domowej-wiedzy)). |
| **Udostępnione albumy** | nie | Zdjęcia w nich nie liczą się do limitu, ale znikną dla znajomych po wyłączeniu iCloud. Do przeniesienia ręcznie ([udostępnianie plików](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/wymiana/kod/README.md#udostepnianie-plikow)). |
| **Pęk kluczy, Znajdź, Apple ID, poczta @icloud** | nie | Nie zależą od planu płatnego (darmowe 5 GB), nie wymagają zmian. |

**Najważniejsze ryzyko:** biblioteka Immicha i jej kopia PBS stoją w tym samym mieszkaniu. Dopóki [kopia poza domem](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/README.md#kopia-poza-domem-zakres-szyfrowanie-rekomendacja) nie działa, **iCloud jest jedyną kopią zdjęć poza domem**. Rezygnacja z iCloud przed HOM-17 zostawia 13 080 zdjęć bez ochrony przed pożarem, zalaniem i kradzieżą.

### Opcje

| Opcja | Koszt | Ryzyko | Ocena |
|---|---|---|---|
| A. Zostawić wszystko | obecny plan | brak | tymczasowo bezpiecznie, ale to opłata za duplikat |
| B. Obniżyć plan do mniejszego (np. 50 GB lub 200 GB) | niższy | iCloud pełny: kopia przestaje się robić, Zdjęcia iCloud nie przyjmują nowych | niezalecane: pełny iCloud psuje kopię telefonu |
| C. Wyłączyć Zdjęcia iCloud, zostawić Kopię iCloud | średni lub niski | trzeba najpierw pobrać oryginały na telefon (256 GB nie pomieści ok. 200 GB zdjęć + reszty z zapasem) | wykonalne dopiero po sprawdzeniu miejsca |
| **D. Etapami: najpierw kopia ASUS i kopia poza domem, potem wyłączenie iCloud i plan darmowy** | po zakończeniu: 0 | najmniejsze | **rekomendowane** |

Uwaga do C i D: kasowanie zdjęć przy włączonych Zdjęciach iCloud kasuje je na wszystkich urządzeniach i w iCloud. Wyłączenie Zdjęć iCloud wymusza wybór „Pobierz” albo „Usuń z iPhone'a” (krok 3 poniżej); „Usuń” wolno wybrać dopiero, gdy Immich i kopia poza domem mają komplet. Wcześniej nie kasować zdjęć „żeby zwolnić miejsce”.

### Rekomendacja i kolejność

1. **Teraz:** nic nie zmieniać w iCloud poza jednym sprawdzeniem: „Ustawienia → [Twoje imię] → iCloud → Kopia iCloud” pokazuje datę ostatniej udanej kopii. Jeśli jest stara (plan pełny), kopia telefonu nie powstaje: do czasu HOM-120 można zrobić ręczną kopię kablem na komputerze albo tymczasowo kupić większy plan. Włączyć w aplikacji Immich kopię w tle nowych zdjęć (jeśli jeszcze nie jest), żeby nowe zdjęcia też trafiały do Immicha.
2. **Po wdrożeniu HOM-120** (zaszyfrowana kopia telefonu na 12 TB, 3 udane wieczory z rzędu, test odczytu, alarm w HA): wyłączyć **Kopię iCloud**. Wcześniej zostaje, bo to jedyna kopia stanu telefonu.
3. **Po wdrożeniu kopii poza domem (HOM-17)** i sprawdzeniu pierwszego pełnego wysłania biblioteki Immicha: wyłączyć **Zdjęcia iCloud**. Po wyłączeniu Optymalizuj miejsce przestaje działać, a iOS zapyta, co zrobić ze zdjęciami: „Pobierz zdjęcia i wideo” albo „Usuń z iPhone'a”. Oryginały (ok. 200 GB) nie zmieszczą się na 256 GB, więc wybierz „Usuń z iPhone'a”: na telefonie zostaną tylko zdjęcia zapisane lokalnie w pełnej rozdzielczości, komplet jest w Immichu i w kopii poza domem, a Apple trzyma bibliotekę jeszcze przez okres karencji. Wybierz to dopiero po sprawdzeniu poniższym. Sprawdzić, że w Immichu liczba zdjęć dalej się zgadza.
4. Sprawdzić iCloud Drive i udostępnione albumy, przenieść potrzebne.
5. **Obniżyć plan do darmowego 5 GB** (dane ponad limit Apple usuwa po okresie karencji, więc dopiero gdy wszystko jest skopiowane) i potwierdzić, że nic nie przestaje działać (poczta, Pęk kluczy).

Kroków 2 i 3 nie trzeba robić razem. Plan można obniżyć dopiero po kroku 3: do tego czasu opłata za miejsce jest ceną ochrony zdjęć poza domem.

### Decyzja dla właściciela

Czy akceptujesz kolejność z opcji D: iCloud zostaje do czasu działającej kopii telefonu na ASUS-ie (HOM-120) i kopii poza domem (HOM-17), a dopiero potem wyłączasz Kopię i Zdjęcia iCloud i schodzisz do planu darmowego? Zadanie HOM-10 zamykamy z tą decyzją, a same kliknięcia czekają na spełnienie warunków.
