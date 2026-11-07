# Cezar w CT 104

Panel zadań dla agentów programistycznych ([open-mercato/cezar](https://github.com/open-mercato/cezar)). Opis kontenera i uprawnień: [Lenovo PVE → Cezar (CT 104)](../../docs/lenovo-pve.md#cezar-ct-104). Wdrożenie: [HOM-52](https://linear.app/pawel-linkshell-homelab/issue/HOM-52).

| Plik | Cel w CT 104 |
|---|---|
| `cezar.service` | `/etc/systemd/system/cezar.service` (tryb hostowany: `CEZ_REMOTE=1`, `CEZ_TERMINAL=0`) |
| `opencode.json` | `~dev/.config/opencode/opencode.json` — OpenCode → Ollama na Zenbooku (`http://192.168.51.17:11434/v1`), domyślnie `qwen3.5-4b-32k`; `autoupdate: false`, bo aktualizuje `cezar-npm-update` |
| `Caddyfile` | `/etc/caddy/Caddyfile` — `:80` z basic auth → `127.0.0.1:4321` (HOM-60) |
| `caddy-cezar-auth.conf` | `/etc/systemd/system/caddy.service.d/cezar-auth.conf` — wczytuje `/etc/caddy/cezar-auth.env`; brak pliku = Caddy nie startuje |
| `cezar-set-password` | `/usr/local/sbin/cezar-set-password` — właściciel ustawia login i hasło (w pliku tylko hash bcrypt) |
| `53cezar-tailscale` | `/etc/apt/apt.conf.d/53cezar-tailscale` — `unattended-upgrades` aktualizuje też Tailscale |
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

OpenCode → Ollama nie wymaga logowania, ale Cezar pokazuje OpenCode jako „Not connected” i nie daje go wybrać, dopóki OpenCode nie ma zapisanego żadnego klucza. Jako `dev`: `~/.npm-global/bin/opencode auth login` → **Other** → provider id `ollama` → klucz `ollama` (zaślepka, Ollama go nie sprawdza). Potem w Cezarze Settings → Agents → OpenCode → **Check again**. Pełna ścieżka, bo `su - dev -c` nie ma `~/.npm-global/bin` w PATH. Przy zadaniu wybieraj tylko modele `ollama/…`. Pozycje `opencode/…-free` to darmowe modele w chmurze OpenCode Zen, które wysyłają kod i treść zadania na zewnątrz.

## Zadania z Lineara i workflow `homelab-pr` (HOM-53)

Konfiguracja Cezara dla repo leży w [`.ai/cezar/`](../../.ai/cezar/):

| Plik | Cel |
|---|---|
| `config.json` | gałąź bazowa `main`, domyślny runner `claude` (Claude Code) |
| `workflows/homelab-pr.yaml` | zmiana zgodna z `CLAUDE.md` → `check_ip_map.py` + `check_homepage.py` (przy błędzie do 2 poprawek) → draft PR z widoku zadania |

Przebiegi Cezar zapisuje w `.ai/cezar/runs/` (w `.gitignore`). Workflow Cezar wczytuje przy starcie: po `git pull` z nowym lub zmienionym plikiem w `.ai/cezar/workflows/` zrób `systemctl restart cezar` (jako root w CT 104).

Wymagania w CT 104: `apt-get install -y python3-yaml` (dla `check_homepage.py`).

Do CT 104 wchodzi się z powłoki węzła `pve` (PVE → pve → Powłoka) poleceniem `pct enter 104`. Konsola kontenera w PVE prosi o login, a root w CT 104 nie ma hasła. Polecenia dla kontenera wklejaj dopiero po wejściu, osobno od `pct enter` — linie wklejone razem z nim przepadają.

Linear podłącza właściciel w panelu: osobny **personal API key** z uprawnieniem **Read**, tylko zespół HOM (Linear → Settings → Account → Security & access → Personal API keys). W Cezarze: projekt → **Settings → Issue tracker → Configure Linear credentials**, wklej klucz, **Browse** → zespół HOM → **Connect**. Klucz trafia do zaszyfrowanego sejfu projektu. Agenci go nie dostają, a zmienna `LINEAR_API_KEY` nie jest czytana. Z kluczem tylko do odczytu Cezar nie komentuje i nie zmienia statusów zadań — to robi właściciel albo agent w CT 103.

Zlecenie zadania: przeglądarka zadań Lineara w Cezarze → wybór zadania, workflow `homelab-pr` i runnera (`claude` albo `opencode` → Ollama na Zenbooku) → **Start**. Agent dostaje identyfikator, tytuł, link i opis zadania, bez komentarzy.

## Dostęp do panelu

**http://cezar.home** (kafelek AI → Cezar na Homepage) — w domu przez LAN, poza domem przez trasę subnetu Tailscale. Login i hasło sprawdza Caddy. Zapasowo: https://cezar.tail5ef6d5.ts.net (Tailscale Serve → ten sam Caddy).

Ustawienie lub zmiana hasła, na `pve`: `pct enter 104`, potem `/usr/local/sbin/cezar-set-password` (pełna ścieżka — sesja `pct enter` nie ma `/usr/local/sbin` w PATH).

Wdrożenie Tailscale (HOM-58), w CT 104 jako root:

```bash
curl -fsSL https://pkgs.tailscale.com/stable/debian/trixie.noarmor.gpg -o /usr/share/keyrings/tailscale-archive-keyring.gpg
curl -fsSL https://pkgs.tailscale.com/stable/debian/trixie.tailscale-keyring.list -o /etc/apt/sources.list.d/tailscale.list
apt-get update && apt-get install -y tailscale
sed -i 's/^FLAGS=.*/FLAGS="--tun=userspace-networking"/' /etc/default/tailscaled && systemctl restart tailscaled
tailscale up --hostname=cezar          # link logowania otwiera właściciel
tailscale serve --bg --https=443 http://127.0.0.1:80   # przez Caddy z hasłem (HOM-60)
tailscale serve status                 # musi być "(tailnet only)"
```

Tryb userspace nie wymaga `/dev/net/tun` w kontenerze. Wygasanie klucza węzła wyłącza właściciel w panelu Tailscale.

Zapasowo, bez Tailscale: `ssh -L 4321:127.0.0.1:4321 dev@cezar.home`, potem http://localhost:4321 (klucz właściciela w `~dev/.ssh/authorized_keys`).

## Bezpieczeństwo

- Cezar nie ma logowania: każda droga (LAN, Tailscale Serve) idzie przez Caddy z hasłem. Port `4321` słucha tylko na `127.0.0.1`. **Nigdy nie włączaj `tailscale funnel`.**
- Terminal w przeglądarce wyłączony (`CEZ_TERMINAL=0`); `CEZ_REMOTE=1` wyłącza też funkcje lokalnej maszyny.
- Agenci mają pełną powłokę w worktree (bez sandboksa). Granicą jest CT 104.
- CT 104 nie ma kluczy SSH do `pve`, ASUS-a ani CT 101 i nie ma Dockera.
- Każdy token jest osobny dla CT 104, z minimalnymi uprawnieniami.
