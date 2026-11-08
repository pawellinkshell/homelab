# pve-op — zamknięta lista operacji root na `pve` (HOM-82)

Opis, warstwy ochrony i model zagrożeń: [`docs/pve-op.md`](../../docs/pve-op.md).

| Plik | Cel na `pve` | Uwagi |
|---|---|---|
| `pve-op` | `/usr/local/sbin/pve-op` (`root:root 755`) | Python 3.11+ (`tomllib`), tylko biblioteka standardowa |
| `policy.toml` | `/etc/pve-op/policy.toml` (`root:root 644`) | Lista dozwolonych; zmiana tylko przez PR |
| — | `/etc/pve-op/mode` | `shadow` (domyślnie) albo `enforce` |
| — | `/var/log/pve-op.jsonl`, `/var/lib/pve-op/state.json` | Log i licznik dzienny |
| `test_pve_op.py` | — (tylko w repo) | `python3 deploy/pve-op/test_pve_op.py` |

## Użycie

```bash
# z CT 103 albo CT 104 (po wdrożeniu, krok 2 w HOM-82)
ssh pve-op help
ssh pve-op status 104 cezar.service
ssh pve-op logs 104 cezar.service --since 2h --lines 50
ssh pve-op restart 104 caddy.service
ssh pve-op snapshot 104 przed-aktualizacja
ssh pve-op recent 20
```

## Instalacja (krok 2 w HOM-82, jeszcze nie wykonana)

Pliki zawsze z `origin/main` (obiekt git), nigdy z katalogu roboczego.

```bash
# pve (root)
useradd --system --create-home --shell /bin/sh pve-agent      # bez hasła, logowanie tylko kluczem
install -d -m 0755 /etc/pve-op
git -C <klon repo> show origin/main:deploy/pve-op/pve-op      | install -m 0755 /dev/stdin /usr/local/sbin/pve-op
git -C <klon repo> show origin/main:deploy/pve-op/policy.toml | install -m 0644 /dev/stdin /etc/pve-op/policy.toml
echo shadow > /etc/pve-op/mode

cat > /etc/sudoers.d/pve-agent <<'EOF'
Defaults:pve-agent env_keep += "SSH_ORIGINAL_COMMAND SSH_CLIENT"
pve-agent ALL=(root) NOPASSWD: /usr/local/sbin/pve-op --ssh
EOF
chmod 440 /etc/sudoers.d/pve-agent && visudo -c

# /home/pve-agent/.ssh/authorized_keys (jedna linia na klucz; osobny klucz dla CT 103 i CT 104)
command="sudo -n /usr/local/sbin/pve-op --ssh",from="192.168.51.15,192.168.51.16",restrict ssh-ed25519 AAAA… pve-op@ct103
```

W CT 103 i CT 104 wpis `Host pve-op` w `~/.ssh/config` (`HostName 192.168.51.10`, `User pve-agent`, `IdentityFile ~/.ssh/id_ed25519_pve_op`).

## Awaryjnie

- `touch /etc/pve-op/disabled`: odmowa wszystkiego.
- `rm /etc/sudoers.d/pve-agent` albo usunięcie klucza z `authorized_keys`: brak dostępu.
