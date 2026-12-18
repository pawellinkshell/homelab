# claude-gate — przełącznik i bramka dostępu agenta do hostów

Agent Claude Code z CT 103 ma na hostach `pve` i ASUS (`pbs`) konto `claude` z `sudo`. **Kiedy** może z niego korzystać, decyduje właściciel przełącznikami na Homepage (grupa **AI** → kafelek **Claude**). Dostęp jest domyślnie wyłączony i każde włączenie wygasa samo (1 h, 4 h albo do 23:59).

## Jak to działa

```
CT 103 (agent) ── ssh pve / ssh asus        (pas 2, klucz claude@ct103-hosts) ─────┐
               ── ssh pve-ask / asus-ask    (pas 3, klucz claude@ct103-hosts-ask;  │
                                             kliknięcie właściciela w Claude Code) │
                                                                                   ▼
                              host: authorized_keys konta claude
                                command="claude-gate-check <host>"        pas 2
                                command="claude-gate-check <host> ask"    pas 3
                                      │  POST /api/check (host, pas, polecenie)
                                      ▼
                        claude-gate na pve (192.168.51.10:8765)
                          przełącznik wyłączony → odmowa
                          pas 3 → wykonanie (w trybie cienia dodatkowo ocena w tle)
                          pas 2 → twarde reguły → lista odczytu → Jev
                                  „allow” (+ snapshot gościa) albo „deny” z powodem
                          brak odpowiedzi → odmowa (kod 126)

Homepage (custom.js) ── przełącznik + hasło właściciela ──> POST /api/grant | /api/revoke
Homepage (kafelki)   ── GET /api/state, /api/lane2 ──> stan, liczniki i ostatnie decyzje
```

