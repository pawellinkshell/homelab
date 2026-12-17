# ct101-op — zamknięta lista operacji w CT 101 dla timerów CT 103

Komponent pve-op `docker` (do HOM-1676 `ct101-op`); zainstalowane polecenie i klucz zachowują nazwę `ct101-op`.

Zadanie: [HOM-625](https://linear.app/pawel-linkshell-homelab/issue/HOM-625) (krok 2 planu z [klucze SSH agenta](../../../../../docs/klucze-ssh-agenta.md)).

Timery CT 103 (renowacja, testy działania, sprzątanie, odczyty dzienników) łączą się z CT 101 kluczem `claude@ct103-ct101-op` (alias `ssh docker-op`). Klucz ma w `/home/claude/.ssh/authorized_keys` CT 101 wymuszone polecenie, więc nie daje powłoki:

```
command="/usr/local/sbin/ct101-op --ssh",from="192.168.51.15",restrict ssh-ed25519 AAAA… claude@ct103-ct101-op
```

Operacje (`ssh docker-op help`): `czytaj <plik z listy>`, `ps <stos>`, `inspect <kontener>` (bez zmiennych środowiska i montowań), `logs <kontener> [<minuty>]`, `sonda <stos>` (paperless: konwersja Gotenberg, poczta: Dovecot widzi INBOX), `df`, `obrazy`, `usun-obraz <id|repo:tag>…` (nigdy `-f`), `cache-prune [wszystko]`. Każde wywołanie trafia do `journalctl -t ct101-op`.

- Klucz: plik `id_ed25519_ct101_op` w CT 103 (odcisk `…YKg`), wpis wyżej w CT 101, alias `docker-op` w CT 103.
- Działa jako `claude` (grupa `docker`, jak `ssh docker`), bez `sudo`. Plik należy do roota, więc agent nie może sam poszerzyć listy; dlatego nie ma pliku `sudoers`, którego `pve-op deploy` i tak nie instaluje.
- Instalacja: `ssh pve-op deploy docker` (CT 101 zmienia się tylko w nocy, 23:00–06:00). `sonda_paperless.py` to kopia `.ai/platform/services/smoke/kod/sonda_paperless_gotenberg.py` (test pilnuje zgodności).
- Przełączenie timera: każdy timer ma własną zmienną hosta; wartość kończąca się na `-op` przełącza go na słowa `ct101-op`, domyślne `docker` nic nie zmienia. Zmienne z wartością `docker-op` (`WDROZ_SSH_HOST`, `SMOKE_SSH_HOST`, `SPRZATANIE_SSH_HOST`, `ZDARZENIA_SSH_HOST`, `PRZEJECIA_SSH_HOST`, `CU_SSH_HOST`, `LANGFUSE_SSH_HOST`).
- Testy: `python3 .ai/infra/compute/docker/kod/test_docker.py`.
