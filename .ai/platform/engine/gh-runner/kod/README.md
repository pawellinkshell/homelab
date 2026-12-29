# Runner GitHub Actions (CT 105 `gh-runner`)

Własny runner dla sprawdzeń PR (`.github/workflows/pr-checks.yml`). Repo jest prywatne, a darmowe 2000 minut Actions miesięcznie skończyło się 2026-11-13. Minuty własnego runnera nie są liczone do tego limitu ([HOM-211](https://linear.app/pawel-linkshell-homelab/issue/HOM-211), [HOM-212](https://linear.app/pawel-linkshell-homelab/issue/HOM-212)). Opis kontenera: [Lenovo PVE](../../../../infra/nodes/lenovo/kod/README.md#runner-github-actions-ct-105).

## Jak działa

- Runner sam łączy się z GitHubem przez HTTPS i czeka na zadania. Nic nie jest wystawione do internetu, nie trzeba przekierowań portów ani Tailscale.
- Joby uruchamia konto `runner` bez sudo. Workflow wybiera runnera przez `runs-on: [self-hosted, homelab]`.
- Joby wykonują kod z pull requestów, więc [`nftables.conf`](nftables.conf) zamyka CT: wyjście tylko do internetu i DNS (AdGuard `.13`, router `.1`). Sieć domowa, Tailscale (`100.64.0.0/10`) i IPv6 są zablokowane, ruch przychodzący odrzucany, SSH wyłączone.
- Jeden runner, więc joby z kilku PR-ów czekają w kolejce jeden po drugim. Gdy runner nie działa, joby czekają na niego (do 24 h), a potem GitHub je anuluje.

## Pliki

| Plik | Rola |
|---|---|
| [`setup.sh`](setup.sh) | Instalacja w CT (root, idempotentna): pakiety (git, Python z venv, `docker compose` bez demona, gh), nftables, konto `runner`, pobranie runnera z weryfikacją SHA-256 z informacji o wydaniu, test: sieć domowa zablokowana, GitHub i DNS działają |
| [`nftables.conf`](nftables.conf) | Reguły zapory, instalowane do `/etc/nftables.conf` |

## Instalacja od zera

1. CT na `pve` (Debian 13, unprivileged), jak w HOM-212:
   ```bash
   pct create 105 local:vztmpl/debian-13-standard_13.6-1_amd64.tar.zst --hostname gh-runner \
     --cores 2 --memory 2048 --swap 512 --rootfs local-lvm:12 \
     --net0 name=eth0,bridge=vmbr0,gw=192.168.51.1,ip=192.168.51.17/24,type=veth \
     --nameserver "192.168.51.13 192.168.51.1" --unprivileged 1 --features nesting=1 \
     --onboot 1 --ostype debian --start 1
   ```
2. `setup.sh` i `nftables.conf` do CT (`pct push`), potem `pct exec 105 -- bash /root/gh-runner/setup.sh`.
3. Automatyczne poprawki: [`.ai/infra/updates/unattended-upgrades/kod/install.sh 105`](../../../../infra/updates/unattended-upgrades/kod/README.md).
4. Rejestracja (niżej).

## Rejestracja

Robi ją właściciel, bo token rejestracji daje prawo dodania runnera do repo. Token jest ważny godzinę i działa raz.

1. GitHub → repo `homelab` → **Settings → Actions → Runners → New self-hosted runner**. Skopiuj token z polecenia `./config.sh … --token XXXX`. Reszty poleceń ze strony nie wykonuj.
2. Na `pve` jako root:
   ```bash
   pct enter 105
   su - runner
   cd actions-runner
   read -rs TOKEN    # wklej token, Enter (nic się nie wyświetli)
   ./config.sh --unattended --url https://github.com/pawellinkshell/homelab --token "$TOKEN" \
     --name gh-runner --labels homelab --replace
   unset TOKEN
   exit
   cd /home/runner/actions-runner && ./svc.sh install runner && ./svc.sh start && ./svc.sh status
   exit
   ```
3. Na stronie **Runners** runner `gh-runner` ma status **Idle**.

## Aktualizacje

- Debian: `unattended-upgrades` (poprawki bezpieczeństwa, ok. 05:30); stan w wierszu „CT 105” kafelka „Systemy” na Homepage.
- Runner aktualizuje się sam: GitHub przysyła nową wersję i runner restartuje się między jobami.

## Sprawdzenie

- `ssh pve-op status 105 actions.runner.pawellinkshell-homelab.gh-runner.service`
- Zapora: `pct exec 105 -- runuser -u runner -- curl -m 5 http://192.168.51.12:2283` (Immich w CT 101) kończy się błędem, a `curl -sI https://api.github.com` działa.
- Kafelek „Runner GitHub Actions” (strona Agenci) prowadzi do listy runnerów w GitHubie.

## Wycofanie

Kroków 2 i 4 nie sprawdzono na żywo; wynikają z `setup.sh`.

1. Cofnij zmianę w repo (`git revert`, PR, scalenie).
2. Na `pve` jako root, w katalogu `.ai/platform/engine/gh-runner/kod` z `origin/main`, gdy runner ma status **Idle**:

   ```bash
   pct exec 105 -- mkdir -p /root/gh-runner
   for f in setup.sh nftables.conf; do pct push 105 "$f" "/root/gh-runner/$f"; done
   pct exec 105 -- bash /root/gh-runner/setup.sh
   ```

   Skrypt przywraca zaporę i na końcu sprawdza, że runner nie widzi sieci domowej, a GitHub działa. Rejestracja zostaje.
3. Sprawdź: `ssh pve-op status 105 actions.runner.pawellinkshell-homelab.gh-runner.service`; gdy nie jest `active`, `ssh pve-op restart 105 actions.runner.pawellinkshell-homelab.gh-runner.service`.
4. Gdy to nie pomaga: właściciel przywraca CT 105 z nocnego `vzdump` albo ze snapshotu zrobionego przed zmianą (`ssh pve-op snapshot 105 <nazwa>`). Gdy runner nie połączy się potem z GitHubem, powtórz „Rejestracja”.

Skrypt nie usuwa pakietów dodanych przez cofniętą zmianę i nie zmienia wersji runnera: istniejącego katalogu `actions-runner` nie rusza, a runner aktualizuje się sam.

## Wyłączenie

GitHub → Settings → Actions → Runners → `gh-runner` → **Remove**, potem `pct stop 105`. Przed wyłączeniem zmień `runs-on` w `pr-checks.yml` z powrotem na `ubuntu-latest`, inaczej joby będą czekać na runnera.
