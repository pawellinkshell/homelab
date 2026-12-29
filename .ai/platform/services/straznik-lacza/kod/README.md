# straznik-lacza — strażnik łącza Lenovo → router

Skrypt na Lenovo (`pve`) pilnuje łącza do routera ([HOM-475](https://linear.app/pawel-linkshell-homelab/issue/HOM-475)). Uruchamia go timer co minutę.

**Dlaczego.** 22.11.2026 od ok. 11:05 do 14:34 karta USB 2,5 GbE (RTL8156B, sterownik `r8152`, mostek `vmbr0`) przestała przekazywać ruch. Nie zgłosiła utraty nośnej, a jądro nie zapisało resetu USB. Wewnątrz hosta wszystko było zielone, ale telefon i laptop nie widziały żadnej usługi. Pomógł dopiero restart hosta. Wcześniej karta gubiła łącze 17.11 (00:11–00:22, 3 razy) i 18.11 (16:01). Właściciel wybrał wariant B: zostaje karta USB, dochodzą strażnik i alert Gatusa. Zapasowe łącze przez wbudowaną kartę Intel to osobne zadanie ([HOM-478](https://linear.app/pawel-linkshell-homelab/issue/HOM-478)).

## Co robi

1. Co minutę pinguje router `192.168.51.1` przez `vmbr0` (3 pakiety, do ok. 3 s). Gdy router odpowiada, łącze jest OK. Adresy na tym samym hoście (AdGuard, CT) nic nie mówią o karcie, więc nie są celem.
2. Po **3 kolejnych** nieudanych przebiegach (ok. 3 min) zapisuje do dziennika stan karty: `ip -s -d link`, `ethtool`, `ip neigh`, `lsusb -t` i 30 ostatnich linii dziennika jądra. Potem naprawia kartę krokami:

| Krok | Co robi | Kiedy |
|---|---|---|
| `link` | `ip link set <port> down`, potem `up` i ponowne dołączenie do `vmbr0` | od razu |
| `sterownik` | `unbind`/`bind` interfejsu USB w jego sterowniku (`/sys/bus/usb/drivers/r8152/`), potem dołączenie do `vmbr0` | 3 min po kroku `link` |
| `usb` | ponowne wykrycie całego urządzenia USB (`authorized` 0, potem 1), potem dołączenie do `vmbr0` | 3 min po kroku `sterownik` |

3. Po ostatnim kroku czeka godzinę i zaczyna od nowa. Na dobę wykona najwyżej **6** akcji. **Nigdy nie restartuje hosta.**
4. Po powrocie łącza zapisuje w dzienniku czas przerwy i wykonane kroki (`łącze wróciło po 7 min …; kroki: link, sterownik`). Ostatni krok na liście to zwykle ten, który pomógł; gdy łącze wróciło samo albo krok się nie skończył (`nie wrócił`), to tylko przypuszczenie.

Port karty bierze z `bridge-ports` mostka `vmbr0` w `/etc/network/interfaces`. Nazwa nie jest wpisana w kod. Port spoza USB (np. wbudowana karta Intel) dostaje tylko krok `link`. Gdy karta całkiem zniknie z systemu, kroki `sterownik` i `usb` używają adresu USB zapamiętanego przy ostatnim dobrym przebiegu.

Kod wyjścia: `0` łącze OK (także na `nic1` przy wyłączonej karcie USB), `1` router nie odpowiada (jednostka w stanie `failed` do następnego dobrego przebiegu), `2` brak mostka albo portów w konfiguracji, `3` ruch idzie kartą zapasową bonda, zanim strażnik wyłączy kartę USB.

## Bond z kartą zapasową (HOM-478)

Gdy portem `vmbr0` jest bond (`bond-slaves`, `bond-primary` w `/etc/network/interfaces`), strażnik bierze karty z bonda. Bond active-backup z monitorem ARP sam przełącza ruch na `nic1`, więc router dalej odpowiada. Gdy router nie odpowiada w ogóle, drabina idzie po kartach bonda jak wcześniej (kod 1).

## Wadliwa karta USB: ruch zostaje na `nic1` (HOM-649)

**Dlaczego.** 25.11.2026 od ok. 10:30 przejściówka USB sypała `Tx status -71` (ok. 6650 na godzinę). Bond miał `primary_reselect always`: gdy karta USB na chwilę „ożyła”, wracał na nią, po kilku sekundach Tx padał, a przy przełączaniu wypadały obie karty. Łącze zrywało się co kilka sekund, z LAN-u ginęło 60% pingów. Strażnik (kod 3) dokładał się, naprawiając kartę USB. Właściciel wyjął przejściówkę ok. 19:20.

**Decyzja właściciela (25.11):** po wykryciu problemu z kartą USB ruch zostaje na `nic1` 1 Gb/s. Żadnego automatycznego powrotu. Powrót na 2,5 Gb/s tylko ręcznie.

Problem z kartą podstawową bonda (USB) to jedno z:

| Sygnał | Próg |
|---|---|
| `<karta>: Tx status -71` w dzienniku jądra | co najmniej 10 w ostatnich 2 min |
| `Link Failure Count` karty w `/proc/net/bonding/bond0` | wzrost o 3 od poprzedniego przebiegu |
| aktywna karta zapasowa (`nic1`) | 3 kolejne przebiegi (do tego czasu kod 3) |

Wtedy strażnik:

1. wyjmuje kartę USB z bonda (`echo -<karta> > /sys/class/net/bond0/bonding/slaves`), tylko gdy inna karta bonda ma nośną;
2. zapisuje stan „USB wyłączona” (`usb_wylaczona` w `stan.json`: karta, od kiedy, powód);
3. raz wysyła alert „Lenovo: karta USB wyłączona” (webhook HA, niżej).

Drabiny `link`/`sterownik`/`usb` dla karty USB w bondzie już nie ma. W stanie „USB wyłączona” strażnik kończy się sukcesem (kod 0), gdy router odpowiada przez `nic1`, i nic nie pisze. Gdy karta wróci do bonda (restart hosta, `ifreload`), wyjmuje ją znowu, bez alertu. Przy każdym przebiegu ustawia `primary_reselect failure` (bond nie wraca sam na kartę USB, także przed wykryciem problemu).

**Ręczny powrót na 2,5 Gb/s** (po przepięciu lub wymianie przejściówki):

```bash
ssh pve-op run-unit pve straznik-lacza-usb-wroc.service   # trzyma blokadę pve-op ok. 5 min
ssh pve-op logs pve straznik-lacza-usb-wroc.service
```

Na hoście to samo robi `systemctl start straznik-lacza-usb-wroc.service` albo `straznik-lacza --usb-wroc`. Komenda czyści stan, wpina kartę do bonda, ustawia ją jako aktywną i przez 5 min co 10 s sprawdza: brak `Tx status -71`, brak wzrostu `Link Failure Count`, karta nadal aktywna. Przy błędzie wyjmuje kartę znowu, wraca stan „USB wyłączona” i alert (kod 1). Przez ten czas przebiegi timera są pomijane (blokada pliku).

**Metryki dla kafelka.** Co przebieg strażnik nadpisuje `/mnt/crucial/zrzuty-stan/lacze.json` (`644`, bez sekretów): dla każdej karty rola, nośna, prędkość, czy w bondzie i aktywna, `Link Failure Count`, liczba `Tx status -71` z 2 min, liczniki `rx/tx_bytes`, `rx/tx_errors`, `rx/tx_dropped`, `carrier_changes`; do tego `primary_reselect`, aktywna karta i stan „USB wyłączona”. Czyta go kafelek Homepage przez `metryki-stan` (CT 101). Brak katalogu (dysk Crucial odłączony) daje jeden wpis w dzienniku na dobę.

**Alert.** Plik `/etc/straznik-lacza/webhook` (root, 0600) z adresem webhooka HA, tym samym co `GATUS_HA_WEBHOOK` w CT 109 (automatyzacja „Lenovo - łącze do routera” niżej przyjmuje `title` i `message`). Bez pliku alert zostaje tylko w dzienniku (`USB wyłączona: …`, priorytet `err`).

## Alert dla właściciela

Gatus (CT 109) sprawdza „Router” co 2 min. Po 5 kolejnych błędach (ok. 10 min) wysyła alert „Lenovo bez łącza do routera” przez webhook Home Assistanta (konfiguracja w [`.ai/modules/homepage/kod/gatus/config.yaml`](../../../../modules/homepage/kod/gatus/config.yaml)). Strażnik zaczyna naprawę po ok. 3 min, więc alert oznacza, że naprawa nie pomogła.

**Ograniczenie:** gdy Lenovo nie ma łącza, nie ma go też Home Assistant (VM 100 na tym samym hoście). Webhook dochodzi do HA, ale push na telefon nie wyjdzie, bo HA nie ma internetu. Zostaje wpis w dzwonku HA („Powiadomienia”). Na telefon przychodzi dopiero wiadomość o powrocie łącza („🟢 Koniec alarmu: Lenovo bez łącza do routera”; tytuł składa się z opisu alertu, wspólny szablon z alertem CT 103, [HOM-544](https://linear.app/pawel-linkshell-homelab/issue/HOM-544)). Prawdziwe powiadomienie w trakcie awarii wymaga drugiej drogi do internetu (np. zapasowe łącze z [HOM-478](https://linear.app/pawel-linkshell-homelab/issue/HOM-478)).

Konfiguracja webhooka (raz, właściciel):

1. W Home Assistancie automatyzacja (YAML), z losowym `webhook_id`:

    ```yaml
    alias: Lenovo - łącze do routera
    triggers:
      - trigger: webhook
        webhook_id: TU_WPISZ_LOSOWY_CIAG
        allowed_methods: [POST]
        local_only: true
    actions:
      - action: persistent_notification.create
        data:
          notification_id: lenovo_lacze
          title: "{{ trigger.json.title }}"
          message: "{{ trigger.json.message }}"
      - action: notify.mobile_app_iphone
        data:
          title: "{{ trigger.json.title }}"
          message: "{{ trigger.json.message }}"
          data:
            url: "{{ trigger.json.url }}"
    mode: queued
    ```

    Wpis w dzwonku jest pierwszy, bo push w trakcie awarii się nie uda.

2. W CT 109 dopisz adres do `/opt/homepage/.env` (zmienna `GATUS_HA_WEBHOOK`, wzór w [`.env.example`](../../../../modules/homepage/kod/.env.example)), np. `read -rs` i dopisanie linii `GATUS_HA_WEBHOOK=http://192.168.51.11/api/webhook/<webhook_id>`.
3. Wdrożenie stosu `homepage` (agent: `python3 .ai/platform/services/smoke/kod/wdroz.py homepage`) tworzy kontener `gatus` od nowa ze zmienną.

Bez zmiennej Gatus pomija alert (ostrzeżenie w dzienniku `gatus`), a sondy działają dalej.

## Pliki

| Plik w repo | Na hoście |
|---|---|
| `straznik-lacza` | `/usr/local/sbin/straznik-lacza` (0755, Python 3, tylko biblioteka standardowa) |
| `straznik-lacza.service` | `/etc/systemd/system/straznik-lacza.service` (oneshot, root) |
| `straznik-lacza-usb-wroc.service` | `/etc/systemd/system/straznik-lacza-usb-wroc.service` (oneshot, ręczny powrót na kartę USB, HOM-649) |
| `straznik-lacza.timer` | `/etc/systemd/system/straznik-lacza.timer` (2 min po starcie, potem co minutę) |

Stan: `/var/lib/straznik-lacza/stan.json` (licznik błędów, kroki, akcje w danej dobie, 20 ostatnich przerw). Nie wymaga kopii: po utracie strażnik zaczyna od zera.

Aktualizacje: skrypt jest w repo i wdraża go `pve-op`. Używa tylko pakietów systemu (`iproute2`, `iputils-ping`, `ethtool`, `usbutils`), które aktualizuje Proxmox razem z hostem. Brak `ethtool` albo `lsusb` daje tylko brakujący wpis w diagnostyce.

## Instalacja

Po merge'u (polityka `pve-op` z `straznik-lacza` na liście `[deploy]` w tym samym PR, `ssh pve-op self-update`):

```bash
ssh pve-op deploy-diff straznik-lacza
ssh pve-op deploy straznik-lacza
```

## Sprawdzenie

```bash
ssh pve-op status pve straznik-lacza.timer
ssh pve-op logs pve straznik-lacza.service   # pierwszy przebieg: „łącze OK: router odpowiada przez vmbr0 (enx…)”
```

Na hoście: `straznik-lacza --proba` (sprawdzenie bez naprawy i bez zapisu stanu), `straznik-lacza --stan` (historia przerw). Zdrowe przebiegi nie piszą do dziennika; wpisy pojawiają się tylko przy braku odpowiedzi routera i po powrocie łącza.

Testy: `python3 .ai/platform/services/straznik-lacza/kod/test_straznik_lacza.py`.

**Próba naprawy na żywo** (przerwa w sieci ok. kilku sekund do minuty) tylko za zgodą właściciela: na `pve` `systemctl stop straznik-lacza.timer`, ręczne kroki z tabeli wyżej, potem `systemctl start straznik-lacza.timer`.

Wyłączenie: właściciel `systemctl disable --now straznik-lacza.timer` na `pve`.

## NVMe Lenovo: oszczędzanie energii i ślad kernela ([HOM-2082](https://linear.app/pawel-linkshell-homelab/issue/HOM-2082))

**Dlaczego.** 28.12.2026 o 02:26 host stracił dostęp do systemowego NVMe i zatrzymał się z kernel panic. 23.12 port PCIe tego dysku zgłosił już błąd `AER: Uncorrectable (Fatal)`. Przyczyna nie jest dowiedziona. Dziennik na NVMe i ślad pstore nie zawierały pierwszej linii błędu.

Te dwie usługi nie mają związku z łączem. Instaluje je ten sam komponent `straznik-lacza` („strażnik hosta”), żeby nie dodawać nowego.

| Usługa | Co robi |
|---|---|
| `nvme-bez-oszczedzania.service` | Przy starcie wyłącza APST (`pm_qos_latency_tolerance_us=0`) i ASPM L1 (`link/l1_aspm=0`) dysku `nvme0`. Zatrzymanie usługi przywraca `100000` i `1`. |
| `slad-kernela.service` | Kopiuje na bieżąco dziennik kernela do `/mnt/szybki/.slad-kernela/kernel.log` (dysk HDD, katalog `700`). Proces jest zablokowany w RAM, więc działa też po utracie NVMe. Co 60 s ciszy dopisuje `# alive`. Po 20 MB plik przechodzi do `kernel.log.1`. |

Znaczniki czasu w pliku są w UTC. Zapis co 60 s nie pozwala dyskowi HDD się uśpić.

Sprawdzenie na hoście (root):

```bash
cat /sys/class/nvme/nvme0/power/pm_qos_latency_tolerance_us /sys/class/nvme/nvme0/device/link/l1_aspm   # 0 i 0
echo "HOM-2082 proba" > /dev/kmsg && sleep 2 && grep "HOM-2082 proba" /mnt/szybki/.slad-kernela/kernel.log
```
