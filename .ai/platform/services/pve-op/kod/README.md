# pve-op — zamknięta lista operacji root na `pve` (HOM-82)

Opis, warstwy ochrony i model zagrożeń: [`docs/pve-op.md`](../../../../../docs/pve-op.md).

| Plik | Cel na `pve` | Uwagi |
|---|---|---|
| `pve-op` | `/usr/local/sbin/pve-op` (`root:root 755`) | Python 3.11+ (`tomllib`), tylko biblioteka standardowa |
| `policy.toml` | `/etc/pve-op/policy.toml` (`root:root 644`) | Lista dozwolonych; zmiana tylko przez PR |
| — | `/etc/pve-op/mode` | `shadow` (domyślnie) albo `enforce`; od 2026-11-11 `enforce` |
| — | `/var/log/pve-op.jsonl`, `/var/lib/pve-op/state.json`, `/var/lib/pve-op/built.json` | Log, licznik dzienny i commit ostatniej udanej przebudowy obrazu na stos i usługę (HOM-1364) |
| — | `/var/lib/pve-op-status/summary.json` (katalog `0755`, plik `0644`) | Podsumowanie dla kafelka pve-op (czyta `claude-gate`); `/var/lib/pve-op` zostaje `0700` ([HOM-176](https://linear.app/pawel-linkshell-homelab/issue/HOM-176)) |
| — | `/etc/pve-op/deploy_key`, `/etc/pve-op/github_known_hosts` | Klucz wdrożeniowy GitHuba tylko do odczytu i klucz hosta `github.com` (dla `deploy`) |
| — | `/var/lib/pve-op/repo.git`, `/var/lib/pve-op/backup/` | Lustro `main` i poprzednie wersje plików po `deploy` i `self-update` (`backup/pve-op/`) |
| `test_pve_op.py` | — (tylko w repo) | `python3 .ai/platform/services/pve-op/kod/test_pve_op.py` (też w `run_checks.py`); czekanie na blokadę sprawdza kolejność zdarzeń, nie czas (HOM-1323); polecenia, które w teście mają się nie udać, są w `self.failing`, nie w `self.fail` (to metoda `unittest`, HOM-1215) |
| `manifest.json` stosów i komponentów (`.ai/**/kod/` albo `deploy/*/`) | — (czytane z `origin/main`) | Manifesty `deploy` i `app-deploy` (z kluczem `"ct"`); sprawdza je `scripts/checks/check_manifests.py` |

## Użycie

```bash
# z CT 103 (konto claude) albo CT 104 (konto dev)
ssh pve-op help
ssh pve-op status 104 caddy.service
ssh pve-op logs 104 caddy.service --since 2h --lines 50
ssh pve-op restart 104 caddy.service
ssh pve-op snapshot 104 przed-aktualizacja
ssh pve-op recent 20
ssh pve-op deploy-diff orca        # co różni CT 104 od origin/main
ssh pve-op deploy orca             # instalacja według .ai/platform/engine/orca/kod/manifest.json
ssh pve-op can-i app-deploy homepage   # pas i powód, bez wykonania (HOM-130)
ssh pve-op diag 101 docker          # odczyt: config, disk, storage, snapshots, docker, sums
ssh pve-op app-diff homepage        # co różni /opt/homepage w CT stosu (manifest "ct") od origin/main
ssh pve-op drift                    # wszystkie komponenty i stosy naraz, z datą najstarszej niewdrożonej zmiany (HOM-313), plus pliki claude-gate na pve (HOM-420; źródła w `.ai/platform/engine/{claude-gate,jev}/kod/`, a gdy ich tam nie ma, w `deploy/claude-gate` i `scripts/jev`, HOM-1786); pliki w CT czytane zbiorczo, 3 wywołania na CT (HOM-637)
ssh pve-op app-deploy homepage      # pliki stosu + docker compose up -d + stan kontenerów
ssh pve-op app-deploy homepage 2ec96e54   # z tego commita historii main, nie z najnowszego (także app-diff, HOM-1624)
ssh pve-op app-rollback homepage    # wycofanie ostatniego app-deploy (do 24 h, HOM-174)
ssh pve-op deploy-rollback bramka   # wycofanie ostatniego deploy komponentu (do 24 h, HOM-581; zwykle przez wdroz.py)
ssh pve-op mkdir-app 101 firefly    # nowy pusty /opt/firefly (UID 1000); także CT 109 (HOM-359)
ssh pve-op asus-poweroff            # tylko gdy nie ma backupu ani zadania PBS
ssh pve-op gate-decisions --since 2026-12-11T00:00:00Z   # decyzje claude-gate bez poleceń, dla Langfuse (HOM-1434)
ssh pve-op self-update-diff         # czy pve-op i policy.toml różnią się od origin/main
ssh pve-op self-update              # instalacja obu z origin/main: testy, kopia, powrót przy błędzie
```

Plik w manifeście stosu może mieć `"build": ["<usługa>"]` (HOM-417): gdy `app-deploy` go zmienia, najpierw uruchamia `docker compose build --pull <usługa>` (limit 900 s), potem `up -d`, które odtwarza kontener z nowym obrazem; `app-rollback` buduje go z przywróconych plików. Udaną przebudowę (build, `up -d` i test stanu) `pve-op` zapisuje w `built.json`, a `drift json` pokazuje ją w wierszu stosu jako `built: {usługa: commit}`; `app-rollback` ten zapis usuwa. `pr-etykiety` jeszcze tego pola nie czyta; czytnik to [HOM-1400](https://linear.app/pawel-linkshell-homelab/issue/HOM-1400). Tak działają obrazy lokalne `terminy` (paperless), `zbieracz` (zdrowie), `beets` i `essentia` (beets). Gdy kontekst budowania to katalog stosu z danymi, obok `Dockerfile` leży `Dockerfile.dockerignore` (BuildKit), żeby `build` nie wysyłał danych do Dockera (zdrowie, beets).

`deploy` wymaga jednorazowej konfiguracji (klucz wdrożeniowy, lustro repo): [docs/pve-op.md](../../../../../docs/pve-op.md#wdrożenie-z-repo-deploy).

## Aktualizacja `pve-op` i `policy.toml`

Od HOM-286 po merge'u PR ze zmianą w `.ai/platform/services/pve-op/kod/` agent uruchamia `ssh pve-op self-update` ([opis](../../../../../docs/pve-op.md#aktualizacja-samego-siebie-self-update)). `self-update` bierze `pve-op`, `policy.toml` i testy z katalogu komponentu (`.ai/platform/services/pve-op/kod/`, przed HOM-1793 `deploy/pve-op/`), HOM-1706. Ręcznie (właściciel, poziom 3) tylko pierwszą wersję z `self-update`, albo gdy `self-update` jest wyłączony lub zepsuty. Na `pve` jako root; pierwsze polecenie pobiera `main` do lustra `pve-op`:

```bash
pve-op deploy-diff update-report
G="git --git-dir=/var/lib/pve-op/repo.git"
$G show refs/remotes/origin/main:.ai/platform/services/pve-op/kod/pve-op      | install -m 0755 /dev/stdin /usr/local/sbin/pve-op
$G show refs/remotes/origin/main:.ai/platform/services/pve-op/kod/policy.toml | install -m 0644 /dev/stdin /etc/pve-op/policy.toml
pve-op help | tail -4
```

## Instalacja (wykonana 2026-11-08, tryb cienia)

Pliki zawsze z `origin/main` (obiekt git), nigdy z katalogu roboczego. Tak samo przy aktualizacji `pve-op` i `policy.toml` (dziś poziom 3; tryb w `/etc/pve-op/mode` zostaje bez zmian).

```bash
# pve (root)
useradd --system --create-home --shell /bin/sh pve-agent      # bez hasła, logowanie tylko kluczem
install -d -m 0755 /etc/pve-op
git -C <klon repo> show origin/main:.ai/platform/services/pve-op/kod/pve-op      | install -m 0755 /dev/stdin /usr/local/sbin/pve-op
git -C <klon repo> show origin/main:.ai/platform/services/pve-op/kod/policy.toml | install -m 0644 /dev/stdin /etc/pve-op/policy.toml
echo shadow > /etc/pve-op/mode

cat > /etc/sudoers.d/pve-agent <<'EOF'
Defaults:pve-agent env_keep += "SSH_ORIGINAL_COMMAND SSH_CLIENT"
Defaults:pve-agent !use_pty
pve-agent ALL=(root) NOPASSWD: /usr/local/sbin/pve-op --ssh
EOF
chmod 440 /etc/sudoers.d/pve-agent && visudo -c

# /home/pve-agent/.ssh/authorized_keys: osobny klucz dla CT 103, CT 104 i laptopa, każdy tylko z adresu swojego miejsca
command="sudo -n /usr/local/sbin/pve-op --ssh",restrict,from="192.168.51.15" ssh-ed25519 AAAA… pve-op@ct103
command="sudo -n /usr/local/sbin/pve-op --ssh",restrict,from="192.168.51.16" ssh-ed25519 AAAA… pve-op@ct104
command="sudo -n /usr/local/sbin/pve-op --ssh",restrict,from="192.168.51.28" ssh-ed25519 AAAA… pve-op@laptop-wsl
```

Klucze: CT 103 `~claude/.ssh/id_ed25519_pve_op`, CT 104 `~dev/.ssh/id_ed25519_pve_op`, laptop właściciela w WSL `~pawel/.ssh/id_ed25519_pve_op` ([HOM-714](https://linear.app/pawel-linkshell-homelab/issue/HOM-714); działa tylko w domu, z adresu `192.168.51.28`). We wszystkich wpis `Host pve-op` w `~/.ssh/config` (`HostName 192.168.51.10`, `User pve-agent`, `StrictHostKeyChecking yes`; w CT 104 klucz hosta `pve` w `~/.ssh/known_hosts.pve-op`, wpisany z samego `pve`).

W CT 103 Claude Code ma w ustawieniach zarządzanych ([`.ai/platform/engine/claude-code/kod`](../../../engine/claude-code/kod/README.md)) regułę `allow` dla `Bash(ssh pve-op:*)` i `deny` dla `Bash(ssh pve-op -*)` oraz `Bash(ssh -* pve-op*)`: opcja ssh po nazwie hosta (np. `-o ProxyCommand=…`) uruchomiłaby polecenie lokalnie z pominięciem zatwierdzania.

Kafelek Homepage czyta `GET http://192.168.51.10:8765/api/pve-op` z `claude-gate` (po zmianie `claude-gate.py` zainstaluj go i zrestartuj `claude-gate`).

## Awaryjnie

- `touch /etc/pve-op/disabled`: odmowa wszystkiego.
- `rm /etc/sudoers.d/pve-agent` albo usunięcie klucza z `authorized_keys`: brak dostępu.
