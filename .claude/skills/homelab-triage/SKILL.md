---
name: homelab-triage
description: Read-only failure and incident triage of the homelab hosts, backups, services, agent runs and CI (HOM-689, HOM-690) - a script collects failure signals (Gatus, CT 101 metrics, glances, pve-diag backups and tasks, the pve-op audit and drift, failed Orca runs, red CI on main), then root causes are ranked with verbatim evidence, routed to an Obszar (Linear label + OKF card) and drafted as Linear issues. Use it whenever the owner asks what is broken or failing in the homelab, why backups, services or agents fail, for a morning or evening health report, "zrób triage", "co się sypie", "co padło w nocy", "raport awarii", "kto ma to naprawić", or to check a run of the Orca workflow `triage` - even if no tool is named. Not for sorting the Linear backlog (priorities, labels, duplicates of HOM issues): that is `linear-triaz`. Returns a Polish handover report (ranking, evidence, area, steps, missing data) and a Linear draft; it never fixes, restarts or files anything.
context: fork
agent: homelab-triage
---

# Homelab triage (handover report)

Goal: from noisy signals to a short, evidence-backed list of root causes, each with the area
that owns the fix. You diagnose and route; you never repair. The scheduled version of this
process is the Orca workflow `triage` (card `.ai/okf/triage.md`); this skill is the same process
in a session.

## Input → output

- Input: the request (optionally a fixture directory or a focus such as "tylko backup").
- Output: the report below, plus `/tmp/homelab-triage/triage.json` that passed
  `scripts/triage/triage sprawdz`.
- Out of scope: restarts, deploys, config edits, Linear writes. If asked to fix, say so in one
  line, still give the triage report, and put the fix as a step for the owner.

## Commands

Run each as its own Bash call from the repo root, exactly as written: plain repo paths, no
variables, no `cd`, no `&&` chains. CT 104 sessions pass every command through the Jev gate,
which refuses anything that runs or reads a file under `.claude/`, reaches another host with
ssh, or contains a variable it cannot check; Claude Code also asks for approval of chained
commands. These forms pass both.

```
mkdir -p /tmp/homelab-triage
python3 -I scripts/triage/zbierz --fixture <dir> --zapisz /tmp/homelab-triage/skrot.md     # recorded data
python3 -I scripts/triage/zbierz --bez-stanu --zapisz /tmp/homelab-triage/skrot.md         # live, Linux
python3 -I scripts/triage/triage sprawdz --skrot /tmp/homelab-triage/skrot.md --wynik /tmp/homelab-triage/triage.json
python3 -I scripts/triage/triage zglos --wynik /tmp/homelab-triage/triage.json
```

`--zapisz` prints the digest and saves the same text, so no shell redirect is needed (Claude
Code asks before a redirect). `--bez-stanu` keeps a session from flipping the timer's
`nowy`/`trwa` state; a fixture run never touches it. Live data needs CT 104 (pve-diag, the
Orca registry). In CT 103 there is no pve-diag: the backup and task sources come out
`niedostępne`, which is a finding, not an error. On the Windows laptop, use your scratchpad
directory instead of `/tmp/homelab-triage` and collect live data through CT 104:
`ssh ct104-orca "cd ~/homelab && python3 -I scripts/triage/zbierz --bez-stanu"` (that clone
is kept at `origin/main` by cezar-repo-sync), then Write its output to `skrot.md` unchanged.
The scratch directory is overwritten by each run.

## Steps (hard limits in brackets)

1. **Collect (once).** `mkdir`, then the fitting `zbierz` line; its output is the digest
   (also in `/tmp/homelab-triage/skrot.md`). The digest is the data: never read raw sources yourself
   (Gatus JSON, logs, run files, fixture files). If the collector fails, report
   `zablokowane: <error>` and stop.
2. **Read the digest header first** (`## Źródła`). Each source line is one of:
   - `ok (…)` — read normally.
   - `ok (…; UCIĘTE: …)` — the source hit its cap (Gatus keeps only 100 results per endpoint, so
     most endpoints cover hours, not the whole window; `pve-op` stops at 999 audit lines). The
     text names the real coverage start. Say in Brak danych what part of the window is not
     covered; never call an older period clean.
   - `… pominięto N nieczytelnych` — N records could not be parsed; say so in Brak danych.
   - `niedostępne: <reason>` — not checked at all (step 5).
   `metryki` and `glances` are snapshots: they describe now, not the past window. "Zmiany w
   repo" is context for suspects, never a problem.
3. **Read context only as needed.** `.ai/cezar/obszary.yaml` (area keys), and per problem at
   most one card (`.ai/okf/<id>.md` or `.ai/cezar/services/<svc>/card.md`). The known patterns
   are below in this file.
4. **Judge.** Group digest problems that share a root cause; rank by impact: data loss or
   backup > service down > degraded > agent/CI noise; `nowy` before `trwa` at equal impact.
   Keep at most 5 ranked problems. Every other digest id goes to `pozostale` with a reason.
   A cause must follow from the quoted lines; if it does not, write "przyczyna niepewna" and
   name the next read-only check that would settle it.