Zasady oceny, pomiar na zbiorze testowym, tryb cienia i włączenie: [Bramka pasa 2](../../../../../docs/claude-gate.md) ([HOM-131](https://linear.app/pawel-linkshell-homelab/issue/HOM-131)).

| Element | Gdzie | Uwagi |
|---|---|---|
| Usługa `claude-gate` | `pve`: `/usr/local/sbin/claude-gate`, `claude-gate.service`, użytkownik systemowy `claude-gate` | Stan w `/var/lib/claude-gate/state.json`; nasłuch `192.168.51.10:8765` |
| Reguły pasa 2 | `pve`: `/usr/local/lib/claude-gate/` (`pve_gate.py`, `gate.py`, `jev.py` z [`.ai/platform/engine/jev/kod`](../../jev/kod)) | `root:root 644`. Brak plików albo błąd w regułach = każde polecenie pasa 2 zatrzymane |
| Tryb pasa 2 | `pve`: `/etc/claude-gate/lane2-mode` | `shadow` (domyślnie, także bez pliku) albo `enforce`; zmienia właściciel |
| Klucz Jev | `pve`: `/etc/claude-gate/jev-key` (`root:claude-gate 640`) | Osobny klucz OpenRouter `jev-pve-gate`, limit 2 USD, bez odnawiania. Brak klucza = Jev nie odpowiada = zatrzymanie |
| Log decyzji | `pve`: `/var/lib/claude-gate/decisions.jsonl` | Jedna linia JSON na decyzję, polecenie po filtrze sekretów; rotacja po 5 MB; czyta go `pve-op gate-decisions` (bez polecenia) dla Langfuse w CT 103 (HOM-1434) |
| Hasło właściciela | `pve`: `/etc/claude-gate/passwd` (PBKDF2-SHA256, `root:claude-gate 640`) | Ustawia właściciel: `claude-gate passwd` (root na `pve`). Agent go nie zna |
| Bramka SSH | `pve` i ASUS: `/usr/local/sbin/claude-gate-check` | Wywoływana z `authorized_keys` (`command=…,from="192.168.51.15",no-pty,…`); robi snapshot gościa, gdy usługa go zleci; logi w `journalctl -t claude-gate` |
| Przełączniki | `.ai/modules/homepage/kod/config/custom.js` | Hasło trzymane tylko w `sessionStorage` karty przeglądarki; z niego korzystają też przyciski „Włącz”/„Wyłącz” na kafelku ASUS PVE (HOM-272) |
| Kliknięcie (pas 3) | Claude Code w CT 103 | Reguły `ask` dla `ssh pve-ask`, `ssh asus-ask`, `scp` i pozostałych form połączenia w `/etc/claude-code/managed-settings.json` ([`.ai/platform/engine/claude-code/kod`](../../claude-code/kod/README.md)) |

API: `GET /api/state` (bez hasła, tylko odczyt), `GET /api/lane2` (bez hasła; kafelek „Bramka pasa 2”), `GET /api/pve-op` (bez hasła; podsumowanie [pve-op](../../../../../docs/pve-op.md) z `/var/lib/pve-op-status/summary.json` dla kafelka pve-op), `POST /api/grant` (`host`, `minutes` = liczba minut ≤ 1440 albo `eod`) i `POST /api/revoke` (`host`) — oba z Basic auth (hasło właściciela; po złym haśle 1,5 s opóźnienia), `POST /api/check` (`host`, `lane`, `cmd`) — tylko z adresu danego hosta. Przyciski ASUS-a ([HOM-272](https://linear.app/pawel-linkshell-homelab/issue/HOM-272)): `POST /api/asus` (`akcja` = `wlacz` albo `wylacz`, Basic auth) zapisuje zlecenie `/var/lib/claude-gate/asus-zadanie.json` dla usługi `asus-zasilanie` (root, komponent `nightly-backup`, karta [backup](../../../../okf/backup.md)); `409`, gdy poprzednie jeszcze czeka. `GET /api/asus` (bez hasła) zwraca wynik ostatniego polecenia z `/run/asus-zasilanie/wynik.json`. CORS przepuszcza wyłącznie Homepage: `http://192.168.51.12:3000` (CT 101) i `http://192.168.51.26:3000` (CT 109 `krytyczne`, na czas przenosin panelu, [HOM-359](https://linear.app/pawel-linkshell-homelab/issue/HOM-359)).

## Ograniczenia

- Polecenie przepuszczone działa jako root. Bramka ocenia tekst polecenia, a nie jego skutki; czego w tekście nie widać (skrypt z pliku, dane ze standardowego wejścia, `scp`), zatrzymuje regułą.
- Pas wybiera klucz SSH, a oba klucze leżą w CT 103. Kliknięcie w pasie 3 wymuszają reguły `ask` w ustawieniach zarządzanych CT 103 (plik roota), nie host.
- CT z punktem montowania spoza magazynu PVE (CT 101, `/mnt/crucial`) nie ma snapshotów, więc pas 2 nie wykona w nim zmian; idą do pasa 3.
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

Laptop właściciela w WSL ma własne wiersze obok ([HOM-714](https://linear.app/pawel-linkshell-homelab/issue/HOM-714)): te same polecenia i opcje, `from="192.168.51.28"`, komentarze `claude@laptop-wsl-hosts` i `claude@laptop-wsl-hosts-ask`. Są na `pve` i od 12.12 na ASUS-ie ([HOM-1516](https://linear.app/pawel-linkshell-homelab/issue/HOM-1516)). Klucze i drogi: [klucze SSH agenta](../../../../../docs/klucze-ssh-agenta.md).

## Instalacja bramki pasa 2 (HOM-131, po merge'u PR)

Czynność właściciela (poziom 3). Kolejność ma znaczenie: najpierw hosty, na końcu reguły w CT 103. Po kroku 1 `ssh pve` i `ssh asus` przestają cokolwiek wykonywać (tryb cienia), a polecenia z kliknięciem idą przez `ssh pve-ask` / `ssh asus-ask`.

```bash
# 1. pve (root): pliki z lustra origin/main
# lustro nie ma zdalnego „origin”: odświeża je pve-op (pobiera main kluczem wdrożeniowym)
pve-op deploy-diff update-report > /dev/null
G="git --git-dir=/var/lib/pve-op/repo.git"; $G log -1 --format='%h %s' origin/main   # ma być commit z tym PR-em
install -d -m 0755 /usr/local/lib/claude-gate
for f in pve_gate.py gate.py jev.py; do
  $G show origin/main:.ai/platform/engine/jev/kod/$f | install -m 0644 /dev/stdin /usr/local/lib/claude-gate/$f
done
$G show origin/main:.ai/platform/engine/claude-gate/kod/claude-gate.py    | install -m 0755 /dev/stdin /usr/local/sbin/claude-gate
$G show origin/main:.ai/platform/engine/claude-gate/kod/claude-gate-check | install -m 0755 /dev/stdin /usr/local/sbin/claude-gate-check

# 2. pve (root): klucz OpenRouter „jev-pve-gate” (limit 2 USD, bez odnawiania); wklej po znaku zachęty, nie do czatu
read -rs K && printf '%s\n' "$K" | install -m 0640 -o root -g claude-gate /dev/stdin /etc/claude-gate/jev-key; unset K

# 3. pve (root): druga linia w /home/claude/.ssh/authorized_keys (pas 3); pierwsza zostaje bez zmian
echo 'command="/usr/local/sbin/claude-gate-check pve ask",from="192.168.51.15",no-agent-forwarding,no-port-forwarding,no-X11-forwarding,no-pty ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIJ4SgsCZzauwVaPnLVuaQB//tynDyOFRAvokspSltdCQ claude@ct103-hosts-ask' >> /home/claude/.ssh/authorized_keys

systemctl restart claude-gate
curl -s http://192.168.51.10:8765/api/lane2      # "tryb": "👁️ cień …"

# 4. ASUS (root, w oknie backupu albo po WoL): nowy claude-gate-check i linia pasa 3
# skopiuj /usr/local/sbin/claude-gate-check z pve (np. z pve: scp /usr/local/sbin/claude-gate-check root@192.168.51.14:/usr/local/sbin/), tryb 0755
echo 'command="/usr/local/sbin/claude-gate-check asus ask",from="192.168.51.15",no-agent-forwarding,no-port-forwarding,no-X11-forwarding,no-pty ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIJ4SgsCZzauwVaPnLVuaQB//tynDyOFRAvokspSltdCQ claude@ct103-hosts-ask' >> /home/claude/.ssh/authorized_keys

# 5. CT 103: nowe reguły Claude Code — instrukcja w .ai/platform/engine/claude-code/kod/README.md („Instalacja”)
```

Klucz prywatny pasa 3 (`~/.ssh/id_ed25519_hosts_ask`) i aliasy `pve-ask` / `asus-ask` w `~/.ssh/config` są już w CT 103. Sprawdzenie po instalacji, z włączonym przełącznikiem: `ssh pve 'sudo pct list'` kończy się odmową z odesłaniem do `pve-ask`, a `ssh pve-ask 'sudo pct list'` po kliknięciu wypisuje listę i po chwili pojawia się na kafelku z dopiskiem „cień: przeszłoby (lista odczytu)”.

Włączenie pasa 2 (`enforce`) po co najmniej 30 ocenionych poleceniach: [Bramka pasa 2 → Tryb cienia i włączenie](../../../../../docs/claude-gate.md#tryb-cienia-i-włączenie).

Testy: `python3 .ai/platform/engine/claude-gate/kod/test_claude_gate.py` (pasy, tryby, log) i `python3 .ai/platform/engine/jev/kod/test_pve_gate.py` (reguły i zbiór testowy).

**Kontrola rozjazdu ([HOM-420](https://linear.app/pawel-linkshell-homelab/issue/HOM-420)).** `ssh pve-op drift` porównuje z `origin/main` pliki z instrukcji wyżej na `pve` (`/usr/local/sbin/claude-gate`, `/usr/local/sbin/claude-gate-check`, `/etc/systemd/system/claude-gate.service`, `/usr/local/lib/claude-gate/{pve_gate,gate,jev}.py`, z trybem). Pominięta instalacja po scaleniu PR pojawia się w kafelku „Zgodność wdrożeń” jako `claude-gate`, a po 24 h zadanie z prośbą do właściciela. pve-op niczego tu nie instaluje. Kopii `claude-gate-check` na ASUS kontrola nie sprawdza.

## Awaryjnie

- **Wyłączyć pas 2, zostawić kliknięcia:** `echo shadow > /etc/claude-gate/lane2-mode` na `pve`.
- **Natychmiast odciąć agenta** (bez Homepage): `systemctl stop claude-gate` na `pve` — wszystkie bramki odmawiają.
- **Usunąć dostęp agenta całkowicie** (na każdym hoście): `rm /etc/sudoers.d/claude-agent /home/claude/.ssh/authorized_keys`.
- **Zapomniane hasło:** `claude-gate passwd` na `pve` jako root.
