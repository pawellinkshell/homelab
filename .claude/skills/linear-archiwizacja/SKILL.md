---
name: linear-archiwizacja
description: Explains and checks the automatic archiving of finished issues of the homelab Linear team HOM (a CT 103 job does it every 6 hours, nobody asks the owner) and returns the dry-run counts, the kept issues with reasons, the closed issues that still carry the owner label, and what happens to an issue Linear refused. Use it whenever someone asks to free up or clean Linear, e.g. „zarchiwizuj tickety”, „zarchiwizuj zakończone zadania”, „posprzątaj Linear”, „limit zadań Linear”, asks to restore an archived issue, or when Linear refuses a new issue with „exceeded the free issue limit”, even if the word archive is not used. Not for judging priorities or duplicates (skill linear-triaz) and not for Orca sessions or worktrees (skill orca-archiwizacja-sesji).
---

# Archiving finished Linear issues, session entry point

The skill lives in the module `linear`. Read `.ai/platform/engine/linear/skills/linear-archiwizacja/SKILL.md` and follow it.

Two rules hold even before you read it: never ask the owner whether to archive (a job in CT 103 does it every 6 hours), and never archive or delete an open issue.
