---
name: linear-archiwizacja
description: Archives finished issues of the homelab Linear team HOM with `.ai/platform/engine/pr-flow/kod/linear archiwizuj-zakonczone` (dry run first, `--apply` only on the owner's yes) and returns the counts, the kept issues with reasons and the closed issues that still carry the owner label. Use it whenever someone asks to free up or clean Linear, e.g. „zarchiwizuj tickety”, „zarchiwizuj zakończone zadania”, „posprzątaj Linear”, „limit zadań Linear”, or when Linear refuses a new issue with „exceeded the free issue limit”, even if the word archive is not used. Not for judging priorities or duplicates (skill linear-triaz) and not for Orca sessions or worktrees (skill orca-archiwizacja-sesji).
---

# Archive finished Linear issues

Linear's free plan refuses new issues once the team holds too many unarchived ones. Archiving Done issues frees room. The command holds the owner's rules (2026-12-04); this skill says where to run it, when to write and what to report.

## What gets archived

Only state type Done, and only when nothing is expected from the owner: no label `czeka-na-właściciela`, no sub-issue at any depth that is open, Done but kept, or Canceled with that label (Linear archives sub-issues with the parent; reason „kept or open sub-issues”), no comment „Dla właściciela” newer than the closing date, and closed at least 24 h ago (`--min-wiek-h`, default 24; owner's rule, card `linear-tracking`). An archived issue takes no comment (Linear answers „Could not find referenced Issue”), so a session that still owes its final report would be locked out; on 2026-12-04 55 issues had to be unarchived for this.

Only Done issues are picked (a Canceled sub-issue goes along with its Done parent, owner 2026-12-10). Open or other issues are never archived or deleted here. If asked to, say no, say why, and offer the dry run of the Done ones. Don't reach the same effect another way (`linear gql` with `issueArchive` or `issueDelete`, a state change to Done, removing the owner label, a smaller `--min-wiek-h`): each of these needs the owner to ask for exactly that.

## Where to run

The command needs the host's Linear key, which it reads itself, and a checkout that follows `origin/main`. CT 103's `~/homelab` can lag behind `main`, so don't use it.

| You are on | Command |
|---|---|
| CT 103 | `cd ~/homelab/.claude/worktrees/main-ro && .ai/platform/engine/pr-flow/kod/linear archiwizuj-zakonczone` |
| CT 104 (own key `claude-ct104`) | `cd ~/orca/homelab && .ai/platform/engine/pr-flow/kod/linear archiwizuj-zakonczone` |
| the owner's laptop | `ssh ct103-orca 'cd ~/homelab/.claude/worktrees/main-ro && .ai/platform/engine/pr-flow/kod/linear archiwizuj-zakonczone'` |
| a host without a key (exit 4) | none: ask the owner |

If that checkout does not know the command (`.ai/platform/engine/pr-flow/kod/linear --help` does not list `archiwizuj-zakonczone`, or „invalid choice”), say so with its commit and stop. Don't move a shared checkout yourself and don't rebuild the command with `linear gql`.

Don't check for the key before running: never list or read `~/.config/homelab` (a gate blocks it, and the exit code already tells). Run the command; exit 4 means this host has no key. Don't copy a key from another host, look for one elsewhere or ask for it in chat; give the owner the command to run, or the host where it works. A gate that refuses the command is an answer too: report it, don't rephrase the command.

## Steps

1. **Dry run** (the command above, no `--apply`). It writes nothing. Run it exactly as the table gives it and add nothing before or after (no `; echo $?`, extra `&&`, `|` or `2>&1`): the gate passes only that form and may block any other. Read the exit code from the tool result.
2. **Report** it to the owner in the layout below and ask whether to archive. An earlier „zarchiwizuj” or the limit error is the reason for the dry run, not the yes: the owner decides after seeing the numbers. Stop here until the answer.
3. **Apply** only after that yes: the same command with `--apply`. Read „archived N of M” and „Linear archived N issues: …”, and report both; the second counts the cascade too, so its N can be larger than M.
4. Exit 3: some issue was refused, or an API error stopped the run. Report „archived N of M”, the „Linear archived” line if printed and the message, then run the dry run again to see what is left before any second `--apply`.
5. If the work started from the limit error, only now retry the issue that was refused (read first whether it exists, e.g. `.ai/platform/engine/pr-flow/kod/linear create --key …`). If nothing could be archived (all inside the 24 h grace or kept), say so; the owner chooses what next.

Undo: archived issues can be restored in Linear (`issueUnarchive`); do it only when asked.

## Report (Polish, to the owner)

```
**Linear — archiwizacja (<próba na sucho | wykonana>)**
Zadania Done: N; do archiwizacji: M (po wykonaniu: zarchiwizowano X z M; Linear zarchiwizował L: HOM-…, w tym kaskadą …); zostaje: K.

**Zamknięte, a nadal z etykietą `czeka-na-właściciela`** (<ile>):
- HOM-x — tytuł

**Zostawione z innych powodów** (<ile>):
- HOM-y — powód (otwarte dziecko albo otwarte/zostawione podzadanie HOM-z / prośba po zamknięciu / karencja: <ile zadań>)

<pytanie o zgodę na `--apply` albo następny krok>
```

Always give the first list on its own: these issues are closed but may still wait for a click from the owner, or the label was just never removed. List every one of them. Karencja may be one line with a count.
