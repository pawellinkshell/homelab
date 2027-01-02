# nvme-lenovo — systemowy NVMe Lenovo

Komponent hosta `pve` ([HOM-2082](https://linear.app/pawel-linkshell-homelab/issue/HOM-2082)). Instalacja: `ssh pve-op deploy nvme-lenovo`, wycofanie: `ssh pve-op deploy-rollback nvme-lenovo`.

**Dlaczego.** 28.12.2026 o 02:26 host stracił dostęp do systemowego NVMe i zatrzymał się z kernel panic. 23.12 port PCIe tego dysku zgłosił już błąd `AER: Uncorrectable (Fatal)`. Przyczyna nie jest dowiedziona. Dziennik na NVMe i ślad pstore nie zawierały pierwszej linii błędu.

| Usługa | Co robi |
|---|---|
| `nvme-bez-oszczedzania.service` | Przy starcie wyłącza APST (`pm_qos_latency_tolerance_us=0`) i ASPM L1 (`link/l1_aspm=0`) dysku `nvme0`. Zatrzymanie usługi przywraca `100000` i `1`. |
| `slad-kernela.service` | Kopiuje na bieżąco dziennik kernela do `/mnt/crucial/.slad-kernela/kernel.log` (Crucial X9 Pro na USB, katalog `700` roota hosta, w CT 101 nieczytelny). Proces jest zablokowany w RAM, więc działa też po utracie NVMe. Co 60 s ciszy dopisuje `# alive`. Po 20 MB plik przechodzi do `kernel.log.1`. |

Znaczniki czasu w pliku są w UTC. Plik jest stale otwarty: przed ręcznym odmontowaniem `/mnt/crucial` trzeba zatrzymać `slad-kernela.service`.

Błędy jądra i NVMe czyta agent, bez właściciela: `ssh pve-op kernel-errors --since <czas UTC>Z` ([HOM-2247](https://linear.app/pawel-linkshell-homelab/issue/HOM-2247)). Wynik obejmuje dziennik i kopię na USB, z przerwami w zapisie.

Sprawdzenie na hoście (root):

```bash
cat /sys/class/nvme/nvme0/power/pm_qos_latency_tolerance_us /sys/class/nvme/nvme0/device/link/l1_aspm   # 0 i 0
echo "HOM-2082 proba" > /dev/kmsg && sleep 2 && grep "HOM-2082 proba" /mnt/crucial/.slad-kernela/kernel.log
```
