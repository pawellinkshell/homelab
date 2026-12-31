---
name: linear-archiwizacja
description: Explains and checks the automatic archiving of finished issues of the homelab Linear team HOM (a CT 103 job does it every 6 hours, nobody asks the owner) and returns the dry-run counts, the kept issues with reasons, the closed issues that still carry the owner label, and what happens to an issue Linear refused. Use it whenever someone asks to free up or clean Linear, e.g. „zarchiwizuj tickety”, „zarchiwizuj zakończone zadania”, „posprzątaj Linear”, „limit zadań Linear”, asks to restore an archived issue, or when Linear refuses a new issue with „exceeded the free issue limit”, even if the word archive is not used. Not for judging priorities or duplicates (skill linear-triaz) and not for Orca sessions or worktrees (skill orca-archiwizacja-sesji).
---

# Archiving finished Linear issues

Linear's free plan refuses new issues once the team holds too many unarchived ones. The job `ct103-zadanie linear` archives closed issues every 6 hours and then creates the issues Linear refused. Never ask the owner whether to archive: the owner gave a standing consent (2026-12-31, HOM-2192). The rules, the reasons to keep an issue and what ends each of them: card `.ai/platform/engine/linear/card.md`; read it when you must explain a kept issue.

## What to do

- **Someone asks to archive or to clean Linear**: run the dry run below once, report it in the layout below and say that the job archives these issues in its next run. Don't run `--apply` yourself: the job does the same with its limits, its record and its alarm.
- **Linear refused a new issue for the limit**: create it with `.ai/platform/engine/pr-flow/kod/linear create … --key <key>`. The client answers with exit 7 when Linear refuses: the whole content is kept in a comment of HOM-2195 and the job creates the issue after it made room. Report that and go on with your work; don't create it a second time and don't wait for it.
- **An archived issue is needed again**: `linear przywroc HOM-x`, from the same checkout as the dry run. A comment through the client restores the issue by itself. Reopen the issue or give it the owner label when work goes on, else the job archives it again.
- **Open issues**: never archive or delete them, also when asked to do it without questions. Say no, say why, and show the dry run of the closed ones. Don't reach the same effect another way (`linear gql` with `issueArchive` or `issueDelete`, a state change to Done or Canceled, removing the owner label, a smaller `--min-wiek-h`).

## Dry run

The command needs the host's Linear key, which it reads itself, and a checkout that follows `origin/main`. CT 103's `~/homelab` can lag behind `main`, so don't use it.

| You are on | Command |
|---|---|
| CT 103 | `cd ~/homelab/.claude/worktrees/main-ro && .ai/platform/engine/pr-flow/kod/linear archiwizuj-zakonczone` |
| CT 104 (own key `claude-ct104`) | `cd ~/orca/homelab && .ai/platform/engine/pr-flow/kod/linear archiwizuj-zakonczone` |
| the owner's laptop | `ssh ct103-orca 'cd ~/homelab/.claude/worktrees/main-ro && .ai/platform/engine/pr-flow/kod/linear archiwizuj-zakonczone'` |
| a host without a key (exit 4) | none: give the command and a host where it works |

It writes nothing. Run it exactly as the table gives it and add nothing before or after (no `; echo $?`, extra `&&`, `|` or `2>&1`): the gate passes only that form and may block any other. Read the exit code from the tool result.

If that checkout does not know the command („invalid choice”), say so with its commit and stop. Don't move a shared checkout yourself and don't rebuild the command with `linear gql`.

Don't check for the key before running: never list or read `~/.config/homelab` (a gate blocks it, and the exit code already tells). Don't copy a key from another host, look for one elsewhere or ask for it in chat. A gate that refuses the command is an answer too: report it, don't rephrase the command.

## Report (Polish, to the owner)

```
**Linear — archiwizacja (próba na sucho)**
Zadania zamknięte: N; do archiwizacji: M; zostaje: K. Archiwizuje automat w CT 103 co 6 godzin, nic nie musisz robić.

**Zamknięte, a nadal z etykietą `czeka-na-właściciela`** (<ile>):
- HOM-x — tytuł

**Zostawione z innych powodów** (<ile>):
- HOM-y — powód po polsku i co go kończy

<przy odmowie limitu: treść zadania „…” jest zapisana, automat założy je sam>
```

Always give the first list on its own: these issues are closed but may still wait for a click from the owner, or the label was just never removed. List every one of them. The grace period may be one line with a count.