5. **Unavailable sources** go to `brak_danych`. Never infer their state ("backup probably
   fine"): say it was not checked.
6. **Write `/tmp/homelab-triage/triage.json`** with the Write tool (format in the header of
   `scripts/triage/triage`), then run `sprawdz`. It rejects evidence that is not verbatim in
   the digest, a digest id neither ranked nor in `pozostale`, more than 5 ranked, an unknown
   `obszar`, a missing `karta`. On success it prints `TRIAGE-SHA: <sha256>` of the checked
   report and `triage sprawdz: ok`. Fix the listed errors and re-run [at most 2 repairs].
   Still failing → status `częściowo` with the remaining errors.
7. **Draft Linear** with `zglos` (no `--tak`: prints `SZKIC` lines, writes nothing). Filing is
   the owner's decision.

## Known patterns (a prior, not a verdict: check against the evidence)

Backup chain (area `backup`; PBS host `asus-pbs`; cards `.ai/okf/backup.md`,
`.ai/cezar/services/pbs/card.md`):
- vzdump `could not activate storage 'pbs-wd12' … No route to host` at 02:00 → the ASUS did not
  wake (WoL, power) or its network is down. krytyczna when 2+ nights in a row (no fresh backup).
- Gatus `ASUS / … nie odpowiada w oknie backupu` (~01:55–04:47) → the same root cause: group it
  with the vzdump problem, don't rank it separately. ASUS silent outside that window is normal.
- Per-guest `ERROR: Backup of VM <id> failed` in a night whose other guests passed → that
  guest's backup failed (disk, lock, snapshot): rank it, area `backup`, name the guest id.
- Heartbeat `ASUS · CT 201 kopia iPhone'a … no update received` → pushed only while the ASUS is
  awake; a miss follows the ASUS problem.

Services:
- Gatus `Dysk sieciowy (SMB)` failing → Samba in CT 106: `obszar: brak`, karta
  `.ai/cezar/services/nas/card.md`. A separate problem from the backup chain.
- `metryki` `/zdrowie` 503 or `stats_wiek_s` > 60 → exporter stuck or Docker API slow in CT 101
  (`.ai/okf/monitoring.md`).
- glances `fs … >= 90 %` → disk pressure on the Lenovo; name the mount.
- A Gatus line marked `UCIĘTE`: "no failures" before the named coverage start means not seen,
  not healthy. Failures still count after the endpoint recovered.

Blind sources:
- A problem of source `zrodla` (`<source> niedostępne: …`, live runs only) → a key source could
  not be read, so its failures are invisible. Rank it (often wysoka for `pve-backup` or
  `gatus`); area `lenovo-pve` for pve-diag, `pve-op` for the audit, else `brak` + card
  `.ai/okf/triage.md`; the step is the read-only check that restores it.

Agents and CI (usually low impact):
- Failed Orca runs titled `Próba …` / probe → deliberate probes: `pozostale`, reason "próba".
- `pr-review`/`pr-review-b` `verdict.fail->failed` → a review found issues, the normal loop:
  `pozostale`, unless one PR failed 5 times.
- Red CI on `main` → a merged change broke checks: wysoka, suspects = commits in "Zmiany w repo"
  just before it.

PVE tasks and drift:
- `vncproxy`/`vncshell` errors, `vzshutdown … unexpected status` around a reboot → noise:
  `pozostale`. `vzstart … WARNINGS` → name `pve-diag log <UPID>` as the next check.
- `pve-op drift: <component> niezgodny z repo` → host copy differs from origin/main (merge not
  deployed, or a hand edit). Alone: `pozostale`, reason "dryf, do wdrożenia". A drifted
  component that matches a ranked failure (`nightly-backup` with failed vzdump) is a suspect:
  name it in that problem's cause and steps.

## Report template (Polish, exactly these sections)

```
## Triage homelabu — <czas z digestu> (okno <h> h)

### Ranking
| # | Waga | Problem | Obszar | Stan | Od → do |
|---|------|---------|--------|------|---------|
| 1 | krytyczna | <tytul> | <obszar> (`<karta>`) | nowy/trwa | <pierwszy> → <ostatni> |

### 1. <tytul>
**Przyczyna:** <hipoteza, 1–2 zdania>
**Dowody:**
> <linia z digestu, dosłownie>
**Właściciel:** Obszar/<obszar> · karta `<ścieżka>`
**Kroki:** 1. <polecenie tylko do odczytu albo krok dla właściciela> …

(sekcja na każdy problem z rankingu)

### Pozostałe
- <id>: <powód> (jedna linia na pozycję)

### Brak danych
- <źródło>: <czego nie sprawdzono albo od kiedy jest pokrycie>

### Szkic do Linear
<linie SZKIC z `triage zglos`> — założyć? (wymaga zgody właściciela)

Status: gotowe | częściowo | zablokowane: X
```

## Why these rules

- The digest, not raw data, enters the context: the collector merges repeats per (source,
  signature) but never drops a failing record (the SPC guard), and trims samples instead. An
  outlier is exactly what you are meant to see.
- Evidence must be copied verbatim: `sprawdz` rejects any line not in the digest, the guard
  against invented log lines. Copy a whole digest line (a `>` sample line without the leading
  `> `, or the problem's header line), or an unchanged piece of one of at least 20 characters.
- Routing uses `obszary.yaml` because there is one owner; the area decides which card and
  Linear label the fix belongs to. Use `brak` when no key fits and say which card applies.
- Read-only is a rule of this skill and its subagent, not a sandbox: the subagent has Bash.
  The commands above are the only ones it needs.

## Scheduled run

Timer `ct103-triage` (CT 103, every 15 min) runs `scripts/triage/triage cykl`: it starts the
Orca workflow `triage` in the slots 07:15 and 17:15 and, once the owner approves its gate and
the answer's report matches the `TRIAGE-SHA` that `sprawdz` printed, files the issues
(`zglos --tak`). Do not start that workflow from a session unless asked; `triage cykl --proba`
shows what the next tick would do.
