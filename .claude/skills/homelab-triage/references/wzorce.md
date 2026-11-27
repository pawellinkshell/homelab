# Known failure patterns of the homelab (read before ranking)

Each line: signal in the digest → what it usually means → area. Verify against the evidence;
a pattern is a prior, not a verdict.

## Backup chain (area `backup`, PBS host `asus-pbs`)
- `pve-backup` vzdump `could not activate storage 'pbs-wd12' ... No route to host` at 02:00 →
  the ASUS did not wake (WoL/power) or its network is down; PBS unreachable inside the window.
  Rank krytyczna when 2+ nights in a row (no fresh backup). Card `.ai/okf/backup.md`,
  `.ai/cezar/services/pbs/card.md`.
- Gatus `ASUS / ... nie odpowiada w oknie backupu` between ~01:55 and ~04:47 → same root cause
  as above; group with the vzdump problem, don't rank it separately.
- ASUS, PBS or `pbs-wd12` silent outside ~01:55–04:47 → normal (ASUS powered off by design).
- `pve-backup` per-guest `ERROR: Backup of VM <id> failed` inside a night whose other guests
  passed → that guest's backup failed (disk, lock, snapshot); rank it, area `backup`, and name
  the guest id. A whole-night `TASK ERROR` is the storage/PBS case above.
- Gatus heartbeat `ASUS · CT 201 kopia iPhone'a ... no update received` → pushed only while
  ASUS is awake; a single miss follows the ASUS problem, not an iPhone problem.

## Services (area from the Gatus group: `Lenovo · CT <n> <name>` → service card)
- Gatus `Dysk sieciowy (SMB)` failing → Samba in CT 106 (`.ai/cezar/services/nas/card.md`);
  no `obszary.yaml` key → `obszar: brak`, karta = the NAS card.
- `metryki /zdrowie` 503 or `stats_wiek_s` > 60 → exporter stuck or Docker API slow in CT 101
  (`.ai/okf/monitoring.md`).
- glances `fs ... >= 90 %` → disk pressure on the Lenovo; check which mount before acting.
- Gatus line with `UCIĘTE` → Gatus keeps 100 results per endpoint, so a busy endpoint covers
  only hours. "No failures" before the named coverage start means "not seen", not "healthy":
  say so in Brak danych. Failures still count after the endpoint recovered.

## Agents and CI (usually low impact)
- Orca runs whose title starts with `Próba` / `probe` failed → deliberate probes during
  migrations: `pozostale`, reason "próba".
- `pr-review`/`pr-review-b` `verdict.fail->failed` → a review found issues: the normal loop,
  not an incident (`pozostale`), unless the same PR fails 5 times (owner rule).
- Red CI on `main` (not on PR branches) → a merged change broke checks: rank wysoka, area
  from the failing workflow, suspects = commits in "Zmiany w repo" just before it.

## PVE tasks
- `vncproxy`/`vncshell` errors, `vzshutdown ... unexpected status` around a host reboot → console
  sessions or planned shutdown noise: `pozostale`.
- `vzstart ... WARNINGS` → read the task log (`pve-diag log <UPID>`) before ranking.

## Blind sources
- Problem of source `zrodla` (`<source> niedostępne: …`, live runs only) → a key source could not
  be read, so its failures are invisible. Rank it (often `wysoka` for `pve-backup` or `gatus`),
  area from the source's host (`lenovo-pve` for pve-diag, `pve-op` for the audit, `brak` +
  card `.ai/okf/triage.md` otherwise); the step is the read-only check that restores it.
- `pve-op: … UCIĘTE: osiągnięto limit 999` → the audit is longer than one read; older refusals
  or drifts in the window may be missing.

## Config drift (pve-op)
- `pve-op drift: <component> niezgodny z repo` → the host copy differs from origin/main (a merge
  not deployed yet, or a hand edit). Low impact alone (`pozostale`, reason "dryf, do wdrożenia"),
  but a drifted component that matches a ranked failure (e.g. `nightly-backup` with failed
  vzdump) is a suspect: name it in that problem's cause and steps (`ssh pve-op app-diff|drift`).
