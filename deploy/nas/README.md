# Dysk sieciowy: CT 106 `nas` z Sambą

Wdrożenie [szybkiego dysku sieciowego](../../docs/szybki-dysk-sieciowy.md) ([HOM-281](https://linear.app/pawel-linkshell-homelab/issue/HOM-281)) na dysku właściciela: **HDD 2,5" 750 GB, 7200 obr./min**. Opis w [Lenovo PVE](../../docs/lenovo-pve.md#dysk-sieciowy-ct-106), adres w [mapie adresów](../../docs/service-addresses.md).

| Element | Ustawienie |
|---|---|
| Dysk na hoście | ext4 z etykietą `szybki`, `/mnt/szybki`, `/etc/fstab` po UUID z `nofail` |
| Kontener | CT 106 `nas`, Debian 13, unprivileged, `192.168.51.23` (`nas.home`), MAC `BC:24:11:4E:A5:06`; dysk jako `mp0` → `/srv/szybki`, `backup=0` |
| Samba | SMB3 z obowiązkowym podpisywaniem, bez gościa i NetBIOS, port 445 tylko z sieci domowej; rozszerzenia Apple (`fruit`) dla macOS i aplikacji Pliki |
| Udziały | `wspolne` (oboje, grupa `rodzina`), `prywatne-pawel`, `prywatne-wiktoria` (tylko właściciel udziału) |
| Konta | `pawel`, `wiktoria`: tylko Samba, bez logowania do systemu; hasła tylko w sejfie |
| Kopia | System CT: nocny `vzdump`. Dane: `host/nas-auto` w `immich-pbs-backup` (14 dni, 8 tygodni, 12 miesięcy) |
| Kontrola | `vzdump-check` (po nocnym backupie i o 06:00): dysk zamontowany, SMART dobry, zajętość do 85 % |
| Aktualizacje | `unattended-upgrades` (tylko security, ok. 05:30), Samba z repozytorium Debiana |
| Panel | Kafelek „Dysk sieciowy” (Media i pliki → Pliki) i wiersz CT 106 w „Systemy”; skrót na panelu „Dom”. Do [HOM-281](https://linear.app/pawel-linkshell-homelab/issue/HOM-281) CT jest wyłączony: kafelek „w przygotowaniu” bez `ping` i stanu PVE, wiersz „w przygotowaniu” (`LXC_PLANNED` w `hoststats.py`), skrótu „Dom” nie ma ([HOM-425](https://linear.app/pawel-linkshell-homelab/issue/HOM-425)) |

## Pliki

| Plik | Gdzie działa | Co robi |
|---|---|---|
| `nas-dysk` | `pve`, root | `lista` i `sprawdz <numer>` tylko czytają; `formatuj <numer> --potwierdz <numer>` usuwa dane z wybranego dysku, zakłada ext4, wpis w fstab i montuje. Dysk wybiera się **tylko po numerze seryjnym**; dysk systemowy, Crucial, każdy zamontowany i każdy w użyciu przez LVM, RAID albo szyfrowanie są odrzucane |
| `utworz-ct.sh` | `pve`, root | Tworzy CT 106 (jeśli go nie ma), uruchamia `ct/setup.sh` i instaluje `unattended-upgrades` |
| `ct/setup.sh` | CT 106, root | Samba, konta, katalogi udziałów, nftables, wyłączone `nmbd` i SSH, sprawdzenia na końcu |
| `ct/smb.conf`, `ct/nftables.conf` | CT 106 | Konfiguracja Samby i zapory |
| `test_nas.py` | CT 103 / CI | `python3 deploy/nas/test_nas.py` |

## Wdrożenie

Dysk w zatoce 2,5" L480 musi mieć **7 mm** grubości. Dysk 9,5 mm (większość modeli 750 GB 7200 obr./min) się nie zmieści: wtedy obudowa USB 3 na wolnym porcie, najlepiej z własnym zasilaniem albo kablem Y (dysk 7200 obr./min przy starcie bierze więcej prądu, niż daje jeden port).

Kroki 2–4 to polecenia na `pve` jako root. Agent wysyła je z CT 103 jednym wywołaniem (pas 3, `ssh pve-ask`, zatwierdza właściciel), z kopii plików z `origin/main`. Przykład dla kroku 2:

```bash
cd ~/homelab && git fetch -q origin && git archive origin/main deploy/nas deploy/unattended-upgrades | ssh pve-ask 'set -e; rm -rf /tmp/hom281; mkdir /tmp/hom281; tar -C /tmp/hom281 -xf -; sudo python3 /tmp/hom281/deploy/nas/nas-dysk lista # HOM-281'
```

1. **Właściciel:** podłącza dysk do Lenovo i zakłada na routerze rezerwację `192.168.51.23` dla MAC `BC:24:11:4E:A5:06`, nazwa `nas`.
2. **Rozpoznanie (tylko odczyt):** `nas-dysk lista`, potem `nas-dysk sprawdz <numer>`. Oczekiwane: SMART `PASSED`, 0 realokowanych i oczekujących sektorów, rozmiar ok. 750 GB, a w kolumnie stanu „kandydat”.
3. **Formatowanie (usuwa dane z tego dysku):** `nas-dysk formatuj <numer> --potwierdz <numer>`. Na końcu rusza długi test SMART (ok. 2 h, dysk działa w tym czasie); wynik w `nas-dysk sprawdz <numer>`.
4. **Kontener:** `utworz-ct.sh` (z katalogu `/tmp/hom281/deploy/nas`). Na końcu pokazuje konfigurację CT i czy adres odpowiada.
5. **Hasła (właściciel):** niżej.
6. **Panel, kontrola i kopia:** po scaleniu PR agent wdraża `homepage`, `nightly-backup` i `vzdump-check` przez pve-op, a po pierwszej nocy sprawdza grupę `host/nas-auto` w PBS i log `vzdump-check`.

### Hasła

Hasła Samby ustawia właściciel. Każde hasło najpierw zapisz w sejfie (Vaultwarden, wpis „Dysk sieciowy — pawel” i „Dysk sieciowy — wiktoria”), potem na `pve` jako root, osobno dla każdej osoby:

```bash
read -rs -p "Hasło Samby dla pawel: " P; echo; printf '%s\n%s\n' "$P" "$P" | pct exec 106 -- smbpasswd -s -a pawel; unset P
```

```bash
read -rs -p "Hasło Samby dla wiktoria: " P; echo; printf '%s\n%s\n' "$P" "$P" | pct exec 106 -- smbpasswd -s -a wiktoria; unset P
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

## Odtworzenie

- Kontener: z nocnego `vzdump` albo od zera `utworz-ct.sh` (konta i hasła ponownie).
- Dane: z PBS, grupa `host/nas-auto` (`proxmox-backup-client restore … nas.pxar /mnt/szybki`), po podłączeniu nowego dysku i `nas-dysk formatuj`.
