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
- Output: the report below, plus `triage.json` that passed `scripts/triage/triage sprawdz`.
- Out of scope: restarts, deploys, config edits, Linear writes. If asked to fix, say so in one
  line, still give the triage report, and put the fix as a step for the owner.

## Steps (hard limits in brackets)

1. **Collect (once).** Run `.claude/skills/homelab-triage/scripts/zbierz.sh`, or
   `zbierz.sh --fixture <dir>` when the request names recorded data. Save stdout to
   `$TMPDIR/triage-skrot.md` (`/tmp` if unset). Never read raw sources yourself (Gatus JSON,
   logs, run files, fixture files): the digest is the data. If the script fails (no ssh host,
   no pve-diag), report `zablokowane: <error>` and stop.
2. **Read the digest header first** (`## Źródła`). Each source line is one of:
   - `ok (…)` — read normally.
   - `ok (…; UCIĘTE: …)` — the source hit its cap (Gatus keeps only 100 results per endpoint, so
     most endpoints cover hours, not the whole window; `pve-op` stops at 999 audit lines). The
     text names the real coverage start. Say in `brak_danych` what part of the window is not
     covered; never call an older period clean.
   - `… pominięto N nieczytelnych` — N records could not be parsed; mention it in `brak_danych`.
   - `niedostępne: <reason>` — not checked at all (step 4).
   `metryki` and `glances` are snapshots: they describe now, not the past window. `git`
   ("Zmiany w repo") is context for suspects, never a problem.
3. **Read context only as needed.** `.ai/cezar/obszary.yaml` (area keys), and per problem at
   most one card it points to (`.ai/okf/<id>.md` or `.ai/cezar/services/<svc>/card.md`). Read
   `references/wzorce.md` (known patterns) before ranking.
4. **Judge.** Group digest problems that share a root cause; rank by impact: data loss or
   backup > service down > degraded > agent/CI noise; `nowy` before `trwa` at equal impact.
   Keep at most 5 ranked problems. Every other digest id goes to `pozostale` with a reason.
   A cause must follow from the quoted lines; if it does not, write "przyczyna niepewna" and
   name the next read-only check that would settle it.
5. **Unavailable sources** go to `brak_danych`. Never infer their state ("backup probably
   fine"): say it was not checked. A problem of source `zrodla` means a key source was blind on
   a live run; rank it like any problem (the blind spot is the finding).
6. **Write `$TMPDIR/triage.json`** (format in the header of `scripts/triage/triage`) and run
   `python3 -I scripts/triage/triage sprawdz --skrot $TMPDIR/triage-skrot.md --wynik $TMPDIR/triage.json`.
   It rejects any evidence line that is not verbatim in the digest, any digest id neither
   ranked nor in `pozostale`, more than 5 ranked, an unknown `obszar`, a missing `karta`. On
   success it prints `TRIAGE-SHA: <sha256>` of the checked report and `triage sprawdz: ok`. Fix the listed
   errors and re-run [at most 2 repairs]. Still failing → status `częściowo` with the errors.
7. **Draft Linear.** `python3 -I scripts/triage/triage zglos --wynik $TMPDIR/triage.json`
   (no `--tak`: prints `SZKIC` lines, writes nothing). Filing is the owner's decision.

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
- Evidence must be copied verbatim: `sprawdz` rejects any line not in the digest, which is the
  guard against invented log lines. Copy a whole digest line (a `>` sample line without the
  leading `> `, or the problem's header line), or an unchanged piece of one of at least 20
  characters.
- Backups: `pve-backup` lists failed vzdump runs, the `TASK ERROR` line and per-guest `ERROR:`
  lines; a per-guest error inside an otherwise "ok" night is still a failed backup of that guest.
- Routing uses `obszary.yaml` because there is one owner; the area decides which card and
  Linear label the fix belongs to. Use `brak` when no key fits and say which card applies.
- Read-only is a rule of this skill and its subagent, not a sandbox: the subagent has Bash. The
  commands above are the only ones it needs.

## Scheduled run

Timer `ct103-triage` (CT 103, every 15 min) runs `scripts/triage/triage cykl`: it starts the
Orca workflow `triage` in the slots 07:15 and 17:15 and, once the owner approves its gate and
the answer's report matches the `TRIAGE-SHA` that `sprawdz` printed, files the issues
(`zglos --tak`). Do not start that workflow from a session unless asked; `triage cykl --proba`
shows what the next tick would do.
