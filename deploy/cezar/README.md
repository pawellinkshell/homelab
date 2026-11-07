# Cezar w CT 104

Panel zadań dla agentów programistycznych ([open-mercato/cezar](https://github.com/open-mercato/cezar)). Opis kontenera i uprawnień: [Lenovo PVE → Cezar (CT 104)](../../docs/lenovo-pve.md#cezar-ct-104). Wdrożenie: [HOM-52](https://linear.app/pawel-linkshell-homelab/issue/HOM-52).

| Plik | Cel w CT 104 |
|---|---|
| `cezar.service` | `/etc/systemd/system/cezar.service` |
| `cezar-npm-update` | `/usr/local/sbin/cezar-npm-update` (755) |
| `cezar-npm-update.service`, `.timer` | `/etc/systemd/system/` — codziennie ok. 05:45 `npm update -g` jako `dev`; restart `cezar` tylko przy zmianie wersji |

## Instalacja (wykonane 2026-11-07)

Na `pve`:

```bash
pct create 104 local:vztmpl/debian-13-standard_13.6-1_amd64.tar.zst \
  --hostname cezar --unprivileged 1 --features nesting=1 \
  --cores 4 --memory 8192 --swap 1024 --rootfs local-lvm:32 \
  --net0 name=eth0,bridge=vmbr0,gw=192.168.51.1,ip=192.168.51.16/24,type=veth \
  --nameserver "192.168.51.13 192.168.51.1" --searchdomain home --onboot 1
pct start 104
pct exec 104 -- apt-get install -y nodejs npm git gh curl ca-certificates
pct exec 104 -- useradd -m -s /bin/bash dev
```

Jako `dev` w CT 104:

```bash
npm config set prefix ~/.npm-global
npm install -g cezar-run @anthropic-ai/claude-code opencode-ai
```

Poprawki bezpieczeństwa: [`deploy/unattended-upgrades`](../unattended-upgrades/README.md) (`install.sh 104`).

Usługa: `pct push 104 cezar.service /etc/systemd/system/cezar.service`, potem w CT 104 `systemctl daemon-reload && systemctl enable --now cezar`.

Aktualizacje npm: `pct push` trzech plików `cezar-npm-update*` jak w tabeli, potem `systemctl daemon-reload && systemctl enable --now cezar-npm-update.timer`. Wynik: `journalctl -u cezar-npm-update`.

Backup: CT 104 trafia do nocnego `vzdump` automatycznie (`all=1`).

## Logowanie agentów i GitHub (właściciel)

Sekrety wpisuje właściciel, nie agent. Z konsoli CT 104 (`pct enter 104` na `pve`, potem `su - dev`):

```bash
# GitHub: fine-grained PAT tylko dla pawellinkshell/homelab
# (Contents RW, Pull requests RW, Metadata R; bez Workflows)
read -rs GH_PAT && echo "$GH_PAT" | gh auth login --with-token && unset GH_PAT
gh auth setup-git
git clone https://github.com/pawellinkshell/homelab.git ~/homelab
git -C ~/homelab config user.name "Pawel Linkshell"
git -C ~/homelab config user.email "<adres>"

# Claude Code: logowanie kontem właściciela
claude    # potem /login
```

## Dostęp do panelu

Cezar nie ma logowania i słucha tylko na `127.0.0.1:4321`. Z własnego komputera:

```bash
ssh -L 4321:127.0.0.1:4321 dev@cezar.home
# potem http://localhost:4321
```

Wymaga klucza SSH właściciela w `~dev/.ssh/authorized_keys`. Nie zmieniaj `--bind-host` i nie wystawiaj portu w LAN.

## Bezpieczeństwo

- Agenci mają pełną powłokę w worktree (bez sandboksa). Granicą jest CT 104.
- CT 104 nie ma kluczy SSH do `pve`, ASUS-a ani CT 101 i nie ma Dockera.
- Każdy token jest osobny dla CT 104, z minimalnymi uprawnieniami.
