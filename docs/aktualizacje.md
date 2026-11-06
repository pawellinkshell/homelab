# Aktualizacje

> **Stan:** 6 listopada 2026 r. Projekt w Linear: [Automatyczne aktualizacje](https://linear.app/pawel-linkshell-homelab/project/automatyczne-aktualizacje-5c91e169215f) (fazy HOM-41…HOM-45).

## Model według ryzyka

| Warstwa | Sposób | Automatyzacja |
|---|---|---|
| Poprawki bezpieczeństwa Debiana w kontenerach LXC (CT 101, 102, 103) | `unattended-upgrades`, tylko repozytorium security — faza 3 | W pełni automatycznie, w nocy |
| Obrazy Docker w CT 101 | Renovate otwiera PR z nową wersją; właściciel merguje; agent wdraża po migawce — faza 4 | Na start bez samodzielnego merge'a |
| Hosty PVE i PBS (Lenovo, ASUS) | Raport oczekujących pakietów; aktualizacja w oknie serwisowym **sobota 10:00** — faza 5 | Tylko powiadomienie; agent wykonuje po włączeniu dostępu ([claude-gate](https://github.com/pawellinkshell/homelab/tree/main/deploy/claude-gate)) |
| Home Assistant OS (VM 100), AdGuard Home (CT 102) | Własne aktualizatory (HA robi kopię przed aktualizacją) | Ręcznie, z powiadomieniem na Homepage |
| Claude Code (CT 103) | Aktualizuje się sam | Automatycznie |

**Widoczność (faza 2):** sekcja „Aktualizacje” na Homepage — kafelek dla każdej usługi z wersją obecną i dostępną. Właściciel ma się dowiadywać o aktualizacji od razu z Homepage.

### Zasady wspólne

1. **Migawka przed każdą zmianą** — `pct snapshot` / `qm snapshot` na `local-lvm` (sekundy); powrót: `pct rollback`. Migawki starsze niż 7 dni są usuwane. Dane Immicha na Crucialu (`/mnt/crucial`) nie wchodzą do migawki CT 101 — ich kopią jest PBS.
2. **Nigdy w oknie backupu** 01:55–05:00.
3. **Kontrola po aktualizacji:** HTTP i healthcheck usługi, kafelki Homepage; gdy coś nie działa — przywrócenie migawki.
4. **Wersje obrazów przypięte** (tag + `@sha256`) w `deploy/*/docker-compose.yml` — żadnych `latest` ani tagów głównej wersji (`v3`), które zmieniają się przy każdym `pull`.

## Inwentaryzacja (faza 1, 2026-11-06)

### Hosty i kontenery

| Element | Wersja | Uwagi |
|---|---|---|
| Lenovo `pve` | Proxmox VE 9.2.21, jądro 7.0.14-25-pve, Debian 13 | Lista oczekujących pakietów wymaga `Sys.Modify` — token Homepage go nie ma (celowo); źródło ustalimy w fazie 2 |
| ASUS `pbs` | Proxmox VE 9.2.25, PBS 4.2.8-1, jądro 7.0.14-28-pve | Włączany tylko nocą |
| CT 101 `docker` | Debian 13 | Docker; stosy compose niżej |
| CT 102 `adguard` | AdGuard Home (wersja do odczytu w fazie 2) | Własny aktualizator w panelu |
| CT 103 `claude` | Debian 13; Claude Code aktualizuje się sam | Agent homelabu |
| VM 100 Home Assistant OS | do odczytu w fazie 2 (API HA wymaga tokenu) | Własny aktualizator |

### Obrazy Docker w CT 101

| Stos (`/opt/…`, repo `deploy/…`) | Obraz | Było | Przypięte (HOM-41) |
|---|---|---|---|
| `immich` | `ghcr.io/immich-app/immich-server` | `v3` (pływający) | `v3.3.5@sha256:485d546a…` |
| `immich` | `ghcr.io/immich-app/immich-machine-learning` | `v3` (pływający) | `v3.3.5@sha256:5b28c935…` |
| `immich` | `ghcr.io/immich-app/postgres` | `14-vectorchord0.4.3-pgvectors0.2.0@sha256:…` | bez zmian (już przypięty) |
| `immich` | `valkey/valkey` | `9@sha256:…` | bez zmian (już przypięty) |
| `immich-power-tools` | `ghcr.io/immich-power-tools/immich-power-tools` | `0.25.0` | bez zmian |
| `vaultwarden` | `vaultwarden/server` | `latest` (pływający) | `1.37.4@sha256:efb3cde9…` |
| `vaultwarden` | `tailscale/tailscale` | `latest` (pływający) | `v1.104.2@sha256:b11583ad…` |
| `homepage` | `ghcr.io/gethomepage/homepage` | `v2.7.0` | bez zmian |
| `homepage` | `python` (hoststats) | `3.13.16-alpine3.24` | bez zmian |

Przypięte wersje są **dokładnie tymi, które działają** (porównane po `sha256` obrazu uruchomionych kontenerów) — wdrożenie przypięcia nie zmienia wersji aplikacji, ale Docker Compose odtworzy kontenery Immicha i Vaultwardena (krótka przerwa).

### Do poprawy

- [ ] `/opt/immich/.env` (zawiera `DB_PASSWORD`) ma uprawnienia `644` — zmienić na `600`.
- [ ] Pliki w `/opt/immich`, `/opt/immich-power-tools`, `/opt/vaultwarden` należą do roota — wdrażanie z repo przez agenta wymaga dostępu do `pve` (`pct push` / `pct exec`) albo zmiany właściciela plików compose (bez katalogów danych: `postgres`, `vw-data`, `ts-state`).
