---
type: Guide
description: Flow from incoming mail and scanned documents through Paperless OCR/deadlines/receipts into Firefly bank matching and Spliit shared-expense settlement.
domain: papers-and-money
code_refs: []
docs: [.ai/domains/README.md, .ai/modules/firefly/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-23T16:30:00Z}
stale_after: "2027-03-06"
---
# Flow: paper → money (Papier → pieniądze)

Crosses `papers-and-money`, `personal-data` (`filebrowser`), `platform` (`metryki`, `homepage`), `home` (`homeassistant`) and `data-continuity`. Part of [flows](okf:platform/flows). Module wiring and cycles stay in [papers-and-money](okf:domains/papers-and-money).

## Facts
- 1. **Mail intake & triage:** `poczta` fetches mailboxes (`mail.message.fetched`), labels messages (`mail.message.labelled`), sends phone pushes (`mail.report.sent`), queues document hints (`mail.document.queued`) and saves attachments (`mail.attachment.saved`) — [poczta](okf:modules/poczta), [homeassistant](okf:modules/homeassistant).
- 2. **Scan intake:** owner uploads or `filebrowser` drops scans (`scan.uploaded`) for Paperless ingestion — [filebrowser](okf:modules/filebrowser), [personal-data](okf:domains/personal-data).
- 3. **Archive, deadlines & receipts:** `paperless` ingests documents (`paperless.document.consumed`), extracts deadlines (`paperless.deadline.updated`) and receipts (`paperless.receipt.read`), and exports for backup (`paperless.export.done`) — [paperless](okf:modules/paperless), [nightly-backup](okf:platform/flows/nightly-backup).
- 4. **Bank pull & matching:** `firefly` imports bank transactions (`bank.transactions.provided` → `finance.transactions.imported`) and matches mail/receipt items (`finance.transaction.matched`, including the three `papers-and-money` dependency cycles) — [firefly](okf:modules/firefly), [papers-and-money](okf:domains/papers-and-money).
- 5. **Shared settlement:** `firefly` pushes shared expenses (`finance.expense.shared`) to `spliit` and pulls partner balances (`finance.settlement.computed`) — [spliit](okf:modules/spliit).
- 6. **Read models:** `metryki` mirrors `spliit.json`, `eb-sync.json` and the published paperless `summary.json` (counts only) to `homepage` tiles and HA deadline sensors (`monitoring.summary.published`) — [metryki](okf:modules/metryki), [homepage](okf:modules/homepage), [monitoring-and-alerts](okf:platform/flows/monitoring-and-alerts).

## Do
- Keep partner shares computed only in `spliit` and avoid naming another module inside any module file — [papers-and-money](okf:domains/papers-and-money).

## Don't
- Never expose Spliit group ids, amounts or document text in repos, PRs or Linear — [secrets](okf:platform/standards/secrets).

## Check
- `python3 .ai/platform/engine/checks/kod/check_okf.py` and module smoke checks via [smoke](okf:platform/services/smoke).
