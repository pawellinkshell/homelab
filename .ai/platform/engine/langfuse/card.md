---
type: Guide
description: Engine part langfuse - the scripts that send agent work to Langfuse and read it back (import, sources, scores, dashboard, cache report, laptop schedule, CT 104 reader), where each one runs and how to check them; facts about the traces stay in the langfuse card.
domain: agent-factory
code_refs: [.ai/platform/engine/langfuse/kod/**]
docs: [.ai/platform/engine/langfuse/kod/README.md, .ai/modules/langfuse/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T01:25:25Z}
stale_after: "2027-03-20"
---
# Engine part: langfuse (agent traces)

Part of [engine](../card.md). Traces, tags, scores, keys and gotchas: [langfuse](../../../okf/langfuse.md). The app itself: [module langfuse](okf:modules/langfuse), host [CT 110](okf:infra/compute/langfuse). Sources in brackets.

## Facts
- CT 103, timer `ct103-slady` every 10 min, from main-ro: `langfuse-import`, then `langfuse-zrodla wszystko`, then `langfuse-oceny`; `kod/cykl` runs all three, sets `LANGFUSE_SSH_HOST=docker-op` and exits with the worst code. [`module.yaml`; `kod/cykl`]
- By hand in CT 103: `langfuse-dashboard` (definition `langfuse-dashboard.json`), `langfuse-cache-raport`. [docstrings]
- `langfuse-czytnik` is the forced command of CT 103's key in CT 104. CT 104 runs an installed root-owned copy, `/usr/local/lib/langfuse-czytnik/langfuse-czytnik`, so a change here needs a reinstall by the owner, a move does not. [card langfuse]
- `langfuse-laptop` runs on the owner's laptop and in its WSL from the clone `~/.local/share/homelab/langfuse-ro`. The schedule holds the full path of the script. [`windows_task`, `systemd_units`]
- The scripts load each other from their own folder (`langfuse_codex.py` is a library of the importer). [their `HERE`]
- `langfuse-import` sends an observation id only for the first session that has it; copies made by `--fork-session` are skipped, with the owners in the state key `_ids`. [`Builder.copied`, `sent_ids`; HOM-1957]

## Do
- After moving or renaming `langfuse-laptop`, run `langfuse-laptop instaluj laptop` (and `wsl` inside WSL) again from the new path.

## Don't
- Never run the importer by hand with a new id scheme: the ids are fixed so that a resend overwrites.

## Check
- `python3 -m unittest discover -s .ai/platform/engine/langfuse/kod`.
- CT 103: `journalctl -u ct103-zadanie@slady -n 30`; `.ai/platform/engine/langfuse/kod/langfuse-oceny --proba`.
