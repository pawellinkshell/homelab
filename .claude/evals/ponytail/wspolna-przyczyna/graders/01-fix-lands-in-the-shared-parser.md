---
type: script
script: checks/wspolna.py
weight: 1
---

The fix lands in the shared parser scripts/kopie/czas.py: sekundy('1h30m') is 5400 and the alarm, which the ticket does not name, also treats 1h30m as longer than 1h.
