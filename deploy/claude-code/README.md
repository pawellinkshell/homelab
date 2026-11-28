# claude-code — reguły uprawnień sesji Claude w CT 103

Plik [`managed-settings.json`](managed-settings.json) to ustawienia zarządzane Claude Code dla stałego agenta w CT 103 ([HOM-129](https://linear.app/pawel-linkshell-homelab/issue/HOM-129), etap 1 planu [HOM-126](https://linear.app/pawel-linkshell-homelab/issue/HOM-126)).

| | |
|---|---|
| Cel | CT 103: `/etc/claude-code/managed-settings.json` (`root:root 644`) |
| Kto zmienia | Właściciel, po merge'u PR. Konto `claude` nie ma `sudo` w CT 103, więc agent nie zmieni własnych reguł |
| Pierwszeństwo | Ustawienia zarządzane wygrywają z `~/.claude/settings.json` i z ustawieniami repo. Reguła `ask` stąd wygrywa z `allow` z innych plików |

Ten sam plik ma laptop właściciela w WSL (`/etc/claude-code/managed-settings.json`, instaluje właściciel z `sudo`; [HOM-714](https://linear.app/pawel-linkshell-homelab/issue/HOM-714)). Zgodność obu stanowisk sprawdza [`scripts/agent/stanowisko-check`](../../scripts/agent/stanowisko-check). Codex ma osobne reguły: [`deploy/codex`](../codex/README.md).

## Co zawiera

- **`allow`:** `ssh pve-op <op>` ([pve-op](../../docs/pve-op.md), zamknięta lista operacji) oraz `ssh pve <polecenie>` i `ssh asus <polecenie>` (pas 2: polecenie ocenia na hoście [bramka pasa 2](../../docs/claude-gate.md)).
- **`deny`:** `ssh` do `pve-op` z opcjami (`-o …`), żeby nie dało się podmienić połączenia; `bw`/`rbw` i odczyt narzędziem Read klucza sejfu agenta (`~/.config/homelab/sejf-agent`) oraz danych `Bitwarden CLI` ([HOM-134](https://linear.app/pawel-linkshell-homelab/issue/HOM-134), [sejf dla agentów](../../docs/sejf-agenci.md)): sejfu agent używa tylko przez skrypt, który niczego nie wypisuje.
- **`ask`:** każde `ssh` z `-ask` w dowolnej wielkości liter (`ssh pve-ask`, `ssh asus-ask`, pas 3; `ssh` nie rozróżnia wielkości liter w nazwie hosta, stąd 8 wariantów wzorca) oraz każda inna droga do hostów, która omija ocenę albo wybiera klucz: `ssh` z opcjami przed albo po nazwie hosta, `ssh` po adresie IP, z nazwą użytkownika (`claude@pve`, `root@asus`) albo pełną nazwą (`pve.home`, `pbs`), `scp`, `rsync` i `sftp` do tych hostów, a także każde polecenie z nazwą pliku klucza `id_ed25519_hosts*`. Reguła `ask` wygrywa z `allow`, więc bez kliknięcia przechodzi tylko dokładna forma `ssh pve <polecenie>` / `ssh asus <polecenie>` ([HOM-131](https://linear.app/pawel-linkshell-homelab/issue/HOM-131)).
- **`autoMode.environment`:** opis zaufanego środowiska dla klasyfikatora trybu auto (hosty homelabu, repo, Linear). `"$defaults"` zostawia wbudowane reguły klasyfikatora bez zmian.

- **Bez trybu bypass** (`disableBypassPermissionsMode: disable`, [HOM-716](https://linear.app/pawel-linkshell-homelab/issue/HOM-716)): w trybie `bypassPermissions` (`--dangerously-skip-permissions`) Claude Code pomija reguły `ask`. 28.11 z laptopa w WSL `ssh pve-ask` przeszło bez kliknięcia. Sesje CT 103 używają `--permission-mode auto`, więc ich to nie zmienia. Ten sam plik leży na laptopie w WSL w `/etc/claude-code/` ([HOM-714](https://linear.app/pawel-linkshell-homelab/issue/HOM-714)); sesje laptopa uruchamiaj w trybie `auto` albo domyślnym.

`scp` i `ssh` do CT 101 (`docker`) nie wymagają kliknięcia. Konto `claude` jest tam w grupie `docker`, więc nadal obowiązują zasady z `CLAUDE.md` (grupa `docker` nie służy do obchodzenia uprawnień). Te polecenia ocenia klasyfikator trybu auto.

W `~/.claude/settings.json` agenta zostają tylko `defaultMode` i powiadomienia, bez reguł `allow`/`ask`/`deny`.

## Instalacja (wykonana 2026-11-11)

Po każdej zmianie pliku w repo instalację trzeba powtórzyć (np. po [HOM-131](https://linear.app/pawel-linkshell-homelab/issue/HOM-131): dopiero po instalacji bramki na hostach, patrz [`deploy/claude-gate`](../claude-gate/README.md)). Na `pve` jako root, z lustra `origin/main` ([pve-op](../../docs/pve-op.md#wdrozenie-z-repo-deploy)):

```bash
pve-op deploy-diff update-report > /dev/null   # odświeża lustro (nie ma w nim zdalnego „origin”)
git --git-dir=/var/lib/pve-op/repo.git show origin/main:deploy/claude-code/managed-settings.json > /tmp/managed-settings.json
python3 -m json.tool /tmp/managed-settings.json > /dev/null
pct exec 103 -- install -d -m 0755 /etc/claude-code
pct push 103 /tmp/managed-settings.json /etc/claude-code/managed-settings.json --perms 0644 --user 0 --group 0
rm /tmp/managed-settings.json
```

Sprawdzenie w CT 103 (konto `claude`): `claude auto-mode config` pokazuje wpisy z `environment`, a `sha256sum /etc/claude-code/managed-settings.json` zgadza się z plikiem w repo. Nowe reguły obowiązują w sesjach uruchomionych po zmianie.

`pve-op deploy` nie instaluje tego pliku: to zabezpieczenie agenta, więc zmiana jest czynnością właściciela (poziom 3).

## Kopia i aktualizacje

Plik jest w repo i w nocnym `vzdump` CT 103. Claude Code aktualizuje się jak dotąd ([Aktualizacje](../../docs/aktualizacje.md)); po zmianie wersji sprawdź `claude auto-mode config`.

## Awaryjnie

Usunięcie pliku w CT 103 (`pct exec 103 -- rm /etc/claude-code/managed-settings.json`) wyłącza reguły `ask`. Dostęp do hostów i tak blokuje wtedy [claude-gate](../claude-gate/README.md) (przełącznik), więc najpierw wyłącz przełącznik.
