# claude-gate — przełącznik dostępu agenta do hostów

Agent Claude Code z CT 103 ma na hostach `pve` i ASUS (`pbs`) konto `claude` z `sudo`. **Kiedy** może z niego korzystać, decyduje właściciel przełącznikami na Homepage (grupa **AI** → kafelek **Claude**). Dostęp jest domyślnie wyłączony i każde włączenie wygasa samo (1 h, 4 h albo do 23:59).

## Jak to działa

```
CT 103 (agent) ── ssh pve / ssh asus ──> host: authorized_keys konta claude
                                           command="claude-gate-check <host>"
                                                 │  POST /api/check (host, polecenie)
                                                 ▼
                                   claude-gate na pve (192.168.51.10:8765)
                                     „allow” → polecenie się wykonuje
                                     „deny” / brak odpowiedzi → odmowa (kod 126)

Homepage (custom.js) ── przełącznik + hasło właściciela ──> POST /api/grant | /api/revoke
Homepage (kafelek)   ── GET /api/state ──> stan i ostatnie polecenia agenta
```

| Element | Gdzie | Uwagi |
|---|---|---|
| Usługa `claude-gate` | `pve`: `/usr/local/sbin/claude-gate`, `claude-gate.service`, użytkownik systemowy `claude-gate` | Stan w `/var/lib/claude-gate/state.json`; nasłuch `192.168.51.10:8765` |
| Hasło właściciela | `pve`: `/etc/claude-gate/passwd` (PBKDF2-SHA256, `root:claude-gate 640`) | Ustawia właściciel: `claude-gate passwd` (root na `pve`). Agent go nie zna |
| Bramka SSH | `pve` i ASUS: `/usr/local/sbin/claude-gate-check` | Wywoływana z `authorized_keys` (`command=…,from="192.168.51.15",no-pty,…`); logi w `journalctl -t claude-gate` |
| Przełączniki | `deploy/homepage/config/custom.js` | Hasło trzymane tylko w `sessionStorage` karty przeglądarki |
| Druga warstwa | Claude Code w CT 103 | Reguły `ask` dla `ssh pve`, `ssh asus` i `scp` do tych hostów w `/etc/claude-code/managed-settings.json` ([`deploy/claude-code`](../claude-code/README.md)) — każde polecenie zatwierdza właściciel |

API: `GET /api/state` (bez hasła, tylko odczyt), `GET /api/pve-op` (bez hasła; podsumowanie [pve-op](../../docs/pve-op.md) z `/var/lib/pve-op-status/summary.json` dla kafelka pve-op), `POST /api/grant` (`host`, `minutes` = liczba minut ≤ 1440 albo `eod`) i `POST /api/revoke` (`host`) — oba z Basic auth (hasło właściciela; po złym haśle 1,5 s opóźnienia), `POST /api/check` — tylko z adresu danego hosta. CORS przepuszcza wyłącznie `http://192.168.51.12:3000` (Homepage).

## Ograniczenia

- Gdy dostęp jest **włączony**, agent ma roota na tym hoście i technicznie mógłby obejść bramkę. Przełącznik decyduje, **kiedy** agent ma dostęp, a nie **co** robi — to kontroluje zatwierdzanie poleceń.
- Gdy `pve` nie działa, bramka ASUS-a nie dostaje odpowiedzi i odmawia (fail closed).
- Hasło idzie po HTTP w sieci domowej / przez Tailscale (szyfrowany tunel). Nie wystawiaj portu 8765 poza LAN.

## Instalacja (wykonane 2026-11-06)

```bash
# pve (root)
useradd --system --no-create-home --shell /usr/sbin/nologin claude-gate
install -m 0755 claude-gate.py /usr/local/sbin/claude-gate
install -m 0755 claude-gate-check /usr/local/sbin/claude-gate-check
install -m 0644 claude-gate.service /etc/systemd/system/
install -d -m 0750 -o root -g claude-gate /etc/claude-gate
systemctl daemon-reload && systemctl enable --now claude-gate
claude-gate passwd                     # właściciel, interaktywnie

# ASUS (root)
install -m 0755 claude-gate-check /usr/local/sbin/claude-gate-check

# Na obu hostach: /home/claude/.ssh/authorized_keys (jedna linia, <host> = pve albo asus)
command="/usr/local/sbin/claude-gate-check <host>",from="192.168.51.15",no-agent-forwarding,no-port-forwarding,no-X11-forwarding,no-pty ssh-ed25519 AAAA… claude@ct103-hosts
```

## Awaryjnie

- **Natychmiast odciąć agenta** (bez Homepage): `systemctl stop claude-gate` na `pve` — wszystkie bramki odmawiają.
- **Usunąć dostęp agenta całkowicie** (na każdym hoście): `rm /etc/sudoers.d/claude-agent /home/claude/.ssh/authorized_keys`.
- **Zapomniane hasło:** `claude-gate passwd` na `pve` jako root.
