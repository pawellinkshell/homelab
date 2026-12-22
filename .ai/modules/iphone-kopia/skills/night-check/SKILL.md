---
name: night-check
description: Checks read-only whether the last evening's iPhone backup happened and reached PBS (Homepage tile, HA helper, and while the ASUS is on the unit journal and stan.json in CT 201); run when the owner asks about the iPhone backup, after the HA „brak kopii od 3 dni” alert, or after an install. Never touches backup contents or pairing.
---

# Procedure: night check

Unit of work: the result of `iphone-kopia-noc` on the ASUS and `iphone-kopia` in CT 201. Module card: [card.md](@/card.md). Events: `backup.iphone.done`, `backup.iphone.stored` ([events.yaml](@/agent/events.yaml)).

## When
- The owner asks whether the iPhone is backed up, or the HA notice „Brak kopii iPhone'a od ponad 3 dni” came. [`.ai/modules/iphone-kopia/kod/ha/iphone-kopia.yaml`]
- After a new install or a change in `ct/` ([DEPLOY.md](@/deploy/DEPLOY.md)).

## Steps
1. By day (ASUS off): read the Homepage tile „Kopia iPhone'a” (hoststats `/api/pbs/grupa/iphone-auto`, last known state) and the HA helper `input_datetime.iphone_kopia_ostatnia` through the read gate. Off is normal outside the evening (~20:40 until the backup ends, at most ~00:15) and the night (~01:00–04:47). [the start panel's services.yaml; card Facts]
2. While the ASUS is on, lane 3 with `# HOM-xx`, one call: `ssh asus-ask 'journalctl -u iphone-kopia-noc.service --since yesterday --no-pager | tail -n 40; pct exec 201 -- cat /srv/iphone/stan.json'`. Good evening: „Kopia gotowa” and „Kopia iPhone'a w PBS: host/iphone-auto.”; `stan.json` `wynik` `ok`. [README „Sprawdzenie”]
3. Read the result: `brak_telefonu` (exit 3) = phone not plugged in, locked or the passcode not entered by 22:30, tell the owner; „Start ASUS-a poza oknem wieczornym” = a boot outside 20:30–23:00, normal at night (01:00); `bez_szyfrowania` (exit 4) = encryption off, owner only; `blad` twice = tool failure, often after a major iOS update, suggest a cable backup; „brak PBS_REPOSITORY/PBS_PASSWORD” = owner step „Historia w PBS”. [`ct/iphone-kopia` exit codes; `asus/iphone-kopia-noc`]
4. Report the evening with its date and the lines quoted; never print file names from the backup.

## Check
- Nothing changes: this procedure only reads. A fix to the scripts goes through a PR with `python3 .ai/modules/iphone-kopia/kod/test_iphone_kopia.py`.
