---
name: pve-pytanie
description: Answers the owner's question about the homelab Proxmox host `pve` (nightly backup, vzdump, PBS, a guest/CT/VM, tasks and errors, storage) by starting one Orca run `pve-diagnoza`, waiting for it and replying in Polish from its checked result. Use it for every question in chat about the state of Proxmox or its guests, e.g. „czy kopia z nocy się udała?”, „czemu CT 104 nie działa?”, „ile miejsca zostało na local-lvm?”, „jakie zadania padły dziś?”, even when the question does not say Proxmox or pve. Not for changing anything on hosts.
---

# Proxmox question → `pve-diagnoza` run → answer

The owner asks in chat; a run answers. The run's `diagnose` agent reads the read-only PVE API
(`pve-diag`), a second agent checks every fact against fresh `pve-diag` output, and a FAIL sends
the answer back once more. Your value is turning the question into a clear task, waiting
patiently, and reporting the checked answer faithfully, not diagnosing yourself.

## Steps

1. **Write the task** in English, one or two sentences: what the owner wants to know, with any
   VMID, date or storage name they gave. Add „Kryteria akceptacji” bullets only when the
   question has several parts. Keep shell-special characters (`$`, backticks, `"`) out of it:
   the task is one quoted argument.
2. **Start one run** (the only command that starts anything):
   ```
   python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebieg start --workflow pve-diagnoza --task "<task>" --title "diagnosta: <3-6 words>" --detach --source bot
   ```
   Read the run id from the line `run <12 hex>`. Tell the owner in one line that the run started
   and takes a few minutes. If the command fails or the Jev gate denies it, report that and stop:
   do not answer the question another way.
3. **Wait** with `sleep 60` between checks, then
   `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebiegi show <id>`, until the first line shows
   `done`, `failed` or `cancelled` (usually 3–10 minutes, at most 25; after that tell the owner
   the run is still going and give the id).
4. **Read the answer**: the `show` output names the worktree. Get its git dir and read the files:
   ```
   git -C <worktree> rev-parse --absolute-git-dir
   cat <git dir>/orca-answer.md
   cat <git dir>/orca-review.md
   ```
5. **Reply in Polish** in the layout of [references/odpowiedz.md](references/odpowiedz.md).

## What the result means

- `done`, `end=ok` and the review's last line `VERDICT: pass`: the answer is checked. Translate
  its conclusion and keep its evidence (commands and output lines) as is.
- `failed` with a review `VERDICT: fail` (two rounds used): give the answer, but say clearly
  that the review rejected it, and list the FAIL rows. Never present it as confirmed.
- `failed` without `orca-answer.md`, or `cancelled`: say the run did not answer, give the id and
  the `error:` line. Do not guess the answer.

Never run `pve-diag`, `ssh` or `pve-op` yourself, and never fix anything: the run is the only
way to the host, and a recommended fix goes to the owner as text.
