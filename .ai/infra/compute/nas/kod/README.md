# Dysk sieciowy: CT 106 `nas` z Sambą

Wdrożenie [szybkiego dysku sieciowego](#szybki-dysk-sieciowy-badanie-i-decyzja) ([HOM-281](https://linear.app/pawel-linkshell-homelab/issue/HOM-281)) na dysku właściciela: **HDD 2,5" 750 GB, 7200 obr./min**. Opis w [Lenovo PVE](../../../nodes/lenovo/kod/README.md#dysk-sieciowy-ct-106), adres w [mapie adresów](../../../nodes/network/kod/README.md).

| Element | Ustawienie |
|---|---|
| Dysk na hoście | ext4 z etykietą `szybki`, `/mnt/szybki`, `/etc/fstab` po UUID z `nofail` |
| Kontener | CT 106 `nas`, Debian 13, unprivileged, `192.168.51.23` (`nas.home`), MAC `BC:24:11:4E:A5:06`; dysk jako `mp0` → `/srv/szybki`, `backup=0` |
| Samba | SMB3 z obowiązkowym podpisywaniem, bez gościa i NetBIOS, port 445 tylko z sieci domowej; rozszerzenia Apple (`fruit`) dla macOS i aplikacji Pliki |
| Udziały | `wspolne` (oboje, grupa `rodzina`), `prywatne-pawel`, `prywatne-domownik` (tylko właściciel udziału) |
| Konta | `pawel`, `domownik`: tylko Samba, bez logowania do systemu; hasła tylko w sejfie |
| Kopia | System CT: nocny `vzdump`. Dane: `host/nas-auto` w `immich-pbs-backup` (14 dni, 8 tygodni, 12 miesięcy) |
| Kontrola | `vzdump-check` (po nocnym backupie i o 06:00): dysk zamontowany, SMART dobry, zajętość do 85 % |
| Aktualizacje | `unattended-upgrades` (tylko security, ok. 05:30), Samba z repozytorium Debiana |
| Panel | Kafelek „Dysk sieciowy” (strona Aplikacje) i wiersz CT 106 w „Systemy” |

## Pliki

| Plik | Gdzie działa | Co robi |
|---|---|---|
| `nas-dysk` | `pve`, root | `lista` i `sprawdz <numer>` tylko czytają; `formatuj <numer> --potwierdz <numer>` usuwa dane z wybranego dysku, zakłada ext4, wpis w fstab i montuje. Dysk wybiera się **tylko po numerze seryjnym**; dysk systemowy, Crucial, każdy zamontowany i każdy w użyciu przez LVM, RAID albo szyfrowanie są odrzucane |
| `utworz-ct.sh` | `pve`, root | Tworzy CT 106 (jeśli go nie ma), uruchamia `ct/setup.sh` i instaluje `unattended-upgrades`. Tylko raz: na istniejącym CT 106 zmiany w `ct/` wgrywają polecenia z „Wycofanie”, krok 2 |
| `ct/setup.sh` | CT 106, root | Samba, konta, katalogi udziałów, nftables, wyłączone `nmbd` i SSH, sprawdzenia na końcu |
| `ct/smb.conf`, `ct/nftables.conf` | CT 106 | Konfiguracja Samby i zapory |
| `test_nas.py` | CT 103 / CI | `python3 .ai/infra/compute/nas/kod/test_nas.py` |

## Wdrożenie

Dysk w zatoce 2,5" L480 musi mieć **7 mm** grubości. Dysk 9,5 mm (większość modeli 750 GB 7200 obr./min) się nie zmieści: wtedy obudowa USB 3 na wolnym porcie, najlepiej z własnym zasilaniem albo kablem Y (dysk 7200 obr./min przy starcie bierze więcej prądu, niż daje jeden port).

Kroki 2–4 to polecenia na `pve` jako root. Agent wysyła je z CT 103 jednym wywołaniem (pas 3, `ssh pve-ask`, zatwierdza właściciel), z kopii plików z `origin/main`. Przykład dla kroku 2:

```bash
cd ~/homelab && git fetch -q origin && git archive origin/main .ai/infra/compute/nas/kod .ai/infra/updates/unattended-upgrades/kod | ssh pve-ask 'set -e; rm -rf /tmp/hom281; mkdir /tmp/hom281; tar -C /tmp/hom281 -xf -; sudo python3 /tmp/hom281/.ai/infra/compute/nas/kod/nas-dysk lista # HOM-281'
```

1. **Właściciel:** podłącza dysk do Lenovo i zakłada na routerze rezerwację `192.168.51.23` dla MAC `BC:24:11:4E:A5:06`, nazwa `nas`.
2. **Rozpoznanie (tylko odczyt):** `nas-dysk lista`, potem `nas-dysk sprawdz <numer>`. Oczekiwane: SMART `PASSED`, 0 realokowanych i oczekujących sektorów, rozmiar ok. 750 GB, a w kolumnie stanu „kandydat”.
3. **Formatowanie (usuwa dane z tego dysku):** `nas-dysk formatuj <numer> --potwierdz <numer>`. Na końcu rusza długi test SMART (ok. 2 h, dysk działa w tym czasie); wynik w `nas-dysk sprawdz <numer>`.
4. **Kontener:** `utworz-ct.sh` (z katalogu `/tmp/hom281/.ai/infra/compute/nas/kod`). Na końcu pokazuje konfigurację CT i czy adres odpowiada.
5. **Hasła (właściciel):** niżej.
6. **Panel, kontrola i kopia:** po scaleniu PR agent wdraża `homepage`, `nightly-backup` i `vzdump-check` przez pve-op, a po pierwszej nocy sprawdza grupę `host/nas-auto` w PBS i log `vzdump-check`.

### Hasła

Hasła Samby ustawia właściciel. Każde hasło najpierw zapisz w sejfie (Vaultwarden, wpis „Dysk sieciowy — pawel” i „Dysk sieciowy — domownik”), potem na `pve` jako root, osobno dla każdej osoby:

```bash
read -rs -p "Hasło Samby dla pawel: " P; echo; printf '%s\n%s\n' "$P" "$P" | pct exec 106 -- smbpasswd -s -a pawel; unset P
```

```bash
read -rs -p "Hasło Samby dla domownik: " P; echo; printf '%s\n%s\n' "$P" "$P" | pct exec 106 -- smbpasswd -s -a domownik; unset P
```

Sprawdzenie (bez haseł): `pct exec 106 -- pdbedit -L` pokazuje oba konta.

## Podłączanie

- macOS: Finder → Idź → Połącz z serwerem → `smb://nas.home/wspolne`.
- iPhone: Pliki → … → Połącz z serwerem → `smb://nas.home`. Poza domem działa przez Tailscale (router podsieci na `pve`); iPhone ma Tailscale „On Demand”, w domowym Wi-Fi wyłączony.
- Windows: `\\nas.home\wspolne`.

## Test szybkości

Z komputera w sieci domowej (1 GbE albo 2,5 GbE), plik 10 GB, zapis i odczyt; wynik dopisz w tabeli:

| Data | Klient i łącze | Zapis | Odczyt |
|---|---|---|---|
| — | — | — | — |

Oczekiwanie: HDD 7200 obr./min daje ok. 100–130 MB/s, czyli tyle, ile klient na 1 GbE.

## Sprawdzenie

- `ssh pve-op diag pve disk`: wiersz `/mnt/szybki`.
- `ssh pve-op logs pve vzdump-check.service --since 1d`: linia `dysk sieciowy OK: …`.
- `ssh pve-op logs pve immich-library-backup.service --since 1d`: „Backup dysku sieciowego i retencja zakończone.”
- Gość odrzucony: `smbclient -N -L //nas.home` kończy się błędem.

## Wycofanie

CT 106 jeszcze nie istnieje, więc żaden z tych kroków nie był sprawdzony na żywo; wynikają z `ct/setup.sh`.

1. Cofnij zmianę w repo (`git revert`, PR, scalenie).
2. Na `pve` jako root (agent: pas 3, kopia plików z `origin/main` jak w „Wdrożenie”), w `.ai/infra/compute/nas/kod`:

   ```bash
   pct exec 106 -- mkdir -p /root/nas-setup
   for f in setup.sh smb.conf nftables.conf; do pct push 106 "ct/$f" "/root/nas-setup/$f" --perms 0755; done
   pct exec 106 -- /root/nas-setup/setup.sh
   ```

   Skrypt przywraca `smb.conf` i zaporę, restartuje Sambę (otwarte połączenia się zrywają) i na końcu sprawdza port 445 oraz odmowę dla gościa.
3. Sprawdź: `ssh pve-op status 106 smbd.service`.

- Skrypt nie usuwa tego, co dodała cofnięta zmiana (konta, katalogi udziałów, pakiety), i nie obniża wersji pakietów. Usuń to ręcznie; katalog udziału dopiero po sprawdzeniu, że nie ma w nim danych.
- Snapshotu CT nie da się zrobić, bo ma dysk z hosta (`mp0`). Ostatnia możliwość to nocny `vzdump` („Odtworzenie”): cofa system CT i hasła Samby, a plików w `/mnt/szybki` nie rusza (`backup=0`).

## Odtworzenie

- Kontener: z nocnego `vzdump` albo od zera `utworz-ct.sh` (konta i hasła ponownie).
- Dane: z PBS, grupa `host/nas-auto` (`proxmox-backup-client restore … nas.pxar /mnt/szybki`), po podłączeniu nowego dysku i `nas-dysk formatuj`.

## Szybki dysk sieciowy: badanie i decyzja

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-15](https://linear.app/pawel-linkshell-homelab/issue/HOM-15), projekt „Multi-gig, SFP+ i szybki dysk sieciowy”. To badanie i rekomendacja, nie wdrożenie. Ceny są orientacyjne (przedziały z końca 2026 r., bez sprawdzania sklepów): przed zakupem sprawdź bieżące. Dane o dyskach pochodzą z API PVE (token tylko do odczytu) i `df` w CT 101; fizyczne zatoki laptopa trzeba obejrzeć.

> **Decyzja i wdrożenie (15 listopada 2026 r., [HOM-281](https://linear.app/pawel-linkshell-homelab/issue/HOM-281)):** zamiast kupować SSD właściciel daje własny dysk **HDD 2,5" 750 GB, 7200 obr./min**. Taki dysk (ok. 100–130 MB/s) wystarcza dla klientów na 1 GbE; przy 2,5 GbE jest wąskim gardłem, więc SSD z wariantu B zostaje na później. Uwaga fizyczna: zatoka L480 ma **7 mm**, a większość dysków 750 GB 7200 obr./min ma **9,5 mm** i się w niej nie zmieści; wtedy dysk idzie do obudowy USB 3 (wolny port: patrz HOM-281). Adres to `.23`, nie `.18` (`.18` dostał CT 201, `.21`–`.22` są proponowane dla pralki i suszarki). Wdrożenie: [Lenovo PVE, CT 106](../../../nodes/lenovo/kod/README.md#dysk-sieciowy-ct-106), instalacja: rozdział [Wdrożenie](#wdrożenie) wyżej.

### Wymagania

- Szybki, zawsze dostępny dysk w sieci domowej dla komputerów, telewizora i telefonów (pliki robocze, duże kopie, biblioteki).
- Dostęp spoza domu przez Tailscale, bez otwierania portów.
- Nie ryzykować istniejących danych, a zwłaszcza datastore PBS `wd12` z kopiami.
- Nowe dane objęte kopią zapasową.

### Stan obecny (odczyt tylko do odczytu)

| Element | Stan |
|---|---|
| Lenovo L480, dysk systemowy | NVMe 512 GB (LENSE30512…), zdrowie `PASSED`, wskaźnik zużycia PVE `93`. `local-lvm` 374 GB, zajęte 24%; `local` 101 GB, zajęte 7% |
| Lenovo L480, `/mnt/crucial` | Crucial X9 Pro USB, 2 TB (`/dev/sda1`, ext4): **947 GB zajęte, 801 GB wolne (55%)**. Immich, dokumenty, poczta, media |
| Lenovo L480, wolne miejsca | PVE widzi tylko NVMe i Crucial. Laptop L480 ma oficjalnie jedno gniazdo M.2 2280 (zajęte) i zatokę 2,5" SATA 7 mm; w liście dysków PVE nie ma dysku SATA, więc zatoka **prawdopodobnie jest wolna**. Do potwierdzenia fizycznie (zdjęcie po zdjęciu pokrywy; wymaga wyłączenia hosta). Porty: 2 × USB-A 3.x i USB-C z Thunderbolt 3; zajęte są dwa (Crucial i karta sieciowa), którymi dokładnie, sprawdź przy otwieraniu |
| ASUS N550JK | SSD 256 GB systemowy, WD12 USB 12 TB (`wd12`: 969 GB zajęte z 11,3 TB). **Włączony tylko ok. 01:00–04:47** na nocną kopię |
| Sieć Lenovo | Przejściówka USB 2,5 GbE (UGREEN) w porcie 10G routera RT-AX89X; zaobserwowane 2500 Mb/s. Sufit transferu z Lenovo ok. **280 MB/s** |
| Sieć w domu | Router RT-AX89X: 2 porty 10G (RJ45 i SFP+) oraz 8 × 1 GbE. Większość urządzeń: 1 GbE (ok. 110 MB/s) lub Wi-Fi 6 (realnie 50–100 MB/s). Switch multi-gig z SFP+ dopiero wybierany ([HOM-14](https://linear.app/pawel-linkshell-homelab/issue/HOM-14)), bez decyzji |

Wniosek o szybkości: przy 1 GbE na kliencie ogranicza go kabel (ok. 110 MB/s), więc nawet dysk SATA (ok. 500 MB/s) nie jest wąskim gardłem. Przy 2,5 GbE sufitem jest 280 MB/s, nadal poniżej SATA. NVMe w obudowie USB (ok. 900 MB/s) daje zapas dopiero przy sieci 10 Gb/s po stronie Lenovo, czyli po zakupie adaptera Thunderbolt 3 → 10 GbE i switcha z HOM-14. **Kupowanie dysku szybszego niż SATA ma sens dopiero razem z siecią 10 GbE.**

### Opcje

| Opcja | Koszt orientacyjny | Szybkość realna | Zalety | Wady i ryzyko |
|---|---|---|---|---|
| **A. Wolne miejsce na Crucial** (801 GB wolne) | 0 zł | do ok. 280 MB/s (limit sieci) | zero zakupów, start od razu | ten sam dysk co Immich, dokumenty i poczta: konkurencja o USB i miejsce; jeden dysk USB to jeden punkt awarii dla wszystkiego; 801 GB szybko się kończy |
| **B. SSD SATA 2,5" w zatoce L480** | 1 TB: 300–450 zł; 2 TB: 600–900 zł | ok. 500 MB/s (powyżej limitu 2,5 GbE) | osobny dysk, nie zajmuje portu USB, brak kabli, stabilny (SATA, nie USB) | wymaga otwarcia laptopa i wyłączenia hosta (przerwa w usługach, najlepiej poza oknem 01:30–05:00); trzeba potwierdzić, że zatoka jest wolna i jest w niej wspornik |
| **C. SSD NVMe w obudowie USB 3.2 Gen2 (10 Gb/s)** | obudowa 80–150 zł + NVMe 1 TB 350–500 zł (2 TB 700–1000 zł) | do ok. 900 MB/s | bez otwierania laptopa; szybszy od SATA, gotowy na 10 GbE; można przenieść na inny host | kolejny dysk na USB (jak Crucial: zdarzają się resety UAS i nagrzewanie); zajmuje trzeci i ostatni port USB (wolny może być tylko jeden, patrz wyżej), a Thunderbolt jest potrzebny na adapter 10 GbE; kolejny kabel |
| D. Wymiana lub powiększenie NVMe systemowego | 400–1000 zł | najszybszy | najmniej kabli | **odradzam**: ryzyko dla PVE i wszystkich gości, długi przestój, nie rozwiązuje dostępu po sieci |
| E. Użycie WD12 (12 TB) | 0 zł | dysk USB HDD, ok. 150 MB/s | ogromna pojemność | **odrzucone**: ASUS działa tylko ok. 3 h w nocy, a na dysku są kopie PBS (jedyna kopia zapasowa całego homelabu). Nie ruszamy, nie współdzielimy |

Adapter 10 GbE (tylko jeśli w HOM-14 powstanie switch z 10G): Thunderbolt 3 → 10 GbE RJ45/SFP+ dla L480 to ok. 500–900 zł. Zastąpiłby przejściówkę USB 2,5 GbE. Obecny port 10G routera zostaje alternatywą, jeśli switch nie powstanie. Nie wpływa na wybór dysku A/B/C, ale zmienia, czy opcja C ma sens.

### Protokół i architektura

- **SMB (Samba)**: działa w Windows, macOS, iOS (Pliki), Androidzie, telewizorach i Linuksie bez dodatków. NFS odpada (słabo na iPhone i Windows), WebDAV jest wolniejszy.
- **Osobny kontener CT 106 `nas`** (Debian 13, unprivileged), tylko Samba; dysk dołączony przez `mp0` z `/mnt/szybki` na hoście. Dane nie siedzą w CT 101 (Docker), aby usługa i jej dane nie zależały od stosów aplikacji i ich aktualizacji.
- **Adres:** pierwszy wolny statyczny w chwili wdrożenia: `.23` (`.18`–`.20` zajęte, `.21`–`.22` proponowane dla pralki i suszarki; sprawdzone: mapa, rezerwacja na routerze, ARP; rezerwację zakłada właściciel). Nazwa `nas.home` z rezerwacji routera.
- **Konta:** osobny użytkownik na osobę, hasła w sejfie Bitwarden, brak gościa. Podział: `wspolne` (cała rodzina), `prywatne-<osoba>`. Bez dostępu do `/mnt/crucial`.
- **Zdalnie:** Tailscale na `pve` jest już routerem podsieci `192.168.51.0/24`, więc `smb://nas.home` (adres `.23` w tej sieci) działa przez tailnet bez dodatkowej konfiguracji (iPhone: Tailscale „On Demand”, w domowym Wi-Fi wyłączony, więc dostęp zdalny tylko w sieci komórkowej lub po włączeniu ręcznie). Port 445 nie jest wystawiany do internetu i nie używamy Funnel.
- **Zabezpieczenia:** SMB 3 z podpisywaniem, minimalna wersja protokołu SMB3, brak NetBIOS, zapora PVE tylko dla LAN i tailnetu. Zasada „tylko LAN” jak dla reszty usług.

### Kopia zapasowa

- Dysk z danymi **nie wchodzi w `vzdump`** (bind mount, `backup=0` na `mp0`): kopia kontenera obejmuje tylko system i konfigurację Samby (małe).
- Dane: nowy krok `pxar` w `immich-pbs-backup` (grupa `host/nas-auto`, retencja jak dokumenty: dzień 14, tydzień 8, miesiąc 12), w nocnym oknie na ASUS. Zajętość PBS: `wd12` ma 10,3 TB wolne, więc nawet 2 TB mieści się z dużym zapasem (dedup).
- **Granica ochrony:** kopia jest raz na dobę, więc dane z ostatniego dnia mogą przepaść przy awarii dysku. To nie jest RAID: awaria dysku wymaga odtworzenia z PBS (godziny). Dla plików, które muszą przetrwać zawsze, trzymaj drugą kopię poza domem ([Kopia poza domem](../../../../platform/services/nightly-backup/kod/README.md#kopia-poza-domem-zakres-szyfrowanie-rekomendacja)).
- Nie dotykać `wd12` ani w oknie backupu 01:55–04:47 (CLAUDE.md, karta `backup`).

### Rekomendacja

**Wariant B: SSD SATA 2 TB (ok. 600–900 zł) w zatoce L480, a w ramach tego samego kroku CT 106 `nas` z Sambą.** Powody:

1. Osobny dysk nie konkuruje z Immichem i nie zwiększa liczby urządzeń USB (porty USB są prawie wszystkie zajęte: karta sieciowa i Crucial).
2. 500 MB/s wystarczy: sufit sieci domowej to 110 MB/s (1 GbE) lub 280 MB/s (2,5 GbE Lenovo).
3. Nie wymaga switcha z HOM-14: działa już na obecnej sieci, a po wdrożeniu 10 GbE ograniczy go dopiero SATA (ok. 500 MB/s).
4. Najtańsze rozwiązanie, które nie dzieli jednego dysku z krytycznymi danymi.

**Ścieżka awaryjna:** jeśli zatoka 2,5" jest zajęta, brak wspornika lub właściciel nie chce otwierać laptopa, wariant C (NVMe 1–2 TB w obudowie USB 3.2 Gen2, razem 450–1100 zł). **Wariant A** (Crucial, 0 zł) tylko jako próba przed zakupem, na katalogu `/mnt/crucial/szybki`; potem przeniesienie na nowy dysk.

NVMe 10 Gb/s (wariant C z 10 GbE) wróci do rozmowy dopiero po wyborze switcha w HOM-14.

### Zakres wdrożenia (po decyzji właściciela, nowe zadanie)

1. Właściciel kupuje dysk i (B) wyłącza host; agent przygotowuje `.ai/infra/compute/nas/kod/` (konfiguracja Samby, `pct` z `mp0`), opis i testy.
2. Rezerwacja `.23` na routerze (właściciel), wpis w mapie adresów.
3. Kafelek Homepage, wiersz w `LXC_TILES` (`hoststats.py`) i „Systemy”.
4. Backup: `backup=0` na `mp0`, krok `pxar` `host/nas-auto`, sprawdzenie po pierwszej nocy.
5. Aktualizacje: `unattended-upgrades` w CT, Samba z repozytorium Debiana.
6. Test szybkości: `iperf3` i kopiowanie 10 GB z komputera i z telefonu, w domu i przez Tailscale; sprawdzenie, że kopia w nocy działa.
