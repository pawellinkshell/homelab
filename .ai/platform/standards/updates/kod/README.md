# Aktualizacje

> **Stan:** 7 listopada 2026 r. Projekt w Linear: [Automatyczne aktualizacje](https://linear.app/pawel-linkshell-homelab/project/automatyczne-aktualizacje-5c91e169215f) (fazy HOM-41…HOM-45).

## Model według ryzyka

| Warstwa | Sposób | Automatyzacja |
|---|---|---|
| Poprawki bezpieczeństwa Debiana w kontenerach LXC (CT 101, 102, 103) | `unattended-upgrades`, tylko repozytorium security — [unattended-upgrades](../../../../infra/updates/unattended-upgrades/kod/README.md) | W pełni automatycznie, w nocy |
| Obrazy Docker w CT 101 | Renovate otwiera PR z nową wersją; merge-guard scala go po zielonych bramach (klasa C: właściciel); renowacja wdraża — [Renovate i wdrażanie obrazów](../../../services/smoke/kod/README.md#faza-4-renovate-i-wdrażanie-obrazów) | Scalenie i wdrożenie automatyczne |
| Hosty PVE i PBS (Lenovo, ASUS) | Raport oczekujących pakietów; aktualizacja w oknie serwisowym **sobota 10:00** — [okno serwisowe](../../../../infra/updates/update-report/kod/README.md#okno-serwisowe-hostów-pve-i-pbs) | Tylko powiadomienie; agent wykonuje po włączeniu dostępu ([claude-gate](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/engine/claude-gate/kod)) |
| Home Assistant OS (VM 100), AdGuard Home (CT 102) | Własne aktualizatory (HA robi kopię przed aktualizacją) | Ręcznie, z powiadomieniem na Homepage |
| Claude Code (CT 103) | Aktualizuje się sam | Automatycznie |
| Node.js, `pyright`, claude-hud, `okf`, `gh` (CT 103 i WSL) | Własny timer — [compute `claude`](../../../../infra/compute/claude/kod/README.md#nodejs-pyright-claude-hud-i-okf-w-ct-103-hom-374-hom-452) | Automatycznie, claude-hud tylko przez PR |

**Widoczność (faza 2, działa od 2026-11-07):** kafelki „Systemy” i „Aplikacje” na Homepage (strona Kopie i aktualizacje) — wiersz dla każdego hosta, CT i aplikacji. Właściciel ma się dowiadywać o aktualizacji od razu z Homepage. Opis: [README Homepage](../../../../modules/homepage/kod/README.md#widoczność-aktualizacji-faza-2-hom-42).

### Zasady wspólne

1. **Zabezpieczenie przed każdą zmianą:**
    - CT 102, CT 103, VM 100: migawka `pct snapshot` / `qm snapshot` na `local-lvm` (sekundy); powrót `pct rollback`; migawki starsze niż 7 dni są usuwane.
    - **CT 101 nie obsługuje migawek** — ma bind mount Cruciala (`mp0: /mnt/crucial`), PVE odpowiada „snapshot feature is not available” (sprawdzone 2026-11-07). Zamiast migawki: kopia plików compose (`*.bak-<zadanie>`), poprzedni obraz zostaje lokalnie (powrót bez pobierania), a przed aktualizacją Immicha zrzut bazy (`pg_dump`), bo tylko tam są migracje schematu. Pełną kopią CT 101 i biblioteki jest nocny backup do PBS.
2. **Nigdy w oknie backupu** 01:55–05:00.
3. **Kontrola po aktualizacji:** HTTP i healthcheck usługi, kafelki Homepage; gdy coś nie działa — przywrócenie migawki.
4. **Wersje obrazów przypięte** (tag + `@sha256`) w `deploy/*/docker-compose.yml` — żadnych `latest` ani tagów głównej wersji (`v3`), które zmieniają się przy każdym `pull`.

## Gdzie opisana jest warstwa

| Warstwa | README jednostki |
|---|---|
| Poprawki Debiana w LXC | [unattended-upgrades](../../../../infra/updates/unattended-upgrades/kod/README.md) |
| Hosty PVE i PBS, okno serwisowe | [update-report](../../../../infra/updates/update-report/kod/README.md) |
| Renovate, `renowacja`, procedura wdrożenia, smoke, wycofanie, kontrola rozjazdu | [smoke](../../../services/smoke/kod/README.md) |
| Kafelki „Systemy” i „Aplikacje” | [Homepage](../../../../modules/homepage/kod/README.md#widoczność-aktualizacji-faza-2-hom-42) |
| Narzędzia agenta w CT 103 i WSL | [compute `claude`](../../../../infra/compute/claude/kod/README.md) |

## Node.js, pyright, claude-hud i okf w CT 103 (HOM-374, HOM-452)

Opis przeniesiony do [README compute `claude`](../../../../infra/compute/claude/kod/README.md#nodejs-pyright-claude-hud-i-okf-w-ct-103-hom-374-hom-452) (kotwica zostaje dla plików klasy C, które do niej linkują).

### Wycofanie po nieudanym smoke

Opis przeniesiony do [README smoke](../../../services/smoke/kod/README.md#wycofanie-po-nieudanym-smoke) (kotwica zostaje dla README `pve-op`, klasa C).

### Jev czyta informacje o wydaniu przed merge'em ([HOM-302](https://linear.app/pawel-linkshell-homelab/issue/HOM-302))

Opis przeniesiony do [README smoke](../../../services/smoke/kod/README.md#jev-czyta-informacje-o-wydaniu-przed-mergeem-hom-302) (kotwica zostaje dla README Jev).

## Faza 4: Renovate i wdrażanie obrazów

Opis (tabela ustawień Renovate, w tym „Merge”, `renowacja`, procedura wdrożenia) przeniesiony do [README smoke](../../../services/smoke/kod/README.md#faza-4-renovate-i-wdrażanie-obrazów); nazwa sekcji zostaje, bo cytują ją karty i README modułów.

### Procedura wdrożenia (agent)

Opis przeniesiony do [README smoke](../../../services/smoke/kod/README.md#procedura-wdrożenia-agent) (nazwę cytuje `renowacja.py`, a komentarze w Linear i PR wskazują tę sekcję).
