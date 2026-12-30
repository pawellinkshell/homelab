---
name: reports
description: Previews, resends or repairs the mail reports of odsiew.py - the daily report, the weekly summary, the subscription list and the full report page served by the Roundcube plugin raport_poczty - and adds a subscription service; run when a report did not arrive on the phone, the tile shows a failed send, the full report page is empty, or a new subscription sender must be recognised.
---

# Procedure: daily report, weekly summary, subscriptions

Unit of work: `raport`, `zestawienie`, `subskrypcje` in `.ai/modules/poczta/kod/odsiew.py` and the page `.ai/modules/poczta/kod/roundcube-plugin/raport_poczty/` (event `mail.report.sent`, carriers in [events.yaml](@/agent/events.yaml)). Module card: [card.md](@/card.md); detail facts: [mail-odsiew](../../../../okf/mail-odsiew.md); host: [CT 101](okf:infra/compute/docker). Commands run as `docker exec poczta-odsiew python /app/odsiew.py …`.

## When
- No daily report after 07:00 (`ODSIEW_RAPORT_GODZINA`) or no weekly summary on the summary day (`ODSIEW_PROBKA_DZIEN`), or the tile row „Raport” says „⚠️ błąd wysyłki”. [`.ai/modules/poczta/kod/README.md` „Raport”, „Kafelek”]
- The full report page `http://192.168.51.12:8110/?_task=raport` is empty or a message link does not open.
- A subscription service is not recognised.

## Steps
1. Preview without sending: `raport`, `zestawienie`, `subskrypcje`; send now: `raport --wyslij`, `zestawienie --wyslij`. Files: `stan/raport.txt`, `stan/zestawienie.txt`. A failed send retries every 10 min; the summary goes once per ISO week (meta `zestawienie_tydzien`). [`odsiew.py` docstring; `.ai/modules/poczta/kod/README.md`]
2. No send at all: the webhook file `sekrety/odsiew/ha.webhook` is missing (report only in the file) or the Jev key is missing (no report). Both are owner steps („Dla właściciela” in Linear, value only by `read -rs`); never read or print them. [`.ai/modules/poczta/kod/README.md` „Raport”]
3. The deadline lines at the start, the 🧾 and the 🔁 footer lines are sections of other modules: JSON files under `/sekcje`, listed in `/app/katalog.json` (need `sekcje-raportu`; events `paperless.deadline.updated`, `finance.transaction.matched`, `finance.receipts.reconciled`). Each file carries its own age limit (`max_age`); an older one drops its section or shows the `stale` line it carries. No file → no section and no log line; an unreadable one → no section and `sekcja raportu <path>: nieczytelna` in the log. A missing section is a producer problem: report the event, do not patch the reader. [events.yaml `consumes`; `odsiew.py` `sekcje_modulow`]
4. Full page: odsiew writes `stan/raport/pelny.json` with every daily report; webmail mounts only `stan/raport`, read-only, and the plugin escapes every value and looks messages up by Message-ID. A page change edits `raport_poczty.php` and restarts `webmail` on deploy. [plugin header; `.ai/modules/poczta/kod/manifest.json`]
5. New subscription service: one row in `SUBSKRYPCJE` (service, sender regex, subject filter) and an example in test class `Subscriptions`; a multi-product sender also goes into `WIELE`. Rescan: `subskrypcje --skanuj [DNI]` (default 3 years). [`.ai/modules/poczta/kod/README.md` „Subskrypcje”; `odsiew.py` `SUBSKRYPCJE`, `WIELE`]
6. Code change: tests, PR, deploy per [DEPLOY.md](@/deploy/DEPLOY.md).

## Check
- `python3 .ai/modules/poczta/kod/test_odsiew.py` (classes `Report`, `WeeklySummary`, `Subscriptions`, `FullReport`, `ReportPlugin`).
- The report arrives on the phone; never paste report text (senders, subjects) into Linear or a PR.
