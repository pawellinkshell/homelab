# CT 109 `krytyczne` — usługi krytyczne niezależne od CT 101

[HOM-359](https://linear.app/pawel-linkshell-homelab/issue/HOM-359). Po awarii pamięci CT 101 ([HOM-358](https://linear.app/pawel-linkshell-homelab/issue/HOM-358)) panel, przełączniki agentów, sejf i logowanie padły razem z aplikacjami. CT 109 ma je od tego oddzielić.

| | |
|---|---|
| Kontener | CT 109 `krytyczne`, Debian 13, unprivileged, `nesting=1`, `keyctl=1`, `onboot=1` |
| Zasoby | 2 rdzenie, 2 GiB RAM + 512 MiB swap, dysk 16 GB (`local-lvm`) |
| Adres | `192.168.51.26`, MAC `BC:24:11:6C:09:26`, `krytyczne.home` (rezerwacja na routerze) |
| Oprogramowanie | Docker Engine z repozytorium docker.com (wspólny `instaluj-docker-apt.sh` z [`docker/kod`](../../docker/kod/README.md), wgrywany przez `utworz-ct.sh`), rotacja logów kontenerów (10 MB × 3), `live-restore` |
| Dostęp agenta | konto `claude` (grupa `docker`), klucz `claude@ct103-docker-ct109` (`ct/claude.pub`) tylko z `192.168.51.15`, przekierowanie tylko na `127.0.0.1:8222`; w CT 103 `ssh krytyczne`. Ten sam plik wgrywa `langfuse/kod/utworz-ct.sh` do CT 110. SSH tylko kluczem, bez roota |
| Kopia | nocny `vzdump` (`all=1`) |
| Aktualizacje | `unattended-upgrades` (tylko security + Docker, `53krytyczne-docker`); obrazy: Renovate (WUD widzi tylko Dockera CT 101, osobne zadanie) |
| Zapora | `panel-3000.service`: port `3000` (panel admina) tylko z `192.168.51.24` (Caddy) i `192.168.51.25` (bramka), reszta LAN dostaje odmowę ([HOM-621](https://linear.app/pawel-linkshell-homelab/issue/HOM-621)); wycofanie: `systemctl disable --now panel-3000`; `panel-3001.service`: port `3001` (panel „Dom”) tylko z `.24`, `.25` i `192.168.51.12` (zrzuty ekranu), instalacja niżej, wycofanie: `systemctl disable --now panel-3001` ([HOM-1940](https://linear.app/pawel-linkshell-homelab/issue/HOM-1940)) |
| Panel | kafelek „Usługi krytyczne (CT 109)” w grupie „Hosty”, wiersz „CT 109” w „Systemy” |

## Etapy

1. Utworzenie CT (ten katalog, [HOM-366](https://linear.app/pawel-linkshell-homelab/issue/HOM-366)); CT 109 utworzony 18.11.2026.
2. Panel bez danych użytkownika ([HOM-367](https://linear.app/pawel-linkshell-homelab/issue/HOM-367)): stos `homepage` (Homepage, `homepage-dom`, `hoststats`, Gatus, hub Beszela) z `"ct": "109"`. To, co musi widzieć Dockera CT 101, jest w CT 101: WUD i pliki stanu aplikacji dla `hoststats` (`metryki-stan`, `192.168.51.12:8185`) w stosie [`metryki`](../../../../modules/metryki/kod/README.md), a agent Beszela i pośredniki gniazda Dockera w stosie [`gniazdo-101`](../../gniazdo-101/kod/README.md) (do jego pierwszego wdrożenia także one są w `metryki`). `ct/setup.sh` włącza `"live-restore": true` w `/etc/docker/daemon.json` (nocna aktualizacja Dockera nie restartuje kontenerów); zmiana wymaga ponownego uruchomienia `ct/setup.sh` (polecenia w „Wycofanie”).
3. Pocket ID + oauth2-proxy i Vaultwarden: osobny etap z zapowiedzianą przerwą (HOM-359).

## Instalacja (raz)

1. Z CT 103, ścieżką 3 (`ssh pve-ask`, zatwierdza właściciel; przełącznik Agenci → Claude musi być włączony); skrypt działa jako root na `pve`:

   ```bash
   cd ~/homelab && git fetch -q origin && git archive origin/main .ai/infra/compute/krytyczne/kod .ai/infra/compute/docker/kod .ai/infra/updates/unattended-upgrades/kod | ssh pve-ask 'set -e; rm -rf /tmp/hom359; mkdir /tmp/hom359; tar -C /tmp/hom359 -xf -; sudo bash /tmp/hom359/.ai/infra/compute/krytyczne/kod/utworz-ct.sh; rm -rf /tmp/hom359 # HOM-359'
   ```

   Tylko przy pierwszej instalacji: na istniejącym CT 109 skryptu nie uruchamia się ponownie (`never` w `.ai/platform/services/krytyczne/agent/agent.yaml`). Na końcu wypisuje klucz hosta.
2. W CT 103 klucz hosta z wyjścia skryptu do `~/.ssh/known_hosts`, wpis `Host krytyczne` w `~/.ssh/config` (`HostName 192.168.51.26`, `User claude`, `IdentityFile ~/.ssh/id_ed25519_ct109`, `IdentitiesOnly yes`, `StrictHostKeyChecking yes`), potem `ssh krytyczne 'docker ps'`.
3. Po pierwszej nocy: `ssh pve-op logs pve vzdump-check.service --since 1d` (CT 109 w zadaniu `vzdump`).

## Reguła panelu „Dom” (raz, HOM-1940)

Właściciel, root na `pve` (nowa CT dostaje ją tym samym sposobem):

```bash
curl -fsSL https://raw.githubusercontent.com/pawellinkshell/homelab/main/.ai/infra/compute/krytyczne/kod/ct/panel-3001.service | pct exec 109 -- tee /etc/systemd/system/panel-3001.service >/dev/null
pct exec 109 -- systemctl daemon-reload
pct exec 109 -- systemctl enable --now panel-3001.service
```

## Zmiany

- Reguła panelu admina (`ct/panel-3000.service`): po scaleniu właściciel, root na `pve`. Bez restartu jednostki, reguła cały czas zostaje:

  ```bash
  curl -fsSL https://raw.githubusercontent.com/pawellinkshell/homelab/main/.ai/infra/compute/krytyczne/kod/ct/panel-3000.service | pct exec 109 -- tee /etc/systemd/system/panel-3000.service >/dev/null
  pct exec 109 -- systemctl daemon-reload
  ```

- Konfiguracja aktualizacji: `ssh pve-op deploy-diff unattended-upgrades`, potem `deploy unattended-upgrades` (cel `109` w `manifest.json`).
- Pliki z `ct/setup.sh`: sam `ct/setup.sh` z `main`, polecenia w „Wycofanie” (nie `utworz-ct.sh`).

## Wycofanie

Najpierw cofnij zmianę w repo (`git revert`, PR, scalenie), potem przywróć tylko to, czego dotyczyła. Kroków dla plików z `ct/setup.sh`, zapór i `vzdump` nie sprawdzono na żywo; wynikają ze skryptów i jednostek.

| Co się zmieniło | Jak wycofać |
|---|---|
| Stos na CT 109 (panel, logowanie, WUD) | `ssh pve-op app-rollback <stos>`, do 24 h od wdrożenia; Vaultwarden właściciel wycofuje ręcznie, z kopii `.bak-pr<n>` ([aktualizacje](../../../../platform/standards/updates/kod/README.md)) |
| Konfiguracja aktualizacji | `ssh pve-op deploy-rollback unattended-upgrades` (cofa ją na wszystkich celach) |
| `panel-3000.service`, `panel-3001.service` | Właściciel: polecenia z „Zmiany” i „Reguła panelu „Dom””, które wgrywają plik z `main`, potem `pct exec 109 -- systemctl restart panel-3000` (albo `panel-3001`). Samo zdjęcie reguły: `pct exec 109 -- systemctl disable --now panel-3000` (albo `panel-3001`); port jest wtedy otwarty dla całej sieci LAN |
| Pliki z `ct/setup.sh` (Docker, konto `claude`, SSH) | Polecenia niżej |

Na `pve` jako root (agent: pas 3, kopia plików z `origin/main` jak w „Instalacja”), w `.ai/infra/compute/krytyczne/kod`, w oknie 23:00–01:30:

```bash
pct exec 109 -- mkdir -p /root/krytyczne-setup
pct push 109 ct/setup.sh /root/krytyczne-setup/setup.sh --perms 0755
pct push 109 ../../docker/kod/instaluj-docker-apt.sh /root/krytyczne-setup/instaluj-docker-apt.sh --perms 0755
pct push 109 ct/claude.pub /root/krytyczne-setup/claude.pub --perms 0644
pct push 109 53krytyczne-docker /root/krytyczne-setup/53krytyczne-docker --perms 0644
pct exec 109 -- /root/krytyczne-setup/setup.sh
pct exec 109 -- rm -rf /root/krytyczne-setup
```

- Skrypt może też zaktualizować Dockera i zrestartować `dockerd` (kontenery utrzymuje `live-restore`), a na końcu restartuje ssh.
- Sprawdź: `ssh pve-op status 109 docker.service`, potem `ssh krytyczne docker ps` z CT 103.
- Skrypt nie usuwa plików i pakietów dodanych przez cofniętą zmianę i nie obniża wersji Dockera. Z `ct/setup.sh` korzysta też CT 110 (`langfuse`): jeśli zmiana trafiła i tam, cofnij ją w obu.
- Ostatnia możliwość, decyzja właściciela: CT 109 z nocnego `vzdump`. Cofa wszystkie dane CT, także sejf Vaultwarden i konta Pocket ID, do stanu z nocy; hasła zapisane później przepadają.
