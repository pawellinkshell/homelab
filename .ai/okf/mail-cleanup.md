---
type: Module
description: Manual source cleanup of mailboxes (sprzatanie.py): IMAP MOVE of approved bulk domains to the provider Trash.
domain: papers-and-money
code_refs: [.ai/modules/poczta/kod/sprzatanie.py, .ai/modules/poczta/kod/test_sprzatanie.py]
docs: [docs/poczta.md, .ai/modules/poczta/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-04T19:30:00Z}
stale_after: "2027-02-11"
---
# Mail: source cleanup (sprzatanie)

Part of [mail](mail.md) (archive, accounts, webmail, deploy; Do/Don't/Check for the whole stack).
Procedures (module poczta): [source-cleanup](../modules/poczta/skills/source-cleanup/SKILL.md).

## Facts
- Source cleanup (HOM-173): `sprzatanie.py`, compose service `sprzatanie` (profile `reczne`, run by hand: `docker compose run --rm sprzatanie plan|przenies <konto> [--domena D] [--limit N] [--tak]|sprawdz <konto>`). Only IMAP MOVE to the provider Trash (fallback COPY + UID EXPUNGE of those UIDs), never permanent delete. Only exact domains (A 106, B 77; HOM-287 approval 2026-11-16, sensitive categories excluded) in `ZATWIERDZONE_A` (tree still says szum) and `ZATWIERDZONE_B` (outside the tree, bulk, unread); account subjects, groups, own mail, Trash/Spam/Sent and mail after 2026-11-15 stay. Match: Maildir `,U=` → `.mbsyncstate` far UID, UIDVALIDITY equal, server Message-ID equal. Plan + log in `stan/sprzatanie/` (create as uid 1000 first). WP/Outlook/Hotmail sync Trash, so moved mail appears again under Kosz in the archive.
